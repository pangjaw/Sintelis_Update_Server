import sys, json, os, re
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
import cv2

# ponytail: minimal PaddleOCR 2.9.1 bridge
_ocr = None
_ocr_sharp = None
_OCR_BACKEND = {"name": "", "reason": ""}


def _setup_cuda_dlls():
    """Daftarkan DLL CUDA/cuDNN dari paket pip `nvidia-*` ke search path Windows."""
    if sys.platform != "win32":
        return
    try:
        import site
        base_sites = list(site.getsitepackages())
        user_site = getattr(site, "getusersitepackages", lambda: "")()
        if user_site:
            base_sites.append(user_site)
        for sp in base_sites:
            nvidia_dir = os.path.join(sp, "nvidia")
            if not os.path.isdir(nvidia_dir):
                continue
            for entry in os.listdir(nvidia_dir):
                bin_dir = os.path.join(nvidia_dir, entry, "bin")
                if not os.path.isdir(bin_dir):
                    continue
                try:
                    os.add_dll_directory(bin_dir)
                except Exception:
                    pass
                if bin_dir not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
    except Exception:
        pass


def _onnx_model_paths():
    """Path model ONNX OCR di SSD C: (dibuat oleh utilitas Task 1)."""
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Sintelis", "models", "ocr")
    return (os.path.join(base, "en_PP-OCRv3_det.onnx"),
            os.path.join(base, "latin_PP-OCRv3_rec.onnx"))


def _cuda_available():
    try:
        import onnxruntime as ort
        return "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def _session_on_cuda(ocr):
    """True bila sesi ONNX PaddleOCR benar-benar memakai CUDAExecutionProvider."""
    try:
        for attr in ("text_detector", "text_recognizer"):
            obj = getattr(ocr, attr, None)
            pred = getattr(obj, "predictor", None)
            sess = getattr(pred, "session", None) if pred is not None else None
            if sess is None:
                continue
            if "CUDAExecutionProvider" not in sess.get_providers():
                return False
        return True
    except Exception:
        return False


def get_ocr():
    """PaddleOCR: coba GPU ONNX dulu (det+rec .onnx di SSD), fallback CPU MKLDNN.

    Akurasi dijaga: pre/post-processing tetap milik PaddleOCR 2.9.1, sehingga
    skala 4x/2x/1x + INTER_LANCZOS4 dan ROI separuh bawah tidak berubah.
    """
    global _ocr
    if _ocr is not None:
        return _ocr

    from paddleocr import PaddleOCR
    det_onnx, rec_onnx = _onnx_model_paths()

    # Mode backend bisa dipaksa lewat env: "gpu" | "cpu" (default: auto).
    forced = (os.environ.get("SINTELIS_OCR_BACKEND", "") or "").strip().lower()
    if forced == "cpu":
        det_onnx = rec_onnx = ""

    if os.path.isfile(det_onnx) and os.path.isfile(rec_onnx):
        _setup_cuda_dlls()
        if _cuda_available():
            try:
                # PaddleOCR 2.9.1 memaksa use_gpu=False lewat check_gpu() karena
                # paddle terpasang versi CPU. Untuk jalur ONNX, bendera itu TIDAK
                # relevan: ORT tetap membuat sesi CUDAExecutionProvider. Tanpa patch
                # ini OCR diam-diam jatuh ke CPU (~4x lebih lambat).
                import paddleocr.paddleocr as _pocr
                if not getattr(_pocr, "_sintelis_gpu_patch", False):
                    _pocr.check_gpu = lambda use_gpu: use_gpu
                    _pocr._sintelis_gpu_patch = True
                _ocr = PaddleOCR(use_angle_cls=False, lang='id', show_log=False,
                                 use_onnx=True, use_gpu=True,
                                 det_model_dir=det_onnx, rec_model_dir=rec_onnx)
                _OCR_BACKEND.update(name="gpu_onnx", reason="cuda" if _session_on_cuda(_ocr) else "cuda_unverified")
                return _ocr
            except Exception as e:
                _OCR_BACKEND.update(name="cpu_mkldnn", reason=f"gpu_onnx_error:{type(e).__name__}")
        else:
            _OCR_BACKEND.update(name="cpu_mkldnn", reason="no_cuda")
    else:
        _OCR_BACKEND.update(name="cpu_mkldnn", reason="onnx_missing")

    # Fallback: MKLDNN + 4 thread CPU jauh lebih cepat dari default 1 thread.
    try:
        _ocr = PaddleOCR(use_angle_cls=False, lang='id', show_log=False,
                         enable_mkldnn=True, cpu_threads=4)
    except TypeError:
        _ocr = PaddleOCR(use_angle_cls=False, lang='id', show_log=False)
    if not _OCR_BACKEND["name"]:
        _OCR_BACKEND.update(name="cpu_mkldnn", reason="default")
    return _ocr


def ocr_backend():
    """Info backend aktif untuk log/health (gpu_onnx / cpu_mkldnn)."""
    get_ocr()
    return dict(_OCR_BACKEND)


def get_ocr_sharp():
    """Instance PaddleOCR tajam (threshold lebih rendah) — hanya dimuat jika Pass 1 gagal."""
    global _ocr_sharp
    if _ocr_sharp is not None:
        return _ocr_sharp
    from paddleocr import PaddleOCR
    det_onnx, rec_onnx = _onnx_model_paths()
    forced = (os.environ.get("SINTELIS_OCR_BACKEND", "") or "").strip().lower()
    if forced != "cpu" and os.path.isfile(det_onnx) and os.path.isfile(rec_onnx):
        _setup_cuda_dlls()
        if _cuda_available():
            try:
                import paddleocr.paddleocr as _pocr
                if not getattr(_pocr, "_sintelis_gpu_patch", False):
                    _pocr.check_gpu = lambda use_gpu: use_gpu
                    _pocr._sintelis_gpu_patch = True
                _ocr_sharp = PaddleOCR(
                    use_angle_cls=False, lang='id', show_log=False,
                    use_onnx=True, use_gpu=True,
                    det_model_dir=det_onnx, rec_model_dir=rec_onnx,
                    det_db_thresh=0.15, det_db_box_thresh=0.25,
                    det_db_unclip_ratio=1.8, rec_thresh=0.25,
                )
                return _ocr_sharp
            except Exception:
                pass
    try:
        _ocr_sharp = PaddleOCR(
            use_angle_cls=False, lang='id', show_log=False,
            enable_mkldnn=True, cpu_threads=4,
            det_db_thresh=0.15, det_db_box_thresh=0.25,
            det_db_unclip_ratio=1.8, rec_thresh=0.25,
        )
    except TypeError:
        _ocr_sharp = get_ocr()
    return _ocr_sharp

MONTH_NAMES = r'(?:jan(?:uari)?|feb(?:ruari)?|mar(?:et)?|apr(?:il)?|mei|jun(?:i)?|jul(?:i)?|agu(?:stus)?|sep(?:tember)?|okt(?:ober)?|nov(?:ember)?|des(?:ember)?)'
DAY_NAMES = r'(?:senin|selasa|rabu|kamis|jumat|sabtu|minggu|sen|sel|rab|kam|jum|sab|min)'

YEAR_RE = re.compile(r'202[0-9]')
MONTH_RE = re.compile(rf'\b{MONTH_NAMES}\b', re.IGNORECASE)
DAY_RE = re.compile(rf'\b{DAY_NAMES}\b', re.IGNORECASE)
TIME_RE = re.compile(r'\b\d{1,2}[:.]\d{2}\b')

DATE_RE = re.compile(
    rf'(?:202[0-9]|\b{MONTH_NAMES}\b|\b{DAY_NAMES}\b|\b\d{{1,2}}[:.]\d{{2}}\b|\b\d{{1,2}}[-/]\d{{1,2}}[-/]\d{{2,4}}\b)',
    re.IGNORECASE
)

SKIP_RE = re.compile(
    r'(?:timemark|magicstudio|camera|timestamp|watermark|jln?\.?|stasiun|toko|kec\.?|kel\.?|kab\.?|prov\.?|kota|\bkode\b|\bkoordinat\b|\brt\b|\brw\b)',
    re.IGNORECASE
)

# OCR kadang menempelkan hari+bulan+tahun jadi satu token ("MingguJun2"), sehingga `\b` pada
# DAY_RE/MONTH_RE/DATE_RE gagal. Sisipkan spasi di batas huruf->angka dan huruf kecil->huruf besar
# HANYA untuk pengujian regex; teks asli tetap dipakai untuk pelaporan.
_GLUED_RE = re.compile(r'(?<=[A-Za-z])(?=\d)|(?<=[a-z])(?=[A-Z])')
DAY_PREFIX_RE = re.compile(r'(?:^|\b)(?:senin|selasa|rabu|kamis|jumat|sabtu|minggu)', re.IGNORECASE)
ADDR_ANCHOR_RE = re.compile(
    r'(?:kecamatan|kec\.?|kota|kabupaten|kab\.?|paledang|ciadeg|cimahpar|cijeruk|'
    r'jawa\s*barat|bogor|stasiun|jalan|jln?\.?|rt\.?|rw\.?)',
    re.IGNORECASE)

# GPS/koordinat selalu punya >= 4 angka desimal ("-6.5971,106.8060"). Ambang lama
# (\d{1,3}\.\d+) menolak tanggal valid yang terbaca "12.2025AM".
_GPS_RE = re.compile(r'^\s*[-+]?\d{1,3}\.\d{4,}')
_AMPM_RE = re.compile(r'\b(?:am|pm|a\.m|p\.m)\b', re.IGNORECASE)


def _is_gps_like(text: str) -> bool:
    """True hanya bila teks benar-benar koordinat GPS, bukan tanggal/angka tahun.

    `12.2025AM` (bulan.tahun + AM) LOLOS karena mengandung "AM" dan komponen
    tahun, sementara `-6.5971234` tetap ditolak.
    """
    if not _GPS_RE.search(text):
        return False
    if YEAR_RE.search(text) or _AMPM_RE.search(text):
        return False
    return True


def _split_glued(text):
    return _GLUED_RE.sub(' ', text)


def _build_white_boost_roi(roi, full_w: int, full_h: int):
    """Isolasi teks putih netral pada ROI lalu upscale untuk Pass 2 tajam."""
    import numpy as np
    s_scale = 6.0 if max(full_w, full_h) <= 400 else (3.0 if max(full_w, full_h) <= 800 else 1.5)
    up = cv2.resize(roi, (int(roi.shape[1] * s_scale), int(roi.shape[0] * s_scale)), interpolation=cv2.INTER_LANCZOS4)
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    sat = cv2.resize(hsv[:, :, 1], (up.shape[1], up.shape[0]), interpolation=cv2.INTER_LINEAR)
    gray = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY)
    white_score = np.clip((gray.astype(np.float32) - 145.0) * 2.4 - sat.astype(np.float32) * 0.6, 0, 255).astype(np.uint8)
    return cv2.cvtColor(white_score, cv2.COLOR_GRAY2BGR), s_scale


def _detect_region(img, ocr, y_offset=0, full_h=None, full_w=None, fixed_scale=None, sharp_mode=False):
    """Deteksi kandidat Timemark pada satu region. `y_offset` = posisi region di gambar penuh."""
    h, w = img.shape[:2]
    full_h = full_h or h
    full_w = full_w or w
    if fixed_scale is not None:
        scale = fixed_scale
        proc_img = img
    else:
        # Skala asli dipertahankan: 4x LANCZOS4 wajib untuk foto kecil (ZP 10A BTT-BOP).
        scale = 4.0 if max(w, h) <= 400 else (2.0 if max(w, h) <= 800 else 1.0)
        proc_img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_LANCZOS4) if scale > 1.0 else img

    res = ocr.ocr(proc_img, cls=False)
    if not res or not res[0]:
        return []

    parsed_lines = []
    for line in res[0]:
        pts, (text, conf) = line
        clean_txt = text.strip()
        xs = [p[0] / scale for p in pts]
        ys = [p[1] / scale + y_offset for p in pts]
        parsed_lines.append({
            "x1": min(xs), "y1": min(ys),
            "x2": max(xs), "y2": max(ys),
            "y_mid": (min(ys) + max(ys)) / 2.0,
            "text": clean_txt,
            "conf": float(conf)
        })

    def _build_candidate(item):
        _item_h = item["y2"] - item["y1"]
        same_row = [
            other for other in parsed_lines
            if abs(other["y_mid"] - item["y_mid"]) <= full_h * 0.02
            # Label aset di kanan (mis. "W41" setinggi 33 px) dulu ikut terserap ke
            # baris tanggal sehingga box jadi 0.11h dan DITOLAK batas 0.06h.
            and abs((other["y2"] - other["y1"]) - _item_h) <= max(2.0, full_h * 0.02)
            and not SKIP_RE.search(_split_glued(other["text"])) and not _is_gps_like(other["text"])
        ]
        if not same_row:
            return None
        min_x = min(other["x1"] for other in same_row)
        min_y = min(other["y1"] for other in same_row)
        max_x = max(other["x2"] for other in same_row)
        max_y = max(other["y2"] for other in same_row)

        x1 = max(0, int(min_x))
        y1 = max(0, int(min_y))
        x2 = min(full_w, int(max_x))
        y2 = min(full_h, int(max_y))
        if not ((x2 - x1) >= full_w * 0.006 and full_h * 0.004 <= (y2 - y1) <= full_h * 0.06):
            return None
        merged_text = " ".join([other["text"] for other in sorted(same_row, key=lambda o: o["x1"])])
        norm_text = _split_glued(merged_text)
        if not YEAR_RE.search(norm_text) and not TIME_RE.search(norm_text):
            x2 = min(full_w, max(x2, x1 + int(round(full_w * 0.30))))
            y2 = min(full_h, max(y2, y1 + int(round(full_h * 0.045))))
        score = 0
        if DAY_RE.search(norm_text) or (sharp_mode and DAY_PREFIX_RE.search(norm_text)):
            score += 6
        if MONTH_RE.search(norm_text): score += 6
        if YEAR_RE.search(norm_text): score += 6
        if TIME_RE.search(norm_text): score += 1
        if x1 < full_w * 0.4: score += 3
        if y1 > full_h * 0.4: score += 3
        return {
            "ok": True,
            "box": [x1, y1, x2, y2],
            "text": merged_text,
            "conf": item["conf"],
            "score": score,
        }

    candidates = []
    for item in parsed_lines:
        clean_txt = item["text"]
        ntxt = _split_glued(clean_txt)
        is_date_hit = bool(DATE_RE.search(ntxt)) or (
            sharp_mode and item["x1"] < full_w * 0.45 and item["y1"] > full_h * 0.45 and bool(DAY_PREFIX_RE.search(ntxt))
        )
        if is_date_hit and not SKIP_RE.search(ntxt) and '°' not in clean_txt and not _is_gps_like(clean_txt):
            cand = _build_candidate(item)
            if cand:
                candidates.append(cand)

    # Cadangan jangkar blok alamat (khusus Pass 2 tajam): jika baris tanggal rusak parah
    # tetapi berada di atas baris alamat (fragmen hari/bulan/ag/am|pm), atau tepat
    # 0.072h/0.120h di atas alamat — HANYA bila terkonfirmasi >= 2 baris blok
    # Timemark di kiri bawah (pencegah false positive pada plat nomor/papan aset).
    if not candidates and sharp_mode:
        addr_lines = [
            p for p in parsed_lines
            if p["x1"] < full_w * 0.50 and p["y1"] > full_h * 0.55 and ADDR_ANCHOR_RE.search(p["text"])
        ]
        # Minimal 2 elemen blok Timemark di separuh bawah kiri.
        block_lines = [
            p for p in parsed_lines
            if p["x1"] < full_w * 0.50 and p["y1"] > full_h * 0.45
            and not SKIP_RE.search(_split_glued(p["text"])) and not _is_gps_like(p["text"])
        ]
        if addr_lines and len(block_lines) >= 2:
            first_addr_y = min(p["y1"] for p in addr_lines)
            first_addr_y2 = max(p["y2"] for p in addr_lines
                                if re.search(r'kota|kecamatan|kabupaten', p["text"], re.IGNORECASE)) \
                if any(re.search(r'kota|kecamatan|kabupaten', p["text"], re.IGNORECASE) for p in addr_lines) \
                else first_addr_y
            _FRAG_RE = re.compile(rf'(?:{DAY_NAMES}|{MONTH_NAMES}|\bag\b|\b\d{{1,2}}\b|\bam\b|\bpm\b)',
                                   re.IGNORECASE)
            for item in parsed_lines:
                in_band = (first_addr_y - full_h * 0.13) <= item["y1"] <= (first_addr_y - full_h * 0.04)
                at_estimate = (
                    abs(item["y1"] - (first_addr_y - full_h * 0.072)) <= full_h * 0.02
                    or abs(item["y1"] - (first_addr_y2 - full_h * 0.120)) <= full_h * 0.02
                )
                if not (in_band or at_estimate):
                    continue
                clean_txt = item["text"]
                ntxt = _split_glued(clean_txt)
                if SKIP_RE.search(ntxt) or '°' in clean_txt or _is_gps_like(clean_txt):
                    continue
                # Terima bila ada fragmen hari/bulan/AM-PM, atau angka tahun rusak.
                if not (_FRAG_RE.search(ntxt) or re.search(r'(?:202|026|20\d)', clean_txt)):
                    continue
                cand = _build_candidate(item)
                if cand:
                    candidates.append(cand)
    return candidates


def detect(img):
    """Deteksi Timemark. `img` boleh path file atau ndarray BGR (in-memory, tanpa decode ganda).

    ROI separuh bawah dicoba lebih dulu (watermark Timemark selalu di bawah) lalu
    otomatis fallback ke gambar penuh jika tidak ada kandidat.
    """
    if isinstance(img, (str, bytes, os.PathLike)):
        if not os.path.exists(img):
            return {"ok": False, "error": "file_not_found"}
        img = cv2.imread(str(img))
    if img is None:
        return {"ok": False, "error": "cannot_read_image"}

    full_h, full_w = img.shape[:2]
    ocr = get_ocr()

    y0 = int(full_h * 0.45)
    candidates = _detect_region(img[y0:, :], ocr, y_offset=y0, full_h=full_h, full_w=full_w)
    if not candidates:
        # Fallback gambar penuh WAJIB dipertahankan: sebagian foto (mis. sel kolase
        # kecil) hanya terdeteksi bila OCR melihat seluruh konteks gambar.
        candidates = _detect_region(img, ocr, y_offset=0, full_h=full_h, full_w=full_w)
    if not candidates:
        # Pass 2 tajam (White-Boost 6x + threshold rendah) hanya saat Pass 1 gagal.
        # ROI diperluas ke 0.85w agar kata alamat kanan (Paledang, Kabupaten, Kota Bogor)
        # tidak terpotong dan tetap jadi jangkar blok Timemark.
        y0_s = int(full_h * 0.55)
        x1_s = int(full_w * 0.85)
        boost_img, s_scale = _build_white_boost_roi(img[y0_s:, :x1_s], full_w, full_h)
        candidates = _detect_region(
            boost_img, get_ocr_sharp(), y_offset=y0_s, full_h=full_h, full_w=full_w,
            fixed_scale=s_scale, sharp_mode=True
        )

    if candidates:
        # Prioritaskan kandidat dengan kelengkapan tanggal (hari/bulan/tahun) dan posisi watermark
        candidates.sort(key=lambda c: (c["score"], c["conf"]), reverse=True)
        best = candidates[0]

        # Deteksi HANYA baris tanggal. Blok penuh (alamat/koordinat/logo) sengaja
        # tidak dikirim agar tidak pernah dijadikan area inpainting.
        return {
            "ok": True,
            "box": best["box"],
            "full_box": best["box"],
            "text": best["text"],
            "conf": best["conf"]
        }
    return {"ok": False, "box": None, "error": "date_not_found"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "missing_path"}))
        sys.exit(1)
    print(json.dumps(detect(sys.argv[1])))
