"""Run with `py -3 01_scripts_pendukung/web-app/tests/test_batch_date_archive.py`."""

import atexit
import http.server
import io
import json
import shutil
import sys
import tempfile
import threading
import time
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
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

                # Pembatalan aman batch arsip: berhenti di batas foto, hasil selesai bertahan, lock lepas, bisa diulang.
                ocr.return_value = ((14, 220, 160, 236), "stage_paddle_ocr", None)
                cancel_root = target / "cancel_fixture"
                cancel_source = cancel_root / "Foto"
                cancel_target = cancel_root / "04_edited_photos"
                cancel_relatives = ("Aset/0.jpg", "Aset/50.jpg", "Aset/100.jpg")
                for name in cancel_relatives:
                    file_path = cancel_source / name
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    Image.new("RGB", (300, 300), "white").save(file_path)
                cancel_original = {name: (cancel_source / name).read_bytes() for name in cancel_relatives}
                cancel_folders = [{"relDir": "Aset", "photos": ["0.jpg", "50.jpg", "100.jpg"]}]
                cancel_payload = dict(
                    sourceDir=str(cancel_source), targetDir=str(cancel_target),
                    dateText="Kamis, Des 10, 2026", inputDate="2026-12-10", timeMode="fixed",
                    startTime="06:00", folders=cancel_folders,
                )
                cancel_state = {"done": False}

                def lama_cancel_once(image, *args, **kwargs):
                    if not cancel_state["done"]:
                        cancel_state["done"] = True
                        current = request("batch-date-status")
                        assert current["running"] and current.get("runId"), current
                        run_id = current["runId"]
                        # Tanpa ID atau ID usang tidak boleh menghentikan batch aktif.
                        for bad_payload, expected_code in (({}, 400), ({"runId": None}, 400),
                                                           ({"runId": ""}, 400), ({"runId": "usang"}, 409)):
                            try:
                                request("batch-date-cancel", bad_payload)
                                raise AssertionError(f"cancel {bad_payload!r} harus ditolak")
                            except HTTPError as err:
                                assert err.code == expected_code, (bad_payload, err.code)
                        cancelled = request("batch-date-cancel", {"runId": run_id})
                        assert cancelled["ok"] and cancelled["cancelled"], cancelled
                        assert cancelled["runId"] == run_id, cancelled
                    return image.copy()

                cancel_run_id = [None]
                with patch.object(engine, "lama_inpaint", side_effect=lama_cancel_once):
                    started = request("batch-update-date", cancel_payload)
                    assert started["started"] and started["total"] == 3 and started.get("runId"), started
                    # Tunggu sampai permit cancel pertama terkirim dari dalam engine (satu foto selesai).
                    deadline = time.monotonic() + 10
                    last_status = None
                    while time.monotonic() < deadline and not cancel_state["done"]:
                        last_status = request("batch-date-status")
                        if not last_status.get("running"):
                            break
                        time.sleep(0.02)
                    assert cancel_state["done"], ("Pembatalan tidak terpicu di tengah batch", last_status)
                    status = None
                    while time.monotonic() < deadline:
                        status = request("batch-date-status")
                        if not status["running"]:
                            break
                        time.sleep(0.01)
                    assert status and status["phase"] == "cancelled" and status["cancelled"] is True, status
                    assert status["processedPhotos"] == 1 and status["done"] == 1, status
                    assert "Dibatalkan aman" in status["message"], status
                    assert not status["error"], status
                    assert (cancel_target / "Aset/0.jpg").is_file(), "hasil selesai harus dipertahankan"
                    assert not (cancel_target / "Aset/50.jpg").exists(), "foto berikutnya tidak boleh diproses"
                    assert not (cancel_target / "Aset/100.jpg").exists(), "foto berikutnya tidak boleh diproses"
                    # Endpoint pembatalan tidak mengganggu pekerjaan lain: tanpa batch aktif ditolak.
                    try:
                        request("batch-date-cancel", {"runId": started["runId"]})
                        raise AssertionError("cancel tanpa batch aktif harus ditolak")
                    except HTTPError as err:
                        assert err.code == 409, err.code
                    # Ulangi setelah batal: lock sudah lepas dan seluruh foto selesai.
                    retried = request("batch-update-date", cancel_payload)
                    assert retried["started"] and retried["total"] == 3, retried
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        retry_status = request("batch-date-status")
                        if not retry_status["running"]:
                            break
                        time.sleep(0.01)
                    assert retry_status["phase"] == "done" and retry_status["processedPhotos"] == 3, retry_status
                    assert all((cancel_target / name).is_file() for name in cancel_relatives)
                assert cancel_original == {name: (cancel_source / name).read_bytes() for name in cancel_relatives}

                # Cakupan folder Virtual Layer menolak 422 bila hasil edit belum lengkap (tanpa sukses parsial).
                partial_source = cancel_root / "Partial Source"
                partial_target = cancel_root / "Partial Target"
                for name in ("Aset2/0.jpg", "Aset2/50.jpg"):
                    file_path = partial_source / name
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    Image.new("RGB", (300, 300), "white").save(file_path)
                partial_output = partial_target / "Aset2/0.jpg"
                partial_output.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (300, 300), "white").save(partial_output)
                partial_meta = partial_target / "Aset2/meta.json"
                try:
                    request("manual-edit", dict(
                        archive=True, sourceDir=str(partial_source), targetDir=str(partial_target),
                        rawRelPath="Aset2/0.jpg", applyToFolder=True, saveOnly=True,
                        processImmediately=False, bakeStamp=False, eraseBehindBox=False,
                        xPos=14, yPos=220, dateText="Kamis, Des 10, 2026 06:00",
                    ))
                    raise AssertionError("folder saveOnly dengan hasil belum lengkap harus 422")
                except HTTPError as err:
                    assert err.code == 422, err.code
                    payload = json.load(err)
                    assert "Hasil edit belum tersedia" in payload["error"], payload
                assert not partial_meta.exists(), "tidak boleh menulis metadata parsial"
                shutil.rmtree(cancel_root, ignore_errors=True)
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
