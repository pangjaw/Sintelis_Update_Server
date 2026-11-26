# PROGRESS — Perbaikan Ghost Filter, Step 1–5 `PTPP`/`JPL`, Step 2 `[MISS]`, & `fast_update`

Status: **Tahap A Selesai (Menunggu Konfirmasi User untuk Tahap B)**

- [x] **Task 1:** Samakan `selKey(a)` di `GalleryPanel.jsx` dengan `selection_filter.asset_key()` dan kosongkan penuh `excludedAssets` saat `Pilih semua` tanpa filter aktif -> Verifikasi: `npm --prefix 01_scripts_pendukung\web-app run build`.
- [x] **Task 2:** Perbaiki `export_pdf_foto.py` (`split_multi_asset=False` prioritaskan identifier nama berkas PDF seperti `JPL 28`/`JPL BNR` bila cocok funcloc agar tidak menimpa `JPL 27`/`JPL 07`) & `extract_pdf_dates.py` (funcloc halaman 1 + `asset_name`, normalisasi `PTPP`, `_detect_ws_bs_category` `PTLS`, `STATION_ALIASES`) -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 3:** Perbaiki `scheduler.py` (`dates_map` di `_apply_sched_date_suffix`, single-funcloc split-asset, `"PTPP"` di `:467`, `is_selected` multi-kandidat) & `pipeline_runner.py` (guard `--period-filter` & `_find_selection_file`) -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 4:** Tambah indeks zero-padding `JPL 01 ↔ JPL 1` & alias stasiun/kategori di `edit_timemark_ide1.py:build_schedule_lookup` (agar Step 4 tidak skip `PTPP\JPL 01 BOO`/`JPL 02 BOO`) serta perbaiki folder output & lazy `mkdir` di `fast_update_timemark.py` -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 5:** Sinkronkan *Deferred Stamping* `merge_pdf_foto.py` dengan `schedule.json` via `build_schedule_lookup` dan tambah varian zero-padding `JPL 01 ↔ JPL 1` serta prioritas funcloc nama berkas saat non-split -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 6:** Jalankan skrip uji assert-based `verify_non_axc_pipeline.py` (read-only terhadap `aset 2` & `7. JULI\FOTO` + `tempfile`) dan verifikasi penuh `py_compile` + Vite `build`.
