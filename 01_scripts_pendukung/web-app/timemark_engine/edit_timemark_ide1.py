#!/usr/bin/env python3
"""
edit_timemark_ide1.py — Deteksi tanggal via PaddleOCR / Google Vision
- Detektor tanggal tidak memakai rantai HSV; Step 1.5 collage guide ada di auto_crop_collages.py
- Timpa Tanggal menulis tanggal fisik dengan renderer blur/pill.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import http.client
from datetime import datetime, timedelta
from pathlib import Path
from timemark_engine import file_guard

# Proteksi aman protobuf untuk PaddleOCR
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
os.environ["OMP_WAIT_POLICY"] = "PASSIVE"
os.environ["KMP_BLOCKTIME"] = "0"
os.environ["OMP_NUM_THREADS"] = "1"

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter
import base64
import io
import requests
try:
    from selection_filter import load_excluded, is_selected
except ImportError:
    from timemark_engine.selection_filter import load_excluded, is_selected

import pytesseract

import openpyxl
from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH

# Fixed offset parameters (dari test script)
X_OFFSET_FROM_GUIDE = 6      # px right of guide right edge
Y_CENTER_OFFSET = 0          # textbox center = guide top (gy1)
BOX_HEIGHT_RATIO = 0.053     # 5.3% of image height
BOX_WIDTH_RATIO = 0.48       # 48% of image width
DATE_FONT_WIDTH_RATIO = 0.040  # EM = 4% lebar gambar → glyph terlihat ~3,05-3,12% (Bagian M)
                               # Ukuran 3,05% yang diukur User adalah GLYPH, bukan EM:
                               # cap height Roboto-Bold ≈ 0,78 EM → 0,0305/0,78 ≈ 0,040.
                               # 300px → EM 12px (glyph ~9,4px); 3048px → EM 121px.
                               # Jangan diubah tanpa memperbarui Feature_Specs_and_Rules.md.


def date_font_size(w: int) -> int:
    return max(9, min(160, int(w * DATE_FONT_WIDTH_RATIO)))


def _standard_date_box(w: int, h: int) -> tuple[int, int, int, int]:
    """Fallback area baris tanggal pada posisi Timemark standar (220/300 dari atas).

    Posisi ini wajib sama dengan preview kartu galeri (`GalleryPanel.jsx`):
    `top: (yPos ?? 220) / 300`, `left: (xPos ?? 14) / 300`. Bagian J, 2026-11-20.
    """
    y1 = (220 * h) // 300
    x1 = int(w * 0.047)
    return (x1, y1, x1 + int(w * BOX_WIDTH_RATIO), min(h, y1 + int(h * BOX_HEIGHT_RATIO)))


def _box_exceeds_guard(b: tuple[int, int, int, int], w: int, h: int) -> bool:
    """True bila area hapus terlalu tinggi/luas (indikasi mask menelan alamat & koordinat)."""
    box_h = b[3] - b[1]
    box_area = box_h * (b[2] - b[0])
    return box_h > max(5 * BOX_HEIGHT_RATIO * h, h * 0.18) or box_area > 0.06 * w * h


def clean_base_is_valid(clean_path: Path, src_path: Path | None, w: int, h: int) -> bool:
    """Tolak `.clean.jpg` warisan yang cacat: dimensi beda, atau lebih tua dari foto sumber.

    Mengembalikan False berarti clean base harus di-regen. Cache sering menyimpan hasil
    kode lama (mask 40% w) sehingga teks lama tetap terlihat selamanya kalau dipakai ulang.
    `.txt` sengaja tidak dipakai sebagai patokan: file itu ditulis ulang setiap run manual
    sehingga clean base yang sah akan terus dianggap basi.
    """
    try:
        img = Image.open(clean_path)
        size = img.size
        clean_m = clean_path.stat().st_mtime
    except Exception:
        return False
    if size != (w, h):
        print(f"  │   ├── ⚠️ [Clean Base] dimensi {size[0]}x{size[1]} != {w}x{h}, regen", flush=True)
        return False
    if src_path is not None:
        try:
            if src_path.is_file() and src_path.stat().st_mtime > clean_m:
                print(f"  │   ├── ⚠️ [Clean Base] lebih tua dari foto sumber, regen", flush=True)
                return False
        except OSError:
            pass
    return True


assert date_font_size(100) == 9      # batas bawah (min 9, foto kecil)
assert date_font_size(100000) == 160  # batas atas (max 160, foto sangat besar)
assert date_font_size(300) == 12      # EM 12px → glyph ~9,4px = 3,12% dari 300px
# Foto uji 3048px: EM 4% -> 121px (glyph ~94px = 3,1%). Assert mengunci RENTANG hasil
# ukur, bukan angka mentah, supaya penyesuaian kecil tidak mematikan engine saat import.
assert 118 <= date_font_size(3048) <= 124
assert _box_exceeds_guard((11, 198, 208, 291), 300, 300) is True   # full_box CATUDAYA
assert _box_exceeds_guard((11, 198, 78, 209), 300, 300) is False   # baris tanggal saja
# Fallback posisi wajib sama dengan kartu galeri: yPos 220/300, xPos 14/300 (Bagian J).
assert _standard_date_box(300, 300)[:2] == (14, 220)

# Default paths
DEFAULT_INPUT = Path("03_photos_export")
DEFAULT_OUTPUT = Path("04_photos_edited")
DEFAULT_SCHEDULE = Path("schedule.json")

# ── Fallback durations (minutes) when schedule.json is not available ──
CATEGORY_DURATIONS = {
    "SINYAL": 30,
    "PERSINYALAN_ELEKTRIK": 420,
    "TELEKOMUNIKASI": 60,
    "SERAT OPTIK": 60,
    "PDSE": 420,
}
DEFAULT_DURATION = 45  # AXC, WESEL, CATU_DAYA, PINTU_PERLINTASAN, CTS, PTDS, PTLS, PTPP, JPL

MONTHS_ABBR = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
DAYS_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def _read_date_txt(input_dir: Path, btp: str, category: str, identifier: str) -> str | None:
    # date.txt dihapus; terpusat di schedule.json + meta.json
    return None


def normalize_manual_date_text(text: str) -> str:
    """Remove a duplicated trailing HH:MM produced by the manual UI."""
    text = (text or "").strip()
    match = re.match(r"^(.*?\s\d{2}:\d{2})(?:\s+\d{2}:\d{2})+$", text)
    return match.group(1) if match else text


# Cache isi meta.json per folder. Diinvalidasi otomatis lewat (mtime_ns, size).
_META_FILE_CACHE = {}


def _load_meta_json(meta_path: Path) -> dict:
    """Baca meta.json sekali per versi file (mtime_ns + size), bukan per foto."""
    try:
        st = meta_path.stat()
    except OSError:
        return {}
    key = (str(meta_path), st.st_mtime_ns, st.st_size)
    cached = _META_FILE_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if len(_META_FILE_CACHE) > 512:
        _META_FILE_CACHE.clear()
    _META_FILE_CACHE[key] = data
    return data


def _read_manual_meta(asset_dir: Path, photo_name: str) -> dict:
    """Read manual UI correction or existing coordinates for one photo from the asset folder."""
    meta_path = asset_dir / "meta.json"
    if not meta_path.exists():
        return {}
    try:
        data = _load_meta_json(meta_path)
        item = data.get(photo_name, {})
        if not item:
            return {}
        if item.get("manualEdit"):
            return item
        return {}
    except (OSError, json.JSONDecodeError):
        return {}


def parse_date_text(text: str) -> datetime | None:
    """Parse date text like 'Kamis, Jan 09 2025 [07:00]', '28 Mei 2025 [07:00]', '28-05-2025', or '2025-05-28'."""
    s = (text or "").strip()
    if not s:
        return None
    month_map = {
        "jan": 1, "januari": 1, "january": 1,
        "feb": 2, "februari": 2, "febuari": 2, "february": 2,
        "mar": 3, "maret": 3, "march": 3,
        "apr": 4, "april": 4,
        "mei": 5, "may": 5,
        "jun": 6, "juni": 6, "june": 6,
        "jul": 7, "juli": 7, "july": 7,
        "agu": 8, "agt": 8, "aug": 8, "agustus": 8, "august": 8,
        "sep": 9, "sept": 9, "september": 9,
        "okt": 10, "oct": 10, "oktober": 10, "october": 10,
        "nov": 11, "november": 11,
        "des": 12, "dec": 12, "desember": 12, "december": 12,
    }
    # 1. 'Kamis, Jan 09 2025 [07:00]'
    m = re.match(r'^\w+,\s*([A-Za-z]+)\s+(\d{1,2})\s+(\d{4})(?:\s+(\d{2}):(\d{2}))?$', s)
    if m:
        mon = month_map.get(m.group(1).lower())
        if mon:
            return datetime(int(m.group(3)), mon, int(m.group(2)),
                            int(m.group(4)) if m.group(4) else 7,
                            int(m.group(5)) if m.group(5) else 0)
    # 2. '28 Mei 2025 [07:00]' (with optional leading weekday)
    m2 = re.match(r'^(?:\w+,\s*)?(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})(?:\s+(\d{2}):(\d{2}))?$', s)
    if m2:
        mon = month_map.get(m2.group(2).lower())
        if mon:
            return datetime(int(m2.group(3)), mon, int(m2.group(1)),
                            int(m2.group(4)) if m2.group(4) else 7,
                            int(m2.group(5)) if m2.group(5) else 0)
    # 3. '28-05-2025 [07:00]' or '28/05/2025 [07:00]'
    m3 = re.match(r'^(\d{1,2})[-/](\d{1,2})[-/](\d{4})(?:\s+(\d{2}):(\d{2}))?$', s)
    if m3:
        return datetime(int(m3.group(3)), int(m3.group(2)), int(m3.group(1)),
                        int(m3.group(4)) if m3.group(4) else 7,
                        int(m3.group(5)) if m3.group(5) else 0)
    # 4. '2025-05-28 [07:00]'
    m4 = re.match(r'^(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2}))?', s)
    if m4:
        return datetime(int(m4.group(1)), int(m4.group(2)), int(m4.group(3)),
                        int(m4.group(4)) if m4.group(4) else 7,
                        int(m4.group(5)) if m4.group(5) else 0)
    return None


def format_timemark(dt: datetime, include_time: bool = True) -> str:
    if not include_time:
        return f"{DAYS_ID[dt.weekday()]}, {MONTHS_ABBR[dt.month]} {dt.day:02d} {dt.year}"
    return f"{DAYS_ID[dt.weekday()]}, {MONTHS_ABBR[dt.month]} {dt.day:02d} {dt.year} {dt.hour:02d}:{dt.minute:02d}"

# Station → BTP mapping (must match export_pdf_foto.py)
STATION_TO_BTP = {
    "BOO": "BTP JAK", "CLT": "BTP JAK",
    "BJD": "BTP JAK",
    "BNR": "BTP BD",
    "BOP": "BTP BD", "BTT": "BTP BD", "CGB": "BTP BD",
    "COS": "BTP BD", "MSG": "BTP BD", "CCR": "BTP BD",
}


# ─── HSV Orange Isolation ───
def preprocess_for_guide(img: Image.Image) -> np.ndarray:
    """Grayscale all colors EXCEPT pure red guide (Hue 0-15° or 350-360°, S>60%, V 30-80%)."""
    arr = np.array(img).astype(np.float32) / 255.0
    r, g, b = arr[:,:,0], arr[:,:,1], arr[:,:,2]

    maxc = np.maximum(np.maximum(r, g), b)
    minc = np.minimum(np.minimum(r, g), b)
    val = maxc
    delta = maxc - minc
    # Suppress divide-by-zero warning; np.where handles maxc==0 case
    with np.errstate(invalid='ignore', divide='ignore'):
        sat = np.where(maxc > 0, delta / maxc, 0)

    hue = np.zeros_like(r)
    m = delta > 0
    rm = m & (maxc == r)
    hue[rm] = (60 * ((g[rm] - b[rm]) / delta[rm])) % 360
    gm = m & (maxc == g)
    hue[gm] = 60 * ((b[gm] - r[gm]) / delta[gm]) + 120
    bm = m & (maxc == b)
    hue[bm] = 60 * ((r[bm] - g[bm]) / delta[bm]) + 240

    # Pure red mask: Hue 0-10° or 350-360°, Sat>65%, Val 25-85%
    # Excludes orange (15-35°) that appears behind red guide
    is_red = (
        ((hue <= 10) | (hue >= 350))
        & (sat >= 0.65)
        & (val >= 0.25)
        & (val <= 0.85)
    )

    gray = 0.299*r + 0.587*g + 0.114*b

    out = np.stack([
        np.where(is_red, r, gray),
        np.where(is_red, g, gray),
        np.where(is_red, b, gray),
    ], axis=2)

    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


# ─── Red Guide Detection ───
def contiguous_runs(values: np.ndarray):
    idx = np.where(values)[0]
    if len(idx) == 0:
        return []
    groups = []
    s = p = int(idx[0])
    for v in idx[1:]:
        v = int(v)
        if v > p + 1:
            groups.append((s, p))
            s = v
        p = v
    groups.append((s, p))
    return groups


def find_red_guide(arr: np.ndarray, y_start: int | None = None):
    """Deteksi garis merah/kuning/oranye vertikal (Red/Yellow Guide) di area kiri foto.

    Mendukung Red, Orange, dan Yellow guide (Hue 0°-52°, Saturation >= 50%).
    Menggunakan algoritma Local Column Peak Prominence, clean vertical line check,
    dan filter lebar maksimal (<= 8-10px) tanpa Top Crop (y=0 hingga y=h).
    """
    h, w = arr.shape[:2]
    if y_start is None:
        y_start = 0

    r = arr[:,:,0].astype(float)
    g = arr[:,:,1].astype(float)
    b = arr[:,:,2].astype(float)

    # Combined Red & Yellow guide filter (r > 172)
    red_yellow = (
        (r > 172)
        & (r > g * 1.10)
        & (r > b * 1.35)
        & (g < 215)
        & (b < 160)
    )

    # HSV filter: Red, Orange, Yellow (Hue <= 52° or >= 330°) + Sat >= 63%
    delta = r - np.minimum(g, b)
    safe_delta = np.where(delta > 0, delta, 1.0)
    hue = (g - b) / safe_delta * 60
    hue = np.where(hue < 0, hue + 360, hue)
    max_c = np.maximum(np.maximum(r, g), b)
    safe_max_c = np.where(max_c > 0, max_c, 1.0)
    sat = np.where(max_c > 0, delta / safe_max_c * 100.0, 0.0)

    ry_mask = red_yellow & ((hue <= 52.0) | (hue >= 330.0)) & (sat >= 63.0)

    if y_start > 0:
        ry_mask[:y_start, :] = False
    
    # Restrict search to X <= 35% of width (max 105px)
    max_x_search = int(max(48, w * 0.35))
    ry_mask[:, max_x_search:] = False

    counts = ry_mask.astype(int).sum(axis=0)

    # Local column peak prominence + Clean vertical line check (gap check)
    prominent_mask = np.zeros(w, dtype=bool)
    min_h = max(20, int(h * 0.065))

    for x in range(max_x_search):
        if counts[x] < min_h:
            continue
        w_start = max(0, x - 6)
        w_end = min(max_x_search, x + 7)
        neighbor_vals = [counts[nx] for nx in range(w_start, w_end) if abs(nx - x) >= 3 and counts[nx] > 0]
        local_bg = np.median(neighbor_vals) if neighbor_vals else 0
        if counts[x] >= local_bg + 20 or counts[x] >= local_bg * 1.35:
            left_bg = np.min([counts[nx] for nx in range(max(0, x-4), max(0, x-1))] or [0])
            right_bg = np.min([counts[nx] for nx in range(min(max_x_search, x+2), min(max_x_search, x+5))] or [0])
            if left_bg <= counts[x] * 0.60 or right_bg <= counts[x] * 0.60:
                prominent_mask[x] = True

    max_allowed_width = 2  # Strict 1-2px guide width requirement for standard photos

    # Split wide runs at drop-off (count < peak * 0.35)
    def _split_wide_run(x1, x2, cnt_array=None):
        if cnt_array is None:
            cnt_array = counts
        run_cols = list(range(x1, x2 + 1))
        if len(run_cols) <= max_allowed_width:
            return [(x1, x2)]
        peak_count = max(cnt_array[x] for x in run_cols)
        threshold = peak_count * 0.35
        sub_runs = []
        sub_start = run_cols[0]
        for x in run_cols[1:]:
            if cnt_array[x] < threshold:
                sub_runs.append((sub_start, x - 1))
                sub_start = x
        sub_runs.append((sub_start, run_cols[-1]))
        return sub_runs

    candidates = []
    for x1, x2 in contiguous_runs(prominent_mask):
        run_width = x2 - x1 + 1
        if run_width > max_allowed_width:
            raw_sub = _split_wide_run(x1, x2)
            sub_runs = []
            for sx1, sx2 in raw_sub:
                if sx2 - sx1 + 1 <= max_allowed_width:
                    sub_runs.append((sx1, sx2))
                else:
                    # Enumerate sliding windows for sub-runs still too wide
                    for w in range(sx1, sx2 + 1):
                        sub_runs.append((w, w))
                    for w in range(sx1, sx2):
                        sub_runs.append((w, w + 1))
            if not sub_runs:
                # Fallback: enumerate all windows in original run
                for w in range(x1, x2 + 1):
                    sub_runs.append((w, w))
                for w in range(x1, x2):
                    sub_runs.append((w, w + 1))
        else:
            sub_runs = [(x1, x2)]

        for sx1, sx2 in sub_runs:
            row_has = ry_mask[:, sx1:sx2+1].sum(axis=1) > 0
            raw_runs = contiguous_runs(row_has)
            if not raw_runs:
                continue
            # Merge runs separated by small vertical gaps (<= 5 px)
            merged_runs = [list(raw_runs[0])]
            for ry1, ry2 in raw_runs[1:]:
                if ry1 - merged_runs[-1][1] <= 5:
                    merged_runs[-1][1] = ry2
                else:
                    merged_runs.append([ry1, ry2])

            for y1, y2 in merged_runs:
                guide_h = y2 - y1 + 1
                if guide_h < max(20, int(h * 0.045)):
                    continue
                score = int(ry_mask[y1:y2+1, sx1:sx2+1].sum())
                candidates.append((guide_h, score, sx1, y1, sx2, y2))

    if not candidates:
        return None
    # Sort by highest score first, then leftmost X (highest score = most pixels = true guide)
    candidates.sort(key=lambda c: (-c[1], c[2]))
    _, _, x1, y1, x2, y2 = candidates[0]
    return x1, y1, x2, y2


def find_cyan_guide_inverted(arr_orig: np.ndarray, y_start: int | None = None):
    """Deteksi red guide via invert (255 - RGB): red(200,30,30) -> cyan(55,225,225).
    
    Cyan mask formula: r_inv < 51, g_inv > 108, b_inv > 140, g_inv > r_inv * 1.40, b_inv > r_inv * 1.40.
    Menggunakan algoritma Local Column Peak Prominence (sama dengan red guide) dan NO TOP CROP.
    """
    h, w = arr_orig.shape[:2]
    if y_start is None:
        y_start = 0

    arr_inv = 255 - arr_orig.astype(np.int16)
    arr_inv = np.clip(arr_inv, 0, 255).astype(np.uint8)

    r_inv = arr_inv[:,:,0].astype(float)
    g_inv = arr_inv[:,:,1].astype(float)
    b_inv = arr_inv[:,:,2].astype(float)

    cyan_mask = (
        (r_inv < 51) & (g_inv > 108) & (b_inv > 140)
        & (g_inv > r_inv * 1.40) & (b_inv > r_inv * 1.40)
    )
    if y_start > 0:
        cyan_mask[:y_start, :] = False

    max_x_search = int(max(48, w * 0.35))
    cyan_mask[:, max_x_search:] = False

    counts = cyan_mask.astype(int).sum(axis=0)

    # ── SAME prominent check as red guide (gap check included) ──
    prominent_mask = np.zeros(w, dtype=bool)
    min_h = max(20, int(h * 0.065))

    for x in range(max_x_search):
        if counts[x] < min_h:
            continue
        w_start = max(0, x - 6)
        w_end = min(max_x_search, x + 7)
        neighbor_vals = [counts[nx] for nx in range(w_start, w_end) if abs(nx - x) >= 3 and counts[nx] > 0]
        local_bg = np.median(neighbor_vals) if neighbor_vals else 0
        if counts[x] >= local_bg + 20 or counts[x] >= local_bg * 1.35:
            left_bg = np.min([counts[nx] for nx in range(max(0, x-4), max(0, x-1))] or [0])
            right_bg = np.min([counts[nx] for nx in range(min(max_x_search, x+2), min(max_x_search, x+5))] or [0])
            if left_bg <= counts[x] * 0.60 or right_bg <= counts[x] * 0.60:
                prominent_mask[x] = True

    max_allowed_width = 2  # Strict 1-2px guide width requirement

    # Split wide runs at drop-off (count < peak * 0.35)
    def _split_wide_run(x1, x2):
        run_cols = list(range(x1, x2 + 1))
        if len(run_cols) <= max_allowed_width:
            return [(x1, x2)]
        peak_count = max(counts[x] for x in run_cols)
        threshold = peak_count * 0.35
        sub_runs = []
        sub_start = run_cols[0]
        for x in run_cols[1:]:
            if counts[x] < threshold:
                sub_runs.append((sub_start, x - 1))
                sub_start = x
        sub_runs.append((sub_start, run_cols[-1]))
        return [(sx1, sx2) for sx1, sx2 in sub_runs if sx2 - sx1 + 1 <= max_allowed_width]

    candidates = []
    for x1, x2 in contiguous_runs(prominent_mask):
        run_width = x2 - x1 + 1
        if run_width > max_allowed_width:
            sub_runs = _split_wide_run(x1, x2)
        else:
            sub_runs = [(x1, x2)]

        for sx1, sx2 in sub_runs:
            row_has = cyan_mask[:, sx1:sx2+1].sum(axis=1) > 0
            raw_runs = contiguous_runs(row_has)
            if not raw_runs:
                continue
            # Merge runs separated by small vertical gaps (<= 5 px) — same as red guide
            merged_runs = [list(raw_runs[0])]
            for ry1, ry2 in raw_runs[1:]:
                if ry1 - merged_runs[-1][1] <= 5:
                    merged_runs[-1][1] = ry2
                else:
                    merged_runs.append([ry1, ry2])

            for y1, y2 in merged_runs:
                guide_h = y2 - y1 + 1
                if guide_h < max(20, int(h * 0.045)):
                    continue
                score = int(cyan_mask[y1:y2+1, sx1:sx2+1].sum())
                candidates.append((guide_h, score, sx1, y1, sx2, y2))

    if not candidates:
        return None

    candidates.sort(key=lambda c: (c[2], -c[0], -c[1]))
    _, _, x1, y1, x2, y2 = candidates[0]
    return x1, y1, x2, y2


def find_custom1_hsv_guide(arr_orig: np.ndarray, y_start: int | None = None):
    """Custom1 HSV mask — target hue ~353° (red edge), high saturation & value.
    
    Formula: |hue - 353| ≤ 26°, sat ∈ [84,100], val ∈ [67,100].
    Uses same column peak prominence algorithm as red/cyan guides.
    """
    h, w = arr_orig.shape[:2]
    if y_start is None:
        y_start = 0

    img = Image.fromarray(arr_orig)
    hsv = img.convert('HSV')
    arr_hsv = np.array(hsv).astype(float)

    # PIL HSV is 0-255 for all channels — convert to standard ranges
    hue = (arr_hsv[:, :, 0] * 360.0 / 255.0)
    sat = (arr_hsv[:, :, 1] * 100.0 / 255.0)
    val = (arr_hsv[:, :, 2] * 100.0 / 255.0)

    # Circular hue distance from 353° (red edge)
    hue_diff = np.abs(hue - 353.0)
    hue_diff = np.where(hue_diff > 180.0, 360.0 - hue_diff, hue_diff)

    custom1_mask = (
        (hue_diff <= 26.0)
        & (sat >= 84.0) & (sat <= 100.0)
        & (val >= 67.0) & (val <= 100.0)
    )
    if y_start > 0:
        custom1_mask[:y_start, :] = False

    max_x_search = int(max(48, w * 0.35))
    custom1_mask[:, max_x_search:] = False

    counts = custom1_mask.astype(int).sum(axis=0)

    # Same prominent check as red/cyan guide
    prominent_mask = np.zeros(w, dtype=bool)
    min_h = max(20, int(h * 0.065))

    for x in range(max_x_search):
        if counts[x] < min_h:
            continue
        w_start = max(0, x - 6)
        w_end = min(max_x_search, x + 7)
        neighbor_vals = [counts[nx] for nx in range(w_start, w_end) if abs(nx - x) >= 3 and counts[nx] > 0]
        local_bg = np.median(neighbor_vals) if neighbor_vals else 0
        if counts[x] >= local_bg + 20 or counts[x] >= local_bg * 1.35:
            left_bg = np.min([counts[nx] for nx in range(max(0, x-4), max(0, x-1))] or [0])
            right_bg = np.min([counts[nx] for nx in range(min(max_x_search, x+2), min(max_x_search, x+5))] or [0])
            if left_bg <= counts[x] * 0.60 or right_bg <= counts[x] * 0.60:
                prominent_mask[x] = True

    # Custom1 detects colored AREAS (orange header), not thin lines — wider width allowed
    max_allowed_width = max(8, int(w * 0.035))

    def _split_wide_run(x1, x2):
        run_cols = list(range(x1, x2 + 1))
        if len(run_cols) <= max_allowed_width:
            return [(x1, x2)]
        peak_count = max(counts[x] for x in run_cols)
        threshold = peak_count * 0.35
        sub_runs = []
        sub_start = run_cols[0]
        for x in run_cols[1:]:
            if counts[x] < threshold:
                sub_runs.append((sub_start, x - 1))
                sub_start = x
        sub_runs.append((sub_start, run_cols[-1]))
        return [(sx1, sx2) for sx1, sx2 in sub_runs if sx2 - sx1 + 1 <= max_allowed_width]

    candidates = []
    for x1, x2 in contiguous_runs(prominent_mask):
        # Custom1 detects colored AREAS — no width limit, just group columns
        row_has = custom1_mask[:, x1:x2+1].sum(axis=1) > 0
        raw_runs = contiguous_runs(row_has)
        if not raw_runs:
            continue
        merged_runs = [list(raw_runs[0])]
        for ry1, ry2 in raw_runs[1:]:
            if ry1 - merged_runs[-1][1] <= 5:
                merged_runs[-1][1] = ry2
            else:
                merged_runs.append([ry1, ry2])

        for y1, y2 in merged_runs:
            guide_h = y2 - y1 + 1
            if guide_h < max(20, int(h * 0.045)):
                continue
            score = int(custom1_mask[y1:y2+1, x1:x2+1].sum())
            candidates.append((guide_h, score, x1, y1, x2, y2))

    if not candidates:
        return None

    candidates.sort(key=lambda c: (c[2], -c[0], -c[1]))
    _, _, x1, y1, x2, y2 = candidates[0]
    return x1, y1, x2, y2


def place_textbox_fixed_offset(guide: tuple[int,int,int,int], w: int, h: int) -> tuple[int,int,int,int]:
    """Place textbox at fixed offset from guide top-right."""
    _, gy1, gx2, _ = guide
    
    box_h = int(h * BOX_HEIGHT_RATIO)
    box_w = int(w * BOX_WIDTH_RATIO)
    
    new_x1 = gx2 + X_OFFSET_FROM_GUIDE
    new_y1 = gy1 + Y_CENTER_OFFSET - box_h // 2 + int(h * 0.018)  # shifted down
    new_x2 = min(w, new_x1 + box_w)
    new_y2 = new_y1 + box_h
    
    # Clamp
    new_y1 = max(0, new_y1)
    new_y2 = min(h, new_y2)
    new_x1 = max(0, min(new_x1, w - 1))
    new_x2 = min(w, new_x2)
    
    return new_x1, new_y1, new_x2, new_y2



def find_collage_custom_guide(arr: np.ndarray, y_start: int | None = None):
    """Deteksi guide khusus foto kolase menggunakan HSV Eyedropper mask.
    
    Formula mask:
    - hue_diff = |hue - 32.0| (dengan 360 wrap-around) <= 25.0°
    - sat in [26.0%, 86.0%]
    - val in [38.0%, 98.0%]
    """
    h, w = arr.shape[:2]
    if y_start is None:
        y_start = 0

    r = arr[:,:,0].astype(float)
    g = arr[:,:,1].astype(float)
    b = arr[:,:,2].astype(float)

    delta = r - np.minimum(g, b)
    safe_delta = np.where(delta > 0, delta, 1.0)
    max_c = np.maximum(np.maximum(r, g), b)
    safe_max_c = np.where(max_c > 0, max_c, 1.0)
    
    # Calculate Hue
    hue = np.zeros_like(r)
    mask_r = (max_c == r) & (delta > 0)
    mask_g = (max_c == g) & (delta > 0)
    mask_b = (max_c == b) & (delta > 0)
    
    hue[mask_r] = ((g[mask_r] - b[mask_r]) / safe_delta[mask_r]) % 6
    hue[mask_g] = (b[mask_g] - r[mask_g]) / safe_delta[mask_g] + 2
    hue[mask_b] = (r[mask_b] - g[mask_b]) / safe_delta[mask_b] + 4
    hue = hue * 60.0
    hue = np.where(hue < 0, hue + 360.0, hue)
    
    sat = np.where(max_c > 0, (delta / safe_max_c) * 100.0, 0.0)
    val = (max_c / 255.0) * 100.0
    
    hue_diff = np.abs(hue - 32.0)
    hue_diff = np.where(hue_diff > 180.0, 360.0 - hue_diff, hue_diff)
    
    custom_mask = (
        (hue_diff <= 25.0) &
        (sat >= 26.0) & (sat <= 86.0) &
        (val >= 38.0) & (val <= 98.0)
    )

    if y_start > 0:
        custom_mask[:y_start, :] = False

    max_x_search = int(max(48, w * 0.35))
    custom_mask[:, max_x_search:] = False

    counts = custom_mask.astype(int).sum(axis=0)

    prominent_mask = np.zeros(w, dtype=bool)
    min_h = max(20, int(h * 0.065))

    for x in range(max_x_search):
        if counts[x] < min_h:
            continue
        w_start = max(0, x - 6)
        w_end = min(max_x_search, x + 7)
        neighbor_vals = [counts[nx] for nx in range(w_start, w_end) if abs(nx - x) >= 3 and counts[nx] > 0]
        local_bg = np.median(neighbor_vals) if neighbor_vals else 0
        if counts[x] >= local_bg + 20 or counts[x] >= local_bg * 1.35:
            prominent_mask[x] = True

    max_allowed_width = max(8, int(w * 0.035))

    candidates = []
    for x1, x2 in contiguous_runs(prominent_mask):
        if x2 - x1 + 1 > max_allowed_width:
            continue
        row_has = custom_mask[:, x1:x2+1].sum(axis=1) > 0
        raw_runs = contiguous_runs(row_has)
        if not raw_runs:
            continue
        merged_runs = [list(raw_runs[0])]
        for ry1, ry2 in raw_runs[1:]:
            if ry1 - merged_runs[-1][1] <= 5:
                merged_runs[-1][1] = ry2
            else:
                merged_runs.append([ry1, ry2])

        for y1, y2 in merged_runs:
            guide_h = y2 - y1 + 1
            if guide_h < max(20, int(h * 0.045)):
                continue
            score = int(custom_mask[y1:y2+1, x1:x2+1].sum())
            candidates.append((guide_h, score, x1, y1, x2, y2))

    if not candidates:
        return None
    candidates.sort(key=lambda c: (c[2], -c[0], -c[1]))
    _, _, x1, y1, x2, y2 = candidates[0]
    return x1, y1, x2, y2


def load_cropped_collages_manifest(logs_dir: str = "logs") -> set[str]:
    """Reads logs/cropped_collages.json and returns a set of normalized relative paths."""
    manifest_file = Path(logs_dir) / "cropped_collages.json"
    if not manifest_file.exists():
        return set()
    try:
        with open(manifest_file, 'r', encoding='utf-8') as f:
            paths = json.load(f)
            return set(p.replace('\\', '/').lower() for p in paths)
    except Exception as e:
        print(f"Warning: Could not read collage manifest {manifest_file}: {e}")
        return set()


def find_old_date_by_ocr(arr: np.ndarray, w: int, h: int) -> tuple[int, int, int, int] | None:
    """Deteksi watermark tanggal putih dari PDF sumber 2026 via OCR.
    
    Format: 'Senin, Mei 25,2026:' atau 'Rabu, Nov 05 2025 07:00'
    Scan area: y > 35%, x < 70% gambar (area watermark di kiri-bawah).
    Mencoba threshold (200/180/220) untuk menangani variasi kecerahan teks.
    Returns: (x1, y1, x2, y2) atau None jika tidak ditemukan.
    """
    if os.environ.get("ENABLE_OCR_FALLBACK") == "0" or not os.path.exists(TESSERACT_PATH):
        return None

    from PIL import Image
    
    cy1 = int(h * 0.35)
    cx2 = int(w * 0.70)
    crop = arr[cy1:, :cx2]
    crop_img = Image.fromarray(crop).convert("L")
    
    # Regex: "Senin, Mei 25,2026:" atau "Senin, Nov 22 2025"
    DAY_PAT   = r"(?:Senin|Selasa|Rabu|Kamis|Jumat|Sabtu|Minggu)"
    MONTH_PAT = r"(?:Jan|Feb|Mar|Apr|Mei|Jun|Jul|Agu|Sep|Okt|Nov|Des)"
    DATE_RE   = re.compile(
        rf"({DAY_PAT})[,.]?\s*({MONTH_PAT})\s+\d{{1,2}}",
        re.IGNORECASE
    )
    
    cfg = "--psm 6 -l eng"
    all_candidates = []

    # Downscale crop jika terlalu besar (>700px) agar Tesseract 3x lebih cepat
    if crop_img.width > 700:
        factor = 700.0 / crop_img.width
        crop_img_scaled = crop_img.resize((700, int(crop_img.height * factor)), Image.Resampling.BILINEAR)
        scale_ocr = 1.0 / factor
    else:
        crop_img_scaled = crop_img
        scale_ocr = 1.0
    
    for threshold in [200, 180, 220]:
        th = crop_img_scaled.point(lambda p, t=threshold: 255 if p > t else 0)
        # Skip if almost no white pixels
        white_px = np.array(th).sum() // 255
        if white_px < 150:
            continue
        th_inv = th.point(lambda p: 255 - p)
        
        try:
            data = pytesseract.image_to_data(th_inv, config=cfg, output_type=pytesseract.Output.DICT)
        except Exception:
            continue
        
        n = len(data["text"])
        lines = {}
        for i in range(n):
            conf = int(data["conf"][i])
            if conf < 30:
                continue
            line_key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            if line_key not in lines:
                lines[line_key] = []
            lines[line_key].append(i)
        
        threshold_found = False
        for line_key, indices in lines.items():
            line_text = " ".join(str(data["text"][i]) for i in indices if str(data["text"][i]).strip())
            m = DATE_RE.search(line_text)
            if not m:
                continue
            
            valid = [i for i in indices if str(data["text"][i]).strip()]
            if not valid:
                continue
            xs = [int(data["left"][i] * scale_ocr) for i in valid]
            ys = [int(data["top"][i] * scale_ocr) for i in valid]
            ws = [int(data["width"][i] * scale_ocr) for i in valid]
            hs = [int(data["height"][i] * scale_ocr) for i in valid]
            confs = [int(data["conf"][i]) for i in valid]
            avg_conf = sum(confs) / len(confs)
            
            x1 = min(xs)
            y1 = min(ys) + cy1
            x2 = max(x + wi for x, wi in zip(xs, ws))
            y2 = max(y + hi for y, hi in zip(ys, hs)) + cy1
            
            all_candidates.append((avg_conf, x1, y1, x2, y2))
            if avg_conf >= 55:
                threshold_found = True
        
        if threshold_found:
            break
    
    if not all_candidates:
        return None
    
    # Pilih candidate dengan confidence tertinggi
    all_candidates.sort(key=lambda c: c[0], reverse=True)
    best_conf, x1, y1, x2, y2 = all_candidates[0]
    
    # Perluas box sedikit untuk textbox watermark baru
    box_h = y2 - y1
    pad_y = max(1, int(box_h * 0.3))
    return (x1, y1 - pad_y, x2, y2 + pad_y)


def get_text_box(w: int, h: int) -> tuple[int, int, int, int]:
    """DEPRECATED (Bagian J, 2026-11-20): kotak lama, y2 = 0.82h membuat teks ~9px
    lebih bawah dari kartu. Jangan dipakai untuk fallback; gunakan `_standard_date_box()`.
    """
    x1 = int(w * 0.047)
    y1 = int(h * 0.735)
    x2 = int(w * 0.49)
    y2 = int(h * 0.82)
    return x1, y1, x2, y2


# ─── Diffuse Fill (inpainting) ───
def diffuse_fill(arr: np.ndarray, mask: np.ndarray, steps: int = 60) -> np.ndarray:
    filled = arr.copy().astype(np.float32)
    mask3 = mask[:, :, None]
    for _ in range(steps):
        up = np.vstack([filled[:1], filled[:-1]])
        down = np.vstack([filled[1:], filled[-1:]])
        left = np.hstack([filled[:, :1], filled[:, :-1]])
        right = np.hstack([filled[:, 1:], filled[:, -1:]])
        avg = (up + down + left + right) * 0.25
        filled = np.where(mask3, avg, filled)
    return np.clip(filled, 0, 255).astype(np.uint8)


# ─── Local AI Inpainting (LaMa Neural Network) ───
_LAMA_SESSION = None

def _setup_cuda_dlls():
    """Register pip-installed NVIDIA CUDA/cuDNN/cuFFT DLL paths into Windows search path."""
    if sys.platform != "win32":
        return
    try:
        import site
        dirs_to_check = []
        base_sites = list(site.getsitepackages())
        user_site = getattr(site, "getusersitepackages", lambda: "")()
        if user_site:
            base_sites.append(user_site)

        for sp in base_sites:
            nvidia_dir = os.path.join(sp, "nvidia")
            if os.path.isdir(nvidia_dir):
                for entry in os.listdir(nvidia_dir):
                    bin_dir = os.path.join(nvidia_dir, entry, "bin")
                    if os.path.isdir(bin_dir):
                        dirs_to_check.append(bin_dir)

        for p in dirs_to_check:
            if os.path.isdir(p):
                try:
                    os.add_dll_directory(p)
                except Exception:
                    pass
                if p not in os.environ.get("PATH", ""):
                    os.environ["PATH"] = p + os.pathsep + os.environ.get("PATH", "")
    except Exception:
        pass


def get_lama_session():
    global _LAMA_SESSION
    if _LAMA_SESSION is None:
        try:
            _setup_cuda_dlls()
            import onnxruntime as ort
            import shutil

            # 1. Cek SSD Cache C: (%LOCALAPPDATA%/Sintelis/models/lama_fp32.onnx) untuk pembacaan super cepat
            local_appdata = os.environ.get("LOCALAPPDATA")
            ssd_model = os.path.join(local_appdata, "Sintelis", "models", "lama_fp32.onnx") if local_appdata else None
            model_path = None
            if ssd_model and os.path.isfile(ssd_model):
                model_path = ssd_model
            else:
                src_model = os.path.join(os.path.dirname(__file__), "models", "lama_fp32.onnx")
                if not os.path.isfile(src_model):
                    src_model = os.path.join(os.path.dirname(__file__), "models", "lama_int8.onnx")
                if os.path.isfile(src_model):
                    if ssd_model:
                        try:
                            os.makedirs(os.path.dirname(ssd_model), exist_ok=True)
                            shutil.copy2(src_model, ssd_model)
                            model_path = ssd_model
                        except Exception:
                            model_path = src_model
                    else:
                        model_path = src_model

            if model_path and os.path.isfile(model_path):
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 4
                opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

                avail = ort.get_available_providers()
                preferred_providers = []
                if 'CUDAExecutionProvider' in avail:
                    preferred_providers.append('CUDAExecutionProvider')
                preferred_providers.append('CPUExecutionProvider')

                _LAMA_SESSION = ort.InferenceSession(model_path, sess_options=opts, providers=preferred_providers)
                print(f"[LaMa AI Init] Loaded model from {'SSD (C:)' if 'AppData' in model_path else 'Disk D:'}: {os.path.basename(model_path)} | Providers: {_LAMA_SESSION.get_providers()}", flush=True)
            else:
                _LAMA_SESSION = False
        except Exception as e:
            print(f"[LaMa AI Init Failed] Error: {e}", flush=True)
            _LAMA_SESSION = False
    return _LAMA_SESSION if _LAMA_SESSION else None


def _glyph_residual_ratio(src: np.ndarray, out: np.ndarray, box: tuple[int, int, int, int], dilate: int = 6) -> float:
    """W1: ukur sisa STRUKTUR teks lama di dalam box, relatif terhadap latar.

    Versi lama hanya menghitung piksel >205 yang masih terang. Ghost LaMa bernilai
    140-205 (JPL 26N/28: median 127-175) tidak pernah terdeteksi sehingga
    `needCorrection` salah menjadi False. Sekarang diukur: glif sumber yang di hasil
    masih menyimpang dari latar hasil dengan arah sama, minimal 35% dari simpangan aslinya.
    """
    import cv2

    h, w = src.shape[:2]
    bx1, by1, bx2, by2 = [int(v) for v in box]
    x1, y1 = max(0, bx1 - dilate), max(0, by1 - dilate)
    x2, y2 = min(w, bx2 + dilate), min(h, by2 + dilate)
    if x2 - x1 < 8 or y2 - y1 < 8:
        return 0.0

    gray_src = cv2.cvtColor(src[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY).astype(np.float32)
    gray_out = cv2.cvtColor(out[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY).astype(np.float32)

    inner = np.zeros(gray_src.shape, dtype=bool)
    inner[max(0, by1 - y1):max(0, by2 - y1), max(0, bx1 - x1):max(0, bx2 - x1)] = True
    ring = ~inner
    if int(inner.sum()) < 16 or int(ring.sum()) < 16:
        return 0.0

    bg_src = float(np.median(gray_src[ring]))
    bg_out = float(np.median(gray_out[ring]))

    # Sinyal pakai high-pass lokal (bukan selisih ke median cincin): selisih ke cincin
    # ikut menghitung gradasi latar, sehingga fill yang halus pun dianggap residu.
    hp_src = gray_src - cv2.GaussianBlur(gray_src, (0, 0), 3.0)
    hp_out = gray_out - cv2.GaussianBlur(gray_out, (0, 0), 3.0)

    glyph = inner & (np.abs(hp_src) > 12)
    total = int(glyph.sum())
    if total == 0:
        return 0.0

    d_src = hp_src[glyph]
    d_out = hp_out[glyph]
    # Hanya piksel yang MEMANG diubah yang dihitung: struktur latar yang tidak tersentuh
    # (tepi balok, garis nat) bukan residu. Tanpa syarat ini, JPL 28/50 yang bersih
    # mendapat rasio 0,28 hanya karena tepi balok melintasi box.
    changed = (np.abs(gray_out - gray_src) >= 6)[glyph]
    same_dir = np.sign(d_out) == np.sign(d_src)
    ratio = np.where(same_dir & changed, np.abs(d_out) / np.maximum(np.abs(d_src), 1e-6), 0.0)
    # Sinyal lama (gray_out > 205) sengaja tidak dipakai: pada latar terang ia menghitung
    # latar hasil sebagai residu (JPL 28: latar 200+ -> rasio 0,84 padahal teks sudah hilang).
    return float((np.clip(ratio, 0.0, 1.0) >= 0.35).mean())



# Sesi ONNX LaMa tidak thread-safe untuk run() paralel; kunci hanya di sekitar
# inference GPU (bukan I/O disk/PIL) agar OCR CPU bisa berjalan bersamaan.
_LAMA_EXEC_LOCK = threading.Lock()


def lama_inpaint(img_arr: np.ndarray, box: tuple[int, int, int, int], mask_grow: int = 0) -> np.ndarray:
    r"""Inpaint box region using local AI LaMa neural network for photorealistic texture synthesis.

    Acuan E:\ — mask kotak solid baris tanggal. Tidak ada Otsu glif, gray>=140,
    feather blend ganda, atau INPAINT_TELEA (semuanya terbukti membuat LaMa
    menghapus di luar tanggal / menyisakan residu).
    """
    sess = get_lama_session()
    if not sess:
        return None
    try:
        import cv2
        h, w = img_arr.shape[:2]
        x1, y1, x2, y2 = box
        if y2 <= y1 or x2 <= x1:
            return None
        # Padding adaptif (3-4px) untuk memastikan seluruh tepi glif teks lama ter-mask secara utuh
        pad_y = max(3, int(h * 0.012))
        pad_x = max(3, int(w * 0.012))
        my1 = max(0, y1 - pad_y - mask_grow)
        my2 = min(h, y2 + pad_y + mask_grow)
        mx1 = max(0, x1 - pad_x - mask_grow)
        mx2 = min(w, x2 + pad_x + mask_grow)

        mask = np.zeros((h, w), dtype=np.uint8)
        mask[my1:my2, mx1:mx2] = 255

        img_resized = cv2.resize(img_arr, (512, 512), interpolation=cv2.INTER_AREA)
        mask_resized = cv2.resize(mask, (512, 512), interpolation=cv2.INTER_NEAREST)

        img_t = (img_resized.astype(np.float32) / 255.0).transpose(2, 0, 1)[None, ...]
        mask_t = (mask_resized > 127).astype(np.float32)[None, None, ...]

        with _LAMA_EXEC_LOCK:
            outputs = sess.run(None, {'image': img_t, 'mask': mask_t})
        out = outputs[0][0].transpose(1, 2, 0)
        out = np.clip(out, 0, 255).astype(np.uint8)
        out_orig_size = cv2.resize(out, (w, h), interpolation=cv2.INTER_CUBIC)

        blended = img_arr.copy()
        mask_bool = mask > 0
        blended[mask_bool] = out_orig_size[mask_bool]
        return blended
    except Exception as e:
        print(f"[LaMa Inpaint Error] {e}", flush=True)
        return None


# ─── Font ───
# Cache font at module level to avoid repeated disk reads
_FONT_CACHE = {}

def get_font(size: int):
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    fonts_dir = Path(__file__).resolve().parent / "fonts"
    candidates = [
        fonts_dir / "Roboto-Bold.ttf",                                              # Font Asli Kamera Timemark Android
        fonts_dir / "Roboto-Medium.ttf",
        fonts_dir / "Roboto-Regular.ttf",
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arialbd.ttf",   # Fallback Windows
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "segoeuib.ttf",  # Segoe UI Bold
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "calibrib.ttf",  # Calibri Bold
        "DejaVuSans-Bold.ttf",
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf",
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "segoeui.ttf",
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "calibri.ttf",
        "DejaVuSans.ttf",
    ]
    for fp in candidates:
        if isinstance(fp, str):
            try:
                font = ImageFont.truetype(fp, size=size)
                _FONT_CACHE[size] = font
                return font
            except:
                continue
        if fp.exists():
            font = ImageFont.truetype(str(fp), size=size)
            _FONT_CACHE[size] = font
            return font
    return ImageFont.load_default()
def draw_textbox(img: Image.Image, box: tuple[int,int,int,int], text: str, no_bg: bool = False) -> Image.Image:
    x1, y1, x2, y2 = box
    w, h = img.size
    box_h = y2 - y1
    font_size = date_font_size(w)
    font = get_font(font_size)

    dummy = ImageDraw.Draw(Image.new("L", (1,1)))
    fit_stroke = 1 if font_size >= 28 else 0
    bbox = dummy.textbbox((0,0), text, font=font, stroke_width=fit_stroke)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pad_x = max(6, int(w * 0.012))
    pad_y = max(2, int(h * 0.005))
    fit_w = tw + (2 * pad_x)

    sx1 = max(0, x1)
    sy1 = max(0, y1)
    target_w = max(fit_w, x2 - x1) if (x2 > x1 and not _box_exceeds_guard((x1, y1, x2, y2), w, h)) else fit_w
    sx2 = min(w, sx1 + target_w)
    sy2 = min(h, y2)
    # Bagian M2: band OCR bisa lebih pendek dari glyph baru; pill ikut membesar.
    sy2 = min(h, max(sy2, sy1 + th + 2 * pad_y))
    shape_box = (sx1, sy1, sx2, sy2)

    tx = sx1 + pad_x
    # Bagian M2: top-align. Center lama membuat glyph keluar pill saat font 12px.
    ty = sy1 + pad_y - bbox[1]

    out = img.copy()

    # Efek Buram / Frosted Glass Gaussian Blur & Pill Hitam di belakang box (hanya jika no_bg=False)
    if not no_bg:
        bw = sx2 - sx1
        bh = sy2 - sy1
        if bw > 0 and bh > 0:
            radius = max(2, int(box_h * 0.25))
            blur_radius = max(3, int(box_h * 0.16))
            crop_box = out.crop(shape_box)
            blurred_box = crop_box.filter(ImageFilter.GaussianBlur(radius=blur_radius))
            mask = Image.new("L", (bw, bh), 0)
            mdraw = ImageDraw.Draw(mask)
            mdraw.rounded_rectangle((0, 0, bw, bh), radius=radius, fill=255)
            out.paste(blurred_box, (sx1, sy1), mask)

            overlay = Image.new("RGBA", out.size, (0, 0, 0, 0))
            odraw = ImageDraw.Draw(overlay)
            odraw.rounded_rectangle(shape_box, radius=radius, fill=(0, 0, 0, 140))
            out = Image.alpha_composite(out.convert("RGBA"), overlay).convert("RGB")

    draw = ImageDraw.Draw(out)
    so = max(1, int(font_size * 0.025))
    draw.text((tx+so, ty+so), text, font=font, fill=(35,35,35), stroke_width=fit_stroke, stroke_fill=(35,35,35))
    draw.text((tx, ty), text, font=font, fill=(248,248,248))
    return out


# (duplicate defs removed - see live versions below)


# ─── Main ───
def sanitize_segment(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', '_', text).strip()


def asset_output_dir(root: Path, btp: str, category: str, identifier: str) -> Path:
    return root / sanitize_segment(btp) / category / sanitize_segment(identifier)


def _normalize_btp_segment(seg: str) -> str:
    """Toleransi typo folder BTD -> BTP."""
    s = (seg or "").strip().upper()
    return re.sub(r'^BTD\b', 'BTP', s) if s.startswith("BTD") else seg


def _btp_for_asset(parts: tuple, shift: int) -> str:
    """Tentukan BTP dari path; aset berakhiran CS selalu BTP BD."""
    btp = _normalize_btp_segment(parts[0]) if shift else "BTP JAK"
    ident = parts[1 + shift] if len(parts) > 1 + shift else ""
    if ident.strip().upper().endswith("CS"):
        return "BTP BD"
    return btp


def _folder_key_from_path(rel: Path, input_dir: Path | None = None) -> tuple[str, str, str] | None:
    """Extract (btp, category, identifier) from relative path for flat structure.

    Structure: [BTP/]category/identifier/photo.jpg
    Returns: (btp, category, identifier) or None
    """
    parts = rel.parts
    first = _normalize_btp_segment(parts[0]) if parts else ""
    btp_shift = 1 if first.startswith("BTP") else 0
    if len(parts) >= 3 + btp_shift:
        btp = _btp_for_asset(parts, btp_shift)
        return btp, parts[0 + btp_shift], parts[1 + btp_shift]
    return None






def locate_date_box(arr_orig: np.ndarray, w: int, h: int,
                    y_override: int | None = None, consensus_gy1: int | None = None,
                    is_collage: bool = False):
    """
    Multi-stage detection (Full Height / NO TOP CROP).
    Custom Collage guide -> Red/Yellow guide -> Cyan guide -> Folder consensus -> OCR -> fixed position.
    Returns: (box, stage_name)
    """
    if y_override is not None:
        box_h = int(h * BOX_HEIGHT_RATIO)
        y1 = max(0, y_override - box_h // 2)
        y2 = min(h, y1 + box_h)
        x1 = int(w * 0.047)
        x2 = int(w * 0.49)
        return (x1, y1, x2, y2), "stage_0_override"

    # If photo is a cropped collage, try custom collage HSV guide first
    if is_collage:
        c_guide = find_collage_custom_guide(arr_orig, y_start=0)
        if c_guide is not None:
            box = place_textbox_fixed_offset(c_guide, w, h)
            return box, "stage_1c_guide_original"

    # Stage 1: Red/Yellow guide (NO TOP CROP, scans y=0..h)
    guide = find_red_guide(arr_orig, y_start=0)
    if guide is not None:
        box = place_textbox_fixed_offset(guide, w, h)
        return box, "stage_1c_guide_original"

    # Bottom zone for fallback stages (Stage 2..5)
    y_bot = int(h * 0.54)
    zone_arr = arr_orig[y_bot:, :]

    # Stage 2: Cyan inverted guide
    guide = find_cyan_guide_inverted(zone_arr, y_start=0)
    if guide is not None:
        guide = (guide[0], y_bot + guide[1], guide[2], y_bot + guide[3])
        box = place_textbox_fixed_offset(guide, w, h)
        return box, "stage_2_invert_guide"

    # Stage 3: Custom1 HSV guide (red edge ~353°)
    guide = find_custom1_hsv_guide(zone_arr, y_start=0)
    if guide is not None:
        guide = (guide[0], y_bot + guide[1], guide[2], y_bot + guide[3])
        box = place_textbox_fixed_offset(guide, w, h)
        return box, "stage_3_custom1_hsv"

    # Stage 4: Folder consensus
    if consensus_gy1 is not None:
        actual_gy = consensus_gy1 if consensus_gy1 >= y_bot else (y_bot + consensus_gy1)
        synthetic = (8, actual_gy, 9, actual_gy + 84)
        box = place_textbox_fixed_offset(synthetic, w, h)
        return box, "stage_1c_guide_consensus"

    # Stage 5: OCR old date
    ocr_box = find_old_date_by_ocr(zone_arr, w, h)
    if ocr_box is not None:
        return ocr_box, "stage_ocr_old_date"

    # Fallback: kotak tanggal standar (sama dengan definisi Bagian J: y=220/300, x=14/300).
    # `get_text_box()` lama (y2 = 0.82h) membuat teks tergambar ~9px lebih bawah dari kartu.
    fallback = _standard_date_box(w, h)
    return fallback, "stage_fallback"


# ─── Schedule Support ───
def load_schedule(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def iso_to_timemark(iso_str: str, include_time: bool = True) -> str:
    """2026-07-11T09:30:00 -> Rabu, Jul 11 2026 09:30"""
    try:
        dt = datetime.fromisoformat(iso_str)
    except (ValueError, TypeError):
        # schedule.json lawas memakai "MM/DD/YYYY HH:MM:SS" (bukan ISO).
        dt = datetime.strptime(str(iso_str).strip(), "%m/%d/%Y %H:%M:%S")
    days = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
    months = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
    if not include_time:
        return f"{days[dt.weekday()]}, {months[dt.month]} {dt.day:02d} {dt.year}"
    return f"{days[dt.weekday()]}, {months[dt.month]} {dt.day:02d} {dt.year} {dt.hour:02d}:{dt.minute:02d}"


def normalize_schedule_identifier(identifier: str) -> str:
    """Map legacy 2025 identifier to current 2026 photo folder."""
    return "ZP 41 BOO" if identifier.strip().upper() == "ZP 41B BOO" else identifier


def _strip_date_suffix(ident: str) -> str:
    return re.sub(r'_\d{2}-\d{2}(?:-\d{4})?(?:_part\d+)?$', '', ident.strip())


def build_schedule_lookup(schedule_data: dict, tim_filter: int | None = None, include_time: bool = True):
    """Build {(btp, category, identifier, photo): (timemark_text, tim_n)}.
    Also indexes base_identifier (without _DD-MM suffix) so 2026 photo folders (e.g. MJ20 CLT_22-05)
    match 2025 schedule entries (e.g. MJ20 CLT_13-05).
    """
    lookup = {}
    all_scheds = schedule_data.get("schedules", [])
    # Alias `folder`/`location_identifier` hanya aman bila nilainya unik di schedule;
    # bila dipakai >1 aset (CATUDAYA BOO/BOP) jangan diindeks agar jam tidak tertukar.
    alias_counts = {}
    for s in all_scheds:
        for field in ("folder", "location_identifier"):
            v = (s.get(field) or "").strip()
            if v:
                alias_counts[v] = alias_counts.get(v, 0) + 1
    for sched in all_scheds:
        tim_n = sched.get("tim", 1)
        if tim_filter is not None and tim_n != tim_filter:
            continue
        btp = sched.get("btp", "BTP JAK")
        category = sched.get("category", "UNKNOWN")
        identifier = normalize_schedule_identifier(sched.get("identifier") or sched.get("pdf_stem", ""))
        base_id = _strip_date_suffix(identifier)
        for pname, iso_ts in sched.get("photos", {}).items():
            new_val = (iso_to_timemark(iso_ts, include_time=include_time), tim_n)
            key = (btp, category, identifier, pname)
            existing = lookup.get(key)
            if existing is None or tim_n > existing[1]:
                lookup[key] = new_val
            if base_id and base_id != identifier:
                base_key = (btp, category, base_id, pname)
                if base_key not in lookup:
                    lookup[base_key] = new_val
            alias_ids = []
            stripped_otb = re.sub(r'^OTB\s+FO\s+', '', base_id, flags=re.I).strip()
            if stripped_otb and stripped_otb != base_id:
                alias_ids.append(stripped_otb)
            for field in ("folder", "location_identifier"):
                v = (sched.get(field) or "").strip()
                if v and alias_counts.get(v, 0) == 1 and v not in alias_ids:
                    alias_ids.append(v)
            def _jpl_variants(s):
                sv = re.sub(r'\bJPL\s+0+(\d+[A-Z]?)\b', r'JPL \1', (s or '').upper())
                padded = re.sub(r'\bJPL\s+(\d+[A-Z]?)\b', r'JPL 0\1', sv)
                def _sort_pair(m):
                    a, b = m.group(1), m.group(2)
                    return f"{min(a, b)}-{max(a, b)}"
                canon = re.sub(r'\b([A-Z]{3})-([A-Z]{3})\b', _sort_pair, sv)
                return {sv, padded, canon}

            for alias in alias_ids:
                akey = (btp, category, alias, pname)
                if akey not in lookup:
                    lookup[akey] = new_val
            # Zero-padding & pasangan stasiun: schedule menulis JPL 1 BOO,
            # folder foto memakai JPL 01 BOO (dan sebaliknya).
            for v in sorted(_jpl_variants(base_id)):
                if v and v != base_id:
                    k = (btp, category, v, pname)
                    if k not in lookup:
                        lookup[k] = new_val
            # Cadangan lintas kategori JPL <-> PTPP (fail-open, tidak menimpa).
            if category in ("JPL", "PTPP"):
                alt_cat = "PTPP" if category == "JPL" else "JPL"
                for ident_key in [identifier, base_id] + sorted(_jpl_variants(base_id)):
                    k = (btp, alt_cat, ident_key, pname)
                    if k not in lookup:
                        lookup[k] = new_val
    return lookup




def find_guide_by_mask_direct(arr_orig: np.ndarray, mask_type: str = "red"):
    """Pixel Inspector Direct Mask Guide Finder (No strict bounding box / flank rules)."""
    h, w = arr_orig.shape[:2]
    max_x = int(w * 0.35)

    if mask_type == "cyan":
        arr_inv = np.clip(255 - arr_orig.astype(np.int16), 0, 255).astype(np.uint8)
        r = arr_inv[:, :, 0].astype(float)
        g = arr_inv[:, :, 1].astype(float)
        b = arr_inv[:, :, 2].astype(float)
        mask = (r < 65) & (g > 90) & (b > 120) & (g > r * 1.3) & (b > r * 1.3)
    elif mask_type == "custom":
        r = arr_orig[:, :, 0].astype(float)
        g = arr_orig[:, :, 1].astype(float)
        b = arr_orig[:, :, 2].astype(float)
        mask = (r > 120) & (r > g * 1.3) & (r > b * 1.3) & (g < 210) & (b < 180)
    else:  # red mask
        r = arr_orig[:, :, 0].astype(float)
        g = arr_orig[:, :, 1].astype(float)
        b = arr_orig[:, :, 2].astype(float)
        mask = (r > 140) & (r > g * 1.4) & (r > b * 1.4) & (g < 195) & (b < 165)

    mask[:, max_x:] = False

    counts = mask.astype(int).sum(axis=0)
    if counts.max() < 10:
        return None

    best_x = int(np.argmax(counts))
    col_mask = mask[:, max(0, best_x - 1):min(w, best_x + 2)].any(axis=1)
    y_indices = np.where(col_mask)[0]
    if len(y_indices) < 10:
        return None

    y1, y2 = int(y_indices[0]), int(y_indices[-1])
    return (best_x, y1, best_x, y2)





def _write_yolo_label(image_path: Path, image_size: tuple[int, int], guide):
    """Write one class-0 YOLO label beside the source image."""
    label_path = image_path.with_suffix(".txt")
    if guide is None:
        return
    width, height = image_size
    if width <= 0 or height <= 0:
        return
    x1, y1, x2, y2 = guide
    x1 = max(0, min(int(x1), width))
    y1 = max(0, min(int(y1), height))
    x2 = max(x1, min(int(x2), width))
    y2 = max(y1, min(int(y2), height))
    if x2 <= x1 or y2 <= y1:
        return
    label = f"0 {(x1 + x2) / 2 / width:.6f} {(y1 + y2) / 2 / height:.6f} {(x2 - x1) / width:.6f} {(y2 - y1) / height:.6f}\n"
    try:
        label_path.write_text(label, encoding="utf-8")
    except Exception:
        pass


def _read_yolo_label(image_path: Path, w: int, h: int) -> tuple[int, int, int, int] | None:
    """Read coordinate from beside the source image (0.txt, 50.txt, 100.txt).
    Supports both:
    - Narrow vertical guide YOLO box (bw < 0.08) -> converted via place_textbox_fixed_offset()
    - Full textbox YOLO box (bw >= 0.08) -> used directly as (x1, y1, x2, y2)
    """
    label_path = image_path.with_suffix(".txt")
    if not label_path.is_file():
        return None
    try:
        raw = label_path.read_text(encoding="utf-8", errors="ignore").strip()
        if not raw:
            return None
        first_line = raw.splitlines()[0].strip()
        parts = first_line.split()
        if len(parts) >= 5:
            xc = float(parts[1])
            yc = float(parts[2])
            bw = float(parts[3])
            bh = float(parts[4])
            if 0.0 <= xc <= 1.0 and 0.0 <= yc <= 1.0 and 0.0 < bw <= 1.0 and 0.0 < bh <= 1.0:
                x1 = max(0, min(w - 1, int(round((xc - bw / 2.0) * w))))
                y1 = max(0, min(h - 1, int(round((yc - bh / 2.0) * h))))
                x2 = max(x1 + 1, min(w, int(round((xc + bw / 2.0) * w))))
                y2 = max(y1 + 1, min(h, int(round((yc + bh / 2.0) * h))))
                # Jika lebar < 8% gambar, berarti label berisi garis vertikal guide (gx1, gy1, gx2, gy2)
                if bw < 0.08:
                    return place_textbox_fixed_offset((x1, y1, x2, y2), w, h)
                # Jika lebar >= 8%, berarti label berisi bounding box textbox langsung.
                # Pakai tinggi label bila lebih besar dari default 16 px: label bh 0,08
                # (=24 px di foto 300) dulu dipotong ke 16 px sehingga 8-10 px dasar glif
                # di luar box hapus dan tertinggal sebagai residu.
                box_h = max(16, int(h * BOX_HEIGHT_RATIO))
                return (x1, y1, x2, min(h, max(y2, y1 + box_h)))
    except Exception:
        return None
    return None


_INVALID_SIBLING_STAGES = frozenset({
    "stage_fallback", "stage_fallback_skipped", "stage_consensus_sibling",
})


def _sibling_meta_valid(info: dict | None) -> bool:
    """Saudara boleh dipakai sebagai konsensus hanya bila datanya benar-benar valid."""
    if not isinstance(info, dict):
        return False
    if info.get("manualEdit") is True:
        return True
    if info.get("ocrFailed") is True or info.get("needCorrection") is True:
        return False
    if info.get("stage") in _INVALID_SIBLING_STAGES:
        return False
    return bool(info.get("yPos") or info.get("xPos") is not None)


def _read_sibling_meta(dirs: list[Path], name: str) -> dict | None:
    """Baca status saudara dari meta.json di 03 maupun 04 (urutan tidak dijadikan asumsi)."""
    for d in dirs:
        try:
            meta_path = d / "meta.json"
            if not meta_path.is_file():
                continue
            data = _load_meta_json(meta_path)
            info = data.get(name) if isinstance(data, dict) else None
            if isinstance(info, dict):
                return info
        except Exception:
            pass
    return None


def _find_valid_sibling_box(image_path: Path, actual_input_path: Path,
                            output_path: Path, w: int, h: int) -> tuple[int, int, int, int] | None:
    """Cari koordinat saudara yang valid (0/100/50), tanpa mengandalkan urutan filesystem.

    Urutan pemeriksaan (.txt lalu meta.json) dipertahankan untuk kompatibilitas.
    .txt saudara diterima bila meta.json belum ada (Fase 1 baru menulis .txt) atau
    bila statusnya valid; ditolak bila meta eksplisit gagal / butuh koreksi /
    fallback / stage_consensus_sibling.
    """
    self_name = image_path.name
    meta_dirs = [output_path.parent, image_path.parent, actual_input_path.parent]
    candidates = ("0.jpg", "100.jpg", "50.jpg")
    txt_dirs = [actual_input_path.parent, image_path.parent]

    # Baca status 3 saudara SEKALI saja (dulu meta.json dibaca 2x per saudara).
    sibling_infos = []
    for sib_name in candidates:
        if sib_name == self_name:
            continue
        sibling_infos.append((sib_name, _read_sibling_meta(meta_dirs, sib_name)))

    # 1) .txt saudara — diterima bila status meta saudara valid ATAU meta.json belum
    #    ditulis (info is None). Fase 1 hanya menulis .txt, jadi meta.json memang
    #    belum ada saat barrier konsensus berjalan.
    for sib_name, info in sibling_infos:
        if info is not None and not _sibling_meta_valid(info):
            continue
        for d in txt_dirs:
            sib_txt = d / sib_name.replace(".jpg", ".txt")
            if not sib_txt.is_file():
                continue
            sib_b = _read_yolo_label(d / sib_name, w, h)
            if sib_b is not None:
                return sib_b

    # 2) meta.json saudara (04 atau 03).
    for sib_name, info in sibling_infos:
        if not _sibling_meta_valid(info):
            continue
        sy = int(round((float(info.get("yPos", 220)) / 300.0) * h))
        sx = int(round((float(info.get("xPos", 14)) / 300.0) * w))
        sb_w = int(w * BOX_WIDTH_RATIO)
        sb_h = int(h * BOX_HEIGHT_RATIO)
        return (sx, sy, min(w, sx + sb_w), min(h, sy + sb_h))
    return None


# ─── Google Cloud Vision Integration ───
def _get_gv_cache_file() -> Path:
    candidates = [
        Path("logs/google_vision_cache.json"),
        Path(__file__).resolve().parent.parent / "logs" / "google_vision_cache.json",
        Path(__file__).resolve().parents[2] / "logs" / "google_vision_cache.json",
    ]
    for c in candidates:
        if c.exists():
            return c
    d = Path(__file__).resolve().parent.parent / "logs"
    if d.exists() or Path(__file__).resolve().parent.parent.exists():
        return d / "google_vision_cache.json"
    return Path("logs/google_vision_cache.json")

_GV_CACHE = {}

def load_google_vision_cache():
    global _GV_CACHE
    c_file = _get_gv_cache_file()
    if c_file.exists():
        try:
            with open(c_file, "r", encoding="utf-8") as f:
                _GV_CACHE = json.load(f)
        except Exception:
            _GV_CACHE = {}

def save_google_vision_cache():
    c_file = _get_gv_cache_file()
    c_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(c_file, "w", encoding="utf-8") as f:
            json.dump(_GV_CACHE, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

def get_google_vision_api_key():
    candidates = [
        Path("config/google_vision_api_key.txt"),
        Path(__file__).resolve().parent.parent / "config" / "google_vision_api_key.txt",
        Path(__file__).resolve().parents[2] / "config" / "google_vision_api_key.txt",
        Path("experiments_google_vision/api_key.txt"),
    ]
    for p in candidates:
        if p.exists():
            k = p.read_text(encoding="utf-8").strip()
            if k:
                return k
    return os.environ.get("GOOGLE_VISION_API_KEY") or os.environ.get("GOOGLE_API_KEY")

def detect_timemark_via_google_vision(image_path: Path, w: int, h: int, arr_orig: np.ndarray | None = None, is_collage: bool = False) -> tuple[tuple[int, int, int, int] | None, str]:
    """Detect timemark box using Google Cloud Vision REST API.
    Returns: ((x1, y1, x2, y2), stage_name) or (None, reason)
    """
    global _GV_CACHE
    if not _GV_CACHE:
        load_google_vision_cache()

    rel_key = str(image_path).replace("\\", "/")
    if "03_photos_cropped_temp" in rel_key and Path(image_path).is_file():
        rel_key = f"{rel_key}@{int(Path(image_path).stat().st_mtime)}"

    short_key = None
    for kw in ["03_export_foto", "03_photos_export", "04_photos_edited", "04_edit_foto"]:
        if kw in rel_key:
            short_key = rel_key.split(kw)[-1].strip("/")
            break

    for k in [rel_key, short_key]:
        if k and k in _GV_CACHE:
            cached_box = _GV_CACHE[k]
            # Only use cache if it was not an anomalous narrow/offset box
            if cached_box and len(cached_box) == 4 and cached_box[0] <= 25 and (cached_box[2] - cached_box[0]) >= 50:
                return tuple(cached_box), "stage_google_vision"

    api_key = get_google_vision_api_key()
    if not api_key:
        return None, "no_api_key"

    url = f"https://vision.googleapis.com/v1/images:annotate?key={api_key}"
    
    # Downscale image to max 1280px to reduce payload by 98% (faster upload over SMB/internet)
    scale_x = 1.0
    scale_y = 1.0
    try:
        max_dim = 1280
        if w > max_dim or h > max_dim:
            if w >= h:
                down_w = max_dim
                down_h = max(1, int(round(h * (max_dim / float(w)))))
            else:
                down_h = max_dim
                down_w = max(1, int(round(w * (max_dim / float(h)))))
            scale_x = w / float(down_w)
            scale_y = h / float(down_h)

            if arr_orig is not None:
                pil_to_send = Image.fromarray(arr_orig).resize((down_w, down_h), Image.Resampling.BILINEAR)
            else:
                pil_to_send = Image.open(image_path).convert("RGB").resize((down_w, down_h), Image.Resampling.BILINEAR)

            buf = io.BytesIO()
            pil_to_send.save(buf, format="JPEG", quality=82)
            img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        else:
            with open(image_path, "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode("utf-8")
    except Exception as e:
        return None, f"file_read_error_{e}"

    payload = {
        "requests": [
            {
                "image": {"content": img_b64},
                "features": [{"type": "TEXT_DETECTION"}]
            }
        ]
    }

    try:
        resp = requests.post(url, json=payload, timeout=20)
        if resp.status_code in (401, 403, 429):
            err_text = resp.text
            if "BILLING_DISABLED" in err_text or "billing" in err_text.lower() or resp.status_code == 429 or "RESOURCE_EXHAUSTED" in err_text:
                return None, "quota_exceeded"
            return None, f"auth_error_{resp.status_code}"
        if resp.status_code != 200:
            return None, f"http_error_{resp.status_code}"

        data = resp.json()
        responses = data.get("responses", [{}])[0]
        if "error" in responses:
            err_msg = responses["error"].get("message", "")
            if "BILLING_DISABLED" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
                return None, "quota_exceeded"
            return None, "api_error"

        text_annotations = responses.get("textAnnotations", [])
        if len(text_annotations) <= 1:
            return None, "no_text_detected"

        word_annotations = text_annotations[1:]
        date_keywords = [
            "2024", "2025", "2026",
            "jan", "feb", "mar", "apr", "mei", "may", "jun", "jul", "agt", "agu", "aug", "sep", "okt", "oct", "nov", "des", "dec",
            "january", "february", "march", "april", "june", "july", "august", "september", "october", "november", "december",
            "sen", "sel", "rab", "kam", "jum", "sab", "min",
            "senin", "selasa", "rabu", "kamis", "jumat", "sabtu", "minggu",
            "mon", "tue", "wed", "thu", "fri", "sat", "sun",
            "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
            "pagi", "siang", "sore", "malam", "wib", "am", "pm"
        ]
        typo_patterns = [
            re.compile(r'm[iaou]ng*u*', re.I),
            re.compile(r's[au]bt*u*', re.I),
            re.compile(r's[au]lc[au]n*', re.I),
            re.compile(r's[ea]n[ie]n*', re.I),
            re.compile(r's[ea]l[ae]s*a*', re.I),
            re.compile(r'r[ab]b*u*', re.I),
            re.compile(r'k[ae]m[ie]s*', re.I),
            re.compile(r'j[ua]m.*', re.I),
            re.compile(r'sat.*', re.I),
            re.compile(r'sun.*', re.I),
        ]

        all_words = []
        date_words = []
        for ann in word_annotations:
            txt = ann.get("description", "")
            norm_verts = ann.get("boundingPoly", {}).get("normalizedVertices", [])
            verts = ann.get("boundingPoly", {}).get("vertices", [])
            if norm_verts and any(v.get("x") is not None for v in norm_verts):
                xs = [int(round(v.get("x", 0.0) * w)) for v in norm_verts]
                ys = [int(round(v.get("y", 0.0) * h)) for v in norm_verts]
            elif verts:
                xs = [int(round(v.get("x", 0) * scale_x)) for v in verts]
                ys = [int(round(v.get("y", 0) * scale_y)) for v in verts]
            else:
                continue
            x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
            cy = (y1 + y2) // 2
            word_obj = {"text": txt, "bbox": [x1, y1, x2, y2], "cy": cy}
            all_words.append(word_obj)

            is_date = (
                any(k in txt.lower() for k in date_keywords) or
                any(p.match(txt) for p in typo_patterns) or
                (any(c.isdigit() for c in txt) and (":" in txt or "-" in txt or "/" in txt))
            )
            # Must be in left/watermark zone (x < 60% of width)
            if is_date and x1 < int(w * 0.60):
                date_words.append(word_obj)

        if not date_words:
            return None, "no_date_words"

        # Anchor finding: year (2024/2025/2026) or month
        anchor = None
        for dw in date_words:
            t = dw["text"].lower()
            if any(y in t for y in ["2024", "2025", "2026"]):
                anchor = dw
                break
        if not anchor:
            for dw in date_words:
                t = dw["text"].lower()
                if any(m in t for m in ["jan", "feb", "mar", "apr", "mei", "may", "jun", "jul", "agu", "aug", "sep", "okt", "oct", "nov", "des", "dec"]):
                    anchor = dw
                    break
        if not anchor:
            anchor = date_words[0]

        anchor_cy = anchor["cy"]
        # Spatial line sweep: include ALL words on the same horizontal line in watermark zone
        same_line = []
        for wobj in all_words:
            if abs(wobj["cy"] - anchor_cy) <= 8 and wobj["bbox"][0] < int(w * 0.60) and wobj["text"].lower() not in ["timemark", "camera", "gps"]:
                same_line.append(wobj["bbox"])

        if not same_line:
            same_line = [anchor["bbox"]]

        min_x = min(b[0] for b in same_line)
        min_y = min(b[1] for b in same_line)
        max_x = max(b[2] for b in same_line)
        max_y = max(b[3] for b in same_line)

        # Vision bbox uses OCR coordinates directly; no HSV guide alignment.

        box_h = max(16, int(h * BOX_HEIGHT_RATIO))
        old_w = (max_x - min_x) + 6
        y_center = (min_y + max_y) // 2
        y1 = max(0, y_center - box_h // 2)
        y2 = min(h, y1 + box_h)
        x1 = max(0, min_x - 3)
        x2 = min(w, x1 + old_w)
        box = (x1, y1, x2, y2)

        _GV_CACHE[rel_key] = list(box)
        if short_key:
            _GV_CACHE[short_key] = list(box)
        save_google_vision_cache()
        return box, "stage_google_vision"

    except Exception as e:
        return None, f"exception_{e}"


# Global detector tracker for pause/resume fallback

# ponytail: PaddleOCR worker bridge calling Python 3.11
PADDLE_PY = r"C:\Users\dikarm\AppData\Local\Programs\Python\Python311\python.exe"
PADDLE_WORKER = str(Path(__file__).parent / "paddle_worker.py")
_PADDLE_CACHE = {}
_IN_PROCESS_OCR_FN = None

def register_in_process_ocr(fn):
    global _IN_PROCESS_OCR_FN
    _IN_PROCESS_OCR_FN = fn


# ─── HTTP keep-alive ke resident daemon ───
DAEMON_HOST = "127.0.0.1"


def _configured_daemon_port():
    """Env dari desktop = port per-worker. 0 = nonaktif; tanpa env = default CLI."""
    raw = os.environ.get("SINTELIS_RESIDENT_PORT")
    if raw is None or raw == "":
        return 58253
    try:
        value = int(raw)
    except ValueError:
        return 0
    return value if 0 <= value < 65536 else 0


DAEMON_PORT = _configured_daemon_port()
DAEMON_PROCESS_URL = f"http://{DAEMON_HOST}:{DAEMON_PORT}/process_image"
_DAEMON_TLS = threading.local()


def set_daemon_port(port):
    """Update port worker milik desktop. 0/None menonaktifkan tanpa jatuh ke 58253."""
    global DAEMON_PORT, DAEMON_PROCESS_URL
    DAEMON_PORT = int(port) if port and int(port) > 0 else 0
    DAEMON_PROCESS_URL = f"http://{DAEMON_HOST}:{DAEMON_PORT}/process_image"


def _daemon_enabled():
    return DAEMON_PORT > 0


def _daemon_conn():
    conn = getattr(_DAEMON_TLS, "conn", None)
    if conn is None or getattr(_DAEMON_TLS, "port", None) != DAEMON_PORT:
        if not _daemon_enabled():
            raise RuntimeError("resident daemon tidak aktif")
        conn = http.client.HTTPConnection(DAEMON_HOST, DAEMON_PORT, timeout=180)
        _DAEMON_TLS.conn = conn
        _DAEMON_TLS.port = DAEMON_PORT
    return conn


def _daemon_post(path: str, payload: dict, timeout: float = 180.0):
    """POST JSON lewat koneksi keep-alive per thread. Return (status, data)."""
    body = json.dumps(payload)
    headers = {"Content-Type": "application/json"}
    conn = _daemon_conn()
    try:
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})
    except Exception:
        # Keep-alive bisa basi setelah daemon restart -> buka koneksi baru sekali.
        try:
            conn.close()
        except Exception:
            pass
        if not _daemon_enabled():
            raise RuntimeError("resident daemon tidak aktif")
        conn = http.client.HTTPConnection(DAEMON_HOST, DAEMON_PORT, timeout=timeout)
        _DAEMON_TLS.conn = conn
        _DAEMON_TLS.port = DAEMON_PORT
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})


def _daemon_get(path: str, timeout: float = 5.0):
    conn = _daemon_conn()
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        if not _daemon_enabled():
            raise RuntimeError("resident daemon tidak aktif")
        conn = http.client.HTTPConnection(DAEMON_HOST, DAEMON_PORT, timeout=timeout)
        _DAEMON_TLS.conn = conn
        _DAEMON_TLS.port = DAEMON_PORT
        conn.request("GET", path)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})

def detect_timemark_via_paddle_ocr(image_path: Path, w: int, h: int, arr=None) -> tuple[tuple[int, int, int, int] | None, str, tuple[int, int, int, int] | None]:
    global _PADDLE_CACHE, _IN_PROCESS_OCR_FN
    # C2: cache harus ikut berubah saat foto ditimpa/diedit (mtime_ns + ukuran).
    try:
        st = image_path.stat()
        k = (str(image_path), st.st_mtime_ns, st.st_size)
    except OSError:
        k = (str(image_path), -1, -1)
    if k in _PADDLE_CACHE:
        return _PADDLE_CACHE[k]

    # Jalur Ultra Cepat 1 (Direct In-Memory ~0.14s): Jika dipanggil langsung di dalam resident service
    if _IN_PROCESS_OCR_FN is not None:
        try:
            # Kirim array in-memory bila ada -> tidak perlu decode JPEG dua kali.
            res = _IN_PROCESS_OCR_FN(str(image_path), arr)
            if res.get("ok") and res.get("box"):
                box = tuple(res["box"])
                full_box = tuple(res["full_box"]) if res.get("full_box") else box
                _PADDLE_CACHE[k] = (box, "stage_paddle_ocr", full_box)
                return box, "stage_paddle_ocr", full_box
            else:
                _PADDLE_CACHE[k] = (None, "stage_fallback", None)
                return None, "stage_fallback", None
        except Exception:
            _PADDLE_CACHE[k] = (None, "stage_fallback", None)
            return None, "stage_fallback", None

    # Jalur Cepat 2 (HTTP Daemon ~0.14s): keep-alive + retry singkat saat warming_up
    try:
        deadline = time.time() + 5.0
        while True:
            status, data = _daemon_post("/ocr", {"image_path": str(image_path), "w": w, "h": h})
            if status == 200 and isinstance(data, dict):
                if data.get("ok") and data.get("box"):
                    box = tuple(data["box"])
                    full_box = tuple(data["full_box"]) if data.get("full_box") else box
                    _PADDLE_CACHE[k] = (box, "stage_paddle_ocr", full_box)
                    return box, "stage_paddle_ocr", full_box
                # Daemon hidup & merespons valid bahwa tanggal tidak ditemukan -> jangan spawn subproses!
                _PADDLE_CACHE[k] = (None, "stage_fallback", None)
                return None, "stage_fallback", None
            if status == 503 and time.time() < deadline:
                time.sleep(0.5)
                continue
            break
    except Exception:
        pass

    # Fallback jika daemon belum menyala: Jalankan subproses mandiri
    if not os.path.exists(PADDLE_PY) or not os.path.exists(PADDLE_WORKER):
        return None, "stage_paddle_not_found", None
    try:
        env = os.environ.copy()
        env["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
        proc = subprocess.run([PADDLE_PY, PADDLE_WORKER, str(image_path)], capture_output=True, text=True, timeout=40, env=env)
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout.strip())
            if data.get("ok") and data.get("box"):
                box = tuple(data["box"])
                full_box = tuple(data["full_box"]) if data.get("full_box") else box
                _PADDLE_CACHE[k] = (box, "stage_paddle_ocr", full_box)
                return box, "stage_paddle_ocr", full_box
            if isinstance(data, dict) and data.get("error") == "date_not_found":
                _PADDLE_CACHE[k] = (None, "stage_fallback", None)
                return None, "stage_fallback", None
    except Exception:
        pass
    return None, "stage_paddle_not_found", None

CURRENT_DETECTOR = "paddle_ocr"

# ─── Resident Daemon (backend sesuai bukti sesi, bukan klaim GPU) ───
_DAEMON_DISABLED = False
_DAEMON_STATS = {"ok": 0, "fallback": 0}


def _daemon_process(image_path: Path, output_path: Path, timemark_text: str, y_override, x_override, consensus_gy1, is_collage, detector: str, ignore_manual: bool, erase_behind_box: bool = False, precomputed_box=None, precomputed_stage=None, precomputed_full_box=None, bake_stamp: bool = False, archive: bool = False) -> str | None:
    """Proses 1 foto lewat worker milik desktop. None = jalan lokal."""
    global _DAEMON_DISABLED
    if _DAEMON_DISABLED or not _daemon_enabled():
        return None
    if detector == "google_vision":
        return None  # menunggu prompt stdin kuota — tidak bisa di daemon
    payload = {
        "image_path": str(image_path),
        "output_path": str(output_path),
        "timemark_text": timemark_text,
        "y_override": y_override,
        "x_override": x_override,
        "detector": detector,
        "ignore_manual": bool(ignore_manual),
        "consensus_gy1": consensus_gy1,
        "is_collage": bool(is_collage),
        "erase_behind_box": bool(erase_behind_box),
        "bake_stamp": bool(bake_stamp),
    }
    # Fase 2: box hasil Fase 1 dikirim agar LaMa tidak memicu OCR ulang.
    # precomputed_stage="stage_fallback" (tanpa box) = Fase 1 sudah memastikan
    # tanggal tidak terbaca; Fase 2 tidak perlu mengulang OCR.
    if precomputed_box is not None or precomputed_stage == "stage_fallback":
        payload["precomputed_box"] = list(precomputed_box) if precomputed_box is not None else None
        payload["precomputed_stage"] = precomputed_stage or "stage_paddle_ocr"
        if precomputed_full_box is not None:
            payload["precomputed_full_box"] = list(precomputed_full_box)
    # Retry singkat: daemon bisa belum siap (warming_up) atau baru restart.
    deadline = time.time() + 6.0
    while True:
        try:
            endpoint = "/process_archive_image" if archive else "/process_image"
            status, res = _daemon_post(endpoint, payload, timeout=180.0)
        except Exception as e:
            if time.time() < deadline:
                time.sleep(0.5)
                continue
            print(f"  │   ├── ⚠️ [Daemon] tidak tersedia ({type(e).__name__}), sisanya diproses lokal", flush=True)
            _DAEMON_DISABLED = True
            _DAEMON_STATS["fallback"] += 1
            return None
        if status == 503 and res.get("error") == "warming_up" and time.time() < deadline:
            time.sleep(0.5)
            continue
        break
    if res.get("ok") and res.get("stage"):
        _DAEMON_STATS["ok"] += 1
        return res["stage"]
    print(f"  │   ├── ⚠️ [Daemon] gagal: {res.get('error')}", flush=True)
    _DAEMON_STATS["fallback"] += 1
    return None


# ─── Fase 1 / Fase 2 shared helpers (single source of truth) ───
def _resolve_cropped_temp_path(image_path: Path) -> Path:
    """Kembalikan path foto hasil crop Step 1.5 (03_photos_cropped_temp) bila ada.

    `process_image()` dan Fase 1 wajib memakai resolusi yang SAMA, kalau tidak
    OCR Fase 1 membaca dimensi foto asli sementara LaMa Fase 2 memakai foto
    crop — box jadi meleset pada foto kolase.
    """
    try:
        image_path = Path(image_path)
        if "03_photos_export" in str(image_path) or "03_export_foto" in str(image_path):
            parts = Path(image_path).parts
            folder_name = "03_photos_export" if "03_photos_export" in parts else (
                "03_export_foto" if "03_export_foto" in parts else None)
            if folder_name:
                idx = parts.index(folder_name)
                rel_p = Path(*parts[idx + 1:])
                root_dir = Path(*parts[:idx]) if idx > 0 else Path(".")
                cand_temp = root_dir / "03_photos_cropped_temp" / rel_p
                if not cand_temp.exists():
                    cand_temp = Path("03_photos_cropped_temp") / rel_p
                if cand_temp.exists():
                    return cand_temp
    except Exception:
        pass
    return Path(image_path)


def _snap_ocr_left_margin(p_box, w: int):
    """Snap tepi kiri box OCR ke margin standar (std_x1) agar nama hari tidak ganda.

    Dipakai jalur 1-fase (`process_image`) DAN Fase 1 agar hasil OCR GPU
    identik dengan alur lama.
    """
    if p_box is None or w <= 0:
        return p_box
    try:
        std_x1 = max(4, int(w * 0.047))
        px1, py1, px2, py2 = p_box
        if px1 > std_x1 and px1 < int(w * 0.35):
            return (std_x1, py1, max(px2, std_x1 + int(w * BOX_WIDTH_RATIO)), py2)
        return tuple(p_box)
    except Exception:
        return p_box


# ─── Process Single Image ───
def process_image(image_path: Path, output_path: Path, timemark_text: str, y_override: int | None = None, x_override: int | None = None, schedule_lookup=None, asset_key=None, consensus_gy1: int | None = None, is_collage: bool = False, detector: str = "paddle_ocr", ignore_manual: bool = False, erase_behind_box: bool = False, precomputed_box=None, precomputed_stage=None, precomputed_full_box=None, bake_stamp: bool = False, archive: bool = False) -> str:
    global CURRENT_DETECTOR
    image_path = Path(image_path)
    output_path = Path(output_path)
    actual_input_path = image_path if archive else _resolve_cropped_temp_path(image_path)
    clean_stem = output_path.name if archive and output_path.suffix.lower() != ".jpg" else output_path.stem
    clean_path = output_path.with_name(f"{clean_stem}.clean.jpg")

    img_orig = Image.open(actual_input_path).convert("RGB")
    w, h = img_orig.size
    arr_orig = np.array(img_orig)

    # ── JALUR EKSKLUSIF: Hapus Objek di Belakang Posisi Tanggal (--erase-behind-box) ──
    if erase_behind_box:
        # Hitung ukuran bounding box teks pas persis sesuai teks timemark baru
        font_sz = date_font_size(w)
        fnt = get_font(font_sz)
        dm = ImageDraw.Draw(Image.new("L", (1, 1)))
        f_stroke = 1 if font_sz >= 28 else 0
        t_bbox = dm.textbbox((0, 0), timemark_text, font=fnt, stroke_width=f_stroke)
        tw = t_bbox[2] - t_bbox[0]
        pad_x = max(4, int(w * 0.010))
        calc_box_w = max(tw + (2 * pad_x), int(w * BOX_WIDTH_RATIO))
        calc_box_h = max(10, int(h * BOX_HEIGHT_RATIO))

        raw_y = 220 if y_override is None else y_override
        raw_x = 14 if x_override is None else x_override

        ey1 = int(round((raw_y / 300.0) * h)) if raw_y <= 300 else int(raw_y)
        ex1 = int(round((raw_x / 300.0) * w)) if raw_x <= 300 else int(raw_x)

        ey1 = max(0, min(h - calc_box_h, ey1))
        ex1 = max(0, min(w - calc_box_w, ex1))
        ey2 = min(h, ey1 + calc_box_h)
        ex2 = min(w, ex1 + calc_box_w)
        block_box = (ex1, ey1, ex2, ey2)

        # Inpaint dengan LaMa (fallback diffuse_fill dengan masking 2D yang benar bila LaMa gagal)
        arr_clean = lama_inpaint(arr_orig, block_box)
        if arr_clean is None:
            try:
                crop = arr_orig[ey1:ey2, ex1:ex2]
                mask2d = np.ones((ey2 - ey1, ex2 - ex1), dtype=bool)
                arr_clean = arr_orig.copy()
                arr_clean[ey1:ey2, ex1:ex2] = diffuse_fill(crop, mask2d, steps=60)
            except Exception as e_diff:
                print(f"  │   ├── [WARN] Fallback diffuse_fill gagal: {e_diff}", flush=True)
                arr_clean = arr_orig.copy()

        # Lindungi foto hasil lintas proses (pipeline, batch-date dan pekerjaan lain).
        with file_guard.claim_many([clean_path, output_path]) as allowed:
            if not allowed:
                print(f"  │   ├── [SKIP] Berkas sedang dipakai pekerjaan lain: {output_path.name}", flush=True)
                return "stage_file_busy"
            clean_path.parent.mkdir(parents=True, exist_ok=True)
            img_clean = Image.fromarray(arr_clean)
            img_clean.save(clean_path, quality=95, subsampling=0)

            # Virtual Layer: jangan membakar teks ke output kecuali bake_stamp=True (Editor Tanggal Per Foto).
            output_path.parent.mkdir(parents=True, exist_ok=True)
            if bake_stamp and timemark_text:
                img_baked = draw_textbox(img_clean, (ex1, ey1, ex2, ey2), timemark_text, no_bg=True)
                img_baked.save(output_path, quality=95, subsampling=0)
            elif archive and output_path.suffix.lower() == ".png":
                img_clean.save(output_path)
            elif clean_path != output_path:
                shutil.copy2(clean_path, output_path)
            else:
                img_clean.save(output_path, quality=95, subsampling=0)

        unedit_f = output_path.with_suffix(output_path.suffix + ".unedited")
        if unedit_f.exists():
            try:
                unedit_f.unlink()
            except Exception:
                pass

        try:
            meta_path = output_path.parent / "meta.json"
            folder_meta = {}
            if meta_path.exists():
                try:
                    with open(meta_path, "r", encoding="utf-8") as mf:
                        folder_meta = json.load(mf)
                except Exception:
                    folder_meta = {}
            pname = output_path.name
            if pname not in folder_meta:
                folder_meta[pname] = {}
            folder_meta[pname]["stage"] = "stage_manual_override"
            folder_meta[pname]["ocrFailed"] = False
            folder_meta[pname]["needCorrection"] = False
            folder_meta[pname]["manualEdit"] = True
            folder_meta[pname]["baked"] = bool(bake_stamp and timemark_text)
            folder_meta[pname]["detector"] = "lama_ai"
            folder_meta[pname]["dateText"] = timemark_text
            folder_meta[pname]["updatedAt"] = datetime.now().isoformat()
            folder_meta[pname]["xPos"] = int(round((ex1 / float(w)) * 300.0))
            folder_meta[pname]["yPos"] = int(round((ey1 / float(h)) * 300.0))
            with open(meta_path, "w", encoding="utf-8") as mf:
                json.dump(folder_meta, mf, indent=2, ensure_ascii=False)
        except Exception:
            pass

        return "stage_manual_override"

    eff_detector = detector or CURRENT_DETECTOR
    # meta.json lama masih membawa "guide"; detector itu sudah dibuang, jadi jatuhkan ke paddle_ocr.
    if eff_detector not in ("paddle_ocr", "lama_ai", "google_vision", "timpa_tanggal"):
        eff_detector = "paddle_ocr"
    ocr_failed = False
    # W1/W3/W4: status residu dan box hapus final dipakai lintas-blok (meta + label)
    residue_need_correction = False
    final_erase_box = None
    full_watermark_box = None

    # Prioritas 1: Override manual (dari UI / parameter CLI) -> Bypass semua deteksi
    if y_override is not None:
        box_w = max(20, int(w * BOX_WIDTH_RATIO))
        box_h = max(10, int(h * BOX_HEIGHT_RATIO))
        if y_override <= 300:
            y1 = int((y_override / 300.0) * h)
        else:
            y1 = y_override

        if x_override is not None:
            if x_override <= 300:
                x1 = int((x_override / 300.0) * w)
            else:
                x1 = x_override
        else:
            x1 = int(w * 0.047)

        y1 = max(0, min(h - box_h, y1))
        x1 = max(0, min(w - box_w, x1))
        x2 = min(w, x1 + box_w)
        y2 = min(h, y1 + box_h)
        box = (x1, y1, x2, y2)
        stage = "stage_0_override"
        initial_box, initial_stage = box, stage
        # Simpan/perbarui koordinat manual ke .txt di folder sumber agar menjadi stok foto permanen
        if not archive:
            _write_yolo_label(image_path, (w, h), box)
            if actual_input_path != image_path:
                _write_yolo_label(actual_input_path, (w, h), box)

    # Prioritas 2: Deteksi otomatis (Google Vision / PaddleOCR)
    else:
        if precomputed_box is not None or precomputed_stage == "stage_fallback":
            # Fase 2 eksekusi 2-fase: box sudah final dari Fase 1 (OCR GPU).
            # Deteksi dilewati sepenuhnya; stage asli dipertahankan agar meta.json
            # tidak menyamar sebagai stage_0_override.
            if precomputed_box is not None:
                # Idempoten: bila Fase 1 sudah snap, px1 == std_x1 sehingga tidak berubah.
                initial_box = _snap_ocr_left_margin(tuple(int(v) for v in precomputed_box), w)
                initial_stage = precomputed_stage or "stage_paddle_ocr"
            else:
                initial_box = None
                initial_stage = "stage_fallback"
            if precomputed_full_box is not None:
                full_watermark_box = tuple(int(v) for v in precomputed_full_box)
            if initial_stage.startswith("stage_fallback"):
                ocr_failed = True
        elif True:
            full_watermark_box = None
            if eff_detector in ("paddle_ocr", "lama_ai", "timpa_tanggal"):
                p_box, p_stage, p_full = detect_timemark_via_paddle_ocr(actual_input_path, w, h, arr_orig)
                if p_box is not None:
                    # Snapping px1 to standard margin prevents duplicate day name
                    p_box = _snap_ocr_left_margin(p_box, w)
                    initial_box = p_box
                    initial_stage = p_stage
                    if p_full is not None:
                        full_watermark_box = p_full
                else:
                    # OCR gagal → konsensus saudara HANYA dari data tervalidasi (03/04).
                    # Tidak ada asumsi urutan 0 → 100 → 50.
                    sibling_box = None if archive else _find_valid_sibling_box(
                        image_path, actual_input_path, output_path, w, h)
                    if sibling_box is not None:
                        initial_box, initial_stage = sibling_box, "stage_consensus_sibling"
                        ocr_failed = False
                    else:
                        initial_box, initial_stage = None, "stage_fallback"
                        ocr_failed = True
            elif eff_detector == "google_vision":
                gv_box, gv_stage = detect_timemark_via_google_vision(actual_input_path, w, h, arr_orig=arr_orig, is_collage=is_collage)
                if gv_box is not None:
                    initial_box = gv_box
                    initial_stage = gv_stage
                elif gv_stage == "quota_exceeded":
                    print(json.dumps({
                        "type": "quota_exceeded",
                        "message": "Kuota Google Cloud Vision telah habis atau penagihan dinonaktifkan."
                    }), flush=True)
                    action = "continue_ocr"
                    if sys.stdin.isatty():
                        ans = input("\n[PAUSE] Kuota Google Vision habis. Lanjutkan dengan PaddleOCR? [Y/n]: ").strip().lower()
                        action = "stop" if ans == "n" else "continue_ocr"
                    else:
                        line = sys.stdin.readline().strip()
                        if line:
                            action = line
                    if action == "continue_ocr":
                        print("  │   ├── ⚠️ [FALLBACK] Beralih ke PaddleOCR", flush=True)
                        CURRENT_DETECTOR = "paddle_ocr"
                        p_box, p_stage, _ = detect_timemark_via_paddle_ocr(actual_input_path, w, h, arr_orig)
                        if p_box is not None:
                            initial_box, initial_stage = p_box, p_stage
                        else:
                            initial_box, initial_stage = None, "stage_fallback"
                            ocr_failed = True
                    else:
                        print("  │   ├── 🛑 [STOP] Proses dihentikan pengguna karena kuota Google Vision habis.", flush=True)
                        sys.exit(42)
                else:
                    # Cek konsensus koordinat saudara yang benar-benar valid (03/04).
                    sibling_box = None if archive else _find_valid_sibling_box(
                        image_path, actual_input_path, output_path, w, h)
                    if sibling_box is not None:
                        initial_box = sibling_box
                        initial_stage = "stage_consensus_sibling"
                    else:
                        p_box, p_stage, _ = detect_timemark_via_paddle_ocr(actual_input_path, w, h, arr_orig)
                        initial_box, initial_stage = (p_box, p_stage) if p_box is not None else (None, "stage_fallback")
                        ocr_failed = p_box is None
            else:
                p_box, p_stage, _ = detect_timemark_via_paddle_ocr(actual_input_path, w, h)
                initial_box, initial_stage = (p_box, p_stage) if p_box is not None else (None, "stage_fallback")
                ocr_failed = p_box is None

        box, stage = initial_box, initial_stage
        # Simpan hasil deteksi ke 0.txt / 50.txt / 100.txt hanya untuk deteksi langsung
        # atau manual override. stage_consensus_sibling dilarang menulis .txt palsu (C3).
        if not archive and stage not in ("stage_fallback", "stage_consensus_sibling") and box is not None:
            _write_yolo_label(image_path, (w, h), box)

    detector_meta = {
        "stage": initial_stage,
        "textboxBox": list(initial_box) if initial_box else None,
        "imageSize": [w, h],
        "detectedAt": datetime.now().isoformat(timespec="seconds")
    }

    # ── Fallback: no date detected → copy as-is, no edit (only for non-cropped photos) ──
    if stage == "stage_fallback" and (ocr_failed or (not is_collage and actual_input_path == image_path)):
        flag_path = output_path.with_suffix(output_path.suffix + ".unedited")
        if archive and output_path.is_file() and not flag_path.exists():
            return "stage_fallback_skipped"  # Pertahankan hasil edit sebelumnya saat OCR ulang gagal.
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(actual_input_path, output_path)
        if y_override is not None or x_override is not None:
            output_path.with_suffix(output_path.suffix + ".detector.json").write_text(json.dumps(detector_meta), encoding="utf-8")
        # Flag file: per-photo marker for merge step
        flag_path.write_text("")
        try:
            meta_path = output_path.parent / "meta.json"
            folder_meta = {}
            if meta_path.exists():
                try:
                    with open(meta_path, "r", encoding="utf-8") as mf:
                        folder_meta = json.load(mf)
                except Exception:
                    folder_meta = {}
            pname = output_path.name
            if pname not in folder_meta:
                folder_meta[pname] = {}
            folder_meta[pname]["stage"] = "stage_fallback_skipped"
            # B1: semua foto yang gagal OCR wajib konsisten ocrFailed=True, termasuk
            # google_vision / timpa_tanggal. Jangan biarkan detector menentukan status.
            folder_meta[pname]["ocrFailed"] = bool(
                ocr_failed or eff_detector in ("paddle_ocr", "lama_ai", "timpa_tanggal", "google_vision"))
            # .clean.jpg usang jangan sampai disangka clean base yang valid.
            try:
                stale_clean = clean_path if archive else output_path.parent / (pname.replace(".jpg", "") + ".clean.jpg")
                if stale_clean.is_file():
                    stale_clean.unlink()
            except Exception:
                pass
            folder_meta[pname]["detector"] = eff_detector if eff_detector in ("paddle_ocr", "lama_ai", "google_vision", "timpa_tanggal") else "paddle_ocr"
            if archive:
                folder_meta[pname]["baked"] = False
            folder_meta[pname]["dateText"] = timemark_text
            folder_meta[pname]["updatedAt"] = datetime.now().isoformat()
            folder_meta[pname]["xPos"] = 14
            folder_meta[pname]["yPos"] = 220
            if not folder_meta[pname].get("manualEdit", False):
                folder_meta[pname]["needCorrection"] = True
            with open(meta_path, "w", encoding="utf-8") as mf:
                json.dump(folder_meta, mf, indent=2, ensure_ascii=False)
        except Exception:
            pass
        return "stage_fallback_skipped"

    x1, y1, x2, y2 = box

    # Calculate exact text width to fit textbox and avoid over-blurring
    font_size = date_font_size(w)
    font = get_font(font_size)
    dummy = ImageDraw.Draw(Image.new("L", (1, 1)))
    fit_stroke = 1 if font_size >= 28 else 0
    bbox = dummy.textbbox((0, 0), timemark_text, font=font, stroke_width=fit_stroke)
    tw = bbox[2] - bbox[0]
    pad_x = max(4, int(w * 0.010))
    fit_w = tw + (2 * pad_x)

    # Tighten box to fit text exactly (while ensuring old detected text is covered if wider).
    # `stage_0_override` ikut: box dari UI/Galeri juga harus jadi mask penuh, kalau tidak
    # LaMa hanya menghapus selebar teks baru dan sisa tanggal lama tetap terlihat.
    old_w = 0
    if stage in ("stage_google_vision", "stage_paddle_ocr", "stage_0_override"):
        if x2 > x1 and not _box_exceeds_guard((x1, y1, x2, y2), w, h):
            old_w = x2 - x1
    box_w = max(fit_w, old_w)
    x2 = min(w, x1 + box_w)
    box = (x1, y1, x2, y2)

    if not archive and not clean_path.exists() and image_path is not None:
        cand_c = image_path.with_name(f"{image_path.stem}.clean.jpg")
        if cand_c.exists():
            clean_path = cand_c
    is_lama_mode = (eff_detector in ("paddle_ocr", "lama_ai") or detector in ("paddle_ocr", "lama_ai"))

    if is_lama_mode:
        # ARSITEKTUR CLEAN BASE: Jika foto sudah pernah dibersihkan LaMa, gunakan langsung tanpa inpaint ulang
        arr_work = None
        if y_override is not None and clean_path.exists() and not ignore_manual:
            if clean_base_is_valid(clean_path, actual_input_path, w, h):
                try:
                    img_clean = Image.open(clean_path).convert("RGB")
                    arr_work = np.array(img_clean)
                except Exception:
                    arr_work = None
            else:
                # Clean base cacat (kode lama / dimensi beda) -> buang agar tidak dipakai selamanya
                try:
                    clean_path.unlink()
                except Exception:
                    pass

        if arr_work is None:
            # Foto belum memiliki clean base: jalankan LaMa inpainting pada area watermark lama.
            # Mask HANYA baris tanggal. full_watermark_box sengaja tidak dipakai:
            # ponytail: blok lengkap (alamat/koordinat/Kode Foto) baru boleh dihapus setelah ada
            # penstempel ulang blok tersebut, kalau tidak datanya hilang permanen.
            old_box = None
            if box is not None:
                old_box = box
            else:
                p_box, _, _p_full = detect_timemark_via_paddle_ocr(actual_input_path, w, h, arr_orig)
                old_box = p_box if p_box is not None else _standard_date_box(w, h)
                if _p_full is not None:
                    full_watermark_box = _p_full

            # W3: pakai ujung kanan blok penuh bila ada dan masih lolos guard satu baris.
            # Hanya x2 yang dipakai — tinggi box tidak diubah agar alamat tidak ikut hilang.
            if full_watermark_box is not None and old_box is not None:
                fx2 = int(full_watermark_box[2])
                if fx2 > old_box[2]:
                    extended = (old_box[0], old_box[1], min(w, fx2), old_box[3])
                    if not _box_exceeds_guard(extended, w, h):
                        print(f"  │   ├── [LaMa W3] x2 {old_box[2]} → {extended[2]} (full_box)", flush=True)
                        old_box = extended

            arr_clean = arr_orig.copy()
            if old_box and old_box[3] > old_box[1] and old_box[2] > old_box[0]:
                # Guard: area hapus tidak boleh melebar sampai menelan alamat/koordinat.
                if _box_exceeds_guard(old_box, w, h):
                    print(f"  │   ├── ⚠️ [LaMa Guard] box rejected {old_box}", flush=True)
                    old_box = _standard_date_box(w, h)
                ai_inp = lama_inpaint(arr_clean, old_box)
                fill_box = old_box

                # Acuan E:\ — tidak ada deteksi residu / retry mask glif. LaMa memakai
                # mask kotak solid; bila gagal, foto asli dibiarkan utuh (tanpa
                # diffuse_fill kotak penuh yang menghasilkan noda blur raksasa).
                if ai_inp is None:
                    if archive:
                        raise RuntimeError("LaMa gagal menghapus tanggal lama.")
                    print(f"  │   ├── ⚠️ [LaMa Gagal] fallback ke foto asli {fill_box}", flush=True)
                    residue_need_correction = True
                    if clean_path.exists():
                        try:
                            clean_path.unlink()
                        except Exception:
                            pass
                else:
                    arr_clean = ai_inp
                    # Simpan foto dasar bersih (clean base) hanya jika LaMa benar-benar sukses inpainting
                    try:
                        clean_path.parent.mkdir(parents=True, exist_ok=True)
                        Image.fromarray(arr_clean).save(clean_path, quality=95, subsampling=0)
                    except Exception:
                        if archive:
                            raise

                final_erase_box = fill_box
            arr_work = arr_clean

        img_erased = Image.fromarray(arr_work)
        # ARSITEKTUR TANGGAL KOSONG (Virtual Layer):
        # Default: hanya simpan clean base tanpa teks. Jika bake_stamp=True (Batch Date Editor),
        # tetap simpan .clean.jpg bersih lalu bakar teks baru langsung ke output_path.
        if bake_stamp and timemark_text:
            img_out = draw_textbox(img_erased, box, timemark_text, no_bg=True)
        else:
            img_out = img_erased
    elif eff_detector == "timpa_tanggal":
        # Timpa Tanggal: tanpa diffuse_fill; blur + pill hitam menutup teks lama.
        img_out = draw_textbox(Image.fromarray(arr_orig), box, timemark_text, no_bg=False)
    else:
        # Mode Non-LaMa (Google Vision / HSV): Pertahankan alur legacy
        arr_work = arr_orig.copy()
        if y_override is not None:
            std_y1 = int((220 / 300.0) * h)
            if abs(y1 - std_y1) > max(10, int(h * 0.02)):
                std_x1 = int(w * 0.047)
                std_box_w = int(w * BOX_WIDTH_RATIO)
                std_box_h = int(h * BOX_HEIGHT_RATIO)
                std_x2 = min(w, std_x1 + std_box_w)
                std_y2 = min(h, std_y1 + std_box_h)
                if std_y2 > std_y1 and std_x2 > std_x1:
                    old_crop = arr_work[std_y1:std_y2, std_x1:std_x2]
                    if old_crop.size > 0:
                        old_mask = np.ones((std_y2 - std_y1, std_x2 - std_x1), dtype=bool)
                        arr_work[std_y1:std_y2, std_x1:std_x2] = diffuse_fill(old_crop, old_mask, steps=60)

        if y2 > y1 and x2 > x1:
            crop = arr_work[y1:y2, x1:x2]
            mask_img = np.ones((y2 - y1, x2 - x1), dtype=bool)
            arr_work[y1:y2, x1:x2] = diffuse_fill(crop, mask_img, steps=60)

        img_erased = Image.fromarray(arr_work)
        img_out = draw_textbox(img_erased, box, timemark_text, no_bg=False)

    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if eff_detector in ("paddle_ocr", "lama_ai") and not bake_stamp and clean_path.exists() and clean_path != output_path:
        # Virtual Layer: output = clean base yang sama. copy2 menghindari encode JPEG kedua.
        if archive and output_path.suffix.lower() == ".png":
            with Image.open(clean_path) as clean_image:
                clean_image.save(output_path)
        else:
            shutil.copy2(clean_path, output_path)
    else:
        img_out.save(output_path, quality=95, subsampling=0)
    unedited_flag = output_path.with_suffix(output_path.suffix + ".unedited")
    if unedited_flag.exists():
        unedited_flag.unlink()
    if y_override is not None or x_override is not None:
        output_path.with_suffix(output_path.suffix + ".detector.json").write_text(json.dumps(detector_meta), encoding="utf-8")

    # Update meta.json with accurate coordinates and needCorrection flag
    try:
        meta_path = output_path.parent / "meta.json"
        folder_meta = {}
        if meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as mf:
                    folder_meta = json.load(mf)
            except Exception:
                folder_meta = {}
        pname = output_path.name
        if pname not in folder_meta:
            folder_meta[pname] = {}
        folder_meta[pname]["stage"] = stage
        folder_meta[pname]["ocrFailed"] = False
        folder_meta[pname]["detector"] = eff_detector if eff_detector in ("paddle_ocr", "lama_ai", "google_vision", "timpa_tanggal") else ("paddle_ocr" if stage == "stage_paddle_ocr" else "google_vision")
        folder_meta[pname]["dateText"] = timemark_text
        if archive:
            folder_meta[pname]["baked"] = bool(bake_stamp or eff_detector not in ("paddle_ocr", "lama_ai") or not clean_path.exists())
        folder_meta[pname]["updatedAt"] = datetime.now().isoformat()
        norm_x = int(round((box[0] / float(w)) * 300)) if w > 0 else box[0]
        norm_y = int(round((box[1] / float(h)) * 300)) if h > 0 else box[1]
        folder_meta[pname]["xPos"] = norm_x
        folder_meta[pname]["yPos"] = norm_y

        is_manual = False if ignore_manual else (folder_meta[pname].get("manualEdit", False) or (y_override is not None))
        if y_override is not None and not ignore_manual:
            folder_meta[pname]["manualEdit"] = True
            is_manual = True
        elif ignore_manual:
            folder_meta[pname]["manualEdit"] = False

        is_need_corr = residue_need_correction  # W1: residu/inpainting gagal selalu butuh koreksi
        if not is_manual:
            if stage in ("stage_1c_guide_consensus", "stage_fallback", "stage_fallback_skipped"):
                is_need_corr = True
            elif stage == "stage_google_vision" and (norm_x > 25 and (box[2] - box[0]) < 55):
                is_need_corr = True
        folder_meta[pname]["needCorrection"] = is_need_corr

        # W4: label salah jangan diwariskan. Saat W1 gagal (residu), box asli di N.txt
        # menunjuk baris alamat, bukan tanggal. Tulis ulang dengan box hapus final
        # (sudah dilebarkan ke atas oleh retry) supaya consensus run berikutnya
        # mengambil y-guide yang benar dan LaMa bebas pada percobaan pertama.
        if not archive and residue_need_correction and final_erase_box is not None:
            try:
                _write_yolo_label(image_path, (w, h), final_erase_box)
                if actual_input_path != image_path:
                    _write_yolo_label(actual_input_path, (w, h), final_erase_box)
                print(f"  │   ├── [W4] label diperbarui -> {final_erase_box}", flush=True)
            except Exception as e:
                print(f"  │   ├── ⚠️ [W4] gagal perbarui label: {e}", flush=True)

        with open(meta_path, "w", encoding="utf-8") as mf:
            json.dump(folder_meta, mf, indent=2, ensure_ascii=False)
    except Exception:
        if archive:
            raise

    return stage


def _collect_folder_consensus(input_dir: Path, all_jpgs: list[Path]) -> dict[tuple[str, str, str], int]:
    import time
    from collections import defaultdict
    folder_guides = defaultdict(list)
    folder_sources = defaultdict(set)

    total = len(all_jpgs)
    t0 = time.perf_counter()
    print(f"[Consensus] Mulai: {total} foto (label dulu, OCR cadangan).", flush=True)

    for i, src in enumerate(all_jpgs, 1):
        rel = src.relative_to(input_dir)
        fkey = _folder_key_from_path(rel, input_dir)
        if not fkey:
            continue
        try:
            with Image.open(src) as img:
                w, h = img.size
            # V1: label saudara (0/50/100.txt) dibaca lebih dulu — tanpa spawn OCR 10,8 s.
            box = _read_yolo_label(src, w, h)
            if box:
                folder_guides[fkey].append(box[1])
                folder_sources[fkey].add("label")
            else:
                p_box, _p_stage, _p_full = detect_timemark_via_paddle_ocr(src, w, h)
                if p_box:
                    folder_guides[fkey].append(p_box[1])
                    folder_sources[fkey].add("ocr")
        except Exception:
            pass
        if i % 10 == 0 or i == total:
            print(f"[PROGRESS] {i}/{total} foto consensus ({time.perf_counter() - t0:.1f}s)", flush=True)

    consensus = {}
    for fkey, gy1s in folder_guides.items():
        if len(gy1s) >= 2:
            gy1s.sort()
            median = gy1s[len(gy1s) // 2]
            if all(abs(g - median) <= 10 for g in gy1s):
                consensus[fkey] = median
                kind = "label" if "ocr" not in folder_sources[fkey] else "ocr"
                print(f"[Consensus] {fkey[2]}: gy1={median} dari {kind} ({len(gy1s)} foto)", flush=True)
    print(f"[Consensus] Selesai: {len(consensus)} folder dari {total} foto, {time.perf_counter() - t0:.1f}s.", flush=True)
    return consensus


def main(override_args=None):
    if override_args is None:
        parser = argparse.ArgumentParser(description="Edit timemark on photos (Fixed-offset + Folder Consensus)")
        parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Input photos folder")
        parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Output photos folder")
        parser.add_argument("--date", type=str, help="Global date text (e.g. 'Sabtu, Apr 29 2026 08:00')")
        parser.add_argument("--schedule", type=Path, default=DEFAULT_SCHEDULE, help="schedule.json for per-photo timestamps")
        parser.add_argument("--y-override", type=int, help="Force Y position for textbox")
        parser.add_argument("--x-override", type=int, help="Force X position for textbox")
        parser.add_argument("--single-out", type=Path, help="Force specific single output file path")
        parser.add_argument("--clear-output", action="store_true", help="Clear output folder first")
        parser.add_argument("--tim-filter", type=int, help="Process only schedule entries for this Tim number")



        parser.add_argument("--detector", choices=["paddle_ocr", "lama_ai", "google_vision", "timpa_tanggal"], default="paddle_ocr", help="Detection method: paddle_ocr/lama_ai (default), google_vision, or timpa_tanggal")
        parser.add_argument("--no-time", action="store_true", help="Format watermark tanggal saja tanpa jam (HH:MM)")
        parser.add_argument("--ignore-manual", action="store_true", help="Abaikan koreksi manual sebelumnya dan deteksi ulang posisi via detektor")
        parser.add_argument("--exclude-file", type=Path, default=None, help="photo_selection.json: aset yang dikecualikan")
        parser.add_argument("--erase-behind-box", action="store_true", help="Hapus objek pas di belakang kotak posisi tanggal baru via LaMa AI")
        parser.add_argument("--skip-edited", action="store_true", help="Lewati foto yang sudah diedit Step 4 dan masih valid (tidak reset/OCR ulang)")
        parser.add_argument("--bake-stamp", action="store_true", help="Bakar langsung teks tanggal baru ke output JPG (mode Editor Tanggal Per Foto)")
        parser.add_argument("--only-scheduled", action="store_true", help="Hanya proses & reset aset yang terdaftar pada --schedule")
        parser.add_argument("--archive-manifest", type=Path, help="Daftar file relatif dan tanggal Editor Tanggal Per Foto")
        parser.add_argument("--cancel-file", type=Path, default=None, help="Batalkan aman di batas foto bila berkas ini muncul")
        parser.add_argument("--archive", action="store_true", help="Baca foto langsung tanpa mengubah label sumber")
        args = parser.parse_args()

        if not args.archive_manifest and not args.single_out and args.input.is_dir():
            from export_pdf_foto import discover_period_workspaces, split_export_base_and_subdir
            inp = args.input.resolve()
            export_base, _ = split_export_base_and_subdir(inp, "03_export_foto")
            has_direct_btp = any(d.is_dir() and d.name.upper().startswith("BTP") for d in inp.iterdir())
            sched_explicit = bool(args.schedule and args.schedule != DEFAULT_SCHEDULE and args.schedule.is_file())
            workspaces = [] if (has_direct_btp or sched_explicit) else discover_period_workspaces(export_base, "03_export_foto")
            if workspaces:
                print(f"[PERIODE] Terdeteksi {len(workspaces)} folder periode untuk Edit Timemark.", flush=True)
                for pref, m_root in workspaces:
                    m_in = m_root / "03_export_foto"
                    if not m_in.is_dir():
                        m_in = m_root / "03_photos_export"
                    print(f"\n── Periode: {pref} ──", flush=True)
                    sub_args = argparse.Namespace(**vars(args))
                    sub_args.input = m_in
                    sub_args.output = m_root / "04_photos_edited"
                    sub_args.schedule = m_root / "schedule.json"
                    main(override_args=sub_args)
                return
    else:
        args = override_args

    global CURRENT_DETECTOR
    CURRENT_DETECTOR = args.detector

    input_dir = args.input
    output_dir = args.output
    manifest_path = getattr(args, "archive_manifest", None)
    archive = bool(manifest_path or getattr(args, "archive", False))
    archive_dates = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path else None
    cancel_file = getattr(args, "cancel_file", None)

    def _cancel_requested() -> bool:
        try:
            return bool(cancel_file and Path(cancel_file).exists())
        except Exception:
            return False

    if not archive and args.clear_output and output_dir.exists():
        shutil.rmtree(output_dir, ignore_errors=True)

    schedule_lookup = None
    if not archive and args.schedule and args.schedule.exists():
        schedule_data = load_schedule(args.schedule)
        schedule_lookup = build_schedule_lookup(schedule_data, args.tim_filter, include_time=(not getattr(args, 'no_time', False)))

    date_text = args.date or ""  # empty if not provided; schedule_lookup handles dates
    _excluded = load_excluded(getattr(args, "exclude_file", None))
    if _excluded:
        print(f"[Seleksi] {len(_excluded)} aset dikecualikan", flush=True)

    if archive_dates is not None:
        all_jpgs = [input_dir / relative for relative in archive_dates]
    elif input_dir.is_file():
        all_jpgs = [input_dir]
    else:
        # *.clean.jpg adalah base virtual (bukan foto sumber) -> jangan diproses/direset.
        all_jpgs = [p for p in input_dir.rglob("*.jpg") if not p.name.lower().endswith(".clean.jpg")]

    # Reset per-aset di semua folder Tim_1..Tim_4 pada 04_photos_edited untuk aset yang diproses ulang.
    # --skip-edited: JANGAN reset, supaya foto yang sudah valid tidak dihapus.
    if not archive and not args.single_out and not args.clear_output and not getattr(args, "skip_edited", False) and input_dir.is_dir() and all_jpgs and output_dir.exists():
        _reset_asset_rels = set()
        for _jpg_p in all_jpgs:
            try:
                _rel_p = _jpg_p.relative_to(input_dir)
                _p_parts = _rel_p.parts
                if len(_p_parts) >= 4:
                    _akey = (_p_parts[-4], _p_parts[-3], normalize_schedule_identifier(_p_parts[-2]), _p_parts[-1])
                    _sel = (_p_parts[-4], _p_parts[-3], _p_parts[-2])
                elif len(_p_parts) == 3:
                    _akey = ("", _p_parts[0], normalize_schedule_identifier(_p_parts[1]), _p_parts[2])
                    _sel = ("", _p_parts[0], _p_parts[1])
                else:
                    continue
                # Filter period/tim & aset dikecualikan SEBELUM reset agar folder yang
                # tidak ikut diproses tidak terhapus sia-sia.
                if (args.tim_filter is not None or getattr(args, "only_scheduled", False)) and (not schedule_lookup or _akey not in schedule_lookup):
                    continue
                if _excluded and not is_selected(_excluded, _sel[0], _sel[1], _sel[2]):
                    continue
                if len(_p_parts) >= 4:
                    _reset_asset_rels.add(asset_output_dir(Path(""), _p_parts[-4], _p_parts[-3], _p_parts[-2]))
                elif len(_p_parts) == 3:
                    _reset_asset_rels.add(asset_output_dir(Path(""), "", _p_parts[0], _p_parts[1]))
            except Exception:
                pass
        _reset_targets = []
        for _asset_rel in _reset_asset_rels:
            for _tim_dir in ("Tim_1", "Tim_2", "Tim_3", "Tim_4", ""):
                _target_sub = (output_dir / _tim_dir / _asset_rel) if _tim_dir else (output_dir / _asset_rel)
                if _target_sub.exists():
                    _reset_targets.append(_target_sub)
        _reset_count = len(_reset_targets)
        if _reset_count:
            print(f"[Reset] Menghapus {_reset_count} folder aset lama…", flush=True)
        for _i, _target_sub in enumerate(_reset_targets, 1):
            shutil.rmtree(_target_sub, ignore_errors=True)
            if _i % 10 == 0 or _i == _reset_count:
                print(f"[PROGRESS] {_i}/{_reset_count} folder dihapus", flush=True)
        if _reset_count:
            print(f"[INFO] Reset {_reset_count} folder aset lama di 04_photos_edited (lintas Tim) sebelum rerun Step 4.", flush=True)

    cand_logs_dir = (input_dir.parent / "logs") if input_dir.is_dir() else Path("logs")
    logs_for_collages = cand_logs_dir if (cand_logs_dir / "cropped_collages.json").exists() else Path("logs")
    cropped_collages_set = load_cropped_collages_manifest(logs_dir=str(logs_for_collages))
    if cropped_collages_set:
        print(f"[INFO] Loaded collage manifest ({len(cropped_collages_set)} cropped collage photos registered)")
    # Konsensus batch dilewati: process_image & locate_date_box sudah memiliki sibling fallback otomatis on-the-fly
    folder_consensus = {}
    print(f"[INFO] Pra-pemindaian konsensus folder dilewati (on-the-fly sibling fallback aktif)")

    ok = 0
    failed = 0
    skipped = 0
    skipped_edited = 0
    stage_counts = {
        "stage_paddle_ocr": 0,
        "stage_consensus_sibling": 0,
        "stage_0_override": 0,
        "stage_1c_guide_original": 0,
        "stage_2_invert_guide": 0,
        "stage_3_custom1_hsv": 0,
        "stage_1c_guide_consensus": 0,
        "stage_ocr_old_date": 0,
        "stage_google_vision": 0,
        "stage_fallback": 0,
        "stage_fallback_skipped": 0
    }
    stage_details = []
    failed_files = []
    missing_dates = []
    unedited_files = []  # Track unedited photos for Excel
    tim_mapping = {}  # photo_rel_path -> tim_n

    current_asset_folder = None
    asset_folder_count = 0
    total_all_jpgs = len(all_jpgs)
    pending_jobs = []

    for idx_jpg, src in enumerate(all_jpgs, 1):
        if archive_dates is not None:
            rel = src.relative_to(input_dir)
            pending_jobs.append({
                "idx": idx_jpg, "src": src, "dst": output_dir / rel, "rel": rel,
                "timemark_text": archive_dates[rel.as_posix()], "photo": src.name,
                "btp": "", "category": "", "identifier": rel.parent.as_posix(),
                "y": None, "x": None, "consensus": None, "is_coll": False,
                "erase": False, "asset_key": None,
            })
            continue
        src_resolved = src.resolve()
        parts = src_resolved.parts
        if archive and args.single_out:
            rel = Path(src.name)
        elif "03_photos_export" in parts:
            idx = parts.index("03_photos_export")
            rel = Path(*parts[idx+1:])
        elif "03_export_foto" in parts:
            idx = parts.index("03_export_foto")
            rel = Path(*parts[idx+1:])
        elif "03_photos_cropped_temp" in parts:
            idx = parts.index("03_photos_cropped_temp")
            rel = Path(*parts[idx+1:])
        else:
            try:
                rel = src.relative_to(DEFAULT_INPUT)
            except ValueError:
                try:
                    rel = src.relative_to(DEFAULT_INPUT.resolve())
                except ValueError:
                    rel = src.relative_to(input_dir) if input_dir.is_dir() else Path(src.name)
        parts = rel.parts
        # Flat structure: [BTP/]category/identifier/photo.jpg
        first_seg = _normalize_btp_segment(parts[0]) if parts else ""
        btp_shift = 1 if first_seg.startswith("BTP") else 0
        if len(parts) < 3 + btp_shift:
            if args.single_out:
                # Fallback for single-out with manual date or custom path
                btp = "BTP BD" if (first_seg == "BTP BD" or "BTP BD" in str(src_resolved).upper()) else "BTP JAK"
                cand_cat = src_resolved.parent.parent.name if len(src_resolved.parts) >= 3 else "ASET"
                category = cand_cat if cand_cat.lower() not in ("03_export_foto", "04_photos_edited", "03_photos_cropped_temp", "tim_1", "tim_2", "tim_3", "tim_4") else "ASET"
                identifier = src_resolved.parent.name
                photo_name = src_resolved.name
                asset_key = (btp, category, identifier, photo_name)
            else:
                failed_files.append({
                    "file": str(rel),
                    "asset_type": "",
                    "detail": "",
                    "photo": "",
                    "reason": "invalid_asset_path; expected BTP/category/identifier/photo.jpg",
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                })
                continue
        else:
            btp = _btp_for_asset(parts, btp_shift)
            category = parts[0 + btp_shift]
            identifier = normalize_schedule_identifier(parts[1 + btp_shift])
            photo_name = parts[2 + btp_shift]
            asset_key = (btp, category, identifier, photo_name)
        if (args.tim_filter is not None or getattr(args, "only_scheduled", False)) and (not schedule_lookup or asset_key not in schedule_lookup):
            continue
        if _excluded and not is_selected(_excluded, btp, category, identifier):
            continue

        tim_n = 1
        if args.date:
            timemark_text = args.date
            dst_dir = output_dir / f"Tim_{tim_n}"
        elif schedule_lookup and asset_key:
            result = schedule_lookup.get(asset_key)
            if not result:
                base_ident = _strip_date_suffix(identifier)
                if base_ident != identifier:
                    result = schedule_lookup.get((btp, category, base_ident, photo_name))
            if result:
                timemark_text, tim_n = result
                dst_dir = output_dir / f"Tim_{tim_n}" / asset_output_dir(Path(""), btp, category, identifier)
            else:
                # Schedule exists but this photo not in it — jika tidak ada date_text eksplisit, lewati & catat
                if date_text:
                    timemark_text = date_text
                    dst_dir = output_dir / f"Tim_{tim_n}" / asset_output_dir(Path(""), btp, category, identifier)
                else:
                    print(f"  │   ├── ⚠️ [WARN] Dilewati ({rel.parent}): tidak ada jadwal & tanggal tidak ditemukan", flush=True)
                    missing_dates.append({"folder": str(rel.parent), "btp": btp, "category": category, "identifier": identifier, "reason": "not in schedule"})
                    skipped += 1
                    continue
        else:
            # No schedule — gunakan date_text dari argumen CLI jika ada
            if date_text:
                timemark_text = date_text
                dst_dir = output_dir / f"Tim_{tim_n}" / asset_output_dir(Path(""), btp, category, identifier)
            else:
                print(f"  │   ├── ⚠️ [WARN] Dilewati ({rel.parent}): tidak ada jadwal atau argumen --date", flush=True)
                missing_dates.append({"folder": str(rel.parent), "btp": btp, "category": category, "identifier": identifier, "reason": "no schedule or date"})
                skipped += 1
                continue
        if args.no_time and timemark_text:
            timemark_text = re.sub(r"\s+\d{2}:\d{2}$", "", timemark_text.strip())
        tim_mapping[str(rel)] = tim_n
        dst = args.single_out if args.single_out else (dst_dir / src.name)

        # ── --skip-edited: foto yang sudah valid tidak perlu di-reset/OCR/LaMa ulang ──
        if getattr(args, "skip_edited", False) and not args.single_out and dst.is_file():
            _skip_ok = not dst.with_suffix(dst.suffix + ".unedited").exists()
            if _skip_ok:
                _dmeta = _load_meta_json(dst.parent / "meta.json").get(dst.name, {}) or {}
                _dstage = str(_dmeta.get("stage", ""))
                _skip_ok = (
                    bool(_dmeta)
                    and not _dmeta.get("ocrFailed")
                    and not _dmeta.get("needCorrection")
                    and not _dstage.startswith(("stage_fallback", "stage_consensus_sibling"))
                )
                if _skip_ok and _dmeta.get("dateText", "") != timemark_text:
                    _skip_ok = False  # jadwal/tanggal berubah -> wajib proses ulang
                if _skip_ok and CURRENT_DETECTOR in ("paddle_ocr", "lama_ai"):
                    _skip_ok = (dst.parent / f"{dst.stem}.clean.jpg").is_file()
            if _skip_ok:
                skipped_edited += 1
                print(f"  │   ├── ⏭️ {photo_name} dilewati (sudah diedit & valid)", flush=True)
                continue
        meta_lookup_dir = dst.parent if args.single_out else dst_dir
        # ponytail: batch mode ignores stale dst meta.json so detector runs cleanly
        if args.single_out:
            manual_meta = {} if args.ignore_manual else _read_manual_meta(meta_lookup_dir, photo_name)
            if not manual_meta and not args.ignore_manual and src.parent != meta_lookup_dir:
                manual_meta = _read_manual_meta(src.parent, photo_name)
        else:
            manual_meta = {} if args.ignore_manual else _read_manual_meta(src.parent, photo_name)
        # Prioritaskan argumen CLI eksplisit (--y-override / --x-override) dari aksi user
        if args.y_override is not None:
            photo_y_override = args.y_override
        elif manual_meta and "yPos" in manual_meta:
            photo_y_override = manual_meta["yPos"]
        else:
            photo_y_override = None

        if args.x_override is not None:
            photo_x_override = args.x_override
        elif manual_meta and "xPos" in manual_meta:
            photo_x_override = manual_meta["xPos"]
        else:
            photo_x_override = None

        fkey = _folder_key_from_path(rel, input_dir)
        consensus_gy1 = folder_consensus.get(fkey) if fkey else None

        is_coll = str(rel).replace('\\', '/').lower() in cropped_collages_set
        erase_behind = bool(getattr(args, "erase_behind_box", False))
        # Ditunda: foto dikerjakan setelah loop, 2 folder aset sekaligus.
        # Satu folder tetap sekuensial -> meta.json per folder aman dari race.
        pending_jobs.append({
            "idx": idx_jpg,
            "src": src,
            "dst": dst,
            "timemark_text": timemark_text,
            "y": photo_y_override,
            "x": photo_x_override,
            "consensus": consensus_gy1,
            "is_coll": is_coll,
            "erase": erase_behind,
            "rel": rel,
            "btp": btp,
            "category": category,
            "identifier": identifier,
            "photo": photo_name,
            "asset_key": asset_key,
            "tim_n": tim_n,
        })

    # ─── Eksekusi Step 4: 2 worker paralel lintas folder aset dengan progres real-time ───
    _print_lock = threading.Lock()
    _done_counter = [0]
    _total_pending = len(pending_jobs)

    if pending_jobs:
        _groups = {}
        for job in pending_jobs:
            _groups.setdefault(str(job["dst"].parent), []).append(job)
        label = "Editor Tanggal Per Foto" if archive else "Step 4"
        print(f"[{label}] Memproses {_total_pending} foto dalam {len(_groups)} folder ({skipped_edited} dilewati)...", flush=True)

        # ══ FASE 1: seluruh OCR GPU diselesaikan lebih dulu ══
        # Box hasil OCR dikumpulkan, lalu dikirim ke Fase 2 sebagai precomputed_box
        # agar LaMa tidak memicu OCR ulang (dan tidak bentrok VRAM dengan OCR).
        _ocr_jobs = [j for j in pending_jobs
                     if j["y"] is None and CURRENT_DETECTOR in ("paddle_ocr", "lama_ai", "timpa_tanggal")]
        if _ocr_jobs:
            print(f"[OCR 0/{len(_ocr_jobs)}] Mulai deteksi OCR (GPU)…", flush=True)
            _ocr_done = [0]

            def _phase1(job):
                try:
                    # Resolve 03_photos_cropped_temp dulu: OCR Fase 1 harus melihat
                    # foto yang SAMA dengan yang nanti dipakai LaMa di Fase 2.
                    _src = job["src"] if archive else _resolve_cropped_temp_path(Path(job["src"]))
                    with Image.open(_src) as _im:
                        _w, _h = _im.size
                    # Decode hanya berguna bila OCR jalan in-process. Lewat HTTP
                    # daemon, array dibuang -> jangan decode JPEG 2x (Task 2).
                    _arr = None
                    if _IN_PROCESS_OCR_FN is not None:
                        import cv2 as _cv2
                        _arr = _cv2.imdecode(np.fromfile(str(_src), dtype=np.uint8), _cv2.IMREAD_COLOR)
                    _box, _stage, _full = detect_timemark_via_paddle_ocr(_src, _w, _h, _arr)
                    if _box is not None:
                        _box = _snap_ocr_left_margin(_box, _w)
                    if not archive and _box is not None and _stage not in ("stage_fallback", "stage_consensus_sibling"):
                        _write_yolo_label(job["src"], (_w, _h), _box)
                        if _src != Path(job["src"]):
                            _write_yolo_label(_src, (_w, _h), _box)
                    job["pre_box"] = _box
                    job["pre_stage"] = _stage
                    job["pre_full"] = _full
                    return True
                except Exception as _e:
                    job["pre_box"] = None
                    job["pre_stage"] = "stage_fallback"
                    job["pre_full"] = None
                    return False

            def _phase1_group(group):
                for job in group:
                    if _cancel_requested():
                        print(json.dumps({"type": "cancel_ack", "boundary": "ocr"}), flush=True)
                        break
                    _ok = _phase1(job)
                    with _print_lock:
                        _ocr_done[0] += 1
                        _n = _ocr_done[0]
                        _mark = "✓" if _ok and job.get("pre_box") else ("~" if _ok else "✗")
                        print(f"[OCR {_n}/{len(_ocr_jobs)}] {_mark} {job['btp']}/{job['category']}/"
                              f"{job['identifier']}/{job['photo']} -> [{job.get('pre_stage')}]", flush=True)
                        print(json.dumps({"type": "ocr_progress", "done": _n,
                                          "total": len(_ocr_jobs)}), flush=True)

            if len(_ocr_jobs) > 1 and not args.single_out:
                from concurrent.futures import ThreadPoolExecutor
                _ocr_groups = {}
                for _j in _ocr_jobs:
                    _ocr_groups.setdefault(str(_j["dst"].parent), []).append(_j)
                with ThreadPoolExecutor(max_workers=2) as _ex1:
                    list(_ex1.map(_phase1_group, _ocr_groups.values()))
            else:
                _phase1_group(_ocr_jobs)

            # ── Barrier konsensus saudara ──
            # Dijalankan SETELAH semua label Fase 1 tertulis, agar foto gagal OCR
            # bisa meminjam box saudara yang baru saja terdeteksi.
            # Prioritas 1: hasil OCR Fase 1 IN-MEMORY satu folder aset (paling akurat,
            # karena meta.json belum ditulis saat ini). Prioritas 2: .txt/meta lama.
            _VALID_STAGES = ("stage_paddle_ocr",)
            _folder_map = {}
            for _j in _ocr_jobs:
                _folder_map.setdefault(str(_j["dst"].parent), {})[_j["src"].name] = _j

            _resolved = 0
            for job in _ocr_jobs:
                if job.get("pre_box") is not None:
                    continue
                _sib = None
                # 1) saudara dari hasil Fase 1 folder yang sama
                _siblings = _folder_map.get(str(job["dst"].parent), {})
                for _sib_name in ("0.jpg", "100.jpg", "50.jpg"):
                    if _sib_name == job["src"].name:
                        continue
                    _cand = _siblings.get(_sib_name)
                    if _cand and _cand.get("pre_box") is not None \
                            and _cand.get("pre_stage") in _VALID_STAGES:
                        _sib = tuple(_cand["pre_box"])
                        _sib_stage = "stage_consensus_sibling"
                        break
                # 2) fallback .txt / meta.json lama
                if _sib is None and not archive:
                    try:
                        _src = job["src"] if archive else _resolve_cropped_temp_path(Path(job["src"]))
                        with Image.open(_src) as _im:
                            _w, _h = _im.size
                        _sib = _find_valid_sibling_box(job["src"], _src, job["dst"], _w, _h)
                        _sib_stage = "stage_consensus_sibling"
                    except Exception:
                        _sib = None
                if _sib is not None:
                    job["pre_box"] = _sib
                    job["pre_stage"] = _sib_stage
                    job["pre_full"] = None
                    _resolved += 1
            if _resolved:
                print(f"[OCR] {_resolved} foto memakai box konsensus saudara.", flush=True)
            print(f"[OCR {len(_ocr_jobs)}/{len(_ocr_jobs)}] Fase 1 selesai — memulai LaMa…", flush=True)

    def _run_job(job):
        try:
            _bake = bool(getattr(args, 'bake_stamp', False))
            stage = _daemon_process(
                job["src"], job["dst"], job["timemark_text"], job["y"], job["x"],
                job["consensus"], job["is_coll"], CURRENT_DETECTOR,
                getattr(args, 'ignore_manual', False), erase_behind_box=job["erase"],
                precomputed_box=job.get("pre_box"),
                precomputed_stage=job.get("pre_stage"),
                precomputed_full_box=job.get("pre_full"),
                bake_stamp=_bake, archive=archive)
            if stage is None:
                stage = process_image(
                    job["src"], job["dst"], job["timemark_text"], job["y"], job["x"],
                    schedule_lookup, job["asset_key"], job["consensus"],
                    is_collage=job["is_coll"], detector=CURRENT_DETECTOR,
                    ignore_manual=getattr(args, 'ignore_manual', False),
                    erase_behind_box=job["erase"],
                    precomputed_box=job.get("pre_box"),
                    precomputed_stage=job.get("pre_stage"),
                    precomputed_full_box=job.get("pre_full"),
                    bake_stamp=_bake, archive=archive)
            return stage, None
        except Exception as _e:
            return None, _e

    def _run_group(group):
        group_results = []
        first = group[0]
        for job in group:
            if _cancel_requested():
                print(json.dumps({"type": "cancel_ack", "boundary": "photo"}), flush=True)
                break
            st_res, exc_res = _run_job(job)
            group_results.append((job, st_res, exc_res))
            with _print_lock:
                _done_counter[0] += 1
                done_n = _done_counter[0]
                if exc_res is not None:
                    print(f"[LaMa {done_n}/{_total_pending}] ❌ {first['btp']}/{first['category']}/{first['identifier']}/{job['photo']} gagal: {exc_res}", flush=True)
                else:
                    print(f"[LaMa {done_n}/{_total_pending}] ✓ {first['btp']}/{first['category']}/{first['identifier']}/{job['photo']} -> [{st_res}]", flush=True)
                    print(json.dumps({
                        "type": "stage",
                        "file": str(job["rel"]),
                        "stage": st_res,
                        "asset_type": job["category"],
                        "detail": job["identifier"],
                        "photo": job["photo"]
                    }), flush=True)
        return group_results

    if pending_jobs:
        if len(pending_jobs) > 1 and not args.single_out:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            results = []
            with ThreadPoolExecutor(max_workers=2) as ex:
                futs = [ex.submit(_run_group, g) for g in _groups.values()]
                for fut in as_completed(futs):
                    results.extend(fut.result())
            results.sort(key=lambda r: r[0]["idx"])
        else:
            results = _run_group(pending_jobs)

        for job, stage, exc in results:
            rel = job["rel"]
            if exc is not None:
                failed += 1
                failed_files.append({
                    "file": str(rel),
                    "asset_type": job["category"],
                    "detail": job["identifier"],
                    "photo": job["photo"],
                    "reason": str(exc),
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })
                continue
            ok += 1
            if stage in stage_counts:
                stage_counts[stage] += 1
            stage_details.append({
                "file": str(rel),
                "stage": stage,
                "asset_type": job["category"],
                "detail": job["identifier"],
                "photo": job["photo"],
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            })
            # Track unedited fallbacks for Excel log
            if stage == "stage_fallback_skipped":
                unedited_files.append({
                    "btp": job["btp"],
                    "category": job["category"],
                    "identifier": job["identifier"],
                    "photo": job["photo"],
                    "source": str(job["src"]),
                    "output": str(job["dst"]),
                    "stage": stage,
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                })



    if archive:
        if failed and not ok:
            sys.exit(1)
        return

    logs_dir = Path("logs")
    logs_dir.mkdir(parents=True, exist_ok=True)
    
    # Write tim_mapping.json if schedule was used
    if args.schedule and tim_mapping:
        tim_mapping_data = {
            "version": 1,
            "generated_at": datetime.now().isoformat(),
            "mapping": tim_mapping,
            "tims_used": sorted(set(tim_mapping.values()))
        }
        with open(logs_dir / "tim_mapping.json", "w", encoding="utf-8") as f:
            json.dump(tim_mapping_data, f, indent=2, ensure_ascii=False)

    if not args.single_out and stage_details:
        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Stage Details"
            headers = ["File", "Stage", "Asset Type", "Detail Aset", "Photo", "Timestamp"]
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
                cell.font = Font(bold=True, color="FFFFFF")
            for row_idx, item in enumerate(stage_details, 2):
                ws.cell(row=row_idx, column=1, value=item["file"])
                ws.cell(row=row_idx, column=2, value=item["stage"])
                ws.cell(row=row_idx, column=3, value=item["asset_type"])
                ws.cell(row=row_idx, column=4, value=item["detail"])
                ws.cell(row=row_idx, column=5, value=item["photo"])
                ws.cell(row=row_idx, column=6, value=item["timestamp"])
            for col in ws.columns:
                max_length = max(len(str(cell.value)) if cell.value else 0 for cell in col)
                ws.column_dimensions[col[0].column_letter].width = max_length + 2
            wb.save(logs_dir / "edit_stages.xlsx")
        except Exception:
            pass

    if not args.single_out and failed_files:
        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Failed Files"
            headers = ["File", "Asset Type", "Detail Aset", "Photo", "Alasan", "Timestamp"]
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color="FF4444", end_color="FF4444", fill_type="solid")
                cell.font = Font(bold=True, color="FFFFFF")
            for row_idx, item in enumerate(failed_files, 2):
                ws.cell(row=row_idx, column=1, value=item["file"])
                ws.cell(row=row_idx, column=2, value=item["asset_type"])
                ws.cell(row=row_idx, column=3, value=item["detail"])
                ws.cell(row=row_idx, column=4, value=item["photo"])
                ws.cell(row=row_idx, column=5, value=item["reason"])
                ws.cell(row=row_idx, column=6, value=item["timestamp"])
            for col in ws.columns:
                max_length = max(len(str(cell.value)) if cell.value else 0 for cell in col)
                ws.column_dimensions[col[0].column_letter].width = max_length + 2
            wb.save(logs_dir / "edit_failed.xlsx")
            (logs_dir / "edit_failed.json").write_text(json.dumps(failed_files, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    if not args.single_out and missing_dates:
        try:
            # Deduplicate by folder
            seen_folders = set()
            unique_missing = []
            for item in missing_dates:
                if item["folder"] not in seen_folders:
                    seen_folders.add(item["folder"])
                    unique_missing.append(item)
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Missing Dates"
            headers = ["Folder", "BTP", "Category", "Identifier", "Alasan"]
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = Font(bold=True)
                cell.fill = PatternFill(start_color="FF8800", end_color="FF8800", fill_type="solid")
                cell.font = Font(bold=True, color="FFFFFF")
            for row_idx, item in enumerate(unique_missing, 2):
                ws.cell(row=row_idx, column=1, value=item["folder"])
                ws.cell(row=row_idx, column=2, value=item["btp"])
                ws.cell(row=row_idx, column=3, value=item["category"])
                ws.cell(row=row_idx, column=4, value=item["identifier"])
                ws.cell(row=row_idx, column=5, value=item["reason"])
            for col in ws.columns:
                max_length = max(len(str(cell.value)) if cell.value else 0 for cell in col)
                ws.column_dimensions[col[0].column_letter].width = max_length + 2
            wb.save(logs_dir / "missing_dates.xlsx")
        except Exception:
            pass
        (logs_dir / "missing_dates.json").write_text(json.dumps(unique_missing, indent=2, ensure_ascii=False), encoding="utf-8")

    if unedited_files:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Unedited Photos"
        headers = ["BTP", "Category", "Identifier/Aset", "Foto", "Stage", "Source Path", "Output Path", "Timestamp"]
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="FF8800", end_color="FF8800", fill_type="solid")
            cell.font = Font(bold=True, color="FFFFFF")
        for row_idx, item in enumerate(unedited_files, 2):
            ws.cell(row=row_idx, column=1, value=item["btp"])
            ws.cell(row=row_idx, column=2, value=item["category"])
            ws.cell(row=row_idx, column=3, value=item["identifier"])
            ws.cell(row=row_idx, column=4, value=item["photo"])
            ws.cell(row=row_idx, column=5, value=item.get("stage", "stage_fallback_skipped"))
            ws.cell(row=row_idx, column=6, value=item["source"])
            ws.cell(row=row_idx, column=7, value=item["output"])
            ws.cell(row=row_idx, column=8, value=item["timestamp"])
        for col in ws.columns:
            max_length = max(len(str(cell.value)) if cell.value else 0 for cell in col)
            ws.column_dimensions[col[0].column_letter].width = max_length + 2
        wb.save(logs_dir / "unedited_photos.xlsx")
        (logs_dir / "unedited_photos.json").write_text(json.dumps(unedited_files, indent=2, ensure_ascii=False), encoding="utf-8")

    summary = {
        "step": "edit",
        "success": ok,
        "failed": failed,
        "skipped": skipped,
        "skipped_edited": skipped_edited,
        "missing_dates": len(unique_missing) if missing_dates else 0,
        "stage_counts": stage_counts,
        "failed_file": "logs/edit_failed.xlsx" if failed_files else None,
        "stages_file": "logs/edit_stages.xlsx" if stage_details else None,
        "missing_dates_file": "logs/missing_dates.xlsx" if missing_dates else None
    }
    if total_all_jpgs == 0:
        print(f"⚠️ [WARN] Tidak ada berkas foto .jpg ditemukan di: {input_dir}", flush=True)
    print(f"📊 Ringkasan Step 4: {ok} berhasil, {skipped} dilewati, {failed} gagal." + (f" ({skipped_edited} dilewati karena sudah diedit)" if skipped_edited else ""), flush=True)
    if _DAEMON_STATS["ok"] or _DAEMON_STATS["fallback"]:
        _total = _DAEMON_STATS["ok"] + _DAEMON_STATS["fallback"]
        print(f"⚡ [Daemon] {_DAEMON_STATS['ok']}/{_total} foto lewat GPU warm, {_DAEMON_STATS['fallback']} fallback lokal.", flush=True)
    print(f"__SUMMARY__:{json.dumps(summary)}", flush=True)
    if total_all_jpgs > 0 and ok == 0 and (failed > 0 or bool(missing_dates)):
        print(f"❌ [ERROR] Step 4 gagal memproses seluruh foto ({skipped} dilewati, {failed} gagal). Menghentikan pipeline agar tidak lanjut ke Step 5.", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
