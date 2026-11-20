# PROGRESS.md — Bagian J: Posisi Vertikal Teks Tanggal Sinkron Kartu

> Rencana lengkap: `PLAN.md` (Bagian J). Aturan kerja: `AGENTS.md`.
> Status: **SELESAI** (2026-11-20). Sisa: uji tampilan nyata di aplikasi oleh User.

**Putusan User (2026-11-20):** ukuran font sudah sesuai, tetapi posisi teks tanggal di
hasil edit folder 04 tidak sama dengan kartu foto.

**Akar masalah (terverifikasi):** ada tiga definisi posisi di engine —
`get_text_box()` (`y1=0.735h`, `y2=0.82h`) dipakai fallback `locate_date_box()`,
`_standard_date_box()` (`y=240/300`) dipakai kotak mask LaMa, dan jalur Tempel Tanggal (`yPos`
meta, default 220). Akibatnya mask LaMa tidak sebaris dengan teks, dan teks fallback
tergambar **229 px** (di-center dalam box `y2=0.82h`) sedangkan kartu di **~221 px**.

**Putusan arah:** posisi fallback = kartu (`220/300`), kotak gambar = kotak mask LaMa.

---

## Tahap 1 — Samakan posisi fallback

- [x] **J1** `edit_timemark_ide1.py` — `_standard_date_box()`:
  - [x] `y1 = int((240 / 300.0) * h)` → **`y1 = (220 * h) // 300`**
        (aritmetika bulat; `int(220/300*300)` = **219**, bukan 220)
  - [x] docstring: "220/300 dari atas" + acuan kartu
  - [x] assert `_standard_date_box(300, 300)[:2] == (14, 220)`
  - [x] `locate_date_box()` fallback memakai `_standard_date_box()` (bukan `get_text_box()`)
  - [x] `get_text_box()` ditandai DEPRECATED (tidak dihapus; tidak ada pemakai lain)
  - [x] X tetap `0.047` (`int(300*0.047)` = 14 = `14/300` kartu)

## Tahap 2 — Verifikasi

- [x] **J2** `%TEMP%\j2_check.py` — foto abu 300×300 tanpa guide:
      `locate_date_box` → `(14, 220, 158, 235)` stage `stage_fallback`;
      glyph atas fallback **224** (sebelum 229), Tempel Tanggal **223**, kartu ~221
- [x] **J3** `%TEMP%\j3_check.py` — salinan aset `OTB 1 ER MASENG`: `0/50/100.jpg`
      glyph y = `yPos + 3` (meta 250 → 253; x 24 → 24), ukuran 300×300; asli tidak berubah
- [x] **J4** `py_compile edit_timemark_ide1.py run_desktop_webview.py` → rc 0; tidak ada build biner

## Tahap 3 — Dokumentasi

- [x] **J5** `Feature_Specs_and_Rules.md`, `Dashboard.md`, `Changelog_dan_Bugfix.md`,
      `PLAN.md`, `PROGRESS.md`

---

# Bagian I: Ukuran Font Cap Fisik (SELESAI 2026-11-20)

**Putusan User (2026-11-20):** kartu foto/specs sudah pas; hanya hasil edit setelah Tempel
Tanggal ke folder 04 yang harus mengikuti ukuran tersebut.

**Rasio final:** `DATE_FONT_WIDTH_RATIO = 0.0305` (preview kartu: 24px / 788px).
Target pipeline 300×300 → **9px** (9/300 = 3,00% karena pembulatan integer).

---

## Tahap 1 — Kunci acuan kartu dan normalisasi

- [x] **I0** ukur acuan kartu: `GalleryPanel.jsx:3734` `clamp(14px, 1.8vw, 24px)` → 24px
      pada viewport 1920×1080; foto tampil `78vh` ≈ 788px (screenshot User) → `24/788 = 0.0305`.
      Diukur dari kode + geometri (aplikasi tidak dijalankan).
- [x] **I0b** verifikasi normalisasi `TARGET_PX = 300` (`auto_crop_collages.py`):
  - [x] `300×300` dipakai langsung (cache `:497-504`)
  - [x] persegi bukan `300×300` di-resize LANCZOS ke `300×300` (`:508`)
  - [x] non-persegi ditandai `PERLU CROP`, tidak auto-crop (`:476-490`)
  - [x] crop manual dinormalisasi ke `300×300` (`run_desktop_webview.py:5049`)
  - [x] Step 4 membaca `03_photos_cropped_temp` (`run_desktop_webview.py:3632`)
- [x] **I0c** jalur Tempel Tanggal/manual ditutup:
  - [x] `_normalize_stamp_source()` (baru, `run_desktop_webview.py:159`) me-resize clean
        persegi bukan 300 → `300×300` in-memory; clean asli tidak ditimpa
  - [x] clean non-persegi tidak dipaksa resize; dicatat `PERLU CROP` di log
  - [x] output manual `0/50/100.jpg` = `300×300` (bukti `%TEMP%\i3_check.py`)

## Tahap 2 — Samakan engine cap fisik

- [x] **I1** `edit_timemark_ide1.py:52` — `0.038` → **`0.0305`**
  - [x] komentar diperbarui; assert `date_font_size(300) == 9`; rentang `88..96` untuk 3048
  - [x] batas minimum/maksimum `9..160` dipertahankan
  - [x] semua jalur cap memakai `date_font_size()` (`:1073`, `:1961`, `fast_update:359`)
  - [x] `BatchDateEditorPanel.jsx` preview `3.8cqw` → `3.05cqw`

## Tahap 3 — Verifikasi cap folder 04

- [x] **I2** `py_compile` 4 file OK; self-check `date_font_size(300)==9`, `(3048)==92`;
      `%TEMP%\i2_check.py`: sumber cap 300×300, output 300×300, non-persegi tidak diresize
- [x] **I3** `%TEMP%\i3_check.py`: salinan aset `OTB 1 ER MASENG` (clean 3048×3048) →
      `0/50/100.jpg` = 300×300; 8 berkas asli byte+mtime identik (tidak ditimpa)

## Tahap 4 — Dokumentasi

- [x] **I4** `Feature_Specs_and_Rules.md`, `Dashboard.md`, `Changelog_dan_Bugfix.md`,
      `PLAN.md`, `PROGRESS.md`

---

## Perintah verifikasi cepat

```powershell
# 1. rasio engine harus 0.0305
Select-String -Path "01_scripts_pendukung\web-app\timemark_engine\edit_timemark_ide1.py" `
  -Pattern "DATE_FONT_WIDTH_RATIO ="

# 2. self-check import engine
& "C:\Python314\python.exe" -c "from timemark_engine.edit_timemark_ide1 import date_font_size; assert date_font_size(300) == 9"

# 3. Python syntax
& "C:\Python314\python.exe" -m py_compile `
  "01_scripts_pendukung\web-app\timemark_engine\edit_timemark_ide1.py" `
  "01_scripts_pendukung\web-app\run_desktop_webview.py"

# 4. akhir
git status --short; git diff --stat
```

## Catatan penting

- Kartu foto/spec tidak diubah (hanya preview Batch Date Editor yang disamakan).
- Target engine: `DATE_FONT_WIDTH_RATIO = 0.0305`; cap 300×300 = 9px.
- **Dilarang** membuat `PLAN.md.bak-*` / `PROGRESS.md.bak-*` (AGENTS.md revisi 2026-11-20).
- Uji hanya di salinan folder; jangan menimpa `IMO` atau `tes\2026-11-15\edit`.
- Belum diuji: tampilan nyata di aplikasi (UI) — menunggu uji User.
