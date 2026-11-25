# PLAN: Perbaikan Posisi Teks & Batas Redaction "Disetujui Oleh" (Ganti Resor)

## 1. Goal
Memperbaiki 3 cacat visual hasil implementasi Fitur Ganti Resor di `personnel_changer_engine.py` (`_replace_document_resor`) berdasarkan inspeksi Vision pada PDF di `WS 1 TAHUNAN BOP BTT MSG 2025`:
1. **Shape putih Header terlalu panjang:** Menimpa/menghapus garis vertikal pembatas kolom `Diketahui oleh` dan tanda `:` di sebelahnya.
2. **Posisi Nama Resor & Nomor PRP (NO. SC.) di Header salah:** Tercetak rata kiri dan terlalu naik ke atas garis sel, seharusnya **rata tengah horizontal (*center-aligned*)** di dalam sel dan **sejajar vertikal** dengan tanda `:`.
3. **Shape putih Footer terlalu panjang:** Menimpa/memutus garis vertikal pembatas kotak tanda tangan kanan (`x = 470.82`) dan **membelah bagian tengah QR Code** P3STE Mobile.

---

## 2. Akar Masalah & Bukti Vision (`Batutulis.pdf`, `Maseng.pdf`, `Bogorpaledang.pdf`)
1. **Bukti Visual Header (`ws2025_*_p1_hdr.png`) & `p0.get_drawings()`:**
   - Pada `personnel_changer_engine.py:256`, `x_right` di-hardcode ke `p0.rect.width - 40.0` (`~555 pt`). Loop deteksi teks sebelahnya (baris 260–262) gagal menemukan `"Diketahui oleh"` karena `y`-nya berbeda `15 pt` (`144.8` vs `129.8`) dan pada baris `NO. SC.` (`y=164`) tidak ada teks penghalang sebaris. Akibatnya kotak redaction `rect_name` dan `rect_sc` menyapu dari `x=260` sampai `x=555`, memotong garis tabel `x=383.20`, `455.82`, dan `466.02`.
   - **Posisi Salah (baris 300–305):** Kode memakai `x_left + 2.0` (rata kiri) alih-alih rata tengah kolom (`x=260.16..383.20`, center `321.68 pt`), serta memakai `dis_span["origin"][1]` (`131.7`, baris pertama `"Disetujui"`) alih-alih `colon_span["origin"][1]` (`136.5`, tengah vertikal sel sejajar tanda `:` dan nama stasiun).
2. **Bukti Visual Footer (`ws2025_Batutulis_p1_ftr.png`) & `p0.get_drawings()`:**
   - Pada `personnel_changer_engine.py:335`, `rect_p3ste` memakai batas kanan `page.rect.width - 30.0` (`565.0 pt`). Padahal garis vertikal pembatas kotak catatan elektronik dengan kotak QR Code `Disetujui Oleh:` berada di `x = 470.82`. Akibatnya shape putih redaction memotong garis `470.82` dan menghapus strip horizontal di tengah QR Code (`y=691.1..699.7`).

---

## 3. Daftar Task Berurutan

### Task 1: Perbaiki Batas Sel & Alignment Header (`Disetujui oleh` + `NO. SC.`) di `personnel_changer_engine.py`
- **File Target:** `01_scripts_pendukung/web-app/timemark_engine/personnel_changer_engine.py` (fungsi `_replace_document_resor`, baris ~225–306).
- **Rincian:**
  1. Kumpulkan garis vertikal `v_lines` dan garis horizontal `h_lines` dari `p0.get_drawings()` di area header (`y < 220`).
  2. Untuk sel **Nama Ka Resor** (`y_c`) dan sel **NO. SC.** (`y_sc`):
     - Cari batas kiri sel (`x_cell_left`: garis vertikal terbesar yang `< colon_x + 15` namun `> colon_x`, atau terdekat di kanan `colon_span["bbox"][2]`, yaitu `260.16`) dan batas kanan sel (`x_cell_right`: garis vertikal terkecil di kanan nilai sel, yaitu `383.20`).
     - Jika garis tidak terdeteksi (PDF raster), fallback mencari batas kiri teks kolom sebelah kanan pada rentang `y ± 25 pt` (`Diketahui oleh`, `PPKA`, dll.) atau maksimal `x_cell_left + 120.0`, **dilarang keras** menggunakan `page.rect.width - 40.0`.
     - Cari batas atas-bawah sel (`y_cell_top`, `y_cell_bot`) dari `h_lines` (`118.53..148.53` dan `148.53..178.54`), fallback `y_c ± 10.0`.
     - Buat kotak redaction dengan margin aman di dalam sel: `fitz.Rect(x_cell_left + 1.5, y_cell_top + 1.5, x_cell_right - 1.5, y_cell_bot - 1.5)`.
  3. Perbaiki koordinat teks baru (`nama_baru` & `no_sc_baru`):
     - **Horizontal:** Center-aligned di dalam sel (`x_cell_left + (x_cell_right - x_cell_left - _calc_w(txt, 7.2)) / 2.0`).
     - **Vertikal:** Gunakan `colon_span["origin"][1]` (untuk nama, tepat di `136.5` sejajar `:`) dan `colon_sc["origin"][1]` (untuk NO. SC., tepat di `166.5` sejajar `:`).
- **Verifikasi:** `py -3.11 -m py_compile 01_scripts_pendukung/web-app/timemark_engine/personnel_changer_engine.py`.

### Task 2: Perbaiki Batas Redaction Footer (`P3STE Mobile` & Tanda Tangan) + Uji Visual Dry-Run
- **File Target:** `01_scripts_pendukung/web-app/timemark_engine/personnel_changer_engine.py` (fungsi `_replace_document_resor`, baris ~308–386).
- **Rincian:**
  1. Pada **Titik 3 (Catatan Elektronik P3STE Mobile):**
     - Cari garis vertikal pembatas kanan blok catatan elektronik dari `page.get_drawings()` di rentang `y` baris P3STE (`v_right`: `470.82` pada sampel). Jika tidak ada garis vektor, gunakan `min(x_sign_box - 5.0, target_span["bbox"][2] + 15.0)` atau `min(468.0, page.rect.width - 125.0)`.
     - Tetapkan `rect_p3ste = fitz.Rect(target_span["bbox"][0] - 1.0, target_span["bbox"][1] - 0.5, min(target_span["bbox"][2] + 2.0, v_right - 1.5), target_span["bbox"][3] + 0.5)` sehingga **sama sekali tidak menyentuh garis vertikal `470.82` maupun area QR Code**.
  2. Pada **Titik 2 (Tanda Tangan Kanan Bawah):**
     - Deteksi batas kiri-kanan kotak tanda tangan dari `v_lines` (`470.82..565.65`), jepit `rect_sign` agar tetap di dalam `v_left + 1.5 .. v_right - 1.5`, dan pusatkan nama terhadap tengah sel `(v_left + v_right) / 2.0` (fallback `(lbl_bbox[0] + lbl_bbox[2]) / 2.0`).
  3. **Verifikasi Akhir (PyCompile + Vision Dry-Run):**
     - Jalankan `py -3.11 -m py_compile` pada `personnel_changer_engine.py`.
     - Uji `apply_personnel_change` pada **salinan** PDF asli yang belum rusak (`27-01-2026_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Batutulis.pdf`) di folder scratch, lalu render ulang Header & Footer menjadi PNG dan verifikasi lewat Vision bahwa: (a) seluruh garis tabel & QR Code utuh 100%, (b) nama Resor & NO. SC. rata tengah sempurna & sejajar `:`.
- **Verifikasi:** `py -3.11 -m py_compile` pass + screenshot dry-run terverifikasi bersih via Vision.

---

## 4. Mitigasi Risiko
- **Proteksi Garis Tabel & QR Code:** Margin `1.5 pt` di dalam koordinat `get_drawings()` menjamin stroke garis border (umumnya tebal `0.5–1.0 pt`) tidak ikut terhapus saat `apply_redactions()`.
- **Overflow Teks Panjang:** Jika lebar `nama_baru` di header melebihi `(x_cell_right - x_cell_left - 6)`, perkecil `fontsize` secara adaptif (misal `7.2` $\rightarrow$ `6.5`) agar tetap berada di dalam sel tanpa menabrak border.
- **Jangan Sentuh PDF Produksi Selama Uji:** Uji dry-run hanya dijalankan pada salinan di folder scratch. *(Catatan: 3 PDF di `WS 1 TAHUNAN BOP BTT MSG 2025` yang sudah terlanjur di-redact sebelumnya kehilangan vektor garis & potongan piksel QR akibat `apply_redactions()`, sehingga setelah perbaikan ini user perlu menjalankan ulang pada salinan PDF sumber yang masih utuh jika tersedia.)*
