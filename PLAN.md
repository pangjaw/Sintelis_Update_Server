# PLAN: Perbaikan Bug Folder BTP BD Luar Tim_1 & Optimasi Konsensus Step 4

## 1. Goal
1. Mencegah terbentuknya folder kembar `04_photos_edited\BTP BD\...` (di luar `Tim_1\`) saat menjalankan Edit Tanggal / Edit Timemark sebelum `Tim_1` terbentuk atau dari foto di luar `03_export_foto`.
2. Mempercepat Step 4 menjadi **0 detik fase `[Consensus]`** dengan menghilangkan pra-pemindaian `_collect_folder_consensus` yang hasilnya (`consensus_gy1`) sudah tidak terpakai oleh mode aktif `paddle_ocr` / `lama_ai`.

*(Catatan: Kategori `WAYSTATION 1 TAHUNAN`, `3 BULANAN`, dan `6 BULANAN` dipertahankan ketat/spesifik tanpa fallback agar foto antar-periode tidak tertukar. Rencana fitur Timemark Foto Kosongan tetap diarsipkan di `03_vault_docs/Changelog_dan_Bugfix.md` untuk nanti.)*

---

## 2. Akar Masalah & Bukti
1. **Folder Kembar `04_photos_edited\BTP BD\...` di Luar `Tim_1` (`run_desktop_webview.py`):**
   - Bukti disk `WS 1 TAHUNAN BOP BTT MSG 2025\04_photos_edited`: `BTP BD\WAYSTATION\WS S23 BOP\date.txt` dibuat pukul `18:02:38` (2 detik sebelum `Tim_1` pukul `18:02:40`), lalu `0/50/100.clean.jpg`, `meta.json`, dan `0/50/100.jpg` ikut ter-copy ke sana.
   - **Pemicu (baris 4828–4834 `_handle_timemark_manual_edit`):** Saat `04_photos_edited\Tim_1` belum ada di disk, `if os.path.isdir(os.path.join(photos_edited, tim_group)):` bernilai `False`, sehingga masuk ke `else: out_target = os.path.join(photos_edited, asset_rel, fname)` (tanpa `Tim_1`) dan menulis `date.txt` (baris 4981–4985).
   - **Prioritas Terbalik (baris 4818–4823):** `cand_out` mengecek root `photos_edited\BTP BD\...` lebih dulu daripada `Tim_1`.
   - **Efek Domino (baris 4455–4467 & 4495–4498 `_handle_timemark_process_single`):** Loop `for alt_t in ["", "Tim_1", ...]` menyalin semua hasil edit ke folder yatim `alt_t == ""`.
2. **Pra-Pemindaian Konsensus Sia-Sia di Step 4 (`edit_timemark_ide1.py`):**
   - `_collect_folder_consensus` (baris 2384) menjalankan PaddleOCR ke seluruh foto untuk menghitung `consensus_gy1`, dan baris 2551–2596 membaca ulang `.txt`/`meta.json` + `Image.open`.
   - Padahal `consensus_gy1` hanya dibaca oleh `locate_date_box()` (baris 1266) yang sudah menjadi *dead code* (tidak pernah dipanggil). Mode aktif `process_image()` (baris 1868–1986) menjalankan OCR sendiri + *sibling fallback* langsung lewat `sibling_box` (baris 1882–1910).

---

## 3. Daftar Task Berurutan

### Task 1: Perbaiki Resolusi Output `Tim_1` & Sinkronisasi di `run_desktop_webview.py`
- **File Target:** `01_scripts_pendukung/web-app/run_desktop_webview.py` (`_handle_timemark_process_single` baris ~4454–4467 & ~4494–4499; `_handle_timemark_manual_edit` baris ~4817–4835 & ~4980–4988).
- **Rincian:**
  1. Di `_handle_timemark_manual_edit` (baris 4818–4834):
     - Prioritaskan `cand_out` dalam urutan `tim_group`, `"Tim_1"`, `"Tim_2"`, baru paling akhir root tanpa `Tim_N` (bila tidak ada folder `Tim_*`).
     - Pada `if not out_target:`, **selalu arahkan ke `Tim_1` (`tim_group or "Tim_1"`)** ketika tidak dalam mode custom `source_dir & target_dir` — jangan jatuh ke root `photos_edited\BTP BD\...`.
     - Pada penulisan `date.txt` (baris 4981): tulis ke `os.path.join(photos_export, asset_rel)` **hanya** jika `os.path.isdir(photos_export)` dan `os.path.abspath(photos_export) != os.path.abspath(photos_edited)` (serta tidak berada di dalam `photos_edited`), lalu tulis ke `os.path.dirname(out_target)`.
  2. Di `_handle_timemark_process_single` (baris 4455 & 4495):
     - Hapus `""` dari loop sinkronisasi `alt_t` (`["Tim_1", "Tim_2", "Tim_3", "Tim_4"]`), agar proses dari `Tim_1` tidak pernah menyalin file ke folder yatim di root `04_photos_edited\BTP BD\...`.
- **Verifikasi:** `py -3.11 -m py_compile 01_scripts_pendukung/web-app/run_desktop_webview.py`.

### Task 2: Hilangkan Pra-Pemindaian Sia-Sia `[Consensus]` di `edit_timemark_ide1.py`
- **File Target:** `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (baris ~2384 dan baris ~2551–2596).
- **Rincian:**
  1. Hapus/lewati pemanggilan `_collect_folder_consensus(input_dir, all_jpgs)` di baris 2384 (`folder_consensus = {}`, cetak log `[Consensus] Dilewati (on-the-fly sibling fallback aktif)`).
  2. Hapus/lewati blok pencarian `consensus_gy1` berulang di baris 2551–2596 (`consensus_gy1 = None`), karena `process_image()` tidak memakai `consensus_gy1` dan sudah melakukan *sibling fallback* otomatis lewat `sibling_box` (`.txt` / `meta.json`) di baris 1882–1910.
- **Verifikasi:** `py -3.11 -m py_compile 01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` + cek import & `process_image`.

---

## 4. Mitigasi Risiko
- **Zero Regression:** Mode `BatchDateEditorPanel` (`if source_dir and target_dir:` di baris 4611) tetap menghasilkan struktur 3-folder tanpa `Tim_N` seperti biasa; dan *sibling fallback* (`sibling_box`) di `process_image` saat OCR gagal tetap bekerja penuh.
