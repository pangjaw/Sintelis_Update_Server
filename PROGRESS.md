# PROGRESS — Identitas Aset Multi-Fungsi (`OTB FO`), `location_identifier`/`folder`, Ekspor Tanggal SERAT OPTIK & PTPP JPL, Pesan `[MISS]`

Status: **Tahap A Selesai (Menunggu Konfirmasi User untuk Tahap B)**

- [ ] **Task 1:** `scheduler.py:376-422` — identitas per baris (`extract_identifier`, guard tabrakan, `btp` per baris), `location_identifier`/`folder` = folder aset, isi `base_identifier`/`alt_identifiers`. Verifikasi: `py -3.11 -m py_compile "01_scripts_pendukung/web-app/timemark_engine/scheduler.py"` + assert Task 5 (SERAT OPTIK JPL 01 → 3 identitas berbeda; PTPP JPL 01 → tidak ada `JPL 02 BOO` untuk baris JPL 01).
- [ ] **Task 2:** `scheduler.py:654-671` & `:696-713` — writer `folder = a.get("folder") or ...`, salin `base_identifier`/`alt_identifiers`. Verifikasi: `py -3.11 -m py_compile` + assert WESEL `W21A BOO_01-07` tetap bersuffix, SERAT/PTPP JPL bebas suffix.
- [ ] **Task 3:** `edit_timemark_ide1.py:1295-1323` + `run_desktop_webview.py:3619-3624` — alias `folder`/`location_identifier`/`^OTB\s+FO\s+`/`asset_location_mapping`. Verifikasi: `py -3.11 -m py_compile` kedua file + assert `build_schedule_lookup` menemukan `JPL 01 BOO`/`JPL 02 BOO` dari `aset 2\schedule.json` lama.
- [ ] **Task 4:** `extract_pdf_dates.py:720-723` — pesan `[MISS]` jadi `folder tidak ditemukan / belum ada foto (.jpg)`. Verifikasi: `py -3.11 -m py_compile "01_scripts_pendukung/web-app/timemark_engine/extract_pdf_dates.py"` + Step 2 read-only pada 5 PDF contoh (CATUDAYA BOO, PDSE BOP, SERAT OPTIK JPL 01, PTLS BTT, SERAT OPTIK ER TELKOM MSG) tanpa traceback.
- [ ] **Task 5:** `scratch/verify_multiasset_identity.py` — assert `_process_pdf_pass1` 4 PDF nyata (read-only), `build_schedule_lookup` schedule lama, simulasi `tempfile` writer, regresi multi-row + 2026. Verifikasi: `py -3.11 -B scratch/verify_multiasset_identity.py` exit code 0.

Catatan Tahap B:
- Jangan regenerasi `schedule.json`/`photo_target_mapping.json` di data User; itu tindakan User (Step 3).
- Jangan jalankan `build_and_deploy.bat`, `build_release.py`, atau `pyinstaller` (AGENTS.md §3).
