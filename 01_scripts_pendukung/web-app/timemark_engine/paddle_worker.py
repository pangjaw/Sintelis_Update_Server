import sys, json, os, re
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
import cv2

# ponytail: minimal PaddleOCR 2.9.1 bridge
_ocr = None

def get_ocr():
    global _ocr
    if _ocr is None:
        from paddleocr import PaddleOCR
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

def detect(img_path):
    if not os.path.exists(img_path):
        return {"ok": False, "error": "file_not_found"}
    img = cv2.imread(img_path)
    if img is None:
        return {"ok": False, "error": "cannot_read_image"}
    h, w = img.shape[:2]
    scale = 4.0 if max(w, h) <= 400 else (2.0 if max(w, h) <= 800 else 1.0)
    proc_img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_LANCZOS4) if scale > 1.0 else img

    ocr = get_ocr()
    res = ocr.ocr(proc_img, cls=False)
    if res and res[0]:
        parsed_lines = []
        for line in res[0]:
            pts, (text, conf) = line
            clean_txt = text.strip()
            xs = [p[0] / scale for p in pts]
            ys = [p[1] / scale for p in pts]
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
                    if abs(other["y_mid"] - item["y_mid"]) <= h * 0.02 and not SKIP_RE.search(_split_glued(other["text"])) and not re.search(r'^\s*[-+]?\d{1,3}\.\d+', other["text"])
                ]
                min_x = min(other["x1"] for other in same_row)
                min_y = min(other["y1"] for other in same_row)
                max_x = max(other["x2"] for other in same_row)
                max_y = max(other["y2"] for other in same_row)

                x1 = max(0, int(min_x))
                y1 = max(0, int(min_y))
                x2 = min(w, int(max_x))
                y2 = min(h, int(max_y))
                if (x2 - x1) >= w * 0.006 and h * 0.004 <= (y2 - y1) <= h * 0.06:
                    merged_text = " ".join([other["text"] for other in sorted(same_row, key=lambda o: o["x1"])])
                    norm_text = _split_glued(merged_text)

                    # Tanggal tidak lengkap (tanpa tahun/jam) biasanya karena logo menutup baris.
                    # Lebarkan area hapus agar sisa digit tahun ikut terhapus. Batas keras tetap jauh
                    # di bawah _box_exceeds_guard() (0.18h tinggi, 6% luas).
                    if not YEAR_RE.search(norm_text) and not TIME_RE.search(norm_text):
                        x2 = min(w, max(x2, x1 + int(round(w * 0.30))))
                        y2 = min(h, max(y2, y1 + int(round(h * 0.045))))

                    # Hitung skor kualitas kecocokan tanggal Timemark
                    score = 0
                    if DAY_RE.search(norm_text): score += 6
                    if MONTH_RE.search(norm_text): score += 6
                    if YEAR_RE.search(norm_text): score += 6
                    if TIME_RE.search(norm_text): score += 1
                    # Posisi tipikal watermark Timemark: sisi kiri (x < 0.4*w) dan bagian bawah (y > 0.4*h)
                    if x1 < w * 0.4: score += 3
                    if y1 > h * 0.4: score += 3

                    candidates.append({
                        "ok": True,
                        "box": [x1, y1, x2, y2],
                        "text": merged_text,
                        "conf": item["conf"],
                        "score": score
                    })

        if candidates:
            # Prioritaskan kandidat dengan kelengkapan tanggal (hari/bulan/tahun) dan posisi watermark
            candidates.sort(key=lambda c: (c["score"], c["conf"]), reverse=True)
            best = candidates[0]

            # ── Full Watermark Block Detection (Tanggal + Alamat + Koordinat + Logo) ──
            # ponytail: hasil ini BELUM dipakai sebagai area inpainting. Penghapusan blok lengkap
            # baru boleh aktif setelah aplikasi bisa menstempel ulang alamat/koordinat/Kode Foto.
            # Kumpulkan seluruh teks di bawah baris tanggal yang merupakan bagian blok watermark
            bx1, by1, bx2, by2 = best["box"]
            block_lines = [
                l for l in parsed_lines
                if l["y1"] >= (by1 - h * 0.02) and l["y2"] <= h and l["x1"] <= max(bx2, w * 0.5)
            ]
            if block_lines:
                full_x1 = max(0, int(min(min(l["x1"] for l in block_lines), bx1)))
                full_y1 = max(0, int(min(min(l["y1"] for l in block_lines), by1)))
                full_x2 = min(w, int(max(max(l["x2"] for l in block_lines), bx2)))
                full_y2 = min(h, int(max(max(l["y2"] for l in block_lines), by2)))
                full_box = [full_x1, full_y1, full_x2, full_y2]
            else:
                full_box = [bx1, by1, bx2, by2]

            return {
                "ok": True,
                "box": best["box"],
                "full_box": full_box,
                "text": best["text"],
                "conf": best["conf"]
            }
    return {"ok": False, "box": None, "error": "date_not_found"}

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "missing_path"}))
        sys.exit(1)
    print(json.dumps(detect(sys.argv[1])))
