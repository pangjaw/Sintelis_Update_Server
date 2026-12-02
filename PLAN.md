# PLAN — Update Menu "🗓️ Ganti Tanggal Foto" dengan Mode LaMa GPU

## Goal
Memperbaiki dan meng-upgrade menu **`🗓️ Ganti Tanggal Foto`** ([`BatchDateEditorPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx)) serta endpoint backend-nya ([`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py)) agar **benar-benar berfungsi menghapus tanggal lama dan menulis tanggal baru secara fisik ke file JPG** dengan kecepatan **Resident Daemon LaMa GPU**.

---

## Akar Masalah & Bukti Audit Kode Saat Ini

1. **Bug Fatal Virtual Layer — Output JPG Kosong Tanpa Tanggal Baru (`edit_timemark_ide1.py:2471-2509` & `2135-2146`):**
   - Pada mode `paddle_ocr` / `lama_ai` (maupun `erase_behind_box`), `process_image()` sengaja menerapkan *Virtual Layer* (hanya menyalin `<stem>.clean.jpg` bersih tanpa membakar teks baru ke `output_path`), karena mengasumsikan nanti ada tahap `Merge PDF` / `Tempel Tanggal`.
   - Menu **`Ganti Tanggal Foto`** tidak punya tahap `Merge PDF` maupun `Tempel Tanggal` dan UI Baris 2 menampilkan langsung file JPG output — akibatnya memilih **LaMa AI** justru menghasilkan **foto kosong tanpa tanggal baru** di folder tujuan maupun di pratinjau UI.

2. **Tidak Memakai Resident Daemon GPU (`run_desktop_webview.py:5848-5887`):**
   - `_handle_timemark_batch_update_date()` menjalankan `subprocess.run("edit_timemark_ide1.py", ...)` **satu per satu secara sekuensial per foto** (~15–25s/foto karena cold-load PyTorch + PaddleOCR + LaMa), tidak pernah memanggil `_ensure_resident_daemon()` ataupun `/process_image` (`~0.5–1.5s/foto`).
   - Request HTTP POST juga berjalan sinkron tanpa endpoint status/progres sehingga UI membeku pada batch puluhan–ratusan foto.

3. **Menutupi Kegagalan OCR & Cache UI Basi (`run_desktop_webview.py:3528-3552, 5890-5932`):**
   - `_handle_timemark_batch_update_date()` menghapus `.unedited` dan menimpa `"needCorrection": False` walau `stage == "stage_fallback"`, serta tidak menyertakan hasil OCR saudara dalam satu folder saat memproses foto mentah.
   - `_handle_timemark_photos` membangun `cache_key` dari `targetDir` alih-alih `targetFolder` (`line 3534 vs 3551`), dan `_handle_timemark_batch_update_date` **tidak memanggil `_invalidate_timemark_photos_cache()`**, membuat Baris 2 Output tetap menampilkan status lama selama 120 detik.

4. **Kekurangan UI `BatchDateEditorPanel.jsx` (`lines 7-18, 45-130, 1927-1956`):**
   - `formatDateIndo` (`line 17`) menghasilkan format tanpa koma (`Senin, Agu 04 2026`, bukan `Senin, Agu 04, 2026`) dan **belum mendukung input/penambahan jam (`HH:MM`)** secara opsional.
   - `BatchTimemarkEditorModal` belum memiliki checkbox `eraseBehindBox` dan kartu Baris 2 belum memiliki tombol cepat **`🧹 Hapus`** (`eraseBehindBox: true` + `bakeStamp: true`) seperti `GalleryPanel.jsx`.

---

## Daftar Task Berurutan

1. **Task 1 — Dukungan `bake_stamp=True` untuk Mode LaMa di Engine & Daemon GPU**
   - Target:
     - [`edit_timemark_ide1.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py#L2135-L2182) (`process_image`, `erase_behind_box`, blok simpan `2470-2555`, dan CLI `--bake-stamp` di `main()`)
     - [`timemark_resident_service.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/timemark_resident_service.py#L169-L220) (`/process_image` menerima `bake_stamp`)
   - Perubahan:
     - Saat `bake_stamp=True` dan `timemark_text` tidak kosong: tetap simpan `<stem>.clean.jpg` bersih (clean base untuk edit ulang cepat), **bakar langsung teks tanggal baru (`draw_textbox(..., no_bg=True)`)** ke `output_path`, set `"baked": True` di `meta.json`, dan biarkan status `stage_fallback` / `.unedited` / `ocrFailed: True` tercatat jujur bila OCR gagal tanpa koordinat override.
     - Default `bake_stamp=False` agar Pipeline utama (`Step 4`) & `GalleryPanel` tidak berubah sama sekali (*Zero Regression*).
   - Verifikasi: `py -3.11 -m py_compile` pada kedua file Python.

2. **Task 2 — Batch Engine LaMa GPU + Progress Polling + Perbaikan `manual-edit` & Cache (`run_desktop_webview.py`)**
   - Target: [`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L3350-L3568) (`_handle_timemark_photos`, `_handle_timemark_manual_edit` baris `4823-4965`, `_handle_timemark_batch_update_date` baris `5744-5943`, plus route GET `/api/timemark/batch-date-status`)
   - Perubahan:
     - Aktifkan `_ensure_resident_daemon()`, eksekusi fast-path `_stamp_clean_photo_direct()` jika `<stem>.clean.jpg` valid & koordinat sama, atau jalankan lewat Resident Daemon GPU (`/ocr` 2-fase + konsensus saudara satu folder -> `/process_image` dengan `bake_stamp=True`) via `ThreadPoolExecutor(max_workers=2)`. Fallback subprocess hanya jika daemon mati.
     - Jalankan proses batch asinkron dengan pelacakan progres `/api/timemark/batch-date-status` (`phase`, `done`, `total`, `currentFolder`, `processedFolders`, `processedPhotos`, `errors`).
     - Di `_handle_timemark_manual_edit` mode `sourceDir & targetDir`: teruskan `bake_stamp=True` ke `_try_daemon_process_image` & subprocess fallback, serta gunakan fast-path `_stamp_clean_photo_direct` jika `.clean.jpg` valid & tidak `erase_behind` & `bakeStamp` aktif.
     - Perbaiki `cache_key` `targetFolder` di `_handle_timemark_photos` dan panggil `_invalidate_timemark_photos_cache()` setelah batch maupun manual edit selesai; jangan sembunyikan `stage_fallback` sebagai `needCorrection: False`.
   - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py` & uji unit/smoke `/process_image` (`bake_stamp=True`) + cache invalidation.

3. **Task 3 — Update UI `BatchDateEditorPanel.jsx` (Jam Opsional, Format Baku, Progress Bar GPU, & `🧹 Hapus`)**
   - Target: [`BatchDateEditorPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx)
   - Perubahan:
     - Perbaiki `formatDateIndo` (`Senin, Agu 04, 2026`) + tambahkan kontrol **Opsi Jam (`HH:MM`)** (`Tanpa Jam` / `Jam Tetap` / `Jam Berurutan Otomatis mulai HH:MM per aset`), dan kirim `includeTime` / `startTime` / `timeMode` ke backend.
     - Tambahkan polling `/api/timemark/batch-date-status` dan progress bar GPU saat batch berjalan + auto-refresh (`refresh=1`) setelah selesai.
     - Tambahkan checkbox **`🧹 Hapus objek/tulisan lama di belakang posisi tanggal (LaMa AI)`** (`eraseBehindBox`) di `BatchTimemarkEditorModal` serta tombol **`🧹 Hapus`** langsung pada kartu Baris 2 (`bakeStamp: true, eraseBehindBox: true`), dengan label mesin default **LaMa AI GPU (Cepat)**.
   - Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` (wajib lulus bebas galat JSX).

---

## Mitigasi Risiko
- **Zero Regression Pipeline Utama & Galeri Utama:** `bake_stamp` hanya aktif saat diminta eksplisit oleh endpoint `BatchDateEditor` (`batch-update-date` & mode `sourceDir+targetDir` pada `manual-edit`), sehingga *Virtual Layer* di `04_photos_edited` (`Step 4` & `GalleryPanel`) tetap utuh.
- **Restart Daemon GPU (`timemark_resident_service.py`):** Setelah Task 1–2 diterapkan, daemon GPU lama (`58253`) harus dimatikan/di-restart agar endpoint `/process_image` mengenali parameter `bake_stamp`.
