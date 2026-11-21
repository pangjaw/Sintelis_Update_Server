# PLAN — Bagian W: Tanggal lama tidak terhapus bersih (ZP 12B/13 MSG/14C/20A) + output turun ke 300px

**Tanggal:** 2026-11-21 | **Status:** Menunggu konfirmasi User untuk eksekusi (Tahap B)

## Kasus

Aset di `tes\2026-10-20\04_photos_edited\Tim_1\BTP BD\AXC\`:
`ZP 12B BTT` (50), `ZP 13 MSG` (0, 50), `ZP 14C CCR-MSG` (0, 50), `ZP 20A BTT-MSG` (0, 50).

## Gejala

Tanggal lama masih terbaca di hasil LaMa ("tidak terhapus bersih"), dan pada beberapa aset ada dua tanggal sekaligus.

## Akar Masalah & Bukti (3 subagent: pixel, kode, data)

### W-A. Box yang dipakai sebagai mask bukan baris tanggal

`ZP 12B BTT\50.jpg` (300×300, label `50.txt` = `0 0.28667 0.71333 0.48 0.05333`):

| Item | Nilai |
|:--|:--|
| Mask (box) | x 14–158, **y 206–222** |
| Baris tanggal asli `Sabtu, Apr 25, 2026` | **y 193–207** → 60% tinggi huruf di ATAS mask |
| Isi mask sebenarnya | baris **alamat** `Jl. Raya Cimandala…` (y 208–225) |
| Glif tanggal masih >205 di hasil | **89,5%** |
| Residu tinta di dalam box | sumber 480 px → hasil 145 px (30% sisa) |

Jadi LaMa menghapus/mengikis baris alamat dan **melewatkan baris tanggal**. Tidak ada seam kotak (gradien tepi normal) — keluhan murni mask salah posisi.

Defisit mask terukur: **−9 px di atas**, −3 px di bawah (baseline L2 223–225), −7 px di kanan (tinta sampai x≈165, box berhenti 158).

### W-B. Padding mask dihitung dari ROI, bukan dari tinggi glif

`edit_timemark_ide1.py:1012-1016`: `pad = max(4, int(rw*0.015))` / `int(rh*0.015)`.

| | 300×300 | 4160×4160 |
|:--|--:|--:|
| pad_x | 4 px | 37 px |
| pad_y | **4 px** | 9 px |

Di 300 px hanya 4 px → halo/glow + bayangan di luar box tidak tertutup. Ditambah U2 `GaussianBlur(crop_mask, 2.0)` yang membuat alpha < 1 di 2–3 px terluar, area efektif makin sempit.

### W-C. Box hanya 53% lebar foto → jam/ujung tanggal lolos

`x2 = 158` dari `w = 300` (0,53) untuk `12B BTT`, `13 MSG`, `20A BTT-MSG`. Tinta sumber sampai x≈165 → strip `x159..173` tidak tersentuh (39 px tinta tetap ada di clean). `full_box` (blok lengkap, `:1824/:1836`) **disimpan tapi tidak pernah dipakai** untuk masking.

### W-D. Tidak ada cek kualitas / retry setelah inpaint

Satu-satunya syarat sukses: `ai_inp is not None` (`:2054`). Tidak ada deteksi sisa glif. Efek terukur:
- `12B 50`: 30% residu diterima apa adanya.
- `13 MSG 0`: tinta malah **naik** 655 → 749 px (artefak inpaint).
- `14C CCR-MSG 50`: 195 px tinta di `x>283` tidak pernah dibersihkan, lalu tanggal baru digambar menimpa → **dua tanggal**.

### W-E. Output 4160 px dipaksa jadi 300×300

`run_desktop_webview.py:188-201` `_normalize_stamp_source`: setiap foto persegi yang bukan 300 di-`resize` LANCZOS ke `_STAMP_TARGET_PX` (300), lalu `_stamp_clean_photo_direct` menyimpan hasil resize itu (`:221`).

Bukti: `ZP 20A BTT-MSG\0.jpg` sumber **4160×4160**, `.clean.jpg` 4160×4160, output **300×300** (out ≈ resize(clean, 300), mean abs diff 3,5). Aturan 300 px itu seharusnya hanya untuk *template cap*, bukan foto klien.

### Yang TERBUKTI BUKAN penyebab

- `.clean.jpg` basi: mtime clean selalu 1–3 ms lebih baru dari `N.jpg` hasil → **hipotesis ditolak**.
- Output `N.jpg` byte-identik `N.clean.jpg`: **by design** (virtual layer, `:2063-2066`). Jadi cacat ada di clean base, bukan di penstempelan.
- Semua sumber AXC 300×300; `yPos 206` bukan anomali, hanya label per aset.

## Daftar Task Berurutan

### W1 — Guard kualitas + retry mask lebih lebar
File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`, setelah `arr_clean = ai_inp` **baris 2054–2059**.
- Ukur residu di dalam box (dilate 6 px): hitung piksel terang (`gray > 205`) yang ada di sumber dan masih ada di hasil.
- Kalau residu > **3%** dari glif sumber: ulangi `lama_inpaint` once dengan `box` di-dilate (`pad_up = box_h`, `pad_down = max(4, box_h//3)`, `pad_right = max(8, int(box_w*0.08))`).
- Masih gagal → `diffuse_fill` yang sudah ada (`:2065-2072`) + tandai `needCorrection: true` + `print` peringatan.
- Verifikasi: py_compile rc 0; uji pada 5 aset kasus di `%TEMP%`; residu `12B 50` turun dari 30% ke < 5%.

### W2 — Padding mask ikut tinggi glif, bukan tinggi ROI
File: sama, `lama_inpaint` **baris 1012–1016**.
- Ganti `max(4, int(rw*0.015))` → `max(6, int((x2-x1)*0.06))` dan `max(4, int(rh*0.015))` → `max(6, int((y2-y1)*0.45))`.
- Efek di 300 px: pad_x 4 → 8–10, pad_y 4 → **7**; di 4160: pad_x 37 → 132, pad_y 9 → 99.
- Verifikasi: residu di pinggir glif turun; tidak ada penghapusan melebar sampai alamat (guard `_box_exceeds_guard` tetap jalan sebelum mask dibuat).

### W3 — Cakupan lebar: pakai ujung kanan `full_box` bila ada
File: sama, **baris 2033–2044** (pemilihan `old_box`).
- Kalau `full_watermark_box` tersedia dan `full_box[2] > box[2]` dan tingginya masih ≤ 1 baris (guard lolos), pakai `x2 = full_box[2]` untuk area hapus.
- Kalau guard menolak, tetap `box` + `pad_x` (W2).
- Verifikasi: `13 MSG` dan `20A BTT-MSG` — tinta `x159..173` / ekor kanan hilang.

### W4 — Label salah tidak boleh diwariskan
File: sama, jalur `_write_yolo_label` (`:1817`) + pembacaan saudara (`:1839-1848`).
- Kalau W1 menandai residu (retry gagal), tulis ulang label `N.txt` dengan box final (sudah dilebarkan) **atau** hapus label agar run berikutnya tidak memakai box salah lagi.
- Verifikasi: run ulang pada salinan `%TEMP%` → label berubah dan residu tidak kembali.

### W5 — Jangan turunkan resolusi foto saat cap
File: `01_scripts_pendukung/web-app/run_desktop_webview.py`, `_normalize_stamp_source` **baris 188–201** + `_stamp_clean_photo_direct` **:221**.
- Hapus resize in-memory untuk foto hasil edit; template cap 300 px tetap diskalakan saat **menggambar** (`draw_textbox` sudah menerima ukuran apa pun), bukan pada foto.
- Verifikasi: `ZP 20A BTT-MSG\0.jpg` output = **4160×4160** (bukan 300), glyph tetap ~124 px di 4160.

### W6 — Dokumentasi & penutup
- `03_vault_docs/Changelog_dan_Bugfix.md`: entri Bagian W (angka + bukti).
- `03_vault_docs/Dashboard.md`: status modul Timemark.
- `git status --short` + `git diff --stat`.

## Mitigasi Risiko
1. W1/W2 hanya melebarkan area hapus di sekitar box; tidak menghapus blok alamat (`_box_exceeds_guard` tetap penjaga).
2. W5 menghapus downscale; file lama 300 px **tidak** di-retroaktif — hanya hasil baru yang 4160.
3. DILARANG: build biner, commit, `.bak-*`, menimpa folder `tes\`. Uji hanya di `%TEMP%`.
4. Semua verifikasi memakai 5 aset kasus + 2 aset kontrol (`ZP 10B BTT`, `ZP 20B BTT`) untuk memastikan tidak regresi.
5. Setelah patch: User restart daemon `58253` + `run_dev`, lalu proses ulang dari UI.

## Tertunda: Bagian V (log & progres menu Timemark & Berkas)
Belum dieksekusi, rencana lengkap ada di riwayat changelog 2026-11-20: V1 consensus pakai label (fase 27 menit senyap), V2 progres reset folder, V3 heartbeat 15 s di `pipeline_runner.run_cmd`, V4 penanda `[PROGRESS]` di `export_pdf_foto.py` / `scheduler.py` / `merge_pdf_foto.py`, V5 log daemon ke file.
