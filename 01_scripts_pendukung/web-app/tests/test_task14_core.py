"""Uji permanen Regresi akhir Core (Task 14): engine, handler, dan UI sintetis.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task14_core.py`.
Memakai PDF sintetis di folder sementara; tidak menyentuh data/backup produksi.
"""

import ast
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import fitz
from playwright.sync_api import expect, sync_playwright

APP = (Path(__file__).resolve().parents[1]).resolve()
sys.path.insert(0, str(APP))
from timemark_engine import correct_serat_optik_cores as core
from timemark_engine import file_guard

DIST = (APP / "dist").resolve()
assert (DIST / "index.html").is_file(), "jalankan build Vite terlebih dahulu"


def make_pdf(path, current="12", asset="OTB 1 ER CILEBUT", extra=""):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((40, 80), asset)
        page.insert_text((400, 300), "Jumlah Core")
        page.insert_text((535, 300), current)
        if extra:
            page.insert_text((40, 120), extra)
        doc.save(str(path))
    return path


def run_main(argv, backup_dir, flaky_backup=False, fixed_dt=False):
    buf = io.StringIO()
    with ExitStack() as stack:
        stack.enter_context(patch.object(sys, "argv", ["correct_serat_optik_cores.py"] + list(argv)))
        stack.enter_context(patch.object(core, "BACKUP_DIR", Path(backup_dir)))
        stack.enter_context(patch.object(core, "ensure_font", lambda: None))
        stack.enter_context(patch.object(sys, "stdout", buf))
        if flaky_backup:
            orig = core.shutil.copyfileobj

            def flaky(src, dst, *a, **kw):
                name = os.path.basename(getattr(src, "name", "") or "")
                if "gagal" in name.lower():
                    raise OSError("disk cadangan penuh")
                return orig(src, dst, *a, **kw)

            stack.enter_context(patch.object(core.shutil, "copyfileobj", side_effect=flaky))
        if fixed_dt:
            class FixedDT:
                @staticmethod
                def now():
                    return SimpleNamespace(strftime=lambda fmt: "20260101_000000")

            stack.enter_context(patch.object(core, "datetime", FixedDT))
        core.main()
    return json.loads(buf.getvalue())


def write_manifest(path, folder, files):
    Path(path).write_text(json.dumps({"folder": str(folder), "files": files}), encoding="utf-8")
    return path


def make_scan_manifest(folder, manifest_path, exclude_new=True):
    items = core.scan_folder(Path(folder))
    files = [{"path": it["file"], "size": it["size"], "mtime_ns": it["mtime_ns"]} for it in items]
    write_manifest(manifest_path, folder, files)
    return items, files


def test_engine_confirmed_apply_partial_changed_locked_new_backup():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        folder = root / "folder"
        backup_dir = root / "backups"
        ok1 = make_pdf(folder / "OTB 1 ER CILEBUT.pdf", current="12")
        gagal = make_pdf(folder / "OTB gagal CILEBUT.pdf", current="12")
        changed = make_pdf(folder / "OTB changed.pdf", current="12")
        locked = make_pdf(folder / "OTB locked.pdf", current="12")
        backup_old = make_pdf(folder / "backups" / "OTB 9 ER CILEBUT.pdf", current="12")

        items, conf = make_scan_manifest(folder, root / "manifest.json")
        names = {it["filename"] for it in items}
        assert names == {"OTB 1 ER CILEBUT.pdf", "OTB gagal CILEBUT.pdf", "OTB changed.pdf", "OTB locked.pdf"}, names
        assert all("size" in it and "mtime_ns" in it for it in items)
        assert "OTB 9 ER CILEBUT.pdf" not in names, "backup tidak boleh ikut hasil pindai"

        new_file = make_pdf(folder / "OTB 1 ER BOGOR.pdf", current="12")
        new_before = new_file.read_bytes()
        changed_before = changed.read_bytes()
        locked_before = locked.read_bytes()
        old_backup_before = backup_old.read_bytes()
        gagal_before = gagal.read_bytes()

        # Ubah mtime berkas yang dipindai supaya terdeteksi berubah.
        st = changed.stat()
        os.utime(changed, ns=(st.st_atime_ns, st.st_mtime_ns + 50_000_000))

        with ExitStack() as stack:
            guard = stack.enter_context(file_guard.claim(str(locked)))
            assert guard
            result = run_main(
                ["--confirmed", str(root / "manifest.json"), "--apply", "--json"],
                backup_dir, flaky_backup=True,
            )

        by_name = {it["filename"]: it for it in result}
        assert set(by_name) == {"OTB 1 ER CILEBUT.pdf", "OTB gagal CILEBUT.pdf", "OTB changed.pdf", "OTB locked.pdf"}
        assert by_name["OTB 1 ER CILEBUT.pdf"]["applied"] is True
        assert core.get_core_info(ok1)["current_core"] == "48"
        assert by_name["OTB gagal CILEBUT.pdf"]["applied"] is False
        assert "cadangan" in by_name["OTB gagal CILEBUT.pdf"]["error"].lower()
        assert gagal.read_bytes() == gagal_before and core.get_core_info(gagal)["current_core"] == "12"
        assert by_name["OTB changed.pdf"]["applied"] is False
        assert "berubah" in by_name["OTB changed.pdf"]["error"].lower()
        assert changed.read_bytes() == changed_before
        assert by_name["OTB locked.pdf"]["applied"] is False
        assert "pekerjaan lain" in by_name["OTB locked.pdf"]["error"].lower()
        assert locked.read_bytes() == locked_before
        # Berkas baru dan backup tidak disentuh.
        assert new_file.read_bytes() == new_before and core.get_core_info(new_file)["current_core"] == "12"
        assert backup_old.read_bytes() == old_backup_before
        assert core.get_core_info(backup_old)["current_core"] == "12"
        # Cadangan unik dibuat untuk berkas sukses; tidak ada temp tersisa.
        backups = list(backup_dir.rglob("*.pdf"))
        assert len(backups) == 1 and backups[0].name == "OTB 1 ER CILEBUT.pdf", backups
        assert list(folder.glob(".?*.sintelis_core_*")) == []
        # Kunci dilepas, percobaan ulang berkas sama berhasil.
        ok, msg = core.apply_core_correction(
            locked, make_backup=False, expected_identity=core.file_identity(locked),
        )
        assert ok and core.get_core_info(locked)["current_core"] == "24", msg
    print("test_task14_core engine partial/changed/locked/new/backup: PASS")


def test_engine_confirmed_identity_19digit_and_change_before_claim():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        folder = root / "folder"
        backup_dir = root / "backups"
        p = make_pdf(folder / "OTB 1 ER CILEBUT.pdf", current="12")
        # Waktu 19 digit dengan digit satuan 100 ns yang akan dibulatkan oleh Number JS.
        os.utime(p, ns=(1797999900000000100, 1797999900000000100))
        identity = core.file_identity(p)
        assert isinstance(identity["mtime_ns"], str) and len(identity["mtime_ns"]) == 19, identity
        assert identity["mtime_ns"] == str(p.stat().st_mtime_ns), identity
        entries, err = core.normalize_confirmed_entries(folder, [{"path": str(p), **identity}])
        assert not err and entries[0]["mtime_ns"] == identity["mtime_ns"], (err, entries, identity)
        assert core._identity_matches(p, entries[0])

        # File berubah di sela pemeriksaan awal dan pemindaian ulang (sebelum klaim).
        _items, _files = make_scan_manifest(folder, root / "manifest1.json")
        before_bytes = p.read_bytes()
        mutated = {"done": False}
        orig_info = core.get_core_info

        def scan_after_change(path):
            if Path(path) == p and not mutated["done"]:
                mutated["done"] = True
                st = p.stat()
                os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 1000))
            return orig_info(path)

        with patch.object(core, "get_core_info", side_effect=scan_after_change):
            result = run_main(["--confirmed", str(root / "manifest1.json"), "--apply", "--json"], backup_dir)
        assert mutated["done"] is True
        assert result[0]["applied"] is False and "berubah" in result[0]["error"].lower(), result
        assert p.read_bytes() == before_bytes and core.get_core_info(p)["current_core"] == "12"
        assert list(backup_dir.rglob("*.pdf")) == []

        # File berubah tepat saat klaim diperoleh (sebelum pemeriksaan dalam kunci).
        _items, _files = make_scan_manifest(folder, root / "manifest2.json")
        after_change = core.file_identity(p)
        orig_claim = file_guard.claim

        @contextmanager
        def claim_then_change(key, *a, **kw):
            with orig_claim(key, *a, **kw) as claimed:
                if claimed:
                    st = p.stat()
                    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 5000))
                yield claimed

        with patch.object(core.file_guard, "claim", side_effect=claim_then_change):
            ok, msg = core.apply_core_correction(p, make_backup=False, expected_identity=after_change)
        assert ok is False and "berubah" in msg.lower(), msg
        assert p.read_bytes() == before_bytes and core.get_core_info(p)["current_core"] == "12"
    print("test_task14_core 19-digit identity & change before/during claim: PASS")


def test_engine_unique_backup_and_failure_cleanup():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        backup_dir = root / "backups"
        d1, d2 = root / "d1", root / "d2"
        name = "OTB 1 ER CILEBUT.pdf"
        f1 = make_pdf(d1 / name, current="12", extra="SATU")
        f2 = make_pdf(d2 / name, current="12", extra="DUA")
        orig1, orig2 = f1.read_bytes(), f2.read_bytes()
        existing = backup_dir / "serat_optik_cores_20260101_000000" / name
        existing.parent.mkdir(parents=True, exist_ok=True)
        existing.write_bytes(b"MARKER-BACKUP-LAMA")
        with patch.object(core, "BACKUP_DIR", backup_dir), patch.object(core, "ensure_font", lambda: None):
            with ExitStack() as stack:
                class FixedDT:
                    @staticmethod
                    def now():
                        return SimpleNamespace(strftime=lambda fmt: "20260101_000000")

                stack.enter_context(patch.object(core, "datetime", FixedDT))
                ok, msg = core.apply_core_correction(f1, make_backup=True, expected_identity=core.file_identity(f1))
                assert ok, msg
            ok, msg = core.apply_core_correction(f2, make_backup=True, expected_identity=core.file_identity(f2))
            assert ok, msg
        backup_files = list(backup_dir.rglob("*.pdf"))
        assert existing.read_bytes() == b"MARKER-BACKUP-LAMA", "backup lama tertimpa"
        assert len(backup_files) == 3, backup_files
        contents = {p.read_bytes() for p in backup_files if p != existing}
        assert orig1 in contents and orig2 in contents, "isi backup unik tidak lengkap"

        # Gagal tulis/publikasi membersihkan temp dan tidak mengubah sumber.
        f3 = make_pdf(root / "d3" / name, current="12")
        before = f3.read_bytes()
        with ExitStack() as stack:
            stack.enter_context(patch.object(core, "BACKUP_DIR", backup_dir))
            stack.enter_context(patch.object(core, "ensure_font", lambda: None))
            stack.enter_context(patch.object(core.os, "replace", side_effect=OSError("gagal publish")))
            ok, msg = core.apply_core_correction(f3, make_backup=True, expected_identity=core.file_identity(f3))
        assert ok is False and "Error" in msg, msg
        assert f3.read_bytes() == before
        assert list((root / "d3").glob(".?*.sintelis_core_*")) == [], "temp tidak dibersihkan"
        dirs_before = sorted(p.name for p in backup_dir.iterdir())
        with patch.object(core, "BACKUP_DIR", backup_dir), patch.object(core, "ensure_font", lambda: None):
            with patch.object(core.shutil, "copyfileobj", side_effect=OSError("backup gagal")):
                ok, msg = core.apply_core_correction(f3, make_backup=True, expected_identity=core.file_identity(f3))
        assert ok is False and "cadangan" in msg.lower(), msg
        assert f3.read_bytes() == before
        assert sorted(p.name for p in backup_dir.iterdir()) == dirs_before, "sisa folder/berkas cadangan gagal tidak dibersihkan"
    print("test_task14_core unique backup & failure cleanup: PASS")


def test_engine_backup_directory_collision_preserves_old_backup():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        backup_dir = root / "backups"
        src = make_pdf(root / "source" / "OTB 1 ER CILEBUT.pdf", current="12")
        src_before = src.read_bytes()
        collision = backup_dir / "serat_optik_cores_20260101_000000_111111111111"
        collision.mkdir(parents=True)
        marker = collision / "backup lama.pdf"
        marker.write_bytes(b"MARKER-BACKUP-LAMA")

        class FixedDT:
            @staticmethod
            def now():
                return SimpleNamespace(strftime=lambda fmt: "20260101_000000")

        with ExitStack() as stack:
            stack.enter_context(patch.object(core, "BACKUP_DIR", backup_dir))
            stack.enter_context(patch.object(core, "ensure_font", lambda: None))
            stack.enter_context(patch.object(core, "datetime", FixedDT))
            stack.enter_context(patch.object(core.uuid, "uuid4", return_value=SimpleNamespace(hex="1" * 32)))
            ok, msg = core.apply_core_correction(src, make_backup=True, expected_identity=core.file_identity(src))

        assert ok is False and "cadangan" in msg.lower(), (ok, msg)
        assert collision.is_dir(), "direktori cadangan lama ikut terhapus saat mkdir bentrok"
        assert marker.is_file() and marker.read_bytes() == b"MARKER-BACKUP-LAMA", "cadangan lama tertimpa/terhapus"
        assert src.read_bytes() == src_before and core.get_core_info(src)["current_core"] == "12"
        assert list(backup_dir.iterdir()) == [collision], "tidak boleh ada folder/berkas cadangan baru"
    print("test_task14_core backup directory collision: PASS")


def test_engine_cli_compatibility_and_validation():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        folder = root / "folder"
        backup_dir = root / "backups"
        p = make_pdf(folder / "OTB 1 ER CILEBUT.pdf", current="12")
        single = make_pdf(root / "single" / "OTB 1 ER CILEBUT.pdf", current="12")
        outside = make_pdf(root / "outside" / "OTB 1 ER CILEBUT.pdf", current="12")
        backup_pdf = make_pdf(folder / "backups" / "OTB 1 ER CILEBUT.pdf", current="12")
        non_serat = make_pdf(folder / "biasa.pdf", current="12", asset="DOKUMEN")

        scan = run_main(["--file", str(single), "--scan", "--json"], backup_dir)
        assert len(scan) == 1 and scan[0]["needs_correction"] is True
        assert core.get_core_info(single)["current_core"] == "12", "scan tidak boleh menulis"
        applied = run_main(["--file", str(single), "--apply", "--no-backup", "--json"], backup_dir)
        assert applied[0]["applied"] is True and core.get_core_info(single)["current_core"] == "48"
        legacy = run_main(["--folders", str(folder), "--apply", "--json"], backup_dir)
        by_name = {it["filename"]: it for it in legacy}
        assert by_name["OTB 1 ER CILEBUT.pdf"]["applied"] is True
        assert core.get_core_info(p)["current_core"] == "48"
        assert core.get_core_info(backup_pdf)["current_core"] == "12", "CLI folder tidak boleh memproses backup"
        assert core.get_core_info(non_serat)["current_core"] == "12"

        valid = [{"path": str(p), **core.file_identity(p)}]
        assert isinstance(valid[0]["mtime_ns"], str) and re.fullmatch(r"[0-9]{19}", valid[0]["mtime_ns"])
        files, err = core.normalize_confirmed_entries(folder, valid)
        assert not err and files and files[0]["path"].lower() == str(p).lower()
        assert files[0]["mtime_ns"] == valid[0]["mtime_ns"] and files[0]["size"] == valid[0]["size"]
        assert core._identity_matches(p, valid[0])
        assert core._identity_matches(p, dict(valid[0], mtime_ns=int(valid[0]["mtime_ns"])))
        for entries in (
            [],
            [str(outside)],
            [str(backup_pdf)],
            [str(non_serat)],
            [str(root / "folder" / "x.txt")],
            [str(p)],
            [{"path": str(p)}],
            [{"size": p.stat().st_size}],
            [{"mtime_ns": valid[0]["mtime_ns"]}],
            [{"path": str(p), "size": True, "mtime_ns": valid[0]["mtime_ns"]}],
            [{"path": str(p), "size": p.stat().st_size, "mtime_ns": True}],
            [{"path": str(p), "size": p.stat().st_size, "mtime_ns": ""}],
            [{"path": str(p), "size": p.stat().st_size, "mtime_ns": "1797999900000000.1"}],
            [{"path": str(p), "size": p.stat().st_size, "mtime_ns": -1}],
            [{"path": str(p), "size": -1, "mtime_ns": valid[0]["mtime_ns"]}],
            [{"path": "bad"}],
        ):
            _, err = core.normalize_confirmed_entries(folder, entries)
            assert err, f"entri tidak valid harus ditolak: {entries}"
        assert not core._identity_matches(p, {})
        assert not core._identity_matches(p, {"size": p.stat().st_size})
        assert not core._identity_matches(p, {"size": True, "mtime_ns": valid[0]["mtime_ns"]})
        assert not core._identity_matches(p, {"size": p.stat().st_size, "mtime_ns": "rusak"})
    print("test_task14_core CLI compatibility & validation: PASS")


class FakeHandler:
    def __init__(self, payload):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.headers = {"Content-Length": str(len(raw))}
        self.rfile = io.BytesIO(raw)
        self.response = None

    def _json(self, obj, status=200):
        self.response = (obj, status)


def load_core_handler():
    source = (APP / "run_desktop_webview.py").read_text(encoding="utf-8-sig")
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == "_handle_timemark_koreksi_serat_optik":
                    ns = {
                        "json": json, "os": os, "re": re, "subprocess": subprocess,
                        "tempfile": tempfile, "_log": lambda *a, **k: None,
                        "BASE_DIR": str(APP),
                        "make_script_cmd": lambda name, args: ["python", name] + list(args),
                    }
                    exec(compile(ast.Module(body=[item], type_ignores=[]), "desktop", "exec"), ns)
                    return ns["_handle_timemark_koreksi_serat_optik"]
    raise AssertionError("handler koreksi core tidak ditemukan")


def test_handler_strict_apply_and_confirmed_manifest():
    handler = load_core_handler()
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        folder = root / "folder"
        good = make_pdf(folder / "OTB 1 ER CILEBUT.pdf", current="12")
        outside = make_pdf(root / "luar" / "OTB 1 ER CILEBUT.pdf", current="12")
        backup_pdf = make_pdf(folder / "backups" / "OTB 1 ER CILEBUT.pdf", current="12")
        fake_items = [{"filename": good.name, "file": str(good), "needs_correction": True}]

        def run(payload, returncode=0, stdout=None, side_effect=None):
            h = FakeHandler(payload)
            calls = []
            capture = {}

            def fake_run(cmd, **kwargs):
                calls.append(cmd)
                if side_effect:
                    side_effect(cmd, capture)
                out = stdout if stdout is not None else json.dumps(fake_items)
                return SimpleNamespace(returncode=returncode, stdout=out, stderr="rincian galat" if returncode else "")

            with patch.object(subprocess, "run", side_effect=fake_run):
                handler(h)
            return h.response, calls, capture

        os.utime(good, ns=(1797999900000000100, 1797999900000000100))
        good_identity = core.file_identity(good)
        assert len(good_identity["mtime_ns"]) == 19

        # apply bukan JSON true ketat: string "false" hanya pindai, tanpa --apply.
        (obj, status), calls, _ = run({"folder": str(folder), "apply": "false"})
        assert status == 200 and obj["ok"] is True
        assert calls and "--apply" not in calls[0] and "--confirmed" not in calls[0], calls

        # apply true tanpa daftar konfirmasi: 400, tidak memanggil proses/tulis.
        for payload in (
            {"folder": str(folder), "apply": True},
            {"folder": str(folder), "apply": True, "confirmed": []},
            {"folder": str(folder), "apply": True, "confirmed": [{"path": str(outside)}]},
            {"folder": str(folder), "apply": True, "confirmed": [{"path": str(backup_pdf)}]},
            {"folder": str(folder), "apply": True, "confirmed": [{"path": str(good)}]},
            {"folder": str(folder), "apply": True, "confirmed": [{"path": str(good), "size": good_identity["size"]}]},
            {"folder": str(folder), "apply": True, "confirmed": [{"path": str(good), "mtime_ns": good_identity["mtime_ns"]}]},
            {"folder": str(folder), "apply": True, "confirmed": [{"path": str(good), "size": True, "mtime_ns": good_identity["mtime_ns"]}]},
            {"folder": str(folder), "apply": True, "confirmed": [{"path": str(good), "size": good_identity["size"], "mtime_ns": True}]},
            {"folder": str(folder), "apply": True, "confirmed": [str(good)]},
        ):
            (obj, status), calls, _ = run(payload)
            assert status == 400 and obj["ok"] is False and not calls, (payload, obj, calls)

        # apply true dengan daftar terkonfirmasi: manifest unik dibuat lalu dihapus.
        def inspect_manifest(cmd, capture):
            idx = cmd.index("--confirmed")
            mpath = Path(cmd[idx + 1])
            capture["manifest_path"] = mpath
            capture["manifest"] = json.loads(mpath.read_text(encoding="utf-8"))

        payload = {
            "folder": str(folder), "apply": True,
            "confirmed": [{"path": str(good), **good_identity}],
        }
        (obj, status), calls, capture = run(payload, side_effect=inspect_manifest)
        assert status == 200 and obj["ok"] is True
        assert "--apply" in calls[0] and "--confirmed" in calls[0], calls[0]
        manifest = capture["manifest"]
        assert os.path.normcase(manifest["folder"]) == os.path.normcase(str(folder))
        assert len(manifest["files"]) == 1 and manifest["files"][0]["mtime_ns"] == good_identity["mtime_ns"]
        assert manifest["files"][0]["size"] == good_identity["size"]
        assert not capture["manifest_path"].exists(), "manifest temp tidak dibersihkan"

        # Proses gagal atau keluaran rusak harus ok:false.
        (obj, status), _, _ = run({"folder": str(folder), "apply": False}, returncode=1)
        assert status == 500 and obj["ok"] is False and "rincian galat" in obj["error"]
        (obj, status), _, _ = run({"folder": str(folder), "apply": False}, stdout="bukan json")
        assert status == 500 and obj["ok"] is False
        (obj, status), _, _ = run(b"not-json")
        assert status == 400 and obj["ok"] is False
    print("test_task14_core handler strict apply & manifest: PASS")


def test_ui_scan_scope_confirm_cancel_and_partial():
    state = {"calls": [], "dialogs": [], "errors": []}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport=dict(width=1366, height=768), service_workers="block")
            page.set_default_timeout(12000)
            page.on("pageerror", lambda exc: state["errors"].append(str(exc)))

            state["accept"] = False

            def on_dialog(d):
                state["dialogs"].append(d.message)
                if state["accept"]:
                    d.accept()
                else:
                    d.dismiss()

            page.on("dialog", on_dialog)
            mode = {"value": "scan", "folder": r"C:\Fixture\CoreA"}

            def handler(route):
                req = route.request
                from urllib.parse import unquote, urlparse
                path = unquote(urlparse(req.url).path)
                if "/api/" not in path:
                    file = (DIST / (path.strip("/") or "index.html")).resolve()
                    if file.is_relative_to(DIST) and file.is_file():
                        return route.fulfill(path=file)
                    return route.abort()
                api = path.split("/api/")[-1]
                if api == "timemark/koreksi-serat-optik":
                    payload = req.post_data_json or {}
                    state["calls"].append(payload)
                    if payload.get("apply") is True:
                        items = [
                            dict(filename="A.pdf", file=payload["folder"] + r"\A.pdf", tipe="OTB", current_core="48", target_core="48",
                                 needs_correction=False, applied=True, message="Berhasil mengoreksi 1 kolom"),
                            dict(filename="B.pdf", file=payload["folder"] + r"\B.pdf", tipe="OTB", current_core="12", target_core="48",
                                 needs_correction=True, applied=False, error="Berkas sedang diproses pekerjaan lain", message="Berkas sedang diproses pekerjaan lain"),
                        ]
                        return route.fulfill(json=dict(ok=True, items=items))
                    if mode["value"] == "error":
                        return route.fulfill(status=500, json=dict(ok=False, error="Gagal pindai sintetis"))
                    return route.fulfill(json=dict(ok=True, items=[
                        dict(filename="A.pdf", file=payload["folder"] + r"\A.pdf", tipe="OTB", current_core="12", target_core="48",
                             needs_correction=True, size=10, mtime_ns="1797999900000000100"),
                        dict(filename="B.pdf", file=payload["folder"] + r"\B.pdf", tipe="OTB", current_core="12", target_core="48",
                             needs_correction=True, size=11, mtime_ns="1797999900000000200"),
                    ]))
                if api == "select-folder":
                    return route.fulfill(json=dict(path=mode["folder"]))
                if api == "fs/tree":
                    return route.fulfill(json=dict(ok=True, exists=True, children=[], items=[], nodes=[]))
                return route.fulfill(json=dict(ok=True, success=True, running=False, logs=[], step_statuses={},
                                               files=[], items=[], schedules=[], assets=[], accounts=[]))

            page.route("**/*", handler)
            page.add_init_script(
                "localStorage.setItem('sintelis.timemark.groups',JSON.stringify("
                "{groups:{source:'C:\\\\Fixture\\\\CoreA',foto:'C:\\\\Fixture\\\\Foto',simpan:'C:\\\\Fixture\\\\Output'},"
                "follow:{foto:false,simpan:false}}));"
                "window.delayCore=false;const origFetch=window.fetch.bind(window);"
                "window.fetch=async(...args)=>{const r=await origFetch(...args);"
                "if(window.delayCore&&String(args[0]).includes('koreksi-serat-optik'))"
                "await new Promise(res=>setTimeout(res,350));return r;};"
            )
            page.goto("https://fixture.invalid/")
            page.get_by_role("button", name=re.compile("Editor Core Serat Optik", re.I)).first.click()
            panel = page.locator('[data-panel="core"]')
            expect(panel).to_be_visible()
            apply_btn = panel.get_by_role("button", name=re.compile("Terapkan koreksi core", re.I))
            scan_btn = panel.get_by_role("button", name=re.compile("Pindai PDF", re.I)).first
            assert apply_btn.is_disabled(), "apply harus nonaktif sebelum pindai"
            assert not state["calls"]

            # Filter aktif bukan alasan mengubah jumlah konfirmasi (tetap seluruh hasil).
            scan_btn.click()
            expect(apply_btn).to_be_enabled()
            expect(apply_btn).to_contain_text("(2)")
            panel.get_by_placeholder(re.compile("Cari berkas core")).fill("A.pdf")
            expect(panel.locator("tbody tr")).to_have_count(1)
            expect(apply_btn).to_contain_text("(2)")
            apply_btn.click()
            page.wait_for_timeout(250)
            assert len(state["dialogs"]) == 1, state["dialogs"]
            assert r"C:\Fixture\CoreA" in state["dialogs"][0]
            assert "2 PDF" in state["dialogs"][0], state["dialogs"][0]
            assert [c.get("apply") for c in state["calls"]] == [False], "batal tidak boleh menulis"

            # Setelah konfirmasi, daftar path terkonfirmasi dikirim dan hasil parsial dilaporkan jujur.
            state["accept"] = True
            apply_btn.click()
            expect(panel.get_by_text(re.compile("Koreksi selesai sebagian", re.I)).first).to_be_visible()
            expect(panel.get_by_text(re.compile("Berkas sedang diproses pekerjaan lain", re.I)).first).to_be_visible()
            assert len(state["dialogs"]) == 2, state["dialogs"]
            assert len(state["calls"]) == 2 and state["calls"][1]["apply"] is True
            conf_paths = [c["path"] for c in state["calls"][1]["confirmed"]]
            assert len(conf_paths) == 2 and all(p.startswith(r"C:\Fixture\CoreA") for p in conf_paths), conf_paths
            assert state["calls"][1]["confirmed"] == [
                {"path": r"C:\Fixture\CoreA\A.pdf", "size": 10, "mtime_ns": "1797999900000000100"},
                {"path": r"C:\Fixture\CoreA\B.pdf", "size": 11, "mtime_ns": "1797999900000000200"},
            ], state["calls"][1]["confirmed"]

            # Pindai gagal menonaktifkan apply dan membersihkan hasil lama.
            mode["value"] = "error"
            scan_btn.click()
            expect(apply_btn).to_be_disabled()
            expect(panel.get_by_text(re.compile("Gagal memindai", re.I)).first).to_be_visible()

            # Respons lama setelah ganti folder tidak diadopsi.
            mode["value"] = "scan"
            page.evaluate("window.delayCore=true")
            scan_btn.click()
            page.wait_for_timeout(60)
            mode["folder"] = r"C:\Fixture\CoreB"
            panel.get_by_role("button", name=re.compile("Ganti Folder", re.I)).click()
            modal = page.locator(".fx-overlay")
            expect(modal).to_be_visible()
            modal.locator("#btn-native").click()
            expect(modal.locator("#btn-confirm")).to_be_enabled()
            modal.locator("#btn-confirm").click()
            expect(panel.get_by_text(r"C:\Fixture\CoreB", exact=False).first).to_be_visible()
            modal.locator(".fx-done").click()
            expect(apply_btn).to_be_disabled()
            page.wait_for_timeout(500)
            assert panel.locator("tbody tr").count() == 0, "respons pindai lama diadopsi setelah ganti folder"
            assert apply_btn.is_disabled(), "apply harus tetap nonaktif tanpa hasil folder saat ini"
            assert not state["errors"], state["errors"]
        finally:
            browser.close()
    print("test_task14_core UI scan scope/confirm/cancel/error/folder: PASS")


if __name__ == "__main__":
    test_engine_confirmed_apply_partial_changed_locked_new_backup()
    test_engine_confirmed_identity_19digit_and_change_before_claim()
    test_engine_unique_backup_and_failure_cleanup()
    test_engine_backup_directory_collision_preserves_old_backup()
    test_engine_cli_compatibility_and_validation()
    test_handler_strict_apply_and_confirmed_manifest()
    test_ui_scan_scope_confirm_cancel_and_partial()
    print("Lulus: uji regresi akhir Core Task 14.")
