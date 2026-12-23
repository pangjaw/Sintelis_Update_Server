# 🛡️ SOP 6 ATURAN EMAS RILIS PEMBARUAN BINER

Patuhi keenam aturan ini sebelum merilis biner ke server:
1. **Wajib Bump Versi SemVer:** Naikkan versi di `updater_engine.py`, `App.jsx`, dan `BentoHeader.jsx` sebelum kompilasi. Label menu yang ditampilkan mengikuti 14 menu aktif (Task 9); padanan nama lama ada di `Feature_Specs_and_Rules.md`.
2. **Validasi Ukuran Biner (180–195 MB):** Jika ukuran di bawah 170 MB (poppler/DLL tertinggal) atau di atas 250 MB (duplikasi rekursif), rilis DIBATALKAN.
3. **Pembersihan Cache Kompilasi:** Selalu gunakan opsi `--clean` pada PyInstaller dan pastikan `dist/` lama bersih.
4. **Verifikasi HTTP Header:** Pastikan endpoint mengembalikan `Content-Length` sesuai ukuran biner dan status `200 OK`.
5. **Manajemen Proses Update Server:** Pastikan proses `server_update.py` di `02_server_update` aktif pada port 8085.
6. **Lokasi Tunggal Terpusat:** Seluruh rilis biner dan manifest versi ditempatkan secara eksklusif di `C:\Users\SINTEL 1.21 BOO\Documents\Server\Sintelis Utility\02_server_update`.
7. **Batas Kewenangan Agen:** Agen **dilarang** menjalankan `build_and_deploy.bat`, `python build_release.py`, atau `pyinstaller build_exe.spec` (berisiko `WinError 32`); build biner dan uji desktop nyata (termasuk 1366×768 125% dan sentuh) dijalankan manual oleh pengguna. Selama rilis baru belum dibuat pengguna, dokumentasi/changelog tidak boleh diklaim sebagai "release", "lulus final", "desktop teruji", atau "disetujui". Verifikasi agen hanya `python scratch/silent.py build` (Vite), `py_compile`, tes sintetis, dan `git diff --check`; commit/push oleh pengguna kecuali diminta eksplisit.
8. **Status 14 menu:** perubahan masih lokal dan belum dirilis sebagai biner baru. Sebelum rilis, periksa [Dashboard](Dashboard.md) dan uji aplikasi desktop pada skala 100% dan 125%, termasuk pemilihan folder, penanganan konflik, pembatalan, serta operasi fisik pada salinan PDF dan foto.
