"""Uji backend simpan posisi (Virtual Layer) dan override editedDir.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task11b_edited_backend.py`.
Memakai folder sementara dan handler langsung; tidak menyentuh data produksi.
"""
import atexit
import io
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
import run_desktop_webview as desktop

atexit.unregister(desktop._cleanup_on_exit)


def call_manual_edit(payload):
    body = json.dumps(payload).encode("utf-8")
    reply = Mock()
    handler = SimpleNamespace(
        headers={"Content-Length": len(body)},
        rfile=io.BytesIO(body),
        _json=reply,
    )
    desktop.ApiHandler._handle_timemark_manual_edit(handler)
    return reply.call_args.args[0]


def make_tree(base, root, asset="Bogor", clean=True):
    folder = Path(root) / "Tim_1" / asset
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "0.jpg").write_bytes(b"synthetic-jpg")
    if clean:
        (folder / "0.clean.jpg").write_bytes(b"synthetic-clean")
    return folder


def main():
    stamp = Mock(return_value=True)
    with patch.object(desktop, "_stamp_clean_photo_direct", stamp), \
            patch.object(desktop, "_invalidate_timemark_photos_cache", Mock()), \
            patch.object(desktop, "_log", Mock()):
        # 1) saveOnly Virtual Layer tidak menstamp JPG dan menulis ke editedDir manual.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            raw = base / "03_export_foto"
            auto = base / "04_photos_edited"
            manual = base / "Edit pilihan"
            for root in (raw, auto, manual):
                make_tree(base, root / "Tim_1")
            payload = dict(baseExportDir=str(raw), rawRelPath="Bogor/0.jpg",
                           dateText="28 November 2026 08:15", applyToFolder=False,
                           saveOnly=True, processImmediately=False, xPos=42, yPos=210,
                           editedDir=str(manual))
            result = call_manual_edit(payload)
            assert result.get("ok") is True, result
            assert stamp.call_count == 0, stamp.call_count
            assert (manual / "Tim_1" / "Bogor" / "meta.json").is_file()
            assert not (auto / "Tim_1" / "Bogor" / "meta.json").exists()
            saved = json.loads((manual / "Tim_1" / "Bogor" / "meta.json").read_text(encoding="utf-8"))
            assert saved["0.jpg"]["xPos"] == 42, saved
            assert not saved["0.jpg"].get("baked"), saved

        # 2) Gagal tulis metadata: respons tidak ok dan metadata lama utuh.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            raw = base / "03_export_foto"
            edited = base / "04_photos_edited"
            asset = make_tree(base, raw)
            out_asset = make_tree(base, edited)
            meta_path = out_asset / "meta.json"
            old_text = json.dumps({"0.jpg": {"xPos": 7, "yPos": 200, "dateText": "Lama"}})
            meta_path.write_text(old_text, encoding="utf-8")
            with patch.object(desktop, "_atomic_write_json_strict", return_value=False):
                result = call_manual_edit(dict(
                    baseExportDir=str(raw), rawRelPath="Bogor/0.jpg",
                    dateText="Baru", applyToFolder=False, saveOnly=True,
                    processImmediately=False, xPos=42, yPos=210))
            assert result.get("ok") is False, result
            assert "Gagal menyimpan metadata" in result.get("error", ""), result
            assert meta_path.read_text(encoding="utf-8") == old_text
            assert asset.is_dir()

        # 3) editedDir bentrok dengan folder mentah ditolak tanpa menulis.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            raw = base / "03_export_foto"
            make_tree(base, raw)
            result = call_manual_edit(dict(
                baseExportDir=str(raw), rawRelPath="Bogor/0.jpg",
                dateText="Baru", applyToFolder=False, saveOnly=True,
                processImmediately=False, xPos=42, yPos=210,
                editedDir=str(raw)))
            assert result.get("ok") is False, result
            assert "Konflik" in result.get("error", ""), result
            assert not list(base.rglob("meta.json"))

        # 4) Mode bake eksplisit tetap menstamp JPG fisik.
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            raw = base / "03_export_foto"
            edited = base / "04_photos_edited"
            make_tree(base, raw)
            make_tree(base, edited)
            stamp.reset_mock()
            result = call_manual_edit(dict(
                baseExportDir=str(raw), rawRelPath="Bogor/0.jpg",
                dateText="28 November 2026 08:15", applyToFolder=False,
                saveOnly=False, bake=True, xPos=42, yPos=210))
            assert result.get("ok") is True, result
            assert stamp.call_count >= 1, stamp.call_count
            assert result["meta"]["dateText"] == "28 November 2026 08:15", result

        # 5) sourceDir+targetDir menghormati editedDir manual (saveOnly).
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            raw = base / "Sumber"
            auto = base / "Target"
            manual = base / "Target pilihan"
            make_tree(base, raw)
            make_tree(base, auto)
            make_tree(base, manual)
            stamp.reset_mock()
            result = call_manual_edit(dict(
                sourceDir=str(raw), targetDir=str(auto), editedDir=str(manual),
                rawRelPath="Bogor/0.jpg", dateText="Baru", applyToFolder=False,
                saveOnly=True, processImmediately=False, xPos=55, yPos=205,
                archive=False))
            assert result.get("ok") is True, result
            assert stamp.call_count == 0, stamp.call_count
            meta = manual / "Tim_1" / "Bogor" / "meta.json"
            assert meta.is_file()
            assert not (auto / "Tim_1" / "Bogor" / "meta.json").exists()
            assert json.loads(meta.read_text(encoding="utf-8"))["0.jpg"]["xPos"] == 55

        # 6) editedDir eksplisit mirip nama tidak dialihkan (Edit Pilihan vs EditPilihan).
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            raw = base / "03_export_foto"
            sibling = base / "EditPilihan"
            manual = base / "Edit Pilihan"
            make_tree(base, raw)
            make_tree(base, sibling)
            stamp.reset_mock()
            result = call_manual_edit(dict(
                baseExportDir=str(raw), rawRelPath="Bogor/0.jpg",
                dateText="Baru", applyToFolder=False, saveOnly=True,
                processImmediately=False, xPos=11, yPos=205,
                editedDir=str(manual)))
            assert result.get("ok") is True, result
            assert stamp.call_count == 0, stamp.call_count
            meta = manual / "Tim_1" / "Bogor" / "meta.json"
            assert meta.is_file(), result
            assert not (sibling / "Tim_1" / "Bogor" / "meta.json").exists()
            assert json.loads(meta.read_text(encoding="utf-8"))["0.jpg"]["xPos"] == 11

    print("Lulus: Virtual Layer tanpa stamp, editedDir manual, gagal tulis, konflik, bake eksplisit, nama mirip.")


if __name__ == "__main__":
    main()
