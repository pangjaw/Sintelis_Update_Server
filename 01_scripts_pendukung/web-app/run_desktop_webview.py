"""
Sintelis Utility — Desktop WebView App
Menjalankan web-app hasil build Vite dalam native window.
API folder dialog & save file via HTTP endpoint (tidak pakai pywebview js_api).
"""
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=DeprecationWarning)
import base64
import concurrent.futures
import http.server
import ipaddress
import io
import json
import os
from contextlib import ExitStack
import time
from datetime import datetime
from pathlib import Path
import re
import secrets
import socketserver
import sys
import tempfile
import threading
import urllib.parse
import shutil
import subprocess
import uuid

_DESKTOP_READ_TOKEN = secrets.token_urlsafe(32)


def _is_authorized_local_pdf_request(peer, token):
    try:
        return ipaddress.ip_address(peer).is_loopback and secrets.compare_digest(str(token or ""), _DESKTOP_READ_TOKEN)
    except ValueError:
        return False


if "--self-check-local-pdf-guard" in sys.argv:
    assert _is_authorized_local_pdf_request("127.0.0.1", _DESKTOP_READ_TOKEN)
    assert _is_authorized_local_pdf_request("::1", _DESKTOP_READ_TOKEN)
    assert not _is_authorized_local_pdf_request("192.168.1.10", _DESKTOP_READ_TOKEN)
    assert not _is_authorized_local_pdf_request("127.0.0.1", "wrong-token")
    print("local PDF guard self-check passed")
    raise SystemExit(0)

import webview
from pdf2image import convert_from_path
from PIL import ImageOps, Image
import pytesseract
import updater_engine
from timemark_engine import date_changer_engine, file_guard, personnel_changer_engine, pipeline_runner

if getattr(sys, 'frozen', False):
    BUNDLE_DIR = sys._MEIPASS
else:
    BUNDLE_DIR = os.path.dirname(os.path.abspath(__file__))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DIST_DIR = os.path.join(BUNDLE_DIR, "dist")
PORT = 18725


def _self_check_local_pdf_guard():
    assert _is_authorized_local_pdf_request("127.0.0.1", _DESKTOP_READ_TOKEN)
    assert _is_authorized_local_pdf_request("::1", _DESKTOP_READ_TOKEN)
    assert not _is_authorized_local_pdf_request("192.168.1.10", _DESKTOP_READ_TOKEN)
    assert not _is_authorized_local_pdf_request("127.0.0.1", "wrong-token")

ENGINE_DIR = os.path.join(BUNDLE_DIR, "timemark_engine")
if not os.path.isdir(ENGINE_DIR):
    ENGINE_DIR = os.path.join(BASE_DIR, "timemark_engine")

def _find_gpu_python():
    """Pilih interpreter AI valid: utamakan yang menawar CUDA, CPU valid sbg fallback.

    Provider yang terpasang hanyalah kemampuan paket; keputusan dipakai untuk
    memilih runtime, bukan untuk mengklaim GPU di UI.
    """
    probe_modules = "import onnxruntime, cv2, numpy"
    probe_cuda = ("import onnxruntime as ort; "
                  "assert 'CUDAExecutionProvider' in ort.get_available_providers()")

    def _valid(candidate, cuda_only=False):
        code = probe_cuda if cuda_only else probe_modules
        try:
            return subprocess.run([candidate, "-c", code], capture_output=True, timeout=25).returncode == 0
        except Exception:
            return False

    # sys.executable lebih dulu (mode frozen / environment aktif).
    try:
        import onnxruntime as ort
        if "CUDAExecutionProvider" in ort.get_available_providers():
            return sys.executable
    except Exception:
        pass

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(local_app_data, "Programs", "Python", "Python311", "python.exe") if local_app_data else "",
        r"C:\Python311\python.exe",
        r"C:\Program Files\Python311\python.exe",
        os.path.join(local_app_data, "Programs", "Python", "Python310", "python.exe") if local_app_data else "",
        r"C:\Python310\python.exe",
    ]
    cpu_fallback = None
    for c in candidates:
        if not c or not os.path.isfile(c):
            continue
        if not _valid(c):
            continue
        if cpu_fallback is None:
            cpu_fallback = c
        if _valid(c, cuda_only=True):
            return c
    if cpu_fallback:
        return cpu_fallback

    py_launcher = shutil.which("py")
    if py_launcher:
        return [py_launcher, "-3.11"]
    return sys.executable

def make_script_cmd(script_name, script_args):
    # meta.json lama masih membawa "guide"; sudah dibuang dari CLI, jadi jatuhkan ke paddle_ocr
    script_args = ["paddle_ocr" if a == "guide" and i and script_args[i - 1] == "--detector" else a
                   for i, a in enumerate(script_args)]
    is_frozen = getattr(sys, 'frozen', False)
    if is_frozen:
        return [sys.executable, "--run-script", os.path.basename(script_name)] + script_args
    else:
        script_path = os.path.join(ENGINE_DIR, os.path.basename(script_name))
        py_runner = sys.executable
        # Prefer GPU-capable Python environment for LaMa neural network scripts
        if os.path.basename(script_name) == "edit_timemark_ide1.py":
            py_runner = _find_gpu_python()

        if isinstance(py_runner, list):
            return py_runner + [script_path] + script_args
        return [py_runner, script_path] + script_args

# Worker resident dikelola desktop sendiri. Port 58253 berada di rentang yang
# di-reservasi Windows (WinError 10013), jadi worker bind 127.0.0.1:0 dan
# mempublikasikan port aktual lewat file unik per launch.
_RESIDENT_DAEMON_PORT = None  # port aktual milik worker desktop; None = belum ada
_RESIDENT_DAEMON_PROC = None
_RESIDENT_DAEMON_LOG_FH = None  # handle log worker, ditutup saat worker dihentikan
_RESIDENT_ENDPOINT_FILE = os.path.join(
    tempfile.gettempdir(),
    f"sintelis_resident_{os.getpid()}_{_DESKTOP_READ_TOKEN[:10]}.port",
)
_RESIDENT_START_LOCK = threading.RLock()
# Status backend berdasarkan bukti health sesi, dikirim ke frontend lewat
# batch-date-status. Tidak pernah mengklaim GPU sebelum terkonfirmasi.
_RESIDENT_INFO = {
    "phase": "idle",     # idle | starting | warming_up | cuda | cpu | unavailable
    "backend": "unknown",
    "message": "",
    "providers": [],
    "reused": False,
}

_BATCH_DATE_STATE = {
    "running": False,
    "phase": "idle",
    "done": 0,
    "total": 0,
    "currentFolder": "",
    "processedFolders": 0,
    "processedPhotos": 0,
    "errors": [],
    "message": "",
    "error": None,
    "cancelled": False,
    "cancelRequested": False,
    "runId": None,
}
_BATCH_DATE_LOCK = threading.Lock()
_BATCH_DATE_CANCEL_PATH = None
_ARCHIVE_WRITE_LOCK = threading.Lock()

def _resident_published_port():
    """Port yang dipublikasikan worker milik desktop sendiri. None bila belum ada."""
    try:
        with open(_RESIDENT_ENDPOINT_FILE, "r", encoding="ascii") as fh:
            value = int(fh.read().strip())
        return value if 0 < value < 65536 else None
    except Exception:
        return None


def _resident_proc_alive():
    return _RESIDENT_DAEMON_PROC is not None and _RESIDENT_DAEMON_PROC.poll() is None


def _release_resident_worker_handles():
    """Lepaskan handle worker milik desktop; jangan menyentuh proses user lain."""
    global _RESIDENT_DAEMON_PROC, _RESIDENT_DAEMON_LOG_FH, _RESIDENT_DAEMON_PORT
    if _RESIDENT_DAEMON_LOG_FH is not None:
        try:
            _RESIDENT_DAEMON_LOG_FH.flush()
            _RESIDENT_DAEMON_LOG_FH.close()
        except Exception:
            pass
        _RESIDENT_DAEMON_LOG_FH = None
    _RESIDENT_DAEMON_PROC = None
    _RESIDENT_DAEMON_PORT = None


def _set_engine_resident_port(port):
    """Propagasi port ke klien in-process & subprocess.

    Port 0 berarti tidak ada worker milik desktop: klien DILARANG diam-diam
    kembali ke 58253 (port ter-reservasi Windows).
    """
    global _RESIDENT_DAEMON_PORT
    _RESIDENT_DAEMON_PORT = port if port and port > 0 else None
    os.environ["SINTELIS_RESIDENT_PORT"] = str(port) if port and port > 0 else "0"
    try:
        from timemark_engine import edit_timemark_ide1 as _engine
        _engine.set_daemon_port(port)
    except Exception:
        pass
    if not port or port <= 0:
        _RESIDENT_INFO.update(phase="unavailable", backend="unavailable",
                              message="Worker tidak aktif; fallback lokal.",
                              providers=[], reused=False)


_PHASE_LABELS = {
    "cuda": "CUDA aktif (terkonfirmasi dari sesi)",
    "cpu": "CPU aktif (CUDA tidak tersedia)",
    "warming_up": "Memansaskan model AI",
    "unavailable": "Backend tidak tersedia",
    "starting": "Menyiapkan worker AI",
    "idle": "Worker belum disiapkan",
}


def _sync_resident_info(data):
    """Ambil fase/pesan dari health worker (bukan dari daftar provider paket)."""
    phase = data.get("phase") or ("ready" if data.get("ready") else "warming_up")
    providers = list(data.get("providers") or [])
    message = _PHASE_LABELS.get(phase, phase)
    if providers:
        message += " | providers: " + ", ".join(providers)
    if data.get("error"):
        message += f" | alasan: {data['error']}"
    _RESIDENT_INFO.update(phase=phase, backend=phase, providers=providers, message=message)


def _poll_resident_health(port, timeout):
    """Tunggu health worker milik desktop. Return True bila benar-benar usable.

    Berhenti lebih awal bila child sudah mati; batas 90 detik menampung warm-up
    CUDA/CPU terukur 47–62 detik (Step 4 memakai batas sama).
    """
    if not port:
        _RESIDENT_INFO.update(phase="unavailable", backend="unavailable",
                              message="Tidak ada worker milik desktop; fallback lokal.",
                              providers=[])
        return False
    import urllib.request as _ureq
    deadline = time.time() + max(0.0, timeout)
    last = None
    while time.time() < deadline:
        if not _resident_proc_alive():
            break
        try:
            with _ureq.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as hr:
                last = json.loads(hr.read().decode("utf-8"))
            _sync_resident_info(last)
            phase = last.get("phase")
            if phase and phase != "warming_up":
                return bool(last.get("usable", last.get("ready")))
            if not phase and last.get("ready"):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    if last and last.get("phase") == "warming_up":
        _RESIDENT_INFO.update(phase="warming_up", backend="warming_up",
                              message="Worker masih memanaskan model; fallback lokal dipakai.")
    elif not last:
        _RESIDENT_INFO.update(phase="unavailable", backend="unavailable",
                              message="Worker tidak merespon; fallback lokal dipakai.")
    return False


def _start_timemark_resident_daemon():
    """Mulai atau reuse SATU worker resident milik desktop. Return port aktual/None.

    Dua pemanggil simultan hanya memicu satu spawn (lock), dan worker yang masih
    hidup dipakai ulang walau sedang bind/warm-up.
    """
    global _RESIDENT_DAEMON_PROC, _RESIDENT_DAEMON_LOG_FH
    with _RESIDENT_START_LOCK:
        if _resident_proc_alive() and _RESIDENT_DAEMON_PORT:
            msg = (f"[Resident Daemon] Reuse worker PID {_RESIDENT_DAEMON_PROC.pid} "
                   f"di port {_RESIDENT_DAEMON_PORT}.")
            _log(msg)
            pipeline_runner.add_log("info", msg)
            _RESIDENT_INFO["reused"] = True
            return _RESIDENT_DAEMON_PORT

        if _RESIDENT_DAEMON_PROC is not None and not _resident_proc_alive():
            _log(f"[Resident Daemon] Worker PID {_RESIDENT_DAEMON_PROC.pid} sudah mati; akan diganti.")
        _release_resident_worker_handles()
        try:
            os.remove(_RESIDENT_ENDPOINT_FILE)
        except Exception:
            pass
        _set_engine_resident_port(0)
        _RESIDENT_INFO.update(phase="starting", backend="starting",
                              message=_PHASE_LABELS["starting"], providers=[], reused=False)

        try:
            gpu_py = _find_gpu_python()
            if not gpu_py:
                gpu_py = sys.executable
            cmd = list(gpu_py) if isinstance(gpu_py, list) else [gpu_py]

            daemon_script = os.path.join(ENGINE_DIR, "timemark_resident_service.py")
            if not os.path.isfile(daemon_script):
                _log(f"[Resident Daemon] Script {daemon_script} tidak ditemukan.")
                return None

            # 0 = OS memilih port loopback bebas; worker menulis port aktual ke
            # endpoint file tepat setelah bind, sebelum warm-up dimulai.
            cmd.extend([daemon_script, "0", _RESIDENT_ENDPOINT_FILE])
            _log(f"[Resident Daemon] Meluncurkan worker: {cmd}")

            daemon_log = os.path.join(BASE_DIR, "logs", "resident_daemon.log")
            try:
                os.makedirs(os.path.dirname(daemon_log), exist_ok=True)
                _RESIDENT_DAEMON_LOG_FH = open(daemon_log, "a", encoding="utf-8", buffering=1)
            except Exception as e:
                _RESIDENT_DAEMON_LOG_FH = None
                pipeline_runner.add_log("warn", f"[Resident Daemon] Gagal buka log {daemon_log}: {e}")

            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            proc = subprocess.Popen(
                cmd,
                stdout=_RESIDENT_DAEMON_LOG_FH if _RESIDENT_DAEMON_LOG_FH else subprocess.DEVNULL,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
                cwd=BASE_DIR,
            )
            _RESIDENT_DAEMON_PROC = proc

            deadline = time.time() + 12.0
            port = None
            while time.time() < deadline:
                if proc.poll() is not None:
                    _log(f"[Resident Daemon] Worker keluar cepat (rc={proc.returncode}).")
                    break
                port = _resident_published_port()
                if port:
                    break
                time.sleep(0.1)
            if not port:
                _release_resident_worker_handles()
                _set_engine_resident_port(0)
                msg = "[Resident Daemon] Worker gagal mempublikasikan port; fallback lokal dipakai."
                _log(msg)
                pipeline_runner.add_log("warning", msg)
                return None

            _set_engine_resident_port(port)
            msg = (f"[Resident Daemon] Worker diluncurkan (PID: {proc.pid}, port: {port}). "
                   f"Log: {daemon_log}")
            _log(msg)
            pipeline_runner.add_log("success", msg)
            return port
        except Exception as e:
            _release_resident_worker_handles()
            _set_engine_resident_port(0)
            _log(f"[Resident Daemon] Gagal memulai worker: {e}")
            return None


def _stop_timemark_resident_daemon():
    """Hentikan HANYA worker yang dikelola desktop (bukan service milik user)."""
    global _RESIDENT_DAEMON_PROC
    with _RESIDENT_START_LOCK:
        port = _RESIDENT_DAEMON_PORT
        proc = _RESIDENT_DAEMON_PROC
        if port:
            try:
                import urllib.request
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/shutdown",
                    data=b"{}",
                    headers={"Content-Type": "application/json"},
                )
                urllib.request.urlopen(req, timeout=1.0)
            except Exception:
                pass
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
            except Exception:
                pass
        _release_resident_worker_handles()
        _set_engine_resident_port(0)
        try:
            os.remove(_RESIDENT_ENDPOINT_FILE)
        except Exception:
            pass

import atexit
_EXIT_CLEANED = False

def _cleanup_on_exit():
    """Pastikan proses pipeline aktif dan resident daemon berhenti bersih saat app ditutup."""
    global _EXIT_CLEANED
    if _EXIT_CLEANED:
        return
    _EXIT_CLEANED = True
    try:
        pipeline_runner.cancel_pipeline()
    except Exception:
        pass
    _stop_timemark_resident_daemon()

def _try_daemon_process_image(payload, timeout=25.0):
    """Kirim /process_image ke worker milik desktop; True bila sukses."""
    port = _RESIDENT_DAEMON_PORT
    if not port or not _resident_proc_alive():
        return False
    try:
        import urllib.request
        endpoint = "process_archive_image" if payload.get("archive") else "process_image"
        d_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/{endpoint}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(d_req, timeout=timeout) as d_resp:
            if d_resp.status == 200:
                d_res = json.loads(d_resp.read().decode("utf-8"))
                if d_res.get("ok"):
                    fname = os.path.basename(payload.get("image_path", ""))
                    _log(f"[Resident Daemon] Berhasil memproses {fname} dalam {d_res.get('duration_sec', 0)}s")
                    return True
    except Exception as de:
        _log(f"[Resident Daemon] Fallback lokal untuk {os.path.basename(payload.get('image_path', ''))}: {de}")
    return False

atexit.register(_cleanup_on_exit)

_STAMP_TARGET_PX = 300  # sama dengan auto_crop_collages.TARGET_PX (normalisasi Bagian F)

def _normalize_stamp_source(img, label: str = ""):
    """W5: cap foto di resolusi asli — jangan turunkan ke `_STAMP_TARGET_PX`.

    `draw_textbox` menghitung font (`date_font_size(w)`) dan box (`BOX_*_RATIO`)
    dari ukuran gambar, jadi template 300 px otomatis ikut ter-skala saat digambar.
    Downscale LANCZOS lama membuat hasil merge turun ke 300×300 (kasus `20A`).
    Foto non-1:1 (kolase) tetap hanya ditandai PERLU CROP di log.
    """
    w, h = img.size
    if w != h:
        _log(f"PERLU CROP: sumber cap {label or 'foto'} {w}x{h} bukan 1:1 — dicap di resolusi asli")
    return img

def _stamp_clean_photo_direct(clean_path: str, out_path: str, text: str, x_pos=14, y_pos=220) -> bool:
    """Stamp date text directly in-memory onto clean base without subprocess overhead."""
    try:
        from timemark_engine.edit_timemark_ide1 import draw_textbox, BOX_HEIGHT_RATIO, BOX_WIDTH_RATIO
        from PIL import Image
        with Image.open(clean_path) as img:
            img = img.convert("RGB")
            img = _normalize_stamp_source(img, os.path.basename(clean_path))
            w, h = img.size
            yp = 220 if y_pos is None or str(y_pos) == "" else int(y_pos)
            xp = 14 if x_pos is None or str(x_pos) == "" else int(x_pos)
            y1 = int((yp / 300.0) * h) if yp <= 300 else yp
            x1 = int((xp / 300.0) * w) if xp <= 300 else xp
            box_h = max(10, int(h * BOX_HEIGHT_RATIO))
            box_w = max(20, int(w * BOX_WIDTH_RATIO))
            box = (x1, y1, min(w, x1 + box_w), min(h, y1 + box_h))
            res = draw_textbox(img, box, text, no_bg=True)
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            res.save(out_path, quality=95, subsampling=0)
            return True
    except Exception as e:
        _log(f"Notice in _stamp_clean_photo_direct: {e}")
        return False

def _ensure_asset_photos_stamped(asset_folder: str, fallback_date_text: str = "", archive_photos=None) -> int:
    """Pastikan foto-foto di folder editan ter-stamp dari clean base sebelum digabung ke PDF."""
    if not os.path.isdir(asset_folder):
        return 0
    meta_path = os.path.join(asset_folder, "meta.json")
    meta_data = {}
    if os.path.isfile(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as mf:
                meta_data = json.load(mf)
        except Exception:
            pass

    sibling_date = ""
    for _mv in meta_data.values():
        if isinstance(_mv, dict) and _mv.get("dateText"):
            sibling_date = str(_mv.get("dateText")).strip()
            break

    photo_names = ["0.jpg", "50.jpg", "100.jpg"]
    seen_names = {n.lower() for n in photo_names}
    try:
        for _fn in sorted(os.listdir(asset_folder)):
            _fn_l = _fn.lower()
            if _fn_l in seen_names:
                continue
            if _fn_l.endswith((".jpg", ".jpeg", ".png")) and not _fn_l.endswith((".clean.jpg", ".original_backup.jpg", ".orig.jpg", ".unedited")):
                photo_names.append(_fn)
                seen_names.add(_fn_l)
    except Exception:
        pass

    stamped = 0
    bad_stages = ("stage_fallback", "stage_fallback_skipped")
    for p_name in photo_names if archive_photos is None else archive_photos:
        clean_name = f"{os.path.splitext(p_name)[0]}.clean.jpg" if archive_photos is None else _archive_clean_name(p_name)
        clean_file = os.path.join(asset_folder, clean_name)
        target_file = os.path.join(asset_folder, p_name)
        if not os.path.isfile(clean_file) and not os.path.isfile(target_file):
            continue
        p_info = meta_data.get(p_name, {}) if isinstance(meta_data.get(p_name), dict) else {}
        if archive_photos is not None and (not p_info.get("dateText") or p_info.get("baked")):
            continue
        if p_info.get("detector") == "timpa_tanggal":
            continue
        # B5: foto gagal OCR / butuh koreksi / fallback / ber-marker .unedited
        # jangan pernah dicap paksa ke (14, 220). Manual + clean valid boleh.
        unedited_marker = os.path.join(asset_folder, f"{p_name}.unedited")
        failed = bool(p_info.get("ocrFailed") or p_info.get("stage") in bad_stages)
        if failed or os.path.isfile(unedited_marker):
            if not (p_info.get("manualEdit") and os.path.isfile(clean_file)):
                continue
        date_text = str(p_info.get("dateText") or fallback_date_text or sibling_date or "").strip()
        if not date_text:
            continue
        x_pos = p_info.get("xPos", 14)
        y_pos = p_info.get("yPos", 220)
        if os.path.isfile(clean_file):
            if _stamp_clean_photo_direct(clean_file, target_file, date_text, x_pos, y_pos):
                stamped += 1
                if not isinstance(meta_data.get(p_name), dict):
                    meta_data[p_name] = {}
                meta_data[p_name]["baked"] = True
                meta_data[p_name]["updatedAt"] = datetime.now().isoformat()
        elif not failed and not os.path.isfile(unedited_marker) and os.path.isfile(target_file):
            # Jalur non-clean: cap hanya bila statusnya benar-benar valid.
            try:
                from PIL import Image
                with Image.open(target_file) as _im:
                    _w, _h = _im.size
                if _stamp_clean_photo_direct(target_file, target_file, date_text, x_pos, y_pos):
                    stamped += 1
                    if not isinstance(meta_data.get(p_name), dict):
                        meta_data[p_name] = {}
                    meta_data[p_name]["baked"] = True
                    meta_data[p_name]["updatedAt"] = datetime.now().isoformat()
            except Exception:
                pass
    if stamped > 0:
        try:
            with open(meta_path, "w", encoding="utf-8") as mf:
                json.dump(meta_data, mf, indent=2, ensure_ascii=False)
        except Exception as e_meta_bake:
            if archive_photos is not None:
                raise
            _log(f"Notice saving meta after bake stamp: {e_meta_bake}")
    return stamped

def get_tesseract_cmd():
    candidates = [
        os.path.join(BUNDLE_DIR, "tesseract", "tesseract.exe"),
        os.path.join(BUNDLE_DIR, "Tesseract-OCR", "tesseract.exe"),
        os.path.join(BASE_DIR, "tesseract", "tesseract.exe"),
        os.path.join(BASE_DIR, "Tesseract-OCR", "tesseract.exe"),
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    import shutil
    which = shutil.which("tesseract")
    if which:
        return which
    return r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def get_poppler_dir():
    candidates = [
        os.path.join(BUNDLE_DIR, "poppler"),
        os.path.join(BUNDLE_DIR, "Aplikasi", "poppler"),
        os.path.join(BASE_DIR, "poppler"),
        os.path.join(BASE_DIR, "..", "Aplikasi", "poppler"),
    ]
    for c in candidates:
        if os.path.isdir(c):
            return c
    return os.path.join(BASE_DIR, "..", "Aplikasi", "poppler")

TESSERACT_CMD = get_tesseract_cmd()
POPPLER_DIR = get_poppler_dir()

# Set TESSDATA_PREFIX otomatis jika ada tessdata
_tessdata_candidate = os.path.join(os.path.dirname(TESSERACT_CMD), "tessdata")
if os.path.isdir(_tessdata_candidate):
    os.environ["TESSDATA_PREFIX"] = _tessdata_candidate
if os.path.isfile(TESSERACT_CMD):
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD

# ---- Logging ke file ----
LOG_FILE = os.path.join(tempfile.gettempdir(), "sintelis_utility.log")

def _log(msg):
    """Append log entry ke file log dengan timestamp."""
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as lf:
            lf.write(f"[{ts}] {msg}\n")
            lf.flush()
    except Exception:
        pass  # silent fail — jangan ganggu app utama

# Fix blank screen setelah minimize lama — disable GPU acceleration WebView2
# CalculateNativeWinOcclusion: cegah Windows suspend rendering pipeline saat window minimized
# Optimasi Memori: Batasi heap JS V8 ke 384MB, batasi cache, dan paksa agresif garbage collection
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
    "--disable-gpu "
    "--disable-features=CalculateNativeWinOcclusion "
    "--renderer-process-limit=1 "
    "--js-flags=--max-old-space-size=768 "
    "--disk-cache-size=10485760 "
    "--media-cache-size=10485760 "
    "--disable-dev-shm-usage "
    "--aggressive-cache-discard"
)

APP_DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "SintelisUtility")
os.makedirs(APP_DATA_DIR, exist_ok=True)
ACCOUNTS_FILE = os.path.join(APP_DATA_DIR, "p3ste_accounts.json")

_TIMEMARK_PHOTOS_CACHE = {
    "key": None,
    "time": 0,
    "data": None
}

def _invalidate_timemark_photos_cache():
    global _TIMEMARK_PHOTOS_CACHE
    _TIMEMARK_PHOTOS_CACHE = {"key": None, "time": 0, "data": None}


# ── Bagian X: folder tree (satu level, read-only) ───────────────────────────
_FS_TREE_CACHE = {"key": None, "time": 0, "data": None}
_FS_SKIP_NAMES = {"thumbs.db", "desktop.ini", ".git", "node_modules", "backups", "__pycache__"}


def _fs_skip(name: str) -> bool:
    return name.startswith(".") or name.lower() in _FS_SKIP_NAMES


def _fs_natural_key(name: str):
    """ZP 10B < ZP 12A < ZP 12B ( folders sebelum files diatur pemanggil). """
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def _fs_child_info(path: str) -> dict:
    """Satu pass dangkal: hasChildren (early break) + childCount + flags. Tanpa recursive."""
    flags = {"jpg": 0, "meta": 0, "txt": 0, "clean": 0}
    count, has_children = 0, False
    try:
        with os.scandir(path) as it:
            for e in it:
                if _fs_skip(e.name):
                    continue
                if not has_children:
                    has_children = True
                count += 1
                low = e.name.lower()
                if low.endswith((".jpg", ".jpeg")):
                    flags["jpg"] += 1
                    if low.endswith(".clean.jpg"):
                        flags["clean"] += 1
                elif low == "meta.json":
                    flags["meta"] += 1
                elif low.endswith(".txt"):
                    flags["txt"] += 1
                if count >= 256:  # batas aman, jangan scan folder besar penuh
                    break
    except OSError:
        pass
    return {"hasChildren": has_children, "childCount": count, "flags": flags}


def _asset_status_empty() -> dict:
    return {"edited": 0, "total": 0, "needCorrection": 0, "ocrFailed": 0, "files": []}


def _asset_status_summary(path: str) -> dict:
    """Status aset murah: mapping 03 -> 04 (level tim di-glob), baca meta.json saja.

    Tidak menjalankan OCR / LaMa / scan rekursif.
    """
    result = _asset_status_empty()
    try:
        import glob as _glob
        real = os.path.realpath(path)
        parts = [p for p in real.split(os.sep) if p]
        idx = next((i for i, p in enumerate(parts) if p.lower() == "03_export_foto"), None)
        if idx is None:
            return result
        base03 = os.sep.join(parts[:idx + 1])
        rel = os.sep.join(parts[idx + 1:])
        root04 = os.path.join(os.path.dirname(base03), "04_photos_edited")
        candidates = _glob.glob(os.path.join(root04, "*", rel)) if rel else []
        candidate = next((c for c in candidates if os.path.isdir(c)), None)

        try:
            result["total"] = sum(1 for n in os.listdir(real)
                                  if n.lower().endswith((".jpg", ".jpeg")) and not _fs_skip(n))
        except OSError:
            pass
        if not candidate:
            return result
        meta_path = os.path.join(candidate, "meta.json")
        if not os.path.isfile(meta_path):
            return result
        with open(meta_path, "r", encoding="utf-8") as mf:
            meta = json.load(mf)
        if not isinstance(meta, dict):
            return result
        files = []
        for name, rec in meta.items():
            if not isinstance(rec, dict):
                continue
            nc, of = bool(rec.get("needCorrection", False)), bool(rec.get("ocrFailed", False))
            files.append({
                "name": name,
                "stage": rec.get("stage", ""),
                "needCorrection": nc,
                "ocrFailed": of,
                "dateText": rec.get("dateText", ""),
            })
            if nc:
                result["needCorrection"] += 1
            if of:
                result["ocrFailed"] += 1
        files.sort(key=lambda f: _fs_natural_key(f["name"]))
        result["files"] = files
        result["edited"] = len(files)
        if not result["total"]:
            result["total"] = len(files)
    except Exception as e:
        _log(f"[asset-status] {e}")
    return result


# Galeri: alias kategori & normalisasi suffix tanggal / pasangan stasiun.
_GALLERY_CATEGORY_ALIASES = {
    "PINTU_PERLINTASAN": "JPL", "PERLINTASAN": "JPL", "PINTU": "JPL",
    "WESEL": "WES", "WESSEL": "WES", "SINYAL": "SIN", "AXC": "AXC",
    "SERAT_OPTIK": "SERAT OPTIK", "FO": "SERAT OPTIK",
}


def _normalize_gallery_category(cat):
    """Samakan alias kategori Galeri/schedule menjadi bentuk baku uppercase."""
    c = " ".join((cat or "").strip().upper().split())
    return _GALLERY_CATEGORY_ALIASES.get(c, c)


def _strip_gallery_date_suffix(ident):
    """Buang suffix tanggal/_partN dari identifier untuk pencocokan Galeri."""
    s = (ident or "").strip().upper()
    s = re.sub(r'_\d{2}-\d{2}(?:-\d{4})?$', '', s)
    s = re.sub(r'_PART\d+$', '', s)
    return " ".join(s.split())


def _canon_station_pair(ident):
    """Samakan pasangan kode stasiun: CLT-BOO == BOO-CLT."""
    def _sort(m):
        a, b = m.group(1), m.group(2)
        return f"{min(a, b)}-{max(a, b)}"
    return re.sub(r'\b([A-Z]{3})-([A-Z]{3})\b', _sort, (ident or "").strip().upper())


def _canon_jpl_ident(s):
    """Kanonikal ident JPL Galeri: suffix tanggal -> pasangan stasiun -> zero-padding.
    JPL 02 BOO == JPL 2 BOO; CLT-BOO == BOO-CLT."""
    v = _canon_station_pair(_strip_gallery_date_suffix(s))
    v = re.sub(r'\s+ELEKTRIK\s+', ' ', v)
    return re.sub(r'\bJPL\s+0+(\d+[A-Z]?)\b', r'JPL \1', v).strip()


_MONTH_DIR_RE = re.compile(
    r'^\s*\d{1,2}\s*[.\-]?\s*'
    r'(JANUARI|FEBRUARI|MARET|APRIL|MEI|JUNI|JULI|AGUSTUS|SEPTEMBER|OKTOBER|NOVEMBER|DESEMBER)\s*$',
    re.IGNORECASE,
)
_YEAR_DIR_RE = re.compile(r'^\s*(?:19|20)\d{2}\s*$')


def _resolve_month_root_dir(path_str):
    """Naik dari sumber ke Folder Root Bulan (mis. `IMO\\2026\\6. JUNI`) bila ada.

    `path_str` boleh berupa file (PDF / schedule.json) atau folder. Dicari folder
    bernama bulan (`6. JUNI`); bila tidak ada, dipakai folder tahun terdekat.
    Mengembalikan string path, atau None bila tidak ada yang cocok.
    """
    if not path_str:
        return None
    try:
        p = Path(path_str)
    except Exception:
        return None
    if not p.exists():
        return None
    cur = p if p.is_dir() else p.parent
    year_candidate = None
    for _ in range(10):
        name = cur.name
        if _MONTH_DIR_RE.match(name):
            return str(cur)
        if year_candidate is None and _YEAR_DIR_RE.match(name):
            year_candidate = cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return str(year_candidate) if year_candidate else None


def _resolve_target_schedule_file(target_dir="", export_root="", schedule_param="", folder=""):
    """Pilih schedule.json secara ketat dari pilihan eksplisit atau DIR PDF Target saja."""
    sp = (schedule_param or "").strip().strip('"\'')
    if sp:
        if os.path.isfile(sp):
            return os.path.abspath(sp)
        if os.path.isdir(sp):
            c_dir = os.path.join(sp, "schedule.json")
            if os.path.isfile(c_dir):
                return os.path.abspath(c_dir)
        return None

    td = (target_dir or "").strip().strip('"\'')
    if td:
        if os.path.isfile(td) and td.lower().endswith(".json"):
            return os.path.abspath(td)
        if os.path.isdir(td):
            c_t = os.path.join(td, "schedule.json")
            if os.path.isfile(c_t):
                return os.path.abspath(c_t)
        return None

    for fb_dir in (folder, export_root):
        fd = (fb_dir or "").strip().strip('"\'')
        if not fd:
            continue
        if os.path.isfile(fd) and fd.lower().endswith(".json"):
            return os.path.abspath(fd)
        if os.path.isdir(fd):
            c_f = os.path.join(fd, "schedule.json")
            if os.path.isfile(c_f):
                try:
                    # Hanya baca schedule di folder fallback jika folder memang direktori PDF (mode tunggal)
                    has_pdfs = any(fn.lower().endswith(".pdf") for fn in os.listdir(fd))
                except Exception:
                    has_pdfs = False
                if has_pdfs:
                    return os.path.abspath(c_f)
    return None

_PROCESS_SINGLE_LOCK = threading.Lock()


def _init_persistent_storage():
    """
    Memastikan direktori APP_DATA_DIR (%LOCALAPPDATA%\\SintelisUtility)
    memiliki data awal employee_presets.json dan daftar_pegawai.json.
    Jika belum ada (instalasi baru atau update pertama kali),
    salin template dari ENGINE_DIR atau BASE_DIR/config.
    JANGAN TIMPA jika berkas sudah ada di APP_DATA_DIR.
    """
    try:
        os.makedirs(APP_DATA_DIR, exist_ok=True)
        user_presets = os.path.join(APP_DATA_DIR, "employee_presets.json")
        if not os.path.isfile(user_presets) or os.path.getsize(user_presets) < 10:
            for candidate in [
                os.path.join(ENGINE_DIR, "employee_presets.json"),
                os.path.join(BASE_DIR, "config", "employee_presets.json"),
            ]:
                if os.path.isfile(candidate) and os.path.getsize(candidate) > 10:
                    shutil.copy2(candidate, user_presets)
                    _log(f"Initialized persistent employee_presets.json from: {candidate}")
                    break

        user_pegawai = os.path.join(APP_DATA_DIR, "daftar_pegawai.json")
        if not os.path.isfile(user_pegawai) or os.path.getsize(user_pegawai) < 10:
            for candidate in [
                os.path.join(ENGINE_DIR, "daftar_pegawai.json"),
                os.path.join(BASE_DIR, "config", "daftar_pegawai.json"),
            ]:
                if os.path.isfile(candidate) and os.path.getsize(candidate) > 10:
                    shutil.copy2(candidate, user_pegawai)
                    _log(f"Initialized persistent daftar_pegawai.json from: {candidate}")
                    break
    except Exception as e:
        _log(f"Persistent storage init notice: {e}")


_init_persistent_storage()


def _atomic_write_json(file_path, data):
    """Menulis data JSON secara atomik menggunakan berkas temporer untuk mencegah korupsi data."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
        tmp_path = f"{file_path}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, file_path)
        return True
    except Exception as e:
        _log(f"Atomic write error for {file_path}: {e}")
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            return True
        except Exception:
            return False


_selected_folder = None
_was_minimized = False


def on_minimized():
    """Track bahwa window pernah di-minimize (untuk trigger recovery di restored)."""
    global _was_minimized
    _was_minimized = True
    _log("🟡 EVENT: minimized")


_was_minimized = False

# ---- P3-STE Downloader Engine State ----
_p3ste_state = {
    "running": False,
    "cancelled": False,
    "current": 0,
    "total": 0,
    "logs": [],
    "downloaded_files": [],
    "error": None
}

def _add_p3ste_log(log_type, msg):
    ts = time.strftime("%H:%M:%S")
    _p3ste_state["logs"].append({"type": log_type, "msg": msg, "ts": ts})
    _log(f"P3STE [{log_type.upper()}] {msg}")
_current_playwright_context = None

def _cleanup_p3ste_browser_profile(user_data_dir=None):
    """Bersihkan proses msedge/chrome yatim (orphaned) yang mengunci p3ste_browser_profile serta hapus lockfile."""
    if not user_data_dir:
        user_data_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "SintelisUtility", "p3ste_browser_profile")
    try:
        import psutil
        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            try:
                pname = (proc.info.get("name") or "").lower()
                if pname in ("msedge.exe", "chrome.exe"):
                    cmdline = " ".join(proc.info.get("cmdline") or [])
                    if "p3ste_browser_profile" in cmdline:
                        proc.kill()
            except Exception:
                pass
    except Exception:
        try:
            subprocess.run(
                [
                    "powershell.exe", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process -Filter \"Name = 'msedge.exe' OR Name = 'chrome.exe'\" | Where-Object { $_.CommandLine -like '*p3ste_browser_profile*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
                ],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                timeout=8
            )
        except Exception:
            pass

    for lock_name in ("lockfile", "SingletonLock", "SingletonCookie", "SingletonSocket"):
        lock_path = os.path.join(user_data_dir, lock_name)
        if os.path.exists(lock_path):
            try:
                os.remove(lock_path)
            except Exception:
                pass


def _cancel_all_processes():
    global _current_playwright_context, _p3ste_state
    _p3ste_state["cancelled"] = True
    _p3ste_state["running"] = False
    _add_p3ste_log("warn", "🛑 Menghentikan semua proses yang sedang berjalan...")
    if _current_playwright_context:
        try:
            _current_playwright_context.close()
            _add_p3ste_log("info", "✓ Browser engine berhasil ditutup.")
        except Exception as e:
            _log(f"Notice closing browser context: {e}")
        _current_playwright_context = None
    _cleanup_p3ste_browser_profile()

def _get_unique_p3ste_filename(target_folder, filename, existing_names=None):
    """
    Menghasilkan nama file unik dengan menambahkan (2), (3), dst. jika nama file sudah ada
    di target_folder atau sudah digunakan dalam sesi pengunduhan saat ini.
    Contoh:
    checklist.pdf -> checklist.pdf (jika belum ada)
    checklist.pdf -> checklist (2).pdf (jika sudah ada)
    checklist.pdf -> checklist (3).pdf (jika checklist (2).pdf sudah ada)
    """
    clean_fn = re.sub(r'[<>:"/\\|?*]', '_', filename).strip()
    base, ext = os.path.splitext(clean_fn)
    if not ext:
        ext = ".pdf"

    m = re.search(r'^(.*?)\s*\((\d+)\)$', base)
    if m:
        base_clean = m.group(1).strip()
        counter = int(m.group(2))
    else:
        base_clean = base
        counter = 1

    candidate_fn = f"{base}{ext}"
    candidate_path = os.path.join(target_folder, candidate_fn)

    while os.path.exists(candidate_path) or (existing_names and candidate_fn in existing_names):
        counter += 1
        candidate_fn = f"{base_clean} ({counter}){ext}"
        candidate_path = os.path.join(target_folder, candidate_fn)

    return candidate_fn, candidate_path


def _write_unique_bytes(target_folder, filename, body, existing_names=None):
    """Pilih nama unik, klaim nama final, lalu tulis via _write_claimed_file.

    Klaim dipegang dari pemilihan kandidat sampai publikasi atomik selesai,
    termasuk kandidat "(2)", "(3)", ... sehingga hasil skip/rename dari
    pekerjaan lain yang muncul di tengah proses tidak pernah tertimpa.
    Temp unik dipakai agar disk penuh tidak meninggalkan PDF parsial di nama
    final. Mengembalikan (None, None) bila seluruh kandidat sedang dipakai.
    """
    clean_fn = re.sub(r'[<>:"/\\|?*]', '_', filename).strip()
    base, ext = os.path.splitext(clean_fn)
    if not ext:
        ext = ".pdf"
    m = re.search(r'^(.*?)\s*\((\d+)\)$', base)
    base_clean = m.group(1).strip() if m else base
    start = int(m.group(2)) if m else 1
    with ExitStack() as stack:
        for counter in range(start, start + 200):
            candidate_fn = f"{base_clean}{ext}" if counter == 1 else f"{base_clean} ({counter}){ext}"
            candidate_path = os.path.abspath(os.path.join(target_folder, candidate_fn))
            acquired = stack.enter_context(file_guard.claim(candidate_path))
            if not acquired:
                stack.close()
                continue
            if os.path.exists(candidate_path) or (existing_names and candidate_fn in existing_names):
                stack.close()
                continue
            os.makedirs(os.path.dirname(candidate_path), exist_ok=True)
            # Tulis lewat temp unik + publikasi atomik: kegagalan tulis/disk
            # penuh tidak boleh meninggalkan PDF parsial di nama final, dan
            # checkpoint/entries hanya diperbarui pemanggil setelah sukses.
            try:
                if not _write_claimed_file(candidate_path, body, False):
                    stack.close()
                    continue
            except FileExistsError:
                stack.close()
                continue
            return candidate_fn, candidate_path
    return None, None


def _correct_filename_date(filename, table_date):
    """
    Jika tanggal di nama file dari server berbeda dengan tanggal resmi di kolom tabel web P3-STE,
    ganti prefix tanggal nama file dengan tanggal dari tabel web.
    Contoh: '02-08-2026_PERAWATAN...pdf' -> '02-07-2026_PERAWATAN...pdf'
    """
    if not table_date or not re.match(r'^\d{2}-\d{2}-\d{4}$', table_date):
        return filename, None
    
    # Cek apakah nama file diawali format DD-MM-YYYY
    m = re.match(r'^(\d{2}-\d{2}-\d{4})(_.*\.pdf)$', filename, re.IGNORECASE)
    if m:
        server_date = m.group(1)
        suffix = m.group(2)
        if server_date != table_date:
            corrected_fn = f"{table_date}{suffix}"
            return corrected_fn, server_date
    elif filename.lower().startswith("checklist_"):
        # Jika server tidak mengembalikan tanggal sama sekali
        return f"{table_date}_{filename}", None
        
    return filename, None

def _parse_curl_header_cookies(curl_cmd):
    """Parse headers and cookies from cURL string (mendukung bash, cmd, powershell, case-insensitive)."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    }
    cookies = {}
    
    if not curl_cmd:
        return headers, cookies

    # Clean CMD carets and newlines
    clean_cmd = curl_cmd.replace("^\r\n", " ").replace("^\n", " ").replace("^\"", "\"").replace("^", "")
    
    # 1. Extract headers (-H '...' or --header '...' or -H "...")
    header_matches = re.findall(r'(?:-H|--header)\s+[\'"]([^\'"]+)[\'"]', clean_cmd, re.IGNORECASE)
    for h in header_matches:
        if ":" in h:
            k, v = h.split(":", 1)
            headers[k.strip()] = v.strip()
            
    # 2. Case-insensitive search for Cookie header
    cookie_str = ""
    for k, v in list(headers.items()):
        if k.lower() == "cookie":
            cookie_str = v
            break
            
    # 3. Extract -b '...' or --cookie '...'
    cookie_flag_matches = re.findall(r'(?:-b|--cookie)\s+[\'"]([^\'"]+)[\'"]', clean_cmd, re.IGNORECASE)
    if cookie_flag_matches:
        cookie_str += ("; " if cookie_str else "") + cookie_flag_matches[0]
        
    if cookie_str:
        for c in cookie_str.split(";"):
            if "=" in c:
                ck, cv = c.strip().split("=", 1)
                ck = ck.strip()
                cv = cv.strip()
                if ck:
                    cookies[ck] = cv
                    
    return headers, cookies

def _safe_evaluate(page, js_func, arg=None, max_retries=6, delay=1.5):
    """Jalankan page.evaluate dengan retry otomatis jika context hancur saat navigasi."""
    last_err = None
    for attempt in range(max_retries):
        try:
            if arg is not None:
                return page.evaluate(js_func, arg)
            return page.evaluate(js_func)
        except Exception as e:
            last_err = e
            err_msg = str(e)
            if "destroyed" in err_msg or "navigating" in err_msg or "Target closed" not in err_msg:
                time.sleep(delay)
                continue
            raise e
    _log(f"safe_evaluate notice (retried {max_retries}x): {last_err}")
    return None

def _parse_p3ste_asset_numbers(raw_assets):
    """Parse daftar Nomor Aset (string paste Excel/koma/spasi atau list) menjadi list kode unik terurut."""
    if not raw_assets:
        return []
    if isinstance(raw_assets, (list, tuple)):
        tokens = []
        for item in raw_assets:
            tokens.extend(re.split(r'[\s,;]+', str(item or "")))
    else:
        tokens = re.split(r'[\s,;]+', str(raw_assets))

    result = []
    seen = set()
    for tok in tokens:
        clean = tok.strip().upper()
        if clean and clean not in seen:
            seen.add(clean)
            result.append(clean)
    return result


def _resolve_p3ste_type_slug(type_val, raw_text=""):
    """Konversi kode tipe checklist atau teks kolom ke slug URL export PDF P3-STE."""
    txt = str(raw_text or "").strip().lower()
    if "pemeriksaan" in txt:
        return "pemeriksaan"
    if "gangguan" in txt:
        return "gangguan"
    if "perawatan" in txt:
        return "perawatan"

    tv = str(type_val or "").strip()
    if tv == "1":
        return "pemeriksaan"
    if tv == "3":
        return "gangguan"
    return "perawatan"


def _normalize_p3ste_hasil(value):
    """Petakan nilai filter 'hasil' dari UI ke nilai yang dikenal server P3-STE.

    Server hanya mengenal 3 nilai radio (name="hasil"):
      - "baik"       -> checklist dengan hasil Baik
      - "tidak baik" -> checklist dengan hasil Tidak Baik
      - "null"       -> Pilih Semua (termasuk yang belum dinilai / "-")

    Nilai lain (mis. "semua") akan dibuang server dan jatuh ke default "baik",
    sehingga menyebabkan WO berstatus "-" tidak ikut terunduh.
    """
    raw = str(value or "").strip().lower()
    if raw in ("", "baik", "good"):
        return "baik"
    if raw in ("semua", "all", "null", "-", "pilih semua"):
        return "null"
    if raw in ("tidak baik", "tidak_baik", "tidakbaik", "bad", "kurang"):
        return "tidak baik"
    return "baik"


def _build_p3ste_report_asset_url(awal, akhir, type_val, asset_no, daop="1", resort="170", hasil="baik"):
    """Bangun URL query /report_asset dengan parameter yang aman untuk satu Nomor Aset."""
    from urllib.parse import quote
    awal_q = quote(str(awal or ""), safe="")
    akhir_q = quote(str(akhir or ""), safe="")
    type_q = quote(str(type_val or "2"), safe="")
    asset_q = quote(str(asset_no or ""), safe="")
    daop_q = quote(str(daop or "1"), safe="")
    resort_q = quote("" if resort is None else str(resort), safe="")
    hasil_q = quote(_normalize_p3ste_hasil(hasil), safe="")
    return (
        f"https://p3-ste.kai.id/report_asset"
        f"?awal={awal_q}&akhir={akhir_q}&type={type_q}&assetno={asset_q}"
        f"&daop={daop_q}&resort={resort_q}&hasil={hasil_q}"
    )


def _extract_p3ste_table_items(page, fallback_type_name="perawatan"):
    """Ekstrak daftar {id, url, date} dari baris DataTables yang sedang tampil."""
    return _safe_evaluate(page, r"""(fallbackTypeName) => {
        const items = [];
        const seen = new Set();

        function extractRowDate(tr) {
            if (!tr) return '';
            const tds = tr.querySelectorAll('td');
            for (let i = 0; i < Math.min(tds.length, 4); i++) {
                const txt = (tds[i].innerText || '').trim();
                const dm = txt.match(/(\d{2})[/-](\d{2})[/-](\d{4})/);
                if (dm) {
                    return `${dm[1]}-${dm[2]}-${dm[3]}`;
                }
            }
            return '';
        }

        function resolveRowTypeSlug(tr, fallbackSlug) {
            if (!tr) return fallbackSlug;
            const tds = tr.querySelectorAll('td');
            for (let i = 0; i < Math.min(tds.length, 5); i++) {
                const txt = (tds[i].innerText || '').trim().toLowerCase();
                if (txt === 'pemeriksaan' || txt.includes('pemeriksaan')) return 'pemeriksaan';
                if (txt === 'gangguan' || txt.includes('gangguan')) return 'gangguan';
                if (txt === 'perawatan' || txt.includes('perawatan')) return 'perawatan';
            }
            return fallbackSlug;
        }

        const els = document.querySelectorAll('#table tbody tr a, #table tbody tr button, #table tbody tr [onclick], table tbody tr a, table tbody tr button');
        els.forEach(el => {
            const href = el.getAttribute('href') || '';
            const onclick = el.getAttribute('onclick') || '';
            const dataUrl = el.getAttribute('data-url') || el.getAttribute('data-href') || '';
            const dataId = el.getAttribute('data-id') || '';
            const combined = `${href} ${onclick} ${dataUrl} ${dataId}`;

            const m = combined.match(/exports\/pdf\/(\d{4,8})/i)
                || combined.match(/cetak_checklist\/report\/(\d{4,8})/i)
                || combined.match(/checklist.*?(\d{5,8})/i)
                || onclick.match(/['"](\d{5,8})['"]/);
            let fid = null;
            if (m) {
                fid = m[1];
            } else if (/^\d{5,8}$/.test(dataId)) {
                fid = dataId;
            }

            if (fid && !seen.has(fid)) {
                seen.add(fid);
                const tr = el.closest('tr');
                const rowDate = extractRowDate(tr);
                const rowTypeSlug = resolveRowTypeSlug(tr, fallbackTypeName);
                items.push({
                    id: fid,
                    url: `https://p3-ste.kai.id/cetak_checklist/report/${rowTypeSlug}/exports/pdf/${fid}?false`,
                    detail_url: href && href.includes('cetak_checklist/report/') ? href : `https://p3-ste.kai.id/cetak_checklist/report/${fid}/false`,
                    date: rowDate
                });
            }
        });

        if (items.length === 0) {
            document.querySelectorAll('#table tbody tr, table tbody tr').forEach(tr => {
                if (tr.querySelector('.dataTables_empty')) return;
                const txt = tr.innerText || '';
                const m = txt.match(/\b(\d{6,8})\b/);
                if (m && !seen.has(m[1])) {
                    seen.add(m[1]);
                    const rowDate = extractRowDate(tr);
                    const rowTypeSlug = resolveRowTypeSlug(tr, fallbackTypeName);
                    items.push({
                        id: m[1],
                        url: `https://p3-ste.kai.id/cetak_checklist/report/${rowTypeSlug}/exports/pdf/${m[1]}?false`,
                        detail_url: `https://p3-ste.kai.id/cetak_checklist/report/${m[1]}/false`,
                        date: rowDate
                    });
                }
            });
        }

        return items;
    }""", fallback_type_name) or []


def _wait_report_asset_table_ready(page, timeout_sec=45):
    """Tunggu tabel DataTables /report_asset selesai loading (punya data atau benar-benar kosong)."""
    for sec in range(timeout_sec):
        if _p3ste_state["cancelled"]:
            return {"status": "cancelled", "total": 0, "info": ""}
        page.wait_for_timeout(1000)
        st = _safe_evaluate(page, r"""() => {
            let total = null;
            let infoText = '';
            try {
                if (typeof $ !== 'undefined' && $.fn && $.fn.DataTable) {
                    const tbls = Array.from(document.querySelectorAll('table'));
                    for (const t of tbls) {
                        if ($.fn.DataTable.isDataTable(t)) {
                            const info = $(t).DataTable().page.info();
                            if (info) {
                                total = info.recordsDisplay;
                                break;
                            }
                        }
                    }
                }
            } catch (e) {}

            const infoEl = document.querySelector('.dataTables_info, #table_info, [id*="_info"]');
            if (infoEl) infoText = (infoEl.innerText || '').trim();

            const procEl = document.querySelector('.dataTables_processing, #table_processing, [id*="_processing"]');
            const isProcessing = !!(procEl && window.getComputedStyle(procEl).display !== 'none' && procEl.offsetParent !== null);

            const emptyEl = document.querySelector('.dataTables_empty');
            const emptyText = emptyEl ? (emptyEl.innerText || '').trim().toLowerCase() : '';
            const emptyLoading = emptyText.includes('loading') || emptyText.includes('memuat') || emptyText.includes('processing') || emptyText.includes('...');

            const actionLinks = Array.from(document.querySelectorAll('table tbody tr a, table tbody tr button'))
                .filter(el => {
                    const href = (el.getAttribute('href') || '').toLowerCase();
                    const txt = (el.innerText || '').trim().toLowerCase();
                    return href.includes('cetak_checklist') || href.includes('pdf') || txt.includes('lihat rincian') || txt.includes('cetak');
                });

            if (isProcessing || emptyLoading) {
                return { status: 'loading', total: total || 0, info: infoText };
            }
            if (actionLinks.length > 0) {
                return { status: 'ready', total: total || actionLinks.length, info: infoText };
            }
            if (emptyEl && !emptyLoading && (total === 0 || infoText.includes('0 ') || emptyText.length > 0)) {
                return { status: 'empty', total: 0, info: infoText };
            }
            if (total === 0 && infoText) {
                return { status: 'empty', total: 0, info: infoText };
            }
            return { status: 'loading', total: total || 0, info: infoText };
        }""") or {"status": "loading", "total": 0, "info": ""}

        status = st.get("status")
        if status == "ready":
            return st
        if status == "empty" and (sec >= 2 or st.get("info")):
            return st
        if sec >= timeout_sec - 1:
            return st
    return {"status": "timeout", "total": 0, "info": ""}


def _resolve_pdf_url_from_detail_page(context, detail_url, fid):
    """Fallback jika endpoint export PDF langsung gagal: ambil link tombol Cetak dari halaman /cetak_checklist/report/{id}/false."""
    if not detail_url:
        return None
    try:
        dresp = context.request.get(detail_url, timeout=25000)
        if dresp.status == 200:
            html = dresp.text()
            m = re.search(rf'href=["\']([^"\']*exports/pdf/{fid}[^"\']*)["\']', html, re.IGNORECASE)
            if m:
                found = m.group(1)
                if found.startswith("/"):
                    return f"https://p3-ste.kai.id{found}"
                return found
    except Exception:
        pass
    return None


def _save_pdf_bytes_with_correction(body, target_folder, raw_fn, table_date, fid, checkpoint_data, checkpoint_file, session_filenames):
    """Simpan buffer PDF ke disk setelah koreksi tanggal dari tabel & buat nama file unik + update checkpoint."""
    corrected_fn, orig_date = _correct_filename_date(raw_fn, table_date)
    if orig_date:
        _add_p3ste_log("warn", f"⚠️ Koreksi Tanggal [{orig_date} → {table_date}]: Nama file server '{raw_fn}' disesuaikan dengan tanggal tabel web.")
        raw_fn = corrected_fn

    final_fn, out_path = _write_unique_bytes(target_folder, raw_fn, body, session_filenames)
    if not final_fn:
        return "", 0

    file_size = len(body)
    session_filenames.add(final_fn)
    checkpoint_data[str(fid)] = {"name": final_fn, "size": file_size}
    try:
        with open(checkpoint_file, "w", encoding="utf-8") as cf:
            json.dump(checkpoint_data, cf, indent=2)
    except Exception:
        pass

    _p3ste_state["downloaded_files"].append({
        "name": final_fn,
        "path": out_path,
        "size": file_size
    })
    return final_fn, file_size


def _download_p3ste_pdf_item(context, target_folder, item, checkpoint_data, checkpoint_file, session_filenames, max_attempts=4, log_prefix="", is_retry_pass=False):
    """Unduh satu item PDF checklist dengan retry otomatis dan fallback URL detail."""
    fid = item["id"]
    pdf_url = item["url"]
    detail_url = item.get("detail_url")
    default_fn = item.get("default_fn") or f"checklist_{fid}.pdf"
    table_date = item.get("date")
    fn = default_fn
    last_err = ""
    fallback_tried = False

    for attempt in range(max_attempts):
        if _p3ste_state["cancelled"]:
            return False, "Dibatalkan"
        try:
            fresp = context.request.get(pdf_url, timeout=35000)
            if fresp.status == 200:
                body = fresp.body()
                if body[:4] == b"%PDF":
                    cd = fresp.headers.get("content-disposition", "")
                    if "filename=" in cd:
                        cd_fn = re.search(r'filename=["\']?([^"\';]+)["\']?', cd)
                        if cd_fn:
                            fn = cd_fn.group(1).strip().strip('"').strip("'")

                    saved_fn, file_size = _save_pdf_bytes_with_correction(
                        body, target_folder, fn, table_date, fid,
                        checkpoint_data, checkpoint_file, session_filenames
                    )
                    if not saved_fn:
                        last_err = "Berkas sedang ditulis pekerjaan lain"
                        _add_p3ste_log("warn", f"⏭️ {log_prefix}ID {fid}: dilewati — sedang ditulis pekerjaan lain.")
                        return False, last_err
                    if is_retry_pass:
                        _add_p3ste_log("success", f"✓ Berhasil diunduh pada putaran ulang: {saved_fn} ({file_size // 1024} KB)")
                    else:
                        retry_tag = f" (setelah coba ulang ke-{attempt})" if attempt > 0 else ""
                        _add_p3ste_log("success", f"✓ {log_prefix}Tersimpan: {saved_fn} ({file_size // 1024} KB){retry_tag}")
                    return True, ""
                else:
                    last_err = "Bukan file PDF valid"
                    if not fallback_tried:
                        fallback_tried = True
                        alt_url = _resolve_pdf_url_from_detail_page(context, detail_url, fid) or pdf_url.split("?")[0]
                        if alt_url and alt_url != pdf_url:
                            pdf_url = alt_url
                            continue
            elif fresp.status in (404, 400) and not fallback_tried:
                fallback_tried = True
                alt_url = _resolve_pdf_url_from_detail_page(context, detail_url, fid) or (pdf_url.split("?")[0] if "?" in pdf_url else None)
                if alt_url and alt_url != pdf_url:
                    pdf_url = alt_url
                    last_err = f"HTTP {fresp.status}"
                    continue
                last_err = f"HTTP {fresp.status}"
                break
            elif fresp.status in (500, 502, 503, 504, 429, 408):
                last_err = f"HTTP {fresp.status}"
                if attempt < max_attempts - 1:
                    sleep_sec = 2.0 if is_retry_pass else 2.0 * (attempt + 1)
                    if not is_retry_pass:
                        _add_p3ste_log("warn", f"⚠️ {log_prefix}{fn}: {last_err} - Server sibuk, mencoba ulang ({attempt + 1}/{max_attempts}) dalam {sleep_sec:.0f} detik...")
                    time.sleep(sleep_sec)
                    continue
            else:
                last_err = f"HTTP {fresp.status}"
                if is_retry_pass and attempt < max_attempts - 1:
                    time.sleep(2.0)
                    continue
                break
        except Exception as fe:
            last_err = str(fe)
            if "has been closed" in last_err.lower() or "target closed" in last_err.lower():
                raise Exception("Jendela browser Edge ditutup paksa saat pengunduhan berlangsung. Silakan klik Mulai Download kembali untuk melanjutkan dari checkpoint.")
            if attempt < max_attempts - 1:
                sleep_sec = 2.0 if is_retry_pass else 2.0 * (attempt + 1)
                if not is_retry_pass:
                    _add_p3ste_log("warn", f"⚠️ {log_prefix}{fn}: Error koneksi ({last_err}) - Mencoba ulang ({attempt + 1}/{max_attempts}) dalam {sleep_sec:.0f} detik...")
                time.sleep(sleep_sec)
                continue

    return False, last_err


def _advance_p3ste_next_page(page, old_first_id, page_index, total_downloaded):
    """Pindah ke halaman DataTables berikutnya dan tunggu AJAX selesai memuat data baru."""
    max_next_retries = 3
    page_changed = False

    for next_attempt in range(max_next_retries):
        if _p3ste_state["cancelled"]:
            break

        can_go_next = _safe_evaluate(page, """() => {
            try {
                if (typeof $ !== 'undefined' && $.fn && $.fn.DataTable) {
                    const tables = Array.from(document.querySelectorAll('table'));
                    for (const tbl of tables) {
                        if ($.fn.DataTable.isDataTable(tbl)) {
                            const dt = $(tbl).DataTable();
                            const info = dt.page.info();
                            if (info && info.pages > 1 && info.page < info.pages - 1) {
                                dt.page('next').draw('page');
                                return { hasNext: true, page: info.page + 2, totalPages: info.pages, method: 'api' };
                            }
                        }
                    }
                }
            } catch (e) {}
            const nextLi = document.querySelector('li#table_next, #table_next, li.paginate_button.next, #tblData_next');
            if (nextLi && !nextLi.classList.contains('disabled') && nextLi.getAttribute('aria-disabled') !== 'true') {
                const a = nextLi.querySelector('a') || nextLi;
                a.click();
                return { hasNext: true, method: 'dom' };
            }
            return { hasNext: false };
        }""") or {}

        if not can_go_next.get("hasNext"):
            if _p3ste_state["total"] > 0 and total_downloaded < _p3ste_state["total"] and next_attempt < max_next_retries - 1:
                _add_p3ste_log("warn", f"⏳ Memverifikasi status pagination ({total_downloaded}/{_p3ste_state['total']} data)...")
                page.wait_for_timeout(2500)
                continue
            _add_p3ste_log("info", "Mencapai halaman terakhir.")
            break

        if next_attempt == 0:
            _add_p3ste_log("info", f"Mengeklik 'Selanjutnya' ke Halaman {page_index + 1}...")
        else:
            _add_p3ste_log("warn", f"Mencoba ulang klik 'Selanjutnya' ke Halaman {page_index + 1} (Percobaan {next_attempt + 1}/{max_next_retries})...")

        for wait_sec in range(90):
            if _p3ste_state["cancelled"]:
                break
            page.wait_for_timeout(1000)

            if wait_sec == 45:
                _safe_evaluate(page, """() => {
                    try {
                        if (typeof $ !== 'undefined' && $.fn && $.fn.DataTable) {
                            const tables = Array.from(document.querySelectorAll('table'));
                            for (const tbl of tables) {
                                if ($.fn.DataTable.isDataTable(tbl)) {
                                    $(tbl).DataTable().page('next').draw('page');
                                    return;
                                }
                            }
                        }
                    } catch (e) {}
                    const nextLi = document.querySelector('li#table_next, #table_next, li.paginate_button.next, #tblData_next');
                    if (nextLi && !nextLi.classList.contains('disabled')) {
                        const a = nextLi.querySelector('a') || nextLi;
                        a.click();
                    }
                }""")

            cur_first_id = _safe_evaluate(page, r"""() => {
                const tr = document.querySelector('#table tbody tr, table tbody tr');
                if (!tr || tr.querySelector('.dataTables_empty')) return null;
                const m = (tr.innerHTML || '').match(/exports\/pdf\/(\d{4,8})|cetak_checklist\/report\/(\d{4,8})|['"](\d{5,8})['"]/i);
                if (m) return m[1] || m[2] || m[3];
                const txtMatch = (tr.innerText || '').match(/\b(\d{6,8})\b/);
                return txtMatch ? txtMatch[1] : null;
            }""")

            if cur_first_id and cur_first_id != old_first_id:
                page_changed = True
                break

        if page_changed:
            break

    return page_changed


def _run_p3ste_failed_retry(context, target_folder, failed_queue, checkpoint_data, checkpoint_file, session_filenames):
    """Putaran kedua: coba ulang file PDF yang sempat gagal pada putaran pertama."""
    if not failed_queue or _p3ste_state["cancelled"]:
        return

    _add_p3ste_log("warn", f"🔄 Ditemukan {len(failed_queue)} file yang sempat gagal. Memulai putaran coba ulang otomatis...")
    time.sleep(2.5)
    still_failed = []
    for idx, failed_item in enumerate(failed_queue, 1):
        if _p3ste_state["cancelled"]:
            break
        ffid = failed_item["id"]
        _add_p3ste_log("info", f"🔄 [Coba Ulang {idx}/{len(failed_queue)}] ID {ffid}...")
        retry_ok, _ = _download_p3ste_pdf_item(
            context, target_folder, failed_item, checkpoint_data, checkpoint_file,
            session_filenames, max_attempts=3, is_retry_pass=True
        )
        if not retry_ok:
            still_failed.append(failed_item)

    if still_failed:
        _add_p3ste_log("error", f"❌ {len(still_failed)} file tetap gagal diunduh setelah coba ulang: {', '.join(str(x['id']) for x in still_failed[:5])}")
    else:
        _add_p3ste_log("success", "🎉 Semua file yang sempat gagal berhasil diunduh 100% pada putaran ulang!")


def _run_p3ste_asset_mode(
    page, context, session, parsed_assets,
    awal, akhir, type_val, type_name,
    daop, resort, hasil,
    target_folder, checkpoint_data, checkpoint_file,
    downloaded_ids, session_filenames, failed_queue
):
    """Loop pemindaian /report_asset untuk daftar multi Nomor Aset dalam satu batch."""
    total_processed = 0
    total_assets = len(parsed_assets)

    for asset_idx, asset_no in enumerate(parsed_assets, 1):
        if _p3ste_state["cancelled"]:
            _add_p3ste_log("warn", "Pengunduhan dibatalkan pengguna.")
            break

        asset_url = _build_p3ste_report_asset_url(
            awal, akhir, type_val, asset_no,
            daop=daop, resort=resort, hasil=hasil
        )
        _add_p3ste_log("info", f"━━━ [Aset {asset_idx}/{total_assets}] Memindai Nomor Aset: {asset_no} ━━━")

        cur_page_url = ""
        try:
            cur_page_url = page.url or ""
        except Exception:
            cur_page_url = ""

        if asset_idx > 1 or ("report_asset" not in cur_page_url):
            page.goto(asset_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(1500)

        table_state = _wait_report_asset_table_ready(page, timeout_sec=45)
        if _p3ste_state["cancelled"] or table_state.get("status") == "cancelled":
            break

        if table_state.get("status") == "empty":
            _add_p3ste_log("info", f"ℹ️ [{asset_no}] Tidak ada data checklist yang cocok untuk filter ini. Lanjut ke aset berikutnya.")
            continue

        asset_total = int(table_state.get("total") or 0)
        if asset_total > 0:
            _p3ste_state["total"] += asset_total
            info_txt = table_state.get("info")
            if info_txt:
                _add_p3ste_log("info", f"Status Tabel [{asset_no}]: {info_txt}")

        try:
            cur_cookies = context.cookies(["https://p3-ste.kai.id"])
            for cc in cur_cookies:
                session.cookies.set(cc["name"], cc["value"], domain="p3-ste.kai.id")
        except Exception:
            pass

        page_index = 1
        while True:
            if _p3ste_state["cancelled"]:
                break

            pdf_items = _extract_p3ste_table_items(page, type_name)
            if not pdf_items:
                page.wait_for_timeout(2000)
                pdf_items = _extract_p3ste_table_items(page, type_name)

            if not pdf_items:
                _add_p3ste_log("info", f"ℹ️ [{asset_no}] Halaman {page_index}: Tidak ada item checklist yang ditemukan.")
                break

            dup_count = sum(1 for item in pdf_items if item["id"] in downloaded_ids)
            new_page_pdfs = [item for item in pdf_items if item["id"] not in downloaded_ids]
            if dup_count > 0:
                _p3ste_state["total"] = max(total_processed, _p3ste_state["total"] - dup_count)
                _add_p3ste_log("info", f"[{asset_no}] Hal. {page_index}: {len(new_page_pdfs)} checklist baru ({dup_count} sudah diunduh di aset sebelumnya pada batch ini, dilewati).")
            else:
                _add_p3ste_log("info", f"[{asset_no}] Hal. {page_index}: Ditemukan {len(new_page_pdfs)} checklist.")

            for item in new_page_pdfs:
                if _p3ste_state["cancelled"]:
                    break
                fid = item["id"]
                downloaded_ids.add(fid)
                total_processed += 1
                _p3ste_state["current"] = total_processed

                # 1. Cek checkpoint di folder tujuan
                cached_entry = checkpoint_data.get(str(fid))
                if cached_entry:
                    c_name = cached_entry.get("name", f"checklist_{fid}.pdf")
                    c_path = os.path.join(target_folder, c_name)
                    if c_name not in session_filenames and os.path.isfile(c_path) and os.path.getsize(c_path) > 1000:
                        fsize = os.path.getsize(c_path)
                        _p3ste_state["downloaded_files"].append({
                            "name": c_name,
                            "path": c_path,
                            "size": fsize
                        })
                        session_filenames.add(c_name)
                        _add_p3ste_log("info", f"⏭️ [{asset_no}] {c_name} (Sudah ada, dilewati)")
                        continue

                # 2. Cek file fisik default checklist_{fid}.pdf
                default_fn = f"checklist_{fid}.pdf"
                default_path = os.path.join(target_folder, default_fn)
                if default_fn not in session_filenames and os.path.isfile(default_path) and os.path.getsize(default_path) > 1000:
                    fsize = os.path.getsize(default_path)
                    checkpoint_data[str(fid)] = {"name": default_fn, "size": fsize}
                    _p3ste_state["downloaded_files"].append({
                        "name": default_fn,
                        "path": default_path,
                        "size": fsize
                    })
                    session_filenames.add(default_fn)
                    _add_p3ste_log("info", f"⏭️ [{asset_no}] {default_fn} (Sudah ada di folder, dilewati)")
                    continue

                ok, last_err = _download_p3ste_pdf_item(
                    context, target_folder, item, checkpoint_data, checkpoint_file,
                    session_filenames, max_attempts=4, log_prefix=f"[{asset_no}] "
                )
                if not ok and not _p3ste_state["cancelled"]:
                    _add_p3ste_log("error", f"✗ [{asset_no}] ID {fid}: {last_err} (Gagal putaran pertama, akan dicoba ulang di akhir)")
                    failed_queue.append({
                        "id": fid,
                        "url": item["url"],
                        "detail_url": item.get("detail_url"),
                        "default_fn": default_fn,
                        "last_err": last_err,
                        "date": item.get("date")
                    })

                if total_processed > _p3ste_state["total"]:
                    _p3ste_state["total"] = total_processed

            old_first_id = pdf_items[0]["id"] if pdf_items else None
            page_changed = _advance_p3ste_next_page(page, old_first_id, page_index, total_processed)
            if not page_changed:
                break

            page_index += 1
            page.wait_for_timeout(1200)

    return total_processed


def _run_p3ste_download_task(
    nipp, password, awal, akhir, type_val, target_folder,
    start_id=None, end_id=None, show_browser=False, curl_cmd="",
    mode="rekap", asset_numbers=None, hasil="baik", resort="170", daop="1"
):
    global _p3ste_state
    _p3ste_state["running"] = True
    _p3ste_state["cancelled"] = False
    _p3ste_state["current"] = 0
    _p3ste_state["total"] = 0
    _p3ste_state["logs"] = []
    _p3ste_state["downloaded_files"] = []
    _p3ste_state["error"] = None

    try:
        headers, cookies = {}, {}
        if curl_cmd:
            _add_p3ste_log("info", "Memparsing Header & Cookie dari string cURL...")
            headers, cookies = _parse_curl_header_cookies(curl_cmd)
        else:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
                "Referer": "https://p3-ste.kai.id/"
            }
        
        import requests
        requests.packages.urllib3.disable_warnings()
        
        session = requests.Session()
        session.verify = False
        session.headers.update(headers)
        session.cookies.update(cookies)

        type_name = _resolve_p3ste_type_slug(type_val)
        hasil_norm = _normalize_p3ste_hasil(hasil)
        is_asset_mode = (str(mode or "rekap").strip().lower() == "report_asset")
        parsed_assets = _parse_p3ste_asset_numbers(asset_numbers) if is_asset_mode else []

        if is_asset_mode and not parsed_assets:
            raise Exception("Daftar Nomor Aset tidak boleh kosong pada mode Download per Aset.")

        # Check for Direct ID Range Download Mode (khusus mode rekap)
        if not is_asset_mode and start_id and end_id:
            try:
                s_id = int(str(start_id).strip())
                e_id = int(str(end_id).strip())
                if s_id > 0 and e_id >= s_id:
                    total_ids = e_id - s_id + 1
                    _add_p3ste_log("info", f"Mode Unduh Langsung ID: {s_id} s.d. {e_id} (Total {total_ids} target)...")
                    _p3ste_state["total"] = total_ids
                    os.makedirs(target_folder, exist_ok=True)
                    session_filenames = set()
                    
                    for current_id in range(s_id, e_id + 1):
                        if _p3ste_state["cancelled"]:
                            _add_p3ste_log("warn", "Pengunduhan dibatalkan pengguna.")
                            break
                            
                        total_downloaded = len(_p3ste_state["downloaded_files"]) + 1
                        _p3ste_state["current"] = total_downloaded
                        pdf_url = f"https://p3-ste.kai.id/cetak_checklist/report/{type_name}/exports/pdf/{current_id}?false"
                        fn = f"checklist_{current_id}.pdf"
                        
                        _add_p3ste_log("info", f"[{current_id}] Mencoba unduh checklist ID {current_id}...")
                        
                        download_success = False
                        last_err = ""
                        max_attempts = 3
                        for attempt in range(max_attempts):
                            if _p3ste_state["cancelled"]: break
                            try:
                                fresp = session.get(pdf_url, timeout=30)
                                if fresp.status_code == 200 and fresp.content[:4] == b"%PDF":
                                    cd = fresp.headers.get("Content-Disposition", "")
                                    if "filename=" in cd:
                                        cd_fn = re.search(r'filename=["\']?([^"\';]+)["\']?', cd)
                                        if cd_fn:
                                            fn = cd_fn.group(1).strip().strip('"').strip("'")

                                    fn, out_path = _write_unique_bytes(target_folder, fn, fresp.content, session_filenames)
                                    if not fn:
                                        last_err = "Berkas sedang ditulis pekerjaan lain"
                                        _add_p3ste_log("warn", f"⏭️ ID {current_id}: dilewati — sedang ditulis pekerjaan lain.")
                                        break

                                    file_size = len(fresp.content)
                                    session_filenames.add(fn)
                                    _p3ste_state["downloaded_files"].append({
                                        "name": fn,
                                        "path": out_path,
                                        "size": file_size
                                    })
                                    retry_tag = f" (coba ulang ke-{attempt})" if attempt > 0 else ""
                                    _add_p3ste_log("success", f"✓ Tersimpan: {fn} ({file_size // 1024} KB){retry_tag}")
                                    download_success = True
                                    break
                                elif fresp.status_code in (500, 502, 503, 504, 429):
                                    last_err = f"HTTP {fresp.status_code}"
                                    if attempt < max_attempts - 1:
                                        time.sleep(1.5 * (attempt + 1))
                                        continue
                                else:
                                    last_err = f"HTTP {fresp.status_code}"
                                    break
                            except Exception as fe:
                                last_err = str(fe)
                                if attempt < max_attempts - 1:
                                    time.sleep(1.5 * (attempt + 1))
                                    continue

                        if not download_success and not _p3ste_state["cancelled"]:
                            _add_p3ste_log("error", f"✗ ID {current_id} Gagal: {last_err}")

                        time.sleep(0.15)

                    _add_p3ste_log("success", f"Selesai! Berhasil mengunduh total {len(_p3ste_state['downloaded_files'])} file PDF.")
                    return
            except Exception as id_err:
                _add_p3ste_log("warn", f"Pengecekan ID Range: {id_err}. Melanjutkan ke mode Scraper Halaman...")

        mode_desc = "Visual / Jendela Tampil" if show_browser else "Headless"
        _add_p3ste_log("info", f"Memulai Browser Engine ({type_name.upper()} - {mode_desc})...")

        if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.expandvars(r"%LOCALAPPDATA%\ms-playwright")

        user_data_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "SintelisUtility", "p3ste_browser_profile")
        os.makedirs(user_data_dir, exist_ok=True)
        _cleanup_p3ste_browser_profile(user_data_dir)

        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            context = None
            last_err = None
            primary_err = None
            for ch in ["msedge", "msedge", "chrome", None]:
                try:
                    ch_label = f"Channel: {ch}" if ch else "Default Chromium"
                    context = p.chromium.launch_persistent_context(
                        user_data_dir=user_data_dir,
                        channel=ch,
                        headless=not show_browser,
                        viewport=None,
                        user_agent=headers.get("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
                        args=[
                            "--disable-blink-features=AutomationControlled",
                            "--no-sandbox",
                            "--disable-infobars"
                        ],
                        ignore_default_args=["--enable-automation"]
                    )
                    _add_p3ste_log("info", f"✓ Browser engine aktif ({ch_label}, Profile: Persistent).")
                    global _current_playwright_context
                    _current_playwright_context = context
                    break
                except Exception as b_err:
                    if ch in ("msedge", "chrome") and primary_err is None:
                        primary_err = b_err
                    last_err = primary_err or b_err
                    _cleanup_p3ste_browser_profile(user_data_dir)
                    time.sleep(0.8)
                    continue

            if not context:
                raise Exception(
                    f"Gagal menjalankan browser engine: {last_err}. "
                    "Pastikan Microsoft Edge atau Google Chrome terpasang di Windows."
                )

            # Injeksi cookie dari cURL jika ada
            if cookies:
                pw_cookies = []
                for ck, cv in cookies.items():
                    pw_cookies.append({
                        "name": ck,
                        "value": cv,
                        "url": "https://p3-ste.kai.id"
                    })
                try:
                    context.add_cookies(pw_cookies)
                except Exception as ce:
                    pass

            page = context.pages[0] if len(context.pages) > 0 else context.new_page()

            # 1. Buka halaman portal P3-STE sesuai mode
            if is_asset_mode:
                query_url = _build_p3ste_report_asset_url(
                    awal, akhir, type_val, parsed_assets[0],
                    daop=daop, resort=resort, hasil=hasil
                )
                _add_p3ste_log("info", f"Membuka portal P3-STE Mode Per Aset ({len(parsed_assets)} aset, {type_name.upper()})...")
            else:
                from urllib.parse import quote as _q
                query_url = f"https://p3-ste.kai.id/rekap_checklist?awal={awal.replace('/', '%2F')}&akhir={akhir.replace('/', '%2F')}&type={type_val}&asset=0&category=0&daop=1&resort=170&nipp=0&noasset=0&hasil={_q(hasil_norm, safe='')}&status=done"
                _add_p3ste_log("info", f"Membuka portal P3-STE ({type_name.upper()})...")
                _add_p3ste_log("info", f"Filter hasil: {hasil_norm}")
            
            page.goto(query_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2500)

            cur_url = page.url
            page_title = page.title()
            _add_p3ste_log("info", f"Halaman termuat: '{page_title}'")

            # Cek apakah berada di halaman Login
            is_login_page = _safe_evaluate(page, """() => {
                const hasLoginForm = document.querySelector('input#nipp, input[name="nipp"], input#kata_sandi, input[name="kata_sandi"], form[action*="auth"]');
                const hasDashboard = document.querySelector('#submited, #table, a[href*="logout"], a[href*="rekap_checklist"], .navbar-nav, .sidebar');
                if (hasDashboard) return false;
                return !!hasLoginForm || window.location.pathname === '/' || document.title.toLowerCase().includes('login');
            }""")

            if is_login_page:
                if not nipp or not password:
                    _add_p3ste_log("error", "⚠️ Sesi login habis dan data NIPP / Kata Sandi belum diatur.")
                    raise Exception("Sesi login kedaluwarsa. Silakan lengkapi NIPP dan Kata Sandi pada menu pengaturan akun.")

                _add_p3ste_log("info", f"🔐 Sesi belum aktif. Melakukan login otomatis untuk NIPP: {nipp}...")
                
                # Pastikan berada di URL login jika sempat terlempar
                if "rekap_checklist" not in page.url and "report_asset" not in page.url and "/auth" not in page.url and page.url.rstrip("/") != "https://p3-ste.kai.id":
                    page.goto("https://p3-ste.kai.id/", wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(1500)

                # Isi formulir login dan selesaikan captcha matematika secara otomatis
                fill_res = _safe_evaluate(page, f"""() => {{
                    const nippInp = document.querySelector('input#nipp, input[name="nipp"]');
                    const passInp = document.querySelector('input#kata_sandi, input[name="kata_sandi"]');
                    const cptInp = document.querySelector('input#captcha, input[name="captcha"]');
                    const cptRes = document.querySelector('input#cptres, input[name="cptres"]');
                    const spanMath = document.querySelector('span[style*="font-size"]');

                    if (!nippInp || !passInp || !cptInp) {{
                        return {{ ok: false, error: 'Elemen input form login tidak ditemukan di halaman website P3-STE.' }};
                    }}

                    nippInp.value = {json.dumps(nipp)};
                    nippInp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    nippInp.dispatchEvent(new Event('change', {{ bubbles: true }}));

                    passInp.value = {json.dumps(password)};
                    passInp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    passInp.dispatchEvent(new Event('change', {{ bubbles: true }}));

                    let captchaVal = "";
                    if (cptRes && cptRes.value) {{
                        captchaVal = cptRes.value.trim();
                    }} else if (spanMath) {{
                        try {{
                            const expr = spanMath.innerText.trim();
                            const parts = expr.split('+');
                            if (parts.length === 2) {{
                                captchaVal = String(parseInt(parts[0].trim()) + parseInt(parts[1].trim()));
                            }}
                        }} catch (e) {{}}
                    }}

                    cptInp.value = captchaVal;
                    cptInp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    cptInp.dispatchEvent(new Event('change', {{ bubbles: true }}));

                    return {{ ok: true, captcha: captchaVal }};
                }}""")

                if not fill_res or not fill_res.get("ok"):
                    err = fill_res.get("error") if fill_res else "Gagal mengisi input formulir login"
                    raise Exception(err)

                _add_p3ste_log("info", f"Form terisi (Captcha: {fill_res.get('captcha', '-')}). Mengirim autentikasi...")
                
                # Klik tombol submit Masuk
                try:
                    page.click('button[type="submit"], #form-login button')
                except Exception:
                    _safe_evaluate(page, "() => { document.querySelector('form#form-login')?.submit(); }")
                
                page.wait_for_timeout(3000)

                # Periksa apakah berhasil login atau muncul alert pesan error dari web
                login_check = _safe_evaluate(page, """() => {
                    const alertEl = document.querySelector('.alert-danger, .alert, .invalid-feedback, .text-danger, .error-message, .swal2-html-container');
                    let errText = alertEl ? alertEl.innerText.trim() : "";
                    const hasDashboard = document.querySelector('#submited, #table, a[href*="logout"], a[href*="rekap_checklist"], .navbar-nav, .sidebar');
                    const isLogged = !!hasDashboard || (!window.location.pathname.includes('auth') && window.location.pathname !== '/' && !document.title.toLowerCase().includes('login'));
                    return {
                        isLogged: isLogged,
                        errText: errText
                    };
                }""")

                if login_check and not login_check.get("isLogged"):
                    page.wait_for_timeout(2000)
                    login_check2 = _safe_evaluate(page, """() => {
                        const alertEl = document.querySelector('.alert-danger, .alert, .invalid-feedback, .text-danger, .error-message, .swal2-html-container');
                        let errText = alertEl ? alertEl.innerText.trim() : "";
                        const hasDashboard = document.querySelector('#submited, #table, a[href*="logout"], a[href*="rekap_checklist"], .navbar-nav, .sidebar');
                        return {
                            isLogged: !!hasDashboard,
                            errText: errText
                        };
                    }""")
                    if login_check2:
                        if login_check2.get("isLogged"):
                            login_check["isLogged"] = True
                        elif login_check2.get("errText"):
                            login_check["errText"] = login_check2.get("errText")

                if not login_check.get("isLogged"):
                    err_msg = login_check.get("errText")
                    if err_msg:
                        _add_p3ste_log("error", f"❌ Gagal Login dari Website P3-STE: {err_msg}")
                        raise Exception(f"P3-STE Menolak Login: {err_msg}")
                    else:
                        _add_p3ste_log("error", "❌ Gagal Login P3-STE: NIPP atau Kata Sandi salah / Sesi ditolak.")
                        raise Exception("Gagal Login P3-STE: NIPP atau Kata Sandi salah / Sesi ditolak.")

                _add_p3ste_log("success", f"✓ Login Berhasil untuk NIPP: {nipp}! Membuka halaman rekap...")
                page.goto(query_url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_timeout(2500)
            else:
                _add_p3ste_log("success", "✓ Sesi login profil browser masih aktif. Melanjutkan pengunduhan...")

            # Sinkronisasi cookie terbaru dari browser ke Requests session
            try:
                live_cookies = context.cookies(["https://p3-ste.kai.id"])
                for lc in live_cookies:
                    session.cookies.set(lc["name"], lc["value"], domain="p3-ste.kai.id")
            except Exception as se_err:
                _add_p3ste_log("warn", f"Sinkronisasi cookie session notice: {se_err}")

            if is_asset_mode:
                os.makedirs(target_folder, exist_ok=True)
                checkpoint_file = os.path.join(target_folder, ".p3ste_checkpoint.json")
                checkpoint_data = {}
                if os.path.isfile(checkpoint_file):
                    try:
                        with open(checkpoint_file, "r", encoding="utf-8") as cf:
                            checkpoint_data = json.load(cf)
                    except Exception:
                        checkpoint_data = {}

                if checkpoint_data:
                    _add_p3ste_log("info", f"📌 Ditemukan checkpoint {len(checkpoint_data)} file. Fitur Resume otomatis aktif.")

                downloaded_ids = set()
                session_filenames = set()
                failed_queue = []

                _run_p3ste_asset_mode(
                    page, context, session, parsed_assets,
                    awal, akhir, type_val, type_name,
                    daop, resort, hasil,
                    target_folder, checkpoint_data, checkpoint_file,
                    downloaded_ids, session_filenames, failed_queue
                )

                _run_p3ste_failed_retry(
                    context, target_folder, failed_queue,
                    checkpoint_data, checkpoint_file, session_filenames
                )

                if _p3ste_state["cancelled"]:
                    _add_p3ste_log("warn", "🛑 Pengunduhan dihentikan oleh pengguna.")
                else:
                    success_count = len(_p3ste_state["downloaded_files"])
                    _p3ste_state["total"] = success_count if _p3ste_state["total"] < success_count else _p3ste_state["total"]
                    _add_p3ste_log("success", f"🎉 Selesai! Berhasil memproses {success_count} file PDF dari {len(parsed_assets)} Nomor Aset.")

                try:
                    context.close()
                except Exception:
                    pass
                _current_playwright_context = None
                return

            # 1. Terapkan nilai filter pada form dan klik tombol filter
            _add_p3ste_log("info", "Memasukkan filter tanggal & jenis laporan...")
            _safe_evaluate(page, """(args) => {
                const { awal, akhir, typeVal, hasilVal } = args;
                const awalInp = document.querySelector('input[name="awal"], #awal, input[placeholder*="Awal"]');
                if (awalInp) {
                    awalInp.value = awal;
                    awalInp.dispatchEvent(new Event('input', { bubbles: true }));
                    awalInp.dispatchEvent(new Event('change', { bubbles: true }));
                }
                
                const akhirInp = document.querySelector('input[name="akhir"], #akhir, input[placeholder*="Akhir"]');
                if (akhirInp) {
                    akhirInp.value = akhir;
                    akhirInp.dispatchEvent(new Event('input', { bubbles: true }));
                    akhirInp.dispatchEvent(new Event('change', { bubbles: true }));
                }
                
                const typeSel = document.querySelector('select[name="type"], #type');
                if (typeSel) {
                    typeSel.value = typeVal;
                    typeSel.dispatchEvent(new Event('change', { bubbles: true }));
                }

                // Filter hasil: di halaman rekap berupa RADIO (name="hasil"),
                // bukan select. Nilai valid: "baik" | "tidak baik" | "null".
                const radios = document.querySelectorAll('input[type="radio"][name="hasil"]');
                if (radios.length && hasilVal) {
                    let matched = null;
                    radios.forEach(r => { if (r.value === hasilVal) matched = r; });
                    if (matched) {
                        matched.checked = true;
                        matched.dispatchEvent(new Event('input', { bubbles: true }));
                        matched.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                } else {
                    // Fallback untuk halaman per-Aset yang memakai select.
                    const hasilSel = document.querySelector('select[name="hasil"], #hasil, #filterHasilSelect');
                    if (hasilSel && hasilVal) {
                        const opts = Array.from(hasilSel.options || []).map(o => o.value);
                        if (opts.includes(hasilVal)) {
                            hasilSel.value = hasilVal;
                            hasilSel.dispatchEvent(new Event('input', { bubbles: true }));
                            hasilSel.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    }
                }
            }""", {"awal": awal, "akhir": akhir, "typeVal": type_val, "hasilVal": hasil_norm})

            clicked_filter = _safe_evaluate(page, """() => {
                const btn = document.querySelector('#submited, button[type="submit"], input[type="submit"], button.btn-primary');
                if (btn) {
                    btn.click();
                    return true;
                }
                return false;
            }""")
            if clicked_filter:
                _add_p3ste_log("info", "Tombol Filter diklik. Menunggu 10 data awal & tombol Cetak muncul di layar...")
            else:
                _add_p3ste_log("info", "Menunggu data tabel awal termuat...")

            # 2. Tunggu 10 data awal & tombol Cetak muncul di layar (seperti Gambar 3)
            initial_ready = False
            for _ in range(90):
                if _p3ste_state["cancelled"]: break
                page.wait_for_timeout(1000)
                row_status = _safe_evaluate(page, """() => {
                    // Cek kemunculan tombol Cetak pada tabel
                    const cetakBtns = Array.from(document.querySelectorAll('table tbody tr a, table tbody tr button, table tbody tr .btn-danger'))
                        .filter(b => b.innerText.trim().toLowerCase().includes('cetak') || (b.getAttribute('href') || '').includes('pdf') || (b.getAttribute('onclick') || '').includes('cetak'));
                    const trs = document.querySelectorAll('table tbody tr');
                    const empty = document.querySelector('.dataTables_empty');
                    const emptyText = empty ? empty.innerText.trim() : '';
                    if (empty && (emptyText.includes('Loading') || emptyText.includes('memuat') || emptyText.includes('...'))) {
                        return { ready: false, count: 0 };
                    }
                    if (cetakBtns.length > 0) {
                        return { ready: true, count: cetakBtns.length };
                    }
                    if (trs.length > 0 && !empty) {
                        return { ready: true, count: trs.length };
                    }
                    return { ready: false, count: 0 };
                }""") or {}
                
                if row_status.get("ready"):
                    _add_p3ste_log("success", f"✓ {row_status.get('count')} data awal & tombol Cetak berhasil tampil di layar.")
                    initial_ready = True
                    break

            if not initial_ready:
                _add_p3ste_log("warn", "Data awal belum terdeteksi. Mencoba melanjutkan...")

            page.wait_for_timeout(2000)

            # Sinkronisasi cookie live dari browser ke Requests session sebelum unduhan
            try:
                live_cookies = context.cookies(["https://p3-ste.kai.id"])
                for lc in live_cookies:
                    session.cookies.set(lc["name"], lc["value"], domain="p3-ste.kai.id")
                _add_p3ste_log("info", f"✓ Sesi browser terverifikasi ({len(live_cookies)} cookies).")
            except Exception as se_err:
                _add_p3ste_log("warn", f"Notice sinkronisasi cookie: {se_err}")

            # Diagnostik status tabel & Deteksi Total Data Target
            page_diag = _safe_evaluate(page, r"""() => {
                let total = 0;
                try {
                    if (typeof $ !== 'undefined' && $.fn && $.fn.DataTable) {
                        const tbls = Array.from(document.querySelectorAll('table'));
                        for (const t of tbls) {
                            if ($.fn.DataTable.isDataTable(t)) {
                                const info = $(t).DataTable().page.info();
                                if (info && info.recordsDisplay > 0) total = info.recordsDisplay;
                                else if (info && info.recordsTotal > 0) total = info.recordsTotal;
                                if (total > 0) break;
                            }
                        }
                    }
                } catch (e) {}

                const infoEl = document.querySelector('.dataTables_info, #table_info, [id*="_info"]');
                const infoText = infoEl ? infoEl.innerText : null;
                if (!total && infoText) {
                    const m = infoText.match(/(?:dari|of)\s+([\d.,]+)/i);
                    if (m) {
                        total = parseInt(m[1].replace(/[.,]/g, ''), 10) || 0;
                    }
                }

                const rows = document.querySelectorAll('#table tbody tr, table tbody tr');
                const emptyEl = document.querySelector('.dataTables_empty');
                return {
                    info: infoText,
                    total: total,
                    rowCount: (!emptyEl && rows.length > 0) ? rows.length : 0
                };
            }""") or {}
            
            if page_diag.get("info"):
                _add_p3ste_log("info", f"Status Tabel: {page_diag['info']}")

            detected_total = page_diag.get("total", 0)
            if detected_total > 0:
                _p3ste_state["total"] = detected_total
                _add_p3ste_log("info", f"📊 Terdeteksi target total: {detected_total} file checklist.")

            os.makedirs(target_folder, exist_ok=True)
            checkpoint_file = os.path.join(target_folder, ".p3ste_checkpoint.json")
            checkpoint_data = {}
            if os.path.isfile(checkpoint_file):
                try:
                    with open(checkpoint_file, "r", encoding="utf-8") as cf:
                        checkpoint_data = json.load(cf)
                except Exception:
                    checkpoint_data = {}

            if checkpoint_data:
                _add_p3ste_log("info", f"📌 Ditemukan checkpoint {len(checkpoint_data)} file. Fitur Resume otomatis aktif.")

            # Gunakan halaman besar agar rekap 205 data hanya butuh dua transisi.
            _safe_evaluate(page, """() => {
                try {
                    const tbl = Array.from(document.querySelectorAll('table')).find(t =>
                        typeof $ !== 'undefined' && $.fn && $.fn.DataTable && $.fn.DataTable.isDataTable(t));
                    if (!tbl) return false;
                    const dt = $(tbl).DataTable();
                    if (dt.page.len() !== 100) dt.page.len(100).draw('page');
                    const len = document.querySelector("select[name$='_length']");
                    if (len) len.value = '100';
                    return true;
                } catch (e) { return false; }
            }""")
            for _ in range(30):
                if _p3ste_state["cancelled"]:
                    break
                page.wait_for_timeout(1000)
                page_length = _safe_evaluate(page, """() => {
                    try {
                        if (typeof $ !== 'undefined' && $.fn && $.fn.DataTable) {
                            for (const t of document.querySelectorAll('table'))
                                if ($.fn.DataTable.isDataTable(t)) return $(t).DataTable().page.len();
                        }
                    } catch (e) {}
                    return 0;
                }""") or 0
                if page_length == 100:
                    _add_p3ste_log("info", "Pagination DataTables disetel ke 100 baris per halaman.")
                    break

            page_index = 1
            total_downloaded = 0
            downloaded_ids = set()
            session_filenames = set()
            failed_queue = []

            while True:
                if _p3ste_state["cancelled"]:
                    _add_p3ste_log("warn", "Pengunduhan dibatalkan pengguna.")
                    break

                _add_p3ste_log("info", f"--- Memproses Halaman {page_index} ---")
                
                # Tunggu agar baris data di halaman aktif siap
                for _ in range(30):
                    rows_ready = _safe_evaluate(page, """() => {
                        const trs = document.querySelectorAll('#table tbody tr, table tbody tr');
                        if (trs.length === 0 || document.querySelector('.dataTables_empty')) return 0;
                        return trs.length;
                    }""") or 0
                    if rows_ready > 0:
                        break
                    page.wait_for_timeout(1000)

                # Re-evaluasi total data jika saat pre-check awal tabel belum selesai dimuat
                if _p3ste_state["total"] <= 10:
                    late_diag = _safe_evaluate(page, r"""() => {
                        let total = 0;
                        try {
                            if (typeof $ !== 'undefined' && $.fn && $.fn.DataTable) {
                                const tbls = Array.from(document.querySelectorAll('table'));
                                for (const t of tbls) {
                                    if ($.fn.DataTable.isDataTable(t)) {
                                        const info = $(t).DataTable().page.info();
                                        if (info && info.recordsDisplay > 0) total = info.recordsDisplay;
                                        else if (info && info.recordsTotal > 0) total = info.recordsTotal;
                                        if (total > 0) break;
                                    }
                                }
                            }
                        } catch (e) {}
                        const infoEl = document.querySelector('.dataTables_info, #table_info, [id*="_info"]');
                        const infoText = infoEl ? infoEl.innerText : null;
                        if (!total && infoText) {
                            const m = infoText.match(/(?:dari|of)\s+([\d.,]+)/i);
                            if (m) total = parseInt(m[1].replace(/[.,]/g, ''), 10) || 0;
                        }
                        return { info: infoText, total: total };
                    }""") or {}
                    late_total = late_diag.get("total", 0)
                    if late_total > _p3ste_state["total"]:
                        _p3ste_state["total"] = late_total
                        if late_diag.get("info"):
                            _add_p3ste_log("info", f"Status Tabel: {late_diag['info']}")
                        _add_p3ste_log("info", f"📊 Terdeteksi target total: {late_total} file checklist.")

                # Pastikan cookie Requests session selalu up-to-date
                try:
                    cur_cookies = context.cookies(["https://p3-ste.kai.id"])
                    for cc in cur_cookies:
                        session.cookies.set(cc["name"], cc["value"], domain="p3-ste.kai.id")
                except Exception:
                    pass

                # Ekstrak ID/Link PDF valid (6-8 digit ID checklist)
                pdf_items = _safe_evaluate(page, r"""(typeName) => {
                    const items = [];
                    const seen = new Set();

                    function extractRowDate(tr) {
                        if (!tr) return '';
                        const tds = tr.querySelectorAll('td');
                        for (let i = 0; i < Math.min(tds.length, 4); i++) {
                            const txt = (tds[i].innerText || '').trim();
                            const dm = txt.match(/(\d{2})[/-](\d{2})[/-](\d{4})/);
                            if (dm) {
                                return `${dm[1]}-${dm[2]}-${dm[3]}`;
                            }
                        }
                        return '';
                    }
                    
                    // 1. Ekstrak dari link atau button cetak
                    const els = document.querySelectorAll('#table tbody tr a, #table tbody tr button, #table tbody tr [onclick], table tbody tr a, table tbody tr button');
                    els.forEach(el => {
                        const href = el.getAttribute('href') || '';
                        const onclick = el.getAttribute('onclick') || '';
                        const dataUrl = el.getAttribute('data-url') || el.getAttribute('data-href') || '';
                        const dataId = el.getAttribute('data-id') || '';
                        const combined = `${href} ${onclick} ${dataUrl} ${dataId}`;
                        
                        const m = combined.match(/exports\/pdf\/(\d{4,8})/i) || combined.match(/checklist.*?(\d{5,8})/i) || onclick.match(/['"](\d{5,8})['"]/);
                        let fid = null;
                        if (m) {
                            fid = m[1];
                        } else if (/^\d{5,8}$/.test(dataId)) {
                            fid = dataId;
                        }

                        if (fid && !seen.has(fid)) {
                            seen.add(fid);
                            const rowDate = extractRowDate(el.closest('tr'));
                            items.push({
                                id: fid,
                                url: `https://p3-ste.kai.id/cetak_checklist/report/${typeName}/exports/pdf/${fid}?false`,
                                date: rowDate
                            });
                        }
                    });
                    
                    // 2. Fallback: Ekstrak dari teks ID 6 digit di dalam baris tabel
                    if (items.length === 0) {
                        document.querySelectorAll('#table tbody tr, table tbody tr').forEach(tr => {
                            if (tr.querySelector('.dataTables_empty')) return;
                            const txt = tr.innerText || '';
                            const m = txt.match(/\b(\d{6,8})\b/);
                            if (m && !seen.has(m[1])) {
                                seen.add(m[1]);
                                const rowDate = extractRowDate(tr);
                                items.push({
                                    id: m[1],
                                    url: `https://p3-ste.kai.id/cetak_checklist/report/${typeName}/exports/pdf/${m[1]}?false`,
                                    date: rowDate
                                });
                            }
                        });
                    }
                    
                    return items;
                }""", type_name) or []

                # Filter item baru yang belum diunduh
                new_page_pdfs = [item for item in pdf_items if item["id"] not in downloaded_ids]
                _add_p3ste_log("info", f"Halaman {page_index}: Ditemukan {len(new_page_pdfs)} file PDF.")

                if len(new_page_pdfs) == 0:
                    # Beri kesempatan sekali lagi jika target data belum tercapai
                    if _p3ste_state["total"] > 0 and total_downloaded < _p3ste_state["total"]:
                        page.wait_for_timeout(2500)
                        pdf_items_retry = _safe_evaluate(page, r"""(typeName) => {
                            const items = [];
                            const seen = new Set();

                            function extractRowDate(tr) {
                                if (!tr) return '';
                                const tds = tr.querySelectorAll('td');
                                for (let i = 0; i < Math.min(tds.length, 4); i++) {
                                    const txt = (tds[i].innerText || '').trim();
                                    const dm = txt.match(/(\d{2})[/-](\d{2})[/-](\d{4})/);
                                    if (dm) {
                                        return `${dm[1]}-${dm[2]}-${dm[3]}`;
                                    }
                                }
                                return '';
                            }

                            const els = document.querySelectorAll('#table tbody tr a, #table tbody tr button, #table tbody tr [onclick], table tbody tr a, table tbody tr button');
                            els.forEach(el => {
                                const href = el.getAttribute('href') || '';
                                const onclick = el.getAttribute('onclick') || '';
                                const dataUrl = el.getAttribute('data-url') || el.getAttribute('data-href') || '';
                                const dataId = el.getAttribute('data-id') || '';
                                const combined = `${href} ${onclick} ${dataUrl} ${dataId}`;
                                
                                const m = combined.match(/exports\/pdf\/(\d{4,8})/i) || combined.match(/checklist.*?(\d{5,8})/i) || onclick.match(/['"](\d{5,8})['"]/);
                                let fid = null;
                                if (m) {
                                    fid = m[1];
                                } else if (/^\d{5,8}$/.test(dataId)) {
                                    fid = dataId;
                                }

                                if (fid && !seen.has(fid)) {
                                    seen.add(fid);
                                    const rowDate = extractRowDate(el.closest('tr'));
                                    items.push({
                                        id: fid,
                                        url: `https://p3-ste.kai.id/cetak_checklist/report/${typeName}/exports/pdf/${fid}?false`,
                                        date: rowDate
                                    });
                                }
                            });
                            if (items.length === 0) {
                                document.querySelectorAll('#table tbody tr, table tbody tr').forEach(tr => {
                                    if (tr.querySelector('.dataTables_empty')) return;
                                    const txt = tr.innerText || '';
                                    const m = txt.match(/\b(\d{6,8})\b/);
                                    if (m && !seen.has(m[1])) {
                                        seen.add(m[1]);
                                        const rowDate = extractRowDate(tr);
                                        items.push({
                                            id: m[1],
                                            url: `https://p3-ste.kai.id/cetak_checklist/report/${typeName}/exports/pdf/${m[1]}?false`,
                                            date: rowDate
                                        });
                                    }
                                });
                            }
                            return items;
                        }""", type_name) or []
                        new_page_pdfs = [item for item in pdf_items_retry if item["id"] not in downloaded_ids]
                        if len(new_page_pdfs) > 0:
                            _add_p3ste_log("info", f"Halaman {page_index} (Retry): Ditemukan {len(new_page_pdfs)} file PDF.")

                    if len(new_page_pdfs) == 0:
                        _add_p3ste_log("info", "Tidak ada file PDF baru pada halaman ini. Selesai.")
                        break

                downloaded_on_this_page = 0
                for item in new_page_pdfs:
                    if _p3ste_state["cancelled"]: break
                    fid = item["id"]
                    pdf_url = item["url"]
                    downloaded_ids.add(fid)
                    
                    total_downloaded += 1
                    _p3ste_state["current"] = total_downloaded

                    # 1. Cek dari file checkpoint
                    cached_entry = checkpoint_data.get(str(fid))
                    if cached_entry:
                        c_name = cached_entry.get("name", f"checklist_{fid}.pdf")
                        c_path = os.path.join(target_folder, c_name)
                        if c_name not in session_filenames and os.path.isfile(c_path) and os.path.getsize(c_path) > 1000:
                            fsize = os.path.getsize(c_path)
                            _p3ste_state["downloaded_files"].append({
                                "name": c_name,
                                "path": c_path,
                                "size": fsize
                            })
                            session_filenames.add(c_name)
                            _add_p3ste_log("info", f"⏭️ [{total_downloaded}] {c_name} (Sudah ada, dilewati)")
                            continue

                    # 2. Cek apakah file fisik checklist_{fid}.pdf sudah ada di folder
                    default_fn = f"checklist_{fid}.pdf"
                    default_path = os.path.join(target_folder, default_fn)
                    if default_fn not in session_filenames and os.path.isfile(default_path) and os.path.getsize(default_path) > 1000:
                        fsize = os.path.getsize(default_path)
                        checkpoint_data[str(fid)] = {"name": default_fn, "size": fsize}
                        _p3ste_state["downloaded_files"].append({
                            "name": default_fn,
                            "path": default_path,
                            "size": fsize
                        })
                        session_filenames.add(default_fn)
                        _add_p3ste_log("info", f"⏭️ [{total_downloaded}] {default_fn} (Sudah ada di folder, dilewati)")
                        continue

                    # Unduh via context.request dengan Retry Otomatis
                    fn = default_fn
                    download_success = False
                    last_err = ""
                    max_attempts = 4

                    for attempt in range(max_attempts):
                        if _p3ste_state["cancelled"]: break
                        try:
                            fresp = context.request.get(pdf_url, timeout=35000)
                            if fresp.status == 200:
                                body = fresp.body()
                                if body[:4] == b"%PDF":
                                    cd = fresp.headers.get("content-disposition", "")
                                    if "filename=" in cd:
                                        cd_fn = re.search(r'filename=["\']?([^"\';]+)["\']?', cd)
                                        if cd_fn:
                                            fn = cd_fn.group(1).strip().strip('"').strip("'")

                                    # Koreksi tanggal filename jika berbeda dari kolom Tanggal tabel web
                                    table_date = item.get("date")
                                    corrected_fn, orig_date = _correct_filename_date(fn, table_date)
                                    if orig_date:
                                        _add_p3ste_log("warn", f"⚠️ Koreksi Tanggal [{orig_date} → {table_date}]: Nama file server '{fn}' disesuaikan dengan tanggal tabel web.")
                                        fn = corrected_fn

                                    fn, out_path = _write_unique_bytes(target_folder, fn, body, session_filenames)
                                    if not fn:
                                        _add_p3ste_log("warn", "⏭️ dilewati — sedang ditulis pekerjaan lain.")
                                        continue

                                    file_size = len(body)
                                    session_filenames.add(fn)
                                    checkpoint_data[str(fid)] = {"name": fn, "size": file_size}
                                    try:
                                        with open(checkpoint_file, "w", encoding="utf-8") as cf:
                                            json.dump(checkpoint_data, cf, indent=2)
                                    except Exception:
                                        pass

                                    _p3ste_state["downloaded_files"].append({
                                        "name": fn,
                                        "path": out_path,
                                        "size": file_size
                                    })
                                    retry_tag = f" (setelah coba ulang ke-{attempt})" if attempt > 0 else ""
                                    _add_p3ste_log("success", f"✓ [{total_downloaded}] Tersimpan: {fn} ({file_size // 1024} KB){retry_tag}")
                                    download_success = True
                                    downloaded_on_this_page += 1
                                    break
                                else:
                                    last_err = "Bukan file PDF valid"
                            elif fresp.status in (500, 502, 503, 504, 429, 408):
                                last_err = f"HTTP {fresp.status}"
                                if attempt < max_attempts - 1:
                                    sleep_sec = 2.0 * (attempt + 1)
                                    _add_p3ste_log("warn", f"⚠️ [{total_downloaded}] {fn}: {last_err} - Server sibuk, mencoba ulang ({attempt + 1}/{max_attempts}) dalam {sleep_sec:.0f} detik...")
                                    time.sleep(sleep_sec)
                                    continue
                            else:
                                last_err = f"HTTP {fresp.status}"
                                break
                        except Exception as fe:
                            last_err = str(fe)
                            if "has been closed" in last_err.lower() or "target closed" in last_err.lower():
                                raise Exception("Jendela browser Edge ditutup paksa saat pengunduhan berlangsung. Silakan klik Mulai Download kembali untuk melanjutkan dari checkpoint.")
                            if attempt < max_attempts - 1:
                                sleep_sec = 2.0 * (attempt + 1)
                                _add_p3ste_log("warn", f"⚠️ [{total_downloaded}] {fn}: Error koneksi ({last_err}) - Mencoba ulang ({attempt + 1}/{max_attempts}) dalam {sleep_sec:.0f} detik...")
                                time.sleep(sleep_sec)
                                continue

                    if not download_success and not _p3ste_state["cancelled"]:
                        _add_p3ste_log("error", f"✗ [{total_downloaded}] {fn}: {last_err} (Gagal pada putaran pertama, akan dicoba ulang di akhir)")
                        failed_queue.append({
                            "id": fid,
                            "url": pdf_url,
                            "default_fn": default_fn,
                            "last_err": last_err,
                            "date": item.get("date")
                        })

                    if total_downloaded > _p3ste_state["total"]:
                        _p3ste_state["total"] = total_downloaded

                old_first_ids = {str(item.get("id")) for item in new_page_pdfs[:5] if item.get("id")}

                # Jika seluruh file di halaman ini dilewati secara instan dari checkpoint (<10ms),
                # beri jeda stabilisasi 2 detik agar DataTables selesai mengikat event pagination.
                if downloaded_on_this_page == 0:
                    page.wait_for_timeout(2000)

                # Pengecekan halaman selanjutnya (Next Page) dengan retry cerdas (selalu 3x)
                max_next_retries = 3
                page_changed = False

                for next_attempt in range(max_next_retries):
                    if _p3ste_state["cancelled"]:
                        break

                    if next_attempt:
                        page.wait_for_timeout(next_attempt * 10000)

                    can_go_next = _safe_evaluate(page, """(args) => {
                        // 1. Prioritaskan DataTables API langsung jika tersedia
                        try {
                            if (typeof $ !== 'undefined' && $.fn && $.fn.DataTable) {
                                const tables = Array.from(document.querySelectorAll('table'));
                                for (const tbl of tables) {
                                    if ($.fn.DataTable.isDataTable(tbl)) {
                                        const dt = $(tbl).DataTable();
                                        const info = dt.page.info();
                                        if (info && info.pages > 1 && info.page < info.pages - 1) {
                                            if (args.jump) dt.page(info.page + 1).draw('page');
                                            else dt.page('next').draw('page');
                                            return { hasNext: true, page: info.page + 2, totalPages: info.pages, method: 'api' };
                                        }
                                    }
                                }
                            }
                        } catch (e) {}
                        // 2. Fallback Cek DOM Tombol Next spesifik DataTables
                        const nextLi = document.querySelector('li#table_next, #table_next, li.paginate_button.next, #tblData_next');
                        if (nextLi && !nextLi.classList.contains('disabled') && nextLi.getAttribute('aria-disabled') !== 'true') {
                            const a = nextLi.querySelector('a') || nextLi;
                            a.click();
                            return { hasNext: true, method: 'dom' };
                        }
                        return { hasNext: false };
                    }""", {"jump": next_attempt == max_next_retries - 1}) or {}

                    if not can_go_next.get("hasNext"):
                        # Jika menurut indikator halaman habis tapi target belum terpenuhi, tunggu 2.5s lalu periksa ulang
                        if _p3ste_state["total"] > 0 and total_downloaded < _p3ste_state["total"] and next_attempt < max_next_retries - 1:
                            _add_p3ste_log("warn", f"⏳ Memverifikasi status pagination ({total_downloaded}/{_p3ste_state['total']} data)...")
                            page.wait_for_timeout(2500)
                            continue
                        _add_p3ste_log("info", "Mencapai halaman terakhir.")
                        break

                    if next_attempt == 0:
                        _add_p3ste_log("info", f"Mengeklik 'Selanjutnya' ke Halaman {page_index + 1}...")
                    else:
                        _add_p3ste_log("warn", f"Mencoba ulang pagination ke Halaman {page_index + 1} (Percobaan {next_attempt + 1}/{max_next_retries})...")

                    # Jangan kirim request kedua saat AJAX sebelumnya masih berjalan.
                    for wait_sec in range(60):
                        if _p3ste_state["cancelled"]: break
                        page.wait_for_timeout(1000)
                        cur_first_ids = _safe_evaluate(page, r"""() => {
                            const ids = [];
                            const rows = document.querySelectorAll('#table tbody tr, table tbody tr');
                            for (const tr of Array.from(rows).slice(0, 5)) {
                                if (tr.querySelector('.dataTables_empty')) continue;
                                const m = (tr.innerHTML || '').match(/exports\/pdf\/(\d{4,8})|['"](\d{5,8})['"]/i);
                                const txtMatch = (tr.innerText || '').match(/\b(\d{6,8})\b/);
                                const id = m ? (m[1] || m[2]) : (txtMatch ? txtMatch[1] : null);
                                if (id) ids.push(String(id));
                            }
                            return ids;
                        }""")
                        if cur_first_ids and any(row_id not in old_first_ids for row_id in cur_first_ids):
                            page_changed = True
                            break

                    if page_changed:
                        break

                if not page_changed:
                    if _p3ste_state["total"] > 0 and total_downloaded < _p3ste_state["total"]:
                        msg = f"Pagination gagal: berhenti di {total_downloaded} dari target {_p3ste_state['total']} data; halaman berikutnya tidak berubah setelah 3 percobaan."
                        _p3ste_state["error"] = msg
                        _add_p3ste_log("error", msg)
                    else:
                        _add_p3ste_log("info", "Halaman berikutnya tidak memuat data baru. Selesai.")
                    break

                page_index += 1
                page.wait_for_timeout(1500)

            # Putaran Kedua: Coba ulang file yang sempat gagal pada putaran pertama
            _run_p3ste_failed_retry(
                context, target_folder, failed_queue,
                checkpoint_data, checkpoint_file, session_filenames
            )

            if _p3ste_state["cancelled"]:
                _add_p3ste_log("warn", "🛑 Pengunduhan dihentikan oleh pengguna.")
            else:
                success_count = len(_p3ste_state['downloaded_files'])
                target_tot = _p3ste_state['total']
                if target_tot > 0 and success_count >= target_tot:
                    _add_p3ste_log("success", f"🎉 Selesai! Semua {success_count} dari {target_tot} file PDF berhasil diunduh 100%.")
                else:
                    if _p3ste_state.get("error"):
                        _add_p3ste_log("error", f"Tidak lengkap: {success_count} dari target {target_tot} file PDF.")
                    else:
                        _add_p3ste_log("success", f"Selesai! Berhasil mengunduh total {success_count} file PDF dari semua halaman.")

            try:
                context.close()
            except Exception:
                pass
            _current_playwright_context = None

    except Exception as e:
        if _p3ste_state["cancelled"]:
            _add_p3ste_log("warn", "🛑 Semua proses berhasil dihentikan oleh pengguna.")
        else:
            _p3ste_state["error"] = str(e)
            _add_p3ste_log("error", f"FATAL ERROR: {e}")
    finally:
        _current_playwright_context = None
        _p3ste_state["running"] = False
        _cleanup_p3ste_browser_profile()


def on_restored():
    """Keep state intact. No page reload — env flags already prevent blank screen."""
    global _was_minimized
    _log(f"🟢 EVENT: restored (was_minimized={_was_minimized})")
    _was_minimized = False


_dialog_lock = threading.Lock()

def _pick_folder_native():
    """Buka dialog pemilihan folder di Windows:
    1. Tkinter askdirectory (Topmost, native OS dialog, paling stabil & cepat)
    2. pywebview create_file_dialog (jika native window aktif)
    3. PowerShell WinForms fallback
    """
    # 1. Tkinter (Topmost dialog)
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder = filedialog.askdirectory(title="Pilih Folder")
        root.destroy()
        if folder and os.path.isdir(folder):
            return os.path.normpath(folder)
        # Jika user membatalkan (Cancel / Tutup window), jangan lanjutkan ke fallback
        return None
    except Exception as e:
        _log(f"Tkinter folder picker notice: {e}")

    # 2. Coba via pywebview jika window aktif
    try:
        if getattr(webview, 'windows', None) and len(webview.windows) > 0:
            dialog_type = getattr(webview.FileDialog, 'FOLDER', getattr(webview, 'FOLDER_DIALOG', 2))
            result = webview.windows[0].create_file_dialog(dialog_type)
            if result and len(result) > 0 and result[0]:
                return os.path.normpath(result[0])
            # User membatalkan dialog pywebview
            return None
    except Exception as e:
        _log(f"WebView file dialog notice: {e}")

    # 3. Fallback via PowerShell WinForms
    try:
        import subprocess
        ps_cmd = [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            "Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.FolderBrowserDialog; $f.Description = 'Pilih Folder Penyimpanan'; $f.ShowNewFolderButton = $true; if($f.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK){ [Console]::Out.Write($f.SelectedPath) }"
        ]
        res = subprocess.run(
            ps_cmd,
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        )
        path = res.stdout.strip()
        if path and os.path.isdir(path):
            return os.path.normpath(path)
        return None
    except Exception as e:
        _log(f"PowerShell folder dialog fallback error: {e}")

    return None


def _pick_file_native():
    """Buka dialog pemilihan file di Windows:
    1. Tkinter askopenfilename (Topmost)
    2. pywebview create_file_dialog OPEN
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        fpath = filedialog.askopenfilename(
            title="Pilih Berkas PDF atau schedule.json",
            filetypes=[("PDF atau JSON", "*.pdf;*.json"), ("Semua Berkas", "*.*")]
        )
        root.destroy()
        if fpath and os.path.isfile(fpath):
            return os.path.normpath(fpath)
        # Jika user membatalkan (Cancel / Tutup window), jangan lanjut fallback
        return None
    except Exception as e:
        _log(f"Tkinter file picker notice: {e}")

    try:
        if getattr(webview, 'windows', None) and len(webview.windows) > 0:
            dialog_type = getattr(webview.FileDialog, 'OPEN', getattr(webview, 'OPEN_DIALOG', 10))
            result = webview.windows[0].create_file_dialog(
                dialog_type,
                file_types=("PDF & JSON (*.pdf;*.json)", "Semua Berkas (*.*)")
            )
            if result and len(result) > 0 and result[0]:
                return os.path.normpath(result[0])
            return None
    except Exception as e:
        _log(f"WebView file dialog notice: {e}")

    return None


def _pick_files_native():
    """Buka dialog pemilihan multiple file di Windows:
    1. Tkinter askopenfilenames (Topmost)
    2. pywebview create_file_dialog OPEN allow_multiple=True
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        fpaths = filedialog.askopenfilenames(
            title="Pilih Berkas PDF",
            filetypes=[("Berkas PDF", "*.pdf"), ("Semua Berkas", "*.*")]
        )
        root.destroy()
        if fpaths:
            return [os.path.normpath(f) for f in fpaths if os.path.isfile(f)]
        # Jika user membatalkan (Cancel / Tutup window), jangan lanjut fallback
        return []
    except Exception as e:
        _log(f"Tkinter multi file picker notice: {e}")

    try:
        if getattr(webview, 'windows', None) and len(webview.windows) > 0:
            dialog_type = getattr(webview.FileDialog, 'OPEN', getattr(webview, 'OPEN_DIALOG', 10))
            result = webview.windows[0].create_file_dialog(
                dialog_type,
                allow_multiple=True,
                file_types=("Berkas PDF (*.pdf)", "Semua Berkas (*.*)")
            )
            if result:
                if isinstance(result, (list, tuple)):
                    return [os.path.normpath(f) for f in result if os.path.isfile(f)]
                elif os.path.isfile(result):
                    return [os.path.normpath(result)]
            return []
    except Exception as e:
        _log(f"WebView multi file dialog notice: {e}")

    return []



def _pick_json_file_native(title="Pilih Berkas Cadangan Preset (*.json)"):
    """Buka dialog pemilihan berkas JSON cadangan di Windows."""
    # 1. Tkinter (Topmost)
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        fpath = filedialog.askopenfilename(
            title=title,
            filetypes=[("JSON Files", "*.json"), ("Semua Berkas", "*.*")]
        )
        root.destroy()
        if fpath and os.path.isfile(fpath):
            return os.path.normpath(fpath)
        # Jika user membatalkan (Cancel / Tutup window), jangan lanjut fallback
        return None
    except Exception as e:
        _log(f"Tkinter JSON picker notice: {e}")

    # 2. pywebview file dialog
    try:
        if getattr(webview, 'windows', None) and len(webview.windows) > 0:
            dialog_type = getattr(webview.FileDialog, 'OPEN', getattr(webview, 'OPEN_DIALOG', 10))
            result = webview.windows[0].create_file_dialog(
                dialog_type,
                file_types=("JSON Files (*.json)", "Semua Berkas (*.*)")
            )
            if result and len(result) > 0 and result[0]:
                return os.path.normpath(result[0])
            return None
    except Exception as e:
        _log(f"WebView JSON dialog notice: {e}")

    # 3. PowerShell WinForms OpenFileDialog fallback
    try:
        ps_cmd = [
            "powershell.exe",
            "-NoProfile",
            "-Sta",
            "-Command",
            f"Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.OpenFileDialog; $f.Title = '{title}'; $f.Filter = 'JSON Files (*.json)|*.json|All files (*.*)|*.*'; if($f.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK){{ [Console]::Out.Write($f.FileName) }}"
        ]
        res = subprocess.run(
            ps_cmd,
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        )
        path = res.stdout.strip()
        if path and os.path.isfile(path):
            return os.path.normpath(path)
        return None
    except Exception as ps_err:
        _log(f"PowerShell JSON open dialog notice: {ps_err}")

    return None


def _save_file_dialog_native(default_name):
    """Opens a native Windows Save As file dialog."""
    ext = os.path.splitext(default_name)[1].lower()
    if ext == ".xlsx":
        webview_types = ('Excel Files (*.xlsx)', 'All files (*.*)')
        tk_types = [("Excel Files", "*.xlsx"), ("All Files", "*.*")]
        ps_filter = 'Excel Files (*.xlsx)|*.xlsx|All files (*.*)|*.*'
    elif ext == ".json":
        webview_types = ('JSON Files (*.json)', 'All files (*.*)')
        tk_types = [("JSON Files", "*.json"), ("All Files", "*.*")]
        ps_filter = 'JSON Files (*.json)|*.json|All files (*.*)|*.*'
    else:
        webview_types = ('All files (*.*)',)
        tk_types = [("All Files", "*.*")]
        ps_filter = 'All files (*.*)|*.*'

    # 1. Coba via pywebview jika window aktif (Native Windows FileDialog)
    try:
        if getattr(webview, 'windows', None) and len(webview.windows) > 0:
            dialog_type = getattr(webview.FileDialog, 'SAVE', getattr(webview, 'SAVE_DIALOG', 30))
            result = webview.windows[0].create_file_dialog(
                dialog_type,
                save_filename=default_name,
                file_types=webview_types
            )
            if result:
                if isinstance(result, (list, tuple)) and len(result) > 0:
                    return os.path.normpath(result[0])
                elif isinstance(result, str):
                    return os.path.normpath(result)
            return None
    except Exception as e:
        _log(f"WebView save dialog notice: {e}")

    # 2. Coba via Tkinter (Dev mode jika tkinter tersedia)
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.asksaveasfilename(
            initialfile=default_name,
            filetypes=tk_types,
            defaultextension=ext
        )
        root.destroy()
        if path:
            return os.path.normpath(path)
        # Jika user membatalkan (Cancel), jangan lanjut fallback
        return None
    except Exception as e:
        _log(f"Tkinter save dialog notice: {e}")

    # 3. Fallback via PowerShell WinForms
    try:
        ps_cmd = [
            "powershell.exe",
            "-NoProfile",
            "-Sta",
            "-Command",
            f"Add-Type -AssemblyName System.Windows.Forms; $f = New-Object System.Windows.Forms.SaveFileDialog; $f.FileName = '{default_name}'; $f.Filter = '{ps_filter}'; if($f.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK){{ [Console]::Out.Write($f.FileName) }}"
        ]
        res = subprocess.run(
            ps_cmd,
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        )
        path = res.stdout.strip()
        if path:
            return os.path.normpath(path)
    except Exception as ps_err:
        _log(f"PowerShell save dialog notice: {ps_err}")

    return None


def get_active_pegawai_config(preset_id=None):
    """
    Mengambil konfigurasi pegawai aktif berdasarkan preset_id (jika diberikan),
    atau active_preset_id dari employee_presets.json, atau fallback ke daftar_pegawai.json.
    """
    cand_presets = [
        os.path.join(APP_DATA_DIR, "employee_presets.json"),
        os.path.join(ENGINE_DIR, "employee_presets.json"),
        os.path.join(BASE_DIR, "config", "employee_presets.json"),
    ]
    presets_data = {}
    for cp in cand_presets:
        if os.path.isfile(cp):
            try:
                with open(cp, "r", encoding="utf-8") as f:
                    presets_data = json.load(f)
                break
            except Exception:
                pass

    target_pid = preset_id or presets_data.get("active_preset_id")
    if target_pid and "presets" in presets_data:
        for p in presets_data["presets"]:
            if p.get("id") == target_pid and p.get("data"):
                return p["data"], p.get("name", "Preset Kustom")

    cand_pegawai = [
        os.path.join(APP_DATA_DIR, "daftar_pegawai.json"),
        os.path.join(ENGINE_DIR, "daftar_pegawai.json"),
        os.path.join(BASE_DIR, "config", "daftar_pegawai.json"),
    ]
    for cp in cand_pegawai:
        if os.path.isfile(cp):
            try:
                with open(cp, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    first_pname = presets_data.get("presets", [{}])[0].get("name", "Standar") if presets_data.get("presets") else "Standar"
                    return d, first_pname
            except Exception:
                pass

    try:
        from timemark_engine.employee_manager import load_pegawai_config
        return load_pegawai_config(), "Standar"
    except Exception:
        return {}, "Standar"


def _resolve_photo_directories(folder_path: str) -> tuple[str, str, str]:
    """
    Menentukan direktori root, direktori foto mentah (03_export_foto / 03_photos_export),
    dan direktori foto editan (04_photos_edited) tanpa membuat folder baru secara paksa
    (read-only resolution agar pemilihan folder PDF 2026/2025 tidak memunculkan folder 03/04).
    """
    if not folder_path:
        folder_path = os.path.join(os.path.expanduser("~"), "Documents", "Sintelis", "03_export_foto")

    norm = os.path.normpath(folder_path)
    base_name = os.path.basename(norm).lower()

    if base_name in ("03_export_foto", "03_photos_export", "04_photos_edited", "04_foto_edited", "04_time", "04_koordinat", "05_pdf_merged"):
        export_root = os.path.dirname(norm)
    else:
        export_root = norm

    # 1. Cari path folder 03 (foto mentah) tanpa membuat direktori di disk
    dir_raw = None
    for cand_name in ["03_export_foto", "03_photos_export"]:
        cand = os.path.join(export_root, cand_name)
        if os.path.isdir(cand):
            dir_raw = cand
            break

    if not dir_raw:
        if base_name in ("03_export_foto", "03_photos_export") and os.path.isdir(norm):
            dir_raw = norm
        elif os.path.isdir(norm) and any(os.path.isdir(os.path.join(norm, d)) for d in os.listdir(norm) if not d.startswith(".")):
            dir_raw = norm
        else:
            dir_raw = os.path.join(export_root, "03_export_foto")

    # 2. Cari path folder 04 (foto editan) tanpa membuat direktori di disk
    dir_edited = None
    for cand_name in ["04_photos_edited", "04_foto_edited"]:
        cand = os.path.join(export_root, cand_name)
        if os.path.isdir(cand):
            dir_edited = cand
            break

    if not dir_edited:
        dir_edited = os.path.join(export_root, "04_photos_edited")

    return export_root, dir_raw, dir_edited


def _photo_dirs_conflict(raw_dir, edited_dir):
    """Konflik folder foto mentah vs hasil edit (selaras pipeline_runner)."""
    def _identity(path_value):
        raw_path = str(path_value or "").strip()
        if not raw_path:
            return ""
        resolved = os.path.abspath(os.path.normpath(raw_path))
        return os.path.normcase(os.path.realpath(resolved))

    raw_key = _identity(raw_dir)
    edited_key = _identity(edited_dir)
    if not raw_key or not edited_key:
        return False
    if raw_key == edited_key:
        return True
    try:
        return os.path.commonpath([raw_key, edited_key]) == edited_key
    except ValueError:
        return False


def _resolve_edited_dir_override(edited_dir_value, raw_dir):
    """Resolusi folder 'Foto hasil edit' manual (konsisten pipeline/GET).

    Mengembalikan (path, error). Path kosong bila tidak ada pilihan manual.
    Folder pilihan dipakai langsung; struktur periode/legacy yang sudah berisi
    04_photos_edited/04_foto_edited memakai subfolder itu (tanpa menulis folder lain).
    """
    raw = str(edited_dir_value or "").strip()
    if not raw:
        return "", ""
    # Path eksplisit dipakai tepat (tanpa resolve_fuzzy_path) agar nama mirip
    # seperti 'Edit Pilihan' tidak dialihkan ke folder lain 'EditPilihan'.
    path = os.path.normpath(raw)
    if os.path.exists(path) and not os.path.isdir(path):
        return "", f"Folder foto hasil edit tidak valid: {edited_dir_value}"
    base = os.path.basename(path).lower()
    if base not in ("04_photos_edited", "04_foto_edited"):
        for cand in ("04_photos_edited", "04_foto_edited"):
            child = os.path.join(path, cand)
            if os.path.isdir(child):
                path = child
                break
    if raw_dir and _photo_dirs_conflict(raw_dir, path):
        return "", (
            "Konflik: Folder foto sumber dan folder foto hasil edit menunjuk lokasi yang sama "
            "atau hasil edit menjadi induk foto sumber. Pilih folder hasil edit lain."
        )
    return path, ""


def _resolve_photo_dirs_with_edited(base_dir, edited_dir_value):
    """Resolusi (export_root, foto mentah, foto hasil edit, error) untuk handler editor 04."""
    export_root, dir_raw, dir_edited = _resolve_photo_directories(base_dir)
    override, err = _resolve_edited_dir_override(edited_dir_value, dir_raw)
    if err:
        return export_root, dir_raw, dir_edited, err
    if override:
        dir_edited = override
    if _photo_dirs_conflict(dir_raw, dir_edited):
        return export_root, dir_raw, dir_edited, (
            "Konflik: Folder foto sumber dan folder foto hasil edit menunjuk lokasi yang sama "
            "atau hasil edit menjadi induk foto sumber. Pilih folder hasil edit lain."
        )
    return export_root, dir_raw, dir_edited, ""


def _atomic_write_json_strict(file_path, data):
    """Tulis JSON atomik; kembalikan False tanpa menimpa data lama bila gagal."""
    tmp_path = ""
    try:
        parent = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(parent, exist_ok=True)
        tmp_path = os.path.join(parent, f".{os.path.basename(file_path)}.tmp.{os.getpid()}.{time.time_ns()}")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, file_path)
        tmp_path = ""
        return True
    except Exception as e:
        _log(f"Atomic write error for {file_path}: {e}")
        return False
    finally:
        if tmp_path:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass


def resolve_fuzzy_path(raw_path: str) -> str:
    """
    Menoleransi kesalahan ketik spasi/huruf besar-kecil pada jalur folder
    (misal: 'Z:\7. IMO\5. IMO 2025' -> 'Z:\7.IMO\5. IMO 2025').
    """
    if not raw_path or not isinstance(raw_path, str):
        return raw_path
    clean_p = raw_path.strip().strip('"').strip("'")
    norm = os.path.normpath(clean_p)
    if os.path.exists(norm):
        return norm

    drive, rest = os.path.splitdrive(norm)
    if not drive:
        if norm.startswith("\\\\"):
            parts = [p for p in norm.split(os.sep) if p]
            if len(parts) >= 2:
                curr = "\\\\" + parts[0] + "\\" + parts[1]
                rem = parts[2:]
            else:
                return clean_p
        else:
            return clean_p
    else:
        curr = drive + os.sep
        rem = [p for p in rest.split(os.sep) if p]

    for p in rem:
        cand = os.path.join(curr, p)
        if os.path.exists(cand):
            curr = cand
            continue
        try:
            subdirs = os.listdir(curr)
            p_clean = p.replace(" ", "").lower()
            matched = None
            for sd in subdirs:
                if sd.replace(" ", "").lower() == p_clean:
                    matched = sd
                    break
            if matched:
                curr = os.path.join(curr, matched)
            else:
                return clean_p
        except Exception:
            return clean_p

    return curr if os.path.exists(curr) else clean_p


def _archive_roots(source_dir, target_dir):
    source = Path(source_dir.strip()).resolve()
    target = Path(target_dir.strip()).resolve()
    if target == source or target in source.parents:
        raise ValueError("Folder tujuan harus terpisah dan bukan induk folder sumber.")
    if target.exists() and not target.is_dir():
        raise ValueError("Jalur tujuan harus berupa folder.")
    return source, target


def _archive_destination(target, relative):
    if Path(relative).anchor or ".." in Path(relative).parts:
        raise ValueError("Jalur foto harus relatif terhadap folder yang dipilih.")
    path = target / relative
    resolved = path.resolve()
    if resolved != path or (path.is_file() and path.stat().st_nlink > 1):
        raise ValueError("Jalur hasil berada di luar folder tujuan.")
    return path


def _archive_clean_name(name):
    photo = Path(name)
    return f"{photo.stem if photo.suffix.lower() == '.jpg' else photo.name}.clean.jpg"


def _archive_output_folder(target, relative, names):
    folder = _archive_destination(target, relative)
    _archive_destination(target, relative / "meta.json")
    for name in names:
        for entry in (name, _archive_clean_name(name), f"{name}.unedited", f"{name}.detector.json"):
            _archive_destination(target, relative / entry)
    return str(folder)


def _archive_folder_photos(source, target, relative):
    folder = (source / relative).resolve()
    if not folder.is_relative_to(source) or folder.is_relative_to(target):
        raise ValueError("Jalur foto berada di luar sumber atau di dalam tujuan.")
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir()
                  if _is_archive_photo(path.name) and path.is_file() and not path.is_symlink())


def _is_archive_photo(name):
    lower_name = name.lower()
    return lower_name.endswith((".jpg", ".jpeg", ".png")) and not lower_name.endswith(
        (".clean.jpg", ".original_backup.jpg", ".orig.jpg", ".unedited")
    )


def scan_deep_photo_subfolders(folder_path: str, target_dir: str = "", archive=False):
    """
    Pemindai subfolder berkinerja tinggi (multi-threaded, memory-cached)
    untuk struktur folder 03 (ekspor mentah), folder 04 (foto editan per Tim),
    maupun folder arsip foto lainnya termasuk drive jaringan VPN.
    Mendeteksi setiap subfolder daun yang memuat file citra (.jpg, .jpeg, .png).
    Jika target_dir disediakan, mendeteksi juga file hasil ekspor pada folder tujuan.
    """
    resolved_folder = resolve_fuzzy_path(folder_path)
    norm_folder = os.path.normpath(resolved_folder)
    if not os.path.isdir(norm_folder):
        return [], resolved_folder

    norm_target = ""
    if archive and target_dir:
        _, target_root = _archive_roots(norm_folder, target_dir)
        norm_target = str(target_root)
    elif target_dir:
        res_target = resolve_fuzzy_path(target_dir)
        if os.path.isdir(res_target):
            norm_target = os.path.normpath(res_target)

    ignored_dirs = set() if archive else {".git", "node_modules", "__pycache__", "backups", "_temp_merged", ".obsidian"}
    has_export_root = any(
        os.path.isdir(os.path.join(norm_folder, d))
        for d in ("03_export_foto", "03_photos_export")
    )
    skip_wrappers = {"03_export_foto_updated", "03_photos_cropped_temp"}
    if has_export_root:
        skip_wrappers.update({"04_photos_edited", "04_foto_edited"})
    if archive:
        skip_wrappers.clear()

    def _scan_single_branch(branch_root):
        local_assets = []
        for root, dirs, files in os.walk(branch_root):
            dirs[:] = [
                d for d in dirs
                if d.lower() not in ignored_dirs
                and d.lower() not in skip_wrappers
                and not (archive and (Path(root) / d).resolve() != Path(root).resolve() / d)
                and not (norm_target and os.path.normcase(os.path.realpath(os.path.join(root, d))) == os.path.normcase(os.path.realpath(norm_target)))
            ]
            img_files = [
                f for f in files if _is_archive_photo(f) and not (archive and (Path(root) / f).is_symlink())
            ]
            if not img_files:
                continue

            files_lower = {f.lower() for f in files}
            has_meta = "meta.json" in files_lower

            rel_path = os.path.relpath(root, norm_folder).replace("\\", "/")
            parts = [p for p in rel_path.split("/") if p and p != "."]

            tim = ""
            source_type = "export"
            period_parts = []
            clean_parts = []
            month_dir_re = re.compile(r"^\d{2}\.\s+(?:JANUARI|FEBRUARI|FEBUARI|MARET|APRIL|MEI|JUNI|JULI|AGUSTUS|SEPTEMBER|OKTOBER|NOVEMBER|DESEMBER)$", re.IGNORECASE)
            year_dir_re = re.compile(r"^(?:19|20)\d{2}$")
            seen_photo_root = False
            for p in parts:
                if re.match(r"^tim[_\s]\d+$", p, re.IGNORECASE):
                    tim = p.replace("_", " ").title()
                    source_type = "timemark"
                    seen_photo_root = True
                elif p.lower() in ("04_photos_edited", "04_foto_edited", "04_time", "04_koordinat"):
                    source_type = "timemark"
                    seen_photo_root = True
                elif p.lower() in ("03_export_foto", "03_photos_export", "03_export_foto_updated", "03_photos_cropped_temp"):
                    source_type = "export"
                    seen_photo_root = True
                elif not seen_photo_root and (month_dir_re.match(p) or year_dir_re.match(p)):
                    period_parts.append(p)
                else:
                    clean_parts.append(p)

            if not tim:
                m_tim = re.search(r"[\\/](Tim[_\s]\d+)[\\/]", root, re.IGNORECASE)
                if m_tim:
                    tim = m_tim.group(1).replace("_", " ").title()
                    source_type = "timemark"

            if len(clean_parts) >= 3:
                station = clean_parts[0]
                category = clean_parts[1]
                detail = "/".join(clean_parts[2:])
            elif len(clean_parts) == 2:
                station = "BTP BD" if "BTP BD" in root.upper() else ("BTP JAK" if "BTP JAK" in root.upper() else "STN")
                category = clean_parts[0]
                detail = clean_parts[1]
            elif len(clean_parts) == 1:
                station = "BTP BD" if "BTP BD" in root.upper() else ("BTP JAK" if "BTP JAK" in root.upper() else "STN")
                category = "ASET"
                detail = clean_parts[0]
            else:
                station = "BTP BD" if "BTP BD" in root.upper() else ("BTP JAK" if "BTP JAK" in root.upper() else "STN")
                category = "ASET"
                detail = os.path.basename(root)

            clean_rel = f"{station}/{category}/{detail}".strip("/")
            if archive:
                clean_rel = rel_path

            # Deteksi file hasil di folder tujuan jika norm_target tersedia
            dst_folder = None
            dst_files_map = {}
            dst_meta = {}
            dst_date = ""
            if archive and norm_target:
                candidate = _archive_destination(Path(norm_target), rel_path)
                if candidate.is_dir():
                    dst_folder = str(candidate)
            elif norm_target:
                parts_f3 = [
                    p for p in clean_rel.split("/")
                    if p and not re.match(r"^tim[_\s]\d+$", p, re.IGNORECASE)
                    and p.lower() not in ("04_photos_edited", "04_foto_edited", "03_export_foto", "03_photos_export", "03_export_foto_updated", "03_photos_cropped_temp", "04_time", "04_koordinat")
                ]
                f3_rel = "/".join(parts_f3) if parts_f3 else clean_rel
                cand_list = [
                    ("", os.path.normpath(os.path.join(norm_target, f3_rel))),
                    ("Tim 1", os.path.normpath(os.path.join(norm_target, "Tim_1", f3_rel))),
                    ("Tim 2", os.path.normpath(os.path.join(norm_target, "Tim_2", f3_rel))),
                    ("Tim 3", os.path.normpath(os.path.join(norm_target, "Tim_3", f3_rel))),
                    ("Tim 4", os.path.normpath(os.path.join(norm_target, "Tim_4", f3_rel))),
                    ("", os.path.normpath(os.path.join(norm_target, clean_rel))),
                    ("", os.path.normpath(os.path.join(norm_target, rel_path))),
                ]
                for c_tim, c_path in cand_list:
                    if os.path.isdir(c_path):
                        dst_folder = c_path
                        if c_tim and not tim:
                            tim = c_tim
                        break

            if dst_folder and os.path.isdir(dst_folder):
                try:
                    for dfn in os.listdir(dst_folder):
                        if _is_archive_photo(dfn) and os.path.isfile(os.path.join(dst_folder, dfn)):
                            dst_files_map[dfn.lower()] = dfn

                    m_file = os.path.join(dst_folder, "meta.json")
                    if os.path.isfile(m_file):
                        with open(m_file, "r", encoding="utf-8") as mf:
                            dst_meta = json.load(mf)
                except Exception:
                    pass

            def _photo_sort_key(fn):
                fn_l = fn.lower()
                if fn_l.startswith("0."): return (0, fn_l)
                if fn_l.startswith("50."): return (1, fn_l)
                if fn_l.startswith("100."): return (2, fn_l)
                return (3, fn_l)

            sorted_img_files = sorted(img_files, key=_photo_sort_key)

            photos = []
            is_edited_folder = not archive and (source_type == "timemark" or "04_photos_edited" in root.lower() or "04_foto_edited" in root.lower())
            for p_name in sorted_img_files:
                p_abs = os.path.abspath(os.path.join(root, p_name))
                try:
                    p_mtime = int(os.path.getmtime(p_abs))
                except Exception:
                    p_mtime = 1
                p_url = f"/api/timemark/photo-file?path={urllib.parse.quote(p_abs)}&t={p_mtime}"

                # Virtual Layer: deteksi basis bersih `<stem>.clean.jpg` di folder tujuan
                # (fallback ke folder sumber/root) agar UI bisa menampilkan Editan (04)
                # tanpa teks tanggal tercetak ganda di belakangnya.
                p_stem = os.path.splitext(p_name)[0]
                clean_abs = None
                for c_clean_dir in ((dst_folder,) if archive else (dst_folder, root)):
                    if not c_clean_dir:
                        continue
                    clean_name = _archive_clean_name(p_name) if archive else f"{p_stem}.clean.jpg"
                    cand_clean = os.path.join(c_clean_dir, clean_name)
                    if os.path.isfile(cand_clean):
                        clean_abs = os.path.abspath(cand_clean)
                        break
                clean_mtime = 1
                if clean_abs:
                    try:
                        clean_mtime = int(os.path.getmtime(clean_abs))
                    except Exception:
                        clean_mtime = 1
                clean_url = (
                    f"/api/timemark/photo-file?path={urllib.parse.quote(clean_abs)}&t={clean_mtime}"
                    if clean_abs else None
                )

                p_l = p_name.lower()
                has_out = False
                out_url = None
                out_abs = None
                out_meta = {}
                if p_l in dst_files_map:
                    out_fn = dst_files_map[p_l]
                    out_abs = os.path.abspath(os.path.join(dst_folder, out_fn))
                    try:
                        out_mtime = int(os.path.getmtime(out_abs))
                    except Exception:
                        out_mtime = 1
                    out_url = f"/api/timemark/photo-file?path={urllib.parse.quote(out_abs)}&t={out_mtime}"
                    out_meta = dict(dst_meta.get(out_fn) or dst_meta.get(p_name) or {})
                    has_out = not archive or not (
                        out_meta.get("ocrFailed") or os.path.isfile(out_abs + ".unedited")
                    )

                    # Pastikan koordinat xPos / yPos selalu akurat mengikuti meta.json, YOLO label (.txt), atau standar pipeline (14, 220)
                    stem = os.path.splitext(p_name)[0]
                    txt_candidates = [
                        os.path.join(dst_folder, stem + ".txt") if dst_folder else None,
                        os.path.join(root, stem + ".txt")
                    ]
                    found_coords = None
                    for tc in txt_candidates:
                        if tc and os.path.isfile(tc):
                            try:
                                with open(tc, "r", encoding="utf-8") as tf:
                                    tline = tf.readline().strip()
                                    tparts = tline.split()
                                    if len(tparts) >= 5:
                                        xc = float(tparts[1])
                                        yc = float(tparts[2])
                                        wb = float(tparts[3])
                                        hb = float(tparts[4])
                                        # Hanya perlakukan sebagai textbox penuh jika lebar box >= 8% (bukan guide bar vertikal sempit)
                                        if wb >= 0.08:
                                            xmin = xc - wb / 2.0
                                            ymin = yc - hb / 2.0
                                            found_coords = (max(0, int(round(xmin * 300))), max(0, int(round(ymin * 300))))
                                        else:
                                            # Label guide bar vertikal: posisi awal textbox standar adalah (14, 220)
                                            found_coords = (14, 220)
                                        break
                            except Exception:
                                pass

                    if "xPos" not in out_meta:
                        out_meta["xPos"] = found_coords[0] if found_coords else 14
                    if "yPos" not in out_meta:
                        out_meta["yPos"] = found_coords[1] if found_coords else 220

                photos.append({
                    "name": p_name,
                    "absPath": p_abs,
                    "url": p_url,
                    "rawUrl": None if is_edited_folder else p_url,
                    "editedUrl": p_url if is_edited_folder else None,
                    "hasRaw": not is_edited_folder,
                    "hasEdited": is_edited_folder,
                    "outputUrl": out_url,
                    "outputAbsPath": out_abs,
                    "hasOutput": has_out,
                    "outputMeta": out_meta,
                    "meta": out_meta if has_out or archive else {},
                    "hasClean": bool(clean_abs),
                    "cleanUrl": clean_url,
                })

            has_any_edited = any(p["hasEdited"] for p in photos)
            has_any_output = any(p["hasOutput"] for p in photos)

            local_assets.append({
                "station": station,
                "btp": station,
                "category": category,
                "detail": detail,
                "identifier": detail,
                "relDir": rel_path if archive or (rel_path and rel_path != ".") else detail,
                "cleanRel": clean_rel,
                "absPath": os.path.abspath(root),
                "dstFolder": dst_folder,
                "dateText": dst_date or "",
                "targetDateText": dst_date or "",
                "tim": "" if archive else tim,
                "sourceType": "timemark" if (has_any_edited or has_any_output) else "export",
                "hasEdited": has_any_edited,
                "hasOutput": has_any_output,
                "isEdited": has_any_edited or has_any_output,
                "hasMeta": has_meta or bool(dst_meta),
                "photos": photos
            })
        return local_assets
    top_entries = []
    try:
        top_entries = [
            os.path.join(norm_folder, d) for d in os.listdir(norm_folder)
            if os.path.isdir(os.path.join(norm_folder, d))
            and d.lower() not in ignored_dirs
            and d.lower() not in skip_wrappers
            and not (norm_target and os.path.normpath(os.path.join(norm_folder, d)).lower() == norm_target.lower())
        ]
    except Exception:
        top_entries = []

    discovered_assets = []
    if len(top_entries) > 1 and not archive:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(top_entries))) as executor:
            for batch in executor.map(_scan_single_branch, top_entries):
                discovered_assets.extend(batch)
    else:
        discovered_assets = _scan_single_branch(norm_folder)

    discovered_assets.sort(key=lambda a: (a["station"], a["category"], a["detail"], a.get("tim", "")))
    return discovered_assets, resolved_folder



def get_folder_consensus_coordinates(src_folder: str, dst_folder: str, photo_names: list) -> tuple:
    """
    Mencari koordinat konsensus (xPos, yPos) dari sebuah folder aset berdasarkan:
    1. meta.json di folder tujuan (dst_folder) atau folder sumber (src_folder)
    2. File label YOLO (.txt) di folder sumber (hanya bila status meta saudara valid)
    3. Deteksi tanggal via PaddleOCR pada foto-foto yang ada
    """
    meta_status = {}
    bad_stages = ("stage_fallback", "stage_fallback_skipped", "stage_consensus_sibling")

    # 1. Cek meta.json di dst_folder lalu src_folder
    for meta_path in [os.path.join(dst_folder, "meta.json"), os.path.join(src_folder, "meta.json")]:
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as mf:
                    meta_data = json.load(mf)
                for p_n, p_val in meta_data.items():
                    if not isinstance(p_val, dict):
                        continue
                    meta_status[p_n] = p_val
                    valid = (not p_val.get("needCorrection") and not p_val.get("ocrFailed")
                             and p_val.get("stage") not in bad_stages)
                    if p_val.get("manualEdit") is True:
                        valid = True
                    if valid and p_val.get("yPos") is not None and p_val.get("xPos") is not None:
                        return int(p_val["xPos"]), int(p_val["yPos"])
            except Exception:
                pass

    # 2. Cek label YOLO (.txt) di src_folder — hanya bila foto itu valid di meta 03/04
    for p_name in photo_names:
        stem = os.path.splitext(p_name)[0]
        info = meta_status.get(p_name)
        if isinstance(info, dict):
            valid = (not info.get("needCorrection") and not info.get("ocrFailed")
                     and info.get("stage") not in bad_stages)
            if info.get("manualEdit") is True:
                valid = True
            if not valid:
                continue
        txt_path = os.path.join(src_folder, f"{stem}.txt")
        if os.path.isfile(txt_path):
            try:
                with open(txt_path, "r", encoding="utf-8") as tf:
                    raw = tf.read().strip()
                if raw:
                    parts = raw.splitlines()[0].split()
                    if len(parts) >= 5:
                        xc = float(parts[1])
                        yc = float(parts[2])
                        bw = float(parts[3])
                        bh = float(parts[4])
                        x_val = max(0, int(round((xc - bw / 2.0) * 300)))
                        y_val = max(0, int(round((yc - bh / 2.0) * 300)))
                        if x_val > 14 and x_val < 105:
                            x_val = 14
                        return x_val, y_val
            except Exception:
                pass

    # 3. Cek deteksi tanggal via PaddleOCR dari foto-foto di src_folder
    try:
        from timemark_engine.edit_timemark_ide1 import detect_timemark_via_paddle_ocr
        from pathlib import Path
        for p_name in photo_names:
            p_path = os.path.join(src_folder, p_name)
            if os.path.isfile(p_path):
                with Image.open(p_path) as img:
                    img = img.convert('RGB')
                    p_box, _, _ = detect_timemark_via_paddle_ocr(Path(p_path), img.width, img.height)
                if p_box:
                    return 14, int(round((p_box[1] / img.height) * 300))
    except Exception:
        pass

    return None, None


def _write_claimed_file(chosen: str, raw: bytes, overwrite: bool) -> bool:
    """Tulis berkas saat klaim final dipegang, lalu publikasikan atomik tanpa penimpaan.

    Penulisan memakai temp unik (O_CREAT|O_EXCL) di folder yang sama dan
    ``publish_no_clobber``; ``os.replace`` hanya dipakai untuk mode overwrite
    yang sah. Mengembalikan False bila tujuan muncul tepat di batas publikasi
    (temp dibersihkan), sehingga pemanggil bisa memilih kandidat berikutnya.
    """
    folder = os.path.dirname(chosen)
    os.makedirs(folder, exist_ok=True)
    for _ in range(20):
        tmp = os.path.join(folder, f".sintelis_save_{uuid.uuid4().hex}.tmp")
        try:
            fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        try:
            with os.fdopen(fd, "wb") as pf:
                pf.write(raw)
            if overwrite:
                os.replace(tmp, chosen)
            else:
                file_guard.publish_no_clobber(tmp, chosen)
            return True
        except FileExistsError:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    raise OSError("Gagal membuat berkas sementara unik")


class ApiHandler(http.server.SimpleHTTPRequestHandler):
    """HTTP handler: serve static files + /api/* endpoints"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIST_DIR, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/p3ste/status":
            self._json(_p3ste_state)
        elif parsed.path == "/api/accounts":
            self._handle_get_accounts()
        elif parsed.path == "/api/get-file":
            self._handle_get_file(parsed)
        elif parsed.path == "/api/read-pdf":
            self._handle_read_pdf(parsed)
        elif parsed.path == "/api/list-folder-pdfs":
            self._handle_list_folder_pdfs(parsed)
        elif parsed.path == "/api/timemark/status":
            self._json(pipeline_runner.get_state())
        elif parsed.path == "/api/timemark/photos":
            self._handle_timemark_photos(parsed)
        elif parsed.path == "/api/timemark/batch-date-status":
            self._json({"ok": True, **_BATCH_DATE_STATE, "resident": dict(_RESIDENT_INFO)})
        elif parsed.path == "/api/fs/tree":
            self._handle_fs_tree(parsed)
        elif parsed.path == "/api/timemark/asset-status":
            self._handle_asset_status(parsed)
        elif parsed.path == "/api/timemark/photo-file":
            self._handle_timemark_photo_file(parsed)
        elif parsed.path == "/api/timemark/schedule-list":
            self._handle_timemark_schedule_list(parsed)
        elif parsed.path == "/api/timemark/schedule-info":
            self._handle_timemark_schedule_info(parsed)
        elif parsed.path == "/api/timemark/selection":
            self._handle_timemark_selection(parsed)
        elif parsed.path == "/api/timemark/pegawai":
            self._handle_timemark_pegawai_get()
        elif parsed.path == "/api/version":
            self._json({"version": updater_engine.APP_VERSION, "name": "Sintelis Utility"})
        elif parsed.path == "/api/update/check":
            qs = urllib.parse.parse_qs(parsed.query)
            custom_url = qs.get("url", [None])[0]
            self._json(updater_engine.check_update(custom_url))
        elif parsed.path == "/api/update/progress":
            self._json(updater_engine.get_update_state())
        else:
            super().do_GET()

    def _handle_get_accounts(self):
        try:
            if os.path.isfile(ACCOUNTS_FILE):
                with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._json(data)
            else:
                self._json({"accounts": [], "selected_id": "acc_default"})
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def _handle_save_accounts(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            with open(ACCOUNTS_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            self._json({"ok": True})
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def _handle_get_file(self, parsed):
        try:
            qs = urllib.parse.parse_qs(parsed.query)
            file_path = qs.get("path", [""])[0]
            if not file_path or not os.path.isfile(file_path):
                self.send_error(404, "File tidak ditemukan")
                return
            # Tahan klaim selama pembacaan berkas unduhan agar tidak berubah di tengah baca.
            with file_guard.claim(file_path) as acquired:
                if not acquired:
                    self.send_error(409, "Berkas sedang ditulis pekerjaan lain")
                    return
                with open(file_path, "rb") as f:
                    content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def _handle_read_pdf(self, parsed):
        try:
            peer = self.client_address[0]
            supplied = self.headers.get("X-Sintelis-Desktop", "")
            if not _is_authorized_local_pdf_request(peer, supplied):
                self.send_error(403, "Akses hanya diizinkan dari desktop lokal")
                return
            file_path = urllib.parse.parse_qs(parsed.query).get("path", [""])[0]
            if not file_path or not file_path.lower().endswith(".pdf") or not os.path.isfile(file_path) or not os.path.isfile(os.path.realpath(file_path)):
                self.send_error(404, "PDF tidak ditemukan")
                return
            with file_guard.claim(file_path) as acquired:
                if not acquired:
                    self.send_error(409, "Berkas sedang ditulis pekerjaan lain")
                    return
                with open(file_path, "rb") as f:
                    content = f.read()
            if not content.startswith(b"%PDF"):
                self.send_error(415, "File bukan PDF valid")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def _handle_list_folder_pdfs(self, parsed):
        try:
            qs = urllib.parse.parse_qs(parsed.query)
            folder = qs.get("folder", [""])[0]
            if not folder or not os.path.isdir(folder):
                self._json({"files": []})
                return
            files = []
            for root, dirs, filenames in os.walk(folder):
                # Abaikan folder cadangan / sistem agar tidak terhitung ganda
                dirs[:] = [d for d in dirs if d.lower() not in ("backups", "_temp_merged", ".git", "node_modules")]
                for fn in sorted(filenames):
                    if fn.lower().endswith(".pdf"):
                        fp = os.path.join(root, fn)
                        if os.path.isfile(fp):
                            rel_p = os.path.relpath(fp, folder).replace("\\", "/")
                            files.append({
                                "name": fn,
                                "path": fp,
                                "relPath": rel_p,
                                "size": os.path.getsize(fp)
                            })
            self._json({"files": files})
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/select-folder":
            self._handle_select_folder()
        elif parsed.path == "/api/select-file":
            self._handle_select_file()
        elif parsed.path == "/api/accounts":
            self._handle_save_accounts()
        elif parsed.path == "/api/save-file":
            self._handle_save_file()
        elif parsed.path == "/api/save-dialog-file":
            self._handle_save_dialog_file()
        elif parsed.path == "/api/ocr":
            self._handle_ocr()
        elif parsed.path == "/api/p3ste/download":
            self._handle_p3ste_download()
        elif parsed.path == "/api/p3ste/status":
            self._json(_p3ste_state)
        elif parsed.path == "/api/p3ste/cancel":
            _cancel_all_processes()
            self._json({"ok": True})
        elif parsed.path == "/api/timemark/start":
            self._handle_timemark_start()
        elif parsed.path == "/api/timemark/selection":
            self._handle_timemark_selection()
        elif parsed.path == "/api/timemark/fast-update":
            self._handle_timemark_fast_update()
        elif parsed.path == "/api/timemark/cancel":
            pipeline_runner.cancel_pipeline()
            self._json({"ok": True})
        elif parsed.path == "/api/timemark/edit-time":
            self._handle_timemark_edit_time()
        elif parsed.path == "/api/timemark/process-single":
            self._handle_timemark_process_single()
        elif parsed.path == "/api/timemark/manual-edit":
            self._handle_timemark_manual_edit()
        elif parsed.path == "/api/timemark/bake-stamp":
            self._handle_timemark_bake_stamp()
        elif parsed.path == "/api/timemark/remerge-single":
            self._handle_timemark_remerge_single()
        elif parsed.path == "/api/timemark/edit-coord":
            self._handle_timemark_edit_coord()
        elif parsed.path == "/api/timemark/replace-photo":
            self._handle_timemark_replace_photo()
        elif parsed.path == "/api/timemark/revert-photo":
            self._handle_timemark_revert_photo()
        elif parsed.path == "/api/timemark/swap-photo":
            self._handle_timemark_swap_photo()
        elif parsed.path == "/api/timemark/crop-collage-single":
            self._handle_timemark_crop_collage_single()
        elif parsed.path == "/api/timemark/batch-update-date":
            self._handle_timemark_batch_update_date()
        elif parsed.path == "/api/timemark/batch-date-cancel":
            self._handle_timemark_batch_date_cancel()
        elif parsed.path == "/api/timemark/pegawai":
            self._handle_timemark_pegawai_post()
        elif parsed.path == "/api/timemark/set-active-preset":
            self._handle_timemark_set_active_preset()
        elif parsed.path == "/api/timemark/export-presets":
            self._handle_timemark_export_presets()
        elif parsed.path == "/api/timemark/import-presets":
            self._handle_timemark_import_presets()
        elif parsed.path == "/api/timemark/koreksi-serat-optik":
            self._handle_timemark_koreksi_serat_optik()
        elif parsed.path == "/api/timemark/audit-personil":
            self._handle_timemark_audit_personil()
        elif parsed.path == "/api/timemark/detect-excel-period":
            self._handle_timemark_detect_excel_period()
        elif parsed.path == "/api/timemark/export-tablo":
            self._handle_timemark_export_tablo()
        elif parsed.path == "/api/timemark/export-dinasan":
            self._handle_timemark_export_dinasan()
        elif parsed.path == "/api/timemark/open-file":
            self._handle_timemark_open_file()
        elif parsed.path == "/api/update/download":
            self._handle_update_download()
        elif parsed.path == "/api/update/apply":
            self._json(updater_engine.apply_update_and_restart())
        elif parsed.path == "/api/select-files":
            self._handle_select_files()
        elif parsed.path == "/api/timemark/export-schedule-excel":
            self._handle_timemark_export_schedule_excel()
        elif parsed.path == "/api/timemark/export-schedule-json":
            self._handle_timemark_export_schedule_json()
        elif parsed.path == "/api/timemark/generate-schedule":
            self._handle_timemark_generate_schedule()
        elif parsed.path == "/api/personnel-changer/scan":
            self._handle_personnel_changer_scan()
        elif parsed.path == "/api/personnel-changer/apply":
            self._handle_personnel_changer_apply()
        elif parsed.path == "/api/date-changer/scan":
            self._handle_date_changer_scan()
        elif parsed.path == "/api/date-changer/check":
            self._handle_date_changer_check()
        elif parsed.path == "/api/date-changer/apply":
            self._handle_date_changer_apply()
        else:
            self.send_error(404)

    def _handle_timemark_selection(self, parsed=None):
        """GET ?folder= : baca daftar aset dikecualikan. POST {folder, excluded:[...]} : simpan."""
        try:
            from timemark_engine import selection_filter
            if parsed is not None:
                folder = urllib.parse.parse_qs(parsed.query).get("folder", [""])[0]
                data = None
            else:
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                data = json.loads(body) if body else {}
                folder = data.get("folder") or ""
            export_root, _pe, _ped = _resolve_photo_directories(folder or BASE_DIR)
            sel_file = os.path.join(export_root, "logs", "photo_selection.json")
            if data is not None:
                excluded = [str(x).strip() for x in (data.get("excluded") or []) if str(x).strip()]
                selection_filter.save_excluded(sel_file, excluded)
            self._json({"ok": True, "file": sel_file, "excluded": sorted(selection_filter.load_excluded(sel_file))})
        except Exception as e:
            _log(f"Timemark selection error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_start(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            split_multi = data.get("splitMultiAssetRows", data.get("splitMultiAsset", False))
            inc_time = data.get("includeTime", True)
            custom_sched = data.get("customScheduleFile")
            _invalidate_timemark_photos_cache()
            res = pipeline_runner.start_pipeline(
                data.get("sourceDir"),
                data.get("targetDir"),
                data.get("exportDir"),
                data.get("mergedDir"),
                data.get("steps"),
                data.get("mode", "dual"),
                data.get("overwriteOriginal", False),
                data.get("detector", "paddle_ocr"),
                split_multi_asset=split_multi,
                include_time=inc_time,
                custom_schedule_file=custom_sched,
                skip_edited=bool(data.get("skipEdited", False)),
                activity_type=data.get("activityType"),
                edited_dir=data.get("editedDir"),
            )
            self._json(res)
        except Exception as e:
            _log(f"Timemark start error: {e}")
            self._json({"error": str(e)}, 500)

    def _handle_timemark_fast_update(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            folder = (data.get("folder") or "").strip()
            sched_path = (data.get("schedulePath") or "").strip()
            include_time = data.get("includeTime", True)
            force = data.get("force", True)
            detector = (data.get("detector") or "auto").strip()
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()

            if not sched_path or not os.path.isfile(sched_path):
                self._json({"ok": False, "error": f"Berkas schedule.json tidak ditemukan: {sched_path}"}, 400)
                return

            if not folder or not os.path.isdir(folder):
                self._json({"ok": False, "error": f"Folder foto tidak valid: {folder}"}, 400)
                return

            export_root, dir_raw, dir_edited, edit_err = _resolve_photo_dirs_with_edited(folder, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return
            input_dir = dir_raw if (dir_raw and os.path.isdir(dir_raw)) else export_root
            temp_dir = os.path.join(export_root, "03_photos_cropped_temp")
            output_dir = dir_edited
            os.makedirs(output_dir, exist_ok=True)

            try:
                from timemark_engine.fast_update_timemark import fast_update
            except ImportError:
                sys.path.insert(0, ENGINE_DIR)
                from fast_update_timemark import fast_update

            from pathlib import Path

            # Muat filter seleksi aset jika photo_selection.json ada
            excluded_assets = set()
            try:
                _sel_file = os.path.join(os.path.dirname(sched_path), "logs", "photo_selection.json")
                if not os.path.isfile(_sel_file):
                    _sel_file = os.path.join(export_root, "logs", "photo_selection.json")
                if os.path.isfile(_sel_file):
                    from timemark_engine.selection_filter import load_excluded
                    excluded_assets = load_excluded(_sel_file)
            except Exception:
                pass

            res_code = fast_update(
                schedule_path=Path(sched_path),
                export_dir=Path(input_dir),
                temp_dir=Path(temp_dir),
                edited_dir=Path(output_dir),
                force=force,
                include_time=include_time,
                detector=detector,
                excluded=excluded_assets
            )

            # Invalidate cache foto agar data segar langsung tampil
            _invalidate_timemark_photos_cache()

            if res_code == 0:
                self._json({
                    "ok": True,
                    "message": "Fast Update Timemark berhasil diterapkan ke seluruh foto aset."
                })
            else:
                self._json({
                    "ok": False,
                    "error": f"Fast update selesai dengan kode {res_code}."
                }, 500)
        except Exception as e:
            _log(f"Fast update error: {e}")
            import traceback
            traceback.print_exc()
            self._json({"ok": False, "error": str(e)}, 500)


    def _handle_timemark_photos(self, parsed):
        try:
            qs = urllib.parse.parse_qs(parsed.query)
            folder = qs.get("folder", [""])[0]
            target_dir_param = qs.get("targetDir", [""])[0].strip()
            deep_mode = qs.get("deep", ["0"])[0] in ("1", "true")
            force_refresh = qs.get("refresh", ["0"])[0] in ("1", "true")
            schedule_param = qs.get("schedule", [""])[0].strip()
            edited_dir_param = qs.get("editedDir", [""])[0].strip()
            archive = qs.get("archive", ["0"])[0] == "1"

            target_folder_q = qs.get("targetFolder", [""])[0].strip()
            pipe_rev = pipeline_runner.state.get("revision", 0)
            cache_key = f"{folder}::{edited_dir_param}::{target_dir_param}::{target_folder_q}::{deep_mode}::{schedule_param}::{pipe_rev}::{archive}"
            if not force_refresh and _TIMEMARK_PHOTOS_CACHE.get("key") == cache_key:
                if (time.time() - _TIMEMARK_PHOTOS_CACHE.get("time", 0)) < 120:
                    self._json(_TIMEMARK_PHOTOS_CACHE["data"])
                    return

            folder_res = resolve_fuzzy_path(folder)
            if not folder or not os.path.isdir(folder_res):
                self._json({
                    "ok": True,
                    "assets": [],
                    "resolvedPath": folder_res,
                    "message": f"Folder tidak ditemukan pada sistem: {folder}"
                })
                return

            if deep_mode:
                target_folder = qs.get("targetFolder", [""])[0]
                deep_assets, resolved_path = scan_deep_photo_subfolders(folder, target_dir=target_folder, archive=archive)
                resp_data = {
                    "ok": True,
                    "assets": deep_assets,
                    "resolvedPath": resolved_path,
                    "targetFiles": [],
                    "sourceFiles": [],
                    "editedCount": sum(1 for a in deep_assets if a.get("hasEdited")),
                    "exportCount": sum(1 for a in deep_assets if not a.get("hasEdited")),
                    "total": len(deep_assets),
                    "message": f"Ditemukan {len(deep_assets)} folder aset foto." if deep_assets else f"Folder ditemukan tetapi tidak memuat foto (.jpg/.png): {resolved_path}"
                }
                _TIMEMARK_PHOTOS_CACHE["key"] = cache_key
                _TIMEMARK_PHOTOS_CACHE["time"] = time.time()
                _TIMEMARK_PHOTOS_CACHE["data"] = resp_data
                self._json(resp_data)
                return

            # Resolusi terpusat folder 03 (foto mentah) dan 04 (foto editan)
            export_root, dir_raw, dir_edited = _resolve_photo_directories(folder)
            if edited_dir_param:
                # Lokasi manual peran "Foto hasil edit": baca langsung dari pilihan
                # pengguna dengan aturan path yang sama seperti pipeline/editor.
                export_root, dir_raw, dir_edited, edit_err = _resolve_photo_dirs_with_edited(folder, edited_dir_param)
                if edit_err:
                    self._json({"ok": False, "error": edit_err}, 400)
                    return

            # Indeks berkas target, tanggal, dan jam per foto dari schedule.json
            cat_target_files_map = {}
            target_files_map = {}
            target_files_list = []
            cat_schedule_date_map = {}
            schedule_date_map = {}
            cat_schedule_photos_map = {}
            schedule_photos_map = {}
            seen_target_files = set()
            loaded_schedule_path = None

            def _format_schedule_ts(ts_str):
                if not ts_str:
                    return ""
                try:
                    if "T" in ts_str:
                        dt = datetime.fromisoformat(ts_str)
                        days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
                        months = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
                        return f"{days[dt.weekday()]}, {months[dt.month]} {dt.day:02d} {dt.year} {dt.hour:02d}:{dt.minute:02d}"
                    elif len(ts_str) == 10 and ts_str.count("-") == 2:
                        dt = datetime.strptime(ts_str, "%Y-%m-%d")
                        days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
                        months = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
                        return f"{days[dt.weekday()]}, {months[dt.month]} {dt.day:02d} {dt.year}"
                except Exception:
                    pass
                return str(ts_str).strip()

            best_schedule_data = None
            best_schedule_path = _resolve_target_schedule_file(
                target_dir=target_dir_param,
                export_root=export_root,
                schedule_param=schedule_param,
                folder=folder,
            )
            if best_schedule_path and os.path.isfile(best_schedule_path):
                try:
                    with open(best_schedule_path, "r", encoding="utf-8") as sf:
                        sdata = json.load(sf)
                    s_list = sdata.get("schedules", []) if isinstance(sdata, dict) else (sdata if isinstance(sdata, list) else [])
                    if not isinstance(sdata, dict):
                        sdata = {"schedules": s_list}
                    if s_list:
                        best_schedule_data = sdata
                except Exception as e:
                    _log(f"Error checking schedule candidate {best_schedule_path}: {e}")

            if best_schedule_data and best_schedule_path:
                loaded_schedule_path = best_schedule_path
                for item in best_schedule_data.get("schedules", []):
                    fn = item.get("file")
                    item_photos = item.get("photos", {})
                    item_photo_timemarks = {}
                    if isinstance(item_photos, dict):
                        for pk, pval in item_photos.items():
                            ft = _format_schedule_ts(pval)
                            if ft:
                                item_photo_timemarks[pk] = ft

                    d_text = (
                        item_photo_timemarks.get("0.jpg")
                        or item.get("dateText")
                        or item.get("date")
                        or _format_schedule_ts(item.get("iso_date", ""))
                    )
                    if not fn and not d_text and not item_photo_timemarks:
                        continue

                    if fn and fn not in seen_target_files:
                        seen_target_files.add(fn)
                        target_files_list.append({
                            "file": fn,
                            "category": item.get("category", ""),
                            "btp": item.get("btp", ""),
                            "date": item.get("iso_date", "")
                        })

                    keys_to_index = []
                    for k in ["identifier", "base_identifier", "folder", "location_identifier"]:
                        ident = item.get(k)
                        # alt_identifiers memuat nama file lama (JPL 15 CGB) saat
                        # identifier sudah diganti funcloc (JPL 15 CCR-MSG).
                        if ident:
                            for alt in (item.get("alt_identifiers") or []):
                                if alt and alt not in keys_to_index:
                                    keys_to_index.append(alt)
                        if ident:
                            keys_to_index.append(ident)
                            stripped = re.sub(r'_\d{2}-\d{2}$', '', ident.strip())
                            if stripped != ident:
                                keys_to_index.append(stripped)
                            m_otb = re.match(r'^(OTB\s+\d+)', ident.strip(), re.IGNORECASE)
                            if m_otb and m_otb.group(1) not in keys_to_index:
                                keys_to_index.append(m_otb.group(1))
                            # Alias `OTB FO ` (schedule lama) -> nama folder asli.
                            otb_fo = re.sub(r'^OTB\s+FO\s+', '', ident.strip(), flags=re.I)
                            if otb_fo and otb_fo not in keys_to_index:
                                keys_to_index.append(otb_fo)

                    item_cat_u = _normalize_gallery_category(item.get("category"))
                    allow_bare_fallback = item_cat_u in ("", "UNKNOWN", "PTLS")
                    for ident_raw in keys_to_index:
                        norm_id = _canon_station_pair(_strip_gallery_date_suffix(ident_raw))
                        raw_id = _canon_station_pair(" ".join(ident_raw.strip().upper().split()))
                        canon_jpl = _canon_jpl_ident(ident_raw)
                        for idx_k in set([norm_id, raw_id, canon_jpl]):
                            cat_keys = {item_cat_u} if item_cat_u else set()
                            # Cadangan lookup JPL <-> PTPP.
                            if item_cat_u == "JPL":
                                cat_keys.add("PTPP")
                            elif item_cat_u == "PTPP":
                                cat_keys.add("JPL")
                            for cat_key in cat_keys:
                                cat_k = (cat_key, idx_k)
                                if fn:
                                    cat_target_files_map.setdefault(cat_k, [])
                                    if fn not in cat_target_files_map[cat_k]:
                                        cat_target_files_map[cat_k].append(fn)
                                if d_text:
                                    if cat_k not in cat_schedule_date_map or (":" not in cat_schedule_date_map[cat_k] and ":" in d_text):
                                        cat_schedule_date_map[cat_k] = d_text
                                if item_photo_timemarks and cat_k not in cat_schedule_photos_map:
                                    cat_schedule_photos_map[cat_k] = item_photo_timemarks
                            if allow_bare_fallback:
                                if fn:
                                    target_files_map.setdefault(idx_k, [])
                                    if fn not in target_files_map[idx_k]:
                                        target_files_map[idx_k].append(fn)
                                if d_text:
                                    if idx_k not in schedule_date_map or (":" not in schedule_date_map[idx_k] and ":" in d_text):
                                        schedule_date_map[idx_k] = d_text
                                if item_photo_timemarks and idx_k not in schedule_photos_map:
                                    schedule_photos_map[idx_k] = item_photo_timemarks

            # Indeks berkas sumber dari pdf_photo_export_log.csv (khusus scope folder aktif)
            cat_source_files_map = {}
            source_files_map = {}
            source_files_list = []
            seen_source_files = set()
            scope_roots = [
                os.path.normcase(os.path.abspath(p))
                for p in (dir_raw, export_root, folder)
                if p and os.path.isdir(p)
            ]
            local_csvs = [
                os.path.join(folder, "logs", "pdf_photo_export_log.csv"),
                os.path.join(export_root, "logs", "pdf_photo_export_log.csv"),
                os.path.join(dir_raw, "logs", "pdf_photo_export_log.csv"),
                os.path.join(os.path.dirname(export_root), "logs", "pdf_photo_export_log.csv"),
            ]
            global_csv = os.path.join(BASE_DIR, "logs", "pdf_photo_export_log.csv")
            csv_candidates = [(p, False) for p in local_csvs] + [(global_csv, True)]
            for c_path, require_scope in csv_candidates:
                if os.path.isfile(c_path):
                    try:
                        import csv
                        matched_rows = 0
                        with open(c_path, "r", encoding="utf-8", errors="ignore") as cf:
                            reader = csv.DictReader(cf)
                            for row in reader:
                                p_pdf = (row.get("pdf") or "").strip()
                                p_name = (row.get("asset_name") or "").strip()
                                p_out = (row.get("output_file") or "").strip()
                                if not p_pdf:
                                    continue
                                if require_scope:
                                    if not p_out:
                                        continue
                                    norm_out = os.path.normcase(os.path.abspath(p_out))
                                    if not any(norm_out.startswith(sr + os.sep) or norm_out == sr for sr in scope_roots):
                                        continue

                                matched_rows += 1
                                if p_pdf not in seen_source_files:
                                    seen_source_files.add(p_pdf)
                                    source_files_list.append(p_pdf)

                                out_norm = p_out.replace("\\", "/")
                                def _add_src(key, pdf):
                                    if not key or not pdf:
                                        return
                                    tgt = cat_source_files_map if isinstance(key, tuple) else source_files_map
                                    bucket = tgt.setdefault(key, [])
                                    if pdf not in bucket:
                                        bucket.append(pdf)

                                # Format lengkap: /03_export_foto/Tim/BTP/KAT/IDENT/file.jpg
                                m_seg = re.search(r"/(?:03_export_foto|03_photos_export)/([^/]+)/([^/]+)/([^/]+)/[^/]+$", out_norm, re.IGNORECASE)
                                # Fallback: 4 segmen akhir (BTP/KAT/IDENT/file.jpg)
                                if not m_seg:
                                    m_seg = re.search(r"/([^/]+)/([^/]+)/([^/]+)/[^/]+$", out_norm)
                                    if m_seg:
                                        m_seg = type("M", (), {"group": lambda self, i: m_seg.group(i + 1) if i >= 1 else m_seg.group(0)})()
                                if m_seg:
                                    o_btp = m_seg.group(1)
                                    o_cat = _normalize_gallery_category(m_seg.group(2))
                                    o_det = _canon_station_pair(_strip_gallery_date_suffix(m_seg.group(3)))
                                    if o_cat and o_det:
                                        _add_src((o_cat, o_det), p_pdf)
                                    if o_det:
                                        _add_src(o_det, p_pdf)
                                if p_name:
                                    norm_p = _canon_station_pair(_strip_gallery_date_suffix(p_name))
                                    _add_src(norm_p, p_pdf)
                        if matched_rows > 0:
                            break
                    except Exception as e:
                        _log(f"Error reading csv candidate {c_path}: {e}")

            # Kumpulkan semua folder aset unik: (btp, category, detail)
            asset_dict = {}

            # 1. Scan dari dir_raw (Foto Mentah) - Single pass in-memory sets
            if os.path.isdir(dir_raw):
                for root, dirs, files in os.walk(dir_raw):
                    dirs[:] = [d for d in dirs if d.lower() not in (
                        "04_photos_edited", "04_foto_edited", "04_time", "04_koordinat", "05_pdf_merged", "backups", "_temp_merged", ".git", "node_modules"
                    )]
                    f_set = set(files)
                    photo_files = [f for f in ("0.jpg", "50.jpg", "100.jpg") if f in f_set]
                    rel = os.path.relpath(root, dir_raw).replace("\\", "/")
                    parts = [p for p in rel.split("/") if p and p != "."]
                    if not parts or len(parts) < 2:
                        continue
                    if dirs and not photo_files:
                        continue
                    detail = parts[-1]
                    category = parts[-2] if len(parts) >= 2 else "ASET"
                    station = parts[-3] if len(parts) >= 3 else (parts[0] if len(parts) >= 1 else "STN")
                    key = (station.upper(), category.upper(), detail.upper())
                    if key not in asset_dict:
                        asset_dict[key] = {
                            "station": station,
                            "category": category,
                            "detail": detail,
                            "raw_dir": root,
                            "raw_files": f_set,
                            "edited_dir": None,
                            "edited_files": set(),
                            "tim": ""
                        }
                    else:
                        asset_dict[key]["raw_dir"] = root
                        asset_dict[key]["raw_files"] = f_set

            # 2. Scan dari dir_edited jika ada (Foto Hasil Timemark)
            if os.path.isdir(dir_edited):
                for root, dirs, files in os.walk(dir_edited):
                    dirs[:] = [d for d in dirs if d.lower() not in (
                        "backups", "_temp_merged", ".git", "node_modules", "03_photos_export", "03_export_foto"
                    )]
                    f_set = set(files)
                    photo_files = [f for f in ("0.jpg", "50.jpg", "100.jpg") if f in f_set]
                    rel = os.path.relpath(root, dir_edited).replace("\\", "/")
                    parts = [p for p in rel.split("/") if p and p != "."]
                    if not parts or len(parts) < 2:
                        continue
                    if not photo_files:
                        continue
                    detail = parts[-1]
                    category = parts[-2] if len(parts) >= 2 else "ASET"
                    station = parts[-3] if len(parts) >= 3 else (parts[0] if len(parts) >= 1 else "STN")
                    tim = ""
                    for p in parts:
                        if re.match(r"^tim[_\s]\d+$", p, re.IGNORECASE):
                            tim = p.replace("_", " ").title()
                            break

                    key = (station.upper(), category.upper(), detail.upper())
                    if key not in asset_dict:
                        asset_dict[key] = {
                            "station": station,
                            "category": category,
                            "detail": detail,
                            "raw_dir": None,
                            "raw_files": set(),
                            "edited_dir": root,
                            "edited_files": f_set,
                            "tim": tim
                        }
                    else:
                        # Prioritaskan folder editan yang punya foto aktual, manualEdit, atau mtime terbaru
                        prev_dir = asset_dict[key].get("edited_dir") or ""
                        prev_files = asset_dict[key].get("edited_files") or set()
                        prev_has_photos = any(pf in prev_files for pf in ("0.jpg", "50.jpg", "100.jpg"))
                        replace_edited = False
                        if not prev_dir or not prev_has_photos:
                            replace_edited = True
                        else:
                            cur_manual = False
                            prev_manual = False
                            if "meta.json" in f_set:
                                try:
                                    with open(os.path.join(root, "meta.json"), "r", encoding="utf-8", errors="ignore") as _mf_test:
                                        _m_test = json.load(_mf_test)
                                        cur_manual = any(isinstance(v, dict) and v.get("manualEdit") for v in _m_test.values())
                                except Exception:
                                    pass
                            if "meta.json" in prev_files:
                                try:
                                    with open(os.path.join(prev_dir, "meta.json"), "r", encoding="utf-8", errors="ignore") as _mf_prev:
                                        _m_prev = json.load(_mf_prev)
                                        prev_manual = any(isinstance(v, dict) and v.get("manualEdit") for v in _m_prev.values())
                                except Exception:
                                    pass
                            if cur_manual and not prev_manual:
                                replace_edited = True
                            elif cur_manual == prev_manual:
                                try:
                                    cur_mtime = max(os.path.getmtime(os.path.join(root, pf)) for pf in photo_files)
                                    prev_pfs = [pf for pf in ("0.jpg", "50.jpg", "100.jpg") if pf in prev_files]
                                    prev_mtime = max(os.path.getmtime(os.path.join(prev_dir, pf)) for pf in prev_pfs) if prev_pfs else 0.0
                                    if cur_mtime > prev_mtime:
                                        replace_edited = True
                                except Exception:
                                    pass

                        if replace_edited:
                            asset_dict[key]["edited_dir"] = root
                            asset_dict[key]["edited_files"] = f_set
                            if tim:
                                asset_dict[key]["tim"] = tim

            # 3. Baca daftar kolase yang telah dipotong dari cropped_collages.json atau manifest
            cropped_set = set()
            for cand_crop in [
                os.path.join(export_root, "logs", "cropped_collages.json"),
                os.path.join(BASE_DIR, "logs", "cropped_collages.json"),
            ]:
                if os.path.isfile(cand_crop):
                    try:
                        with open(cand_crop, "r", encoding="utf-8") as f_c:
                            c_data = json.load(f_c)
                            if isinstance(c_data, list):
                                for x in c_data:
                                    cropped_set.add(str(x).replace("\\", "/").lower())
                            elif isinstance(c_data, dict) and "collages" in c_data:
                                for item in c_data.get("collages", []):
                                    if "rel_path" in item:
                                        cropped_set.add(str(item["rel_path"]).replace("\\", "/").lower())
                        break
                    except Exception:
                        pass

            # 3b. Baca daftar kolase yang PERLU CROP manual dari collage_needs_crop.json
            needs_crop_set = set()
            for cand_needs in [
                os.path.join(export_root, "logs", "collage_needs_crop.json"),
                os.path.join(BASE_DIR, "logs", "collage_needs_crop.json"),
            ]:
                if os.path.isfile(cand_needs):
                    try:
                        with open(cand_needs, "r", encoding="utf-8") as f_n:
                            n_data = json.load(f_n)
                        if isinstance(n_data, list):
                            for x in n_data:
                                needs_crop_set.add(str(x).replace("\\", "/").strip("/").lower())
                        elif isinstance(n_data, dict):
                            for item in n_data.get("needs_crop", []):
                                rel_n = item.get("rel_path") if isinstance(item, dict) else item
                                if rel_n:
                                    needs_crop_set.add(str(rel_n).replace("\\", "/").strip("/").lower())
                        break
                    except Exception:
                        pass

            # 4. Pre-scan folder 03_photos_cropped_temp jika ada (hanya sekali)
            temp_cropped_root = os.path.join(export_root, "03_photos_cropped_temp")
            temp_cropped_set = set()
            if os.path.isdir(temp_cropped_root):
                for t_root, t_dirs, t_files in os.walk(temp_cropped_root):
                    t_dirs[:] = [d for d in t_dirs if d.lower() not in ("backups", "_temp_merged")]
                    for tf in t_files:
                        if tf.lower() in ("0.jpg", "50.jpg", "100.jpg"):
                            rel_t = os.path.relpath(os.path.join(t_root, tf), temp_cropped_root).replace("\\", "/").lower()
                            temp_cropped_set.add(rel_t)

            # Bangun list aset terpadu (100% in-memory checks)
            url_timestamp = int(time.time())
            assets = []
            for (st_u, cat_u, det_u), ainfo in asset_dict.items():
                station = ainfo["station"]
                category = ainfo["category"]
                detail = ainfo["detail"]
                raw_dir = ainfo["raw_dir"]
                raw_files = ainfo.get("raw_files") or set()
                edited_dir = ainfo["edited_dir"]
                edited_files = ainfo.get("edited_files") or set()
                tim = ainfo["tim"]

                norm_detail = _canon_station_pair(_strip_gallery_date_suffix(detail))
                raw_detail = detail.strip().upper()

                cat_u_lookup = _normalize_gallery_category(category)
                detail_canon = _canon_jpl_ident(detail)
                matching_targets = (
                    cat_target_files_map.get((cat_u_lookup, norm_detail))
                    or cat_target_files_map.get((cat_u_lookup, raw_detail))
                    or cat_target_files_map.get((cat_u_lookup, detail_canon))
                    or target_files_map.get(norm_detail)
                    or target_files_map.get(raw_detail)
                    or target_files_map.get(detail_canon)
                    or []
                )
                # sourceFiles sekarang berupa DAFTAR (bisa multi-PDF per aset).
                def _collect_src(*keys):
                    out = []
                    for k in keys:
                        for p in (k or []):
                            if p not in out:
                                out.append(p)
                    return out
                matching_source = _collect_src(
                    cat_source_files_map.get((cat_u_lookup, norm_detail)),
                    cat_source_files_map.get((cat_u_lookup, raw_detail)),
                    cat_source_files_map.get((cat_u_lookup, detail_canon)),
                    source_files_map.get(norm_detail),
                    source_files_map.get(raw_detail),
                    source_files_map.get(detail_canon),
                )

                sched_photo_map = {}
                sched_asset_date = ""
                key_cands = [
                    norm_detail, raw_detail, detail_canon,
                    f"{station.strip().upper()} {norm_detail}",
                    f"{category.strip().upper()} {norm_detail}",
                ]
                cat_lookup_cands = [cat_u_lookup]
                if cat_u_lookup == "JPL":
                    cat_lookup_cands.append("PTPP")
                elif cat_u_lookup == "PTPP":
                    cat_lookup_cands.append("JPL")
                for k_c in key_cands:
                    for cat_c in cat_lookup_cands:
                        if not sched_photo_map and (cat_c, k_c) in cat_schedule_photos_map:
                            sched_photo_map = cat_schedule_photos_map[(cat_c, k_c)]
                        if not sched_asset_date and (cat_c, k_c) in cat_schedule_date_map:
                            sched_asset_date = cat_schedule_date_map[(cat_c, k_c)]
                for k_c in key_cands:
                    if not sched_photo_map and k_c in schedule_photos_map:
                        sched_photo_map = schedule_photos_map[k_c]
                    if not sched_asset_date and k_c in schedule_date_map:
                        sched_asset_date = schedule_date_map[k_c]

                date_text = ""
                meta_data = {}
                meta_date_text = ""
                if "meta.json" in edited_files and edited_dir:
                    mf = os.path.join(edited_dir, "meta.json")
                    try:
                        with open(mf, "r", encoding="utf-8", errors="ignore") as m_file:
                            meta_data = json.load(m_file)
                        for pk in ["0.jpg", "50.jpg", "100.jpg"]:
                            if pk in meta_data and isinstance(meta_data[pk], dict) and meta_data[pk].get("dateText"):
                                cand_dt = meta_data[pk]["dateText"]
                                if ":" in cand_dt:
                                    meta_date_text = cand_dt
                                    break
                                elif not meta_date_text:
                                    meta_date_text = cand_dt
                    except Exception:
                        pass

                if meta_date_text and ":" in meta_date_text:
                    date_text = meta_date_text
                elif sched_photo_map.get("0.jpg"):
                    date_text = sched_photo_map["0.jpg"]
                elif sched_asset_date and ":" in sched_asset_date:
                    date_text = sched_asset_date
                elif meta_date_text:
                    date_text = meta_date_text
                if not date_text and sched_asset_date:
                    date_text = sched_asset_date

                rel_dir = f"{station}/{category}/{detail}"
                photos = []
                for p_name in ["0.jpg", "50.jpg", "100.jpg"]:
                    has_raw = p_name in raw_files
                    has_edited = p_name in edited_files

                    if not has_raw and not has_edited:
                        continue

                    raw_path = os.path.join(raw_dir, p_name) if has_raw else None
                    edited_path = os.path.join(edited_dir, p_name) if has_edited else None

                    raw_url = f"/api/timemark/photo-file?path={urllib.parse.quote(os.path.abspath(raw_path))}&t={url_timestamp}" if has_raw else None
                    edited_url = f"/api/timemark/photo-file?path={urllib.parse.quote(os.path.abspath(edited_path))}&t={url_timestamp}" if has_edited else None

                    clean_name = f"{os.path.splitext(p_name)[0]}.clean.jpg"
                    has_clean = clean_name in edited_files
                    clean_path = os.path.join(edited_dir, clean_name) if has_clean else None
                    clean_url = f"/api/timemark/photo-file?path={urllib.parse.quote(os.path.abspath(clean_path))}&t={url_timestamp}" if has_clean else None

                    rel_p = f"{station}/{category}/{detail}/{p_name}".replace("\\", "/")
                    has_temp = rel_p.lower() in temp_cropped_set
                    temp_photo_path = os.path.join(temp_cropped_root, station, category, detail, p_name) if has_temp else None
                    temp_url = f"/api/timemark/photo-file?path={urllib.parse.quote(os.path.abspath(temp_photo_path))}&t={url_timestamp}" if has_temp else None

                    cat_u = category.upper()
                    is_cat_eligible = any(k in cat_u for k in ("CATUDAYA", "CATU DAYA", "PDSE", "PTDS", "PTLS"))
                    is_needs_crop = rel_p.lower() in needs_crop_set
                    is_collage = bool(has_temp or (rel_p.lower() in cropped_set) or is_cat_eligible or is_needs_crop)

                    has_backup = bool(has_raw and (f"{p_name}.original_backup.jpg" in raw_files or f"{p_name}.orig.jpg" in raw_files))

                    p_meta = dict(meta_data.get(p_name, {})) if isinstance(meta_data.get(p_name), dict) else {}
                    existing_p_dt = p_meta.get("dateText", "")
                    if not existing_p_dt or ":" not in existing_p_dt:
                        if p_name in sched_photo_map:
                            p_meta["dateText"] = sched_photo_map[p_name]
                        elif existing_p_dt:
                            pass
                        elif date_text:
                            p_meta["dateText"] = date_text

                    photos.append({
                        "name": p_name,
                        "rawUrl": raw_url,
                        "editedUrl": edited_url,
                        "cleanUrl": clean_url,
                        "hasClean": has_clean,
                        "tempUrl": temp_url,
                        "croppedUrl": temp_url,
                        "timeUrl": None,
                        "coordUrl": None,
                        "hasRaw": has_raw,
                        "hasEdited": has_edited,
                        "hasTemp": has_temp,
                        "hasCropped": has_temp,
                        "hasTime": False,
                        "hasCoord": False,
                        "isCollage": is_collage,
                        "needsManualCrop": is_needs_crop,
                        "hasNeedsCrop": is_needs_crop,
                        "hasBackup": has_backup,
                        "meta": p_meta,
                        "url": (clean_url if has_clean else edited_url) if has_edited else (temp_url if has_temp else raw_url)
                    })

                has_any_edited = any(p["hasEdited"] for p in photos)
                has_any_collage = any(p["isCollage"] for p in photos)
                has_any_needs_crop = any(p.get("needsManualCrop") for p in photos)
                assets.append({
                    "station": station,
                    "btp": station,
                    "category": category,
                    "detail": detail,
                    "identifier": detail,
                    "relDir": rel_dir,
                    "relPath": rel_dir,
                    "dateText": date_text,
                    "targetFiles": matching_targets,
                    "sourceFile": matching_source[0] if matching_source else "",
                    "sourceFiles": matching_source,
                    "photos": photos,
                    "hasEdited": has_any_edited,
                    "isEdited": has_any_edited,
                    "isCollage": has_any_collage,
                    "needsManualCrop": has_any_needs_crop,
                    "hasNeedsCrop": has_any_needs_crop,
                    "tim": tim,
                    "sourceType": "timemark" if has_any_edited else "export"
                })

            if not assets and os.path.isdir(folder):
                deep_res = scan_deep_photo_subfolders(folder)
                assets = deep_res[0] if isinstance(deep_res, (list, tuple)) else deep_res
            if isinstance(assets, (list, tuple)):
                assets = list(assets)
                assets.sort(key=lambda a: (0 if a.get("hasEdited") else (1 if a.get("photos") else 2), a.get("station", ""), a.get("category", ""), a.get("detail", "")))
            else:
                assets = []

            resp_data = {
                "ok": True,
                "assets": assets,
                "targetFiles": sorted(target_files_list, key=lambda x: x["file"]),
                "sourceFiles": sorted(source_files_list),
                "editedCount": sum(1 for a in assets if a.get("hasEdited")),
                "exportCount": sum(1 for a in assets if not a.get("hasEdited")),
                "total": len(assets),
                "loadedSchedule": loaded_schedule_path
            }
            _TIMEMARK_PHOTOS_CACHE["key"] = cache_key
            _TIMEMARK_PHOTOS_CACHE["time"] = time.time()
            _TIMEMARK_PHOTOS_CACHE["data"] = resp_data
            self._json(resp_data)
        except Exception as e:
            _log(f"Error scanning photos: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_fs_tree(self, parsed):
        """GET /api/fs/tree?path=<abs>&status=0|1 — satu level, read-only, cache 8 s."""
        try:
            qs = urllib.parse.parse_qs(parsed.query)
            raw = qs.get("path", [""])[0]
            with_status = qs.get("status", ["0"])[0] in ("1", "true")
            if not raw:
                self._json({"ok": True, "path": "", "nodes": [], "status": with_status})
                return
            resolved = resolve_fuzzy_path(raw)
            if not resolved or not os.path.isdir(resolved):
                self._json({"ok": False, "error": "Folder tidak ditemukan"})
                return
            real = os.path.realpath(resolved)
            if not with_status:
                # status=0 hanya cek keberadaan root; listing mahal hanya untuk root terbuka.
                self._json({"ok": True, "path": real, "nodes": [], "status": False})
                return
            cache_key = f"{real}::True"
            now = time.time()
            if _FS_TREE_CACHE.get("key") == cache_key and (now - _FS_TREE_CACHE.get("time", 0)) < 8:
                self._json(_FS_TREE_CACHE["data"])
                return

            nodes = []
            with os.scandir(real) as it:
                for e in it:
                    if _fs_skip(e.name):
                        continue
                    try:
                        is_dir = e.is_dir()
                        st = e.stat()
                    except OSError:
                        continue
                    ext = "" if is_dir else os.path.splitext(e.name)[1].lstrip(".").lower()
                    node = {
                        "path": e.path,
                        "name": e.name,
                        "type": "dir" if is_dir else "file",
                        "ext": ext,
                        "size": 0 if is_dir else int(st.st_size),
                        "mtime": int(st.st_mtime * 1000),
                        "hasChildren": False,
                        "childCount": 0,
                        "flags": {"jpg": 0, "meta": 0, "txt": 0, "clean": 0},
                    }
                    if is_dir:
                        node.update(_fs_child_info(e.path))
                        if with_status and node["flags"]["jpg"] > 0:
                            node["status"] = _asset_status_summary(e.path)
                    elif ext in ("jpg", "jpeg"):
                        node["flags"]["jpg"] = 1
                        if e.name.lower().endswith(".clean.jpg"):
                            node["flags"]["clean"] = 1
                    elif e.name.lower() == "meta.json":
                        node["flags"]["meta"] = 1
                    elif ext == "txt":
                        node["flags"]["txt"] = 1
                    nodes.append(node)
            nodes.sort(key=lambda n: (n["type"] != "dir", _fs_natural_key(n["name"])))
            data = {"ok": True, "path": real, "nodes": nodes, "status": with_status}
            _FS_TREE_CACHE.update({"key": cache_key, "time": now, "data": data})
            self._json(data)
        except Exception as e:
            _log(f"Error fs tree: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_asset_status(self, parsed):
        """GET /api/timemark/asset-status?path=<.../03_export_foto/.../ZP xx>."""
        try:
            qs = urllib.parse.parse_qs(parsed.query)
            raw = qs.get("path", [""])[0]
            if not raw:
                self._json({"ok": True, **_asset_status_empty()})
                return
            resolved = resolve_fuzzy_path(raw)
            if not resolved or not os.path.isdir(resolved):
                self._json({"ok": False, "error": "Folder tidak ditemukan"})
                return
            data = _asset_status_summary(resolved)
            data["ok"] = True
            data["path"] = os.path.realpath(resolved)
            self._json(data)
        except Exception as e:
            _log(f"Error asset status: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_photo_file(self, parsed):
        try:
            qs = urllib.parse.parse_qs(parsed.query)
            file_path = qs.get("path", [""])[0]
            if not file_path or not os.path.isfile(file_path):
                self.send_error(404, "Berkas foto tidak ditemukan")
                return
            with open(file_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if file_path.lower().endswith(".png") else "image/jpeg")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-cache, max-age=0, must-revalidate")
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self.send_error(500, str(e))

    def _handle_timemark_pegawai_get(self):
        try:
            pegawai_file = os.path.join(APP_DATA_DIR, "daftar_pegawai.json")
            if not os.path.isfile(pegawai_file):
                pegawai_file = os.path.join(ENGINE_DIR, "daftar_pegawai.json")
            if not os.path.isfile(pegawai_file):
                pegawai_file = os.path.join(BASE_DIR, "config", "daftar_pegawai.json")

            presets_file = os.path.join(APP_DATA_DIR, "employee_presets.json")
            if not os.path.isfile(presets_file):
                presets_file = os.path.join(ENGINE_DIR, "employee_presets.json")
            if not os.path.isfile(presets_file):
                presets_file = os.path.join(BASE_DIR, "config", "employee_presets.json")

            daftar_pegawai = {}
            if os.path.isfile(pegawai_file):
                with open(pegawai_file, "r", encoding="utf-8") as f:
                    daftar_pegawai = json.load(f)

            presets_data = {}
            if os.path.isfile(presets_file):
                with open(presets_file, "r", encoding="utf-8") as f:
                    presets_data = json.load(f)

            active_id = presets_data.get("active_preset_id", "")
            active_name = ""
            if active_id:
                for p in presets_data.get("presets", []):
                    if p.get("id") == active_id:
                        active_name = p.get("name", "")
                        break
            if not active_name and presets_data.get("presets"):
                active_name = presets_data["presets"][0].get("name", "Standar")

            self._json({
                "ok": True,
                "daftar_pegawai": daftar_pegawai,
                "presets": presets_data.get("presets", []),
                "active_preset_id": active_id,
                "active_preset_name": active_name
            })
        except Exception as e:
            _log(f"Get pegawai error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_set_active_preset(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            preset_id = data.get("presetId") or data.get("active_preset_id")

            if not preset_id:
                self._json({"ok": False, "error": "Preset ID tidak diberikan."}, 400)
                return

            presets_file = os.path.join(APP_DATA_DIR, "employee_presets.json")
            if not os.path.isfile(presets_file):
                presets_file = os.path.join(ENGINE_DIR, "employee_presets.json")

            p_data = {}
            if os.path.isfile(presets_file):
                with open(presets_file, "r", encoding="utf-8") as f:
                    p_data = json.load(f)

            p_data["active_preset_id"] = preset_id
            selected_preset = next((p for p in p_data.get("presets", []) if p.get("id") == preset_id), None)

            # 1. Simpan permanen ke APP_DATA_DIR (Prioritas Utama)
            _atomic_write_json(os.path.join(APP_DATA_DIR, "employee_presets.json"), p_data)

            # Sinkronkan cadangan ke ENGINE_DIR jika memungkinkan
            try:
                _atomic_write_json(os.path.join(ENGINE_DIR, "employee_presets.json"), p_data)
            except Exception:
                pass

            if selected_preset and selected_preset.get("data"):
                _atomic_write_json(os.path.join(APP_DATA_DIR, "daftar_pegawai.json"), selected_preset["data"])
                try:
                    _atomic_write_json(os.path.join(ENGINE_DIR, "daftar_pegawai.json"), selected_preset["data"])
                except Exception:
                    pass

            _log(f"Active preset changed to: {preset_id} ({selected_preset.get('name') if selected_preset else ''})")
            self._json({
                "ok": True,
                "active_preset_id": preset_id,
                "active_preset_name": selected_preset.get("name") if selected_preset else "",
                "daftar_pegawai": selected_preset.get("data") if selected_preset else {}
            })
        except Exception as e:
            _log(f"Set active preset error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_pegawai_post(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            if "daftar_pegawai" in data:
                _atomic_write_json(os.path.join(APP_DATA_DIR, "daftar_pegawai.json"), data["daftar_pegawai"])
                try:
                    _atomic_write_json(os.path.join(ENGINE_DIR, "daftar_pegawai.json"), data["daftar_pegawai"])
                except Exception:
                    pass

            if "presets" in data or "active_preset_id" in data:
                presets_file = os.path.join(APP_DATA_DIR, "employee_presets.json")
                if not os.path.isfile(presets_file):
                    presets_file = os.path.join(ENGINE_DIR, "employee_presets.json")
                existing_presets = {}
                if os.path.isfile(presets_file):
                    try:
                        with open(presets_file, "r", encoding="utf-8") as f:
                            existing_presets = json.load(f)
                    except Exception:
                        pass
                if "presets" in data:
                    existing_presets["presets"] = data["presets"]
                if "active_preset_id" in data:
                    existing_presets["active_preset_id"] = data["active_preset_id"]

                _atomic_write_json(os.path.join(APP_DATA_DIR, "employee_presets.json"), existing_presets)
                try:
                    _atomic_write_json(os.path.join(ENGINE_DIR, "employee_presets.json"), existing_presets)
                except Exception:
                    pass

            self._json({"ok": True, "message": "Profil pegawai berhasil disimpan secara permanen."})
        except Exception as e:
            _log(f"Save pegawai error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_export_presets(self):
        try:
            presets_file = os.path.join(APP_DATA_DIR, "employee_presets.json")
            if not os.path.isfile(presets_file):
                presets_file = os.path.join(ENGINE_DIR, "employee_presets.json")

            if not os.path.isfile(presets_file):
                self._json({"ok": False, "error": "Berkas preset belum tersedia untuk diekspor."}, 404)
                return

            default_name = f"backup_preset_pegawai_{time.strftime('%Y%m%d_%H%M%S')}.json"
            chosen_path = _save_file_dialog_native(default_name)
            if not chosen_path:
                self._json({"ok": False, "cancelled": True})
                return

            shutil.copy2(presets_file, chosen_path)
            _log(f"Presets exported successfully to: {chosen_path}")
            self._json({
                "ok": True,
                "message": f"Cadangan preset berhasil disimpan ke: {os.path.basename(chosen_path)}",
                "path": chosen_path
            })
        except Exception as e:
            _log(f"Export presets error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_import_presets(self):
        try:
            chosen_path = _pick_json_file_native("Pilih Berkas Cadangan Preset Pegawai (*.json)")
            if not chosen_path or not os.path.isfile(chosen_path):
                self._json({"ok": False, "cancelled": True})
                return

            with open(chosen_path, "r", encoding="utf-8") as f:
                imported_data = json.load(f)

            if not isinstance(imported_data, dict):
                self._json({"ok": False, "error": "Format berkas JSON tidak valid (harus objek JSON)."}, 400)
                return

            if "presets" not in imported_data or not isinstance(imported_data["presets"], list):
                self._json({"ok": False, "error": "Berkas JSON tidak memiliki daftar 'presets' yang valid."}, 400)
                return

            # Simpan permanen ke APP_DATA_DIR
            target_file = os.path.join(APP_DATA_DIR, "employee_presets.json")
            _atomic_write_json(target_file, imported_data)

            # Sinkronkan juga active_preset ke daftar_pegawai.json
            active_id = imported_data.get("active_preset_id")
            active_preset = None
            if active_id:
                active_preset = next((p for p in imported_data["presets"] if p.get("id") == active_id), None)
            if not active_preset and imported_data["presets"]:
                active_preset = imported_data["presets"][0]
                active_id = active_preset.get("id")
                imported_data["active_preset_id"] = active_id
                _atomic_write_json(target_file, imported_data)

            if active_preset and active_preset.get("data"):
                pegawai_target = os.path.join(APP_DATA_DIR, "daftar_pegawai.json")
                _atomic_write_json(pegawai_target, active_preset["data"])

            _log(f"Presets successfully imported from: {chosen_path} ({len(imported_data.get('presets', []))} presets)")
            self._json({
                "ok": True,
                "message": f"Berhasil memulihkan {len(imported_data.get('presets', []))} preset dari {os.path.basename(chosen_path)}!",
                "presets": imported_data.get("presets", []),
                "active_preset_id": active_id,
                "active_preset_name": active_preset.get("name", "") if active_preset else ""
            })
        except json.JSONDecodeError as je:
            self._json({"ok": False, "error": f"Berkas JSON rusak atau tidak dapat dibaca: {je}"}, 400)
        except Exception as e:
            _log(f"Import presets error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_process_single(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            base_dir = data.get("baseExportDir") or data.get("folder") or ""
            raw_rel = data.get("rawRelPath") or data.get("assetRelPath") or ""
            photo_name = data.get("photoName") or ""
            detector = data.get("detector") or "paddle_ocr"
            tim_group = data.get("timGroup", "Tim_1")
            custom_date = data.get("dateText", "").strip()
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()

            if not raw_rel:
                self._json({"ok": False, "error": "Path aset (rawRelPath) wajib diberikan."}, 400)
                return

            norm_rel = raw_rel.replace("\\", "/").strip("/")
            parts = norm_rel.split("/")
            if norm_rel.lower().endswith(".jpg"):
                asset_rel = "/".join(parts[:-1])
                target_fnames = [parts[-1]]
            else:
                asset_rel = norm_rel
                if photo_name and photo_name.lower().endswith(".jpg"):
                    target_fnames = [photo_name]
                else:
                    target_fnames = ["0.jpg", "50.jpg", "100.jpg"]

            export_root, photos_export, photos_edited, edit_err = _resolve_photo_dirs_with_edited(base_dir, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return
            os.makedirs(photos_edited, exist_ok=True)

            custom_sched = data.get("schedulePath") or data.get("schedule") or ""
            target_dir_req = data.get("targetDir") or ""
            schedule_file = _resolve_target_schedule_file(
                target_dir=target_dir_req,
                export_root=export_root,
                schedule_param=custom_sched,
            ) or ""

            # Cari tanggal dari schedule.json atau meta.json jika custom_date tidak diberikan
            date_to_use = custom_date
            if not date_to_use:
                # Coba cari dari meta.json
                for cmf in [
                    os.path.join(photos_edited, tim_group, asset_rel, "meta.json"),
                    os.path.join(photos_edited, asset_rel, "meta.json")
                ]:
                    if os.path.isfile(cmf):
                        try:
                            with open(cmf, "r", encoding="utf-8", errors="ignore") as mf:
                                m_data = json.load(mf)
                                for p_val in m_data.values():
                                    if isinstance(p_val, dict) and p_val.get("dateText"):
                                        date_to_use = p_val["dateText"]
                                        break
                                if date_to_use:
                                    break
                        except Exception:
                            pass

            def calc_photo_date(base_dt, stem):
                clean_dt = str(base_dt or "").strip()
                m = re.search(r"^(.*?\d{4})\s+(\d{2}):(\d{2})$", clean_dt)
                if not m:
                    if clean_dt:
                        default_time = "08:00" if stem == "0" else ("08:22" if stem == "50" else "08:45")
                        return f"{clean_dt} {default_time}"
                    return clean_dt
                d_part, hh, mm = m.group(1), int(m.group(2)), int(m.group(3))
                tot = hh * 60 + mm
                pct = 50 if stem == "50" else (100 if stem == "100" else 0)
                tot += round((pct * 45) / 100)
                return f"{d_part} {(tot // 60) % 24:02d}:{tot % 60:02d}"

            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            def _process_one_fname(fname):
                stem = os.path.splitext(fname)[0]
                p_date = calc_photo_date(date_to_use, stem) if date_to_use else ""

                temp_cand = os.path.join(export_root, "03_photos_cropped_temp", asset_rel, fname)
                in_cand = os.path.join(photos_export, asset_rel, fname)
                if os.path.isfile(temp_cand):
                    in_cand = temp_cand
                elif not os.path.isfile(in_cand):
                    in_cand = os.path.join(photos_edited, tim_group, asset_rel, fname)
                    if not os.path.isfile(in_cand):
                        return fname, False, None

                out_target = os.path.join(photos_edited, tim_group, asset_rel, fname)
                os.makedirs(os.path.dirname(out_target), exist_ok=True)

                # A3/C6: sebelum reprocess, buang warisan label .txt palsu, .clean.jpg
                # dan marker .unedited milik foto yang sebelumnya gagal OCR / konsensus
                # saudara, baik di 04 maupun di 03 (export/cropped). Sinkronkan ke Tim_1..4.
                try:
                    status_src = os.path.join(os.path.dirname(out_target), "meta.json")
                    prev = {}
                    if os.path.isfile(status_src):
                        with open(status_src, "r", encoding="utf-8") as mf:
                            prev = (json.load(mf) or {}).get(fname, {}) or {}
                    bad_prev = bool(prev.get("ocrFailed") or prev.get("needCorrection")
                                    or prev.get("stage") in ("stage_fallback_skipped",
                                                             "stage_consensus_sibling", "stage_fallback"))
                    if bad_prev:
                        for d in (os.path.dirname(out_target), os.path.dirname(in_cand),
                                  os.path.join(export_root, "03_export_foto", asset_rel),
                                  os.path.join(export_root, "03_photos_cropped_temp", asset_rel)):
                            for suffix in (".txt", ".clean.jpg", ".unedited"):
                                victim = os.path.join(d, stem + suffix) if suffix != ".unedited" else os.path.join(d, fname + suffix)
                                if os.path.isfile(victim):
                                    try:
                                        os.remove(victim)
                                    except OSError:
                                        pass
                        for alt_t in ["Tim_1", "Tim_2", "Tim_3", "Tim_4"]:
                            td = os.path.join(photos_edited, alt_t, asset_rel) if alt_t else os.path.join(photos_edited, asset_rel)
                            for suffix in (".txt", ".clean.jpg", ".unedited"):
                                victim = os.path.join(td, stem + suffix) if suffix != ".unedited" else os.path.join(td, fname + suffix)
                                if os.path.isfile(victim):
                                    try:
                                        os.remove(victim)
                                    except OSError:
                                        pass
                except Exception:
                    pass

                args = [
                    "--input", in_cand,
                    "--single-out", out_target,
                    "--detector", detector,
                    "--ignore-manual"
                ]
                if p_date:
                    args.extend(["--date", p_date])
                elif os.path.isfile(schedule_file):
                    args.extend(["--schedule", schedule_file])

                # Jalur Cepat via Resident AI Worker (~0.7s - 1.5s per foto)
                used_daemon = _try_daemon_process_image({
                    "image_path": in_cand,
                    "output_path": out_target,
                    "date": p_date,
                    "detector": detector,
                    "ignore_manual": True
                })

                # Fallback ke subproses standar jika daemon tidak merespons
                if not used_daemon:
                    cmd = make_script_cmd("edit_timemark_ide1.py", args)
                    proc = subprocess.run(
                        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                    )

                if os.path.isfile(out_target):
                    stem = os.path.splitext(fname)[0]
                    clean_src = os.path.join(os.path.dirname(out_target), f"{stem}.clean.jpg")
                    meta_src = os.path.join(os.path.dirname(out_target), "meta.json")
                    # Hanya sinkronkan ke folder Tim lain yang SUDAH ADA secara fisik (jangan membuat folder Tim baru secara paksa)
                    for alt_t in ["Tim_1", "Tim_2", "Tim_3", "Tim_4"]:
                        target_dir = os.path.join(photos_edited, alt_t, asset_rel) if alt_t else os.path.join(photos_edited, asset_rel)
                        parent_tim_dir = os.path.join(photos_edited, alt_t) if alt_t else photos_edited
                        if os.path.isdir(parent_tim_dir) and os.path.abspath(target_dir) != os.path.abspath(os.path.dirname(out_target)):
                            try:
                                if os.path.isdir(target_dir):
                                    shutil.copy2(out_target, os.path.join(target_dir, fname))
                                    if os.path.isfile(clean_src):
                                        shutil.copy2(clean_src, os.path.join(target_dir, f"{stem}.clean.jpg"))
                                    if os.path.isfile(meta_src):
                                        shutil.copy2(meta_src, os.path.join(target_dir, "meta.json"))
                            except Exception:
                                pass
                    out_target_url = f"/api/timemark/photo-file?path={urllib.parse.quote(out_target)}&t={int(time.time())}"
                    # B4: baca status aktual hasil engine dari disk sebelum membangun m_info.
                    actual_status = {}
                    try:
                        if os.path.isfile(meta_src):
                            with open(meta_src, "r", encoding="utf-8") as mf:
                                actual_status = (json.load(mf) or {}).get(fname, {}) or {}
                    except Exception:
                        actual_status = {}
                    return fname, True, {
                        "dateText": p_date,
                        "detector": detector,
                        "ocrFailed": bool(actual_status.get("ocrFailed", False)),
                        "needCorrection": bool(actual_status.get("needCorrection", False)),
                        "stage": actual_status.get("stage", ""),
                        "baked": bool(actual_status.get("baked", False)),
                        "timestamp": time.time(),
                        "out_target": out_target,
                        "outputUrl": out_target_url
                    }
                return fname, False, None

            results = []
            processed = 0
            meta_saved = {}
            # 2 worker: inference GPU tetap diserialisasi lock daemon (LaMa), jadi
            # paralel 2 hanya menumpuk I/O/OCR tanpa risiko tabrakan alokasi CUDA.
            if len(target_fnames) > 1:
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=2) as _svg_ex:
                    _svg_pairs = list(zip(target_fnames, _svg_ex.map(_process_one_fname, target_fnames)))
            else:
                _svg_pairs = [(f, _process_one_fname(f)) for f in target_fnames]
            for _fname, (r_fname, success, m_info) in _svg_pairs:
                results.append((r_fname, success, m_info))
                if success:
                    processed += 1
                    if m_info:
                        meta_saved[r_fname] = m_info

            final_returned_meta = {}
            if meta_saved:
                with _PROCESS_SINGLE_LOCK:
                    meta_dirs = {os.path.join(photos_edited, tim_group, asset_rel)}
                    for alt_t in ["Tim_1", "Tim_2", "Tim_3", "Tim_4"]:
                        ad = os.path.join(photos_edited, alt_t, asset_rel) if alt_t else os.path.join(photos_edited, asset_rel)
                        if os.path.isdir(ad):
                            meta_dirs.add(ad)

                    primary_meta_file = os.path.join(photos_edited, tim_group, asset_rel, "meta.json")
                    if os.path.isfile(primary_meta_file):
                        try:
                            with open(primary_meta_file, "r", encoding="utf-8") as mf:
                                final_returned_meta = json.load(mf)
                        except Exception:
                            final_returned_meta = {}

                    for fname, m_dict in meta_saved.items():
                        if fname not in final_returned_meta:
                            final_returned_meta[fname] = {}
                        final_returned_meta[fname].update(m_dict)

                    for target_meta_dir in meta_dirs:
                        meta_file = os.path.join(target_meta_dir, "meta.json")
                        curr_meta = {}
                        if os.path.isfile(meta_file):
                            try:
                                with open(meta_file, "r", encoding="utf-8") as mf:
                                    curr_meta = json.load(mf)
                            except Exception:
                                pass
                        for fname, m_dict in final_returned_meta.items():
                            if fname not in curr_meta:
                                curr_meta[fname] = {}
                            curr_meta[fname].update(m_dict)
                        try:
                            with open(meta_file, "w", encoding="utf-8") as mf:
                                json.dump(curr_meta, mf, indent=2, ensure_ascii=False)
                        except Exception:
                            pass

            if processed > 0:
                _invalidate_timemark_photos_cache()
                detector_title = "LaMa AI (Hapus Teks)" if detector in ("paddle_ocr", "lama_ai") else ("Google AI Vision" if detector == "google_vision" else "Timpa Tanggal")
                
                # Cari preview file dari out_target yang berhasil dibuat
                preview_file = None
                for fname, success, minfo in results:
                    if success and minfo and minfo.get("out_target") and os.path.isfile(minfo["out_target"]):
                        preview_file = minfo["out_target"]
                        break
                if not preview_file and len(target_fnames) > 0:
                    cand_p = os.path.join(photos_edited, tim_group, asset_rel, target_fnames[0])
                    if os.path.isfile(cand_p):
                        preview_file = cand_p
                    else:
                        cand_p2 = os.path.join(photos_edited, asset_rel, target_fnames[0])
                        if os.path.isfile(cand_p2):
                            preview_file = cand_p2

                out_url = f"/api/timemark/photo-file?path={urllib.parse.quote(preview_file)}&t={int(time.time())}" if preview_file else None
                self._json({
                    "ok": True,
                    "success": True,
                    "processed": processed,
                    "detector": detector,
                    "outputUrl": out_url,
                    "meta": final_returned_meta,
                    "message": f"Berhasil memproses timemark untuk {processed} foto menggunakan {detector_title}!"
                })
            else:
                self._json({
                    "ok": False,
                    "error": "Tidak ada foto mentah yang ditemukan untuk diproses di folder aset tersebut."
                }, 404)
        except Exception as e:
            _log(f"Single timemark error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)


    def _handle_timemark_manual_edit(self):
        archive_locked = False
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            base_dir = data.get("baseExportDir") or data.get("folder") or ""
            source_dir = data.get("sourceDir") or ""
            target_dir = data.get("targetDir") or ""
            raw_rel = data.get("rawRelPath") or data.get("assetRelPath") or ""
            clean_rel = data.get("cleanRel") or ""
            archive = data.get("archive") is True
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()
            date_text = data.get("dateText", "").strip()
            y_pos = data.get("yPos")
            x_pos = data.get("xPos")
            apply_to_folder = data.get("applyToFolder", True)
            tim_group = data.get("timGroup", "Tim_1")
            detector = data.get("detector") or "paddle_ocr"
            # Bagian L (2026-11-20): drag kartu bisa meminta cap ulang JPG seketika.
            # Default false → perilaku lama (saveOnly murni meta.json).
            process_immediately = str(data.get(
                "processImmediately", data.get("process_immediately", False)
            )).lower() in ("1", "true", "yes")

            erase_behind = bool(data.get("eraseBehindBox"))

            if not raw_rel:
                self._json({"ok": False, "error": "rawRelPath wajib diisi."}, 400)
                return
            if archive:
                if not source_dir or not target_dir:
                    self._json({"ok": False, "error": "Pilih folder sumber dan tujuan terlebih dahulu."}, 400)
                    return
                archive_locked = _ARCHIVE_WRITE_LOCK.acquire(blocking=False)
                if not archive_locked:
                    self._json({"ok": False, "error": "Editor Tanggal Per Foto sedang memproses hasil."}, 409)
                    return

            norm_rel = raw_rel.replace("\\", "/").strip("/")
            parts = norm_rel.split("/")
            origin_stem = "0"
            if (archive and _is_archive_photo(norm_rel)) or norm_rel.lower().endswith(".jpg"):
                asset_rel = "/".join(parts[:-1])
                curr_fname = parts[-1]
                origin_stem = os.path.splitext(curr_fname)[0]
                target_fnames = [curr_fname] if not apply_to_folder else ["0.jpg", "50.jpg", "100.jpg"]
            else:
                asset_rel = norm_rel
                target_fnames = ["0.jpg", "50.jpg", "100.jpg"]

            # Modus Khusus: Batch Date Editor dengan sourceDir & targetDir (Folder 3 murni tanpa folder Tim_N)
            if source_dir and target_dir:
                if not archive and edited_dir_param:
                    # Lokasi manual peran "Foto hasil edit" menentukan folder tujuan.
                    _er2, _raw2, _edited2, _edit_err2 = _resolve_photo_dirs_with_edited(source_dir, edited_dir_param)
                    if _edit_err2:
                        self._json({"ok": False, "error": _edit_err2}, 400)
                        return
                    target_dir = _edited2
                if archive:
                    source, target = _archive_roots(source_dir, target_dir)
                    relative_photo = Path(raw_rel)
                    relative = relative_photo.parent
                    _archive_destination(target, relative_photo)
                    names = _archive_folder_photos(source, target, relative)
                    target_fnames = names if apply_to_folder else [name for name in names if name == relative_photo.name]
                    if not target_fnames:
                        self._json({"ok": False, "error": "Foto sumber tidak ditemukan. Pindai ulang folder sumber."}, 404)
                        return
                    dst_folder = _archive_output_folder(target, relative, target_fnames)
                    src_folder = str(source / relative)
                else:
                    norm_clean = (clean_rel or asset_rel).replace("\\", "/").strip("/")
                    parts_f3 = [
                        p for p in norm_clean.split("/")
                        if p and not re.match(r"^tim[_\s]\d+$", p, re.IGNORECASE)
                        and p.lower() not in ("04_photos_edited", "04_foto_edited", "03_export_foto", "03_photos_export", "03_export_foto_updated", "03_photos_cropped_temp", "04_time", "04_koordinat")
                    ]
                    dst_rel = "/".join(parts_f3) if parts_f3 else norm_clean
                    tim_norm = str(tim_group or "").strip().replace(" ", "_")
                    if tim_norm and re.match(r"^Tim_\d+$", tim_norm, re.IGNORECASE) and (
                        os.path.isdir(os.path.join(target_dir, tim_norm))
                        or os.path.basename(os.path.normpath(target_dir)).lower() in ("04_photos_edited", "04_foto_edited")
                    ):
                        dst_folder = os.path.normpath(os.path.join(target_dir, tim_norm, dst_rel))
                    else:
                        dst_folder = os.path.normpath(os.path.join(target_dir, dst_rel))
                    src_folder = None
                    for cand_s in [
                        os.path.normpath(os.path.join(source_dir, asset_rel)),
                        os.path.normpath(os.path.join(source_dir, dst_rel)),
                        os.path.normpath(os.path.join(source_dir, norm_clean))
                    ]:
                        if os.path.isdir(cand_s):
                            src_folder = cand_s
                            break
                    if not src_folder:
                        src_folder = os.path.normpath(os.path.join(source_dir, dst_rel))
                os.makedirs(dst_folder, exist_ok=True)

                dst_meta_path = os.path.join(dst_folder, "meta.json")
                dst_meta = {}
                if os.path.isfile(dst_meta_path):
                    try:
                        with open(dst_meta_path, "r", encoding="utf-8") as dmf:
                            dst_meta = json.load(dmf)
                    except Exception as e_meta_read:
                        _log(f"Manual edit meta read error on {dst_meta_path}: {e_meta_read}")
                        self._json({"ok": False, "error": f"Gagal membaca metadata timemark: {dst_meta_path}"}, 500)
                        return
                elif os.path.exists(dst_meta_path):
                    self._json({"ok": False, "error": f"Metadata timemark bukan berkas valid: {dst_meta_path}"}, 500)
                    return
                if not isinstance(dst_meta, dict):
                    self._json({"ok": False, "error": f"Format metadata timemark tidak valid: {dst_meta_path}"}, 500)
                    return

                sub_env = os.environ.copy()
                sub_env["PYTHONUNBUFFERED"] = "1"
                sub_env["PYTHONIOENCODING"] = "utf-8"

                # Virtual Layer default: JANGAN paksa cap fisik. `bakeStamp` hanya
                # memerintahkan bake ketika klien memintanya secara eksplisit.
                bake_stamp = bool(data.get("bakeStamp", False))
                save_only = bool(data.get("saveOnly", False))
                bake = bool(data.get("bake", False))
                if archive and save_only and apply_to_folder:
                    missing_outputs = [
                        fname for fname in target_fnames
                        if not os.path.isfile(os.path.join(dst_folder, fname))
                    ]
                    if missing_outputs:
                        _invalidate_timemark_photos_cache()
                        self._json({
                            "ok": False,
                            "error": (
                                f"Hasil edit belum tersedia untuk {len(missing_outputs)} dari {len(target_fnames)} foto "
                                f"di folder ini. Ekspor/Proses Timemark terlebih dahulu sebelum menyimpan Virtual Layer."
                            ),
                        }, 422)
                        return
                processed_count = 0
                baked_any = False
                for fname in target_fnames:
                    in_cand = os.path.join(src_folder, fname)
                    out_target = os.path.join(dst_folder, fname)
                    clean_name = _archive_clean_name(fname) if archive else f"{os.path.splitext(fname)[0]}.clean.jpg"
                    clean_cand = os.path.join(dst_folder, clean_name)
                    if not archive and not os.path.isfile(clean_cand):
                        cand_s_clean = os.path.join(src_folder, clean_name)
                        if os.path.isfile(cand_s_clean):
                            clean_cand = cand_s_clean

                    # saveOnly tanpa permintaan proses/bake → hanya simpan koordinat.
                    # Tindakan fisik hanya lewat permintaan eksplisit (proses/bake/tempel/hapus).
                    want_stamp = process_immediately or erase_behind or (not save_only) or bake or bake_stamp
                    if not want_stamp:
                        # Non-destructive virtual layer: simpan koordinat ke meta.json murni (<1 ms)
                        if archive and not os.path.isfile(out_target):
                            continue
                        processed_count += 1
                    elif (bake or bake_stamp) and (not erase_behind) and os.path.isfile(clean_cand):
                        # Fast-path in-memory stamp tanpa subprocess (bake fisik opsional)
                        if _stamp_clean_photo_direct(clean_cand, out_target, date_text, x_pos, y_pos):
                            processed_count += 1
                        elif archive:
                            continue
                    elif (not bake_stamp) and (not bake) and (not erase_behind) and os.path.isfile(clean_cand):
                        # Kembalikan output ke Virtual Layer bersih tanpa OCR/daemon ulang
                        os.makedirs(os.path.dirname(out_target), exist_ok=True)
                        if archive and Path(fname).suffix.lower() == ".png":
                            from PIL import Image
                            with Image.open(clean_cand) as clean_image:
                                clean_image.save(out_target)
                        else:
                            shutil.copy2(clean_cand, out_target)
                        processed_count += 1
                    else:
                        if not os.path.isfile(in_cand):
                            if not archive and os.path.isfile(out_target):
                                in_cand = out_target
                            else:
                                continue

                        cmd_args = [
                            "--input", in_cand,
                            "--single-out", out_target,
                            "--detector", detector,
                        ]
                        if data.get("includeTime") is False:
                            cmd_args.append("--no-time")
                        used_daemon = _try_daemon_process_image({
                            "image_path": in_cand,
                            "output_path": out_target,
                            "timemark_text": date_text,
                            "y_override": int(y_pos) if y_pos is not None and str(y_pos) != "" else None,
                            "x_override": int(x_pos) if x_pos is not None and str(x_pos) != "" else None,
                            "detector": detector,
                            "erase_behind_box": erase_behind,
                            "bake_stamp": bake_stamp,
                            "archive": archive,
                        })
                        if not used_daemon:
                            if archive:
                                cmd_args.append("--archive")
                            if bake_stamp:
                                cmd_args.append("--bake-stamp")
                            cmd = make_script_cmd("edit_timemark_ide1.py", cmd_args)
                            if date_text:
                                cmd.extend(["--date", date_text])
                            if erase_behind:
                                cmd.append("--erase-behind-box")
                            if y_pos is not None and str(y_pos) != "":
                                cmd.extend(["--y-override", str(y_pos)])
                            if x_pos is not None and str(x_pos) != "":
                                cmd.extend(["--x-override", str(x_pos)])

                            res = subprocess.run(
                                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                            )
                            if res.returncode != 0:
                                err_out = res.stderr.strip() or res.stdout.strip() or "Proses override timemark gagal"
                                _log(f"Manual edit error on {in_cand}: {err_out}")
                                self._json({"ok": False, "error": err_out}, 500)
                                return

                        unedit_f = out_target + ".unedited"
                        if os.path.isfile(unedit_f):
                            if archive:
                                continue
                            try:
                                os.remove(unedit_f)
                            except Exception:
                                pass

                        if os.path.isfile(out_target):
                            processed_count += 1
                        elif archive:
                            continue

                        dst_clean = os.path.join(dst_folder, clean_name)
                        if os.path.isfile(dst_clean):
                            clean_cand = dst_clean

                    prev_meta = dst_meta.get(fname) or {}
                    prev_meta = prev_meta if isinstance(prev_meta, dict) else {}
                    if not want_stamp and not erase_behind:
                        # saveOnly / Virtual Layer: pertahankan status baked lama.
                        baked_state = bool(prev_meta.get("baked", False))
                    else:
                        baked_state = bool(bake_stamp or (bake and os.path.isfile(clean_cand)))
                        if archive and detector in ("timpa_tanggal", "google_vision") and not os.path.isfile(clean_cand):
                            baked_state = True

                    dst_meta[fname] = {
                        "stage": "stage_manual_override",
                        "detector": "lama_ai" if erase_behind else detector,
                        "dateText": date_text,
                        "updatedAt": datetime.now().isoformat(),
                        "xPos": int(x_pos) if x_pos is not None else 14,
                        "yPos": int(y_pos) if y_pos is not None else 220,
                        "ocrFailed": False,
                        "needCorrection": False,
                        "manualEdit": True,
                        "baked": baked_state,
                    }
                    if baked_state:
                        baked_any = True

                if archive and not processed_count:
                    _invalidate_timemark_photos_cache()
                    self._json({"ok": False, "error": "Tidak ada foto yang berhasil diedit."}, 422)
                    return
                if not _atomic_write_json_strict(dst_meta_path, dst_meta):
                    _invalidate_timemark_photos_cache()
                    self._json({"ok": False, "error": f"Gagal menyimpan metadata timemark: {dst_meta_path}"}, 500)
                    return

                _invalidate_timemark_photos_cache()
                clean_mtime = 1
                if clean_cand and os.path.isfile(clean_cand):
                    try:
                        clean_mtime = int(os.path.getmtime(clean_cand))
                    except Exception:
                        clean_mtime = 1
                self._json({
                    "ok": True,
                    "message": f"Timemark berhasil disimpan dan diterapkan pada {processed_count} foto di folder tujuan!",
                    "xPos": x_pos,
                    "yPos": y_pos,
                    "meta": dst_meta,
                    "outputUrl": (f"/api/timemark/photo-file?path={urllib.parse.quote(out_target)}&t={int(time.time())}"
                                  if os.path.isfile(out_target) else None),
                    "cleanUrl": (f"/api/timemark/photo-file?path={urllib.parse.quote(clean_cand)}&t={clean_mtime}"
                                 if os.path.isfile(clean_cand) else None),
                    "hasClean": bool(clean_cand and os.path.isfile(clean_cand)),
                    "baked": bool(baked_any),
                    "bakeStamp": bake_stamp,
                })
                return

            export_root, photos_export, photos_edited, edit_err = _resolve_photo_dirs_with_edited(base_dir, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return
            os.makedirs(photos_edited, exist_ok=True)

            # Jika date_text kosong, coba baca dari meta.json
            if not date_text:
                for cand_meta_file in [
                    os.path.join(photos_edited, tim_group, asset_rel, "meta.json"),
                    os.path.join(photos_edited, asset_rel, "meta.json")
                ]:
                    if os.path.isfile(cand_meta_file):
                        try:
                            with open(cand_meta_file, "r", encoding="utf-8", errors="ignore") as mf:
                                m_data = json.load(mf)
                                for p_val in m_data.values():
                                    if isinstance(p_val, dict) and p_val.get("dateText"):
                                        date_text = p_val["dateText"]
                                        break
                                if date_text:
                                    break
                        except Exception:
                            pass

            def calc_photo_date(base_dt, stem):
                clean_dt = str(base_dt or "").strip()
                m = re.search(r"^(.*?\d{4})\s+(\d{2}):(\d{2})$", clean_dt)
                if not m:
                    if clean_dt:
                        default_time = "08:00" if stem == "0" else ("08:22" if stem == "50" else "08:45")
                        return f"{clean_dt} {default_time}"
                    return clean_dt
                d_part, hh, mm = m.group(1), int(m.group(2)), int(m.group(3))
                tot = hh * 60 + mm

                # Jika base_dt berasal dari foto 50%, normalisasikan dulu ke 0% (kurangi 23 menit)
                if origin_stem == "50":
                    tot -= round((50 * 45) / 100)
                elif origin_stem == "100":
                    tot -= round((100 * 45) / 100)

                pct = 50 if stem == "50" else (100 if stem == "100" else 0)
                tot += round((pct * 45) / 100)
                if tot < 0:
                    tot += 24 * 60
                return f"{d_part} {(tot // 60) % 24:02d}:{tot % 60:02d}"

            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            save_only = bool(data.get("saveOnly", False))
            bake = bool(data.get("bake", False))
            bake_stamp = bool(data.get("bakeStamp", False))
            dates_per_photo = data.get("datesPerPhoto") or {}

            meta_saved = {}
            last_out_target = None
            for fname in target_fnames:
                stem = os.path.splitext(fname)[0]
                if dates_per_photo and fname in dates_per_photo:
                    p_date = str(dates_per_photo[fname]).strip()
                elif not apply_to_folder:
                    # Edit tunggal foto ini saja (misal khusus foto kedua 50.jpg): gunakan date_text langsung
                    p_date = date_text
                else:
                    p_date = calc_photo_date(date_text, stem)

                # 2. Tentukan target output di photos_edited (prioritaskan folder yang sudah ada)
                out_target = None
                for cand_out in [
                    os.path.join(photos_edited, tim_group, asset_rel, fname),
                    os.path.join(photos_edited, "Tim_1", asset_rel, fname),
                    os.path.join(photos_edited, "Tim_2", asset_rel, fname),
                    os.path.join(photos_edited, "Tim_3", asset_rel, fname),
                    os.path.join(photos_edited, "Tim_4", asset_rel, fname),
                    os.path.join(photos_edited, asset_rel, fname)
                ]:
                    if os.path.isfile(cand_out):
                        out_target = cand_out
                        break

                if not out_target:
                    target_tim = tim_group if tim_group else "Tim_1"
                    out_target = os.path.join(photos_edited, target_tim, asset_rel, fname)

                os.makedirs(os.path.dirname(out_target), exist_ok=True)
                clean_target = os.path.join(os.path.dirname(out_target), f"{stem}.clean.jpg")
                if not os.path.isfile(clean_target):
                    # B7: cari clean base di semua Tim_1..Tim_4 sebelum fallback.
                    cand_clean = [os.path.join(photos_edited, asset_rel, f"{stem}.clean.jpg"),
                                  os.path.join(photos_export, asset_rel, f"{stem}.clean.jpg")]
                    cand_clean += [os.path.join(photos_edited, f"Tim_{i}", asset_rel, f"{stem}.clean.jpg")
                                   for i in range(1, 5)]
                    for cand_c in cand_clean:
                        if os.path.isfile(cand_c):
                            clean_target = cand_c
                            break

                # Virtual Layer murni metadata kecuali tindakan fisik eksplisit diminta.
                want_stamp = process_immediately or (not save_only) or bake or bake_stamp
                if not want_stamp:
                    # Jalur Virtual / Non-destructive: simpan koordinat murni tanpa cap ulang (<1 ms)
                    last_out_target = out_target
                elif (bake or bake_stamp) and (not erase_behind) and os.path.isfile(clean_target):
                    # Fast-path stamping dari clean base (Bagian L: dipakai saat drag kartu)
                    _stamp_clean_photo_direct(clean_target, out_target, p_date, x_pos, y_pos)
                    last_out_target = out_target
                elif want_stamp:
                    # 1. Cari file input mentah
                    in_cand = None
                    for cand in [
                        os.path.join(photos_export, asset_rel, fname),
                        os.path.join(photos_export, "Tim_1", asset_rel, fname),
                        os.path.join(photos_export, "Tim_2", asset_rel, fname)
                    ]:
                        if os.path.isfile(cand):
                            in_cand = cand
                            break

                    # Jika in_cand belum ketemu, gunakan foto yang sudah ada
                    if not in_cand:
                        if out_target and os.path.isfile(out_target):
                            in_cand = out_target
                        else:
                            continue

                    used_daemon = _try_daemon_process_image({
                        "image_path": in_cand,
                        "output_path": out_target,
                        "timemark_text": p_date,
                        "y_override": int(y_pos) if y_pos is not None and str(y_pos) != "" else None,
                        "x_override": int(x_pos) if x_pos is not None and str(x_pos) != "" else None,
                        "detector": detector,
                        "erase_behind_box": erase_behind,
                    })
                    if not used_daemon:
                        cmd = make_script_cmd("edit_timemark_ide1.py", [
                            "--input", in_cand,
                            "--single-out", out_target,
                            "--detector", detector
                        ])
                        if p_date:
                            cmd.extend(["--date", p_date])
                        if erase_behind:
                            cmd.append("--erase-behind-box")
                        if y_pos is not None and str(y_pos) != "":
                            cmd.extend(["--y-override", str(y_pos)])
                        if x_pos is not None and str(x_pos) != "":
                            cmd.extend(["--x-override", str(x_pos)])

                        res_run = subprocess.run(
                            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                        )
                    else:
                        res_run = None

                    if not os.path.isfile(out_target):
                        err_msg = ((res_run.stderr.strip() or res_run.stdout.strip()) if res_run else "") or "Gagal membuat berkas timemark hasil edit."
                        _log(f"Manual edit failed on {out_target}: {err_msg}")
                        self._json({"ok": False, "error": err_msg}, 500)
                        return

                    last_out_target = out_target

                # Cari koordinat xPos dan yPos yang sudah ada dari seluruh subfolder Tim
                cand_meta_dirs = [
                    os.path.dirname(out_target),
                    os.path.join(photos_edited, asset_rel),
                    os.path.join(photos_edited, "Tim_1", asset_rel),
                    os.path.join(photos_edited, "Tim_2", asset_rel),
                    os.path.join(photos_edited, "Tim_3", asset_rel),
                    os.path.join(photos_edited, "Tim_4", asset_rel),
                ]
                ex_item = {}
                for cmd_dir in cand_meta_dirs:
                    emf_p = os.path.join(cmd_dir, "meta.json")
                    if os.path.isfile(emf_p):
                        try:
                            with open(emf_p, "r", encoding="utf-8") as emf:
                                cand_data = json.load(emf).get(fname, {})
                                if cand_data:
                                    if not ex_item:
                                        ex_item = cand_data
                                    # Jika menemukan yPos yang spesifik (bukan sekadar fallback 220), gunakan ini
                                    if cand_data.get("yPos") and cand_data.get("yPos") != 220:
                                        ex_item = cand_data
                                        break
                        except Exception:
                            pass

                final_y = int(y_pos) if (y_pos is not None and str(y_pos) != "") else ex_item.get("yPos", 220)
                final_x = int(x_pos) if (x_pos is not None and str(x_pos) != "") else ex_item.get("xPos", 14)

                # Jika ada duplikasi di seluruh folder Tim_1..Tim_4 dan root, sinkronkan file gambarnya
                alt_outs = [
                    os.path.join(photos_edited, asset_rel, fname),
                    os.path.join(photos_edited, "Tim_1", asset_rel, fname),
                    os.path.join(photos_edited, "Tim_2", asset_rel, fname),
                    os.path.join(photos_edited, "Tim_3", asset_rel, fname),
                    os.path.join(photos_edited, "Tim_4", asset_rel, fname)
                ]
                # Virtual Layer: bila objek di belakang tanggal dihapus, JANGAN membakar
                # cap fisik. Salin basis bersih (.clean.jpg) ke out_target dan semua alt.
                clean_src = os.path.join(os.path.dirname(out_target), f"{stem}.clean.jpg")
                if erase_behind and os.path.isfile(clean_src):
                    clean_target = clean_src  # cleanUrl segar untuk response
                    try:
                        shutil.copy2(clean_src, out_target)
                    except Exception:
                        pass
                    for ao in alt_outs:
                        ao_dir = os.path.dirname(ao)
                        if os.path.isdir(ao_dir):
                            try:
                                shutil.copy2(clean_src, os.path.join(ao_dir, f"{stem}.clean.jpg"))
                                # Timpa juga foto utama di folder alt dengan basis bersih.
                                shutil.copy2(clean_src, ao)
                            except Exception:
                                pass
                elif want_stamp:
                    for ao in alt_outs:
                        ao_clean = os.path.join(os.path.dirname(ao), f"{stem}.clean.jpg")
                        if os.path.isfile(ao_clean):
                            _stamp_clean_photo_direct(ao_clean, ao, p_date, final_x, final_y)
                        elif not save_only and os.path.isfile(out_target) and ao != out_target and os.path.isdir(os.path.dirname(ao)):
                            try:
                                shutil.copy2(out_target, ao)
                            except Exception:
                                pass

                meta_saved[fname] = {
                    **ex_item,
                    "stage": "stage_manual_override",
                    "ocrFailed": False,
                    "needCorrection": False,
                    "dateText": p_date,
                    "yPos": final_y,
                    "xPos": final_x,
                    "manualEdit": True,
                    "baked": False if erase_behind else ex_item.get("baked", False),
                    "detector": "lama_ai" if erase_behind else (detector or ex_item.get("detector", "paddle_ocr")),
                    "timestamp": time.time(),
                    "updatedAt": datetime.now().isoformat()
                }

            if meta_saved:
                # Simpan meta.json di SEMUA folder Tim yang memuat folder aset ini
                meta_dirs = {os.path.dirname(out_target)}
                for ao in alt_outs:
                    if os.path.isdir(os.path.dirname(ao)):
                        meta_dirs.add(os.path.dirname(ao))

                for target_meta_dir in meta_dirs:
                    meta_file = os.path.join(target_meta_dir, "meta.json")
                    curr_meta = {}
                    if os.path.isfile(meta_file):
                        try:
                            with open(meta_file, "r", encoding="utf-8") as mf:
                                curr_meta = json.load(mf)
                        except Exception as e_meta_read:
                            _log(f"Manual edit meta read error on {meta_file}: {e_meta_read}")
                            _invalidate_timemark_photos_cache()
                            self._json({"ok": False, "error": f"Gagal membaca metadata timemark: {meta_file}"}, 500)
                            return
                    elif os.path.exists(meta_file):
                        _invalidate_timemark_photos_cache()
                        self._json({"ok": False, "error": f"Metadata timemark bukan berkas valid: {meta_file}"}, 500)
                        return
                    if not isinstance(curr_meta, dict):
                        _invalidate_timemark_photos_cache()
                        self._json({"ok": False, "error": f"Format metadata timemark tidak valid: {meta_file}"}, 500)
                        return
                    curr_meta.update(meta_saved)
                    if not _atomic_write_json_strict(meta_file, curr_meta):
                        _invalidate_timemark_photos_cache()
                        self._json({"ok": False, "error": f"Gagal menyimpan metadata posisi tanggal: {meta_file}"}, 500)
                        return

            _invalidate_timemark_photos_cache()
            preview_file = last_out_target if ('last_out_target' in locals() and last_out_target and os.path.isfile(last_out_target)) else None
            out_url = f"/api/timemark/photo-file?path={urllib.parse.quote(preview_file)}&t={int(time.time())}" if preview_file else None
            # A6/B7: kembalikan kontrak sama dengan jalur sourceDir+targetDir agar
            # modal tidak mempertahankan preview lama / koordinat OCR bawah.
            _clean_target = clean_target if 'clean_target' in locals() else None
            self._json({
                "ok": True,
                "success": True,
                "message": "Timemark berhasil diperbarui dan disimpan.",
                "outputUrl": out_url,
                "xPos": final_x if 'final_x' in locals() else x_pos,
                "yPos": final_y if 'final_y' in locals() else y_pos,
                "meta": (meta_saved.get(fname) if ('meta_saved' in locals() and fname in meta_saved)
                         else (meta_saved if 'meta_saved' in locals() and len(meta_saved) == 1 else {})),
                "cleanUrl": (f"/api/timemark/photo-file?path={urllib.parse.quote(_clean_target)}&t={int(time.time())}"
                             if _clean_target and os.path.isfile(_clean_target) else None),
                "hasClean": bool(_clean_target and os.path.isfile(_clean_target)),
            })
        except Exception as e:
            _log(f"Manual edit error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)
        finally:
            if archive_locked:
                _ARCHIVE_WRITE_LOCK.release()

    def _handle_timemark_swap_photo(self):
        """
        Menukar posisi fisik berkas foto mentah (03_export_foto) dan mereproses watermark (04_photos_edited).
        Sangat berguna jika urutan foto terbalik (misal Foto 50% / foto kedua tertukar dengan Foto 0% / foto pertama).
        """
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            base_dir = data.get("baseExportDir") or data.get("folder") or ""
            source_rel = data.get("sourceRel") or ""
            target_rel = data.get("targetRel") or ""
            detector = data.get("detector") or "paddle_ocr"
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()

            if not source_rel or not target_rel:
                self._json({"ok": False, "error": "sourceRel dan targetRel wajib diisi."}, 400)
                return

            if source_rel == target_rel:
                self._json({"ok": True, "message": "Foto sumber dan tujuan sama."})
                return

            export_root, photos_export, photos_edited, edit_err = _resolve_photo_dirs_with_edited(base_dir or BASE_DIR, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return

            norm_src = source_rel.replace("\\", "/").strip("/")
            norm_tgt = target_rel.replace("\\", "/").strip("/")

            src_file = os.path.normpath(os.path.join(photos_export, norm_src))
            tgt_file = os.path.normpath(os.path.join(photos_export, norm_tgt))

            # Jika path tidak langsung ketemu di photos_export, lakukan pencarian toleran
            if not os.path.isfile(src_file) or not os.path.isfile(tgt_file):
                for r, d, fls in os.walk(photos_export):
                    d[:] = [x for x in d if x.lower() not in ("backups", "backup", "_temp_merged")]
                    if not os.path.isfile(src_file) and os.path.basename(norm_src) in fls:
                        c = os.path.join(r, os.path.basename(norm_src))
                        if os.path.normpath(c).lower().endswith(os.path.normpath(norm_src).lower()):
                            src_file = c
                    if not os.path.isfile(tgt_file) and os.path.basename(norm_tgt) in fls:
                        c = os.path.join(r, os.path.basename(norm_tgt))
                        if os.path.normpath(c).lower().endswith(os.path.normpath(norm_tgt).lower()):
                            tgt_file = c

            if not os.path.isfile(src_file):
                self._json({"ok": False, "error": f"Foto sumber tidak ditemukan: {norm_src}"}, 404)
                return
            if not os.path.isfile(tgt_file):
                self._json({"ok": False, "error": f"Foto target tidak ditemukan: {norm_tgt}"}, 404)
                return

            # Simpan backup kedua file mentah jika belum pernah dibackup
            for p in [src_file, tgt_file]:
                b_path = p + ".original_backup.jpg"
                if not os.path.isfile(b_path):
                    try:
                        shutil.copy2(p, b_path)
                    except Exception:
                        pass

            # Swap file fisik mentah
            tmp_swap = tgt_file + f".swap_tmp_{os.getpid()}.jpg"
            shutil.move(src_file, tmp_swap)
            shutil.move(tgt_file, src_file)
            shutil.move(tmp_swap, tgt_file)

            # Reproses kedua foto di 04_photos_edited
            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            for file_p, rel_p in [(src_file, norm_src), (tgt_file, norm_tgt)]:
                # Ambil dateText dari meta.json jika ada
                p_dir = os.path.dirname(file_p)
                m_file = os.path.join(p_dir, "meta.json")
                d_text = ""
                if os.path.isfile(m_file):
                    try:
                        with open(m_file, "r", encoding="utf-8") as mf:
                            m_dict = json.load(mf)
                            for val in m_dict.values():
                                if isinstance(val, dict) and val.get("dateText"):
                                    d_text = val["dateText"]
                                    break
                    except Exception:
                        pass

                stem = os.path.splitext(os.path.basename(file_p))[0]
                p_date = ""
                if d_text:
                    m = re.search(r"^(.*?\d{4})\s+(\d{2}):(\d{2})$", d_text)
                    if m:
                        d_part, hh, mm = m.group(1), int(m.group(2)), int(m.group(3))
                        tot = hh * 60 + mm
                        pct = 50 if stem == "50" else (100 if stem == "100" else 0)
                        tot += round((pct * 45) / 100)
                        p_date = f"{d_part} {(tot // 60) % 24:02d}:{tot % 60:02d}"

                out_target = None
                for cand_out in [
                    os.path.join(photos_edited, rel_p),
                    os.path.join(photos_edited, "Tim_1", rel_p),
                    os.path.join(photos_edited, "Tim_2", rel_p),
                    os.path.join(photos_edited, "Tim_3", rel_p),
                    os.path.join(photos_edited, "Tim_4", rel_p)
                ]:
                    if os.path.isfile(cand_out):
                        out_target = cand_out
                        break
                if not out_target:
                    out_target = os.path.join(photos_edited, rel_p)

                os.makedirs(os.path.dirname(out_target), exist_ok=True)
                cmd = make_script_cmd("edit_timemark_ide1.py", [
                    "--input", file_p,
                    "--single-out", out_target,
                    "--detector", detector
                ])
                if p_date:
                    cmd.extend(["--date", p_date])

                subprocess.run(
                    cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                )

            _invalidate_timemark_photos_cache()
            self._json({
                "ok": True,
                "success": True,
                "message": f"Berhasil menukar posisi foto {os.path.basename(norm_src)} dengan {os.path.basename(norm_tgt)}."
            })
        except Exception as e:
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_crop_collage_single(self):
        try:
            from pathlib import Path
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            base_dir = data.get("baseExportDir") or data.get("folder") or ""
            rel = (data.get("rel") or "").replace("\\", "/").strip("/")
            detector = data.get("detector") or "paddle_ocr"
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()

            if not rel:
                self._json({"ok": False, "error": "Parameter rel wajib diisi."}, 400)
                return

            export_root, photos_export, photos_edited, edit_err = _resolve_photo_dirs_with_edited(base_dir or BASE_DIR, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return
            src_path = Path(photos_export) / rel
            if not src_path.is_file():
                self._json({"ok": False, "error": f"Foto mentah tidak ditemukan: {src_path}"}, 404)
                return

            temp_dst = Path(export_root) / "03_photos_cropped_temp" / rel
            set_file = Path(export_root) / "logs" / "cropped_collages.json"
            asset_rel = os.path.dirname(rel).replace("\\", "/")
            fname = os.path.basename(rel)
            stem = os.path.splitext(fname)[0]

            # Cek kuadran terakhir dari meta.json jika sudah pernah di-crop
            prev_quad = None
            for tim_cand in ["Tim_1", "Tim_2", "Tim_3", "Tim_4", ""]:
                mf_cand = os.path.join(photos_edited, tim_cand, asset_rel, "meta.json") if tim_cand else os.path.join(photos_edited, asset_rel, "meta.json")
                if os.path.isfile(mf_cand):
                    try:
                        with open(mf_cand, "r", encoding="utf-8") as mf:
                            mdata = json.load(mf)
                        if isinstance(mdata.get(fname), dict) and mdata[fname].get("cropQuadrant"):
                            prev_quad = str(mdata[fname]["cropQuadrant"]).upper()
                            break
                    except Exception:
                        pass

            req_quad = (data.get("quadrant") or "").strip().upper()
            if not req_quad and temp_dst.is_file():
                # Jika user klik "Potong Ulang" tanpa parameter kuadran, putar siklus kuadran:
                # TL (Kiri-Atas) -> TR (Kanan-Atas) -> BL (Kiri-Bawah) -> BR (Kanan-Bawah) -> ORIGINAL (Utuh)
                cycle_order = ["TL", "TR", "BL", "BR", "ORIGINAL"]
                if prev_quad in cycle_order:
                    next_idx = (cycle_order.index(prev_quad) + 1) % len(cycle_order)
                    req_quad = cycle_order[next_idx]
                else:
                    req_quad = "TL"

            # Koordinat crop manual dari ManualCropModal (persen 0-100).
            # PENTING: field ini persen, sedangkan `crop_box` dari detektor satuannya PIKsel.
            # Bila valid, koordinat user dipakai apa adanya dan fallback kuadran dilewati.
            req_box_pct = None
            raw_box = data.get("cropBox")
            if isinstance(raw_box, (list, tuple)) and len(raw_box) == 4:
                try:
                    bl, bt, br, bb = (float(v) for v in raw_box)
                    if 0.0 <= bl < br <= 100.0 and 0.0 <= bt < bb <= 100.0:
                        req_box_pct = [bl, bt, br, bb]
                except (TypeError, ValueError):
                    req_box_pct = None

            quad_labels = {
                "TL": "Kiri-Atas (TL)",
                "TR": "Kanan-Atas (TR)",
                "BL": "Kiri-Bawah (BL)",
                "BR": "Kanan-Bawah (BR)",
                "TOP_PANEL": "Panel Atas (3-in-1)",
                "CUSTOM": "Area Pilihan Manual",
                "ORIGINAL": "Utuh (Tanpa Crop)"
            }

            # Mode ORIGINAL / UNCROP: Hapus hasil crop dan kembalikan ke foto utuh (03_export_foto)
            is_uncrop = req_box_pct is None and req_quad in ("ORIGINAL", "NONE", "UNCROP", "FULL")
            if is_uncrop:
                if temp_dst.is_file():
                    try:
                        temp_dst.unlink()
                    except Exception:
                        pass
                if set_file.is_file():
                    try:
                        crops_list = json.loads(set_file.read_text(encoding="utf-8"))
                        crops_list = [x for x in crops_list if x.lower() != rel.lower()]
                        set_file.write_text(json.dumps(sorted(crops_list), indent=2, ensure_ascii=False), encoding="utf-8")
                    except Exception:
                        pass
                # Batalkan status crop manual
                manual_file_un = Path(export_root) / "logs" / "manual_crops.json"
                if manual_file_un.is_file():
                    try:
                        m_list = json.loads(manual_file_un.read_text(encoding="utf-8"))
                        if isinstance(m_list, list):
                            m_rest = [x for x in m_list if str(x).lower() != rel.lower()]
                            if len(m_rest) != len(m_list):
                                manual_file_un.write_text(
                                    json.dumps(sorted(m_rest), indent=2, ensure_ascii=False), encoding="utf-8")
                    except Exception:
                        pass
                input_for_timemark = src_path
                layout = "single_photo"
                crop_box = None
                stats = {"chosen_quadrant": "ORIGINAL"}
            else:
                # Import helper deteksi & crop kolase
                if ENGINE_DIR not in sys.path:
                    sys.path.insert(0, ENGINE_DIR)
                from auto_crop_collages import detect_white_seam_collage, TARGET_PX
                from PIL import Image

                img = Image.open(src_path).convert("RGB")
                w, h = img.size

                if req_box_pct is not None:
                    # === Jalur crop manual: koordinat user, tanpa tebak-tebakan ===
                    pct_l, pct_t, pct_r, pct_b = req_box_pct
                    x1 = int(round(w * pct_l / 100.0))
                    y1 = int(round(h * pct_t / 100.0))
                    x2 = int(round(w * pct_r / 100.0))
                    y2 = int(round(h * pct_b / 100.0))
                    x1 = max(0, min(w - 1, x1))
                    y1 = max(0, min(h - 1, y1))
                    x2 = max(x1 + 1, min(w, x2))
                    y2 = max(y1 + 1, min(h, y2))
                    crop_box = (x1, y1, x2, y2)
                    layout = "manual"
                    stats = {
                        "chosen_quadrant": "CUSTOM",
                        "crop_box_pct": [pct_l, pct_t, pct_r, pct_b],
                        "crop_box_px": [x1, y1, x2, y2],
                        "original_size": [w, h],
                        "manual": True,
                    }
                else:
                    layout, crop_box, stats = detect_white_seam_collage(src_path, requested_quadrant=req_quad or None)

                # Jika user meminta potong manual pada foto yang garis putihnya tipis, gunakan kuadran 2x2 standar (default TL)
                if req_box_pct is None and (layout == "single_photo" or not crop_box):
                    layout = "2x2"
                    quads = {
                        "TL": (0, 0, w // 2, h // 2),
                        "TR": (w // 2, 0, w, h // 2),
                        "BL": (0, h // 2, w // 2, h),
                        "BR": (w // 2, h // 2, w, h)
                    }
                    chosen = req_quad if req_quad in quads else "TL"
                    crop_box = quads[chosen]
                    stats = stats or {}
                    stats["chosen_quadrant"] = chosen
                    stats["fallback"] = True

                x1, y1, x2, y2 = crop_box
                cropped_img = img.crop((x1, y1, x2, y2))
                # Normalisasi hasil crop ke TARGET_PX (300) agar seragam dengan pipeline.
                resized_img = cropped_img.resize((TARGET_PX, TARGET_PX), Image.Resampling.LANCZOS)

                temp_dst.parent.mkdir(parents=True, exist_ok=True)
                resized_img.save(temp_dst, quality=95, subsampling=0)

                # Update cropped_collages.json
                set_file.parent.mkdir(parents=True, exist_ok=True)
                crops_list = []
                if set_file.is_file():
                    try:
                        crops_list = json.loads(set_file.read_text(encoding="utf-8"))
                    except Exception:
                        crops_list = []
                if rel.lower() not in [x.lower() for x in crops_list]:
                    crops_list.append(rel)
                    set_file.write_text(json.dumps(sorted(crops_list), indent=2, ensure_ascii=False), encoding="utf-8")

                # Catat sebagai crop MANUAL agar auto_crop_collages.py tidak menimpanya saat rerun
                if req_box_pct is not None:
                    manual_file = Path(export_root) / "logs" / "manual_crops.json"
                    try:
                        m_list = []
                        if manual_file.is_file():
                            m_list = json.loads(manual_file.read_text(encoding="utf-8"))
                            if not isinstance(m_list, list):
                                m_list = []
                        if rel.lower() not in [str(x).lower() for x in m_list]:
                            m_list.append(rel)
                            manual_file.parent.mkdir(parents=True, exist_ok=True)
                            manual_file.write_text(
                                json.dumps(sorted(m_list), indent=2, ensure_ascii=False), encoding="utf-8")
                    except Exception as exc:
                        _log(f"Gagal menulis manual_crops.json: {exc}")

                # Foto sudah dipotong manual -> hapus dari daftar PERLU CROP
                needs_file = Path(export_root) / "logs" / "collage_needs_crop.json"
                if needs_file.is_file():
                    try:
                        needs_list = json.loads(needs_file.read_text(encoding="utf-8"))
                        if isinstance(needs_list, list):
                            remaining = [x for x in needs_list if str(x).lower() != rel.lower()]
                            if len(remaining) != len(needs_list):
                                needs_file.write_text(
                                    json.dumps(sorted(remaining), indent=2, ensure_ascii=False),
                                    encoding="utf-8")
                    except Exception:
                        pass

                input_for_timemark = temp_dst

            # Sinkronisasi otomatis: Re-proses timemark di 04_photos_edited
            date_to_use = ""
            for cand_meta in [
                os.path.join(photos_edited, "Tim_1", asset_rel, "meta.json"),
                os.path.join(photos_edited, "Tim_2", asset_rel, "meta.json"),
                os.path.join(photos_edited, "Tim_3", asset_rel, "meta.json"),
                os.path.join(photos_edited, asset_rel, "meta.json"),
            ]:
                if os.path.isfile(cand_meta):
                    try:
                        with open(cand_meta, "r", encoding="utf-8", errors="ignore") as mf:
                            m_dict = json.load(mf)
                            for val in m_dict.values():
                                if isinstance(val, dict) and val.get("dateText"):
                                    date_to_use = val["dateText"]
                                    break
                            if date_to_use:
                                break
                    except Exception:
                        pass

            def calc_photo_date(base_dt, stem):
                clean_dt = str(base_dt or "").strip()
                m = re.search(r"^(.*?\d{4})\s+(\d{2}):(\d{2})$", clean_dt)
                if not m:
                    return clean_dt
                d_part, hh, mm = m.group(1), int(m.group(2)), int(m.group(3))
                tot = hh * 60 + mm
                pct = 50 if stem == "50" else (100 if stem == "100" else 0)
                tot += round((pct * 45) / 100)
                return f"{d_part} {(tot // 60) % 24:02d}:{tot % 60:02d}"

            p_date = calc_photo_date(date_to_use, stem) if date_to_use else ""

            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            # Cari semua target folder aset yang sudah ada di 04_photos_edited (Tim_1/Tim_2/Tim_3/Tim_4/root)
            existing_targets = []
            for tim_group in ["Tim_1", "Tim_2", "Tim_3", "Tim_4", ""]:
                t_folder = os.path.join(photos_edited, tim_group) if tim_group else photos_edited
                asset_folder = os.path.join(t_folder, asset_rel)
                if os.path.isdir(asset_folder):
                    existing_targets.append(os.path.join(asset_folder, fname))
            if not existing_targets:
                existing_targets.append(os.path.join(photos_edited, "Tim_1", asset_rel, fname))

            primary_out = existing_targets[0]
            os.makedirs(os.path.dirname(primary_out), exist_ok=True)
            args = [
                "--input", str(input_for_timemark),
                "--single-out", primary_out,
                "--detector", detector
            ]
            if p_date:
                args.extend(["--date", p_date])
            cmd = make_script_cmd("edit_timemark_ide1.py", args)
            try:
                subprocess.run(
                    cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                    env=sub_env, cwd=BASE_DIR, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                )
            except Exception as err:
                _log(f"Auto re-timemark after crop failed: {err}")

            if os.path.isfile(primary_out):
                for extra_out in existing_targets[1:]:
                    try:
                        os.makedirs(os.path.dirname(extra_out), exist_ok=True)
                        shutil.copy2(primary_out, extra_out)
                    except Exception:
                        pass

            chosen_q = stats.get("chosen_quadrant", "TL")
            for target_out in existing_targets:
                meta_file = os.path.join(os.path.dirname(target_out), "meta.json")
                curr_meta = {}
                if os.path.isfile(meta_file):
                    try:
                        with open(meta_file, "r", encoding="utf-8") as mf:
                            curr_meta = json.load(mf)
                    except Exception:
                        pass
                f_entry = curr_meta.get(fname, {}) if isinstance(curr_meta.get(fname), dict) else {}
                if is_uncrop:
                    f_entry.pop("cropQuadrant", None)
                    f_entry.pop("cropBoxPct", None)
                else:
                    f_entry["cropQuadrant"] = chosen_q
                    if req_box_pct is not None:
                        # Simpan persen agar modal crop manual terbuka di posisi terakhir
                        f_entry["cropBoxPct"] = [round(v, 2) for v in req_box_pct]
                    else:
                        f_entry.pop("cropBoxPct", None)
                if p_date:
                    f_entry["dateText"] = p_date
                f_entry["timestamp"] = time.time()
                curr_meta[fname] = f_entry
                try:
                    with open(meta_file, "w", encoding="utf-8") as mf:
                        json.dump(curr_meta, mf, indent=2, ensure_ascii=False)
                except Exception:
                    pass

            temp_url = None
            if not is_uncrop and temp_dst.is_file():
                mtime_t = int(os.path.getmtime(temp_dst))
                temp_url = f"/api/timemark/photo-file?path={urllib.parse.quote(os.path.abspath(temp_dst))}&t={mtime_t}"

            q_label = quad_labels.get(chosen_q, chosen_q)
            if is_uncrop:
                msg = "Foto dikembalikan ke ukuran utuh (Tanpa Crop) dan timemark diperbarui!"
            elif chosen_q == "CUSTOM":
                msg = "Foto dipotong sesuai area pilihan manual dan timemark diperbarui!"
            else:
                msg = f"Kolase dipotong ke kuadran {q_label} dan timemark diperbarui!"

            _invalidate_timemark_photos_cache()
            self._json({
                "ok": True,
                "message": msg,
                "tempUrl": temp_url,
                "uncropped": is_uncrop,
                "quadrant": chosen_q,
                "layout": layout,
                "cropBox": crop_box,
                "cropBoxPct": req_box_pct,
                "stats": stats
            })
        except Exception as e:
            _log(f"Crop collage single error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_batch_update_date(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            source_dir = data.get("sourceDir") or ""
            target_dir = data.get("targetDir") or ""
            date_text = (data.get("dateText") or "").strip()
            input_date_iso = (data.get("inputDate") or "").strip()
            detector = data.get("detector") or "paddle_ocr"
            folders = data.get("folders") or []
            time_mode = (data.get("timeMode") or "auto").strip().lower()
            start_time = (data.get("startTime") or "06:00").strip()
            include_time = data.get("includeTime", time_mode != "none")

            if not source_dir or not os.path.isdir(source_dir):
                self._json({"ok": False, "error": f"Folder sumber tidak valid atau tidak ditemukan: {source_dir}"}, 400)
                return
            if not target_dir:
                self._json({"ok": False, "error": "Folder tujuan penyimpanan hasil wajib dipilih."}, 400)
                return
            if not date_text and not input_date_iso:
                self._json({"ok": False, "error": "Tanggal watermark baru wajib diisi."}, 400)
                return
            if not folders:
                self._json({"ok": False, "error": "Tidak ada folder aset yang dicentang."}, 400)
                return
            source, target = _archive_roots(source_dir, target_dir)

            # Validasi tanggal untuk teks watermark.
            from datetime import date as _date_cls
            try:
                target_d = _date_cls.fromisoformat(input_date_iso[:10]) if input_date_iso else _date_cls.today()
            except ValueError:
                self._json({"ok": False, "error": "Tanggal watermark tidak valid."}, 400)
                return

            try:
                hh0, mm0 = [int(x) for x in start_time.split(":")[:2]]
            except Exception:
                hh0, mm0 = 6, 0
            jam_mulai = max(0, min(23 * 60 + 59, hh0 * 60 + mm0))
            jam_selesai = 18 * 60  # Maksimal jam 18:00 seperti Step 4
            tim_max = 3

            # Muat mapping durasi & data acuan Step 4 dari scheduler.py
            time_mapping = os.path.join(APP_DATA_DIR, "asset_waktu_mapping.json")
            if not os.path.isfile(time_mapping):
                time_mapping = os.path.join(ENGINE_DIR, "asset_waktu_mapping.json")
            if not os.path.isfile(time_mapping):
                time_mapping = os.path.join(ENGINE_DIR, "mapping.json")
            data_acuan = os.path.join(APP_DATA_DIR, "data_acuan_tenaga_gabungan.json")
            if not os.path.isfile(data_acuan):
                data_acuan = os.path.join(ENGINE_DIR, "data_acuan_tenaga_gabungan.json")
            if not os.path.isfile(data_acuan):
                data_acuan = os.path.join(ENGINE_DIR, "data_acuan.json")
            try:
                from timemark_engine.scheduler import load_mapping, load_data_acuan, get_waktu, m2hhmm
            except ImportError:
                from scheduler import load_mapping, load_data_acuan, get_waktu, m2hhmm
            mapping = load_mapping(Path(time_mapping)) if os.path.isfile(time_mapping) else {}
            acuan = load_data_acuan(Path(data_acuan)) if os.path.isfile(data_acuan) else {}

            # Hitung jam seperti sebelumnya; tujuan tidak bergantung pada kategori atau tim.
            team_clocks = {t: jam_mulai for t in range(1, tim_max + 1)}
            cur_tim = 1
            archive_dates = {}
            seen_folders = set()
            new_date = date_text or target_d.strftime("%d-%m-%Y")
            for f_item in folders:
                relative = Path(f_item.get("relDir") or ".")
                _archive_destination(target, relative)
                if relative in seen_folders:
                    continue
                seen_folders.add(relative)
                selected_names = set(f_item.get("photos") or [])
                names = [name for name in _archive_folder_photos(source, target, relative) if name in selected_names]
                if not names:
                    continue
                category = f_item.get("category") or "ASET"
                w = get_waktu(category, mapping, acuan) if time_mode == "auto" else 0
                if time_mode == "auto":
                    if (team_clocks[cur_tim] > jam_selesai) or (team_clocks[cur_tim] > jam_mulai and team_clocks[cur_tim] + w > jam_selesai):
                        if cur_tim < tim_max:
                            cur_tim += 1
                        else:
                            # Semua tim penuh -> reset ke jam_mulai (06:00) tim paling awal
                            cur_tim = 1
                            team_clocks = {t: jam_mulai for t in range(1, tim_max + 1)}
                    t0 = team_clocks[cur_tim]
                    t50 = round(t0 + w / 2.0)
                    t100 = min(jam_selesai, t0 + w)
                    team_clocks[cur_tim] = t0 + w
                else:
                    t0 = t50 = t100 = jam_mulai
                _archive_output_folder(target, relative, names)
                for fn in names:
                    st_l = os.path.splitext(fn)[0].lower()
                    minutes = {"50": t50, "100": t100}.get(st_l, t0)
                    clock = f" {m2hhmm(minutes)}" if include_time else ""
                    archive_dates[(relative / fn).as_posix()] = new_date + clock

            total_photos = len(archive_dates)
            if not total_photos:
                self._json({"ok": False, "error": "Tidak ada foto terpilih yang masih tersedia. Pindai ulang folder sumber."}, 400)
                return
            cancel_path = Path(tempfile.gettempdir()) / (
                f"sintelis_batch_cancel_{os.getpid()}_{uuid.uuid4().hex}.flag"
            )
            run_id = uuid.uuid4().hex
            with _BATCH_DATE_LOCK:
                if not _ARCHIVE_WRITE_LOCK.acquire(blocking=False):
                    self._json({"ok": False, "error": "Proses Ganti Tanggal sedang berjalan."}, 409)
                    return
                try:
                    cancel_path.unlink(missing_ok=True)
                except Exception:
                    pass
                global _BATCH_DATE_CANCEL_PATH
                _BATCH_DATE_CANCEL_PATH = cancel_path
                _BATCH_DATE_STATE.update({
                    "running": True,
                    "phase": "starting_daemon",
                    "done": 0,
                    "total": total_photos,
                    "currentFolder": "",
                    "processedFolders": 0,
                    "processedPhotos": 0,
                    "errors": [],
                    "message": f"Menyiapkan proses untuk {total_photos} foto...",
                    "error": None,
                    "cancelled": False,
                    "cancelRequested": False,
                    "runId": run_id,
                })

            def _worker():
                manifest = None
                try:
                    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".json", delete=False) as manifest_file:
                        manifest = Path(manifest_file.name)
                        json.dump(archive_dates, manifest_file, ensure_ascii=False)
                    daemon_port = None
                    if detector in ("paddle_ocr", "lama_ai"):
                        daemon_port = _start_timemark_resident_daemon()
                        if daemon_port and not _poll_resident_health(daemon_port, 90.0):
                            # Worker gagal / warm-up terlalu lama / backend unavailable:
                            # matikan endpoint agar klien tidak melakukan retry 6 detik.
                            _set_engine_resident_port(0)
                            daemon_port = None
                    else:
                        _RESIDENT_INFO.update(
                            phase="unavailable", backend="unavailable",
                            message=f"Detektor {detector} berjalan lokal; worker tidak dipakai.",
                            providers=[])
                    backend_msg = "[Resident Daemon] " + _RESIDENT_INFO["message"]
                    _log(backend_msg)
                    pipeline_runner.add_log("info", backend_msg)

                    with _BATCH_DATE_LOCK:
                        _BATCH_DATE_STATE["phase"] = "processing"
                        _BATCH_DATE_STATE["resident"] = dict(_RESIDENT_INFO)

                    sub_env = os.environ.copy()
                    sub_env["PYTHONUNBUFFERED"] = "1"
                    sub_env["PYTHONIOENCODING"] = "utf-8"
                    # Endpoint per-worker diberikan eksplisit. 0 = tidak ada worker
                    # milik desktop; klien tidak boleh jatuh ke 58253.
                    sub_env["SINTELIS_RESIDENT_PORT"] = str(daemon_port) if daemon_port else "0"

                    cmd_args = [
                        "--input", str(source),
                        "--output", str(target),
                        "--archive-manifest", str(manifest),
                        "--cancel-file", str(cancel_path),
                        "--detector", detector,
                    ]
                    # Virtual Layer default (identik Step 4 & GalleryPanel). Cap fisik
                    # hanya bila klien secara eksplisit meminta bakeStamp: true.
                    if bool(data.get("bakeStamp", False)):
                        cmd_args.append("--bake-stamp")
                    proc = subprocess.Popen(
                        make_script_cmd("edit_timemark_ide1.py", cmd_args),
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        env=sub_env,
                        cwd=BASE_DIR,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                    )
                    processed_folders = set()
                    for raw_line in proc.stdout:
                        line = raw_line.strip()
                        if not line:
                            continue
                        if line.startswith("{"):
                            try:
                                ev = json.loads(line)
                                if ev.get("type") == "ocr_progress":
                                    with _BATCH_DATE_LOCK:
                                        _BATCH_DATE_STATE["phase"] = "ocr"
                                        _BATCH_DATE_STATE["done"] = int(ev.get("done", 0))
                                        _BATCH_DATE_STATE["total"] = int(ev.get("total", total_photos))
                                elif ev.get("type") == "stage":
                                    if ev.get("stage") == "stage_fallback_skipped":
                                        continue
                                    folder = Path(ev["file"]).parent.as_posix()
                                    processed_folders.add(folder)
                                    with _BATCH_DATE_LOCK:
                                        _BATCH_DATE_STATE["phase"] = "lama"
                                        _BATCH_DATE_STATE["currentFolder"] = folder
                                        _BATCH_DATE_STATE["processedPhotos"] += 1
                            except Exception:
                                pass
                        elif line.startswith("[LaMa "):
                            m_lm = re.match(r"^\[LaMa\s+(\d+)/(\d+)\]", line)
                            if m_lm:
                                with _BATCH_DATE_LOCK:
                                    _BATCH_DATE_STATE["phase"] = "lama"
                                    _BATCH_DATE_STATE["done"] = int(m_lm.group(1))
                                    _BATCH_DATE_STATE["total"] = int(m_lm.group(2))

                    rc = proc.wait()
                    _invalidate_timemark_photos_cache()
                    was_cancelled = False
                    try:
                        was_cancelled = cancel_path.exists()
                    except Exception:
                        was_cancelled = False
                    with _BATCH_DATE_LOCK:
                        pp = _BATCH_DATE_STATE["processedPhotos"]
                        if was_cancelled:
                            _BATCH_DATE_STATE.update({
                                "running": False,
                                "phase": "cancelled",
                                "cancelled": True,
                                "done": pp,
                                "processedFolders": len(processed_folders),
                                "message": (
                                    f"Dibatalkan aman di batas foto: {pp}/{total_photos} foto selesai. "
                                    f"Sisa foto belum diproses; klik Terapkan lagi untuk mengulang."
                                ),
                                "error": None,
                            })
                        elif rc == 0 and pp:
                            _BATCH_DATE_STATE.update({
                                "running": False,
                                "phase": "done",
                                "done": _BATCH_DATE_STATE["total"],
                                "processedFolders": len(processed_folders),
                                "message": f"{pp}/{total_photos} foto berhasil diproses ke folder tujuan.",
                            })
                        else:
                            _BATCH_DATE_STATE.update({
                                "running": False,
                                "phase": "error",
                                "error": f"{pp}/{total_photos} foto berhasil. Proses berhenti dengan kode {rc}." if rc else f"0/{total_photos} foto berhasil. Periksa foto yang perlu koreksi.",
                            })
                    _log(f"Batch update date finished: rc={rc}, folders={len(processed_folders)}, photos={pp}/{total_photos}, cancelled={was_cancelled}")
                except Exception as e_bg:
                    _log(f"Batch update date background error: {e_bg}")
                    with _BATCH_DATE_LOCK:
                        _BATCH_DATE_STATE.update({
                            "running": False,
                            "phase": "error",
                            "error": str(e_bg),
                            "message": f"Galat proses: {e_bg}",
                        })
                finally:
                    try:
                        if manifest:
                            manifest.unlink(missing_ok=True)
                    except Exception:
                        pass
                    try:
                        cancel_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                    with _BATCH_DATE_LOCK:
                        global _BATCH_DATE_CANCEL_PATH
                        if _BATCH_DATE_CANCEL_PATH == cancel_path:
                            _BATCH_DATE_CANCEL_PATH = None
                    _ARCHIVE_WRITE_LOCK.release()

            try:
                threading.Thread(target=_worker, daemon=True).start()
            except Exception:
                with _BATCH_DATE_LOCK:
                    _BATCH_DATE_STATE.update(running=False, phase="error")
                    _ARCHIVE_WRITE_LOCK.release()
                raise
            self._json({
                "ok": True,
                "started": True,
                "total": total_photos,
                "runId": run_id,
                "message": f"Memproses {total_photos} foto ke folder tujuan..."
            })
        except ValueError as e:
            self._json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            _log(f"Batch update date fatal error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_batch_date_cancel(self):
        """Batalkan batch Editor Tanggal Per Foto aktif saja, aman di batas foto berikutnya."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length) if length else b""
            data = json.loads(body) if body else {}
            requested_run_id = data.get("runId")
            if not isinstance(requested_run_id, str) or not requested_run_id.strip():
                self._json({
                    "ok": False,
                    "error": "runId batch aktif wajib disertakan; pembatalan tidak diterapkan.",
                }, 400)
                return
            requested_run_id = requested_run_id.strip()
            with _BATCH_DATE_LOCK:
                if not _BATCH_DATE_STATE.get("running"):
                    self._json({
                        "ok": False,
                        "error": "Tidak ada batch Editor Tanggal Per Foto yang sedang berjalan.",
                    }, 409)
                    return
                current_run_id = _BATCH_DATE_STATE.get("runId")
                if not current_run_id or requested_run_id != current_run_id:
                    self._json({
                        "ok": False,
                        "error": "Batch aktif sudah berbeda; pembatalan tidak diterapkan.",
                    }, 409)
                    return
                cancel_path = _BATCH_DATE_CANCEL_PATH
                if not cancel_path:
                    self._json({
                        "ok": False,
                        "error": "Batch Editor Tanggal Per Foto tidak memiliki penanda pembatalan.",
                    }, 409)
                    return
                try:
                    Path(cancel_path).touch()
                except Exception as e_cancel:
                    self._json({"ok": False, "error": f"Gagal meminta pembatalan: {e_cancel}"}, 500)
                    return
                _BATCH_DATE_STATE["cancelRequested"] = True
                _BATCH_DATE_STATE["message"] = (
                    "Permintaan pembatalan diterima; berhenti aman di batas foto yang sedang selesai."
                )
                run_id = current_run_id
            self._json({
                "ok": True,
                "cancelled": True,
                "runId": run_id,
                "message": "Permintaan pembatalan diterima; berhenti aman di batas foto yang sedang selesai.",
            })
        except Exception as e:
            _log(f"Batch date cancel error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)



    def _handle_timemark_bake_stamp(self):
        archive_locked = False
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            base_dir = data.get("baseExportDir") or data.get("folder") or ""
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()
            raw_rel = data.get("cleanRel") or data.get("rawRelPath") or data.get("assetRelPath") or ""
            dst_folder = str(data.get("dstFolder") or "").strip()
            dst_folders = data.get("dstFolders") or []
            if isinstance(dst_folders, str):
                dst_folders = [dst_folders]
            dst_folders = [str(d).strip() for d in dst_folders if str(d or "").strip()]
            target_dir = str(data.get("targetDir") or "").strip()
            tim_group = str(data.get("timGroup") or "").strip().replace(" ", "_")
            fallback_date_text = str(data.get("fallbackDateText") or "").strip()
            asset_rel_paths = data.get("assetRelPaths") or []
            if isinstance(asset_rel_paths, str):
                asset_rel_paths = [asset_rel_paths]
            asset_rel_paths = [str(a).strip() for a in asset_rel_paths if str(a or "").strip()]

            if data.get("archive") is True:
                source_dir = data.get("sourceDir") or ""
                if not source_dir or not target_dir:
                    self._json({"ok": False, "error": "Pilih folder sumber dan tujuan terlebih dahulu."}, 400)
                    return
                source, target = _archive_roots(source_dir, target_dir)
                archive_locked = _ARCHIVE_WRITE_LOCK.acquire(blocking=False)
                if not archive_locked:
                    self._json({"ok": False, "error": "Editor Tanggal Per Foto sedang memproses hasil."}, 409)
                    return
                stamped_total = 0
                for relative in dict.fromkeys(Path(rel) for rel in asset_rel_paths):
                    _archive_destination(target, relative)
                    names = _archive_folder_photos(source, target, relative)
                    folder = _archive_output_folder(target, relative, names)
                    stamped_total += _ensure_asset_photos_stamped(folder, archive_photos=names)
                _invalidate_timemark_photos_cache()
                self._json({"ok": True, "stampedCount": stamped_total, "message": (
                    f"Berhasil menempelkan tanggal ke {stamped_total} foto." if stamped_total else
                    "Tidak ada tanggal baru untuk ditempel. Proses foto atau periksa hasil edit terlebih dahulu."
                )})
                return

            export_root, photos_export, photos_edited, edit_err = _resolve_photo_dirs_with_edited(base_dir, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return

            # Bangun daftar rel path aset (file .jpg → folder induknya, strip wrapper 03/04/Tim_N), dedupe.
            _skip_seg = {"03_export_foto", "03_photos_export", "03_export_foto_updated", "03_photos_cropped_temp", "04_photos_edited", "04_foto_edited", "04_time", "04_koordinat"}
            rel_list = []
            for rel in ([raw_rel] if raw_rel else []) + asset_rel_paths:
                n_rel = str(rel).replace("\\", "/").strip("/")
                if not n_rel:
                    continue
                parts = n_rel.split("/")
                if n_rel.lower().endswith((".jpg", ".jpeg", ".png")):
                    parts = parts[:-1]
                clean_parts = [p for p in parts if p and p.lower() not in _skip_seg and not re.match(r"^tim[_\s]\d+$", p, re.IGNORECASE)]
                a_rel = "/".join(clean_parts) if clean_parts else "/".join(parts)
                if a_rel and a_rel not in rel_list:
                    rel_list.append(a_rel)

            # Urutan subfolder Tim: timGroup (bila ada) lebih dulu, lalu Tim_1..Tim_4.
            tim_dirs = []
            if tim_group:
                tim_dirs.append(tim_group)
            for _i in range(1, 5):
                _t = f"Tim_{_i}"
                if _t not in tim_dirs:
                    tim_dirs.append(_t)

            roots = []
            root_candidates = (dst_folder, photos_edited) if edited_dir_param else (dst_folder, photos_edited, target_dir, export_root)
            for _r in root_candidates:
                if not _r:
                    continue
                _nr = os.path.normpath(_r)
                if not any(os.path.normpath(x).lower() == _nr.lower() for x in roots):
                    roots.append(_nr)

            cand_dirs = []
            seen_cand = set()

            def _add_cand(p):
                if not p:
                    return
                np = os.path.normpath(p)
                key = np.lower()
                if key in seen_cand:
                    return
                seen_cand.add(key)
                cand_dirs.append(np)

            # dstFolder / dstFolders = folder tujuan langsung (payload BatchDateEditorPanel).
            if dst_folder:
                _add_cand(dst_folder)
            for _df in dst_folders:
                _add_cand(_df)

            # Cek root langsung + Tim_1..Tim_4 untuk setiap rel path aset.
            for _root_dir in roots:
                if dst_folder and _root_dir.lower() == os.path.normpath(dst_folder).lower():
                    continue
                if not rel_list:
                    _add_cand(_root_dir)
                    continue
                for _rel in rel_list:
                    _add_cand(os.path.join(_root_dir, _rel))
                    for _t_dir in tim_dirs:
                        _add_cand(os.path.join(_root_dir, _t_dir, _rel))

            stamped_total = 0
            stamped_folders = []
            for cand_dir in cand_dirs:
                if os.path.isdir(cand_dir):
                    n_st = _ensure_asset_photos_stamped(cand_dir, fallback_date_text=fallback_date_text)
                    stamped_total += n_st
                    stamped_folders.append({"dir": cand_dir, "stamped": n_st})

            _invalidate_timemark_photos_cache()
            if not stamped_folders:
                self._json({
                    "ok": True,
                    "message": "Folder aset tidak ditemukan. Pastikan DST Folder / targetDir sudah benar.",
                    "stampedCount": 0,
                    "folders": [],
                })
                return
            self._json({
                "ok": True,
                "message": f"Berhasil menempelkan tanggal ke {stamped_total} foto fisik JPG!" if stamped_total > 0 else "Foto sudah siap dan bertanggal.",
                "stampedCount": stamped_total,
                "folders": stamped_folders,
            })
        except Exception as e:
            _log(f"Bake stamp error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)
        finally:
            if archive_locked:
                _ARCHIVE_WRITE_LOCK.release()

    def _handle_timemark_remerge_single(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            raw_rel = data.get("rawRelPath", "")
            pdf_name = data.get("pdfName") or data.get("targetPdfName") or ""
            base_dir = data.get("baseExportDir") or data.get("folder") or ""
            target_dir = data.get("targetDir") or ""
            merged_dir = data.get("mergedDir") or ""
            schedule_param = data.get("schedulePath") or ""
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()

            export_root, photos_export, photos_edited, edit_err = _resolve_photo_dirs_with_edited(base_dir, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return
            sched_path = _resolve_target_schedule_file(
                target_dir=target_dir, export_root=export_root, schedule_param=schedule_param
            )

            # Pastikan seluruh foto editan ter-stamp dari clean base sebelum digabung ke PDF
            cand_asset_dirs = []
            if raw_rel:
                norm_rel = raw_rel.replace("\\", "/").strip("/")
                parts = norm_rel.split("/")
                a_rel = "/".join(parts[:-1]) if norm_rel.lower().endswith(".jpg") else norm_rel
                cand_asset_dirs.extend([
                    os.path.join(photos_edited, a_rel),
                    os.path.join(photos_edited, "Tim_1", a_rel),
                    os.path.join(photos_edited, "Tim_2", a_rel),
                    os.path.join(photos_edited, "Tim_3", a_rel),
                    os.path.join(photos_edited, "Tim_4", a_rel),
                ])
            for ad in cand_asset_dirs:
                if os.path.isdir(ad):
                    _ensure_asset_photos_stamped(ad)

            if not target_dir or not os.path.isdir(target_dir):
                cand_targets = [
                    os.path.join(export_root, "02_pdf_target"),
                    os.path.join(os.path.dirname(export_root), "02_pdf_target"),
                    os.path.join(BASE_DIR, "02_pdf_target"),
                ]
                for ct in cand_targets:
                    if os.path.isdir(ct):
                        target_dir = ct
                        break

            if not merged_dir:
                merged_dir = os.path.join(export_root, "05_pdf_merged")
            os.makedirs(merged_dir, exist_ok=True)

            if not pdf_name and raw_rel:
                norm_rel = raw_rel.replace("\\", "/").strip("/")
                parts = norm_rel.split("/")
                ident = parts[-2] if len(parts) >= 2 and parts[-1].lower().endswith(".jpg") else parts[-1]
                norm_ident = _canon_station_pair(_strip_gallery_date_suffix(ident))

                norm_cat = (
                    _normalize_gallery_category(parts[-3])
                    if len(parts) >= 3 and parts[-1].lower().endswith(".jpg")
                    else (_normalize_gallery_category(parts[-2]) if len(parts) >= 2 and not parts[-1].lower().endswith(".jpg") else "")
                )
                sched_path = _resolve_target_schedule_file(
                    target_dir=target_dir, export_root=export_root, schedule_param=schedule_param
                )
                if sched_path and os.path.isfile(sched_path):
                    try:
                        with open(sched_path, "r", encoding="utf-8") as sf:
                            sched = json.load(sf)
                        fallback_pdf = None
                        for item in sched.get("schedules", []):
                            i_id = _canon_station_pair(_strip_gallery_date_suffix(item.get("identifier") or ""))
                            b_id = _canon_station_pair(_strip_gallery_date_suffix(item.get("base_identifier") or ""))
                            i_cat = _normalize_gallery_category(item.get("category"))
                            if norm_ident == i_id or norm_ident == b_id:
                                if norm_cat and i_cat == norm_cat:
                                    pdf_name = item.get("file")
                                    break
                                if i_cat in ("", "UNKNOWN", "PTLS") and not fallback_pdf:
                                    fallback_pdf = item.get("file")
                        if not pdf_name and fallback_pdf:
                            pdf_name = fallback_pdf
                    except Exception:
                        pass

                if not pdf_name and target_dir and os.path.isdir(target_dir):
                    for fn in os.listdir(target_dir):
                        if fn.lower().endswith(".pdf") and norm_ident in fn.upper():
                            pdf_name = fn
                            break

            if not pdf_name:
                self._json({"ok": False, "error": "Nama berkas PDF target tidak dapat ditemukan."}, 400)
                return

            target_file_full = os.path.join(target_dir, pdf_name) if target_dir else ""
            if not target_file_full or not os.path.isfile(target_file_full):
                self._json({"ok": False, "error": f"Berkas target tidak ditemukan di folder target: {pdf_name}"}, 404)
                return

            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            # Ambil semua berkas PDF target yang relevan (jika ada lebih dari 1 target PDF)
            pdf_names_to_merge = data.get("pdfNames") or ([pdf_name] if pdf_name else [])
            if not pdf_names_to_merge and pdf_name:
                pdf_names_to_merge = [pdf_name]

            last_res = None
            out_file_path = ""
            for single_pdf in pdf_names_to_merge:
                cmd = make_script_cmd("merge_pdf_foto.py", [
                    "--input", target_dir,
                    "--photos", photos_edited,
                    "--output", merged_dir,
                    "--file", single_pdf,
                    "--split-multi-asset"
                ])
                if sched_path and os.path.isfile(sched_path):
                    cmd.extend(["--schedule", sched_path])

                res = subprocess.run(
                    cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                )
                last_res = res

                # Cari berkas hasil merge di merged_dir
                cur_out = ""
                for r, d, files in os.walk(merged_dir):
                    d[:] = [x for x in d if x.lower() not in ("backups", "backup", "_temp_merged")]
                    if single_pdf in files:
                        cur_out = os.path.join(r, single_pdf)
                        break

                if cur_out:
                    out_file_path = cur_out
                    # Sinkronkan kembali ke posisi berkas asli di folder sumber (target_dir) jika ada
                    orig_target = os.path.join(target_dir, single_pdf)
                    if os.path.isfile(orig_target):
                        try:
                            shutil.copy2(cur_out, orig_target)
                            _log(f"Synchronized merged PDF to source target: {orig_target}")
                        except Exception as e_sync:
                            _log(f"Notice synchronizing merged PDF to target_dir: {e_sync}")

            file_url = f"/api/timemark/photo-file?path={urllib.parse.quote(os.path.abspath(out_file_path))}" if out_file_path else ""

            _invalidate_timemark_photos_cache()
            self._json({
                "ok": True,
                "success": True,
                "status": "ok",
                "pdfName": pdf_names_to_merge[0] if pdf_names_to_merge else pdf_name,
                "outputPath": out_file_path,
                "fileUrl": file_url,
                "details": last_res.stdout[-400:] if (last_res and last_res.stdout) else ""
            })
        except Exception as e:
            _log(f"Remerge single error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_revert_photo(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            base_dir = data.get("baseExportDir") or data.get("folder") or ""
            raw_rel = data.get("rawRelPath") or data.get("assetRelPath") or data.get("rel") or ""
            photo_name = data.get("photoName") or "0.jpg"
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()

            norm_rel = raw_rel.replace("\\", "/").strip("/")
            parts = norm_rel.split("/")
            if norm_rel.lower().endswith(".jpg"):
                asset_rel = "/".join(parts[:-1])
                photo_name = parts[-1]
            else:
                asset_rel = norm_rel

            export_root, photos_export, photos_edited, edit_err = _resolve_photo_dirs_with_edited(base_dir or BASE_DIR, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return

            target_photo = os.path.normpath(os.path.join(photos_export, asset_rel, photo_name))
            backup_file = target_photo + ".original_backup.jpg"
            if not os.path.isfile(backup_file):
                backup_file = target_photo + ".orig.jpg"

            if not os.path.isfile(backup_file):
                self._json({"ok": False, "error": "Salinan foto asli tidak ditemukan untuk dipulihkan."}, 404)
                return

            shutil.copy2(backup_file, target_photo)
            try:
                os.remove(backup_file)
            except Exception:
                pass

            date_text = ""
            for cand_meta in [
                os.path.join(photos_edited, "Tim_1", asset_rel, "meta.json"),
                os.path.join(photos_edited, asset_rel, "meta.json")
            ]:
                if os.path.isfile(cand_meta):
                    try:
                        with open(cand_meta, "r", encoding="utf-8") as mf:
                            m_dict = json.load(mf)
                            p_info = m_dict.get(photo_name) or m_dict.get("0.jpg") or {}
                            if p_info.get("dateText"):
                                date_text = p_info["dateText"]
                                break
                    except Exception:
                        pass

            out_target = os.path.join(photos_edited, "Tim_1", asset_rel, photo_name)
            if date_text and os.path.isdir(photos_edited):
                sub_env = os.environ.copy()
                sub_env["PYTHONUNBUFFERED"] = "1"
                cmd = make_script_cmd("edit_timemark_ide1.py", [
                    "--input", target_photo,
                    "--single-out", out_target,
                    "--date", date_text,
                    "--detector", "paddle_ocr"
                ])
                subprocess.run(cmd, capture_output=True, text=True, env=sub_env, cwd=BASE_DIR, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))

            _invalidate_timemark_photos_cache()
            self._json({"ok": True, "success": True, "message": "Foto berhasil dipulihkan ke versi asli."})
        except Exception as e:
            _log(f"Revert photo error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_edit_time(self):
        self._handle_timemark_manual_edit()

    def _handle_timemark_edit_coord(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            base_dir = data.get("baseExportDir", "")
            rel_path = data.get("assetRelPath", "")
            photo_name = data.get("photoName", "0.jpg")
            y_override = int(data.get("yOverride", 195))

            target_photo = os.path.normpath(os.path.join(base_dir, rel_path, photo_name))
            if not os.path.isfile(target_photo):
                self._json({"ok": False, "error": "Berkas foto tidak ditemukan."}, 404)
                return

            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            cmd = make_script_cmd("edit_timemark_ide1.py", [
                "--input", target_photo,
                "--y-override", str(y_override),
                "--detector", "paddle_ocr"
            ])
            subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            )
            self._json({"ok": True, "message": f"Koordinat y={y_override} berhasil diterapkan."})
        except Exception as e:
            _log(f"Edit coord error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_replace_photo(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            base_dir = data.get("baseExportDir", "")
            rel_path = data.get("assetRelPath", "") or data.get("rel", "")
            photo_name = data.get("photoName", "")
            img_b64 = data.get("imageBase64", "")
            edited_dir_param = str(data.get("editedDir") or data.get("edited_dir") or "").strip()

            if not img_b64:
                self._json({"ok": False, "error": "Data gambar kosong."}, 400)
                return

            norm_rel = rel_path.replace("\\", "/").strip("/")
            parts = norm_rel.split("/")
            if norm_rel.lower().endswith(".jpg"):
                asset_rel = "/".join(parts[:-1])
                photo_name = parts[-1]
            else:
                asset_rel = norm_rel
                if not photo_name:
                    photo_name = "0.jpg"

            export_root, photos_export, photos_edited, edit_err = _resolve_photo_dirs_with_edited(base_dir or BASE_DIR, edited_dir_param)
            if edit_err:
                self._json({"ok": False, "error": edit_err}, 400)
                return

            target_photo = os.path.normpath(os.path.join(photos_export, asset_rel, photo_name))
            if not os.path.isfile(target_photo):
                os.makedirs(os.path.dirname(target_photo), exist_ok=True)

            backup_file = target_photo + ".original_backup.jpg"
            if os.path.isfile(target_photo) and not os.path.isfile(backup_file):
                shutil.copy2(target_photo, backup_file)

            raw_bytes = base64.b64decode(img_b64)
            with open(target_photo, "wb") as pf:
                pf.write(raw_bytes)

            # Jika x_pos atau y_pos tidak dikirim dari UI, periksa meta.json yang sudah ada
            existing_meta = {}
            for cand_meta in [
                os.path.join(photos_edited, "Tim_1", asset_rel, "meta.json"),
                os.path.join(photos_edited, asset_rel, "meta.json")
            ]:
                if os.path.isfile(cand_meta):
                    try:
                        with open(cand_meta, "r", encoding="utf-8") as mf:
                            existing_meta = json.load(mf)
                            break
                    except Exception:
                        pass

            p_meta = existing_meta.get(photo_name) or existing_meta.get("0.jpg") or {}
            x_pos = data.get("xPos")
            y_pos = data.get("yPos")
            if x_pos is None or str(x_pos) == "":
                x_pos = p_meta.get("xPos")
            if y_pos is None or str(y_pos) == "":
                y_pos = p_meta.get("yPos")

            out_target = os.path.join(photos_edited, "Tim_1", asset_rel, photo_name)
            os.makedirs(os.path.dirname(out_target), exist_ok=True)

            date_text = ""
            for cand_meta in [
                os.path.join(photos_edited, "Tim_1", asset_rel, "meta.json"),
                os.path.join(photos_edited, asset_rel, "meta.json")
            ]:
                if os.path.isfile(cand_meta):
                    try:
                        with open(cand_meta, "r", encoding="utf-8") as mf:
                            m_dict = json.load(mf)
                            p_info = m_dict.get(photo_name) or m_dict.get("0.jpg") or {}
                            if p_info.get("dateText"):
                                date_text = p_info["dateText"]
                                break
                    except Exception:
                        pass

            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            cmd = make_script_cmd("edit_timemark_ide1.py", [
                "--input", target_photo,
                "--single-out", out_target,
                "--detector", "paddle_ocr",
                "--ignore-manual"
            ])
            if date_text:
                cmd.extend(["--date", date_text])
            if x_pos is not None and str(x_pos) != "":
                cmd.extend(["--x-override", str(x_pos)])
            if y_pos is not None and str(y_pos) != "":
                cmd.extend(["--y-override", str(y_pos)])

            subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            )

            # Sinkronkan ke path alternatif jika folder tersebut sudah ada (tanpa membuat folder baru)
            alt_outs = [
                os.path.join(photos_edited, asset_rel, photo_name),
                os.path.join(photos_edited, "Tim_1", asset_rel, photo_name),
                os.path.join(photos_edited, "Tim_2", asset_rel, photo_name)
            ]
            for ao in alt_outs:
                if ao != out_target and os.path.isdir(os.path.dirname(ao)):
                    try:
                        shutil.copy2(out_target, ao)
                    except Exception:
                        pass

            # Update meta.json agar koordinat dan info persist
            final_x = int(x_pos) if (x_pos is not None and str(x_pos) != "") else 14
            final_y = int(y_pos) if (y_pos is not None and str(y_pos) != "") else 220
            meta_dirs = {os.path.dirname(out_target)}
            for ao in alt_outs:
                if os.path.isfile(ao):
                    meta_dirs.add(os.path.dirname(ao))

            for m_dir in meta_dirs:
                m_file = os.path.join(m_dir, "meta.json")
                m_data = {}
                if os.path.isfile(m_file):
                    try:
                        with open(m_file, "r", encoding="utf-8") as f:
                            m_data = json.load(f)
                    except Exception:
                        m_data = {}
                m_data[photo_name] = {
                    "dateText": date_text,
                    "xPos": final_x,
                    "yPos": final_y,
                    "manualEdit": True,
                    "detector": "paddle_ocr",
                    "timestamp": time.time()
                }
                try:
                    with open(m_file, "w", encoding="utf-8") as f:
                        json.dump(m_data, f, indent=2, ensure_ascii=False)
                except Exception as me:
                    _log(f"Failed to update meta.json in {m_file}: {me}")

            _invalidate_timemark_photos_cache()
            self._json({"ok": True, "message": "Foto berhasil diganti dan di-watermark ulang."})
        except Exception as e:
            _log(f"Replace photo error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_koreksi_serat_optik(self):
        manifest_path = None
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                data = json.loads(body) if body else {}
            except Exception:
                self._json({"ok": False, "error": "Payload JSON tidak valid."}, 400)
                return
            if not isinstance(data, dict):
                self._json({"ok": False, "error": "Payload JSON tidak valid."}, 400)
                return
            folder = data.get("folder", "")
            apply_corr = data.get("apply") is True

            if not isinstance(folder, str) or not folder or not os.path.isdir(folder):
                self._json({"ok": False, "error": "Folder PDF tidak valid."}, 400)
                return

            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            if apply_corr:
                from timemark_engine import correct_serat_optik_cores as core_engine
                entries = data.get("confirmed") if "confirmed" in data else data.get("paths")
                confirmed_files, err = core_engine.normalize_confirmed_entries(folder, entries)
                if err:
                    self._json({"ok": False, "error": err}, 400)
                    return
                fd, manifest_path = tempfile.mkstemp(prefix="sintelis_core_", suffix=".json")
                with os.fdopen(fd, "w", encoding="utf-8") as mf:
                    json.dump({"folder": os.path.abspath(folder), "files": confirmed_files}, mf, ensure_ascii=False)
                cmd = make_script_cmd("correct_serat_optik_cores.py", [
                    "--confirmed", manifest_path,
                    "--apply",
                    "--json"
                ])
            else:
                cmd = make_script_cmd("correct_serat_optik_cores.py", [
                    "--folders", folder,
                    "--json"
                ])

            res = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            )
            items = None
            if res.stdout:
                try:
                    parsed = json.loads(res.stdout)
                except Exception:
                    parsed = None
                    match = re.search(r'\[\s*\{.*\}\s*\]', res.stdout, re.DOTALL)
                    if match:
                        try:
                            parsed = json.loads(match.group(0))
                        except Exception:
                            parsed = None
                if isinstance(parsed, list):
                    items = parsed

            if res.returncode != 0:
                err_msg = (res.stderr or "").strip() or "Proses koreksi core gagal."
                self._json({"ok": False, "error": err_msg[:500], "items": items if isinstance(items, list) else []}, 500)
                return
            if not isinstance(items, list):
                self._json({"ok": False, "error": "Keluaran proses koreksi core tidak valid."}, 500)
                return
            self._json({"ok": True, "items": items})
        except Exception as e:
            _log(f"Koreksi serat optik error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)
        finally:
            if manifest_path:
                try:
                    os.unlink(manifest_path)
                except OSError:
                    pass

    def _handle_timemark_audit_personil(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            folder = data.get("folder", "")
            action = data.get("action", "audit")
            refresh = data.get("refresh", False)

            if not folder or not os.path.isdir(folder):
                self._json({"ok": False, "error": "Folder PDF tidak valid."}, 400)
                return

            # Caching check jika action == 'audit' dan bukan refresh
            cache_file = os.path.join(APP_DATA_DIR, "audit_personnel_cache.json")
            folder_hash = str(abs(hash(os.path.normpath(folder))))[:12]

            pdf_count = 0
            newest_mtime = 0.0
            for root, dirs, fnames in os.walk(folder):
                dirs[:] = [d for d in dirs if d.lower() not in ('backups', '_temp_merged', '.git', 'node_modules')]
                for fn in fnames:
                    if fn.lower().endswith('.pdf'):
                        pdf_count += 1
                        try:
                            mt = os.path.getmtime(os.path.join(root, fn))
                            if mt > newest_mtime:
                                newest_mtime = mt
                        except Exception:
                            pass

            if action == "audit" and not refresh and os.path.isfile(cache_file):
                try:
                    with open(cache_file, "r", encoding="utf-8") as f:
                        c_dict = json.load(f)
                    c_entry = c_dict.get(folder_hash)
                    if c_entry and c_entry.get("count") == pdf_count and abs(c_entry.get("mtime", 0.0) - newest_mtime) < 0.01:
                        _log(f"Audit personil CACHE HIT for {folder} ({pdf_count} files)")
                        self._json({"ok": True, "result": c_entry.get("result"), "from_cache": True})
                        return
                except Exception as ce:
                    _log(f"Cache read error: {ce}")

            sub_env = os.environ.copy()
            sub_env["PYTHONUNBUFFERED"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"
            sub_env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
            sub_env["OMP_WAIT_POLICY"] = "PASSIVE"
            sub_env["KMP_BLOCKTIME"] = "0"
            sub_env["OMP_NUM_THREADS"] = "1"

            cmd = make_script_cmd("audit_and_correct_personnel.py", [
                "--folder", folder,
                "--action", action
            ])
            res = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=sub_env, cwd=BASE_DIR,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            )
            report = {}
            if res.stdout:
                try:
                    report = json.loads(res.stdout)
                except Exception:
                    match = re.search(r'\{.*\}', res.stdout, re.DOTALL)
                    if match:
                        report = json.loads(match.group(0))

            if not report and res.stderr:
                _log(f"Audit personil stderr: {res.stderr}")
                report = {"error": res.stderr.strip()}

            # Simpan hasil pemindaian ke cache jika berhasil
            if report and "files" in report:
                try:
                    existing_caches = {}
                    if os.path.isfile(cache_file):
                        with open(cache_file, "r", encoding="utf-8") as f:
                            existing_caches = json.load(f)
                    existing_caches[folder_hash] = {
                        "folder": folder,
                        "count": pdf_count,
                        "mtime": newest_mtime,
                        "result": report
                    }
                    _atomic_write_json(cache_file, existing_caches)
                except Exception as ce:
                    _log(f"Cache save error: {ce}")

            self._json({"ok": True, "result": report})
        except Exception as e:
            _log(f"Audit personil error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_detect_excel_period(self):
        """POST /api/timemark/detect-excel-period — deteksi periode dominan dari sumber."""
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            folder = data.get("folder")
            export_dir = data.get("exportDir")
            source = folder or export_dir
            if not source:
                self._json({"ok": False, "error": "Folder/berkas sumber belum ditentukan."}, 400)
                return

            source_path = Path(source)
            schedules = []
            sch_file = None
            if source_path.is_file() and source_path.suffix.lower() == ".json":
                sch_file = source_path
            elif source_path.is_dir():
                cand = source_path / "schedule.json"
                if cand.is_file():
                    sch_file = cand

            if sch_file:
                try:
                    with open(sch_file, "r", encoding="utf-8") as f:
                        schedules = json.load(f).get("schedules", []) or []
                except Exception:
                    schedules = []
            else:
                # Pindai nama PDF (DD-MM-YYYY) tanpa build_schedule yang berat.
                scan_dir = source_path if source_path.is_dir() else source_path.parent
                if scan_dir.is_dir():
                    for pdf in scan_dir.rglob("*.pdf"):
                        try:
                            rel_parts = pdf.relative_to(scan_dir).parts[:-1]
                        except Exception:
                            rel_parts = ()
                        if any(part.lower() in ("backups", "backup", "_temp_merged") for part in rel_parts):
                            continue
                        m = re.search(r'(\d{2})-(\d{2})-(\d{4})', pdf.name)
                        if not m:
                            continue
                        d, mo, y = m.groups()
                        try:
                            dt = datetime(int(y), int(mo), int(d))
                        except ValueError:
                            continue
                        schedules.append({"iso_date": dt.strftime("%Y-%m-%d"), "file": pdf.name})

            try:
                from timemark_engine.export_tablo_excel import summarize_schedule_periods
            except ImportError:
                sys.path.insert(0, ENGINE_DIR)
                from export_tablo_excel import summarize_schedule_periods

            summary = summarize_schedule_periods(schedules)
            dominant = summary.get("dominant")
            self._json({
                "ok": True,
                "year": dominant["year"] if dominant else None,
                "month": dominant["month"] if dominant else None,
                "monthName": dominant["monthName"] if dominant else None,
                "totalSchedules": summary["totalSchedules"],
                "matchedCount": dominant["count"] if dominant else 0,
                "periods": summary["periods"],
                "monthRootDir": _resolve_month_root_dir(source),
            })
        except Exception as e:
            _log(f"Detect excel period error: {e}")
            import traceback
            _log(traceback.format_exc())
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_export_tablo(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            folder = data.get("folder")
            export_dir = data.get("exportDir")
            year = data.get("year")
            month = data.get("month")
            preset_id = data.get("presetId") or data.get("preset_id")
            output_dir = data.get("outputDir") or data.get("outDir")

            from pathlib import Path
            if output_dir and os.path.isdir(output_dir):
                out_dir = Path(output_dir)
            else:
                # Kosong = simpan ke Folder Root Bulan sumber (mis. IMO\2026\6. JUNI),
                # bukan lagi logs/.
                month_root = _resolve_month_root_dir(folder or export_dir)
                out_dir = Path(month_root) if month_root else Path(os.path.join(BASE_DIR, "logs"))
            os.makedirs(out_dir, exist_ok=True)
            # Berkas sementara tetap di logs/ agar Folder Root Bulan pengguna tidak tercemar.
            tmp_dir = Path(os.path.join(BASE_DIR, "logs"))
            os.makedirs(tmp_dir, exist_ok=True)
            _log(f"Export Tablo request: folder={folder}, year={year}, month={month}, out_dir={out_dir}, preset={preset_id}")

            active_cfg, active_preset_name = get_active_pegawai_config(preset_id)
            active_cfg_path = os.path.join(str(tmp_dir), "temp_active_pegawai.json")
            try:
                with open(active_cfg_path, "w", encoding="utf-8") as f:
                    json.dump(active_cfg, f, indent=2, ensure_ascii=False)
            except Exception:
                active_cfg_path = None

            try:
                from timemark_engine.export_tablo_excel import generate_tablo_workbook
                from timemark_engine.scheduler import build_schedule, load_mapping, load_data_acuan
            except ImportError:
                sys.path.insert(0, ENGINE_DIR)
                from export_tablo_excel import generate_tablo_workbook
                from scheduler import build_schedule, load_mapping, load_data_acuan

            m_path = os.path.join(ENGINE_DIR, "asset_waktu_mapping.json")
            if not os.path.isfile(m_path) and os.path.isfile(os.path.join(BASE_DIR, "config", "asset_waktu_mapping.json")):
                m_path = os.path.join(BASE_DIR, "config", "asset_waktu_mapping.json")
            mapping = load_mapping(m_path) if os.path.isfile(m_path) else {}

            a_path = os.path.join(ENGINE_DIR, "data_acuan_tenaga_gabungan.json")
            if not os.path.isfile(a_path) and os.path.isfile(os.path.join(BASE_DIR, "config", "data_acuan_tenaga_gabungan.json")):
                a_path = os.path.join(BASE_DIR, "config", "data_acuan_tenaga_gabungan.json")
            acuan = load_data_acuan(a_path) if os.path.isfile(a_path) else {}

            sched_data = None
            if folder:
                if os.path.isfile(folder) and folder.lower().endswith(".json"):
                    with open(folder, "r", encoding="utf-8") as f:
                        sched_data = json.load(f)
                elif os.path.isdir(folder):
                    sch_cand = os.path.join(folder, "schedule.json")
                    if os.path.isfile(sch_cand):
                        with open(sch_cand, "r", encoding="utf-8") as f:
                            sched_data = json.load(f)
                    else:
                        cand_p = os.path.join(BASE_DIR, "03_export_foto")
                        photos_dir = cand_p if os.path.isdir(cand_p) else os.path.join(BASE_DIR, "03_photos_export")
                        sched_data = build_schedule(
                            pdf_dir=Path(folder).resolve(),
                            photos_dir=Path(photos_dir).resolve(),
                            mapping=mapping,
                            acuan=acuan,
                            jam_mulai=6 * 60,
                            jam_selesai=18 * 60,
                            tim_max=3
                        )
                        temp_sch = os.path.join(str(tmp_dir), "temp_custom_schedule.json")
                        with open(temp_sch, "w", encoding="utf-8") as f:
                            json.dump(sched_data, f, indent=2, ensure_ascii=False)

            if not sched_data or not sched_data.get("schedules"):
                err_msg = "Tidak ditemukan jadwal atau berkas PDF valid untuk diekspor ke Tablo."
                _log(f"Export Tablo failed: {err_msg}")
                self._json({"ok": False, "error": err_msg})
                return

            file_path = generate_tablo_workbook(
                sched_data,
                year=int(year) if year else None,
                month=int(month) if month else None,
                output_path=out_dir,
                config=active_cfg,
                config_path=Path(active_cfg_path) if active_cfg_path else None,
                pdf_dir=folder
            )
            _log(f"Export Tablo success: {file_path}")
            self._json({"ok": True, "filePath": str(file_path)})
        except ValueError as e:
            # Periode tidak cocok dengan isi sumber -> tolak eksplisit, jangan isi "P".
            _log(f"Export Tablo rejected: {e}")
            self._json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            _log(f"Export tablo error: {e}")
            import traceback
            _log(traceback.format_exc())
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_export_dinasan(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            folder = data.get("folder")
            export_dir = data.get("exportDir")
            year = data.get("year", datetime.now().year)
            month = data.get("month", datetime.now().month)
            with_personnel = data.get("withPersonnel", True)
            preset_id = data.get("presetId") or data.get("preset_id")
            output_dir = data.get("outputDir") or data.get("outDir")

            from pathlib import Path
            if output_dir and os.path.isdir(output_dir):
                out_dir = Path(output_dir)
            else:
                month_root = _resolve_month_root_dir(folder or export_dir)
                out_dir = Path(month_root) if month_root else Path(os.path.join(BASE_DIR, "logs"))
            os.makedirs(out_dir, exist_ok=True)
            tmp_dir = Path(os.path.join(BASE_DIR, "logs"))
            os.makedirs(tmp_dir, exist_ok=True)
            _log(f"Export Dinasan request: folder={folder}, year={year}, month={month}, out_dir={out_dir}, preset={preset_id}")

            try:
                from timemark_engine.export_dinasan_excel import build_dinasan_workbook, MONTH_NAMES_ID
                from timemark_engine.scheduler import build_schedule, load_mapping, load_data_acuan
            except ImportError:
                sys.path.insert(0, ENGINE_DIR)
                from export_dinasan_excel import build_dinasan_workbook, MONTH_NAMES_ID
                from scheduler import build_schedule, load_mapping, load_data_acuan

            active_cfg, active_preset_name = get_active_pegawai_config(preset_id)
            active_cfg_path = os.path.join(str(tmp_dir), "temp_active_dinasan_cfg.json")
            try:
                with open(active_cfg_path, "w", encoding="utf-8") as f:
                    json.dump(active_cfg, f, indent=2, ensure_ascii=False)
            except Exception:
                active_cfg_path = os.path.join(ENGINE_DIR, "daftar_pegawai.json")

            temp_sch = os.path.join(str(tmp_dir), "temp_dinasan_schedule.json")
            if folder:
                if os.path.isfile(folder) and folder.lower().endswith(".json"):
                    temp_sch = folder
                elif os.path.isdir(folder):
                    sch_cand = os.path.join(folder, "schedule.json")
                    if os.path.isfile(sch_cand):
                        temp_sch = sch_cand
                    else:
                        m_path = os.path.join(ENGINE_DIR, "asset_waktu_mapping.json")
                        mapping = load_mapping(m_path) if os.path.isfile(m_path) else {}
                        a_path = os.path.join(ENGINE_DIR, "data_acuan_tenaga_gabungan.json")
                        acuan = load_data_acuan(a_path) if os.path.isfile(a_path) else {}
                        cand_d = os.path.join(BASE_DIR, "03_export_foto")
                        photos_dir_d = cand_d if os.path.isdir(cand_d) else os.path.join(BASE_DIR, "03_photos_export")
                        sched_data = build_schedule(
                            pdf_dir=Path(folder).resolve(),
                            photos_dir=Path(photos_dir_d).resolve(),
                            mapping=mapping,
                            acuan=acuan,
                            jam_mulai=6 * 60,
                            jam_selesai=18 * 60,
                            tim_max=3
                        )
                        with open(temp_sch, "w", encoding="utf-8") as f:
                            json.dump(sched_data, f, indent=2, ensure_ascii=False)
            elif export_dir and os.path.isfile(os.path.join(export_dir, "schedule.json")):
                temp_sch = os.path.join(export_dir, "schedule.json")

            m_name = MONTH_NAMES_ID.get(int(month), f"BULAN_{month}")
            out_xlsx = os.path.join(str(out_dir), f"DAFTAR_DINASAN_PEGAWAI_{m_name}_{year}.xlsx")

            build_dinasan_workbook(
                year=int(year),
                month=int(month),
                schedule_path=Path(temp_sch),
                config_path=Path(active_cfg_path),
                output_path=Path(out_xlsx),
                with_personnel=bool(with_personnel)
            )
            _log(f"Export Dinasan success: {out_xlsx}")
            self._json({"ok": True, "filePath": str(out_xlsx)})
        except ValueError as e:
            _log(f"Export Dinasan rejected: {e}")
            self._json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            _log(f"Export dinasan error: {e}")
            import traceback
            _log(traceback.format_exc())
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_open_file(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            file_path = data.get("filePath", "")
            if not file_path or not os.path.exists(file_path):
                self._json({"ok": False, "error": "Berkas tidak ditemukan."}, 404)
                return

            norm = os.path.normpath(file_path)
            os.startfile(norm)
            self._json({"ok": True})
        except Exception as e:
            _log(f"Open file error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_update_download(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            url = data.get("downloadUrl")
            res = updater_engine.start_download(url)
            self._json(res)
        except Exception as e:
            _log(f"Update download error: {e}")
            self._json({"error": str(e)}, 500)

    def _handle_save_dialog_file(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            filename = data.get("filename", "Export.xlsx")
            b64data = data.get("data", "")
            
            save_path = _save_file_dialog_native(filename)
            if save_path:
                parent_dir = os.path.dirname(save_path)
                if parent_dir:
                    os.makedirs(parent_dir, exist_ok=True)
                raw = base64.b64decode(b64data)
                with open(save_path, "wb") as f:
                    f.write(raw)
                self._json({"ok": True, "path": save_path})
            else:
                self._json({"ok": False, "cancelled": True})
        except Exception as e:
            _log(f"Save dialog file error: {e}")
            self._json({"error": str(e)}, 500)

    def _handle_select_folder(self):
        global _selected_folder
        if not _dialog_lock.acquire(blocking=False):
            # Dialog pemilihan sudah terbuka di proses lain, abaikan panggilan ganda
            self._json({"path": None, "name": None, "folder": None, "busy": True})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > 0:
                self.rfile.read(length)
            folder = _pick_folder_native()
            if folder:
                _selected_folder = folder
                self._json({"path": _selected_folder, "name": os.path.basename(_selected_folder), "folder": _selected_folder})
            else:
                self._json({"path": None, "name": None, "folder": None})
        except Exception as e:
            _log(f"Folder selection error: {e}")
            self._json({"error": str(e)}, 500)
        finally:
            try:
                _dialog_lock.release()
            except Exception:
                pass

    def _handle_select_file(self):
        if not _dialog_lock.acquire(blocking=False):
            self._json({"path": None, "name": None, "busy": True})
            return
        try:
            fpath = _pick_file_native()
            if fpath:
                self._json({"path": fpath, "name": os.path.basename(fpath)})
            else:
                self._json({"path": None, "name": None})
        except Exception as e:
            _log(f"File selection error: {e}")
            self._json({"error": str(e)}, 500)
        finally:
            try:
                _dialog_lock.release()
            except Exception:
                pass

    def _handle_select_files(self):
        try:
            if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                self.send_error(403, "Dialog file hanya diizinkan dari desktop lokal")
                return
        except ValueError:
            self.send_error(403, "Dialog file hanya diizinkan dari desktop lokal")
            return
        if not _dialog_lock.acquire(blocking=False):
            self._json({"paths": [], "items": [], "busy": True})
            return
        try:
            fpaths = _pick_files_native()
            self._json({"paths": fpaths, "token": _DESKTOP_READ_TOKEN,
                        "items": [{"path": p, "name": os.path.basename(p), "size": os.path.getsize(p)} for p in fpaths]})
        except Exception as e:
            _log(f"Multi-file selection error: {e}")
            self._json({"error": str(e)}, 500)
        finally:
            try:
                _dialog_lock.release()
            except Exception:
                pass

    def _handle_date_changer_scan(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            paths = data.get("paths", [])
            folder = data.get("folder", "")

            all_pdf_paths = []
            if folder:
                folder_str = str(folder).strip('\"\'').strip()
                if os.path.isdir(folder_str):
                    for fname in sorted(os.listdir(folder_str)):
                        if fname.lower().endswith(".pdf"):
                            all_pdf_paths.append(os.path.join(folder_str, fname))
                elif os.path.isfile(folder_str) and folder_str.lower().endswith(".pdf"):
                    all_pdf_paths.append(folder_str)
            elif paths:
                for p in paths:
                    if isinstance(p, str):
                        p_str = p.strip('\"\'').strip()
                        if os.path.isfile(p_str) and p_str.lower().endswith(".pdf"):
                            all_pdf_paths.append(p_str)
                        elif os.path.isdir(p_str):
                            for fname in sorted(os.listdir(p_str)):
                                if fname.lower().endswith(".pdf"):
                                    all_pdf_paths.append(os.path.join(p_str, fname))

            items = []
            for p in all_pdf_paths:
                info = date_changer_engine.scan_pdf_date(p)
                items.append(info)

            self._json({"ok": True, "items": items})
        except Exception as e:
            _log(f"Date changer scan error: {e}")
            self._json({"error": str(e)}, 500)

    def _date_changer_payload(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        data = json.loads(body) if body else {}
        return data.get("items", []), bool(data.get("create_backup", False))

    def _handle_date_changer_check(self):
        """Pratinjau konflik — tidak menulis berkas apa pun."""
        try:
            items, _ = self._date_changer_payload()
            entries = date_changer_engine.preflight_date_changes(items)
            self._json({
                "ok": True,
                "items": entries,
                "ready_count": sum(1 for e in entries if e["ok"]),
                "skipped_count": sum(1 for e in entries if not e["ok"])
            })
        except Exception as e:
            _log(f"Date changer check error: {e}")
            self._json({"error": str(e)}, 500)

    def _handle_date_changer_apply(self):
        try:
            items, create_backup = self._date_changer_payload()

            # Periksa SELURUH pilihan sebelum menulis satu berkas pun.
            preflight = date_changer_engine.preflight_date_changes(items)

            results = []
            success_count = 0
            skipped_count = 0
            error_count = 0

            for it, pf in zip(items, preflight):
                if not pf["ok"]:
                    skipped_count += 1
                    results.append({
                        "ok": False,
                        "conflict": True,
                        "old_path": pf["path"],
                        "new_path": pf["path"],
                        "old_name": pf["source_name"],
                        "new_name": pf["source_name"],
                        "target_path": pf["target_path"] or pf["path"],
                        "target_name": pf["target_name"] or pf["source_name"],
                        "reason": pf["reason"],
                        "action": pf["action"],
                        "suggestion": pf["suggestion"],
                        "conflicts_with": pf["conflicts_with"],
                        "error": pf["reason"]
                    })
                    continue

                # Lindungi sumber dan tujuan selama penulisan. Pekerjaan lain yang
                # hendak memakai path yang sama dilewati, bukan mengunci aplikasi.
                with ExitStack() as stack:
                    source_ok = stack.enter_context(file_guard.claim(pf["path"]))
                    target_path = pf["target_path"] or pf["path"]
                    target_ok = (source_ok if date_changer_engine._path_key(target_path) == date_changer_engine._path_key(pf["path"])
                                 else stack.enter_context(file_guard.claim(target_path)))
                    if not (source_ok and target_ok):
                        skipped_count += 1
                        results.append({
                            "ok": False,
                            "conflict": True,
                            "old_path": pf["path"],
                            "new_path": pf["path"],
                            "old_name": pf["source_name"],
                            "new_name": pf["source_name"],
                            "target_path": target_path,
                            "target_name": pf["target_name"] or pf["source_name"],
                            "reason": "Berkas sedang ditulis pekerjaan lain.",
                            "action": "Dilewati — pekerjaan lain tetap berjalan.",
                            "suggestion": "Tunggu pekerjaan lain selesai, lalu ulangi.",
                            "error": "Berkas sedang ditulis pekerjaan lain."
                        })
                        continue
                    res = date_changer_engine.apply_date_change(
                        pf["path"], it.get("new_date"), create_backup=create_backup
                    )
                if res.get("ok"):
                    success_count += 1
                elif res.get("conflict"):
                    skipped_count += 1
                else:
                    error_count += 1
                results.append(res)

            self._json({
                "ok": True,
                "success_count": success_count,
                "skipped_count": skipped_count,
                "error_count": error_count,
                "results": results
            })
        except Exception as e:
            _log(f"Date changer apply error: {e}")
            self._json({"error": str(e)}, 500)

    def _handle_personnel_changer_scan(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            paths = data.get("paths", [])
            folder = data.get("folder", "")

            all_pdf_paths = []
            if folder:
                folder_str = str(folder).strip('\"\'').strip()
                if os.path.isdir(folder_str):
                    for fname in sorted(os.listdir(folder_str)):
                        if fname.lower().endswith(".pdf"):
                            all_pdf_paths.append(os.path.join(folder_str, fname))
                elif os.path.isfile(folder_str) and folder_str.lower().endswith(".pdf"):
                    all_pdf_paths.append(folder_str)
            elif paths:
                for p in paths:
                    if isinstance(p, str):
                        p_str = p.strip('\"\'').strip()
                        if os.path.isfile(p_str) and p_str.lower().endswith(".pdf"):
                            all_pdf_paths.append(p_str)
                        elif os.path.isdir(p_str):
                            for fname in sorted(os.listdir(p_str)):
                                if fname.lower().endswith(".pdf"):
                                    all_pdf_paths.append(os.path.join(p_str, fname))

            items = []
            for p in all_pdf_paths:
                info = personnel_changer_engine.scan_pdf_personnel(p)
                items.append(info)

            self._json({"ok": True, "items": items})
        except Exception as e:
            _log(f"Personnel changer scan error: {e}")
            self._json({"error": str(e)}, 500)

    def _handle_personnel_changer_apply(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            items = data.get("items", [])
            target_employees = data.get("employees", [])
            target_resor = data.get("resor")

            results = []
            success_count = 0
            error_count = 0

            for it in items:
                pdf_path = it.get("path")
                emp_list = it.get("employees") if it.get("employees") is not None else target_employees
                resor_info = it.get("resor") if it.get("resor") is not None else target_resor

                if not pdf_path or (not emp_list and not resor_info):
                    continue

                res = personnel_changer_engine.apply_personnel_change(pdf_path, emp_list, resor=resor_info)
                if res.get("ok"):
                    success_count += 1
                else:
                    error_count += 1
                results.append(res)

            self._json({
                "ok": True,
                "success_count": success_count,
                "error_count": error_count,
                "results": results
            })
        except Exception as e:
            _log(f"Personnel changer apply error: {e}")
            self._json({"error": str(e)}, 500)

    def _handle_timemark_schedule_list(self, parsed):
        try:
            qs = urllib.parse.parse_qs(parsed.query)
            folder = qs.get("folder", [""])[0].strip().strip('"\'')
            schedule_param = qs.get("schedule", [""])[0].strip().strip('"\'')

            # Cari schedule.json secara ketat dari pilihan eksplisit atau DIR PDF Target saja
            sched_path = _resolve_target_schedule_file(
                target_dir=folder,
                schedule_param=schedule_param,
            )

            if sched_path and os.path.isfile(sched_path):
                with open(sched_path, "r", encoding="utf-8") as f:
                    s_data = json.load(f)
                self._json({"ok": True, "source": sched_path, "data": s_data})
                return

            self._json({
                "ok": False,
                "error": "Belum ada schedule.json di DIR PDF Target yang dipilih. Jalankan Step 2 & Step 3 atau klik '⚡ Buat Schedule Otomatis' untuk membuatnya."
            })
        except Exception as e:
            _log(f"Schedule list error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_generate_schedule(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}

            pdf_dir = data.get("pdfDir") or data.get("folder") or ""
            export_dir = data.get("exportDir") or ""

            if not pdf_dir or not os.path.isdir(pdf_dir):
                self._json({"ok": False, "error": "Folder PDF Target belum dipilih atau tidak valid."}, 400)
                return

            _, photos_dir, _ = _resolve_photo_directories(export_dir or pdf_dir)
            schedule_file = os.path.join(pdf_dir, "schedule.json")

            time_mapping = os.path.join(APP_DATA_DIR, "asset_waktu_mapping.json")
            if not os.path.isfile(time_mapping):
                time_mapping = os.path.join(ENGINE_DIR, "asset_waktu_mapping.json")
            if not os.path.isfile(time_mapping):
                time_mapping = os.path.join(ENGINE_DIR, "mapping.json")

            data_acuan = os.path.join(APP_DATA_DIR, "data_acuan_tenaga_gabungan.json")
            if not os.path.isfile(data_acuan):
                data_acuan = os.path.join(ENGINE_DIR, "data_acuan_tenaga_gabungan.json")
            if not os.path.isfile(data_acuan):
                data_acuan = os.path.join(ENGINE_DIR, "data_acuan.json")

            try:
                from timemark_engine.scheduler import build_schedule, load_mapping, load_data_acuan
            except ImportError:
                from scheduler import build_schedule, load_mapping, load_data_acuan

            mapping = load_mapping(Path(time_mapping)) if os.path.isfile(time_mapping) else {}
            acuan = load_data_acuan(Path(data_acuan)) if os.path.isfile(data_acuan) else {}

            split_multi = bool(data.get("splitMultiAssetRows", data.get("splitMultiAsset", True)))
            sched = build_schedule(
                pdf_dir=Path(pdf_dir).resolve(),
                photos_dir=Path(photos_dir).resolve(),
                mapping=mapping,
                acuan=acuan,
                jam_mulai=6 * 60,
                jam_selesai=18 * 60,
                tim_max=3,
                split_multi_asset=split_multi
            )

            os.makedirs(os.path.dirname(schedule_file), exist_ok=True)
            with open(schedule_file, "w", encoding="utf-8") as f:
                json.dump(sched, f, indent=2, ensure_ascii=False)

            _invalidate_timemark_photos_cache()

            total_assets = len(sched.get("schedules", []))
            self._json({
                "ok": True,
                "message": f"Berhasil membuat jadwal schedule.json ({total_assets} aset terdaftar)!",
                "source": schedule_file,
                "data": sched
            })
        except Exception as e:
            _log(f"Generate schedule error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_export_schedule_excel(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            folder = data.get("folder", "")

            from pathlib import Path
            sched_file = None
            if folder and os.path.isdir(folder) and os.path.isfile(os.path.join(folder, "schedule.json")):
                sched_file = Path(os.path.join(folder, "schedule.json"))
            else:
                for cand in [Path(BASE_DIR) / "schedule.json", Path(ENGINE_DIR) / "schedule.json", Path(BASE_DIR) / "logs" / "schedule.json"]:
                    if cand.is_file():
                        sched_file = cand
                        break

            if not sched_file or not sched_file.is_file():
                self._json({"ok": False, "error": "Berkas schedule.json tidak ditemukan untuk diekspor."}, 404)
                return

            default_name = f"Jadwal_Perawatan_Gabungan_{time.strftime('%Y%m%d_%H%M%S')}.xlsx"
            chosen_path = _save_file_dialog_native(default_name)
            if not chosen_path:
                self._json({"ok": False, "cancelled": True})
                return

            try:
                from timemark_engine.export_schedule_excel import generate_excel_from_schedule
            except ImportError:
                sys.path.insert(0, ENGINE_DIR)
                from export_schedule_excel import generate_excel_from_schedule

            generate_excel_from_schedule(sched_file, Path(chosen_path))

            self._json({
                "ok": True,
                "message": f"Berkas Excel jadwal berhasil disimpan ke: {os.path.basename(chosen_path)}",
                "path": chosen_path
            })
        except Exception as e:
            _log(f"Export schedule excel error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_export_schedule_json(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body) if body else {}
            folder = data.get("folder", "")
            export_dir = data.get("exportDir", "")
            custom_json = data.get("customJson")

            from pathlib import Path
            sched_file = None
            if folder and os.path.exists(folder):
                if os.path.isfile(folder) and folder.lower().endswith(".json"):
                    sched_file = Path(folder)
                elif os.path.isdir(folder):
                    for cand_rel in ["schedule.json", "../schedule.json"]:
                        cand_p = (Path(folder) / cand_rel).resolve()
                        if cand_p.is_file():
                            sched_file = cand_p
                            break

            if not sched_file and export_dir and os.path.isdir(export_dir):
                for cand_rel in ["schedule.json", "../schedule.json"]:
                    cand_p = (Path(export_dir) / cand_rel).resolve()
                    if cand_p.is_file():
                        sched_file = cand_p
                        break

            if not sched_file:
                for cand in [Path(BASE_DIR) / "schedule.json", Path(ENGINE_DIR) / "schedule.json", Path(BASE_DIR) / "logs" / "schedule.json"]:
                    if cand.is_file():
                        sched_file = cand
                        break

            if not sched_file and not custom_json:
                self._json({"ok": False, "error": "Berkas schedule.json tidak ditemukan untuk diekspor."}, 404)
                return

            default_name = f"schedule_{time.strftime('%Y%m%d_%H%M%S')}.json"
            chosen_path = _save_file_dialog_native(default_name)
            if not chosen_path:
                self._json({"ok": False, "cancelled": True})
                return

            if custom_json:
                with open(chosen_path, "w", encoding="utf-8") as f:
                    json.dump(custom_json, f, indent=2, ensure_ascii=False)
            elif sched_file and sched_file.is_file():
                shutil.copy2(sched_file, chosen_path)

            self._json({
                "ok": True,
                "message": f"Berkas schedule.json berhasil diekspor ke: {os.path.basename(chosen_path)}",
                "path": chosen_path
            })
        except Exception as e:
            _log(f"Export schedule json error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_timemark_schedule_info(self, parsed):
        try:
            qs = urllib.parse.parse_qs(parsed.query)
            path = qs.get("path", [""])[0]
            if not path or not os.path.isfile(path):
                self._json({"ok": False, "error": "Berkas tidak ditemukan"}, 404)
                return
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            count = 0
            dates = set()
            if isinstance(data, dict):
                if "schedules" in data and isinstance(data["schedules"], list):
                    for item in data["schedules"]:
                        d = item.get("date")
                        if d:
                            dates.add(d)
                        if item.get("assets") and isinstance(item["assets"], list):
                            count += len(item["assets"])
                        else:
                            count += 1
                elif "files" in data and isinstance(data["files"], list):
                    count = len(data["files"])
                    for item in data["files"]:
                        d = item.get("date") or item.get("iso_date")
                        if d:
                            dates.add(d)
                else:
                    for k, v in data.items():
                        if isinstance(v, dict):
                            dates.add(k)
                            count += len(v)
            self._json({
                "ok": True,
                "filename": os.path.basename(path),
                "path": path,
                "recordCount": count,
                "dayCount": len(dates),
                "dates": sorted(list(dates))
            })
        except Exception as e:
            _log(f"Schedule info error: {e}")
            self._json({"ok": False, "error": str(e)}, 500)

    def _handle_save_file(self):
        global _selected_folder
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length))
            filename = str(data.get("filename", ""))
            relative = str(data.get("relativePath") or filename).replace("\\\\", "/")
            conflict = str(data.get("conflictMode") or "rename").lower()
            folder = data.get("folder") or _selected_folder
            if not folder:
                self._json({"error": "Folder tujuan penyimpanan belum ditentukan."}, 400)
                return
            if conflict not in {"rename", "skip", "overwrite"}:
                self._json({"error": "Mode konflik tidak valid."}, 400)
                return
            parts = [part for part in relative.split("/") if part]
            if not parts or any(part in {".", ".."} or ":" in part for part in parts):
                self._json({"error": "Path tujuan tidak aman."}, 400)
                return
            root = os.path.abspath(folder)
            path = os.path.abspath(os.path.join(root, *parts))
            if os.path.commonpath([root, path]) != root:
                self._json({"error": "Path tujuan berada di luar folder root."}, 400)
                return
            # Klaim NAMA FINAL (termasuk kandidat "(2)", "(3)" ...) sampai
            # publikasi atomik selesai. Cek keberadaan diulang saat klaim
            # dipegang agar hasil skip/rename pekerjaan lain tidak tertimpa.
            stem, ext = os.path.splitext(path)
            raw = base64.b64decode(data.get("data", ""))
            with ExitStack() as stack:
                outcome = None
                for counter in range(2, 202):
                    candidate = path if counter == 2 else f"{stem} ({counter - 1}){ext}"
                    acquired = stack.enter_context(file_guard.claim(candidate))
                    if acquired and (conflict == "overwrite" or not os.path.exists(candidate)):
                        if _write_claimed_file(candidate, raw, conflict == "overwrite"):
                            outcome = ("saved", candidate)
                            break
                        # Tujuan muncul tepat di batas publikasi tanpa klaim bersama.
                        if conflict == "skip":
                            outcome = ("skipped", candidate)
                            break
                        if conflict != "rename":
                            outcome = ("busy", candidate)
                            break
                    elif conflict == "skip":
                        # Bentrok maupun sibuk: skip tidak mengembalikan 409 busy.
                        outcome = ("skipped", candidate)
                        break
                    elif conflict != "rename":
                        outcome = ("busy", candidate)
                        break
                    stack.close()  # lepas klaim kandidat ini sebelum mencoba berikutnya
                if outcome is None:
                    outcome = ("busy", path)
                status, chosen = outcome
            if status == "skipped":
                return self._json({"ok": True, "status": "skipped", "path": chosen})
            if status != "saved":
                return self._json({
                    "ok": False,
                    "status": "busy",
                    "reason": "Berkas sedang ditulis pekerjaan lain. Berkas ini dilewati.",
                    "path": chosen
                }, 409)
            _log(f"Saved: {chosen}")
            self._json({"ok": True, "status": "saved", "path": chosen})
        except Exception as e:
            _log(f"Save file error ({filename}): {e}")
            self._json({"error": f"{filename}: {str(e)}"}, 500)

    def _handle_ocr(self):
        """Endpoint /api/ocr — OCR PDF pakai Tesseract desktop (fallback dari Tesseract.js).
        Menerima JSON: {"data": "<base64 PDF>"} → return {"text": "hasil OCR"}"""
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
            b64data = data.get("data", "")
            if not b64data:
                self._json({"error": "missing data field"}, 400)
                return

            # Simpan PDF sementara
            pdf_bytes = base64.b64decode(b64data)
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(pdf_bytes)
                tmp_path = tmp.name

            try:
                # Konfigurasi Tesseract & Poppler
                tess_cmd = get_tesseract_cmd()
                if os.path.exists(tess_cmd):
                    pytesseract.pytesseract.tesseract_cmd = tess_cmd
                    tessdata_dir = os.path.join(os.path.dirname(tess_cmd), "tessdata")
                    if os.path.isdir(tessdata_dir):
                        os.environ["TESSDATA_PREFIX"] = tessdata_dir

                poppler_dir = get_poppler_dir()
                # Render halaman pertama
                images = convert_from_path(
                    tmp_path, dpi=200, first_page=1, last_page=1,
                    poppler_path=poppler_dir if (poppler_dir and os.path.exists(poppler_dir)) else None
                )
                if not images:
                    self._json({"text": ""})
                    return

                img = images[0].convert("L")
                img = ImageOps.autocontrast(img)
                ww, hh = img.size
                img_crop = img.crop((0, 0, ww, int(hh * 0.40)))

                text = pytesseract.image_to_string(img_crop, lang="ind+eng").upper()
                self._json({"text": text})
            finally:
                os.unlink(tmp_path)
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def _handle_p3ste_download(self):
        if _p3ste_state["running"]:
            self._json({"error": "Pengunduhan sedang berjalan"}, 400)
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)

            nipp = str(data.get("nipp", "")).strip()
            password = str(data.get("password", "")).strip()
            curl_cmd = data.get("curl", "")
            awal = data.get("awal", "")
            akhir = data.get("akhir", "")
            type_val = data.get("type", "2")
            target_folder = data.get("folder", "")
            start_id = data.get("start_id")
            end_id = data.get("end_id")
            show_browser = data.get("show_browser", False)
            mode = str(data.get("mode", "rekap")).strip().lower()
            asset_numbers = data.get("asset_numbers", [])
            hasil = str(data.get("hasil", "baik")).strip() or "baik"
            resort = str(data.get("resort", "170") or "").strip()
            daop = str(data.get("daop", "1")).strip() or "1"

            if not target_folder:
                self._json({"error": "Folder Penyimpanan wajib dipilih"}, 400)
                return

            if not nipp or not password:
                if not curl_cmd:
                    self._json({"error": "NIPP dan Kata Sandi akun login wajib diisi"}, 400)
                    return

            if mode == "report_asset" and not _parse_p3ste_asset_numbers(asset_numbers):
                self._json({"error": "Harap masukkan minimal satu Nomor Aset pada mode Download per Aset"}, 400)
                return

            threading.Thread(
                target=_run_p3ste_download_task,
                args=(nipp, password, awal, akhir, type_val, target_folder, start_id, end_id, show_browser, curl_cmd),
                kwargs={
                    "mode": mode,
                    "asset_numbers": asset_numbers,
                    "hasil": hasil,
                    "resort": resort,
                    "daop": daop,
                },
                daemon=True
            ).start()

            self._json({"ok": True})
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def _json(self, obj, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(obj).encode())
        if status >= 400:
            _log(f"API ERROR {status}: {obj.get('error', 'unknown')}")

    def log_message(self, fmt, *args):
        _log(f"HTTP: {fmt % args if args else fmt}")


def start_server():
    _log("Server thread starting (ThreadingHTTPServer)...")
    http.server.ThreadingHTTPServer.allow_reuse_address = True
    http.server.ThreadingHTTPServer.request_queue_size = 64
    try:
        with http.server.ThreadingHTTPServer(("", PORT), ApiHandler) as httpd:
            _log(f"Server listening on port {PORT}")
            httpd.serve_forever()
    except OSError as e:
        _log(f"Server notice: Port {PORT} sudah aktif atau sedang digunakan ({e}). Menggunakan server yang ada.")


_storage_lock_fd = None


def _get_safe_webview_storage():
    """Mendapatkan direktori penyimpanan WebView2 yang aman dan bebas benturan multi-instance."""
    global _storage_lock_fd
    base_storage = os.path.join(APP_DATA_DIR, "webview_storage")
    os.makedirs(base_storage, exist_ok=True)
    
    # Pembersihan direktori storage lama dari proses yang sudah mati
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        for item in os.listdir(APP_DATA_DIR):
            if item.startswith("webview_storage_") and item != "webview_storage":
                pid_str = item.replace("webview_storage_", "")
                if pid_str.isdigit():
                    handle = kernel32.OpenProcess(0x1000, False, int(pid_str))
                    if handle:
                        kernel32.CloseHandle(handle)
                    else:
                        shutil.rmtree(os.path.join(APP_DATA_DIR, item), ignore_errors=True)
    except Exception:
        pass

    # Cek apakah base_storage dapat dikunci oleh proses ini
    try:
        import msvcrt
        lock_marker = os.path.join(base_storage, ".instance_lock")
        fd = os.open(lock_marker, os.O_CREAT | os.O_RDWR)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        _storage_lock_fd = fd
        _log(f"Using primary webview_storage: {base_storage}")
        return base_storage
    except (IOError, OSError, PermissionError) as e:
        # Jika instance lain sedang berjalan, gunakan storage terisolasi per-PID agar tidak crash 0x800700AA
        fallback_storage = os.path.join(APP_DATA_DIR, f"webview_storage_{os.getpid()}")
        os.makedirs(fallback_storage, exist_ok=True)
        _log(f"Primary webview_storage in use ({e}). Using isolated fallback: {fallback_storage}")
        return fallback_storage


def main():
    import multiprocessing
    multiprocessing.freeze_support()

    # ── CLI Script Dispatcher (Subprocess runner untuk PyInstaller frozen binary) ──
    if len(sys.argv) > 1:
        first_arg = sys.argv[1]
        target_script = None
        if first_arg.endswith(".py"):
            target_script = first_arg
            sys.argv = sys.argv[1:]
        elif first_arg in ("--run-script", "-s") and len(sys.argv) > 2:
            target_script = sys.argv[2]
            sys.argv = [sys.argv[0]] + sys.argv[3:]

        if target_script:
            if not os.path.isabs(target_script):
                candidate = os.path.join(ENGINE_DIR, target_script)
                if os.path.isfile(candidate):
                    target_script = candidate
            elif not os.path.isfile(target_script):
                candidate = os.path.join(ENGINE_DIR, os.path.basename(target_script))
                if os.path.isfile(candidate):
                    target_script = candidate

            if os.path.isfile(target_script):
                import runpy
                if ENGINE_DIR not in sys.path:
                    sys.path.insert(0, ENGINE_DIR)
                try:
                    runpy.run_path(target_script, run_name="__main__")
                except SystemExit as se:
                    sys.exit(se.code)
                except Exception as e:
                    print(f"Error running script {target_script}: {e}", file=sys.stderr)
                    sys.exit(1)
                sys.exit(0)

    _log("=== Sintelis Utility START ===")
    _log(f"Python: {sys.version}")
    _log(f"Tesseract: {TESSERACT_CMD} exists={os.path.exists(TESSERACT_CMD)}")
    _log(f"Poppler: {POPPLER_DIR} exists={os.path.exists(POPPLER_DIR)}")
    _init_persistent_storage()
    # Pre-warm AI Worker (LaMa on GPU VRAM + PaddleOCR in RAM) di latar belakang
    threading.Thread(target=_start_timemark_resident_daemon, daemon=True).start()
    
    if not os.path.isdir(DIST_DIR):
        msg = f"Build not found at {DIST_DIR}"
        _log(f"FATAL: {msg}")
        print(f"ERROR: {msg}")
        print("Run 'npm run build' in web-app/ first.")
        sys.exit(1)

    if "--server-only" in sys.argv or os.environ.get("SERVER_ONLY") == "1":
        _log("Running in SERVER-ONLY mode (serving at http://localhost:18725)...")
        print(f"[OK] Server running in background at http://localhost:{PORT}")
        start_server()
        return

    threading.Thread(target=start_server, daemon=True).start()
    _log(f"Server started at http://localhost:{PORT}")
    print(f"[OK] Server running at http://localhost:{PORT}")
    print("[OK] Opening desktop window...")

    app_v = getattr(updater_engine, "APP_VERSION", "2.0")
    webview.create_window(
        f"Sintelis Utility 2.0 (v{app_v})",
        f"http://localhost:{PORT}",
        width=1400,
        height=900,
        resizable=True,
        min_size=(1000, 600),
    )
    _log("Window created, binding events...")
    win = webview.windows[0]
    win.events.minimized += on_minimized
    win.events.restored += on_restored

    def _on_loaded_bind_drop():
        try:
            # Jangan bind DOMEventHandler untuk drop: pywebview menserialisasi
            # dataTransfer.files (termasuk metadata penuh) sebelum callback.
            _log("[DND] Desktop memakai native file picker; DOM drop bridge dinonaktifkan untuk mencegah serialisasi file event.")
        except Exception as ex:
            _log(f"Native drop bind skipped: {ex}")

    win.events.loaded += _on_loaded_bind_drop
    _log("Events bound. Starting webview...")
    webview_storage = _get_safe_webview_storage()
    try:
        webview.start(private_mode=False, storage_path=webview_storage)
    except Exception as e:
        _log(f"FATAL CRASH: {e}")
        import traceback
        _log(traceback.format_exc())
        print(f"CRASH: {e}")
    finally:
        _cleanup_on_exit()
        global _storage_lock_fd
        if _storage_lock_fd is not None:
            try:
                import msvcrt
                msvcrt.locking(_storage_lock_fd, msvcrt.LK_UNLCK, 1)
                os.close(_storage_lock_fd)
            except Exception:
                pass
            _storage_lock_fd = None
    _log("=== Sintelis Utility END ===")
    print("[OK] Window closed.")


if __name__ == "__main__":
    if "--self-check-local-pdf-guard" in sys.argv:
        _self_check_local_pdf_guard()
        print("local PDF guard self-check passed")
        raise SystemExit(0)
    main()
