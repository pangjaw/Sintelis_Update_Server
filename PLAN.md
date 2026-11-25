# PLAN: Pemulihan Tabel Terpotong & Reposisi Teks Center pada 3 File WS 2025

## 1. Goal
Memperbaiki 3 berkas PDF di `D:\02. Sintelis\UPT Resor Sintelis 1.21 Bogor\Server\IMO\2025\DONE NEW\WS\WS 1 TAHUNAN BOP BTT MSG 2025`:
1. `12-03-2025_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Batutulis.pdf`
2. `12-03-2025_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Bogorpaledang.pdf`
3. `12-03-2025_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Maseng.pdf`

Mengacu dari berkas referensi asli tahun 2026 di `D:\...\WS 1 TAHUNAN BOP BTT MSG 2026`.

## 2. Kriteria Keberhasilan
- Garis tabel (vertikal dan horizontal) di Header dan Footer dipulihkan 100% sehingga tersambung utuh tanpa potongan redaction.
- QR Code P3STE Mobile di footer kanan dipulihkan utuh tanpa strip putih di tengahnya.
- Posisi Nama Pejabat (`S. SLAMET RIYADI`) dan Nomor PRP (`PRP.070474.126088`) pada Header Halaman 1 terpusat (*center-aligned*) di dalam sel dan sejajar vertikal dengan tanda titik dua `:`.

## 3. Daftar Task & Verifikasi
- [x] **Task 1:** Analisa perbandingan struktur garis tabel vektor dan teks antara file referensi 2026 dan file target 2025.
- [x] **Task 2:** Buat dan eksekusi skrip pemulihan `fix_ws_2025_3files.py` untuk membersihkan teks lama, merekonstruksi garis tabel vektor, memulihkan QR code, dan mencetak teks rata tengah.
- [x] **Task 3:** Verifikasi visual snapshot snapshot header & footer memastikan tabel utuh 100% dan layout rapi.
- [x] **Task 4:** Dokumentasikan ke Obsidian Vault (`03_vault_docs/Changelog_dan_Bugfix.md`) dan commit perubahan kode / skrip.
