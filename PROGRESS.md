# PROGRESS — Perbaikan Ghost Filter `photo_selection.json`, Step 2 `[MISS]` Split-Asset/`PTPP`, & Single-Funcloc `scheduler.py`

Status: **Tahap A Selesai (Menunggu Konfirmasi User untuk Tahap B)**

- [ ] **Task 1:** Samakan `selKey(a)` di `GalleryPanel.jsx` dengan `selection_filter.asset_key()`, kosongkan penuh `excludedAssets` saat `Pilih semua` tanpa filter aktif, dan selaraskan default `splitMultiAssetRows` di `TimemarkModule.jsx` -> Verifikasi: `npm --prefix 01_scripts_pendukung\web-app run build`.
- [ ] **Task 2:** Perbaiki `extract_pdf_dates.py` (baca funcloc halaman 1 + fallback `asset_name`, normalisasi `PTPP`, `_detect_ws_bs_category` `PTLS`, `STATION_ALIASES` kata terpisah) -> Verifikasi: `py -3.11 -m py_compile`.
- [ ] **Task 3:** Perbaiki `scheduler.py` (dukung single-funcloc split-asset seperti `PTDS CLT`, `PTPP` di upgrade `fl_ident`, filter multi-kandidat) & `pipeline_runner.py` (guard `--period-filter` & `_find_selection_file`) -> Verifikasi: `py -3.11 -m py_compile`.
- [ ] **Task 4:** Jalankan skrip uji assert-based `verify_non_axc_pipeline.py` (read-only terhadap `aset 2` & `7. JULI\FOTO` + `tempfile`) dan verifikasi penuh `py_compile` + Vite `build`.
