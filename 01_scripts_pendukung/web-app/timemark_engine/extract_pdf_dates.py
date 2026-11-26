"""extract_pdf_dates.py — Ekstrak tanggal dari filename PDF 2025 (02_pdf_target)
dan tulis date.txt ke folder foto 03_photos_export.

v3 (2026-07-15): Filename-based matching. Parse date/category/identifier
langsung dari nama file. Pdfplumber fallback untuk format lama.
"""
import argparse
import datetime
import os
import re
import sys
import json
import shutil
from pathlib import Path
from collections import defaultdict

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

import pdfplumber

from export_pdf_foto import (
    extract_all_funclocs, 
    extract_identifier, 
    normalize_jpl_identifier, 
    STATION_TO_BTP,
    detect_category_from_filename,
    extract_station_from_filename,
    _detect_ws_bs_category,
)

DEFAULT_PDF_DIR = "./02_pdf_target"
DEFAULT_OUTPUT_ROOT = "./03_photos_export"

INDONESIAN_DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
INDONESIAN_MONTHS = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "Mei", 6: "Jun",
    7: "Jul", 8: "Agt", 9: "Sep", 10: "Okt", 11: "Nov", 12: "Des"
}

# ── Filename category keyword → Export folder category name ──
FILENAME_TO_CATEGORY = {
    "AXLE COUNTER": "AXC",
    "CATU DAYA": "CATUDAYA",
    "PINTU PERLINTASAN": "PINTU_PERLINTASAN",
    "SERAT OPTIK": "SERAT OPTIK",
    "SINYAL": "SINYAL",
    "WESEL": "WESEL",
    "PTPP": "PTPP",
    "CTS": "CTS",
    "PDSE": "PDSE",
    "PTDS": "PTDS",
    "PTLS": "PTLS",
    "TELEKOMUNIKASI": "TELEKOMUNIKASI",
    "CTC-CTS": "CTS",
    "POINT LOCK": "WESEL",
}
# Ordered longest-first for greedy matching
_CATEGORY_KEYWORDS = sorted(FILENAME_TO_CATEGORY.keys(), key=len, reverse=True)

# ── Identifier exceptions (target filename → export folder) ──
IDENTIFIER_EXCEPTIONS = {
    "ZP 41B": "ZP 41",  # Typo in original PDF target
    "J12B MSG": "J12 MSG",  # Arsip 2025 di MSG masih memakai J12B (aset master J12)
    "JPL 26": "JPL 26N",  # Filename sengaja tanpa N, aset aslinya 26N
}

# ── Station aliases (filename station → export folder station) ──
STATION_ALIASES = {
    "COS": "CIOMAS",  # Cilebut/Cigombong
    "CIOMAS": "COS",  # reverse
    "ER SINYAL": "ER",  # ER SINYAL CLT -> ER CLT
    "ER TELKOM": "ER RADIO",  # ER TELKOM CIOMAS -> ER RADIO CIOMAS
    "ER RADIO": "ER TELKOM",  # reverse
}

# ── Category aliases (when folders are in different category) ──
# JPL folder bisa di PTPP, PTPP folder bisa di JPL
CATEGORY_ALIASES = {
    "JPL": ["PTPP"],
    "PTPP": ["JPL"],
}

MONTH_MAP = {
    "januari": 1, "jan": 1, "februari": 2, "feb": 2,
    "maret": 3, "mar": 3, "april": 4, "apr": 4,
    "mei": 5, "may": 5, "juni": 6, "jun": 6,
    "juli": 7, "jul": 7, "agustus": 8, "agt": 8, "aug": 8,
    "september": 9, "sep": 9, "oktober": 10, "okt": 10,
    "november": 11, "nov": 11, "desember": 12, "des": 12
}


def parse_date_indonesian(text: str) -> datetime.date | None:
    """Parse date from Indonesian text (fallback for old-format PDFs)."""
    # 1. DD Bulan YYYY
    pattern = re.compile(
        r"(\d{1,2})\s+(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember|jan|feb|mar|apr|jun|jul|agt|aug|sep|okt|nov|des)\s+(\d{4})",
        re.IGNORECASE
    )
    match = pattern.search(text)
    if match:
        day = int(match.group(1))
        month_str = match.group(2).lower()
        year = int(match.group(3))
        month = MONTH_MAP.get(month_str)
        if month:
            try:
                return datetime.date(year, month, day)
            except ValueError:
                pass

    # 2. YYYY-MM-DD
    iso_pattern = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
    match = iso_pattern.search(text)
    if match:
        try:
            return datetime.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            pass

    # 3. DD-MM-YYYY
    dd_pattern = re.compile(r"(\d{2})-(\d{2})-(\d{4})")
    match = dd_pattern.search(text)
    if match:
        try:
            return datetime.date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        except ValueError:
            pass

    return None


def format_date_target(dt: datetime.date) -> str:
    day_name = INDONESIAN_DAYS[dt.weekday()]
    month_name = INDONESIAN_MONTHS[dt.month]
    return f"{day_name}, {month_name} {dt.day:02d} {dt.year}"


def parse_date_from_filename(date_str: str) -> datetime.date | None:
    """Parse DD-MM-YYYY string → date object."""
    m = re.match(r'^(\d{2})-(\d{2})-(\d{4})$', date_str)
    if not m:
        return None
    try:
        return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def parse_target_filename(filename: str) -> tuple[str, str, str] | None:
    """Parse 'PERAWATAN TYPE ID STATION DD-MM-YYYY.pdf' → (category, identifier, date_str).
    
    Returns None if filename doesn't match expected format.
    """
    stem = Path(filename).stem  # Remove .pdf
    # Fix double .pdf.pdf
    if stem.lower().endswith('.pdf'):
        stem = stem[:-4]
    # Strip trailing (N) duplicate suffix
    stem = re.sub(r'\s*\(\d+\)\s*$', '', stem)

    # Match: PERAWATAN {asset_part} DD-MM-YYYY
    m = re.match(r'^PERAWATAN\s+(.+?)\s+(\d{2}-\d{2}-\d{4})$', stem)
    if not m:
        return None

    asset_part = m.group(1).strip()
    date_str = m.group(2)

    # Find category keyword (longest match first)
    category = None
    identifier = None
    for kw in _CATEGORY_KEYWORDS:
        if asset_part.startswith(kw + ' '):
            category = FILENAME_TO_CATEGORY[kw]
            identifier = asset_part[len(kw):].strip()
            break

    if not category or not identifier:
        return None

    # Apply identifier exceptions (exact identifier match, not substring)
    # e.g. "JPL 26" → "JPL 26N" should NOT turn "JPL 26N CLT" into "JPL 26NN CLT"
    ident_exact = identifier  # e.g. "JPL 26 CLT"
    for old, new in IDENTIFIER_EXCEPTIONS.items():
        # Match exact identifier or same prefix (first 2 tokens match)
        tokens = identifier.split()
        old_tokens = old.split()
        if len(tokens) >= len(old_tokens) and tokens[:len(old_tokens)] == old_tokens:
            rest = ' '.join(tokens[len(old_tokens):])
            identifier = f"{new} {rest}".strip() if rest else new

    # ── CATUDAYA: map filename identifier → export folder identifier ──
    # "ER SINYAL BOO" → "BOO", "ER SINYAL CLT" → "CLT", "ER RADIO BOO" → "RADIO_BOO"
    if category == "CATUDAYA":
        for prefix in ["ER SINYAL ", "ER RADIO "]:
            if identifier.startswith(prefix):
                code = identifier[len(prefix):].strip()
                identifier = f"RADIO_{code}" if prefix == "ER RADIO " else code
                break

    # ── SERAT OPTIK: strip "OTB " prefix and map "BOO" / "BOGOR" / "RUANG RADIO BOGOR" / "ER RADIO BOO" -> "RUANG RADIO BOO" ──
    if category == "SERAT OPTIK":
        if identifier.startswith("OTB "):
            identifier = identifier[4:].strip()
        if identifier in ("BOO", "BOGOR", "RUANG RADIO BOGOR", "ER RADIO BOO", "ER TELKOM BOO"):
            identifier = "RUANG RADIO BOO"
        elif identifier == "ER SINYAL CGB":
            identifier = "ER SINYAL IB CGB"
        elif identifier == "ER SINYAL COS":
            identifier = "ER SINYAL IB COS"

    # ── PINTU_PERLINTASAN: map category to JPL (folder export pake JPL)
    # dan normalisasi identifier
    if category == "PINTU_PERLINTASAN":
        category = "JPL"
        # Strip "ELEKTRIK" dari "JPL ELEKTRIK BNR BOP - BTT"
        identifier = re.sub(r'\s*ELEKTRIK\s*', ' ', identifier).strip()
        # Normalize " - " (space-dash-space) → "-" biar _alternate_ids cocok
        identifier = identifier.replace(' - ', '-')
        # Samakan pasangan kode stasiun: CLT-BOO dan BOO-CLT harus identik.
        def _canon_pair(m):
            a, b = m.group(1), m.group(2)
            return f"{min(a, b)}-{max(a, b)}"
        identifier = re.sub(r'\b([A-Z]{3})-([A-Z]{3})\b', _canon_pair, identifier)

    if category == "PTPP":
        identifier = re.sub(r'\s*ELEKTRIK\s*', ' ', identifier).strip()
        identifier = identifier.replace(' - ', '-')
        def _ptpp_pair(m):
            a, b = m.group(1), m.group(2)
            return f"{min(a, b)}-{max(a, b)}"
        identifier = re.sub(r'\b([A-Z]{3})-([A-Z]{3})\b', _ptpp_pair, identifier)
        identifier = re.sub(r'\bJPL\s+0+(\d+[A-Z]?)\b', r'JPL \1', identifier)

    return (category, identifier, date_str)


def _has_jpg(d: Path) -> bool:
    try:
        with os.scandir(d) as entries:
            for entry in entries:
                if entry.name.lower().endswith(".jpg"):
                    return True
    except OSError:
        pass
    return False


def extract_date_from_pdf(pdf_path) -> datetime.date | None:
    """Fallback: read date from PDF page 1 via PyMuPDF fitz with pdfplumber fallback."""
    try:
        import warnings; warnings.filterwarnings("ignore", category=FutureWarning)
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        with fitz.open(str(pdf_path)) as doc:
            if len(doc) > 0:
                t = doc[0].get_text() or ""
                dt = parse_date_indonesian(t)
                if dt:
                    return dt
    except Exception:
        pass
    try:
        with pdfplumber.open(str(pdf_path)) as pdf:
            if not pdf.pages:
                return None
            return parse_date_indonesian(pdf.pages[0].extract_text() or "")
    except Exception:
        return None


def build_folder_lookup(output_root: Path) -> dict[tuple[str, str], list[Path]]:
    """Pre-scan 03_photos_export/ → {(category, identifier): [folder_path]}.
    
    Also adds prefix-based alternate keys for fuzzy matching.
    E.g. folder "JPL 07 BOO-BOP" also gets key "JPL 07 BOO" so filename
    "PERAWATAN SERAT OPTIK JPL 07 BOO ..." can match it.
    """
    lookup = defaultdict(list)
    if not output_root.exists():
        return lookup

    # Station suffixes that funcloc-derived folder names may add
    _STATION_SUFFIXES = ["BOP-BTT", "BOO-BOP", "BJD-CLT", "CLT-BOO", "BOO-CLT",
                         "CCR-MSG", "MSG-BTT", "BTT-MSG", "MSG-CCR", "CLT-BJD"]

    for btp_dir in output_root.iterdir():
        if not btp_dir.is_dir():
            continue
        for cat_dir in btp_dir.iterdir():
            if not cat_dir.is_dir():
                continue
            category = cat_dir.name
            for ident_dir in cat_dir.iterdir():
                if not ident_dir.is_dir():
                    continue
                if _has_jpg(ident_dir):
                    key = (category, ident_dir.name)
                    lookup[key].append(ident_dir)

                    # Strip _DD-MM or _DD-MM_partN suffix if present → also map base identifier for any category
                    # e.g. "W13 BOO_02-01" → base "W13 BOO", "CLT_05-01_part2" → base "CLT"
                    name = ident_dir.name
                    suf_m = re.match(r'^(.+?)_(\d{2}-\d{2}(?:-\d{4})?(?:_part\d+)?)$', name)
                    if suf_m:
                        base_name = suf_m.group(1)
                        base_key = (category, base_name)
                        if base_key not in lookup:
                            lookup[base_key] = []
                        if ident_dir not in lookup[base_key]:
                            lookup[base_key].append(ident_dir)

                    # Add fuzzy/prefix keys (strip compound station suffixes)
                    # "MJ28 BOP-BTT" -> keys: "MJ28 BOP", "MJ28 BTT", "MJ28"
                    # "JPL 07 BOO-BOP" -> keys: "JPL 07 BOO", "JPL 07 BOP", "JPL 07"
                    for suffix in _STATION_SUFFIXES:
                        if name.endswith(suffix):
                            base = name[:-len(suffix)].strip().rstrip("-").strip()
                            parts = suffix.split("-")
                            if base:
                                # Add each station part as a key
                                for part in parts:
                                    part_key = (category, f"{base} {part}")
                                    if part_key not in lookup:
                                        lookup[part_key] = []
                                    if ident_dir not in lookup[part_key]:
                                        lookup[part_key].append(ident_dir)
                                # Add base-only variant
                                base_key = (category, base)
                                if base_key not in lookup:
                                    lookup[base_key] = []
                                if ident_dir not in lookup[base_key]:
                                    lookup[base_key].append(ident_dir)

                    # Add alias variants (COS <-> CIOMAS etc)
                    for alias_from, alias_to in STATION_ALIASES.items():
                        if re.search(rf'\b{re.escape(alias_from)}\b', name, re.IGNORECASE):
                            alias_name = re.sub(
                                rf'\b{re.escape(alias_from)}\b', alias_to, name, flags=re.IGNORECASE
                            )
                            alt_key = (category, alias_name)
                            if alt_key not in lookup:
                                lookup[alt_key] = []
                            if ident_dir not in lookup[alt_key]:
                                lookup[alt_key].append(ident_dir)

                    # Add RADIO_ prefix variants: "RADIO_COS" → also key (cat, "COS")
                    if name.startswith("RADIO_"):
                        stripped_name = name[len("RADIO_"):]
                        stripped_key = (category, stripped_name)
                        if stripped_key not in lookup:
                            lookup[stripped_key] = []
                        if ident_dir not in lookup[stripped_key]:
                            lookup[stripped_key].append(ident_dir)

    return lookup


def normalize_identifier(ident: str) -> str:
    """Normalize identifier by sorting multi-station suffixes alphabetically."""
    if not ident:
        return ident
    if ident.startswith("JPL "):
        # "JPL CLT-BOO" hanya 2 token dan dilewati normalize_jpl_identifier;
        # samakan pasangan stasiun di sini agar CLT-BOO == BOO-CLT.
        tail = ident[4:]
        if re.fullmatch(r'[A-Za-z]{3}-[A-Za-z]{3}', tail):
            a, b = tail.upper().split('-')
            return f"JPL {min(a, b)}-{max(a, b)}"
        return normalize_jpl_identifier(ident)
    parts = ident.rsplit(" ", 1)
    if len(parts) == 2:
        base, station = parts
        if "-" in station:
            st_parts = station.split("-")
            st_parts.sort()
            return f"{base} {'-'.join(st_parts)}"
    return ident


def _alternate_ids(identifier: str) -> list[str]:
    """Generate alternate identifiers from compound station suffixes and radio prefixes.
    
    E.g. 'UB101 BJD-CLT' -> ['UB101 BJD', 'UB101 CLT']
         'JPL 07 BOO-BOP' -> ['JPL 07 BOO', 'JPL 07 BOP']
         'RADIO_COS' <-> 'COS'
    """
    alts = []
    # JPL 02 BOO <-> JPL 2 BOO: daftarkan kedua varian zero-padding.
    m_jpl = re.match(r'^JPL\s+0+(\d+[A-Z]?)\b(.*)$', identifier.upper())
    if m_jpl:
        alts.append(f"JPL {m_jpl.group(1)}{m_jpl.group(2)}")
    m_plain = re.match(r'^JPL\s+(\d+[A-Z]?)\b(.*)$', identifier.upper())
    if m_plain and len(m_plain.group(1)) == 1:
        alts.append(f"JPL 0{m_plain.group(1)}{m_plain.group(2)}")
    if identifier.startswith("RADIO_"):
        alts.append(identifier[len("RADIO_"):])
    elif identifier in ("BOO", "CLT", "BJD", "BOP", "BTT", "CGB", "COS", "MSG", "CCR"):
        alts.append(f"RADIO_{identifier}")
    parts = identifier.rsplit(" ", 1)
    if len(parts) == 2:
        base, station = parts
        if "-" in station:
            for p in station.split("-"):
                alts.append(f"{base} {p}")
    codes = re.findall(r'\b(BOO|CLT|BJD|BOP|BTT|CGB|CS|COS|MSG|CCR)\b', identifier, re.I)
    if not codes:
        fn_upper = identifier.upper()
        for full_st, st_code in [
            ("BOGOR PALEDANG", "BOP"), ("BATU TULIS", "BTT"), ("BATUTULIS", "BTT"),
            ("BOJONGGEDE", "BJD"), ("BOJONG GEDE", "BJD"), ("CIGOMBONG", "CGB"),
            ("CICURUG", "CCR"), ("CILEBUT", "CLT"), ("CIOMAS", "COS"),
            ("MASENG", "MSG"), ("BOGOR", "BOO"),
        ]:
            if full_st in fn_upper:
                codes = [st_code]
                break
    if codes:
        st = 'COS' if codes[0].upper() == 'CS' else codes[0].upper()
        if st not in alts and st != identifier:
            alts.append(st)
        st_rad = f'RADIO_{st}'
        if st_rad not in alts and st_rad != identifier:
            alts.append(st_rad)
    return alts


MAPPING_FILE = Path("logs/asset_folder_mapping.json")


def load_folder_mapping(path: Path = MAPPING_FILE) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_folder_mapping(path: Path, mapping: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text(json.dumps(mapping, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        print(f"[WARNING] Gagal menyimpan {path}: {e}")


def prepare_multi_date_folders(output_root: Path, pdf_files: list[Path], logs_dir: Path = Path("logs")) -> dict:
    """Streamlined Step 2: Since Step 1 (Early Binding) creates suffixed folders directly,
    physical folder duplication and renaming in Step 2 is bypassed to avoid redundant I/O
    and prevent recursive naming (_DD-MM_DD-MM).
    """
    return {}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ekstrak tanggal dari filename PDF target → date.txt di folder foto export."
    )
    parser.add_argument("--pdf-dir", default=DEFAULT_PDF_DIR,
                        help=f"Folder PDF target. Default: {DEFAULT_PDF_DIR}")
    parser.add_argument("--split-multi-asset", action="store_true",
                        help="Dukung pencocokan tanggal untuk folder aset yang dipecah per baris.")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_ROOT,
                        help=f"Folder root foto export. Default: {DEFAULT_OUTPUT_ROOT}")
    parser.add_argument("--period-filter", default="",
                        help="Filter periode (misal '01. JANUARI' atau '2025/01. JANUARI').")
    parser.add_argument("--exclude-file", default="",
                        help="Path ke berkas JSON filter aset yang dikecualikan (photo_selection.json).")
    args = parser.parse_args()

    pdf_dir = Path(args.pdf_dir).resolve()
    output_root = Path(args.output_dir).resolve()
    split_multi_asset = bool(getattr(args, "split_multi_asset", False))
    exclude_file = getattr(args, "exclude_file", "") or ""

    if not pdf_dir.is_dir():
        print(f"[ERROR] Folder PDF '{pdf_dir}' tidak ditemukan.")
        return 1

    EXCLUDE_DIRS = {"backups", "backup", "_temp_merged", "05_pdf_merged", "03_export_foto", "03_photos_export", "04_photos_edited", "04_foto_edited", ".git", "node_modules"}
    EXCLUDE_LOWER = {x.lower() for x in EXCLUDE_DIRS}
    def _is_sub_excluded(p: Path, base: Path) -> bool:
        try:
            sub_parts = [x.lower() for x in p.relative_to(base).parts[:-1]]
        except Exception:
            sub_parts = [x.lower() for x in p.parts[:-1]]
        return any(x in EXCLUDE_LOWER for x in sub_parts)

    pdf_files = sorted([p for p in pdf_dir.rglob("*.pdf") if not _is_sub_excluded(p, pdf_dir) and p.is_file()])
    if not pdf_files:
        print(f"Tidak ada PDF di '{pdf_dir}'.")
        return 0

    from export_pdf_foto import resolve_pdf_period_map, split_export_base_and_subdir
    pdf_to_prefix, multi_month, _ = resolve_pdf_period_map(pdf_files)
    period_filter = (getattr(args, "period_filter", "") or "").strip().replace("\\", "/")

    if period_filter:
        pdf_files = [p for p in pdf_files if pdf_to_prefix.get(p, "").replace("\\", "/") == period_filter]
        if not pdf_files:
            print(f"Tidak ada PDF untuk periode '{period_filter}'.")
            return 0
        period_batches = [("", pdf_files, output_root)]
    elif multi_month:
        export_base, raw_subdir = split_export_base_and_subdir(output_root, "03_export_foto")
        grouped: dict[str, list[Path]] = {}
        for p in pdf_files:
            grouped.setdefault(pdf_to_prefix.get(p, ""), []).append(p)
        period_batches = [
            (pref, p_list, (export_base / pref / raw_subdir) if pref else output_root)
            for pref, p_list in sorted(grouped.items(), key=lambda x: x[0])
        ]
    else:
        period_batches = [("", pdf_files, output_root)]

    updated = 0
    unchanged = 0
    skipped = 0
    missed = 0
    errors = 0
    fallback_used = 0

    for pref_label, batch_pdfs, batch_out_root in period_batches:
        if pref_label:
            print(f"\n── Periode: {pref_label} ({len(batch_pdfs)} PDF) ──", flush=True)
        u, uc, sk, ms, er, fb = _extract_dates_for_batch(batch_pdfs, pdf_dir, batch_out_root, split_multi_asset, exclude_file=exclude_file)
        updated += u
        unchanged += uc
        skipped += sk
        missed += ms
        errors += er
        fallback_used += fb

    print(
        f"\nSelesai: {updated} ditulis, {unchanged} tidak berubah, "
        f"{missed} miss, {skipped} skip, {errors} error, "
        f"{fallback_used} fallback pdfplumber."
    )
    return 0


def _extract_dates_for_batch(pdf_files: list[Path], pdf_dir: Path, output_root: Path, split_multi_asset: bool, exclude_file: str = "") -> tuple[int, int, int, int, int, int]:
    """Validasi tanggal untuk satu batch PDF ke output_root."""
    prepare_multi_date_folders(output_root, pdf_files)

    excluded = set()
    if exclude_file and os.path.isfile(exclude_file):
        try:
            from selection_filter import load_excluded
            excluded = load_excluded(exclude_file)
        except Exception:
            pass

    print(f"Pre-scan folder lookup dari '{output_root.name}'...")
    folder_lookup = build_folder_lookup(output_root)
    total_folders = sum(len(v) for v in folder_lookup.values())
    print(f"  {len(folder_lookup)} unique identifiers, {total_folders} folder.\n")

    print(f"Processing {len(pdf_files)} PDF dari '{pdf_dir.name}'...\n")

    updated = 0
    unchanged = 0
    skipped = 0
    missed = 0
    errors = 0
    fallback_used = 0

    for idx, pdf_path in enumerate(pdf_files, 1):
        fname = pdf_path.name
        if idx == 1 or idx % 25 == 0 or idx == len(pdf_files):
            print(f"[PROGRESS] {idx}/{len(pdf_files)} PDF", flush=True)

        # ── Try filename parsing first ──
        parsed = parse_target_filename(fname)
        base_category = None
        base_identifier = None
        dt = None

        if parsed:
            base_category, base_identifier, date_str = parsed
            dt = parse_date_from_filename(date_str)
        
        if not base_category:
            base_category = detect_category_from_filename(fname)
        if not base_identifier:
            base_identifier = extract_station_from_filename(fname)
        
        if not dt:
            dt = extract_date_from_pdf(pdf_path)
            fallback_used += 1
            if not dt:
                print(f"[SKIP] {fname}: tanggal tidak ditemukan", flush=True)
                skipped += 1
                continue

        formatted = format_date_target(dt)

        # Kategori multi-aset perlu semua funcloc; kategori biasa cukup dari filename.
        all_funclocs = []
        if (not parsed or split_multi_asset or base_category in {
            "AXC", "WESEL", "SINYAL", "JPL", "PINTU_PERLINTASAN",
            "PTPP", "PDSE", "PTDS", "PTLS", "CATUDAYA", "SERAT OPTIK",
        }):
            try:
                import warnings; warnings.filterwarnings("ignore", category=FutureWarning)
                try:
                    import pymupdf as fitz
                except ImportError:
                    import fitz
                with fitz.open(str(pdf_path)) as doc:
                    if len(doc) > 0:
                        text = doc[0].get_text() or ""
                        all_funclocs = extract_all_funclocs(text)
            except Exception:
                try:
                    with pdfplumber.open(str(pdf_path)) as pdf:
                        if pdf.pages:
                            text = pdf.pages[0].extract_text() or ""
                            all_funclocs = extract_all_funclocs(text)
                except Exception as exc:
                    print(f"[ERROR] {fname}: gagal membaca halaman pertama: {exc}", flush=True)
                    errors += 1

        identifiers_to_process = []
        if all_funclocs and base_category:
            cat_lookup = base_category
            if cat_lookup in ("PTLS", "PDSE", "PTDS") or cat_lookup == "UNKNOWN":
                ws_bs = _detect_ws_bs_category(" ".join(all_funclocs))
                if ws_bs:
                    cat_lookup = ws_bs
            for fl in all_funclocs:
                ident = extract_identifier(fl, base_category, split_multi_asset=split_multi_asset)
                # Fallback nama aset per baris: folder foto memakai teks setelah ':'
                # (PESAWAT TELEPON JPL 01 BOO, DATA LOGGER BOP, GENSET ER RADIO BOO).
                asset_name = fl.split(":", 1)[1].strip() if ":" in fl else fl.strip()
                asset_name = " ".join(asset_name.split())
                if (not ident or (folder_lookup and (cat_lookup, asset_name) not in folder_lookup
                                  and (cat_lookup, ident) not in folder_lookup)):
                    if asset_name:
                        ident = asset_name
                if ident:
                    # Apply exceptions
                    for old, new in IDENTIFIER_EXCEPTIONS.items():
                        tokens = ident.split()
                        old_tokens = old.split()
                        if len(tokens) >= len(old_tokens) and tokens[:len(old_tokens)] == old_tokens:
                            rest = ' '.join(tokens[len(old_tokens):])
                            ident = f"{new} {rest}".strip() if rest else new
                    
                    if not split_multi_asset:
                        if base_category == "CATUDAYA":
                            for prefix in ["ER SINYAL ", "ER RADIO "]:
                                if ident.startswith(prefix):
                                    code = ident[len(prefix):].strip()
                                    ident = f"RADIO_{code}" if prefix == "ER RADIO " else code
                                    break
                        if base_category in ("PTLS", "PDSE", "PTDS"):
                            # Strip RADIO_ prefix: "RADIO_BOO" → "BOO"
                            ident = re.sub(r'^RADIO_', '', ident)
                    if base_category in ("PINTU_PERLINTASAN", "JPL", "PTPP"):
                        ident = re.sub(r'\s*ELEKTRIK\s*', ' ', ident).strip()
                        ident = ident.replace(' - ', '-')
                        ident = re.sub(r'\bJPL\s+0+(\d+[A-Z]?)\b', r'JPL \1', ident)
                        def _canon_pair_local(m):
                            a, b = m.group(1), m.group(2)
                            return f"{min(a, b)}-{max(a, b)}"
                        ident = re.sub(r'\b([A-Z]{3})-([A-Z]{3})\b', _canon_pair_local, ident)
                    
                    norm = normalize_identifier(ident)
                    identifiers_to_process.append((base_category, norm, ident))

        if not identifiers_to_process and base_category and base_identifier:
            # Fallback to single identifier from filename
            norm = normalize_identifier(base_identifier)
            identifiers_to_process.append((base_category, norm, base_identifier))

        # Deduplicate preserving order
        seen = set()
        unique_idents = []
        for cat, norm, orig in identifiers_to_process:
            if orig not in seen:
                seen.add(orig)
                unique_idents.append((cat, norm, orig))

        if not unique_idents:
            print(f"[SKIP] {fname}: category/identifier tidak terdeteksi", flush=True)
            skipped += 1
            continue

        for cat, norm_id, orig_id in unique_idents:
            if cat == "PINTU_PERLINTASAN":
                cat = "JPL"
                
            # -- Look up folder --
            matches = []
            
            # Try suffixed match first (date from target PDF filename)
            if dt:
                date_suffix = dt.strftime("_%d-%m")
                part_match = re.search(r'\((2|3|4)\)', fname)
                if part_match:
                    date_suffix = f"{date_suffix}_part{part_match.group(1)}"
                suffixed_id = f"{orig_id}{date_suffix}"
                matches = folder_lookup.get((cat, suffixed_id), [])
                if not matches:
                    suffixed_norm = f"{norm_id}{date_suffix}"
                    matches = folder_lookup.get((cat, suffixed_norm), [])
            
            if not matches:
                matches = folder_lookup.get((cat, orig_id), [])
            if not matches:
                matches = folder_lookup.get((cat, norm_id), [])
            
            if not matches:
                # -- Try alternate identifiers (compound station) --
                for alt in _alternate_ids(orig_id):
                    alt_matches = folder_lookup.get((cat, alt), [])
                    if not alt_matches:
                        alt_matches = folder_lookup.get((cat, normalize_identifier(alt)), [])
                    if alt_matches:
                        matches = alt_matches
                        break

            # -- Try fallback categories (JPL↔PTPP cross-category folders) --
            if not matches:
                for alt_cat in CATEGORY_ALIASES.get(cat, []):
                    alt_matches = folder_lookup.get((alt_cat, orig_id), [])
                    if 'suffixed_id' in locals() and suffixed_id and not alt_matches:
                        alt_matches = folder_lookup.get((alt_cat, suffixed_id), [])
                    if not alt_matches:
                        alt_matches = folder_lookup.get((alt_cat, norm_id), [])
                    if not alt_matches:
                        for alt in _alternate_ids(orig_id):
                            alt_matches = folder_lookup.get((alt_cat, alt), [])
                            if alt_matches:
                                break
                    if alt_matches:
                        matches = alt_matches
                        break

            if not matches:
                print(f"[MISS] {fname}: {cat}/{orig_id} -> folder tidak ditemukan / belum ada foto (.jpg)", flush=True)
                missed += 1
                continue

            for folder in matches:
                # date.txt dihapus; Step 2 hanya memvalidasi folder dan tanggal PDF tercentang
                try:
                    btp_name = folder.parent.parent.name
                    cat_name = folder.parent.name
                    ident_name = folder.name
                    if excluded:
                        from selection_filter import is_selected
                        if not is_selected(excluded, btp_name, cat_name, ident_name):
                            skipped += 1
                            continue
                    updated += 1
                except Exception as e:
                    print(f"[ERROR] {fname}: {folder}: {e}", flush=True)
                    errors += 1

    return updated, unchanged, skipped, missed, errors, fallback_used


if __name__ == "__main__":
    import sys
    sys.exit(main())
