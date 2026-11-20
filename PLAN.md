# PLAN — Bagian T: Tempel Tanggal Jadi Putih-Pol os (pad_x=0 saat no_bg=True)

**Tanggal:** 2026-11-20 | **Status:** Menunggu konfirmasi User untuk eksekusi  
**Kasus:** Klik "Tempel Tanggal" lewat UI → hasil foto jadi putih-polos.

## Gejala
Proses LaMa sudah berhasil (dari O1 sebelumnya). Tapi saat klik "Tempel Tanggal" di UI: foto terang jadi putih-polos, hilang pill hitam blur + hitam belakang.

## Akar Masalah & Bukti
`draw_textbox` di `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`:
- Baris 1085: `fit_stroke = 1 if font_size >= 28 else 0`
- Baris 1089: `pad_x = 0 if no_bg else max(6, int(w * 0.012))`
- Default call ke `draw_textbox(..., no_bg=True)` saat Tempel Tanggal (line 2065-2066).
- Hasil: `pad_x=0` → `fit_w = tw` → `sx2 = min(w, sx1 + fit_w)` → box terlalu sempit → glyph menempel ke tepi kanan, hilang di foto terang.

`no_bg=False` (LaMa) pakai pad_x normal → pill hitam + blur tetap.

## Dampak
Foto-foto yang sudah di-edit LaMa (22 foto di batch tes) kena bug ini saat Tempel Tanggal.

## Daftar Task Berurutan
### O1 — Perbaiki pad_x (1 baris)
File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`
- Baris 1089: `pad_x = 0 if no_bg else max(6, int(w * 0.012))` → `pad_x = max(6, int(w * 0.012))` (hapus kondisi no_bg, pakai default aman)
- Verifikasi: `python -m py_compile` rc 0 + test Tempel Tanggal di salinan %TEMP% (foto tidak putih-polos, pill hitam ada).

### O2 — (opsional) Buat padding default di no_bg
Baris 1089: tambah `pad_x = 6 if no_bg else max(6, int(w * 0.012))`
- DEFAULT: O1 saja cukup.

### O3 — Verifikasi scratch
Salin folder 03_export_foto + 04_photos_edited ke `%TEMP%\zp22b_test`.
Jalankan LaMa → lalu klik Tempel Tanggal di UI salinan.
Target: foto tidak putih-polos, pill hitam + blur tetap, meta `needCorrection: false`.

### O4 — Dokumentasi
`03_vault_docs/Changelog_dan_Bugfix.md`: lengkapi entri Bagian T.
Laporan akhir: `git status --short` + `git diff --stat`.

## Mitigasi Risiko
1. Patch 1 baris kecil (hapus kondisi no_bg) — risiko regresi rendah.
2. no_bg=True hanya dipakai di Tempel Tanggal (bukan LaMa).
3. DILARANG build biner, commit, .bak-*, timpa folder tes/.
4. User restart daemon setelah patch.

## Status Rencana Lain
Bagian O (fix _read_yolo_label) sudah dieksekusi sebelumnya. Bagian M+N (font size + WYSIWYG) selesai sesi lain. Ini Bagian T independen.
