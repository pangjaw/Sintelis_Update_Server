"""Uji perilaku klaim file lintas proses dan endpoint yang memakainya.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_file_guard.py`.
Fixture sintetis: tidak menyentuh data lapangan dan tidak menjalankan aplikasi.
"""

import atexit
import base64
import http.server
import json
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_desktop_webview as desktop
from timemark_engine import file_guard

# Fixture tidak memiliki daemon desktop, jangan daur ulang handler atexit aslinya.
atexit.unregister(desktop._cleanup_on_exit)

CHILD = r'''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from timemark_engine import file_guard
mode = sys.argv[3]
try:
    with file_guard.claim(sys.argv[2], "child") as acquired:
        print("ACQUIRED" if acquired else "BUSY", flush=True)
        if mode == "fail":
            raise RuntimeError("simulasi gagal di proses anak")
        if sys.stdin.readline().strip() != "release":
            raise RuntimeError("batal tanpa pelepasan")
        print("RELEASED", flush=True)
except RuntimeError as exc:
    print("ERROR:" + str(exc), flush=True)
    sys.exit(2)
'''


def spawn_holder(web_app_dir, path, mode="wait"):
    proc = subprocess.Popen(
        [sys.executable, "-X", "utf8", "-c", CHILD, str(web_app_dir), str(path), mode],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8",
    )
    line = proc.stdout.readline().strip()
    assert line == "ACQUIRED", (line, proc.stderr.read())
    return proc


def check_in_process_guard():
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        target = folder / "Hasil" / "01.pdf"
        alternative = str(target).replace("\\", "/").upper()

        with file_guard.claim(target, "rename") as acquired:
            assert acquired
            with file_guard.claim(alternative, "timemark") as second:
                assert not second, "identitas path Windows harus disamakan"
            assert file_guard.is_busy(target)
            # Pelan bentrok tidak boleh menahan _LOCK global (uji dari thread lain).
            with file_guard.claim(alternative, "timemark") as second:
                assert not second
                acquired_lock = threading.Event()
                threading.Thread(
                    target=lambda: (file_guard._LOCK.acquire(), acquired_lock.set(), file_guard._LOCK.release()),
                    daemon=True,
                ).start()
                assert acquired_lock.wait(0.3), "lock global tidak boleh dipegang saat yield False"
        assert not file_guard.is_busy(target)

        with file_guard.claim(target, "p3ste") as acquired:
            assert acquired, "perlindungan harus dilepaskan setelah penulis selesai"

        try:
            with file_guard.claim(target, "gagal"):
                assert True
                raise RuntimeError("simulasi gagal")
        except RuntimeError:
            pass
        assert not file_guard.is_busy(target), "perlindungan dilepaskan saat gagal"

        other = folder / "Hasil" / "02.pdf"
        with file_guard.claim(target, "rename"), file_guard.claim(other, "timemark") as acquired:
            assert acquired, "file berbeda dalam folder sama tidak boleh saling mengunci"

        # claim_many bersifat all-or-nothing.
        with file_guard.claim(target, "timemark"):
            with file_guard.claim_many([other, target]) as acquired:
                assert not acquired, "claim_many harus menolak bila satu path bentrok"
            assert not file_guard.is_busy(other), "claim_many melepas klaim yang sudah diambil"
        with file_guard.claim_many([target, other]) as acquired:
            assert acquired
        assert not file_guard.is_busy(target) and not file_guard.is_busy(other)


def check_cross_process_guard():
    web_app_dir = str(Path(__file__).resolve().parents[1])
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        same = folder / "bersama.pdf"
        other = folder / "berbeda.pdf"

        # Dua proses nyata pada path sama: proses kedua ditolak dan dilepaskan
        # setelah proses pertama selesai.
        holder = spawn_holder(web_app_dir, same)
        try:
            with file_guard.claim(same, "parent") as acquired:
                assert not acquired, "lock OS harus berlaku antar proses pada path sama"
            with file_guard.claim(other, "parent-other") as acquired:
                assert acquired, "path berbeda tidak boleh terhalang proses lain"
            holder.stdin.write("release\n")
            holder.stdin.flush()
            assert holder.stdout.readline().strip() == "RELEASED"
            assert holder.wait(timeout=10) == 0
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.wait(timeout=10)
        with file_guard.claim(same, "parent") as acquired:
            assert acquired, "klaim dilepaskan saat proses pemegang selesai"

        # Kegagalan / pembatalan proses pemegang: OS melepas fd saat proses mati.
        failed = spawn_holder(web_app_dir, same, "fail")
        try:
            assert failed.wait(timeout=10) == 2
            assert "ERROR:simulasi gagal" in failed.stdout.read()
        finally:
            if failed.poll() is None:
                failed.kill()
                failed.wait(timeout=10)
        with file_guard.claim(same, "parent") as acquired:
            assert acquired, "klaim harus dilepaskan saat proses pemegang gagal"

        killed = spawn_holder(web_app_dir, same)
        try:
            with file_guard.claim(same, "parent") as acquired:
                assert not acquired
            killed.kill()
            killed.wait(timeout=10)
        finally:
            if killed.poll() is None:
                killed.kill()
                killed.wait(timeout=10)
        with file_guard.claim(same, "parent") as acquired:
            assert acquired, "klaim harus dilepaskan saat proses pemegang dibatalkan"


def check_endpoints():
    with tempfile.TemporaryDirectory() as temporary, \
            http.server.ThreadingHTTPServer(("127.0.0.1", 0), desktop.ApiHandler) as server, \
            patch.object(desktop, "_log"):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        folder = Path(temporary)
        first = folder / "01.pdf"
        second = folder / "02.pdf"
        content = b"%PDF-1.4 fixture"
        payload = lambda name, mode="rename": json.dumps({
            "filename": name, "relativePath": name, "folder": str(folder),
            "conflictMode": mode, "data": base64.b64encode(content).decode("ascii"),
        }).encode("utf-8")

        def post(name, mode="rename"):
            with urlopen(Request(f"{base}/api/save-file", data=payload(name, mode)), timeout=20) as response:
                return json.load(response)

        def get(path):
            with urlopen(f"{base}/api/get-file?path={path}", timeout=20) as response:
                return response.status, response.read()

        try:
            # Klaim aktif saat pembacaan berkas unduhan.
            first.write_bytes(content)
            with file_guard.claim(first, "timemark") as acquired:
                assert acquired
                try:
                    get(first)
                    raise AssertionError("get-file harus menolak berkas yang sedang diklaim")
                except HTTPError as error:
                    assert error.code == 409, error
            assert get(first) == (200, content)

            # Mode overwrite tidak boleh menulis ke path yang sedang diklaim.
            with file_guard.claim(first, "timemark") as acquired:
                assert acquired
                try:
                    post("01.pdf", "overwrite")
                    raise AssertionError("overwrite harus menolak path yang sedang diklaim")
                except HTTPError as error:
                    assert error.code == 409, error
                    body = json.load(error)
                    assert body["ok"] is False and body["status"] == "busy", body
                assert first.read_bytes() == content

            # Kandidat rename "(2)" yang sedang diklaim tidak boleh ditimpa;
            # save-file memilih kandidat bebas berikutnya dan menjaga isi "(2)".
            candidate = folder / "01 (2).pdf"
            candidate.write_bytes(b"%PDF-1.4 MILIK PEKERJAAN LAIN")
            original_candidate = candidate.read_bytes()
            with file_guard.claim(candidate, "timemark") as acquired:
                assert acquired
                result = post("01.pdf", "rename")
                assert result["status"] == "saved" and result["path"].endswith("01 (3).pdf"), result
            assert candidate.read_bytes() == original_candidate, "kandidat rename aktif tidak boleh ditimpa"
            assert (folder / "01 (3).pdf").read_bytes() == content

            # Path utama bebas lagi: simpan normal, lalu file berbeda paralel aman.
            assert post("02.pdf")["status"] == "saved" and second.read_bytes() == content
            with file_guard.claim(second, "timemark") as acquired:
                assert acquired
                assert post("01.pdf", "overwrite")["path"].endswith("01.pdf")
        finally:
            server.shutdown()


if __name__ == "__main__":
    check_in_process_guard()
    check_cross_process_guard()
    check_endpoints()
    print("Lulus: klaim lintas proses (sama/berbeda/gagal/batal), kandidat rename, get-file, save-file.")
