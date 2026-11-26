# PROGRESS — Perbaikan Ghost Filter, Step 2 `[MISS]`, `scheduler.py`, Suffix `Fast Update`, & Stempel Step 5

Status: **Tahap A Selesai (Menunggu Konfirmasi User untuk Tahap B)**

- [x] **Task 1:** Samakan `selKey(a)` di `GalleryPanel.jsx` dengan `selection_filter.asset_key()`, kosongkan penuh `excludedAssets` saat `Pilih semua` tanpa filter aktif, dan selaraskan default `splitMultiAssetRows` di `TimemarkModule.jsx` -> Verifikasi: `npm --prefix 01_scripts_pendukung\web-app run build`.
- [x] **Task 2:** Perbaiki `extract_pdf_dates.py` (baca funcloc halaman 1 + fallback `asset_name`, normalisasi `PTPP`, `_detect_ws_bs_category` `PTLS`, `STATION_ALIASES` kata terpisah) -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 3:** Perbaiki `scheduler.py` (`_apply_sched_date_suffix` pakai `dates_map` agar tanggal kembar tidak bersuffix, single-funcloc split-asset `PTDS CLT`, `PTPP` di upgrade `fl_ident`, filter multi-kandidat) & `pipeline_runner.py` (guard `--period-filter` & `_find_selection_file`) -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 4:** Perbaiki `fast_update_timemark.py` (gunakan folder asli `src_photo.parent.name` / `sched.get("folder")` alih-alih `identifier` bersuffix `_DD-MM`, serta tunda `mkdir` sampai foto sumber/clean base terkonfirmasi ada) -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 5:** Sinkronkan *Deferred Stamping* `merge_pdf_foto.py` (`~1731-1854`) ke `schedule.json` via `build_schedule_lookup` agar alur langsung Step 2 + Step 3 → Step 5 tetap menstempel tanggal ke foto meski `meta.json["dateText"]` masih kosong -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 6:** Jalankan skrip uji assert-based `verify_non_axc_pipeline.py` (read-only terhadap `aset 2` & `7. JULI\FOTO` + `tempfile`) dan verifikasi penuh `py_compile` + Vite `build`.
