# PLAN — Tombol "🧹 Hapus" Objek/Tanggal Langsung dari Kartu Foto (`GalleryPanel.jsx`)

## Goal
Memungkinkan pengguna langsung menghapus tulisan tanggal lama / objek di belakang posisi kotak tanggal pada **1 kartu foto** (cukup geser kotak tanggal pada kartu lalu klik **`🧹 Hapus`**), tanpa perlu membuka modal *Edit Timemark*, dengan eksekusi kilat lewat Resident Daemon GPU (`58253`).

---

## Alur & Arsitektur (`Tahap A`)
1. **Alur User:**
   - Pengguna menggeser kotak tanggal interaktif (`InlineTimemarkBox` di `GalleryPanel.jsx:84-265`) pada kartu foto (`0%`, `50%`, atau `100%`) tepat ke atas tanggal lama yang belum terhapus / objek yang ingin dibersihkan.
   - Pengguna langsung menekan tombol **`🧹 Hapus`** pada baris tombol bawah kartu tersebut (`GalleryPanel.jsx:3608-3657`).
2. **Eksekusi:**
   - Handler baru `handleEraseBehindCard(asset, photoName, photoObj)` membaca koordinat aktif kotak (`photoCoordsMap[targetKey]` → `photoObj.meta.xPos/yPos` → fallback `14, 220`) dan `dateText` kartu tersebut (otomatis menghitung offset `50.jpg`/`100.jpg` bila `photoObj.meta.dateText` kosong).
   - Mengirim `POST /api/timemark/manual-edit` dengan `applyToFolder: false`, `eraseBehindBox: true`, `saveOnly: false`, `processImmediately: true`, `detector: activeDetector` — yang kini langsung ditangani Resident Daemon GPU `58253`.
   - Saat sukses, memanggil `refreshSinglePhotoCard(...)` dengan `ocrFailed: false`, `needCorrection: false`, `manualEdit: true`, `baked: false`, `detector: 'lama_ai'`, `outputUrl`, dan `cleanUrl` agar preview kartu langsung diperbarui tanpa reload penuh.

---

## Daftar Task Berurutan

### Task 1 — Tambah Handler `handleEraseBehindCard` & Tombol `🧹 Hapus` di Kartu Foto (`GalleryPanel.jsx`)
- **Target:** `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx` (`~2175–2190, ~3608–3660`)
- **Langkah:**
  1. Tambahkan `handleEraseBehindCard(asset, photoName, photoObj)` tepat setelah `handleProcessTimemark` (`~2183`), lengkap dengan guard loading (`actionLoadingKeys[targetKey]`), pembacaan koordinat aktif kartu (`photoCoordsMap` / `meta`), perhitungan `dateText`, panggilan `/api/timemark/manual-edit` (`applyToFolder: false, eraseBehindBox: true`), feedback status, dan `refreshSinglePhotoCard(...)`.
  2. Pada baris **Photo Bottom Controls** (`3609-3657`), tambahkan tombol kompak **`🧹 Hapus`** berdampingan dengan tombol `LaMa AI` dan `Edit Timemark` (`disabled={isActionLoading}`, tooltip *"Hapus tanggal lama/objek tepat di posisi kotak tanggal kartu ini via LaMa AI"*).
- **Verifikasi:** `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"`.

### Task 2 — Build Vite & Uji Integritas Backend (`npm run build` + Cek Endpoint)
- **Target:** Frontend `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx`
- **Langkah:**
  1. Jalankan `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` untuk memastikan nol galat sintaks JSX / bundling Vite.
  2. Verifikasi silang kontrak payload `/api/timemark/manual-edit` di `run_desktop_webview.py` (`4790-5135`) menerima semua field dari `handleEraseBehindCard`.

---

## Mitigasi Risiko
- **Zero Regression Modal & Drag Box:** Modal `Edit Timemark` (`processSingleWithManual`), tombol `LaMa AI` kartu, dan `InlineTimemarkBox` drag-save tetap bekerja seperti semula tanpa perubahan kontrak backend.
- **Ruang Tombol Kartu Sempit:** Label dibuat ringkas (`🧹 Hapus`) dengan padding kompak agar `LaMa AI`, `🧹 Hapus`, dan `Edit Timemark` (serta `↩️ Asli` / `✂️` bila ada) tetap muat rapi pada lebar kartu 3 kolom.
