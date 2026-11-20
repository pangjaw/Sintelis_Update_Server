# PLAN.md — Sintelis Timemark

> Rencana aktif: **Bagian I — sinkronisasi hasil edit folder 04 ke preview kartu aktif** (2026-11-20).
> Status: **SELESAI** — rincian bukti di `PROGRESS.md`.
> Riwayat A–H ringkas di bawah.
> Detail historis lengkap: `03_vault_docs/Changelog_dan_Bugfix.md`.

---

## 🎯 Goal Bagian J — Sinkronisasi Posisi Teks Tanggal (2026-11-20)

**Ukuran font sudah sesuai (Bagian I selesai), tetapi posisi vertikal teks tanggal di hasil
edit folder 04 berbeda dengan preview kartu aktif.**

Kartu tidak diubah; kartu adalah sumber acuan posisi.

---

## 🔍 Akar Masalah & Bukti

### Bukti 1 — Posisi default kartu vs engine fallback

**Kartu** (`GalleryPanel.jsx:3729-3730`):
```jsx
top: `${((zoomPhoto.yPos ?? 220) / 300) * 100}%`,
left: `${((zoomPhoto.xPos ?? 14) / 300) * 100}%`,
```
Default: **y=220, x=14** (koordinat 300px).

**Engine fallback** (`edit_timemark_ide1.py:62-66`):
```python
def _standard_date_box(w: int, h: int) -> tuple[int, int, int, int]:
    """Fallback area baris tanggal pada posisi Timemark standar (240/300 dari atas)."""
    y1 = int((240 / 300.0) * h)
    x1 = int(w * 0.047)
```
Default: **y=240, x=14.1** (koordinat 300px).

**Selisih Y = 20px** (engine 20px lebih bawah dari kartu pada foto 300×300).

### Bukti 2 — Jalur posisi engine

Engine memakai multi-stage detection (`locate_date_box`, line 1153):
1. Custom collage guide → posisi dari guide collage
2. Red/Yellow guide → posisi dari garis panduan merah/kuning
3. Cyan guide → posisi dari garis cyan
4. Folder consensus → median posisi dari foto lain di folder yang sama
5. OCR → posisi dari bounding box teks terdeteksi
6. **Fallback** → `_standard_date_box()` (y=240/300)

Jika deteksi guide/OCR gagal, fallback dipakai. Fallback ini yang menyebabkan selisih 20px.

---

## 📋 Daftar Task Berurutan

### Tahap 1 — Samakan posisi fallback engine dengan kartu

- [x] **J1** `edit_timemark_ide1.py:62` — posisi Y fallback `240/300` → **`220/300`**.
  - Sebelum: `y1 = int((240 / 300.0) * h)`
  - Sesudah: `y1 = (220 * h) // 300` (aritmetika bulat; `int(220/300*300)` = 219)
  - Docstring diperbarui: "220/300 dari atas" + acuan kartu; assert `_standard_date_box(300,300)[:2] == (14, 220)`.
  - Tambahan hasil analisa: `locate_date_box()` fallback kini memakai `_standard_date_box()`
    (bukan `get_text_box()` dengan `y2 = 0.82h`) supaya kotak gambar = kotak mask LaMa.
  - X tetap `0.047` (sudah cocok dengan kartu `14/300 = 0.0467`).

### Tahap 2 — Verifikasi posisi

- [x] **J2** `%TEMP%\j2_check.py`: foto abu 300×300 tanpa guide → `locate_date_box` =
      `(14, 220, 158, 235)` stage `stage_fallback`; glyph atas **224** (sebelum 229);
      jalur Tempel Tanggal **223**; kartu ~221.
- [x] **J3** `%TEMP%\j3_check.py`: salinan aset `OTB 1 ER MASENG` → `0/50/100.jpg` glyph
      y = `yPos + 3` (meta 250 → 253), x = 24, ukuran 300×300; berkas asli tidak berubah.
- [x] **J4** `py_compile` `edit_timemark_ide1.py` + `run_desktop_webview.py` rc 0; tidak ada build biner.

### Tahap 3 — Dokumentasi

- [x] **J5** update `Feature_Specs_and_Rules.md`, `Dashboard.md`,
      `Changelog_dan_Bugfix.md`, `PROGRESS.md`.

---

## 🛡️ Mitigasi Risiko

| Risiko | Mitigasi |
|:--|:--|
| Guide detection override fallback | Fallback hanya dipakai jika semua deteksi gagal; guide detection tetap diprioritaskan |
| Foto dengan guide posisi berbeda | Guide detection tetap memakai posisi guide; perubahan hanya pada fallback |
| Posisi kartu berubah di masa depan | Fallback engine mengikuti kartu; jika kartu berubah, engine ikut diubah |
| Build biner terpicu | Tidak menjalankan `build_and_deploy.bat` / `pyinstaller` (AGENTS.md §3) |

---

## ✅ Definisi Selesai Bagian J

1. Kartu tetap tidak berubah.
2. Engine fallback `_standard_date_box()` memakai **y=220/300** (sama dengan kartu).
3. Hasil edit folder 04 (tanpa guide) memiliki posisi Y teks tanggal ≈ 220px pada foto 300×300.
4. Scratch/reprocess lulus tanpa mengubah input asli.
5. `py_compile` lulus; tidak ada build biner.
6. Tidak ada commit dan tidak ada `*.bak-*`. — bukti: `git status --short`.

---

## 📌 Status Ringkas A–H

| bagian | isi | status |
|:--|:--|:--|
| A | 420 menit PDSE dihitung per HARI | ✅ selesai |
| B | Deteksi kolase multi-panel | ✅ selesai |
| C | Crop manual kolase via `ManualCropModal.jsx` | ✅ selesai |
| D | LaMa menghapus baris tanggal | ✅ selesai, **D4 pending** |
| E | Font timemark mengikuti spec kartu | ✅ selesai lewat Bagian I (rasio 0.0305) |
| F | Normalisasi 1:1 → 300×300 + penandaan kolase | ✅ selesai |
| G | Auto-crop dimatikan; normalisasi semua kategori | 🟡 G1–G4 selesai, G5–G9 pending |
| H | Seleksi aset via centang di galeri | ✅ selesai (2026-11-19) |
| I | Ukuran font cap fisik sinkron kartu | ✅ selesai (2026-11-20) |
| J | Posisi vertikal teks tanggal sinkron kartu | ✅ selesai (2026-11-20) |

**D4 pending** = fallback `diffuse_fill` masih meng-blur, menunggu keputusan User.
**E4 pending** = `BOX_HEIGHT_RATIO` 162 px vs pill asli 275 px, menunggu keputusan User.

---

## 🎯 Goal Bagian I

**Ukuran font yang ditempel ke JPG folder `04_photos_edited` harus mengikuti ukuran font
preview kartu yang sedang aktif.** Kartu tidak diubah.

User (2026-11-20): *"untuk kartu foto specs ukuran font sudah pas, tinggal hasil edit setelah
tempel tanggal di folder 4 disesuaikan dengan size ini"*.

---

## 🔍 Akar Masalah & Bukti

### Bukti 1 — Preview kartu aktif memakai piksel CSS tetap

`GalleryPanel.jsx:3734` memakai `fontSize: 'clamp(14px, 1.8vw, 24px)'`.
Pada screenshot User berukuran 1920×1080, ukuran CSS aktif = **24px** karena batas
maksimum clamp. Foto tampil sekitar **788×788px**, jadi rasio kartu = `24 / 788 = 3,05%`.

Modal menampilkan `cleanUrl` dengan overlay CSS; tanggal overlay bukan piksel JPG. Engine
folder 04 sekarang memakai `0.038`, yaitu 115px pada foto 3048px, atau sekitar 29,7px
saat ditampilkan pada lebar 788px.

Target kerja: `DATE_FONT_WIDTH_RATIO = 0.0305`.
Namun ukuran final wajib diverifikasi pada lebar foto modal aktual via DOM, bukan hanya
perkiraan screenshot. Screenshot memberi estimasi `24 / 788 = 3,05%`.

Karena pipeline menormalisasi input ke 300×300 sebelum Step 4, ukuran cap target utama:

```text
date_font_size(300) = int(300 × 0.0305) = 9px
9 / 300 = 3,00% aktual karena pembulatan integer
```

Angka pada resolusi lain hanya diagnostik; bukan target pipeline:

| lebar foto | font-size | lebar teks | % lebar foto |
|--:|--:|--:|--:|
| 3048 | 92 | diagnostik foto legacy | — |
| 1524 | 46 | diagnostik foto legacy | — |
| 900 | 27 | diagnostik foto legacy | — |
| 620 | 18 | diagnostik foto legacy | — |
| 400 | 12 | diagnostik foto legacy | — |
| 300 | 9 | target pipeline | — |

Rasio baru mengikuti preview kartu aktif; kartu tidak disentuh.

---

## 📋 Daftar Task Berurutan

### Tahap 1 — Kunci ukuran kartu dan resolusi pipeline

- [x] **I0** ukur lebar aktual foto pada modal kartu aktif melalui DOM/browser pada viewport
      target 1920×1080; catat `img.getBoundingClientRect().width` dan ukuran font computed.
  - Target awal: rasio sekitar `24px / 788px = 0.0305`.
  - Jika ukuran aktual berbeda, hitung ulang `DATE_FONT_WIDTH_RATIO = font_px / image_width_px`.
  - Jangan ubah kartu; kartu adalah sumber acuan.
- [x] **I0b** verifikasi aturan normalisasi `TARGET_PX = 300`:
  - `300×300` → dipakai langsung, tidak resize.
  - Persegi selain `300×300` → resize LANCZOS ke `300×300` di `03_photos_cropped_temp`.
  - Non-persegi → tidak auto-crop; tandai `PERLU CROP`.
  - Crop manual → hasil crop dinormalisasi ke `300×300` sebelum Step 4.
  - Step 4 normal mencari versi `03_photos_cropped_temp`; Fast Update menerima folder temp
    eksplisit. Verifikasi ukuran sumber aktual sebelum cap.
- [x] **I0c** tutup jalur Tempel Tanggal/manual edit langsung:
  - `run_desktop_webview.py:4437` tidak boleh langsung mencap `clean.jpg` beresolusi asli.
  - Sumber manual `clean.jpg` persegi selain `300×300` harus dinormalisasi ke scratch/temp
    `300×300` sebelum `_stamp_clean_photo_direct()`.
  - Sumber manual non-persegi harus ditolak/ditandai `PERLU CROP`, bukan dipaksa resize.
  - Output `04_photos_edited/[0,50,100].jpg` dari jalur ini wajib `300×300`.

### Tahap 2 — Samakan engine cap fisik dengan preview kartu

- [x] **I1** `timemark_engine/edit_timemark_ide1.py:52-59` — setelah I0, ubah
      `DATE_FONT_WIDTH_RATIO = 0.038` menjadi **`0.0305`**.
  - Ubah komentar dan assert utama: `date_font_size(300) == 9`.
  - Pertahankan batas minimum/maksimum `9..160`.
  - `run_desktop_webview.py:159-177` otomatis memakai `date_font_size()` melalui
    `draw_textbox`; tidak buat engine baru.

### Tahap 3 — Verifikasi cap folder 04

- [x] **I2** jalankan `py_compile`, self-check `date_font_size()`, dan render scratch.
  - Jangan menimpa `IMO` atau folder asli `tes`.
  - Ukur sumber Step 4: ukuran harus `300×300`; font-size harus `9px`.
  - Uji foto `300×300`, `3048×3048` yang dinormalisasi, dan non-persegi yang ditandai.
  - Pastikan `fast_update_timemark.py` ikut memakai helper yang sama.
  - Uji endpoint manual/bake dengan clean `3048×3048`; pastikan source scratch dan output
    menjadi `300×300`, font cap `9px`, bukan `92px`.

### Tahap 4 — Re-stamp dan dokumentasi

- [x] **I3** reprocess salinan folder 04 dengan alur tempel tanggal resmi; pastikan semua
      `0.jpg`, `50.jpg`, `100.jpg` yang diproses ulang memakai rasio 0.0305.
  - Verifikasi mtime/input asli tidak berubah.
  - Tampilkan perbandingan visual kartu vs hasil folder 04.
- [x] **I4** update `Feature_Specs_and_Rules.md`, `Dashboard.md`, dan changelog dengan
      screenshot kartu aktif serta nilai final `0.0305`.

---

## 🛡️ Mitigasi Risiko

| Risiko | Mitigasi |
|:--|:--|
| Foto hasil edit terlalu besar dibanding kartu | Pakai rasio terukur kartu aktif `0.0305`; kartu tidak disentuh |
| Cap lama belum berubah | Reprocess scratch/folder target lewat alur resmi; tidak menimpa input asli |
| Jalur stamping berbeda | `draw_textbox()` memakai helper `date_font_size()`; verifikasi jalur direct stamp dan fast update |
| Ukuran modal berubah menurut resolusi layar | I0 mengukur DOM pada viewport target; rasio tidak dikunci hanya dari screenshot |
| Foto Step 4 masih beresolusi asli | I0b + I2 memeriksa ukuran sumber sebelum stamping |
| Build biner terpicu | Tidak menjalankan `build_and_deploy.bat` / `pyinstaller` (AGENTS.md §3) |

---

## ✅ Definisi Selesai Bagian I

1. Kartu tetap tidak berubah.
2. Sumber Step 4 yang diproses terverifikasi `300×300`.
3. Jalur pipeline PDF dan jalur Tempel Tanggal/manual sama-sama memakai sumber `300×300`.
4. `date_font_size(300) == 9` untuk rasio final terukur.
5. Cap fisik folder 04 memakai rasio preview kartu aktif.
6. Jalur Tempel Tanggal dan Fast Update memakai ukuran sama.
7. Sumber asli tidak ditimpa saat normalisasi/stamping.
8. `py_compile` lulus; tidak ada build biner.
9. Tidak ada commit dan tidak ada `*.bak-*`. — bukti: `git status --short`.
