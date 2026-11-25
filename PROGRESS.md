# PROGRESS — Perbaikan Posisi Teks & Batas Redaction Ganti Resor

Status: **Tahap A Selesai (Menunggu Konfirmasi User untuk Tahap B)**

- [ ] **Task 1:** Perbaiki batas redaction berbasis `get_drawings()` (margin `1.5 pt`) dan alignment rata tengah + sejajar vertikal `:` untuk Header `Disetujui oleh` & `NO. SC.` di `01_scripts_pendukung/web-app/timemark_engine/personnel_changer_engine.py`
  - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung/web-app/timemark_engine/personnel_changer_engine.py`
- [ ] **Task 2:** Perbaiki batas kanan redaction Footer P3STE (`v_right - 1.5` agar garis `470.82` & QR Code utuh) + tanda tangan kanan bawah, lalu verifikasi Vision pada salinan PDF dry-run di scratch
  - Verifikasi: `py -3.11 -m py_compile` + render PNG hasil dry-run & cek visual via Vision.
