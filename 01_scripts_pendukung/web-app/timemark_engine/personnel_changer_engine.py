"""
personnel_changer_engine.py — Engine untuk memindai dan mengganti personil & nomor SC pada berkas PDF.

Mendukung:
1. Pemindaian akurat berkas PDF (ekstraksi tanggal & personil saat ini pada Halaman 1).
2. Penerapan personil baru (Nama & No. SC) secara in-place overwrite.
3. Penanganan otomatis tata letak formulir:
   - Tata letak Standar 1-Kolom (Wesel, Sinyal, CTC-CTS, Catu Daya, Pintu Perlintasan, Serat Optik, dll.)
   - Tata letak Siemens 2-Kolom (Axle Counter ZP Siemens, Wesel Siemens)
4. Penataan urutan dinamis baris personil di lembar formulir Halaman 1.
"""

import os
import re
import sys
import shutil
from pathlib import Path
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)
try:
    import pymupdf as fitz
except ImportError:
    import fitz

# Pastikan timemark_engine ada di sys.path
ENGINE_DIR = Path(__file__).resolve().parent
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

try:
    from employee_manager import load_pegawai_config, replace_page1_employee_names, detect_raster_table_lines
except ImportError:
    load_pegawai_config = None
    replace_page1_employee_names = None
    detect_raster_table_lines = None

try:
    from audit_and_correct_personnel import extract_personnel_from_pdf, get_roster_sets
except ImportError:
    extract_personnel_from_pdf = None
    get_roster_sets = None


def _extract_ocr_words(page: fitz.Page) -> list:
    """Fallback OCR word extractor for scanned or Print-to-PDF pages lacking digital text."""
    try:
        import pytesseract
        from PIL import Image

        tesseract_candidates = [
            os.environ.get("TESSERACT_CMD"),
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
        tesseract_bin = next((c for c in tesseract_candidates if c and os.path.isfile(c)), None)
        if not tesseract_bin:
            import shutil
            tesseract_bin = shutil.which("tesseract")
        if tesseract_bin:
            pytesseract.pytesseract.tesseract_cmd = str(tesseract_bin)

        pix = page.get_pixmap(dpi=200)
        scale = 72.0 / 200.0
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        y_top_px = int(160.0 / scale)
        y_bot_px = int(min(300.0, page.rect.height) / scale)
        crop_img = img.crop((0, y_top_px, img.width, y_bot_px))

        data = pytesseract.image_to_data(crop_img, output_type=pytesseract.Output.DICT)
        words = []
        for i in range(len(data["text"])):
            t = data["text"][i].strip()
            if not t:
                continue
            x0 = data["left"][i] * scale
            y0 = 160.0 + data["top"][i] * scale
            x1 = x0 + data["width"][i] * scale
            y1 = y0 + data["height"][i] * scale
            # (x0, y0, x1, y1, word, block_no, line_no, word_no)
            words.append((x0, y0, x1, y1, t, data["block_num"][i], data["line_num"][i], data["word_num"][i]))
        return words
    except Exception:
        return []


def _get_page1_font(doc: fitz.Document = None):
    """Mencari font tebal yang cocok untuk penulisan personil."""
    candidates = [
        getattr(sys, "_MEIPASS", "") and Path(sys._MEIPASS) / "timemark_engine" / "DejaVuSans-Bold.ttf",
        getattr(sys, "_MEIPASS", "") and Path(sys._MEIPASS) / "config" / "DejaVuSans-Bold.ttf",
        getattr(sys, "_MEIPASS", "") and Path(sys._MEIPASS) / "DejaVuSans-Bold.ttf",
        ENGINE_DIR / "DejaVuSans-Bold.ttf",
        ENGINE_DIR / "config" / "DejaVuSans-Bold.ttf",
        ENGINE_DIR.parent / "config" / "DejaVuSans-Bold.ttf",
        Path("config/DejaVuSans-Bold.ttf"),
        Path("timemark_engine/DejaVuSans-Bold.ttf"),
        Path("DejaVuSans-Bold.ttf")
    ]
    font_file = None
    for cand in candidates:
        if cand and Path(cand).is_file():
            font_file = str(Path(cand).resolve())
            break

    if font_file:
        try:
            return "DejaVuSans-Bold", font_file
        except Exception:
            pass
    return "DejaVuSans-Bold", None


def extract_resor_from_pdf(doc: fitz.Document) -> dict:
    """
    Mengekstrak informasi pejabat penyetuju (Kepala UPT Resor) dari dokumen PDF.
    Mengembalikan dict {"nama": "...", "no_sc": "..."}.
    """
    res = {"nama": "-", "no_sc": "-"}
    if len(doc) == 0:
        return res

    p0 = doc[0]
    blocks = p0.get_text("dict").get("blocks", [])
    disetujui_span = None
    for b in blocks:
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                if "disetujui" in s.get("text", "").lower() and s["bbox"][1] < 220:
                    disetujui_span = s
                    break
            if disetujui_span:
                break
        if disetujui_span:
            break

    if disetujui_span:
        y_c = (disetujui_span["bbox"][1] + disetujui_span["bbox"][3]) / 2.0
        for b in blocks:
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    if abs((s["bbox"][1] + s["bbox"][3]) / 2.0 - y_c) < 10.0 and s["bbox"][0] > disetujui_span["bbox"][2]:
                        t = s.get("text", "").strip()
                        if t and t != ":" and res["nama"] == "-":
                            res["nama"] = t

        for b in blocks:
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    if "no. sc" in s.get("text", "").lower() and abs(s["bbox"][0] - disetujui_span["bbox"][0]) < 30.0:
                        if 15.0 <= (s["bbox"][1] - disetujui_span["bbox"][1]) <= 55.0:
                            y_sc = (s["bbox"][1] + s["bbox"][3]) / 2.0
                            for b2 in blocks:
                                for l2 in b2.get("lines", []):
                                    for s2 in l2.get("spans", []):
                                        if abs((s2["bbox"][1] + s2["bbox"][3]) / 2.0 - y_sc) < 8.0 and s2["bbox"][0] > s["bbox"][2]:
                                            t_sc = s2.get("text", "").strip()
                                            if t_sc and t_sc != ":" and res["no_sc"] == "-":
                                                res["no_sc"] = t_sc
    return res


def _split_name_for_signature(name: str, max_w: float = 85.0, calc_w_fn=None) -> list[str]:
    """
    Memecah nama personil menjadi 1 atau 2 baris agar muat rapi di kolom tanda tangan kanan bawah.
    """
    words = name.strip().split()
    if not words:
        return []
    if len(words) == 1:
        return [name]
    if calc_w_fn and calc_w_fn(name) <= max_w:
        return [name]
    if not calc_w_fn and len(name) * 4.2 <= max_w:
        return [name]

    best_split = [name]
    best_diff = 9999.0
    for i in range(1, len(words)):
        l1 = " ".join(words[:i])
        l2 = " ".join(words[i:])
        w1 = calc_w_fn(l1) if calc_w_fn else len(l1) * 4.2
        w2 = calc_w_fn(l2) if calc_w_fn else len(l2) * 4.2
        if max(w1, w2) <= max_w * 1.25:
            diff = abs(w1 - w2)
            if diff < best_diff:
                best_diff = diff
                best_split = [l1, l2]
    return best_split


def _replace_document_resor(doc: fitz.Document, resor_info: dict, font_name: str, font_file: str, custom_font) -> bool:
    """
    Mengganti identitas pejabat penyetuju (Kepala UPT Resor) pada 3 titik PDF:
    1. Header Halaman 0 (Nama di 'Disetujui oleh :' dan 'NO. SC. :')
    2. Footer Tanda Tangan Kanan Bawah ('Disetujui Oleh:')
    3. Catatan Elektronik P3STE Mobile ('menggunakan aplikasi P3STE Mobile oleh ...')
    """
    nama_baru = str(resor_info.get("nama", "")).strip().upper()
    if not nama_baru:
        return False

    no_sc_baru = str(resor_info.get("no_sc", "")).strip().upper()
    nipp_baru = str(resor_info.get("nipp", "")).strip()
    if nipp_baru == "-":
        nipp_baru = ""

    def _calc_w(txt: str, fsize: float) -> float:
        if custom_font:
            try:
                return custom_font.text_length(txt, fontsize=fsize)
            except Exception:
                pass
        try:
            return fitz.get_text_length(txt, fontname="hebo", fontsize=fsize)
        except Exception:
            return len(txt) * fsize * 0.55

    bold_kwargs = {"fontsize": 7.2, "color": (0, 0, 0)}
    if font_file:
        bold_kwargs["fontfile"] = font_file
        bold_kwargs["fontname"] = font_name
    else:
        bold_kwargs["fontname"] = "hebo"

    # ==================== TITIK 1: HEADER HALAMAN 0 ====================
    p0 = doc[0]
    blocks0 = p0.get_text("dict").get("blocks", [])

    # Kumpulkan garis vektor pembatas sel header (y < 220)
    hdr_v_lines = set()
    hdr_h_lines = set()
    for d in p0.get_drawings():
        r = d.get("rect")
        if r and r.y0 < 220:
            if r.width < 2.0 and r.height > 15.0:
                hdr_v_lines.add(round(r.x0, 2))
            elif r.height < 2.0 and r.width > 20.0:
                hdr_h_lines.add(round(r.y0, 2))

    dis_span = None
    for b in blocks0:
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                if "disetujui" in s.get("text", "").lower() and s["bbox"][1] < 220:
                    dis_span = s
                    break
            if dis_span:
                break
        if dis_span:
            break

    if dis_span:
        y_c = (dis_span["bbox"][1] + dis_span["bbox"][3]) / 2.0
        colon_span = None
        for b in blocks0:
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    if abs((s["bbox"][1] + s["bbox"][3]) / 2.0 - y_c) < 10.0 and s["bbox"][0] > dis_span["bbox"][2] and ":" in s.get("text", ""):
                        colon_span = s
                        break
                if colon_span:
                    break
            if colon_span:
                break

        if colon_span:
            # Batas sel nama pejabat (Titik 1):
            # Garis vertikal di kanan tanda titik dua:
            c_cand_right = [vx for vx in hdr_v_lines if vx > colon_span["bbox"][2] + 20.0]
            x_cell_right = min(c_cand_right) if c_cand_right else colon_span["bbox"][2] + 120.0
            
            # Batas kiri sel (garis vertikal sebelum nilai nama, atau tepat di kanan colon):
            c_cand_left = [vx for vx in hdr_v_lines if colon_span["bbox"][0] - 10.0 <= vx <= colon_span["bbox"][2] + 8.0]
            x_cell_left = max(c_cand_left) if c_cand_left else colon_span["bbox"][2] + 2.0

            # Batas horizontal sel nama:
            h_top_cand = [hy for hy in hdr_h_lines if hy <= y_c]
            h_bot_cand = [hy for hy in hdr_h_lines if hy >= y_c]
            y_cell_top = max(h_top_cand) if h_top_cand else y_c - 12.0
            y_cell_bot = min(h_bot_cand) if h_bot_cand else y_c + 12.0

            # Margin aman 1.5 pt agar tidak menghapus garis pembatas sel
            rect_name = fitz.Rect(x_cell_left + 1.5, y_cell_top + 1.5, x_cell_right - 1.5, y_cell_bot - 1.5)
            p0.add_redact_annot(rect_name, fill=(1, 1, 1))

            # Deteksi baris NO. SC. di bawah Disetujui
            sc_lbl = None
            for b in blocks0:
                for l in b.get("lines", []):
                    for s in l.get("spans", []):
                        if "no. sc" in s.get("text", "").lower() and abs(s["bbox"][0] - dis_span["bbox"][0]) < 30.0:
                            if 15.0 <= (s["bbox"][1] - dis_span["bbox"][1]) <= 55.0:
                                sc_lbl = s
                                break
                    if sc_lbl:
                        break
                if sc_lbl:
                    break

            colon_sc = None
            if sc_lbl and no_sc_baru and no_sc_baru != "-":
                y_sc = (sc_lbl["bbox"][1] + sc_lbl["bbox"][3]) / 2.0
                for b in blocks0:
                    for l in b.get("lines", []):
                        for s in l.get("spans", []):
                            if abs((s["bbox"][1] + s["bbox"][3]) / 2.0 - y_sc) < 8.0 and s["bbox"][0] > sc_lbl["bbox"][2] and ":" in s.get("text", ""):
                                colon_sc = s
                                break
                        if colon_sc:
                            break
                    if colon_sc:
                        break

                if colon_sc:
                    sc_cand_right = [vx for vx in hdr_v_lines if vx > colon_sc["bbox"][2] + 20.0]
                    x_sc_cell_right = min(sc_cand_right) if sc_cand_right else colon_sc["bbox"][2] + 120.0

                    sc_cand_left = [vx for vx in hdr_v_lines if colon_sc["bbox"][0] - 10.0 <= vx <= colon_sc["bbox"][2] + 8.0]
                    x_sc_cell_left = max(sc_cand_left) if sc_cand_left else colon_sc["bbox"][2] + 2.0

                    h_sc_top = [hy for hy in hdr_h_lines if hy <= y_sc]
                    h_sc_bot = [hy for hy in hdr_h_lines if hy >= y_sc]
                    y_sc_top = max(h_sc_top) if h_sc_top else y_sc - 12.0
                    y_sc_bot = min(h_sc_bot) if h_sc_bot else y_sc + 12.0

                    rect_sc = fitz.Rect(x_sc_cell_left + 1.5, y_sc_top + 1.5, x_sc_cell_right - 1.5, y_sc_bot - 1.5)
                    p0.add_redact_annot(rect_sc, fill=(1, 1, 1))

            p0.apply_redactions()

            # Tulis Nama Pejabat baru (Rata Tengah / Center-Aligned & Sejajar tanda titik dua)
            y_base_header_name = colon_span["origin"][1] if "origin" in colon_span else y_c + 2.8
            w_nama = _calc_w(nama_baru, 7.2)
            avail_w_name = (x_cell_right - 1.5) - (x_cell_left + 1.5)
            font_size_name = 7.2
            if w_nama > avail_w_name - 4.0:
                font_size_name = max(6.0, 7.2 * ((avail_w_name - 4.0) / w_nama))
                w_nama = _calc_w(nama_baru, font_size_name)

            x_center_name = (x_cell_left + 1.5) + (avail_w_name - w_nama) / 2.0
            name_kwargs = dict(bold_kwargs)
            name_kwargs["fontsize"] = font_size_name
            p0.insert_text((max(x_cell_left + 2.0, x_center_name), y_base_header_name), nama_baru, **name_kwargs)

            # Tulis Nomor SC baru (Rata Tengah / Center-Aligned & Sejajar tanda titik dua)
            if sc_lbl and colon_sc and no_sc_baru and no_sc_baru != "-":
                y_base_sc = colon_sc["origin"][1] if "origin" in colon_sc else y_sc + 2.8
                avail_w_sc = (x_sc_cell_right - 1.5) - (x_sc_cell_left + 1.5)
                w_sc = _calc_w(no_sc_baru, 7.2)
                x_center_sc = (x_sc_cell_left + 1.5) + (avail_w_sc - w_sc) / 2.0
                p0.insert_text((max(x_sc_cell_left + 2.0, x_center_sc), y_base_sc), no_sc_baru, **bold_kwargs)

    # ==================== TITIK 2 & 3: TANDA TANGAN & P3STE MOBILE ====================
    for page in doc:
        p_blocks = page.get_text("dict").get("blocks", [])

        # Kumpulkan garis vertikal dan horizontal di halaman ini
        p_v_lines = set()
        p_h_lines = set()
        for d in page.get_drawings():
            r = d.get("rect")
            if r:
                if r.width < 2.0 and r.height > 15.0:
                    p_v_lines.add(round(r.x0, 2))
                elif r.height < 2.0 and r.width > 20.0:
                    p_h_lines.add(round(r.y0, 2))

        # --- Titik 3: Catatan Elektronik P3STE Mobile ---
        for b in p_blocks:
            for l in b.get("lines", []):
                line_str = " ".join(s.get("text", "").strip() for s in l.get("spans", []) if s.get("text", "").strip())
                if "p3ste mobile" in line_str.lower() and "oleh" in line_str.lower():
                    spans = l.get("spans", [])
                    oleh_idx = -1
                    for idx, s in enumerate(spans):
                        if "oleh" in s.get("text", "").lower():
                            oleh_idx = idx
                            break
                    if oleh_idx >= 0 and oleh_idx + 1 < len(spans):
                        target_span = spans[oleh_idx + 1]
                        t_old = target_span.get("text", "")
                        m = re.match(
                            r"^(.+?)(?:\s+(\d{4,6}))?(\s+(?:Kepala\s+UPT\s+Resor|Quality\s+Controller|Manager|Supervisor|Junior\s+Supervisor|Ka\s+Resor).*)?$",
                            t_old.strip(),
                            re.I
                        )
                        if m:
                            old_nm, old_nipp, sisa = m.group(1), m.group(2), m.group(3) or ""
                            final_nipp = f" {nipp_baru}" if nipp_baru else (f" {old_nipp}" if old_nipp else "")
                            t_new = f"{nama_baru}{final_nipp}{sisa}"

                            # Batas kanan aman catatan elektronik:
                            # Harus berhenti sebelum garis pembatas kotak tanda tangan (x ≈ 453.42 atau 470.82)
                            v_box_cands = [vx for vx in p_v_lines if vx > target_span["bbox"][0] + 50.0]
                            max_safe_x = (min(v_box_cands) - 1.5) if v_box_cands else min(452.0, page.rect.width - 140.0)

                            # Redact seluruh teks lama di kanan kata 'oleh' sampai batas sel kiri kotak tanda tangan
                            rect_p3ste = fitz.Rect(
                                target_span["bbox"][0] - 1.0,
                                target_span["bbox"][1] - 1.0,
                                max(target_span["bbox"][2] + 4.0, max_safe_x),
                                target_span["bbox"][3] + 1.0
                            )
                            page.add_redact_annot(rect_p3ste, fill=(1, 1, 1))
                            page.apply_redactions()

                            p3ste_kwargs = dict(bold_kwargs)
                            p3ste_kwargs["fontsize"] = target_span.get("size", 6.6)
                            page.insert_text(target_span["origin"], t_new, **p3ste_kwargs)

        p_blocks_fresh = page.get_text("dict").get("blocks", [])

        # --- Titik 2: Tanda Tangan Kanan Bawah ('Disetujui Oleh:') ---
        for b in p_blocks_fresh:
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    t = s.get("text", "").strip().lower()
                    if ("disetujui oleh:" in t or "disetujui oleh" in t) and s["bbox"][0] > 380:
                        lbl_bbox = s["bbox"]
                        name_spans = []
                        for b2 in p_blocks_fresh:
                            for l2 in b2.get("lines", []):
                                for s2 in l2.get("spans", []):
                                    if s2["bbox"][1] > lbl_bbox[3] and s2["bbox"][1] < lbl_bbox[3] + 90.0:
                                        if s2["bbox"][0] >= lbl_bbox[0] - 60.0 and s2["bbox"][2] <= lbl_bbox[2] + 60.0:
                                            if s2.get("text", "").strip():
                                                name_spans.append(s2)

                        if name_spans:
                            # Cari batas kolom tanda tangan dari garis vektor
                            # Batas kiri kolom tanda tangan: garis terdekat di sebelah kiri label (x ≈ 453.42 atau 470.82)
                            sign_left_cand = [vx for vx in p_v_lines if vx <= lbl_bbox[0] + 5.0 and vx >= lbl_bbox[0] - 40.0]
                            # Batas kanan kolom tanda tangan: garis terdekat di kanan tepi kanan nama/label (x ≈ 565.65)
                            max_name_x = max(s2["bbox"][2] for s2 in name_spans)
                            sign_right_cand = [vx for vx in p_v_lines if vx >= max_name_x - 5.0]

                            v_sign_left = max(sign_left_cand) if sign_left_cand else (lbl_bbox[0] - 25.0)
                            v_sign_right = min(sign_right_cand) if sign_right_cand else page.rect.width - 25.0

                            # Redact dari batas kiri kotak tanda tangan sampai batas kanan kotak tanda tangan
                            min_y = min(s2["bbox"][1] for s2 in name_spans) - 1.0
                            max_y = max(s2["bbox"][3] for s2 in name_spans) + 1.0

                            rect_sign = fitz.Rect(v_sign_left + 1.5, min_y, v_sign_right - 1.5, max_y)
                            page.add_redact_annot(rect_sign, fill=(1, 1, 1))
                            page.apply_redactions()

                            center_x = (v_sign_left + v_sign_right) / 2.0
                            split_lines = _split_name_for_signature(nama_baru, max_w=85.0, calc_w_fn=lambda txt: _calc_w(txt, 7.2))
                            line_h = 9.0

                            if len(split_lines) == 1:
                                w_line = _calc_w(split_lines[0], 7.2)
                                page.insert_text((center_x - w_line / 2.0, max_y - 2.0), split_lines[0], **bold_kwargs)
                            else:
                                start_y = max_y - 2.0 - (len(split_lines) - 1) * line_h
                                for l_idx, s_line in enumerate(split_lines):
                                    w_line = _calc_w(s_line, 7.2)
                                    curr_y = start_y + l_idx * line_h
                                    page.insert_text((center_x - w_line / 2.0, curr_y), s_line, **bold_kwargs)

    return True


def extract_personnel_from_layout(page: fitz.Page) -> list[str]:
    """
    Mengekstrak nama-nama personil pelaksana dari Halaman 1 berdasarkan koordinat sel fisik
    sehingga mendukung baik personil dalam daftar profil maupun personil kustom/manual.
    """
    words = page.get_text("words", sort=True)
    if not words or not any("DILAKSANAKAN" in w[4].upper() for w in words):
        ocr_words = _extract_ocr_words(page)
        if ocr_words:
            words = ocr_words

    if not words:
        return []

    # Cek apakah tata letak 2-Kolom (Siemens)
    is_siemens = False
    for w in words:
        if "DILAKSANAKAN" in w[4].upper() and w[0] > 350 and 150 <= w[1] <= 260:
            is_siemens = True
            break

    names = []
    stop_kw = {"DILAKSANAKAN", "OLEH", "OLEH:", "NO.", "SC", "NO.SC", "PRP", "NIPP", "LOKASI", "TANGGAL"}

    if is_siemens:
        # Kolom Kiri (KAUR): x in [245, 370], y in [180, 225]
        left_words = [w for w in words if 245 <= w[0] <= 370 and 180 <= w[1] <= 225]
        # Kolom Kanan (PNC): x in [460, 565], y in [175, 230]
        right_words = [w for w in words if 460 <= w[0] <= 565 and 175 <= w[1] <= 230]

        def _group_by_y(w_list):
            lines = []
            for w in sorted(w_list, key=lambda x: (round(x[1], -1), x[0])):
                if not lines or abs(w[1] - lines[-1][0][1]) > 5:
                    lines.append([w])
                else:
                    lines[-1].append(w)
            res = []
            for l in lines:
                text = " ".join(x[4] for x in sorted(l, key=lambda x: x[0])).strip(" :;,.-")
                if text and not any(kw == text.upper() or text.upper().startswith(kw + " ") for kw in stop_kw):
                    if len(text) >= 3 and not re.match(r"^(PRP|NIPP)\b", text, re.I):
                        res.append(text)
            return res

        names.extend(_group_by_y(left_words))
        names.extend(_group_by_y(right_words))
    else:
        # Standar 1-Kolom: cari posisi baris DILAKSANAKAN
        dila_w = next((w for w in words if "DILAKSANAKAN" in w[4].upper() or "DILAKS" in w[4].upper()), None)
        y_dila = (dila_w[1] + dila_w[3]) / 2 if dila_w else 210.0
        mid_words = [w for w in words if 250 <= w[0] <= 380 and (y_dila - 22.0 <= (w[1] + w[3]) / 2 <= y_dila + 28.0)]
        lines = []
        for w in sorted(mid_words, key=lambda x: (round(x[1], -1), x[0])):
            if not lines or abs(w[1] - lines[-1][0][1]) > 5:
                lines.append([w])
            else:
                lines[-1].append(w)
        for l in lines:
            text = " ".join(x[4] for x in sorted(l, key=lambda x: x[0])).strip(" :;,.-")
            if text and not any(kw == text.upper() or text.upper().startswith(kw + " ") for kw in stop_kw):
                if len(text) >= 3 and not re.match(r"^(PRP|NIPP)\b", text, re.I):
                    names.append(text)

    return names


def scan_pdf_personnel(pdf_path: str) -> dict:
    """
    Memindai berkas PDF untuk mengekstrak informasi personil dan tanggal saat ini.
    """
    info = {
        "path": os.path.normpath(pdf_path),
        "filename": os.path.basename(pdf_path),
        "date": "-",
        "detected_personnel": [],
        "personnel_str": "-",
        "page_count": 0,
        "status": "ready",
        "error": None
    }

    if not os.path.isfile(pdf_path):
        info["status"] = "error"
        info["error"] = "Berkas tidak ditemukan"
        return info

    try:
        # Coba deteksi tanggal dari nama berkas
        m_date = re.search(r"\b(\d{2})[-/.](\d{2})[-/.](\d{4})\b", info["filename"])
        if m_date:
            info["date"] = f"{m_date.group(1)}-{m_date.group(2)}-{m_date.group(3)}"

        doc = fitz.open(pdf_path)
        info["page_count"] = len(doc)

        if len(doc) > 0:
            page = doc[0]
            # Ambil tanggal halaman 1 jika nama berkas tidak ada tanggal
            if info["date"] == "-":
                p1_text = page.get_text()
                m_p1 = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{2}-\d{2}-\d{4})\b", p1_text)
                if m_p1:
                    info["date"] = m_p1.group(1)

            # Ekstraksi personil menggunakan koordinat layout fisik
            detected = extract_personnel_from_layout(page)

            # Jika tidak terdeteksi dari layout fisik, gunakan parser audit berbasis teks
            if not detected and extract_personnel_from_pdf:
                cfg = load_pegawai_config() if load_pegawai_config else {}
                kaur_map, pnc_map, _ = get_roster_sets(cfg) if get_roster_sets else ({}, {}, {})
                found_k, found_p, raw_names = extract_personnel_from_pdf(doc, kaur_map, pnc_map)
                comb = []
                for k in found_k:
                    comb.append(k.get("nama", ""))
                for p in found_p:
                    comb.append(p.get("nama", ""))
                if not comb and raw_names:
                    comb = raw_names
                detected = [n for n in comb if n]

            info["detected_personnel"] = detected
            if detected:
                info["personnel_str"] = ", ".join(detected)

            resor_dict = extract_resor_from_pdf(doc)
            if resor_dict and resor_dict.get("nama") != "-":
                info["detected_resor"] = resor_dict["nama"]

        doc.close()
    except Exception as e:
        info["status"] = "error"
        info["error"] = str(e)

    return info


def _apply_employees_to_page1(doc: fitz.Document, clean_employees: list[dict], font_name: str, font_file: str, custom_font) -> bool:
    """Helper internal untuk menulis ulang tabel personil pelaksana di Halaman 1."""
    if not clean_employees or len(doc) == 0:
        return True

    page = doc[0]

    # Kumpulkan spans pada halaman 1
    spans = []
    for b in page.get_text("dict").get("blocks", []):
        if "lines" in b:
            for l in b["lines"]:
                for s in l.get("spans", []):
                    if s.get("text", "").strip():
                        spans.append(s)

    # Cek apakah tata letak 2-Kolom Siemens
    right_dila = next((s for s in spans if "DILAKSANAKAN" in s["text"].upper() and s["bbox"][0] > 350 and 150 <= s["bbox"][1] <= 260), None)

    def _calc_w(txt: str, fsize: float) -> float:
        if custom_font:
            try:
                return custom_font.text_length(txt, fontsize=fsize)
            except Exception:
                pass
        try:
            return fitz.get_text_length(txt, fontname="hebo", fontsize=fsize)
        except Exception:
            return len(txt) * fsize * 0.55

    font_size_name = 7.8
    font_size_sc = 7.0

    insert_kwargs = {"fontsize": font_size_name, "color": (0, 0, 0), "fontname": font_name}
    if font_file:
        insert_kwargs["fontfile"] = font_file

    insert_sc_kwargs = {"fontsize": font_size_sc, "color": (0, 0, 0), "fontname": font_name}
    if font_file:
        insert_sc_kwargs["fontfile"] = font_file

    if right_dila:
        # === TATA LETAK SIEMENS 2-KOLOM (AXLE COUNTER / WESEL SIEMENS) ===
        left_dila = next((s for s in spans if "DILAKSANAKAN" in s["text"].upper() and s["bbox"][0] < 300 and 150 <= s["bbox"][1] <= 260), None)
        left_sc = next((s for s in spans if "NO. SC" in s["text"].upper() and s["bbox"][0] < 300 and s["bbox"][1] > 220), None)
        right_sc = next((s for s in spans if "NO. SC" in s["text"].upper() and s["bbox"][0] > 350 and s["bbox"][1] > 220), None)

        y_dila_l = (left_dila["bbox"][1] + left_dila["bbox"][3]) / 2 if left_dila else 198.7
        y_sc_l = (left_sc["bbox"][1] + left_sc["bbox"][3]) / 2 if left_sc else 262.0
        y_dila_r = (right_dila["bbox"][1] + right_dila["bbox"][3]) / 2
        y_sc_r = (right_sc["bbox"][1] + right_sc["bbox"][3]) / 2 if right_sc else 262.0

        # Redact sel kiri (KAUR) dan kanan (PNC) dengan margin aman di dalam sel
        page.add_redact_annot(fitz.Rect(249.0, 181.0, 369.0, 224.0), fill=(1, 1, 1))
        page.add_redact_annot(fitz.Rect(249.0, 241.0, 369.0, 284.0), fill=(1, 1, 1))
        page.add_redact_annot(fitz.Rect(463.0, 176.0, 564.0, 229.0), fill=(1, 1, 1))
        page.add_redact_annot(fitz.Rect(463.0, 236.0, 564.0, 284.0), fill=(1, 1, 1))
        page.apply_redactions()

        # Personil 1 -> Sel Kiri (KAUR)
        emp0 = clean_employees[0]
        n0 = emp0["nama"]
        sc0 = emp0["no_sc"]

        w_n0 = _calc_w(n0, font_size_name)
        x_n0 = 249.0 + (369.0 - 249.0 - w_n0) / 2
        page.insert_text((x_n0, y_dila_l + font_size_name * 0.35), n0, **insert_kwargs)

        w_sc0 = _calc_w(sc0, font_size_sc)
        x_sc0 = 249.0 + (369.0 - 249.0 - w_sc0) / 2
        page.insert_text((x_sc0, y_sc_l + font_size_sc * 0.35), sc0, **insert_sc_kwargs)

        # Personil 2..N -> Sel Kanan (PNC)
        pnc_emps = clean_employees[1:]
        m = len(pnc_emps)
        if m > 0:
            for idx, emp in enumerate(pnc_emps):
                nm = emp["nama"]
                sc = emp["no_sc"]
                if m == 1:
                    y_nm = y_dila_r
                    y_sc = y_sc_r
                elif m == 2:
                    y_nm = (y_dila_r - 9.0) + idx * 18.0
                    y_sc = (y_sc_r - 9.0) + idx * 18.0
                elif m == 3:
                    y_nm = (y_dila_r - 15.5) + idx * 15.5
                    y_sc = (y_sc_r - 15.5) + idx * 15.5
                else:
                    step = 44.0 / m
                    y_nm = (y_dila_r - 20.0) + (idx + 0.5) * step
                    y_sc = (y_sc_r - 20.0) + (idx + 0.5) * step

                w_nm = _calc_w(nm, font_size_name)
                x_nm = 463.0 + (564.0 - 463.0 - w_nm) / 2
                page.insert_text((x_nm, y_nm + font_size_name * 0.35), nm, **insert_kwargs)

                w_sc = _calc_w(sc, font_size_sc)
                x_sc = 463.0 + (564.0 - 463.0 - w_sc) / 2
                page.insert_text((x_sc, y_sc + font_size_sc * 0.35), sc, **insert_sc_kwargs)
    else:
        # === TATA LETAK STANDAR 1-KOLOM (WESEL, SINYAL, CTC-CTS, CATU DAYA, DLL.) ===
        handled = False
        if replace_page1_employee_names:
            try:
                handled = replace_page1_employee_names(doc, clean_employees, sc_only=False)
            except Exception as ex:
                print(f"[WARN] replace_page1_employee_names failed: {ex}, fallback to internal drawing-based layout")
                handled = False

        if not handled:
            left_dila = next((s for s in spans if "DILAKSANAKAN" in s["text"].upper() and s["bbox"][0] < 300 and 150 <= s["bbox"][1] <= 260), None)
            sc_label = next((s for s in spans if any(k in s["text"].upper() for k in ["NO. SC", "NO.SC", "SC"]) and s["bbox"][0] > 350 and 150 <= s["bbox"][1] <= 260), None)
            if not left_dila:
                left_dila = {"bbox": (196.6, 200.0, 250.1, 210.0), "text": "DILAKSANAKAN"}
            if not sc_label:
                sc_label = {"bbox": (407.4, 205.0, 436.5, 215.0), "text": "NO. SC."}

            y_mid = (left_dila["bbox"][1] + left_dila["bbox"][3]) / 2
            drawings = page.get_drawings()
            h_lines = set()
            v_lines = set()
            for d in drawings:
                r = d["rect"]
                if r.width > 20 and r.height < 2 and (y_mid - 60 <= r.y0 <= y_mid + 60):
                    h_lines.add(round(r.y0, 2))
                elif r.height > 20 and r.width < 2 and (y_mid - 60 <= (r.y0 + r.y1) / 2 <= y_mid + 60):
                    v_lines.add(round(r.x0, 2))

            is_raster_table = False
            if (len(h_lines) < 2 or len(v_lines) < 2) and detect_raster_table_lines:
                r_h, r_v = detect_raster_table_lines(page, y_mid)
                if len(r_h) >= 2:
                    h_lines = set(r_h)
                    is_raster_table = True
                if len(r_v) >= 2:
                    v_lines = set(r_v)
                    is_raster_table = True

            sorted_h = sorted(h_lines)
            sorted_v = sorted(v_lines)
            top_lines = [y for y in sorted_h if y <= y_mid]
            bottom_lines = [y for y in sorted_h if y >= y_mid]
            y_top = max(top_lines) if top_lines else y_mid - 25.0
            y_bottom = min(bottom_lines) if bottom_lines else y_mid + 35.0

            cand_nl = [x for x in sorted_v if 245 <= x <= 275]
            cand_nr = [x for x in sorted_v if 375 <= x <= 405]
            cand_sl = [x for x in sorted_v if 455 <= x <= 475]
            cand_sr = [x for x in sorted_v if 555 <= x <= 575]

            if cand_nl and cand_nr:
                x_name_left = max(cand_nl)
                x_name_right = min(cand_nr)
            else:
                v_between = [x for x in sorted_v if left_dila["bbox"][0] <= x <= sc_label["bbox"][2]]
                if len(v_between) >= 2:
                    x_name_left, x_name_right = v_between[-2], v_between[-1]
                else:
                    x_name_left, x_name_right = 267.77, 389.80

            if cand_sl and cand_sr:
                x_sc_left = max(cand_sl)
                x_sc_right = min(cand_sr)
            else:
                v_right = [x for x in sorted_v if x >= sc_label["bbox"][0] - 5.0]
                if len(v_right) >= 2:
                    x_sc_left, x_sc_right = v_right[-2], v_right[-1]
                else:
                    x_sc_left, x_sc_right = 467.82, 563.50

            y_t_safe = y_top + 1.5
            y_b_safe = y_bottom - 1.5
            sc_r_bound = (max(x_sc_right, 564.0) if is_raster_table else x_sc_right) - 1.5
            rect_sc = fitz.Rect(x_sc_left + 1.5, y_t_safe, sc_r_bound, y_b_safe)
            rect_names = fitz.Rect(x_name_left + 1.5, y_t_safe, x_name_right - 1.5, y_b_safe)

            page.add_redact_annot(rect_names, fill=(1, 1, 1))
            page.add_redact_annot(rect_sc, fill=(1, 1, 1))
            page.apply_redactions()

            if is_raster_table:
                page.draw_line((x_sc_right + 2.5, y_top), (x_sc_right + 2.5, y_bottom), color=(0, 0, 0), width=0.6)

            num_rows = len(clean_employees)
            avail_h = (y_bottom - 1.0) - (y_top + 1.0)
            row_h = avail_h / (num_rows + 1)

            for idx, emp in enumerate(clean_employees):
                nm = emp["nama"]
                sc = emp["no_sc"]
                y_row_center = (y_top + 1.0) + (idx + 1) * row_h
                y_base_name = y_row_center + (font_size_name * 0.36)
                y_base_sc = y_row_center + (font_size_sc * 0.36)

                w_nm = _calc_w(nm, font_size_name)
                x_name_pos = max(x_name_left + 2.0, (x_name_left + x_name_right) / 2 - w_nm / 2)
                page.insert_text((x_name_pos, y_base_name), nm, **insert_kwargs)

                w_sc = _calc_w(sc, font_size_sc)
                x_sc_pos = max(x_sc_left + 2.0, (x_sc_left + x_sc_right) / 2 - w_sc / 2)
                page.insert_text((x_sc_pos, y_base_sc), sc, **insert_sc_kwargs)

    return True


def apply_personnel_change(pdf_path: str, employees: list[dict] = None, resor: dict = None) -> dict:
    """
    Menerapkan perubahan personil dan nomor SC baru pada berkas PDF secara in-place overwrite.
    Mendukung tata letak Siemens 2-kolom dan Standar 1-kolom.
    employees: list of dict [{"nama": "...", "no_sc": "..."}, ...] (opsional jika resor diisi)
    resor: dict {"nama": "...", "no_sc": "...", "nipp": "..."} (opsional jika employees diisi)
    """
    res = {
        "ok": False,
        "path": os.path.normpath(pdf_path),
        "filename": os.path.basename(pdf_path),
        "error": None
    }

    if not os.path.isfile(pdf_path):
        res["error"] = "Berkas tidak ditemukan"
        return res

    # Bersihkan input personil
    clean_employees = []
    for emp in employees or []:
        nama = str(emp.get("nama", "")).strip().upper()
        no_sc = str(emp.get("no_sc", "")).strip().upper()
        if nama:
            clean_employees.append({
                "nama": nama,
                "no_sc": no_sc if no_sc else "-",
                "nipp": str(emp.get("nipp", "-")).strip()
            })

    # Bersihkan input resor
    clean_resor = None
    if resor and isinstance(resor, dict):
        r_nama = str(resor.get("nama", "")).strip().upper()
        if r_nama:
            clean_resor = {
                "nama": r_nama,
                "no_sc": str(resor.get("no_sc", "")).strip().upper(),
                "nipp": str(resor.get("nipp", "")).strip()
            }

    if not clean_employees and not clean_resor:
        res["error"] = "Tidak ada personil pelaksana maupun pejabat resor yang ditentukan"
        return res

    temp_path = pdf_path + f".tmp_{os.getpid()}"

    try:
        doc = fitz.open(pdf_path)
        if len(doc) == 0:
            doc.close()
            res["error"] = "Dokumen PDF kosong"
            return res

        font_name, font_file = _get_page1_font(doc)
        custom_font = None
        if font_file and os.path.isfile(font_file):
            try:
                custom_font = fitz.Font(fontfile=font_file)
            except Exception:
                custom_font = None

        # 1. Terapkan penggantian pejabat penyetuju (Resor) jika diminta
        if clean_resor:
            _replace_document_resor(doc, clean_resor, font_name, font_file, custom_font)

        # 2. Terapkan penggantian personil pelaksana jika diminta
        if clean_employees:
            _apply_employees_to_page1(doc, clean_employees, font_name, font_file, custom_font)

        # Simpan ke berkas sementara kemudian swap secara atomik
        doc.save(temp_path, garbage=3, deflate=True)
        doc.close()

        # In-place overwrite langsung berkas asli
        shutil.move(temp_path, pdf_path)
        res["ok"] = True
    except Exception as e:
        res["error"] = str(e)
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass

    return res
