# PROGRESS — Bagian W: Tanggal lama tidak terhapus + output turun ke 300px

**Tanggal:** 2026-11-21 | **Status:** Menunggu konfirmasi User untuk mulai eksekusi (Tahap B)

Aset kasus: `ZP 12B BTT` (50), `ZP 13 MSG` (0,50), `ZP 14C CCR-MSG` (0,50), `ZP 20A BTT-MSG` (0,50).
Aset kontrol: `ZP 10B BTT`, `ZP 20B BTT`.

---

## Checklist Task

- [x] **W1 — Guard kualitas + retry mask lebih lebar**
  - File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (2054–2059)
  - Ubah: ukur residu `gray>205` dalam box+dilate 6; jika >3% glif → `lama_inpaint` ulang dengan box dilebarkan (`pad_up=box_h`, `pad_down=max(4,box_h//3)`, `pad_right=max(8,int(box_w*0.08))`); gagal → `diffuse_fill` + `needCorrection: true`
  - Verifikasi: py_compile rc 0; residu `12B 50` 30% → <5% di `%TEMP%`

- [x] **W2 — Padding mask ikut tinggi glif**
  - File: sama (`lama_inpaint` 1012–1016)
  - Ubah: `max(4,int(rw*0.015))` → `max(6,int((x2-x1)*0.06))`; `max(4,int(rh*0.015))` → `max(6,int((y2-y1)*0.45))`
  - Verifikasi: pad_y 300px = 7, 4160px = 99; alamat tidak ikut terhapus

- [x] **W3 — Ujung kanan pakai `full_box`**
  - File: sama (2033–2044)
  - Ubah: bila `full_box[2] > box[2]` dan guard lolos → `x2 = full_box[2]`
  - Verifikasi: tinta `x159..173` (13 MSG) hilang

- [ ] **W4 — Label salah tidak diwariskan**
  - File: sama (`_write_yolo_label` 1817, baca saudara 1839–1848)
  - Ubah: bila W1 gagal → tulis ulang `N.txt` dengan box final atau hapus label
  - Verifikasi: run ulang di `%TEMP%`, box benar & residu tidak kembali

- [ ] **W5 — Stop downscale ke 300px saat cap**
  - File: `run_desktop_webview.py` (`_normalize_stamp_source` 188–201, `_stamp_clean_photo_direct` 221)
  - Ubah: hapus resize foto; skala hanya template cap
  - Verifikasi: `ZP 20A BTT-MSG\0.jpg` output 4160×4160, bukan 300

- [ ] **W6 — Dokumentasi & penutup**
  - `03_vault_docs/Changelog_dan_Bugfix.md` + `Dashboard.md`
  - Laporan akhir: `git status --short` + `git diff --stat`

---

## Bukti Kunci (ringkas)

- `12B 50`: mask y 206–222, tanggal asli y 193–207 → **89,5% glif tanggal masih >205**; residu dalam box 480→145 px
- `13 MSG 0`: residu malah naik 655→749 px; box x2=158 (53% lebar), tinta sampai x≈165
- `14C 50`: 195 px tinta di `x>283` tidak dibersihkan → dua tanggal
- `20A BTT-MSG 0`: sumber 4160 → output **300×300** (`_normalize_stamp_source` LANCZOS)
- `.clean.jpg` selalu lebih baru dari hasil → hipotesis clean basi **ditolak**
- Output = clean byte-identik = by design (virtual layer); cacat ada di clean base

## Catatan Eksekusi

- Maks 2–3 task per giliran (W1 → W2 → W3, lalu W4 → W5 → W6)
- DILARANG: build biner, commit, `.bak-*`, menimpa folder `tes\`
- Setelah patch: User restart daemon `58253` + `run_dev`, lalu proses ulang dari UI
- Bagian V (log & progres) tertunda; ringkasan ada di `PLAN.md` bagian akhir
