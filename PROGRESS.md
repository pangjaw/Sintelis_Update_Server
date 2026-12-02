# PROGRESS

Sumber rencana: [PLAN.md](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/PLAN.md)

- [x] **Task 1:** Perbaiki rumus `get_folder_consensus_coordinates()` di `run_desktop_webview.py` agar membaca tepi atas YOLO (`yc - bh / 2.0`), bukan `yc` tengah kotak.
  - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py` & cek koordinat pada `ZP 10A BTT-BOP`.
- [x] **Task 2:** Ubah `_handle_timemark_batch_update_date()` di `run_desktop_webview.py` agar menjalankan OCR per-foto (`y_override=None` saat input mentah, mirip Step 4 Pipeline) + sibling fallback pasca-folder + fast-path `.clean.jpg` hanya dari `src_folder`.
  - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py`.
- [x] **Task 3:** Set default output path ke `04_photos_edited` di `BatchDateEditorPanel.jsx` dan pastikan `scan_deep_photo_subfolders()` melewati `norm_target` (`04_photos_edited`) serta menyaring `.clean.jpg` agar tidak muncul duplikat.
  - Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` & `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py`.
- [x] **Task 4:** Verifikasi koordinat & inspeksi visual hasil uji sampel (`ZP 10A BTT-BOP`, `ZP 10B BTT`, `ZP 10C MSG`) bersih setara Step 4 Pipeline.
