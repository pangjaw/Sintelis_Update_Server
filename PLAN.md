# PLAN — Pertahankan posisi galeri setelah klik Hapus

**Kasus:** 2026-12-20 · **Eksekutor:** `ds/deepseek-v4.1-flash` sesuai permintaan user.

## Tujuan

Di **Ganti Tanggal Foto**, klik **Hapus** pada kartu tetap menampilkan halaman, posisi gulir, dan filter aktif. Saat LaMa selesai, hanya preview dan metadata foto tersebut yang diperbarui. Bila filter membuat foto tidak lagi cocok, pertahankan filter dan batasi halaman hanya bila halaman aktif tidak lagi ada.

## Akar masalah dan bukti

- `01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx:1411–1447,2351–2361`: tombol **Hapus** mengirim `manual-edit` satu foto dengan `eraseBehindBox: true` dan `bakeStamp: false`. Cabang sukses masih memanggil `fetchPhotos(sourceDir, targetDir, true)`.
- `BatchDateEditorPanel.jsx:976–1025,1830–1919`: `fetchPhotos` mengaktifkan `loading`, kartu dilepas dari kontainer gulir, dan respons sukses mereset ke halaman 1. Ini refresh galeri dari kode panel, bukan navigasi browser (`type="button"`).
- `01_scripts_pendukung/web-app/run_desktop_webview.py:5517–5564`: respons sukses sudah mengembalikan metadata berdasarkan nama file, `outputUrl`, `cleanUrl`, `hasClean`, dan status `baked`. `BatchDateEditorPanel.jsx:2087–2107` sudah memilih `cleanUrl` untuk Virtual Layer dan memakai `outputMeta.updatedAt` sebagai versi preview. Tidak perlu ubah API atau scan seluruh galeri.

## Task 1 — Terapkan hasil Hapus langsung ke kartu

- `BatchDateEditorPanel.jsx:828–914,1030–1083,1411–1447,2087–2107,2351–2369`: pakai ulang pembaruan per foto dari respons drag bila cocok. Gabungkan hasil berdasarkan path relatif folder + nama file, termasuk status dan URL preview bersih dari server, tanpa `fetchPhotos` atau refresh galeri setelah Hapus. Biarkan galeri terpasang saat menunggu; jika gagal, tampilkan error dan pertahankan preview terakhir.
- Cegah Hapus ganda dan penulisan yang bertumpuk dengan drag/edit pada foto sama. Abaikan respons dan pesan dari folder lama. Pertahankan hasil Hapus yang lebih baru dari respons refresh modal tertunda, termasuk URL bersih dan metadata, sambil tetap menerapkan hasil modal pada foto lain. Pakai ulang mekanisme yang sudah ada sejauh memungkinkan; jaga perilaku drag/modal dan scan eksplisit.
- Revisi dari uji Chromium: bila respons sukses mengirim `cleanUrl: null, hasClean: false` dan `outputUrl` baru, `applyPhotoUpdate` masih menyimpan `cleanUrl` lama karena hanya menggantinya bila truthy. URL bersih yang eksplisit kosong harus dibersihkan agar preview berpindah ke output baru. Jika Hapus foto A masih tertunda dan Hapus foto B selesai, state `erasingKey` tunggal membuat tombol A aktif lagi sebelum POST A selesai. Pertahankan status tombol tiap foto yang sedang diproses.
- Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` dan `git diff --check`. Uji browser dengan fixture sintetis lebih dari 15 folder: Hapus di bagian bawah halaman 1 dan di halaman 2; `scrollTop`, halaman, filter, dan kartu lain tetap; satu POST tanpa GET galeri; hanya preview target ganti ke hasil baru dengan tanggal virtual. Uji klik ganda/drag pada foto yang sedang dihapus, gagal lalu coba lagi, ganti folder saat POST tertunda, serta respons modal lama setelah Hapus sukses. Cek regresi drag/simpan modal dan hasil Hapus setelah scan eksplisit.

## Mitigasi

- Pertahankan scan folder bebas, path output relatif, Virtual Layer, dan **Tempel Tanggal ke JPG** sebagai aksi terpisah. Backend, worker LaMa, dan foto asli tidak perlu diubah. Gunakan foto sintetis untuk verifikasi UI; catat batas uji.
- Bawa perubahan galeri drag/modal yang masih ada di working tree. Jangan commit, push, build biner, atau ubah `logs/missing_dates.{json,xlsx}` dan `02_server_update/version.json`.
