#!/usr/bin/env python3
"""scheduler.py — Generate schedule.json: urutan PDF → Tim + jam.

Pipeline: export_pdf_foto → extract_pdf_dates → scheduler.py → edit_timemark → merge_pdf_foto

Schedule records are grouped by PDF; each child asset keeps per-photo timestamps.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from datetime import datetime, date, timedelta
from collections import defaultdict, Counter

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

import pdfplumber

from export_pdf_foto import (
    sanitize_segment, ensure_dir, load_sap_mapping, SAP_MAPPING_PATH,
    detect_category_from_filename, extract_station_from_filename, STATION_TO_BTP,
    extract_identifier, extract_funcloc_from_text, extract_all_funclocs,
    determine_btp, _detect_ws_bs_category, _build_batch_date_info,
    resolve_pdf_period_map, split_export_base_and_subdir,
)
from extract_pdf_dates import extract_date_from_pdf, format_date_target, IDENTIFIER_EXCEPTIONS
try:
    from correct_serat_optik_cores import get_target_core_for_asset, is_serat_optik_file
except ImportError:
    try:
        from timemark_engine.correct_serat_optik_cores import get_target_core_for_asset, is_serat_optik_file
    except ImportError:
        def get_target_core_for_asset(funloc: str, name: str, is_jpl: bool = False) -> int:
            return 12 if "JPL" in (name or "") or "JPL" in (funloc or "") else 24
        def is_serat_optik_file(p):
            return "SERAT OPTIK" in str(p).upper() or "OTB" in str(p).upper()

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

MONTH_MAP = {
    "januari": 1, "jan": 1, "februari": 2, "feb": 2,
    "maret": 3, "mar": 3, "april": 4, "apr": 4,
    "mei": 5, "may": 5, "juni": 6, "jun": 6,
    "juli": 7, "jul": 7, "agustus": 8, "agt": 8, "aug": 8, "agu": 8,
    "september": 9, "sep": 9, "oktober": 10, "okt": 10,
    "november": 11, "nov": 11, "desember": 12, "des": 12,
}

# Default waktu (minutes) per category
CATEGORY_DEFAULT_WAKTU = {
    "AXC": 45,
    "BASESTATION 1 TAHUNAN": 45,
    "BASESTATION 3 BULANAN": 45,
    "BASESTATION 6 BULANAN": 45,
    "CATUDAYA": 45,
    "CTS": 45,
    "JPL": 45,
    "PDSE": 420,
    "PTDS": 45,
    "PTLS": 45,
    "PTPP": 45,
    "SERAT OPTIK": 60,
    "SINYAL": 30,
    "WAYSTATION 1 TAHUNAN": 45,
    "WAYSTATION 3 BULANAN": 45,
    "WAYSTATION 6 BULANAN": 45,
    "WESEL": 30,
}


def _parse_date(text: str) -> date | None:
    """Parse date string from date.txt format 'Senin, Jan 06 2025', '14 Agu 2025', or ISO."""
    if not text:
        return None
    cleaned = re.sub(r'^[A-Za-z]+,\s*', '', text).strip().lower()

    # 1. Month DD YYYY (e.g. 'jan 06 2025', 'agu 14 2025')
    m1 = re.match(r"([a-z]+)\s+(\d{1,2})\s+(\d{4})", cleaned)
    if m1:
        mon_str, day_str, yr_str = m1.groups()
        if mon_str in MONTH_MAP:
            try:
                return date(int(yr_str), MONTH_MAP[mon_str], int(day_str))
            except ValueError:
                pass

    # 2. DD Month YYYY (e.g. '14 agu 2025', '14 agustus 2025')
    m2 = re.match(r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", cleaned)
    if m2:
        day_str, mon_str, yr_str = m2.groups()
        if mon_str in MONTH_MAP:
            try:
                return date(int(yr_str), MONTH_MAP[mon_str], int(day_str))
            except ValueError:
                pass

    # 3. YYYY-MM-DD
    m3 = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", cleaned)
    if m3:
        try:
            return date(int(m3.group(1)), int(m3.group(2)), int(m3.group(3)))
        except ValueError:
            pass

    # 4. DD-MM-YYYY
    m4 = re.match(r"(\d{1,2})-(\d{1,2})-(\d{4})", cleaned)
    if m4:
        try:
            return date(int(m4.group(3)), int(m4.group(2)), int(m4.group(1)))
        except ValueError:
            pass

    return None


def load_mapping(path: Path) -> dict:
    p = Path(path)
    if not p.exists():
        candidate = Path(__file__).parent / p.name
        if candidate.exists():
            p = candidate
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    result = {}
    for asset_type, details in data.items():
        if asset_type.startswith("_"):
            continue
        for detail, info in details.items():
            if detail.startswith("_"):
                continue
            result[(asset_type, detail)] = info["asset_id"]
    return result


def load_data_acuan(path: Path) -> dict[int, dict]:
    p = Path(path)
    if not p.exists():
        candidate = Path(__file__).parent / p.name
        if candidate.exists():
            p = candidate
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    return {a["id"]: a for a in data["aset"]}


def get_waktu(category: str, mapping: dict, acuan: dict) -> int:
    """Get waktu in minutes for a category. Try mapping first, then default."""
    # Try lookup via category in mapping
    for (asset_type, detail), asset_id in mapping.items():
        if category in asset_type or category in detail:
            if asset_id in acuan:
                return acuan[asset_id]["waktu_menit"]
    # Default per category
    return CATEGORY_DEFAULT_WAKTU.get(category, 45)


def _alternate_ids(identifier: str) -> list[str]:
    alts = []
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


def m2hhmm(m: int) -> str:
    rem_m = int(round(m)) % (24 * 60)
    return f"{int(rem_m // 60):02d}:{int(rem_m % 60):02d}"


def m2iso(d: date, m: int) -> str:
    return (datetime(d.year, d.month, d.day) + timedelta(minutes=int(round(m)))).isoformat()


def is_serat_optik_pdf(pdf_path: Path) -> bool:
    return "SERAT OPTIK" in pdf_path.parts or "OPTIK" in pdf_path.parts


def extract_core_count(doc) -> int | None:
    if not doc.pages:
        return None
    text = doc.pages[0].extract_text() or ""
    m = re.search(r'Jumlah Core[^\d]*(\d+)', text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return None


def _determine_btp(identifier: str, pdf_path: Path = None) -> str:
    """Determine BTP from identifier or pdf path.
    Delegates to canonical determine_btp in export_pdf_foto.py."""
    fallback = pdf_path.name if pdf_path else None
    btp = determine_btp(identifier, fallback)
    return btp if btp != "UNKNOWN" else "BTP JAK"



# Categories where each funcloc = separate folder with own 3 photos
MULTI_ROW_CATEGORIES = {"SINYAL", "WESEL", "AXC"}


def _process_pdf_pass1(pdf_path: Path, mapping: dict, acuan: dict, k_map: dict, p_map: dict, photos_dir: Path | None = None, multi_date_lookup: dict | None = None, split_multi_asset: bool = False, existing_photo_dirs: set | None = None):
    from extract_pdf_dates import parse_target_filename, parse_date_from_filename, parse_date_indonesian
    import warnings; warnings.filterwarnings("ignore", category=FutureWarning)
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    target_info = parse_target_filename(pdf_path.name)
    category = None
    identifier = None
    pdf_date: date | None = None
    date_str = None

    if target_info:
        category, identifier, dt_raw = target_info
        pdf_date = parse_date_from_filename(dt_raw)
        if pdf_date:
            date_str = format_date_target(pdf_date)

    # Read page 1 text using fitz
    page1_text = ""
    personnel_names = []
    try:
        with fitz.open(str(pdf_path)) as doc:
            if len(doc) > 0:
                page1_text = doc[0].get_text() or ""
                if k_map or p_map:
                    try:
                        from audit_and_correct_personnel import extract_personnel_from_pdf
                        _, _, personnel_names = extract_personnel_from_pdf(doc, k_map, p_map)
                    except Exception:
                        pass
    except Exception:
        pass

    if not category:
        category = detect_category_from_filename(pdf_path.name)
    if not category and pdf_path.parent.name:
        category = detect_category_from_filename(pdf_path.parent.name)
    if not category and pdf_path.parent.parent.name:
        category = detect_category_from_filename(pdf_path.parent.parent.name)
    if category in ("UNKNOWN", "PTLS") and page1_text:
        ws_bs_p1 = _detect_ws_bs_category(page1_text)
        if ws_bs_p1:
            category = ws_bs_p1

    if not pdf_date:
        m_fn_dt = re.search(r'(\d{2}-\d{2}-\d{4})', pdf_path.name)
        if m_fn_dt:
            pdf_date = parse_date_from_filename(m_fn_dt.group(1))
            if pdf_date:
                date_str = format_date_target(pdf_date)

    if not pdf_date and page1_text:
        pdf_date = parse_date_indonesian(page1_text)
        if pdf_date:
            date_str = format_date_target(pdf_date)

    if not pdf_date:
        print(f"  [SKIP] cannot resolve date for {pdf_path.name}")
        return None

    date_suffix = pdf_date.strftime("_%d-%m") if pdf_date else ""
    date_suffix_full = pdf_date.strftime("_%d-%m-%Y") if pdf_date else ""
    if date_suffix:
        part_match = re.search(r'\((2|3|4)\)', pdf_path.name)
        if part_match:
            part_s = f"_part{part_match.group(1)}"
            date_suffix = f"{date_suffix}{part_s}"
            date_suffix_full = f"{date_suffix_full}{part_s}"

    def _apply_sched_date_suffix(base_ident: str, btp_val: str) -> str:
        if not base_ident or not date_suffix:
            return base_ident
        if category == "WESEL":
            return f"{base_ident}{date_suffix}"
        if existing_photo_dirs:
            cat_up = category.upper()
            if (cat_up, f"{base_ident}{date_suffix_full}".upper()) in existing_photo_dirs:
                return f"{base_ident}{date_suffix_full}"
            if (cat_up, f"{base_ident}{date_suffix}".upper()) in existing_photo_dirs:
                return f"{base_ident}{date_suffix}"
        elif photos_dir:
            if (photos_dir / btp_val / category / f"{base_ident}{date_suffix_full}").is_dir():
                return f"{base_ident}{date_suffix_full}"
            if (photos_dir / btp_val / category / f"{base_ident}{date_suffix}").is_dir():
                return f"{base_ident}{date_suffix}"
        if multi_date_lookup:
            if isinstance(multi_date_lookup, dict) and "counts" in multi_date_lookup:
                counts = multi_date_lookup.get("counts") or {}
                years_map = multi_date_lookup.get("years") or {}
                dates_map = multi_date_lookup.get("dates") or {}
                # Satu tanggal unik untuk aset ini -> jangan beri suffix _DD-MM
                # (folder foto nyata tidak memakai suffix bila hanya 1 tanggal).
                n_dates = len(dates_map.get((category, base_ident), ()) or ())
                if n_dates <= 1:
                    return base_ident
                if counts.get((category, base_ident), 0) > 1:
                    yrs = years_map.get((category, base_ident), set())
                    return f"{base_ident}{date_suffix_full}" if len(yrs) > 1 else f"{base_ident}{date_suffix}"
            elif (
                multi_date_lookup.get((category, base_ident), 0) > 1 or
                multi_date_lookup.get((category, extract_station_from_filename(pdf_path.name)), 0) > 1
            ):
                return f"{base_ident}{date_suffix}"
        return base_ident

    # Extract funclocs on page 1 (in order from top to bottom)
    all_funclocs = extract_all_funclocs(page1_text) if page1_text else []
    is_multi = category in MULTI_ROW_CATEGORIES
    asset_items = []

    # PDSE: alokasi 420 menit per HARI sudah dihitung di _build_batch_date_info.
    # Kosong = tanggal gagal di-parse atau batch < 2 PDF, jatuh ke rumus lama.
    pdse_alloc = None
    if category == "PDSE" and isinstance(multi_date_lookup, dict):
        pdse_alloc = (multi_date_lookup.get("pdse_per_aset") or {}).get(str(pdf_path))

    if is_multi and all_funclocs:
        target_funclocs = all_funclocs
        # If the file specifically targets one asset (e.g. PERAWATAN WESEL W21A BOO ...),
        # only match that asset if it exists in all_funclocs!
        if identifier:
            matched = [fl for fl in all_funclocs if extract_identifier(fl, category) == identifier]
            if matched:
                target_funclocs = matched

        seen = set()
        for funcloc_line in target_funclocs:
            ident = extract_identifier(funcloc_line, category)
            if ident and ident not in seen:
                seen.add(ident)
                w = get_waktu(category, mapping, acuan)
                btp = _determine_btp(ident, pdf_path)
                target_ident = _apply_sched_date_suffix(ident, btp)

                asset_items.append({
                    "identifier": target_ident,
                    "base_identifier": ident,
                    "btp": btp,
                    "waktu_menit": w,
                    "funcloc": funcloc_line.strip()
                })

    if not asset_items:
        # Single-row or fallback
        # Jika split_multi_asset aktif dan ada lebih dari 1 funcloc pada PDF non-multi-row:
        if split_multi_asset and len(all_funclocs) > 1:
            total_w = get_waktu(category, mapping, acuan)
            per_asset_w = max(15, round(total_w / len(all_funclocs)))
            seen_fl = set()
            # Kumpulkan row_id per baris lebih dulu untuk guard tabrakan identitas.
            rows_raw = []
            for fl in all_funclocs:
                fl_clean = fl.strip()
                parts = fl_clean.split(":", 1)
                asset_name = parts[1].strip() if len(parts) > 1 else fl_clean
                asset_name = re.sub(r'\s+', ' ', asset_name)
                if not asset_name or asset_name in seen_fl:
                    continue
                seen_fl.add(asset_name)
                row_id = extract_identifier(fl_clean, category) or asset_name
                rows_raw.append((fl_clean, asset_name, row_id))
            row_id_counts = Counter(r[2] for r in rows_raw)
            photo_dirs = existing_photo_dirs or set()
            cat_up = (category or "").upper()

            for row_seq, (fl_clean, asset_name, row_id) in enumerate(rows_raw):

                # Aturan waktu dinas spesifik kategori:
                # - SERAT OPTIK: 6 menit per core (diambil dari master otb_core_database.json)
                # - PDSE: 420 menit dibagi rata jumlah aset per dokumen
                # - CATUDAYA: 45 menit standar
                if category == "SERAT OPTIK" or is_serat_optik_pdf(pdf_path):
                    core_val = get_target_core_for_asset(fl_clean, asset_name)
                    asset_w = core_val * 6
                elif category == "PDSE":
                    seq = row_seq
                    if pdse_alloc and seq < len(pdse_alloc):
                        asset_w = pdse_alloc[seq]
                    else:
                        asset_w = max(15, round(420 / len(all_funclocs)))
                elif category == "CATUDAYA":
                    asset_w = 45
                else:
                    asset_w = per_asset_w

                # Identitas per aset: `OTB FO JPL 01 BOO` harus menjadi `JPL 01 BOO`.
                # Guard tabrakan: bila row_id dipakai >1 baris ATAU folder row_id tidak
                # ada, pakai asset_name bila foldernya ada; jika keduanya tidak ada,
                # pertahankan row_id (fail-open, jangan buang aset dari jadwal).
                asset_loc = row_id
                if row_id_counts.get(row_id, 0) > 1 or (cat_up, row_id.upper()) not in photo_dirs:
                    if (cat_up, asset_name.upper()) in photo_dirs:
                        asset_loc = asset_name
                btp_row = _determine_btp(asset_loc, pdf_path)

                dated_asset_name = _apply_sched_date_suffix(asset_loc, btp_row)
                alts = []
                for cand in (asset_name, row_id):
                    if cand and cand != asset_loc and cand not in alts:
                        alts.append(cand)
                asset_items.append({
                    "identifier": dated_asset_name,
                    "location_identifier": asset_loc,
                    "folder": asset_loc,
                    "base_identifier": asset_loc,
                    "alt_identifiers": alts,
                    "btp": btp_row,
                    "waktu_menit": asset_w,
                    "funcloc": fl_clean
                })

        if not asset_items:
            fl_ident = extract_identifier(all_funclocs[0], category) if all_funclocs else None
            filename_identifier = identifier
            if fl_ident:
                # Terapkan exceptions lebih dulu (mis. JPL 26 -> JPL 26N).
                for old, new in IDENTIFIER_EXCEPTIONS.items():
                    tok, ot = fl_ident.split(), old.split()
                    if len(tok) >= len(ot) and tok[:len(ot)] == ot:
                        rest = ' '.join(tok[len(ot):])
                        fl_ident = f"{new} {rest}".strip() if rest else new
                # Samakan ELEKTRIK / zero-padding / pasangan stasiun pada funcloc.
                if category in ("JPL", "PINTU_PERLINTASAN", "PTPP"):
                    fl_ident = re.sub(r'\s*ELEKTRIK\s*', ' ', fl_ident).strip().replace(' - ', '-')
                    fl_ident = re.sub(r'\bJPL\s+0+(\d+[A-Z]?)\b', r'JPL \1', fl_ident)
                    def _fl_pair(m):
                        a, b = m.group(1), m.group(2)
                        return f"{min(a, b)}-{max(a, b)}"
                    fl_ident = re.sub(r'\b([A-Z]{3})-([A-Z]{3})\b', _fl_pair, fl_ident)
                if not identifier or fl_ident.startswith("RADIO_"):
                    identifier = fl_ident
                elif photos_dir:
                    btp_id = _determine_btp(identifier, pdf_path)
                    btp_fl = _determine_btp(fl_ident, pdf_path)
                    if not (photos_dir / btp_id / category / identifier).is_dir() and (photos_dir / btp_fl / category / fl_ident).is_dir():
                        identifier = fl_ident
                elif category in ("JPL", "PINTU_PERLINTASAN", "PTPP") and fl_ident and fl_ident != identifier:
                    # Funcloc halaman 1 lebih lengkap dari nama file:
                    # JPL 15 CGB -> JPL 15 CCR-MSG, JPL 02 BOO -> JPL 2 BOO.
                    identifier = fl_ident
                # PDF 1-funcloc split-asset: folder foto memakai nama aset per baris
                # (PTDS CLT -> PESAWAT TELEPON WARTA KA CLT), bukan `CLT_03-07`.
                if (category not in MULTI_ROW_CATEGORIES and all_funclocs
                        and identifier and photos_dir):
                    fl0 = all_funclocs[0]
                    asset_name = fl0.split(":", 1)[1].strip() if ":" in fl0 else fl0.strip()
                    asset_name = " ".join(asset_name.split())
                    cat_up = (category or "").upper()
                    # Struktur: photos_dir/BTP/KATEGORI/IDENT. Cari di semua BTP.
                    def _find_ident_dir(name):
                        for btp_dir in photos_dir.iterdir() if photos_dir.is_dir() else []:
                            cand = btp_dir / cat_up / name
                            if cand.is_dir():
                                return cand
                        return None
                    ident_dir = _find_ident_dir(str(identifier))
                    name_dir = _find_ident_dir(asset_name)
                    ident_has_jpg = bool(ident_dir and any(ident_dir.glob("*.jpg")))
                    if asset_name and name_dir and not ident_has_jpg:
                        identifier = asset_name
            if not identifier:
                station = extract_station_from_filename(pdf_path.name)
                identifier = station if station else sanitize_segment(pdf_path.stem)

            # Core count check for SERAT OPTIK
            w = get_waktu(category, mapping, acuan)
            if is_serat_optik_pdf(pdf_path) or category == "SERAT OPTIK":
                fl_line = all_funclocs[0] if all_funclocs else ""
                core_val = get_target_core_for_asset(fl_line, identifier)
                w = core_val * 6
            elif category == "PDSE" and split_multi_asset and pdse_alloc:
                # Jatah 420 menit milik HARI itu, bukan milik PDF ini sendiri.
                w = pdse_alloc[0]

            btp = _determine_btp(identifier, pdf_path)
            target_ident = _apply_sched_date_suffix(identifier, btp)

            alt_ids = []
            if filename_identifier and filename_identifier != identifier:
                alt_ids.append(filename_identifier)
            if fl_ident and fl_ident not in alt_ids and fl_ident != identifier:
                alt_ids.append(fl_ident)
            asset_items.append({
                "identifier": target_ident,
                "base_identifier": identifier,
                "alt_identifiers": alt_ids,
                "btp": btp,
                "waktu_menit": w,
                "funcloc": all_funclocs[0].strip() if all_funclocs else ""
            })

    total_pdf_waktu = sum(a["waktu_menit"] for a in asset_items)

    return {
        "file": pdf_path.name,
        "pdf_path": str(pdf_path.resolve()),
        "category": category,
        "pdf_stem": pdf_path.stem,
        "date_str": date_str or format_date_target(pdf_date),
        "pdf_date": pdf_date,
        "is_multi": is_multi,
        "asset_items": asset_items,
        "total_pdf_waktu": total_pdf_waktu,
        "personnel": personnel_names,
        "personnel_override": ", ".join(personnel_names) if personnel_names else "",
    }


EXCLUDE_DIRS = {"backups", "backup", "_temp_merged", "05_pdf_merged", "03_export_foto", "03_photos_export", "04_photos_edited", "04_foto_edited", ".git", "node_modules"}
EXCLUDE_LOWER = {x.lower() for x in EXCLUDE_DIRS}

def is_subfolder_excluded(p: Path, base: Path, exclude_set: set | None = None) -> bool:
    target_set = {x.lower() for x in exclude_set} if exclude_set else EXCLUDE_LOWER
    try:
        sub_parts = [x.lower() for x in p.relative_to(base).parts[:-1]]
    except Exception:
        sub_parts = [x.lower() for x in p.parts[:-1]]
    return any(x in target_set for x in sub_parts)


def build_schedule(pdf_dir: Path, photos_dir: Path,
                   mapping: dict, acuan: dict,
                   jam_mulai: int, jam_selesai: int, tim_max: int,
                   split_multi_asset: bool = False,
                   pdf_files_override: list[Path] | None = None,
                   exclude_file: str = "") -> dict:
    files = list(pdf_files_override) if pdf_files_override is not None else sorted(
        p for p in pdf_dir.rglob("*.pdf")
        if not is_subfolder_excluded(p, pdf_dir) and p.is_file()
    )
    if not files:
        return {"version": 1, "schedules": []}

    print(f"[*] Pass 1: Extracting asset items from {len(files)} PDF files...")

    # Preload employee configuration once to avoid repetitive disk loads
    k_map, p_map = {}, {}
    try:
        from audit_and_correct_personnel import get_roster_sets
        from employee_manager import load_pegawai_config
        cfg = load_pegawai_config()
        k_map, p_map, _ = get_roster_sets(cfg)
    except Exception:
        pass

    # Pre-scan PDF files to detect multi-inspection assets across all categories
    multi_date_lookup = _build_batch_date_info(files, split_multi_asset=split_multi_asset)

    # Pre-scan subfolder foto satu kali saja ke RAM untuk menghindari ribuan pengecekan jaringan SMB
    # Simpan pasangan (PARENT_CATEGORY, IDENTIFIER_DIR) agar kategori berbeda tidak saling tertukar
    existing_photo_dirs = set()
    if photos_dir and photos_dir.is_dir():
        def _scan_dirs(cur_path: str, parent_name: str, depth: int):
            if depth > 4:
                return
            try:
                for ent in os.scandir(cur_path):
                    if ent.is_dir() and not ent.name.startswith(('.', '$')):
                        if parent_name:
                            existing_photo_dirs.add((parent_name.upper(), ent.name.upper()))
                        _scan_dirs(ent.path, ent.name, depth + 1)
            except Exception:
                pass
        _scan_dirs(str(photos_dir), "", 0)

    # Nonaktifkan OCR fallback selama proses penjadwalan agar tidak membekukan worker thread
    orig_ocr = os.environ.get("ENABLE_OCR_FALLBACK")
    os.environ["ENABLE_OCR_FALLBACK"] = "0"

    import concurrent.futures

    # ── PASS 1: Extract all items in parallel and group by target date ──
    files_by_date: dict[date, list[dict]] = {}
    max_w = min(16, max(8, (os.cpu_count() or 4) * 2))

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_w) as executor:
            results = list(executor.map(lambda p: _process_pdf_pass1(p, mapping, acuan, k_map, p_map, photos_dir, multi_date_lookup, split_multi_asset, existing_photo_dirs), files))
    finally:
        if orig_ocr is not None:
            os.environ["ENABLE_OCR_FALLBACK"] = orig_ocr
        else:
            os.environ.pop("ENABLE_OCR_FALLBACK", None)

    for idx, pdf_entry in enumerate(results, 1):
        if not pdf_entry:
            continue
        pdf_date = pdf_entry["pdf_date"]
        if pdf_date not in files_by_date:
            files_by_date[pdf_date] = []
        files_by_date[pdf_date].append(pdf_entry)

        # V4: format lama [{idx:3d}/{len}] punya spasi setelah '[' → tidak cocok
        # dengan regex progress di pipeline_runner. Tambah penanda eksplisit tiap 10.
        if idx % 10 == 0 or idx == 1 or idx == len(files):
            print(f"[PROGRESS] {idx}/{len(files)} unit-aset dijadwalkan", flush=True)
        if idx % 50 == 0 or idx == 1 or idx == len(files):
            print(f"  [{idx:3d}/{len(files)}] {pdf_entry['file'][:50]}...")

    total_extracted_assets = sum(sum(len(p["asset_items"]) for p in pdf_list) for pdf_list in files_by_date.values())
    print(f"[*] Pass 1 complete: {len(files)} PDFs ({total_extracted_assets} total asset entries) grouped into {len(files_by_date)} unique dates.")
    print(f"[*] Pass 2: Generating chronological multi-team schedule per date...")

    # ── PASS 2: Sequential scheduling per chronological date (1 PDF = 1 Tim utuh) ──
    schedules = []
    sorted_dates = sorted(files_by_date.keys())

    excluded = set()
    if exclude_file and os.path.isfile(exclude_file):
        try:
            from selection_filter import load_excluded
            excluded = load_excluded(exclude_file)
        except Exception:
            pass

    for cur_date in sorted_dates:
        pdf_list = files_by_date[cur_date]
        tim = 1
        team_clocks = {t: jam_mulai for t in range(1, tim_max + 1)}
        scheduled_assets_on_date = {}  # (category, identifier) -> slot_info

        # Jika split_multi_asset aktif, pembagian jam sudah dihitung per PDF dokumen pada Pass 1

        for pdf_info in pdf_list:
            # Filter aset yang dikecualikan dari photo_selection.json bila ada
            if excluded:
                from selection_filter import is_selected
                def _sel_cands(a):
                    btp_a = a.get("btp") or pdf_info.get("btp", "UNKNOWN")
                    cat_a = pdf_info.get("category", "UNKNOWN")
                    cands = [a.get("identifier", ""), a.get("base_identifier", ""),
                             a.get("location_identifier", "")]
                    cands.extend(a.get("alt_identifiers") or [])
                    return any(is_selected(excluded, btp_a, cat_a, c) for c in cands if c)
                pdf_info["asset_items"] = [
                    a for a in pdf_info.get("asset_items", []) if _sel_cands(a)
                ]
            if not pdf_info.get("asset_items"):
                continue

            # Hitung total durasi seluruh aset baru pada berkas PDF ini (1 file PDF = 1 Tim utuh)
            new_items = [
                a for a in pdf_info["asset_items"]
                if (pdf_info["category"], a["identifier"]) not in scheduled_assets_on_date
            ]
            file_duration = sum(a["waktu_menit"] for a in new_items)

            if new_items:
                cur_clock = team_clocks[tim]
                # Jika tim saat ini sudah melewati jam_selesai (18:00), atau tambahan durasi berkas ini akan melewati jam_selesai,
                # alihkan seluruh berkas ini ke Tim berikutnya mulai dari jam_mulai (06:00)
                if (cur_clock > jam_selesai) or (cur_clock > jam_mulai and cur_clock + file_duration > jam_selesai):
                    if tim < tim_max:
                        tim += 1
                    else:
                        # Seluruh tim (1..tim_max) sudah terisi lewat jam_selesai -> lanjut pada tim paling awal (tanpa reset jam)
                        tim = min(range(1, tim_max + 1), key=lambda t: team_clocks[t])

            file_tim = tim
            clock = team_clocks[file_tim]

            for a in pdf_info["asset_items"]:
                asset_key = (pdf_info["category"], a["identifier"])

                if asset_key in scheduled_assets_on_date:
                    # Aset ini sudah dijadwalkan pada tanggal ini -> pakai jam & tim yang sama persis
                    slot = scheduled_assets_on_date[asset_key]
                    entry = {
                        "file": pdf_info["file"],
                        "pdf_path": pdf_info["pdf_path"],
                        "btp": a["btp"],
                        "category": pdf_info["category"],
                        "pdf_stem": pdf_info["pdf_stem"],
                        "identifier": a["identifier"],
                        "location_identifier": a.get("location_identifier", a["identifier"]),
                        "folder": a.get("folder") or a.get("location_identifier") or a["identifier"],
                        "base_identifier": a.get("base_identifier"),
                        "alt_identifiers": a.get("alt_identifiers", []),
                        "funcloc": a["funcloc"],
                        "date": pdf_info["date_str"],
                        "iso_date": cur_date.isoformat(),
                        "tim": slot["tim"],
                        "waktu_menit": slot["waktu_menit"],
                        "photos": slot["photos"],
                        "personnel": pdf_info.get("personnel", []),
                        "personnel_override": pdf_info.get("personnel_override", ""),
                    }
                    schedules.append(entry)
                else:
                    # Aset baru pada tanggal ini -> teruskan jam berurutan pada tim berkas ini sampai seluruh berkas tuntas
                    w = a["waktu_menit"]
                    t0 = clock
                    t50 = round(clock + w / 2)
                    t100 = clock + w

                    photos = {
                        "0.jpg":  m2iso(cur_date, t0),
                        "50.jpg": m2iso(cur_date, t50),
                        "100.jpg": m2iso(cur_date, t100),
                    }

                    slot = {
                        "tim": file_tim,
                        "waktu_menit": w,
                        "t0": t0,
                        "t50": t50,
                        "t100": t100,
                        "photos": photos
                    }
                    scheduled_assets_on_date[asset_key] = slot

                    entry = {
                        "file": pdf_info["file"],
                        "pdf_path": pdf_info["pdf_path"],
                        "btp": a["btp"],
                        "category": pdf_info["category"],
                        "pdf_stem": pdf_info["pdf_stem"],
                        "identifier": a["identifier"],
                        "location_identifier": a.get("location_identifier", a["identifier"]),
                        "folder": a.get("folder") or a.get("location_identifier") or a["identifier"],
                        "base_identifier": a.get("base_identifier"),
                        "alt_identifiers": a.get("alt_identifiers", []),
                        "funcloc": a["funcloc"],
                        "date": pdf_info["date_str"],
                        "iso_date": cur_date.isoformat(),
                        "tim": file_tim,
                        "waktu_menit": w,
                        "photos": photos,
                        "personnel": pdf_info.get("personnel", []),
                        "personnel_override": pdf_info.get("personnel_override", ""),
                    }
                    schedules.append(entry)
                    clock = t100

            team_clocks[file_tim] = clock

    return {"version": 3, "schedules": schedules}


def main() -> int:
    p = argparse.ArgumentParser(description="Generate schedule.json for flat category structure.")
    p.add_argument("--pdf-dir", default="./02_pdf_target")
    p.add_argument("--photos-dir", default="./03_photos_export")
    p.add_argument("--mapping", default="asset_waktu_mapping.json")
    p.add_argument("--data-acuan", default="data_acuan_tenaga_gabungan.json")
    p.add_argument("--jam-mulai", type=float, default=6.0, help="jam mulai (0-23)")
    p.add_argument("--jam-selesai", type=float, default=18.0, help="jam selesai (0-23)")
    p.add_argument("--tim-max", type=int, default=3)
    p.add_argument("--split-multi-asset", action="store_true", help="Bagi foto dan jam sesuai jumlah baris aset")
    p.add_argument("--output", default="schedule.json")
    p.add_argument("--period-filter", default="", help="Filter periode tertentu (misal '01. JANUARI' atau '2025/01. JANUARI')")
    p.add_argument("--exclude-file", default="", help="Path ke berkas JSON filter aset yang dikecualikan (photo_selection.json)")
    args = p.parse_args()

    pdf_dir = Path(args.pdf_dir).resolve()
    photos_dir = Path(args.photos_dir).resolve()

    engine_dir = Path(__file__).resolve().parent
    mapping_path = Path(args.mapping)
    if not mapping_path.exists():
        if (Path("config") / args.mapping).exists():
            mapping_path = Path("config") / args.mapping
        elif (engine_dir / args.mapping).exists():
            mapping_path = engine_dir / args.mapping

    data_acuan_path = Path(args.data_acuan)
    if not data_acuan_path.exists():
        if (Path("config") / args.data_acuan).exists():
            data_acuan_path = Path("config") / args.data_acuan
        elif (engine_dir / args.data_acuan).exists():
            data_acuan_path = engine_dir / args.data_acuan

    mapping = {}
    acuan = {}
    if mapping_path.exists():
        mapping = load_mapping(mapping_path)
    else:
        print(f"[WARNING] mapping file not found: {mapping_path}")
    if data_acuan_path.exists():
        acuan = load_data_acuan(data_acuan_path)
    else:
        print(f"[WARNING] data acuan not found: {data_acuan_path}")

    jm = int(round(max(0, min(23 * 60, args.jam_mulai * 60))))
    js = int(round(max(0, min(24 * 60, args.jam_selesai * 60))))

    all_files = sorted(
        p for p in pdf_dir.rglob("*.pdf")
        if not is_subfolder_excluded(p, pdf_dir) and p.is_file()
    )
    pdf_to_prefix, multi_month, _ = resolve_pdf_period_map(all_files)
    period_filter = (getattr(args, "period_filter", "") or "").strip().replace("\\", "/")

    resolved_out = (pdf_dir / "schedule.json") if str(args.output) == "schedule.json" else Path(args.output)

    if period_filter:
        filtered = [p for p in all_files if pdf_to_prefix.get(p, "").replace("\\", "/") == period_filter]
        jobs = [(period_filter, filtered, photos_dir, resolved_out)]
    elif multi_month:
        photos_base, raw_sub = split_export_base_and_subdir(photos_dir, "03_export_foto")
        grouped: dict[str, list[Path]] = {}
        for f in all_files:
            grouped.setdefault(pdf_to_prefix.get(f, ""), []).append(f)
        jobs = []
        for pref, flist in sorted(grouped.items(), key=lambda x: x[0]):
            if pref:
                m_root = photos_base / pref
                jobs.append((pref, flist, m_root / raw_sub, resolved_out))
            else:
                jobs.append(("", flist, photos_dir, resolved_out))
    else:
        jobs = [("", all_files, photos_dir, resolved_out)]

    combined_schedules = []
    out = resolved_out
    for pref_label, job_files, job_photos_dir, job_out in jobs:
        if pref_label:
            print(f"\n── Jadwal Periode: {pref_label} ({len(job_files)} PDF) ──", flush=True)
        sched = build_schedule(
            pdf_dir, job_photos_dir, mapping, acuan, jm, js,
            max(1, args.tim_max), args.split_multi_asset,
            pdf_files_override=job_files,
            exclude_file=getattr(args, "exclude_file", "") or "",
        )
        combined_schedules.extend(sched.get("schedules", []))
        out = job_out

    sched = {"version": 3, "schedules": combined_schedules}
    out.parent.mkdir(parents=True, exist_ok=True)

    if os.environ.get("OVERWRITE", "1") == "0" and out.exists():
        print(f"  [SKIP] {out} sudah ada (overwrite=off)")
        return 0

    with open(out, "w", encoding="utf-8") as f:
        json.dump(sched, f, indent=2, ensure_ascii=False)

    if True:

        from collections import defaultdict
        photo_target_map = defaultdict(lambda: {"category": "", "btp": "", "identifier": "", "target_files": []})
        for s in sched.get("schedules", []):
            btp = s.get("btp", "UNKNOWN")
            cat = s.get("category", "UNKNOWN")
            ident = s.get("identifier", "UNKNOWN")
            fn = s.get("file", "")
            if not fn or not ident:
                continue
            rel_key = f"{btp}/{cat}/{ident}"
            entry = photo_target_map[rel_key]
            entry["category"] = cat
            entry["btp"] = btp
            entry["identifier"] = ident
            if fn not in entry["target_files"]:
                entry["target_files"].append(fn)

        mapping_payload = {
            "generated_at": datetime.now().isoformat(),
            "total_assets": len(photo_target_map),
            "mapping": dict(photo_target_map)
        }

        mapping_out = out.parent / "photo_target_mapping.json"
        with open(mapping_out, "w", encoding="utf-8") as f:
            json.dump(mapping_payload, f, indent=2, ensure_ascii=False)

        print(f"\n✅ Penjadwalan Berhasil! Disimpan ke -> {out}", flush=True)
        print(f"  • Total Jadwal Aset: {len(sched['schedules'])} entri", flush=True)
        print(f"  • Mapping Foto -> Target PDF: {len(photo_target_map)} aset dipetakan ke -> {mapping_out}\n", flush=True)

        from collections import OrderedDict
        tree = OrderedDict()
        for s in sched["schedules"]:
            d = s.get("iso_date", s.get("date", "UNKNOWN"))
            t = s.get("tim", 1)
            tree.setdefault(d, {}).setdefault(t, []).append(s)

        for d_idx, (d_str, tims) in enumerate(tree.items(), 1):
            print(f"[{d_idx}/{len(tree)}] 📅 Tanggal: {d_str}", flush=True)
            tim_keys = sorted(tims.keys())
            for t_idx, t_num in enumerate(tim_keys):
                is_last_tim = (t_idx == len(tim_keys) - 1)
                t_branch = "└──" if is_last_tim else "├──"
                t_pipe = "   " if is_last_tim else "│  "
                assets = tims[t_num]
                print(f"  {t_branch} 👥 Tim {t_num} ({len(assets)} aset):", flush=True)
                for a_idx, a in enumerate(assets):
                    is_last_asset = (a_idx == len(assets) - 1)
                    a_branch = "└──" if is_last_asset else "├──"
                    start_iso = a.get("photos", {}).get("0.jpg", "")
                    time_str = start_iso.split("T")[1][:5] if "T" in start_iso else "08:00"
                    print(f"  {t_pipe}  {a_branch} [{time_str}] {a['category']}/{a['identifier']} ({a['waktu_menit']}m)", flush=True)
            print("", flush=True)

    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
