# PROGRESS

Sumber rencana: [PLAN.md](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/PLAN.md)

- [ ] **Task 1:** Tambah dukungan `bake_stamp=True` untuk mode LaMa AI di `edit_timemark_ide1.py` dan `timemark_resident_service.py` (simpan `.clean.jpg` + bakar teks tanggal baru langsung ke output JPG tanpa mengubah Virtual Layer default).
  - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\timemark_engine\edit_timemark_ide1.py 01_scripts_pendukung\web-app\timemark_engine\timemark_resident_service.py`.
- [ ] **Task 2:** Migrasikan `_handle_timemark_batch_update_date` & `_handle_timemark_manual_edit` (`sourceDir & targetDir`) di `run_desktop_webview.py` ke Resident Daemon LaMa GPU + konsensus saudara + async progress `/api/timemark/batch-date-status` + perbaikan `targetFolder` cache & status `ocrFailed`.
  - Verifikasi: `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py` + smoke test endpoint.
- [ ] **Task 3:** Perbarui UI `BatchDateEditorPanel.jsx` (format tanggal baku + opsi jam `HH:MM`, progress bar GPU polling, checkbox `eraseBehindBox` di modal & tombol cepat `🧹 Hapus` di kartu hasil).
  - Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"`.
