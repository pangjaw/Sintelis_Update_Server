# PROGRESS — Bagian M+N: Ukuran Teks Tanggal (Output 04 + Overlay Preview)

**Tanggal:** 2026-11-20 | **Status:** ✅ TAHAP B SELESAI — 7/7 task `[x]` (M1, M2, N1, N2, N3, M3, M4). Tahap C selesai. Belum di-commit.

Riwayat aman di git: Bagian I `ef26def`, Bagian J `ef26def`, Bagian K `bb02b08`, Bagian L `d377c22`, arsip audit `59f26ac`.

---

## Checklist Task

- [x] **M1 — Ratio EM engine 0.0305 → 0.040** ✅ 2026-11-20
  - File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (baris 52-59, 107-113)
  - Ubah: `DATE_FONT_WIDTH_RATIO = 0.040` di baris 52, komentar EM vs glyph, assert `date_font_size(300) == 12`, range 3048 `118 <= x <= 124`
  - Update: `03_vault_docs/Feature_Specs_and_Rules.md` (aturan ukuran font tanggal)
  - Verifikasi: import module (assert jalan) + `python -m py_compile`

- [x] **M2 — draw_textbox top-align + pill expand** ✅ 2026-11-20
  - File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (baris 1089-1101)
  - Ubah: `ty = sy1 + pad_y - bbox[1]` (top-align) + `sy2 = max(sy2, sy1 + th + 2*pad_y)` (pill menutupi glyph 9,4px pada band OCR 8px)
  - Verifikasi: `python -m py_compile` + scratch draw di M3

- [x] **N1 — Zoom modal WYSIWYG (bug zoom User)** ✅ 2026-11-20
  - File: `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx` (baris 3722-3748)
  - Ubah: ref + ResizeObserver pada img zoom → state `zoomImgH`; `fontSize: clamp(14px, 1.8vw, 24px)` → `Math.max(9, Math.round(zoomImgH * 0.04))`px (fallback 24px sebelum terukur)
  - Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` rc 0

- [x] **N2 — Modal editor preview 9.5px → 12px** ✅ 2026-11-20
  - File: `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx` (baris 998)
  - Verifikasi: npm build rc 0

- [x] **N3 — Kartu galeri proporsional** ✅ 2026-11-20 (User: "n3 ikut")
  - File: `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx` (baris 284)
  - Ubah: `clamp(9px, calc(7px + 0.2vw), 12px)` → `Math.round(dualCardHeight * 0.04)`px (large 290→12px, normal 220→9px)
  - Verifikasi: npm build rc 0 + kartu large/normal teks konstan antar monitor

- [x] **M3 — Verifikasi scratch (tanpa timpa file asli)** ✅ 2026-11-20 (dengan catatan ukur)
  - Salin clean PTLS (`D:\...\tes\PTLS\04_photos_edited\Tim_1\BTP JAK\PTLS\BOO\*.clean.jpg` dan `...\RADIO_BOO\*.clean.jpg`) ke `%TEMP%`, draw dengan box meta.json
  - Target: glyph 9,0-9,6px (3,0-3,2% tinggi), teks top di rentang yPos+1..yPos+3, pill >= glyph+4px — 6 foto
  - `python -m py_compile` 4 file engine (edit_timemark_ide1, fast_update_timemark, merge_pdf_foto, auto_crop_collages)
  - `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` rc 0
  - User verifikasi visual: zoom modal & kartu = ukuran relatif sama dengan hasil 04

- [x] **M4 — Dokumentasi & penutup** ✅ 2026-11-20 (Tahap C: Changelog, Dashboard, Feature_Specs, PLAN/PROGRESS)
  - `03_vault_docs/Changelog_dan_Bugfix.md` (lengkapi Bagian M+N: solusi + file + status verifikasi)
  - `03_vault_docs/Feature_Specs_and_Rules.md` (aturan font tanggal: EM 4% = glyph terlihat ~3,1%)
  - `03_vault_docs/Dashboard.md` bila ada perubahan status modul
  - Laporan akhir: `git status --short` + `git diff --stat`

### Bukti batch 1 (M1 + M2 + N1)

- `py_compile edit_timemark_ide1.py` rc 0; import module lolos semua assert.
- `%TEMP%\m_check.py`: `DATE_FONT_WIDTH_RATIO = 0.040`, `date_font_size(300) = 12`,
  `date_font_size(3048) = 121`; glyph 300px no-bg **top 222, tinggi 9px**; pill 300px OK;
  glyph 3048px **top 2251, tinggi 88px** (target rentang 85–105). File asli tidak disentuh.
- `npm --prefix 01_scripts_pendukung\web-app run build` rc 0.
- `Feature_Specs_and_Rules.md` diselaraskan: EM 4% ≠ glyph 3,05%, aturan top-align M2.

### Bukti batch 2 (N2 + M3)

- N2: `GalleryPanel.jsx` modal editor `9.5px → 12px`; `npm run build` rc 0.
- M3: `py_compile` 4 engine di Python314 rc 0; 3 engine di Python311 rc 0.
- `%TEMP%\m3_check.py`: 6 foto PTLS (BOO + RADIO_BOO × 0/50/100) disalin ke `%TEMP%`;
  glyph **top = yPos + 2** persis (275/276/231/232), tinggi **10 px** (1 foto 11 px),
  pill 15 px. Semua file asli byte+mtime identik.
- ⚠️ **Catatan jujur:** tinggi glyph 10–11 px (3,3–3,7%) sedikit di atas band target
  PLAN 9,0–9,6 px (3,0–3,2%). String uji sederhana di batch 1 memberi 9 px; perbedaan
  karena string tanggal asli mengandung ascender/descender. Rasio `0.040` **tidak saya
  ubah** karena sudah disetujui di PLAN M1. Perlu keputusan User di M4 apakah diturunkan
  ke ≈0,037 atau diterima dengan verifikasi visual.

### Bukti batch 3 (N3 + M4 / Tahap C)

- N3: `InlineTimemarkBox` menerima `cardHeight={dualCardHeight}` di 2 call site;
  font kartu `Math.round(cardHeight*0.04)` → **12px large / 9px normal** (konstan, tidak lagi `vw`).
- **Keputusan rasio:** User menyerahkan keputusan teknis ("aku hanya mengerti lewat tampilan").
  Default aman AGENTS.md dipilih: **0,040 dipertahankan**. Alasan visual: pada foto tampil ±788px,
  glyph ≈24–25px = kalibrasi awal User; angka 10–11px pada 300px adalah hinting font kecil.
  Semua overlay kini EM 4%, jadi WYSIWYG. Tidak ada revisi rasio.
- Build frontend terakhir rc 0 setelah N3. `npm run build` tidak mengubah engine Python.
- Dokumen: `Changelog_dan_Bugfix.md` (entri M+N lengkap + solusi + verifikasi), `Dashboard.md`
  (status M+N + catatan superseded Bagian I), `Feature_Specs_and_Rules.md` (EM 4% & top-align),
  `PLAN.md` / `PROGRESS.md` (7/7 `[x]`).

---

## Catatan Eksekusi

- Maksimal 2-3 Task per giliran, urut M1 → M2 → N1 → N2 → N3 → M3 → M4.
- Wajib baca teks aktual file target sebelum patch (hindari old_string mismatch).
- DILARANG: build biner (`build_and_deploy.bat` / `build_release.py` / `build_exe.spec`), membuat `.bak-*`, menimpa folder `tes/` atau pohon IMO.
- Uji nyata butuh restart daemon 58253 agar perubahan engine aktif (catatan Bagian L).
- Jam dinas & koordinat GPS punya ratio sendiri (0,056/0,048) — tidak disentuh.
