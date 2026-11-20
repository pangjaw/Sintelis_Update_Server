# PROGRESS.md — Bagian H: Seleksi Aset via Centang di Galeri

> Rencana lengkap: `PLAN.md`. Aturan kerja: `AGENTS.md` (maks 2–3 task per giliran).
> Status: **BELUM DIEKSEKUSI** — menunggu konfirmasi User.

**Aturan kunci dari User (19/11/2026):**
- Ide 2 dipilih: **centang per aset** di galeri, **default centang semua**.
- Aset ter-uncheck → dilewati di **Step 4 (edit timemark)** dan **Step 5 (merge PDF)**.
- **TIDAK ADA auto-skip.** Aset yang sudah selesai tetap **diproses ulang** saat pipeline
  dijalankan kembali. Centang adalah satu-satunya penentu.
- Step 1–3 (ekstraksi, normalisasi 300×300, tanggal, jadwal) tetap memproses **semua** berkas.

**Sudah selesai di luar Bagian H (jangan diulang):**
- Bagian A, B, C, D (D4 pending), E (E4 pending), F.
- Bagian G: G1–G4 selesai (auto-crop mati, normalisasi semua kategori, idempoten).
  **G5–G9 masih pending** (label UI "Kolase Terpotong", uji `04_photos_edited`, dokumentasi).

---

## Tahap 1 — Sumber kebenaran seleksi

- [x] **H1** `timemark_engine/selection_filter.py` (baru) + `logs/photo_selection.json`
      menyimpan **daftar excluded** (bukan daftar terpilih), default kosong = semua diproses.
  - [x] verifikasi: `py_compile` exit 0
  - [x] verifikasi: berkas tidak ada → `is_selected()` selalu `True` (self-test `python selection_filter.py`)

## Tahap 2 — Gerbangi Step 4

- [x] **H2** `edit_timemark_ide1.py:2282` — `continue` untuk aset ter-exclude;
      argumen baru `--exclude-file` (`:2165-2179`)
  - [x] verifikasi: `py_compile` exit 0
  - [x] verifikasi: 1 aset di-uncheck → tidak muncul di `04_photos_edited` (`%TEMP%\h2_check.py`)
  - [ ] regresi: `--tim-filter` lama tetap bekerja (baris tidak diubah; belum diuji runtime)
- [x] **H3** `fast_update_timemark.py:150,236` — mode Fast Update ikut menghormati exclude
  - [x] verifikasi: `py_compile` exit 0

## Tahap 3 — Gerbangi Step 5

- [x] **H4** `merge_pdf_foto.py` — saring `asset_entries` sebelum cari foto; `--exclude-file`;
      semua aset ter-exclude → `skipped: no selected asset`, **bukan** `failed`
  - [x] verifikasi: `py_compile` exit 0
  - [x] verifikasi: PDF semua aset ter-exclude → `skipped` (`%TEMP%\h4_check.py`)
  - [x] regresi: mode `--file` kini exit 0 bila ada `skipped` (sama dengan mode batch `:1891`)

## Tahap 4 — Rantai parameter

- [x] **H5** `pipeline_runner.py` — `sel_args` otomatis dari `<export_root>/logs/photo_selection.json`
      (bila ada) ke step4/fast/step5. Tanpa parameter berantai baru.
  - [x] verifikasi: `py_compile` exit 0
- [x] **H6** `run_desktop_webview.py` — endpoint `GET/POST /api/timemark/selection`
      (start tidak perlu `excludeFile`: runner baca berkas sendiri)
  - [x] verifikasi: `py_compile` exit 0
  - [ ] verifikasi: kirim seleksi dari app → `logs/photo_selection.json` terisi (uji User)

## Tahap 5 — UI galeri

- [x] **H7** `GalleryPanel.jsx` — checkbox per aset (default checked), baris redup bila
      tidak dipilih, tombol "Pilih semua / Kosongkan" (aset terfilter), counter "N dipilih"
  - [x] verifikasi: build Vite lulus
  - [ ] verifikasi: uncheck 1 aset di app → baris redup, counter berkurang (uji User)
- [x] **H8** DIBATALKAN — tidak perlu ubah `TimemarkModule.jsx`; seleksi dibaca runner dari berkas.

## Tahap 6 — Verifikasi

- [x] **H9** uji pada **salinan** di `%TEMP%` (folder asli tidak disentuh)
  - [x] 1 aset di-uncheck → tidak muncul di `04_photos_edited` (`h2_check.py`)
  - [x] semua aset PDF di-uncheck → merge `skipped`, bukan gagal (`h4_check.py`)
  - [x] tanpa berkas seleksi → `sel_args` kosong = perilaku lama
  - [ ] pipeline penuh dari app (uji User)
- [x] **H10** dokumentasi: `Dashboard.md`, `Changelog_dan_Bugfix.md`

---

## Perintah verifikasi cepat

```powershell
# compile semua file yang akan disentuh
& "C:\Python314\python.exe" -m py_compile `
  "01_scripts_pendukung\web-app\timemark_engine\selection_filter.py" `
  "01_scripts_pendukung\web-app\timemark_engine\edit_timemark_ide1.py" `
  "01_scripts_pendukung\web-app\timemark_engine\fast_update_timemark.py" `
  "01_scripts_pendukung\web-app\timemark_engine\merge_pdf_foto.py" `
  "01_scripts_pendukung\web-app\timemark_engine\pipeline_runner.py" `
  "01_scripts_pendukung\web-app\run_desktop_webview.py"

# jangan berubah
Select-String -Path "01_scripts_pendukung\web-app\timemark_engine\edit_timemark_ide1.py" `
  -Pattern "DATE_FONT_WIDTH_RATIO ="
Select-String -Path "01_scripts_pendukung\web-app\timemark_engine\auto_crop_collages.py" `
  -Pattern "cropped_img|total_collages_cropped \+="

# frontend
cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"

# akhir
git status --short; git diff --stat
```

## Catatan penting

- **Jangan** menambahkan auto-skip "sudah selesai" — User secara eksplisit menolaknya.
- **Jangan** menyimpan daftar "terpilih". Simpan **excluded** agar default = semua diproses
  dan aset baru otomatis ikut.
- Unit seleksi = **folder aset** (0/50/100), bukan per berkas foto.
- **Jangan** mengubah `DATE_FONT_WIDTH_RATIO` (tetap `0.038`); auto-crop tetap mati.
- Uji hanya di salinan folder; jangan menimpa `IMO` atau `tes\2026-11-15\edit`.
