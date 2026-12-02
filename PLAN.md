# PLAN — Perbaikan Akurasi LaMa GPU "Ganti Tanggal Foto" Agar Identik Step 4 Pipeline

## Goal
Membuat hasil inpainting & penggantian tanggal pada menu **`🗓️ Ganti Tanggal Foto`** identik presisi dan bersihnya dengan **Step 4 Pipeline (`edit_timemark_ide1.py`)** pada dataset `10. OKTOBER` maupun folder foto mentah lainnya.

---

## Akar Masalah & Bukti Empiris (Audit `IMO\2026\10. OKTOBER\Foto`)

Inspeksi visual pada `03_export_foto_updated\BTP BD\AXC\ZP 10A BTT-BOP\0.clean.jpg` & `50.jpg` dibandingkan `7. JULI\04_photos_edited\...\0.clean.jpg` + uji langsung `edit_timemark_ide1.process_image(y_override=None)` membuktikan 3 bug akar masalah:

1. **Bug Kritis #1 — `get_folder_consensus_coordinates()` Membaca `yc` (Tengah Kotak) sebagai `y1` (Tepi Atas) ([`run_desktop_webview.py:3176-3180`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L3176-L3180)):**
   - Pada `03_export_foto` (`10. OKTOBER`), terdapat **171 file label `.txt`** YOLO (`class xc yc bw bh`).
   - Baris `3178-3180` menghitung `y_val = int(round(yc * 300))` alih-alih `(yc - bh / 2.0) * 300` (bandingkan [`_read_yolo_label`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py#L1495)).
   - Koordinat meleset turun **+5..+6 px** (`230 -> 235`, `244 -> 249`), memotong tepat di tengah huruf tanggal lama sehingga LaMa menarik goresan vertikal putih di `0.clean.jpg` dan teks baru tercetak menimpa baris alamat.

2. **Bug Kritis #2 — Memaksakan 1 `y_override` ke Seluruh Foto Satu Folder Tanpa OCR Per-Foto ([`run_desktop_webview.py:5894-5932`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L5894-L5932)):**
   - Di `ZP 10B BTT` & `ZP 10C MSG`, posisi Y foto `0.jpg` (`228` / `244`) dan `50.jpg`/`100.jpg` (`243` / `229`) berbeda **~15 px**.
   - `_handle_timemark_batch_update_date()` mengambil `fallback_y` dari 1 foto dan memaksakannya sebagai `y_override` ke semua foto (`stage_0_override`, `manualEdit: True`), sehingga OCR individu dilewati dan `old_box`/`full_box` W3 terbuang.
   - Uji `process_image(..., y_override=None, bake_stamp=True)` pada `ZP 10A BTT-BOP\50.jpg` (`scratch/test_zp10a_50.jpg`) menghasilkan `clean.jpg` mulus dan teks identik 100% dengan Step 4 Pipeline (`7. JULI`).

3. **Bug #3 — Fast-Path `.clean.jpg` Tujuan Berisiko Memakai Ulang Basis Kotor Lama ([`run_desktop_webview.py:5914-5921`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L5914-L5921)):**
   - Saat memproses ulang dari sumber mentah (`03_export_foto`), fast-path masih mengecek `dst_folder/{stem}.clean.jpg` yang bisa berasal dari run cacat sebelumnya.

---

## Daftar Task Berurutan

1. **Task 1 — Perbaiki Rumus Y-Top & X-Left di `get_folder_consensus_coordinates()` (`run_desktop_webview.py`)**
   - Target: [`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L3170-L3196)
   - Perubahan: Gunakan `(yc - bh / 2.0) * 300` untuk `y_val` (dan jika `bw < 0.08`, terapkan `place_textbox_fixed_offset`) serta samakan snapping margin kiri standar (`14`).
   - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py` & uji langsung hasil `get_folder_consensus_coordinates` pada `ZP 10A BTT-BOP` harus menghasilkan `y ≈ 230` (bukan `235`).

2. **Task 2 — Samakan Deteksi Per-Foto & Sibling Fallback `_handle_timemark_batch_update_date()` dengan Step 4 Pipeline (`run_desktop_webview.py`)**
   - Target: [`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L5882-L5985)
   - Perubahan:
     - Jangan pre-fill `photo_y = fallback_y` sebelum mencoba deteksi per-foto! Kirim `y_override=None, x_override=None` kecuali bila `src_meta[fname]` valid *dan* `manualEdit is True` (atau sumber berasal dari `04_photos_edited` dengan `src_folder/{stem}.clean.jpg` valid).
     - Setelah semua foto di folder diproses via Daemon GPU (`y_override=None`, sehingga setiap foto memakai `stage_paddle_ocr` + `old_box` + `full_box` W3 presisi), jalankan pass kedua **hanya untuk foto yang gagal OCR (`stage_fallback` di `dst_folder/meta.json`)** memakai koordinat saudara valid di folder yang sama (atau `get_folder_consensus_coordinates()` yang sudah diperbaiki).
     - Fast-path `_stamp_clean_photo_direct()` hanya membaca `.clean.jpg` dari `src_folder` (sumber `04_photos_edited`), bukan dari `dst_folder` kotor lama.
   - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py`.

3. **Task 3 — Set Default Path Output ke `04_photos_edited` & Anti-Duplikat Scan (`BatchDateEditorPanel.jsx` & `run_desktop_webview.py`)**
   - Target:
     - [`BatchDateEditorPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx#L832-L839)
     - [`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L2893-L2904) (`scan_deep_photo_subfolders`)
   - Perubahan:
     - Ubah default `setTargetDir(baseRoot + '\\04_photos_edited')` menggantikan `\\03_export_foto_updated` saat `sourceDir` diset/berubah.
     - Di `scan_deep_photo_subfolders()`, lewati subfolder `norm_target` bila berada di dalam `norm_folder` (mencegah `Foto\04_photos_edited` ikut terpindai sebagai Foto Mentah di Baris 1) dan saring `.clean.jpg` dari `img_files`.
   - Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` & `py -3.11 -m py_compile`.

4. **Task 4 — Verifikasi Akurasi Visual, Output `04_photos_edited`, & Koordinat (`ZP 10A`, `ZP 10B`, `ZP 10C`) vs Step 4 Pipeline**
   - Jalankan simulasi proses Batch Date pada sampel `ZP 10A BTT-BOP`, `ZP 10B BTT`, `ZP 10C MSG` ke direktori uji terisolasi (tanpa merusak data user), verifikasi `meta.json` (`yPos=228..230` & `243..244` sesuai foto masing-masing, `stage_paddle_ocr`, `baked=True`), scan tidak menduplikasi `04_photos_edited`, dan periksa visual hasil `.clean.jpg` + output JPG bersih tanpa garis putih.

---

## Mitigasi Risiko
- **Tidak mengubah perilaku Pipeline Step 4:** Perbaikan hanya menyentuh `get_folder_consensus_coordinates()` (mengubah bug `yc` ke `yc - bh/2`) dan alur `_handle_timemark_batch_update_date()` di `run_desktop_webview.py`.
- **Restart Aplikasi:** User perlu me-restart `run_desktop_webview.py` (daemon tidak perlu diubah bila sudah versi terbaru) sebelum memproses ulang `10. OKTOBER\03_export_foto_updated`.
