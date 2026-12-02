# PROGRESS — Percepatan Step 4, Skip Foto Teredit, Tata Ulang UI Folder, & Sinkronisasi Timpa PDF

Status: **SELESAI — 8/8 Task (py_compile + build + uji runtime 25/25 PASS). Belum commit.**

- [x] **Task 1:** Aktifkan `enable_mkldnn=True`, `cpu_threads=4`, decode in-memory (`arr_orig`), dan ROI separuh bawah + fallback gambar penuh (sambil **mempertahankan** `scale 4.0/2.0/1.0` & `INTER_LANCZOS4`) di `paddle_worker.py`, `timemark_resident_service.py`, & `edit_timemark_ide1.py` -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 2:** Bind awal `ThreadingHTTPServer` (`HTTP/1.1`), pecah `_INFERENCE_LOCK` (`_OCR_LOCK`/`_LAMA_LOCK`/`_META_LOCK`), retry `/health` + keep-alive + `ThreadPoolExecutor(max_workers=2)` di `edit_timemark_ide1.py`, serta tunggu readiness daemon di `pipeline_runner.py` -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 3:** Filter `_excluded` & `--tim-filter` sebelum reset folder, skip `*.clean.jpg`, cache `meta.json`, hapus loop ganda `_find_valid_sibling_box`, single JPEG encode + `copy2`, dan fix `import io` di `edit_timemark_ide1.py` -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 4:** Hilangkan double `find_source_photo` + keep-alive/circuit-breaker di `fast_update_timemark.py`, dan selaraskan `_find_gpu_python()` + konkurensi `process-single` di `run_desktop_webview.py` -> Verifikasi: `py -3.11 -m py_compile`.
- [x] **Task 5:** Tambah tombol toggle **"Lewati Foto yang Sudah Diedit"** saat Step 4 diklik (`TimemarkModule.jsx`) + dukung `--skip-edited` (`run_desktop_webview.py`, `pipeline_runner.py`, `edit_timemark_ide1.py`) tanpa reset foto valid -> Verifikasi: `py -3.11 -m py_compile` & uji Task 8.
- [x] **Task 6:** Sinkronkan `FOLDER SIMPAN PDF` langsung ke `FOLDER SUMBER PDF` (tanpa `\05_pdf_merged` & tanpa input manual) ketika *Timpa Langsung* dicentang (`TimemarkModule.jsx`, `FolderTreePanel.jsx`, `pipeline_runner.py`) -> Verifikasi: `npm run build` & trace payload.
- [x] **Task 7:** Tata ulang layout, pindahkan `Folder Schedule` ke bawah Opsi Step 4 (default OFF, diklik memunculkan tombol Pilih Schedule), & perbesar ukuran font menu Folder (*Timemark & Berkas*) di `FolderTreePanel.jsx` & `TimemarkModule.jsx` -> Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"`.
- [x] **Task 8:** Jalankan skrip uji Python (`verify_step4_speed_and_accuracy.py`: ROI bawah+atas, benchmark, `--skip-edited`, concurrency `meta.json`, `io`) + `py_compile` penuh + `npm run build`.


