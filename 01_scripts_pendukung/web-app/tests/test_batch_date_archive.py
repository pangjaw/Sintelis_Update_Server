"""Run with `py -3 01_scripts_pendukung/web-app/tests/test_batch_date_archive.py`."""

import atexit
import http.server
import io
import json
import sys
import tempfile
import threading
import time
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_desktop_webview as desktop
from timemark_engine import edit_timemark_ide1 as engine

atexit.unregister(desktop._cleanup_on_exit)  # Fixture tidak memiliki daemon desktop.


def run_engine(command, **_):
    output = io.StringIO()
    code = 0
    with patch.object(sys, "argv", command), redirect_stdout(output):
        try:
            engine.main()
        except SystemExit as exc:
            code = exc.code
    return SimpleNamespace(stdout=output.getvalue().splitlines(), wait=lambda: code)


def check_archive_paths():
    # Port tiruan untuk worker: /health di-patch di bawah, jadi tidak ada bind nyata.
    original_port = desktop._RESIDENT_DAEMON_PORT
    desktop._RESIDENT_DAEMON_PORT = 58253
    with tempfile.TemporaryDirectory() as temporary:
        source = Path(temporary) / "Foto bebas"
        target = source / "04_edited_photos"
        relatives = ("0.jpg", "Divisi/Nama aset/50.png", "Cabang/Nama aset/100.jpeg")
        folders = [Path(name).parent.as_posix() for name in relatives]
        for name in relatives:
            photo = source / name
            photo.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (300, 300), "white").save(photo)
        original = {name: (source / name).read_bytes() for name in relatives}

        def get_url(request, **kwargs):
            if request == f"http://127.0.0.1:{desktop._RESIDENT_DAEMON_PORT}/health":
                return io.BytesIO(b'{"ready":true}')
            return urlopen(request, **kwargs)

        with (http.server.ThreadingHTTPServer(("127.0.0.1", 0), desktop.ApiHandler) as server,
              patch("urllib.request.urlopen", side_effect=get_url),
              patch.object(desktop, "subprocess", SimpleNamespace(Popen=run_engine, PIPE=-1, STDOUT=-2)),
              patch.object(desktop, "make_script_cmd", side_effect=lambda name, args: [name, *args]),
              patch.object(desktop, "_start_timemark_resident_daemon", return_value=58253),
              patch.object(desktop, "_log"),
              patch.object(engine, "_daemon_process", return_value=None),
              patch.object(engine, "detect_timemark_via_paddle_ocr",
                           return_value=((14, 220, 160, 236), "stage_paddle_ocr", None)) as ocr,
              patch.object(engine, "lama_inpaint", side_effect=lambda image, *args: image.copy())):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}/api/timemark/"

            def request(endpoint, data=None):
                payload = None if data is None else json.dumps(data).encode("utf-8")
                with urlopen(Request(base + endpoint, data=payload), timeout=30) as response:
                    return json.load(response)

            def batch(target_dir):
                result = request("batch-update-date", dict(
                    sourceDir=str(source), targetDir=str(target_dir), dateText="Rabu, Des 09, 2026",
                    inputDate="2026-12-09", timeMode="fixed", startTime="06:00",
                    folders=[dict(relDir=folder, photos=[Path(name).name])
                             for folder, name in zip(folders, relatives)],
                ))
                assert result["started"] and result["total"] == 3, result
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    status = request("batch-date-status")
                    if not status["running"]:
                        return status
                    time.sleep(0.01)
                raise AssertionError("Batch belum selesai")

            def scan(target_dir):
                query = urlencode(dict(folder=source, targetFolder=target_dir, deep=1, archive=1, refresh=1))
                assets = request("photos?" + query)["assets"]
                assert {asset["relDir"] for asset in assets} == set(folders)
                return [(asset, photo) for asset in assets for photo in asset["photos"]]

            try:
                result = batch(target)
                assert result["processedPhotos"] == 3 and result["phase"] == "done", result
                for asset, photo in scan(target):
                    relative = (Path(asset["relDir"]) / photo["name"]).as_posix()
                    assert photo["hasOutput"] and photo["hasClean"] and photo["hasRaw"]
                    assert photo["outputMeta"]["dateText"] == "Rabu, Des 09, 2026 06:00"
                    assert not photo["outputMeta"]["baked"]
                    with Image.open(target / relative) as image:
                        assert image.format == ("PNG" if relative.endswith(".png") else "JPEG")

                directories = dict(archive=True, sourceDir=str(source), targetDir=str(target))
                edited = request("manual-edit", dict(**directories, rawRelPath=relatives[1], applyToFolder=False,
                                                     xPos=14, yPos=220, dateText="Rabu, Des 09, 2026 07:30"))
                assert edited["meta"]["50.png"]["dateText"].endswith("07:30"), edited
                for expected in (3, 0):
                    stamped = request("bake-stamp", dict(**directories, assetRelPaths=folders))
                    assert stamped["stampedCount"] == expected, stamped
                with Image.open(target / relatives[1]) as image:
                    assert image.format == "PNG"

                ocr.return_value = (None, "stage_fallback", None)
                failed_target = Path(temporary) / "Target gagal"
                failed_source = Path(temporary) / "Sumber gagal"
                for name, content in original.items():
                    photo = failed_source / name
                    photo.parent.mkdir(parents=True, exist_ok=True)
                    photo.write_bytes(content)
                source = failed_source
                result = batch(failed_target)
                assert result["phase"] == "error" and "0/3 foto berhasil" in result["error"], result
                assert all(not photo["hasOutput"] and photo["outputMeta"]["ocrFailed"] for _, photo in scan(failed_target))
                source = target.parent
                assert all(photo["outputMeta"]["baked"] for _, photo in scan(target))
            finally:
                server.shutdown()

        assert original == {name: (source / name).read_bytes() for name in relatives}
        assert {p.relative_to(source).as_posix() for p in source.rglob("*")
                if p.is_file() and not p.is_relative_to(target)} == set(relatives)
        assert not (Path(temporary) / "schedule.json").exists() and not (target / "Tim_1").exists()
    desktop._RESIDENT_DAEMON_PORT = original_port


if __name__ == "__main__":
    check_archive_paths()
    print("Lulus: scan relatif, batch 3/3 dan 0/3, edit manual, cap fisik, sumber utuh.")
