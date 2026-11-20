# deteksi_kolase — hasil export foto kolase (bukti uji)

Folder ini berisi hasil **export foto memakai engine repo sendiri** (`export_pdf_foto.py` + `auto_crop_collages.py`),
dijalankan di workspace sementara lalu disalin ke sini sebagai bukti. Tidak ada engine baru.

Sumber PDF asli:

| Kode | PDF | Kategori | Aset | Jenis kolase | Hasil detektor existing |
|:--|:--|:--|--:|:--|:--|
| 10 | `PERAWATAN CATU DAYA ER SINYAL CGB 30-09-2025.pdf` | CATU DAYA | 3 | 2x2 (4 panel, 1 panel terpakai) | `2x2` → **auto-crop jalan** |
| 11 | `PERAWATAN AXLE COUNTER ZP 10A BOO 07-01-2025.pdf` | AXC | 5 | masonry 6 panel (bukan grid) | `single_photo` → **PERLU CROP** |
| 12 | `PERAWATAN SINYAL J10 MSG 29-01-2025.pdf` | SINYAL | — | grid 3x3 (9 panel) | `single_photo` → **PERLU CROP** |

## 06_hasil_export_cgb_zp10a.jpg
Contact sheet 5 baris: RAW vs CROP (CGB), kolase ZP 10A utuh, 6 panel asli ZP 10A, kolase SINYAL J10 utuh.

## 10_cgb_2x2/ — kasus yang SUDAH benar
- `raw/<ASET>/0.jpg|50.jpg|100.jpg` — keluaran Step 1, 300x300, isi = kolase 2x2 utuh.
- `crop/<ASET>/0.jpg|50.jpg|100.jpg` — keluaran Step 1.5, 300x300 (panel hasil potong diperbesar lagi).
- `cropped_collages.json`, `auto_crop_manifest.json` — log asli Step 1.5: 9/9 `layout=2x2`, `split_x=150`, `split_y=150`, `v_pct=1.0`, `h_pct=1.0`.

Catatan: `0.jpg` tiap aset **byte-identik** (MD5 `69BD01C1…`) — wajar, satu halaman kolase dipakai bersama
oleh semua aset di lokasi itu, dan tiap file memilih kuadran berbeda (`TR` / `TL` / `BL`) supaya tidak dobel.

## 11_zp10a_6panel/ — kasus yang GAGAL (0 foto)
- `kolase_utuh_800x800.jpg` — gambar kolase apa adanya dari PDF (xref 25).
- `panel/panel0..panel5.jpg` — 6 panel asli hasil ekstrak PDF, membuktikan isinya kolase (bukan 1 foto).

Detektor existing: `v_pct=1.0 h_pct=0.484` → `single_photo`. Hanya ada **1 seam vertikal di x=399** (fraksi 0.499),
baris tidak punya seam penuh. Detektor hanya memindai pita tengah 45–55% sehingga 2x2 tidak terpenuhi.

## 12_sinyal_j10_3x3/ — kasus yang GAGAL (0 foto)
- `kolase_utuh_800x800.jpg` — grid 3x3, 9 panel, 9 watermark waktu berbeda.
- Seam asli: `x=266, 532` (fraksi 0.333, 0.665) dan `y=266, 531` (fraksi 0.333, 0.664).

## 13_axc_zp10a_hasil_export/ — hasil nyata SETELAH perbaikan B1+B2
- `BTP JAK/AXC/<ASET>/0.jpg|50.jpg|100.jpg` — 5 aset (ZP 10A, 10B, 21C, 31A, 31B BOO) × 3 file = **15 foto**.
- Semua **800×800**, MD5 identik `9399fa954a` → jalur lama tidak memotong; isi tetap kolase 6 panel utuh.
- `_logs/` = log asli Step 1 + Step 1.5: `collage_sources.json` (15 entri), `collage_needs_crop.json` (15 entri),
  `auto_crop_manifest.json` (`total_collages_cropped=0`, `needs_manual_crop=15`), `cropped_collages.json` (`[]`).
- Sebelum perbaikan: PDF ini menghasilkan **0 foto** (`[SKIP] ... 0 foto baru`).

## 14_wesel_w21_hasil_export/ — regresi WESEL (sebelumnya 0 foto)
- `BTP BD/WESEL/<W11|W13|W21|W23> MSG_<05-01|19-01>/0.jpg|50.jpg|100.jpg` — 8 folder × 3 = **24 foto**.
- Semua **800×800** kolase grid utuh (belum dipotong), `_logs/collage_needs_crop.json` 24 entri.
- Bukti bahwa kategori `WESEL` ikut jalur deteksi kolase dan tidak lagi kosong.

## Contact sheet

| File | Isi |
|:--|:--|
| `08_hasil_axc_zp10a.jpg` | 5 baris aset × 3 file (0/50/100) dari `13_axc_zp10a_hasil_export/` |
| `09_hasil_wesel_w21.jpg` | 8 baris aset × 3 file dari `14_wesel_w21_hasil_export/` |

Terlihat semua file dalam satu aset berisi gambar yang sama (kolase utuh) — memang perilaku yang diharapkan
sampai user memotong manual lewat tombol crop di galeri (badge `✋ PERLU CROP`).

## Kesimpulan
1. Deteksi kolase **tidak bisa** dari piksel (7 versi detektor kustom gagal; rincian di `PROGRESS.md`).
2. Yang bisa dipakai tanpa ambang baru: `v_pct >= 0.99 AND h_pct >= 0.99` + kedua seam di fraksi ≈0.5 → 2x2.
3. Sisanya (`single_photo` padahal halaman kolase) masuk grup **PERLU CROP** untuk dipotong manual user.
