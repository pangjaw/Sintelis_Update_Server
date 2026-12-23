"""Regresi kecil Task 4-6: tree hemat scandir, Pemeriksaan 1 ekstraksi/slot, OCR cache.

Fixture sintetis di folder sementara; tidak menyentuh data produksi.
"""
import ast
import io
import os
import tempfile
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import fitz
from PIL import Image

APP = Path(__file__).resolve().parents[1]
SOURCE = APP / "run_desktop_webview.py"
import sys
for p in (str(APP), str(APP / "timemark_engine")):
    if p not in sys.path:
        sys.path.insert(0, p)


def check_tree_no_scan_probe():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8-sig"))
    nodes = [n for n in tree.body if isinstance(n, ast.Assign)
             and getattr(n.targets[0], "id", "").startswith("_FS_")]
    nodes += [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
              and (n.name.startswith(("_fs_", "_asset_status")) or n.name in ("resolve_fuzzy_path", "_handle_fs_tree"))]
    import glob
    import json
    import re
    ns = {"os": os, "time": __import__("time"), "urllib": urllib, "re": re, "json": json,
          "glob": glob, "_log": print}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "tree", "exec"), ns)
    handler = ns["_handle_fs_tree"]
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        for name in ("ZP 10", "ZP 2"):
            (root / name).mkdir()
            (root / name / "task.txt").write_text("UJI", encoding="utf8")
        calls = []
        scan = os.scandir
        def count(path):
            calls.append(Path(path).name)
            return scan(path)
        with patch("os.scandir", count):
            for flag in (0, 1, 1):
                result = []
                q = urllib.parse.urlencode({"path": str(root), "status": flag})
                handler(SimpleNamespace(_json=lambda data, *a: result.append(data)),
                        SimpleNamespace(query=q))
                assert result[0]["ok"], result
                if not flag:
                    assert not calls, calls
    assert len(calls) == 3, calls


def check_inspection_one_extract_per_slot():
    from timemark_engine import process_inspection_pdf as engine

    def make_pdf(path):
        with fitz.open() as doc:
            doc.new_page().insert_text((30, 60), "PEMERIKSAAN - Persetujuan 123")
            page = doc.new_page()
            page.insert_text((50, 50), "FOTO DOKUMENTASI")
            for i in (0, 1):
                buf = io.BytesIO()
                Image.new("RGB", (80, 60), "blue" if i else "green").save(buf, "PNG")
                page.insert_image(fitz.Rect(50, 100 + i * 80, 130, 160 + i * 80), stream=buf.getvalue())
            doc.save(path)

    old_port = os.environ.get("SINTELIS_RESIDENT_PORT")
    os.environ["SINTELIS_RESIDENT_PORT"] = "0"
    old_lock = engine.file_guard._LOCK_DIR
    extracts = []
    work_outputs = []
    real_extract = fitz.Document.extract_image
    def extract(doc, xref, *args, **kwargs):
        extracts.append(xref)
        return real_extract(doc, xref, *args, **kwargs)
    def fake_edit(src, edited, *args, **kwargs):
        edited.write_bytes(Path(src).read_bytes())
        work_outputs.append(str(edited))
        return True, ""
    try:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            engine.file_guard._LOCK_DIR = str(root / "locks")
            src = root / "PEMERIKSAAN SIMULASI 01-12-2026.pdf"
            make_pdf(src)
            with patch.object(engine, "_edit_photo", fake_edit), patch.object(fitz.Document, "extract_image", extract):
                for i in range(2):
                    before_count = len(extracts)
                    dest = root / f"out{i}.pdf"
                    status, msg = engine.process_one_pdf(src, root, dest, root / "work", "paddle_ocr")
                    assert status == "ok" and dest.is_file(), msg
                    assert len(extracts) - before_count == 2, extracts  # 2 slot, tanpa ekstraksi ganda
            assert len(extracts) == 4, extracts
            assert len(set(work_outputs)) == 4, work_outputs
    finally:
        engine.file_guard._LOCK_DIR = old_lock
        if old_port is None:
            os.environ.pop("SINTELIS_RESIDENT_PORT", None)
        else:
            os.environ["SINTELIS_RESIDENT_PORT"] = old_port


def check_ocr_cache():
    from timemark_engine import date_changer_engine as engine

    def make_pdf(path):
        with fitz.open() as doc:
            for n in range(3):
                page = doc.new_page()
                if n:
                    page.insert_text((150, 50), "FOTO DOKUMENTASI", fontsize=18)
                    page.insert_text((165, 110), "01 Desember 2026", fontsize=16)
                else:
                    page.insert_text((100, 200), "2026-12-01", fontsize=16)
                pix = page.get_pixmap(dpi=150)
                doc.delete_page(n)
                new_page = doc.new_page()
                new_page.insert_image(new_page.rect, pixmap=pix)
            doc.save(path)

    class FakeTess:
        class Output:
            DICT = "dict"
        calls = 0
        def image_to_data(self, image, output_type=None):
            FakeTess.calls += 1
            text = ["2026-12-01", "FOTO", "DOKUMENTASI", "01", "Desember", "2026"]
            return {
                "text": text,
                "left": [20] * len(text), "top": [40] * len(text),
                "width": [50] * len(text), "height": [10] * len(text),
                "block_num": [1] * len(text), "line_num": [1] * len(text),
            }

    engine._OCR_CACHE.clear()
    old = engine._init_pytesseract
    try:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "01-12-2026_uji.pdf"
            make_pdf(path)
            with patch.object(engine, "_init_pytesseract", lambda: FakeTess()):
                scan = engine.scan_pdf_date(str(path))
                assert scan["has_p1_date"] and scan["has_photo_date"], scan
                assert FakeTess.calls == 2, FakeTess.calls
                result = engine.apply_date_change(str(path), "2026-12-05")
                assert result["ok"], result
                assert FakeTess.calls == 3, FakeTess.calls
                alt = path.with_suffix(".next.pdf")
                make_pdf(alt)
                os.replace(alt, path)
                engine.scan_pdf_date(str(path))
                assert FakeTess.calls == 5, FakeTess.calls
    finally:
        engine._init_pytesseract = old
        engine._OCR_CACHE.clear()


def check_ocr_content_identity():
    """Isi berubah dengan ukuran/mtime/inode sama wajib membatalkan cache OCR."""
    from timemark_engine import date_changer_engine as engine

    def make_pdf(path, x):
        with fitz.open() as doc:
            for n in range(3):
                page = doc.new_page()
                if n:
                    page.insert_text((150, 50), "FOTO DOKUMENTASI", fontsize=18)
                    page.insert_text((165, 110), "01 Desember 2026", fontsize=16)
                else:
                    page.insert_text((x, 200), "2026-12-01", fontsize=16)
                pix = page.get_pixmap(dpi=150)
                doc.delete_page(n)
                new_page = doc.new_page()
                new_page.insert_image(new_page.rect, pixmap=pix)
            doc.save(path)

    class FakeTess:
        class Output:
            DICT = "dict"
        calls = 0
        def image_to_data(self, image, output_type=None):
            FakeTess.calls += 1
            text = ["2026-12-01", "FOTO", "DOKUMENTASI", "01", "Desember", "2026"]
            return {
                "text": text,
                "left": [20] * len(text), "top": [40] * len(text),
                "width": [50] * len(text), "height": [10] * len(text),
                "block_num": [1] * len(text), "line_num": [1] * len(text),
            }

    engine._OCR_CACHE.clear()
    old = engine._init_pytesseract
    try:
        with tempfile.TemporaryDirectory() as td:
            # 1. Ganti berkas dengan byte berbeda, ukuran & mtime sama (replace).
            path = Path(td) / "01-12-2026_UJI.pdf"
            make_pdf(path, 100)
            with patch.object(engine, "_init_pytesseract", lambda: FakeTess()):
                scan = engine.scan_pdf_date(str(path))
                assert scan["has_p1_date"] and scan["has_photo_date"], scan
                assert FakeTess.calls == 2, FakeTess.calls

                old_stat = path.stat()
                alt = path.with_suffix(".next.pdf")
                make_pdf(alt, 320)
                os.replace(alt, path)
                os.utime(path, ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns))
                assert path.stat().st_size == old_stat.st_size
                assert path.stat().st_mtime_ns == old_stat.st_mtime_ns
                scan = engine.scan_pdf_date(str(path))
                assert scan["has_p1_date"] and scan["has_photo_date"], scan
                assert FakeTess.calls == 4, FakeTess.calls
                result = engine.apply_date_change(str(path), "2026-12-05")
                assert result["ok"], result
                assert FakeTess.calls == 5, FakeTess.calls

                # 2. Tulis ulang isi di path yang sama tanpa mengganti inode.
                path = Path(td) / "01-12-2026_UJI2.pdf"
                make_pdf(path, 100)
                assert engine.scan_pdf_date(str(path))["has_photo_date"]
                assert FakeTess.calls == 7, FakeTess.calls
                old_stat = path.stat()
                alt = path.with_suffix(".next.pdf")
                make_pdf(alt, 320)
                path.write_bytes(alt.read_bytes())
                os.utime(path, ns=(old_stat.st_atime_ns, old_stat.st_mtime_ns))
                assert path.stat().st_ino == old_stat.st_ino
                assert path.stat().st_size == old_stat.st_size
                assert path.stat().st_mtime_ns == old_stat.st_mtime_ns
                assert engine.scan_pdf_date(str(path))["has_photo_date"]
                assert FakeTess.calls == 9, FakeTess.calls
                assert engine.apply_date_change(str(path), "2026-12-05")["ok"]
                assert FakeTess.calls == 10, FakeTess.calls
    finally:
        engine._init_pytesseract = old
        engine._OCR_CACHE.clear()


def check_ocr_lru_thread_safety():
    """Operasi gabungan LRU aman antar-thread dan lock tidak ditahan saat OCR."""
    import threading
    from timemark_engine import date_changer_engine as engine

    barrier = threading.Barrier(4)

    class FakeTess:
        class Output:
            DICT = "dict"
        def image_to_data(self, image, output_type=None):
            barrier.wait(timeout=10)
            return {"text": ["2026-12-01"], "left": [1], "top": [1],
                    "width": [1], "height": [1], "block_num": [1], "line_num": [1]}

    class FakePage:
        def get_pixmap(self, dpi=150, clip=None):
            return SimpleNamespace(width=4, height=4, samples=b"\x00" * 48)

    engine._OCR_CACHE.clear()
    try:
        errors = []
        def worker(i):
            try:
                engine._ocr_page_data(FakeTess(), FakePage(), i, fitz.Rect(0, 0, 10, 10),
                                      ("doc", "hash"), dpi=150)
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)
        assert not errors, errors
        class FakeTess2:
            class Output:
                DICT = "dict"
            def image_to_data(self, image, output_type=None):
                return {"text": ["2026-12-01"], "left": [1], "top": [1],
                        "width": [1], "height": [1], "block_num": [1], "line_num": [1]}
        for i in range(40):
            engine._ocr_page_data(FakeTess2(), FakePage(), i, fitz.Rect(0, 0, 10, 10),
                                  ("doc", f"hash{i}"), dpi=150)
        assert len(engine._OCR_CACHE) <= engine._OCR_CACHE_MAX
    finally:
        engine._OCR_CACHE.clear()


if __name__ == "__main__":
    check_tree_no_scan_probe()
    check_inspection_one_extract_per_slot()
    check_ocr_cache()
    check_ocr_content_identity()
    check_ocr_lru_thread_safety()
    print("PASS tasks 4-6 regression")
