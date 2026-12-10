# AGENTS.md — SOP Sintelis_Update_Server

Ikuti SOP ini saat mulai sesi, menangani bug, update, atau fitur baru.

## Tahap A — Planner: analisis dan rencana

1. Baca bagian relevan saja (`grep` / `read_file` ±30 baris). Jika perlu, pakai maksimal 2–3 subagent investigasi. Jangan buat skrip percobaan berulang (`probe_v*.py`).
2. Jika perlu keputusan user, tanya dan tunggu jawaban **sebelum menulis rencana**. Untuk detail teknis lain, pilih default aman sesuai kode.
3. Tulis ulang `PLAN.md` di root (maks. ~150–200 baris): tujuan, akar masalah dan bukti, task berurutan (file, rentang baris, verifikasi), mitigasi. Reset `PROGRESS.md` dengan checkbox, path, dan perintah verifikasi tiap task. Untuk `write_file`, pakai `Overwrite: true` atau `overwrite=True`. Jangan pakai `del /f` atau buat `PLAN.md.bak-*` / `PROGRESS.md.bak-*`.
4. Tambah entri teratas di `03_vault_docs/Changelog_dan_Bugfix.md`: tanggal, gejala/permintaan, akar masalah.
5. Jika user meminta analisis/rencana saja, laporkan hasil lalu berhenti. Selain itu, langsung delegasikan ke **Hy4 Flash Free** (`opencode/hy4-flash-free`). Suruh baca Tahap B dan C di `AGENTS.md` sebelum eksekusi. Laporkan analisis dan delegasi. Planner tidak mengedit kode produksi.

## Tahap B — Eksekutor: implementasi dan verifikasi

1. Baca `PROGRESS.md`, bagian task aktif di `PLAN.md`, dan kode target sebelum `patch`. Jangan baca seluruh plan atau file besar seperti `run_desktop_webview.py`.
2. Kerjakan 2–3 task berurutan per giliran, maksimal 3. Verifikasi tiap perubahan: `python -m py_compile` untuk Python, build Vite sesuai aturan di bawah untuk frontend. Tandai `[x]` di `PROGRESS.md` setelah task lulus.
3. Jika menemukan error, **segera lapor ke user dan planner**: task, pesan error, pemicu, bukti, dampak. Jeda task terkait; task independen boleh lanjut dalam batas giliran.
4. Planner segera analisis dan revisi `PLAN.md` (solusi dan verifikasi). Sesuaikan `PROGRESS.md` bila perlu; pertahankan status task lulus yang tidak terdampak. Beri tahu eksekutor. Eksekutor baca revisi, terapkan, dan verifikasi.
5. Berhenti setelah maksimal 3 task. Laporkan hasil, `git diff --stat`, task tersisa, dan beban context. Beri peringatan jika perlu `/new` di Discord.

## Tahap C — Penutupan

1. Pastikan semua task di `PROGRESS.md` berstatus `[x]`.
2. Lengkapi entri `03_vault_docs/Changelog_dan_Bugfix.md` (solusi, file, hasil verifikasi). Perbarui `03_vault_docs/Dashboard.md`; perbarui `Feature_Specs_and_Rules.md` atau `Architecture.md` bila alur fitur/arsitektur berubah.
3. Laporkan `git status --short` dan `git diff --stat`.

## Referensi — baca bagian relevan saja

- `03_vault_docs/Architecture.md`: WebView2, resident daemon, Update Server `8085`, Cloudflare, LaMa/Sibling Consensus, PDF.
- `03_vault_docs/Feature_Specs_and_Rules.md`: dinasan aset, Multi-Tim, nama file, watermark, Photo Splitting, SAP, ekspor/merge.
- `03_vault_docs/Update_SOP.md`: `SintelisUtility.exe`, pengujian rilis, auto-updater.
- `03_vault_docs/Hardware_Setup.md`: `setup_ai_hardware.py`, CUDA/CPU ONNX, larangan DirectML, SSD cache LaMa.
- `GEMINI.md`: Zero Assumptions, Zero Regression, KISS/YAGNI, etika coding.

## Build dan rilis

- **Dilarang** menjalankan `build_and_deploy.bat`, `python build_release.py`, atau `pyinstaller build_exe.spec` (`WinError 32`). User menjalankan build biner manual.
- Build yang boleh dijalankan agen: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` untuk cek frontend Vite.
