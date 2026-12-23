"""
date_changer_engine.py — Engine untuk mengganti seluruh tanggal dalam berkas PDF & nama berkas.

Mendukung:
1. Penggantian nama file PDF (prefix DD-MM-YYYY_*, suffix *_DD-MM-YYYY.pdf, atau teks tanggal).
2. Penggantian tanggal pelaksanaan pada Formulir Halaman 1 (sel tabel Tanggal: YYYY-MM-DD).
3. Penggantian tanggal header lampiran Halaman Foto (di bawah FOTO DOKUMENTASI: DD Bulan YYYY, rata tengah).
4. Watermark kamera GPS pada citra foto 0%, 50%, 100% tetap dipertahankan asli tanpa modifikasi.
"""

import os
import re
import sys
import hashlib
import shutil
import threading
import uuid
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)
try:
    import pymupdf as fitz
except ImportError:
    import fitz

INDONESIAN_MONTHS = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember"
]

MONTH_MAP_ID = {
    "januari": 1, "jan": 1, "februari": 2, "feb": 2,
    "maret": 3, "mar": 3, "april": 4, "apr": 4,
    "mei": 5, "may": 5, "juni": 6, "jun": 6,
    "juli": 7, "jul": 7, "agustus": 8, "agt": 8, "aug": 8,
    "september": 9, "sep": 9, "oktober": 10, "okt": 10,
    "november": 11, "nov": 11, "desember": 12, "des": 12
}

ENGINE_DIR = Path(__file__).resolve().parent
for _p in (ENGINE_DIR.parent, ENGINE_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
try:
    from timemark_engine import file_guard
except ImportError:  # CLI langsung tanpa paket timemark_engine
    import file_guard


def _get_date_font():
    """Mencari berkas font DejaVuSans-Bold.ttf asli agar identik 100% dengan dokumen P3STE."""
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
    for cand in candidates:
        if cand and Path(cand).is_file():
            return "DejaVuSans-Bold", str(Path(cand).resolve())
    return "Helvetica-Bold", None


def _init_pytesseract():
    """Menginisialisasi modul pytesseract dengan path biner tesseract yang tersedia."""
    try:
        import pytesseract
        tesseract_candidates = [
            os.environ.get("TESSERACT_CMD"),
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ]
        tesseract_bin = next((c for c in tesseract_candidates if c and os.path.isfile(c)), None)
        if not tesseract_bin:
            tesseract_bin = shutil.which("tesseract")
        if tesseract_bin:
            pytesseract.pytesseract.tesseract_cmd = str(tesseract_bin)
        return pytesseract
    except Exception:
        return None


def parse_date_flexible(date_str: str) -> datetime | None:
    """Mengurai string tanggal dalam berbagai format umum ke objek datetime."""
    if not date_str:
        return None
    date_str = str(date_str).strip()

    # 1. ISO YYYY-MM-DD
    m_iso = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$", date_str)
    if m_iso:
        try:
            return datetime(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            pass

    # 2. DMY DD-MM-YYYY
    m_dmy = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$", date_str)
    if m_dmy:
        try:
            return datetime(int(m_dmy.group(3)), int(m_dmy.group(2)), int(m_dmy.group(1)))
        except ValueError:
            pass

    # 3. Format Indonesia: "09 Februari 2025" atau "9 Feb 2025"
    m_idn = re.search(
        r"(\d{1,2})\s+(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember|jan|feb|mar|apr|jun|jul|agt|aug|sep|okt|nov|des)\s+(\d{4})",
        date_str,
        re.IGNORECASE
    )
    if m_idn:
        day = int(m_idn.group(1))
        m_name = m_idn.group(2).lower()
        month = MONTH_MAP_ID.get(m_name, 1)
        year = int(m_idn.group(3))
        try:
            return datetime(year, month, day)
        except ValueError:
            pass

    return None


def get_new_filename(orig_filename: str, new_date: datetime) -> str:
    """
    Menghasilkan nama berkas baru berdasarkan tanggal baru.
    Mengikuti pola deteksi dari P3-STE download & detector.js:
    - Prefix: '09-02-2025_PERAWATAN...pdf' -> '15-03-2026_PERAWATAN...pdf'
    - Suffix: 'PERAWATAN PTLS BOP 09-02-2025.pdf' -> 'PERAWATAN PTLS BOP 15-03-2026.pdf'
    - Format teks bulan: '... 09 Februari 2025.pdf' -> '... 15 Maret 2026.pdf'
    """
    dmy_dash = new_date.strftime("%d-%m-%Y")
    indo_str = f"{new_date.day:02d} {INDONESIAN_MONTHS[new_date.month]} {new_date.year}"

    name, ext = os.path.splitext(orig_filename)

    # 1. Cek pola prefix DD-MM-YYYY_
    m_pre = re.match(r"^(\d{2}-\d{2}-\d{4})(_.*)$", name, re.IGNORECASE)
    if m_pre:
        return f"{dmy_dash}{m_pre.group(2)}{ext}"

    # 2. Cek pola teks Indonesia dalam nama berkas (misal "09 FEBRUARI 2025")
    m_idn = re.search(
        r"\b\d{1,2}\s+(?:JANUARI|FEBRUARI|MARET|APRIL|MEI|JUNI|JULI|AGUSTUS|SEPTEMBER|OKTOBER|NOVEMBER|DESEMBER)\s+\d{4}\b",
        name,
        re.IGNORECASE
    )
    if m_idn:
        new_name = name[:m_idn.start()] + indo_str + name[m_idn.end():]
        return f"{new_name}{ext}"

    # 3. Cek pola suffix / embedded DD-MM-YYYY
    m_std = re.search(r"\b(\d{2})[-/.](\d{2})[-/.](\d{4})\b", name)
    if m_std:
        new_name = name[:m_std.start()] + dmy_dash + name[m_std.end():]
        return f"{new_name}{ext}"

    # Fallback: tambahkan tanggal di akhir nama jika tidak ada pola tanggal
    return f"{name}_{dmy_dash}{ext}"


def _path_key(path: str) -> str:
    """Kunci identitas path (realpath mengurai alias 8.3, lalu normpath/normcase)."""
    return file_guard.path_key(path)


def preflight_date_changes(items: list) -> list:
    """
    Periksa seluruh pilihan SEBELUM ada berkas ditulis.

    Menghasilkan satu entri per input (bukan per kelompok konflik) dengan:
    - ok/status siap atau dilewati
    - nama sumber, nama/path tujuan memakai aturan get_new_filename yang sama dengan apply
    - alasan, tindakan aplikasi, saran, dan daftar berkas yang bentrok

    Aturan yang dicegah:
    - dua input menuju nama tujuan yang sama -> keduanya dilewati
    - tujuan adalah sumber lain dalam batch -> input yang bersangkutan dilewati
    - tujuan sudah dipakai berkas di luar batch -> dilewati
    - sumber hilang atau tanggal tidak valid -> dilewati
    """
    entries = []
    for it in (items or []):
        path = it.get("path") if isinstance(it, dict) else None
        date_str = it.get("new_date") if isinstance(it, dict) else None
        entry = {
            "path": os.path.normpath(path) if path else "",
            "source_name": os.path.basename(path) if path else "",
            "new_date": date_str,
            "target_name": None,
            "target_path": None,
            "ok": True,
            "reason": "",
            "action": "",
            "suggestion": "",
            "conflicts_with": [],
        }

        if not path or not os.path.isfile(path):
            entry["ok"] = False
            entry["reason"] = "Berkas sumber tidak ditemukan."
            entry["action"] = "Dilewati — tidak ada berkas yang diubah."
            entry["suggestion"] = "Pindai ulang folder atau pilih berkas yang masih ada."
            entries.append(entry)
            continue

        new_date = parse_date_flexible(date_str) if date_str else None
        if not new_date:
            entry["ok"] = False
            entry["reason"] = "Tanggal baru tidak valid."
            entry["action"] = "Dilewati — berkas sumber tidak diubah."
            entry["suggestion"] = "Pilih tanggal yang valid terlebih dahulu."
            entries.append(entry)
            continue

        entry["target_name"] = get_new_filename(entry["source_name"], new_date)
        entry["target_path"] = os.path.normpath(
            os.path.join(os.path.dirname(path), entry["target_name"])
        )
        entries.append(entry)

    def mark_conflict(idx, reason, action, suggestion, with_idxs=()):
        entry = entries[idx]
        entry["ok"] = False
        entry["reason"] = reason
        entry["action"] = action
        entry["suggestion"] = suggestion
        others = []
        for j in with_idxs:
            name = entries[j]["source_name"]
            if name and name != entry["source_name"] and name not in others:
                others.append(name)
        entry["conflicts_with"] = others

    # Evaluasi SEMUA hubungan lebih dulu (tanpa menyaring entri yang sudah
    # ditandai konflik): rantai A->B, B->C, C->D harus menggerakkan konflik
    # secara transitif, bukan berhenti di mata rantai pertama.
    # Sumber yang ada tetap dikelompokkan walau tanggalnya tidak valid agar
    # sumber ganda tidak lolos; tujuan hanya dikelompokkan bila target_path ada
    # (jangan satukan semua tujuan kosong).
    grouped = [i for i, e in enumerate(entries) if e["path"] and os.path.isfile(e["path"])]
    with_target = [i for i in grouped if entries[i]["target_path"]]
    parent = {i: i for i in grouped}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        a, b = find(i), find(j)
        if a != b:
            parent[b] = a

    source_keys = {}
    target_groups = {}
    for idx in grouped:
        source_keys.setdefault(_path_key(entries[idx]["path"]), []).append(idx)
        if entries[idx]["target_path"]:
            target_groups.setdefault(_path_key(entries[idx]["target_path"]), []).append(idx)

    for idxs in (*source_keys.values(), *target_groups.values()):
        for a in idxs:
            for b in idxs:
                if a != b:
                    union(a, b)
    for idx in grouped:
        target_path = entries[idx]["target_path"]
        if not target_path:
            continue
        for other in source_keys.get(_path_key(target_path), []):
            if other != idx:
                union(idx, other)

    components = {}
    for idx in grouped:
        components.setdefault(find(idx), []).append(idx)

    # 1–3. Sumber ganda, tujuan ganda, dan tujuan=sumber lain (termasuk rantai).
    for comp in components.values():
        if len(comp) < 2:
            continue
        for idx in comp:
            if not entries[idx]["target_path"]:
                # Pertahankan alasan tanggal tidak valid; catat keterkaitan saja.
                related_names = []
                for j in comp:
                    name = entries[j]["source_name"]
                    if j != idx and name and name != entries[idx]["source_name"] and name not in related_names:
                        related_names.append(name)
                if related_names:
                    entries[idx]["conflicts_with"] = related_names
                continue
            src_key = _path_key(entries[idx]["path"])
            tgt_key = _path_key(entries[idx]["target_path"])
            dup_source = [j for j in source_keys[src_key] if j != idx]
            dup_target = [j for j in target_groups[tgt_key] if j != idx]
            target_is_source = [j for j in source_keys.get(tgt_key, []) if j != idx]
            source_is_target = [
                j for j in comp if j != idx and entries[j]["target_path"]
                and _path_key(entries[j]["target_path"]) == src_key
            ]
            related = [j for j in comp if j != idx]
            if dup_source:
                mark_conflict(
                    idx,
                    "Berkas sumber yang sama muncul lebih dari sekali dalam pilihan.",
                    "Semua entri berkas ini dilewati — berkas tetap utuh.",
                    "Batalkan duplikasi pilihan, lalu periksa ulang.",
                    dup_source,
                )
            elif dup_target:
                mark_conflict(
                    idx,
                    "Dua berkas akan memiliki nama yang sama.",
                    "Keduanya dilewati — berkas tetap utuh.",
                    "Ubah tanggal salah satu berkas atau batalkan pilihannya, lalu periksa ulang.",
                    dup_target,
                )
            elif target_is_source and source_is_target:
                mark_conflict(
                    idx,
                    "Berkas ini terlibat benturan berantai dalam daftar ini.",
                    "Semua berkas dalam rantai ini dilewati — berkas tetap utuh.",
                    "Pilih tanggal lain atau batalkan salah satu berkas, lalu periksa ulang.",
                    related,
                )
            elif target_is_source:
                mark_conflict(
                    idx,
                    "Nama tujuan dipakai berkas lain dalam daftar ini.",
                    "Keduanya dilewati — kedua berkas tetap utuh.",
                    "Pilih tanggal lain atau batalkan salah satu berkas, lalu periksa ulang.",
                    target_is_source,
                )
            else:
                mark_conflict(
                    idx,
                    "Berkas ini adalah tujuan dari berkas lain dalam daftar ini.",
                    "Keduanya dilewati — kedua berkas tetap utuh.",
                    "Pilih tanggal lain atau batalkan salah satu berkas, lalu periksa ulang.",
                    source_is_target or related,
                )

    # 4. Tujuan sudah ada di disk (bukan sumber itu sendiri), untuk semua sisa entri.
    for idx in with_target:
        entry = entries[idx]
        if not entry["ok"]:
            continue
        if _path_key(entry["target_path"]) != _path_key(entry["path"]) and os.path.exists(entry["target_path"]):
            mark_conflict(
                idx,
                "Nama tujuan sudah dipakai berkas lain.",
                "Dilewati — berkas sumber dan tujuan tetap utuh.",
                "Pilih tanggal lain atau pindahkan berkas tujuan, lalu periksa ulang.",
            )

    return entries


_OCR_CACHE = OrderedDict()
_OCR_CACHE_MAX = 32
_OCR_CACHE_LOCK = threading.Lock()


def _ocr_file_version(pdf_path: str):
    """Identitas isi berkas untuk cache OCR: path kanonik + SHA-256 isi.

    Hash dihitung streaming sekali per dokumen per tahap, sehingga perubahan
    isi pada ukuran/mtime/inode yang sama tetap membatalkan reuse. Jika berkas
    berubah saat dibaca atau tidak dapat dibaca, identitas dianggap tidak pasti
    (None) dan cache tidak dipakai.
    """
    try:
        before = os.stat(pdf_path)
        digest = hashlib.sha256()
        with open(pdf_path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                digest.update(chunk)
        after = os.stat(pdf_path)
        if (before.st_mtime_ns, before.st_size, before.st_ino) != (
            after.st_mtime_ns, after.st_size, after.st_ino
        ):
            return None
        return (_path_key(pdf_path), digest.hexdigest())
    except OSError:
        return None


def _ocr_page_data(pytess, page, pno: int, clip_rect, version, dpi: int = 150) -> dict:
    """OCR satu area halaman, pakai ulang hasil untuk versi/halaman/resolusi/area sama.

    Hanya data teks hasil OCR yang disimpan (bukan citra halaman). Operasi
    gabungan LRU dilindungi lock singkat; lock tidak ditahan selama OCR.
    Hasil kosong atau gagal tidak di-cache agar percobaan berikutnya menjalankan
    OCR lagi.
    """
    key = None
    if version is not None:
        key = (
            version, int(pno), int(dpi),
            round(float(clip_rect.x0), 3), round(float(clip_rect.y0), 3),
            round(float(clip_rect.x1), 3), round(float(clip_rect.y1), 3),
        )
        with _OCR_CACHE_LOCK:
            cached = _OCR_CACHE.get(key)
            if cached is not None:
                _OCR_CACHE.move_to_end(key)
        if cached is not None:
            return cached
    from PIL import Image
    pix = page.get_pixmap(dpi=dpi, clip=clip_rect)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    try:
        data = pytess.image_to_data(img, output_type=pytess.Output.DICT)
    finally:
        try:
            img.close()
        except Exception:
            pass
        del pix
    if key is not None and data and any(str(t).strip() for t in data.get("text", [])):
        snapshot = {k: (list(v) if isinstance(v, list) else v) for k, v in data.items()}
        with _OCR_CACHE_LOCK:
            _OCR_CACHE[key] = snapshot
            _OCR_CACHE.move_to_end(key)
            while len(_OCR_CACHE) > _OCR_CACHE_MAX:
                _OCR_CACHE.popitem(last=False)
    return data


def scan_pdf_date(pdf_path: str) -> dict:
    """
    Memindai berkas PDF untuk mengekstrak informasi tanggal saat ini:
    - Tanggal pada nama berkas
    - Tanggal pada Halaman 1 (sel Tanggal)
    - Tanggal pada Halaman Foto (header FOTO DOKUMENTASI)
    """
    info = {
        "path": os.path.normpath(pdf_path),
        "filename": os.path.basename(pdf_path),
        "detected_date": None,         # Format YYYY-MM-DD
        "detected_date_dmy": None,     # Format DD-MM-YYYY
        "has_p1_date": False,
        "has_photo_date": False,
        "page_count": 0,
        "status": "ready",
        "error": None
    }

    if not os.path.isfile(pdf_path):
        info["status"] = "error"
        info["error"] = "Berkas tidak ditemukan"
        return info

    ocr_version = _ocr_file_version(pdf_path)
    try:
        # Coba deteksi dari nama berkas terlebih dahulu
        fn_date = parse_date_flexible(info["filename"])
        if fn_date:
            info["detected_date"] = fn_date.strftime("%Y-%m-%d")
            info["detected_date_dmy"] = fn_date.strftime("%d-%m-%Y")

        doc = fitz.open(pdf_path)
        info["page_count"] = len(doc)

        # 1. Cek Halaman 1 (Vektor)
        if len(doc) > 0:
            p1 = doc[0]
            p1_dict = p1.get_text("dict")
            for b in p1_dict.get("blocks", []):
                for l in b.get("lines", []):
                    for s in l.get("spans", []):
                        txt = s.get("text", "").strip()
                        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", txt) or re.fullmatch(r"\d{2}-\d{2}-\d{4}", txt):
                            info["has_p1_date"] = True
                            if not info["detected_date"]:
                                d_obj = parse_date_flexible(txt)
                                if d_obj:
                                    info["detected_date"] = d_obj.strftime("%Y-%m-%d")
                                    info["detected_date_dmy"] = d_obj.strftime("%d-%m-%Y")
                            break

        # Fallback OCR Halaman 1 jika berkas adalah citra raster / Microsoft Print to PDF
        if not info["has_p1_date"] and len(doc) > 0:
            pytess = _init_pytesseract()
            if pytess:
                try:
                    p1 = doc[0]
                    clip_rect = fitz.Rect(0, 100, p1.rect.width, min(350, p1.rect.height))
                    data = _ocr_page_data(pytess, p1, 0, clip_rect, ocr_version)
                    for i in range(len(data["text"])):
                        w = data["text"][i].strip()
                        if re.fullmatch(r"\d{4}[-/.]\d{2}[-/.]\d{2}", w) or re.fullmatch(r"\d{2}[-/.]\d{2}[-/.]\d{4}", w):
                            d_obj = parse_date_flexible(w)
                            if d_obj:
                                info["has_p1_date"] = True
                                if not info["detected_date"]:
                                    info["detected_date"] = d_obj.strftime("%Y-%m-%d")
                                    info["detected_date_dmy"] = d_obj.strftime("%d-%m-%Y")
                                break
                except Exception as ex:
                    print(f"[WARN] OCR scan_pdf_date P1 fallback error: {ex}")

        # 2. Cek Halaman Foto (Vektor)
        for p_idx in range(len(doc)):
            page = doc[p_idx]
            txt_full = page.get_text()
            if "FOTO DOKUMENTASI" in txt_full.upper():
                p_dict = page.get_text("dict")
                for b in p_dict.get("blocks", []):
                    for l in b.get("lines", []):
                        for s in l.get("spans", []):
                            txt = s.get("text", "").strip()
                            if re.search(
                                r"\b\d{1,2}\s+(Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember)\s+\d{4}\b",
                                txt,
                                re.IGNORECASE
                            ):
                                info["has_photo_date"] = True
                                if not info["detected_date"]:
                                    d_obj = parse_date_flexible(txt)
                                    if d_obj:
                                        info["detected_date"] = d_obj.strftime("%Y-%m-%d")
                                        info["detected_date_dmy"] = d_obj.strftime("%d-%m-%Y")
                                break

        # Fallback OCR Halaman Foto jika berkas citra raster / Microsoft Print to PDF
        if not info["has_photo_date"] and len(doc) > 1:
            pytess = _init_pytesseract()
            if pytess:
                try:
                    for p_idx in range(1, len(doc)):
                        page = doc[p_idx]
                        clip_rect = fitz.Rect(0, 0, page.rect.width, min(250, page.rect.height))
                        data = _ocr_page_data(pytess, page, p_idx, clip_rect, ocr_version)
                        full_txt = " ".join(data["text"]).upper()
                        if "FOTO" in full_txt and "DOKUMENTASI" in full_txt:
                            for i in range(len(data["text"])):
                                w = data["text"][i].strip()
                                m = re.search(
                                    r"\b(Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember)\b",
                                    w,
                                    re.IGNORECASE
                                )
                                if m:
                                    info["has_photo_date"] = True
                                    if not info["detected_date"]:
                                        line_idx = data["line_num"][i]
                                        block_idx = data["block_num"][i]
                                        line_words = [
                                            data["text"][j].strip() for j in range(len(data["text"]))
                                            if data["block_num"][j] == block_idx and data["line_num"][j] == line_idx
                                        ]
                                        line_str = " ".join(line_words)
                                        d_obj = parse_date_flexible(line_str)
                                        if d_obj:
                                            info["detected_date"] = d_obj.strftime("%Y-%m-%d")
                                            info["detected_date_dmy"] = d_obj.strftime("%d-%m-%Y")
                                    break
                        if info["has_photo_date"]:
                            break
                except Exception as ex:
                    print(f"[WARN] OCR scan_pdf_date Photo fallback error: {ex}")

        doc.close()
    except Exception as e:
        info["status"] = "error"
        info["error"] = str(e)

    return info


def _get_date_cell_bounds(page, date_rect):
    """
    Mencari batas sel tabel tanggal (x_left, x_right) untuk penempatan teks rata tengah (centered).
    Memeriksa garis vektor drawing terlebih dahulu, kemudian fallback ke analisis densitas piksel raster.
    """
    scale = 150.0 / 72.0
    x_left = None
    x_right = None

    # 1. Coba deteksi dari vektor drawings jika tersedia
    try:
        drawings = page.get_drawings()
        v_lines = []
        for d in drawings:
            r = d.get("rect")
            if r and r.width < 3.0 and r.height > 10.0:
                if abs((r.y0 + r.y1) / 2.0 - (date_rect.y0 + date_rect.y1) / 2.0) < 20.0:
                    v_lines.append(r.x0)

        if v_lines:
            left_v = [x for x in v_lines if x < date_rect.x0]
            right_v = [x for x in v_lines if x > date_rect.x1]
            if left_v:
                x_left = max(left_v)
            if right_v:
                x_right = min(right_v)
    except Exception:
        pass

    # 2. Fallback: deteksi batas sel dari piksel citra raster (scanned / Microsoft Print to PDF)
    if x_left is None or x_right is None:
        try:
            import numpy as np
            from PIL import Image
            clip = fitz.Rect(
                max(0, date_rect.x0 - 25),
                max(0, date_rect.y0 - 15),
                min(page.rect.width, date_rect.x1 + 30),
                min(page.rect.height, date_rect.y1 + 15)
            )
            pix = page.get_pixmap(dpi=150, clip=clip)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            arr = np.array(img)
            gray = np.mean(arr, axis=2) if len(arr.shape) == 3 else arr
            dark_cols = np.sum(gray < 128, axis=0)
            h = gray.shape[0]

            # Cari garis vertikal di sebelah kiri teks
            mid_local_px = int((date_rect.x0 - clip.x0) * scale)
            left_lines = [c for c in range(mid_local_px) if dark_cols[c] > h * 0.45]
            if left_lines:
                x_left = clip.x0 + (max(left_lines) / scale)

            # Cari garis vertikal di sebelah kanan teks
            right_local_px = int((date_rect.x1 - clip.x0) * scale)
            right_lines = [c for c in range(right_local_px, len(dark_cols)) if dark_cols[c] > h * 0.45]
            if right_lines:
                x_right = clip.x0 + (min(right_lines) / scale)
        except Exception as e:
            print(f"[WARN] _get_date_cell_bounds raster fallback error: {e}")

    # Fallback default jika tidak ada garis terdeteksi
    if x_left is None:
        x_left = date_rect.x0 - 3.5
    if x_right is None:
        x_right = date_rect.x1 + 3.5

    return x_left, x_right


def _create_backup(pdf_path: str) -> str:
    """Buat cadangan baru tanpa pernah menimpa cadangan lama (.bak / .bak_2 ...)."""
    base = pdf_path + ".bak"
    for counter in range(1, 1000):
        candidate = base if counter == 1 else f"{base}_{counter}"
        try:
            fd = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        try:
            with os.fdopen(fd, "wb") as dst, open(pdf_path, "rb") as src:
                shutil.copyfileobj(src, dst)
            shutil.copystat(pdf_path, candidate)
            return candidate
        except Exception:
            try:
                os.remove(candidate)
            except OSError:
                pass
            raise
    raise OSError("Tidak ada nama cadangan bebas")


def _publish_no_clobber(temp_path: str, target_path: str):
    """Publikasi atomik tanpa penimpaan: gagal bila tujuan muncul di batas final.

    Windows ``os.rename`` memakai MoveFileW (menolak tujuan yang ada);
    POSIX memakai ``os.link`` (EEXIST bila tujuan ada) lalu menghapus temp.
    """
    if os.name == "nt":
        os.rename(temp_path, target_path)
    else:
        os.link(temp_path, target_path)
        os.unlink(temp_path)


def apply_date_change(pdf_path: str, new_date_str: str, create_backup: bool = False) -> dict:
    """
    Menerapkan perubahan tanggal pada berkas PDF secara in-place:
    1. Memperbarui tanggal formulir Halaman 1 (YYYY-MM-DD) via PyMuPDF redactions.
    2. Memperbarui tanggal header foto (DD Bulan YYYY, rata tengah) via PyMuPDF redactions.
    3. Opsional membuat salinan cadangan (.bak).
    4. Mengganti nama berkas PDF ke nama baru berbasis tanggal baru.
    """
    res = {
        "ok": False,
        "old_path": os.path.normpath(pdf_path),
        "new_path": os.path.normpath(pdf_path),
        "old_name": os.path.basename(pdf_path),
        "new_name": os.path.basename(pdf_path),
        "p1_modified": False,
        "photo_modified": False,
        "conflict": False,
        "source_removed": False,
        "reason": "",
        "action": "",
        "warning": "",
        "error": None
    }

    if not os.path.isfile(pdf_path):
        res["error"] = "Berkas tidak ditemukan"
        return res

    new_date = parse_date_flexible(new_date_str)
    if not new_date:
        res["error"] = f"Format tanggal baru tidak valid: {new_date_str}"
        return res

    iso_date = new_date.strftime("%Y-%m-%d")
    indo_date = f"{new_date.day:02d} {INDONESIAN_MONTHS[new_date.month]} {new_date.year}"
    ocr_version = _ocr_file_version(pdf_path)
    target_filename = get_new_filename(res["old_name"], new_date)
    parent_dir = os.path.dirname(pdf_path)
    final_pdf_path = os.path.join(parent_dir, target_filename)
    # new_name/new_path hanya diisi setelah publikasi berhasil; target_* untuk catatan log.
    res["target_name"] = target_filename
    res["target_path"] = os.path.normpath(final_pdf_path)

    # Lindungi tujuan: tidak pernah menimpa berkas lain, bahkan bila pratinjau aman.
    # Pemeriksaan awal (preflight) dilakukan backend sebelum memanggil fungsi ini;
    # pemeriksaan ulang di sini menutup perubahan yang muncul di antara kedua langkah.
    target_key = _path_key(final_pdf_path)
    source_key = _path_key(pdf_path)
    if target_key != source_key and os.path.exists(final_pdf_path):
        res["conflict"] = True
        res["reason"] = "Nama tujuan sudah dipakai berkas lain."
        res["action"] = "Dilewati — berkas sumber dan tujuan tetap utuh."
        res["error"] = res["reason"]
        return res

    # 1. Cadangkan berkas jika diminta — kegagalan cadangan menghentikan edit,
    #    dan cadangan lama tidak pernah ditimpa.
    if create_backup:
        try:
            res["backup_path"] = _create_backup(pdf_path)
        except Exception as e:
            res["error"] = f"Gagal membuat cadangan: {e}"
            res["action"] = "Dilewati — berkas sumber tidak diubah."
            return res

    # Nama sementara unik per proses dan per panggilan agar dua pekerjaan tidak saling menimpa.
    temp_out_path = os.path.join(
        parent_dir,
        f"_temp_dt_{os.getpid()}_{uuid.uuid4().hex}_{os.path.basename(pdf_path)}"
    )

    doc = None
    try:
        doc = fitz.open(pdf_path)

        # ── MODIFIKASI HALAMAN 1 (Formulir Pemeriksaan) ──
        if len(doc) > 0:
            p1 = doc[0]
            p1_dict = p1.get_text("dict")
            target_p1_span = None
            for b in p1_dict.get("blocks", []):
                for l in b.get("lines", []):
                    for s in l.get("spans", []):
                        txt = s.get("text", "").strip()
                        # Tanggal pada Halaman 1: YYYY-MM-DD atau DD-MM-YYYY
                        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", txt) or re.fullmatch(r"\d{2}-\d{2}-\d{4}", txt):
                            target_p1_span = s
                            break
                    if target_p1_span:
                        break
                if target_p1_span:
                    break

            if target_p1_span:
                bbox = fitz.Rect(target_p1_span["bbox"])
                x_left, x_right = _get_date_cell_bounds(p1, bbox)
                font_name, font_file = _get_date_font()
                font_size = target_p1_span.get("size", 7.2)

                # Hitung lebar teks untuk penempatan tepat di tengah (centered) sel tabel
                if font_file:
                    try:
                        custom_font = fitz.Font(fontfile=font_file)
                        text_w = custom_font.text_length(iso_date, fontsize=font_size)
                    except Exception:
                        text_w = fitz.get_text_length(iso_date, fontname="hebo", fontsize=font_size)
                else:
                    text_w = fitz.get_text_length(iso_date, fontname="hebo", fontsize=font_size)

                center_x = (x_left + x_right) / 2.0
                insert_x = center_x - (text_w / 2.0)
                origin = target_p1_span.get("origin")
                origin_y = origin[1] if origin else (bbox.y1 - 1.5)
                insert_pos = (insert_x, origin_y)

                # Redact HANYA di area teks dengan padding rapat 0.8pt (identik standar TCPDF P3STE asli),
                # JANGAN melebar ke garis batas sel tabel (x_left / x_right).
                clean_x0 = min(bbox.x0, insert_x) - 0.8
                clean_x1 = max(bbox.x1, insert_x + text_w) + 0.8
                clean_rect = fitz.Rect(clean_x0, bbox.y0 - 0.8, clean_x1, bbox.y1 + 0.8)
                p1.add_redact_annot(clean_rect, fill=(1, 1, 1))
                p1.apply_redactions()

                insert_kwargs = {
                    "fontsize": font_size,
                    "fontname": font_name,
                    "color": (0, 0, 0)
                }
                if font_file:
                    insert_kwargs["fontfile"] = font_file

                p1.insert_text(insert_pos, iso_date, **insert_kwargs)
                res["p1_modified"] = True
            else:
                # Fallback OCR Halaman 1 jika berkas citra raster / Microsoft Print to PDF
                pytess = _init_pytesseract()
                if pytess:
                    try:
                        scale = 72.0 / 150.0
                        clip_rect = fitz.Rect(0, 100, p1.rect.width, min(350, p1.rect.height))
                        data = _ocr_page_data(pytess, p1, 0, clip_rect, ocr_version)

                        ocr_date_box = None
                        for i in range(len(data["text"])):
                            w = data["text"][i].strip()
                            if re.fullmatch(r"\d{4}[-/.]\d{2}[-/.]\d{2}", w) or re.fullmatch(r"\d{2}[-/.]\d{2}[-/.]\d{4}", w):
                                x0 = data["left"][i] * scale
                                y0 = 100.0 + data["top"][i] * scale
                                w_pt = data["width"][i] * scale
                                h_pt = data["height"][i] * scale
                                ocr_date_box = fitz.Rect(x0, y0, x0 + w_pt, y0 + h_pt)
                                break

                        if ocr_date_box:
                            x_left, x_right = _get_date_cell_bounds(p1, ocr_date_box)
                            font_name, font_file = _get_date_font()
                            font_size = 7.2

                            if font_file:
                                try:
                                    custom_font = fitz.Font(fontfile=font_file)
                                    text_w = custom_font.text_length(iso_date, fontsize=font_size)
                                except Exception:
                                    text_w = fitz.get_text_length(iso_date, fontname="hebo", fontsize=font_size)
                            else:
                                text_w = fitz.get_text_length(iso_date, fontname="hebo", fontsize=font_size)

                            center_x = (x_left + x_right) / 2.0
                            insert_x = center_x - (text_w / 2.0)
                            insert_pos = (insert_x, ocr_date_box.y1 - 0.5)

                            clean_x0 = min(ocr_date_box.x0, insert_x) - 1.5
                            clean_x1 = max(ocr_date_box.x1, insert_x + text_w) + 1.5
                            clean_rect = fitz.Rect(clean_x0, ocr_date_box.y0 - 1.0, clean_x1, ocr_date_box.y1 + 1.0)
                            p1.add_redact_annot(clean_rect, fill=(1, 1, 1))
                            p1.apply_redactions()

                            insert_kwargs = {
                                "fontsize": font_size,
                                "fontname": font_name,
                                "color": (0, 0, 0)
                            }
                            if font_file:
                                insert_kwargs["fontfile"] = font_file

                            p1.insert_text(insert_pos, iso_date, **insert_kwargs)
                            res["p1_modified"] = True
                    except Exception as ex:
                        print(f"[WARN] OCR apply_date_change P1 error: {ex}")


        # ── MODIFIKASI HALAMAN FOTO (Header di bawah FOTO DOKUMENTASI) ──
        for p_idx in range(len(doc)):
            page = doc[p_idx]
            page_text = page.get_text()
            photo_span = None
            if "FOTO DOKUMENTASI" in page_text.upper():
                p_dict = page.get_text("dict")
                for b in p_dict.get("blocks", []):
                    for l in b.get("lines", []):
                        for s in l.get("spans", []):
                            txt = s.get("text", "").strip()
                            m = re.search(
                                r"\b\d{1,2}\s+(Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember)\s+\d{4}\b",
                                txt,
                                re.IGNORECASE
                            )
                            if m:
                                photo_span = s
                                break
                        if photo_span:
                            break
                    if photo_span:
                        break

            if photo_span:
                page_w = page.rect.width
                bbox = fitz.Rect(photo_span["bbox"])
                clean_rect = fitz.Rect(40, bbox.y0 - 1.0, page_w - 40, bbox.y1 + 1.0)
                page.add_redact_annot(clean_rect, fill=(1, 1, 1))
                page.apply_redactions()

                font_name, font_file = _get_date_font()
                font_size = photo_span.get("size", 7.2)
                origin = photo_span.get("origin")
                origin_y = origin[1] if origin else (bbox.y1 - 1.5)

                if font_file:
                    try:
                        custom_font = fitz.Font(fontfile=font_file)
                        text_w = custom_font.text_length(indo_date, fontsize=font_size)
                    except Exception:
                        text_w = fitz.get_text_length(indo_date, fontname="hebo", fontsize=font_size)
                else:
                    text_w = fitz.get_text_length(indo_date, fontname="hebo", fontsize=font_size)

                center_x = (page_w - text_w) / 2.0

                photo_kwargs = {
                    "fontsize": font_size,
                    "fontname": font_name,
                    "color": (0, 0, 0)
                }
                if font_file:
                    photo_kwargs["fontfile"] = font_file

                page.insert_text((center_x, origin_y), indo_date, **photo_kwargs)
                res["photo_modified"] = True
            elif p_idx >= 1:
                # Fallback OCR untuk citra raster / Microsoft Print to PDF
                pytess = _init_pytesseract()
                if pytess:
                    try:
                        page_w = page.rect.width
                        scale = 72.0 / 150.0
                        clip_rect = fitz.Rect(0, 0, page_w, min(250, page.rect.height))
                        data = _ocr_page_data(pytess, page, p_idx, clip_rect, ocr_version)
                        full_txt = " ".join(data["text"]).upper()
                        if "FOTO" in full_txt and "DOKUMENTASI" in full_txt:
                            month_idx = None
                            for i in range(len(data["text"])):
                                w = data["text"][i].strip()
                                if re.search(
                                    r"\b(Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember)\b",
                                    w,
                                    re.IGNORECASE
                                ):
                                    if data["top"][i] * scale < 200:
                                        month_idx = i
                                        break

                            if month_idx is not None:
                                target_line = data["line_num"][month_idx]
                                target_block = data["block_num"][month_idx]
                                line_boxes = [
                                    (
                                        data["left"][j] * scale,
                                        data["top"][j] * scale,
                                        (data["left"][j] + data["width"][j]) * scale,
                                        (data["top"][j] + data["height"][j]) * scale
                                    )
                                    for j in range(len(data["text"]))
                                    if data["block_num"][j] == target_block and data["line_num"][j] == target_line and data["text"][j].strip()
                                ]
                                if line_boxes:
                                    y0 = min(b[1] for b in line_boxes)
                                    y1 = max(b[3] for b in line_boxes)
                                    clean_rect = fitz.Rect(40.0, y0 - 2.0, page_w - 40.0, y1 + 2.0)
                                    page.add_redact_annot(clean_rect, fill=(1, 1, 1))
                                    page.apply_redactions()

                                    font_name, font_file = _get_date_font()
                                    font_size = 7.2
                                    origin_y = y1 - 0.5

                                    if font_file:
                                        try:
                                            custom_font = fitz.Font(fontfile=font_file)
                                            text_w = custom_font.text_length(indo_date, fontsize=font_size)
                                        except Exception:
                                            text_w = fitz.get_text_length(indo_date, fontname="hebo", fontsize=font_size)
                                    else:
                                        text_w = fitz.get_text_length(indo_date, fontname="hebo", fontsize=font_size)

                                    center_x = (page_w - text_w) / 2.0

                                    photo_kwargs = {
                                        "fontsize": font_size,
                                        "fontname": font_name,
                                        "color": (0, 0, 0)
                                    }
                                    if font_file:
                                        photo_kwargs["fontfile"] = font_file

                                    page.insert_text((center_x, origin_y), indo_date, **photo_kwargs)
                                    res["photo_modified"] = True
                    except Exception as ex:
                        print(f"[WARN] OCR apply_date_change Photo error on page {p_idx}: {ex}")

        # Simpan ke temp file
        doc.save(temp_out_path, deflate=True)
        doc.close()

        if not os.path.isfile(temp_out_path):
            res["error"] = "Berkas sementara tidak terbentuk; tidak ada perubahan yang diterapkan."
            res["reason"] = res["error"]
            res["action"] = "Dilewati — berkas sumber tidak diubah."
            return res

        # Publikasi atomik tanpa penggantian bila nama berubah. Pemeriksaan
        # ``exists`` saja tidak cukup: tujuan bisa muncul tepat sebelum operasi
        # final, jadi mengandalkan primitif no-clobber (os.rename di Windows,
        # os.link di POSIX) yang menolak tujuan yang sudah ada.
        if os.path.exists(temp_out_path):
            if target_key == source_key:
                # Nama file sama: penggantian sumber memang diizinkan.
                os.replace(temp_out_path, pdf_path)
                res["source_removed"] = True
            else:
                try:
                    _publish_no_clobber(temp_out_path, final_pdf_path)
                except FileExistsError:
                    # Hanya bentrok nama yang menjadi konflik; PermissionError
                    # dan kegagalan tulis lain jatuh ke handler error di bawah.
                    try:
                        os.remove(temp_out_path)
                    except OSError:
                        pass
                    res["conflict"] = True
                    res["reason"] = "Nama tujuan muncul saat proses berjalan."
                    res["action"] = "Dilewati — berkas sumber dan tujuan tetap utuh."
                    res["error"] = res["reason"]
                    return res

                # Hapus sumber lama hanya setelah tujuan baru benar-benar tersimpan.
                try:
                    os.remove(pdf_path)
                    res["source_removed"] = True
                except OSError as rm_err:
                    res["warning"] = f"Tujuan baru tersimpan, tetapi berkas sumber lama gagal dihapus: {rm_err}"

        res["new_name"] = target_filename
        res["new_path"] = os.path.normpath(final_pdf_path)
        res["ok"] = True
    except Exception as e:
        # Kegagalan izin/tulis bukan bentrok nama: laporkan sebagai error tersendiri.
        res["error"] = str(e)
        res["reason"] = f"Gagal menulis atau mengubah berkas: {e}"
        res["action"] = "Dilewati — berkas sumber dan tujuan tetap utuh."
        if os.path.exists(temp_out_path):
            try:
                os.remove(temp_out_path)
            except Exception:
                pass
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass

    return res
