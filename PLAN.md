# PLAN — Fix Filter `top_entries` Scan (`171 -> 57 Folder`) & Deteksi Output `Tim_1..Tim_3` di Baris 2

## Goal
1. Memastikan `scan_deep_photo_subfolders()` saat memindai root `Foto/` **hanya** memindai folder input asli (`03_export_foto` -> 57 folder), tidak ikut memasukkan `03_export_foto_updated` maupun `04_photos_edited` (`57 + 57 + 57 = 171 Folder`).
2. Memastikan Baris 2 Output pada tab `🗓️ Ganti Tanggal Foto` mendeteksi hasil Step 4 di dalam `04_photos_edited\Tim_1\...`, `Tim_2\...`, `Tim_3\...` serta menampilkan `dstFolder` aslinya (bukan `0 / 3 Foto Selesai`).

---

## Akar Masalah & Bukti (`run_desktop_webview.py` & Tangkapan Layar)
1. **Bug #1 — `top_entries` Melewati Filter `skip_wrappers` & `norm_target` ([`run_desktop_webview.py:3120-3134`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L3120-L3134)):**
   - Saat memindai `10. OKTOBER\Foto`, `os.listdir(norm_folder)` menghasilkan 3 cabang langsung (`03_export_foto`, `03_export_foto_updated`, `04_photos_edited`).
   - `top_entries` **hanya menyaring `ignored_dirs`**, sehingga `03_export_foto_updated` dan `04_photos_edited` dilemparkan langsung sebagai `branch_root` ke `_scan_single_branch()`. Filter `dirs[:]` di dalam `_scan_single_branch` hanya menyaring anak folder (`BTP BD`), tidak pernah menyaring `branch_root` itu sendiri — menghasilkan **`171 Folder`** (`3 × 57`) di UI!
2. **Bug #2 — `cand_dst` Baris 2 Belum Mengecek Subfolder `Tim_1..Tim_4` ([`run_desktop_webview.py:2983-2993`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L2983-L2993)):**
   - Karena Step 4 menyimpan ke `04_photos_edited\Tim_1\BTP\...` (`Tim_2`, `Tim_3`), pengecekan `cand_dst1..3` hanya mencari path flat `norm_target\BTP\...`, sehingga Baris 2 tetap tertulis `0 / 3 Foto Selesai`.
3. **Bug #3 — Root Wrapper Parser (`line 2938`):** `03_export_foto_updated` belum masuk root-wrapper di parser `parts` (`line 2938`) seandainya dipindai langsung, serta `BatchDateEditorPanel.jsx` menampilkan fallback string `{targetDir}\{asset.cleanRel}` alih-alih `asset.dstFolder`.

---

## Daftar Task Berurutan

1. **Task 1 — Saring `top_entries` + Tambah Cek `Tim_1..Tim_4` di `scan_deep_photo_subfolders()` (`run_desktop_webview.py`)**
   - Target: [`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L2893-L3135)
   - Perubahan:
     - Terapkan filter `skip_wrappers` (`03_export_foto_updated`, `03_photos_cropped_temp`, dan `04_photos_edited`/`04_foto_edited` saat `norm_folder` memuat `03_export_foto`/`03_photos_export`) dan `norm_target` **pada `top_entries` juga** sebelum `executor.map(_scan_single_branch, top_entries)`!
     - Pada parser `parts` (`line 2938`), masukkan `"03_export_foto_updated"` ke wrapper yang di-strip.
     - Pada lookup `cand_dst` (`lines 2983-2993`), ikut periksa `Tim_1`, `Tim_2`, `Tim_3`, `Tim_4` di dalam `norm_target` dan simpan `tim` yang ditemukan (`local_assets["tim"]` dan `dstFolder`).
   - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py`.

2. **Task 2 — Tampilkan `asset.dstFolder` di Baris 2 `BatchDateEditorPanel.jsx` & Build**
   - Target: [`BatchDateEditorPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx#L1980-L2010)
   - Perubahan: Tampilkan `{asset.dstFolder || `${targetDir}\\${asset.tim ? asset.tim.replace(/\s+/g, '_') + '\\' : ''}${asset.cleanRel || asset.relDir}`}` pada header Baris 2 Output, dan verifikasi `npm run build`.
