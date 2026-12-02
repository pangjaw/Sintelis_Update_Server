import sys, json, os, re
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
import cv2

# ponytail: minimal PaddleOCR 2.9.1 bridge
_ocr = None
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


def _split_glued(text):
    return _GLUED_RE.sub(' ', text)


def _detect_region(img, ocr, y_offset=0, full_h=None, full_w=None):
    """Deteksi kandidat Timemark pada satu region. `y_offset` = posisi region di gambar penuh."""
    h, w = img.shape[:2]
    full_h = full_h or h
    full_w = full_w or w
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

    candidates = []
    for item in parsed_lines:
        clean_txt = item["text"]
        ntxt = _split_glued(clean_txt)
        if DATE_RE.search(ntxt) and not SKIP_RE.search(ntxt) and '°' not in clean_txt and not re.search(r'^\s*[-+]?\d{1,3}\.\d+', clean_txt):
            # Cari segmen lain di baris horizontal yang sama (misal "senin:" di sebelah kiri tanggal)
            # ponytail: proportional thresholds — h*0.004..h*0.06 height, h*0.02 merge, w*0.006 min width
            same_row = [
                other for other in parsed_lines
                if abs(other["y_mid"] - item["y_mid"]) <= full_h * 0.02 and not SKIP_RE.search(_split_glued(other["text"])) and not re.search(r'^\s*[-+]?\d{1,3}\.\d+', other["text"])
            ]
            min_x = min(other["x1"] for other in same_row)
            min_y = min(other["y1"] for other in same_row)
            max_x = max(other["x2"] for other in same_row)
            max_y = max(other["y2"] for other in same_row)

            x1 = max(0, int(min_x))
            y1 = max(0, int(min_y))
            x2 = min(full_w, int(max_x))
            y2 = min(full_h, int(max_y))
            if (x2 - x1) >= full_w * 0.006 and full_h * 0.004 <= (y2 - y1) <= full_h * 0.06:
                merged_text = " ".join([other["text"] for other in sorted(same_row, key=lambda o: o["x1"])])
                norm_text = _split_glued(merged_text)

                # Tanggal tidak lengkap (tanpa tahun/jam) biasanya karena logo menutup baris.
                # Lebarkan area hapus agar sisa digit tahun ikut terhapus. Batas keras tetap jauh
                # di bawah _box_exceeds_guard() (0.18h tinggi, 6% luas).
                if not YEAR_RE.search(norm_text) and not TIME_RE.search(norm_text):
                    x2 = min(full_w, max(x2, x1 + int(round(full_w * 0.30))))
                    y2 = min(full_h, max(y2, y1 + int(round(full_h * 0.045))))

                # Hitung skor kualitas kecocokan tanggal Timemark
                score = 0
                if DAY_RE.search(norm_text): score += 6
                if MONTH_RE.search(norm_text): score += 6
                if YEAR_RE.search(norm_text): score += 6
                if TIME_RE.search(norm_text): score += 1
                # Posisi tipikal watermark Timemark: sisi kiri (x < 0.4*w) dan bagian bawah (y > 0.4*h)
                if x1 < full_w * 0.4: score += 3
                if y1 > full_h * 0.4: score += 3

                candidates.append({
                    "ok": True,
                    "box": [x1, y1, x2, y2],
                    "text": merged_text,
                    "conf": item["conf"],
                    "score": score
                })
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
