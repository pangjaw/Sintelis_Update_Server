# PROGRESS — Perbaikan Jumlah Foto PDF Multi-Aset Terpotong di Step 5 (`merge_pdf_foto.py`)

Status: **Tahap A Selesai (Menunggu Konfirmasi User untuk Tahap B)**

- [ ] **Task 1:** Ubah filter `_EXCLUDED` di `merge_pdf_foto.py:process_pdf` (`~984-997`) menjadi gerbang level-dokumen (`any(_asset_selected(it) ...)`) agar PDF multi-aset (`WESEL`, `SINYAL`, `AXC`) tetap merender seluruh funcloc halaman 1 -> Verifikasi: `py -3.11 -m py_compile`.
- [ ] **Task 2:** Jalankan skrip uji assert-based `verify_wesel_multi_row_merge.py` di `tempfile` (4 funcloc dengan 3 ter-exclude -> tetap 12 foto; 4 ter-exclude -> skipped) dan verifikasi `py_compile`.
