# PROGRESS — Resolusi Schedule Mode 1 Folder, Step 2–3 `scheduler.py`, Virtual `eraseBehindBox`, Filter PDF & `Simpan & Merge PDF`

Status: **Tahap A Selesai (Menunggu Konfirmasi User untuk Tahap B)**

- [x] **Task 1:** Perbaiki `currentActiveTarget` & `FOLDER SCHEDULE` di `TimemarkModule.jsx`, teruskan `targetDir`/`schedulePath`, `baked` server, & array `sourceFiles` + `selectedFile` dropdown di `GalleryPanel.jsx` -> Verifikasi: `npm run build` & `lint`. ✅ rc 0
- [x] **Task 2:** Pertahankan Virtual Layer (`baked: False`, output bersih `.clean.jpg`, `cleanUrl` segar) pada jalur `--erase-behind-box` di `edit_timemark_ide1.py` & `run_desktop_webview.py` -> Verifikasi: `py -3.11 -m py_compile` + dry-run `erase_behind_box`. ✅ rc 0
- [x] **Task 3:** Perbaiki filter `a.get("btp")` di `scheduler.py:597`, resolusi `raw_photos_dir` / `use_multi_period` di `pipeline_runner.py`, & normalisasi stasiun `JPL` di `extract_pdf_dates.py` -> Verifikasi: `py -3.11 -m py_compile` + tes `scheduler.py`. ✅ rc 0 (CLT-BOO == BOO-CLT teruji)
- [x] **Task 4:** Tambah helper alias/sufiks/`CLT-BOO↔BOO-CLT`, array `sourceFiles` CSV (`7. JULI/FOTO`), fallback `_resolve_target_schedule_file`, & `Tim_3/4` + `--schedule` di `_handle_timemark_remerge_single` (`run_desktop_webview.py`) -> Verifikasi: `py -3.11 -m py_compile`. ✅ rc 0 (helper teruji)
- [x] **Task 5:** Jalankan skrip uji fungsional `C:\Users\dikarm\.gemini\antigravity\brain\b347ff0f-a3b2-4c97-9901-721170ffcd2d\scratch\verify_step23_gallery_erase.py` di `tempfile.TemporaryDirectory()` dan konfirmasi semua lulus. ✅ 5/5 kelompok assert lulus; skrip scratch dihapus
