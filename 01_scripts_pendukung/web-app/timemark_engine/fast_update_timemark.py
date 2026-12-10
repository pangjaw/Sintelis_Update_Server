#!/usr/bin/env python3
"""
fast_update_timemark.py
-----------------------
Fast re-stamp of timemark text onto photos based on schedule.json.
Uses cached coordinates (xPos, yPos) from existing meta.json in 04_photos_edited (or 03_export_foto).
Avoids re-running heavy OCR, red-guide detection, or Google Vision from scratch.
Source photo: 03_photos_cropped_temp (if collage crop exists) or 03_export_foto / 03_photos_export.
Destination: 04_photos_edited/Tim_{n}/{btp}/{category}/{identifier}/{photo}
"""

import sys
import os
import time
import json
import re
import shutil
import http.client
import threading
import urllib.request
import argparse
from pathlib import Path
from datetime import datetime
import numpy as np
from PIL import Image, ImageDraw

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

ENGINE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE_DIR))

from edit_timemark_ide1 import (
    diffuse_fill,
    draw_textbox,
    load_schedule,
    iso_to_timemark,
    normalize_schedule_identifier,
    get_font,
    BOX_HEIGHT_RATIO,
    BOX_WIDTH_RATIO,
    date_font_size,
    clean_base_is_valid,
)
from selection_filter import load_excluded, is_selected


def _load_stamp_ready_clean(path: Path):
    """Baca clean base untuk mode LaMa, normalkan ke 300x300 in-memory (Bagian K).

    File .clean.jpg di disk TIDAK ditimpa. Foto non-1:1 dibiarkan resolusinya
    dan dicatat PERLU CROP.
    """
    with Image.open(path) as _im:
        img = _im.convert("RGB")
    w, h = img.size
    if w == h:
        if (w, h) != (300, 300):
            img = img.resize((300, 300), Image.Resampling.LANCZOS)
        return img
    print(f"PERLU CROP: {path.name} {w}x{h} bukan 1:1 — disalin apa adanya", flush=True)
    return img


def _strip_date_suffix(ident: str) -> str:
    return re.sub(r'_\d{2}-\d{2}(?:_part\d+)?$', '', ident.strip())


def _norm_key(text: str) -> str:
    v = re.sub(r'\s+', '', text.strip().upper())
    # JPL 01 BOO <-> JPL 1 BOO: samakan zero-padding untuk cache & pencarian.
    return re.sub(r'^JPL0+(\d+)', r'JPL\1', v)


def find_source_photo(export_dir: Path, temp_dir: Path, btp: str, category: str, identifier: str, pname: str) -> Path | None:
    """Find clean source photo in 03_photos_cropped_temp (cropped) or 03_export_foto."""
    base_ident = _strip_date_suffix(identifier)
    candidates_ident = [identifier]
    if base_ident and base_ident != identifier:
        candidates_ident.append(base_ident)
    # Varian zero-padding JPL (JPL 1 BOO <-> JPL 01 BOO).
    for cand in list(candidates_ident):
        unpad = re.sub(r'\bJPL\s+0+(\d+[A-Z]?)\b', r'JPL \1', cand, flags=re.I)
        pad = re.sub(r'\bJPL\s+(\d+[A-Z]?)\b', r'JPL 0\1', cand, flags=re.I)
        for extra in (unpad, pad):
            if extra and extra not in candidates_ident:
                candidates_ident.append(extra)

    # 1. Check temp (cropped collage)
    for ident_cand in candidates_ident:
        p_temp = temp_dir / btp / category / ident_cand / pname
        if p_temp.is_file():
            return p_temp

    # 2. Check export exact
    for ident_cand in candidates_ident:
        p_export = export_dir / btp / category / ident_cand / pname
        if p_export.is_file():
            return p_export

    # 3. Space-insensitive / base-identifier fallback in temp_dir & export_dir
    for root_dir in (temp_dir, export_dir):
        cat_dir = root_dir / btp / category
        if cat_dir.is_dir():
            target_norms = {_norm_key(x) for x in candidates_ident}
            for sub in cat_dir.iterdir():
                if sub.is_dir():
                    sub_norm = _norm_key(sub.name)
                    sub_base_norm = _norm_key(_strip_date_suffix(sub.name))
                    if sub_norm in target_norms or sub_base_norm in target_norms:
                        cand = sub / pname
                        if cand.is_file():
                            return cand
    return None


def _find_existing_clean_photo(
    edited_dir: Path,
    dest_file: Path,
    cached_meta: dict,
    btp: str,
    category: str,
    identifier: str,
    pname: str
) -> Path | None:
    """Locate existing LaMa .clean.jpg across target folder, cached meta folder, and Tim_1..4."""
    clean_name = f"{Path(pname).stem}.clean.jpg"
    candidates = [dest_file.parent / clean_name]

    meta_path = cached_meta.get("_meta_path")
    if meta_path:
        candidates.append(Path(meta_path).parent / clean_name)

    base_ident = _strip_date_suffix(identifier)
    ident_cands = [identifier]
    if base_ident and base_ident != identifier:
        ident_cands.append(base_ident)

    for tim_sub in ("", "Tim_1", "Tim_2", "Tim_3", "Tim_4"):
        for ic in ident_cands:
            base = (edited_dir / tim_sub / btp / category / ic) if tim_sub else (edited_dir / btp / category / ic)
            candidates.append(base / clean_name)

    for cand in candidates:
        try:
            if cand.is_file():
                return cand
        except OSError:
            pass
    return None


_RESIDENT_TLS = threading.local()
_RESIDENT_STATE = {"disabled": False, "fail": 0}


def _resident_port():
    """Port worker milik desktop dari env. 0 = nonaktif; tanpa env = default CLI."""
    raw = os.environ.get("SINTELIS_RESIDENT_PORT")
    if raw is None or raw == "":
        return 58253
    try:
        value = int(raw)
    except ValueError:
        return 0
    return value if 0 <= value < 65536 else 0


def _resident_conn(port: int, timeout: float):
    if port <= 0:
        raise RuntimeError("resident daemon tidak aktif")
    conn = getattr(_RESIDENT_TLS, "conn", None)
    if conn is None or getattr(_RESIDENT_TLS, "port", None) != port:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        _RESIDENT_TLS.conn = conn
        _RESIDENT_TLS.port = port
    return conn


def _resident_post(path: str, payload: dict, port: int | None = None, timeout: float = 25.0):
    """POST JSON keep-alive ke worker milik desktop. Return (status, data) atau raise."""
    port = _resident_port() if port is None else port
    body = json.dumps(payload)
    headers = {"Content-Type": "application/json"}
    conn = _resident_conn(port, timeout)
    try:
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        _RESIDENT_TLS.conn = conn
        _RESIDENT_TLS.port = port
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, (json.loads(raw.decode("utf-8")) if raw else {})


def _try_resident_lama(src_photo: Path, dest_file: Path, target_text: str, port: int | None = None) -> tuple[bool, str]:
    """Minta worker LaMa membuat clean base. Kembalikan (ok, stage) — stage penting
    agar `stage_fallback_skipped` tidak dianggap sebagai inpainting sukses (A4)."""
    port = _resident_port() if port is None else port
    if _RESIDENT_STATE["disabled"] or port <= 0:
        return False, ""
    payload = {
        "image_path": str(src_photo),
        "output_path": str(dest_file),
        "date": target_text,
        "detector": "paddle_ocr",
        "ignore_manual": True
    }
    # Retry singkat hanya untuk warming_up (daemon baru start), bukan untuk galat lain.
    deadline = time.time() + 6.0
    while True:
        try:
            status, res = _resident_post("/process_image", payload, port=port, timeout=25.0)
        except Exception:
            _RESIDENT_STATE["fail"] += 1
            if _RESIDENT_STATE["fail"] >= 3:
                _RESIDENT_STATE["disabled"] = True  # circuit breaker: jangan coba terus
            return False, ""
        if status == 503 and res.get("error") == "warming_up" and time.time() < deadline:
            time.sleep(0.5)
            continue
        if status == 200:
            _RESIDENT_STATE["fail"] = 0
            return bool(res.get("ok")), str(res.get("stage", ""))
        break
    _RESIDENT_STATE["fail"] += 1
    if _RESIDENT_STATE["fail"] >= 3:
        _RESIDENT_STATE["disabled"] = True
    return False, ""


def fast_update(
    schedule_path: Path,
    export_dir: Path,
    temp_dir: Path,
    edited_dir: Path,
    force: bool = False,
    asset_filter: str | None = None,
    include_time: bool = True,
    detector: str = "auto",
    excluded: set | None = None,
) -> int:
    start_time = time.time()
    print("=" * 60, flush=True)
    print("⚡ FAST UPDATE TIMEMARK (UPDATE TEXTBOX / VIRTUAL LAYER DARI META.JSON & SCHEDULER)", flush=True)
    print(f"Jadwal Acuan    : {schedule_path}", flush=True)
    print(f"Foto Sumber (03): {export_dir}", flush=True)
    print(f"Foto Editan (04): {edited_dir}", flush=True)
    print(f"Mode Detektor   : {detector}", flush=True)
    print("=" * 60, flush=True)

    if not schedule_path.is_file():
        print(f"[ERROR] Berkas jadwal {schedule_path} tidak ditemukan! Jalankan Step 3 (Scheduler) terlebih dahulu.", file=sys.stderr, flush=True)
        return 1

    with open(schedule_path, "r", encoding="utf-8") as f:
        s_data = json.load(f)
    schedules = s_data.get("schedules", [])
    if not schedules:
        print("[WARN] Tidak ada jadwal di schedule.json.", flush=True)
        return 0

    # Build cache of existing meta.json files in 04_photos_edited (and 03_export_foto if any)
    meta_cache = {}       # (btp, cat, norm_ident, pname) -> dict
    base_meta_cache = {}  # (btp, cat, norm_base_ident, pname) -> dict

    search_roots = []
    if edited_dir.is_dir():
        search_roots.append((edited_dir, True))
    if export_dir.is_dir():
        search_roots.append((export_dir, False))

    for root_dir, is_edited_root in search_roots:
        for meta_file in root_dir.glob("**/meta.json"):
            try:
                with open(meta_file, "r", encoding="utf-8") as mf:
                    mdata = json.load(mf)
                parts = meta_file.relative_to(root_dir).parts
                # Bisa ('Tim_1', 'BTP JAK', 'AXC', 'ZP 10 BOO', 'meta.json') atau ('BTP JAK', 'AXC', 'ZP 10 BOO', 'meta.json')
                if len(parts) >= 5 and parts[0].lower().startswith("tim_"):
                    folder_tim = parts[0]
                    folder_btp = parts[1]
                    folder_cat = parts[2]
                    folder_ident = parts[3]
                elif len(parts) >= 4:
                    folder_tim = ""
                    folder_btp = parts[0]
                    folder_cat = parts[1]
                    folder_ident = parts[2]
                else:
                    continue

                norm_id = _norm_key(folder_ident)
                norm_base_id = _norm_key(_strip_date_suffix(folder_ident))
                for p_name, p_meta in mdata.items():
                    if not isinstance(p_meta, dict):
                        continue
                    entry = {**p_meta, "_tim": folder_tim, "_meta_path": meta_file, "_ident": folder_ident}
                    key = (folder_btp, folder_cat, norm_id, p_name)
                    base_key = (folder_btp, folder_cat, norm_base_id, p_name)
                    if key not in meta_cache or p_meta.get("manualEdit"):
                        meta_cache[key] = entry
                    if base_key not in base_meta_cache or p_meta.get("manualEdit"):
                        base_meta_cache[base_key] = entry
            except Exception:
                pass

    print(f"[INFO] Berhasil memuat {len(meta_cache)} entri koordinat foto dari meta.json.", flush=True)

    updated_count = 0
    skipped_count = 0
    error_count = 0

    # Hitung total foto yang akan dicek untuk progress bar
    total_to_process = 0
    for sched in schedules:
        raw_ident = sched.get("identifier") or sched.get("pdf_stem", "")
        ident = normalize_schedule_identifier(raw_ident)
        if asset_filter and asset_filter.lower() not in ident.lower():
            continue
        if excluded and not is_selected(excluded, sched.get("btp", "BTP JAK"), sched.get("category", "UNKNOWN"), ident):
            continue
        total_to_process += len(sched.get("photos", {}))

    cur_idx = 0
    for sched in schedules:
        btp = sched.get("btp", "BTP JAK")
        cat = sched.get("category", "UNKNOWN")
        raw_ident = sched.get("identifier") or sched.get("pdf_stem", "")
        ident = normalize_schedule_identifier(raw_ident)
        tim_n = f"Tim_{sched.get('tim', 1)}"
        photos = sched.get("photos", {})

        if asset_filter and asset_filter.lower() not in ident.lower():
            continue
        if excluded and not is_selected(excluded, btp, cat, ident):
            continue

        for pname, iso_ts in photos.items():
            cur_idx += 1
            if cur_idx == 1 or cur_idx % 25 == 0 or cur_idx == total_to_process:
                print(f"[PROGRESS] {cur_idx}/{total_to_process} foto diproses...", flush=True)

            try:
                target_text = iso_to_timemark(iso_ts, include_time=include_time)
                if not include_time:
                    target_text = re.sub(r'\s+\d{2}:\d{2}$', '', target_text.strip())
            except Exception:
                continue

            norm_key = (btp, cat, _norm_key(ident), pname)
            norm_base_key = (btp, cat, _norm_key(_strip_date_suffix(ident)), pname)
            cached_meta = meta_cache.get(norm_key) or base_meta_cache.get(norm_base_key) or {}

            # Folder hasil memakai nama folder aset asli (tanpa suffix _DD-MM):
            # sched["folder"] atau nama folder foto sumber. Jangan pakai `ident`
            # yang bisa bersuffix -> menciptakan folder kosong baru.
            folder_name = (sched.get("folder") or "").strip() or None
            src_probe = find_source_photo(export_dir, temp_dir, btp, cat, ident, pname)
            if not folder_name and src_probe and src_probe.is_file():
                folder_name = src_probe.parent.name
            folder_name = folder_name or str(ident)
            target_dir = edited_dir / tim_n / btp / cat / folder_name
            dest_file = target_dir / pname
            meta_file = target_dir / "meta.json"

            # Check if already up to date
            if dest_file.is_file() and not force:
                if cached_meta.get("manualEdit") and cached_meta.get("dateText"):
                    skipped_count += 1
                    continue
                cur_text = cached_meta.get("dateText", "")
                cur_tim = cached_meta.get("_tim", "")
                if cur_text == target_text and cur_tim == tim_n:
                    skipped_count += 1
                    continue

            # Locate existing clean base (.clean.jpg) & determine mode (LaMa AI vs legacy HSV)
            found_clean = _find_existing_clean_photo(edited_dir, dest_file, cached_meta, btp, cat, ident, pname)
            req_det = (detector or "auto").strip().lower()
            meta_det = (cached_meta.get("detector") or "").strip().lower()
            if req_det in ("paddle_ocr", "lama_ai"):
                is_lama_mode = True
            elif req_det in ("timpa_tanggal", "guide", "hsv", "google_vision"):
                # Timpa Tanggal uses physical overlay branch below, never legacy clean-base mode.
                is_lama_mode = False
            else:
                is_lama_mode = (meta_det in ("paddle_ocr", "lama_ai")) or (found_clean is not None)

            # Find source photo (needed if no clean base exists or non-LaMa mode).
            # Pakai hasil pencarian di atas — dulu find_source_photo dipanggil 2x/foto.
            src_photo = src_probe
            if not is_lama_mode and (not src_photo or not src_photo.is_file()):
                print(f"[SKIP] Foto sumber tidak ditemukan untuk: {btp}/{cat}/{ident}/{pname}", flush=True)
                error_count += 1
                continue

            try:
                raw_x = cached_meta.get("xPos", 14)
                raw_y = cached_meta.get("yPos", 220)
                old_tim = cached_meta.get("_tim")
                old_ident = cached_meta.get("_ident", ident)

                # Lazy mkdir: hanya buat folder hasil bila foto sumber / clean base
                # benar-benar tersedia (mencegah folder kosong bersuffix).
                if (found_clean and found_clean.is_file()) or (src_photo and src_photo.is_file()):
                    target_dir.mkdir(parents=True, exist_ok=True)

                if is_lama_mode:
                    # Mode LaMa AI (Virtual Layer): foto tetap bersih tanpa box HSV, hanya perbarui tanggal di meta.json
                    clean_dest = dest_file.parent / f"{dest_file.stem}.clean.jpg"
                    # Tolak clean base warisan yang cacat (dimensi beda / lebih tua dari sumber).
                    if found_clean and found_clean.is_file():
                        try:
                            if src_photo and src_photo.is_file():
                                with Image.open(src_photo) as _si:
                                    sw, sh = _si.size
                                if not clean_base_is_valid(found_clean, src_photo, sw, sh):
                                    found_clean = None
                        except Exception:
                            found_clean = None
                    if found_clean and found_clean.is_file():
                        if found_clean.resolve() != clean_dest.resolve():
                            shutil.copy2(found_clean, clean_dest)
                        # Stempel teks fisik target_text ke dest_file dengan no_bg=True
                        stamped_ok = False
                        try:
                            clean_img = _load_stamp_ready_clean(clean_dest)
                            cw, ch = clean_img.size
                            y_ratio = 220.0 / 300.0 if raw_y <= 300 else raw_y / 300.0
                            x_ratio = 14.0 / 300.0 if raw_x <= 300 else raw_x / 300.0
                            y1 = int(round(y_ratio * ch))
                            x1 = int(round(x_ratio * cw))
                            box_h = max(10, int(ch * BOX_HEIGHT_RATIO))
                            box_w = max(20, int(cw * BOX_WIDTH_RATIO))
                            box = (x1, y1, min(cw, x1 + box_w), min(ch, y1 + box_h))
                            res_img = draw_textbox(clean_img, box, target_text, no_bg=True)
                            res_img.save(dest_file, quality=95, subsampling=0)
                            stamped_ok = True
                        except Exception as e_stamp:
                            print(f"[WARN] Stempel clean photo gagal: {e_stamp}", flush=True)
                        if not stamped_ok:
                            _load_stamp_ready_clean(clean_dest).save(dest_file, quality=95, subsampling=0)
                    else:
                        # Clean base belum ada: coba via Resident LaMa Daemon jika foto sumber tersedia.
                        # A4: daemon ok=True dengan stage_fallback_skipped BUKAN sukses; marker
                        # .unedited juga harus dihormati.
                        daemon_ok = False
                        daemon_stage = ""
                        unedited_marker = dest_file.with_suffix(dest_file.suffix + ".unedited")
                        if src_photo and src_photo.is_file() and not unedited_marker.exists():
                            daemon_ok, daemon_stage = _try_resident_lama(src_photo, dest_file, target_text)
                        daemon_ok = bool(daemon_ok and daemon_stage != "stage_fallback_skipped"
                                         and clean_dest.is_file())
                        if not daemon_ok:
                            # Jangan buat box HSV saat mode LaMa! Pindahkan/pertahankan foto yang ada atau salin mentah bila perlu
                            old_existing = (edited_dir / old_tim / btp / cat / old_ident / pname) if (old_tim and old_tim != tim_n) else None
                            if old_existing and old_existing.is_file():
                                shutil.copy2(old_existing, dest_file)
                            elif not dest_file.is_file() and src_photo and src_photo.is_file():
                                shutil.copy2(src_photo, dest_file)
                            elif not dest_file.is_file():
                                print(f"[SKIP] Foto sumber & .clean.jpg tidak ditemukan untuk: {btp}/{cat}/{ident}/{pname}", flush=True)
                                error_count += 1
                                continue
                else:
                    # Mode Non-LaMa (HSV / Vision): inpaint lokal + box timemark standar
                    img = Image.open(src_photo).convert("RGB")
                    w, h = img.size

                    raw_x = cached_meta.get("xPos", 14)
                    raw_y = cached_meta.get("yPos", 220)
                    x1 = int(round((raw_x / 300.0) * w)) if (raw_x <= 300 and w > 300) else int(raw_x)
                    y1 = int(round((raw_y / 300.0) * h)) if (raw_y <= 300 and h > 300) else int(raw_y)

                    box_h = max(18, int(h * BOX_HEIGHT_RATIO))
                    y2 = min(h, y1 + box_h)

                    font_size = date_font_size(w)
                    font = get_font(font_size)
                    dummy = ImageDraw.Draw(Image.new("L", (1, 1)))
                    fit_stroke = 1 if font_size >= 28 else 0
                    bbox = dummy.textbbox((0, 0), target_text, font=font, stroke_width=fit_stroke)
                    tw = bbox[2] - bbox[0]
                    pad_x = max(4, int(w * 0.010))
                    fit_w = tw + (2 * pad_x)
                    if req_det == "timpa_tanggal":
                        # Timpa Tanggal: blur/pill covers old date; skip diffuse_fill.
                        # ponytail: default width is BOX_WIDTH_RATIO; enlarge if old glyphs remain visible.
                        x2 = min(w, x1 + max(fit_w, int(w * BOX_WIDTH_RATIO)))
                        box = (x1, y1, x2, y2)
                        img_out = draw_textbox(img, box, target_text, no_bg=False)
                    else:
                        x2 = min(w, x1 + fit_w)
                        box = (x1, y1, x2, y2)
                        arr = np.array(img)
                        crop = arr[y1:y2, x1:x2]
                        mask = np.ones((y2 - y1, x2 - x1), dtype=bool)
                        arr[y1:y2, x1:x2] = diffuse_fill(crop, mask, steps=25)
                        img_erased = Image.fromarray(arr)
                        img_out = draw_textbox(img_erased, box, target_text, no_bg=False)
                    img_out.save(dest_file, quality=95, subsampling=0)

                # Clean up old location (including .clean.jpg) if Tim group changed
                if old_tim and old_tim != tim_n:
                    for old_cand in (
                        edited_dir / old_tim / btp / cat / old_ident / pname,
                        edited_dir / old_tim / btp / cat / old_ident / f"{Path(pname).stem}.clean.jpg"
                    ):
                        if old_cand.is_file():
                            try:
                                old_cand.unlink()
                            except Exception:
                                pass

                # Update target meta.json
                folder_meta = {}
                if meta_file.is_file():
                    try:
                        with open(meta_file, "r", encoding="utf-8") as mf:
                            folder_meta = json.load(mf)
                    except Exception:
                        folder_meta = {}

                meta_item = folder_meta.get(pname, {}) if isinstance(folder_meta.get(pname), dict) else {}
                # B3: status gagal OCR tidak boleh hilang saat grup Tim berubah.
                failed_ocr = bool(cached_meta.get("ocrFailed") or meta_item.get("ocrFailed"))
                unedited_now = (dest_file.with_suffix(dest_file.suffix + ".unedited")).exists()
                if is_lama_mode:
                    meta_item["stage"] = (cached_meta.get("stage") or meta_item.get("stage")
                                          or "stage_paddle_ocr")
                    meta_item["detector"] = meta_item.get("detector") if meta_item.get("detector") in ("paddle_ocr", "lama_ai") else (meta_det if meta_det in ("paddle_ocr", "lama_ai") else "paddle_ocr")
                    raw_x = meta_item.get("xPos", raw_x)
                    raw_y = meta_item.get("yPos", raw_y)
                else:
                    meta_item["stage"] = "stage_timpa_tanggal" if req_det == "timpa_tanggal" else cached_meta.get("stage", "stage_fast_update")
                    meta_item["detector"] = req_det if req_det in ("timpa_tanggal", "google_vision") else cached_meta.get("detector", "paddle_ocr")
                meta_item["dateText"] = target_text
                meta_item["updatedAt"] = datetime.now().isoformat()
                meta_item["xPos"] = raw_x
                meta_item["yPos"] = raw_y
                for k in ("ocrFailed", "stage", "needCorrection", "manualEdit"):
                    if k in cached_meta:
                        meta_item[k] = cached_meta[k]
                if failed_ocr or unedited_now:
                    meta_item["ocrFailed"] = True
                    meta_item["needCorrection"] = True
                    meta_item.pop("baked", None)  # jangan pernah tandai baked pada foto gagal
                else:
                    meta_item["baked"] = True
                    if cached_meta.get("manualEdit"):
                        meta_item["manualEdit"] = True
                    meta_item["needCorrection"] = False
                folder_meta[pname] = meta_item

                with open(meta_file, "w", encoding="utf-8") as mf:
                    json.dump(folder_meta, mf, indent=2, ensure_ascii=False)

                meta_cache[norm_key] = {**meta_item, "_tim": tim_n, "_meta_path": meta_file, "_ident": ident}
                updated_count += 1
                if updated_count % 25 == 0 or updated_count <= 5:
                    print(f"  [UPDATE] {tim_n}/{btp}/{cat}/{ident}/{pname} -> {target_text} (x={raw_x}, y={raw_y})", flush=True)

            except Exception as e:
                print(f"  [ERROR] Gagal memproses {ident}/{pname}: {e}", flush=True)
                error_count += 1

    elapsed = time.time() - start_time
    summary = {
        "total_checked": total_to_process,
        "updated": updated_count,
        "skipped": skipped_count,
        "errors": error_count,
        "elapsed_seconds": round(elapsed, 2)
    }

    print("\n" + "=" * 60, flush=True)
    print(f"✅ Fast Update Timemark Selesai dalam {elapsed:.2f} detik!", flush=True)
    print(f"   • Total dicek        : {total_to_process}", flush=True)
    print(f"   • Berhasil diperbarui: {updated_count}", flush=True)
    print(f"   • Dilewati (sesuai)  : {skipped_count}", flush=True)
    if error_count > 0:
        print(f"   • Gagal/error        : {error_count}", flush=True)
    print("=" * 60, flush=True)
    print(f"__SUMMARY__:{json.dumps(summary)}", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Fast Update Timemark from schedule.json & meta.json")
    parser.add_argument("--schedule", type=Path, default=Path("schedule.json"), help="Path to schedule.json")
    parser.add_argument("--input", type=Path, default=Path("03_export_foto"), help="Path to 03_export_foto")
    parser.add_argument("--temp", type=Path, default=Path("03_photos_cropped_temp"), help="Path to 03_photos_cropped_temp")
    parser.add_argument("--output", type=Path, default=Path("04_photos_edited"), help="Path to 04_photos_edited")
    parser.add_argument("--force", action="store_true", help="Force re-rendering even if date matches")
    parser.add_argument("--filter", type=str, default=None, help="Filter specific asset name")
    parser.add_argument("--no-time", dest="include_time", action="store_false", default=True, help="Jangan sertakan jam (HH:MM)")
    parser.add_argument("--detector", type=str, default="auto", help="Detector mode (paddle_ocr, timpa_tanggal, google_vision, auto)")
    parser.add_argument("--exclude-file", type=Path, default=None, help="photo_selection.json: aset yang dikecualikan")
    args = parser.parse_args()
    excluded = load_excluded(args.exclude_file)

    from export_pdf_foto import discover_period_workspaces, split_export_base_and_subdir
    inp = args.input.resolve()
    export_base, _ = split_export_base_and_subdir(inp, "03_export_foto")
    has_direct_btp = inp.is_dir() and any(d.is_dir() and d.name.upper().startswith("BTP") for d in inp.iterdir())
    workspaces = [] if (has_direct_btp or args.schedule.is_file()) else discover_period_workspaces(export_base, "03_export_foto")

    if workspaces:
        print(f"[PERIODE] Terdeteksi {len(workspaces)} folder periode untuk Fast Update Timemark.", flush=True)
        rc = 0
        for pref, m_root in workspaces:
            m_in = m_root / "03_export_foto"
            if not m_in.is_dir():
                m_in = m_root / "03_photos_export"
            print(f"\n── Periode: {pref} ──", flush=True)
            res = fast_update(
                m_root / "schedule.json",
                m_in,
                m_root / "03_photos_cropped_temp",
                m_root / "04_photos_edited",
                args.force,
                args.filter,
                include_time=args.include_time,
                detector=args.detector,
                excluded=excluded,
            )
            if res != 0:
                rc = res
        return rc

    return fast_update(args.schedule, args.input, args.temp, args.output, args.force, args.filter, include_time=args.include_time, detector=args.detector, excluded=excluded)


if __name__ == "__main__":
    sys.exit(main())
