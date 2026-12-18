# PROGRESS

Topik: Tambah mode **Pemeriksaan** di **Pipeline Proses → Opsi Proses**.
Status: **Tahap B/C selesai.** Build Vite, `py_compile`, `git diff --check`, dan uji sintetis engine/runner lulus, termasuk tujuan induk folder sumber, konflik path, dan izin timpa yang terpisah. Uji penerimaan desktop/WO `884314` oleh user belum dilakukan.

- [x] Task 1 — `01_scripts_pendukung/web-app/timemark_engine/process_inspection_pdf.py`: ekstrak foto/tanggal, edit tanggal, ganti foto di posisi asli tanpa jadwal atau tim, dan simpan sesuai tujuan Step 5. Verifikasi: `python -m py_compile 01_scripts_pendukung/web-app/timemark_engine/process_inspection_pdf.py` dan cek runnable sesuai `PLAN.md`, termasuk folder simpan, fallback, timpa eksplisit, dan tujuan induk.
- [x] Task 2 — `01_scripts_pendukung/web-app/src/components/TimemarkModule.jsx`, `run_desktop_webview.py`, `timemark_engine/pipeline_runner.py`: pilihan mode, opsi simpan/timpa Step 5, dispatch terpisah, progres/batal, regresi Perawatan. Verifikasi: `python -m py_compile 01_scripts_pendukung/web-app/run_desktop_webview.py 01_scripts_pendukung/web-app/timemark_engine/pipeline_runner.py`, `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"`, `git diff --check`; uji `overwriteOriginal` boolean vs string. Uji penerimaan desktop oleh user.
