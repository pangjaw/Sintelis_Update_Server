"""Uji revisi Task 1/3: alias 8.3 lintas proses, Step 5 merge, dan injeksi batas final.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_revision_alias_and_merge.py`.
Fixture sintetis di LOCALAPPDATA terisolasi; tidak menyentuh data produksi.
"""

import atexit
import base64
import ctypes
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "timemark_engine"
for _p in (str(ROOT), str(ENGINE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Isolasi penuh sebelum import desktop (APP_DATA_DIR & _init_persistent_storage).
_TEMP_ROOT = Path(tempfile.mkdtemp(prefix="sintelis_revision_test_"))
os.environ["LOCALAPPDATA"] = str(_TEMP_ROOT / "LocalAppData")
os.makedirs(os.environ["LOCALAPPDATA"], exist_ok=True)
atexit.register(lambda: shutil.rmtree(_TEMP_ROOT, ignore_errors=True))

import fitz
from PIL import Image
import run_desktop_webview as desktop
from timemark_engine import date_changer_engine, file_guard, merge_pdf_foto, process_inspection_pdf

atexit.unregister(desktop._cleanup_on_exit)

CHILD = r'''
import sys
sys.path.insert(0, sys.argv[1])
from timemark_engine import file_guard
with file_guard.claim(sys.argv[2], "child") as acquired:
    print("ACQUIRED" if acquired else "BUSY", flush=True)
    if sys.stdin.readline().strip() != "release":
        raise RuntimeError("batal tanpa pelepasan")
    print("RELEASED", flush=True)
'''


def spawn_holder(path):
    proc = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-c", CHILD, str(ROOT), str(path)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8",
    )
    line = proc.stdout.readline().strip()
    assert line == "ACQUIRED", (line, proc.stderr.read())
    return proc


def release_holder(proc):
    try:
        proc.stdin.write("release\n")
        proc.stdin.flush()
        assert proc.stdout.readline().strip() == "RELEASED"
        assert proc.wait(timeout=10) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)


def short_path(path: Path) -> str:
    if os.name != "nt":
        return str(path)
    buf = ctypes.create_unicode_buffer(1024)
    written = ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, len(buf))
    return buf.value if 0 < written < len(buf) else str(path)


def no_temp_left(folder: Path, pattern: str = "*_tmp_*"):
    left = [p.name for p in folder.rglob(pattern) if p.exists()]
    assert not left, f"temporary tidak dibersihkan: {left}"


def make_pdf(path: Path, text: str = "01-12-2026 UJI 01 BOO"):
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()


def make_photos(photos_dir: Path, identifier: str):
    folder = photos_dir / "Tim_1" / "BTP JAK" / "CATUDAYA" / identifier
    folder.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (16, 16), (200, 180, 160))
    for name in ("0", "50", "100"):
        img.save(folder / f"{name}.jpg")


def check_alias_two_processes():
    folder = _TEMP_ROOT / "Folder Panjang Untuk Uji Alias 8.3"
    folder.mkdir(parents=True, exist_ok=True)
    long_file = folder / "nama_panjang_untuk_uji.txt"
    long_file.write_bytes(b"isi asli")
    short_file = short_path(long_file)
    other = folder / "path_lain.txt"
    other.write_bytes(b"lain")
    assert os.path.isfile(short_file)
    assert file_guard.path_key(short_file) == file_guard.path_key(str(long_file)), (
        short_file, str(long_file)
    )
    assert date_changer_engine._path_key(short_file) == date_changer_engine._path_key(str(long_file))
    assert short_file != str(long_file), "alias 8.3 tidak tersedia pada volume ini"

    # Dua proses nyata: pemegang memakai alias pendek, pemanggil memakai path panjang.
    holder = spawn_holder(short_file)
    try:
        with file_guard.claim(str(long_file), "parent") as acquired:
            assert not acquired, "alias pendek dan panjang harus berbagi klaim lintas proses"
        with file_guard.claim(str(other), "parent-other") as acquired:
            assert acquired, "path lain tidak boleh terhalang klaim alias"
    finally:
        release_holder(holder)

    holder = spawn_holder(str(long_file))
    try:
        with file_guard.claim(short_file, "parent") as acquired:
            assert not acquired, "klaim path panjang harus menutup alias pendek"
    finally:
        release_holder(holder)

    # Endpoint save-file dengan klaim alias pada nama tujuan.
    dest = folder / "Target Panjang Untuk Uji.pdf"
    dest.write_bytes(b"%PDF-1.4 asli")
    holder = spawn_holder(short_path(dest))
    try:
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), desktop.ApiHandler) as server, \
                patch.object(desktop, "_log"):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}"
            post = lambda mode: urlopen(Request(f"{base}/api/save-file", data=json.dumps({
                "filename": dest.name, "relativePath": dest.name, "folder": str(folder),
                "conflictMode": mode, "data": base64.b64encode(b"%PDF-1.4 baru").decode("ascii"),
            }).encode("utf-8")), timeout=20)
            try:
                post("overwrite")
                raise AssertionError("overwrite harus menolak tujuan yang sedang diklaim")
            except HTTPError as err:
                assert err.code == 409, err
            # skip saat alias sibuk mengembalikan skipped, BUKAN 409 busy.
            with post("skip") as resp:
                body = json.load(resp)
                assert resp.status == 200 and body["status"] == "skipped", body
            assert dest.read_bytes() == b"%PDF-1.4 asli"
            with post("rename") as resp:
                body = json.load(resp)
                assert body["status"] == "saved" and body["path"].endswith("Target Panjang Untuk Uji (2).pdf"), body
            assert (folder / "Target Panjang Untuk Uji (2).pdf").read_bytes() == b"%PDF-1.4 baru"
            assert dest.read_bytes() == b"%PDF-1.4 asli"
            server.shutdown()
    finally:
        release_holder(holder)

    # Preflight memandang alias sumber/tujuan sebagai berkas yang sama,
    # tanpa mengganti path asli yang dipakai UI.
    src_a = folder / "01-12-2026_A.pdf"
    make_pdf(src_a)
    dup = date_changer_engine.preflight_date_changes([
        {"path": short_path(src_a), "new_date": "02-12-2026"},
        {"path": str(src_a), "new_date": "02-12-2026"},
    ])
    assert len(dup) == 2 and all(not e["ok"] for e in dup), dup
    assert dup[0]["path"] == os.path.normpath(short_path(src_a)), dup[0]["path"]
    assert dup[1]["path"] == os.path.normpath(str(src_a)), dup[1]["path"]
    assert date_changer_engine._path_key(dup[0]["path"]) == \
        date_changer_engine._path_key(dup[1]["path"])


def check_merge_step5_guard():
    folder = _TEMP_ROOT / "Step5 Merge"
    folder.mkdir(parents=True, exist_ok=True)
    src_pdf = folder / "01-12-2026_UJI.pdf"
    make_pdf(src_pdf)
    photos = folder / "foto"
    make_photos(photos, "UJI 01 BOO")
    output = folder / "hasil"
    out_pdf = output / "Tim_1" / "BTP JAK" / "CATUDAYA" / src_pdf.name
    schedule = {src_pdf.name: {"identifier": "UJI 01 BOO", "category": "CATUDAYA", "btp": "BTP JAK", "tim": 1}}

    def run_merge():
        with patch.object(merge_pdf_foto, "load_checklist_config", lambda *a, **k: {}), \
             patch.object(merge_pdf_foto, "detect_category_from_filename", lambda *a, **k: "CATUDAYA"):
            old_excluded, old_map = merge_pdf_foto._EXCLUDED, merge_pdf_foto.ASSET_LOCATION_MAP
            merge_pdf_foto._EXCLUDED, merge_pdf_foto.ASSET_LOCATION_MAP = set(), {}
            try:
                return merge_pdf_foto.process_pdf(
                    src_pdf, photos, output, schedule_map=schedule, log_fn=lambda _m: None
                )
            finally:
                merge_pdf_foto._EXCLUDED, merge_pdf_foto.ASSET_LOCATION_MAP = old_excluded, old_map

    with patch.dict(os.environ, {"OVERWRITE": "0"}):
        assert run_merge() == "ok", "OVERWRITE=0 pertama harus berhasil"
        first_bytes = out_pdf.read_bytes()
        assert first_bytes.startswith(b"%PDF")
        no_temp_left(output)
        assert run_merge().startswith("skipped:"), "OVERWRITE=0 tidak boleh menimpa keluaran ada"
        assert out_pdf.read_bytes() == first_bytes
        no_temp_left(output)

        # Klaim aktif (alias pendek/path panjang) menahan Step 5 sampai dilepas.
        holder = spawn_holder(short_path(out_pdf))
        try:
            res = run_merge()
            assert res.startswith("skipped:") and "pekerjaan lain" in res, res
            assert out_pdf.read_bytes() == first_bytes
            no_temp_left(output)
        finally:
            release_holder(holder)
        assert run_merge() == "ok" or run_merge().startswith("skipped:")
        # Setelah klaim dilepas, OVERWRITE=0 tetap menjaga isi pertama.
        assert out_pdf.read_bytes() == first_bytes

    # Overwrite sah: ubah isi sumber agar keluaran berbeda, lalu timpa atomik.
    make_pdf(src_pdf, "05-12-2026 UJI 01 BOO LAIN")
    with patch.dict(os.environ, {"OVERWRITE": "1"}):
        assert run_merge() == "ok"
    assert out_pdf.read_bytes() != first_bytes
    assert out_pdf.read_bytes().startswith(b"%PDF")
    no_temp_left(output)
    with file_guard.claim(str(out_pdf), "parent") as acquired:
        assert acquired, "klaim Step 5 harus dilepas setelah selesai"


MARKER = b"MUNCUL DI BATAS AKHIR"


def inject_atomic(target: Path):
    """Suntik tujuan tepat sebelum primitif atomik final (os.rename / os.link)."""
    key = file_guard.path_key(str(target))
    real_rename, real_link = os.rename, os.link
    fired = []

    def maybe_create(dst):
        if not fired and file_guard.path_key(str(dst)) == key:
            fired.append(True)
            target.write_bytes(MARKER)

    def guarded_rename(src, dst):
        maybe_create(dst)
        return real_rename(src, dst)

    def guarded_link(src, dst, *a, **k):
        maybe_create(dst)
        return real_link(src, dst, *a, **k)

    return (
        patch.object(os, "rename", guarded_rename),
        patch.object(os, "link", guarded_link),
        fired,
    )


def check_final_boundary_injections():
    from contextlib import ExitStack

    folder = _TEMP_ROOT / "Injeksi Batas Final"
    folder.mkdir(parents=True, exist_ok=True)

    # 1) _write_unique_bytes: injeksi penanda pada nama final tepat sebelum
    # publikasi atomik; kandidat "(2)" dipilih, nama pertama tetap penanda.
    unique_file = folder / "unik.pdf"
    p1, p2, fired = inject_atomic(unique_file)
    with ExitStack() as stack:
        stack.enter_context(p1)
        stack.enter_context(p2)
        fn, path = desktop._write_unique_bytes(str(folder), "unik.pdf", b"BARU")
    assert fired and fn == "unik (2).pdf" and Path(path).read_bytes() == b"BARU", (fn, path)
    assert unique_file.read_bytes() == MARKER
    assert not list(folder.glob(".sintelis_save_*.tmp")), "temp save-file tidak dibersihkan"
    assert not list(folder.glob(".sintelis_unique_*")), "temp unik tidak dibersihkan"

    # 2) _write_claimed_file lewat /api/save-file (rename & skip).
    first_dest = folder / "batas.pdf"
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), desktop.ApiHandler) as server, \
            patch.object(desktop, "_log"):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        payload = lambda mode: json.dumps({
            "filename": "batas.pdf", "relativePath": "batas.pdf", "folder": str(folder),
            "conflictMode": mode, "data": base64.b64encode(b"BARU").decode("ascii"),
        }).encode("utf-8")
        post = lambda mode: urlopen(Request(f"{base}/api/save-file", data=payload(mode)), timeout=20)
        p1, p2, fired = inject_atomic(first_dest)
        with ExitStack() as stack:
            stack.enter_context(p1)
            stack.enter_context(p2)
            with post("rename") as resp:
                body = json.load(resp)
                assert body["status"] == "saved" and body["path"].endswith("batas (2).pdf"), body
        assert fired
        assert (folder / "batas (2).pdf").read_bytes() == b"BARU"
        assert first_dest.read_bytes() == MARKER
        with post("skip") as resp:
            body = json.load(resp)
            assert body["status"] == "skipped", body
        assert first_dest.read_bytes() == MARKER
        assert not list(folder.glob(".sintelis_save_*.tmp")), "temp save-file tidak dibersihkan"
        server.shutdown()

    # 3) process_inspection_pdf._publish_pdf: tujuan muncul saat publikasi.
    src = folder / "01-12-2026_INSPEKSI.pdf"
    make_pdf(src)
    dest = folder / "01-12-2026_INSPEKSI_merged.pdf"
    p1, p2, fired = inject_atomic(dest)
    with ExitStack() as stack:
        stack.enter_context(p1)
        stack.enter_context(p2)
        ok, err = process_inspection_pdf._publish_pdf(src, dest, [])
    assert fired and not ok and err, (ok, err)
    assert dest.read_bytes() == MARKER
    assert not list(folder.glob("*.tmp.pdf")), "temp inspeksi tidak dibersihkan"

    # 4) date_changer_engine.apply_date_change: tujuan muncul saat publikasi.
    src2 = folder / "01-12-2026_TGL.pdf"
    make_pdf(src2)
    dst2 = folder / "02-12-2026_TGL.pdf"
    p1, p2, fired = inject_atomic(dst2)
    with ExitStack() as stack:
        stack.enter_context(p1)
        stack.enter_context(p2)
        res = date_changer_engine.apply_date_change(str(src2), "02-12-2026")
    assert fired and not res["ok"] and res["conflict"] and "muncul" in res["reason"], res
    assert dst2.read_bytes() == MARKER
    assert os.path.isfile(src2), "sumber tidak boleh hilang saat bentrok batas akhir"
    assert not list(folder.glob("_temp_dt_*")), "temp date-changer tidak dibersihkan"


if __name__ == "__main__":
    check_alias_two_processes()
    check_merge_step5_guard()
    check_final_boundary_injections()
    print("Lulus: alias 8.3 dua proses, Step 5 merge OVERWRITE/klaim/temp, injeksi batas final 4 jalur.")
