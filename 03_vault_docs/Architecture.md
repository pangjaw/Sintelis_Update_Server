# 🏛️ ARSITEKTUR SISTEM SINTELIS UTILITY

## 1. Komponen Utama
Sistem Sintelis Utility terdiri dari tiga pilar utama:
1. **Desktop App Client (`SintelisUtility.exe`)**:
   - Frontend: React 18, Vite, Lucide Icons, NeuroNest CSS.
   - Backend Runtime: Python 3.14 embedded dengan `pywebview` / MS Edge WebView2.
   - Modul Utama — **14 menu** (navigasi sidebar yang dapat diciutkan, Task 9; nama menu aktif per 23 Desember 2026):
     - **Dokumen**: (1) **Unduh Checklist P3-STE** (`download`), (2) **Rename PDF** (`rename`), (3) **Editor Dokumen** (`doc`), (4) **Editor Core Serat Optik** (`core`), (5) **Cek Kelengkapan Aset** (`check`).
     - **Foto & Timemark**: (6) **Proses Timemark** (`process`), (7) **Editor Posisi Tanggal per File** (`pos`), (8) **Editor Tanggal Per Foto** (`photo`).
     - **Data & Laporan**: (9) **Jadwal Pekerjaan** (`calendar`), (10) **Export Data Checklist** (`sheet`), (11) **Data Pegawai** (`users`).
     - **Aplikasi**: (12) **Aktivitas** (`jobs`), (13) **Pengaturan** (`prefs`), (14) **Tentang & Pembaruan** (`about`).
     - *Padanan nama lama (riwayat dipertahankan):* Downloader → Unduh Checklist P3-STE; Audit Aset → Cek Kelengkapan Aset; Pipeline Proses → Proses Timemark; Galeri & Edit Foto → Editor Posisi Tanggal per File; Ganti Tanggal Foto → Editor Tanggal Per Foto; Ubah Tanggal Dokumen → Editor Dokumen; Koreksi Dokumen → Editor Core Serat Optik; Schedule Sheet → Jadwal Pekerjaan; Ekspor Dokumen Excel → Export Data Checklist; Profil Pegawai → Data Pegawai. ID internal, nama berkas, variabel, API, dan kunci penyimpanan lama tidak diganti hanya karena perubahan label.
2. **Update Server (`server_update.py`)**:
   - HTTP Server Python pada Port 8085 dengan dukungan CORS lengkap.
   - Melayani endpoint `https://update.sintelboo.my.id/version.json` dan file binary rilis.
3. **Pipeline Jaringan (Cloudflare Zero Trust Tunnel)**:
   - Menghubungkan hostname publik `update.sintelboo.my.id` ke localhost port 8085 di PC Server tanpa perlu port-forwarding router publik.

## 2. Diagram Alur Pembaruan Otomatis (In-Place Auto-Update)
Frontend memakai layanan bersama `src/utils/updateService.js` (Task 7): cache hasil/in-flight per URL efektif, deduplikasi permintaan bersamaan, dukungan URL kustom, error ikut di-cache per URL, dan cek paksa manual (`force`). `UpdateBanner`/`UpdateModal` membaca cache yang sama sehingga mount dan modal tidak memicu fetch ganda; tombol **Periksa Ulang** dan simpan URL kustom tetap memaksa cek. Perubahan ini belum merupakan klaim rilis biner baru.

```mermaid
sequenceDiagram
    participant Klien as SintelisUtility.exe (Klien)
    participant CF as Cloudflare Tunnel
    participant Server as Update Server (Port 8085)

    Klien->>CF: GET /version.json
    CF->>Server: Forward ke 127.0.0.1:8085
    Server-->>Klien: Return version & fileSize
    Note over Klien: Perbandingan SemVer (Server > Klien)
    opt Jika Ada Pembaruan
        Klien->>CF: Download SintelisUtility.exe?v=X.Y.Z
        CF->>Server: Streaming Binary (189 MB)
        Server-->>Klien: Binary Downloaded ke AppData Temp
        Klien->>Klien: Spawn PowerShell in-place updater script
        Klien->>Klien: Terminate process & Overwrite active EXE
        Klien->>Klien: Relaunch new SintelisUtility.exe
    end
```

---

## 3. Arsitektur LaMa AI & Akselerasi Multi-Hardware
Modul Timemark memanfaatkan kecerdasan buatan (*Large Mask Inpainting / LaMa AI*) untuk menghapus teks tanggal, lokasi, dan watermark lama dari foto lapangan secara fotorealistik.

Sistem dirancang bekerja adaptif pada 2 level profil hardware:
```mermaid
graph TD
    A[Inisialisasi ONNX Session] --> B{Cek Hardware & Provider}
    B -->|NVIDIA GPU + CUDA 11.8| C[CUDAExecutionProvider<br/>Kecepatan: ~0.7s - 1.2s]
    B -->|Non-NVIDIA / CPU Standard| D[CPUExecutionProvider<br/>Kecepatan: ~3.5s - 7.0s]
    
    C --> E[Resident Service: loopback port dinamis via endpoint file]
    D --> E
```

1. **Tier 1: NVIDIA CUDA (GeForce GTX/RTX, Quadro)**
   - Pustaka: `onnxruntime-gpu==1.18.0` + CUDA 11.8 (`nvidia-cuda-runtime-cu11`) + cuDNN 8.9 (`nvidia-cudnn-cu11==8.9.5.29`).
   - Eksekusi dialihkan ke GPU VRAM (menghemat CPU dan RAM sistem).
2. **Tier 2: CPU RAM Optimized (Universal untuk AMD, Intel, dan Non-GPU)**
   - Pustaka: `onnxruntime==1.18.0` standar.
   - Menggunakan OpenMP multithreading dengan lingkungan `OMP_WAIT_POLICY=PASSIVE` agar tidak memakan CPU saat idle.
   - *Catatan Teknis*: Model LaMa AI menggunakan lapisan *Fast Fourier Convolution* (FFC) dengan tensor perkalian matriks kompleks yang belum kompatibel dengan HLSL shader DirectML (`DmlExecutionProvider` menghasilkan galat parameter MatMul `80070057`). Oleh karena itu, perangkat AMD/Intel non-NVIDIA diproses melalui CPU Execution Provider yang terbukti stabil 100%.

---

## 4. Resident Service Worker (`timemark_resident_service.py`)
Untuk menghindari *cold-start penalty* (loading model berulang yang memakan waktu 15–20 detik per foto):
- **Port dinamis, bukan hardcode:** worker bind `127.0.0.1:0` (port dipilih OS) lalu menulis port aktual ke *endpoint file* unik per peluncuran. Ini menghindari port cadangan Windows `58205–58304` (termasuk `58253` lama yang memicu `WinError 10013`). Port dipropagasi ke klien via `SINTELIS_RESIDENT_PORT`; nilai `0` berarti tidak ada worker milik desktop dan klien dilarang jatuh ke `58253`. CLI mandiri tanpa env tetap memakai default `58253` untuk kompatibilitas.
- **Satu worker per aplikasi:** desktop mengelola worker dengan `_RESIDENT_START_LOCK` — dua pemanggil bersamaan hanya satu `Popen`; worker hidup dipakai ulang (termasuk saat bind/warm-up), child mati dibersihkan lalu di-restart. Worker sehat tidak dimatikan tiap batch.
- Model PaddleOCR dan sesi ONNX (LaMa FP32/INT8) dimuat sekali ke memori saat startup aplikasi; warm-up kini ditunggu hingga **90 detik** (batas lama 25 detik terlalu pendek).
- **Status backend berbukti:** `/health` melaporkan `phase` (`warming_up|cuda|cpu|unavailable`), `usable`, `providers`, `warm_inference_ok`, dan `error` dari `session.get_providers()` + hasil warm inference — bukan sekadar daftar provider paket. Runtime dengan CUDA valid diutamakan, CPU tetap fallback. Frontend menampilkan fase nyata (`CUDA aktif` / `CPU aktif` / `Fallback lokal` / `Memanaskan model AI`), tanpa klaim GPU sebelum terkonfirmasi.
- Komunikasi menggunakan HTTP JSON/Base64 berkecepatan tinggi dengan sinkronisasi `threading.RLock()` re-entrant.
- **SSD Cache C:** Model LaMa AI otomatis disalin ke `%LOCALAPPDATA%\Sintelis\models\lama_fp32.onnx` untuk kecepatan baca I/O SSD nvme instan.

---

## 5. Algoritma Sibling Consensus (Pendeteksian Watermark Kilat)
Pada foto dengan latar belakang kontras rendah (seperti foto `50.jpg` di atas batu balas rel terang):
1. Jika PaddleOCR pada foto tersebut tidak mendeteksi teks tanggal:
2. Sistem tidak melakukan polling berulang, melainkan meminjam bounding box tanggal dari saudara se-asetnya (`0.jpg` atau `100.jpg`) atau `meta.json`.
3. Foto dapat langsung diinpaint oleh LaMa AI dalam **< 1 detik** tanpa kegagalan deteksi.

---

## 6. Garbage Collection & Optimasi PDF Engine (`merge_pdf_foto.py`)
Untuk mencegah pembengkakan ukuran berkas PDF lampiran (*bloated PDF*):
- Setiap penyimpanan PDF baru maupun *re-merge* menggunakan parameter:
  ```python
  doc.save(out_path, garbage=4, deflate=True, clean=True)
  ```
- **`garbage=4`**: Membuang semua objek gambar yang tidak memiliki referensi aktif di halaman (mencegah tumpukan orphaned XObjects).
- **`deflate=True`**: Mengompresi stream berkas hingga menghemat 90%–98% ukuran file.

---

## 7. Panduan Pemulihan Audit & Koreksi Personil

Sejak Task 8 (22 Desember 2026), submenu **Audit & Koreksi Personil** (dulu bagian dari **Koreksi Dokumen**, kini menu **Editor Core Serat Optik**) di panel `CorrectionPanel`, sub-tab `correction`, dilepas dari UI. Backend, API, mesin, cache, dan jalur lain **tetap utuh**; hanya tombol/panel UI di `CorrectionPanel` yang dihapus.

### Yang masih tersedia (jangan dihapus saat pemulihan)
- **API** `POST /api/timemark/audit-personil` dengan badan JSON `{ folder, action, refresh }`:
  - `action: 'audit'` (`refresh: false` memakai cache, `refresh: true` memindai ulang fisik disk);
  - `action: 'auto-correct-batch'` (sinkron personil sesuai tim jadwal);
  - `action: 'auto-correct-no-sc'` (lengkapi Nomor SC).
  - Respons `{ ok, result, from_cache, error }`; daftar field `result` (`summary`, `files`, `corrected`, `total_corrected`, `total_sc_corrected`) dipertahankan.
- **Handler** `_handle_timemark_audit_personil` di `01_scripts_pendukung/web-app/run_desktop_webview.py`.
- **Mesin & CLI** `01_scripts_pendukung/web-app/timemark_engine/audit_and_correct_personnel.py` (`audit_folder`, `auto_correct_files`, `correct_no_sc_file`, `auto_correct_no_sc_files`, `main`). CLI tetap dapat dijalankan langsung untuk folder produksi.
- **Aturan personil**: halaman 1 checklist harus berisi tepat **1 KAUR dan 2 PNC**. Tepat 1 KAUR + 2 PNC berstatus `OK`/`compliant`. Kurang dari 1 KAUR atau kurang dari 2 PNC menjadi temuan `needs_correction` (status `critical`). Kelebihan personil (mis. 2 KAUR + 2 PNC) berstatus aman/tidak perlu koreksi. Nama yang tidak ada di profil pegawai ditandai `unauthorized`. Bila sel personil/PRP-NIPP kosong, nama diambil dari fallback profil; `personnel_source` mencatat `file` atau `profile_fallback`.
- **Nomor SC**: setiap nama yang cocok dengan profil tetapi `no_sc` kosong dicatat `needs_sc_correction`; `action: 'auto-correct-no-sc'` mengisi nomor SC dari profil. `auto-correct-batch` menyelaraskan KAUR/PNC dengan personil tim jadwal; minimal daftar pegawai harus berisi 1 KAUR dan 2 PNC, dan Tim 3 memakai profil konsisten.
- **Relasi jadwal & profil**: `load_or_build_file_tim_mapping(folder)` memetakan nama berkas ke Tim 1/2/3 dari jadwal; `team_mismatch` menandai personil terbaca berbeda dari personil tim yang diharapkan (`expected_kaur`, `expected_pnc`), dengan `team_label`. Sumber data pegawai berasal dari profil/jadwal yang sama dengan menu **Data Pegawai** (dulu Profil Pegawai).
- **Input & keluaran**: folder PDF target dipindai non-rekursif (folder `04_photos_edited`, `05_pdf_merged`, `.git`, `node_modules`, `__pycache__` diabaikan). Hasil per berkas (`files`): `file`, `path`, `tim`, `team_label`, `kaur`, `pnc`, `expected_kaur`, `expected_pnc`, `team_mismatch`, `needs_correction`, `needs_sc_correction`, `status_code`, `status_label`, `personnel_source`, `counts_by_key`. Ringkasan `summary`: `total_files`, `compliant`, `needs_correction`, `needs_sc_correction`, `warning_count`, `team_mismatch_count`, serta `tim_1_count`, `tim_2_count`, `tim_3_count`.
- **Contoh permintaan sintetis**:
  ```http
  POST /api/timemark/audit-personil
  Content-Type: application/json

  {"folder":"C:\\data\\pdf","action":"audit","refresh":false}
  ```
  Respons sintetis: `{"ok":true,"from_cache":true,"result":{"total_files":1,"summary":{"total_files":1,"compliant":1,"needs_correction":0,"needs_sc_correction":0,"team_mismatch_count":0},"files":[{"file":"01-12-2026_UJI.pdf","tim":1,"team_label":"Tim 1","kaur":["KAUR A"],"pnc":["PNC B","PNC C"],"team_mismatch":false,"needs_correction":false,"needs_sc_correction":false,"status_code":"OK","status_label":"✅ 1 KAUR, 2 PNC (Sesuai Aturan)"}]}}`.
- **Cache, pindai ulang, kegagalan**: hasil disimpan di `audit_personnel_cache.json` (berbasis `folder_hash`, jumlah PDF, mtime terbaru). `refresh: true` atau aksi koreksi memaksa pemindaian fisik. `from_cache: true` menandakan cache hit tanpa baca ulang. Folder tidak valid/berkas tidak ditemukan mengembalikan `ok: false` dengan `error` (mis. `Folder PDF tidak valid.`); kegagalan tulis PDF saat koreksi dilaporkan per berkas dan tidak menghapus hasil audit. Aksi yang tersedia di CLI: `audit`, `correct-single` (`--file`, `--kaur`, `--pnc1`, `--pnc2`), `auto-correct-batch`, `auto-correct-no-sc`.
- **Cache** `audit_personnel_cache.json` berbasis `folder_hash`, jumlah PDF, dan mtime terbaru; `refresh: true` melewati cache.
- **UI lain**: `PersonnelChangerSubTab` (**Ubah Personil & No. SC**) tetap ada di sub-tab **Editor Dokumen** (`DateChangerPanel.jsx`), dan alat **Personil & No. SC** pada alur P3-STE tetap berjalan. Koreksi **Core Serat Optik** (`/api/timemark/koreksi-serat-optik`) tetap menjadi isi `CorrectionPanel` pada menu **Editor Core Serat Optik**.

### Langkah pemulihan UI submenu
1. Ambil salinan UI lama dari Git sebelum penghapusan: commit `4abfdfb` (sumber bersih sebelum perubahan Task 1–6 yang belum di-commit pada working tree saat pelepasan). Contoh:
   ```powershell
   git show 4abfdfb:01_scripts_pendukung/web-app/src/components/timemark/CorrectionPanel.jsx
   ```
   Cadangan alternatif adalah salinan working tree sebelum Task 8 mengganti `CorrectionPanel.jsx`. Periksa `git diff -- 01_scripts_pendukung/web-app/src/components/timemark/CorrectionPanel.jsx` bila ada perubahan Task 1–6 yang perlu dipertahankan.
2. Kembalikan state/handler personil (`persScanning`, `persReport`, `persFeedback`, `filterStatus`, `handleAuditPersonil`) dan tombol **Audit Dokumen**, **Scan Ulang & Audit Tim**, **Lengkapi No. SC**, **Koreksi Sesuai Tim**, ringkasan metrik, filter, serta tabel hasil. Jangan mengubah endpoint atau bentuk payload.
3. Bila hendak menjadikannya tujuan navigasi lagi, tambahkan lewat mekanisme menu yang disengaja; jangan mengembalikan `fetch('/api/timemark/audit-personil')` pada halaman yang tidak aktif agar tidak memicu permintaan saat mount.
4. Verifikasi pemulihan: `python scratch/silent.py python -X utf8 scratch/server_audit.py`, `py_compile` handler/mesin, build Vite, dan pastikan UI tetap tidak memanggil endpoint saat submenu tidak dibuka.

## 8. Editor Posisi Tanggal per File (Task 11)

- `GalleryPanel.jsx` (`src/components/timemark/`) adalah editor pos dua-panel: toolbar/filter selalu tampil, panel kiri `.posView` berganti antara Editor (foto aktif + filmstrip + prev/next) dan Galeri (aset + grid foto + seleksi), panel kanan `.posSide` untuk posisi tanggal Virtual Layer atau ringkasan seleksi. Gaya di `GalleryPanel.css`.
- Semua daftar (Editor, Galeri, filmstrip, prev/next, `#count`) memakai `filteredAssets`/`frames` yang sama; filter lokal tanpa fetch `/api/timemark/photos`. Tim dari `asset.tim`, Tanggal pekerjaan dari parser tanggal multi-sumber (`dateText`, `photo.meta.dateText`, `targetFiles[].date`) tanpa jam/mtime.
- Simpan posisi/drag kotak memakai `/api/timemark/manual-edit` Virtual Layer (`saveOnly: true`, `processImmediately: false`); `bake-stamp` hanya untuk tombol eksplisit Tempel Tanggal.
- `TimemarkModule.jsx` tidak merender `FolderGroupsPanel` di Proses Timemark, Galeri, Editor Tanggal Per Foto, maupun Editor Core Serat Optik. Galeri memilih sumber lewat modal `FolderExplorer` (`inline={false}`, judul "Lokasi Foto Galeri", peran `photos`); Editor Core memilih sumber lewat modal `FolderExplorer` (`coreFolder`/`coreTargetDir`). `FolderGroupsPanel` dipertahankan hanya sebagai ekspor kompatibilitas.
- Semua aksi yang menulis/membaca hasil edit meneruskan `editedDir` pilihan Explorer. `_resolve_edited_dir_override` memakai `os.path.normpath` untuk lokasi eksplisit tanpa pencocokan fuzzy (Review 11c), sehingga folder seperti `Edit Pilihan` tidak dialihkan ke sibling `EditPilihan`.

## 9. Editor Tanggal Per Foto dan Arsip Foto Bebas (Task 12)

- `BatchDateEditorPanel.jsx` + `BatchDateEditorPanel.css` (namespace `.bd*`, terpisah dari `.pos*` Task 11) memakai `.bdShell` dua-panel: Editor/Galeri, Asli/Edit/Bandingkan, filmstrip/prev/next, paging, panel tanggal + posisi 300×300 di `.photoField`, cakupan Foto ini/Satu folder, target hasil relatif `04_edited_photos`, ukuran kartu, dan toggle 03/04 per foto. Modal dipisah ke `BatchTimemarkEditorModal.jsx` dan memakai respons lokal (`onSaved`) tanpa scan ulang.
- Sumber foto bebas dipindai rekursif termasuk subfolder; path relatif sumber disalin ke tujuan terpisah, tanpa kewajiban folder `Tim_*` atau jadwal pipeline. Lokasi sumber/tujuan diubah lewat Explorer internal (peran `source`/`out`).
- Drag/Hapus/Simpan adalah Virtual Layer (`saveOnly: true`, `processImmediately: false`, `bakeStamp: false`) dan memperbarui kartu dari respons lokal. **Tempel Tanggal ke JPG** adalah tindakan fisik terpisah via `bake-stamp` dengan dialog konfirmasi lokasi + cakupan (`Foto ini`/`Satu folder`/`Folder tercentang`); Batal tidak memanggil API.
- Simpan Virtual Layer satu folder ditolak lebih awal (HTTP 422) bila hasil edit belum lengkap. UI menonaktifkan `#bdSaveChange` dan menawarkan ekspor. Untuk membatalkan batch arsip, kirim `runId` dari respons mulai ke `/api/timemark/batch-date-cancel`. Saat batch berjalan, ID kosong ditolak dengan HTTP 400 dan ID berbeda dengan HTTP 409. Worker memeriksa `--cancel-file` di batas OCR/foto. Hasil yang selesai dipertahankan dan kunci dilepas sebelum pekerjaan berikutnya.
- Layar hanya mengikuti `runId` yang diterima saat mulai. Bila ID awal hilang, ID status berganti atau tiga pembacaan status berturut-turut gagal, layar berhenti memantau dan melaporkan bahwa hasil belum diketahui. Pekerjaan di server mungkin masih berjalan. Periksa hasil dan status sebelum mengulang. Durasi proses tidak dibatasi selama status valid.

## 10. Explorer Internal, Jalur 03/04/05, dan Alih Hasil

- `ExplorerPanel.jsx` + `ExplorerPanel.css` (Task 10) menyediakan satu pohon folder nyata via `/api/fs/tree` (satu tingkat, read-only) untuk beberapa peran: `source` (Sumber PDF), `target` (Target PDF mode 2 folder), `photos`/`automatic` (Foto), `edited` (`04_photos_edited`, Foto hasil edit), `save`/`out` (Folder simpan/hasil). Tersedia alamat, induk, riwayat, pencarian, refresh/reset, peran otomatis/manual, kartu peran, menu ⋯/klik kanan/tekan lama, seret internal, validasi, dan konfirmasi/Batal/Esc. Menjelajah folder tidak membuat folder baru; picker native Windows tetap opsional.
- Proses Timemark memakai Explorer inline; Galeri memakai modal "Lokasi Foto Galeri"; Editor Tanggal Per Foto memakai Explorer sumber/tujuan bebas; Editor Core Serat Optik memakai modal `FolderExplorer` sumber. `FolderGroupsPanel` lama tetap diekspor untuk kompatibilitas, tetapi tidak dirender di Proses Timemark, Galeri, Editor Tanggal Per Foto, maupun Editor Core Serat Optik (Review 13d). Pemilihan folder Core tidak mengubah pipeline.
- Lokasi otomatis Perawatan mengikuti sumber (1 folder) atau target (2 folder) untuk `03_export_foto`, `04_photos_edited`, `05_pdf_merged`. `editedDir` manual dibawa dari Explorer → payload → pipeline/API → pembacaan kembali; mode multi-periode memakai subfolder periode di dalam root yang dipilih, tanpa menulis folder lain. Fallback default/legacy `03_export_foto`/`04_photos_edited`/`05_pdf_merged` tetap.
- Konflik efektif foto mentah vs hasil edit (mis. `03_export_foto` juga dipakai sebagai `editedDir`, termasuk alias path Windows) ditolak di frontend (`validateExplorerRoles`/`photoEditConflict`) dan backend (`realpath` + `normcase`) sebelum thread, sebelum `makedirs`, dan per unit periode. Pemeriksaan tetap alur satu sumber: tanggal dari nama PDF, tanpa jam/personil/No. SC/jadwal/Tim; jika folder simpan kosong buat `<nama>_merged.pdf` di samping sumber; Timpa Langsung hanya aktif untuk boolean JSON `true` dan hasil tervalidasi.
- **Alih hasil:** Unduh Checklist P3-STE menyimpan daftar PDF selesai bersama lokasi pekerjaan. Rename PDF memakai nama dan lokasi keluaran dari backend, termasuk saat nama berubah otomatis. Berkas `skipped` dihitung terpisah dan tidak dikirim. Editor Dokumen memindai daftar yang dikonfirmasi dan menyajikan ringkasan hasil pindai. Proses Timemark menerima lokasi sumber setelah konfirmasi. Proses baru dimulai atas perintah pengguna dan mencakup folder serta subfolder, termasuk PDF lain di luar daftar.

## 11. Keamanan Dokumen, Multitasking, dan Pembatalan (Task 1–3, 5)

- **Editor Core Serat Optik:** pemindaian `/api/timemark/koreksi-serat-optik` menghasilkan daftar calon koreksi. Untuk menerapkan koreksi, UI mengirim `apply: true` dan `confirmed` berisi `path`, `size` serta `mtime_ns` dari pemindaian. `mtime_ns` berupa string desimal agar JavaScript tidak membulatkan nilai 19 digit. Mesin memeriksa direktori, klaim file, ukuran dan waktu sebelum mengganti PDF secara atomik. Hanya PDF terkonfirmasi yang diproses. Lakukan pemindaian ulang jika berkas berubah. Ukuran dan waktu modifikasi tidak membedakan dua isi berbeda bila keduanya sengaja dipertahankan sama.

- **Klaim path kanonik:** `timemark_engine/file_guard.py` memakai `path_key` = `realpath` lalu `normcase`, serta `claim`/`claim_many` dan `publish_no_clobber` (`os.rename` no-clobber di Windows; `os.link`+`unlink` di POSIX). Klaim dilepas di `finally`. Tujuan yang sudah ada tidak ditimpa; mode timpa hanya berjalan bila diizinkan eksplisit (`overwrite`/`Timpa Langsung` Pemeriksaan).
- **Rename PDF/Editor Dokumen (Task 1):** preflight memakai union-find seluruh rantai konflik (termasuk sumber ganda, tujuan ganda, entri tanpa tanggal valid), alasan izin/tulis dibedakan dari bentrok, dan publikasi atomik memakai klaim/no-clobber. Cadangan yang diminta gagal menghentikan edit; status/log membedakan berhasil, dilewati, dan gagal. UI menampilkan Log pemeriksaan berkas, filter Konflik/Semua, salinan log, serta hasil akhir yang tidak lagi berlabel "Siap diproses" bila ternyata konflik.
- **Step 5 dan Pemeriksaan (Task 3/5):** `merge_pdf_foto.py` dan `process_inspection_pdf.py` mengklaim sumber/tujuan sejak sebelum membuka/menulis sampai publikasi, memakai temp unik, membersihkan temp, dan melaporkan `skipped` saat bentrok. Pemeriksaan memakai indeks gambar satu pass dan Resident loopback bila sehat, dengan fallback lokal terisolasi per run.
- **Multitasking dan pembatalan mandiri (Task 3):** Rename PDF, Unduh Checklist P3-STE, dan Proses Timemark dapat berjalan bersamaan pada berkas berbeda; tombol berhenti hanya membatalkan pekerjaan menu itu. Panel **Aktivitas** memakai jalur pembatalan bersama pemilik proses, mengabaikan respons status usang, dan tetap mencatat pekerjaan yang selesai saat tab tersembunyi. Menu tersembunyi tanpa pekerjaan tidak memulai scan otomatis. Indikator progres di navigasi berasal dari progres yang sudah ada (tanpa polling tambahan).
- **Status verifikasi:** lihat [Dashboard](Dashboard.md) untuk hasil uji sintetis dan batas pengujian desktop.

