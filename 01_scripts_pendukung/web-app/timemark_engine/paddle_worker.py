import sys, json, os, re
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
import cv2

# ponytail: minimal PaddleOCR 2.9.1 bridge
_ocr = None

def get_ocr():
    global _ocr
    if _ocr is None:
        from paddleocr import PaddleOCR
        # MKLDNN + 4 thread CPU jauh lebih cepat dari default 1 thread, tanpa
        # mengubah skala 4x/2x/1x + INTER_LANCZOS4 yang menjaga akurasi.
        try:
            _ocr = PaddleOCR(use_angle_cls=False, lang='id', show_log=False,
                             enable_mkldnn=True, cpu_threads=4)
        except TypeError:
            _ocr = PaddleOCR(use_angle_cls=False, lang='id', show_log=False)
    return _ocr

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
