# 📋 PLAN — Perbaikan Posisi Tanggal (Bagian L)

**Tanggal:** 20 November 2026  
**Status:** ✅ SELESAI (Task 1–2 diterapkan; Task 3 opsional dilewat) — belum di-commit  
**Prioritas:** TINGGI — Posisi tanggal masih tidak sama dengan kartu foto

---

## 🎯 Goal

Menyamakan posisi teks tanggal pada JPG hasil edit folder `04_photos_edited` dengan posisi yang ditampilkan pada kartu foto di UI.

---

## 🔍 Akar Masalah & Bukti

### Masalah 1: Preview Tidak Real-Time
**Bukti:**
- Setelah user menggeser box di kartu, koordinat disimpan ke `meta.json` tapi gambar TIDAK langsung di-stamp ulang
- Gambar yang ditampilkan di kartu adalah hasil stamp LAMA (dengan koordinat lama)
- User melihat posisi box baru di atas gambar stamp lama → terlihat tidak sama

**Lokasi kode:**
- `GalleryPanel.jsx` baris 195-227: `onPosChange` hanya menyimpan koordinat, tidak memproses ulang gambar
- `run_desktop_webview.py` baris 4188-4198: `edit_timemark_ide1.py` hanya dipanggil saat user mengklik "Merge PDF" atau tombol proses

### Masalah 2: Ukuran Font Sudah Sesuai (Sudah Diperbaiki di Bagian I)
**Status:** ✅ SUDAH SELESAI
- `DATE_FONT_WIDTH_RATIO = 0.0305` sudah diterapkan
- `date_font_size(300) == 9` sudah sesuai target
- Sudah di-commit di `ef26def` (2026-11-20) — koreksi terhadap catatan lama

### Masalah 3: Normalisasi Gambar (Opsional)
**Status:** ⚠️ PERLU INVESTIGASI LEBIH LANJUT
- Foto persegi seharusnya dinormalisasi ke 300x300 oleh `auto_crop_collages.py`
- Tapi `process_image` membuka gambar dengan ukuran ASLI, tidak mengecek apakah sudah dinormalisasi
- Jika gambar belum dinormalisasi, konversi koordinat tetap benar secara matematis (karena menggunakan persentase)
- **Kesimpulan:** Normalisasi BUKAN akar masalah utama

---

## 📝 Daftar Task Berurutan

### Task 1: Real-Time Preview Setelah Geser Box
**File target:** `01_scripts_pendukung/web-app/run_desktop_webview.py`  
**Rentang baris:** ~2800-2950 (endpoint `/api/timemark/manual-edit`)  
**Deskripsi:**
- Saat ini, endpoint `/api/timemark/manual-edit` dengan `save_only=true` hanya menyimpan koordinat tanpa memproses gambar
- Ubah agar endpoint ini JUGA memproses ulang gambar dengan koordinat baru (jika `save_only=false` atau parameter baru `process_immediately=true`)
- Atau, buat endpoint baru `/api/timemark/process-single` yang memproses satu foto dengan koordinat tertentu

**Cara verifikasi:**
1. Geser box di kartu foto
2. Simpan koordinat
3. Gambar di kartu langsung ter-update dengan stamp baru di posisi yang benar

### Task 2: Pastikan Gambar yang Ditampilkan di Kartu adalah Gambar Clean (Opsional)
**File target:** `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx`  
**Rentang baris:** ~3160-3165  
**Deskripsi:**
- Saat ini, kartu menampilkan `targetCleanUrl || editedPhotoUrl || photoObj.editedUrl`
- `targetCleanUrl` adalah gambar clean (tanpa stamp) jika tersedia
- Pastikan `hasClean` dan `cleanUrl` di-set dengan benar oleh server
- Jika gambar clean tidak tersedia, fallback ke gambar editan (stamp lama)

**Cara verifikasi:**
1. Buka kartu foto yang memiliki file `.clean.jpg`
2. Kartu menampilkan gambar clean (tanpa stamp)
3. Box overlay terlihat jelas di atas gambar clean

### Task 3: Normalisasi Gambar di process_image (Opsional, Jika Diperlukan)
**File target:** `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`  
**Rentang baris:** ~1761-1763  
**Deskripsi:**
- Tambahkan normalisasi: jika gambar persegi (w == h) dan ukuran != 300x300, resize ke 300x300
- Ini memastikan konsistensi dengan aturan `auto_crop_collages.py`
- **PERHATIAN:** Jangan resize gambar non-persegi (kolase)

**Cara verifikasi:**
1. Proses foto persegi 400x400
2. Gambar output berukuran 300x300
3. Posisi stamp sesuai dengan yang ditampilkan di kartu

---

## ⚠️ Mitigasi Risiko

1. **Real-time preview bisa lambat** jika gambar besar atau AI inference lambat
   - **Mitigasi:** Tambahkan opsi `process_immediately` yang default `false`, hanya `true` jika user explicitly meminta
   - Atau, proses di background thread agar UI tidak freeze

2. **Normalisasi gambar bisa merusak kualitas** jika resize berulang kali
   - **Mitigasi:** Hanya resize sekali di awal, simpan hasil resize, jangan resize lagi di pemrosesan berikutnya

3. **Gambar clean mungkin tidak tersedia** jika AI eraser gagal atau belum diproses
   - **Mitigasi:** Fallback ke gambar editan (stamp lama) dengan warning di UI

---

## 🚦 Status Keputusan

- [x] Analisa akar masalah selesai
- [x] Rencana perbaikan disusun
- [x] **KONFIRMASI USER DITERIMA** untuk mulai eksekusi (2026-11-20)
- [x] Task 1: Real-time preview — `processImmediately` + `bake` saat drag kartu
- [x] Task 2: Gambar clean di kartu — `cleanUrl` hanya dari server, fallback ke JPG baru
- [x] Task 3: Normalisasi gambar — **TIDAK DILAKUKAN** (opsional P3; sudah tercakup Bagian K + koordinat `w/h`)

---

## 📊 Estimasi Dampak

| Task | Effort | Impact | Priority |
|------|--------|--------|----------|
| Task 1: Real-time preview | Medium | HIGH | **P0** |
| Task 2: Gambar clean | Low | Medium | P2 |
| Task 3: Normalisasi | Low | Low | P3 |

**Rekomendasi:** Fokus pada Task 1 terlebih dahulu. Task 2 dan 3 opsional.
