# PLAN — Bagian M+N: Ukuran Teks Tanggal (Output 04 + Semua Overlay Preview)

**Tanggal:** 2026-11-20 | **Status:** ✅ SELESAI (M1–M4; N3 disetujui User 2026-11-20) — belum di-commit
**Sumber data:** 3 subagent (frontend, pixel PTLS, audit engine) + inspeksi langsung bug zoom

---

## Goal

1. **(M)** Teks tanggal di JPG hasil edit `04_photos_edited` = **3,05% tinggi terlihat** (kalibrasi asli User: 24px pada foto tampil 788px).
2. **(N)** Semua overlay preview (zoom modal, modal editor, kartu galeri) menampilkan teks **proporsional** sama seperti hasil akhir (WYSIWYG). Bug User: "ukuran teks berubah menjadi BESAR saat mode zoom di kartu foto".

---

## Akar Masalah & Bukti

### 1. EM vs glyph terlihat (Bagian M — output 04 terlalu kecil)
- Kalibrasi Bagian I: User mengukur teks TERLIHAT 24px pada foto tampil 788px = 3,05%.
- Kode memakai 0,0305 sebagai **EM ratio**; EM 9px hanya menghasilkan glyph terlihat 7px (cap height sekitar 0,78 EM).
- Hasil ukur pixel PTLS (6 foto BOO + RADIO_BOO): glyph nyata **2,33%** tinggi gambar | pill 8px = 2,67% | posisi teks (xPos+3, yPos+3) sudah diterima User.
- Kesimpulan: output sekitar **25% lebih kecil** dari target User.

### 2. Overlay CSS fixed-px, tidak proporsional terhadap gambar (Bagian N — bug zoom)
| Overlay | Lokasi GalleryPanel.jsx | Font sekarang | Tinggi gambar tampil | EM efektif |
|---|---|---|---|---|
| Zoom modal | baris 3738 | clamp(14px, 1.8vw, 24px) | 78vh (599-1123px) | 2,1-4,0% — di 1366x768: 24px/599px = 4,0% (paling besar — bug yang dilaporkan) |
| Modal editor | baris 998 | 9.5px fixed | 300px | 3,17% |
| Kartu galeri | baris 284 | clamp(9px, 7px+0.2vw, 12px) | 290px (large) / 220px (normal) | 2,38-2,94% |
| Target output M1 | — | — | — | EM 4% = glyph 3,05-3,12% |

Karena font overlay fixed-px sementara tinggi gambar berubah (zoom = 78vh), teks zoom membesar saat zoom — persis keluhan User, sekaligus penyebab persepsi "hasil 04 lebih kecil dari kartu".

**Target tunggal:** glyph terlihat = 3,05-3,12% tinggi gambar (EM ratio 0,040) — sama di output, zoom modal, modal editor, dan kartu galeri, di semua resolusi/viewport.

---

## Daftar Task Berurutan

### M1 — Ratio EM engine: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py:52-59, 107-113`
- `DATE_FONT_WIDTH_RATIO = 0.0305` → `0.040`: date_font_size(300) = 12px (glyph sekitar 9,4px = 3,12%), date_font_size(3048) = 121px (3,10%). Font 12 tetap < 28 → tanpa stroke, gaya tidak berubah.
- Update assert: `date_font_size(300) == 12`; range 3048: `118 <= x <= 124`.
- Update komentar baris 52-55 (jelaskan EM vs glyph) + `03_vault_docs/Feature_Specs_and_Rules.md` (wajib per catatan baris 55).
- Verifikasi: import module (assert jalan) + py_compile.

### M2 — draw_textbox top-align + pill expand: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py:1089-1101`
- `ty = sy1 + ((box_h - th) // 2) - bbox[1]` (baris 1101) → `ty = sy1 + pad_y - bbox[1]`. Jaga posisi yang sudah diterima User: teks top = yPos+2 (delta maks 1px). WAJIB: tanpa ini, font 12 di band OCR 8px menghasilkan centering negatif (teks keluar pill).
- Pill expand: `sy2 = max(sy2, sy1 + th + 2*pad_y)` — pill band OCR 8px harus membesar menutupi glyph 9,4px.
- Lebar pill otomatis via fit_w (sudah ada). Menyerap rencana posisi (top-align) yang tersisah dari Bagian L.
- Verifikasi: py_compile + scratch draw (M3).

### N1 — Zoom modal WYSIWYG: `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx:3722-3748` (bug yang dilaporkan User)
- Tambah ref + ResizeObserver (atau onLoad + resize listener) pada img zoom → state `zoomImgH`.
- `fontSize: clamp(14px, 1.8vw, 24px)` → `Math.max(9, Math.round(zoomImgH * 0.04))` px (EM = 4% tinggi gambar tampil = sama dengan output M1). Fallback sebelum terukur: 24px.
- Hanya teks tanggal; label koordinat X/Y (fontSize 8px, baris 983) tidak diubah.
- Verifikasi: npm build + buka zoom modal, teks proporsional saat resize jendela.

### N2 — Modal editor preview: `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx:998`
- `fontSize: 9.5px` → `12px` (gambar selalu tampil 300px → EM 4% = konsisten dengan output).
- Verifikasi: buka modal editor, teks 12px pada gambar tampil 300px.

### N3 — Kartu galeri proporsional: `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx:284`
- `clamp(9px, calc(7px + 0.2vw), 12px)` → `Math.round(dualCardHeight * 0.04)` px (large 290 → 12px; normal 220 → 9px).
- **PERINGATAN:** mengubah tampilan overlay kartu (aturan lama "kartu jangan diubah"). Alasan: data membuktikan overlay fixed-px tidak mungkin jadi acuan benar (bug zoom + selisih 2,38-4,0% antar overlay). WYSIWYG = satu-satunya cara "kartu = hasil" di semua layar. ✅ **Disetujui User 2026-11-20** ("n3 ikut").
- Verifikasi: npm build + kartu large/normal menampilkan teks 12px/9px konstan.

### M3 — Verifikasi scratch (TIDAK menimpa PTLS/tes/asli)
- Salin clean PTLS ke %TEMP%, draw dengan box dari meta.json: glyph 9,0-9,6px (3,0-3,2%), teks top di rentang yPos+1..yPos+3, pill >= glyph+4px — 6 foto (BOO + RADIO_BOO x 0/50/100). File asli tidak disentuh.
- `python -m py_compile` untuk 4 file engine; import module (assert jalan).
- `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` cek galat JSX.
- User verifikasi visual: buka zoom modal → teks tanggal tampak sama besar relatif terhadap foto seperti hasil 04.

### M4 — Dokumentasi (saat eksekusi)
- `PLAN.md`, `PROGRESS.md`, `03_vault_docs/Changelog_dan_Bugfix.md` (Bagian M+N), `03_vault_docs/Feature_Specs_and_Rules.md`.

---

## Mitigasi Risiko

1. **N3 mengubah tampilan kartu** — bila User menolak, drop N3; M1+M2+N1+N2 tetap benar dan konsisten (output, zoom, modal editor).
2. **ResizeObserver kecil (N1)** — aman; fallback 24px sebelum terukur.
3. **Pergeseran posisi teks maks 1px** vs posisi yang diterima (yPos+3 → yPos+2) — diverifikasi M3, tak terlihat pada tampilan 788px (sekitar 2,5px).
4. **Teks melebar** dari 34% ke sekitar 45% lebar — pill mengikuti fit_w (mekanisme ada), aman.
5. **Jam dinas & koordinat GPS** punya ratio sendiri (0,056 / 0,048) — TIDAK disentuh; hanya tanggal.
6. **DILARANG build biner** — hanya py_compile + npm build frontend; build `SintelisUtility.exe` tetap manual oleh User.

---

## Keputusan Default ( ambigu → pilih aman )

- Target 3,05% tinggi terlihat (kalibrasi User sendiri), EM 0,040, diterapkan seragam: M1+M2+N1+N2+N3 (WYSIWYG penuh). N3 menyandang flag "ubah tampilan kartu" untuk persetujuan eksplisit User.
- Dilarang membuat salinan cadangan `PLAN.md.bak-*` / `PROGRESS.md.bak-*` (riwayat aman di git + vault).
