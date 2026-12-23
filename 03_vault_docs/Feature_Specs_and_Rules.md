# 📚 SPESIFIKASI FITUR, FLOWCHART & ATURAN BAKU SISTEM (SINTELIS UTILITY)
> **Master Reference & Architecture Blueprint untuk Pengembangan, Pembaruan, dan Migrasi Masa Depan**  
> *Dibuat: 17 Oktober 2026 | Versi Acuan: v1.8.7 & redesign 14 menu (23 Des 2026; biner belum dibangun ulang) | Penulis: Antigravity AI Engineering Pair*

---

## 🎯 TUJUAN DOKUMEN INI
Dokumen ini disusun sebagai **Buku Pedoman Absolut (Single Source of Truth)** seluruh alur kerja, logika bisnis, parameter teknis, dan aturan emas per modul di dalam aplikasi Sintelis Utility. 

> [!CAUTION]
> **Peringatan Keras untuk AI Agent & Pengembang di Masa Depan:**
> Saat melakukan migrasi, refactoring, atau penambahan fitur baru, **DILARANG MENGURANGI, MENGHAPUS, ATAU MENGUBAH ALUR KONTRAK** yang ada di dokumen ini tanpa persetujuan eksplisit pengguna. Bug di masa lalu (seperti hilangnya fitur kolase, kegagalan ekspor PDSE/PTDS/PTLS, atau desinkronisasi jadwal) terjadi karena asumsi sepihak yang mengabaikan aturan bisnis di bawah ini.

---

## 🗺️ PETA MODUL UTAMA APLIKASI
Aplikasi desktop Sintelis Utility memakai **14 menu** pada navigasi sidebar yang dapat diciutkan (Task 9), dikelompokkan menjadi Dokumen, Foto & Timemark, Data & Laporan, serta Aplikasi, ditambah subsistem pembaruan:

```mermaid
graph TD
    A["Sintelis Utility Desktop App (14 menu)"] --> B["Dokumen: Unduh Checklist P3-STE · Rename PDF · Editor Dokumen · Editor Core Serat Optik · Cek Kelengkapan Aset"]
    A --> C["Foto & Timemark: Proses Timemark · Editor Posisi Tanggal per File · Editor Tanggal Per Foto"]
    A --> D["Data & Laporan: Jadwal Pekerjaan · Export Data Checklist · Data Pegawai"]
    A --> E["Aplikasi: Aktivitas · Pengaturan · Tentang & Pembaruan"]
    A --> F["Subsistem: In-Place Auto-Updater (Port 8085)"]
```

**Padanan nama menu lama → baru** (nama lama dipertahankan di riwayat/Changelog dengan catatan ini; ID internal, nama berkas, variabel, API, dan kunci penyimpanan tidak diganti):

| Nama lama | Nama baru |
| :--- | :--- |
| Downloader / Download P3-STE | **Unduh Checklist P3-STE** |
| Audit Aset | **Cek Kelengkapan Aset** |
| Pipeline Proses | **Proses Timemark** |
| Galeri & Edit Foto / Galeri Foto | **Editor Posisi Tanggal per File** |
| Ganti Tanggal Foto | **Editor Tanggal Per Foto** |
| Ubah Tanggal Dokumen / Ubah Tanggal PDF | **Editor Dokumen** |
| Koreksi Dokumen | **Editor Core Serat Optik** |
| Schedule Sheet | **Jadwal Pekerjaan** |
| Ekspor Dokumen Excel | **Export Data Checklist** |
| Profil Pegawai | **Data Pegawai** |

Menu **Aktivitas**, **Pengaturan**, dan **Tentang & Pembaruan** adalah tujuan navigasi tambahan pada redesign 14 menu.

---

## 📦 MODUL 1: RENAME PDF (DULU NORMALISASI NAMA PDF CEKLIS)

### 1.1 Deskripsi & Fungsi
Mengubah nama berkas PDF hasil unduhan SAP/arsip yang acak atau berkode mentah menjadi format standar baku sintelis:  
`PERAWATAN {KATEGORI} {IDENTIFIER} {DD-MM-YYYY}.pdf` (atau format lampiran bertanda).

### 1.2 Flowchart Alur Kerja
```mermaid
flowchart TD
    Start["Pilih Folder PDF Sumber"] --> Scan["Scan Semua File .pdf"]
    Scan --> CheckText["Baca Teks Halaman 1 (fitz / PyMuPDF)"]
    CheckText --> DetectCat["Deteksi Kategori (WESEL, SINYAL, AXC, PDSE, dll)"]
    DetectCat --> ExtractFL["Ekstraksi Funcloc & Nama Aset"]
    ExtractFL --> ParseDate["Ekstraksi Tanggal Inspeksi"]
    ParseDate --> ConstructName["Bentuk Nama Baru: PERAWATAN {CAT} {ID} {DD-MM-YYYY}.pdf"]
    ConstructName --> CheckDup{"Apakah Nama Baru Sudah Ada?"}
    CheckDup -- "Ya" --> AddSuffix["Tambahkan Suffix (2), (3)"]
    CheckDup -- "Tidak" --> RenameFile["Rename / Salin ke Folder Output"]
    AddSuffix --> RenameFile
    RenameFile --> Complete["Laporan Selesai & Log Eksekusi"]
```

### 1.3 Aturan Baku Modul 1
1. **Preservasi Teks Dokumen**: Rename hanya mengubah penamaan file fisik, dilarang merusak atau mengkompresi stream isi dokumen PDF.
2. **Karakter Terlarang**: Selalu lakukan sanitasi karakter terlarang sistem berkas Windows (`/ \ : * ? " < > |`) menjadi spasi atau strip.
3. **Penanganan Multi-Inspeksi**: Jika dalam 1 tanggal terdapat lebih dari 1 file untuk aset yang sama, sistem **WAJIB** membubuhkan penomoran berurutan ` (2)`, ` (3)`.

---

## 📥 MODUL 2: UNDUH CHECKLIST P3-STE & CEK KELENGKAPAN ASET (DULU DOWNLOAD & AUDIT BERKAS)

### 2.1 Deskripsi & Fungsi
**Unduh Checklist P3-STE** mengintegrasikan pengunduhan berkas perawatan dari Portal P3-STE/SAP, sedangkan **Cek Kelengkapan Aset** memeriksa kelengkapan dokumen ceklis bulanan per stasiun dan mendeteksi berkas yang hilang (*missing items*). Keduanya berbagi alur P3-STE namun merupakan dua menu terpisah pada navigasi 14 menu.

### 2.2 Aturan Baku Modul 2
1. **Pemetaan Stasiun ke BTP**: Selalu merujuk ke tabel pemetaan resmi:
   - `BTP JAK`: BOO (Bogor), CLT (Cilebut), JNG, JAKK, dll.
   - `BTP BD`: BOP (Bogor Paledang), BTT (Batutulis), CGB (Cigombong), COS (Cicurug), MSG (Maseng), CCR (Cicurug/Cianjur).
2. **Kelengkapan Kolom Audit**: Output audit harus menyajikan: Nama Berkas, Status Kelengkapan Foto (0%, 50%, 100%), Daftar Personil Pemeriksa, dan Tanggal Checklist.

---

## 📸 MODUL 3: PROSES TIMEMARK, KOLASE, EDITOR POSISI, & EDITOR TANGGAL PER FOTO (CORE ENGINE)

Modul ini merupakan inti paling kompleks dari aplikasi. Pada navigasi 14 menu, kemampuan ini dipecah menjadi **Proses Timemark** (pipeline), **Editor Posisi Tanggal per File** (galeri/editor posisi), dan **Editor Tanggal Per Foto** (arsip foto bebas), ditambah **Jadwal Pekerjaan** dan **Export Data Checklist** untuk laporan.

### 3.1 Pipeline Perawatan dan Pemeriksaan

**Perawatan** tetap menjadi pilihan awal di **Proses Timemark → Opsi Proses → Jenis Kegiatan** (dulu Pipeline Proses) dan menggunakan enam tahapan berikut.
```mermaid
flowchart TD
    subgraph Pipeline["Pipeline Pemrosesan Foto Dokumentasi"]
        S1["Step 1: Ekstraksi Foto Mentah (export_pdf_foto.py)"] --> S15["Step 1.5: Auto-Crop Kolase (auto_crop_collages.py)"]
        S15 --> S2["Step 2: Ekstraksi Tanggal (extract_pdf_dates.py)"]
        S2 --> S3["Step 3: Penjadwalan Tim (scheduler.py)"]
        S3 --> S4["Step 4: Watermarking Timemark (edit_timemark_ide1.py)"]
        S4 --> S5["Step 5: Penggabungan ke PDF (merge_pdf_foto.py)"]
    end
    
    TargetPDF["02_pdf_target (PDF Checklist)"] --> S1
    S1 --> RawPhotos["03_export_foto (Foto Mentah 0/50/100)"]
    RawPhotos --> S15
    S15 --> CroppedTemp["03_photos_cropped_temp (Crop Kolase 300x300 + Normalisasi 1:1 300x300)"]
    S2 --> DateTxt["date.txt di setiap folder aset"]
    S3 --> ScheduleJson["schedule.json (Jadwal Terkoordinasi)"]
    ScheduleJson --> S4
    CroppedTemp -. "Gantikan Raw" .-> S4
    RawPhotos --> S4
    S4 --> EditedPhotos["04_photos_edited (Tim_1 / Tim_2)"]
    EditedPhotos --> S5
    TargetPDF --> S5
    S5 --> MergedPDF["05_pdf_merged (PDF Final Bertimemark)"]
```

**Pemeriksaan** memakai satu folder sumber: ekstrak foto dokumentasi, ambil tanggal dari nama PDF, edit watermark tanggal tanpa jam, lalu ganti foto di posisi awal. Nama pemeriksa, No. SC, halaman persetujuan, dan layout dipertahankan. Mode ini tidak menggunakan jadwal, koreksi personil, atau folder `Tim_*`. PDF bertanda tangan digital tetap dapat diproses.

**Tujuan Step 5 Pemeriksaan:** folder simpan yang dipilih mempertahankan path relatif sumber. Jika kosong, buat `<nama>_merged.pdf` di samping PDF asal. **Timpa Langsung** di mode Pemeriksaan menggantikan PDF sumber hanya setelah hasil lengkap berhasil dibuat dan divalidasi.

---

### 3.2 Aturan Spesifik Tiap Step Pipeline

#### 🛑 STEP 1: Ekstraksi Foto (`export_pdf_foto.py`)
1. **Deteksi Halaman Foto Berbasis pdfplumber Image Placements**:
   - Dilarang hanya mengandalkan `reader.pages[i].images` dari `pypdf` karena dokumen TCPDF menyematkan image catalog di level global yang diwariskan ke halaman tabel tanpa foto.
   - Pindai penempatan riil gambar (`placement['x0']`, `top`, `bottom`) pada halaman. Halaman foto adalah halaman dengan $\ge 3$ foto, atau yang memiliki teks `"FOTO DOKUMENTASI"`.
2. **Kategori Multi-Row vs Single-Row**:
   - `MULTI_ROW_CATEGORIES = {"SINYAL", "WESEL", "AXC"}`: Setiap baris funcloc menghasilkan folder aset tersendiri.
   - Kategori Single / Non Multi-row: `PDSE`, `PTDS`, `PTLS`, `CATUDAYA`, `CTS`, `JPL`, `PTPP`, `SERAT OPTIK`.
3. **Early Binding Multi-Inspection Auto Suffix (`_DD-MM`) & Part Suffix (`_part{n}`)**:
   - Sebelum ekstraksi, sistem menghitung kemunculan berkas `(kategori, stasiun)` via `multi_date_lookup` untuk seluruh kategori yang mungkin memiliki multi-inspeksi: `WESEL`, `PDSE`, `PTDS`, `PTLS`, `SINYAL`, `AXC`.
   - Jika suatu stasiun memiliki lebih dari 1 **tanggal berbeda** untuk kategori yang sama dalam bulan berjalan (misal `BTT 08-01` dan `BTT 22-01`), nama folder tujuan **WAJIB** ditambahkan suffix tanggal (`BTT_08-01` dan `BTT_22-01`).
   - **Tanggal sama ⇒ TANPA suffix (Bagian Z3, 2026-11-23):** penentu suffix adalah himpunan `ymd` (`_build_batch_date_info()["dates"]`), bukan jumlah berkas PDF. Dua PDF berisi dokumen yang sama yang sengaja disalin/di-rename per aset (misal `JPL 27` + `JPL 28`, `MD5` identik, keduanya `19-05-2026`) **tidak** memunculkan suffix. `counts` lama tetap dipertahankan untuk kompatibilitas, tetapi bukan lagi penentu.
   - **Nama folder multi-aset = identifier aset** (bukan `asset_name` "OTB FO …"). `force_per_row` memakai `row_id` bila unik di dalam PDF; `asset_name` hanya fallback bila identifier bentrok. Tiap PDF tetap memproses **semua** baris aset di dalamnya (folder ditulis ulang oleh PDF lain = wajar, dicatat log `ℹ️ [Aset Ganda]`). Jangan dedupe PDF.
   - **`asset_location_mapping.json` per aset:** `pdf_to_location` mengikuti aset yang namanya muncul di nama file PDF; `by_location` dan `asset_to_location` memuat kunci tiap aset (bukan satu identifier utama) agar merge tidak tertukar folder.
   - **Isolasi Berkas Ganda Tanggal Sama (`(2).pdf`)**: Jika terdapat berkas lampiran atau dokumen lanjutan pada hari yang sama dengan tanda ` (2).pdf`, sistem secara otomatis membubuhkan suffix partisi `_{DD-MM}_part2` (contoh: `CLT_16-02_part2` vs `CLT_16-02`) sehingga **100% bebas dari risiko saling menimpa (*zero overwrite*)**.
4. **Struktur Folder Standar 03**:
   `{export_root}/03_export_foto/{BTP}/{KATEGORI}/{IDENTIFIER}/[0.jpg, 50.jpg, 100.jpg]`

---

#### ✂️ STEP 1.5: Auto-Crop Kolase (`auto_crop_collages.py` & `crop_collage_photos.py`)
1. **Kategori Sasaran Kolase**:
   `CATUDAYA`, `CATU DAYA`, `CATU DAYA ER RADIO`, `CATU DAYA ER SINYAL`, `PDSE`, `PTDS`, `PTLS`.
2. **Aturan Resolusi Baku (`TARGET_PX = 300`)** — berlaku sejak 19/11/2026:
   - **Foto tunggal 1:1 (persegi) yang resolusinya BUKAN 300×300 → dikonversi**
     (`resize` LANCZOS, **bukan** crop) ke **300×300** dan disimpan di
     `{export_root}/03_photos_cropped_temp/{BTP}/{KATEGORI}/{IDENTIFIER}/`.
     Foto yang **sudah** 300×300 tidak disentuh (dipakai langsung dari `03_export_foto`).
   - **Foto kolase (non-1:1) TIDAK diauto-crop.** Cukup ditandai `PERLU CROP` di
     `{export_root}/logs/collage_needs_crop.json` agar User memotong manual di galeri.
     Alasan: detektor seam belum andal (v7 mencapai 0% *true positive*, v1 65,2% *false positive*).
   - **Foto persegi tetap melewati deteksi kolase lebih dulu** — kolase 2×2 bisa berbentuk persegi,
     jadi tidak boleh langsung dinormalisasi utuh. Deteksi `2X2` / `3-in-1` yang berhasil tetap
     dipotong lalu dinormalisasi ke `TARGET_PX`.
   - **Catatan cetak:** slot foto di PDF = `148.8 pt` = **2,0667 inci**; 300 px ≈ **145 DPI**.
     Bila mutu cetak perlu dinaikkan, ubah **hanya** konstanta `TARGET_PX`
     (`auto_crop_collages.py:49`), bukan angka literal di tiap modul.
3. **Metode Pemotongan Proporsional (White-Seam Isolation)**:
   - Meredupkan warna gambar menjadi greyscale/luminance (Saturation < 8%, Brightness > 110) untuk mengisolasi garis pembatas putih/netral pemisah sub-foto.
   - Deteksi layout otomatis: 2x2 (4-in-1) atau 3-in-1 (1 Atas + 2 Bawah) dengan presisi pemotongan kuadran kiri-atas atau panel atas.
   - Berkas asli mentah di `03_export_foto` di-backup dengan ekstensi `.original_backup.jpg`.
4. **Manifest Pencatatan**:
   - Setiap pemotongan dicatat di `{export_root}/logs/cropped_collages.json` dan `auto_crop_manifest.json` agar galeri dan runner mengetahui status foto telah dipotong.
   - Setiap **normalisasi 1:1** dicatat di kunci `normalized` / `normalizations[]` pada
     `auto_crop_manifest.json` (terpisah dari `collages[]` agar routing kolase tidak tercemar).

---

#### 📅 STEP 2: Ekstraksi Tanggal Stateless (`extract_pdf_dates.py`)
1. **Tanggung Jawab Tunggal & Stateless**:
   - Karena pemisahan folder bersuffix dan berpartisi sudah dituntaskan di Step 1 (*Early Binding*), Step 2 **dilarang melakukan manipulasi fisik copy/rename folder**. Hal ini menjaga eksekusi instan (sub-detik) dan menghapus risiko folder bertingkat (`_08-01_08-01`).
   - Step 2 murni memindai seluruh folder di `03_photos_export` (baik yang polos maupun bersuffix `_{DD-MM}` / `_{DD-MM}_part{n}`), mencocokkannya dengan tanggal dokumen PDF terkait, dan menuliskan file `date.txt` lokal.
2. **Pencarian Tanggal Multi-Layer**:
   - Layer 1: Pola tanggal pada nama berkas PDF (`(\d{2})-(\d{2})-(\d{4})`).
   - Layer 2: Pola teks tanggal berbahasa Indonesia pada lembar PDF (misal `15 Januari 2026`).
3. **Output**:
   - Dituliskan ke file teks lokal `{folder_aset}/date.txt` dalam format standar (misal `Kamis, Jan 15 2026`).
   - Folder hanya diproses jika di dalamnya terdapat file `.jpg` / `.jpeg`.

---

#### ⏱️ STEP 3: Penjadwalan Tim & Alokasi Waktu (`scheduler.py`)
1. **Sinkronisasi Suffix Multi-Date (`multi_date_lookup`)**:
   - `build_schedule` wajib menghitung kemunculan berkas PDF sebelum Pass 1 dijalankan.
   - Identifier pada `schedule.json` **WAJIB IDENTIK** dengan nama folder fisik Step 1 (misal `BTT_08-01`, `CLT_16-02_part2`, bukan nama polos).
   - Penjadwalan Pass 2 menggunakan key `(category, identifier)` sehingga file berpartisi `_part2` mendapatkan slot waktu tersendiri secara berurutan dan tidak bertumpuk dengan berkas pertama.
2. **Acuan Durasi & Mapping**:
   - Menggunakan acuan waktu dari `asset_waktu_mapping.json` dan `data_acuan_tenaga_gabungan.json`.
   - Default fallback: PDSE = 420 menit (7 jam), SERAT OPTIK = 60 menit (atau `core * 6`), WESEL = 30 menit, SINYAL = 30 menit, Kategori lainnya = 45 menit.
3. **Jam Dinas & Penjadwalan Atomik 1-File-1-Tim**:
   - Standar: Jam Mulai = `06:00` (360 menit), Batas Overlap / Jam Selesai = `18:00` (1080 menit), Tim Maksimal = `3` tim (`Tim_1`, `Tim_2`, `Tim_3`).
   - **Aturan 1 File PDF = 1 Tim Utuh:** Seluruh aset dalam 1 berkas PDF dijadwalkan pada 1 tim yang sama dan jam diteruskan berurutan dari aset pertama sampai seluruh berkas tuntas (tidak dipecah di tengah berkas dan tidak me-reset jam di tengah berkas).
   - **Pindah Tim Antar Berkas:** Jika tim aktif sudah melewati `18:00` atau tambahan durasi berkas berikutnya akan melewati `18:00`, berkas berikutnya dialihkan ke Tim berikutnya (`Tim 1 → Tim 2 → Tim 3`) mulai pukul `06:00` kembali. Jika seluruh tim telah melewati `18:00`, sistem memilih tim dengan jam akhir paling awal tanpa me-reset jam.
4. **Distribusi File Jadwal**:
   - Disimpan di root ekspor: `{export_root}/schedule.json`.
   - Disalin (*mirror*) ke folder target PDF dan folder foto mentah agar selalu ditemukan oleh backend.

---

#### 🖊️ STEP 4: Watermarking Timemark Foto (`edit_timemark_ide1.py`)
1. **Mode Detektor Timemark**:
   - **Google Cloud Vision AI (Default)**: Membaca teks watermark lama, menentukan *bounding box* presisi, dan menghapus teks lama dengan inpainting latar cerdas sebelum mencetak teks baru.
   - **HSV Garis Panduan (Fallback)**: Menggunakan deteksi koordinat garis panduan oranye/kuning pada foto.
2. **Struktur Output Foto Editan (Folder 04)**:
   - Dikelompokkan per Tim:  
     `{export_root}/04_photos_edited/Tim_{N}/{BTP}/{KATEGORI}/{IDENTIFIER}/[0.jpg, 50.jpg, 100.jpg]`
3. **Format Watermark Baru**:
   - Font: `Roboto-Bold.ttf` (font Timemark Android; ada di `timemark_engine/fonts/`, dengan fallback Arial/Segoe UI Bold), Warna Putih dengan outline/drop shadow hitam tipis.
   - **Ukuran font baku (Bagian M, 2026-11-20): `DATE_FONT_WIDTH_RATIO = 0.040`** — ini adalah **EM**, bukan glyph terlihat. `date_font_size(w) = max(9, min(160, int(w * 0.040)))` di `edit_timemark_ide1.py:52`. Kalibrasi asli User (24px pada foto tampil 788px = 3,05%) mengukur **glyph**; cap height Roboto-Bold ≈ 0,78 EM → `0,0305 / 0,78 ≈ 0,040`. Hasil: 300×300 → EM **12px** (glyph ~9,4px = 3,12%), 3048 → EM **121px** (glyph ~94px = 3,1%). Catatan lama 0,0305/9px sudah usang.
   - **Aturan: patokan adalah glyph terlihat ≈ 3,05–3,12% tinggi gambar, BUKAN watermark kamera.** Foto kamera pada umumnya *condensed* (lebar/cap ≈ 15.3) sehingga tidak mungkin disamakan tinggi **dan** lebarnya sekaligus dengan Roboto (lebar/cap ≈ 17.4). Jangan turunkan/naikkan rasio hanya karena hasil pengukuran foto berbeda dari watermark asli.
   - **EM vs glyph wajib dibedakan.** `DATE_FONT_WIDTH_RATIO` mengatur EM; glyph yang terlihat ≈ 0,78 × EM. Overlay preview memakai `4%` tinggi gambar tampil (bukan `3.05%`) supaya WYSIWYG dengan cap hasil; `BatchDateEditorPanel.jsx` juga sudah diselaraskan memakai Virtual Layer + `InlineTimemarkBox` bergaya `GalleryPanel.jsx`.
   - Konsekuensi teknis: `draw_textbox` memakai `target_w = max(fit_w, BOX_WIDTH_RATIO × w)`, jadi pill **melebar mengikuti teks** bila perlu (pada 3048 px: 1463 px untuk string pendek, hingga ±1505 px untuk string terpanjang). Ini perilaku yang benar, bukan bug.
   - Format teks: `{Hari}, {BulanSingkat} {DD} {YYYY} {HH}:{MM}` (Contoh: `Kamis, Jan 08 2026 07:45`).
   - Foto 0% = Waktu Mulai ($T_0$), Foto 50% = Waktu Tengah ($T_{50}$), Foto 100% = Waktu Selesai ($T_{100}$).
   - **Mode `lama_ai` / `paddle_ocr` tidak menempel teks ke JPG** (Virtual Layer, `edit_timemark_ide1.py:2048-2052`). Teks fisik baru dicap oleh `_stamp_clean_photo_direct()` (`run_desktop_webview.py:159`) saat **Tempel Tanggal** atau **Merge PDF**, dengan `no_bg=True` (tanpa pill).
   - **Sumber cap wajib 300×300.** `_normalize_stamp_source()` di `run_desktop_webview.py` me-resize LANCZOS (in-memory) semua clean persegi bukan 300 ke `300×300` sebelum cap; clean asli tidak ditimpa. Clean non-persegi (kolase) tidak dipaksa resize, hanya ditandai `PERLU CROP` di log. Output `0/50/100.jpg` jalur Tempel Tanggal = `300×300`, EM **12px** (glyph ~9,4px).
   - **Aturan 300×300 berlaku di semua jalur (Bagian K, 2026-11-20):** `merge_pdf_foto.py` punya `_normalize_stamp_source()` sendiri (module-level, dipakai sebelum `draw_textbox` saat deferred stamping) dan `fast_update_timemark.py` punya `_load_stamp_ready_clean()` (dipakai mode LaMa saat menyalin clean ke `dest_file`). Keduanya me-resize LANCZOS in-memory; **`.clean.jpg` di disk tidak pernah ditimpa**; clean non-persegi dibiarkan + log `PERLU CROP`. Default `yPos` Fast Update kini `220` (bukan `int(h*0.733)` = 219). 🛠️ Output lama yang masih 3048 px tidak diubah retroaktif — hanya berubah saat reprocess/merge.
   - **Posisi tanggal baku: `x = 14/300`, `y = 220/300`** (Bagian J, 2026-11-20). Sumber acuan = kartu galeri (`GalleryPanel.jsx:3729-3730`): `top: (yPos ?? 220)/300`, `left: (xPos ?? 14)/300`. `_standard_date_box()` di `edit_timemark_ide1.py:62` memakai `y1 = (220*h)//300` dan `x1 = int(w*0.047)` (=14 px pada 300) dan dipakai sebagai fallback `locate_date_box()` **serta** kotak mask LaMa. `get_text_box()` lama (`y2 = 0.82h`) sudah deprecated karena menaruh teks ~9 px lebih bawah dari kartu.
   - Deteksi guide/OCR tetap diprioritaskan; posisi `x/y` hasil deteksi itulah yang dipakai kartu (`meta.json`) dan engine, sehingga keduanya tetap sinkron. Sejak Bagian M2, teks **top-align** (`ty = sy1 + pad_y - bbox[1]`) dan pill ikut membesar bila band OCR lebih pendek dari glyph. Glyph atas hasil cap = `yPos + pad_y` (2 px pada 300×300); jangan kembali ke centering lama yang membuat glyph keluar pill.
    - **Simpan tanggal tidak boleh mereset galeri (2026-12-10).** Drag pada kartu (`InlineTimemarkBox`) memakai metadata respons simpan dan **tidak** memicu scan ulang; halaman, posisi gulir, dan filter dipertahankan. Simpan dari modal memakai refresh lunak: galeri lama dipertahankan bila refresh gagal, dan respons refresh yang dimulai sebelum drag tidak boleh menimpa koordinat lokal yang lebih baru (gabungkan berdasarkan timestamp, hapus override hanya bila sudah digantikan respons). Drag baru pada foto yang sama diblokir selama simpan masih berjalan. **Hapus per foto (2026-12-20)** mengikuti aturan yang sama: hasil `manual-edit` (`eraseBehindBox`, `bakeStamp: false`) diterapkan ke satu kartu dari `meta[nama]`, `outputUrl`, `cleanUrl`, `hasClean`, dan `baked` di respons — tanpa scan galeri — sehingga preview bersih + tanggal virtual berubah tanpa menggeser halaman, gulir, atau filter. Hapus ganda dan simpan drag/modal pada foto yang sama diblokir lewat kunci tulis per foto; refresh lunak yang dimulai lebih dulu tidak boleh menimpa hasil Hapus.
4. **Penghapusan teks lama = mask glif, BUKAN persegi box** (Bagian Z, 2026-11-23):
   - `lama_inpaint()` menurunkan mask dari piksel glif: deviasi terhadap median cincin, clamp Otsu 18–60, `MORPH_CLOSE 7×5`, dilate `3×3` dua kali, lubang diisi `floodFill`. **Dilarang** mengembalikan mask persegi `box + pad_y 0,45·box_h` — dulu menghasilkan pita blur 44–75 px yang menelan baris alamat/koordinat.
   - Setelah LaMa, jalankan `cv2.inpaint(..., TELEA, radius 3)` pada mask yang sama (penutup ghost LaMa bernilai 127–205).
   - Retry residu **tidak** melebarkan box (box melebar ke atas akan menggeser label `N.txt` tiap run). Retry hanya `mask_grow=2`.
   - `diffuse_fill` hanya dipakai bila LaMa mengembalikan `None`.
5. **Verifikasi residu `_glyph_residual_ratio` wajib relatif, bukan absolut:**
   - Ukur dari **high-pass lokal** (`GaussianBlur σ=3`), hanya piksel yang benar-benar berubah (`|out − src| ≥ 6`) dan searah simpangan asli, ambang 35% simpangan.
   - **Dilarang** memakai sinyal `gray_out > 205`: pada latar terang ia menghitung latar hasil sebagai residu (JPL 28 rasio 0,84 padahal teks sudah hilang).
   - Ambang: retry `0,12`, `needCorrection` `0,20`.
6. **`.clean.jpg` adalah hasil bersih, bukan arsip sumber:** hanya disimpan bila `needCorrection = false`; bila beresidu, file lama **dihapus** (kalau tidak, run berikutnya memakai gambar ber-ghost sebagai dasar).
7. **Label `N.txt`** ditulis dari box deteksi (tinggi `max(16, h·0,053)`), tidak dipotong paksa 16 px — label `bh 0,08` (=24 px pada 300) dulu kehilangan 8–10 px dasar glif sehingga residu.
8. **Kecocokan `identifier` schedule vs nama folder foto wajib sama** (ditemukan 2026-11-23). `build_schedule_lookup()` memakai kunci `(btp, category, identifier, photo)`. Bila schedule menulis `JPL 27 CLT-BOO` tetapi folder foto `JPL 27 BOO-CLT`, lookup gagal dan engine diam-diam memakai `date.txt` lama — hasilnya cap tanggal bulan yang salah (kasus nyata: PDF Maret 2025 bercap September 2025). Saat memakai schedule dari bulan lain, **samakan `identifier` dengan nama folder foto** atau periksa `dateText` di `meta.json` sebelum merge.


---

#### 📄 STEP 5: Penggabungan Kembali ke PDF (`merge_pdf_foto.py`)
1. **Halaman foto lama DIHAPUS, bukan ditambal** (`_delete_photo_pages`, `merge_pdf_foto.py:449`):
   - Layer 1: batas QR code — halaman setelah halaman checklist terakhir yang punya QR dihapus.
   - Layer 2–4: header `FOTO`/`DOKUMENTASI`/`PENUNJANG`, heuristik `≥2 gambar`/`teks < 80 char + gambar`, fallback OCR untuk PDF hasil scan.
   - Halaman foto baru dibangun ulang: **3 foto per aset** (`Foto 0%`/`50%`/`100%`, slot `31,5–180,3`, `210,4–359,2`, `389,8–538,6` pt), **4 aset per halaman**, ukuran A4 `595×842`.
   - Konsekuensi yang benar: grid foto lama (mis. grid 9 foto dari produk lain) akan **hilang** dan diganti layout 3 foto standar. Ini perilaku yang diminta User, bukan regresi.
   - Halaman 1 & 2 (checklist + lembar QR tanda tangan) dipertahankan apa adanya.
2. **Output**:
   - Disimpan di folder `{export_root}/05_pdf_merged/` dengan nama yang sama dengan PDF sumber target.
   - `doc.save(garbage=4, deflate=True, clean=True)` wajib.
3. **Auto-koreksi `Jumlah Core`** untuk berkas `SERAT OPTIK`/`OTB` (`correct_serat_optik_cores.apply_core_correction`, dipanggil `merge_pdf_foto.py:1794-1803`): redaksi sel lalu tulis `target_core` dari database aset. Ini yang mengubah JPL 01/02 `12 → 48` saat merge.
4. **Pengecualian foto per slot (opt-in, 2026-12-11):** `--exclude-photos <json>` membaca `{"excluded": ["Tim_N/BTP/KATEGORI/ASET/0.jpg", ...]}` relatif ke `--photos`, fail-closed bila manifest/entry tidak valid. Slot yang dikecualikan tidak dirender maupun diekspor `.unedited`; aset tanpa slot tersisa dihapus dari halaman, PDF tanpa aset tersisa dilaporkan `skipped`. Tanpa opsi ini perilaku merge tidak berubah. Detektor inset peta: `detect_map_photos.py`.

---

## 🖼️ MODUL 3B: EDITOR POSISI TANGGAL PER FILE (`GalleryPanel.jsx`, DULU GALERI & EDIT FOTO)

### 4.1 Layout, Ukuran Kartu & Anti-Geser
1. **Layout Pos Dua-Panel (Task 11)**:
   - Sub-tab Galeri tetap ter-mount dan memakai `.posShell`: toolbar Editor/Galeri + Asli/Edit/Bandingkan + kendali lama, bar filter selalu tampil, area utama `.posView` (Editor foto besar + filmstrip + prev/next, atau Galeri aset + `#allAssets` + grid foto), dan panel kanan `.posSide` berisi posisi tanggal (`#posStamp`, range X/Y, `#resetBox`, Hapus watermark, Simpan posisi Virtual Layer) atau ringkasan seleksi.
   - `FolderGroupsPanel` tidak dirender saat sub-tab Galeri; perubahan lokasi foto lewat modal `FolderExplorer` internal yang disetujui (peran `photos`), dan pilihan `editedDir` diteruskan ke seluruh aksi baca/tulis hasil edit.
   - Filter selalu tersedia: pencarian aset/detail/kategori/stasiun/nama PDF, sumber foto, PDF, stasiun/BTP, kategori, status (lengkap/belum lengkap/gagal OCR), **Tim** (`asset.tim`), **Tanggal pekerjaan** (tanggal jadwal/`targetFiles[].date`/`dateText`/`photo.meta.dateText`, multi-tanggal, label Indonesia, nilai ISO, tanpa jam dan tanpa mtime). Data kosong ditampilkan "Belum tersedia" bila sebagian; kriteria dengan data seluruhnya kosong disembunyikan.
   - Filter lokal tidak memicu scan ulang; seleksi memakai semantik `excludedAssets` dan hanya mengubah aset di hasil filter; tab, gulir, filter, seleksi, dan foto aktif bertahan saat berpindah tampilan.
   - Simpan posisi dan drag `InlineTimemarkBox` adalah Virtual Layer (`saveOnly: true`, `processImmediately: false`, tanpa `bake`); cap fisik hanya lewat aksi eksplisit **Tempel Tanggal**.
2. **Ukuran Kartu Nyaman**:
   - Mode Tampilan Komparasi (Asli/Edit/Bandingkan) dengan panel foto lebar sehingga detail foto terlihat besar dan jelas; filmstrip memuat semua foto hasil filter.
3. **Preview Timemark Anti-Geser (Drag & Drop)**:
   - Posisi kotak preview timemark dihitung menggunakan persentase relatif `top: (pos.y / 300) * 100%` dan `left: (pos.x / 300) * 100%`.
   - Kotak timemark **TIDAK BOLEH BERGESER** saat sidebar di-collapse, saat window di-resize, atau saat filter aktif.
3. **Sticky Freeze Filter Toolbar**:
   - Baris filter bagian atas kartu foto menggunakan posisi `position: sticky; top: 0; z-index: 40; backdrop-filter: blur(8px)`.
   - Toolbar filter tetap membeku di posisi atas saat pengguna menggulir (*scroll*) ratusan kartu foto ke bawah.

### 4.2 Lencana & Fitur Khusus Kolase di Galeri
1. **Lencana Status `🗂️ Kolase`**:
   - Ditampilkan di header kartu aset kolase (`CATUDAYA`, `PDSE`, `PTDS`, `PTLS`).
   - Berubah warna menjadi hijau `🗂️ Kolase Terpotong` jika foto hasil crop sudah ada di `03_photos_cropped_temp`.
2. **Filter Galeri Khusus Kolase**:
   - Opsi `🗂️ Hanya Foto Kolase ({jumlah})` pada dropdown filter tipe sumber foto.
3. **Tombol Potong Satuan (Single Auto-Crop `✂️`)**:
   - Mengirim request POST `/api/timemark/crop-collage-single` untuk memotong foto satuan secara instan tanpa harus mengulang seluruh pipeline.

---

## 📊 FITUR EKSPOR LAPORAN DINASAN & TABLO

### 5.1 Format Ekspor
Kemampuan ekspor berada di menu **Export Data Checklist** (dulu Ekspor Dokumen Excel) dan **Jadwal Pekerjaan** (dulu Schedule Sheet).
1. **Schedule Sheet Excel (`export_schedule_excel.py`)**:
   - Menyajikan rekapitulasi seluruh jadwal per tim, stasiun, aset, waktu mulai-selesai, dan daftar personil.
2. **Tablo Perawatan Excel (`export_tablo_excel.py`)**:
   - Format matriks kalender bulanan dengan pewarnaan per tim teknisi sintelis.
3. **Dinasan Harian Excel (`export_dinasan_excel.py`)**:
   - Format surat perintah penugasan dinas harian pegawai. Matriks harian memakai `P` bila personil hadir di ceklis dan `L` bila tidak (dasar formula `=COUNTIF(...,"L"/"P")`); mode ringkas lama tetap tersedia via `simple=True`.

### 5.2 Periode Ekspor (Wajib)
- **Auto-deteksi:** UI memanggil `POST /api/timemark/detect-excel-period` setiap sumber berubah dan otomatis mengisi Tahun & Bulan ke periode dominan (mis. `IMO\2026\6. JUNI` → `JUNI 2026`).
- **Tolak mismatch:** bila `(year, month)` tidak punya satu pun jadwal cocok padahal sumber berisi jadwal, backend mengembalikan **HTTP 400** dengan pesan periode yang tersedia (`validate_schedule_period()` di `export_tablo_excel.py` & `_validate_dinasan_period()` di `export_dinasan_excel.py`). Jangan mengisi `P` sebulan penuh secara diam-diam.
- **Default output:** bila *Folder Simpan Output Excel* kosong, berkas disimpan ke **Folder Root Bulan** sumber (`_resolve_month_root_dir()`, mis. `IMO\2026\6. JUNI`), bukan `logs/`. Folder yang dipilih manual tetap diprioritaskan; berkas sementara `temp_*` selalu ditulis ke `logs/`.

---

## 🔄 SUBSISTEM AUTO-UPDATER (CLOUDFLARE ZERO TRUST TUNNEL)

```mermaid
sequenceDiagram
    autonumber
    participant Client as SintelisUtility.exe (Pengguna)
    participant Cloudflare as update.sintelboo.my.id (Tunnel)
    participant UpdateServer as Server Port 8085 (Update Peladen)
    
    Client->>Cloudflare: GET /version.json
    Cloudflare->>UpdateServer: Forward request ke 127.0.0.1:8085
    UpdateServer-->>Client: Response: version, downloadUrl, fileSize, changelog
    Note over Client: Bandingkan SemVer Server vs App Lokal
    alt Jika Versi Server Lebih Tinggi (Misal v1.8.1 > v1.8.0)
        Client->>Client: Tampilkan dialog pemberitahuan pembaruan
        Client->>Cloudflare: Unduh SintelisUtility.exe?v=1.8.1
        Cloudflare->>UpdateServer: Stream biner 264 MB
        UpdateServer-->>Client: Biner tersimpan di %TEMP%\SintelisUtility_update.exe
        Client->>Client: Jalankan updater.ps1 & Terminate SintelisUtility.exe lama
        Client->>Client: Replace file biner aktif & Relaunch aplikasi baru
    end
```

### Aturan Emas Rilis Biner:
1. Target biner selalu dikompilasi via `01_scripts_pendukung/build_release.py` langsung ke `02_server_update/SintelisUtility.exe`.
2. Validasi rentang ukuran file: 170 MB – 270 MB.
3. `version.json` otomatis diperbarui dengan versi baru, ukuran byte, dan changelog terstruktur.
4. Server lokal port 8085 harus selalu dalam keadaan aktif (*listening*).

---

## 📝 CATATAN SEJARAH PERBAIKAN BUG HARI INI (17 OKTOBER 2026)

| Versi | Deskripsi Masalah | Solusi & File Terdampak |
| :--- | :--- | :--- |
| **v1.8.0** | Foto PDSE, PTDS, PTLS tidak terekspor (0 foto). | Perbaikan deteksi image placement `pdfplumber` dan penambahan suffix `_DD-MM` di `export_pdf_foto.py`. |
| **v1.8.0** | Fitur kolase hilang saat migrasi dari OCR-FOTO-P3STE. | Porting `auto_crop_collages.py`, `crop_collage_photos.py`, Step 1.5 di `pipeline_runner.py`, dan lencana kolase di `GalleryPanel.jsx`. |
| **v1.8.0** | Kotak preview timemark bergeser saat sidebar di-collapse; toolbar filter ikut tergulir. | Penggunaan koordinat persentase murni pada kotak timemark dan CSS `position: sticky; top: 0` pada filter toolbar di `GalleryPanel.jsx`. |
| **v1.8.1** | Schedule PDSE, PTDS, PTLS tidak terbuat / tidak cocok dengan folder foto. | Sinkronisasi `multi_date_lookup` di `scheduler.py` dan perbaikan path `asset_waktu_mapping.json` & `data_acuan_tenaga_gabungan.json` di `run_desktop_webview.py`. |
| **v1.8.2** | Risiko tumpang tindih berkas multi-tanggal untuk SINYAL & AXC serta berkas ganda tanggal sama `(2).pdf`; Step 2 lambat karena duplikasi folder fisik warisan ADR-013. | Perluasan Early Binding `multi_date_lookup` ke `SINYAL` & `AXC`, auto-suffix `_part{n}` untuk file `(2).pdf`, dan penyederhanaan Step 2 menjadi stateless instan di `export_pdf_foto.py`, `scheduler.py`, `merge_pdf_foto.py`, & `extract_pdf_dates.py`. |

---

## 🔬 7. KOMPARASI DETAIL PIPELINE: `OCR-FOTO-P3STE` VS `SINTELIS UTILITY DESKTOP APP`

Berikut adalah perbandingan rinci antara menu Pipeline di proyek `OCR-FOTO-P3STE` (arsitektur web Next.js) dengan `Sintelis Utility` (aplikasi desktop WebView2):

### 7.1 Perbandingan Langkah-Langkah Pipeline (Step Matrix)

| Tahap | Proyek `OCR-FOTO-P3STE` (Web App) | Proyek `Sintelis Utility` (Desktop App) | Catatan / Status Penyelarasan |
| :--- | :--- | :--- | :--- |
| **Ekstraksi Foto** | Memiliki 2 opsi terpisah di grid: <br>1. `Step 1`: Ekstraksi Stream Asli (`export_pdf_foto.py`)<br>2. `Step 1 Crop`: Crop Render 300 DPI (`--render-crop`) | Digabungkan ke dalam **`Step 1: Ekstraksi Foto PDF`** dengan auto-detect & auto-fallback placement. | Di Desktop App, mode render-crop dijalankan secara otomatis jika ekstraksi stream tidak menemukan gambar. |
| **Auto-Crop Kolase** | **`Step 1.5: Auto-Crop Kolase`** (`auto_crop_collages.py`). Memotong foto grid kolase 300x300. | **`Step 1.5: Auto-Crop Kolase (White-Seam)`** (Telah diintegrasikan per v1.8.0). | Identik 100%. Ditambah fitur Single Crop instan di Galeri. |
| **Ekstraksi Tanggal** | **`Step 2: Ekstraksi Tanggal`** (`extract_pdf_dates.py`). Mengambil tanggal target & multi-tanggal. | **`Step 2: Ekstraksi Tanggal Checklist`** (`extract_pdf_dates.py`). | Identik. Menghasilkan `date.txt` di setiap folder aset. |
| **Penjadwalan Tim** | **`Step 3: Penjadwalan Tim`** (`scheduler.py`). Membentuk `schedule.json`. | **`Step 3: Penjadwalan Tim & Alokasi Waktu`** (`scheduler.py`). | Di Desktop App telah disempurnakan dengan `multi_date_lookup` (v1.8.1). |
| **Koreksi Personil** | **`Step 3.5: Koreksi Personil`** (Tampil sebagai tombol step di grid pipeline utama). | Dulu dipisahkan ke sub-tab **Koreksi Dokumen** (`CorrectionPanel.jsx`); UI **Audit & Koreksi Personil** diarsipkan/dilepas pada Task 8. | API, mesin, cache, dan panduan pemulihan tetap ada di `Architecture.md` bagian 7; menu aktif kini **Editor Core Serat Optik**. **Personil & No. SC** tetap tersedia di **Editor Dokumen** dan alur P3-STE. |
| **Watermark Timemark** | **`Step 4: Edit Timemark`** (`edit_timemark_ide1.py`). Mendukung Vision & HSV. | **`Step 4: Edit Watermark Timemark Foto`**. Pilihan detektor via dropdown di awal. | Identik. Di Desktop terintegrasi drag-box preview dan inpainting background. |
| **Penggabungan PDF** | **`Step 5: Gabung PDF`** (`merge_pdf_foto.py`). | **`Step 5: Penggabungan PDF Final A4`** (`merge_pdf_foto.py`). | Identik. Di Desktop mendukung opsi *Timpa Langsung* eksplisit + publikasi no-clobber/klaim (`file_guard`). |
| **Core Serat Optik** | **`Step 6: Core Optik`** (`correct_serat_optik_cores.py`). Koreksi jumlah core JPL & OTB. | **Menu Editor Core Serat Optik** (dulu sub-tab **Koreksi Dokumen**, `CorrectionPanel.jsx`). | Di Desktop tidak masuk loop sekuensial pipeline otomatis; koreksi dijalankan manual dengan konfirmasi dan log hasil per berkas. |

### 7.2 Perbedaan Arsitektural Lainnya:
1. **Mode Folder Sumber**:
   - `OCR-FOTO-P3STE`: Wajib 2 folder sumber kaku (`01_pdf_source` dan `02_pdf_target`).
   - `Sintelis Utility`: Menyediakan **Mode 1 Folder Tunggal** (menangani ceklis 2026 mandiri) dan **Mode 2 Folder Klasik** (komparasi 2026 vs 2025).
2. **Penanganan Multi-Tanggal (ADR-013 vs v1.8.1)**:
   - Di `OCR-FOTO-P3STE`, pemecahan folder multi-tanggal dilakukan saat Step 2 (`prepare_multi_date_folders`).
   - Di `Sintelis Utility`, penambahan suffix dilakukan lebih awal di Step 1 (`export_pdf_foto.py`) dan `scheduler.py` (Step 3) membaca pola yang sama via `multi_date_lookup`.
3. **Penyatuan Menu (14 menu, Task 9)**:
   - `OCR-FOTO-P3STE` memecah fitur ke dalam 5 halaman web terpisah.
   - `Sintelis Utility` merangkum alur menjadi 14 tujuan navigasi dalam sidebar ciut: **Unduh Checklist P3-STE**, **Rename PDF**, **Editor Dokumen**, **Editor Core Serat Optik**, **Cek Kelengkapan Aset**, **Proses Timemark**, **Editor Posisi Tanggal per File**, **Editor Tanggal Per Foto**, **Jadwal Pekerjaan**, **Export Data Checklist**, **Data Pegawai**, **Aktivitas**, **Pengaturan**, dan **Tentang & Pembaruan**.
   - Dulu nama sub-tab lama: `Pipeline` → Proses Timemark, `Schedule Sheet` → Jadwal Pekerjaan, `Galeri Foto` → Editor Posisi Tanggal per File, `Ganti Tanggal Foto` → Editor Tanggal Per Foto, `Profil Pegawai` → Data Pegawai, `Koreksi Dokumen` → Editor Core Serat Optik, `Ekspor Dokumen Excel` → Export Data Checklist. ID internal sub-tab/endpoint lama dipertahankan demi kompatibilitas.

---

## 👥 8. ARSITEKTUR DUA AGEN (TWO-AGENT COLLABORATION)

Untuk mencegah kesalahan, regresi, atau berkurangnya fitur saat pengembangan/migrasi, sistem mengadopsi pola kolaborasi dua peran sub-agen:

```mermaid
sequenceDiagram
    autonumber
    actor User as Pengguna / Product Owner
    participant Dika as Agen DIKA (Reviewer & QA Architect)
    participant Fathur as Agen FATHUR (Lead Builder & Executor)
    participant RepoTarget as Sintelis_Update_Server (Target)
    participant RepoBase as OCR-FOTO-P3STE (Acuan Dasar)

    User->>Dika: Berikan tugas / rencana fitur baru
    Dika->>RepoBase: Periksa implementasi & flowchart acuan
    Dika->>RepoTarget: Bandingkan kondisi kode saat ini
    Dika->>Dika: Susun RFC / Brief Teknis & Checklist Zero Regression
    Dika->>Fathur: Delegasikan instruksi eksekusi presisi
    Fathur->>RepoTarget: Lakukan coding / refactoring
    Fathur->>RepoTarget: Jalankan smoke test & build_release.py
    Fathur-->>Dika: Laporan hasil eksekusi + log/diff
    Dika->>RepoTarget: Verifikasi kepatuhan & uji output
    Dika-->>User: Laporan status final kepada Pengguna
```

### 1. Agen DIKA (Reviewer & QA Architect - Read Only)
- **Acuan Dasar**: Menjadikan repositori `OCR-FOTO-P3STE` dan dokumen `Feature_Specs_and_Rules.md` sebagai patokan mutlak.
- **Tanggung Jawab**:
  - Mengaudit rancangan kode sebelum diubah.
  - Memastikan seluruh fitur (seperti Multi-Tanggal, isolasi `(2).pdf`, auto-crop kolase white-seam, durasi jadwal) terpenuhi tanpa regresi.
  - Menyusun Technical Briefing / RFC untuk dieksekusi.

### 2. Agen FATHUR (Eksekutor & Lead Builder - Read & Write)
- **Target Kerja**: Repositori `Sintelis_Update_Server`.
- **Tanggung Jawab**:
  - Menulis dan memodifikasi kode secara bedah presisi sesuai RFC dari Agen Dika.
  - Menjalankan pengujian sintaks, smoke test dataset, dan build PyInstaller `build_release.py`.
  - Melakukan sinkronisasi balik skrip ke `OCR-FOTO-P3STE/scripts/`.

---

## 🛡️ 9. ATURAN BAKU FITUR DILUAR TIMEMARK: GANTI PERSONIL & AUTO-UPDATE

### 9.1 Fitur Ganti Personil & Nomor SC (`personnel_changer_engine.py`)
1. **Dilarang Menggunakan Koordinat Hardcoded**:
   - Seluruh penempatan kotak putih (*redaction fill*) **wajib** dihitung secara dinamis dari garis fisik halaman formulir melalui `page.get_drawings()`.
2. **Aturan Inset Margin Aman**:
   - Kotak putih wajib menggunakan margin $+1.0\text{ pt}$ (kiri & atas) dan $-1.0\text{ pt}$ (kanan & bawah) dari garis sel fisik agar tidak menimpa garis pembatas sel.
3. **Standar Tipografi Form KAI**:
   - Font wajib menggunakan `DejaVuSans-Bold` (bukan `Helvetica`).
   - Argumen `fontname='DejaVuSans-Bold'` wajib disertakan bersamaan dengan `fontfile` pada PyMuPDF `insert_text`.
   - Ukuran font standar: **7.8 pt** untuk Nama Personil, **7.0 pt** untuk Nomor SC.

### 9.2 Fitur Auto-Update Client (`updater_engine.py`)
1. **Dilarang Menggunakan Flag `/T` pada `taskkill`**:
   - Updater `cmd.exe` dilahirkan oleh proses aplikasi Python. Penggunaan flag `/T` (*tree kill*) akan membunuh `cmd.exe` itu sendiri sebelum sempat menimpa biner atau me-restart aplikasi.
2. **Dilarang Menggunakan `timeout` pada Non-Interactive Shell**:
   - Jeda waktu dalam skrip batch latar belakang wajib menggunakan `ping 127.0.0.1 -n {detik + 1} >nul`.
3. **Isolasi Proses Penuh via Shell RPC (VBScript Wrapper)**:
   - Peluncuran skrip updater wajib dibungkus VBScript tersembunyi (*window style 0*) dan dijalankan via `os.startfile(vbs_file)`. Pemanggilan didelegasikan ke `explorer.exe` (Windows Shell RPC) sehingga independen mutlak dari siklus hidup Python.
4. **UX Auto-Restart & Reopen**:
   - Begitu unduhan selesai (100%), antarmuka webview wajib memicu otomatis proses pemasangan dan memuat ulang aplikasi ke versi terbaru tanpa memerlukan intervensi tombol manual berulang dari pengguna.


---

## 🏷️ 9. ATURAN RESOLUSI ALIAS NAMA BERKAS ARSIP (BIDIRECTIONAL ALIAS MAPPING)

Untuk menjembatani perbedaan antara kode aset master modern dan nama berkas fisik arsip historis (seperti arsip 2025 yang membawa typo atau penamaan lama lapangan), sistem memberlakukan aturan pemetaan alias dua arah:

| Berkas Lapangan (Arsip 2025) | Aset Master Sintelis | Lingkup Isolasi | Penanganan Engine |
| :--- | :--- | :--- | :--- |
| `PERAWATAN SINYAL J12B MSG ...` | `SINYAL J12 MSG` | Khusus Stasiun `MSG` | `matchFileToAsset`, `idMatches`, `IDENTIFIER_EXCEPTIONS`, `merge_pdf_foto.py` |
| `PERAWATAN AXLE COUNTER ZP 41B BOO ...` | `AXLE COUNTER ZP 41 BOO` | Khusus Stasiun `BOO` | `matchFileToAsset`, `idMatches`, `IDENTIFIER_EXCEPTIONS`, `merge_pdf_foto.py` |
| `PERAWATAN PTLS MSG ...` | `PTLS MSG` (Target: 1) | Stasiun `MSG` | Diselaraskan seragam dengan stasiun BTP BD lainnya (`target: 1`) |

> [!WARNING]
> **Prinsip Isolasi Alias:** Aturan alias `J12B` $\leftrightarrow$ `J12` **HANYA** berlaku jika lokasi terdeteksi sebagai `MSG`. Stasiun `CLT` dan `BTT` memiliki sinyal keluar `J12A` dan `J12B` terpisah secara fisik sehingga tidak boleh dialiaskan sembarangan!

---

## 🔤 10. STANDAR BAKU TIPOGRAFI & INJEKSI FONT (DEJAVUSANS-BOLD 7.2 PT)

Seluruh checklist perawatan P3STE dibuat menggunakan pustaka TCPDF dengan format font embedded **`DejaVuSans-Bold`**. Seluruh mesin yang melakukan manipulasi teks (seperti `personnel_changer_engine.py` dan `date_changer_engine.py`) wajib menaati aturan berikut:

1. **Dilarang Keras Hardcode `Helvetica-Bold`:**
   PyMuPDF merender `Helvetica-Bold` dengan bentuk tipis dan sempit yang menimbulkan kontras visual jomplang (*belang*) terhadap teks tabel asli.
2. **Wajib Menyematkan Berkas `fontfile`:**
   Setiap pemanggilan `page.insert_text(...)` wajib menyertakan path berkas `DejaVuSans-Bold.ttf` via parameter `fontfile=font_file` untuk mencegah eksepsi `ValueError: font is unsupported`.
3. **Penguncian Titik Baseline `origin`:**
   Hindari penghitungan posisi Y manual `(bbox.y1 - 1.5)`. Selalu gunakan titik tipografi bawaan `target_span.get("origin")` agar teks pengganti duduk persis di garis baris yang sama dengan teks aslinya.
4. **Ukuran Standar Font:**
   - Tanggal Halaman 1: **`7.2 pt`** (DejaVuSans-Bold)
   - Tanggal Header Foto: **`7.2 pt`** (DejaVuSans-Bold, rata tengah kanvas via `custom_font.text_length(...)`)
   - Nama Personil: **`7.8 pt`** (DejaVuSans-Bold)
   - No. SC Personil: **`7.0 pt`** (DejaVuSans-Bold)





---

## 🗂️ 11. ATURAN SINGLE LOCATION FOLDER & MAPPING JSON (MULTI-ASSET CHECKLIST)

Untuk checklist dokumen yang memuat banyak baris aset dalam 1 lokasi stasiun yang sama (contohnya **Catu Daya, PDSE, Serat Optik, PTDS, PTLS, JPL, PTPP**):

1. **Folder Foto Tunggal per Lokasi:**
   - Folder ekspor foto mentah (`03_photos_export`) dan foto hasil edit (`04_photos_edited`) **TIDAK DIBAGI PER BARIS ASET**, melainkan hanya 1 folder per lokasi/stasiun (misal: `BTP BD/CATUDAYA/CGB/`). Hal ini dirancang agar pengguna tidak perlu mengedit foto yang sama berulang kali di folder berbeda.
2. **Kamus Pemetaan Berkas (`asset_location_mapping.json`):**
   - Disimpan di root folder ekspor foto dan folder logs.
   - Menyimpan pemetaan multi-indeks: `by_location`, `asset_to_location`, `pdf_to_location`, dan `pdf_to_assets`.
3. **Penanganan Penggabungan Dokumen (`merge_pdf_foto.py`):**
   - Saat menyisipkan foto ke dokumen PDF yang memuat lebih dari 1 baris funcloc, sistem mengambil foto dari folder lokasi yang terdaftar pada `asset_location_mapping.json`.
   - Jika suatu baris aset tidak memiliki foto khusus, foto diduplikasi secara otomatis dari baris pertama dokumen tersebut (`photo_paths[identifier] = first_found_photos`).
4. **Isolasi Penuh Kategori Multi-Row Murni:**
   - Kategori yang memang memiliki unit foto fisik berbeda per baris aset (**`WESEL`**, **`SINYAL`**, **`AXC`**) dikecualikan secara ketat (`MULTI_ROW_CATEGORIES`) dan tetap menggunakan alur foto per nomor aset (misal: `W11`, `11A`, `ZP 41`).

---

## 🖱️ 12. STANDAR INTERAKSI DRAG-AND-DROP & PERSISTENSI TIMEMARK BOX

1. **Anti-Flicker Drag Over (CSS `pointer-events: none`):**
   - Seluruh overlay visual penanda drag (seperti `isDragOver` dengan warna amber pada kartu galeri) **wajib** memiliki properti CSS `pointerEvents: 'none'`. Hal ini mencegah pointer mouse melakukan hit-testing pada overlay yang memicu loop tak berujung `dragleave` ↔ `dragenter`.
   - Event `onDragLeave` wajib memiliki penjaga boundary kontainer:
     `if (e.currentTarget.contains(e.relatedTarget)) return;`.
2. **Sticky Timemark Coordinates (`lastTimemarkPos`):**
   - Posisi koordinat penanda timemark (`xPos`, `yPos`) yang disesuaikan pengguna pada salah satu foto wajib dipertahankan ke dalam sesi aktif dan `localStorage` (`sintelis_last_timemark_pos`).
   - Saat pengguna melakukan penggantian foto via drag-and-drop:
     - Frontend mengirim koordinat terakhir `lastTimemarkPos` ke endpoint `/api/timemark/replace-photo`.
     - Backend memprioritaskan koordinat tersebut dan mengoper parameter `--x-override` dan `--y-override` ke engine `edit_timemark_ide1.py` dengan flag `--ignore-manual`.
     - Metadata `meta.json` diperbarui secara serentak di folder output primer dan alternatif.

---

## 🚫 13. ATURAN KERJA AI: DILARANG AUTO-BUILD (MANUAL BUILD OLEH USER)

> [!CAUTION]
> **Wajib Ditaati oleh Seluruh Sesi Chat & AI Agent (Antigravity):**
> Setelah AI menyelesaikan pengubahan kode, penambahan fitur, atau perbaikan bug:
> 1. **Dilarang mengeksekusi otomatis:** `build_and_deploy.bat`, `python build_release.py`, atau PyInstaller.
> 2. **AI hanya boleh memverifikasi frontend:** menjalankan `npm run build` untuk memeriksa tidak ada galat sintaks/JSX.
> 3. **Eksekusi build diserahkan kepada User:** Biarkan user yang mengeksekusi `build_and_deploy.bat` secara manual guna mencegah bentrok (*file lock / race condition*) antar sesi chat yang berjalan simultan.


---

## 🗓️ 14. EDITOR TANGGAL PER FOTO — ARSIP BEBAS (DULU GANTI TANGGAL FOTO / BATCH DATE EDITOR)

Fitur ini dirancang bagi pengguna yang memiliki hasil ekstraksi foto inspeksi dari beberapa bulan lalu dan hanya ingin memperbarui tanggal watermark tanpa menjalankan pipeline lengkap. Menu aktif bernama **Editor Tanggal Per Foto** (`BatchDateEditorPanel.jsx` + `BatchDateEditorPanel.css`, namespace `.bd*`; Task 12 + Review 12a/b).

1. **Sumber Bebas & Jalur Relatif (Task 10/12):**
   - Sumber foto dapat berupa direktori arsip bebas, termasuk subfolder, tanpa kewajiban struktur `Tim_*` atau `schedule.json`. Sistem memindai sumber secara rekursif dan menyalin path relatif ke folder tujuan terpisah (default `04_edited_photos`).
   - Lokasi sumber/tujuan diatur lewat Explorer internal multi-peran (`source`/`out`) atau input manual; pilihan manual mandiri tidak boleh hilang karena scan default. `editedDir` eksplisit di-resolve dengan `os.path.normpath` tanpa fuzzy (Review 11c).
2. **Layout Dua-Panel `.bdShell` (Task 12):**
   - Toolbar Editor/Galeri, Asli/Edit/Bandingkan, opsi lanjutan (ukuran kartu, teks/jam/detektor, Refresh, Tempel batch), filter lokal, filmstrip + prev/next + paging, dan panel kanan berisi input tanggal, posisi 300×300 di `.photoField`, reset, cakupan **Foto ini / Satu folder**, target hasil relatif, simpan, batch, serta daftar tercentang.
   - Modalnya dipisah ke `BatchTimemarkEditorModal.jsx` dan memakai respons lokal (`onSaved(data)`) tanpa scan ulang. Dua folder dengan nama JPG sama (`0.jpg`) tetap terpisah; toggle 03/04 per foto dipertahankan.
3. **Virtual Layer vs Tempel Tanggal ke JPG (wajib dibedakan):**
   - Drag, Hapus, dan **Simpan perubahan** adalah Virtual Layer (`saveOnly: true`, `processImmediately: false`, `bakeStamp: false`): hanya metadata/koordinat yang disimpan, foto asli utuh, respons lokal tanpa scan ulang. Tanggal dicetak tanpa jam (`--no-time`) dan tanpa schedule.
   - **Tempel Tanggal ke JPG** adalah tindakan fisik terpisah (`bake-stamp`) dengan dialog konfirmasi yang menampilkan cakupan (`Foto ini`/`Satu folder`/`Folder tercentang`) dan lokasi hasil; tombol Batal tidak memanggil API.
   - Simpan Virtual Layer satu folder ditolak (HTTP 422) bila hasil edit folder belum lengkap; UI menonaktifkan `#bdSaveChange` dan menampilkan petunjuk ekspor (`#bdMissingOutput`/`#bdExportMissing`). Jangan melaporkan sukses parsial.
4. **Pembatalan Batch Arsip (Review 12b, belum final):**
   - Batch arsip berjalan memakai flag `--cancel-file` yang diperiksa engine di batas OCR/foto (proses tidak dibunuh paksa), endpoint terpisah `/api/timemark/batch-date-cancel` (hanya batch aktif dengan `runId` cocok; 409 bila tidak ada), status `cancelled`/`cancelRequested`/`runId`, hasil selesai dipertahankan, lock dilepas di `finally`, dan UI `#bdCancelBatch` + pesan jujur; Terapkan dapat diulang.
   - Tombol batal baru aktif setelah ID pekerjaan diterima. Server menolak ID kosong atau usang agar pembatalan tidak menghentikan batch lain.
5. **Backend Endpoint:**
   - `/api/timemark/batch-update-date`, `/api/timemark/manual-edit` (Virtual Layer `saveOnly`), `/api/timemark/bake-stamp` (fisik eksplisit), dan `/api/timemark/batch-date-cancel`; seluruhnya memakai aturan klaim/keamanan berkas (bagian 24).


---

## 🧭 15. ARSITEKTUR KOTAK TIMEMARK INTERAKTIF & ISOLASI KOORDINAT PER-FOTO

Fitur draggable timemark box memungkinkan penyesuaian posisi watermark langsung pada kartu galeri (*inline*) maupun modal. Untuk mencegah anomali visual dan desinkronisasi antar-foto, aturan berikut wajib ditaati:

1. **Aturan Baku Larangan Pengosongan DOM Style (`boxRef.current.style.top = ''`):**
   - **Penyebab Bug "Box Mental ke Tengah (50%)":** Sesuai spesifikasi W3C CSS Flexbox, elemen berposisi `absolute` di dalam kontainer flex (`align-items: center` & `justify-content: center`) yang nilai `top`/`left`-nya dikosongkan (`''` / `auto`) akan secara instan ditarik paksa ke titik tengah (50% X & 50% Y).
   - **Aturan Solusi:** Dilarang mengosongkan style ke string kosong `''`. Nilai `style.top` dan `style.left` wajib selalu dipasang secara eksplisit berbasis persentase:
     ```javascript
     if (boxRef.current) {
       boxRef.current.style.left = `${(normX / 300) * 100}%`;
       boxRef.current.style.top = `${(normY / 300) * 100}%`;
     }
     ```
2. **Isolasi State Koordinat Mandiri per Foto (`photoCoordsMap`):**
   - Menghindari ketergantungan pada variabel global `lastTimemarkPos` saat merender foto yang sudah memiliki riwayat edit.
   - Menggunakan peta koordinat per `targetKey` (`${relDir}/${photoName}`):
     ```javascript
     const [photoCoordsMap, setPhotoCoordsMap] = useState({});
     ```
   - Setiap foto (`Foto 0%`, `Foto 50%`, `Foto 100%`) mengunci koordinatnya secara independen. Mengedit Foto 50 atau Foto 100 **tidak boleh dan tidak akan pernah** mengubah posisi Foto 0 kembali ke tengah.
3. **Penguncian Dimensi Bounding Box 1:1 (`display: inline-block`):**
   - Pembungkus gambar (`img-wrapper`) wajib menggunakan `display: inline-block` (bukan `inline-flex`) dengan `lineHeight: 0`.
   - Perhitungan drag (*Pointer Event*) mengukur dimensi rendered elemen `<img>` secara langsung (`imgEl.clientWidth` & `imgEl.clientHeight`) agar rasio skala `0 - 300` presisi 1:1 dengan parameter `--y-override` dan `--x-override` pada engine Python.
4. **Isolasi Modal Editor (`applyToFolder = false`):**
   - Opsi *"Terapkan ke seluruh foto dalam folder ini"* (`applyToFolder`) pada `TimemarkEditorModal` maupun `BatchTimemarkEditorModal` **wajib diset default `false`**.
   - Menyimpan revisi pada 1 foto tidak boleh menimpa koordinat foto lainnya di folder yang sama kecuali jika pengguna secara sadar mencentang checkbox tersebut.

---

## ⚡ 16. OPTIMALISASI RUANG VISUAL GALERI (ULTRA-COMPACT HEADER & COLLAPSIBLE FILTER)

Untuk memaksimalkan area kerja peninjauan foto inspeksi di layar desktop:

1. **Ultra-Compact Bento Header:**
   - Header utama aplikasi (`BentoHeader.jsx`) mendukung mode ciut (*collapsed*) dengan tinggi ramping (~38px) dibandingkan mode penuh (~125px).
   - Menyediakan tombol *toggle* `[Detail ▼]` / `[Ciutkan Header ▲]`.
   - Preferensi pengguna disimpan permanen di `localStorage` (`sintelis_bento_collapsed`).
2. **Single-Row Toolbar Galeri (~44px):**
   - Menyatukan pemilih folder sumber, path, tombol refresh, counter status kelengkapan, toggle mode tampilan (`✨ 04`, `📷 03 & ✨ 04`, `📷 03`), ukuran kartu (`Fokus` / `Standar`), dan pemilih detektor (`Google Vision AI` / `Metode Biasa`) dalam satu baris horizontal yang hemat ruang.
3. **Collapsible Filter Bar (`[⚡ Filter]`):**
   - Bar filter target PDF, stasiun, kategori aset, kelengkapan, dan pencarian teks disembunyikan secara default (0px *overhead* vertikal).
   - Dibuka via tombol `[⚡ Filter]` yang menampilkan badge jumlah filter aktif dan tombol reset cepat.

---

## 🚀 17. FAST TARGETED REFRESH (PENANGANAN JARINGAN LAMBAT / NETWORK DRIVE)

Saat foto disimpan di Network Drive (misal drive `Z:\...`), operasi pemindaian ulang seluruh folder (`fetchPhotos()`) memakan waktu lama dan menyebabkan *lag* yang signifikan.

1. **Mekanisme Single Photo Refresh (`refreshSinglePhotoCard`):**
   - Setelah operasi edit timemark tunggal selesai, frontend memanggil fungsi `refreshSinglePhotoCard(targetKey, newMeta)` alih-alih me-reload seluruh direktori.
   - Hanya memperbarui satu objek foto di memori state React secara instan.
   - Menginjeksi parameter timestamp cache buster `?_v=${Date.now()}` khusus pada URL foto tersebut agar browser langsung menampilkan hasil gambar terbaru dari backend tanpa mengganggu foto lainnya di layar.


---

## 🔬 18. MULTI-COLUMN & SINGLE-COLUMN ADAPTIVE OTB/JPL CORE CORRECTION

Pembaruan engine koreksi nilai Jumlah Core Serat Optik & OTB (`correct_serat_optik_cores.py` & `CorrectionPanel.jsx` pada menu **Editor Core Serat Optik**, dulu Koreksi Dokumen):

### 18.1 Master Database Spek Core
- Sumber master: `otb_core_database.json` (terintegrasi ke dalam paket build PyInstaller).
- Aturan pencarian aset:
  1. Dicocokkan berdasarkan Funloc / Kode TRA (misal `TRA11799` = 48, `TRA11803` = 12, `TRA11830` = 24).
  2. Dicocokkan berdasarkan Nama Aset OTB normalisasi.
  3. Aset di luar database:
     - Jika teridentifikasi berkas/aset **JPL**: Default = **12**.
     - Jika teridentifikasi berkas/aset **Stasiun** (BOP, BTT, COS, MSG, CGB, dll.): Default = **24**.
- Format output nilai: **Hanya Angka** (misal: `"48"`, `"24"`, `"12"`), tanpa kata tambahan `"Core"`.

### 18.2 Grid Matematika Kolom Tabel & Perataan Presisi (Neighbor Alignment)
Batas outline tabel vertikal kanan terkunci di $X = 565.65\text{ pt}$ dan lebar setiap kolom $48.61\text{ pt}$.
Engine mendeteksi jumlah kolom $N \in [1, 5]$ dan menghitung koordinat kolom ke-$k$ ($M = N - 1 - k$):
- $X_1 = 565.65 - (M \times 48.61)$
- $X_0 = X_1 - 48.61$
- Posisi X Angka 2-digit: $X_{\text{origin}} = 537.14 - (M \times 48.61)$
- **Perataan Vertikal (Baseline Y):** Engine mendeteksi garis dasar teks angka asli tetangga pada baris 1.2 ($x > 320$, misal TRA11863 & TRA11830 dengan $Y = 376.00$), lalu menggunakan $Y$ baseline tersebut sehingga seluruh angka dalam baris 1.2 rata sejajar secara horizontal sempurna tanpa bergelombang.

### 18.3 True PDF Redaction Presisi Dua Tahap
Untuk mencegah bug PyMuPDF `need font file or buffer` saat modifikasi stream:
1. Tahap 1: Daftarkan seluruh annotasi redaksi aman dengan margin 1.5 pt dari garis batas:
   `Rect(col_x0 + 1.5, row_y0 - 2.5, col_x1 - 1.5, row_y1 + 2.5)`.
2. Tahap 2: Terapkan redaksi secara batch (`apply_redactions()`).
3. Tahap 3: Sisipkan font `DejaVuSans.ttf` (7.202 pt, regular) *setelah* redaksi selesai.
4. Tahap 4: Tulis teks angka rata tengah di $X = X_{\text{center}} - (\text{text\_w} / 2)$.
5. Berkas PDF disimpan ke berkas sementara lalu ditimpa secara atomik ke berkas asli dengan cadangan otomatis ke folder `backups/`.


## 📅 19. EKSPOR & IMPOR JADWAL EKSTERNAL (SCHEDULE.JSON) UNTUK SUBSET / PARSIAL FILE

Fitur ini menjawab kebutuhan pengguna ketika ingin memproses sebagian kecil berkas PDF (misal hanya 5 berkas perbaikan), di mana penjadwalan satu bulan penuh (Step 3) tidak dapat/tidak perlu dihitung ulang dari awal:

### 19.1 Alur Kerja (Workflow)
1. **Ekspor Jadwal Bulanan (`schedule.json`):**
   - Di menu **Jadwal Pekerjaan** (dulu tab **Schedule Sheet**), pengguna meninjau matriks jadwal bulanan (hasil Step 3 atau *Buat Schedule Otomatis*).
   - Pengguna mengklik tombol **`💾 Ekspor schedule.json`** di bilah atas samping tombol Excel.
   - Dialog *Save As* native Windows muncul dan pengguna dapat menyimpan `schedule.json` di direktori yang diinginkan (misal `D:\Jadwal\schedule_mei_2025.json`).
2. **Impor Jadwal di Proses Timemark:**
   - Di menu **Proses Timemark** (dulu Pipeline Proses), ketika memproses folder yang hanya berisi beberapa berkas PDF (misal 5 berkas):
   - Pengguna mencentang opsi **`📅 Gunakan Jadwal Tersimpan / Eksternal (schedule.json)`**.
   - Pengguna menekan tombol **`📄 Pilih...`** dan memilih berkas `schedule.json` yang telah diekspor sebelumnya.
   - Panel antarmuka memvalidasi berkas secara instan via endpoint `/api/timemark/schedule-info` dan menampilkan ringkasan jumlah aset dan hari kerja.
3. **Eksekusi Pipeline Parsial:**
   - **Step 1:** Ekstraksi foto PDF untuk 5 berkas saja.
   - **Step 1.5:** Auto-crop kolase berjalan normal.
   - **Step 2:** Ekstraksi tanggal checklist berjalan normal.
   - **Step 3 (Penjadwalan):** **Dilewati secara otomatis (*bypassed*)**, karena tanggal, jam dinas, dan tim kerja langsung diambil dari `schedule.json` eksternal.
   - **Step 4 (Watermark Timemark):** `edit_timemark_ide1.py` langsung membaca aset-aset pada 5 berkas tersebut dari `schedule.json` eksternal dan mencetak tanggal serta jam secara akurat.
   - **Step 5 (Penggabungan PDF):** `merge_pdf_foto.py` menggabungkan 5 berkas tersebut dengan foto hasil edit berstempel akurat.


## 🔌 20. ATURAN JAM DINAS & FOTO MULTI-ASET (SERAT OPTIK, PDSE, CATUDAYA)

Pembaruan engine alokasi jam kerja dinas dan pemisahan foto mandiri per baris aset (`scheduler.py`, `export_pdf_foto.py`, `merge_pdf_foto.py`):

### 20.1 Formula Durasi Waktu Per Kategori
1. **Serat Optik (OTB & JPL):**
   - Rumus: $\text{Durasi} = \text{Jumlah Core} \times 6\text{ menit}$.
   - Jumlah core dibaca dinamis per-baris aset dari master `otb_core_database.json` (berdasarkan kode TRA / Funloc atau nama OTB).
   - Nilai default bila tidak ada di database:
     - Berkas/aset JPL: **12 Core** ($12 \times 6 = 72\text{ menit}$).
     - Berkas/aset Stasiun: **24 Core** ($24 \times 6 = 144\text{ menit}$).
   - Contoh nyata (OTB 1-5 ER Bogor 28-05-2025):
     - OTB 1 (48 Core): 288 menit (08:30 s.d 13:18) -> Tim 1
     - OTB 4 (24 Core): 144 menit (08:30 s.d 10:54) -> Tim 2 (wrap karena Tim 1 melebihi 15:30)
     - OTB 5 (24 Core): 144 menit (10:54 s.d 13:18) -> Tim 2
     - OTB 2 (24 Core): 144 menit (13:18 s.d 15:42) -> Tim 2
     - OTB 3 (48 Core): 288 menit (15:42 s.d 20:30) -> Tim 2
2. **PDSE:**
   - Standar harian: **420 menit** (08:30 s.d 15:30).
   - Jika dalam satu hari terdapat $K$ baris aset PDSE, durasi dibagi rata: $\text{Durasi} = \max(15, \text{round}(420 / K))$.
3. **Catudaya:**
   - Standar dinas: **45 menit** per aset.

### 20.2 Alokasi Multi-Tim (Tim 1 & Tim 2)
- Jam dinas normal dimulai pukul `08:30` (menit ke-510) dan selesai pukul `15:30` (menit ke-930).
- Jika $\text{clock} + \text{durasi} > 930$ dan tim saat ini masih di bawah `tim_max` (Tim 1):
  - Sistem otomatis mengalihkan aset berikutnya ke **Tim 2** pada tanggal yang sama mulai pukul **08:30**.
  - Jika sudah berada di Tim 2 (`tim == tim_max`), jam terus berlanjut tanpa membuat tim fiktif baru.

### 20.3 Pemisahan Folder Foto Per-Aset (Photo Splitting)
Ketika opsi *Bagi Foto & Jam Sesuai Jumlah Baris Aset* (`split_multi_asset`) aktif:
1. `export_pdf_foto.py` mengekstrak foto ke folder lokasi dasar (`ER SINYAL BOO`) DAN menduplikasikannya ke folder masing-masing aset (`OTB 1 ER BOGOR`, `OTB 2 ER BOGOR`, dst.).
2. `edit_timemark_ide1.py` mencap stempel watermark foto per folder aset dengan tanggal, jam, dan Tim yang sesuai dari `schedule.json`.
3. `merge_pdf_foto.py` memprioritaskan folder spesifik aset terlebih dahulu saat menyematkan foto ke tabel baris lampiran PDF.

---

## 21. SPESIFIKASI AKSELERASI HARDWARE MULTI-DEVICE & OPTIMASI PDF

### 21.1 Aturan Pemindaian Perangkat (Hardware Profiling)
Aplikasi dan AI Agent wajib mendukung fleksibilitas instalasi di berbagai lingkungan PC (laptop dinas, PC kantor, PC server) dengan opsi setup:
1. **Opsi 1 (NVIDIA GPU / CUDA 11.8)**: Pilihan utama untuk PC ber-GPU NVIDIA (GTX 1050 atau lebih baru). Memproses foto ~0.7s - 1.2s per foto dengan `onnxruntime-gpu==1.18.0`.
2. **Opsi 2 (CPU & RAM Saja / PC Standar & GPU Non-NVIDIA AMD/Intel)**: Untuk PC kantor standar tanpa GPU dedicated atau PC ber-GPU AMD/Intel. Kecepatan ~3.5s - 7.0s per foto dengan `onnxruntime==1.18.0`.
   > [!WARNING] Catatan Status DirectML:
   > Operator Fast Fourier Convolution (FFC) pada model LaMa Inpainting memiliki operasi tensor frekuensi yang belum didukung oleh shader HLSL DirectX 12 DirectML (akan crash dengan galat `DmlExecutionProvider 80070057`). Oleh karena itu, kode aktual di `edit_timemark_ide1.py` dan `timemark_resident_service.py` secara baku disetel `providers = ['CUDAExecutionProvider', 'CPUExecutionProvider']`. Jangan menambahkan `DmlExecutionProvider` untuk LaMa tanpa pengujian stabilitas menyeluruh.

Skrip pemindaian dan instalasi otomatis tersedia di `01_scripts_pendukung/setup_ai_hardware.py`.

### 21.2 Pencegahan Kebocoran Memori & Bloat PDF (Garbage Collection)
1. **PDF Saving Standard**: Setiap operasi simpan dokumen PDF di `merge_pdf_foto.py` wajib menyertakan flag `garbage=4, deflate=True, clean=True`. Hal ini mencegah penumpukan objek gambar lama (*orphaned XObjects*) yang menyebabkan dokumen membengkak hingga puluhan atau ratusan megabyte.
2. **OpenMP & CPU Threading**: Lingkungan subprocess runtime selalu mengekspor `OMP_WAIT_POLICY=PASSIVE` dan `KMP_BLOCKTIME=0` untuk memastikan proses inferensi tidak memakan CPU di latar belakang saat idle.

---

## 22. LOGIKA EDIT & MANAJEMEN FOTO TERAKHIR (NOVEMBER 2026)

### 22.1 Isolasi Reset Per-Aset di Folder 04 (`04_photos_edited`)
Pada saat user menjalankan ulang (*rerun*) Step 4 untuk satu aset/kategori tertentu (misal hanya `SERAT OPTIK`), skrip `edit_timemark_ide1.py` mengumpulkan seluruh folder aset dari `all_jpgs` di `03_export_foto`. Sebelum memproses ulang, sistem menghapus folder aset lama tersebut di seluruh subfolder tim (`Tim_1` s.d `Tim_4` dan root) pada `04_photos_edited`. Dengan begitu:
- Aset yang sedang diproses ulang bersih dari meta/foto lama antar-tim.
- Kategori dan aset lain di `04_photos_edited` tetap utuh (tidak di-reset total).

### 22.2 Mencegah Pembuatan Folder Duplikat `Tim_1`..`Tim_4` Secara Otomatis
Pada fungsi sinkronisasi backend (`_handle_timemark_process_single` dan `_handle_timemark_replace_photo` di `run_desktop_webview.py`), penyalinan file ke folder tim alternatif (`alt_outs`) hanya dieksekusi jika folder tim tersebut sudah ada secara fisik sebelumnya (`os.path.isdir(target_dir)`). Perintah `os.makedirs(target_dir, exist_ok=True)` dihapus agar folder tim kosong tidak terbuat secara paksa pada proyek dengan struktur direktori direct (tanpa pembagian tim).

### 22.3 Native Drag & Drop pada WebView2
- **Rename PDF:** `App.jsx` menerima objek `File` dari drop langsung di React, di browser maupun desktop. Hanya `.pdf` (tanpa membedakan kapital) yang masuk daftar, dan nama yang sama ditambahkan sekali. Isi PDF dibaca saat pemrosesan. Klik **Pilih file** tetap membuka dialog native di desktop.
- **Bridge lama:** `run_desktop_webview.py` tidak memasang `DOMEventHandler` untuk drop karena serialisasi `dataTransfer.files` pernah memicu V8 OOM. Listener `sintelis-native-drop` di **Editor Dokumen** (dulu Ubah Tanggal PDF) dan sub-tab **Ubah Personil & No. SC** tetap dibatasi ke sub-tab aktif, tetapi backend tidak lagi mengirim event tersebut. Alur input di kedua sub-tab tidak ikut berubah.

### 22.4 Personil Beda Tanggal di "Ubah Personil & No. SC"
Tab `PersonnelChangerSubTab.jsx` mendukung konfigurasi personil berbeda per tanggal. User dapat memilih pill `🌐 Semua Tanggal (Default)` atau memilih tanggal spesifik `📅 DD-MM-YYYY` untuk mengeset personil khusus tanggal tersebut. Backend `/api/personnel-changer/apply` menerima payload array `items` yang berisi daftar `employees` per berkas PDF.

---

## 23. PANEL FOLDER TREE & NAVIGASI ATAS (BAGIAN X + REVISI X7–X17, 2026-11-23; SEJARAH)

> **Catatan aktif (23 Des 2026, Review 13d):** Sejarah di bawah menjelaskan panel lama `FolderGroupsPanel` yang masih diekspor untuk kompatibilitas. Navigasi 5 modul sudah diganti **14 menu** pada sidebar kiri yang dapat diciutkan (`BentoHeader`/`App.jsx`, Task 9). **Proses Timemark**, **Galeri / Editor Posisi Tanggal per File**, **Editor Tanggal Per Foto**, dan **Editor Core Serat Optik** kini memakai Explorer internal multi-peran (`ExplorerPanel.jsx`, Task 10); `FolderGroupsPanel` tidak dirender di sana. Editor Core memilih sumber lewat modal `FolderExplorer` tanpa mengubah pipeline; `FolderGroupsPanel` hanya dipertahankan sebagai ekspor kompatibilitas.

Komponen: `src/components/FolderTreePanel.jsx` — ekspor `TreeBody` (satu root), `FolderGroupsPanel` (grup folder + mode + footer TAHAPAN, kompatibilitas), dan `FolderTreePanel` default (wrapper lama, kompatibilitas). Backend: `GET /api/fs/tree`, `GET /api/timemark/asset-status` di `run_desktop_webview.py`. `Sidebar.jsx` sudah dihapus; navigasi 14 menu berada di `BentoHeader.jsx`/`App.jsx`.

### 23.1 Props komponen
```jsx
<FolderGroupsPanel
  groups={[{key,label,icon,rootPath,selectedPath,chip,followOf,total,missing,dim}]}
  activeKey="source"                         // grup tersorot sesuai sub-tab
  onSelectNode={(key,path,node) => {}}       // klik node: folder DAN berkas
  onChangeRoot={(key) => {}}                 // "Ganti folder…" -> dialog native
  onClearGroup={(key) => {}}                 // "✕ Kosongkan"
  onToggleFollow={(key) => {}}               // ikut anchor / mandiri
  running={false}                            // -> Ganti folder… + mode disabled
  storageKey="timemark"                      // -> sintelis.tree.<key>.collapsed
  mode="single"                              // 'single' | 'dual'
  onModeChange={(m) => {}}                   // segmented "1 Folder | 2 Folder"
  steps={stepLabels}                         // [{id,key,short,name}]
  selectedSteps={selectedSteps}              // -> counter n/6
  onToggleStep={(id) => {}}                  // centang dari footer panel
  stepStatus={pipelineState.step_statuses}   // pending|running|done|error
  progress="57/153"                          // teks hanya saat step running
/>
```
`TreeBody({rootPath, selectedPath, onSelect, storageKey, reloadToken, onRootCount, onMissing, maxHeight})` adalah badan lazy satu root; `reloadToken` dipakai tombol `⟳` header. Wajib **300 px** (naik dari 280 di X14 supaya segmented + label tahap tidak terpotong), rail 44 px saat ciut (bukan 0 px — target klik), `transition: flex-basis .22s`, toggle `Ctrl+B`.

### 23.2 Aturan baku panel
1. **Read-only** — tanpa rename/delete/drag; hanya pilih + buka-tutup.
2. **Lazy** — satu level per fetch. `▶` belum dimuat, `▼` sudah; folder kosong chevron hilang.
3. **Tanpa scan rekursif** — backend `depth=1`, `os.scandir` early-break untuk `hasChildren`.
4. **Ciut = rail 44 px** berisi tombol `»`, badge `n/6`, dan ikon grup (4 saat single, 5 saat dual) + dot bila terisi; `Ctrl+B`.
5. **State ciut tersimpan** di `sintelis.tree.<storageKey>.collapsed`; state lipat TAHAPAN di `sintelis.<storageKey>.stepsCollapsed`.
6. **Dot status** per node aset: hijau = sudah diedit, kuning = belum, merah = `needCorrection`, biru berdenyut = sedang diproses. Warna bukan satu-satunya penanda — selalu ada `title` teks.
7. **Skip nama**: `Thumbs.db`, `desktop.ini`, `.git`, `node_modules`, `backups`, `__pycache__`, semua awalan `.`.
8. **Urutan**: folder dulu, lalu file; natural sort (`ZP 10B` < `ZP 12A` < `ZP 12B`).
9. **Gagal fetch** → baris error di dalam node, bukan `alert`.
10. **Tidak menyentuh `tes\\`** — tidak ada operasi tulis sama sekali dari panel.
11. **Accordion eksklusif** — maksimal satu grup terbuka; hanya grup terbuka yang fetch.
12. **Path hilang** → probe `status=0`, chip merah `tidak ditemukan` + tombol aksi, tanpa render pohon.
13. **Satu-satunya jalan pilih folder = panel** — tidak ada lagi field teks path di kolom form; dialog native tetap lewat `Ganti folder…`.
14. **Footer `TAHAPAN` tetap** (`flex: 0 0 auto`), grup di atasnya yang scroll; baris 22 px, checkbox 14 px, dot 6 px (abu = menunggu, oranye berdenyut = jalan, hijau = selesai, merah = galat). Teks `57/153` hanya untuk step yang sedang jalan. Chevron header lipat footer tanpa mengubah `selectedSteps`.
15. **Baris akar selalu tampil** (X16): chevron `▼` = muat ulang root itu saja, nama folder bold + `title` path, badge jumlah isi, `⟳`; klik baris = pilih root. Anak mulai `depth 1`, file menampilkan ukuran (`B`/`KB`/`MB`) dari field `size` endpoint.
16. **`React.memo` efektif** (X17): `TreeBody` dan `GroupTree` di-`memo`; `renderRow` + semua callback panel di-`useCallback`; `groupList`/`RELEVANT` di-`useMemo`; konstanta `TAB_GROUP`/`RELEVANT_MAP`/`STEP_LABELS` di module scope. Tanpa virtualisasi — baris terlihat < 200.

### 23.3 Model grup + mode (menggantikan shared/override)
State di `TimemarkModule.jsx`, dipersisten di `localStorage` `sintelis.timemark.groups` = `{groups:{source,target,foto,simpan,schedule}, follow:{foto,simpan}}`. Key lama `sintelis.timemark.dirs` dibaca sekali untuk migrasi `sharedDir → groups.source`, lalu diabaikan. Parse gagal → semua kosong. `folderMode` ('single' | 'dual') **tidak dipersisten** — default 'single' setiap buka modul.

| Grup | Key | Default | Muncul | Dipakai sub-tab |
|:--|:--|:--|:--|:--|
| `FOLDER SUMBER PDF` | `source` | kosong (wajib) | selalu | Proses Timemark, Editor Posisi Tanggal per File, Editor Tanggal Per Foto, Editor Core Serat Optik |
| `FOLDER TARGET PDF` | `target` | menunggu target | **hanya mode dual** | Proses Timemark, Jadwal Pekerjaan, Galeri, Core, Export Data Checklist |
| `FOLDER FOTO` | `foto` | ikut anchor → `<anchor>\03_export_foto` + `04_photos_edited` | selalu | Proses Timemark (1.5), Galeri, Editor Tanggal Per Foto |
| `FOLDER SIMPAN PDF` | `simpan` | ikut anchor → `<anchor>\05_pdf_merged` | selalu | Proses Timemark (5), Export Data Checklist |
| `FOLDER SCHEDULE` | `schedule` | menunggu sumber | selalu | Jadwal Pekerjaan |

> **Catatan model aktif Task 10:** key `edited` (`04_photos_edited`, Foto hasil edit) ditambahkan ke grup/Explorer. Lokasi manual `editedDir` diteruskan ke payload dan pipeline/API; konflik efektif 03=04 ditolak. Di Proses Timemark, Galeri, dan Editor Tanggal Per Foto, pemilihan lokasi memakai Explorer multi-peran, bukan panel grup lama.

```js
const anchorKey = folderMode === 'dual' ? 'target' : 'source';
const dirOf = (key) => {
  const anchor = groups[anchorKey] || '';
  if (key === 'foto' && follow.foto && anchor) return `${anchor}\\03_export_foto`;
  if (key === 'simpan' && follow.simpan && anchor) return `${anchor}\\05_pdf_merged`;
  return groups[key] || '';
};
const pathOf = (key) => selectedPaths[key] || dirOf(key); // klik node = folder kerja, BUKAN root
```

**Mode dual:** segmented `1 Folder | 2 Folder` di bawah header panel (disabled saat proses jalan). Pindah ke dual menyisipkan `FOLDER TARGET PDF` setelah `SUMBER`; `FOTO`/`SIMPAN` otomatis mengalihkan rantai `ikut` ke `TARGET` (chip `ikut TARGET` biru). Jika `TARGET` belum diisi → chip `menunggu target`. Grup lama tidak hilang, hanya anchor yang berubah. Pindah balik ke single → `TARGET` disembunyikan, `FOTO`/`SIMPAN` kembali mengikuti `SUMBER`.

**Card form:** blok lama `Mode Pemilihan Folder Sumber` + `Tahapan Pipeline yang Dijalankan` sudah dihapus. Kolom kiri (360 px, turun dari 400) tinggal satu card **`Opsi Proses`**: detektor, `Bagi Foto Multi-Aset`, `Jam Watermark`, `Jadwal tersimpan`, dan `Timpa PDF sumber` (`overwriteOriginal` dipindah ke sini, tetap dikirim hanya saat single).

### 23.4 Lima aturan ganti folder
1. `Ganti folder…` → dialog native → `groups[key]` diganti; `follow[key]` dimatikan (foto/simpan); grup lain tidak berubah.
2. `✕ Kosongkan` → slot `''`; foto/simpan kembali `ikut anchor` (`SUMBER` saat single, `TARGET` saat dual).
3. `Pilih folder sendiri…` (grup ikut) → `follow[key]=false`; `↺ Ikut SUMBER/TARGET` (grup mandiri) → `follow[key]=true` + slot dikosongkan. Label tombol mengikuti mode aktif.
4. Klik node di pohon ≠ ganti root — hanya mengisi `selectedPaths[key]` (tanpa reload). Klik berkas `.json`/`.xlsx` di grup schedule → `handleCustomScheduleChange(path)` + `useCustomSchedule=true`.
5. `Ganti folder…` dan segmented mode disabled saat `pipelineState.running` (`title="Hentikan proses dulu"`); ganti root `source`/`target` mereset `selectedPaths` grup itu dan grup ikut menghitung ulang.

**Chip:** `ikut SUMBER`/`ikut TARGET` biru `#93C5FD`, `menunggu sumber`/`menunggu target`/`belum` kuning `#eab308`, `tidak ditemukan` merah `#ef4444`, terisi/mandiri oranye `#FFB27A`. Grup tidak relevan `opacity .55` tapi tetap klikabel. Kondisi awal: `FOLDER SUMBER PDF` terbuka berisi CTA `📂 Buka Folder...`, grup lain tertutup. Header panel tanpa `＋` — hanya `⟳` + `«`. Tombol `…` (`/api/select-folder`) sudah tidak ada di form; jalan mundur satu-satunya adalah `Ganti folder…` di panel.

### 23.5 Susunan panel final
```
FOLDER                 ⟳  «     header 32px
[1 Folder] [2 Folder]           segmented 30px
▾ 📄 FOLDER SUMBER PDF    153   scroll
  ▾ 📁 ZP 12B BTT       7  ⟳    baris akar (X16)
     ▶ 📁 BTP BD                anak folder
     📄 0.jpg             94 KB anak file
  Ganti folder…  ✕ Kosongkan
▸ 🎯 FOLDER TARGET PDF         (dual saja)
▸ 🖼 FOLDER FOTO  ikut SUMBER
▸ 📦 FOLDER SIMPAN PDF  ikut SUMBER
▸ 📅 FOLDER SCHEDULE
TAHAPAN                4/6     footer tetap
☑ 1 · Ekstrak & Ceklis PDF    ●selesai
☑ 1.5 · Crop Kolase
...
☐ 5 · Gabung PDF A4
```
Footer ikut hilang saat panel diciut; rail menampilkan badge `4/6`.

### 23.6 Mapping status 03 → 04
`/api/timemark/asset-status?path=<.../03_export_foto/BTP BD/AXC/ZP 12B BTT>` mencari leluhur `03_export_foto`, mengambil `rel`, lalu `glob(<induk03>/04_photos_edited/*/<rel>)` karena ada level tim (`Tim_1`) yang tidak ada di 03. Hanya membaca `meta.json` — tanpa OCR/LaMa/scan rekursif. Output: `{ok, edited, total, needCorrection, ocrFailed, files[]}`. Cache tree TTL 8 detik.

---

## 🛡️ 24. ATURAN KESELAMATAN DOKUMEN, MULTITASKING, VIRTUAL LAYER & JALUR 03/04/05 (TASK 1–12)

### 24.1 Klaim Berkas & Publikasi Atomik (`file_guard.py`)
1. **Identitas path kanonik:** `path_key` memakai `realpath` lalu `normcase` sehingga alias Windows (8.3, huruf besar/kecil, `..`, UNC) menunjuk berkas yang sama dan tidak lolos sebagai tujuan berbeda. Path asli untuk UI tetap dipertahankan.
2. **Klaim sumber & tujuan:** `claim`/`claim_many` mengunci path selama operasi kritis dan dilepas di `finally`. Dua pekerjaan tidak boleh menulis/menghapus path yang sama; pekerjaan lain yang bentrok dilewati dengan alasan jelas, bukan mengunci seluruh aplikasi.
3. **No-clobber default:** `publish_no_clobber` (`os.rename` di Windows; `os.link`+`unlink` di POSIX) dipakai Rename PDF/Editor Dokumen, simpan unik P3-STE, Step 5 `OVERWRITE=0`, dan Pemeriksaan non-timpa. Tujuan yang muncul di tengah proses tidak boleh tertimpa; penimpaan hanya sah bila opsi timpa eksplisit diizinkan (mis. `Timpa Langsung` Pemeriksaan hanya boolean JSON `true` dan hasil tervalidasi).
4. **Kegagalan ≠ konflik:** hanya `FileExistsError` yang diklasifikasikan bentrok; izin/tulis/disk penuh menjadi gagal, temp dibersihkan, sumber utuh, dan tidak dilaporkan sukses. Cadangan yang diminta (jika ada) harus berhasil sebelum sumber diubah. Status/log membedakan berhasil, dilewati, dan gagal.
5. **Rename chain:** preflight mengelompokkan seluruh rantai A→B→C, sumber ganda, tujuan ganda, dan entri tanpa tanggal valid sebelum menulis; UI menampilkan log konflik yang dapat difilter/disalin dan status akhir yang konsisten.

### 24.2 Multitasking & Pembatalan Mandiri (Task 3/9)
1. **Tiga pekerjaan paralel:** Rename PDF, Unduh Checklist P3-STE, dan Proses Timemark boleh berjalan bersamaan pada berkas berbeda. Tombol berhenti hanya membatalkan pekerjaan menu pemiliknya; panel **Aktivitas** memakai jalur pembatalan bersama pemilik proses dan mengabaikan respons status usang setelah batal/sesi baru.
2. **Tab tersembunyi:** pekerjaan yang sedang berjalan tetap dipantau dan mencatat progres/log/hasil; hanya pemuatan tampilan berat yang ditunda. Menu tersembunyi tanpa pekerjaan tidak boleh menjalankan scan otomatis (termasuk startup dan panel Jadwal/Excel/folder). Saat kembali, segarkan sekali bila perlu tanpa menghapus filter/seleksi/halaman/gulir.
3. **Indikator progres:** indikator ringkas di navigasi memakai progres yang sudah tersedia (persentase bila total diketahui, atau status); tidak menambah polling/scan baru.
4. **Pembatalan batch arsip:** memakai flag `--cancel-file` di batas OCR/foto dan endpoint `/api/timemark/batch-date-cancel` dengan `runId` batch aktif. Hasil selesai tetap tersimpan. Setelah kunci dilepas, proses bisa diulang.

### 24.3 Jalur 03/04/05 Otomatis vs Manual (Task 10)
1. **Default otomatis:** Perawatan memakai `03_export_foto`, `04_photos_edited`, `05_pdf_merged` di bawah anchor sumber (1 folder) atau target (2 folder), termasuk struktur `Tim_*`/BTP lama. Pemeriksaan tetap satu sumber dan menghasilkan `_merged.pdf` di samping sumber bila folder simpan kosong.
2. **Override manual:** Explorer peran `edited` (Foto hasil edit) / `editedDir` diteruskan dari pemilihan → payload → pipeline/API → pembacaan kembali Galeri; mode multi-periode memakai subfolder periode di dalam root terpilih dan tidak menulis folder lain. `_resolve_edited_dir_override` untuk lokasi eksplisit memakai `os.path.normpath` tanpa fuzzy.
3. **Konflik 03=04:** frontend (`validateExplorerRoles`/`photoEditConflict`) dan backend (`realpath`+`normcase`) menolak folder foto hasil edit yang sama dengan sumber foto mentah atau menjadi induknya, sebelum thread, sebelum `makedirs`, dan per unit periode.
4. **Menu lain:** `start_pipeline` menormalkan `overwrite_original` menjadi `is True and mode == 'single'` sebelum thread; Pemeriksaan mempertahankan validasi ketat. `FolderGroupsPanel` tidak dipakai di Proses Timemark/Galeri/Editor Tanggal Per Foto/Editor Core; Core memilih sumber lewat modal `FolderExplorer` (Review 13d) tanpa mengubah pipeline.

### 24.4 Virtual Layer vs Bake (Task 11/12)
| Aksi | Payload | Efek |
| :--- | :--- | :--- |
| Simpan posisi / drag / Hapus (Galeri & Editor Tanggal Per Foto) | `manual-edit` `saveOnly:true`, `processImmediately:false`, `bakeStamp:false` | Metadata/koordinat Virtual Layer; JPG asli dan hasil fisik tidak diubah; kartu diperbarui dari respons lokal tanpa scan ulang |
| Tempel Tanggal ke JPG / Simpan & Merge PDF | `bake-stamp` / aksi eksplisit | Cap fisik/output baru; di Editor Tanggal Per Foto wajib lewat dialog konfirmasi lokasi + cakupan |
| Simpan Virtual Layer folder tanpa hasil lengkap | `manual-edit` arsip `applyToFolder` | Ditolak 422 oleh backend; UI menonaktifkan `#bdSaveChange` + `#bdMissingOutput`/`#bdExportMissing` |

### 24.5 Layanan Pembaruan (Task 7)
`src/utils/updateService.js` menjadi satu sumber cek pembaruan: cache hasil/in-flight per URL efektif, dedupe fetch bersamaan, error di-cache per URL, dukungan server kustom, dan `force` untuk tombol **Periksa Ulang**/simpan URL. Respons lama lintas URL tidak boleh menimpa status URL aktif.

---

## 🔁 25. ALIH HASIL ANTARMENU (TASK 13a–c, REVIEW 13d)

1. **Sumber hanya hasil selesai tersimpan:** Unduh Checklist P3-STE dan Rename PDF hanya meneruskan PDF yang benar-benar selesai dan tersimpan ke disk (bukan status `skipped`/`busy`/gagal). Status `skipped` dihitung dan ditampilkan terpisah, tidak dianggap tersimpan, dan tidak ditawarkan untuk handoff. Bundle menyimpan pasangan daftar hasil + lokasi saat pekerjaan dimulai serta memakai nama/path aktual backend (termasuk rename otomatis); perubahan isian tujuan setelahnya tidak boleh mengubah tujuan bundle.
2. **Langsung Rename** menambahkan PDF hasil unduhan ke antrean. Pilihan dan tujuan Rename yang sudah ditetapkan tetap berlaku. Periksa hasil nama di **Cek Kelengkapan Aset**. Untuk **Editor Dokumen**, tinjau lokasi dan daftar, lalu pilih **Muat daftar PDF** untuk memindai berkas tersebut. Editor Core memakai pilihan folder sendiri.
3. **Proses Timemark:** konfirmasi hanya menetapkan folder sumber. Saat proses dimulai, aplikasi juga membaca PDF lain di folder tersebut dan subfoldernya. Jika hanya ingin memproses berkas hasil unduhan tertentu, pisahkan dahulu di folder tersendiri. Pembatalan dialog mempertahankan pilihan sebelumnya. Folder sumber tidak dapat diganti lewat dialog saat proses berjalan.
4. **Hasil Timemark:** periksa lokasi jadwal dan foto sebelum melanjutkan ke Jadwal Pekerjaan, Editor Posisi Tanggal per File, penggabungan PDF atau Export Data Checklist. Pilihan manual per menu tetap berlaku.
5. **Editor Dokumen:** buka subtab Tanggal atau Ubah Personil & No. SC sebelum memilih **Muat daftar PDF**. Hanya subtab yang aktif saat konfirmasi yang menerima berkas. Masing-masing punya pemilih dan daftar terpisah. Isian Personil tetap tersimpan selama berpindah subtab dalam sesi yang sama.
6. **Editor Core Serat Optik:** pilih folder dan klik **Pindai PDF**. Sebelum menerapkan koreksi, periksa lokasi dan jumlah PDF pada dialog. Pencarian hanya menyaring tampilan; hitungan koreksi mencakup semua hasil yang perlu diperbaiki, termasuk baris yang disembunyikan filter. Untuk membatalkan, tutup dialog tanpa menyetujui. Jika folder berubah, pindai kembali. Periksa log untuk berkas yang dilewati atau gagal dikoreksi.

