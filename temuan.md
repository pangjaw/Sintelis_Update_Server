# temuan.md — Temuan Teknis Timemark (hasil audit Bagian I & J)

> Dibuat: 2026-11-20. Sumber: audit kode + pengukuran empiris setelah Bagian I (font 3,05%)
> dan Bagian J (posisi Y 220/300) selesai dieksekusi.
> Dokumen ini **belum berupa plan** — berisi temuan + bukti + opsi perbaikan, untuk dianalisa
> dan dijadikan plan oleh agent berikutnya (mengikuti alur `AGENTS.md` Tahap A/B/C).

---

## 0. Konteks singkat yang wajib diketahui agent berikutnya

| hal | nilai |
|:--|:--|
| Rasio font aktif | `DATE_FONT_WIDTH_RATIO = 0.0305` (`timemark_engine/edit_timemark_ide1.py:52`) |
| Posisi tanggal baku | `x = 14/300`, `y = 220/300` (`_standard_date_box()`, `edit_timemark_ide1.py:62`) |
| Target resolusi pipeline | `TARGET_PX = 300` (`timemark_engine/auto_crop_collages.py:57`) |
| Acuan visual | preview kartu galeri `GalleryPanel.jsx:3729-3734` |
| Definisi posisi | kartu: `top: (yPos ?? 220)/300`, `left: (xPos ?? 14)/300`; meta `xPos`/`yPos` disimpan dalam **ruang koordinat 300**, bukan piksel asli |
| Status git | Bagian I + J **belum di-commit**. HEAD `2e4d2ca`. 8 file berubah (+491/−235) |
| Aturan | Jangan build biner (`build_and_deploy.bat`, `pyinstaller`); `npm run build` boleh. Jangan membuat `PLAN.md.bak-*`/`PROGRESS.md.bak-*`. |

Bukti ukur acuan (foto 300×300, string `23-11-2026 08:00`, font 9px):

| jalur | glyph atas (px) | keterangan |
|:--|:--|:--|
| Kartu galeri (CSS) | ~221 | `top: 220` + line-height font 9px |
| `_standard_date_box` + `draw_textbox` (fallback engine) | 224 | sesudah Bagian J (sebelumnya 229) |
| `_stamp_clean_photo_direct()` (Tempel Tanggal) | 223 | `box_h = 15 px` |
| Fast Update non-LaMa (meta 220) | 225 | `box_h = 18 px` |
| Fast Update non-LaMa (tanpa meta) | 224 | default `int(h*0.733)` = **219** |

Semua jalur berbeda 1–2 px dari kartu karena teks di-center di dalam kotak tanggal
(`draw_textbox`, `edit_timemark_ide1.py:1092-1093`), bukan rata-atas seperti CSS kartu.

---

## T1 — `merge_pdf_foto.py` menempel tanggal tanpa normalisasi 300×300

**Tingkat:** sedang (melanggar aturan Bagian I, bukan bug visual)

**Lokasi:** `timemark_engine/merge_pdf_foto.py:1627-1652`

```python
from edit_timemark_ide1 import draw_textbox, BOX_HEIGHT_RATIO, BOX_WIDTH_RATIO
...
yp = p_info.get("yPos", 220)
xp = p_info.get("xPos", 14)
with Image.open(clean_p) as _cim:          # ukuran mengikuti clean base
    _cim = _cim.convert("RGB")
    _w, _h = _cim.size
    _y1 = int((yp / 300.0) * _h) if yp <= 300 else yp
    _x1 = int((xp / 300.0) * _w) if xp <= 300 else xp
    _bh = max(10, int(_h * BOX_HEIGHT_RATIO))
    _bw = max(20, int(_w * BOX_WIDTH_RATIO))
    _box = (_x1, _y1, min(_w, _x1 + _bw), min(_h, _y1 + _bh))
    _out = draw_textbox(_cim, _box, d_text, no_bg=True)
    _out.save(target_p, quality=95, subsampling=0)
```

**Masalah:** `_normalize_stamp_source()` (`run_desktop_webview.py:161`) hanya dipakai jalur
Tempel Tanggal (`run_desktop_webview.py:183`). Merge berjalan **sesudah** Tempel Tanggal dan
menulis ke `stem.jpg` yang sama di folder `04_photos_edited`, sehingga hasil 300×300 bisa
ditimpa kembali menjadi 3048×3048 bila `.clean.jpg` masih besar.

**Dampak:** proporsi cap tetap benar (font = 3,05% × lebar, pill = 5,3% × tinggi), jadi tidak
beda visual. Yang dilanggar: aturan "output `0/50/100.jpg` = 300×300" dan konsistensi
resolusi/ukuran PDF.

**Bukti empiris:** scan `D:\...\Server\tes\2026-11-15\edit\04_photos_edited` (read-only):

```
{(3048, 3048): 24, (300, 300): 3}
```

Output lama masih mayoritas 3048 px; normalisasi hanya berlaku saat reprocess, tidak retroaktif.

**Batasan teknis perbaikan:** `merge_pdf_foto.py` dijalankan di Python311 (engine) dan tidak
bisa mengimpor `run_desktop_webview`. Helper normalisasi harus diduplikasi lokal (resize
LANCZOS ke 300 untuk sumber persegi; non-persegi dibiarkan + log `PERLU CROP`), atau helper
dipindah ke modul engine yang bisa diimpor keduanya.

**Opsi:**
- O1: tambah resize in-memory di `merge_pdf_foto.py` sebelum `draw_textbox` (paling kecil).
- O2: pindahkan `_normalize_stamp_source()` ke `timemark_engine/` (mis. `stamp_utils.py`) lalu
  dipakai webview + merge (satu sumber kebenaran, lebih banyak file tersentuh).

**Verifikasi yang disarankan:** salin satu aset ber-`.clean.jpg` 3048 ke `%TEMP%`, jalankan
merge (atau panggil fungsi stamp-nya langsung), pastikan `0/50/100.jpg` = 300×300 dan berkas
asli byte+mtime identik.

---

## T2 — Fast Update: default `yPos` 219 dan tinggi kotak 18 px (beda 1–2 px)

**Tingkat:** rendah (selisih visual 1–2 px antar mode, tidak terlihat di kartu)

**Lokasi A:** `timemark_engine/fast_update_timemark.py:307` vs `:352`

```python
raw_y = cached_meta.get("yPos", 220)              # :307 (mode LaMa)
raw_y = cached_meta.get("yPos", int(h * 0.733))   # :352 (mode non-LaMa) -> 219 pada h=300
```

`220/300 = 0,73333…`, jadi `int(h*0.733)` = **219**, bukan 220. Dua default berbeda dalam
satu file.

**Lokasi B:** `fast_update_timemark.py:356`

```python
box_h = max(18, int(h * BOX_HEIGHT_RATIO))   # h=300 -> max(18, 15) = 18 px
```

Jalur lain memakai 15 px (`_standard_date_box` = `int(300*0.053)`, `_stamp_clean_photo_direct`
= `max(10, int(h*0.053))`). Akibatnya teks Fast Update 2 px lebih bawah (225 vs 223).

**Opsi:**
- O1: `raw_y = cached_meta.get("yPos", 220)` dan `box_h = max(10, int(h * BOX_HEIGHT_RATIO))`
  agar identik dengan jalur Tempel Tanggal.
- O2: biarkan kotak 18 px (mungkin sengaja agar pill lebih tinggi) → cukup perbaiki default
  `0.733` → `220` untuk menghilangkan selisih 1 px.

**Catatan:** perubahan `box_h` juga mengubah tinggi pill pada mode Fast Update non-LaMa, jadi
perlu keputusan User (berkaitan dengan **E4** di bawah).

---

## T3 — Fast Update mode LaMa menyalin `.clean.jpg` apa adanya

**Tingkat:** rendah (satu kelas dengan T1)

**Lokasi:** `timemark_engine/fast_update_timemark.py:313-329`

```python
clean_dest = dest_file.parent / f"{dest_file.stem}.clean.jpg"
...
if found_clean and found_clean.is_file():
    if found_clean.resolve() != clean_dest.resolve():
        shutil.copy2(found_clean, clean_dest)
    shutil.copy2(clean_dest, dest_file)   # ukuran mengikuti clean base
```

Kalau `.clean.jpg` warisan 3048, `dest_file` (0/50/100.jpg) juga 3048. Tidak ada normalisasi
300 di jalur ini.

**Opsi:** sama dengan T1 — resize 300 saat menyalin, atau biarkan bila aturan resolusi hanya
berlaku pada output yang sudah diproses ulang.

**Perhatian:** `.clean.jpg` **jangan** ditimpa hasil resize; normalisasi harus in-memory /
scratch (aturan Bagian I).

---

## T4 — Sisa pekerjaan/ketidaksesuaian kecil (informasi, bukan bug)

1. **24 dari 27 output lama masih 3048 px** di folder uji (lihat T1). Normalisasi tidak
   retroaktif; hanya berubah setelah reprocess/merge.
2. `get_text_box()` (`edit_timemark_ide1.py:871`) kini **dead code** setelah Bagian J. Sudah
   ditandai DEPRECATED; boleh dihapus kapan saja (tidak ada pemakai di repo).
3. `edit_photo_coordinate_only.py:233-241` dan `edit_photo_time_only.py` menulis `xPos`/`yPos`
   dalam **piksel asli** ke meta `04_koordinat` / `04_Time`. Aman selama tidak digabung ke
   `04_photos_edited`; kalau digabung, kunci `yPos` bertabrakan skala (300 vs 3048).
4. Teks cap selalu 1–3 px lebih bawah dari kartu karena `draw_textbox` men-center teks dalam
   kotak (`:1092-1093`). Menghapus selisih ini berarti menempel rata-atas, yang akan mengubah
   posisi teks relatif terhadap pill → bertabrakan dengan keputusan **E4**.
5. `BOX_HEIGHT_RATIO = 0.053` (`edit_timemark_ide1.py:50`) masih **E4 pending**: pill hasil cap
   162 px vs pill asli kamera 275 px pada foto besar. Belum diputuskan User.
6. `D4 pending`: fallback `diffuse_fill` (`edit_timemark_ide1.py:881`) masih meng-blur area yang
   di-inpaint saat LaMa gagal. Belum diputuskan User.

---

## T5 — Status git & berkas yang belum diputuskan

```
 M .obsidian/app.json, appearance.json, core-plugins.json
 M 01_scripts_pendukung/web-app/run_desktop_webview.py
 M 01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx
 M 01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py
 M 03_vault_docs/Changelog_dan_Bugfix.md, Dashboard.md, Feature_Specs_and_Rules.md
 M PLAN.md, PROGRESS.md
 D PLAN_ARSIP.md                      <- dihapus di working tree, bukan oleh agent
 M logs/edit_failed.json, logs/edit_failed.xlsx
?? PLAN_DEEPSEEK.md, RESUME.md, deteksi_kolase/, test_crop03.jpg, test_crop04c.jpg,
   .obsidian/graph.json, .obsidian/workspace.json
```

- Bagian I (font 0,0305 + normalisasi 300 jalur Tempel Tanggal) dan Bagian J (posisi 220/300)
  sudah selesai di kode & dokumen, **belum di-commit**.
- `PLAN_ARSIP.md` berstatus `D`: perlu keputusan restore atau ikut dihapus.
- Berkas sementara (`PLAN_DEEPSEEK.md`, `RESUME.md`, `deteksi_kolase/`, `test_crop0*.jpg`,
  `.obsidian/*`) sebaiknya **tidak** ikut commit.
- Restart aplikasi / resident daemon `58253` diperlukan sebelum uji nyata, karena modul engine
  sudah berubah di disk (daemon Python311, app Python314).

---

## Titik ukur & skrip verifikasi yang dipakai (bisa dipakai ulang)

Semua di `%TEMP%`, input asli tidak disentuh:

| skrip | isi |
|:--|:--|
| `%TEMP%\j2_check.py` | `locate_date_box` fallback = `(14, 220, 158, 235)`; glyph 224; Tempel Tanggal 223 |
| `%TEMP%\j3_check.py` | salinan aset `OTB 1 ER MASENG` → `0/50/100.jpg` 300×300, glyph = `yPos+3` |
| `%TEMP%\j4_probe.py` | banding glyph antar jalur (fallback / tempel / fast update) |
| `%TEMP%\j4_sizes.py` | scan ukuran output folder 04 → 24×3048, 3×300 |
| `%TEMP%\i2_check.py`, `i3_check.py` | verifikasi Bagian I (font 9px, normalisasi 300) |

Perintah cek cepat:

```powershell
# rasio & posisi
Select-String -Path "01_scripts_pendukung\web-app\timemark_engine\edit_timemark_ide1.py" `
  -Pattern "DATE_FONT_WIDTH_RATIO =|y1 = \(220|_standard_date_box\(300"

# sintaks
& "C:\Python314\python.exe" -m py_compile `
  "01_scripts_pendukung\web-app\timemark_engine\edit_timemark_ide1.py" `
  "01_scripts_pendukung\web-app\timemark_engine\merge_pdf_foto.py" `
  "01_scripts_pendukung\web-app\timemark_engine\fast_update_timemark.py" `
  "01_scripts_pendukung\web-app\run_desktop_webview.py"

# status
git status --short; git diff --stat
```

---

## Ringkasan prioritas untuk plan berikutnya

| # | temuan | tingkat | sentuh file |
|:--|:--|:--|:--|
| T1 | merge tidak normalisasi 300×300 | sedang | `merge_pdf_foto.py` (+ mungkin modul helper baru) |
| T2 | Fast Update default 219 & box 18 px | rendah | `fast_update_timemark.py` |
| T3 | Fast Update LaMa salin clean apa adanya | rendah | `fast_update_timemark.py` |
| T4 | info: data lama 3048, dead code, meta pixel-space, selisih 1–3 px, D4/E4 pending | info | — |
| T5 | belum commit + `PLAN_ARSIP.md` | proses | git |
