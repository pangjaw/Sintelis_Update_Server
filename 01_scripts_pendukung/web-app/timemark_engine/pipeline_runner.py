"""
pipeline_runner.py — Orchestrator for OCR Foto Timemark & Merge Pipeline (Steps 1 to 5)
Handles dynamic source, target, export, and merged directories.
Supports Single Folder Mode (1 folder sumber) & Dual Folder Mode (2 folder sumber).
Supports real-time logging, cancellation, and progress updates.
"""
import os
import sys
import time
import json
import shutil
import subprocess
import threading

ENGINE_DIR = os.path.dirname(os.path.abspath(__file__))

state = {
    "running": False,
    "cancelled": False,
    "current_step": 0,
    "step_name": "",
    "progress": 0,
    "sub_current": 0,
    "sub_total": 0,
    "logs": [],
    "step_statuses": {
        "step1": "pending",
        "step1_5": "pending",
        "step2": "pending",
        "step3": "pending",
        "step4": "pending",
        "step4_fast": "pending",
        "step5": "pending",
    },
    "error": None,
    "summary": {},
    "active_process": None,
    "revision": 0,
    "last_schedule_path": ""
}

_state_lock = threading.RLock()

# Opsi "Lewati Foto yang Sudah Diedit" untuk Step 4 (dibaca saat menyusun argumen).
_SKIP_EDITED = {"active": False}

def add_log(log_type, msg):
    ts = time.strftime("%H:%M:%S")
    with _state_lock:
        state["logs"].append({"type": log_type, "msg": msg, "ts": ts})
        if len(state["logs"]) > 1000:
            state["logs"] = state["logs"][-800:]

def get_state():
    with _state_lock:
        return {
            "running": state["running"],
            "cancelled": state["cancelled"],
            "current_step": state["current_step"],
            "step_name": state["step_name"],
            "progress": state["progress"],
            "sub_current": state.get("sub_current", 0),
            "sub_total": state.get("sub_total", 0),
            "logs": list(state["logs"]),
            "step_statuses": dict(state["step_statuses"]),
            "error": state["error"],
            "summary": dict(state["summary"])
        }

def cancel_pipeline():
    with _state_lock:
        state["cancelled"] = True
        state["running"] = False
        proc = state.get("active_process")
    add_log("warn", "🛑 Menghentikan pipeline...")
    if proc and proc.poll() is None:
        try:
            if os.name == "nt":
                # Hentikan seluruh pohon proses (termasuk worker anak seperti paddle_worker.py)
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True,
                    timeout=5,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
                )
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
            add_log("info", "Proses aktif berhasil dihentikan.")
        except Exception as e:
            add_log("error", f"Gagal menghentikan proses: {e}")

def run_cmd(cmd_list, step_key, step_name, start_pct=0.0, end_pct=100.0):
    import re
    with _state_lock:
        if state["cancelled"]:
            return False
        state["step_statuses"][step_key] = "running"
        state["step_name"] = step_name
        state["sub_current"] = 0
        state["sub_total"] = 0
        state["progress"] = int(round(start_pct))
    add_log("info", f"🚀 Memulai {step_name}...")

    # Label fase opsional: "[OCR 3/12]" (Fase 1) & "[LaMa 3/12]" (Fase 2) Step 4.
    # "[PROGRESS] i/N" dan "[i/N]" lama tetap dikenali (Zero Regression step lain).
    prog_re = re.compile(
        r'(?:\[PROGRESS\]\s*(\d+)\s*/\s*(\d+)|\[([A-Za-z]+)?\s*?(\d+)\s*/\s*(\d+)\])')

    # V3 — watchdog anti-diam: jaminan UI selalu punya tanda aktivitas walau script
    # sedang diam >20 s. Hanya menambah baris log; TIDAK menyentuh state["progress"].
    _hb_stop = threading.Event()
    _hb_start = time.monotonic()
    _hb_last = [_hb_start]

    def _heartbeat():
        next_at = 20.0
        while not _hb_stop.wait(1.0):
            now = time.monotonic()
            idle = now - _hb_last[0]
            if idle >= next_at:
                add_log("info", f"⏳ {step_name} masih berjalan… {int(now - _hb_start)}s")
                next_at = idle + 15.0
            elif idle < 2.0:
                next_at = 20.0

    threading.Thread(target=_heartbeat, daemon=True).start()

    try:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONWARNINGS"] = "ignore::FutureWarning,ignore::DeprecationWarning"
        proc = subprocess.Popen(
            cmd_list,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        )
        with _state_lock:
            state["active_process"] = proc

        for line in proc.stdout:
            _hb_last[0] = time.monotonic()  # ada output baru → reset timer heartbeat
            line_str = line.strip()
            if not line_str:
                continue
            # Abaikan pesan FutureWarning / DeprecationWarning internal library (seperti fitz/__init__.py)
            if "FutureWarning:" in line_str or "DeprecationWarning:" in line_str or "fitz\\__init__.py" in line_str or "fitz/__init__.py" in line_str:
                continue
            # Abaikan baris JSON telemetri internal agar log tetap bersih
            if line_str.startswith('{"type": "stage"') or line_str.startswith("__SUMMARY__:"):
                continue

            # Tangkap progres [cur/tot] atau [PROGRESS] cur/tot untuk menggerakkan progress bar secara real-time
            m_prog = prog_re.search(line_str)
            if m_prog:
                phase = (m_prog.group(3) or "").strip().lower()
                c_str = m_prog.group(1) or m_prog.group(4)
                t_str = m_prog.group(2) or m_prog.group(5)
                try:
                    cur_v = int(c_str)
                    tot_v = int(t_str)
                    if tot_v > 0 and 0 <= cur_v <= tot_v:
                        ratio = cur_v / tot_v
                        # Step 4 dua fase: OCR = 40% awal, LaMa = 60% sisanya.
                        # Label lain (step PDF) tetap memakai rentang penuh.
                        if phase == "ocr":
                            sub_start, sub_end = start_pct, start_pct + 0.40 * (end_pct - start_pct)
                        elif phase == "lama":
                            sub_start, sub_end = start_pct + 0.40 * (end_pct - start_pct), end_pct
                        else:
                            sub_start, sub_end = start_pct, end_pct
                        calc_pct = int(round(sub_start + ratio * (sub_end - sub_start)))
                        with _state_lock:
                            state["sub_current"] = cur_v
                            state["sub_total"] = tot_v
                            if calc_pct > state["progress"]:
                                state["progress"] = min(int(round(end_pct)), calc_pct)
                except Exception:
                    pass

            if "error" in line_str.lower() or "traceback" in line_str.lower():
                add_log("error", line_str)
            elif "warn" in line_str.lower():
                add_log("warn", line_str)
            elif "success" in line_str.lower() or "selesai" in line_str.lower():
                add_log("success", line_str)
            else:
                add_log("info", line_str)

        proc.wait()
        with _state_lock:
            state["active_process"] = None

        if state["cancelled"]:
            add_log("warn", f"⚠️ {step_name} dibatalkan pengguna.")
            return False

        if proc.returncode == 0:
            with _state_lock:
                state["step_statuses"][step_key] = "done"
                state["progress"] = int(round(end_pct))
                state["sub_current"] = 0
                state["sub_total"] = 0
                state["revision"] = state.get("revision", 0) + 1
            add_log("success", f"✓ {step_name} selesai.")
            return True
        else:
            with _state_lock:
                state["step_statuses"][step_key] = "error"
                state["error"] = f"{step_name} gagal dengan exit code {proc.returncode}"
            add_log("error", f"✗ {step_name} gagal (exit code: {proc.returncode})")
            return False
    except Exception as e:
        with _state_lock:
            state["step_statuses"][step_key] = "error"
            state["error"] = str(e)
            state["active_process"] = None
        add_log("error", f"✗ Galat pada {step_name}: {e}")
        return False
    finally:
        _hb_stop.set()

_GPU_PY_CACHE = None
_GPU_PY_PROBE = "import pdfplumber, pypdf, pymupdf, pyzbar, numpy, cv2, openpyxl, requests"


def _wait_daemon_ready(timeout=90):
    """Tunggu worker resident milik desktop selesai warm-up sebelum Step 4.

    Tanpa ini, Step 4 bisa menabrak worker yang masih warming_up lalu jatuh ke
    proses lokal yang jauh lebih lambat untuk seluruh batch. Tanpa env (CLI
    mandiri) tetap memakai default 58253; env 0 = tidak ada worker -> lewati.
    """
    import urllib.request
    raw = os.environ.get("SINTELIS_RESIDENT_PORT")
    if raw is None or raw == "":
        port = 58253
    else:
        try:
            port = int(raw)
        except ValueError:
            port = 0
        if port <= 0:
            return False
    deadline = time.time() + max(0, timeout)
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data.get("ready") or data.get("status") == "ready":
                if data.get("usable") is False or data.get("phase") in ("unavailable", "failed"):
                    return False  # backend gagal/CPU-only tak terpakai -> jangan retry 6 detik
                return True
        except Exception:
            pass
        time.sleep(1.0)
    return False

def _gpu_python():
    """Interpreter valid dengan CUDA bila ada; CPU valid jadi fallback."""
    global _GPU_PY_CACHE
    if _GPU_PY_CACHE is not None:
        return _GPU_PY_CACHE or None
    override = os.environ.get("SINTELIS_ENGINE_PY", "").strip()
    candidates = [override] if override else []
    try:
        import onnxruntime as _ort
        if "CUDAExecutionProvider" in _ort.get_available_providers():
            _GPU_PY_CACHE = sys.executable
            return sys.executable
    except Exception:
        pass
    lad = os.environ.get("LOCALAPPDATA", "")
    if lad:
        candidates.append(os.path.join(lad, "Programs", "Python", "Python311", "python.exe"))
    candidates.append(r"C:\Python311\python.exe")
    cuda_probe = _GPU_PY_PROBE + "; import onnxruntime as _o; assert 'CUDAExecutionProvider' in _o.get_available_providers()"
    cpu_fallback = None
    for cand in candidates:
        if not cand or not os.path.isfile(cand):
            continue
        try:
            if subprocess.run([cand, "-c", _GPU_PY_PROBE], capture_output=True, timeout=60).returncode != 0:
                continue
            if cpu_fallback is None:
                cpu_fallback = cand
            if subprocess.run([cand, "-c", cuda_probe], capture_output=True, timeout=60).returncode == 0:
                _GPU_PY_CACHE = cand
                return cand
        except Exception:
            continue
    if cpu_fallback:
        _GPU_PY_CACHE = cpu_fallback
        return cpu_fallback
    _GPU_PY_CACHE = ""
    return None


def _make_engine_cmd(script_name, script_args):
    py_exe = sys.executable
    if getattr(sys, 'frozen', False):
        return [py_exe, "--run-script", script_name] + script_args
    return [_gpu_python() or py_exe, os.path.join(ENGINE_DIR, script_name)] + script_args


def _merge_schedule_entries_into_target(unit_sched_file: str, target_sched_file: str, target_dir: str) -> None:
    """Gabungkan entri jadwal per periode ke schedule.json induk di DIR PDF Target."""
    import json
    try:
        with open(unit_sched_file, "r", encoding="utf-8") as uf:
            u_data = json.load(uf)
        new_items = u_data.get("schedules", []) if isinstance(u_data, dict) else []
    except Exception:
        return

    existing_items = []
    if os.path.isfile(target_sched_file):
        try:
            with open(target_sched_file, "r", encoding="utf-8") as tf:
                t_data = json.load(tf)
            existing_items = t_data.get("schedules", []) if isinstance(t_data, dict) else []
        except Exception:
            existing_items = []

    live_pdf_names = set()
    if target_dir and os.path.isdir(target_dir):
        for r, dirs, fns in os.walk(target_dir):
            dirs[:] = [d for d in dirs if d.lower() not in ("backups", "backup", "_temp_merged", "03_export_foto", "03_photos_export", "04_photos_edited", "05_pdf_merged")]
            for fn in fns:
                if fn.lower().endswith(".pdf"):
                    live_pdf_names.add(fn)

    new_files = {it.get("file") for it in new_items if it.get("file")}
    merged = [
        it for it in existing_items
        if it.get("file") not in new_files and (not live_pdf_names or it.get("file") in live_pdf_names)
    ]
    merged.extend(new_items)
    os.makedirs(os.path.dirname(target_sched_file), exist_ok=True)
    with open(target_sched_file, "w", encoding="utf-8") as tf:
        json.dump({"version": 3, "schedules": merged}, tf, indent=2, ensure_ascii=False)


def _find_selection_file(unit_export_root, root_export_dir, unit_raw_dir, target_dir):
    """A5/B4: cari logs/photo_selection.json pada kandidat root workspace.

    Multi-periode menyimpan berkas seleksi di root induk Galeri, bukan di
    per-unit export root. Urutan: unit → root induk unit → raw → target.
    """
    candidates = [
        unit_export_root,
        os.path.dirname(os.path.abspath(unit_export_root)) if unit_export_root else None,
        root_export_dir,
        unit_raw_dir,
        target_dir,
    ]
    seen = set()
    for base in candidates:
        if not base:
            continue
        base = os.path.abspath(base)
        if base in seen:
            continue
        seen.add(base)
        p = os.path.join(base, "logs", "photo_selection.json")
        if os.path.isfile(p):
            return p
    return None


def _photo_path_identity(path):
    raw = str(path or "").strip()
    if not raw:
        return ""
    resolved = os.path.abspath(os.path.normpath(raw))
    return os.path.normcase(os.path.realpath(resolved))


def _photo_dirs_conflict(raw_dir, edited_dir):
    """Konflik folder foto mentah vs hasil edit (alias Windows/realpath).

    Tolak folder yang sama, atau folder hasil edit yang menjadi induk folder
    foto mentah (termasuk folder periode). Subfolder 04 di dalam struktur BTP
    lama yang sah tetap diperbolehkan.
    """
    raw_key = _photo_path_identity(raw_dir)
    edited_key = _photo_path_identity(edited_dir)
    if not raw_key or not edited_key:
        return False
    if raw_key == edited_key:
        return True
    try:
        return os.path.commonpath([raw_key, edited_key]) == edited_key
    except ValueError:
        return False


PHOTO_CONFLICT_ERROR = (
    "Konflik: Folder foto sumber dan folder foto hasil edit menunjuk lokasi yang sama "
    "atau hasil edit menjadi induk foto sumber. Pilih folder hasil edit lain."
)


def _run_pipeline_unit(
    steps_to_run,
    source_dir,
    target_dir,
    unit_export_root,
    unit_raw_dir,
    unit_edited_dir,
    unit_merged_out,
    mode,
    overwrite_original,
    detector,
    split_multi_asset,
    include_time,
    custom_schedule_file,
    sap_mapping,
    time_mapping,
    data_acuan,
    period_filter="",
    pct_offset=0.0,
    pct_span=100.0,
    root_export_dir=None,
):
    """Jalankan rangkaian Step 1..5 untuk satu unit workspace (1 bulan penuh atau seluruh batch 1 bulan)."""
    if _photo_dirs_conflict(unit_raw_dir, unit_edited_dir):
        msg = f"{PHOTO_CONFLICT_ERROR} ({unit_raw_dir} vs {unit_edited_dir})"
        with _state_lock:
            state["running"] = False
            state["error"] = msg
        add_log("error", msg)
        return False
    os.makedirs(unit_raw_dir, exist_ok=True)
    os.makedirs(unit_edited_dir, exist_ok=True)
    os.makedirs(unit_merged_out, exist_ok=True)

    schedule_root_dir = target_dir if (target_dir and os.path.isdir(target_dir)) else unit_export_root
    # Seleksi aset Galeri: dipakai otomatis bila berkas ada (default tidak ada = semua diproses)
    _sel_file = _find_selection_file(unit_export_root, root_export_dir, unit_raw_dir, target_dir)
    sel_args = ["--exclude-file", _sel_file] if _sel_file else []
    if _sel_file:
        add_log("info", f"✅ Filter seleksi Galeri aktif: {_sel_file}")
    else:
        add_log("info", "ℹ️ Filter seleksi Galeri: tidak ada photo_selection.json (semua aset diproses)")
    schedule_file = os.path.join(schedule_root_dir, "schedule.json")
    if custom_schedule_file and os.path.isfile(custom_schedule_file):
        add_log("info", f"📄 Menggunakan berkas jadwal eksternal terpilih: {custom_schedule_file}")
        schedule_file = custom_schedule_file

    total_steps = max(1, len(steps_to_run))
    step_idx = 0
    period_args = ["--period-filter", period_filter] if period_filter else []
    label_prefix = f"[{period_filter}] " if period_filter else ""

    def _pct_range(idx_zero_based):
        s_p = pct_offset + (idx_zero_based / total_steps) * pct_span
        e_p = pct_offset + ((idx_zero_based + 1) / total_steps) * pct_span
        return s_p, e_p

    # STEP 1: Ekstraksi Foto
    if "1" in steps_to_run:
        s_pct, e_pct = _pct_range(step_idx)
        step_idx += 1
        with _state_lock:
            state["current_step"] = 1
            state["progress"] = int(round(s_pct))
        step1_args = [
            "--input", source_dir,
            "--target-dir", target_dir,
            "--output", unit_raw_dir,
            "--log-dir", os.path.join(unit_export_root, "logs"),
            "--sap-mapping", sap_mapping,
        ] + period_args
        if split_multi_asset:
            step1_args.append("--split-multi-asset")
        cmd = _make_engine_cmd("export_pdf_foto.py", step1_args)
        ok = run_cmd(cmd, "step1", f"{label_prefix}Step 1: Ekstraksi Foto ({'PDF Sumber' if mode == 'single' else 'PDF 2026'})", s_pct, e_pct)
        if not ok:
            return False

    # STEP 1.5: Auto-Crop Kolase
    if "1.5" in steps_to_run or "step1_5" in steps_to_run:
        s_pct, e_pct = _pct_range(step_idx)
        step_idx += 1
        with _state_lock:
            state["current_step"] = 1.5
            state["progress"] = int(round(s_pct))
        temp_crops_dir = os.path.join(unit_export_root, "03_photos_cropped_temp")
        manifest_file = os.path.join(unit_export_root, "logs", "auto_crop_manifest.json")
        cropped_set_file = os.path.join(unit_export_root, "logs", "cropped_collages.json")
        cmd = _make_engine_cmd("auto_crop_collages.py", [
            "--input", unit_raw_dir,
            "--output", temp_crops_dir,
            "--manifest", manifest_file,
            "--cropped-set", cropped_set_file,
        ])
        ok = run_cmd(cmd, "step1_5", f"{label_prefix}Step 1.5: Auto-Crop Kolase (White-Seam Isolation)", s_pct, e_pct)
        if not ok:
            return False

    # STEP 2: Ekstraksi Tanggal
    if "2" in steps_to_run:
        s_pct, e_pct = _pct_range(step_idx)
        step_idx += 1
        with _state_lock:
            state["current_step"] = 2
            state["progress"] = int(round(s_pct))
        step2_args = [
            "--pdf-dir", target_dir,
            "--output-dir", unit_raw_dir,
        ] + period_args + sel_args
        if split_multi_asset:
            step2_args.append("--split-multi-asset")
        cmd = _make_engine_cmd("extract_pdf_dates.py", step2_args)
        ok = run_cmd(cmd, "step2", f"{label_prefix}Step 2: Ekstraksi Tanggal ({'PDF Sumber' if mode == 'single' else 'PDF Target 2025'})", s_pct, e_pct)
        if not ok:
            return False

    # STEP 3: Penjadwalan Tim
    if "3" in steps_to_run:
        s_pct, e_pct = _pct_range(step_idx)
        step_idx += 1
        if custom_schedule_file and os.path.isfile(custom_schedule_file):
            add_log("info", f"⚡ Step 3 dilewati karena menggunakan berkas jadwal eksternal: {os.path.basename(custom_schedule_file)}")
            with _state_lock:
                state["step_statuses"]["step3"] = "done"
                state["progress"] = int(round(e_pct))
        else:
            with _state_lock:
                state["current_step"] = 3
                state["progress"] = int(round(s_pct))
            tmp_sched_out = schedule_file
            if period_filter:
                os.makedirs(os.path.join(unit_export_root, "logs"), exist_ok=True)
                tmp_sched_out = os.path.join(unit_export_root, "logs", "_tmp_unit_schedule.json")
            step3_args = [
                "--pdf-dir", target_dir,
                "--photos-dir", unit_raw_dir,
                "--mapping", time_mapping,
                "--data-acuan", data_acuan,
                "--output", tmp_sched_out,
            ] + period_args + sel_args
            if split_multi_asset:
                step3_args.append("--split-multi-asset")
            cmd = _make_engine_cmd("scheduler.py", step3_args)
            ok = run_cmd(cmd, "step3", f"{label_prefix}Step 3: Penjadwalan Tim & Alokasi Waktu", s_pct, e_pct)
            if not ok:
                return False
            if period_filter and os.path.isfile(tmp_sched_out):
                _merge_schedule_entries_into_target(tmp_sched_out, schedule_file, target_dir)
                try:
                    os.remove(tmp_sched_out)
                except Exception:
                    pass

        if os.path.isfile(schedule_file):
            with _state_lock:
                state["last_schedule_path"] = schedule_file

    # STEP 4: Edit Timemark Watermark
    if "4" in steps_to_run and detector != "fast_meta":
        s_pct, e_pct = _pct_range(step_idx)
        step_idx += 1
        with _state_lock:
            state["current_step"] = 4
            state["progress"] = int(round(s_pct))
        chosen_detector = detector if detector in ("paddle_ocr", "lama_ai", "google_vision", "timpa_tanggal") else "paddle_ocr"
        det_label = 'LaMa AI (Hapus Teks)' if chosen_detector in ('paddle_ocr', 'lama_ai') else ('Google Cloud Vision AI' if chosen_detector == 'google_vision' else 'Timpa Tanggal (OCR + Box)')
        add_log("info", f"🔍 Detektor Timemark: {det_label}")
        if chosen_detector in ("paddle_ocr", "lama_ai", "timpa_tanggal"):
            add_log("info", "⏳ Menunggu resident daemon siap (GPU warm)…")
            if not _wait_daemon_ready(90):
                add_log("warning", "⚠️ Resident daemon belum siap; Step 4 memakai fallback lokal (lebih lambat).")
        step4_args = [
            "--input", unit_raw_dir,
            "--output", unit_edited_dir,
            "--schedule", schedule_file,
            "--detector", chosen_detector,
        ] + sel_args
        if not include_time:
            step4_args.append("--no-time")
        if _SKIP_EDITED["active"]:
            step4_args.append("--skip-edited")
        cmd = _make_engine_cmd("edit_timemark_ide1.py", step4_args)
        det_short = 'LaMa AI' if chosen_detector in ('paddle_ocr', 'lama_ai') else ('AI Vision' if chosen_detector == 'google_vision' else 'Timpa Tanggal')
        ok = run_cmd(cmd, "step4", f"{label_prefix}Step 4: Edit Watermark Timemark Foto ({det_short})", s_pct, e_pct)
        if not ok:
            return False

    # STEP 4 FAST: Fast Update Timemark
    if "4_fast" in steps_to_run or "step4_fast" in steps_to_run or ("4" in steps_to_run and detector == "fast_meta"):
        s_pct, e_pct = _pct_range(step_idx)
        step_idx += 1
        with _state_lock:
            state["current_step"] = 4
            state["progress"] = int(round(s_pct))
        temp_crops_dir = os.path.join(unit_export_root, "03_photos_cropped_temp")
        add_log("info", "⚡ Mode Fast Update Timemark: Mengikuti koordinat (xPos, yPos) dari meta.json tanpa deteksi ulang...")
        fast_args = [
            "--schedule", schedule_file,
            "--input", unit_raw_dir,
            "--temp", temp_crops_dir,
            "--output", unit_edited_dir,
            "--force",
        ] + sel_args
        if not include_time:
            fast_args.append("--no-time")
        cmd = _make_engine_cmd("fast_update_timemark.py", fast_args)
        step_key = "step4_fast" if ("4_fast" in steps_to_run or "step4_fast" in steps_to_run) else "step4"
        ok = run_cmd(cmd, step_key, f"{label_prefix}Step 4 (Fast): Fast Update Timemark (Ikuti meta.json)", s_pct, e_pct)
        if not ok:
            return False

    # STEP 5: Penggabungan PDF
    if "5" in steps_to_run:
        s_pct, e_pct = _pct_range(step_idx)
        step_idx += 1
        with _state_lock:
            state["current_step"] = 5
            state["progress"] = int(round(s_pct))

        step5_args = [
            "--input", target_dir,
            "--photos", unit_edited_dir,
            "--output", unit_merged_out,
            "--schedule", schedule_file,
        ] + period_args + sel_args
        if split_multi_asset:
            step5_args.append("--split-multi-asset")
        cmd = _make_engine_cmd("merge_pdf_foto.py", step5_args)
        ok = run_cmd(cmd, "step5", f"{label_prefix}Step 5: Penggabungan PDF Final A4", s_pct, e_pct)
        if not ok:
            return False

    return True


def _execute_inspection_task(source_dir, export_dir, merged_dir, overwrite_original, detector):
    """Mode Pemeriksaan: satu CLI terpadu, tanpa jadwal/jam/roster, foto kerja terpisah."""
    overwrite_original = overwrite_original is True
    try:
        export_norm = os.path.normpath(export_dir)
        bname = os.path.basename(export_norm).lower()
        if bname in ("03_export_foto", "03_photos_export", "04_photos_edited", "04_foto_edited"):
            export_root = os.path.dirname(export_norm)
        else:
            export_root = export_norm
        work_dir = os.path.join(export_root, "04_photos_edited", "Pemeriksaan")
        detector_norm = detector if detector in ("paddle_ocr", "lama_ai", "google_vision", "timpa_tanggal") else "paddle_ocr"

        add_log("info", "📌 Menjalankan Mode Pemeriksaan (1 folder, tanpa jadwal/jam)...")
        add_log("info", f"📂 Folder Dokumen Tunggal: {source_dir}")
        add_log("info", f"🖼️ Folder foto kerja Pemeriksaan: {work_dir}")
        if overwrite_original:
            add_log("warn", "⚠️ Timpa Langsung aktif: PDF sumber diganti atomik setelah validasi.")
        elif merged_dir:
            add_log("info", f"📁 Tujuan Step 5: {merged_dir} (path relatif sumber).")
        else:
            add_log("info", "📁 Tujuan Step 5: salinan di samping PDF sumber (<nama>_merged.pdf).")

        cmd_args = [
            "--input", source_dir,
            "--work-dir", work_dir,
            "--detector", detector_norm,
        ]
        if overwrite_original:
            cmd_args.append("--overwrite-original")
        elif merged_dir:
            cmd_args += ["--output-dir", merged_dir]
        cmd = _make_engine_cmd("process_inspection_pdf.py", cmd_args)

        with _state_lock:
            for k in ("step1", "step2", "step4", "step5"):
                state["step_statuses"][k] = "running"
            state["current_step"] = 1
        ok = run_cmd(
            cmd,
            "step4",
            "Mode Pemeriksaan: Ekstrak Foto → Ekstrak Tanggal → Timemark → Gabung PDF",
            0.0,
            100.0,
        )
        with _state_lock:
            if ok:
                for k in ("step1", "step2", "step4", "step5"):
                    state["step_statuses"][k] = "done"
                state["progress"] = 100
                state["summary"] = {"activityType": "pemeriksaan"}
            elif state.get("cancelled"):
                for k in ("step1", "step2", "step4", "step5"):
                    if state["step_statuses"].get(k) == "running":
                        state["step_statuses"][k] = "pending"
            else:
                for k in ("step1", "step2", "step5"):
                    if state["step_statuses"].get(k) == "running":
                        state["step_statuses"][k] = "error"
        if ok:
            add_log("success", "🎉 Mode Pemeriksaan selesai.")
        elif not state.get("cancelled"):
            add_log("error", "✗ Mode Pemeriksaan gagal; lihat ringkasan berhasil/dilewati/gagal di log.")
    except Exception as e:
        with _state_lock:
            state["error"] = str(e)
            state["running"] = False
        add_log("error", f"Mode Pemeriksaan terhenti karena galat: {e}")
    finally:
        with _state_lock:
            state["running"] = False


def _resolve_edited_root(raw):
    """Lokasi manual peran 'Foto hasil edit'.

    Folder pilihan dipakai langsung. Untuk kompatibilitas folder periode/
    subfolder mode lama yang sudah berisi 04_photos_edited (atau 04_foto_edited),
    pakai subfolder itu tanpa menulis ke folder lain.
    """
    path = os.path.normpath(str(raw).strip())
    base = os.path.basename(path).lower()
    if base in ("04_photos_edited", "04_foto_edited"):
        return path
    for cand in ("04_photos_edited", "04_foto_edited"):
        child = os.path.join(path, cand)
        if os.path.isdir(child):
            return child
    return path


def _resolve_unit_edited_dir(edited_root, period_prefix, fallback):
    """Folder foto editan per unit (root manual atau 04_photos_edited bawaan)."""
    root = str(edited_root or "").strip()
    if not root:
        return fallback
    base = os.path.normpath(root)
    if period_prefix:
        parts = [p for p in period_prefix.replace("\\", "/").split("/") if p]
        return os.path.normpath(os.path.join(base, *parts))
    return base


def _execute_pipeline_task(source_dir, target_dir, export_dir, merged_dir, selected_steps, mode="dual", overwrite_original=False, detector="paddle_ocr", split_multi_asset=False, include_time=True, custom_schedule_file=None, skip_edited=False, activity_type="perawatan", edited_dir=None):
    from pathlib import Path
    _SKIP_EDITED["active"] = bool(skip_edited)
    with _state_lock:
        state["running"] = True
        state["cancelled"] = False
        state["error"] = None
        state["last_schedule_path"] = ""
        state["logs"].clear()
        state["progress"] = 0
        for k in state["step_statuses"]:
            state["step_statuses"][k] = "pending"

    if activity_type == "pemeriksaan":
        _execute_inspection_task(source_dir, export_dir, merged_dir or "", overwrite_original, detector)
        return

    export_norm = os.path.normpath(export_dir)
    bname = os.path.basename(export_norm).lower()
    if bname in ("03_export_foto", "03_photos_export"):
        raw_subdir = os.path.basename(export_norm)
        export_root = os.path.dirname(export_norm)
    elif bname in ("04_photos_edited", "04_foto_edited"):
        export_root = os.path.dirname(export_norm)
        raw_subdir = "03_export_foto"
    else:
        export_root = export_norm
        if os.path.isdir(os.path.join(export_root, "03_photos_export")) and not os.path.isdir(os.path.join(export_root, "03_export_foto")):
            raw_subdir = "03_photos_export"
        else:
            raw_subdir = "03_export_foto"

    raw_photos_dir = os.path.join(export_root, raw_subdir)
    # Mode 1 Folder: export_root bisa langsung berisi folder BTP* tanpa 03_export_foto.
    # Jangan paksa membuat 03_export_foto kosong — pakai export_root sebagai raw dir.
    if not os.path.isdir(raw_photos_dir) and any(
        os.path.isdir(os.path.join(export_root, d)) and d.upper().startswith("BTP")
        for d in os.listdir(export_root) if os.path.isdir(os.path.join(export_root, d))
    ):
        raw_photos_dir = export_root
    edited_photos_dir = os.path.join(export_root, "04_photos_edited")
    edited_root_override = _resolve_edited_root(edited_dir) if edited_dir else ""
    if edited_root_override:
        edited_photos_dir = edited_root_override

    def _abort_photo_conflict(raw_u, edited_u):
        msg = f"{PHOTO_CONFLICT_ERROR} ({raw_u} vs {edited_u})"
        with _state_lock:
            state["running"] = False
            state["error"] = msg
        add_log("error", msg)

    def _check_unit_conflicts(prefixes):
        for pref in prefixes:
            m_root = os.path.join(export_root, pref)
            raw_u = os.path.join(m_root, raw_subdir)
            edited_u = _resolve_unit_edited_dir(edited_root_override, pref, os.path.join(m_root, "04_photos_edited"))
            if _photo_dirs_conflict(raw_u, edited_u):
                _abort_photo_conflict(raw_u, edited_u)
                return False
        return True

    if _photo_dirs_conflict(raw_photos_dir, edited_photos_dir):
        _abort_photo_conflict(raw_photos_dir, edited_photos_dir)
        return

    temp_merge_dir = None
    actual_step5_output = merged_dir

    def _prepare_output_dirs():
        nonlocal temp_merge_dir, actual_step5_output
        if mode == "single" and overwrite_original and "5" in steps_to_run:
            temp_merge_dir = os.path.join(export_root, "_temp_merged")
            if os.path.exists(temp_merge_dir):
                try:
                    shutil.rmtree(temp_merge_dir)
                except Exception:
                    pass
            os.makedirs(temp_merge_dir, exist_ok=True)
            actual_step5_output = temp_merge_dir
        elif "5" in steps_to_run:
            os.makedirs(merged_dir, exist_ok=True)

    sap_mapping = os.path.join(ENGINE_DIR, "sap_station_mapping.json")
    time_mapping = os.path.join(ENGINE_DIR, "asset_waktu_mapping.json")
    data_acuan = os.path.join(ENGINE_DIR, "data_acuan_tenaga_gabungan.json")
    steps_to_run = selected_steps if isinstance(selected_steps, list) else ["1", "1.5", "2", "3", "4", "5"]

    mode_label = "Mode 1 Folder Sumber" if mode == "single" else "Mode 2 Folder Sumber (Klasik)"
    add_log("info", f"📌 Menjalankan pipeline dalam {mode_label}...")
    if mode == "single":
        add_log("info", f"📂 Folder Dokumen Tunggal: {source_dir}")
        if overwrite_original:
            add_log("warn", "⚠️ Mode Timpa Asli aktif: berkas PDF di folder sumber akan ditimpa tanpa cadangan.")
    else:
        add_log("info", f"📂 Folder Sumber (2026): {source_dir}")
        add_log("info", f"📂 Folder Target (2025): {target_dir}")
    add_log("info", f"📁 Root Foto (03/04): {export_root}")

    try:
        from export_pdf_foto import resolve_pdf_period_map, list_pdf_files, discover_period_workspaces
    except ImportError:
        from timemark_engine.export_pdf_foto import resolve_pdf_period_map, list_pdf_files, discover_period_workspaces

    # Deteksi apakah batch berasal dari banyak bulan / lintas tahun
    src_pdfs = list_pdf_files(Path(source_dir)) if (source_dir and os.path.isdir(source_dir) and "1" in steps_to_run) else []
    tgt_pdfs = list_pdf_files(Path(target_dir)) if (target_dir and os.path.isdir(target_dir) and any(s in steps_to_run for s in ("2", "3", "5"))) else []
    src_map, src_multi, src_cross = resolve_pdf_period_map(src_pdfs) if src_pdfs else ({}, False, False)
    tgt_map, tgt_multi, tgt_cross = resolve_pdf_period_map(tgt_pdfs) if tgt_pdfs else ({}, False, False)

    # Backup 1x di awal jika mode overwrite_original (dibuat setelah validasi konflik unit).
    try:
        has_custom_sched = bool(custom_schedule_file and os.path.isfile(custom_schedule_file))
        existing_workspaces = [] if has_custom_sched else discover_period_workspaces(Path(export_root), raw_subdir)
        has_direct_btp = os.path.isdir(raw_photos_dir) and any(
            os.path.isdir(os.path.join(raw_photos_dir, d)) and d.upper().startswith("BTP")
            for d in os.listdir(raw_photos_dir)
        )

        # Jika tidak ada Step PDF (misal Step 1.5 / 4 saja), gunakan workspace periode yang sudah ada jika terstruktur per bulan
        pdf_only_periods = sorted({pr for pr in (list(src_map.values()) + list(tgt_map.values())) if pr})
        use_multi_period = (not has_custom_sched) and (
            src_multi or tgt_multi or ((not has_direct_btp) and bool(existing_workspaces))
        )
        # PDF 1 bulan + folder BTP langsung: jangan masuk cabang period_filter yang
        # akan membuat scheduler menulis schedules: [] kosong.
        if has_direct_btp and not src_multi and not tgt_multi and not pdf_only_periods:
            use_multi_period = False
        # Bulk 1 periode tanpa PDF multi-bulan: jangan tag --period-filter dari
        # existing_workspaces (jadwal ditulis ke root, bukan ke subfolder periode).
        if (not src_multi and not tgt_multi and not has_direct_btp
                and len(existing_workspaces) <= 1 and not custom_schedule_file):
            use_multi_period = False

        if use_multi_period and (pdf_only_periods or existing_workspaces):
            src_prefs = sorted({pr for pr in src_map.values() if pr})
            tgt_prefs = sorted({pr for pr in tgt_map.values() if pr})

            if not src_prefs and not tgt_prefs:
                unit_prefs = [pr for pr, _ in existing_workspaces]
                kind_msg = "Tahun/Bulan" if any("/" in pr for pr in unit_prefs) else "Per Bulan"
                add_log("info", f"📅 Menjalankan pemrosesan folder periode ({kind_msg}): {', '.join(unit_prefs)}")
                if not _check_unit_conflicts(unit_prefs):
                    return
                _prepare_output_dirs()
                for idx_u, pref in enumerate(unit_prefs):
                    m_root = os.path.join(export_root, pref)
                    ok = _run_pipeline_unit(
                        steps_to_run, source_dir, target_dir,
                        m_root, os.path.join(m_root, raw_subdir),
                        _resolve_unit_edited_dir(edited_root_override, pref, os.path.join(m_root, "04_photos_edited")),
                        os.path.join(actual_step5_output, pref),
                        mode, overwrite_original, detector, split_multi_asset, include_time, None,
                        sap_mapping, time_mapping, data_acuan,
                        period_filter=pref,
                        pct_offset=(idx_u / len(unit_prefs)) * 100.0,
                        pct_span=100.0 / len(unit_prefs),
                        root_export_dir=export_root,
                    )
                    if not ok:
                        return
            elif src_prefs and tgt_prefs and src_prefs != tgt_prefs:
                # Dual mode lintas periode berbeda antara Sumber (Step 1) dan Target (Step 1.5-5)
                add_log("info", f"📅 Mode Lintas Periode: Step 1 -> [{', '.join(src_prefs)}], Step 1.5-5 -> [{', '.join(tgt_prefs)}]")
                total_units = len(src_prefs) + len(tgt_prefs)
                other_steps = [s for s in steps_to_run if s != "1"]
                check_prefs = list(src_prefs) + (list(tgt_prefs) if other_steps else [])
                if not _check_unit_conflicts(check_prefs):
                    return
                _prepare_output_dirs()
                for idx_u, pref in enumerate(src_prefs):
                    m_root = os.path.join(export_root, pref)
                    ok = _run_pipeline_unit(
                        ["1"], source_dir, target_dir,
                        m_root, os.path.join(m_root, raw_subdir),
                        _resolve_unit_edited_dir(edited_root_override, pref, os.path.join(m_root, "04_photos_edited")),
                        os.path.join(actual_step5_output, pref),
                        mode, overwrite_original, detector, split_multi_asset, include_time, None,
                        sap_mapping, time_mapping, data_acuan,
                        period_filter=pref,
                        pct_offset=(idx_u / total_units) * 100.0,
                        pct_span=100.0 / total_units,
                        root_export_dir=export_root,
                    )
                    if not ok:
                        return
                if other_steps:
                    for idx_t, pref in enumerate(tgt_prefs):
                        m_root = os.path.join(export_root, pref)
                        ok = _run_pipeline_unit(
                            other_steps, source_dir, target_dir,
                            m_root, os.path.join(m_root, raw_subdir),
                            _resolve_unit_edited_dir(edited_root_override, pref, os.path.join(m_root, "04_photos_edited")),
                            os.path.join(actual_step5_output, pref),
                            mode, overwrite_original, detector, split_multi_asset, include_time, None,
                            sap_mapping, time_mapping, data_acuan,
                            period_filter=pref,
                            pct_offset=((len(src_prefs) + idx_t) / total_units) * 100.0,
                            pct_span=100.0 / total_units,
                            root_export_dir=export_root,
                        )
                        if not ok:
                            return
            else:
                unit_prefs = pdf_only_periods or [pr for pr, _ in existing_workspaces]
                is_cross = src_cross or tgt_cross or any("/" in pr for pr in unit_prefs)
                add_log("info", f"📅 Terdeteksi banyak tanggal ({'Tahun -> Bulan' if is_cross else 'Per Bulan'}): {', '.join(unit_prefs)}")
                if not _check_unit_conflicts(unit_prefs):
                    return
                _prepare_output_dirs()
                for idx_u, pref in enumerate(unit_prefs):
                    m_root = os.path.join(export_root, pref)
                    ok = _run_pipeline_unit(
                        steps_to_run, source_dir, target_dir,
                        m_root, os.path.join(m_root, raw_subdir),
                        _resolve_unit_edited_dir(edited_root_override, pref, os.path.join(m_root, "04_photos_edited")),
                        os.path.join(actual_step5_output, pref),
                        mode, overwrite_original, detector, split_multi_asset, include_time, None,
                        sap_mapping, time_mapping, data_acuan,
                        period_filter=pref,
                        pct_offset=(idx_u / len(unit_prefs)) * 100.0,
                        pct_span=100.0 / len(unit_prefs),
                        root_export_dir=export_root,
                    )
                    if not ok:
                        return
        else:
            _prepare_output_dirs()
            ok = _run_pipeline_unit(
                steps_to_run, source_dir, target_dir,
                export_root, raw_photos_dir, edited_photos_dir,
                actual_step5_output,
                mode, overwrite_original, detector, split_multi_asset, include_time, custom_schedule_file,
                sap_mapping, time_mapping, data_acuan,
                period_filter="",
                pct_offset=0.0,
                pct_span=100.0,
                root_export_dir=export_root,
            )
            if not ok:
                return

        if mode == "single" and overwrite_original and temp_merge_dir and "5" in steps_to_run:
            add_log("info", f"🔄 Memperbarui berkas di folder sumber: {source_dir}...")
            src_path = Path(source_dir)
            orig_file_map = {
                p.name.lower(): p for p in src_path.rglob("*.pdf")
                if "backups" not in p.parts and "_temp_merged" not in p.parts
            }
            merged_pdfs = list(Path(temp_merge_dir).rglob("*.pdf"))
            replaced_count = 0
            for mp in merged_pdfs:
                dst = orig_file_map.get(mp.name.lower())
                if not dst:
                    continue
                try:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(mp, dst)
                    replaced_count += 1
                except Exception as re_err:
                    add_log("warn", f"Gagal menimpa {mp.name}: {re_err}")
            add_log("success", f"✓ Berhasil menimpa {replaced_count} berkas PDF di posisi subfolder asalnya dengan hasil foto terbaru.")
            try:
                shutil.rmtree(temp_merge_dir)
            except Exception:
                pass

        with _state_lock:
            state["progress"] = 100
            state["running"] = False
            state["revision"] = state.get("revision", 0) + 1
        add_log("success", "🎉 Seluruh tahapan pipeline berhasil diselesaikan!")

    except Exception as e:
        with _state_lock:
            state["running"] = False
            state["error"] = str(e)
        add_log("error", f"Pipeline terhenti karena galat: {e}")
    finally:
        with _state_lock:
            state["running"] = False

def start_pipeline(source_dir, target_dir=None, export_dir=None, merged_dir=None, selected_steps=None, mode="dual", overwrite_original=False, detector="paddle_ocr", split_multi_asset=False, include_time=True, custom_schedule_file=None, skip_edited=False, activity_type=None, edited_dir=None):
    steps_list = selected_steps if isinstance(selected_steps, list) else ["1", "1.5", "2", "3", "4", "5"]
    activity_norm = "perawatan" if activity_type is None else str(activity_type).strip().lower()
    if not activity_norm:
        activity_norm = "perawatan"
    if activity_norm not in ("perawatan", "pemeriksaan"):
        return {"ok": False, "error": f"Jenis kegiatan tidak valid: {activity_type}"}

    default_base = os.path.join(os.path.expanduser("~"), "Documents", "Sintelis")

    if activity_norm == "pemeriksaan":
        if not source_dir and target_dir:
            source_dir = target_dir
        if not source_dir or not os.path.isdir(source_dir):
            return {"ok": False, "error": f"Folder PDF Sumber tidak valid: {source_dir}"}
        mode = "single"
        target_dir = source_dir
        overwrite = overwrite_original is True
        if overwrite:
            merged_dir = source_dir
        else:
            if merged_dir:
                if os.path.exists(merged_dir) and not os.path.isdir(merged_dir):
                    return {"ok": False, "error": f"Folder Simpan PDF tidak valid: {merged_dir}"}
            else:
                merged_dir = ""
        if not export_dir:
            export_dir = os.path.join(default_base, "03_export_foto")
        t = threading.Thread(
            target=_execute_pipeline_task,
            args=(source_dir, target_dir, export_dir, merged_dir, steps_list, mode, overwrite, detector, split_multi_asset, include_time, custom_schedule_file, skip_edited, activity_norm, edited_dir),
            daemon=True
        )
        t.start()
        return {"ok": True, "message": "Pipeline started", "mode": mode, "detector": detector, "activityType": activity_norm}

    if mode == "single":
        if not source_dir and target_dir:
            source_dir = target_dir
        target_dir = source_dir
    else:
        # Jika Step 1 tidak dipilih (mis. memakai Stok Foto langsung ke file 2025), source_dir 2026 boleh kosong
        if "1" not in steps_list and (not source_dir or not os.path.isdir(source_dir)):
            source_dir = target_dir or export_dir
        if not any(s in steps_list for s in ("1", "2", "3", "5")) and (not target_dir or not os.path.isdir(target_dir)):
            target_dir = source_dir or export_dir

    if "1" in steps_list and (not source_dir or not os.path.isdir(source_dir)):
        return {"ok": False, "error": f"Folder PDF Sumber tidak valid: {source_dir}"}

    if any(s in steps_list for s in ("2", "3", "5")) and (not target_dir or not os.path.isdir(target_dir)):
        return {"ok": False, "error": f"Folder PDF Target tidak valid: {target_dir}"}

    if not export_dir:
        export_dir = os.path.join(default_base, "03_export_foto")
    if not merged_dir:
        merged_dir = os.path.join(default_base, "05_pdf_merged")
    if edited_dir and os.path.exists(edited_dir) and not os.path.isdir(edited_dir):
        return {"ok": False, "error": f"Folder foto hasil edit tidak valid: {edited_dir}"}

    # Tolak bentrok foto mentah (03) dan hasil edit (04), termasuk alias Windows/realpath
    # dan folder hasil edit yang menjadi induk foto mentah. Pemeriksaan sudah keluar di atas.
    def _photo_key(path_value):
        raw_path = str(path_value or "").strip()
        if not raw_path:
            return ""
        resolved = os.path.abspath(os.path.normpath(raw_path))
        return os.path.normcase(os.path.realpath(resolved))

    def _photo_conflict(raw_dir, edited_dir_value):
        raw_key = _photo_key(raw_dir)
        edited_key = _photo_key(edited_dir_value)
        if not raw_key or not edited_key:
            return False
        if raw_key == edited_key:
            return True
        try:
            return os.path.commonpath([raw_key, edited_key]) == edited_key
        except ValueError:
            return False

    export_norm = os.path.normpath(str(export_dir).strip())
    export_bname = os.path.basename(export_norm).lower()
    if export_bname in ("03_export_foto", "03_photos_export"):
        raw_subdir = os.path.basename(export_norm)
        export_root = os.path.dirname(export_norm)
    elif export_bname in ("04_photos_edited", "04_foto_edited"):
        export_root = os.path.dirname(export_norm)
        raw_subdir = "03_export_foto"
    else:
        export_root = export_norm
        if os.path.isdir(os.path.join(export_root, "03_photos_export")) and not os.path.isdir(os.path.join(export_root, "03_export_foto")):
            raw_subdir = "03_photos_export"
        else:
            raw_subdir = "03_export_foto"
    raw_check_dir = os.path.join(export_root, raw_subdir)
    try:
        if not os.path.isdir(raw_check_dir) and os.path.isdir(export_root) and any(
            os.path.isdir(os.path.join(export_root, d)) and d.upper().startswith("BTP")
            for d in os.listdir(export_root) if os.path.isdir(os.path.join(export_root, d))
        ):
            raw_check_dir = export_root
    except OSError:
        pass
    if edited_dir:
        edited_check_dir = os.path.normpath(str(edited_dir).strip())
        edited_base = os.path.basename(edited_check_dir).lower()
        if edited_base not in ("04_photos_edited", "04_foto_edited"):
            for cand in ("04_photos_edited", "04_foto_edited"):
                child = os.path.join(edited_check_dir, cand)
                if os.path.isdir(child):
                    edited_check_dir = child
                    break
    else:
        edited_check_dir = os.path.join(export_root, "04_photos_edited")
    if _photo_conflict(raw_check_dir, edited_check_dir):
        return {
            "ok": False,
            "error": (
                "Konflik: Folder foto sumber dan folder foto hasil edit menunjuk lokasi yang sama "
                "atau hasil edit menjadi induk foto sumber. Pilih folder hasil edit lain."
            ),
        }

    # Normalisasi batas: hanya boolean true dan hanya mode 1 folder.
    overwrite = overwrite_original is True and mode == "single"

    t = threading.Thread(
        target=_execute_pipeline_task,
        args=(source_dir, target_dir, export_dir, merged_dir, selected_steps, mode, overwrite, detector, split_multi_asset, include_time, custom_schedule_file, skip_edited, activity_norm, edited_dir),
        daemon=True
    )
    t.start()
    return {"ok": True, "message": "Pipeline started", "mode": mode, "detector": detector, "activityType": activity_norm}
