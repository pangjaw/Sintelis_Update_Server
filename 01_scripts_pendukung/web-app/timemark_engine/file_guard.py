"""Penjaga path yang sedang dibaca/ditulis pekerjaan lain, lintas proses.

Dipakai bersama oleh Rename (save-file), Ubah Tanggal, P3-STE, dan penulis
Timemark agar dua pekerjaan paralel tidak menyentuh berkas yang sama. Klaim
memakai kunci file OS (msvcrt di Windows, flock di POSIX) sehingga berlaku
antar proses, dan dilepaskan dalam ``finally`` saat selesai/gagal/dibatalkan.
"""

import hashlib
import os
import tempfile
import threading
import uuid
from contextlib import ExitStack, contextmanager

_LOCK = threading.RLock()
_IN_USE = {}  # key -> (token, fd)
_LOCK_DIR = os.path.join(tempfile.gettempdir(), "sintelis_file_guard")


def path_key(path: str) -> str:
    """Identitas path Windows: realpath (mengurai alias 8.3/junction), normpath, normcase.

    ``realpath`` menyatukan path pendek 8.3 dan panjang yang merujuk berkas
    sama sebelum normcase, sehingga dua proses dengan bentuk alias berbeda
    tetap berbagi satu kunci klaim. Path asli yang dipakai UI tidak diubah.
    """
    if not path:
        return ""
    resolved = os.path.abspath(str(path))
    try:
        resolved = os.path.realpath(resolved)
    except (OSError, ValueError):
        pass
    return os.path.normcase(os.path.normpath(resolved))


def publish_no_clobber(temp_path: str, target_path: str):
    """Publikasi atomik tanpa penggantian bila tujuan muncul di batas final.

    Windows ``os.rename`` memakai MoveFileW (menolak tujuan yang sudah ada);
    POSIX memakai ``os.link`` (EEXIST) lalu menghapus temp.
    """
    if os.name == "nt":
        os.rename(temp_path, target_path)
    else:
        os.link(temp_path, target_path)
        os.unlink(temp_path)


def _lock_file_path(key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return os.path.join(_LOCK_DIR, f"{digest}.lock")


def _acquire_os_lock(key: str):
    os.makedirs(_LOCK_DIR, exist_ok=True)
    fd = os.open(_lock_file_path(key), os.O_CREAT | os.O_RDWR)
    try:
        if os.fstat(fd).st_size == 0:
            os.write(fd, b"0")
        if os.name == "nt":
            import msvcrt
            # msvcrt.locking mengunci pada posisi saat ini: pastikan byte 0.
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except OSError:
        os.close(fd)
        return None


def _release_os_lock(fd):
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        os.close(fd)
    except OSError:
        pass


@contextmanager
def claim(path: str, owner: str | None = None):
    """Ambil hak akses eksklusif untuk ``path``.

    Menghasilkan True bila hak diperoleh, False bila path dipegang pekerjaan
    lain. ``_LOCK`` selalu dilepaskan SEBELUM ``yield`` agar pelan bentrok
    tidak menahan kunci global proses.
    """
    key = path_key(path)
    token = owner or uuid.uuid4().hex
    with _LOCK:
        busy = key in _IN_USE
        fd = None
        if not busy:
            fd = _acquire_os_lock(key)
            busy = fd is None
        if not busy:
            _IN_USE[key] = (token, fd)

    if busy:
        yield False
        return

    try:
        yield True
    finally:
        with _LOCK:
            entry = _IN_USE.pop(key, None)
        if entry and entry[0] == token:
            _release_os_lock(entry[1])


@contextmanager
def claim_many(paths, owner: str | None = None):
    """Ambil beberapa klaim sekaligus; bila ada yang bentrok, lepaskan semuanya."""
    with ExitStack() as stack:
        seen = set()
        for p in paths:
            key = path_key(p)
            if not key or key in seen:
                continue
            seen.add(key)
            if not stack.enter_context(claim(p, owner)):
                stack.close()
                yield False
                return
        yield True


def is_busy(path: str) -> bool:
    with _LOCK:
        return path_key(path) in _IN_USE
