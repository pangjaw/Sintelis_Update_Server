# PROGRESS — Bagian V: Semua aktivitas menu Timemark & Berkas muncul di log

**Tanggal:** 2026-11-20 | **Status:** Menunggu konfirmasi User untuk mulai eksekusi (Tahap B)

---

## Checklist Task

- [x] **V1 — Consensus pakai label + progres per foto** ✅ 2026-11-20
  - File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (`_collect_folder_consensus` 2169–2194, pemanggil 2293)
  - Ubah: label `0/50/100.txt` dibaca dulu, OCR hanya bila label tidak ada; print `[PROGRESS] i/total` + ringkasan per folder + total waktu
  - Verifikasi: py_compile rc 0; fase consensus 153 foto < 5 s di `%TEMP%`, log tampil

- [x] **V2 — Reset folder dengan progres** ✅ 2026-11-20
  - File: sama (2265–2286)
  - Ubah: print `[Reset] Menghapus <n> folder…` + `[PROGRESS] i/n` per folder dihapus
  - Verifikasi: py_compile rc 0 + uji salinan `%TEMP%`

- [x] **V3 — Heartbeat anti-diam di `run_cmd`** ✅ 2026-11-20
  - File: `timemark_engine/pipeline_runner.py` (80–180)
  - Ubah: thread pengawas, 20 s tanpa output → `⏳ <step> masih berjalan… <elapsed>s`, ulang tiap 15 s
  - Verifikasi: py_compile rc 0 + uji `python -c "import time; time.sleep(70)"` → ≥3 baris heartbeat

- [x] **V4 — Penanda progres di 3 script** ✅ 2026-11-20
  - File: `export_pdf_foto.py`, `scheduler.py`, `merge_pdf_foto.py`
  - Ubah: `[PROGRESS] i/total` per item utama
  - Verifikasi: py_compile rc 0 tiap file + progress bar naik bertahap

- [x] **V5 — Log daemon ke file** ✅ 2026-11-20
  - File: `run_desktop_webview.py` (126–132)
  - Ubah: `stdout/stderr` daemon → `logs/resident_daemon.log`; `add_log` saat spawn
  - Verifikasi: `logs/resident_daemon.log` terisi saat daemon crash

- [x] **V6 — Dokumentasi & penutup** ✅ 2026-11-20
  - `03_vault_docs/Changelog_dan_Bugfix.md` + `Dashboard.md`
  - Laporan akhir: `git status --short` + `git diff --stat`

---

## Bukti Kunci (ringkas)

- `_collect_folder_consensus` (`:2169`) meng-OCR **semua** foto tanpa satu pun print → 153 × 10,8 s ≈ 27 menit diam
- Daemon `58253` mati (`connection refused`); spawn `paddle_worker.py` diukur **10,8 s**/foto
- Progress % hanya naik dari `[PROGRESS] x/y` / `[x/y]` (`pipeline_runner.py:92`); fase tanpa penanda = 0% terus
- `export_pdf_foto.py`, `scheduler.py`, `merge_pdf_foto.py`, `edit_timemark_ide1.py` tanpa penanda `[PROGRESS]`
- Daemon di-spawn dengan `stdout/stderr=DEVNULL` (`run_desktop_webview.py:128-129`) → crash tak terlihat

## Catatan Eksekusi

- Maks 2–3 task per giliran (V1 → V2 → V3, lalu V4 → V5 → V6)
- DILARANG: build biner, commit, `.bak-*`, menimpa folder `tes\`
- Tidak perlu build frontend (tidak ada perubahan JSX)
- Setelah patch: User restart daemon `58253` + `run_dev`, lalu ulangi Step 4 dari UI
