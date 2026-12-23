"""Uji kontrak jalur nyata peran Foto hasil edit (03/04/05), terisolasi.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task10_edited_path.py`.
Memakai folder sementara; tidak menjalankan pipeline/engine atau menulis data produksi.
"""
import ast
import io
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

APP = Path(__file__).resolve().parents[1]
RUNNER = APP / "timemark_engine" / "pipeline_runner.py"
SHELL = APP / "run_desktop_webview.py"


def load(path, name):
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    ns = {"__name__": "task10_edited_test", "os": __import__("os"), "json": __import__("json")}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
    return ns[name]


def main():
    resolve_root = load(RUNNER, "_resolve_edited_root")
    resolve_unit = load(RUNNER, "_resolve_unit_edited_dir")

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        direct = base / "HasilEdit"
        direct.mkdir()
        assert resolve_root(str(direct)) == str(direct)
        assert resolve_root(str(base / "04_photos_edited")) == str(base / "04_photos_edited")

        period = base / "PeriodeLama"
        legacy = period / "04_photos_edited"
        legacy.mkdir(parents=True)
        assert resolve_root(str(period)) == str(legacy)

        fallback = str(base / "default" / "04_photos_edited")
        assert resolve_unit("", "2026/11", fallback) == fallback
        assert resolve_unit(str(direct), "", fallback) == str(direct)
        assert resolve_unit(str(direct), "2026/11", fallback) == str(direct / "2026" / "11")

        # start_pipeline meneruskan edited_dir ke thread eksekutor tanpa membuat folder.
        start_pipeline = load(RUNNER, "start_pipeline")
        handle_start = load(SHELL, "_handle_timemark_start")

        class FakeThread:
            calls = []

            def __init__(self, *, target=None, args=(), daemon=None):
                FakeThread.calls.append(args)

            def start(self):
                pass

        globals_update = {
            "pipeline_runner": SimpleNamespace(start_pipeline=start_pipeline),
            "threading": SimpleNamespace(Thread=FakeThread),
            "_invalidate_timemark_photos_cache": Mock(),
            "_execute_pipeline_task": Mock(),
            "_log": lambda *a, **k: None,
        }
        start_pipeline.__globals__.update(globals_update)
        handle_start.__globals__.update(globals_update)

        src = base / "src"
        src.mkdir()
        dst = base / "out"
        edited = base / "ManualEdit"
        for activity, mode in [("perawatan", "single"), ("perawatan", "dual"), ("pemeriksaan", "single")]:
            FakeThread.calls.clear()
            payload = {
                "activityType": activity,
                "sourceDir": str(src),
                "targetDir": td,
                "steps": ["4", "5"],
                "mode": mode,
                "mergedDir": str(dst),
                "editedDir": str(edited),
                "overwriteOriginal": False,
            }
            raw = json.dumps(payload).encode()
            reply = Mock()
            handle_start(SimpleNamespace(headers={"Content-Length": len(raw)}, rfile=io.BytesIO(raw), _json=reply))
            result = reply.call_args.args[0]
            assert result.get("ok"), (activity, mode, result)
            args = FakeThread.calls[0]
            assert args[13] == str(edited), (activity, mode, args)
            assert not dst.exists() and not edited.exists(), "handler tidak boleh membuat folder"

        # Berkas (bukan folder) untuk editedDir ditolak tanpa menjalankan thread.
        bad = base / "bukan_folder.txt"
        bad.write_text("x", encoding="utf-8")
        FakeThread.calls.clear()
        raw = json.dumps({
            "activityType": "perawatan", "sourceDir": str(src), "targetDir": str(src),
            "steps": ["4"], "mode": "single", "editedDir": str(bad),
        }).encode()
        reply = Mock()
        handle_start(SimpleNamespace(headers={"Content-Length": len(raw)}, rfile=io.BytesIO(raw), _json=reply))
        result = reply.call_args.args[0]
        assert not result.get("ok") and not FakeThread.calls, result

        # Regresi revisi kedua: foto mentah (03) vs hasil edit (04) di kedua jalur.
        raw_dir = base / "Ekspor" / "03_export_foto"
        raw_dir.mkdir(parents=True)
        sibling_edit = base / "Ekspor" / "04_photos_edited"
        for bad_edit in [str(raw_dir), str(raw_dir).upper(), str(raw_dir / ".." / "03_export_foto"), str(base / "Ekspor")]:
            FakeThread.calls.clear()
            result = start_pipeline(
                str(src), export_dir=str(raw_dir), edited_dir=bad_edit,
                mode="single", selected_steps=["4"],
            )
            assert not result.get("ok") and not FakeThread.calls, ("03=04", bad_edit, result)
        FakeThread.calls.clear()
        result = start_pipeline(
            str(src), export_dir=str(raw_dir), edited_dir=str(sibling_edit),
            mode="single", selected_steps=["4"],
        )
        assert result.get("ok") and FakeThread.calls, ("03/04 sibling", result)
        # Pemeriksaan tidak berubah: editedDir diabaikan seperti sebelumnya.
        FakeThread.calls.clear()
        result = start_pipeline(
            str(src), export_dir=str(raw_dir), edited_dir=str(raw_dir),
            mode="single", selected_steps=["4", "5"], activity_type="pemeriksaan",
        )
        assert result.get("ok") and FakeThread.calls, ("inspection", result)
        # Struktur BTP lama sah: 04 sebagai subfolder langsung dari export_root (raw).
        btp_root = base / "BTPLama"
        (btp_root / "BTP JAK").mkdir(parents=True)
        FakeThread.calls.clear()
        result = start_pipeline(
            str(src), export_dir=str(btp_root), edited_dir=str(btp_root / "04_photos_edited"),
            mode="single", selected_steps=["4"],
        )
        assert result.get("ok") and FakeThread.calls, ("BTP legacy", result)

        helper_ns = {"os": __import__("os")}
        for fn_name in ("_photo_path_identity", "_photo_dirs_conflict"):
            tree = ast.parse(RUNNER.read_text(encoding="utf-8-sig"))
            node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(RUNNER), "exec"), helper_ns)
        conflict = helper_ns["_photo_dirs_conflict"]
        assert conflict(str(raw_dir), str(raw_dir))
        assert conflict(str(raw_dir), str(base / "Ekspor"))
        assert conflict(str(base / "2026" / "NOVEMBER" / "03_export_foto"), str(base / "2026" / "NOVEMBER"))
        assert not conflict(str(raw_dir), str(sibling_edit))
        assert not conflict(str(btp_root), str(btp_root / "04_photos_edited"))
        if os.name == "nt":
            import ctypes
            import os as _os
            buf = ctypes.create_unicode_buffer(520)
            if ctypes.windll.kernel32.GetShortPathNameW(str(raw_dir), buf, 520) and buf.value.lower() != str(raw_dir).lower():
                assert conflict(buf.value, str(raw_dir)), "alias 8.3 vs path panjang"
                assert _os.path.normcase(_os.path.realpath(buf.value)) == _os.path.normcase(_os.path.realpath(str(raw_dir)))

    # Kontrak statis lintas pilihan, payload, pipeline, dan pembacaan kembali.
    runner_src = RUNNER.read_text(encoding="utf-8")
    shell_src = SHELL.read_text(encoding="utf-8")
    explorer_src = (APP / "src/components/ExplorerPanel.jsx").read_text(encoding="utf-8")
    timemark_src = (APP / "src/components/TimemarkModule.jsx").read_text(encoding="utf-8")
    gallery_src = (APP / "src/components/timemark/GalleryPanel.jsx").read_text(encoding="utf-8")

    assert "def _resolve_edited_root" in runner_src and "edited_root_override" in runner_src
    assert "def _photo_dirs_conflict" in runner_src and "_check_unit_conflicts" in runner_src
    assert "_photo_dirs_conflict(unit_raw_dir, unit_edited_dir)" in runner_src
    assert runner_src.count("_resolve_unit_edited_dir(edited_root_override, pref") >= 4
    assert '"--photos", unit_edited_dir' in runner_src
    assert 'data.get("editedDir")' in shell_src and 'qs.get("editedDir"' in shell_src
    assert "04_photos_edited" in explorer_src and "edited: {" in explorer_src
    assert "'Folder foto hasil edit belum dipilih pada mode manual.'" in explorer_src
    assert "editedDir: eedited || undefined" in timemark_src
    assert "editedDir={folderFor('gallery', 'edited', editedPath())}" in timemark_src
    assert "04_photos_edited" in timemark_src and "03_export_foto" in timemark_src and "05_pdf_merged" in timemark_src
    assert "editedQuery" in gallery_src and "editedDir" in gallery_src
    print("test_task10_edited_path: PASS")


if __name__ == "__main__":
    main()
