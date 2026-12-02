# PROGRESS

Sumber rencana: [PLAN.md](file:///d:/02.%20Sintelis/UPT%20Resor Sintelis 1.21 Bogor/Server/Sintelis_Update_Server/PLAN.md)

- [x] **Task 1:** Saring `top_entries` dari `skip_wrappers`/`norm_target` (hilangkan duplikat `171 -> 57`), tambah `"03_export_foto_updated"` ke wrapper parser, dan cek `Tim_1..Tim_4` pada `cand_dst` di `scan_deep_photo_subfolders()` (`run_desktop_webview.py`).
  - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py`.
- [x] **Task 2:** Tampilkan `asset.dstFolder` asli (`04_photos_edited\Tim_N\...`) pada header Baris 2 di `BatchDateEditorPanel.jsx` dan verifikasi `npm run build`.
