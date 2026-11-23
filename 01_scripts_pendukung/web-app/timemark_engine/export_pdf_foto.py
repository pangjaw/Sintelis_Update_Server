import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# pdfplumber hanya untuk CLI folder mode — lazy import agar tidak crash kalau pdfplumber belum terpasang
try:
    import pdfplumber
except ImportError as e:
    print(f"[ERROR] Modul 'pdfplumber' tidak ditemukan. Install dulu: pip install pdfplumber", file=sys.stderr)
    sys.exit(1)

import logging
from pypdf import PdfReader
from openpyxl import Workbook, load_workbook
import threading

# Bungkam log peringatan internal pypdf / pdfminer (seperti CMap broken line / odd-length hex)
# agar tidak membanjiri terminal log UI aplikasi
logging.getLogger("pypdf").setLevel(logging.ERROR)
logging.getLogger("pdfminer").setLevel(logging.ERROR)
logging.getLogger("pdfplumber").setLevel(logging.ERROR)

CSV_LOCK = threading.Lock()
BATCH_WRITTEN_LOCK = threading.Lock()


# ── Constants ───────────────────────────────────────────────────

STATION_TO_BTP = {
    "BOO": "BTP JAK", "CLT": "BTP JAK",
    "BJD": "BTP JAK",
    "BNR": "BTP BD",
    "BOP": "BTP BD", "BTT": "BTP BD", "CGB": "BTP BD",
    "COS": "BTP BD", "MSG": "BTP BD", "CCR": "BTP BD",
    "BOP-BTT": "BTP BD",
}

# Words to skip when scanning filename for station code
STATION_SKIP_WORDS = {
    'CDA', 'PDSE', 'OTB', 'PTLS', 'PTDS', 'PTPP', 'TLKM', 'GENTANIK',
    'CATU', 'DAYA', 'SERAT', 'OPTIK', 'RADIO', 'JPL', 'BNR', 'TLK',
    'PERAWATAN', 'BULANAN', 'CTS', 'CTC',
    'ELEKTRIK', 'TELEKOM', 'TELEKOMUNIKASI', 'PERSINYALAN', 'MULTIPLEX',
    'DATA', 'LOGGER', 'BANGUNAN', 'PANEL', 'DISPLAY', 'DALWAS', 'PERKA',
    'PESAWAT', 'TELEPON', 'SENTRAL', 'ANTAR', 'STASIUN', 'WARTA',
}

DEFAULT_INPUT_DIR = "./01_pdf_source"
DEFAULT_OUTPUT_DIR = "./03_photos_export"
ERROR_LOG_PATH = Path("logs/export_errors.xlsx")

def _log_error(pdf_name: str, category: str, funcloc_text: str, reason: str):
    """Append error row to logs/export_errors.xlsx."""
    try:
        ERROR_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        if ERROR_LOG_PATH.exists():
            wb = load_workbook(ERROR_LOG_PATH)
            ws = wb.active
        else:
            wb = Workbook()
            ws = wb.active
            ws.append(["pdf_name", "category", "funcloc_text", "reason", "timestamp"])
        from datetime import datetime
        ws.append([pdf_name, category, funcloc_text, reason, datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
        wb.save(ERROR_LOG_PATH)
    except Exception as exc:
        print(f"[WARN] Failed to write error log to {ERROR_LOG_PATH}: {exc}")


def _extract_date_suffix(pdf_name: str, target_lookup: dict | None = None, identifier: str | None = None) -> str | None:
    """Extract DD-MM suffix for WESEL folders.

    Priority:
    1. target_lookup[identifier] — match target date by DD proximity
    2. Fallback: date from source PDF filename (01_pdf_source)
    Returns '_DD-MM' or None if not found.
    """
    if target_lookup and identifier and identifier in target_lookup:
        suffixes = target_lookup[identifier]  # list of suffix strings
        if suffixes:
            # Extract DD from source filename for proximity matching
            src_m = re.search(r'(\d{2})-\d{2}-\d{4}', pdf_name)
            if src_m and len(suffixes) > 1:
                src_dd = int(src_m.group(1))
                # Find suffix with closest DD
                best = min(suffixes, key=lambda s: abs(int(s[1:3]) - src_dd))
                return best
            # Single suffix or no source DD — use first
            return suffixes[0]
    # Fallback: source PDF date
    m = re.search(r'(\d{2})-(\d{2})-\d{4}', pdf_name)
    if m:
        return f"_{m.group(1)}-{m.group(2)}"
    return None


def _build_wesel_target_lookup(target_dir: str = "02_pdf_target") -> dict[str, list[str]]:
    """Scan target PDFs for WESEL, return {identifier: ['_DD-MM', ...]} mapping.
    
    Each identifier can have multiple target dates (e.g. early-month + late-month).
    Example: 'PERAWATAN WESEL W67 BOP 04-11-2025.pdf' + 'W67 BOP 19-11-2025.pdf'
              → {'W67 BOP': ['_04-11', '_19-11']}
    """
    from collections import defaultdict
    lookup: dict[str, list[str]] = defaultdict(list)
    target_path = Path(target_dir)
    if not target_path.is_dir():
        return dict(lookup)
    
    for pdf_file in target_path.rglob("*.pdf"):
        name = pdf_file.name
        m = re.search(r'PERAWATAN\s+(?:WESEL|POINT\s+LOCK|PERINTANG|PELALAU)\s+(.+?)\s+(\d{2})-(\d{2})-(\d{4})\.pdf$', name, re.I)
        if not m:
            continue
        ident = m.group(1).strip()
        suffix = f"_{m.group(2)}-{m.group(3)}"
        if suffix not in lookup[ident]:
            lookup[ident].append(suffix)
    
    # Sort suffixes to ensure deterministic ordering
    for ident in lookup:
        lookup[ident].sort()
    
    return dict(lookup)


def original_images_by_name(reader: PdfReader, page_index: int, pdf_path: str | Path | None = None) -> dict[str, tuple[str, bytes]]:
    """Return mapping of image name stem -> (suffix, raw_bytes).
    Uses PyMuPDF (fitz) for ultra-fast, resilient extraction; falls back safely to pypdf."""
    result = {}

    # 1. Ekstraksi langsung via PyMuPDF (fitz) - cepat, langsung dari XObject tanpa memicu PIL UnidentifiedImageError
    if pdf_path:
        try:
            import pymupdf as fitz
            with fitz.open(str(pdf_path)) as doc:
                if 0 <= page_index < len(doc):
                    page = doc[page_index]
                    for img_info in page.get_images(full=True):
                        xref = img_info[0]
                        base_image = doc.extract_image(xref)
                        if base_image and "image" in base_image:
                            ext = base_image.get("ext", "jpg")
                            if not ext.startswith("."):
                                ext = f".{ext}"
                            if ext.lower() in (".jpeg", ".jpg"):
                                ext = ".jpg"
                            name = img_info[7] if len(img_info) > 7 and img_info[7] else f"img_{xref}"
                            stem = Path(name).stem
                            result[stem] = (ext, base_image["image"])
                            result[f"img_{xref}"] = (ext, base_image["image"])
                    if result:
                        return result
        except Exception:
            pass

    # 2. Fallback via pypdf dengan proteksi menyeluruh terhadap corrupted / non-standard images
    if reader and hasattr(reader, "pages") and 0 <= page_index < len(reader.pages):
        try:
            page = reader.pages[page_index]
            imgs = getattr(page, "images", None)
            if imgs is not None:
                for img in imgs:
                    try:
                        stem = Path(img.name).stem
                        suffix = Path(img.name).suffix or ".jpg"
                        if suffix.lower() not in (".jpg", ".jpeg", ".png"):
                            suffix = ".jpg"
                        result[stem] = (suffix, img.data)
                    except Exception:
                        continue
        except Exception:
            pass
    return result


def _render_page_and_crop(page: pdfplumber.page.Page, placement: dict,
                          resolution: int = 300, page_img=None) -> bytes:
    """Render a pdfplumber page and crop an image region. Returns JPEG bytes.

    Used as fallback when pypdf can't find original (inline images) or in --render-crop mode.
    """
    from PIL import Image
    from io import BytesIO

    if page_img is None:
        page_img = page.to_image(resolution=resolution)
    # placement has x0, top, x1, bottom in PDF points
    scale = resolution / 72.0
    crop_box = (
        float(placement['x0']) * scale,
        float(placement['top']) * scale,
        float(placement['x1']) * scale if 'x1' in placement else (float(placement['x0']) + float(placement.get('width', 0))) * scale,
        float(placement['bottom']) * scale if 'bottom' in placement else (float(placement['top']) + float(placement.get('height', 0))) * scale,
    )
    # Recompute x1, y1 from width/height if not present
    if 'x1' not in placement:
        crop_box = (
            float(placement['x0']) * scale,
            float(placement['top']) * scale,
            (float(placement['x0']) + float(placement.get('width', 0))) * scale,
            (float(placement['top']) + float(placement.get('height', 0))) * scale,
        )

    cropped = page_img.original.crop([int(v) for v in crop_box])
    buf = BytesIO()
    cropped.save(buf, format="JPEG", quality=95)
    return buf.getvalue()


DEFAULT_LOG_DIR = "./logs"
DEFAULT_START_PAGE = 2
DEFAULT_RESOLUTION = 220

def find_sap_mapping():
    for p in [Path("config/sap_station_mapping.json"), Path("sap_station_mapping.json")]:
        if p.exists():
            return str(p)
    return "./sap_station_mapping.json"

SAP_MAPPING_PATH = find_sap_mapping()

# ── Station name → code (for matching 2025 PDF location to 2026 PDF folder) ──
STATION_NAME_TO_CODE = {
    "BOGOR": "BOO",
    "CILEBUT": "CLT",
    "BOGORPALEDANG": "BOP",
    "BATUTULIS": "BTT",
    "BOJONGGEDE": "BJD",
    "CIGOMBONG": "CGB",
    "CIOMAS": "COS",
    "MASENG": "MSG",
    "CICURUG": "CCR",
    "DEPOK": "BOO",  # PTLS Depok is actually Bogor (wrong placement by pusat)
}


@dataclass
class AssetRow:
    page_number: int
    code: str
    title: str
    asset_type: str
    detail: str
    top: float
    station: str = "UNKNOWN"
    funcloc: str = ""


# ── Category Detection from Filename ────────────────────────────

def _detect_ws_bs_category(text: str) -> str | None:
    """Deteksi kategori folder mandiri untuk Waystation & Basestation beserta periodenya."""
    up = str(text or "").upper()
    if "WAYSTATION" in up or "WAY STATION" in up:
        if "3 BULANAN" in up or "3BL" in up:
            return "WAYSTATION 3 BULANAN"
        if "6 BULANAN" in up or "6BL" in up:
            return "WAYSTATION 6 BULANAN"
        if "1 TAHUNAN" in up or "TAHUNAN" in up:
            return "WAYSTATION 1 TAHUNAN"
        return "WAYSTATION 3 BULANAN"
    if "BASESTATION" in up or "BASE STATION" in up:
        if "6 BULANAN" in up or "6BL" in up:
            return "BASESTATION 6 BULANAN"
        if "3 BULANAN" in up or "3BL" in up:
            return "BASESTATION 3 BULANAN"
        if "1 TAHUNAN" in up or "TAHUNAN" in up:
            return "BASESTATION 1 TAHUNAN"
        return "BASESTATION 6 BULANAN"
    return None


def _extract_pdf_date_ymd(pdf_name: str, page1_text: str = "") -> tuple[str, str, str] | None:
    """Ekstrak (dd, mm, yyyy) dari nama file PDF atau fallback teks halaman 1."""
    m = re.search(r'(\d{2})[-_](\d{2})[-_](\d{4})', pdf_name or "")
    if m:
        return m.group(1), m.group(2), m.group(3)
    m_iso = re.search(r'(\d{4})[-_](\d{2})[-_](\d{2})', pdf_name or "")
    if m_iso:
        return m_iso.group(3), m_iso.group(2), m_iso.group(1)
    if page1_text:
        m_p1_iso = re.search(r'Tanggal\s*[:\n\s]+(\d{4})-(\d{2})-(\d{2})', page1_text, re.I)
        if m_p1_iso:
            return m_p1_iso.group(3), m_p1_iso.group(2), m_p1_iso.group(1)
        m_p1_dmy = re.search(r'Tanggal\s*[:\n\s]+(\d{2})[/-](\d{2})[/-](\d{4})', page1_text, re.I)
        if m_p1_dmy:
            return m_p1_dmy.group(1), m_p1_dmy.group(2), m_p1_dmy.group(3)
    return None


INDONESIAN_MONTHS_FOLDER = {
    1: "01. JANUARI",
    2: "02. FEBRUARI",
    3: "03. MARET",
    4: "04. APRIL",
    5: "05. MEI",
    6: "06. JUNI",
    7: "07. JULI",
    8: "08. AGUSTUS",
    9: "09. SEPTEMBER",
    10: "10. OKTOBER",
    11: "11. NOVEMBER",
    12: "12. DESEMBER",
}


def split_export_base_and_subdir(root_path: Path, default_subdir: str = "03_export_foto") -> tuple[Path, str]:
    """Pisahkan parent root workspace dan nama subfolder foto (03_export_foto / 04_photos_edited)."""
    bname = root_path.name.lower()
    if bname in (
        "03_export_foto",
        "03_photos_export",
        "04_photos_edited",
        "04_foto_edited",
        "03_photos_cropped_temp",
        "05_pdf_merged",
    ):
        return root_path.parent, root_path.name
    return root_path, default_subdir


def resolve_pdf_period_map(pdf_paths: list[Path]) -> tuple[dict[Path, str], bool, bool]:
    """Petakan tiap PDF ke subfolder periode relatif ('' bila 1 bulan/tahun, 'MM. BULAN' bila >1 bulan, 'YYYY/MM. BULAN' bila lintas tahun)."""
    if not pdf_paths:
        return {}, False, False

    def _scan_one(p: Path):
        ymd = _extract_pdf_date_ymd(p.name, "")
        if not ymd:
            try:
                import pymupdf as fitz
                with fitz.open(str(p)) as doc:
                    if len(doc) > 0:
                        p1 = doc[0].get_text() or ""
                        ymd = _extract_pdf_date_ymd(p.name, p1)
            except Exception:
                try:
                    rdr = PdfReader(str(p))
                    if rdr.pages:
                        p1 = rdr.pages[0].extract_text() or ""
                        ymd = _extract_pdf_date_ymd(p.name, p1)
                except Exception:
                    ymd = None
        return p, ymd

    import concurrent.futures
    if len(pdf_paths) <= 4:
        scanned = [_scan_one(p) for p in pdf_paths]
    else:
        max_w = min(8, len(pdf_paths))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_w) as ex:
            scanned = list(ex.map(_scan_one, pdf_paths))

    valid_yms: set[tuple[str, int]] = set()
    distinct_years: set[str] = set()
    per_pdf_ym: dict[Path, tuple[str, int] | None] = {}

    for p, ymd in scanned:
        if ymd:
            _, mm_s, yyyy_s = ymd
            try:
                mm_i = int(mm_s)
                if 1 <= mm_i <= 12:
                    per_pdf_ym[p] = (yyyy_s, mm_i)
                    valid_yms.add((yyyy_s, mm_i))
                    distinct_years.add(yyyy_s)
                    continue
            except ValueError:
                pass
        per_pdf_ym[p] = None

    cross_year = len(distinct_years) > 1
    multi_month = len(valid_yms) > 1 or cross_year

    if not multi_month:
        return {p: "" for p in pdf_paths}, False, False

    pdf_to_prefix: dict[Path, str] = {}
    for p in pdf_paths:
        ym = per_pdf_ym.get(p)
        if not ym:
            pdf_to_prefix[p] = "TANPA_TANGGAL"
            continue
        yyyy_s, mm_i = ym
        month_dir = INDONESIAN_MONTHS_FOLDER.get(mm_i, f"{mm_i:02d}")
        pdf_to_prefix[p] = f"{yyyy_s}/{month_dir}" if cross_year else month_dir

    return pdf_to_prefix, True, cross_year


def discover_period_workspaces(base_root: Path, expected_subdir: str = "03_export_foto") -> list[tuple[str, Path]]:
    """Temukan workspace bulanan/tahunan (MM. BULAN atau YYYY/MM. BULAN) di bawah base_root bila ada."""
    month_pat = re.compile(r"^\d{2}\.\s+(?:JANUARI|FEBRUARI|FEBUARI|MARET|APRIL|MEI|JUNI|JULI|AGUSTUS|SEPTEMBER|OKTOBER|NOVEMBER|DESEMBER)$", re.I)
    year_pat = re.compile(r"^(?:19|20)\d{2}$")
    found: list[tuple[str, Path]] = []
    if not base_root.is_dir():
        return found

    for ent in sorted(base_root.iterdir(), key=lambda x: x.name):
        if not ent.is_dir():
            continue
        if month_pat.match(ent.name):
            sub_cand = ent / expected_subdir
            if sub_cand.is_dir() or expected_subdir == "03_export_foto" and (ent / "03_photos_export").is_dir():
                found.append((ent.name, ent))
        elif year_pat.match(ent.name):
            for sub in sorted(ent.iterdir(), key=lambda x: x.name):
                if sub.is_dir() and month_pat.match(sub.name):
                    sub_cand = sub / expected_subdir
                    if sub_cand.is_dir() or (expected_subdir == "03_export_foto" and (sub / "03_photos_export").is_dir()):
                        found.append((f"{ent.name}/{sub.name}", sub))
    return found


def _resolve_dated_identifier(
    base_ident: str | None,
    category: str,
    pdf_name: str,
    page1_text: str = "",
    multi_date_lookup: dict | None = None,
    period_prefix: str = "",
) -> str | None:
    """Tambahkan suffix tanggal (_DD-MM atau _DD-MM-YYYY jika lintas tahun) bila terdeteksi multi-tanggal."""
    if not base_ident or not multi_date_lookup:
        return base_ident

    if isinstance(multi_date_lookup, dict) and "counts" in multi_date_lookup:
        counts = multi_date_lookup.get("counts") or {}
        years_map = multi_date_lookup.get("years") or {}
        dates_map = multi_date_lookup.get("dates") or {}
    else:
        counts = multi_date_lookup
        years_map = {}
        dates_map = {}

    def _lookup(mapping):
        return (
            mapping.get((period_prefix, category, base_ident))
            if (period_prefix, category, base_ident) in mapping
            else mapping.get((category, base_ident))
        )

    # Suffix = penanda WAKTU KERJA berbeda. Tanggal yang sama (misal 2 PDF duplikat
    # per aset) tidak boleh memunculkan suffix hanya karena jumlah PDF dua.
    if dates_map:
        dates_for_key = _lookup(dates_map)
        if dates_for_key is not None and len(dates_for_key) <= 1:
            return base_ident
    else:
        # Kompatibilitas dengan pemanggil lama yang hanya mengirim `counts`.
        cnt = _lookup(counts) or 0
        if cnt <= 1:
            return base_ident

    yrs = _lookup(years_map) or set()

    ymd = _extract_pdf_date_ymd(pdf_name, page1_text)
    if not ymd:
        return base_ident

    dd, mm, yyyy = ymd
    suffix = f"_{dd}-{mm}-{yyyy}" if (yrs and len(yrs) > 1) else f"_{dd}-{mm}"
    part_m = re.search(r'\((2|3|4)\)', pdf_name or "")
    if part_m:
        suffix = f"{suffix}_part{part_m.group(1)}"
    return f"{base_ident}{suffix}"


def detect_category_from_filename(pdf_name: str) -> str:
    """Detect asset category folder name from PDF filename.

    Priority order (more specific first — check substrings in this order):
    1. PTPP/PTDS/PTLS/PDSE/CDA explicit codes in filename
    2. "DI PINTU PERLINTASAN" / "DI LUAR STASIUN" / "DI STASIUN"
    3. "TLKM JPL" / "GENTANIK" → PTPP
    4. "JPL" standalone → JPL
    5. "CDA" / "CATU DAYA" → CATUDAYA
    6. "PDSE" / "PERSINYALAN ELEKTRIK" → PDSE
    7. "CTC-CTS" → CTS
    8. "SERAT OPTIK" / "OTB" / "FIBER OPTIK" → SERAT OPTIK
    9. "MULTIPLEX" / "MUX" / "TOWER TLK" → PTLS
    10. "BANGUNAN" / "DATA LOGGER" → PDSE
    """
    name = pdf_name.upper()

    # ── Explicit Waystation & Basestation categories (sebelum PTLS/DI STASIUN) ──
    ws_bs_cat = _detect_ws_bs_category(name)
    if ws_bs_cat:
        return ws_bs_cat

    # ── Explicit code in filename (most reliable) ──
    if "PTPP" in name:
        return "PTPP"
    if "PTDS" in name:
        return "PTDS"
    if "PTLS" in name:
        return "PTLS"

    # ── Long-form Telekomunikasi phrases ──
    if "DI PINTU PERLINTASAN" in name or "PERALATAN TELEKOMUNIKASI DI PINTU PERLINTASAN" in name:
        return "PTPP"
    if "DI LUAR STASIUN" in name:
        return "PTLS"
    if "DI STASIUN" in name:
        return "PTDS"

    # ── TLKM + JPL / Gentanik → PTPP ──
    if ("TLKM" in name and "JPL" in name) or "GENTANIK" in name:
        return "PTPP"

    # ── Catu Daya ── (prioritized before SERAT OPTIK & JPL: avoid misclass "ER SINYAL" etc)
    if "CDA" in name or "CATU DAYA" in name or "CATUDAYA" in name:
        return "CATUDAYA"

    # ── Serat Optik / OTB ── (before JPL: SERAT OPTIK files may mention JPL locations)
    if "SERAT OPTIK" in name or "FIBER OPTIK" in name or "OTB" in name:
        return "SERAT OPTIK"

    # ── Standalone JPL / PINTU PERLINTASAN ──
    if "PINTU PERLINTASAN" in name or re.search(r'(?<![A-Z])JPL(?![A-Z])', name) or "_JPL_" in name:
        return "JPL"

    # ── WESEL ── (before PDSE: WESEL filenames may contain "elektrik" but are not PDSE)
    if ("WESEL" in name or "POINT LOCK" in name or "PERINTANG" in name or "PELALAU" in name) and "PERSINYALAN" not in name:
        return "WESEL"

    # ── SINYAL / PERAGA SINYAL ── (before PDSE to avoid "elektrik" clash)
    if "PERAGA SINYAL" in name:
        return "SINYAL"
    if "SINYAL" in name and "PERSINYALAN" not in name:
        return "SINYAL"

    # ── AXLE COUNTER ──
    if "AXLE COUNTER" in name or " AXC " in name:
        return "AXC"

    # ── PDSE ──
    if "PDSE" in name or "PERSINYALAN ELEKTRIK" in name:
        return "PDSE"

    # ── CTC-CTS / CTS ──
    if "CTC-CTS" in name or ("CTC" in name and "CTS" in name) or re.search(r'(?<![A-Z])CTS(?![A-Z])', name):
        return "CTS"

    # ── PTLS fallbacks ──
    if "MULTIPLEX" in name or "MUX" in name or "TOWER TLK" in name:
        return "PTLS"

    # ── PDSE fallbacks ──
    if "BANGUNAN" in name or "DATA LOGGER" in name:
        return "PDSE"

    # ── PTLS extra: RADIO BASESTATION / WAYSTATION / SISTEM WAYSTATION ──
    if ("RADIO" in name and ("BASESTATION" in name or "WAY" in name or "WAYSTATION" in name)) \
       or "WAYSTATION" in name or "WAY STATION" in name:
        return "PTLS"

    return "UNKNOWN"


# ── Helpers ─────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export foto dokumentasi dari PDF berdasarkan aset dan label persen."
    )
    parser.add_argument(
        "paths", nargs="*",
        help="PDF yang diproses. Jika kosong, script akan ambil semua PDF dari --input.",
    )
    parser.add_argument("--input", default=DEFAULT_INPUT_DIR,
                        help=f"Folder PDF input (2026). Default: {DEFAULT_INPUT_DIR}")
    parser.add_argument("--target-dir", default="02_pdf_target",
                        help="Folder PDF target (2025) untuk lookup tanggal WESEL. Default: 02_pdf_target")
    parser.add_argument("--output", default=DEFAULT_OUTPUT_DIR,
                        help=f"Folder output. Default: {DEFAULT_OUTPUT_DIR}")
    parser.add_argument("--log-dir", default=DEFAULT_LOG_DIR,
                        help=f"Folder log. Default: {DEFAULT_LOG_DIR}")
    parser.add_argument("--start-page", type=int, default=DEFAULT_START_PAGE,
                        help="Nomor halaman awal scan aset. Default: 2")
    parser.add_argument("--resolution", type=int, default=DEFAULT_RESOLUTION,
                        help="Resolusi render (default: 220, atau 300 saat --render-crop aktif).")
    parser.add_argument("--sap-mapping", default=SAP_MAPPING_PATH,
                        help=f"Path ke file mapping SAP. Default: {SAP_MAPPING_PATH}")
    parser.add_argument("--split-multi-asset", action="store_true",
                        help="Mode mapping multi asset per lokasi.")
    parser.add_argument("--render-crop", action="store_true",
                        help="Mode crop render halaman PDF (300 DPI) agar teks/watermark yang melayang di atas foto ikut terbawa.")
    parser.add_argument("--period-filter", default="",
                        help="Filter pemrosesan hanya untuk subfolder periode tertentu (misal '01. JANUARI' atau '2025/01. JANUARI').")
    return parser.parse_args()


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def list_pdf_files(folder: Path) -> list[Path]:
    if not folder.exists():
        return []
    EXCLUDE = {"backups", "_temp_merged", "05_pdf_merged", "03_export_foto", "03_photos_export", "04_photos_edited", "04_foto_edited", ".git", "node_modules"}
    return sorted(
        [p for p in folder.rglob("*.pdf") if not any(x in p.parts for x in EXCLUDE) and p.is_file()]
    )


def normalize_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def sanitize_segment(text: str) -> str:
    text = normalize_spaces(text)
    text = "".join("_" if ord(char) < 32 else char for char in text)
    text = re.sub(r'[<>:"\/\\|?*]', "_", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text or "UNKNOWN"


def load_sap_mapping(path: str) -> dict:
    if not path or not os.path.exists(path):
        candidate = os.path.join(os.path.dirname(__file__), "sap_station_mapping.json")
        if os.path.exists(candidate):
            path = candidate
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        mapping = {}
        for floc, info in data.items():
            mapping[floc] = info.get("station", "UNKNOWN")
        return mapping
    except FileNotFoundError:
        print(f"[WARNING] SAP mapping not found at {path}.")
        return {}
    except json.JSONDecodeError as e:
        print(f"[WARNING] Invalid JSON in SAP mapping: {e}")
        return {}


def detect_asset_type(code: str, title: str) -> str:
    upper = f"{code} {title}".upper()
    if code.startswith("AXL"):
        return "AXC"
    if code.startswith("WSL"):
        return "WESEL"
    if code.startswith("CDA"):
        return "CATU_DAYA"
    if code.startswith("SIN"):
        return "SINYAL"
    if code.startswith("JPL"):
        return "PINTU_PERLINTASAN"
    if code.startswith("TLK") or code.startswith("TWR") or code.startswith("OTB"):
        if "BANGUNAN" in upper or "DATA LOGGER" in upper:
            return "PDSE"
        return "TELEKOMUNIKASI"
    if code.startswith("CTC") or "CTC" in upper or "CTS" in upper or "DALWAS" in upper:
        return "CTS"
    if code.startswith("INB"):
        return "PDSE"  # INB = interlocking/blok equipment → PDSE
    if code.startswith("TRA"):
        if "BANGUNAN" in upper or "DATA LOGGER" in upper:
            return "PDSE"
        if "MULTIPLEX" in upper or "MUX" in upper:
            return "PTLS"
        if "OTB" in upper:
            return "SERAT OPTIK"
        return "UNKNOWN"
    if "AXLE COUNTER" in upper:
        return "AXC"
    if "WESEL" in upper:
        return "WESEL"
    if "CATU DAYA" in upper:
        return "CATU_DAYA"
    if "SINYAL" in upper:
        return "SINYAL"
    if "PINTU PERLINTASAN" in upper:
        return "PINTU_PERLINTASAN"
    if "TELEKOMUNIKASI" in upper or "RADIO" in upper or "SERAT OPTIK" in upper or "OTB" in upper:
        return "TELEKOMUNIKASI"
    if "BANGUNAN" in upper or "DATA LOGGER" in upper:
        return "PDSE"
    if "MULTIPLEX" in upper:
        return "PTLS"
    return "UNKNOWN"


def extract_detail(title: str, asset_type: str) -> str:
    original = normalize_spaces(title)

    def after(marker: str) -> str | None:
        match = re.search(re.escape(marker), original, flags=re.IGNORECASE)
        if not match:
            return None
        return normalize_spaces(original[match.end():]).lstrip(": -")

    detail = None
    if asset_type == "AXC":
        detail = after("COUNTER")
    elif asset_type == "WESEL":
        detail = after("ELEKTRIK")
    elif asset_type == "SINYAL":
        detail = after("ELEKTRIK") or after("SINYAL MUKA") or after("SINYAL")
    elif asset_type == "CATU_DAYA":
        detail = after("CATU DAYA") or after("UPS") or after("BATTERE") or after("GENSET")
    elif asset_type == "PINTU_PERLINTASAN":
        detail = after("PINTU PERLINTASAN") or after("JPL")
    elif asset_type == "TELEKOMUNIKASI":
        detail = after("TELEKOMUNIKASI") or after("RADIO") or after("WAYSTATION") or after("SERAT OPTIK")
    elif asset_type == "CTS":
        detail = after("CTC") or after("PERALATAN") or original

    if not detail:
        detail = original

    res = sanitize_segment(detail)
    if res == "ZP 41B BOO":
        res = "ZP 41 BOO"
    if res == "J12B MSG":
        res = "J12 MSG"
    return res


def extract_station_from_description(desc: str, sap_mapping: dict, funcloc: str) -> str:
    if funcloc and funcloc in sap_mapping:
        station = sap_mapping[funcloc]
        if '-' in station:
            for part in station.split('-'):
                if part in STATION_TO_BTP:
                    return part
        return station

    STATION_NAME_MAP = {
        "BATU TULIS": "BTT", "BOGOR PALEDANG": "BOP", "BOGOR": "BOO",
        "CILEBUT": "CLT", "CIGOMBONG": "CGB", "CIOMAS": "COS", "MASENG": "MSG",
    }
    CODE_ALIASES = {"CS": "COS"}
    station_codes = {"BOO", "BOP", "BTT", "CLT", "MSG", "CGB", "BJD", "CCR", "COS", "CS", "BNR"}

    words = normalize_spaces(desc).split()
    for word in words:
        if word in station_codes:
            return CODE_ALIASES.get(word, word)
    for word in words:
        for part in word.split("-"):
            if part in station_codes:
                return CODE_ALIASES.get(part, part)
    for full_name, code in STATION_NAME_MAP.items():
        if full_name in desc.upper():
            return code
    return "UNKNOWN"


def extract_asset_rows(page: pdfplumber.page.Page, sap_mapping: dict) -> list[AssetRow]:
    lines: defaultdict[float, list[dict]] = defaultdict(list)
    for word in page.extract_words(use_text_flow=True):
        lines[round(float(word["top"]), 1)].append(word)

    rows: list[AssetRow] = []
    code_pattern = re.compile(r"^[A-Z]{2,4}\d{4,}$")

    for top in sorted(lines):
        words = sorted(lines[top], key=lambda w: float(w["x0"]))
        code_index = None
        code = None
        for idx, word in enumerate(words):
            if code_pattern.match(word["text"]):
                code_index = idx
                code = word["text"]
                break
        if code_index is None or not code:
            continue

        title = normalize_spaces(" ".join(word["text"] for word in words[code_index + 1:])).lstrip(": -")
        if not title:
            continue

        asset_type = detect_asset_type(code, title)
        detail = extract_detail(title, asset_type)
        station = extract_station_from_description(title, sap_mapping, code)

        rows.append(AssetRow(
            page_number=page.page_number, code=code, title=title,
            asset_type=asset_type, detail=detail, top=top,
            station=station, funcloc=code,
        ))
    return rows





# ── Station from Filename ───────────────────────────────────────

def extract_station_from_filename(pdf_name: str) -> str | None:
    """Cari kode station dari nama file PDF setelah kata PERAWATAN.

    Contoh:
      '2026-1_Boo_PERAWATAN_CDA_BOP_11-01-2026.pdf' → 'BOP'
      'Perawatan CDA RADIO BOO 08-01-2026.pdf' → 'BOO'
      '08-03-2026_PERAWATAN CATU DAYA 1 BULANAN_Bogor.pdf' → 'BOO'
    """
    name = pdf_name.replace('.pdf', '').strip()
    m = re.search(r'PERAWATAN[^A-Za-z]*', name, re.IGNORECASE)
    if not m:
        return None
    after = name[m.end():]
    tokens = re.split(r'[_\s]+', after)
    for t in tokens:
        t = t.strip('( ).,;-')
        if not t or len(t) <= 1:
            continue
        if re.match(r'^\d+$', t):
            continue
        upper = t.upper()
        if upper in STATION_SKIP_WORDS:
            continue

        # Check if this is a full station name (e.g. "BOGOR")
        STATION_NAME_MAP = {
            "BATU TULIS": "BTT", "BATUTULIS": "BTT",
            "BOGOR PALEDANG": "BOP", "BOGORPALEDANG": "BOP",
            "BOGOR": "BOO", "CILEBUT": "CLT", "CIGOMBONG": "CGB",
            "CIOMAS": "COS", "MASENG": "MSG",
        }
        if upper in STATION_NAME_MAP:
            return STATION_NAME_MAP[upper]

        if upper in STATION_TO_BTP:
            if '-' in upper:
                for part in upper.split('-'):
                    if part in STATION_TO_BTP:
                        return part
            return upper
    return None


def normalize_jpl_identifier(ident: str) -> str:
    """Normalize JPL identifier: convert full station names to codes, sort multi-station order.
    
    Examples:
        'JPL 15 MASENG' -> 'JPL 15 MSG'
        'JPL 28 CLT-BOO' -> 'JPL 28 BOO-CLT'  (alphabetical sort)
        'JPL BNR BOP - BTT' -> 'JPL BNR BOP-BTT'  (joined + sorted)
        'JPL 27 BOO-CLT' -> 'JPL 27 BOO-CLT'  (already sorted)
    """
    NAME_TO_CODE = {k: v for k, v in STATION_NAME_TO_CODE.items()}
    for code in STATION_TO_BTP:
        if '-' not in code:
            NAME_TO_CODE[code] = code
    
    parts = ident.split()
    if len(parts) < 3:
        return ident
    
    # Second part may be a number (JPL 28) or a name (JPL BNR)
    prefix = ' '.join(parts[:2])  # "JPL NN" or "JPL BNR"
    station_raw = ' '.join(parts[2:])  # "BOP - BTT" or "CLT-BOO" or "MASENG"
    
    # Normalize spaced dashes: "BOP - BTT" -> "BOP-BTT"
    station_raw = re.sub(r'\s*-\s*', '-', station_raw)
    
    # Split multi-station
    stations = station_raw.split('-')
    normalized = []
    for s in stations:
        upper = s.upper().strip()
        mapped = NAME_TO_CODE.get(upper, upper)
        if mapped == 'CS':
            mapped = 'COS'
        normalized.append(mapped)
    
    normalized.sort()
    return f"{prefix} {'-'.join(normalized)}"


def extract_identifier(funcloc_text: str, category: str, split_multi_asset: bool = False) -> str | None:
    """Extract folder identifier from Funcloc/asset description line."""

    # ── Auto-detect category from funcloc prefix if UNKNOWN ──
    if category == "UNKNOWN":
        txt = funcloc_text.strip().upper()
        if txt.startswith("WSL"): category = "WESEL"
        elif txt.startswith("SIN"): category = "SINYAL"
        elif txt.startswith("AXL"): category = "AXC"
        elif "ER " in txt and ("BOGOR" in txt or "CILEBUT" in txt or "BATU TULIS" in txt):
            category = "SERAT OPTIK"
        elif "JPL" in txt:
            category = "JPL"
    
    # ── 2026 (nama lokasi) → 2025 (kode stasiun) mapping for SERAT OPTIK ──
    SERAT_OPTIK_IDENT_MAP_2026_TO_2025 = {
        "ER BOGOR":              "ER SINYAL BOO",
        "ER CILEBUT":            "ER SINYAL CLT",
        "ER BATU TULIS":         "ER SINYAL BTT",
        "ER BOGOR PALEDANG":     "ER SINYAL BOP",
        "ER RADIO CIOMAS":       "ER TELKOM CIOMAS",
        "ER TELKOM BATU TULIS":  "ER TELKOM BTT",
        "ER CIOMAS":             "ER SINYAL IB COS",
        "ER CIGOMBONG":          "ER SINYAL IB CGB",
        "ER MASENG":             "ER SINYAL MSG",
        "ER TELKOM MASENG":      "ER TELKOM MSG",
        "ER TELKOM CIGOMBONG":   "ER TELKOM CGB",
        "ER TELKOM BOGOR":       "RUANG RADIO BOO",
    }
    
    if category in ("JPL", "PTPP"):
        # Fix broken letter spaces from OCR/pdfplumber (e.g. "BN RB OP- B TT" -> "BNR BOP-BTT")
        cleaned_text = re.sub(r'B\s*N\s*R\s*', 'BNR ', funcloc_text, flags=re.I)
        cleaned_text = re.sub(r'B\s*O\s*P\s*', 'BOP ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'B\s*T\s*T\s*', 'BTT ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'B\s*J\s*D\s*', 'BJD ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'B\s*O\s*O\s*', 'BOO ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'C\s*L\s*T\s*', 'CLT ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'C\s*G\s*B\s*', 'CGB ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'C\s*O\s*S\s*', 'COS ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'M\s*S\s*G\s*', 'MSG ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'C\s*C\s*R\s*', 'CCR ', cleaned_text, flags=re.I)
        cleaned_text = re.sub(r'\s+', ' ', cleaned_text).strip()
        cleaned_text = re.sub(r'\s*-\s*', '-', cleaned_text)

        # First try: named JPL (e.g. "JPL BNR BOP - BTT" from "JPL10489 : PESAWAT TELEPON JPL BNR BOP - BTT")
        desc_part = cleaned_text.split(":", 1)[1].strip() if ":" in cleaned_text else cleaned_text
        desc_part = re.sub(r'\s*ELEKTRIK\s*', ' ', desc_part).strip()
        desc_part = re.sub(r'\s*ELEKTRONIK\s*', ' ', desc_part).strip()
        STATION_RE = r'(?:BOO|CLT|BJD|BOP|BTT|CGB|COS|CS|MSG|CCR)'
        STATIONS_RE = STATION_RE + r'(?:\s*-\s*' + STATION_RE + r')*'
        # Match: JPL <2-3 letter name> <station codes>
        m = re.search(r'\bJPL\s+([A-Z]{2,3})\s+(' + STATIONS_RE + r')\b', desc_part, re.I)
        if m:
            jpl_name = m.group(1).upper()
            stations_raw = m.group(2).strip()
            if jpl_name not in ("NO", "ELE", "OPT", "FO", "IB"):
                # Named JPL: "BNR BOP - BTT" → normalize to "JPL BNR BOP-BTT"
                raw = f"JPL {jpl_name} {stations_raw}"
                return normalize_jpl_identifier(raw)
        # Second try: "NO 28 CLT-BOO" pattern
        m = re.search(r'(?:NO|JPL)\s*(\d{1,3}[A-Z]?\s+[A-Za-z]{2,3}(?:\s*-\s*[A-Za-z]{2,3})?)', cleaned_text, re.I)
        if m:
            raw = f"JPL {m.group(1).strip()}"
            return normalize_jpl_identifier(raw)
        # Match named JPL anywhere: "JPL BNR BOP-BTT"
        m_named = re.search(r'\bJPL\s+([A-Z]{2,3})\s+([A-Za-z]{2,3}(?:\s*-\s*[A-Za-z]{2,3})?)\b', cleaned_text, re.I)
        if m_named and m_named.group(1).upper() not in ("NO", "ELE", "OPT", "FO", "IB"):
            raw = f"JPL {m_named.group(1).upper()} {m_named.group(2)}"
            return normalize_jpl_identifier(raw)
        # Fallback: strip funcloc prefix, then look for JPL number in description
        desc_clean = re.sub(r'^JPL\d+\s*:\s*', '', cleaned_text).strip()
        m2 = re.search(r'\bJPL\s+(\d{1,3}[A-Z]?)\b', desc_clean, re.I)
        if m2:
            return f"JPL {m2.group(1)}"
        # Some PTPP records have only a numeric funcloc plus station name,
        # e.g. "JPL10514 : SENTRANIK PPKA BTT" → "JPL BTT".
        station = re.search(r'\b(BOO|CLT|BJD|BOP|BTT|CGB|COS|CS|MSG|CCR)\b', desc_clean, re.I)
        if station:
            code = station.group(1).upper()
            return f"JPL {'COS' if code == 'CS' else code}"
        return None
    
    if category == "SERAT OPTIK":
        m = re.search(r'OTB\s+(?:FO\s+)?(?:\d+\s+)?(.+)', funcloc_text, re.I)
        if m:
            raw = m.group(1).strip()
            return SERAT_OPTIK_IDENT_MAP_2026_TO_2025.get(raw, raw)
        return None
    
    if category == "WESEL":
        # "WSL11086 : PENGGERAK WESEL W31D BOO" → "W31D BOO"
        desc = re.sub(r'^WSL\d+\s*:\s*', '', funcloc_text).strip()
        m = re.search(r'\b(W\d+[A-Z]?\d*)\b', desc, re.I)
        if m:
            w_code = m.group(1)
            codes = re.findall(r'\b(BOO|CLT|BJD|BOP|BTT|CGB|CS|COS|MSG|CCR)\b', desc, re.I)
            if codes:
                station = "-".join(c.upper() for c in codes).replace("CS", "COS")
            else:
                station = "UNKNOWN"
            return f"{w_code} {station}"
        return None

    if category == "AXC":
        # "AXL11584 : AXLE COUNTER ZP 201B CCR - MSG" → "ZP 201B MSG"
        desc = re.sub(r'^AXL\d+\s*:\s*', '', funcloc_text).strip()
        m = re.search(r'\bZP\s*(\d+[A-Z]?)\b', desc, re.I)
        if m:
            zp = f"ZP {m.group(1)}"
            codes = re.findall(r'\b(BOO|CLT|BJD|BOP|BTT|CGB|CS|COS|MSG|CCR)\b', desc, re.I)
            if codes:
                station = "-".join(c.upper() for c in codes).replace("CS", "COS")
            else:
                station = "UNKNOWN"
            return f"{zp} {station}"
        return None

    if category == "SINYAL":
        # "SIN11704 : SINYAL MASUK J10 BOO" -> "J10 BOO"
        # "SIN11775 : SINYAL ULANG BLOK UB.101 BJD-CLT" -> "UB101 CLT"
        desc = re.sub(r'^SIN\d+\s*:\s*', '', funcloc_text).strip()
        m = re.search(
            r'\b(JL\.?\s*\d+[A-Z]?|J\.?\d+[A-Z]?|L\.?\d+[A-Z]?|MJ\.?\d+[A-Z]?|'
            r'B\.?\d+[A-Z]?|UB\.?\d+[A-Z]?|MB\.?\d+[A-Z]?|UJ\.?\d+[A-Z]?)\b',
            desc, re.I
        )
        if m:
            sig_code = m.group(1).replace('.', '').replace(' ', '')
            codes = re.findall(r'\b(BOO|CLT|BJD|BOP|BTT|CGB|CS|COS|MSG|CCR)\b', desc, re.I)
            if codes:
                station = "-".join(c.upper() for c in codes).replace("CS", "COS")
            else:
                station = "UNKNOWN"
            return f"{sig_code} {station}"
        return None

    if category.startswith("WAYSTATION") or category.startswith("BASESTATION"):
        desc = re.sub(
            r'^(?:TRA|TLK|TWR|INB|CDA|JPL|CTC|OTB|GEN|BNR|SIN|WSL|AXL)[0-9OIlBS\d]{3,}\s*:\s*',
            '',
            funcloc_text.strip(),
            flags=re.I,
        )
        desc = re.sub(r'\s+', ' ', desc).strip()
        return desc or None

    # All others: extract station code + RADIO prefix
    codes = re.findall(r'\b(BOO|CLT|BJD|BOP|BTT|CGB|CS|COS|MSG|CCR)\b', funcloc_text, re.I)
    if not codes:
        fn_upper = funcloc_text.upper()
        for full_st, st_code in [
            ("BOGOR PALEDANG", "BOP"), ("BATU TULIS", "BTT"), ("BATUTULIS", "BTT"),
            ("BOJONGGEDE", "BJD"), ("BOJONG GEDE", "BJD"), ("CIGOMBONG", "CGB"),
            ("CICURUG", "CCR"), ("CILEBUT", "CLT"), ("CIOMAS", "COS"),
            ("MASENG", "MSG"), ("BOGOR", "BOO"),
        ]:
            if full_st in fn_upper:
                codes = [st_code]
                break
    if not codes:
        return None
    
    has_radio = bool(re.search(r'\bRADIO\b', funcloc_text, re.I))
    code = codes[0].upper()
    if code == "CS": code = "COS"
    return f"RADIO_{code}" if has_radio else code


def extract_funcloc_from_text(text: str) -> str | None:
    """Find Funcloc line in page text: prefix like TRA12345, CDA12345, INB12345, etc."""
    FCL_PREFIX = r'(?:TRA|TLK|TWR|INB|CDA|JPL|CTC|OTB|GEN|BNR|SIN|WSL|AXL)\d{4,}'
    for line in text.split('\n'):
        line = line.strip()
        if re.search(FCL_PREFIX + r'\s*:', line, re.I):
            return line
    return None


# ── Output Path ─────────────────────────────────────────────────

def identifier_output_dir(root: Path, btp: str, category: str, identifier: str) -> Path:
    """Return: root/btp/category/identifier/  (flat, no pdf_stem)"""
    return root / sanitize_segment(btp) / category / sanitize_segment(identifier)



# ── Helper: extract all funclocs ──────────────────────────────────

def extract_all_funclocs(page_text: str) -> list[str]:
    """Extract ALL Funcloc lines from page 1 text (for multi-funcloc detection).
    Handles line-wrapped asset identifiers (e.g. 'SIN11782 : SINYAL MUKA \nMJ20 CLT').
    Tolerates OCR typo characters (e.g. 'O'/'o' for 0, 'I'/'l' for 1 in 'JPL1O526').
    """
    FCL_PREFIX = r'(?:TRA|TLK|TWR|INB|CDA|JPL|CTC|OTB|GEN|BNR|SIN|WSL|AXL)[0-9OIlBS\d]{3,}'
    STOP_PREFIX = re.compile(
        r'^(?:LOKASI|DISETUJUI|DIKETAHUI|TANGGAL|PERIODE|DILAKSANAKAN|NO\b|ITEM\b|NOMOR\s+ASET|STE\b|PERAWATAN\b|PEMERIKSAAN\b|FOTO\b|POWERED\b|:)',
        re.I
    )
    raw_lines = [l.strip() for l in page_text.split('\n') if l.strip()]
    results = []
    i = 0
    while i < len(raw_lines):
        line = raw_lines[i]
        if re.search(FCL_PREFIX + r'\s*:', line, re.I):
            combined = line
            # Jika baris berikutnya adalah lanjutan nama aset yang terpotong baris (seperti 'MJ20 CLT')
            # Catatan: Baris lanjutan nama aset tidak pernah memuat tanda ':'
            if i + 1 < len(raw_lines):
                nxt = raw_lines[i + 1]
                if (not re.search(FCL_PREFIX + r'\s*:', nxt, re.I)
                        and ':' not in nxt
                        and not STOP_PREFIX.search(nxt)
                        and len(nxt) <= 35):
                    combined = f"{combined} {nxt}"
                    i += 1
            results.append(combined)
        i += 1
    return results


BTP_BD_PATTERNS = [
    r'\bBOO\s*-\s*BOP\b',
    r'\bBOP\s*-\s*BOO\b',
    r'\bBOP\s*-\s*BTT\b',
    r'\bBTT\s*-\s*BOP\b',
    r'\b(?:BOP|BTT|CGB|COS|MSG|CCR|BNR)\b',
    r'\b(?:BATU\s*TULIS|BATUTULIS|CIOMAS|MASENG|CIGOMBONG|CICURUG|BOGOR\s*PALEDANG|PALEDANG)\b',
    r'\bCS\b',
]

BTP_JAK_PATTERNS = [
    r'\b(?:BOO|CLT|BJD)\b',
    r'\b(?:BOGOR|CILEBUT|BOJONGGEDE|BOJONG\s*GEDE|DEPOK)\b',
]


def determine_btp(text: str, fallback_text: str = None) -> str:
    """Determine BTP (BTP BD or BTP JAK) from identifier or filename string.

    Canonical source of truth for BTP routing across the entire pipeline:
    - Cross-boundary routes like BOO-BOP / BOP-BTT always route to BTP BD.
    - Full station names (BATU TULIS, CIOMAS, MASENG, CIGOMBONG, etc.) route to BTP BD.
    - Radio prefixes like RADIO_COS, RADIO_BOO are normalized and correctly routed.
    - Supports fallback to filename if identifier doesn't contain station info.
    """
    for candidate in [text, fallback_text]:
        if not candidate:
            continue
        t = str(candidate).upper().replace('_', ' ')
        for pat in BTP_BD_PATTERNS:
            if re.search(pat, t):
                return 'BTP BD'
        for pat in BTP_JAK_PATTERNS:
            if re.search(pat, t):
                return 'BTP JAK'
    return 'UNKNOWN'



# ── Multi-Row Export (WESEL / SINYAL / AXC) ─────────────────────


ASSET_LOCATION_LOCK = threading.Lock()
ASSET_LOCATION_MAP_CACHE = {
    "by_location": {},
    "asset_to_location": {},
    "pdf_to_location": {},
    "pdf_to_assets": {}
}

def record_asset_location_mapping(output_root: Path, log_dir: Path, btp: str, category: str, location_ident: str, pdf_name: str, all_funclocs: list[str]) -> None:
    """Record mapping of multi-asset checklist rows to their single location photo folder."""
    if not all_funclocs or not location_ident:
        return
    with ASSET_LOCATION_LOCK:
        parsed_assets = []
        for fl in all_funclocs:
            fl_clean = fl.strip()
            parts = fl_clean.split(":", 1)
            fcode = parts[0].strip() if len(parts) > 1 else ""
            fname = parts[1].strip() if len(parts) > 1 else fl_clean
            fname = re.sub(r'\s+', ' ', fname)
            parsed_assets.append({
                "funcloc": fcode,
                "name": fname,
                "raw": fl_clean,
            })

        # Identifier unik per baris aset (bukan satu identifier utama untuk semua baris).
        asset_idents: list[str] = []
        for a in parsed_assets:
            a["ident"] = extract_identifier(a["raw"], category) or location_ident
            if a["ident"] not in asset_idents:
                asset_idents.append(a["ident"])

        # Satu dokumen bisa memuat beberapa aset lalu disalin per aset (PDF duplikat).
        # Lokasi yang direkam harus mengikuti aset yang namanya muncul di nama file PDF,
        # bukan identifier utama hasil baris pertama.
        def _alnum(s: str) -> str:
            return re.sub(r'[^A-Z0-9]', '', (s or "").upper())

        def _jpl_no(s: str) -> str | None:
            m = re.search(r'JPL\s*(\d+[A-Z]?)', s or "", re.I)
            return _alnum(m.group(1)) if m else None

        pdf_norm = _alnum(pdf_name)
        pdf_jpl = _jpl_no(pdf_name)
        matched = None
        for iid in asset_idents:
            if pdf_jpl and _jpl_no(iid) == pdf_jpl:
                matched = iid
                break
            if not pdf_jpl and _alnum(iid) and _alnum(iid) in pdf_norm:
                matched = iid
                break
        if matched:
            location_ident = matched

        # by_location & asset_to_location per aset, sehingga merge tidak tertukar.
        for iid in asset_idents:
            assets_for = [{k: v for k, v in a.items() if k != "ident"}
                          for a in parsed_assets if a["ident"] == iid]
            ASSET_LOCATION_MAP_CACHE["by_location"][f"{category}/{iid}"] = {
                "location": iid,
                "category": category,
                "btp": btp,
                "folder": f"{btp}/{category}/{iid}",
                "pdf_file": pdf_name,
                "assets": assets_for,
            }
        if f"{category}/{location_ident}" not in ASSET_LOCATION_MAP_CACHE["by_location"]:
            ASSET_LOCATION_MAP_CACHE["by_location"][f"{category}/{location_ident}"] = {
                "location": location_ident,
                "category": category,
                "btp": btp,
                "folder": f"{btp}/{category}/{location_ident}",
                "pdf_file": pdf_name,
                "assets": [{k: v for k, v in a.items() if k != "ident"} for a in parsed_assets],
            }

        for a in parsed_assets:
            iid = a["ident"]
            fname = a["name"]
            raw = a["raw"]
            fcode = a["funcloc"]
            ASSET_LOCATION_MAP_CACHE["asset_to_location"][fname] = iid
            ASSET_LOCATION_MAP_CACHE["asset_to_location"][raw] = iid
            if fcode:
                ASSET_LOCATION_MAP_CACHE["asset_to_location"][fcode] = iid

        ASSET_LOCATION_MAP_CACHE["pdf_to_location"][pdf_name] = location_ident
        ASSET_LOCATION_MAP_CACHE["pdf_to_assets"][pdf_name] = [a["name"] for a in parsed_assets]

        # In-memory update for blazing fast concurrency; persisted via save_asset_location_mapping
        pass

def save_asset_location_mapping(output_root: Path, log_dir: Path) -> None:
    """Flush the accumulated in-memory mapping to disk once."""
    with ASSET_LOCATION_LOCK:
        for target_dir in [output_root, log_dir]:
            if target_dir:
                try:
                    ensure_dir(Path(target_dir))
                    map_file = Path(target_dir) / "asset_location_mapping.json"
                    map_file.write_text(json.dumps(ASSET_LOCATION_MAP_CACHE, indent=2, ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass

COLLAGE_SOURCES_LOCK = threading.Lock()
COLLAGE_SOURCES_CACHE: set[str] = set()


def _find_collage_photo_page(pdf_path: Path, min_side: int = 600) -> dict | None:
    """Cari halaman dokumentasi kolase saat deteksi normal gagal (<3 gambar / tanpa teks FOTO).

    Kolase multi-panel disimpan sebagai SATU gambar besar. Halaman seperti itu tidak punya
    baris >=3 gambar, jadi jalur normal menganggapnya bukan halaman foto.

    Kop/logo dikenali dari frekuensi xref (muncul di >80% halaman), bukan dari ukuran.
    Syarat: sisi terpanjang gambar >= min_side DAN halaman itu berisi <3 gambar.

    Returns: dict(page, xref, width, height, suffix, data) atau None.
    """
    try:
        import pymupdf as fitz
    except Exception:
        return None
    try:
        with fitz.open(str(pdf_path)) as doc:
            n_pages = len(doc)
            if n_pages == 0:
                return None
            freq: dict[int, int] = {}
            info: dict[int, tuple[int, int]] = {}
            page_xrefs: list[set[int]] = []
            for pg in range(n_pages):
                imgs = doc[pg].get_images(full=True)
                page_xrefs.append({im[0] for im in imgs})
                for im in imgs:
                    freq[im[0]] = freq.get(im[0], 0) + 1
                    info[im[0]] = (im[2] or 0, im[3] or 0)
            logos = {x for x, c in freq.items() if n_pages > 1 and c > n_pages * 0.8}

            best = None  # (side, page, xref)
            for pg in range(n_pages):
                imgs = doc[pg].get_images(full=True)
                if len(imgs) >= 3:
                    continue
                for im in imgs:
                    xref = im[0]
                    if xref in logos:
                        continue
                    w0, h0 = info.get(xref, (0, 0))
                    side = max(w0, h0)
                    if side < min_side:
                        continue
                    if best is None or side > best[0]:
                        best = (side, pg, xref)
            if best is None:
                return None
            side, pg, xref = best
            img = doc.extract_image(xref)
            if not img or "image" not in img:
                return None
            ext = str(img.get("ext", "jpg")).lstrip(".")
            if ext.lower() not in ("jpg", "jpeg", "png"):
                ext = "jpg"
            w0, h0 = info.get(xref, (0, 0))
            return {
                "page": pg,
                "xref": xref,
                "width": w0,
                "height": h0,
                "suffix": ".jpg" if ext in ("jpg", "jpeg") else f".{ext}",
                "data": img["image"],
            }
    except Exception:
        return None


def _as_jpeg_bytes(data: bytes, ext: str) -> bytes:
    """Pastikan bytes gambar berformat JPEG (nama file konsumen wajib .jpg)."""
    if ext.lower() in (".jpg", ".jpeg"):
        return data
    try:
        import io as _io
        from PIL import Image as _Image
        with _Image.open(_io.BytesIO(data)) as im:
            buf = _io.BytesIO()
            im.convert("RGB").save(buf, format="JPEG", quality=95, subsampling=0)
            return buf.getvalue()
    except Exception:
        return data


def _export_collage_to_assets(collage_src: dict, category: str, all_funclocs: list[str],
                              output_root: Path, pdf_path: Path, page1_text: str,
                              pdf_name: str, multi_date_lookup: dict | None,
                              period_prefix: str, log_path: Path, log_exists: bool) -> int:
    """Ekspor halaman kolase tunggal ke tiap folder funcloc sebagai 0/50/100.jpg.

    Nama file wajib tetap 0/50/100.jpg karena tiga konsumen memetakannya apa adanya:
    edit_timemark_ide1.py, merge_pdf_foto.py, auto_crop_collages.py.
    """
    data = _as_jpeg_bytes(collage_src["data"], collage_src["suffix"])
    exported = 0
    log_rows: list[dict] = []
    written: set[str] = set()

    for funcloc_line in (all_funclocs or []):
        identifier = extract_identifier(funcloc_line, category)
        if not identifier:
            continue
        parts = funcloc_line.strip().split(":", 1)
        asset_name = parts[1].strip() if len(parts) > 1 else funcloc_line.strip()
        asset_name = re.sub(r'\s+', ' ', asset_name)
        if identifier in written:
            continue
        written.add(identifier)

        btp_row = determine_btp(identifier)
        dated = _resolve_dated_identifier(identifier, category, pdf_name, page1_text,
                                          multi_date_lookup, period_prefix=period_prefix)
        row_out_dir = identifier_output_dir(output_root, btp_row, category, dated)
        ensure_dir(row_out_dir)

        for stem in ("0", "50", "100"):
            out_file = row_out_dir / f"{stem}.jpg"
            try:
                out_file.write_bytes(data)
                exported += 1
            except OSError as exc:
                log_rows.append({
                    "pdf": pdf_name, "page": collage_src["page"] + 1,
                    "asset_code": funcloc_line, "asset_name": identifier,
                    "label": stem, "image_name": f"xref{collage_src['xref']}",
                    "output_file": str(out_file), "status": f"failed: {exc}",
                })
                continue
            log_rows.append({
                "pdf": pdf_name, "page": collage_src["page"] + 1,
                "asset_code": funcloc_line, "asset_name": identifier,
                "label": stem, "image_name": f"xref{collage_src['xref']}",
                "output_file": str(out_file), "status": "ok",
            })
            _record_collage_source(output_root, out_file)

        # date.txt fallback dari tanggal di nama PDF (pola sama jalur multi-aset)
        d_match = re.search(r'(\d{2})[-_](\d{2})[-_](\d{4})', pdf_name)
        if d_match:
            d_day, d_m, d_y = int(d_match.group(1)), int(d_match.group(2)), int(d_match.group(3))
            months_short = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "Mei", 6: "Jun",
                            7: "Jul", 8: "Agt", 9: "Sep", 10: "Okt", 11: "Nov", 12: "Des"}
            dt_file = row_out_dir / "date.txt"
            if not dt_file.exists():
                try:
                    dt_file.write_text(f"{d_day:02d} {months_short.get(d_m, 'Mei')} {d_y}",
                                       encoding="utf-8")
                except Exception:
                    pass

        print(f"  │   ├── [{category}] {funcloc_line} -> {dated} (kolase: 0/50/100)", flush=True)

    if log_rows:
        with CSV_LOCK, log_path.open("a", newline="", encoding="utf-8") as log_file:
            writer = csv.DictWriter(log_file,
                fieldnames=["pdf", "page", "asset_code", "asset_name", "label",
                            "image_name", "output_file", "status"])
            if not log_exists:
                writer.writeheader()
            writer.writerows(log_rows)

    return exported


def _record_collage_source(output_root: Path, out_file: Path) -> None:
    """Tandai foto yang diekspor dari halaman kolase (dibaca Step 1.5 untuk grup PERLU CROP)."""
    try:
        rel = str(out_file.relative_to(output_root)).replace("\\", "/")
    except Exception:
        return
    with COLLAGE_SOURCES_LOCK:
        COLLAGE_SOURCES_CACHE.add(rel)


def save_collage_sources(output_root: Path, log_dir: Path) -> None:
    """Flush daftar foto kolase ke logs/collage_sources.json (pola sama asset_location_mapping)."""
    with COLLAGE_SOURCES_LOCK:
        payload = sorted(COLLAGE_SOURCES_CACHE)
    if not payload:
        return
    for target_dir in (output_root, log_dir):
        if not target_dir:
            continue
        try:
            ensure_dir(Path(target_dir))
            (Path(target_dir) / "collage_sources.json").write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass


def _cluster_images_into_rows(images: list) -> list[list]:
    """Group images into horizontal rows by clustering their 'top' coordinates (tolerance ~18px),
    then inside each row sort left-to-right by 'x0'."""
    if not images:
        return []
    sorted_by_top = sorted(images, key=lambda i: float(i.get('top', 0)))
    rows: list[list] = []
    current_row: list = []
    prev_top = None
    for img in sorted_by_top:
        img_top = float(img.get('top', 0))
        if prev_top is None or abs(img_top - prev_top) < 18:
            current_row.append(img)
        else:
            if current_row:
                rows.append(sorted(current_row, key=lambda i: float(i.get('x0', 0))))
            current_row = [img]
        prev_top = img_top
    if current_row:
        rows.append(sorted(current_row, key=lambda i: float(i.get('x0', 0))))
    return rows


def export_multi_row(pdf, reader, photo_page_idx: int, category: str,
                     all_funclocs: list[str], output_root: Path,
                     log_path: Path, log_exists: bool,
                     pdf_name: str, funcloc_offset: int = 0,
                     wesel_target_lookup: dict | None = None,
                     render_crop: bool = False, resolution: int = 300,
                     multi_date_lookup: dict | None = None,
                     period_prefix: str = "") -> int:
    """Export photos from multi-row photo page: 3 photos per asset row.

    WESEL/SINYAL/AXC PDFs have a single photo page with multiple rows.
    Each row has a funcloc text above it, followed by 3 images (0%, 50%, 100%).
    """
    page = pdf.pages[photo_page_idx]
    page_height = float(page.height)
    page_img = page.to_image(resolution=resolution) if render_crop else None

    # Extract words grouped by horizontal line to find full funcloc lines on photo page
    words = page.extract_words(use_text_flow=True)
    line_groups: dict[float, list[dict]] = defaultdict(list)
    for w in words:
        line_groups[round(float(w['top']), 1)].append(w)
    FCL_PAT = re.compile(r'(?:SIN|WSL|AXL)\d{4,}\s*:', re.I)
    funcloc_positions: list[tuple[float, str]] = []
    for top_val in sorted(line_groups.keys()):
        ws = sorted(line_groups[top_val], key=lambda item: float(item.get('x0', 0)))
        line_txt = " ".join(str(item.get('text', '') or '').strip() for item in ws if str(item.get('text', '') or '').strip())
        if FCL_PAT.search(line_txt):
            funcloc_positions.append((top_val, line_txt))
    funcloc_positions.sort(key=lambda x: x[0])

    # Get all images and sort by top
    images = sorted(page.images, key=lambda i: float(i['top']))

    # Group images into rows by clustering top positions (tolerance ~15px)
    rows: list[list] = []
    current_row: list = []
    prev_top = None
    for img in images:
        img_top = float(img['top'])
        if prev_top is None or abs(img_top - prev_top) < 15:
            current_row.append(img)
        else:
            if len(current_row) >= 3:
                rows.append(current_row)
            current_row = [img]
        prev_top = img_top
    if len(current_row) >= 3:
        rows.append(current_row)

    # Map each image row to nearest funcloc above it
    exported = 0
    log_rows = []
    originals = {} if render_crop else original_images_by_name(reader, photo_page_idx, pdf_path=getattr(pdf, 'stream', None) or getattr(pdf, 'name', None) or pdf_name)

    for row_imgs in rows:
            row_top = float(row_imgs[0]['top'])

            # Find nearest funcloc ABOVE this row
            best_fc = None
            best_dist = float('inf')
            for fc_top, fc_text in funcloc_positions:
                dist = row_top - fc_top
                if 0 < dist < best_dist:
                    best_dist = dist
                    best_fc = fc_text

            if not best_fc:
                # Fallback: match funclocs by order if positions don't align
                row_idx = rows.index(row_imgs)
                fc_idx = funcloc_offset + row_idx
                if fc_idx < len(all_funclocs):
                    best_fc = all_funclocs[fc_idx]
                else:
                    log_rows.append({
                        "pdf": pdf_name, "page": page.page_number,
                        "asset_code": "", "asset_name": "",
                        "label": "", "image_name": "",
                        "output_file": "",
                        "status": f"skipped: no funcloc for row top={row_top:.0f}",
                    })
                    continue

            identifier = extract_identifier(best_fc, category)
            if not identifier and len(rows) == 1:
                identifier = extract_identifier(pdf_name, category)
            if not identifier:
                log_rows.append({
                    "pdf": pdf_name, "page": page.page_number,
                    "asset_code": best_fc, "asset_name": "",
                    "label": "", "image_name": "",
                    "output_file": "",
                    "status": "skipped: could not extract identifier",
                })
                continue

            # Determine BTP BEFORE WESEL suffixing so regex can match station codes
            btp = determine_btp(identifier)

            # WESEL: append date suffix for 2x monthly folders (using 2025 target date lookup)
            if category == "WESEL":
                date_suffix = _extract_date_suffix(pdf_name, wesel_target_lookup, identifier)
                if date_suffix:
                    identifier = f"{identifier}{date_suffix}"
            else:
                identifier = _resolve_dated_identifier(identifier, category, pdf_name, "", multi_date_lookup, period_prefix=period_prefix)

            out_dir = identifier_output_dir(output_root, btp, category, identifier)
            ensure_dir(out_dir)

            # Export 3 photos sorted by x0
            sorted_imgs = sorted(row_imgs, key=lambda i: float(i['x0']))[:3]
            if len(sorted_imgs) < 3:
                log_rows.append({
                    "pdf": pdf_name, "page": page.page_number,
                    "asset_code": best_fc, "asset_name": identifier,
                    "label": "", "image_name": "",
                    "output_file": "",
                    "status": f"skipped: only {len(sorted_imgs)} images in row",
                })
                continue

            for placement, stem in zip(sorted_imgs, ['0', '50', '100']):
                img_name = str(placement.get('name', ''))
                if render_crop:
                    try:
                        data = _render_page_and_crop(page, placement, resolution=resolution, page_img=page_img)
                        suffix = '.jpg'
                    except Exception:
                        log_rows.append({
                            "pdf": pdf_name, "page": page.page_number,
                            "asset_code": best_fc, "asset_name": identifier,
                            "label": stem, "image_name": img_name,
                            "output_file": "",
                            "status": "failed: render crop failed",
                        })
                        continue
                else:
                    original = originals.get(Path(img_name).stem)
                    if not original:
                        try:
                            data = _render_page_and_crop(page, placement, resolution=resolution)
                            suffix = '.jpg'
                        except Exception:
                            log_rows.append({
                                "pdf": pdf_name, "page": page.page_number,
                                "asset_code": best_fc, "asset_name": identifier,
                                "label": stem, "image_name": img_name,
                                "output_file": "",
                                "status": "failed: original image not found",
                            })
                            continue
                    else:
                        suffix, data = original

                out_file = out_dir / f"{stem}{suffix}"
                if os.environ.get("OVERWRITE", "1") == "0" and out_file.exists():
                    continue
                try:
                    out_file.write_bytes(data)
                    exported += 1
                except OSError as exc:
                    log_rows.append({
                        "pdf": pdf_name, "page": page.page_number,
                        "asset_code": best_fc, "asset_name": identifier,
                        "label": stem, "image_name": img_name,
                        "output_file": str(out_file), "status": f"failed: {exc}",
                    })
                    continue
                log_rows.append({
                    "pdf": pdf_name, "page": page.page_number,
                    "asset_code": best_fc, "asset_name": identifier,
                    "label": stem, "image_name": img_name,
                    "output_file": str(out_file), "status": "ok",
                })

            print(f"  │   ├── [{category}] {best_fc or 'ASET'} -> {identifier} (3 foto)", flush=True)

    if log_rows:
        with CSV_LOCK, log_path.open("a", newline="", encoding="utf-8") as log_file:
            writer = csv.DictWriter(log_file,
                fieldnames=["pdf", "page", "asset_code", "asset_name", "label",
                            "image_name", "output_file", "status"])
            if not log_exists:
                writer.writeheader()
            writer.writerows(log_rows)

    return exported


# ── Core Export ─────────────────────────────────────────────────

def export_pdf(pdf_path: Path, output_root: Path, log_dir: Path,
               start_page: int, _resolution: int,
               input_root: Path = None, sap_mapping: dict = None,
               render_crop: bool = False,
               wesel_target_lookup: dict | None = None,
               multi_date_lookup: dict | None = None,
               split_multi_asset: bool = False,
               period_prefix: str = "") -> int:
    """Unified export: detect category from filename, find photos, output to flat identifier structure.

    Output: {output_root}/{btp}/{category}/{identifier}/{0,50,100}.jpg
    """
    if sap_mapping is None:
        sap_mapping = {}

    exported = 0
    log_path = log_dir / "pdf_photo_export_log.csv"
    log_exists = log_path.exists()

    # ── Detect category ──
    category = detect_category_from_filename(pdf_path.name)

    reader = PdfReader(str(pdf_path))

    # ── Read ALL funclocs from page 1 (fast via fitz, fallback to pypdf / pdfplumber) ──
    all_funclocs: list[str] = []
    page1_text = ""
    try:
        import pymupdf as fitz
        with fitz.open(str(pdf_path)) as _p1_doc:
            if len(_p1_doc) > 0:
                page1_text = _p1_doc[0].get_text() or ""
                all_funclocs = extract_all_funclocs(page1_text)
    except Exception:
        pass

    if not all_funclocs or any(extract_identifier(fc, category) is None for fc in all_funclocs):
        try:
            if reader.pages:
                p1_r = reader.pages[0].extract_text() or ""
                fcs_r = extract_all_funclocs(p1_r)
                if fcs_r:
                    page1_text = p1_r
                    all_funclocs = fcs_r
        except Exception:
            pass

    if not all_funclocs or any(extract_identifier(fc, category) is None for fc in all_funclocs):
        try:
            with pdfplumber.open(str(pdf_path)) as pdf:
                if pdf.pages:
                    p1_plumb = pdf.pages[0].extract_text() or ""
                    fcs_plumb = extract_all_funclocs(p1_plumb)
                    if fcs_plumb:
                        page1_text = p1_plumb
                        all_funclocs = fcs_plumb
        except Exception:
            pass

    # Fallback kategori Waystation / Basestation dari judul halaman 1 bila nama file belum eksplisit
    if category in ("UNKNOWN", "PTLS") and page1_text:
        ws_bs_p1 = _detect_ws_bs_category(page1_text)
        if ws_bs_p1:
            category = ws_bs_p1

    # Multiple funclocs → force per-row export (each asset row gets own folder)
    # Jika split_multi_asset aktif dan ada lebih dari 1 funcloc: aktifkan force_per_row!
    force_per_row = bool(split_multi_asset and len(all_funclocs) > 1)

    # ── Fallback: detect category from funcloc prefix if filename detection failed ──
    CATEGORY_FROM_FUNCLOC = {"WSL": "WESEL", "SIN": "SINYAL", "AXL": "AXC"}
    if category == "UNKNOWN" and all_funclocs:
        for fc in all_funclocs:
            for prefix, cat in CATEGORY_FROM_FUNCLOC.items():
                if fc.strip().startswith(prefix):
                    category = cat
                    break
            if category != "UNKNOWN":
                break

    # Multi-row photo page categories (1 row = 1 asset, per-row funcloc)
    MULTI_ROW_CATEGORIES = {"SINYAL", "WESEL", "AXC"}

    # ── Primary identifier & BTP from page 1 ──
    identifier = None
    btp = "BTP JAK"
    if all_funclocs:
        identifier = extract_identifier(all_funclocs[0], category)
    if not identifier and category in ("SINYAL", "WESEL", "AXC"):
        identifier = extract_identifier(pdf_path.name, category)
    if category in ("JPL", "PTPP") and (not identifier or identifier in ("BOO", "CLT", "BOP", "BTT", "BJD", "CGB", "COS", "MSG", "CCR")):
        # Extract JPL identifier directly from PDF filename
        fn_match = re.search(r'\b(JPL\s+(?:BNR|\d+[A-Z]?)\s+[A-Za-z]{2,3}(?:-[A-Za-z]{2,3})?)\b', pdf_path.name, re.I)
        if fn_match:
            identifier = normalize_jpl_identifier(fn_match.group(1))
    if not identifier:
        # Fallback: use station from filename
        station = extract_station_from_filename(pdf_path.name)
        if station:
            identifier = station
            if "RADIO" in page1_text.upper() and identifier == "BOO":
                identifier = "RADIO_BOO"
        else:
            identifier = pdf_path.stem
        # Log only if truly failed (identifier == filename stem = no meaningful extraction)
    if "PTPP JPL 01" in pdf_path.name.upper() or "PTPP JPL 1 " in pdf_path.name.upper():
        identifier = "JPL 01 BOO"

    # ── Build WESEL target lookup (for date suffix from 02_pdf_target) ──
    if wesel_target_lookup is None:
        wesel_target_lookup = _build_wesel_target_lookup("02_pdf_target") if category == "WESEL" else {}

    btp = determine_btp(identifier)

    # ── WESEL: append date suffix for 2x monthly folders (using 2025 target date lookup) ──
    if category == "WESEL":
        date_suffix = _extract_date_suffix(pdf_path.name, wesel_target_lookup, identifier)
        if date_suffix:
            identifier = f"{identifier}{date_suffix}"
    else:
        identifier = _resolve_dated_identifier(identifier, category, pdf_path.name, page1_text, multi_date_lookup, period_prefix=period_prefix)

    # ── Build primary output directory (only for single-row / shared photo categories) ──
    out_dir = None
    if category not in MULTI_ROW_CATEGORIES:
        out_dir = identifier_output_dir(output_root, btp, category, identifier)
        ensure_dir(out_dir)
        if all_funclocs:
            record_asset_location_mapping(output_root, log_dir, btp, category, identifier, pdf_path.name, all_funclocs)

    # ── Find photo pages (Blazing fast via PyMuPDF fitz, fallback to reader) ──
    photo_pages: list[int] = []
    try:
        import pymupdf as fitz
        with fitz.open(str(pdf_path)) as _doc:
            for i in range(start_page - 1, len(_doc)):
                if len(_doc[i].get_images()) >= 3:
                    photo_pages.append(i)
            if not photo_pages:
                for i in range(len(_doc)):
                    if len(_doc[i].get_images()) >= 3:
                        photo_pages.append(i)
            # Fast text search in memory via PyMuPDF (eliminates 1.1s pdfplumber per file)
            if not photo_pages:
                for i in range(len(_doc)):
                    txt = (_doc[i].get_text() or "").upper()
                    if "FOTO DOKUMENTASI" in txt or "FOTO 0%" in txt:
                        photo_pages.append(i)
    except Exception:
        pass

    if not photo_pages:
        try:
            for i in range(start_page - 1, len(reader.pages)):
                if len(reader.pages[i].images) >= 3:
                    photo_pages.append(i)
            if not photo_pages:
                for i in range(len(reader.pages)):
                    txt = (reader.pages[i].extract_text() or "").upper()
                    if "FOTO DOKUMENTASI" in txt or "FOTO 0%" in txt:
                        photo_pages.append(i)
        except Exception:
            pass

    # ── Fallback B1: halaman dokumentasi KOLASE (gambar besar tunggal, bukan kop) ──
    # Dasar: kolase multipanel tersimpan sebagai 1 gambar besar; halaman hanya berisi
    # gambar itu + kop/logo yang berulang di hampir semua halaman.
    collage_src: dict | None = None
    if not photo_pages:
        collage_src = _find_collage_photo_page(pdf_path)
        if collage_src:
            photo_pages.append(collage_src["page"])

    # ── Print Tree Information ──
    print(f"  ├── Kategori : {category} | Wilayah: {btp}", flush=True)
    if all_funclocs:
        print(f"  ├── Funclocs : {len(all_funclocs)} aset pada dokumen", flush=True)
    if photo_pages:
        pages_str = ", ".join(f"Hal {p+1}" for p in photo_pages)
        print(f"  ├── Foto Doc : {pages_str}", flush=True)

    if not photo_pages:
        return 0

    # ── Multi-row export (WESEL / SINYAL / AXC): delegate per page ──
    if category in MULTI_ROW_CATEGORIES and photo_pages:
        total = 0
        funcloc_offset = 0
        with pdfplumber.open(str(pdf_path)) as _multi_pdf:
            for page_idx in photo_pages:
                count = export_multi_row(_multi_pdf, reader, page_idx,
                                          category, all_funclocs, output_root,
                                          log_path, log_exists, pdf_path.name,
                                          funcloc_offset=funcloc_offset,
                                          wesel_target_lookup=wesel_target_lookup,
                                          render_crop=render_crop, resolution=_resolution,
                                          multi_date_lookup=multi_date_lookup,
                                          period_prefix=period_prefix)
                total += count
                # Advance offset by number of rows on this page
                funcloc_offset += len(_multi_pdf.pages[page_idx].images) // 3
        if total == 0 and collage_src:
            # Halaman kolase tunggal: tidak ada baris >=3 gambar, jadi export_multi_row
            # tidak menghasilkan apa pun. Tulis gambar kolase ke tiap folder aset.
            total = _export_collage_to_assets(collage_src, category, all_funclocs, output_root,
                                              pdf_path, page1_text, pdf_path.name,
                                              multi_date_lookup, period_prefix,
                                              log_path, log_exists)
        return total

    log_rows = []
    with pdfplumber.open(str(pdf_path)) as pdf:

        # Select first page in photo_pages that actually has >= 3 placements
        photo_page_idx = None
        for p_idx in photo_pages:
            if len(pdf.pages[p_idx].images) >= 3:
                photo_page_idx = p_idx
                break
        if photo_page_idx is None:
            for p_idx in range(len(pdf.pages)):
                if len(pdf.pages[p_idx].images) >= 3:
                    photo_page_idx = p_idx
                    break
        if photo_page_idx is None and photo_pages:
            photo_page_idx = photo_pages[0]
        if photo_page_idx is not None:
            # ── Halaman kolase (1 gambar besar tanpa baris >=3 gambar) ──
            # Jalur normal akan menulis 1 file saja / gagal total; tangani khusus.
            if collage_src and len(pdf.pages[photo_page_idx].images) < 3:
                return _export_collage_to_assets(collage_src, category, all_funclocs, output_root,
                                                 pdf_path, page1_text, pdf_path.name,
                                                 multi_date_lookup, period_prefix,
                                                 log_path, log_exists)
            # ── Single photo page found ──
            if not force_per_row:
                # Standard export: 3 photos → one folder
                page = pdf.pages[photo_page_idx]
                page_img = page.to_image(resolution=_resolution) if render_crop else None
                photo_rows = _cluster_images_into_rows(page.images)
                selected = photo_rows[0][:3] if photo_rows else []
                originals = {} if render_crop else original_images_by_name(reader, photo_page_idx, pdf_path=pdf_path)

                for placement, stem in zip(selected, ['0', '50', '100']):
                    img_name = str(placement.get('name', ''))
                    if render_crop:
                        try:
                            data = _render_page_and_crop(page, placement, resolution=_resolution, page_img=page_img)
                            suffix = '.jpg'
                        except Exception:
                            log_rows.append({
                                "pdf": pdf_path.name, "page": page.page_number,
                                "asset_code": "", "asset_name": "",
                                "label": stem, "image_name": img_name,
                                "output_file": "", "status": "failed: render crop failed",
                            })
                            continue
                    else:
                        original = originals.get(Path(img_name).stem)
                        if not original:
                            try:
                                data = _render_page_and_crop(page, placement, resolution=_resolution)
                                suffix = '.jpg'
                            except Exception:
                                log_rows.append({
                                    "pdf": pdf_path.name, "page": page.page_number,
                                    "asset_code": "", "asset_name": "",
                                    "label": stem, "image_name": img_name,
                                    "output_file": "", "status": "failed: original image not found",
                                })
                                continue
                        else:
                            suffix, data = original

                    out_file = out_dir / f"{stem}{suffix}"
                    if os.environ.get("OVERWRITE", "1") == "0" and out_file.exists():
                        continue
                    try:
                        out_file.write_bytes(data)
                        exported += 1
                    except OSError as exc:
                        log_rows.append({
                            "pdf": pdf_path.name, "page": page.page_number,
                            "asset_code": "", "asset_name": "",
                            "label": stem, "image_name": img_name,
                            "output_file": str(out_file), "status": f"failed: {exc}",
                        })
                        continue
                    log_rows.append({
                        "pdf": pdf_path.name, "page": page.page_number,
                        "asset_code": "", "asset_name": "",
                        "label": stem, "image_name": img_name,
                        "output_file": str(out_file), "status": "ok",
                    })
            else:
                # ── Multi-funcloc with shared photo page / multi-row photos ──
                # Gather photo rows across all photo pages
                all_photo_rows: list[list[tuple[str, str, bytes]]] = []
                for p_idx in (photo_pages or [photo_page_idx]):
                    p_obj = pdf.pages[p_idx]
                    p_origs = {} if render_crop else original_images_by_name(reader, p_idx, pdf_path=pdf_path)
                    p_img = p_obj.to_image(resolution=_resolution) if render_crop else None
                    for r_imgs in _cluster_images_into_rows(p_obj.images):
                        if len(r_imgs) >= 3:
                            r_data: list[tuple[str, str, bytes]] = []
                            for placement, stem in zip(r_imgs[:3], ['0', '50', '100']):
                                img_name = str(placement.get('name', ''))
                                if render_crop:
                                    try:
                                        data = _render_page_and_crop(p_obj, placement, resolution=_resolution, page_img=p_img)
                                        r_data.append((stem, '.jpg', data))
                                    except Exception:
                                        pass
                                else:
                                    original = p_origs.get(Path(img_name).stem)
                                    if not original:
                                        try:
                                            data = _render_page_and_crop(p_obj, placement, resolution=_resolution)
                                            r_data.append((stem, '.jpg', data))
                                        except Exception:
                                            pass
                                    else:
                                        r_data.append((stem, original[0], original[1]))
                            if len(r_data) == 3:
                                all_photo_rows.append(r_data)

                if not all_photo_rows:
                    log_rows.append({
                        "pdf": pdf_path.name, "page": (photo_page_idx + 1) if photo_page_idx is not None else 1,
                        "asset_code": "", "asset_name": "",
                        "label": "", "image_name": "",
                        "output_file": "", "status": "failed: no photos extracted",
                    })
                else:
                    # Export to each funcloc's folder (deduplicate by identifier)
                    written_targets: set[str] = set()
                    batch_written = multi_date_lookup.get("written_by_batch") if isinstance(multi_date_lookup, dict) else None
                    row_ids = [extract_identifier(fc, category) for fc in all_funclocs]
                    for fc_idx, funcloc_line in enumerate(all_funclocs):
                        row_id = extract_identifier(funcloc_line, category)
                        parts = funcloc_line.strip().split(":", 1)
                        asset_name = parts[1].strip() if len(parts) > 1 else funcloc_line.strip()
                        asset_name = re.sub(r'\s+', ' ', asset_name)

                        # Row data for this funcloc: use corresponding row if available, else first row
                        fc_photo_data = all_photo_rows[fc_idx] if fc_idx < len(all_photo_rows) else all_photo_rows[0]

                        targets = []
                        if split_multi_asset:
                            # Mode Multi-Asset: Folder mandiri per nama spesifik aset (misal OTB 1 ER BOGOR, OTB 4 ER BOGOR, dst.)
                            # Gunakan identifier aset (sama seperti jalur primer) agar nama folder
                            # konsisten. `asset_name` ("OTB FO …") hanya dipakai bila identifier
                            # bentrok dengan baris lain di PDF yang sama.
                            if row_id and row_ids.count(row_id) == 1:
                                target_id = row_id
                            else:
                                target_id = asset_name or row_id
                            if target_id and target_id not in written_targets:
                                written_targets.add(target_id)
                                targets.append((target_id, determine_btp(row_id or target_id), fc_photo_data))
                        else:
                            # Mode Biasa / Lokasi Tunggal: Folder gabungan lokasi (misal ER SINYAL BOO)
                            if row_id and row_id not in written_targets:
                                written_targets.add(row_id)
                                targets.append((row_id, determine_btp(row_id), all_photo_rows[0]))

                        for tid, t_btp, target_photos in targets:
                            dated_tid = _resolve_dated_identifier(tid, category, pdf_path.name, page1_text, multi_date_lookup, period_prefix=period_prefix)
                            row_out_dir = identifier_output_dir(output_root, t_btp, category, dated_tid)
                            ensure_dir(row_out_dir)

                            # Satu dokumen multi-aset sengaja disalin per aset, sehingga folder
                            # yang sama ditulis ulang oleh PDF lain dalam batch yang sama.
                            if batch_written is not None:
                                batch_key = f"{t_btp}/{category}/{tid}"
                                with BATCH_WRITTEN_LOCK:
                                    ditulis_ulang = batch_key in batch_written
                                    batch_written.add(batch_key)
                                if ditulis_ulang:
                                    print(f"  ℹ️ [Aset Ganda] {tid} ditulis ulang oleh {pdf_path.name}", flush=True)

                            for stem, suffix, data in target_photos:
                                out_file = row_out_dir / f"{stem}{suffix}"
                                try:
                                    out_file.write_bytes(data)
                                    exported += 1
                                except OSError as exc:
                                    log_rows.append({
                                        "pdf": pdf_path.name, "page": (photo_page_idx + 1) if photo_page_idx is not None else 1,
                                        "asset_code": funcloc_line, "asset_name": tid,
                                        "label": stem, "image_name": "",
                                        "output_file": str(out_file), "status": f"failed: {exc}",
                                    })
                                    continue
                                log_rows.append({
                                    "pdf": pdf_path.name, "page": (photo_page_idx + 1) if photo_page_idx is not None else 1,
                                    "asset_code": funcloc_line, "asset_name": tid,
                                    "label": stem, "image_name": "",
                                    "output_file": str(out_file), "status": "ok",
                                })

                            # Date file fallback if date string available from filename
                            d_match = re.search(r'(\d{2})[-_](\d{2})[-_](\d{4})', pdf_path.name)
                            if d_match:
                                d_day, d_m, d_y = int(d_match.group(1)), int(d_match.group(2)), int(d_match.group(3))
                                months_short = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "Mei", 6: "Jun", 7: "Jul", 8: "Agt", 9: "Sep", 10: "Okt", 11: "Nov", 12: "Des"}
                                dt_file = row_out_dir / "date.txt"
                                if not dt_file.exists():
                                    try:
                                        dt_file.write_text(f"{d_day:02d} {months_short.get(d_m, 'Mei')} {d_y}", encoding="utf-8")
                                    except Exception:
                                        pass
        else:
            # Old-format / multi-funcloc: per-page per-asset export
            # Each asset row gets its own folder with 0.jpg, 50.jpg, 100.jpg
            global_assets = extract_asset_rows(pdf.pages[0], sap_mapping) if pdf.pages else []

            for page_index in range(start_page - 1, len(pdf.pages)):
                page = pdf.pages[page_index]
                rows = extract_asset_rows(page, sap_mapping)
                page_height = float(page.height)
                page_img = page.to_image(resolution=_resolution) if render_crop else None
                originals = {} if render_crop else original_images_by_name(reader, page_index, pdf_path=pdf_path)

                if not rows:
                    continue

                for idx, row in enumerate(rows):
                    # Resolve station from global assets
                    if row.station == "UNKNOWN":
                        for ga in global_assets:
                            if ga.code == row.code and ga.station != "UNKNOWN":
                                row.station = ga.station
                                break

                    # ── Determine identifier for THIS row ──
                    funcloc_line = f"{row.code}: {row.title}"
                    row_identifier = extract_identifier(funcloc_line, category)
                    if not row_identifier:
                        # Fallback: use station > code > detail
                        if row.station != "UNKNOWN":
                            has_radio = bool(re.search(r'\bRADIO\b', row.title, re.I))
                            row_identifier = f"RADIO_{row.station}" if has_radio else row.station
                        else:
                            row_identifier = row.code or row.detail
                    if not row_identifier:
                        row_identifier = identifier  # fallback to primary

                    # ── Determine BTP for this row ──
                    row_btp = determine_btp(row_identifier)
                    row_identifier = _resolve_dated_identifier(row_identifier, category, pdf_path.name, page1_text, multi_date_lookup, period_prefix=period_prefix)

                    # ── Create output folder for this row ──
                    row_out_dir = identifier_output_dir(output_root, row_btp, category, row_identifier)
                    ensure_dir(row_out_dir)

                    # ── Pick images in this row's Y range ──
                    next_top = rows[idx + 1].top if idx + 1 < len(rows) else page_height
                    row_start = max(0.0, row.top - 2.0)
                    row_end = min(page_height, next_top - 2.0)
                    placements = sorted(
                        [img for img in page.images
                         if row_start <= (float(img['top']) + float(img['bottom'])) / 2 < row_end],
                        key=lambda img: float(img['x0'])
                    )

                    if len(placements) < 3:
                        log_rows.append({
                            "pdf": pdf_path.name, "page": page.page_number,
                            "asset_code": row.code, "asset_name": row.title,
                            "label": "", "image_name": "",
                            "output_file": "", "status": f"skipped: {len(placements)} placements",
                        })
                        continue

                    for p_idx, (placement, stem) in enumerate(zip(placements[:3], ['0', '50', '100'])):
                        img_name = str(placement.get('name', ''))
                        if render_crop:
                            try:
                                data = _render_page_and_crop(page, placement, resolution=_resolution, page_img=page_img)
                                suffix = '.jpg'
                            except Exception:
                                log_rows.append({
                                    "pdf": pdf_path.name, "page": page.page_number,
                                    "asset_code": row.code, "asset_name": row.title,
                                    "label": stem, "image_name": img_name,
                                    "output_file": "", "status": "failed: render crop failed",
                                })
                                continue
                        else:
                            original = originals.get(Path(img_name).stem)
                            if not original:
                                try:
                                    data = _render_page_and_crop(page, placement, resolution=_resolution)
                                    suffix = '.jpg'
                                except Exception:
                                    log_rows.append({
                                        "pdf": pdf_path.name, "page": page.page_number,
                                        "asset_code": row.code, "asset_name": row.title,
                                        "label": stem, "image_name": img_name,
                                        "output_file": "", "status": "failed: original image not found",
                                    })
                                    continue
                            else:
                                suffix, data = original

                        out_file = row_out_dir / f"{stem}{suffix}"
                        if os.environ.get("OVERWRITE", "1") == "0" and out_file.exists():
                            continue
                        try:
                            out_file.write_bytes(data)
                            exported += 1
                        except OSError as exc:
                            log_rows.append({
                                "pdf": pdf_path.name, "page": page.page_number,
                                "asset_code": row.code, "asset_name": row.title,
                                "label": stem, "image_name": img_name,
                                "output_file": str(out_file), "status": f"failed: {exc}",
                            })
                            continue
                        log_rows.append({
                            "pdf": pdf_path.name, "page": page.page_number,
                            "asset_code": row.code, "asset_name": row.title,
                            "label": stem, "image_name": img_name,
                            "output_file": str(out_file), "status": "ok",
                        })

    if log_rows:
        with CSV_LOCK, log_path.open("a", newline="", encoding="utf-8") as log_file:
            writer = csv.DictWriter(log_file,
                fieldnames=["pdf", "page", "asset_code", "asset_name", "label",
                            "image_name", "output_file", "status"])
            if not log_exists:
                writer.writeheader()
            writer.writerows(log_rows)

    return exported


# ── Main ────────────────────────────────────────────────────────

def resolve_inputs(args: argparse.Namespace) -> list[Path]:
    if args.paths:
        return [Path(path) for path in args.paths]
    return list_pdf_files(Path(args.input))


def _export_worker_job(args_tuple):
    pdf_path, output_root, log_dir, start_page, resolution, input_root, sap_mapping, render_crop, wesel_target_lookup, multi_date_lookup, split_multi_asset, period_prefix = args_tuple
    if not pdf_path.exists():
        return pdf_path, 0, "", None, True

    import io, contextlib, traceback
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            exported = export_pdf(pdf_path, output_root, log_dir,
                                  start_page, resolution, input_root, sap_mapping,
                                  render_crop=render_crop, wesel_target_lookup=wesel_target_lookup,
                                  multi_date_lookup=multi_date_lookup,
                                  split_multi_asset=split_multi_asset,
                                  period_prefix=period_prefix)
            err_info = None
        except Exception as exc:
            exported = 0
            err_info = (type(exc).__name__, str(exc), traceback.format_exc())
    return pdf_path, exported, buf.getvalue(), err_info, False


def _scan_pdf_batch_keys(pdf_path: Path, split_multi_asset: bool = False):
    """Baca cepat halaman 1 PDF: (category, identifier_keys, yyyy, ymd, jumlah_aset_unik)."""
    cat = detect_category_from_filename(pdf_path.name)
    page1_text = ""
    try:
        import pymupdf as fitz
        with fitz.open(str(pdf_path)) as doc:
            if len(doc) > 0:
                page1_text = doc[0].get_text() or ""
    except Exception:
        try:
            reader = PdfReader(str(pdf_path))
            if reader.pages:
                page1_text = reader.pages[0].extract_text() or ""
        except Exception:
            pass

    if cat in ("UNKNOWN", "PTLS") and page1_text:
        ws_bs = _detect_ws_bs_category(page1_text)
        if ws_bs:
            cat = ws_bs

    all_fcs = extract_all_funclocs(page1_text) if page1_text else []
    CATEGORY_FROM_FUNCLOC = {"WSL": "WESEL", "SIN": "SINYAL", "AXL": "AXC"}
    if cat == "UNKNOWN" and all_fcs:
        for fc in all_fcs:
            for prefix, mapped in CATEGORY_FROM_FUNCLOC.items():
                if fc.strip().startswith(prefix):
                    cat = mapped
                    break
            if cat != "UNKNOWN":
                break

    ymd = _extract_pdf_date_ymd(pdf_path.name, page1_text)
    yyyy = ymd[2] if ymd else ""

    keys: set[str] = set()
    if all_fcs:
        primary_id = extract_identifier(all_fcs[0], cat)
        if primary_id:
            keys.add(primary_id)
        for fc in all_fcs:
            rid = extract_identifier(fc, cat)
            if rid:
                keys.add(rid)
            if split_multi_asset:
                parts = fc.strip().split(":", 1)
                aname = re.sub(r'\s+', ' ', parts[1].strip() if len(parts) > 1 else fc.strip())
                if aname:
                    keys.add(aname)
    if not keys:
        st = extract_station_from_filename(pdf_path.name)
        if st:
            keys.add("RADIO_BOO" if ("RADIO" in page1_text.upper() and st == "BOO") else st)
        else:
            keys.add(pdf_path.stem)

    # Jumlah aset unik dengan aturan dedupe yang sama seperti scheduler._process_pdf_pass1,
    # supaya alokasi menit per aset sejajar dengan urutan aset saat dijadwalkan.
    seen_names: set[str] = set()
    for fc in all_fcs:
        parts = fc.strip().split(":", 1)
        aname = re.sub(r'\s+', ' ', parts[1].strip() if len(parts) > 1 else fc.strip())
        if aname:
            seen_names.add(aname)

    return cat, keys, yyyy, ymd, len(seen_names)


def _build_batch_date_info(pdf_paths: list[Path], split_multi_asset: bool = False, pdf_to_prefix: dict | None = None) -> dict:
    """Bangun peta frekuensi & tahun per (period_prefix, category, identifier) dari seluruh batch PDF.

    Juga hitung `pdse_per_aset`: alokasi menit per aset untuk kategori PDSE, di mana 420 menit
    adalah jatah SATU HARI (semua PDF pada tanggal itu), bukan per dokumen.
    """
    from collections import Counter, defaultdict
    import concurrent.futures

    counts = Counter()
    years = defaultdict(set)
    dates: dict[tuple, set[str]] = defaultdict(set)
    pdse_per_aset: dict[str, list[int]] = {}
    if len(pdf_paths) <= 1:
        return {"counts": counts, "years": dict(years), "dates": dict(dates), "pdse_per_aset": pdse_per_aset}

    max_w = min(8, max(2, len(pdf_paths)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_w) as ex:
        results = list(ex.map(lambda p: (p, _scan_pdf_batch_keys(p, split_multi_asset)), pdf_paths))

    for p, (cat, keys, yyyy, _ymd, _n_assets) in results:
        pref = pdf_to_prefix.get(p, "") if pdf_to_prefix else ""
        for k in keys:
            counts[(cat, k)] += 1
            counts[(pref, cat, k)] += 1
            if yyyy:
                years[(cat, k)].add(yyyy)
                years[(pref, cat, k)].add(yyyy)
            if _ymd:
                ymd_key = "-".join(_ymd)
                dates[(cat, k)].add(ymd_key)
                dates[(pref, cat, k)].add(ymd_key)

    # ── PDSE: 420 menit per HARI ──
    per_day: dict[str, list[tuple[Path, int]]] = defaultdict(list)
    for p, (cat, _keys, _yyyy, ymd, n_assets) in results:
        if cat == "PDSE" and ymd and n_assets > 0:
            per_day[ymd].append((p, n_assets))

    for items in per_day.values():
        share = 420 // len(items)
        alloc = [[max(15, share // n)] * n for _p, n in items]
        # Sisa pembulatan dibebankan ke aset pertama PDF pertama agar total per hari tepat 420.
        diff = 420 - sum(sum(a) for a in alloc)
        if diff:
            alloc[0][0] += diff
        for (p, _n), a in zip(items, alloc):
            pdse_per_aset[str(p)] = a

    return {"counts": counts, "years": dict(years), "dates": dict(dates), "pdse_per_aset": pdse_per_aset}


def main() -> int:
    import json
    import traceback

    args = parse_args()
    pdf_paths = resolve_inputs(args)
    if not pdf_paths:
        print("[WARNING] Tidak ada file PDF untuk diproses di folder input.")
        return 0

    pdf_to_prefix, multi_month, cross_year = resolve_pdf_period_map(pdf_paths)
    period_filter = (args.period_filter or "").strip().replace("\\", "/")
    if period_filter:
        pdf_paths = [p for p in pdf_paths if pdf_to_prefix.get(p, "").replace("\\", "/") == period_filter]
        if not pdf_paths:
            print(f"[INFO] Tidak ada file PDF untuk periode '{period_filter}'.")
            return 0

    sap_mapping = load_sap_mapping(args.sap_mapping)
    if sap_mapping:
        print(f"[INFO] Loaded SAP mapping: {len(sap_mapping)} Functional Locations", flush=True)
    else:
        print("[WARNING] No SAP mapping loaded", flush=True)

    render_crop = bool(args.render_crop or os.environ.get("RENDER_CROP", "0") in ("1", "true", "True"))
    resolution = args.resolution if args.resolution != DEFAULT_RESOLUTION else (300 if render_crop else DEFAULT_RESOLUTION)

    input_root = Path(args.input)
    output_root = Path(args.output)
    log_dir = Path(args.log_dir)
    export_base, raw_subdir = split_export_base_and_subdir(output_root, "03_export_foto")
    use_default_log = str(args.log_dir) == DEFAULT_LOG_DIR

    if not multi_month or period_filter:
        ensure_dir(output_root)
        ensure_dir(log_dir)
    else:
        kind_label = "Lintas Tahun -> Tahun/Bulan" if cross_year else "Multi-Bulan -> Per Bulan"
        print(f"[PERIODE] Terdeteksi batch {kind_label}; foto dipisah ke subfolder periode.", flush=True)

    total_exported = 0
    success_files = []
    failed_files = []
    skipped_files = []

    mode_label = f"📷 Crop Render Halaman (Resolusi: {resolution} DPI)" if render_crop else "📦 Ekstraksi Gambar Asli (Raw Objects)"
    print(f"[MODE] {mode_label}", flush=True)
    print(f"\n[START] Memulai ekstraksi foto dari {len(pdf_paths)} file PDF...\n", flush=True)

    # Pre-build WESEL target lookup once from 2025 target folder to avoid repetitive disk scans
    wesel_target_lookup = _build_wesel_target_lookup(args.target_dir)
    multi_date_lookup = _build_batch_date_info(pdf_paths, split_multi_asset=bool(args.split_multi_asset), pdf_to_prefix=pdf_to_prefix)
    # Set bersama lintas worker untuk mendeteksi folder aset yang ditulis lebih dari satu PDF.
    multi_date_lookup["written_by_batch"] = set()

    import concurrent.futures

    def _target_dirs_for_pdf(pdf_p: Path) -> tuple[Path, Path, str]:
        p_prefix = pdf_to_prefix.get(pdf_p, "")
        if not p_prefix:
            return output_root, log_dir, ""
        base_norm = str(export_base).replace("\\", "/").rstrip("/").upper()
        pref_norm = p_prefix.replace("\\", "/").strip("/").upper()
        if period_filter and (base_norm.endswith("/" + pref_norm) or base_norm == pref_norm):
            return output_root, log_dir, p_prefix
        p_out = export_base / p_prefix / raw_subdir
        p_log = (export_base / p_prefix / "logs") if use_default_log else log_dir
        ensure_dir(p_out)
        ensure_dir(p_log)
        return p_out, p_log, p_prefix

    max_workers = min(12, max(4, (os.cpu_count() or 4)))
    tasks = []
    for p in pdf_paths:
        p_out, p_log, p_pref = _target_dirs_for_pdf(p)
        tasks.append((p, p_out, p_log, args.start_page, resolution, input_root, sap_mapping, render_crop, wesel_target_lookup, multi_date_lookup, bool(args.split_multi_asset), p_pref))

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {executor.submit(_export_worker_job, t): t[0] for t in tasks}
        for idx, future in enumerate(concurrent.futures.as_completed(future_to_task), 1):
            # V4: regex progress pipeline_runner membaca [PROGRESS] i/total.
            print(f"[PROGRESS] {idx}/{len(pdf_paths)} PDF diekstrak", flush=True)
            pdf_path, exported, captured_logs, err_info, is_missing = future.result()
            if is_missing:
                print(f"[{idx}/{len(pdf_paths)}] ⏩ [SKIP] File tidak ditemukan: {pdf_path.name}", flush=True)
                skipped_files.append(pdf_path.name)
                continue

            print(f"[{idx}/{len(pdf_paths)}] 📄 {pdf_path.name}", flush=True)
            if captured_logs:
                for line in captured_logs.splitlines():
                    if line.strip():
                        print(line, flush=True)

            if err_info:
                err_type, err_msg, tb = err_info
                failed_files.append({
                    "file": pdf_path.name,
                    "error_type": err_type,
                    "error_msg": err_msg,
                    "traceback": tb
                })
                print(f"  ├── Jenis Kesalahan : {err_type}", flush=True)
                print(f"  ├── Keterangan      : {err_msg}", flush=True)
                tb_lines = [line.strip() for line in tb.strip().split("\n") if line.strip()]
                loc = tb_lines[-2] if len(tb_lines) >= 2 else err_msg
                print(f"  └── ❌ [ERROR] Gagal pada baris: {loc}\n", flush=True)
            else:
                total_exported += exported
                success_files.append(pdf_path.name)
                if exported > 0:
                    print(f"  └── [OK] {exported} foto berhasil diekspor\n", flush=True)
                else:
                    print(f"  └── [SKIP] Foto sudah ada / dilewati (0 foto baru)\n", flush=True)

    # ── Print Comprehensive Summary ──
    print("\n" + "=" * 65, flush=True)
    print("📊 RINGKASAN PROSES EKSPOR FOTO (Step 1):", flush=True)
    print(f"  • Total File PDF Discan   : {len(pdf_paths)} file", flush=True)
    print(f"  • Berhasil Diproses       : {len(success_files)} file", flush=True)
    print(f"  • Total Foto Diekspor     : {total_exported} foto", flush=True)
    print(f"  • File Dilewati (Skip)    : {len(skipped_files)} file", flush=True)
    print(f"  • File Mengalami Error    : {len(failed_files)} file", flush=True)
    print("=" * 65, flush=True)

    if failed_files:
        print("\n⚠️ DAFTAR LENGKAP FILE YANG GAGAL DIPROSES:", flush=True)
        for num, item in enumerate(failed_files, 1):
            print(f"  {num}. {item['file']}", flush=True)
            print(f"     └─ [{item['error_type']}]: {item['error_msg']}", flush=True)

        # Save structured error report to logs
        err_json_path = log_dir / "export_errors.json"
        try:
            with open(err_json_path, "w", encoding="utf-8") as ef:
                json.dump({
                    "total_pdf": len(pdf_paths),
                    "failed_count": len(failed_files),
                    "errors": failed_files
                }, ef, indent=2, ensure_ascii=False)
            print(f"\n📄 Detail error lengkap tersimpan di: {err_json_path}", flush=True)
        except Exception as log_err:
            print(f"[WARN] Gagal menyimpan log error ke JSON: {log_err}", flush=True)

        save_asset_location_mapping(output_root, log_dir)
        save_collage_sources(output_root, log_dir)
        if total_exported > 0:
            print(f"\n⚠️ {len(failed_files)} file gagal diekspor, namun {total_exported} foto berhasil diekspor. Melanjutkan pipeline...", flush=True)
            return 0
        else:
            print("\n❌ Pipeline dihentikan karena seluruh file gagal diproses.", flush=True)
            return 1

    # Persist asset location mapping once at end of pipeline
    save_asset_location_mapping(output_root, log_dir)
    save_collage_sources(output_root, log_dir)
    print("\n✅ SELURUH FILE PDF BERHASIL DIPROSES TANPA ERROR!\n", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
