import os
import sys
import json
import time
import shutil
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

# Pastikan OpenMP tidak spin-waiting menghabiskan CPU 100% pada idle
os.environ["OMP_WAIT_POLICY"] = "PASSIVE"
os.environ["KMP_BLOCKTIME"] = "0"
os.environ["OMP_NUM_THREADS"] = "1"
# MKL_NUM_THREADS sengaja dibiarkan bebas (bukan 1) agar MKLDNN PaddleOCR bisa
# memakai cpu_threads=4; OMP_NUM_THREADS=1 tetap mencegah spin-wait saat idle.
os.environ.setdefault("MKL_NUM_THREADS", "4")

# Pastikan implementasi protobuf aman untuk PaddleOCR
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
os.environ["PYTHONUNBUFFERED"] = "1"

# Setup sys.path agar timemark_engine dapat diakses
CURRENT_DIR = Path(__file__).resolve().parent
WEB_APP_DIR = CURRENT_DIR.parent
if str(WEB_APP_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_APP_DIR))

# Pastikan model di-cache ke Drive C: (SSD) untuk kecepatan baca instan
def ensure_ssd_model_cache():
    local_appdata = os.environ.get("LOCALAPPDATA")
    if not local_appdata:
        return None
    ssd_dir = Path(local_appdata) / "Sintelis" / "models"
    ssd_dir.mkdir(parents=True, exist_ok=True)
    ssd_model = ssd_dir / "lama_fp32.onnx"
    
    src_model = CURRENT_DIR / "models" / "lama_fp32.onnx"
    if src_model.exists():
        if not ssd_model.exists() or ssd_model.stat().st_size != src_model.stat().st_size:
            try:
                print(f"[Resident Service] Menyalin model LaMa ke SSD ({ssd_model})...", flush=True)
                shutil.copy2(str(src_model), str(ssd_model))
            except Exception as e:
                print(f"[Resident Service] Gagal menyalin model ke SSD: {e}", flush=True)
                return str(src_model)
        return str(ssd_model)
    return str(src_model) if src_model.exists() else None

from timemark_engine.paddle_worker import detect as paddle_detect, get_ocr
from timemark_engine.edit_timemark_ide1 import get_lama_session, process_image, register_in_process_ocr

# Kesiapan warm-up. Server di-bind lebih dulu; endpoint inference membalas
# 503 warming_up sampai model siap (client akan retry).
_READY = threading.Event()
# Lock dipisah: OCR (CPU) dan LaMa (GPU) tidak saling memblokir.
_OCR_LOCK = threading.RLock()
_LAMA_LOCK = threading.RLock()
_META_LOCK = threading.RLock()
lama_sess = None
# Port aktual hasil bind (dipakai saat endpoint file dipublikasikan).
_ACTIVE_PORT = None
# Bukti backend yang benar-benar dipakai. Diisi dari sesi ONNX + warm inference,
# BUKAN dari daftar provider paket (yang hanya berarti "terpasang").
_BACKEND = {
    "phase": "warming_up",  # warming_up | cuda | cpu | unavailable
    "providers": [],        # hasil session.get_providers()
    "cuda_in_session": False,
    "warm_inference_ok": False,
    "warm_seconds": None,
    "error": None,
}


def _locked_detect(img, arr=None):
    """OCR selalu serial (Paddle bukan thread-safe), tetapi tidak memblokir LaMa GPU."""
    with _OCR_LOCK:
        return paddle_detect(arr if arr is not None else img)


# Daftarkan fungsi OCR langsung in-memory agar process_image tidak perlu query HTTP ke dirinya sendiri
register_in_process_ocr(_locked_detect)


def _warmup():
    """Warm-up model di background supaya port 58253 bisa di-bind segera."""
    global lama_sess
    print("[Resident Service] Memulai pre-warming worker...", flush=True)
    ensure_ssd_model_cache()

    # Warm-up LaMa Session. Provider yang dipakai diambil dari sesi, bukan dari paket.
    t0 = time.perf_counter()
    try:
        lama_sess = get_lama_session()
    except Exception as e:
        _BACKEND["error"] = f"session gagal dimuat: {e}"
        print(f"[Resident Service] LaMa Session gagal dimuat: {e}", flush=True)
    t1 = time.perf_counter()
    if lama_sess:
        try:
            _BACKEND["providers"] = list(lama_sess.get_providers())
        except Exception as e:
            _BACKEND["error"] = f"get_providers gagal: {e}"
        _BACKEND["cuda_in_session"] = "CUDAExecutionProvider" in _BACKEND["providers"]
        print(f"[Resident Service] Sesi LaMa aktif | providers={_BACKEND['providers'] or 'tidak ada'} "
              f"| CUDA={_BACKEND['cuda_in_session']} ({t1 - t0:.2f} detik)", flush=True)
    else:
        _BACKEND["error"] = _BACKEND["error"] or "session LaMa tidak tersedia"
        print(f"[Resident Service] Sesi LaMa tidak tersedia ({t1 - t0:.2f} detik)", flush=True)

    # Warm-up PaddleOCR di RAM
    t0 = time.perf_counter()
    try:
        get_ocr()
    except Exception as e:
        print(f"[Resident Service] PaddleOCR gagal dimuat: {e}", flush=True)
    t1 = time.perf_counter()
    print(f"[Resident Service] PaddleOCR engine siap di RAM ({t1 - t0:.2f} detik)", flush=True)

    # Warm inference LaMa: memindahkan autotune kernel ke saat app dibuka, bukan ke foto pertama.
    # Hasilnya dipakai sebagai bukti backend siap (bukan sekadar paket terpasang).
    try:
        import numpy as _np
        from timemark_engine.edit_timemark_ide1 import lama_inpaint, _standard_date_box
        _warm_img = _np.zeros((300, 300, 3), dtype=_np.uint8)
        t0 = time.perf_counter()
        with _LAMA_LOCK:
            _warm_result = lama_inpaint(_warm_img, _standard_date_box(300, 300))
        t1 = time.perf_counter()
        _BACKEND["warm_seconds"] = round(t1 - t0, 3)
        _BACKEND["warm_inference_ok"] = _warm_result is not None
        state = "berhasil" if _warm_result is not None else "gagal"
        if _warm_result is None:
            _BACKEND["error"] = _BACKEND["error"] or "warm inference mengembalikan None"
        print(f"[Resident Service] LaMa warm inference {state} ({t1 - t0:.2f} detik)", flush=True)
    except Exception as _e:
        _BACKEND["error"] = f"warm inference dilewati: {_e}"
        print(f"[Resident Service] LaMa warm inference dilewati: {_e}", flush=True)

    if not lama_sess or not _BACKEND["warm_inference_ok"]:
        _BACKEND["phase"] = "unavailable"
    else:
        _BACKEND["phase"] = "cuda" if _BACKEND["cuda_in_session"] else "cpu"
    _READY.set()
    print(f"[Resident Service] Warm-up selesai | backend={_BACKEND['phase']} "
          f"| providers={_BACKEND['providers'] or 'tidak ada'}", flush=True)


class ResidentRequestHandler(BaseHTTPRequestHandler):
    # HTTP/1.1 + Content-Length (sudah dikirim) -> koneksi keep-alive, hemat handshake.
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        # Hindari spam stdout untuk request reguler
        pass

    def _json(self, data, status=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _not_ready(self):
        self._json({"ok": False, "error": "warming_up", "status": "warming_up",
                    "phase": "warming_up"}, 503)

    def do_GET(self):
        if self.path == "/health":
            ready = _READY.is_set()
            phase = _BACKEND["phase"] if ready else "warming_up"
            self._json({
                "ok": True,
                "status": "ready" if ready else "warming_up",
                "phase": phase,
                "backend": phase,
                "usable": ready and phase in ("cuda", "cpu"),
                "ready": ready,
                # Provider dari sesi nyata; kosong bila sesi gagal dibuat.
                "providers": list(_BACKEND["providers"]),
                "cuda_in_session": bool(_BACKEND["cuda_in_session"]),
                "warm_inference_ok": bool(_BACKEND["warm_inference_ok"]),
                "warm_seconds": _BACKEND["warm_seconds"],
                "error": _BACKEND["error"],
                "pid": os.getpid(),
                "port": _ACTIVE_PORT,
            })
        else:
            self._json({"ok": False, "error": "not_found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw_body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            payload = {}

        if self.path == "/ocr":
            # Endpoint deteksi OCR kilat (in-memory ~0.14 detik)
            if not _READY.is_set():
                self._not_ready()
                return
            img_path = payload.get("image_path", "")
            if not img_path or not os.path.exists(img_path):
                self._json({"ok": False, "error": "file_not_found"}, 400)
                return
            t0 = time.perf_counter()
            res = _locked_detect(img_path)
            dt = time.perf_counter() - t0
            res["duration_sec"] = round(dt, 4)
            self._json(res)

        elif self.path in ("/process_image", "/process_archive_image"):
            # Endpoint proses foto lengkap (LaMa GPU inpainting + in-memory OCR ~1.0 detik)
            if not _READY.is_set():
                self._not_ready()
                return
            img_path = payload.get("image_path", "")
            out_path = payload.get("output_path", "")
            date_text = payload.get("timemark_text", "") or payload.get("date", "")
            y_override = payload.get("y_override")
            x_override = payload.get("x_override")
            detector = payload.get("detector", "paddle_ocr")
            ignore_manual = payload.get("ignore_manual", False)
            consensus_gy1 = payload.get("consensus_gy1")
            is_collage = payload.get("is_collage", False)
            precomputed_box = payload.get("precomputed_box")
            precomputed_stage = payload.get("precomputed_stage")
            precomputed_full_box = payload.get("precomputed_full_box")
            erase_behind_box = bool(payload.get("erase_behind_box", False))
            bake_stamp = bool(payload.get("bake_stamp", False))

            if not img_path or not os.path.exists(img_path):
                self._json({"ok": False, "error": f"input file tidak ditemukan: {img_path}"}, 400)
                return
            if not out_path:
                self._json({"ok": False, "error": "output_path wajib diisi"}, 400)
                return

            try:
                t0 = time.perf_counter()
                # Tidak mengunci seluruh proses: OCR pakai _OCR_LOCK, LaMa pakai
                # _LAMA_EXEC_LOCK (di edit_timemark_ide1) sehingga 2 foto bisa
                # tumpang tindih I/O + inference tanpa merusak sesi ONNX.
                st = process_image(
                    image_path=Path(img_path),
                    output_path=Path(out_path),
                    timemark_text=date_text,
                    y_override=y_override,
                    x_override=x_override,
                    detector=detector,
                    ignore_manual=ignore_manual,
                    consensus_gy1=consensus_gy1,
                    is_collage=is_collage,
                    erase_behind_box=erase_behind_box,
                    precomputed_box=precomputed_box,
                    precomputed_stage=precomputed_stage,
                    precomputed_full_box=precomputed_full_box,
                    bake_stamp=bake_stamp,
                    archive=self.path == "/process_archive_image",
                )
                dt = time.perf_counter() - t0
                self._json({
                    "ok": True,
                    "stage": st,
                    "output_path": out_path,
                    "duration_sec": round(dt, 4)
                })
            except Exception as e:
                self._json({"ok": False, "error": str(e)}, 500)

        elif self.path == "/shutdown":
            self._json({"ok": True, "message": "shutting down"})
            def _stop():
                time.sleep(0.5)
                self.server.shutdown()
            import threading
            threading.Thread(target=_stop, daemon=True).start()

        else:
            self._json({"ok": False, "error": "not_found"}, 404)


def run_service(port=58253, endpoint_file=None):
    """Bind loopback (port 0 = pilih port bebas) lalu publikasikan port aktual.

    Endpoint file ditulis atomik SEBELUM warm-up supaya desktop tidak perlu menebak
    port dan tidak pernah menyentuh 58253 (rentang port ter-reservasi Windows).
    """
    global _ACTIVE_PORT
    server = ThreadingHTTPServer(("127.0.0.1", port), ResidentRequestHandler)
    _ACTIVE_PORT = server.server_address[1]
    if endpoint_file:
        try:
            tmp_path = f"{endpoint_file}.tmp.{os.getpid()}"
            with open(tmp_path, "w", encoding="ascii") as fh:
                fh.write(str(_ACTIVE_PORT))
            os.replace(tmp_path, endpoint_file)
            print(f"[Resident Service] Endpoint dipublikasikan: {endpoint_file} -> {_ACTIVE_PORT}", flush=True)
        except Exception as e:
            print(f"[Resident Service] Gagal menulis endpoint file: {e}", flush=True)
    print(f"[Resident Service] Server berjalan di http://127.0.0.1:{_ACTIVE_PORT} (warm-up background)", flush=True)
    threading.Thread(target=_warmup, name="warmup", daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if endpoint_file:
            try:
                with open(endpoint_file, "r", encoding="ascii") as fh:
                    if fh.read().strip() == str(_ACTIVE_PORT):
                        os.remove(endpoint_file)
            except Exception:
                pass
        print("[Resident Service] Server dihentikan.", flush=True)


if __name__ == "__main__":
    port = 58253
    endpoint_file = None
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2]:
        endpoint_file = sys.argv[2]
    run_service(port, endpoint_file)
