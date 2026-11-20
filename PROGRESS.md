# PROGRESS — Bagian T: Tempel Tanggal Jadi Putih-Pol os

**Tanggal:** 2026-11-20 | **Status:** ✅ SELESAI (O1 + O3 + O4; O2 opsional sengaja dilewat) — Tahap C selesai

Rencana tertunda lain: Bagian O (LaMa) — sudah dieksekusi sebelumnya.

---

## Checklist Task

- [x] **O1 — Perbaiki pad_x (1 baris)** ✅ 2026-11-20
  - File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (baris 1089)
  - Ubah: `pad_x = 0 if no_bg else max(6, int(w * 0.012))` → `pad_x = max(6, int(w * 0.012))`
  - Verifikasi: `python -m py_compile` rc 0 + test Tempel Tanggal di salinan %TEMP% (foto tidak putih-polos, pill hitam ada)

- [x] **O2 — (opsional) Buat padding default di no_bg** ⏭️ 2026-11-20 (sengaja dilewat — O1 sudah cukup)
  - File: sama (baris 1089)
  - Ubah: `pad_x = 6 if no_bg else max(6, int(w * 0.012))`
  - DEFAULT: O1 saja cukup

- [x] **O3 — Verifikasi scratch** ✅ 2026-11-20
  - Salin folder 03_export_foto + 04_photos_edited ke `%TEMP%\zp22b_test`
  - Jalankan LaMa → lalu klik Tempel Tanggal di UI salinan
  - Target: foto tidak putih-polos, pill hitam + blur tetap, meta `needCorrection: false`

- [x] **O4 — Dokumentasi & penutup** ✅ 2026-11-20
  - `03_vault_docs/Changelog_dan_Bugfix.md`: lengkapi entri Bagian T
  - Laporan akhir: `git status --short` + `git diff --stat`

---

## Bukti Kunci (ringkas)

- `draw_textbox` default call Tempel Tanggal pakai `no_bg=True` → `pad_x=0` → box terlalu sempit → glyph hilang di foto terang
- LaMa (`no_bg=False`) tetap normal karena pakai pad_x
- 22 foto di batch tes kena bug ini setelah O1 sebelumnya

## Catatan Eksekusi

- Maks 2-3 task per giliran (O1 → O3 → O4)
- DILARANG: build biner, membuat .bak-*, menimpa folder tes/
- Setelah O1, User restart daemon lalu proses ulang dari UI
