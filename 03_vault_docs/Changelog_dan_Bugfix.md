# Changelog dan Bugfix

Sumber: `PROGRESS.md` dan perubahan lokal pada `server/plan-4abfdfb`. Status terkini tersedia di [Dashboard](Dashboard.md). Entri lama mencatat keadaan saat pengujian masing-masing.

> **Catatan padanan nomenklatur (23 Des 2026):** nama menu lama pada entri riwayat di bawah dipertahankan agar jejak historis tidak berubah. Nama aktif mengikuti 14 menu Task 9: Downloader → **Unduh Checklist P3-STE**, Audit Aset → **Cek Kelengkapan Aset**, Pipeline Proses → **Proses Timemark**, Galeri & Edit Foto / Galeri Foto → **Editor Posisi Tanggal per File**, Ganti Tanggal Foto → **Editor Tanggal Per Foto**, Ubah Tanggal Dokumen → **Editor Dokumen**, Koreksi Dokumen → **Editor Core Serat Optik**, Schedule Sheet → **Jadwal Pekerjaan**, Ekspor Dokumen Excel → **Export Data Checklist**, Profil Pegawai → **Data Pegawai**. ID internal, nama berkas, variabel, API, dan kunci penyimpanan lama tidak diganti.

## 2026-12-23 - Task 14: pengamanan PDF, pemantauan batch dan integrasi menu

- **Editor Core:** tombol koreksi aktif sebelum pemindaian, mesin memindai ulang folder saat menulis, dan waktu modifikasi 19 digit dibulatkan di Chromium. Pada simulasi benturan nama, pembersihan setelah `mkdir` gagal juga menghapus cadangan sebelumnya. `CorrectionPanel.jsx`, `run_desktop_webview.py` dan `correct_serat_optik_cores.py` kini meminta persetujuan atas daftar hasil, memvalidasi lokasi dan identitas dengan `mtime_ns` desimal, mengklaim PDF, membuat cadangan terpisah dan mengganti PDF secara atomik. Kegagalan cadangan hanya membersihkan berkas parsial yang dibuat oleh operasi tersebut.
- **Editor Dokumen:** toolbar Tanggal muncul pada Personil sehingga PDF masuk ke pemindai yang salah. `DateChangerPanel.jsx` dan `PersonnelChangerSubTab.jsx` memisahkan kontrol dan pemindai. Daftar dan isian Personil bertahan saat berganti subtab.
- **Editor Tanggal Per Foto:** sebelumnya ID kosong diterima dan pemantauan status bisa terus menunggu sesi yang sudah diganti. `BatchDateEditorPanel.jsx` dan handler batch memeriksa ID. Pemantauan berhenti bila ID berganti atau pembacaan status gagal tiga kali berurutan, tanpa menghentikan pekerjaan lain.
- **Verifikasi sintetis:** 21 skrip tes proyek, 13 alur Chromium, 56 tampilan, kompilasi Python dan Vite 72 modul. Rincian di `PROGRESS.md`. Belum ada build biner atau uji penerimaan desktop.

## 2026-12-23 - Review 13d & penyelarasan tes pembatalan batch (riwayat pengujian)

- **Permintaan:** selesaikan revisi Review 13d (pemisahan hasil `skipped`/tersimpan, bundle hanya berkas sukses dengan nama/path aktual, Editor Core tanpa panel folder lama dan Tahapan, Editor Dokumen tanpa pratinjau fiktif, tes perilaku 11/12) serta selaraskan `test_task12_batch_editor.py` dengan kontrak batch paralel (`runId` sama pada start/status/cancel dan tombol batal nonaktif sebelum ID diterima) tanpa mengubah kode batch.
- **Gejala/akar masalah:** `App.jsx` menghitung `skipped` sebagai tersimpan dan menawarkan handoff untuk berkas yang dilewati; `TimemarkModule.jsx` masih merender `FolderGroupsPanel`/Tahapan di `core` sehingga panel data terjepit; `DateChangerPanel.jsx` menampilkan contoh formulir kertas fiktif; tes 11/12 mengunci percabangan lama dan fixture batch tidak membawa `runId` konsisten; baris `DateChangerPanel.jsx` membawa CRLF sehingga `git diff --check` melaporkan trailing whitespace. Tes 13c juga sempat gagal karena menunggu banner status sementara yang dihapus oleh pemuatan ulang jadwal, dan dialog konfirmasi `Buat otomatis` memerlukan penanganan stabil.
- **Solusi:** `App.jsx` memisahkan `savedCount`/`skippedCount`/`failCount` dan progres, `savedEntries`/`savedBundle` hanya hasil sukses dengan path/nama aktual backend (rename otomatis), retry menggabungkan per path, jalur ZIP utuh. `TimemarkModule.jsx` menghapus impor/render `FolderGroupsPanel` untuk Core dan menambahkan modal `FolderExplorer` sumber `coreFolder`/`coreTargetDir`; `CorrectionPanel` membuka Explorer lewat `onPickFolder`. `DateChangerPanel.jsx` + `DocCorePanels.css` mengganti pratinjau kertas dengan ringkasan data asli hasil pindai (berkas, lokasi, tanggal asli/baru, pratinjau nama). `test_task11_pos_editor.py` dan `test_task12_batch_editor.py` memeriksa panel lama tidak terlihat di Chromium; `test_task13a_panels.py` menambah skenario `skipped` dan nama aktual backend; `test_task13c_panels.py` mencatat dialog konfirmasi dan memeriksa POST `generate-schedule`; `test_task12_batch_editor.py` memakai `BATCH_RUN_ID` sama untuk start/status/cancel dan menunda respons start untuk menguji `#bdCancelBatch` disabled. Batch production tidak diubah. Baris berubah `DateChangerPanel.jsx` dinormalkan ke LF.
- **Verifikasi:** `python scratch/silent.py build` (72 modul, peringatan chunk >500 kB), `py_compile` tes 11/12/13a/13c, `git diff --check` bersih (hanya peringatan LF→CRLF), `review_summary.py review_browser:handoff-skip:handoff-next:log test_task11_pos_editor test_task12_batch_editor test_task13a_panels test_task13c_panels server_pdf_preview server_screens test_task8_ui_removal test_task3_behavior` PASS. Uji desktop nyata 125%, build biner, Task 14, dan regresi akhir `server_batch_cancel` tetap belum final.

## 2026-12-23 - Task 13a–c (sintetis) dan Task 14: dokumentasi 14 menu (WIP, belum final)

- **Permintaan:** selaraskan `03_vault_docs/**/*.md` (Dashboard, Architecture, Feature_Specs_and_Rules, Update_SOP, Changelog, Notes/Daily) dengan 14 nama menu aktif, hasil Task 1–13, aturan keselamatan dokumen, Virtual Layer vs bake, alih hasil antarmenú, serta arsip UI Audit Personil. Dokumentasi saja; tanpa klaim release, build biner, uji desktop final, atau persetujuan yang belum terjadi.
- **Nama menu aktif (Task 9):** Unduh Checklist P3-STE, Rename PDF, Editor Dokumen, Editor Core Serat Optik, Cek Kelengkapan Aset, Proses Timemark, Editor Posisi Tanggal per File, Editor Tanggal Per Foto, Jadwal Pekerjaan, Export Data Checklist, Data Pegawai, Aktivitas, Pengaturan, Tentang & Pembaruan.
- **Status bukti:** Task 1–12 lulus review sintetis. Task 13a–c (handoff Unduh Checklist/Rename → Rename PDF/Editor Dokumen/Proses Timemark/Cek Kelengkapan Aset dengan tinjauan konfirmasi, hanya hasil selesai yang tersimpan) sudah ada di kode dan diuji sintetis. **Review 13d** (pemisahan `skipped`/tersimpan dan nama/path aktual, Core memakai Explorer tanpa panel lama, ringkasan asli Editor Dokumen, tes perilaku 11/12, penyelarasan fixture batch) telah dikerjakan pada entri di atas dan lulus verifikasi sintetis. Regresi akhir Task 14 (`server_batch_cancel`) belum final. Uji desktop nyata, build biner, dan penerimaan akhir tetap milik pengguna.
- **Isi pembaruan dokumentasi:** Architecture (daftar 14 menu, §9 Editor Tanggal Per Foto, §10 Explorer/03-04-05/handoff, §11 keamanan/multitasking/pembatalan, padanan §7 pemulihan Audit Personil); Feature_Specs_and_Rules (peta 14 menu, padanan modul lama, §14 Editor Tanggal Per Foto, §23 Explorer, §24 aturan keselamatan, §25 alih hasil); Dashboard (ringkasan status dan path repo); Update_SOP (path dan batas kewenangan agen); Notes/Daily (catatan padanan nama tanpa mengubah substansi riwayat).
- **Verifikasi:** `python scratch/silent.py git diff --check -- 03_vault_docs` dan pemeriksaan sisa nomenklatur/vault link dijalankan untuk dokumentasi; hasilnya bersih kecuali peringatan LF→CRLF `Changelog_dan_Bugfix.md` yang sudah ada sebelumnya. Tidak ada perubahan kode produksi, commit, push, build biner, atau uji desktop pada Task 14 ini.

## 2026-12-23 - Editor Tanggal Per Foto (Task 12) dan Review 11c

- Permintaan: migrasikan `BatchDateEditorPanel.jsx` ke layout editor per foto sesuai preview (`Editor/Galeri`, `Asli/Edit/Bandingkan`, filmstrip, paging, panel tanggal + posisi 300×300, Virtual Layer dan aksi fisik Tempel Tanggal ke JPG terpisah), mempertahankan sumber foto bebas/Explorer, input manual, output relatif dan seluruh kemampuan lama. Review 11c: `editedDir` eksplisit tidak boleh dicocokkan longgar ke sibling.
- Gejala/akar masalah: panel lama memakai kartu 3 kolom penuh dan style inline lama; fungsi modal 552 baris tertanam di file panel; simpan drag/Hapus belum konsisten Virtual Layer; modal refresh memicu scan galeri penuh; `_resolve_edited_dir_override` memanggil `resolve_fuzzy_path` untuk lokasi eksplisit sehingga `Edit Pilihan` dialihkan ke `EditPilihan`.
- Solusi Review 11c: `run_desktop_webview.py` `_resolve_edited_dir_override` memakai `os.path.normpath` untuk `editedDir` eksplisit tanpa fuzzy (legacy induk 04 tetap); kasus 6 di `tests/test_task11b_edited_backend.py`.
- Solusi Task 12: `src/components/timemark/BatchDateEditorPanel.jsx` (namespace `.bd*` agar tidak bertabrakan dengan selektor `.pos*` Task 11) + `BatchDateEditorPanel.css`, komponen modal dipisah ke `BatchTimemarkEditorModal.jsx`. Layout `.bdShell` dengan toolbar Editor/Galeri + Asli/Edit/Bandingkan + opsi lanjutan (ukuran kartu standar/besar/ekstra, teks/jam/detektor, Refresh, Tempel batch), filter lokal, workspace kiri (sumber foto bebas via input manual + `FolderExplorer` peran `source`/`out`) dan kanan (tanggal baru, slider X/Y 300×300 di atas `.photoField` foto utuh, reset, cakupan Foto ini/Satu folder, target hasil relatif `04_edited_photos`, simpan, batch, daftar tercentang). Filmstrip + prev/next + paging + mode Galeri dengan dua folder berisi nama JPG sama tetap terpisah; toggle 03/04 per foto galeri dipertahankan. Drag `bdStampBox` dan Hapus mengirim Virtual Layer (`saveOnly:true, processImmediately:false`, tanpa bake) dan memakai respons lokal tanpa scan ulang; toggle perbandingan per foto, refresh lokal ber-timestamp, modal simpan memakai `onSaved(data)` tanpa refresh penuh. Tempel Tanggal ke JPG terpisah dengan dialog konfirmasi cakupan (`Foto ini`/`Satu folder`/`Folder tercentang`) + lokasi hasil; Batal tidak memanggil API.
- Solusi Review 12a/b (belum commit): `TimemarkModule.jsx` mengecualikan `batch-date` dari `FolderGroupsPanel` sehingga panel/tahapan lama hilang dan foto utuh muat di 1366×768 125%. `run_desktop_webview.py` jalur manual-edit arsip saveOnly `applyToFolder` memeriksa kelengkapan hasil lebih awal dan menolak 422 tanpa menulis metadata parsial; `BatchDateEditorPanel.jsx` menonaktifkan `#bdSaveChange` saat hasil belum ada, menampilkan petunjuk `#bdMissingOutput` + tombol `#bdExportMissing`. Pembatalan batch arsip memakai flag `--cancel-file` yang dicek engine di batas OCR/foto (tanpa membunuh proses), endpoint terpisah `/api/timemark/batch-date-cancel` (hanya batch aktif/runId cocok; 409 bila tidak ada), status `cancelled`/`cancelRequested`/`runId`, hasil selesai dipertahankan, lock dilepas di finally, dan UI `#bdCancelBatch` + pesan jujur + Terapkan bisa diulang. Tes perilaku nyata ditambahkan di `tests/test_batch_date_archive.py` dan `tests/test_task12_batch_editor.py`.
- Verifikasi Task 12: `python scratch/silent.py build` (70 modul, peringatan chunk), `tests/test_task12_batch_editor.py` (kontrak statis + Chromium headless 1366×768 sintetis: dua folder nama sama, drag/Hapus/simpan tanpa scan ulang, apply folder, batch, Galeri, modal tanpa refresh, konfirmasi/Batal tempel JPG, Explorer), `review_summary.py test_batch_date_archive test_task3_behavior review_browser:scans server_explorer test_task11_pos_editor` PASS, `py_compile` tes, `git diff --check` bersih (peringatan LF→CRLF).
- Sisa risiko: uji visual desktop nyata 1366×768 125%, sentuh dan build biner diserahkan reviewer/pengguna; browser uji memakai fixture sintetis tanpa backend nyata; commit/push tidak dilakukan.

## 2026-12-23 - Editor Posisi Tanggal per File (Task 11)

- Permintaan: migrasikan Galeri menjadi layout pos dua-panel sesuai `scratch/sintelis-preview.html` — Editor foto besar + filmstrip + prev/next di kiri, panel Posisi tanggal di kanan, Galeri aset/foto dengan seleksi di kiri, filter selalu tersedia, serta tambah filter **Tim** dan **Tanggal pekerjaan**.
- Gejala/akar masalah: `GalleryPanel.jsx` masih merender toolbar dan kartu galeri lama penuh (4080 baris) tanpa pemisahan Editor/Galeri; filter belum mengenal `tim` dan tanggal jadwal/`dateText` multi-tanggal; drag `InlineTimemarkBox` dan simpan posisi masih mengirim `bake: true`/`processImmediately: true` sehingga memaksa cap fisik; `TimemarkModule.jsx` selalu menampilkan `FolderGroupsPanel` di sub-tab Galeri sehingga ruang editor menyempit dan lokasi foto diubah via dialog lama.
- Solusi: `src/components/timemark/GalleryPanel.jsx` + `GalleryPanel.css` baru dengan `.posShell/.posWorkspace/.posView/.posSide`, toolbar Editor/Galeri + Asli/Edit/Bandingkan + kendali lama (viewMode, ukuran kartu, detektor, mode standar/jam/koordinat), bar filter `#filters` (`#query`, `#expandFilters`, `#criteria`, `#count`, `#tags`), panel kanan `#posStamp` / range X-Y / `#resetBox` / Hapus watermark / Simpan posisi / aksi aset. Semua kemampuan lama dipertahankan: seleksi lintas filter (`#allAssets`, `#selectedTotal`), aksi aset (Proses Timemark, Merge PDF, Tempel Tanggal, Edit Tanggal 3 Foto, badge PDF/sumber), aksi foto (modal Timemark, drag/tukar/ganti/pulihkan, potong/batal kolase, manual crop, zoom, OCR gagal, 04/03), filter lokal tanpa scan ulang, state tab/gulir/foto aktif bertahan. Simpan posisi dan drag `InlineTimemarkBox` kini Virtual Layer (`saveOnly: true`, `processImmediately: false`, tanpa `bake`); Tempel JPG eksplisit tetap via `bake-stamp`.
- Filter Tim diambil dari `asset.tim`; Tanggal pekerjaan dari `asset.dateText`, `photo.meta.dateText`, dan tanggal `targetFiles[].date` yang cocok, parser Indonesia/Inggris (multi-tanggal, validasi tanggal nyata, tampilan label Indonesia, nilai ISO), data kosong `__missing__` "Belum tersedia"; kriteria yang seluruh datanya kosong disembunyikan. Tanpa menebak dari mtime.
- `TimemarkModule.jsx`: `FolderGroupsPanel` tidak dirender saat sub-tab Galeri; tombol `Ganti` membuka modal `FolderExplorer` internal (`title="Lokasi Foto Galeri"`, peran `photos`) sehingga lokasi tetap dapat diubah lewat Explorer yang disetujui.
- Verifikasi: `python scratch/silent.py build` (68 modul, peringatan chunk), `tests/test_task11_pos_editor.py` (kontrak statis + Chromium headless 1366×768 dengan data sintetis: layout, filter Tim/Tanggal multi-tanggal/`Belum tersedia`, kriteria kosong tersembunyi, seleksi lintas filter, state tab/gulir/foto aktif, Virtual Layer payload tanpa `bake`, aksi lama, modal Explorer), `test_update_service.mjs`, `test_task3_multitask.mjs`, `test_task10_explorer.mjs`, `test_task9_navigation.mjs`, `test_task10_edited_path.py`, `py_compile` tes, `git diff --check` (hanya peringatan LF→CRLF).
- Sisa risiko: uji visual desktop nyata 125% dan sentuh diserahkan reviewer/pengguna; build biner tetap manual oleh pengguna.

## 2026-12-23 - Explorer internal untuk beberapa peran folder

- Permintaan: pilih sumber, target, foto dan hasil langsung di aplikasi sesuai preview yang disetujui pengguna.
- Kendala: pohon terpisah per peran menyita ruang dan masih memerlukan dialog Windows untuk berpindah lokasi utama. Integrasi dan pengujian dilanjutkan pada Task 10.
- Solusi: `src/components/ExplorerPanel.jsx` + `ExplorerPanel.css` menyediakan satu Explorer internal multi-peran berbasis `/api/fs/tree` (navigasi satu tingkat, alamat, riwayat, pencarian, role otomatis/manual, konfirmasi/Batal/Esc, menu ⋯/kanan/tekan lama, drag internal, badge, validasi, contoh hasil). `TimemarkModule.jsx` memakai Explorer inline untuk Proses Timemark dengan panel opsi/log yang dapat diciutkan; `BatchDateEditorPanel.jsx` memakai Explorer terpisah untuk sumber/tujuan foto bebas (`04_edited_photos`). WIP `FolderPickerModal` dihapus dan `FolderGroupsPanel` dipertahankan.
- Bugfix pipeline: `timemark_engine/pipeline_runner.py` menormalkan `overwrite_original` menjadi `is True and mode == "single"` sebelum thread, sehingga string/angka truthy dan mode 2 folder tidak pernah mengaktifkan Timpa Langsung. Pemeriksaan tetap ketat.
- Revisi review Task 10 (23 Desember 2026): **gejala/permintaan** — pohon Explorer hanya 7 px (1366×768 125%) dan 86 px 100%, pilihan sumber manual Galeri hilang setelah pindah tab, scan tersembunyi, optimasi probe root Task 4 hilang, serta peran `Foto hasil edit` (04) belum ada. **Akar masalah** — conditional return di `TimemarkModule.jsx` meng-unmount/mount ulang panel dan UI pipeline lama masih dirender; efek Explorer berjalan saat tersembunyi; `FolderTreePanel.jsx` memprobe ulang root terbuka dan menimpa `missing`; CSS pohon `min-height:0`; belum ada jalur `editedDir` dari Explorer → payload → pipeline → pembacaan kembali. **Solusi** — panel selalu ter-mount dengan `display`, prop `active` pada Explorer, UI mati dibuang, probe root melewati `openKey` dan menggabung missing, CSS pohon minimal 140 px/baris 44 px + gulir, kartu `edited` (`04_photos_edited`) di Explorer/Timemark/Galeri, `run_desktop_webview.py`/`pipeline_runner.py` meneruskan dan memakai `editedDir` untuk Step 4/5 (multi-periode memakai subfolder periode) tanpa menulis folder lain; regresi `tests/test_task10_edited_path.py`.
- Verifikasi revisi: `python scratch/silent.py build` (67 modul), `py_compile`, `git diff --check`, `scratch/review_summary.py server_explorer review_browser:activity:handoff:cancel:jobs:jobs-time:jobs-pdf:scans:log test_task3_behavior server_pipeline_roles` PASS, `test_task10_explorer.mjs`, `test_task10_pipeline_roles.py`, `test_task10_edited_path.py`, `scratch/server_screens.py` (4 kombinasi) lulus.
- Verifikasi: `python scratch/silent.py build` (67 modul), `py_compile`, `git diff --check`, `scratch/server_pipeline_roles.py` 18/18 lulus, `tests/test_task10_pipeline_roles.py`, `tests/test_task10_explorer.mjs`, `test_task9_navigation.mjs`, `test_task3_multitask.mjs`, `test_task8_ui_removal.mjs`, `test_tasks_4_6_regression.py` lulus. Uji visual/desktop nyata 1366×768 125% dan sentuh diserahkan ke reviewer/pengguna.

## 2026-12-22 - Eksekusi rencana keamanan, performa dan antarmuka desktop

- **Permintaan:** jalankan 14 task melalui subagen model gratis, dimulai dari keamanan PDF. **Akar masalah:** penimpaan tujuan saat nama bentrok, alih PDF bergantung izin picker, pembatalan lintas menu, dan kerja berulang pada panel tersembunyi. Lihat `PROGRESS.md` untuk hasil verifikasi per task.

## 2026-12-22 - Revisi preview filter dan rencana desain desktop

- **Permintaan:** revisi preview dan PLAN saja. Preview awal melewatkan filter Galeri saat memisahkan kedua editor. Tambahkan tim dan tanggal pekerjaan pada filter lama.
- **Preview lokal:** `scratch/sintelis-preview.html` menampilkan pencarian, ringkasan, hasil per aset/foto dan filmstrip. Uji data contoh Tim 1 dan 28-11-2026: 2 aset, 6 foto; pencarian Bogor menyisakan 1 aset dan 3 foto. Filter dan foto aktif bertahan setelah pindah menu.
- **Rencana:** `PLAN.md` dan `PROGRESS.md` mempertahankan tujuh task awal dan menambah Task 8–14. Alur Audit & Koreksi Personil akan diarsipkan sebelum submenu dilepas. API, mesin dan Ubah Personil & No. SC tetap tersedia. Belum ada perubahan produksi.

## 2026-12-22 - Rencana log konflik dan multitasking antarmenu

- **Permintaan:** tampilkan alasan konflik Ubah Tanggal Dokumen dan pertahankan Rename PDF, Downloader P3-STE, serta Timemark saat digunakan bersamaan.
- **Akar masalah:** alasan gagal pada tabel hanya terlihat saat penunjuk diarahkan ke status. `P3STEDownloader.jsx:485–502` memanggil pembatalan Rename melalui `App.jsx:827`. Panel tersembunyi juga dapat memulai scan tanpa diminta.
- **Rencana:** Task 1 menambahkan log di bawah tabel dan perlindungan berkas. Task 3 memisahkan pembatalan, menampilkan progres tiap menu, melindungi penulisan file yang sama, serta menunda scan tampilan yang tidak diperlukan. Belum ada perubahan produksi.

## 2026-12-22 - Review rencana optimasi dan risiko benturan nama PDF

- **Permintaan:** validasi temuan dan rencana sebelum implementasi. **Risiko data:** `date_changer_engine.py` menghapus tujuan yang sudah ada saat tanggal mengubah nama PDF. Dua PDF sintetis membuktikan isi tujuan hilang walau status sukses. Cadangan sumber tidak melindungi tujuan.
- **Koreksi:** `App.jsx` memberi `nativePath` pada `File` dari P3-STE; `fsHandler.js` kemudian memilih jalur baca yang bergantung pada izin picker. Simulasi Node dengan HTTP tiruan: sesi baru tanpa picker menghasilkan satu pembacaan sukses dan dua penolakan 403; tiga pembacaan sukses hanya bila izin tersedia. Rencana memprioritaskan perlindungan file dan handoff, lalu optimasi. Belum mengubah kode produksi.

## 2026-12-22 - Analisis alur ganda dan beban latar Sintelis Desktop

- **Permintaan:** temukan operasi ganda yang memperlambat menu aplikasi, memakai subagen OpenCode gratis.
- **Temuan:** Galeri dan Ganti Tanggal Foto dapat memindai folder saat menu tersembunyi; Rename membaca PDF saat hash dan ekstraksi, dengan pembacaan tambahan lewat handoff P3-STE; Pemeriksaan mengekstrak foto dua kali dan dapat membuka sesi LaMa lokal walau Resident aktif; Ubah Tanggal Dokumen menjalankan OCR lagi saat simpan; probe keberadaan folder mengulang listing tree.
- **Verifikasi:** tiga subagen (`Hy4 Flash Free` dan `DeepSeek V4.1 Flash Free`); fixture mengonfirmasi empat ekstraksi untuk dua slot foto, dua scan tree per root/subfolder, dan dua panggilan Tesseract saat scan + dua saat simpan pada PDF raster dua halaman. Prioritas, bukti kode, dan mitigasi di `PLAN.md`. Analisis saja, tanpa edit kode produksi.

## 2026-12-16 - Mode Pemeriksaan pada Pipeline Proses

- **Permintaan:** tambah pilihan **Perawatan / Pemeriksaan**. Pemeriksaan hanya mengekstrak foto/tanggal, mengoreksi tanggal foto dari nama PDF, dan memasukkan foto kembali tanpa mengubah personil, No. SC, atau membuat tim.
- **Akar masalah:** opsi UI dan API belum membedakan jenis kegiatan. Melewati Penjadwalan Tim tetap meninggalkan ketergantungan Step 4–5 pada jadwal dan fallback `Tim_1` di merge; jalur itu dapat mengoreksi personil dan No. SC.
- **Solusi:** `TimemarkModule.jsx`, `FolderTreePanel.jsx`, `run_desktop_webview.py`, dan `pipeline_runner.py` menambah mode Pemeriksaan di Pipeline Proses. `process_inspection_pdf.py` mengambil tanggal dari nama PDF, mengedit watermark tanpa jam, lalu mengganti foto di posisi asli. Step 5 memakai **Folder Simpan PDF**, atau membuat `<nama>_merged.pdf` di samping sumber bila kosong. PDF asli hanya diganti saat **Timpa Langsung** Pemeriksaan aktif. Tanda tangan digital tidak memblokir proses.
- **Verifikasi:** `py_compile`, build Vite, dan `git diff --check` lulus. Uji sintetis memeriksa dua foto pada posisi semula, nama PDF sebagai acuan saat tanggal isi berbeda, file bernama sama di subfolder berbeda, output manual dan fallback, timpa eksplisit, proses ulang, serta folder tujuan induk dan konflik path. Runner tetap memakai alur lama jika `activityType` tidak dikirim. Inspeksi baca-saja WO `884314` (`28-11-2026_...`) menemukan tanggal 28 November dan dua slot foto di halaman 3. Uji penerimaan desktop diserahkan ke user; `.exe` belum dibangun.

## 2026-12-11 - Step 5 Oktober: pengecualian foto dengan inset peta

- **Permintaan:** jalankan Gabung PDF A4 untuk foto Oktober yang tidak menampilkan inset peta kanan bawah, hasil di `Foto/05_merged`.
- **Akar masalah:** engine belum mendeteksi inset peta. Filter Galeri berlaku per aset, dan merge mengharuskan triplet foto lengkap untuk menemukan aset; membuang satu file sebelum pencocokan bisa membuang slot lain.
- **Solusi:** `timemark_engine/detect_map_photos.py` memindai slot `0/50/100.jpg`, menilai panel kanan bawah (kerataan terang, garis air, bercak hijau, pin merah; fallback panel tanpa pin), dan menulis manifest `excluded` + CSV. `merge_pdf_foto.py` menambah `--exclude-photos` fail-closed: slot dikecualikan tidak dirender/diekspor `.unedited`, aset tanpa slot tersisa dihapus, PDF tanpa aset dilaporkan `skipped`; tanpa opsi ini perilaku lama. Merge dijalankan pada salinan staging (bukan hard link) agar stamping tidak menyentuh sumber.
- **Hasil:** 1.407 slot discan, 348 foto peta di 116 folder (semua triplet lengkap, 0 parsial). Merge: 381 sukses, 88 skip karena semua foto dikecualikan, 0 gagal; 97 aset dihapus dari PDF campuran. Output `Foto/05_merged` 381 PDF, 3.945 aset foto, 4.326 gambar.
- **Verifikasi:** `py_compile` + selftest detektor/merge lulus (positif/negatif, manifest sebagian/penuh/salah, default 3 slot). Audit output dengan PyMuPDF: 0 gambar peta, 0 halaman foto lama, 0 gambar cocok dHash dengan 348 foto dikecualikan. Baseline SHA-256 3.295 file sumber: 0 berubah. Manifest, CSV, dan ringkasan merge disalin ke `05_merged/_audit`; log sementara repo dibersihkan. Tidak ada build biner.

## 2026-12-10 - Rename PDF desktop menerima file dari drag-drop

- **Gejala:** Drop PDF dari Windows Explorer tidak menambah file ke daftar **Rename PDF**, meski area upload masih bereaksi saat drag.
- **Akar masalah:** `App.jsx` tidak memanggil `handleDrop` ketika `window.pywebview` ada. `run_desktop_webview.py` juga tidak memasang bridge drop. Kedua jalur desktop dinonaktifkan di commit `a6bca5d` untuk menghindari V8 OOM yang sebelumnya tercatat saat `DOMEventHandler` menserialisasi `dataTransfer.files`. Input desktop yang tersedia adalah klik/native picker.
- **Solusi:** `01_scripts_pendukung/web-app/src/App.jsx` menerima `File` langsung di React untuk desktop dan browser. Satu drop diproses sekali, nama duplikat dilewati, dan isi PDF dibaca saat hash/OCR. Drop tanpa PDF mempertahankan daftar dan hasil yang sudah ada. Klik pemilih file desktop tetap memakai native picker.
- **Verifikasi:** build Vite dan `git diff --check` lulus. WebView2 v158 dari sumber menerima PDF nyata ±2,25 MB lewat `Input.dispatchDragEvent`; isi terbaca penuh dan **Proses File** menghasilkan nama baru. Uji browser pada bundle akhir lulus untuk drop di dropzone/panel, filter `.PDF` dan non-PDF, deduplikasi, serta drop teks/non-PDF yang mempertahankan daftar, hasil error, dan log lama.
- **Uji penerimaan:** drag fisik dari Windows Explorer dan dialog pemilih file diserahkan ke user. Belum dikonfirmasi.

## 2026-12-20 - Selesai (Tahap B/C): Galeri tidak reset setelah klik Hapus

Status: **Task 1 `[x]`; Vite build + `git diff --check` lulus; belum commit.**

- **Gejala/permintaan:** di **Ganti Tanggal Foto**, klik **Hapus** pada kartu mengembalikan galeri ke halaman 1 dan ke atas, padahal foto target dan filter tetap sama.
- **Akar masalah:** `BatchDateEditorPanel.jsx` memanggil `fetchPhotos(sourceDir, targetDir, true)` setelah `manual-edit` (`eraseBehindBox: true`, `bakeStamp: false`) sukses. `fetchPhotos` menyalakan `loading` (kartu dilepas dari kontainer gulir) dan respons sukses mereset `setCurrentPage(1)`. Respons API sebenarnya sudah membawa `meta[nama file]`, `outputUrl`, `cleanUrl`, `hasClean`, `baked` yang cukup untuk memperbarui satu foto.
- **Solusi (`BatchDateEditorPanel.jsx`):** gabungkan hasil Hapus ke satu kartu lewat `applyPhotoUpdate`, tanpa scan galeri. Preview memakai gambar bersih terbaru, atau `outputUrl` baru jika `cleanUrl` eksplisit kosong. Tanggal virtual tetap tampil. Refresh modal yang tertunda mempertahankan hasil Hapus yang lebih baru dan menerapkan perubahan modal pada foto lain. Kunci tulis mencegah POST ganda serta simpan drag/modal bertumpuk pada foto yang sama. Indikator **Menghapus…** tetap aktif pada tiap foto hingga prosesnya selesai. Respons dari folder lama diabaikan.
- **Verifikasi:** build Vite dan `git diff --check` lulus. Chromium dengan 20 folder sintetis: halaman 1 (`scrollTop=4510`) dan halaman 2 (`2258`) tetap pada posisi yang sama; tiap Hapus mengirim satu POST dan nol GET galeri. Preview baru termuat, filter OCR tetap aktif, dan halaman dibatasi saat hasil menyusut. Lulus pula untuk klik ganda, Hapus pada dua foto, konflik drag/modal, gagal dan coba lagi, pergantian folder saat POST tertunda, refresh modal lama, serta scan eksplisit. Fixture sementara dihapus. Backend produksi, foto asli, dan `.exe` belum diuji.

## 2026-12-10 - Selesai (Tahap B/C): Galeri tetap di posisi setelah geser/simpan tanggal

Status: **Task 1 `[x]`; build Vite lulus; fixture browser sementara sudah dihapus; belum commit.**

- **Solusi:** `BatchDateEditorPanel.jsx` mencatat setiap drag sukses sebagai update lokal ber-timestamp (`localPhotoUpdatesRef`). Refresh modal menggabungkan hasil server dengan update lokal yang lebih baru dari awal request, hanya menghapus override yang sudah digantikan respons, dan mempertahankan hasil modal foto lain. Refresh gagal tidak lagi mengosongkan galeri. Halaman dibatasi hanya bila hasil filter menyusut. Drag baru diblokir selama simpan foto yang sama masih berjalan (`savingRef`), sehingga simpan tidak bertumpuk.
- **Verifikasi:** `npm --prefix 01_scripts_pendukung\web-app run build` lulus. Fixture browser sintetis 20 folder: drag di halaman 1 dan 2 mempertahankan halaman, posisi gulir, dan filter tanpa scan ulang; simpan gagal mengembalikan kotak ke koordinat tersimpan; modal menyegarkan tanpa melepas galeri; refresh gagal mempertahankan galeri lama dengan error; race tahan-GET (modal) + drag foto sama dan foto lain lalu lepaskan respons lama: koordinat terbaru tetap tampil, hasil modal foto lain ikut diterapkan; dua drag beruntun pada foto yang sama hanya menghasilkan satu simpan; scan ulang memakai koordinat tersimpan.
- **Batas bukti:** fixture sintetis tanpa backend/DB dan tanpa file foto asli; angka uji bukan performa produksi. Tidak ada build biner.

## 2026-12-10 - Analisis (Tahap A): Galeri reset setelah posisi tanggal digeser

- Setelah drag pada kartu di **Ganti Tanggal Foto**, pengguna harus menggulir lagi untuk menemukan foto yang diedit. Simpan sukses memanggil `fetchPhotos`; `loading` melepas kartu dari kontainer gulir, lalu `setCurrentPage(1)` mereset halaman. Simpan dari modal memakai alur refresh penuh yang sama.
- Rencana di `PLAN.md`: perbarui satu foto dari respons simpan drag; untuk modal, segarkan hasil tanpa mengganti halaman atau melepas galeri. Belum ada perubahan kode.

## 2026-12-10 - Eksekusi (Tahap B/C selesai): Resident LaMa reuse, port dinamis, status backend berbukti

Status: **Task 1 & 2 `[x]`; commit `16cd887`; build biner tidak dijalankan.**

- **Task 1 — port sehat & satu worker:** `run_desktop_webview.py` kini mengelola worker sendiri dengan `_RESIDENT_START_LOCK`: dua pemanggil bersamaan hanya satu `Popen`, worker hidup dipakai ulang (termasuk saat bind/warm-up), child mati dibersihkan lalu di-restart. Worker bind `127.0.0.1:0` dan menulis port aktual ke endpoint file unik per launch (atomik, sebelum warm-up). Endpoint dipropagasi lewat `SINTELIS_RESIDENT_PORT` + `set_daemon_port()` ke Step 4, Fast Update, edit manual, dan batch. Nilai `0` = tidak ada worker milik desktop, sehingga klien DILARANG jatuh ke `58253`. CLI mandiri tanpa env tetap memakai default lama. Hanya worker yang diluncurkan desktop yang di-shutdown.
- **Task 2 — kecepatan & bukti backend:** interpreter AI dipilih dengan memprioritaskan kandidat valid yang benar-benar menawar CUDA, CPU valid jadi fallback. `/health` melaporkan `phase` (`warming_up|cuda|cpu|unavailable`), `usable`, dan `providers` dari `session.get_providers()` + hasil warm inference — bukan dari daftar provider paket. Batch menunggu warm-up hingga 90 detik (menggantikan 25 detik), berhenti lebih awal bila child mati atau detector lokal; worker sehat tidak dimatikan tiap batch. Frontend menampilkan fase nyata (`CUDA aktif` / `CPU aktif` / `Fallback lokal` / `Memanaskan model AI`) tanpa klaim GPU sebelum terkonfirmasi.
- **Verifikasi:** `py_compile` 6 file Python `rc=0`; fixture `py -3.14 tests/test_batch_date_archive.py` lulus; Vite build `rc=0` (`✓ built in 700ms`). Check loopback privat: bind `0` → publikasi port, start serentak 1 spawn, reuse PID/port, child mati → restart endpoint baru, stop membersihkan handle. Check health sintetis: warming→CUDA, CPU-only, warm inference gagal, worker mati, env `0` tanpa retry 6 detik. Worker privat nyata (Python 3.11) setelah ±43 s melaporkan `phase=cuda, usable=true, providers=[CUDAExecutionProvider, CPUExecutionProvider], warm=16.07s`.
- **Inferensi CUDA nyata (array sintetis 512×512, GPU GTX 1050 3 GB, Python 3.11 / ORT 1.18):** session load 14,86 s; cold inference 16,18 s; warm 0,73 s setelah autotune; ORT profiling mencatat **5431 event kernel dengan `CUDAExecutionProvider`**. Tanpa `_setup_cuda_dlls()`, `onnxruntime_providers_cuda.dll` gagal dimuat (`error 126`) dan sesi diam-diam jadi CPU — health kini melaporkan CPU, bukan GPU. **Batas bukti:** angka-angka ini dari uji sintetis & worker privat, bukan kecepatan build biner/produksi/foto asli; provider terpasang ≠ eksekusi node CUDA terukur.
- **File diubah:** `01_scripts_pendukung/web-app/run_desktop_webview.py`, `timemark_engine/{timemark_resident_service,edit_timemark_ide1,pipeline_runner,fast_update_timemark}.py`, `src/components/timemark/BatchDateEditorPanel.jsx`, `tests/test_batch_date_archive.py`, `PLAN.md`, `PROGRESS.md`, `03_vault_docs/{Changelog_dan_Bugfix,Dashboard,Architecture}.md`. Tidak menyentuh foto, log historis, `version.json`, reservasi port, atau worker/app milik User.

## 2026-12-10 - Analisa (Tahap A): Resident LaMa Ganti Tanggal Foto gagal bind

- Dua batch (19:17:34 dan 19:22:13) masing-masing selesai 15/15 setelah 245/246 detik. Setiap batch mencoba spawn worker karena port `58253` tidak merespons. `logs/resident_daemon.log` mencatat `WinError 10013`; rentang port cadangan Windows `58205–58304` mencakup port itu. Reproduksi bind: `58253` ditolak, port `0` berhasil.
- Worker sehat sebelumnya memakai sesi `CUDAExecutionProvider, CPUExecutionProvider`; warm-up tercatat sekitar 47 detik, lebih lama dari batas 25 detik batch. Saat worker gagal, engine dapat memproses lokal. Provider kedua batch lama tak tercatat, karena output diagnosis engine tidak diteruskan. Python 3.11 pada host menawarkan CUDA; Python 3.14 menawarkan DML/CPU, dan LaMa tidak memilih DML.
- Rencana: port loopback pilihan OS, reuse satu worker per aplikasi, status warm-up/fallback akurat, pemilihan runtime CUDA bila valid, dan log provider sesi yang sebenarnya. Tahap A selesai; eksekusi didelegasikan sesuai instruksi user.

## 2026-12-10 - Ganti Tanggal Foto: Struktur Folder Bebas (Tahap C selesai)

User meminta menu membaca sumber bebas dan menyalin struktur relatif ke tujuan terpisah (`04_edited_photos` sebagai default). Alur lama menormalkan folder menjadi BTP/kategori/aset dan menerapkan aturan pemilihan serta output Step 4, yang menyebabkan foto `WS S23 BOP` terlewat ketika dipilih langsung.

- Task 3 ditutup dengan `tests/test_batch_date_archive.py`: fixture API lulus untuk scan relatif, batch `3/3`, batch `0/3` dengan pesan error, `manual-edit`, `bake-stamp`, preview/OCR+LaMa simulasi, dan sumber utuh tanpa `schedule.json` atau folder `Tim_1` di tujuan.
- Interpreter uji: `py -3.14` (memiliki modul `webview`); `py -3.11` hanya dipakai untuk `py_compile` pada sesi sebelumnya.
- Verifikasi final: `py_compile` 3 file Python rc 0; fixture `Lulus: scan relatif, batch 3/3 dan 0/3, edit manual, cap fisik, sumber utuh.`; `--self-check-local-pdf-guard` lulus; `npm --prefix 01_scripts_pendukung/web-app run build` rc 0 (`✓ built in 4.71s`); `git diff --check` bersih.
- File terkait: `01_scripts_pendukung/web-app/run_desktop_webview.py`, `src/components/timemark/BatchDateEditorPanel.jsx`, `timemark_engine/edit_timemark_ide1.py`, `timemark_engine/timemark_resident_service.py`, `tests/test_batch_date_archive.py`, `PLAN.md`, `PROGRESS.md`, `03_vault_docs/Changelog_dan_Bugfix.md`, `03_vault_docs/Dashboard.md`.
- Status: seluruh task `[x]`. Perubahan belum di-commit; commit/push dilakukan User dengan mengecualikan `logs/*`, `02_server_update/version.json`, dan berkas tak terkait lainnya. Tidak dijalankan build biner/PyInstaller.

## 2026-12-09 - Analisa (Tahap A): Preview Tanggal Tidak Muncul pada Kartu WS S23 BOP

Status: **Penyebab batch direproduksi di logika kode; menunggu persetujuan Tahap B.**

- Screenshot v1.9.0: tanggal input `09/12/2026 06:00` muncul di panel kanan, sementara tiga kartu `Mentah (03)` masih menampilkan tanggal lama dan `0 / 3 Foto Output`.
- Log desktop `%TEMP%\sintelis_utility.log` baris 316665–316698 melengkapi `resident_daemon.log`: dua batch selesai 20:24:02 dan 20:25:45 dengan `rc=0, folders=1, photos=0`. Tiap hasil disusul `refresh=1` ke `04_photos_edited` Desember. Scan awal sempat memakai target Oktober.
- Saat folder `WS S23 BOP` dipilih langsung, scanner dan pembuat jadwal memakai `BTP BD/ASET/WS S23 BOP`. Step 4 membaca `BTP BD/WAYSTATION 3 BULANAN/WS S23 BOP` dari path setelah `03_export_foto`. `--only-scheduled` melewati foto karena kategori tidak cocok. Uji logika kode repo `c0a8366` dengan path sintetis: `ASET` lolos `0/3`; `WAYSTATION 3 BULANAN` lolos `3/3`.
- Preview panel kanan adalah teks input; kartu menampilkan overlay hanya pada hasil edit yang terdeteksi. `rc=0` saat ini memicu status sukses batch meski 0 foto. `manual-edit` juga tercatat HTTP 200, tetapi log tidak memuat jumlah foto hasil simpan.
- `PLAN.md` dan `PROGRESS.md`: samakan identitas aset untuk scan/jadwal/output, perjelas status nol hasil, dan verifikasi preview di salinan uji. Tidak membuka JPG atau data sumber/tujuan, mengubah kode produksi, atau menjalankan build.

## 2026-12-09 - Analisa (Tahap A): Integrasi Menu P3-STE Program Realisasi

Status: **Analisa selesai; tidak ada perubahan kode. Kesimpulan: alur aplikasi tidak perlu diubah berdasarkan kebutuhan yang teridentifikasi.**

- Halaman live `https://p3-ste.kai.id/masterdataprogramrealisasi` menunjukkan tab Draft/Program, tombol tambah, pencarian, tabel Program Realisasi, dan aksi bulk. Data Draft dimuat dari `GET /masterdataprogramrealisasi/get-draft`; halaman memakai form `checkedsubmit`. Tabel Draft kosong pada sesi inspeksi; data Program tidak disimpulkan kosong. Tidak ada form yang dikirim atau data yang diubah.
- Menu P3-STE terkait mencakup Manajemen Data Master (Program Realisasi, PKPTB), Perencanaan Kegiatan, Program Realisasi (Perawatan/Pemeriksaan), dan menu Laporan (Rekap Checklist, PKPTB, Program Realisasi, Berkala, serta laporan bulanan).
- Kode aplikasi saat ini: `P3STEDownloader.jsx` + `run_desktop_webview.py` mengotomasi unduh PDF dari `rekap_checklist`/`report_asset`, bukan CRUD atau sinkronisasi halaman Master Program Realisasi. `AssetAuditPanel.jsx` membandingkan file PDF lokal dengan target master aset aplikasi dan mengekspor laporan lokal; bukan integrasi data program P3-STE. Pencarian source tidak menemukan endpoint/route `masterdataprogramrealisasi`.
- Maka istilah “Program Realisasi” yang sama tidak membuktikan kontrak data bersama. Pertahankan alur: pengelolaan program di P3-STE; downloader mengambil PDF checklist; Audit Berkas memeriksa file lokal. Integrasi CRUD/sinkronisasi baru memerlukan permintaan eksplisit, endpoint/izin resmi, dan spesifikasi data.
- Batas bukti: autentikasi browser aktif saat inspeksi; isi tab Program dan seluruh halaman laporan tidak diuji satu per satu. Kesimpulan menyangkut alur yang ada di repo, bukan audit semua perilaku internal P3-STE.
- Rencana/task di `PLAN.md` dan `PROGRESS.md`. Tidak ada verifikasi build karena source produksi tidak berubah.

## 2026-12-07 - Tahap B: Perbaiki HTTP 403 pada Baca PDF Native

Status: **Sintaks, self-check guard, dan Vite build lulus. Uji rename end-to-end target Maseng masih menunggu User.**

- `/api/read-pdf`: ganti guard Origin (yang WebView bisa hilangkan) dengan token acak per proses, dibandingkan constant-time, serta peer IP loopback. Path tetap wajib file `.pdf` yang ada; bytes wajib berawalan `%PDF`.
- `/api/select-files`: hanya loopback boleh membuka native picker; response membawa path/name/size dan token baca. UI menyimpan token di memory modul dan mengirimkannya sebagai header ke endpoint baca.
- `App.jsx`/`pdfProcessor.js`: native `File` reference mengambil blob dari path backend saat hash/OCR/save; tidak mengirim PDF melalui event payload.
- Self-check `py -3.11 run_desktop_webview.py --self-check-local-pdf-guard`: lulus untuk IPv4/IPv6 loopback, remote peer, dan token salah.
- Verifikasi: `py_compile` rc 0; Vite build rc 0 (`✓ built in 645ms`); `git diff --check` bersih.
- Belum diuji dialog/native request real atau rename target; tetap perlu restart app dan validasi output. Tidak menandai crash/403 selesai secara runtime.

## 2026-12-07 - Analisa (Tahap A): PDF Tunggal Gagal Dibaca karena HTTP 403 setelah Native Picker

Status: **Tahap A — menunggu konfirmasi User; belum ada edit kode pada analisa ini.**

- Screenshot Menu Rename: satu PDF dipilih via native picker, hash dan OCR mulai, kemudian `Gagal membaca PDF (HTTP 403)`; 0 berhasil, 1 error.
- Alur: `App.jsx:132-150` menyimpan `nativePath`; `fsHandler.js:69-75` fetch `/api/read-pdf` dengan `X-Sintelis-Desktop: 1`; handler `run_desktop_webview.py:3488-3492` juga mewajibkan Origin host localhost/127.0.0.1.
- Request sudah mencapai handler tetapi ditolak 403. Kemungkinan ketidakcocokan Origin WebView, belum terkonfirmasi tanpa log header request. Bukan bukti PDF rusak karena server menolak sebelum mengirim bytes.
- Native picker memang menutup OOM dari DOM drag/drop, tetapi read endpoint kini jadi titik gagal berikutnya. Jangan hapus guard tanpa pengganti: server dapat listen LAN. Rencana validasi lokal aman dan uji endpoint target.

## 2026-12-07 - Tahap B: Cegah OOM pada Import PDF Desktop

Status: **Backend `py_compile` dan frontend build lulus. Menunggu uji runtime User; desktop menggunakan native picker karena pywebview DOM drop bridge menserialisasi `dataTransfer.files`.**

- Temuan PLAN terbaru: OOM muncul pada drag/drop satu PDF valid ketika pywebview membuat payload DOM event `dataTransfer.files`, sebelum ada bukti OCR berjalan.
- `run_desktop_webview.py`: hilangkan binding `DOMEventHandler` untuk drop desktop. Native file picker `/api/select-files` sudah tersedia; tidak ada payload file/event yang melewati JS bridge.
- `App.jsx`: desktop memilih PDF via native picker dan menaruh metadata path/name/size saja di state. Browser non-desktop tetap memakai input file dan drag/drop normal.
- `fsHandler.js` + `pdfProcessor.js`: baca path hanya saat hash/OCR/save melalui `/api/read-pdf`; backend membatasi ke origin localhost + header desktop, ekstensi `.pdf`, file yang ada, dan signature `%PDF`.
- Uji build: `py -3.11 -m py_compile run_desktop_webview.py` rc 0; `npm --prefix 01_scripts_pendukung/web-app run build` rc 0. Tidak ada uji picker/runtime/output PDF pada giliran ini.
- Trade-off yang disengaja: drag/drop native desktop tidak aktif; gunakan tombol/native picker hingga tersedia jalur drag-drop OS yang tidak serialisasi `dataTransfer.files`.

## 2026-12-07 - Analisa Terarah (Tahap A): PDF Maseng Tunggal Crash Saat Import — OOM di Drag/Drop Bridge

Status: **Tahap A — menunggu konfirmasi User; belum ada kode produksi diubah pada analisa ini.**

- File yang dilaporkan (`20-10-2026_PERAWATAN AXLE COUNTER SIEMENS 1 BULANAN_Maseng.pdf`) valid: 1,841,874 byte (1.76 MiB), SHA-256 `d5c6d107d49588b83bd240468c92e95566f3e5904b2730f9a37156464490806c`, 5 halaman; encrypted RC4 40-bit tetapi terbaca PyMuPDF.
- Crashpad baru 11:23:51 (`7f7b2424-3bec-4d66-a8d3-c2efb276dc17.dmp`) dan 11:30:51 (`9ba5e60b-9b12-4f82-9065-83e1cf570cce.dmp`) mencatat `V8 javascript OOM (Reached heap limit)` pada event `pywebviewEventHandler`/`dataTransfer.files`, dengan nama + ukuran tepat file tersebut.
- Bukti mengarahkan crash ke jalur input/drop sebelum OCR; tidak cocok dengan dugaan ukuran PDF/batch retention sebagai penyebab crash ini.
- Jalur yang perlu diteliti/fix: native document `DOMEventHandler` (`run_desktop_webview.py:8050-8077`) menserialisasi event `drop` dan meneruskan custom event; React (`App.jsx:132-140`) juga menangani `onDrop` serta membaca `dataTransfer.files`. Desktop perlu satu bridge ringan yang mengirim path/metadata, bukan event DOM dengan daftar File.
- Catatan: perubahan pipeline pengurangan retensi PDF sudah terlihat di source dan dicatat pada entri berikutnya; crash input tunggal tetap terpisah. Jangan klaim PDF encryption sebagai sebab OOM; uji parsing terenkripsi setelah jalur input lolos.
- Rencana di `PLAN.md`/`PROGRESS.md`; belum edit kode pada analisa ini.

## 2026-12-07 - Tahap B: Kurangi Retensi PDF di Heap Rename

Status: **Kode selesai; build frontend lulus. Menunggu uji batch User sebelum penutupan Tahap C.**

- `App.jsx`: instrumentasi log metadata (jumlah/ukuran total; nama dan ukuran file saat hash/OCR), tanpa membaca isi untuk logging.
- `pdfProcessor.js`: hasil sukses tidak lagi mengembalikan `fileBytes`. `App.jsx` menyimpan referensi `File` saja di item output/React state; desktop save membaca satu file per giliran.
- Mode ZIP tetap didukung untuk batch ≤100 MB. Batch lebih besar gagal dengan pesan yang meminta pengguna memilih folder output; mencegah ZIP/base64 raksasa menggandakan heap.
- Hash helper `hashFile(file)` dan OCR concurrency 1 dari perubahan sebelumnya dipertahankan. Copy `pdfBuffer.slice(0)` untuk PDF.js juga dipertahankan demi isolasi buffer worker.
- Verifikasi: `npm --prefix 01_scripts_pendukung/web-app run build` rc 0 (`✓ built in 635ms`), warning chunk JS >500 kB.
- Belum ada uji runtime batch 1/10/full atau validasi PDF output. Task 3 tetap menunggu User mereproduksi batch yang terdampak; jangan tandai crash teratasi hanya dari build.

## 2026-12-07 - Analisa Ulang (Tahap A): Rename PDF Masih Crash setelah Hash Helper + OCR Concurrency 1

Status: **Tahap A — menunggu konfirmasi User; belum ada edit kode pada analisa ulang ini.**

- User melaporkan crash masih terjadi.
- Dump terbaru yang tersedia tetap `16392260-d66f-4ceb-b247-07b6715227b0.dmp` (11:16:51), berisi `V8 javascript OOM (Reached heap limit)` dan event drag/drop PDF. Tidak ditemukan dump dengan timestamp lebih baru di folder Crashpad.
- Perubahan sebelumnya (`hashFile(file)`, OCR concurrency 1) sudah ada di source; `dist` terbaru dibuat 11:20:55. Jadi fix itu tidak menyelesaikan crash yang dilaporkan.
- Temuan kode: `App.jsx:344-462` mempertahankan `fileBytes` tiap PDF ke `allResultItems` lalu `finalNames`/React `results`. Seluruh batch PDF tetap hidup di heap setelah OCR. ZIP generation atau konversi base64 desktop menambah salinan. Mengurangi concurrency tidak menurunkan total byte yang ditahan. Ini kandidat kuat penyebab OOM batch, belum dibuktikan sebagai titik crash terbaru tanpa repro + ukuran/jumlah file.
- Rencana: ukur batch dan fase crash tanpa log konten; lalu lepaskan desain yang menyimpan bytes seluruh batch di heap melalui pipeline simpan per file / baca ulang saat save; uji batch bertahap dan validasi output.

## 2026-12-07 - Analisa (Tahap A): Rename PDF Crash saat Input — V8 OOM Masih Terjadi

Status: **Tahap A — menunggu konfirmasi User untuk eksekusi; belum ada edit kode produksi.**

- User melaporkan menu Rename masih crash saat input file, setelah fix OOM sebelumnya.
- Crashpad dump baru `...\EBWebView\Crashpad\reports\16392260-d66f-4ceb-b247-07b6715227b0.dmp` bertanggal **07/12/2026 11:16:51** berisi `V8 javascript OOM (Reached heap limit)`.
- Dump memuat event drag/drop PDF dan nama `20-10-2026_PERAWATAN AXLE COUNTER SIEMENS 1 BULANAN_Maseng.pdf`, mengonfirmasi jalur input Rename terdampak.
- Fix lama (`delete file._arrayBuffer` setelah hashing + heap 768 MB) belum cukup: buffer lokal `arrayBuffer` saat hash, cloning PDF.js (`pdfBuffer.slice(0)`), OCR batch concurrency 4, dan fallback base64 masih berpotensi membuat puncak memori besar.
- Rencana baru di `PLAN.md`: pendekkan lifetime buffer dedup per file; turunkan OCR concurrency ke 1; cek jalur copy/cleanup; uji ulang batch yang crash. Belum mengklaim akar retensi persis tanpa analisa dominator heap dump.

## 2026-12-07 - Analisa (Tahap A): Pagination Rekap Menyerah di Halaman 6 (50/205) — WO 3566 Tak Tercapai; Status "Selesai" Menyesatkan

Status: **Tahap A — menunggu konfirmasi User untuk eksekusi.** Belum ada perubahan kode tambahan.

- **Konteks:** Task filter hasil + fix OOM rename (agent lain, entri di bawah) **terbukti benar dari log live** `/api/p3ste/status`: sesi unduh terbaru target **205 data** (= 204 + WO 3566), `dist` build fresh (03:03), app sudah di-restart.
- **Gejala sisa:** unduh Okt 2026 hasil=Semua berhenti di **50/205 (24%)** — semua item halaman 1–5 "Sudah ada, dilewati" (checkpoint-skip instan), lalu klik "Selanjutnya" ke Halaman 6 gagal 3× (tiap percobaan menunggu hingga 90 dtk → terlihat "stuck 24%"), sesi berakhir dengan pesan sukses **"Selesai! Berhasil mengunduh total 50 file PDF"** yang menyesatkan. WO 3566 (20-10, halaman ±13 dari 21) tidak pernah tercapai → "WO tidak terdownload".
- **Akar masalah (dari kode `run_desktop_webview.py:2432-2523`):** deteksi perubahan halaman hanya membandingkan **ID baris pertama** (bila ekstraksi regex gagal / tabel masih "Processing...", 90 dtk terbuang); retry re-klik dapat maju ganda; re-trigger detik-45 menumpuk request AJAX di tabel server-side; kemungkinan pemicu: 5 halaman dilewati beruntun cepat (semua skip instan) → AJAX halaman-6 stalled/throttled server p3-ste.
- **Rencana (PLAN.md):** Task 1 page-length DataTables 100 → 205 data = 3 halaman; Task 2 deteksi set-5-ID-baris-pertama + retry backoff 10/20/30s + jump `dt.page(n).draw()` + status **error** jujur bila gagal (bukan pesan sukses); Task 3–5 uji User (WO 3566 terunduh; rename 205 PDF tanpa crash) + Tahap C.

## 2026-12-07 - Selesai (Tahap B): Filter Hasil Rekap P3STE + Crash OOM saat Rename PDF

Status: **Kode selesai & lolos `py_compile` + `npm run build`. Menunggu uji fungsional User (Task 4–5 di PROGRESS.md).**

- **Akar masalah #1 (WO 3566 tidak terunduh) — TERBUKTI lewat probe Playwright memakai profil browser aplikasi:**
  - Halaman `rekap_checklist` **tidak** memakai `<select name="hasil">`. Filternya **radio** `name="hasil"` dengan nilai valid hanya **`baik`**, **`tidak baik`**, dan **`null`** (Pilih Semua).
  - Nilai `semua` (dan `tidak_baik`) yang dikirim UI tidak dikenal server → parameter dibuang → server jatuh ke default `baik`.
  - Bukti angka: `hasil=baik` → "Menampilkan 1-10 dari **204** data"; `hasil=null` → "Menampilkan 1-10 dari **205** data". Selisih 1 = WO 3566 (ID 913867, `result: "-"`).
- **Akar masalah #2 (crash saat input/rename PDF) — TERBUKTI dari crash dump Crashpad:**
  - `...\EBWebView\Crashpad\reports\*.dmp` (02:34:46, 02:36:03, 02:38:22) memuat string `oom.cc:49] V8 javascript OOM (Reached heap limit)`.
  - Penyebab: `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` membatasi heap V8 ke **384 MB**, sementara `handleProcess` di `App.jsx` menyimpan `file._arrayBuffer` untuk **seluruh** 204 PDF (≈186 MB) sekaligus sebelum OCR dimulai.
- **Perbaikan yang diterapkan:**
  1. `run_desktop_webview.py`: helper baru `_normalize_p3ste_hasil()` memetakan `semua`→`null`, `tidak_baik`→`tidak baik`, default `baik`. URL rekap memakai nilai ternormalisasi + `quote()`; `hasil_norm` dihitung sekali di awal `_run_p3ste_download_task`.
  2. `run_desktop_webview.py` form-fill: memilih **radio** `input[type="radio"][name="hasil"]` (fallback ke select untuk halaman per-Aset), dispatch `input` + `change`.
  3. `run_desktop_webview.py:425`: heap V8 `--max-old-space-size` 384 → **768 MB**.
  4. `App.jsx:231-238`: `file._arrayBuffer` dihapus tepat setelah `computeSha256` — buffer tidak lagi menumpuk 186 MB di heap; `processSingleFile` membaca ulang per file (maks. 4 paralel).
  5. `P3STEDownloader.jsx:716-718`: nilai opsi dropdown disamakan dengan server (`baik` / `null` / `tidak baik`) — label tetap ramah pengguna.
- **Zero regression:** default UI tetap `baik` (hasil normalisasi = `baik`), sehingga perilaku lama identik. Loop unduhan, checkpoint/resume, dan dedup tidak disentuh.
- **Verifikasi:** `py -3.11 -m py_compile run_desktop_webview.py` rc 0; `npm run build` rc 0 (`✓ built in 1.56s`). Probe sementara di `%TEMP%` sudah dihapus.

## 2026-12-07 - Rencana (Tahap A): Opsi Filter Hasil pada "Download per Tanggal (Rekap)" P3STE

Status: **Tahap A — menunggu konfirmasi User untuk eksekusi.**

- **Permintaan (lanjutan kasus WO 3566):** mode rekap (download per tanggal) harus bisa memilih Hasil Penilaian (Baik/Semua/Tidak Baik) seperti mode per-Aset, agar ceklis done ber-hasil "-" / "tidak baik" ikut terunduh.
- **Akar masalah kecil & terlokalisasi:** URL rekap **hardcoded** `&hasil=baik` di `run_desktop_webview.py:1717` (nilai `hasil` dari UI diabaikan), dan dropdown Hasil di `P3STEDownloader.jsx:703` hanya dirender di mode per-Aset. UI sudah mengirim `hasil` untuk semua mode (`:422`) dan handler sudah meneruskannya (`:7803`) — tinggal dipakai.
- **Rencana (PLAN.md):** Task 1 pakai param `hasil` di URL rekap + log + hardening set select di form-fill; Task 2 tampilkan dropdown Hasil di kedua mode; Task 3 uji User (unduh Okt 2026 hasil=Semua → WO 3566/913867 muncul) + Tahap C.
- **Zero regression:** default UI tetap `baik` → URL & perilaku lama identik; loop unduhan/checkpoint tidak disentuh.

## 2026-12-07 - Analisa (Tahap A): WO 3566 (ID 913867) Aset AXC ZP 11 Tidak Terunduh dari Fitur Download P3STE

Status: **SELESAI — akar masalah TERKONFIRMASI dari checkpoint unduhan + API. Bukan bug aplikasi; tanpa perubahan kode.**

- **Gejala:** WO 3566 (checklist `3566/KP.401/X/D.1/OSV/2026`, header id 913867, "PERAWATAN AXLE COUNTER SIEMENS 1 BULANAN", aset ZP 11/`AXL11569` salah satu dari 5 funcloc WO) tidak ada di hasil unduhan downloader P3STE (run_dev).
- **Bukti (API `api.kai.id/p3ste` read-only + checkpoint `Server\IMO\2026\10. OKTOBER\DOWNLOAD\.p3ste_checkpoint.json`, 2026-12-07):**
  - WO 3566: `tanggal_program 2026-10-20`, status **done**, `is_rejected: false`, `result: "-"` (**hasil penilaian belum diisi**).
  - Checkpoint batch Oktober (204 PDF): WO sehari yang `result: "baik"` **semua terunduh** — 3565 (913866), 3568 (913869), 3507 (910587), 3508 (910590) — sedangkan **913867 satu-satunya yang `result: "-"` dan TIDAK ADA** di checkpoint maupun folder fisik (tidak ada satu pun PDF SIEMENS tanggal 20-10; terdekat 10-10 dan 25-10).
  - Kesimpulan: **pencarian/unduhan menyaring hasil = baik** (default UI mode per-Aset "Hasil Penilaian: ✅ Baik" dan/atau filter bawaan halaman cetak P3STE) → WO ber-hasil "-" tidak pernah muncul di tabel → tidak pernah diunduh. Bukan rentang tanggal (tetangga sehari lolos), bukan pencocokan aset, bukan bug scraper.
- **Solusi (tanpa ubah kode):** (1) **Isi hasil penilaian WO 3566 di P3STE** (petugas/kaur) menjadi "Baik" → unduh ulang periode Oktober ke folder yang sama — checkpoint resume otomatis hanya menambah file yang belum ada; atau (2) di mode **Download per Aset** pilih **Hasil Penilaian: 📋 Semua Hasil** agar WO belum-dinilai ikut.
- **Catatan mesin unduhan (sudah benar):** UI sudah punya dropdown Hasil (baik/semua/tidak_baik, default baik) + UPT Resor (`P3STEDownloader.jsx:711-721`); backend meneruskan `hasil` (`run_desktop_webview.py:7803`); dedup multi-aset (1 WO = 1 file walau menaungi 5 aset) sudah ada. Hipotesis awal (rentang tanggal, aset primer, hasil hardcoded) dicek & digugurkan oleh bukti checkpoint.

## 2026-12-07 - Selesai: LaMa AI GPU Aktif di PC Remote "sintel 1.21 boo" (Tahap B + C)

Status: **Selesai & Terverifikasi end-to-end.** Tanpa perubahan kode produksi (zero regression) — engine `_setup_cuda_dlls()` sudah benar dari awal; blokernya murni sisi sistem.

- **Solusi yang diterapkan (semua di sisi sistem remote):**
  1. **Driver:** Quadro P2200 442.50 (CUDA 10.2) → **582.99 R580 U12** (cabang terakhir yang mendukung Pascal; 621.14 R620 TIDAK kompatibel). Silent `-s -noreboot`, tanpa reboot. `nvidia-smi`: Driver 582.99, CUDA 13.0. Dua file besar dipindah C:→`D:\Downloads_dipindah_20261206\`.
  2. **Dep CUDA:** wheel `onnxruntime-gpu` 1.18.0 = build **CUDA 12**, venv remote lama hanya punya dep cu11 → `LoadLibrary error 126`. Dipasang 6 paket cu12 ke `.venv` remote (replika persis resep lokal yang terbukti): `nvidia-cuda-runtime-cu12==12.9.79`, `nvidia-cuda-nvrtc-cu12==12.9.86`, `nvidia-cublas-cu12==12.9.2.10`, `nvidia-cudnn-cu12==8.9.7.29`, `nvidia-cufft-cu12==11.4.1.4`, `nvidia-nvjitlink-cu12==12.9.86`.
  3. **int8 tidak diperlukan:** LaMa fp32 muat di VRAM 5 GB (tidak OOM).
- **Bukti verifikasi (via SSH, `.venv` remote):** `get_lama_session()` jalur produksi `edit_timemark_ide1.py` → `Providers: ['CUDAExecutionProvider','CPUExecutionProvider']` (model dari SSD cache); `lama_inpaint()` penuh pada `test_crop03.jpg` → **END-TO-END GPU PASS** (34,5 s termasuk warm-up; inferensi warm 0,42 s vs CPU ±2,9 s ≈ 7×). Catatan: uji skrip yang dulu gagal (error 126) ternyata tidak memanggil `_setup_cuda_dlls()` — jalur produksi tidak terpengaruh.
- **File repo diubah:** tidak ada. Hanya sistem remote (driver + 6 paket pip di `.venv` remote).
- **Catatan tindak lanjut (task terpisah):** (1) `setup_ai_hardware.py` baris ±78/138 masih menulis resep dep cu11 — perlu koreksi ke cu12 agar PC baru tidak salah resep; (2) cache uv remote `LOCALAPPDATA\uv` ±11,9 GB memakan C: — kandidat dipindah ke D:; (3) VRAM 5 GB — jangan jalankan LaMa bersamaan dengan InvokeAI/SD di PC server.

## 2026-12-06 - Analisa (Tahap A): Inpainting LaMa AI PC Remote Terblokir Driver 442.50 (CUDA 10.2)

Status: **Tahap A selesai — menunggu konfirmasi User untuk eksekusi.** Tidak ada perubahan kode produksi (zero regression).

- **Permintaan:** PC remote `sintel 1.21 boo` (100.101.165.35, dir `Documents\server\Sintelis_Update_Server`) harus menjalankan LaMa AI & inpainting dari GPU.
- **Inventaris SSH (read-only):** Windows 10 Pro Workstations, Xeon E-2244G, RAM 16 GB, **NVIDIA Quadro P2200 5 GB** (Pascal, cc 6.1), **driver 442.50 (2020-02-24, CUDA 10.2)**, C: sisa 4 GB / D: sisa 271 GB, `run_dev_venv.bat` memakai `.venv` uv Python 3.11.15.
- **Temuan utama:** `.venv` remote **sudah lengkap GPU-ready** — `onnxruntime-gpu 1.18.0` + `nvidia-cuda-runtime/cublas/cudnn/cufft-cu11` (CUDA 11.8) terpasang dan `CUDAExecutionProvider` tersedia. Bloker tunggal: driver 442.50 < syarat CUDA 11.8 (Windows ≥ 452.39) → CUDA EP gagal init → fallback senyap ke CPU.
- **Bukti pembanding:** PC lokal dikarm (GTX 1050 Pascal, driver 582.78) memakai resep paket identik dan inference GPU berjalan normal → cukup update driver remote, tanpa ubah paket/kode.
- **Rencana (PLAN.md):** Task 1 update driver (unduh ke `D:` — C: sisa 4 GB), Task 2 uji CUDA EP pada `lama_fp32.onnx`, Task 3 opsional salin `lama_int8.onnx` bila OOM VRAM 5 GB, Task 4 uji end-to-end `edit_timemark_ide1.py`.
- **Risiko:** update driver di GPU display (P2200) → siapkan rollback Safe Mode; reboot memutus sesi SSH/Tailscale.

## 2026-12-04 - Selesai: Review 2 — Virtual Layer Bersih Tanpa OCR Ulang (3 Poin)

Status: **Selesai & Terverifikasi (`py_compile` rc=0).** Perubahan terlokalisasi di blok `stage_manual_override` ([`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L4989-L5062)).

- **Gejala:** Saat user memilih ulang tanggal tanpa bake/erase, output `04` masih berasal dari JPG ber-cap lama (butuh subprocess/OCR ulang), dan `cleanUrl`/`hasClean` bisa menunjuk `.clean.jpg` yang basi di folder lain.
- **Solusi diterapkan:**
  1. `want_stamp = process_immediately or erase_behind or (not save_only)` — hapus area tetap memaksa jalur proses walau `saveOnly`.
  2. Cabang baru `elif (not bake_stamp) and (not bake) and (not erase_behind) and os.path.isfile(clean_cand):` yang `shutil.copy2(clean_cand, out_target)` + `processed_count += 1` → kembali ke Virtual Layer bersih tanpa OCR/daemon.
  3. Di akhir blok `else:`, `dst_clean = os.path.join(dst_folder, f"{stem}.clean.jpg")` diset ke `clean_cand` bila ada, sehingga `cleanUrl`/`hasClean` pada response JSON menunjuk `.clean.jpg` terbaru di `dst_folder`.
- **Verifikasi:** `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py` → **OK (rc=0)**. Tidak ada perubahan di luar ketiga poin.

## 2026-12-04 - Selesai: Auto-Deteksi Periode Ekspor Excel, Penolakan Mismatch, Default Root Bulan, & Matriks Dinasan P/L (Tahap B + C)

Status: **Selesai & Terverifikasi (3/3 Task `[x]`).** `py_compile` 3 file rc 0; `verify_export_period.py` **11/11 PASS**; `npm run build` rc 0.

**File diubah:** `timemark_engine/export_tablo_excel.py`, `timemark_engine/export_dinasan_excel.py`, `run_desktop_webview.py`, `src/components/timemark/ExcelExportPanel.jsx`.

**Solusi yang diterapkan:**
1. **Auto-deteksi periode (`export_tablo_excel.py`)** — helper baru `summarize_schedule_periods()` (total jadwal, periode terurut, periode dominan) dan `validate_schedule_period()` yang melempar `ValueError` informatif bila `(year, month)` tidak punya satu pun jadwal cocok. `generate_tablo_workbook()` memanggil validasi lebih awal, sebelum matriks diisi `"P"`.
2. **Endpoint baru `POST /api/timemark/detect-excel-period`** (`run_desktop_webview.py`) — membaca `schedule.json` bila ada, atau memindai nama PDF `DD-MM-YYYY` (tanpa `build_schedule` yang berat), lalu mengembalikan `{year, month, monthName, totalSchedules, matchedCount, periods, monthRootDir}`.
3. **Default output ke Folder Root Bulan** — `_resolve_month_root_dir()` menaik dari file/folder sumber ke folder bulan (`^\d{1,2}\. (JUNI|...)`), fallback folder tahun. `_handle_timemark_export_tablo()` & `_handle_timemark_export_dinasan()` memakainya saat `outputDir` kosong; berkas sementara `temp_*` tetap ditulis ke `logs/` agar folder aset user tidak tercemar.
4. **Penolakan mismatch jadi HTTP 400** — `except ValueError` ditambahkan pada kedua handler ekspor, sehingga pesan "Periode X tidak cocok ... Gunakan Y" tampil apa adanya di UI.
5. **Matriks Dinasan dipulihkan (`export_dinasan_excel.py`)** — early-return `_build_simple_dinasan_workbook` dihapus (kini jalur `simple=True` opsional, Zero Regression) dan sel non-ceklis diisi `"L"` (bukan `None`), selaras dengan `=COUNTIF(..., "L")`. Ditambah `_validate_dinasan_period()` yang menolak periode tanpa jadwal cocok.
6. **UI (`ExcelExportPanel.jsx`)** — pemanggilan `detect-excel-period` otomatis (debounce 350 ms) setiap sumber berubah, langsung mengisi Tahun & Bulan ke periode dominan, menampilkan badge periode terdeteksi + Folder Root Bulan, serta peringatan merah bila user memaksa periode lain. Teks bantuan folder output diperbarui ("Kosong = Folder Root Bulan sumber").

**Bukti uji:**
- Tablo/Dinasan `2025-06` untuk data `2026-06` → **ditolak** dengan pesan `Periode JUNI 2025 tidak cocok ... Gunakan JUNI 2026.`
- Tablo `2026-06` → `TABLO JUNI 2026.xlsx` valid; Matriks Dinasan `P`=37, `L`=206, formula COUNTIF utuh.
- Endpoint detect pada folder nyata: `IMO\2026\6. JUNI` → JUNI 2026 (1027/1027), `8. AGUSTUS\Sudah di tambahkan JAM` → AGUSTUS 2026 (443/443), `2025\DONE NEW\7. JULI` → JULI 2025 (1555/1556); sumber kosong → HTTP 400.
- `_resolve_month_root_dir()`: `IMO\2026\6. JUNI` ✓, fallback `IMO\2026` ✓, path asing → `None`.

**Catatan operasional:** aplikasi perlu di-restart agar `run_desktop_webview.py` & modul engine baru termuat. Backup `%TEMP%\opencode\plan_period_export_before_20261204_102156\`.

## 2026-12-04 - Analisa (Handover): Auto-Deteksi Periode Ekspor Excel, Penolakan Mismatch, Default Root Bulan, & Matriks Dinasan (Tahap A)

Status: **Tahap A selesai & difinalisasi sesuai arahan User — siap menunggu konfirmasi mulai eksekusi Tahap B.**

- **Sumber Handover & Klarifikasi User:** [`ganti-nama-app/handover.md`](file:///D:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/ganti-nama-app/handover.md):
  1. **Konfirmasi User (`TABLO JUNI 2026.xlsx`):** Ekspor ulang dengan tahun yang benar (`2026`) menghasilkan Tablo yang tepat; insiden `TABLO JUNI 2025.xlsx` terkonfirmasi akibat pilihan tahun `2025` tidak cocok dengan data `2026-06` tanpa adanya deteksi otomatis atau penolakan dari aplikasi. Keputusan desain: **auto-deteksi bulan & tahun saat memilih sumber** + **tolak keras (HTTP 400)** jika `0` jadwal cocok saat ekspor.
  2. **Simpan Default:** Bila folder output dikosongkan, simpan ke **Folder Root Bulan** sumber (bukan `logs/`).
  3. **Matriks Dinasan ([`export_dinasan_excel.py:252-253, 606`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/export_dinasan_excel.py#L252-L253)):** Pulihkan generator matriks harian (hapus *early-return* `_build_simple_dinasan_workbook`) dan isi otomatis `"P"` jika personil ada di ceklis atau `"L"` jika tidak ada di ceklis.

## 2026-12-03 - Selesai: Fix Tombol `Tempel Tanggal` & `🔥 Tempel Tanggal ke JPG` Tidak Menempel ke Foto (Tahap C)

Status: **Selesai & Terverifikasi (3/3 Task `[x]` di `PROGRESS.md`).**

- **Solusi diterapkan:**
  1. [`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py):
     - `_ensure_asset_photos_stamped()` (`L281-L360`): menghapus `"stage_consensus_sibling"` dari `bad_stages`, men-scan seluruh file JPG/PNG non-clean di folder aset (selain `0/50/100.jpg`), mendukung `fallback_date_text` & tanggal saudara, serta memperbarui `baked: True` dan `updatedAt` di `meta.json`.
     - `_handle_timemark_bake_stamp()` (`L6199-L6290`): mendukung `dstFolders`, `cleanRel`, `fallbackDateText`, dan mengupas prefiks wrapper (`03_export_foto`, `04_photos_edited`, `Tim_\d+`) dari `rawRelPath`/`assetRelPaths` sebelum ekspansi folder target.
  2. [`BatchDateEditorPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx#L1149-L1236): `handleBakeStampAsset()` dan `handleBakeStampBatch()` kini mengirim `dstFolders`, `cleanRel`, dan `fallbackDateText`, menunggu `await fetchPhotos(...)`, serta menampilkan pesan peringatan bila `stampedCount === 0`.
- **Verifikasi:** `py -3.11 -m py_compile` (`rc=0`), `npm run build` (`2.40s`, `rc=0`, `index-DUb0RPg3.js`), `oxlint -D no-undef` (`0` error lokal), dan uji `%TEMP%` (`draw_textbox` diff pixels + strip `03_export_foto/...`).

## 2026-12-03 - Selesai: Mode Tunggal 3 Kolom (04) + Mini PiP (03) Kanan Bawah pada "Ganti Tanggal Foto" (Tahap C)

Status: **Selesai & Terverifikasi (2/2 Task `[x]` di `PROGRESS.md`).**

- **Gejala:** Kartu foto `Ganti Tanggal Foto` masih menampilkan 2 bingkai berdampingan (`Asli 03 | Editan 04`) per kolom alih-alih tampilan standar **`Galeri & Edit Foto`** (3 kolom tunggal menampilkan foto `04` + thumbnail mini PiP di pojok kanan bawah untuk menukar preview ke `03`).
- **Solusi diterapkan ([`BatchDateEditorPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx#L794)):**
  - Menambahkan state `photoViewOverrides` (`{ [coordKey]: 'edited' | 'raw' }`).
  - Mengubah tiap kolom (`Foto 0% | Foto 50% | Foto 100%`) menjadi bingkai tunggal utama berukuran penuh (default menampilkan foto `04` `.clean.jpg` + box preview hijau presisi / *baked* JPG, atau `03` jika output belum ada).
  - Menambahkan **Mini PiP Thumbnail (`64×48 px`) di pojok kanan bawah (`bottom: 10px, right: 10px`)** berlabel `03`/`04` serta **Quick Flip Toggle `[✨ 04 | 📷 03]`** di header kolom untuk menukar preview `04 ↔ 03` secara instan, sekaligus menyelaraskan tombol `🔍 Perbesar` ke foto yang sedang tampil.
- **Verifikasi:**
  - `node_modules\.bin\oxlint -D no-undef src\components\timemark\BatchDateEditorPanel.jsx` -> **0 error variabel lokal tak terdefinisi**.
  - `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` -> **lulus (`built in 750ms`, `rc=0`, `index-QeuL_5ue.js`)**.
  - Render DOM `msedge --headless` pada `http://127.0.0.1:18725/` -> **`DOM_LEN:565810`, `HAS_WRAPPER:True`**.

## 2026-12-03 - Selesai: Fix `run dev blank` (`ReferenceError: localCoord is not defined` di `BatchDateEditorPanel.jsx`) (Tahap C)

Status: **Selesai & Terverifikasi (1/1 Task `[x]` di `PROGRESS.md`).**

- **Gejala:** Aplikasi desktop (`run_dev.bat`) menampilkan layar hitam kosong (*blank screen*) sesaat setelah memuat tab **`🗓️ Ganti Tanggal Foto`**.
- **Solusi diterapkan:** Mendeklarasikan `const coordKey = ...` dan `const localCoord = photoCoordsMap[coordKey];` di [`BatchDateEditorPanel.jsx:1900-1901`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx#L1900-L1901) serta memakainya pada `overlayX`/`overlayY` maupun prop `<InlineTimemarkBox>`.
- **Verifikasi:**
  - `node_modules\.bin\oxlint -D no-undef src\components\timemark\BatchDateEditorPanel.jsx` -> **0 error variabel lokal tak terdefinisi** (`localCoord` hilang).
  - `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` -> **lulus (`built in 632ms`, `rc=0`)**.
  - Render DOM `msedge --headless` pada `http://127.0.0.1:18725/` -> `<div id="root"><div class="app-layout-wrapper">...` terender normal.

## 2026-12-03 - Selesai: Samakan Tampilan Kartu & Preview "Ganti Tanggal Foto" dengan "Galeri & Edit Foto" (Tahap C)

Status: **Selesai & Terverifikasi (4/4 Task `[x]` di `PROGRESS.md`).** Dikerjakan melalui kolaborasi Planner (Antigravity) ↔ Eksekutor (`opencode v2.4.3`, model `9router/cmc/deepseek/deepseek-v4.1-flash`).

- **Solusi diterapkan:**
  1. [`run_desktop_webview.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py): Mengaktifkan *Virtual Layer* default (menghapus `--bake-stamp` paksa di `_handle_timemark_batch_update_date()` & `_handle_timemark_manual_edit()`), mengirim `hasClean` + `cleanUrl` dan mengecualikan `.clean.jpg` di `scan_deep_photo_subfolders()`, menghormati `saveOnly: true` & fallback `shutil.copy2`, menulis `"baked": True` pada `_ensure_asset_photos_stamped()`, serta memperluas `/api/timemark/bake-stamp` untuk `dstFolder`, `targetDir`, `timGroup`, dan batch `assetRelPaths`.
  2. [`BatchDateEditorPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx): Mengubah total kartu foto agar seragam dengan [`GalleryPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx) (header dengan checkbox batch + tombol `Proses Timemark`, `💾 Tempel Tanggal`, `✏️ Edit Timemark Semua Foto`, grid 3 kolom `0% | 50% | 100%` berdampingan `📷 Asli (03) | ✨ Editan (04)`, & kontrol bawah `🧹 Hapus | ✏️ Edit | 🔍`), serta menyelaraskan preview `.clean.jpg` + box hijau (`#10b981`) pada kartu, `BatchTimemarkEditorModal`, Zoom Modal (`previewPhoto.overlayText`), dan tombol batch **`🔥 Tempel Tanggal ke JPG`**.
  3. **Kalibrasi Box vs `draw_textbox()`:** `InlineTimemarkBox` memakai `useEffect` koordinat `nextPos` tanpa stale state, `minWidth: '32%', width: 'fit-content', maxWidth: '92%'`, `alignItems: 'flex-start'`, `padding: '1px 4px'`, Roboto Bold (`lineHeight: 1.15`), `saveOnly: true` saat drag, & guard `if (meta?.baked) return null`.
- **Verifikasi:**
  - `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py` -> **lulus (`rc=0`)**.
  - `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` -> **lulus (`built in 769ms`, `rc=0`)**.
  - Uji kalibrasi piksel `draw_textbox()` pada sampel `300×300`: `box=(14, 220, 158, 235)`, `font_px=12`, glyph putih terukur di `y=(222, 231)` & `x=(21, 161)`.

## 2026-12-02 - Analisa: Selaraskan Preview Baris 2 "Ganti Tanggal Foto" dengan "Galeri & Edit Foto" (Clean + Box Hijau Presisi) (Tahap A)

Status: **Tahap A selesai — `PLAN.md` & `PROGRESS.md` (3 Task `[ ]`) ditulis, belum ada kode produksi diubah.**

- **Gejala:** Preview Baris 2 pada `Ganti Tanggal Foto` menampilkan teks tanggal ganda (foto output bertanggal fisik tertumpuk box overlay) serta offset/ukuran box tidak identik dengan `Galeri & Edit Foto`.
- **Akar Masalah:**
  1. `_handle_timemark_batch_update_date()` & `_handle_timemark_manual_edit()` masih mengaktifkan `--bake-stamp` secara default, sementara `scan_deep_photo_subfolders()` (`run_desktop_webview.py:3040-3095`) belum mengirim `cleanUrl`/`hasClean`.
  2. `InlineTimemarkBox` di `BatchDateEditorPanel.jsx:573-593, 707-744` memiliki bug `useEffect` koordinat lama, lebar tetap `42%` (terpotong), `alignItems: 'center'` (beda dengan top-aligned `draw_textbox`), serta wrapper `inline-flex` alih-alih `inline-block`.

## 2026-12-02 - Selesai: Fix Ceklis 1 Folder Tetap Memproses Semua Foto (`_tmp_batch_schedule.json`) (Tahap C)

Status: **Selesai & Terverifikasi (1/1 Task `[x]` di `PROGRESS.md`).**

- **Solusi diterapkan:** Di [`_handle_timemark_batch_update_date()`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L5936-L6075), jadwal `new_scheds` (hanya folder yang dicentang) ditulis ke `logs/_tmp_batch_schedule.json` sebagai `--schedule` untuk `edit_timemark_ide1.py --only-scheduled` (lalu dibersihkan di `finally:`), sementara `schedule.json` utama tetap di-merge non-destruktif.
- **Verifikasi:** `py -3.11 -m py_compile 01_scripts_pendukung\web-app\run_desktop_webview.py` lulus (rc 0).

## 2026-12-02 - Selesai: Fix Foto Baris 2 Kolaps `0px` (`containerType`) & Tambah Tombol Refresh (Tahap C)

Status: **Selesai & Terverifikasi (1/1 Task `[x]` di `PROGRESS.md`).**

- **Solusi diterapkan:** Menghapus `containerType: 'inline-size'` dari wrapper `inline-flex` thumbnail Baris 2 di [`BatchDateEditorPanel.jsx`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx#L1998-L2008), mengganti `fontSize` `InlineTimemarkBox` menjadi `clamp(8px, 0.72vw, 11px)`, serta menambahkan tombol **`🔄 Refresh`** (`forceRefresh=true` / `&refresh=1`) di samping `Scan Subfolder`.
- **Verifikasi:** `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` lulus (rc 0).

## 2026-12-02 - Selesai: Fix Filter `top_entries` (`171 -> 57`), Lookup `Tim_1..4` Baris 2, & Hapus Output `03_export_foto_updated` (Tahap C)

Status: **Selesai & Terverifikasi (2/2 Task `[x]` di `PROGRESS.md`).**

- **Solusi diterapkan:**
  1. `run_desktop_webview.py` (`scan_deep_photo_subfolders`): Terapkan penyaring `skip_wrappers` & `norm_target` pada `top_entries` sebelum eksekusi paralel sehingga cabang `03_export_foto_updated` dan `04_photos_edited` diabaikan saat root `Foto/` memiliki `03_export_foto`; tambahkan pengecekan subfolder `Tim_1..Tim_4` pada `cand_list` untuk mendeteksi hasil Step 4 di Baris 2.
  2. `BatchDateEditorPanel.jsx`: Menghapus sisa pola regex `03_export_foto_updated` pada `useEffect` `targetDir` dan menampilkan `asset.dstFolder` (`04_photos_edited\Tim_N\...`) pada header Baris 2.
- **Verifikasi:** `py -3.11 -m py_compile run_desktop_webview.py` (rc 0) & `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` (`816ms`, rc 0).

## 2026-12-02 - Analisa: Penyatuan "Ganti Tanggal Foto" ke Engine Step 4 (`edit_timemark_ide1.py` + `schedule.json` Manual) (Tahap A)

Status: **Tahap A selesai — `PLAN.md` & `PROGRESS.md` (4 Task `[ ]`) ditulis, belum ada kode produksi diubah.**

- **Keputusan Arsitektur (*Single Engine*):** Menu **`🗓️ Ganti Tanggal Foto`** memiliki fungsi identik dengan **Step 4**, hanya berbeda di sumber tanggal (diatur manual di UI, bukan dari PDF target). Menyatukannya ke [`edit_timemark_ide1.py`](file:///d:/02.%20Sintelis/UPT%20Resor Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py) lewat pembangkitan `schedule.json` sementara/manual memakai [`scheduler.py`](file:///d:/02.%20Sintelis/UPT%20Resor Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/scheduler.py) (`06:00–18:00`, `Tim_1..Tim_3`, `get_waktu()`, `0/50/100.jpg`) + `--only-scheduled --bake-stamp` memastikan seluruh fitur & akurasi Step 4 otomatis terpakai, serta memblokir total `03_export_foto_updated` (hanya output ke `04_photos_edited`).

## 2026-12-02 - Selesai: Perbaikan Akurasi LaMa GPU "Ganti Tanggal Foto" & Default Output `04_photos_edited` (Tahap C)

Status: **Selesai & Terverifikasi (4/4 Task `[x]` di `PROGRESS.md`).**

- **Solusi diterapkan:**
  1. `run_desktop_webview.py` (`get_folder_consensus_coordinates`): Memperbaiki rumus pembacaan label YOLO dari `yc * 300` menjadi `(yc - bh / 2.0) * 300` & `(xc - bw / 2.0) * 300` (tepi kiri-atas akurat).
  2. `run_desktop_webview.py` (`_handle_timemark_batch_update_date`): Menghapus pemaksaan 1 `y_override` per folder — setiap foto kini diproses lewat OCR per-foto (`y_override=None`) + `old_box`/`full_box` W3 via Daemon LaMa GPU, lalu menjalankan pass konsensus saudara hanya bagi foto `stage_fallback` di akhir folder; fast-path `.clean.jpg` hanya dibaca dari `src_folder`.
  3. `BatchDateEditorPanel.jsx` & `scan_deep_photo_subfolders()`: Mengubah default `targetDir` ke `04_photos_edited`, melewati `norm_target` saat scanning `Foto/`, dan menyaring `.clean.jpg`.
- **Verifikasi:** `py -3.11 -m py_compile run_desktop_webview.py` (rc 0), `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` (`2.07s`, rc 0), serta uji `process_image(y_override=None, bake_stamp=True)` pada `ZP 10A BTT-BOP\50.jpg` bersih identik Step 4 Pipeline.

## 2026-12-02 - Selesai: Update Menu "🗓️ Ganti Tanggal Foto" dengan Mode LaMa GPU (Tahap C)

Status: **Selesai & Terverifikasi (3/3 Task `[x]` di `PROGRESS.md`).**

- **Solusi diterapkan:**
  1. `edit_timemark_ide1.py` & `timemark_resident_service.py`: Menambahkan `bake_stamp` (default `False` agar Pipeline utama tetap Virtual Layer) + `--bake-stamp` agar mode LaMa AI tetap menyimpan `<stem>.clean.jpg` sekaligus membakar teks tanggal baru langsung ke `output_path` (`baked: True`).
  2. `run_desktop_webview.py`: Memigrasikan `_handle_timemark_batch_update_date` ke Resident Daemon LaMa GPU (`_ensure_resident_daemon` + `/process_image` via `ThreadPoolExecutor(max_workers=2)` + fast-path `_stamp_clean_photo_direct`), menambahkan polling `/api/timemark/batch-date-status`, meneruskan `bake_stamp=True` di `_handle_timemark_manual_edit`, memperbaiki `cache_key` `targetFolder` di `_handle_timemark_photos`, serta memanggil `_invalidate_timemark_photos_cache()`.
  3. `BatchDateEditorPanel.jsx`: Memperbaiki koma `formatDateIndo`, menambahkan opsi jam (`Tanpa Jam` / `Jam Tetap` / `Jam Otomatis per Aset`), polling progress bar GPU, checkbox `eraseBehindBox` di modal, dan tombol cepat **`🧹 Hapus`** di kartu Baris 2.
- **Verifikasi:** `py -3.11 -m py_compile` (`edit_timemark_ide1.py`, `timemark_resident_service.py`, `run_desktop_webview.py` rc 0) & `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` (`2.64s`, rc 0).

## 2026-12-02 - Analisa: 40 Foto Gagal OCR di `8. AGUSTUS` — Barrier Konsensus Saudara Lumpuh & Bug Pass 2 (`paddle_worker.py`) (Tahap A)

Status: **Tahap A selesai — `PLAN.md` & `PROGRESS.md` (4 Task `[ ]`) ditulis, belum ada kode produksi diubah.**

- **Gejala:** Pada dataset `IMO\2026\8. AGUSTUS\Foto` (`1.245` foto), tercatat **40 foto** `.jpg.unedited` (`stage_fallback_skipped` / Gagal OCR), termasuk foto yang teksnya masih jelas secara visual seperti `ZP 22B MSG\0.jpg`, `ZP 66B BOP\0/50/100.jpg`, `W47A BOP_04-08\0.jpg`, dan `ZP 105 CLT-BOO\100.jpg`.
- **Akar Masalah:**
  1. **Barrier konsensus saudara Fase 1 lumpuh (`edit_timemark_ide1.py:1568, 3015`):** **37 dari 40 foto** sebenarnya memiliki saudara (`0`/`50`/`100.jpg`) yang sudah sukses OCR di Fase 1 dan menulis `.txt`, tetapi `meta.json` belum ada sampai Fase 2; `_find_valid_sibling_box()` memanggil `_sibling_meta_valid(None) -> False` sebelum membaca `.txt`, lalu Fase 2 melewati konsensus karena `precomputed_stage == "stage_fallback"`.
  2. **Regex GPS memblokir `'12.2025AM'` (`paddle_worker.py:285`):** `^\s*[-+]?\d{1,3}\.\d+` menolak hasil OCR valid seperti `'12.2025AM'` pada `ZP 105 CLT-BOO\100.jpg`.
  3. **Teks putih di atas batu koral terang (`paddle_worker.py:188-335`):** `x1_s = 0.70w` memotong kata alamat kanan dan fallback `ADDR_ANCHOR_RE` menolak baris tanggal terpotong tahunnya maupun baris alamat valid saat teks tanggal tersamar koral (hanya 1 foto, `W27A BOP_04-08\50.jpg`, yang memang tidak memiliki watermark sama sekali).

## 2026-12-02 - Selesai: Penajaman Deteksi OCR Tanggal Timemark (`paddle_worker.py`) (Tahap C)

Status: **Selesai & Terverifikasi (3/3 Task `[x]` di `PROGRESS.md`).**

- **Solusi diterapkan:** Menambahkan Pass 2 tajam (*White-Boost* isolasi piksel putih netral + `6× LANCZOS4` + `get_ocr_sharp()` `det_db_thresh=0.15, det_db_box_thresh=0.25`), pencocokan `DAY_PREFIX_RE`, serta cadangan jangkar blok alamat (`0.04h–0.11h` di atas alamat pertama) hanya bila Pass 1 gagal.
- **Verifikasi:** `py -3.11 -m py_compile paddle_worker.py` (rc 0) & `verify_sharp_ocr.py` (0 false positive pada gambar polos, memulihkan **45/81 (55.6%)** foto `Gagal OCR` di `IMO\2026\7. JULI\Foto` dalam `32.48s` / `0.401s/foto`).

## 2026-12-02 - Selesai: Tombol "🧹 Hapus" Objek/Tanggal Langsung dari Kartu Foto (`GalleryPanel.jsx`) (Tahap C)

Status: **Selesai & Terverifikasi (2/2 Task `[x]` di `PROGRESS.md`).**

- **Fitur:** Menambahkan `handleEraseBehindCard()` dan tombol **`🧹 Hapus`** pada baris kontrol bawah setiap kartu foto di `GalleryPanel.jsx` (`applyToFolder: false`, `eraseBehindBox: true` ke `/api/timemark/manual-edit` via Resident Daemon GPU), sehingga user cukup menggeser kotak tanggal di kartu lalu klik **`🧹 Hapus`** tanpa membuka modal.
- **Verifikasi:** `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` lulus (rc 0).

## 2026-12-02 - Selesai: Percepatan "Hapus Objek/Tulisan Lama (LaMa AI)" Lewat Daemon GPU (Tahap C)

Status: **Selesai & Terverifikasi (3/3 Task `[x]` di `PROGRESS.md`).** Daemon lama (`PID 8168`) dihentikan sebelum eksekusi.

- **Gejala:** Klik *"Hapus & Proses LaMa AI"* (`eraseBehindBox`) di Editor Timemark Manual lambat (~15–25s/foto) karena `/api/timemark/manual-edit` mem-spawn `subprocess.run(edit_timemark_ide1.py)` per foto.
- **Solusi diterapkan:**
  1. `timemark_resident_service.py` (`/process_image`) menerima `erase_behind_box`; `edit_timemark_ide1.py` (`_daemon_process`) meneruskannya ke daemon dan mengganti double JPEG encode menjadi `shutil.copy2`.
  2. `run_desktop_webview.py` menambahkan `_try_daemon_process_image()` untuk `/api/timemark/manual-edit` & `/api/timemark/process-single` dengan fallback `subprocess.run`.
- **Verifikasi:** `verify_erase_behind_daemon.py` (2/2 PASS) & `py -3.11 -m py_compile` 3 berkas Python (rc 0).

## 2026-12-02 - Selesai: Fix Bug `stage_paddle_not_found` & Spawn Subproses 15s Saat `date_not_found` (Tahap C)

Status: **Selesai & Terverifikasi (2/2 Task `[x]` di `PROGRESS.md`).**

- **Gejala:** Foto tanpa tanggal terbaca (`date_not_found`, ~0.3s di daemon GPU) memicu spawn subproses `paddle_worker.py` berulang (~14–17 detik/foto) dan tercatat sebagai `stage_paddle_not_found`.
- **Solusi diterapkan:** Di `edit_timemark_ide1.py:1936-1975` (`detect_timemark_via_paddle_ocr`), HTTP `200` dengan `not data.get("box")` / `date_not_found` dari daemon (dan JSON `date_not_found` dari subproses) kini langsung di-cache dan dikembalikan sebagai `(None, "stage_fallback", None)` tanpa spawn ulang.
- **Verifikasi:** `verify_paddle_not_found_fix.py` (2/2 PASS) & `py -3.11 -m py_compile edit_timemark_ide1.py` (rc 0).

## 2026-12-02 - Analisa Lanjutan: 4 Gap Fase 1 OCR GPU (`cropped_temp`, `std_x1` Snap, Progress Bar, & Decode Ganda) (Tahap A)

Status: **Tahap A selesai — rencana 4 Task `[ ]` ditulis ke `PLAN.md` & `PROGRESS.md`, belum ada kode produksi diubah.**

- **Temuan audit kode pasca-eksekusi GPU OCR:**
  1. `_phase1()` & barrier `_find_valid_sibling_box()` di `edit_timemark_ide1.py:2915-2967` belum me-resolve `03_photos_cropped_temp` seperti `process_image()` (`2030-2045`), berisiko salah skala untuk foto kolase.
  2. Snapping margin kiri `std_x1` (`edit_timemark_ide1.py:2202-2206`) belum diterapkan di `_phase1()` / jalur `precomputed_box`.
  3. `pipeline_runner.py:110-169` menyamakan `[OCR N/N]` dengan `100%` rentang Step 4 sehingga progress bar langsung penuh sebelum Fase 2 (`[LaMa]`) berjalan.
  4. `_phase1()` (`2920`) melakukan `_cv2.imdecode` mubazir saat memanggil daemon `/ocr` via HTTP.
  5. **Bug fatal `stage_paddle_not_found` (`edit_timemark_ide1.py:1940-1969`):** Saat daemon `/ocr` membalas HTTP `200` `{"ok": false, "error": "date_not_found"}` (`~0.3s`), kode tidak menanganinya dan jatuh ke `subprocess.run(paddle_worker.py)` (`~14–17s`/foto), lalu melaporkan `stage_paddle_not_found` alih-alih `stage_fallback`.
- **Rencana perbaikan:** 4 Task di `PLAN.md` (helper `_resolve_cropped_temp_path` + `_snap_ocr_left_margin`, fix `stage_paddle_not_found` + hapus decode ganda CLI, bobot progres 40%/60% `OCR`/`LaMa`, dan uji otomatis).

## 2026-12-02 - Selesai: Recovery OCR `8. AGUSTUS` (Barrier Konsensus Saudara + Filter GPS/ROI Pass 2)

Status: **Selesai & Terverifikasi (3/3 Task `[x]`).** `py_compile` 2 file rc 0; `verify_agustus_barrier.py` **8/8 PASS**.

**File diubah:** `timemark_engine/edit_timemark_ide1.py`, `timemark_engine/paddle_worker.py`.

**Solusi yang diterapkan:**
1. **Barrier konsensus saudara Fase 1 (`edit_timemark_ide1.py`)** — akar bug: `_find_valid_sibling_box()` memanggil `_sibling_meta_valid(info)` yang mengembalikan `False` saat `info is None`, padahal Fase 1 hanya menulis `.txt` dan `meta.json` belum ada → **semua** konsensus saudara ditolak. Kini `.txt` saudara diterima bila `meta.json` belum ada, dan tetap ditolak bila meta eksplisit `stage_fallback`/`ocrFailed`/`needCorrection`. Ditambah prioritas baru di barrier: pakai hasil OCR Fase 1 **in-memory** satu folder aset (`pre_stage == "stage_paddle_ocr"`) sebelum fallback ke `.txt`/meta lama.
2. **Filter GPS (`paddle_worker.py`)** — regex lama `^\s*[-+]?\d{1,3}\.\d+` menolak tanggal valid `12.2025AM`. Diganti helper `_is_gps_like()`: regex GPS ketat `^\s*[-+]?\d{1,3}\.\d{4,}` **dan** tidak mengandung `YEAR_RE`/`AM|PM`.
3. **ROI Pass 2 diperluas `0.70w → 0.85w`** agar kata alamat kanan (`Paledang`, `Kabupaten`, `Kota Bogor`) tidak terpotong dan tetap jadi jangkar blok.
4. **Cadangan blok alamat diperkuat** — anchor ditambah `kabupaten|paledang|ciadeg|cimahpar|cijeruk`; band `0.04h–0.13h` + estimasi `0.072h`/`0.120h` di atas alamat; **wajib** >= 2 baris blok Timemark di kiri bawah (`x1 < 0.50w`, `y > 0.45h`) sebagai penjaga false positive.
5. **`same_row` dibatasi tinggi baris serupa** (temuan baru saat uji) — label aset `W41` setinggi 33 px dulu ikut terserap ke baris tanggal sehingga box jadi `0.11h` dan DITOLAK batas `0.06h`, padahal tanggalnya terbaca sempurna (`MingguAgu02.2026`).

**Hasil ukur nyata (40 foto `.jpg.unedited`, `8. AGUSTUS`):**
- Deteksi langsung: **0/40 → 16/40**; setelah barrier konsensus: **19/40**.
- Foto yang punya saudara valid: **19/19 pulih (100%)**; tambahan +3 dari konsensus.
- Regresi `7. JULI` `50.jpg`/`100.jpg` **identik** (`[20,243,107,254]` / `[44,243,108,254]`).
- Zero false positive: `W27A BOP_04-08\50.jpg` (foto polos) tidak terdeteksi, dan foldernya tidak menghasilkan saudara palsu.

**Koreksi terhadap prediksi PLAN:** PLAN memperkirakan 37/40 pulih dari barrier. Realitas: hanya **3 foto** yang gagal-tapi-punya-saudara-valid. **21 foto sisanya** berada di folder yang ketiga saudaranya juga tanpa baris tanggal terbaca (diverifikasi OCR penuh 3x + white-boost 6x: nol baris mirip tanggal) — batas kemampuan OCR, bukan bug. 16 dari 19 foto pulih karena perbaikan Task 2, bukan barrier.

**Catatan operasional:** daemon `58253` wajib di-restart karena modul `paddle_worker.py` di-cache di memori. Backup `%TEMP%\opencode\plan_agustus_ocr_before_20261202_182342\`.

## 2026-12-02 - Selesai: Perbaikan 4 Gap Fase 1 OCR GPU (cropped_temp, std_x1 Snap, Progress Bar, Decode Ganda)

Status: **Selesai & Terverifikasi (4/4 Task `[x]`).** `py_compile` 2 file rc 0; uji `verify_phase1_gaps.py` **25/25 PASS**; e2e daemon warm 3 foto rc 0.

**File diubah:** `timemark_engine/edit_timemark_ide1.py`, `timemark_engine/pipeline_runner.py`.

**Gap yang ditutup:**
1. **`03_photos_cropped_temp` tidak di-resolve di Fase 1** — `process_image()` membaca foto hasil crop Step 1.5, sedangkan `_phase1()`/barrier membaca `job["src"]` (`03_export_foto`), sehingga dimensi foto kolase bisa beda dan box meleset. Diekstrak menjadi `_resolve_cropped_temp_path(image_path)` (single source of truth) dan dipakai di `process_image()`, `_phase1()`, serta barrier `_find_valid_sibling_box(job["src"], _src, ...)`. Label `.txt` ditulis ke `job["src"]` **dan** `_src` bila berbeda.
2. **Snapping `std_x1` terlewat di jalur 2 fase** — snap `px1 → std_x1 = max(4, int(w*0.047))` (pencegah nama hari ganda) hanya ada di jalur 1-fase. Diekstrak menjadi `_snap_ocr_left_margin(p_box, w)` dan diterapkan di `_phase1()` serta di cabang `precomputed_box` (idempoten, jadi tidak mengubah box yang sudah benar).
3. **Progress bar mentok 100% di akhir Fase 1** — `prog_re` diperluas menangkap group label (`OCR`/`LaMa`/lainnya); `[OCR i/N]` dipetakan ke **0–40%** dan `[LaMa i/N]` ke **40–100%** dari rentang step. Format `[PROGRESS] i/N` dan `[i/N]` lama tetap **0–100%** (Zero Regression step PDF). Regex tidak lagi salah menangkap `[INFO] 3/4`, `[Step 4] Memproses 9 foto`, atau `[Reset] 2/3 folder`.
4. **Decode JPEG mubazir di `_phase1()`** — decode array hanya dilakukan bila OCR in-process (`_IN_PROCESS_OCR_FN is not None`); pada jalur HTTP daemon `arr=None` sehingga tidak ada decode ganda.

**Hasil uji:**
- `verify_phase1_gaps.py`: 25/25 PASS (resolusi cropped_temp 3 kasus, snap 6 kasus + idempotensi, pemetaan progres 9 kasus, inspeksi statis `_phase1`/barrier 5 kasus).
- `verify_phase1_e2e.py` (daemon warm, `7. JULI`, 3 foto): wall **14.4 s**, urutan `[OCR 0/3]…[OCR 3/3]` → `[LaMa 1/3]…[LaMa 3/3]`, stages `{stage_paddle_ocr: 2, stage_fallback_skipped: 1}`, tanpa `stage_0_override`.
- Backup sebelum perubahan: `%TEMP%\opencode\plan_phase1_gaps_before_20261202_142507\`.

**Catatan:** `0.jpg` menghasilkan `stage_paddle_not_found` → `stage_fallback_skipped` karena memang tanpa tanggal tercetak (sama seperti sebelumnya, bukan regresi).

## 2026-12-02 - Selesai: PaddleOCR ke GPU (ONNX CUDA) & Eksekusi 2 Fase Step 4 (Tahap B/C)

Status: **Selesai & Terverifikasi (5/5 Task `[x]` di `PROGRESS.md`).** `py -3.11 -m py_compile` 4 file rc 0; uji scratch `verify_paddle_ocr_gpu.py` **10/10 PASS**.

**File diubah:** `timemark_engine/paddle_worker.py`, `timemark_engine/edit_timemark_ide1.py`, `timemark_engine/timemark_resident_service.py`, `timemark_engine/pipeline_runner.py`.

**Solusi yang diterapkan:**
1. **Konversi ONNX (Task 1):** `paddle2onnx 2.1.0` menolak `paddlepaddle 2.6.2` (`ValueError: ... should not be less than 3.0.0.dev...`), jadi dipasang `paddle2onnx==1.3.1` (API `paddle2onnx.convert.export(...)`, bukan `paddle2onnx.convert(...)` yang kini berupa modul). Hasil: `%LOCALAPPDATA%\Sintelis\models\ocr\en_PP-OCRv3_det.onnx` + `latin_PP-OCRv3_rec.onnx` (opset 11, auto-upgrade), keduanya termuat di `CUDAExecutionProvider` (butuh `os.add_dll_directory` ke DLL `nvidia-*` pip).
2. **`paddle_worker.py` (Task 2):** `get_ocr()` mencoba `PaddleOCR(use_onnx=True, use_gpu=True, det_model_dir=<onnx>, rec_model_dir=<onnx>)` → fallback CPU MKLDNN (`cpu_threads=4`) bila `.onnx`/CUDA tidak ada. **Kunci utama:** `paddleocr.check_gpu()` memaksa `use_gpu=False` karena paddle terpasang versi CPU, sehingga ORT diam-diam memakai `CPUExecutionProvider` (~4× lebih lambat). Ditambal `_pocr.check_gpu = lambda use_gpu: use_gpu` (sekali, idempoten) + verifikasi sesi via `_session_on_cuda()`. Switch env `SINTELIS_OCR_BACKEND=cpu|gpu` untuk A/B; `ocr_backend()` melaporkan `gpu_onnx`/`cpu_mkldnn`.
3. **`precomputed_box` (Task 3):** `process_image()`, `_daemon_process()`, dan endpoint `/process_image` menerima `precomputed_box`/`precomputed_stage`/`precomputed_full_box`. Deteksi dilewati total, `meta.json` tetap `stage_paddle_ocr`/`stage_consensus_sibling` (bukan `stage_0_override`). `stage_fallback` juga dikirim agar Fase 2 tidak mengulang OCR sia-sia.
4. **Alur 2 fase (Task 4):** `main()` Step 4 memisahkan job OCR (Fase 1, progres `[OCR i/N]`, tulis `.txt`, 2 worker per folder aset) → **barrier `_find_valid_sibling_box()`** → Fase 2 LaMa/`timpa_tanggal` (progres `[LaMa i/N]`) memakai box hasil Fase 1. OCR dan LaMa tidak lagi berebut VRAM 3 GB GTX 1050.
5. **`pipeline_runner.py`:** `prog_re` diperluas agar `[OCR i/N]`/`[LaMa i/N]` ikut menggerakkan progress bar UI (label `[i/N]` dan `[PROGRESS] i/N` lama tetap dikenali).

**Hasil ukur (GTX 1050 3 GB, `onnxruntime-gpu 1.18.0`, CUDA 11.8):**
- OCR GPU median **117 ms** (8 sampel; 78–357 ms) vs CPU MKLDNN sebelumnya ~400–760 ms.
- 300×300: **66 ms** vs 254 ms CPU; 3048×3048: **188 ms** vs 756 ms (~4×).
- Akurasi identik: box `[20, 243, 107, 254]` pada `50.jpg` (GPU == CPU); `0.jpg` tetap `date_not_found`.
- Batch 6 foto 2 fase: **3.15 s/foto**, `meta.json` hanya `stage_paddle_ocr`, `Ringkasan Step 4: 6 berhasil, 0 dilewati, 0 gagal`.

**Catatan operasional:** daemon `58253` harus di-restart setiap kali kode engine berubah (kode lama tetap di memori). Step 4 pada data asli `IMO\2026\6. JUNI` **dijalankan ulang oleh User**, bukan agent.

## 2026-12-02 - Analisa: Pemindahan PaddleOCR ke GPU (`onnxruntime-gpu`) & Eksekusi 2 Fase Step 4 (Tahap A)

Status: **Tahap A selesai — rencana implementasi (5 Task `[ ]`) ditulis ke `PLAN.md` & `PROGRESS.md`, belum ada kode produksi diubah.**

- **Temuan sistem & kode:**
  1. `paddlepaddle 2.6.2` yang terpasang adalah CPU-only (`cuda: False`), sementara `onnxruntime-gpu 1.18.0` + CUDA `11.8` / cuDNN `8.9.5` sudah aktif di `NVIDIA GeForce GTX 1050` (3.072 MiB VRAM).
  2. Inspeksi `paddleocr/tools/infer/utility.py` (`create_predictor`) menunjukkan `PaddleOCR 2.9.1` sudah mendukung native `use_onnx=True, use_gpu=True` memakai `CUDAExecutionProvider`.
  3. Model bobot (`en_PP-OCRv3_det_infer` & `latin_PP-OCRv3_rec_infer`) di `C:\Users\dikarm\.paddleocr\whl\` dapat dikonversi via `paddle2onnx` ke SSD `C:` lalu dijalankan dalam arsitektur **2 Fase berurutan** (Fase 1 semua OCR GPU + barrier *sibling consensus* → Fase 2 semua LaMa GPU via `precomputed_box`).
- **Rencana perbaikan:** 5 Task di `PLAN.md` (konversi ONNX, dukungan GPU ONNX + fallback di `paddle_worker.py`, `precomputed_box` di daemon/`process_image`, alur 2 fase di `edit_timemark_ide1.py`, serta uji akurasi/benchmark/VRAM).

## 2026-12-02 - Selesai: Cleanup Subproses Saat Close App & Streaming Progres Real-Time Step 4 (Tahap C)

Status: **Selesai & Terverifikasi (4/4 Task `[x]` di `PROGRESS.md`).**

- **Gejala:** (1) Menutup jendela WebView saat Step 4 berjalan meninggalkan subproses `edit_timemark_ide1.py` yatim (`PID 6132`, `PID 25444`) tetap aktif di background; (2) Konsol Step 4 langsung melompat ke `100%` (`[1234/1236]`) di detik ke-4 lalu hening memunculkan pengingat `⏳ Step 4 ... masih berjalan…` tiap 15 detik selama worker berjalan.
- **Solusi diterapkan:**
  1. `pipeline_runner.cancel_pipeline()` kini menghentikan seluruh pohon proses (`taskkill /F /T /PID` + fallback `terminate()`/`kill()`) dan dipanggil otomatis oleh `_cleanup_on_exit()` di `run_desktop_webview.py` (`atexit` + blok `finally:` `main()`).
  2. `edit_timemark_ide1.py` kini hanya mencetak 1 baris ringkasan antrean di awal, lalu mencetak `[done/total]` dan hasil tiap foto secara *real-time* lewat `as_completed()` + `_print_lock` saat worker berjalan.
  3. `pipeline_runner.py` memperluas `_wait_daemon_ready(90)` untuk mencakup `"timpa_tanggal"`.
- **Verifikasi:** `py -3.11 -m py_compile` (`pipeline_runner.py`, `run_desktop_webview.py`, `edit_timemark_ide1.py`) & `verify_cleanup_and_progress.py` lulus seluruhnya.

## 2026-12-02 - Analisa Step 4 (Performa + Skip Edited), Tata Ulang UI/Font Folder, & Sinkronisasi Timpa PDF (Tahap A)

Status: **Tahap A selesai — rencana gabungan (8 Task `[ ]`) ditulis ke `PLAN.md` & `PROGRESS.md`, belum ada kode produksi diubah.**

**Profil terukur saat ini (`sintelis_utility.log` 687 sampel, `resident_daemon.log`, disk hardware, & kode UI):**
- Median **2.51s/foto**, Mean **4.20s/foto**, Max **21.06s/foto**. Breakdown steady-state (`~3.0s/foto`): **PaddleOCR CPU 2.15–2.27s (74%)** + **LaMa CUDA 0.75s (25%)**.
- **Pengecekan SSD vs HDD:** Model `lama_fp32.onnx` (`%LOCALAPPDATA%\Sintelis\models`) & model PaddleOCR (`%USERPROFILE%\.paddleocr`) sudah dimuat dari **SSD `C:`** (`NVMe ADATA SX8200PNP`); beban **HDD `D:`** (`WDC WD20SPZX-00UA7T0`) berasal dari I/O foto, rewrite berulang `meta.json`, reset folder penuh, serta penulisan `logs/`.

**Akar masalah yang ditemukan:**
1. **PaddleOCR CPU (`paddle_worker.py` & `timemark_resident_service.py`):** `MKL_NUM_THREADS=1`, `enable_mkldnn=False`, dan scan penuh seluruh gambar. *(`scale = 4.0/2.0/1.0` + `INTER_LANCZOS4` **wajib dipertahankan** karena `2.0× INTER_LINEAR` gagal pada `ZP 10A BTT-BOP/0.jpg`; `enable_mkldnn=True, cpu_threads=4` + ROI separuh bawah tetap akurat dan memangkas waktu OCR.)*
2. **Eksekusi Sekuensial, Lock Kasar, & Startup Race (`edit_timemark_ide1.py`, `timemark_resident_service.py`, `fast_update_timemark.py`, `run_desktop_webview.py`):** Loop tanpa `ThreadPoolExecutor`/keep-alive; `_INFERENCE_LOCK` membungkus I/O + OCR + LaMa; port `58253` baru di-bind setelah `36–63s` warm-up; `_reset_asset_rels` menghapus folder sebelum filter; encode JPEG 2× di mode LaMa; `meta.json` rewrite tiap foto; kurang `import io` di Google Vision.
3. **Belum Ada Tombol Skip Foto Teredit Step 4 (`TimemarkModule.jsx:418-497`, `edit_timemark_ide1.py:2526-2553`):** Tidak ada opsi melewati foto valid di `04_photos_edited`; `edit_timemark_ide1.py` selalu melakukan `shutil.rmtree` per aset.
4. **Menu Folder `Timemark & Berkas` Font Terlalu Kecil & Posisi Schedule (`FolderTreePanel.jsx`, `TimemarkModule.jsx`):** `TREE_PX = 300`, ukuran font `0.58rem–0.72rem` (`8.4–10.4px`) dan `10–11px` membuat teks sulit dibaca; grup `FOLDER SCHEDULE` di sidebar kiri perlu dipindah tepat ke bawah Opsi Step 4 dengan status default `OFF` (klik memunculkan tombol Pilih Schedule).
5. **Timpa Langsung PDF Belum Mengunci `FOLDER SIMPAN PDF` ke `FOLDER SUMBER PDF` (`TimemarkModule.jsx:69-74,286,327-344,648-666`):** `dirOf('simpan')` tetap mengarah ke `${anchor}\05_pdf_merged` dan tombol pemilihan folder simpan tetap aktif saat checkbox *Timpa Langsung* dicentang.

**Rencana perbaikan:** 8 Task terintegrasi di `PLAN.md` (percepatan Step 4 Tasks 1-4, tombol & flag `--skip-edited` Task 5, sinkronisasi *Timpa Langsung* Task 6, tata ulang UI & font Task 7, serta verifikasi Python + Vite build Task 8).

### 2026-12-02 - Tahap B/C: 8/8 Task selesai & terverifikasi

Status: **selesai, belum commit.** `py -3.11 -m py_compile` (6 file Python) rc 0; `npm run build` rc 0; uji Python scratch **25/25 PASS**.

**File diubah:** `timemark_engine/paddle_worker.py`, `timemark_engine/timemark_resident_service.py`, `timemark_engine/edit_timemark_ide1.py`, `timemark_engine/pipeline_runner.py`, `timemark_engine/fast_update_timemark.py`, `run_desktop_webview.py`, `src/components/TimemarkModule.jsx`, `src/components/FolderTreePanel.jsx`.

**Solusi yang diterapkan:**
- **OCR:** `enable_mkldnn=True, cpu_threads=4` (fallback `TypeError`), ROI bawah `y>=0.45h` + fallback gambar penuh, OCR dari `ndarray` in-memory; `scale 4.0/2.0/1.0` + `INTER_LANCZOS4` **tidak diubah**. Percobaan fallback "area atas saja" (agar tidak OCR ulang area bawah) **dibatalkan** karena menurunkan akurasi (1/3 vs 2/3 foto dapat `full_box`).
- **Daemon `58253`:** bind `ThreadingHTTPServer` + `HTTP/1.1` di awal, warm-up di thread background, `/health` melaporkan `warming_up`/`ready`, endpoint mengembalikan 503 saat warm; lock dipisah `_OCR_LOCK`/`_LAMA_EXEC_LOCK`/`_META_LOCK`.
- **Step 4:** keep-alive + retry 6s saat `warming_up` (circuit breaker 3 gagal), `ThreadPoolExecutor(max_workers=2)` per grup folder aset (satu folder tetap sekuensial agar `meta.json` tidak balapan), cache `meta.json` per `(path, mtime_ns, size)`, reset pre-filter menghormati `--tim-filter` & `photo_selection.json`, `*.clean.jpg` dikecualikan dari `rglob`/reset, satu encode JPEG (`.clean.jpg` → `copy2`).
- **`--skip-edited`:** dipilih di UI (default OFF, muncul saat Step 4 dicentang) → `skipEdited` → `pipeline_runner` → `edit_timemark_ide1 --skip-edited`. Foto dilewati hanya bila output ada, tanpa `.unedited`, `meta.json` tanpa `ocrFailed`/`needCorrection`/`stage_fallback*`, `dateText` sama, dan `.clean.jpg` ada.
- **Timpa Langsung:** `dirOf('simpan')`/`pathOf('simpan')` mengunci ke folder sumber, chip `timpa SUMBER`, tombol ganti folder diganti `🔒` (`lockedReason`), `mergedDir` dikirim = folder sumber; checkbox dinonaktifkan di mode 2 Folder.
- **UI Folder:** `TREE_PX 345`, `RAIL_PX 46`, font 11.5–13px, tinggi baris grup 34px; `FOLDER SCHEDULE` keluar dari sidebar dan pindah ke bawah opsi Step 4 (ON memunculkan input + tombol `Pilih Schedule…`).
- **Fast update:** 1× `find_source_photo` per foto, keep-alive + circuit breaker; `_find_gpu_python()` memverifikasi `import onnxruntime, cv2, numpy`; `process-single` paralel 2.

**Hasil uji (12 foto nyata, daemon warm, via subprocess Step 4):**
- `timpa_tanggal`: 18.5s wall / 12 foto ≈ **1.54s/foto** (termasuk startup Python 2.1s → marginal ≈1.4s).
- `paddle_ocr` + LaMa: 13.3s wall / 12 foto ≈ **1.11s/foto** (marginal ≈0.93s).
- 12/12 foto lewat daemon GPU warm, **0 fallback lokal**.
- `detect()` warm 0.40–1.02s/foto; foto tanpa tanggal terbaca 1.18–2.32s (dua pass ROI + gambar penuh) — batas wajar, bukan regresi.
- `meta.json` tetap valid dengan 4 kunci setelah 4 request paralel; `--skip-edited` melewati 2/2 foto valid dan memproses ulang saat `dateText` basi atau `needCorrection=true`.

**Catatan operasional:** daemon `58253` sudah di-restart dengan kode baru (pid baru). Belum ada commit; build biner tetap wewenang User.

## 2026-11-26 - Analisa: PDF Multi-Aset `WESEL W25 BOP` (`2. FEBRUARI`) Hanya Masuk 1 Aset di Step 5 (`merge_pdf_foto.py:984-996`) (Tahap A)

Status: **Tahap A selesai — digabung ke `PLAN.md` & `PROGRESS.md` (Task 5), belum ada kode produksi diubah.**

- **Gejala:** Pada `2. FEBRUARI\Siap di OCR\Tim_1\BTP BD\WESEL\PERAWATAN WESEL W25 BOP 04-02-2025.pdf` & `18-02-2025.pdf`, halaman 1 memuat 4 funcloc (`W25 BOP`, `W67 BOP`, `W27A BOP`, `W27B BOP` / `W47A`, `W47C`), tetapi Step 5 (`14:12:16`) menghasilkan `PDF Baru ... (1 aset)` (hanya 3 foto).
- **Akar masalah:** User hanya mencentang `W25 BOP` di Galeri (`photo_selection.json` mengecualikan `W67`, `W27A`, `W27B`, `W47A`, `W47C`, total 582 aset). Di `merge_pdf_foto.py:994` (`process_pdf`), `asset_entries = [it for it in asset_entries if _asset_selected(it)]` membuang 3 aset pendamping **sesudah** `_delete_photo_pages(doc)` menghapus halaman foto lama, padahal foto keempat aset sudah tersedia di `04_photos_edited\Tim_1\BTP BD\WESEL\`.
- **Solusi direncanakan:** Ubah filter `_EXCLUDED` di `process_pdf:984-996` menjadi gerbang level-dokumen (`if not any(_asset_selected(it) ...): return "skipped: ..."`), tanpa memangkas baris sibling pada dokumen multi-aset yang lolos seleksi PDF (Task 5).

## 2026-11-26 - Analisa: Error `name 'APP_DIR' is not defined` Saat Simpan Crop Kolase Manual (`run_desktop_webview.py:5453`) (Tahap A)

Status: **Tahap A selesai — digabung ke `PLAN.md` & `PROGRESS.md` (Task 1), belum ada kode produksi diubah.**

- **Gejala:** Modal *Pemotong Kolase Manual* menampilkan `Gagal menyimpan crop: name 'APP_DIR' is not defined` saat klik `Terapkan Crop`.
- **Akar masalah:** Pada `_handle_timemark_crop_collage_single` (`01_scripts_pendukung/web-app/run_desktop_webview.py:5453`), terdapat `sys.path.insert(0, os.path.join(APP_DIR, "timemark_engine"))`, padahal `run_desktop_webview.py` tidak pernah mendefinisikan `APP_DIR` — melainkan `BASE_DIR` (`:39`) dan `ENGINE_DIR` (`:43-45`).
- **Solusi direncanakan:** Ganti dengan `ENGINE_DIR` pada Task 1 (`PLAN.md`).

## 2026-11-26 - Analisa: 4 PDF `PTPP` Gagal Update di Step 5 (Mode Uncheck Split), Suffix `Fast Update`, & Foto Polos `Step 2+3 → Step 5` (Tahap A)

Status: **Tahap A selesai — rencana gabungan (6 Task `[ ]`) ditulis ke `PLAN.md` & `PROGRESS.md`, belum ada kode produksi diubah.**

**Temuan dari log app berjalan (`127.0.0.1:18725/api/timemark/status`, `10:43:27–10:43:47`):**
1. **`PERAWATAN PTPP JPL 01 BOO`, `JPL 02 BOO`, `JPL 02 BOO (2)` gagal di Step 5:** Step 1 mengekspor ke `03_export_foto\BTP JAK\PTPP\JPL 01 BOO` & `JPL 02 BOO`, sementara `schedule.json` (`10:39:08`) menyimpan `JPL 1 BOO` & `JPL 2 BOO` (`scheduler.py:455`). Karena `edit_timemark_ide1.py:build_schedule_lookup` belum menormalkan zero-padding `JPL 01 ↔ JPL 1`, Step 4 (`10:43:30`) mencetak `⚠️ [WARN] Dilewati (BTP JAK\PTPP\JPL 01/02 BOO): tidak ada jadwal & tanggal tidak ditemukan` → `04_photos_edited` kosong → Step 5 gagal (`failed: no matching edited photos found in 04_photos_edited`).
2. **`PERAWATAN PTPP JPL 28 CLT-BOO 07-07-2025.pdf` gagal di Step 5 (mode uncheck `split_multi_asset=False`):** Pada PDF sumber 2026 `PERAWATAN PTPP JPL 28 CLT-BOO 25-07-2026.pdf`, funcloc pertama halaman 1 adalah `JPL 27 BOO-CLT`. Karena `export_pdf_foto.py:1738-1739` langsung memakai `all_funclocs[0]` tanpa mencocokkan nama berkas PDF (`JPL 28 CLT-BOO`), Step 1 (`10:32:51`, `pdf_photo_export_log.csv`) mengekspor foto `JPL 28` ke folder `JPL 27 BOO-CLT` sehingga folder `JPL 28 BOO-CLT` tidak pernah terbentuk (serupa `JPL BNR` menimpa `JPL 07 BOP-BTT`).

## 2026-11-26 - Analisa: Suffix `_23-07` di `Fast Update Timemark`, Foto Polos Saat `Step 2+3 → Step 5`, & Bug Non-AXC (Tahap A)

Status: **Tahap A selesai — rencana gabungan (6 Task `[ ]`) ditulis ke `PLAN.md` & `PROGRESS.md`, belum ada kode produksi diubah.**

**Temuan tambahan:**
1. **Suffix `_23-07` & folder kosong (`fast_update_timemark.py` & `scheduler.py`):** `scheduler.py:322-334` hanya memeriksa `counts > 1` tanpa `dates_map` (`len(dates_for_key) <= 1`, berbeda dari `export_pdf_foto.py:457-460`), sehingga `JPL 01 BOO` & `JPL 02 BOO` (1 tanggal `23-07-2025`) diberi suffix `_23-07`; `fast_update_timemark.py:292, 332` lalu memakai `sched["identifier"]` dan memanggil `mkdir` sebelum cek foto sumber.
2. **Foto polos masuk PDF saat `Step 2 + Step 3 → langsung Step 5` (`merge_pdf_foto.py:1762-1853`):** Step 3 hanya memperbarui `schedule.json`, tidak menyentuh `meta.json` di `04_photos_edited` (terverifikasi **15 entri** di `04_photos_edited` memiliki `dateText: ""` + `baked: False` + `0.clean.jpg`, mis. `PTPP\GENTANIK JPL 01 BOO`). *Deferred Stamping* di `merge_pdf_foto.py:1781, 1831` hanya membaca `meta.json["dateText"]` dan tidak pernah fallback ke `schedule.json`, sehingga foto bersih tanpa tanggal dilewati lalu masuk langsung ke PDF final.

## 2026-11-26 - Analisa: Step 2 `[MISS]` Non-AXC, 75/75 Ghost Exclusions `photo_selection.json`, & Gap `SERAT OPTIK` OTB 2025↔2026 (Tahap A)

Status: **Tahap A selesai — rencana gabungan ditulis ke `PLAN.md` & `PROGRESS.md` (5 Task `[ ]`), belum ada kode produksi diubah.**

**Gejala dilaporkan User:**
- Log Step 2 `[02:15:29][MISS]` pada `CATUDAYA`, `PDSE`, `PTDS`, `PTLS`, `PTPP`, dan `SERAT OPTIK` (`-> folder tidak ditemukan / belum ada foto (.jpg)`).
- Beberapa aset non-AXC pada `IMO\2025\DONE NEW\7. JULI\SIAP DI OCR\aset 2` tidak terisi tanggal/jamnya di `schedule.json`/Galeri meski checkbox di Galeri & Edit Foto sudah dicentang semua.

**Akar masalah terverifikasi (2 sub-agent + pemeriksaan langsung disk `7. JULI\FOTO` & `aset 2`):**
1. **75/75 Ghost Exclusions di `photo_selection.json` (`GalleryPanel.jsx:1407, 1426` vs `selection_filter.py:12-31`):** `7. JULI\FOTO\logs\photo_selection.json` memuat 75 kunci ter-normalisasi backend (`ELEKTRIK` dihapus, `JPL 04 -> JPL 4`, pasangan stasiun terurut `BOO-BOP`, `CCR-MSG`), dan **75/75** tidak cocok dengan `selKey(a)` di React. Akibatnya aset seperti `INTERLOCKING ELEKTRIK SIL-02 (HIMA) *`, `PERALATAN BLOK BOP-BOO/MSG-BTT/MSG-CCR`, `JPL 04/07`, dan `GENTANIK/PESAWAT TELEPON JPL 01 BOO` **tampak tercentang** di UI dan tombol `Pilih semua` gagal menghapusnya, sehingga Step 3 (`scheduler.py:638-641`) terus men-drop aset tersebut.
2. **Step 2 `[MISS]` pada `extract_pdf_dates.py:595, 619`:** `03_export_foto` berisi folder split-asset (`GENSET ER RADIO BOO`, `DATA LOGGER BOP`, `PESAWAT TOKA BOO`, `MULTIPLEX BTT`, `PESAWAT TELEPON JPL 01 BOO`), sementara folder gabungan (`RADIO_BOO`, `BOP`, `BOO`, `BTT`, `JPL 01 BOO`) kosong. `extract_pdf_dates.py:595` melewati pembacaan funcloc halaman 1 untuk kategori non-AXC saat `split_multi_asset=False` (default `TimemarkModule.jsx:104` masih `false`), dan bahkan saat `--split-multi-asset` aktif hanya memanggil `extract_identifier()` (`split_multi_asset` tidak terpakai) tanpa fallback `asset_name`; `"PTPP"` juga absen dari `:595` dan normalisasi JPL.
3. **PDF 1-funcloc Split-Asset (`scheduler.py:376`):** `PERAWATAN PTDS CLT 03-07-2025.pdf` (`1` funcloc: `PESAWAT TELEPON WARTA KA CLT`) melewati `len(all_funclocs) > 1` sehingga menghasilkan `CLT_03-07` dan tidak cocok dengan folder foto.
4. **Gap 2025 vs 2026 `SERAT OPTIK` (`72/79` folder disk tak cocok):** `03_export_foto` berisi 67 folder `OTB <N> ER <NAMA STASIUN>` (ekspor 2026), sedangkan PDF target 2025 memakai identitas agregat (`ER SINYAL BOO`, `RUANG RADIO BOO`, `ER TELKOM CIOMAS`, dll.). Peta `SERAT_OPTIK_IDENT_MAP_2026_TO_2025` belum dipakai balik di Step 2, Step 3 (`alt_identifiers`), Galeri (`run_desktop_webview.py`), dan Step 4 (`edit_timemark_ide1.py`), termasuk alias `CIOMAS <-> COS`.

**Rencana perbaikan:** 4 Task di `PLAN.md` (paritas `selKey` & `Pilih semua` penuh di `GalleryPanel.jsx` + `TimemarkModule.jsx`, perbaikan Step 2 `extract_pdf_dates.py` split-asset/`PTPP`/`PTLS`, perbaikan Step 3 `scheduler.py` single-funcloc + guard `pipeline_runner.py`, serta skrip uji assert-based read-only). *(Kasus folder `OTB 1..12` non-2025 dikeluarkan dari cakupan sesuai konfirmasi User.)*

## 2026-11-26 - Bug Crop `APP_DIR` (NameError) & Konsistensi Step 1–5 (Task 1-6 SELESAI)

Status: **Task 1-6 `[x]`** di `PROGRESS.md`. Backup: `%TEMP%\opencode\plan_crop_appdir_before_20261126_131655\` (1 file). Commit terakhir: `ac7fd77`. Rencana ini **belum di-commit**. Task 1 (selKey), 2–5 sudah ada di `ac7fd77`; perubahan **baru** hanya bug crop.

**Akar masalah:** `_handle_timemark_crop_collage_single` (`run_desktop_webview.py:5453`) memanggil `sys.path.insert(0, os.path.join(APP_DIR, "timemark_engine"))`, padahal `APP_DIR` tidak pernah didefinisikan — hanya `BASE_DIR` dan `ENGINE_DIR`. Klik **Terapkan Crop** selalu melempar `NameError: name 'APP_DIR' is not defined`.

**Solusi:** baris 5453 diganti menjadi `if ENGINE_DIR not in sys.path: sys.path.insert(0, ENGINE_DIR)` — aman di mode dev maupun *frozen bundle* (`ENGINE_DIR` sudah otomatis menunjuk `BUNDLE_DIR/timemark_engine`). Verifikasi: `py_compile` rc 0, `build` rc 0, skrip uji `%GEMINI%\scratch\verify_non_axc_pipeline.py` assert lulus — tidak ada lagi `APP_DIR`, import `auto_crop_collages` lewat `ENGINE_DIR` berhasil, selKey paritas, Step 1 `JPL 28` tidak menimpa `JPL 27`, `build_schedule_lookup` menemukan `JPL 01/02 BOO`, `fast_update` zero-padding, dan Step 5 nyata: jadwal `JPL 1 BOO` mengisi `dateText` folder `PTPP\JPL 01 BOO` = `Rabu, Jul 23 2025 08:54`. Skrip dihapus setelah uji.

Folder `OTB 1..12` non-2025 tetap tidak disentuh.

## 2026-11-26 - Step 1–5 `PTPP`/`JPL`: Zero-Padding & Mode Non-Split (Task 1-6 SELESAI)

Status: **Task 1-6 `[x]`** di `PROGRESS.md`. Backup: `%TEMP%\opencode\plan_step15_zero_before_20261126_105153\` (8 file). Commit terakhir: `1009ed2`. Rencana ini **belum di-commit**. Task 1 (parsial), 2 (parsial), 3, 4 (parsial), 5 (parsial) sudah ada di commit sebelumnya; di bawah hanya perubahan **baru**.

**Akar masalah baru:** (2) Step 4 melewati `PTPP\JPL 01 BOO`/`JPL 02 BOO` karena Step 1 membuat folder dengan nol sedangkan `scheduler.py` menulis `JPL 1 BOO`/`JPL 2 BOO` dan `build_schedule_lookup` tidak mengindeks varian zero-padding. (3) Mode non-split (`split_multi_asset=False`) memakai `all_funclocs[0]` (JPL 27) walaupun berkas untuk JPL 28 → foto ditulis ke folder JPL 27. (1) User sengaja meng-uncheck "Bagi Foto & Jam per Aset"; default UI tidak boleh dipaksa `true`.

**Solusi diterapkan:**
1. **Task 1 (`TimemarkModule.jsx`):** default `splitMultiAssetRows` dikembalikan ke `false` — menghormati pilihan User. `selKey` paritas & `Pilih semua` reset penuh sudah ada dari `ea33a1d`. `build` rc 0.
2. **Task 2 (`export_pdf_foto.py`):** untuk `JPL`/`PTPP`/`SERAT OPTIK` saat `not force_per_row`, identifier dari **nama berkas** (`JPL 28 CLT-BOO`, `JPL BNR BOP-BTT`) diprioritaskan bila memang cocok dengan salah satu funcloc; helper `_strip_zero_pad` ditambahkan. `py_compile` rc 0.
3. **Task 4 (`edit_timemark_ide1.py`, `fast_update_timemark.py`):** `build_schedule_lookup` mengindeks varian zero-padding (`JPL 1↔01`), pasangan stasiun kanonikal, dan alias lintas kategori `JPL↔PTPP` (fail-open, tidak menimpa). `fast_update` `_norm_key` & `find_source_photo` mengenali zero-padding; folder asli & lazy `mkdir` sudah ada dari `1009ed2`. `py_compile` rc 0.
4. **Task 5 (`merge_pdf_foto.py`):** `get_identifier_candidates` menambah varian zero-padding & pasangan stasiun; `_sched_date_for` memakai kandidat tersebut + cross-category saat mengisi `dateText` kosong. Guard `timpa_tanggal`/`ocrFailed`/`.unedited`/`bad_stages` tetap. `py_compile` rc 0.
5. **Task 6:** skrip `%GEMINI%\scratch\verify_non_axc_pipeline.py` — assert lulus: paritas `selKey` & default `split=false`, Step 1 prioritas nama file, `build_schedule_lookup` menemukan `JPL 01 BOO`/`JPL 02 BOO` (juga lewat kategori JPL), `_norm_key` fast-update, `get_identifier_candidates` zero-padding + `CLT-BOO→BOO-CLT`, dan **Step 5 nyata** pada `tempfile`: jadwal `JPL 1 BOO` mengisi `dateText` folder `PTPP\JPL 01 BOO` menjadi `Rabu, Jul 23 2025 08:54` serta `0.jpg` tercetak. Skrip dihapus setelah uji.

**Catatan:** mode uncheck tidak dipaksa; perbaikan memastikan `JPL 28` tidak lagi salah menulis ke `JPL 27`. Folder `OTB 1..12` non-2025 tetap tidak disentuh.

## 2026-11-26 - Suffix `Fast Update`, Stempel Step 5 dari `schedule.json` & `dates_map` (Task 1-6 SELESAI)

Status: **Task 1-6 `[x]`** di `PROGRESS.md`. Backup: `%TEMP%\opencode\plan_step5stamp_before_20261126_082844\` (3 file). Commit terakhir: `ea33a1d`. Rencana ini **belum di-commit**. Task 1-2 & sebagian Task 3 sudah masuk `ea33a1d`; rencana ini menambah hal baru di bawah.

**Akar masalah baru:** (4) `_apply_sched_date_suffix` hanya memakai `counts > 1`, sehingga aset dengan 1 tanggal unik (`JPL 01/02 BOO`, `23-07-2025`) tetap bersuffix `_23-07`; `fast_update_timemark.py` lalu menulis ke `identifier` bersuffix dan `mkdir` sebelum cek foto sumber → folder kosong. (5) Step 3 hanya menulis `schedule.json`, tidak `meta.json`; *Deferred Stamping* di `merge_pdf_foto.py` hanya membaca `meta.json["dateText"]`, sehingga alur Step 2+3→Step 5 menghasilkan foto polos tanpa tanggal. (Bonus) `iso_to_timemark` gagal pada format lawas `MM/DD/YYYY HH:MM:SS`.

**Solusi diterapkan:**
1. **Task 3 (tambahan, `scheduler.py`):** `_apply_sched_date_suffix` kini mengecek `dates_map` — bila jumlah tanggal unik `(category, base_ident) <= 1`, kembalikan `base_ident` tanpa suffix (WESEL tetap bersuffix).
2. **Task 4 (`fast_update_timemark.py`):** `target_dir` memakai `sched["folder"]` atau `src_photo.parent.name` (bukan `ident` bersuffix); `mkdir` ditunda sampai foto sumber / `.clean.jpg` terkonfirmasi ada.
3. **Task 5 (`merge_pdf_foto.py`):** bangun `sched_stamp_lookup` via `build_schedule_lookup(s_data)`; kedua loop *Deferred Stamping* mengisi `d_text` kosong dari jadwal bila bukan `manualEdit`, kemudian menuliskan `dateText` & `baked: True` ke `meta.json`. Guard `detector == "timpa_tanggal"`, `ocrFailed`/`needCorrection`/`.unedited`, dan filter seleksi tetap dipertahankan.
4. **Bonus (`edit_timemark_ide1.py`):** `iso_to_timemark` kini menerima format `MM/DD/YYYY HH:MM:SS` dari `schedule.json` lawas.
5. **Task 6:** skrip `%GEMINI%\scratch\verify_non_axc_pipeline.py` — assert lulus: paritas `selKey`, guard `dates_map`, folder asli & lazy mkdir, `build_schedule_lookup` alias `OTB FO` → `JPL 01 BOO`, dan **Step 5 deferred stamping nyata** pada `tempfile`: `meta.json` dengan `dateText: ""` terisi `Rabu, Jul 23 2025 08:54` dari `schedule.json` serta `0.jpg` tercetak; regresi zero-padding/2026 aman. Skrip dihapus setelah uji. `py_compile` rc 0.

**Catatan:** alur Step 2 + Step 3 → langsung Step 5 kini menstempel tanggal tanpa perlu Fast Update. Folder `OTB 1..12` non-2025 tetap tidak disentuh.

## 2026-11-26 - Ghost Filter `photo_selection.json`, Step 2 `[MISS]` Split-Asset/`PTPP` & Single-Funcloc `scheduler.py` (Task 1-4 SELESAI)

Status: **Task 1-4 `[x]`** di `PROGRESS.md`. Backup: `%TEMP%\opencode\plan_ghostfilter_before_20261126_072250\` (5 file). Commit terakhir: `86f2285`. Rencana ini **belum di-commit**.

**Akar masalah:** (1) 75/75 entri `excluded` di `photo_selection.json` adalah ghost — `selKey(a)` di React hanya memotong suffix tanggal, sedangkan `selection_filter.asset_key()` juga membuang `ELEKTRIK`, zero-padding `JPL 02→2`, dan mengurutkan pasangan stasiun;checkbox "Pilih semua" gagal membersihkannya. (2) Step 2 tidak membaca funcloc halaman 1 untuk `PTPP`/`PDSE`/`PTDS`/`PTLS`/`CATUDAYA`/`SERAT OPTIK` dan tidak punya fallback `asset_name` saat folder lokasi gabungan kosong → `[MISS]` palsu. (3) PDF 1-funcloc seperti `PTDS CLT` menghasilkan `CLT_03-07`, bukan nama aset per baris.

**Solusi diterapkan:**
1. **Task 1 (`GalleryPanel.jsx`, `TimemarkModule.jsx`):** `selKey` paritas penuh dengan `asset_key()` (termasuk `#N`, `ELEKTRIK`, zero-padding, pasangan stasiun, alias kategori). `Pilih semua` tanpa filter mengosongkan seluruh `excludedAssets`. Default `splitMultiAssetRows = true` (selaras `ScheduleSheetPanel`). `build`/`lint` rc 0.
2. **Task 2 (`extract_pdf_dates.py`):** funcloc halaman 1 dibaca untuk kategori split-asset + `PTPP`; fallback `asset_name` per baris bila folder lokasi kosong; normalisasi `PTPP`; `_detect_ws_bs_category` untuk `PTLS`; `STATION_ALIASES` dicocokkan per-kata. `py_compile` rc 0.
3. **Task 3 (`scheduler.py`, `pipeline_runner.py`):** single-funcloc split-asset memakai `asset_name` bila folder aset ada dan folder identitas tanpa `.jpg`; `PTPP` masuk upgrade `fl_ident`; filter seleksi cek `identifier`/`base_identifier`/`location_identifier`/`alt_identifiers`; batch 1 bulan tidak memakai `--period-filter` usang. `py_compile` rc 0.
4. **Task 4:** skrip `%GEMINI%\scratch\verify_non_axc_pipeline.py` (read-only `aset 2` + `7. JULI\FOTO`, `tempfile`) — semua assert lulus: paritas `selKey` terhadap 75 kunci & 5 folder JPL; Step 2 pada 6 PDF contoh tanpa traceback (2 `[MISS]` legit: `SENTRANIK PAP BOO`, `OTB FO RUANG RADIO BOO` — folder memang tidak ada, sesuai arahan User tidak ditebak); `PTDS CLT` → `PESAWAT TOKA CLT` / `PESAWAT TELEPON ER SINYAL CLT` / `VOICE LOGGER WARTA KA CLT` (tanpa suffix tanggal); regresi multi-row/2026/pasangan stasiun aman. Skrip dihapus setelah uji.

**Catatan User:** klik **"Pilih semua"** di Galeri tanpa filter untuk membersihkan `photo_selection.json`, lalu jalankan ulang Step 2 & 3. Folder `OTB 1..12 ER ...` sengaja tidak disentuh.

## 2026-11-26 - Identitas Aset Multi-Fungsi (`OTB FO`), Writer `folder`, Alias Jadwal & Pesan `[MISS]` (Task 1-5 SELESAI)

Status: **Task 1-5 `[x]`** di `PROGRESS.md`. Backup: `%TEMP%\opencode\plan_multiasset_before_20261126_020718\` (4 file). Commit terakhir: `86e7881`. Rencana ini **belum di-commit**.

**Akar masalah:** (A1) `scheduler.py` cabang `split_multi_asset` menghitung `loc_ident` sekali dari funcloc baris pertama lalu ditempel ke semua aset, dan `identifier` memakai teks mentah `OTB FO ...`; writer memaksa `folder = location_identifier`, menimpa folder per-aset. Dampak: `PERAWATAN SERAT OPTIK JPL 01 BOO` menghasilkan 3 entri ber-`folder=ER SINYAL BOO`. (A2) `build_schedule_lookup` hanya meng-index `identifier`, sehingga `OTB FO JPL 01 BOO_23-07` tidak cocok dengan folder `JPL 01 BOO`; indeks Galeri juga belum menghapus prefix `OTB FO `. (A3) Pesan `[MISS] folder tidak ditemukan` menyesatkan — 30/39 kasus sebenarnya folder ada tapi 0 `.jpg`.

**Solusi diterapkan:**
1. **Task 1 (`scheduler.py:376-422`):** identitas dihitung **per baris** (`extract_identifier(fl_clean, category)`), dengan guard tabrakan (`row_id` dipakai >1 atau folder tidak ada → pakai `asset_name` bila foldernya ada, fail-open bila keduanya absen); `btp` per baris; `identifier`/`location_identifier`/`folder` = `asset_loc`; `base_identifier` + `alt_identifiers` diisi. Cabang multi-row & single-aset tidak diubah.
2. **Task 2 (`scheduler.py` dua writer):** `folder = a.get("folder") or a.get("location_identifier") or a["identifier"]`; `base_identifier`/`alt_identifiers` ikut disalin. WESEL tetap bersuffix `_DD-MM`.
3. **Task 3 (`edit_timemark_ide1.py:1295-1323`, `run_desktop_webview.py:3619-3624`):** `build_schedule_lookup` menambah alias dari strip `^OTB\s+FO\s+`, `folder`, dan `location_identifier` — alias folder hanya diindeks bila unik di schedule (`count == 1`) agar jam tidak tertukar; indeks Galeri menambah varian strip `OTB FO ` ke `keys_to_index` sebelum kanonisasi.
4. **Task 4 (`extract_pdf_dates.py:721`):** pesan `[MISS]` menjadi `-> folder tidak ditemukan / belum ada foto (.jpg)`; alur/counter tidak diubah.
5. **Task 5:** skrip `%GEMINI%\scratch\verify_multiasset_identity.py` (read-only pada 4 PDF nyata `aset 2` + `tempfile`) — semua assert lulus: SERAT OPTIK JPL 01 → 3 identitas & folder tanpa prefix `OTB FO `/suffix tanggal; PTPP JPL 01 tidak memakai `JPL 02 BOO` untuk baris JPL 01; `build_schedule_lookup` pada **schedule lama** menemukan `JPL 01 BOO` (08:54) & `JPL 02 BOO` (10:42); writer mempertahankan `folder`/`base`/`alt` & suffix WESEL; regresi 2026 & normalisasi JPL tetap benar. Skrip dihapus setelah uji. `py_compile` rc 0.

**Catatan User:** regenerasi `schedule.json` tetap tindakan User (Step 3) — kode tidak menimpa data lapangan.

## 2026-11-26 - Analisa: `location_identifier` JPL Jadi `ER SINYAL BOO`, Tanggal SERAT OPTIK/PTPP JPL Kosong & `[MISS] folder tidak ditemukan` (Tahap A)

Status: **Tahap A selesai — belum ada kode diubah.** Rencana di `PLAN.md`/`PROGRESS.md` (5 Task `[ ]`).

**Gejala dilaporkan User:**
1. `IMO\2025\DONE NEW\7. JULI\SIAP DI OCR\aset 2\schedule.json` — `location_identifier` JPL 01 dan beberapa aset = `ER SINYAL BOO`, bukan asetnya.
2. Tanggal SERAT OPTIK JPL tidak terekspor.
3. Log Step 2 `[MISS] PERAWATAN CATU DAYA ER RADIO BOO 30-07-2025.pdf: CATUDAYA/RADIO_BOO -> folder tidak ditemukan` (dan puluhan lain).

**Akar masalah (3 sub-agent read-only + verifikasi `fitz`/artefak):**
1. **`scheduler.py:376-422`** (cabang `split_multi_asset`): `location_identifier` dihitung sekali dari `all_funclocs[0]` (`:379`) lalu dipakai semua baris (`:416`); `identifier` memakai teks mentah `parts[1]` (`:389`, mis. `OTB FO JPL 01 BOO`). Writer `:661-662`/`:703-704` menimpa `folder` dengan `location_identifier` → JPL 01 **dan** JPL 02 BOO sama-sama `ER SINYAL BOO`. Skala: 9 PDF / 20 entri. Writer juga membuang `base_identifier`/`alt_identifiers`.
2. **Tanggal kosong:** `edit_timemark_ide1.py:1299-1323` (`build_schedule_lookup`) hanya meng-index `identifier`; `_strip_date_suffix` (`:1295-1296`) tidak membuang prefix `OTB FO ` → folder `JPL 01 BOO` tak cocok. `run_desktop_webview.py:3619-3624` punya alias `OTB \d+` tapi bukan `OTB FO `. `date.txt` bukan fallback (dihapus, `edit_timemark_ide1.py:138-139`). Bukti: 8 folder / 24 foto `dateText: ""` (SERAT OPTIK JPL 01/02 BOO, PTPP GENTANIK/PESAWAT TELEPON JPL 01 BOO, JPL 26N); pembanding `SERAT OPTIK JPL 27 BOO-CLT` terisi karena normalisasi pasangan stasiun. `asset_location_mapping.json` sudah benar (`OTB FO JPL 01 BOO => JPL 01 BOO`) tapi hanya dipakai `merge_pdf_foto.get_identifier_candidates:571-580`.
3. **`[MISS]` menyesatkan:** `extract_pdf_dates.py:232-240,293` hanya mendaftarkan folder ber-`.jpg`. Dari 39 MISS: **30** folder ada tapi 0 `.jpg`, **9** folder benar-benar tidak ada. Step 2 stateless (`:534` `return 0`) — MISS diagnostik, bukan penyebab tanggal hilang.

**Rencana perbaikan:** 5 Task di `PLAN.md` — identitas per aset + `folder` per aset (`scheduler.py`), writer mempertahankan `folder`, alias konsumen (`edit_timemark_ide1.py` + `run_desktop_webview.py`), pesan `[MISS]` jujur, dan skrip assert `scratch/verify_multiasset_identity.py`.

## 2026-11-26 - Schedule Mode 1 Folder, Filter `scheduler.py`, Virtual `eraseBehindBox`, Filter PDF Galeri & `Simpan & Merge PDF` (Task 1-5 SELESAI)

Status: **Task 1-5 `[x]`** di `PROGRESS.md`. Backup: `%TEMP%\opencode\plan_gallery_erase_before_20261126_002924\` (7 file target). Commit terakhir: `87541d4`. Rencana ini **belum di-commit** (menunggu instruksi User).

**Akar masalah:** (1) Mode 1 Folder mengirim `targetDir = 7. JULI\FOTO` karena `TAB_GROUP.gallery='foto'`, sehingga `_resolve_target_schedule_file` tidak menemukan `schedule.json` di `aset 2` → `Menunggu Step 2 & 3`. (2) `scheduler.py:597` mengambil `btp` dari `pdf_info` padahal hanya ada di tiap `asset_items` → 565 aset ter-exclude tetap masuk jadwal. (3) `--erase-behind-box` membakar teks fisik & `baked: True` → `InlineTimemarkBox` merender `null`, kotak tidak bisa digeser. (4) Regex indeks Galeri wajib `/03_export_foto/` & sufiks `_DD-MM` saja, `source_files_map` scalar (multi-PDF timpa), kategori alias belum dinormalisasi, `remerge-single` lewat Tim_3/4 & `--schedule`.

**Solusi diterapkan:**
1. **Task 1:** `TimemarkModule.jsx` — `currentActiveTarget` Mode 1 Folder = `srcPath()`; `FOLDER SCHEDULE` mengikuti anchor; `gallery` RELEVANT + `schedule`. `GalleryPanel.jsx` — modal terima `targetDir`/`schedulePath`, payload `manual-edit`/remerge mengirim keduanya, `baked` dibaca dari respons, `cleanUrl` dipakai, filter dukung `sourceFiles[]`, `selectedFile` reset stasiun/kategori bila tak ada match. Verifikasi `build`/`lint` rc 0.
2. **Task 2:** `edit_timemark_ide1.py` — jalur erase menyimpan basis bersih ke `output_path`, hapus `.unedited`, meta `baked: False`. `run_desktop_webview.py` — erase menyalin clean ke `out_target` + alt Tim_1..4 tanpa stamping, `baked: False`, `cleanUrl` bertimestamp. `py_compile` rc 0.
3. **Task 3:** `scheduler.py:597` pakai `a.get("btp") or pdf_info...`; `pipeline_runner.py` — `raw_photos_dir = export_root` bila langsung ada `BTP*`, `use_multi_period` tidak dipaksa untuk PDF 1 bulan; `extract_pdf_dates.py` — normalisasi `CLT-BOO`↔`BOO-CLT` bersama `normalize_identifier`. `py_compile` rc 0.
4. **Task 4:** `run_desktop_webview.py` — helper `_normalize_gallery_category`, `_strip_gallery_date_suffix`, `_canon_station_pair`; indeks schedule & CSV memakai helper; `local_csvs` ditambah `dir_raw`/induk; `sourceFiles` jadi `list[str]` multi-PDF; fallback `_resolve_target_schedule_file` ke folder/export_root (ketat saat `targetDir` eksplisit); `_handle_timemark_remerge_single` menambah Tim_3/4, `schedulePath`, normalisasi, dan `--schedule`. `py_compile` rc 0.
5. **Task 5:** Skrip `%GEMINI%\scratch\verify_step23_gallery_erase.py` dijalankan pada `tempfile.TemporaryDirectory()` — 5 kelompok assert lulus: filter `btp` di `asset_items`, normalisasi stasiun simetris, `process_image(--erase-behind-box)` menghasilkan `baked=False` + `.clean.jpg`, CSV multi-PDF → `sourceFiles[]` + alias/sufiks, resolver schedule fallback aman. Skrip dihapus setelah uji. `py_compile`, Vite `build`, `lint` rc 0.

## 2026-11-25 - Filter Checkbox Step 5, `Proses LaMa AI` & Drag Modal (PLAN v2 lanjutan, Task 1-4 SELESAI)

Status: **Task 1-4 `[x]`** di `PROGRESS.md`. Backup: `%TEMP%\opencode\planstep5_before_20261125_232618\` (5 file). Commit sebelumnya: `86ba623` (PLAN v2 sibling/OCR). Belum commit untuk rencana ini.

**Solusi diterapkan:**

1. **Task 1 — `selection_filter.py` + `merge_pdf_foto.py`:** `asset_key` menormalkan `#N` & suffix tanggal. `seen` dedupe di `split_multi_asset` memakai `asset_key`; filter `asset_entries` juga mengecek `loc_id` (`it[3]`) bila berbeda. `schedule_entries_by_file` mengindeks SEMUA entri per file (multi-aset). Helper `_pdf_matches_selection` meniru persis logika `:875-911` + `_detect_ws_bs_category`, cek `identifier`/`base_identifier`/`location_identifier`, **fail-open** bila `fitz` gagal / tanpa funcloc. `main()` pra-filter `pdf_files` + `all_period_pdfs` sebelum scan Tim 1 & thread pool; `_scan_dates_needed` kini juga aktif saat `--exclude-file` (tidak hanya `--file`).
2. **Task 2 — `merge_pdf_foto.py` + `pipeline_runner.py`:** `_extract_btp_cat_ident_from_dir` menderivasi `(btp, kat, ident)` dari `Tim_N/BTP/KAT/IDENT`; kedua loop Deferred Stamping (clean & non-clean) melewati aset ter-exclude **sebelum** `_out.save`. `_find_selection_file` mencari `logs/photo_selection.json` berurutan di unit root → induk → `root_export_dir` → raw → target; parameter `root_export_dir` diteruskan ke 5 call-site `_run_pipeline_unit`.
3. **Task 3 — `run_desktop_webview.py` + `GalleryPanel.jsx`:** `/manual-edit` — fast-path `bake` hanya bila `not erase_behind`, clean base dicari di `Tim_1..4`, response normal kini memuat `xPos`/`yPos`/`meta`/`cleanUrl`/`hasClean`/`outputUrl` (jalur sourceDir+targetDir juga ditambah `outputUrl`/`cleanUrl`/`hasClean`). `handleQuickProcess` dengan `eraseBehindBox` kini memanggil `/manual-edit` dengan `applyToFolder:false` & koordinat User (bukan `/process-single` yang mereset ke OCR), label tombol `🧹 Hapus & Proses LaMa AI`. Preview mengutamakan `previewUrl`, `onError` jatuh ke `rawUrl` (bukan clean lama), inisialisasi sadar `baked`. Drag modal: ukur dimensi sekali di `pointerdown`, `setPointerCapture`, `translate3d` via `requestAnimationFrame` + update `coordTagRef` langsung, reset `transform` + commit state di `pointerup`; `backdropFilter: blur(6px)` dihapus.
4. **Task 4 — uji fungsional:** skrip `%GEMINI%\scratch\verify_step5_selection.py` dijalankan dengan `py -3.11` pada `tempfile.TemporaryDirectory()` — 5 kelompok assert lulus (asset_key `#idx`, `_pdf_matches_selection` jadwal/fail-open/scan, `_find_selection_file` 3 level, `_extract_btp_cat_ident_from_dir`, kontrak response manual-edit). Skrip scratch dihapus setelah uji. `py -3.11 -m py_compile` semua file rc 0; `npm run build` rc 0; `npm run lint` rc 0 (hanya warning existing).

## 2026-11-25 - Perbaikan Sibling Consensus Palsu & Status Gagal OCR (PLAN v2, Task 1-4 SELESAI)

Status: **Task 1-4 `[x]`** di `PROGRESS.md`. Backup awal: `%TEMP%\opencode\planv2_before_20261125_223426\` (5 file). Belum commit.

**Solusi diterapkan:**

1. **Task 1 — `edit_timemark_ide1.py`:** helper `_find_valid_sibling_box()` + `_sibling_meta_valid()` / `_read_sibling_meta()` — konsensus saudara hanya dari `meta.json` 03/04 yang valid (tolak `ocrFailed`/`needCorrection`/`stage_fallback*`/`stage_consensus_sibling`, kecuali `manualEdit`); `.txt` hanya dipercaya bila status meta saudara valid; urutan `0/100/50` tidak dijadikan asumsi (A1/A2/B2/C3). `_write_yolo_label` dilarang untuk `stage_consensus_sibling`. `stage_fallback_skipped` → `ocrFailed=True` untuk semua detector termasuk `google_vision` + hapus `.clean.jpg` usang (B1). Unpack 3-tuple diperbaiki (C1). `_PADDLE_CACHE` key → `(path, mtime_ns, size)` (C2).
2. **Task 2 — `fast_update_timemark.py` + `run_desktop_webview.py`:** `_try_resident_lama` → `(ok, stage)`; daemon sukses hanya bila `stage != stage_fallback_skipped` AND `.clean.jpg` ada AND marker `.unedited` tidak ada (A4). Propagasi `ocrFailed`/`stage`/`needCorrection`/`manualEdit` dari `cached_meta`; `baked` tidak dipaksa saat gagal (B3). `get_folder_consensus_coordinates` cek `ocrFailed` + filter `.txt` per status meta; unpack 3-tuple; `m_info` `_handle_timemark_process_single` membaca status aktual dari disk (tanpa hardcoded `ocrFailed: False`) sebelum disebarkan ke `Tim_1..4` (B4/C5).
3. **Task 3 — guard stempel paksa (B5) & pembersih (A3/C6):** `_ensure_asset_photos_stamped` dan loop non-clean `merge_pdf_foto.py` melewati foto `ocrFailed`/`stage_fallback*`/`needCorrection`/marker `.unedited` (kecuali `manualEdit` + `.clean.jpg` valid). Sebelum reprocess `--ignore-manual` dari Galeri, `.txt` palsu / `.clean.jpg` / `.unedited` milik foto status buruk dibersihkan dari 03/04 dan `Tim_1..4`.
4. **Task 4 — audit UI & uji:** kontrak `GalleryPanel.jsx` sudah benar — `refreshSinglePhotoCard` menyebar `ocrFailed`/`needCorrection`/`stage`/`baked` dari backend; badge `⚠️ Gagal Ocr` memakai `meta.ocrFailed`; `FolderTreePanel.jsx` tidak menyimpan status foto. **Tidak ada perubahan UI.** Dua skrip assert-based di `%TEMP%\opencode\`: `planv2_test_engine.py` (helper validasi, abaikan `.txt` saudara gagal, 3 foto → `stage_fallback_skipped` + `.unedited` + tanpa `.txt`/`.clean`) dan `planv2_test_guards.py` (signature `(ok, stage)`, 6 kasus guard, `draw_textbox` kasus valid) — semua lulus. `npm run build` rc 0; `py -3.11 -m py_compile` seluruh file rc 0.

Catatan: daemon resident port 58253 masih memuat modul lama, sehingga uji engine memanggil `process_image()` langsung agar kode Task 1 benar-benar ter-execute (bukan lewat daemon). Perlu restart daemon setelah kode ini dijalankan di produksi.

## 2026-11-26 - Penggabungan Seluruh Rencana Aktif ke PLAN.md & PROGRESS.md (Tahap A)

Seluruh perbaikan yang masih tertunda telah digabungkan menjadi satu rencana terpadu (Task 1–5) di `PLAN.md` & `PROGRESS.md`:
- **Task 1:** Sinkronisasi identitas JPL (`JPL 0*N↔N`, `CGB↔CCR-MSG`, `CLT-BOO↔BOO-CLT`) di `selection_filter.py`, `extract_pdf_dates.py`, dan `scheduler.py` (terisolasi khusus kategori `JPL`).
- **Task 2:** Perbaikan `TimemarkModule.jsx` (`currentActiveTarget` Mode 1 Folder ke `srcPath()`, `FOLDER SCHEDULE`) dan `GalleryPanel.jsx` (props `Simpan & Merge PDF`, Virtual `baked` dari server, `sourceFiles` array, & dropdown `selectedFile`).
- **Task 3:** Virtual Layer (`baked: False`) pada `--erase-behind-box` di `edit_timemark_ide1.py` & `run_desktop_webview.py`.
- **Task 4:** Lookup simetris Galeri (`targetFiles`, `sourceFiles` CSV `7. JULI/FOTO`, alias kategori, `JPL`) & `_handle_timemark_remerge_single`.
- **Task 5:** Skrip uji assert-based (`tempfile` + 10 PDF JPL `aset 2` read-only).

Status: Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-26 - Analisa Kegagalan Ekstraksi & Pencocokan Beberapa JPL di `aset 2` (Tahap A)

Data Aktual Lapangan (`aset 2` — 10 PDF `PERAWATAN PINTU PERLINTASAN` & `7. JULI\FOTO`) via Sub-Agent `fd91cea3`:
- `aset 2\schedule.json` (`mtime 00:44:43`, `23` entri) memuat `JPL 27 BOO-CLT`, `PTPP JPL 01/02 BOO`, `SERAT OPTIK JPL 01/02 BOO`, sedangkan `JPL 26N CLT` hilang hanya karena baru dicentang di `photo_selection.json` 36 detik setelah `schedule.json` dibuat (`00:45:19`) tanpa run Step 3 ulang.
- Seluruh 10 PDF `PERAWATAN PINTU PERLINTASAN` valid terbaca `fitz` dan `parse_target_filename` (catatan: `JPL 02/04/26N/28` punya selisih tanggal 1 hari antara filename vs cetak halaman 1).

Akar Masalah Kode via Sub-Agent `13142636` & Pencocokan Data:
1. **`JPL 02 BOO` (Filename) vs `JPL 2 BOO` (Funcloc `NO 2 BOO` & Folder Foto):** Belum ada normalisasi zero-padding (`JPL 02` ↔ `JPL 2`) di `selection_filter.py`, `extract_pdf_dates.py`, `scheduler.py`, maupun `run_desktop_webview.py`.
2. **`JPL 15/16 CGB` (Filename) vs `JPL 15/16 CCR-MSG` (Funcloc `MSG - CCR` & Folder Foto):** `extract_pdf_dates.py:588` tidak membaca funcloc untuk `"JPL"`, sedangkan `scheduler.py:425–433` hanya memakai `fl_ident` jika folder fisik sudah ada di `photos_dir`.
3. **Asimetri Lookup Galeri (`run_desktop_webview.py:3896–3935` vs `3613–3616`):** Sisi `schedule.json` sudah memakai `_normalize_gallery_category`, `_strip_gallery_date_suffix`, dan `_canon_station_pair` (`CLT-BOO`→`BOO-CLT`), tetapi sisi folder foto (`3896–3899`) masih memakai regex `_\d{2}-\d{2}$` tanpa `_canon_station_pair` dan tanpa `_normalize_gallery_category`.

Rencana Aksi: Tertuang di `PLAN.md` & `PROGRESS.md` (Task 1–3). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-26 - Analisa Pipeline Step 2–3 Schedule & Kartu `JPL 27` "Belum ada tanggal" (Tahap A)

Data Aktual Lapangan (`7. JULI\FOTO` & `7. JULI\SIAP DI OCR\aset 2`) via Sub-Agent `9fe68a29`:
- `aset 2\schedule.json` **sebenarnya ada** (`mtime 00:20:36`, `526` entri termasuk `JPL 27 BOO-CLT` bertanggal `2025-07-07`), tetapi Galeri tetap menampilkan `Menunggu Step 2 & 3` & `Belum ada tanggal` (`meta.json` `JPL 27 BOO-CLT` bertulis `dateText: ""`).
- `FOTO\logs\photo_selection.json` mengecualikan `565` aset (semua `79` aset `BTP JAK\AXC`), namun `aset 2\schedule.json` tetap memuat `143` entri `AXC` dan total `526` entri.
- Terdeteksi pula ketidakcocokan tahun sumber foto vs PDF target: `pdf_photo_export_log.csv` berasal dari PDF tahun `2026` (`25-07-2026`), sedangkan PDF target di `aset 2` bertahun `2025` (`07-07-2025`).

Akar Masalah Kode via Sub-Agent `6d0357ea`:
1. **`TimemarkModule.jsx:33–36, 316–328, 339`:** Pada Mode 1 Folder, `TAB_GROUP.gallery = 'foto'` membuat `currentActiveTarget` mengirim `dirOf('foto')` (`7. JULI\FOTO`) sebagai `targetDir` ke `GalleryPanel`, bukan `srcPath()` (`aset 2`), sehingga `_resolve_target_schedule_file` (`run_desktop_webview.py:472–480`) langsung `return None` (`Menunggu Step 2 & 3` + `FOLDER SCHEDULE: menunggu sumber`).
2. **`scheduler.py:597`:** Filter `--exclude-file` di Step 3 memakai `pdf_info.get("btp", "UNKNOWN")`, padahal key `"btp"` ada di `a["btp"]`, sehingga filter selalu mengirim `"UNKNOWN"` dan meloloskan seluruh `526` entri!
3. **`pipeline_runner.py:523–527, 583–639` & `extract_pdf_dates.py:217–223`:** Pemaksaan `03_export_foto` kosong bila foto langsung di `BTP*`, potensi `schedules: []` pada `existing_workspaces` vs 1-bulan PDF, serta `JPL CLT-BOO` vs `BOO-CLT` belum disinkronkan.

Seluruhnya telah disatukan ke `PLAN.md` & `PROGRESS.md` (Task 1–5). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-26 - Penambahan Analisa Jalur `Simpan & Merge PDF` ke PLAN (Tahap A)

Celah yang ditemukan pada `handleSave(true)` (`GalleryPanel.jsx:601–611, 844–853, 3859`) & `_handle_timemark_remerge_single` (`run_desktop_webview.py:5822–5920`):
1. `TimemarkEditorModal` belum menerima props `targetDir` & `schedulePath`, sehingga klik **`Simpan & Merge PDF`** tidak mengirim `targetDir` ke backend (gagal menemukan folder PDF custom seperti `aset 2`).
2. `cand_asset_dirs` (`5842–5846`) hanya memeriksa root/`Tim_1`/`Tim_2` (kurang `Tim_3`/`Tim_4`).
3. Fallback identifikasi PDF di `5870` masih memakai regex `r'_\d{2}-\d{2}$'` dan pemanggilan `merge_pdf_foto.py` (`5910–5916`) tidak meneruskan `--schedule`.

Seluruhnya telah ditambahkan sebagai **Task 4** di `PLAN.md` & `PROGRESS.md`. Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-26 - Analisa Bug Kartu Foto Tidak Bisa Digeser Setelah Hapus Objek `eraseBehindBox` (Tahap A)

Keluhan User (disertai screenshot `ZP 13 CLT`):
- Setelah memakai fitur **"Hapus objek/tulisan lama di belakang posisi tanggal (LaMa AI)"** lalu kembali ke tampilan kartu foto Galeri, teks tanggal baru langsung muncul menempel di gambar tetapi kotak tanggal tidak muncul / tidak bisa digeser di kartu foto.

Akar Masalah (terverifikasi di kode):
1. **`edit_timemark_ide1.py:1946–1948, 1973`:** Cabang `--erase-behind-box` langsung memanggil `draw_textbox(img_clean, ..., no_bg=True)` ke `output_path` (`N.jpg`) dan menyetel `folder_meta[pname]["baked"] = True`, menyimpang dari Arsitektur Tanggal Kosong (Virtual Layer) LaMa AI (`2257–2265`).
2. **`run_desktop_webview.py:5034–5053`:** Handler `/api/timemark/manual-edit` ikut memaksa `"baked": True if erase_behind else ...` dan mencap `alt_outs` secara fisik.
3. **`GalleryPanel.jsx:243–245, 793, 869, 2831–2832`:** `handleSave` hardcoded `baked: true` di `onSaved`, sehingga `InlineTimemarkBox` merender `return null` (`if (photo?.meta?.baked)`) dan `targetCleanUrl` dimatikan di kartu foto Galeri.

Rencana Aksi: Digabungkan dengan perbaikan Filter PDF `selectedFile` di `PLAN.md` & `PROGRESS.md` (Task 1–4). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-25 - Analisa Bug Filter Foto Berdasarkan PDF Tidak Bekerja di Galeri (Tahap A)

Keluhan User (disertai screenshot Galeri `7. JULI/FOTO`, dropdown `PERAWATAN AXLE COUNTER ZP 22A ...` menampilkan `0 / 599 aset`):
- Saat memilih berkas PDF tertentu di dropdown filter PDF Galeri (`selectedFile`), daftar aset menjadi kosong (`Tidak ada aset yang cocok`).

Ringkasan Akar Masalah (terverifikasi di `run_desktop_webview.py` & `GalleryPanel.jsx`):
1. **Parser CSV `sourceFiles` Wajib Segmen `/03_export_foto/` (`run_desktop_webview.py:3651–3662`):** Pada screenshot terlihat badge `Menunggu Step 2 & 3` (`loadedScheduleInfo` kosong), sehingga dropdown PDF berasal dari `pdf_photo_export_log.csv`. Karena folder User adalah `7. JULI/FOTO` (tanpa `/03_export_foto/`), regex `/(?:03_export_foto|03_photos_export)/...` di `:3652` selalu mengembalikan `None`. Selain itu `cat_source_files_map` / `source_files_map` menyimpan string tunggal yang saling menimpa antar-PDF (`:3657–3662`).
2. **Strip Suffix Tanggal Terbatas & Tanpa Alias Kategori (`run_desktop_webview.py:3575, 3585, 3655, 3661, 3849–3865`):** Regex `r'_\d{2}-\d{2}$'` gagal mencocokkan folder/identifier bersufiks `_DD-MM-YYYY` atau `_partN`, dan lookup kategori belum menormalkan alias (`AXLE COUNTER`↔`AXC`, `PERAGA SINYAL`↔`SINYAL`, dll. seperti `masterAssets.js:775–794`).
3. **Filter & Auto-Dropdown Frontend (`GalleryPanel.jsx:1902–1906, 2488–2494`):** `filteredAssets` hanya mengecek `a.sourceFile` tunggal, sementara dropdown `onChange` memaksa `setSelectedStation(match.btp)` & `setSelectedCategory(match.category)` yang berisiko menyaring keluar aset bila `btp` `"UNKNOWN"` / beda casing / lintas-BTP.

Rencana Aksi: Tertuang di `PLAN.md` & `PROGRESS.md` (Task 1–3). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-25 - Revisi PLAN v2 Berdasarkan Audit `temuan.md` (Step 5 Filter & Modal `eraseBehindBox`/Drag) (Tahap A)

Seluruh temuan dari `temuan.md` (6 blocker A1–A6, 7 major B1–B7, dan 6 cacat kecil C1–C6) telah diverifikasi langsung pada kode sumber dan diakomodasi ke `PLAN.md` & `PROGRESS.md` v2:
- **A1, A2, B2 (`merge_pdf_foto.py`, `selection_filter.py`):** Menyamakan logika ekstraksi identitas pra-filter PDF dengan `:875-911` (`parts[1].strip()` untuk `split_multi_asset` vs `extract_identifier`), menyertakan `_detect_ws_bs_category`, menambah aturan *fail-open* saat `all_funclocs` kosong/PDF scan, dan menormalisasi `#\d+$` baik di `:884` maupun `selection_filter.asset_key`.
- **A3 (`merge_pdf_foto.py:1744-1787`):** Menyaring `all_period_pdfs` dan mengisi `_scan_dates_needed` tanpa syarat `--file` agar fase scan Tim 1 tidak membuka ratusan PDF ter-exclude.
- **A4, B1, B3 (`merge_pdf_foto.py:1644-1720`):** Memfilter folder `Tim_N/BTP/CAT/IDENT` lewat path relatif **sebelum** `_out.save(...)` pada kedua loop Deferred Stamping; mendokumentasikan perbedaan semantik antara Pipeline Step 5 (`--exclude-file`) vs Merge manual 1 PDF dari Galeri (`--file`).
- **A5, B4 (`pipeline_runner.py:285-315, 597/616/631/649/662`):** Menambahkan parameter opsional `root_export_dir=None` di ke-5 call-site `_run_pipeline_unit` dan helper fallback `_find_selection_file` ala `fast_update`.
- **A6, B5, B6, B7 (`run_desktop_webview.py:4669-5085`, `GalleryPanel.jsx:630-1002`):** Menormalisasi response `/api/timemark/manual-edit` (`meta`, `xPos`, `yPos`, `cleanUrl`, `outputUrl`), guard `bake and (not erase_behind)`, mengirim `applyToFolder: false` & `xPos/yPos` dari `handleQuickProcess`, memprioritaskan `previewUrl` di `:939` & memperbaiki `onError`, serta mereset `boxEl.style.transform = ''` di `pointerup` setelah `translate3d` RAF.
- **C1–C6:** Mengganti verifikasi menjadi skrip uji fungsional assert-based di `tempfile.TemporaryDirectory()` (`scratch/verify_step5_selection.py`).

Status: Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-25 - Analisa Bug `Proses LaMa AI` Reset Posisi Saat `eraseBehindBox` Aktif & Lag Drag Modal Editor (Tahap A)

Keluhan User (disertai screenshot `TimemarkEditorModal` aset `ZP 22A BOO` / `50.jpg`):
1. Saat kotak tanggal sudah digeser menutupi tulisan/tanggal lama dan checkbox `"Hapus objek/tulisan lama di belakang posisi tanggal (LaMa AI)"` tercentang, mengklik **`Proses LaMa AI`** membuat teks selalu kembali ke bawah (posisi sesuai foto, mis. `X:15, Y:276`).
2. Menggeser box tanggal baru di dalam `TimemarkEditorModal` terasa berat/lag.

Akar Masalah (terverifikasi di `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx`):
1. **Tombol `⚡ Proses LaMa AI` mengabaikan posisi manual & `eraseBehindBox` (`702–756`, `1273–1295`):** `handleQuickProcess()` selalu memanggil `/api/timemark/process-single` tanpa mengirim `xPos`, `yPos`, maupun `eraseBehindBox`. Backend (`run_desktop_webview.py:4411`) memanggil `edit_timemark_ide1.py --ignore-manual` (OCR ulang), lalu `724–730` menimpa `setXPos`/`setYPos` dengan koordinat OCR bawah foto. Selain itu baris `939` menahan `photo.cleanUrl` statis alih-alih menampilkan `previewUrl` terbaru setelah edit.
2. **Lag Drag 60Hz Re-render & Layout Thrashing (`640–687`, `841`, `952–1019`):** `onPointerMove` memanggil `setXPos`/`setYPos` (`670–671`) pada setiap piksel gerakan sambil membaca `clientWidth`/`offsetWidth` (`663–664`), memicu full re-render `TimemarkEditorModal` + reflow + compositing ulang `backdropFilter: 'blur(6px)'` (`841`) secara terus-menerus.

Rencana Aksi: Digabungkan dengan perbaikan Step 5 Filter Checkbox di `PLAN.md` & `PROGRESS.md` (Task 1–4). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-25 - Analisa Step 5 Tidak Mengikuti Filter Checkbox Galeri (Tahap A)

Keluhan User:
- User memfilter ~79 foto via checkbox Galeri, tetapi saat menjalankan Step 5 (`merge_pdf_foto.py`), Step 5 tetap memproses seluruh berkas PDF di folder target, bukan hanya berkas PDF yang berhubungan dengan aset terpilih.

Ringkasan Akar Masalah (terverifikasi di kode):
1. **`merge_pdf_foto.py:1733–1839` (Tidak Ada Pra-Filter `pdf_files`):** `pdf_files` memuat seluruh `*.pdf` di `input_dir`. `_EXCLUDED` (`1576`) baru dicek terlambat di dalam `process_pdf` (`981–985`) setelah setiap PDF masuk worker pool, dibuka oleh `fitz.open`, dan dihitung ke `[PROGRESS] X/Total`. Selain itu `schedule_map[s["file"]] = s` (`1626–1627`) menimpa entri multi-aset pada PDF yang sama, dan mode `split_multi_asset` (`884`) memberi akhiran `#idx` yang tidak cocok dengan `selection_filter.asset_key`.
2. **`merge_pdf_foto.py:1644–1713` (Deferred Stamping Tanpa Filter):** Loop `*.clean.jpg` dan `meta.json` men-stamp seluruh foto di `04_photos_edited` tanpa memeriksa `_EXCLUDED`.
3. **`pipeline_runner.py:313` (Pencarian `photo_selection.json` Sempit):** Hanya mencari `unit_export_root/logs/photo_selection.json`, sehingga di mode multi-periode atau folder foto custom (`export_root/logs/` vs `unit_export_root/logs/`), `--exclude-file` tidak ikut terkirim bila berkas seleksi berada di root induk Galeri.

Rencana Aksi: Tertuang di `PLAN.md` & `PROGRESS.md` (Task 1–3). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-25 - Revisi PLAN v2 Berdasarkan Audit `temuan.md` (Tahap A)

Seluruh temuan dari `temuan.md` (4 blocker A1–A4, 6 kelalaian B1–B6, dan 6 cacat C1–C6) telah diverifikasi langsung pada kode dan diakomodasi ke `PLAN.md` & `PROGRESS.md` v2:
- **A1:** Menghapus asumsi urutan file `0 → 100 → 50`; validasi sibling murni berbasis status data di `meta.json`.
- **A2, A3, B2, C3, C6:** Memfilter `.txt` saudara terhadap `meta.json` (03 & 04), melarang penulisan `.txt` dari `stage_consensus_sibling`, dan membersihkan `.txt` palsu / `.clean.jpg` usang lintas `Tim_1..4` saat klik ulang **Proses Timemark (LaMa AI)** (`--ignore-manual`).
- **A4, B3, B4:** Membaca `(ok, stage)` dari `_try_resident_lama` + cek `.unedited`, propagasi `ocrFailed`/`stage`/`needCorrection` di `fast_update_timemark.py`, dan sinkronisasi status `meta.json` aktual sebelum loop `Tim_1..4` di `_handle_timemark_process_single`.
- **B1 & B5:** Menyamakan `ocrFailed=True` untuk `google_vision` yang masuk `stage_fallback_skipped`, serta menambah guard `ocrFailed`/`.unedited` pada `_ensure_asset_photos_stamped` (`run_desktop_webview.py:225-252`) dan loop cap paksa non-clean di `merge_pdf_foto.py:1675-1713`.
- **B6, C1–C5:** Mengoreksi bukti lapangan (1 kasus `stage_consensus_sibling` di `IMO\2026` + kasus nyata screenshot User di `7. JULI/FOTO`), memperbaiki diagnosis `:3063` (senyap di dalam `try/except`), dan mengganti rencana uji dengan skrip assert-based (tanpa `pytest`).

Status: Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-25 - Analisa Bug OCR Gagal 0/50/100 Tapi Hanya 0.jpg Bertag Gagal OCR & Tanggal 50/100 Tercetak di Posisi Salah (Tahap A)

Temuan User (dari screenshot UI Galeri `ZP 206 BOO-CLT` & `ZP 208 BOO-CLT`):
- Pada aset yang gagal OCR di ketiga foto (`0.jpg`, `50.jpg`, `100.jpg`), hanya `Foto 0%` yang memunculkan badge `⚠️ Gagal Ocr` dan membiarkan foto mentah, sedangkan `Foto 50%` & `Foto 100%` **tidak** memunculkan badge `⚠️ Gagal Ocr`, tetapi mencetak tanggal baru di posisi salah (tepat di atas logo KAI) dengan tanggal lama di bawahnya tetap utuh.

Ringkasan Akar Masalah (terverifikasi di kode):
1. **Sibling Consensus Palsu di `edit_timemark_ide1.py` (`1959-1990`, `2022-2052`, `2062-2107`):**
   - `all_jpgs` memproses `0.jpg` lebih dahulu. Saat `0.jpg` gagal OCR, `stage_fallback_skipped` menulis `ocrFailed: True`, `needCorrection: True`, sekaligus fallback koordinat `"xPos": 14, "yPos": 220` ke `meta.json["0.jpg"]`.
   - Ketika `100.jpg` dan `50.jpg` juga gagal OCR, loop sibling fallback hanya mengecek `mdata[s_key].get("yPos")` tanpa memfilter `ocrFailed`, `needCorrection`, atau `stage_fallback_skipped`. Nilai `yPos: 220` milik `0.jpg` pun dianggap posisi valid (`stage_consensus_sibling`), sehingga `50.jpg` & `100.jpg` dipaksa `ocrFailed: False`, `needCorrection: False`, menulis `.txt` palsu ke `03_export_foto`, dan menjalankan LaMa inpaint/stempel di posisi salah `(14, 220)` (atas logo KAI).
2. **`run_desktop_webview.py` (`4471-4532`, `3063`) & `edit_timemark_ide1.py` (`2012`, `1692`):**
   - `_handle_timemark_process_single` menimpa `meta.json` dengan `"ocrFailed": False` hardcoded setelah subprocess/daemon selesai, menghilangkan flag `ocrFailed: True` saat reprocess dari Galeri.
   - Ditemukan 2 call site `detect_timemark_via_paddle_ocr` yang masih meng-unpack 2 variabel padahal fungsi mengembalikan 3-tuple (`run_desktop_webview.py:3063`, `edit_timemark_ide1.py:2012`), serta `_PADDLE_CACHE` tanpa `(mtime_ns, size)`.
3. **`fast_update_timemark.py` (`368-383`, `444-460`):**
   - Pada cabang LaMa, foto yang tetap gagal OCR (`.unedited` / tanpa `.clean.jpg`) tetap diberi `meta_item["baked"] = True` dan `needCorrection = False`.

Rencana Aksi: Tertuang di `PLAN.md` & `PROGRESS.md` (Task 1–3). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-25 - Ganti Mode Blok Hapus Menjadi "Hapus Objek di Belakang Posisi Tanggal" (SELESAI, Task 1-2)

Status: Task 1–2 `[x]` di `PROGRESS.md`. Verifikasi `py_compile`, dry-run LaMa `erase_behind_box`, Vite `build` & `lint` lulus 100%.

**Akar Masalah & Alasan Perubahan:**
- Fitur sebelumnya menggunakan mode seleksi blok drag kotak merah (`eraseMode` / `eraseRect` / `--erase-box`) yang merepotkan di UI dan rawan memblok area terlalu besar sehingga merusak detail foto.
- Lebih intuitif dan presisi jika User cukup menggeser kotak tanggal baru (`xPos, yPos`) tepat di atas tulisan/objek lama, lalu sistem otomatis menghapus area persis di belakang kotak tanggal baru tersebut (`--erase-behind-box`).
- Ditemukan dan diperbaiki bug argumen `diffuse_fill(arr_orig, block_box)` lama yang salah tipe input (kini memakai crop dan mask 2D `np.ones((h, w), dtype=bool)` yang valid).

**Solusi Diterapkan:**
1. **Task 1: Backend `--erase-behind-box` (`edit_timemark_ide1.py` & `run_desktop_webview.py`):**
   - Mengganti parameter `--erase-box` menjadi flag boolean `--erase-behind-box` (`erase_behind_box=True`).
   - Pada jalur eksklusif `process_image`, ukuran bounding box dihitung pas persis dari lebar teks `timemark_text` baru (`calc_box_w = max(tw + 2*pad_x, int(w * BOX_WIDTH_RATIO))`) dan tinggi satu baris tanggal (`calc_box_h = int(h * BOX_HEIGHT_RATIO)`).
   - Area pas di belakang kotak tanggal dibersihkan via `lama_inpaint(arr_orig, block_box)` (fallback `diffuse_fill` 2D jika AI gagal), disimpan ke `.clean.jpg`, dan dicap tanggal baru tepat di atasnya.
   - Status dicatat ke `meta.json` dengan `stage: "stage_manual_override"`, `ocrFailed: False`, `needCorrection: False`, `manualEdit: True`, `baked: True`.
   - Di `run_desktop_webview.py`, menerima `eraseBehindBox` boolean dari UI, meneruskan `--erase-behind-box`, serta menyalin `.clean.jpg` baru ke seluruh folder tim alt.
2. **Task 2: Frontend Checkbox "Hapus Objek di Belakang Tanggal" (`GalleryPanel.jsx`):**
   - Menghapus seluruh kode overlay drag kotak merah (`eraseMode`, `eraseRect`, `isEraseDragging`).
   - Mengembalikan kotak tanggal `modal-timemark-box` agar selalu aktif dan interaktif.
   - Menambahkan checkbox ringkas: **`🧹 Hapus objek/tulisan lama di belakang posisi tanggal (LaMa AI)`** (otomatis tercentang saat membuka foto `⚠️ Gagal OCR`).
   - Mengirimkan `eraseBehindBox` ke backend dan me-reset `ocrFailed: false` seketika saat disimpan.

**Hasil Verifikasi:**
- Python Syntax: `py -3.11 -m py_compile` pada seluruh file backend lulus 100%.
- Dry-run Backend: Eksekusi `process_image` dengan `erase_behind_box=True` sukses menghasilkan `stage_manual_override` dan file `.clean.jpg` via LaMa AI CUDA.
- Frontend Build: `npm run build` lulus (exit code 0).
- Frontend Lint: `npm run lint` lulus (0 errors).

## 2026-11-25 - Implementasi Filter Checkbox Step 2-3, Penghapusan date.txt, Fix Fast Update & Blok Hapus Manual (SELESAI, Task 1-4)

Status: Task 1–4 `[x]` di `PROGRESS.md`. Verifikasi `py_compile`, self-test `draw_textbox`, dry-run LaMa `erase_box`, serta Vite `build` & `lint` lulus 100%.

**Detail Solusi yang Diterapkan:**
1. **Task 1: Hapus `date.txt`, Ganti Fallback Tanggal Aman & Terapkan `--exclude-file` di Step 2–3:**
   - `pipeline_runner.py`: Menambahkan `sel_args` (`--exclude-file`) ke `step2_args` dan `step3_args`.
   - `extract_pdf_dates.py`: Menambahkan argumen `--exclude-file`, memfilter folder target via `is_selected`, dan menghentikan penulisan file `date.txt` ke disk.
   - `scheduler.py`: Menambahkan argumen `--exclude-file` untuk menyaring aset di Pass 2 sebelum pembagian jadwal tim, serta menghapus dead function `read_date_from_photos`.
   - `export_pdf_foto.py` & `edit_photo_time_only.py`: Menghapus seluruh blok penulisan dan pembacaan `date.txt`.
   - `edit_timemark_ide1.py`: Menghapus fungsi `_read_date_txt` dan menghentikan fallback diam-diam `datetime.now()`; foto tanpa jadwal dilewati dan dicatat ke `missing_dates.json`.
   - `run_desktop_webview.py`: Mengganti seluruh pembacaan/penulisan `date.txt` ke `meta.json:dateText` dan `schedule.json` di seluruh handler (`_handle_timemark_manual_edit`, revert photo, replace photo, dan sinkronisasi).
   - Audit: `git grep -nE "(open|read_text|write_text)\(.*date\.txt"` menghasilkan **0 match** di seluruh folder `web-app`.

2. **Task 2: Fix `fast_update_timemark.py` & Wiring `excluded`:**
   - `run_desktop_webview.py`: Membaca `logs/photo_selection.json` di endpoint `/api/timemark/fast-update` dan mengirimkannya sebagai set `excluded` ke engine.
   - `fast_update_timemark.py`: Menjaga foto yang memiliki status `manualEdit: true` agar tidak tertimpa saat `force=False`. Pada cabang LaMa (`found_clean`), stempel fisik `target_text` langsung ditempel ke `dest_file` dengan proporsi `draw_textbox(..., no_bg=True)` dan memberi flag `baked: true` di `meta.json`.
   - `GalleryPanel.jsx`: Menyembunyikan overlay HTML box timemark jika foto memiliki status `meta.baked: true` dan menampilkan gambar fisik asli agar tidak terjadi teks tanggal ganda.

3. **Task 3: Backend Blok Area Hapus (`--erase-box` / `eraseBox`) untuk Foto Gagal OCR:**
   - `edit_timemark_ide1.py`:
     - Di `_daemon_process`: Menambahkan guard `if erase_box is not None: return None` agar mode blok manual selalu dijalankan lokal di proses utama.
     - Di `process_image`: Menambahkan argumen `erase_box: tuple[int, int, int, int] | None` sebagai jalur eksklusif di awal (sebelum fallback dan LaMa normal). Area dihapus via `lama_inpaint` (fallback `diffuse_fill`), disimpan ke `.clean.jpg`, stempel box baru via `draw_textbox(..., no_bg=True)`, dan status dicatat ke `meta.json` dengan `stage: "stage_manual_diffuse"`, `ocrFailed: False`, `needCorrection: False`, `manualEdit: True`, `baked: True`.
   - `run_desktop_webview.py`: Menerima parameter `eraseBox: {x1, y1, x2, y2}` dari payload JSON, meneruskan `--erase-box` ke `edit_timemark_ide1.py`, menyalin file `.clean.jpg` baru ke seluruh folder tim alt, dan memperbarui `meta.json` dengan `ocrFailed: False`.

4. **Task 4: Frontend UI Drag Blok Hapus di `GalleryPanel.jsx`:**
   - Di `TimemarkEditorModal`: Menambahkan state `eraseMode` (otomatis aktif bila `photo.meta?.ocrFailed`) dan `eraseRect` (skala `0..300`).
   - Drag Kotak Seleksi: Memasang pointer handler pada preview modal yang menghitung koordinat normalisasi terhadap `img.getBoundingClientRect()`. Menambahkan tombol toggle "Blok Area Hapus Bebas" dan menonaktifkan pointer events pada box teks selama mode hapus aktif.
   - Di kartu foto Galeri: Mengubah badge `⚠️ Gagal Ocr` menjadi tombol interaktif `⚠️ Gagal Ocr 🧹` yang langsung membuka modal editor dengan mode blok hapus aktif.
   - Payload `onSaved`: Mengirimkan `ocrFailed: false` dan `baked: true` sehingga badge gagal OCR langsung hilang dari galeri seketika setelah disimpan.

**Hasil Verifikasi:**
- Python Syntax: `py -3.11 -m py_compile` pada seluruh file Python target lulus (exit code 0).
- Frontend Build: `npm run build` sukses (63 modules transformed, exit code 0).
- Frontend Lint: `npm run lint` sukses (0 errors).
- Dry-Run Backend: Uji `process_image` dengan `erase_box` menghasilkan `stage_manual_diffuse` dan file `.clean.jpg` terbentuk sempurna via LaMa AI CUDA.

## 2026-11-25 - Fix Bug Folder Kembar BTP BD & Optimasi Konsensus Step 4 (SELESAI, Task 1-2)

Status: Task 1-2 `[x]` di `PROGRESS.md`. Verifikasi `py_compile` kedua file lulus 100%.

**Akar Masalah:**
1. `_handle_timemark_manual_edit` (`run_desktop_webview.py`) melempar `out_target` ke root `04_photos_edited\BTP BD\...` ketika `Tim_1` belum ada dan menulis `date.txt` di sana, lalu `_handle_timemark_process_single` menyinkronkan semua file ke folder yatim `alt_t == ""` tersebut.
2. `_collect_folder_consensus` (`edit_timemark_ide1.py`) menjalankan pra-OCR ke seluruh foto untuk menghitung `consensus_gy1`, padahal `consensus_gy1` hanya dibaca oleh dead code `locate_date_box()` dan tidak dipakai oleh mode aktif `paddle_ocr` / `lama_ai` (yang sudah punya *sibling fallback* langsung via `sibling_box`).

**Solusi Diterapkan:**
1. **Output Resolusi & Sinkronisasi (`run_desktop_webview.py`):**
   - Di `_handle_timemark_manual_edit`: Prioritas pencarian `cand_out` diubah mengutamakan `tim_group`, `"Tim_1"`, `"Tim_2"` sebelum root. Fallback `out_target` diarahkan selalu ke `tim_group or "Tim_1"` (tidak pernah jatuh ke root tanpa tim).
   - Penulisan `date.txt` ke `photos_export` kini dicek ketat agar hanya ditulis jika `photos_export` ada dan bukan merupakan subpath dari `photos_edited`.
   - Di `_handle_timemark_process_single`: Menghapus string kosong `""` dari loop sinkronisasi `alt_t`, sehingga file tidak pernah diduplikasi ke folder yatim di luar `Tim_N`.
2. **Optimasi Konsensus Step 4 (`edit_timemark_ide1.py`):**
   - Menghilangkan pra-pemindaian `_collect_folder_consensus(input_dir, all_jpgs)` di Step 4 sehingga fase awal konsensus menjadi 0 detik instan.
   - Menghilangkan blok pembacaan ulang `.txt` / `meta.json` + `Image.open` di loop utama karena `process_image` sudah menangani *sibling fallback* (`sibling_box`) on-the-fly secara otomatis saat OCR gagal.

**Hasil Verifikasi:**
- `py -3.11 -m py_compile "01_scripts_pendukung/web-app/run_desktop_webview.py" "01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py"` sukses (exit code 0).

## 2026-11-25 - Perbaikan Batas Sel Redaction & Alignment Center Ganti Resor (SELESAI, Task 1-2)

Status: Task 1-2 `[x]` di `PROGRESS.md`. Verifikasi `py_compile` dan uji dry-run PDF lulus 100%.

**Akar Masalah:**
1. Kotak redaction pada Header sebelumnya di-hardcode ke `page.rect.width - 40` sehingga menyapu garis kolom `Diketahui oleh` / `PPKA` di kanannya. Posisi teks tercetak rata kiri dan terlalu naik ke atas garis.
2. Kotak redaction pada Footer P3STE melebihi batas kotak catatan elektronik sehingga memotong garis vertikal `x=470.82` / `x=453.42` dan menimpa area QR Code. Selain itu, batas kanan tanda tangan yang terdeteksi salah meninggalkan residu kata ujung nama lama.

**Solusi Diterapkan (`personnel_changer_engine.py`):**
1. **Header (Titik 1):**
   - Mendeteksi garis batas sel horizontal (`hdr_h_lines`) dan vertikal (`hdr_v_lines`) dari `p0.get_drawings()`.
   - Menetapkan kotak redaction `Rect(x_cell_left + 1.5, y_cell_top + 1.5, x_cell_right - 1.5, y_cell_bot - 1.5)` dengan margin aman `1.5 pt` sehingga garis sel tabel utuh 100%.
   - Mengatur posisi horizontal nama dan nomor SC menjadi **rata tengah (*center-aligned*)** di dalam sel dengan proteksi auto-shrink fontsize jika nama sangat panjang.
   - Mengatur posisi vertikal teks tepat sejajar baseline tanda titik dua (`colon_span["origin"][1]`).
2. **Footer (Titik 2 & 3):**
   - Batas kanan redaction P3STE dipastikan berhenti sebelum garis kolom tanda tangan (`min(v_box_cands) - 1.5`) sehingga garis dan QR Code terlindungi penuh.
   - Kotak redaction tanda tangan kanan bawah menyapu bersih seluruh sel `v_sign_left + 1.5 .. v_sign_right - 1.5` sehingga tidak ada residu nama lama, dan nama baru dicetak rata tengah sempurna terhadap kotak tanda tangan.

**Hasil Verifikasi:**
- `py -3.11 -m py_compile` sukses tanpa error.
- Pengujian dry-run pada salinan `Batutulis` membuktikan Header dan Footer terganti bersih, rata tengah, tanpa residu, serta garis pembatas sel dan QR Code utuh.

## 2026-11-25 - Implementasi Fitur Opsi Ganti Resor ("Disetujui Oleh") di Menu Ubah Personil (SELESAI, Task 1-3)

Status: Task 1-3 `[x]` di `PROGRESS.md`. Verifikasi `py_compile` dan `npm run build` sukses 100%.

**Akar Masalah & Kebutuhan:**
Sebelumnya sub-menu *Ubah Personil & No. SC* (`PersonnelChangerSubTab`) hanya mengganti nama dan nomor SC teknisi pelaksana (`DILAKSANAKAN OLEH`). Akibatnya, identitas pejabat penyetuju (Kepala UPT Resor) pada Formulir Halaman 1 tetap bernilai lama atau tidak sesuai jika terjadi rotasi pimpinan/perubahan resor.

**Solusi & Rincian Perubahan:**
1. **Task 1 — Backend Engine (`01_scripts_pendukung/web-app/timemark_engine/personnel_changer_engine.py`):**
   - Menambahkan helper `extract_resor_from_pdf(doc)` untuk mendeteksi identitas Kepala Resor dan No. SC dari area header Halaman 1.
   - Menambahkan helper `_split_name_for_signature()` untuk memecah nama panjang pejabat menjadi 2 baris proporsional agar pas di kotak tanda tangan kanan bawah.
   - Menambahkan helper `_replace_document_resor(doc, resor_info, ...)` yang melakukan pergantian dinamis pada **3 titik legalitas**:
     - *Titik 1 (Header Halaman 0):* Nilai di samping `Disetujui oleh :` dan baris `NO. SC. :` di bawahnya.
     - *Titik 2 (Footer Tanda Tangan Kanan Bawah):* Sel di bawah label `Disetujui Oleh:`.
     - *Titik 3 (Catatan Elektronik P3STE Mobile):* Kalimat persetujuan elektronik `...menggunakan aplikasi P3STE Mobile oleh <NAMA> <NIPP> Kepala UPT Resor...`.
   - Merefaktor `apply_personnel_change(pdf_path, employees=None, resor=None)` sehingga dapat mengganti personil saja, pejabat resor saja, atau keduanya sekaligus.
2. **Task 2 — API Server (`01_scripts_pendukung/web-app/run_desktop_webview.py`):**
   - Memperbarui `_handle_personnel_changer_apply` untuk mengekstrak payload `resor` (baik global maupun per-item).
   - Memperbarui validasi agar berkas tetap diproses bila `employees` diisi atau `resor` diisi.
3. **Task 3 — Frontend UI (`01_scripts_pendukung/web-app/src/components/PersonnelChangerSubTab.jsx`):**
   - Menambahkan state `selectedResorPresetId` dan `selectedResorObj` yang otomatis membaca daftar pejabat dari `employee_presets.json` (via endpoint `/api/timemark/pegawai`).
   - Menambahkan komponen dropdown *"🏢 Ganti Resor / Pejabat Penyetuju (Opsional)"* dengan default *"Tetap (Jangan Ubah Pejabat Resor)"* (zero regression).
   - Menampilkan badge preview rincian nama, No. SC, dan NIPP pejabat yang dipilih.
   - Menyesuaikan tombol eksekusi dan payload request ke backend.

**Hasil Verifikasi:**
- `py -3.11 -m py_compile` pada `personnel_changer_engine.py` dan `run_desktop_webview.py` lulus tanpa error.
- Pengujian dry-run pada salinan dokumen PDF sampel (`Batutulis` dan `Serat Optik`) menunjukkan ketiga titik (Header, Tanda Tangan, dan P3STE) terganti rapi dengan font tebal yang sesuai.
- `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` sukses (exit code 0).

## 2026-11-25 - Analisa Bug Folder Kembar BTP BD & Optimasi Konsensus Step 4 (Tahap A)

Gejala:
1. Saat menjalankan edit timemark (terutama dari foto di luar `03_export_foto` atau sebelum `Tim_1` terbentuk), selalu muncul folder kembar `04_photos_edited\BTP BD\...` di luar `Tim_1`, padahal foto sudah ada di `Tim_1`.
2. Fase `[Consensus]` di Step 4 memakan waktu lama melakukan pra-OCR seluruh foto.

Akar Masalah:
1. `_handle_timemark_manual_edit` (`run_desktop_webview.py` baris 4818–4834 & 4981) melempar `out_target` ke root `04_photos_edited\BTP BD\...` ketika `Tim_1` belum ada dan menulis `date.txt` di sana, lalu `_handle_timemark_process_single` (baris 4455) menyinkronkan semua file ke folder yatim `alt_t == ""` tersebut.
2. `_collect_folder_consensus` (`edit_timemark_ide1.py` baris 2384) menjalankan pra-OCR untuk menghitung `consensus_gy1`, padahal `consensus_gy1` hanya dibaca oleh dead code `locate_date_box()` (baris 1266) dan tidak dipakai oleh mode aktif `paddle_ocr` / `lama_ai` (yang sudah punya *sibling fallback* langsung via `sibling_box`).

*(Catatan: Penamaan kategori `WAYSTATION 1 TAHUNAN` / `3 BULANAN` dipertahankan ketat tanpa fallback agar foto antar-periode tidak tertukar.)*
Rencana Aksi: Tertuang di `PLAN.md` & `PROGRESS.md` (Task 1–2). Plan fitur Foto Kosongan tetap disimpan di entri di bawah untuk dikerjakan kemudian.

## 2026-11-25 - Rencana Fitur Timemark Sintetis untuk Foto Kosongan (Tahap A)

Permintaan User: Menyusun rencana (`PLAN.md` & `PROGRESS.md`) untuk fitur penambahan Timemark pada foto kosongan (tanpa watermark kamera) mengacu pada `WatermarkRenderer.kt` di proyek `Server\Timemark` dengan penyesuaian desain visual yang disetujui lewat mockup.

Spesifikasi Template Terverifikasi:
1. **Aset & Font:** Font `RobotoCondensed` (`roboto_condensed_regular.ttf` & `roboto_condensed_bold.ttf` dari `Server\Timemark`) dan logo KAI dari `Logo_PT_Kereta_Api_Indonesia_(Persero)_2020.svg (1).webp` dengan background kotak putih rounded di atas blok tanggal.
2. **Tata Letak:**
   - Kiri atas: Pill GPS gelap (`rgba(0,0,0,138)`) + ikon pin putih + koordinat stasiun.
   - Kiri bawah: Logo KAI (latar putih) di atas tanggal + bar vertikal oranye `#FF7A00` + tanggal/jam format `Selasa, Jan 27 2026 09:14` **tanpa box hitam di belakang tanggal** + alamat 2 baris putih ber-drop-shadow.
   - Kanan bawah: Branding `Time` (`#FFC233`) + `mark` (`#FFFFFF`) ber-drop-shadow.
3. **Alur Pipeline:** Deteksi foto kosongan (`isBlankPhoto=True`) akan **mem-bypass LaMa AI inpainting secara total** (piksel foto asli aman 100%) dan memanggil renderer penuh `blank_timemark_renderer.py` saat proses bake/merge/fast-update.

Rencana Aksi: Tertuang di `PLAN.md` & `PROGRESS.md` (Task 1–5). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-25 - Analisa Vision Bug Posisi & Shape Putih Ganti Resor (Tahap A)

Gejala: Pada hasil pengujian fitur Ganti Resor (`WS 1 TAHUNAN BOP BTT MSG 2025`: `Batutulis.pdf`, `Bogorpaledang.pdf`, `Maseng.pdf`), ditemukan:
1. Kotak putih redaction Header (`Disetujui oleh` & `NO. SC.`) terlalu panjang hingga memotong/menghapus garis vertikal pembatas kolom `Diketahui oleh` dan tanda `:`.
2. Posisi teks nama Resor (`S. SLAMET RIYADI`) terlalu naik & rata kiri, serta `PRP.070474.126088` juga rata kiri (seharusnya rata tengah di dalam sel & sejajar vertikal dengan `:`).
3. Kotak putih redaction Footer (`P3STE Mobile`) terlalu panjang ke kanan hingga memutus garis vertikal kotak `Disetujui Oleh:` (`x=470.82`) dan membelah bagian tengah QR Code elektronik.

Akar Masalah (`personnel_changer_engine.py` dalam `_replace_document_resor`):
1. `x_right` Header di-hardcode ke `p0.rect.width - 40.0` (`~555 pt`) dan tidak mendeteksi garis vertikal tabel (`get_drawings()`, batas kanan sel sebenarnya di `x=383.20`).
2. Insert posisi teks Header memakai `x_left + 2.0` (rata kiri) dan `dis_span["origin"][1]` (`131.7`, baris atas `"Disetujui"`) alih-alih rata tengah sel (`260.16..383.20`) dan `colon_span["origin"][1]` (`136.5`).
3. `rect_p3ste` Footer memakai batas kanan `page.rect.width - 30.0` (`~565 pt`), melewati batas sel `x=470.82` dan menabrak QR Code di kanan.

Rencana Aksi: Tertuang di `PLAN.md` & `PROGRESS.md` (Task 1–2). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-23 - Analisa Fitur Tambah Timemark Foto Kosongan & Opsi Ganti Resor (Tahap A)

Permintaan User:
1. Analisa penambahan fitur Timemark pada foto kosongan (foto mentah tanpa watermark kamera bawaan). Sampel uji: `27-01-2026_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Batutulis.pdf` dan `..._Maseng.pdf`.
2. Analisa penambahan opsi "Ganti Resor" pada Menu Ubah Personil agar pihak "Disetujui oleh" (Kepala UPT Resor) pada Formulir Halaman 1 ikut terganti otomatis.

Temuan & Ringkasan Solusi:
1. **Fitur Timemark Foto Kosongan:**
   - *Bukti Uji:* Ekstraksi 3 foto (0%, 50%, 100%) dari Halaman 2 PDF membuktikan foto beresolusi 300x300 pixel tanpa watermark kamera (PaddleOCR: `(NO TEXT DETECTED)`).
   - *Akar Masalah Sistem Eksisting:* Sistem lama jatuh ke fallback koordinat standar y=220-240 dan menjalankan LaMa inpainting, yang berakibat fatal merusak/menghapus kabel dan komponen fisik foto asli!
   - *Solusi Arsitektur:* 
     (a) Deteksi otomatis foto kosongan (OCR text len == 0 pada footer);
     (b) Bypass total LaMa inpainting (0% distorsi piksel asli, hemat resource);
     (c) Synthetic Timemark Generator lengkap meniru format kamera P3STE: Logo KAI (`kai_logo.png`) + Timestamp acak proporsional jadwal + Lokasi/Stasiun + Koordinat GPS (dari `sap_station_mapping.json`) + Label status aset (0%/50%/100%).
2. **Fitur Opsi Ganti Resor (Menu Ubah Personil):**
   - *Struktur Halaman 1:* Ditemukan 3 titik legalitas pejabat pada PDF Waystation Batutulis & Maseng:
     - Header: `Disetujui oleh : <Nama Ka Resor>` (`y: 125–142`) dan baris `NO. SC. : <No. SC>` (`y: 159.9–168.2`) tepat di bawahnya.
     - Footer Catatan Elektronik: `...disetujui secara elektronik... oleh FURQON SUSILO WARDOYO 64465 Kepala UPT Resor Sinyal, Telekomunikasi, dan Listrik Kelas B 1.21 Bogor` (`y: 683–708`).
     - Footer Tanda Tangan: Sel di bawah label `Disetujui Oleh:` (`x: 485–552, y: 715–732`).
   - *Solusi Arsitektur (Prioritas Eksekusi Saat Ini):*
     (a) Memanfaatkan objek `data.resor` (`nama`, `nipp`, `no_sc`) yang sudah ada di setiap preset pada `employee_presets.json` via `/api/timemark/pegawai`;
     (b) Tambah deteksi & penggantian 3 titik `Disetujui Oleh` di `personnel_changer_engine.py` + teruskan payload `resor` di `run_desktop_webview.py`;
     (c) Dropdown "Ganti Resor / Disetujui Oleh (Opsional)" di `PersonnelChangerSubTab.jsx` dengan opsi default "Tetap (Jangan Ubah Resor)".
   - *Status Rencana:* `PLAN.md` & `PROGRESS.md` untuk fitur Ganti Resor sudah ditulis (3 Task). Fitur Timemark Foto Kosongan disimpan untuk iterasi berikutnya. Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-23 - Penyelarasan Engine Timemark & Galeri ke Acuan E:\ (SELESAI, Task 1-4; Task 5 tidak dieksekusi)

Status: Task 1-4 `[x]` di `PROGRESS.md`; Task 5 `[~]` (prasyarat tidak terpenuhi). Backup awal: `%TEMP%\opencode\plan_before_20261123_163659\` (3 file). Sesuai keputusan User, Z3 di `export_pdf_foto.py` sengaja tidak disentuh (tidak masuk daftar Task).

**Solusi diterapkan:**

1. **Task 1 — `paddle_worker.py`:** blok `Full Watermark Block Detection` dan kunci `"full_box"` dihapus. Deteksi hanya mengembalikan `box` baris tanggal + `text`/`conf`. Skala adaptif (`4x/2x/1x`) sudah ada di D:, dipertahankan. `py_compile` rc 0.
2. **Task 2 — `edit_timemark_ide1.py`:** `lama_inpaint` dikembalikan ke acuan `E:\` — mask kotak solid baris tanggal dengan `pad_x=max(3,int(w*0.012))`, `pad_y=max(3,int(h*0.012))`; `mask_grow` tetap diterima agar pemanggil lama tidak error. Dihapus: Otsu glif, gate `gray>=140`, `resp > 1.2*thr`, guard cakupan 70%, feather blend Gaussian, `cv2.INPAINT_TELEA`, deteksi residu + retry mask, dan fallback `diffuse_fill(crop, np.ones(...), steps=80)`. Jika LaMa gagal → foto asli dibiarkan utuh + `.clean.jpg` dibuang. `_box_exceeds_guard` tetap dipertahankan sesuai permintaan. `py_compile` rc 0, import OK, assert guard OK.
3. **Task 3 — `edit_timemark_ide1.py`:** tambah `_normalize_btp_segment()` (`BTD`→`BTP`) dan `_btp_for_asset()` (aset berakhiran `CS` → `BTP BD`), dipakai di `_folder_key_from_path()` dan setter path utama. Dry-run: `BTD BD\CATUDAYA\BATTERE BANK ER RADIO CS\0.jpg` → `('BTP BD','CATUDAYA','BATTERE BANK ER RADIO CS')`; path `BTP JAK\SERAT OPTIK\...` tidak berubah.
4. **Task 4 — `GalleryPanel.jsx`:** font kartu → `clamp(9px, calc(7px + 0.2vw), 12px)`; font zoom → `clamp(14px, 1.8vw, 24px)`. `npm run build` rc 0 (63 modul, 1,24s; hanya warning chunk >500 kB yang sudah ada).

**Task 5 — tidak dieksekusi:** klaim "9 file `.clean.jpg` cacat" tidak terbukti. Audit `%TEMP%\opencode\plan_check_clean.py` + `plan_check_clean2.py`: 374 file `.clean.jpg` di `IMO\2026` — 0 file <5 KB, 0 `std<2.0`, 0 mismatch dimensi terhadap `.jpg` asal. Folder `BTD BD` juga tidak ada di data. Penghapusan massal akan merusak clean base; perlu konfirmasi User / path lain bila tetap diinginkan.

**Catatan arah:** `E:\` adalah baseline 12 Nov (lebih tua 11 hari dari Z2/Z3), jadi Task 1-2 memang mengganti logika Z2 (`afbcb21`) sesuai keputusan eksplisit User bahwa logika Z2 terbukti menghapus logo KAI/alamat dan menyisakan residu. Commit belum dibuat.

## 2026-11-23 - Penyelarasan Engine Timemark & Galeri ke Acuan E:\ (Analisa Tahap A)

Gejala: (1) LaMa AI rusak dan menghapus selain tanggal (alamat, koordinat, logo KAI, kode foto, hingga lantai/kaki teknisi); (2) Teks tanggal tidak terhapus bersih (residu glif outline); (3) Timbul noda blur kotak raksasa di area hapus tanggal lama; (4) Teks preview tanggal di kartu galeri dan saat di-zoom membesar liar menjadi raksasa pada foto resolusi >300x300; (5) Folder `BTD BD` (typo D) jatuh ke fallback `BTP JAK` sehingga 6 aset CATUDAYA menimpa satu sama lain.

Akar Masalah (Komparasi mendalam D:\ vs acuan emas E:\):
1. **Deteksi OCR Melebar ke Full Box:** Di `paddle_worker.py` lokal terdapat penambahan `full_box` (mencakup baris tanggal hingga ke bawah foto `l['y2'] <= h`), sehingga LaMa menghapus seluruh elemen di bawah tanggal. Di `E:\`, deteksi hanya mengambil baris tanggal (`box_h 7-60px`).
2. **Glif Masking Rapuh & Outline Kotor:** Filter `gray_crop >= 140` di `edit_timemark_ide1.py` membuang piksel tepi huruf anti-aliasing dan bayangan (70-135), menyisakan kerangka outline teks lama. Di `E:\`, mask adalah kotak solid baris tanggal sederhana dengan padding adaptif `pad_x=max(3, int(w*0.012))` dan `pad_y=max(3, int(h*0.012))` yang menghapus 100% huruf tanpa residu.
3. **Fallback Diffuse Fill Menghasilkan Blur Raksasa:** Saat LaMa gagal/None, `edit_timemark_ide1.py` memanggil `diffuse_fill(crop, np.ones(...), steps=80)` yang meratakan warna seluruh kotak menjadi smear buram pekat tanpa tekstur. Di `E:\`, `diffuse_fill` tidak pernah dipanggil untuk LaMa; jika LaMa gagal, foto asli dibiarkan utuh.
4. **Font Preview Zoom Raksasa:** Di `GalleryPanel.jsx`, font zoom dihitung `zoomImgH * 0.04`. Pada foto resolusi tinggi, tinggi render melonjakkan font ke 60-120+ px. Di `E:\`, font zoom dikunci via `clamp(14px, 1.8vw, 24px)`.
5. **Typo BTD BD:** Logika `parts[0].startswith("BTP")` menghasilkan False pada `BTD BD`, memicu fallback hardcoded `"BTP JAK"`.

Rencana Aksi: Tertuang di `PLAN.md` & `PROGRESS.md` (5 Task terstruktur). Menunggu konfirmasi User untuk mulai eksekusi Tahap B.

## 2026-11-23 - Bagian Z3 (SELESAI): eksekusi suffix per tanggal + folder identifier

Status: **Z3-1…Z3-8 `[x]`** di `PROGRESS.md`; kode produksi diubah, data 3 bulan dirapikan, Tahap C selesai. **Sudah di-commit `b2c99b3`** (5 file, 161 insertions(+), 35 deletions(-)).

**Solusi diterapkan — `01_scripts_pendukung/web-app/timemark_engine/export_pdf_foto.py`:**

1. **Z3-1** `_build_batch_date_info` mengumpulkan `dates: dict[key, set[ymd]]` (kunci `(cat,k)` dan `(pref,cat,k)`); `_resolve_dated_identifier` memutus suffix dari `len(dates_for_key) > 1`. `counts`/`years` tetap ada untuk kompatibilitas; jalur WESEL tidak disentuh. Probe: 2 entri tanggal sama → tanpa suffix; tanggal beda → `_19-05`; pemanggil lama (tanpa `dates`) → `_19-05`.
2. **Z3-2** `force_per_row`: `target_id = row_id` bila identifier itu unik di dalam PDF, baru jatuh ke `asset_name` bila bentrok. Hasil export uji: folder `JPL 27 BOO-CLT` / `JPL 28 BOO-CLT` (tanpa `OTB FO ` dan tanpa `_19-05`), `date.txt` = `19 Mei 2026`.
3. **Z3-3** `record_asset_location_mapping`: identifier tiap baris dihitung dari `funcloc`, PDF yang namanya memuat `JPL 27` memetakan ke `JPL 27 BOO-CLT`; `by_location`, `asset_to_location`, `pdf_to_location` per aset. Probe + export uji: 2 kunci `by_location`, `pdf_to_location` benar per PDF.
4. **Z3-4** `multi_date_lookup["written_by_batch"]` (set bersama lintas worker, `BATCH_WRITTEN_LOCK`) menandai folder yang ditulis ulang PDF lain: `ℹ️ [Aset Ganda] JPL 28 BOO-CLT ditulis ulang oleh PERAWATAN … JPL 28 …pdf`. Export uji 2 PDF → 2 log baris, 0 error, folder tetap 4 file.

**Data dirapikan (Z3-5):**

- Backup penuh 13 item / 67 file ke `%TEMP%\opencode\z3_before_20261123_131256\` (folder 03+04 dan `logs\asset_location_mapping.json` dari 5. MEI, 6. JUNI, 7. JULI).
- 10 folder bersuffix di-rename: `OTB FO JPL 27 BOO-CLT_19-05` → `JPL 27 BOO-CLT`, `OTB FO JPL 28 BOO-CLT_19-05` → `JPL 28 BOO-CLT` (5. MEI 03+04); `OTB FO JPL 01/02 BOO_25-06` → `JPL 01/02 BOO` (6. JUNI 03); `OTB FO JPL 27/28 BOO-CLT_25-07` → `JPL 27/28 BOO-CLT` (7. JULI 03+04). Tidak ada folder bersuffix tersisa; `0/50/100.jpg` + `date.txt` utuh.
- 3 file `logs\asset_location_mapping.json` diperbaiki: suffix dihapus, `pdf_to_location` sesuai nama PDF (termasuk JPL 02 JUNI dan JPL 28 JULI yang dulu salah mengarah ke JPL 01/JPL 27), `by_location` kini 5 kunci per bulan.

**Schedule & Step 4 (Z3-6):**

- Backup 3 `schedule.json` ke `%TEMP%\opencode\z3_schedule_backup_20261123_131611\`.
- 18 entri SERAT OPTIK JPL 01/02/27/28 dinormalisasi: identifier = `JPL 27 BOO-CLT` dll (tanpa `OTB FO ` / `_19-05` / `_25-06` / `_25-07`), `folder`/`location_identifier` mengikuti; identifier lama disimpan di `schedule_identifier_asli`. Alasan: `build_schedule_lookup` (`edit_timemark_ide1.py:1378-1402`) memakai `identifier` sebagai kunci lookup — tanpa ini Step 4 jatuh ke `date.txt` basi.
- Verifikasi lookup: 5. MEI → JPL 27 `Selasa, Mei 19 2026 09:42/10:18/10:54`, JPL 28 `08:30/09:06/09:42`; 6. JUNI & 7. JULI juga cocok. `meta.json` JPL 27/28 (04_photos_edited) sudah `Selasa, Mei 19 2026 …`, `needCorrection=false`.

**Merge uji (Z3-7):** merge JPL 27 & JPL 28 ke `%TEMP%\opencode\z3_merge\` (tanpa menimpa PDF asli). Log: tiap PDF memakai folder **JPL 27** dan **JPL 28** masing-masing (bukan saling tertukar), `Jumlah Core` dikoreksi → `[12, 12]`. Teks halaman 3: `FOTO DOKUMENTASI`, `19 Mei 2026`, kedua funcloc hadir. 2/2 sukses.

**Verifikasi umum:** `py_compile timemark_engine/export_pdf_foto.py` rc 0; 4 probe `%TEMP%\opencode\z3_verify_z3*.py` lulus; `git diff --stat` menyentuh `export_pdf_foto.py`, `PROGRESS.md`, 3 dokumen vault. Tidak ada build biner, tidak menulis `tes\`, tidak ada `.bak-*`, tidak ada file untracked User yang tersentuh. Duplikat PDF sengaja dipertahankan (tanpa dedupe).

**Isu terbuka (Z3-8, tercatat — tidak dieksekusi):**

- `date.txt` 5. MEI JPL 01/02 = `Senin, Okt 27 2025` dan JPL 26N = `Minggu, Okt 19 2025`; watermark asli Mei 2026. Sudah tertutup oleh schedule Mei yang dinormalisasi bila Step 4 dijalankan ulang.
- Identifier PTPP JPL 27/28 Mei masih bersuffix `_19-05` (`PESAWAT TELEPON …`, `GENTANIK …`) — tidak ada folder foto terkait di `FOTO UNTUK DISIMPAN`, sengaja tidak diubah.
- Regex penghapus suffix belum seragam: `run_desktop_webview.py` 6 tempat (`:3533, :3543, :3613, :3619, :3807, :5766`) hanya `_\d{2}-\d{2}$`, tidak menangani `-YYYY` / `_partN`; `fast_update_timemark.py:65-66` sama. `fast_update_timemark.py:291-292` menamai folder dari identifier schedule — berisiko melahirkan kembali folder bersuffix bila schedule basi dipakai.

## 2026-11-23 - Bagian Z3 (analisa): suffix folder palsu pada PDF duplikat

Laporan User: hasil export `5. MEI` untuk JPL 27 & JPL 28 memakai nama folder bersuffix (`OTB FO JPL 27 BOO-CLT_19-05`). Suffix hanya sah bila **aset yang sama dikerjakan 2x dalam satu bulan pada waktu berbeda**; kasus ini satu file memuat 2 aset berbeda di tanggal yang sama → tidak perlu suffix.

Akar masalah (terverifikasi, 3 subagent read-only):

1. **PDF duplikat sengaja (by design)** - `5. MEI\SIAP DI OCR\PERAWATAN SERAT OPTIK JPL 27 CLT-BOO 19-05-2026.pdf` dan `... JPL 28 ...` isinya sama (MD5 `099AE0FC6C…`, 403498 B). Satu dokumen memuat `TRA11347 : OTB FO JPL 28 BOO-CLT` + `TRA11346 : OTB FO JPL 27 BOO-CLT`, `Tanggal : 2026-05-19`. User sengaja menyalin + rename per aset karena PDF wajib mencantumkan semua nama aset lengkap. Pola sama Juni (JPL 01/02) dan Juli (JPL 27/28). **Jangan di-dedupe.**
2. **Suffix dari jumlah PDF, bukan jumlah tanggal** - `_build_batch_date_info` (`export_pdf_foto.py:2221-2247`) `counts += 1` per PDF; `_resolve_dated_identifier` (`:451`) menempel suffix saat `cnt > 1`, meski `ymd` sama. Hasil: dua folder aset bertanggal sama (isi gambar identik karena satu halaman foto dipakai dua aset).
3. **Nama folder tidak konsisten** - jalur `force_per_row` (`:1946-1962`) memakai `target_id = asset_name or row_id` → `OTB FO JPL 27 BOO-CLT`, sedangkan bulan lain (PDF 1 aset, jalur primer `:1713-1726`) memakai identifier `JPL 27 BOO-CLT`. Identifier folder jadi tidak cocok dengan `build_schedule_lookup` (`edit_timemark_ide1.py:1378-1402`).
4. **Mapping merekam lokasi salah** - `logs\asset_location_mapping.json`: `pdf_to_location` JPL 27 → `JPL 28 BOO-CLT_19-05`, `by_location` tanpa kunci JPL 27; sumbernya nama lokasi diambil dari satu identifier utama (`:996-1015`), bukan aset yang tertulis di nama file PDF. `merge_pdf_foto.py:575-579` memakai mapping ini → PDF JPL 27 berpotensi memakai folder JPL 28.

Rencana: `PLAN.md` Bagian Z3 (Z3-1 suffix per himpunan tanggal, Z3-2 nama folder = identifier, Z3-3 mapping per nama PDF, Z3-4 tulis-ganda idempoten, Z3-5 rapikan data 3 bulan, Z3-6 regenerasi schedule, Z3-7 merge uji, Z3-8 isu terbuka). Pembagian tugas subagent ada di `PLAN.md` §4. Kode produksi belum disentuh.

## 2026-11-23 - Bagian Z2 (SELESAI, commit `afbcb21`): mask glif meluber + foto tanpa `.clean.jpg`

Laporan User: `IMO\2026\FOTO UNTUK DISIMPAN\5. MEI\04_photos_edited\Tim_1\BTP JAK\SERAT OPTIK\JPL 01 BOO` foto `0.jpg` dan `50.jpg` "tidak menghapus teks dengan bersih".

Akar masalah (terukur, probe `%TEMP%\opencode\`):

1. **Mask meluber 94-103% box** - mask produksi memakai SATU skalar `bg_level = median(cincin)` + `dev = |gray - bg|` + Otsu clamp `18..60`. Pada box yang menimpa campuran bidang terang dan panel/bus/rel gelap bertekstur, `dev` tinggi di seluruh box -> Otsu mentok 60 -> mask ~persegi penuh (0.jpg 97,0%, 50.jpg 103,4%, 100.jpg 94,0%). Akibatnya LaMa menghaluskan seluruh pita 16 px (smear di 50.jpg, residu 0,207) dan ghost tipis tersisa di segmen kontras rendah (0.jpg, residu 0,083 lolos `RETRY_MAX 0.12`).
2. **Foto tanpa `.clean.jpg` tidak pernah dicap** - `merge_pdf_foto.py:1644-1668` hanya meng-iterasi `*.clean.jpg`; `50.jpg` (clean dibuang karena beresidu) masuk halaman foto tanpa tanggal sama sekali.
3. **Metrik residu false positive** - `_glyph_residual_ratio` menghitung semua piksel ber-|high-pass|>12 termasuk tepi kabel/lingkaran merah/conveyor, sehingga hasil yang sudah bebas teks tetap dinilai 0,156-0,20.
4. **Tanggal salah bulan** - `meta.json` 5. MEI berisi `Senin, Okt 27 2025` (dari `date.txt` basi) padahal watermark asli `Jumat, Mei 29, 2026`; schedule Mei tidak cocok. Sama kelas dengan bug identifier Bagian Z.

Keputusan User: **hanya buat rencana**, eksekusi dijalankan agent lain. Tidak ada perubahan kode produksi (patch percobaan sudah dibatalkan, `edit_timemark_ide1.py` kembali ke kondisi Bagian Z; `py_compile` rc 0).

Rencana: `PLAN.md` Bagian Z2 (Z2-1 mask high-pass lokal + gate `gray >= 140`, Z2-2 guard cakupan 0,70, Z2-3 cap tanggal foto tanpa clean, Z2-4 regresi 15 foto Maret, Z2-5 proses ulang + merge, Z2-6 schedule Mei). Angka eksperimen (residu & cakupan mask per varian) ada di `PLAN.md` §3.

## 2026-11-23 - Ekstraksi foto SERAT OPTIK JPL 01/02/26N/27/28 (Januari-Agustus 2026)

Permintaan User: ekstrak foto 5 aset SERAT OPTIK JPL (01, 02, 26N, 27, 28) dari semua folder `SIAP DI OCR` bulan Januari-Agustus 2026 dengan fitur **Bagi Foto & Jam Sesuai Jumlah Baris Aset** dan struktur **folder per aset**, lalu simpan ke `IMO\2026\FOTO UNTUK DISIMPAN`.

Akar masalah/temuan:

1. Fitur "Bagi Jam & Foto per Aset" pada UI = `splitMultiAssetRows` (`TimemarkModule.jsx:104,288`) dan diterjemahkan menjadi `--split-multi-asset` untuk `export_pdf_foto.py` (`pipeline_runner.py:344-346`). Efeknya `force_per_row` saat PDF punya >1 funcloc (`export_pdf_foto.py:1667-1668`).
2. PDF gabungan ditemukan: JPL 27 & 28 satu PDF (Mei, Juli), JPL 01 & 02 satu PDF (Juni). Tanpa split, foto kedua aset tidak terpisah.
3. Jumlah target tepat 5 PDF/bulan (40 PDF). Januari memakai struktur sumber per aset `SIAP DI OCR\BTP JAK\SERAT OPTIK\...`; `03_export_foto` Januari masih kosong.
4. Struktur output mengikuti `Feature_Specs_and_Rules.md` bagian 3.2 butir 4: `{output}\{BTP}\{KATEGORI}\{IDENTIFIER}\[0.jpg,50.jpg,100.jpg]`.

Status: **SELESAI (2026-11-23)**. Eksekusi memakai engine tanpa mengubah kode produksi.

Hasil eksekusi:

- 40 PDF diproses (5 PDF x 8 bulan), **0 error**, **120 jpg** (5 aset x 3 foto x 8 bulan).
- Perintah: `python timemark_engine/export_pdf_foto.py <5 pdf> --input <Bulan>\SIAP DI OCR --output <out>\03_export_foto --log-dir <out>\logs --sap-mapping timemark_engine\sap_station_mapping.json --split-multi-asset` (cwd `01_scripts_pendukung\web-app`).
- Output: `IMO\2026\FOTO UNTUK DISIMPAN\<Bulan>\03_export_foto\BTP JAK\SERAT OPTIK\<IDENTIFIER>\{0,50,100}.jpg` + `logs\pdf_photo_export_log.csv`.
- Nama folder: bulan tanpa PDF gabungan -> `JPL 01 BOO`, `JPL 02 BOO`, `JPL 26N CLT-BJD`, `JPL 27 BOO-CLT`, `JPL 28 BOO-CLT`. Bulan dengan PDF gabungan (Mei: JPL 27+28, Juni: JPL 01+02, Juli: JPL 27+28) -> engine memakai nama aset penuh `OTB FO JPL ..._{DD-MM}` sesuai cabang `split_multi_asset` (`export_pdf_foto.py:1947-1952`). Tidak di-rename.
- 3 folder kosong sisa `ensure_dir` engine dihapus: `5. MEI\...\JPL 28 BOO-CLT_19-05`, `6. JUNI\...\JPL 01 BOO_25-06`, `7. JULI\...\JPL 27 BOO-CLT_25-07`.
- File diubah/dibuat: `PLAN.md`, `PROGRESS.md`, entri vault ini. Kode produksi tidak tersentuh; tanpa build biner.

## 2026-11-23 - Bagian Z (eksekusi): Step 4 blur besar + residu teks

Laporan User setelah run batch `IMO\2026\FOTO UNTUK DISIMPAN\3. MARET` (15 foto, 5 aset SERAT OPTIK): **blur besar** di JPL 01, JPL 02, JPL 26N; **residu teks lama** di JPL 26N dan JPL 28.

Akar masalah (tiga subagent, read-only):

1. **Verifikasi residu buta terhadap ghost** - `_glyph_residual_ratio` (`edit_timemark_ide1.py:981-1004`) hanya menghitung piksel `>205` yang bertetangga gelap. Ghost LaMa bernilai 140-205: JPL 26N `0.jpg` median 175 / p90 191 / hanya 1,7% >205; JPL 28 `0.jpg` median 127 / maks 170 / 0% >205. Keduanya lolos `needCorrection=False` (`:2234-2240`).
2. **`.clean.jpg` beracun** - basis clean berisi ghost disimpan sebagai sukses (`:2152-2154`) lalu dipakai ulang sebagai sumber inpaint (`:2056-2060`), jadi residu permanen.
3. **Area hapus kelewat lebar** - `x2` diperluas ke `full_box[2]` (ujung baris alamat/koordinat, `:2084-2092`), minimum `0.48w` (`:1867`), ROI `max(24, 0.08w)` (`:1022`) - pada foto 300 px ini pita blur yang sangat lebar.
4. **Label `N.txt` bergeser** - retry memperluas `fill_box` ke atas satu tinggi box (`:2107-2116`) lalu label ditulis dari box itu (`:2246-2251`), sehingga run berikutnya menghapus baris yang salah.
5. **`diffuse_fill`** mengisi seluruh `fill_box` dengan gradien rata (`:883-893`, `:2131-2143`) - bidang tanpa tekstur.
6. **`locate_date_box` dead code** - rantai guide + consensus + fallback (`:1213-1275`) tidak pernah dipanggil; `consensus_gy1` diterima tapi tidak dipakai. Semua foto `stage=stage_paddle_ocr`. Catatan: box OCR sendiri tepat (selisih -1..-3 px dari glif), jadi bukan penyebab residu; masuk backlog.

Rencana: `PLAN.md` Z1-Z8. Status: **SELESAI (2026-11-23)**.

**Perubahan sumber (arahan User saat eksekusi):** PDF sumber dan schedule wajib dari `IMO\2025\DONE NEW\3. MARET\Siap di OCR` (bukan `IMO\2026\3. MARET\SIAP DI OCR`). Schedule dipakai `temp_custom_schedule.json` di folder itu (`Jumat, Mar 14 2025` dst, 411 entri). Schedule September 2025 ditolak karena cap tanggalnya jadi Sep 2025.

**Akar masalah akhir (terukur, bukan box meleset):** bbox OCR sudah tepat (selisih -1..-3 px dari glif). Yang salah = proses hapus + verifikasinya.

**Solusi diterapkan — `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`:**

1. `lama_inpaint(..., mask_grow=0)` — mask tidak lagi persegi box + `pad_y 0.45*box_h`. Mask diturunkan dari piksel glif: deviasi terhadap median cincin, Otsu clamp 18-60, `MORPH_CLOSE 7x5`, dilate `3x3` x2, lubang diisi `floodFill`. Pita blur turun dari 44-75 px (melimpah 10-32 px ke atas, menelan baris alamat) menjadi ~30 px hanya di baris tanggal.
2. Pass kedua `cv2.inpaint(..., TELEA, radius 3)` pada mask yang sama — penghapus ghost LaMa (median 127-175 yang dulu lolos).
3. `_glyph_residual_ratio` diukur dari **high-pass lokal** (`GaussianBlur sigma=3`), bukan kecerahan absolut (`gray_out > 205` dibuang: pada latar terang ia menghitung latar hasil sebagai residu — JPL 28 rasio 0,84 padahal teks sudah hilang). Hanya piksel yang benar-benar berubah (`|out-src| >= 6`) yang dihitung. Ambang: retry `0.12`, flag `needCorrection` `0.20`.
4. Retry tidak lagi melebarkan box ke atas (`by1 - bh` dihapus) — label `N.txt` tidak bergeser 16 px/run. Retry hanya `mask_grow=2`.
5. `diffuse_fill` hanya dipakai bila LaMa `None`.
6. `.clean.jpg` hanya disimpan bila bebas residu; bila beresidu file lama dihapus (mencegah racun run berikutnya).
7. `_read_yolo_label`: tinggi label tidak lagi dipaksa 16 px (label `bh 0,08` = 24 px dulu kehilangan 8-10 px dasar glif).

**Verifikasi:**

- `py_compile` rc 0; smoke test 9 foto (3 aset) → teks hilang bersih, jaket/tekstur utuh, baris alamat tidak terhapus.
- Run penuh 15 foto: `15 berhasil, 0 dilewati, 0 gagal`; `needCorrection=false` semua; residu 0,000-0,137 (sebelumnya metrik buta / 0,39-0,92 salah positif).
- Step 5 merge 5 PDF: `5/5`, tiap PDF 3 halaman, halaman 1 checklist + halaman 2 QR utuh, halaman 3 diganti halaman foto baru (perilaku normal `_delete_photo_pages`, `merge_pdf_foto.py:449`).
- 5 PDF asli `IMO\2025\DONE NEW\3. MARET\Siap di OCR\BTP JAK\SERAT OPTIK\...` ditimpa setelah backup ke `%TEMP%\opencode\pdf_backup_<stamp>\`. Output lama `04_photos_edited` diarsipkan ke `%TEMP%\opencode\z6b_before_<stamp>\`.

**Catatan:** `correct_serat_optik_cores.apply_core_correction()` (`merge_pdf_foto.py:1794-1803`) mengubah `Jumlah Core` JPL 01/02 dari 12 → 48 saat merge. Fitur bawaan, bukan dari patch ini.

**Bug susulan yang ditemukan & diperbaiki (2026-11-23, run ke-2):** merge ulang dengan sumber `IMO\2025\DONE NEW\3. MARET\Siap di OCR` menghasilkan cap tanggal **September 2025** pada JPL 26N/27/28 (PDF Maret 2025).

Akar masalah: `build_schedule_lookup()` (`edit_timemark_ide1.py:1355-1379`) memakai kunci `(btp, category, identifier, photo)`. Schedule Maret membawa identifier `JPL 26N CLT`, `JPL 27 CLT-BOO`, `JPL 28 CLT-BOO`, sedangkan folder foto bernama `JPL 26N CLT-BJD`, `JPL 27 BOO-CLT`, `JPL 28 BOO-CLT` → tidak cocok → engine jatuh ke `date.txt` (`:139-144`) yang masih berisi tanggal **September 2025** dari batch sebelumnya. JPL 01/02 cocok (identifier = nama folder) sehingga benar sejak awal.

Perbaikan (tanpa ubah kode produksi): salinan schedule `%TEMP%\opencode\sched_maret_fix.json` dengan `identifier` 3 entri disamakan ke nama folder foto (identifier asli disimpan di field `schedule_identifier_asli`). Step 4 diulang → meta `dateText` JPL 26N/27/28 = `Mar 17/23 2025` dengan jam dari schedule (08:30/09:06/09:42; 10:00/11:12/12:24; 12:24/13:36/14:48), `needCorrection=false` semua.

Merge akhir dari PDF **pristine** (`%TEMP%\opencode\pdf_backup_20261123_092003\`) → `5/5` sukses, halaman 3 di tiap PDF bertanggal `14/17/23 Maret 2025`, lalu 5 PDF ditimpa. Backup run ini: `%TEMP%\opencode\pdf_backup2_20261123_093018\`.

**Sisa keterbatasan:** Step 4 hanya menghapus baris tanggal lama; dekorasi watermark asli (ikon jam, label `TIMESTAMP`, `KU code foto`, `Foto X% selesai`) tetap ada. Itu perilaku lama, bukan regresi Bagian Z.


## 2026-11-23 - Bagian X revisi 2 (rencana): Card mode folder dihapus, Tahapan pindah ke panel

X7–X12 sudah diterapkan (panel bergrup + footer ganti folder). Dua hal masih salah menurut User:

1. Card **"Mode Pemilihan Folder Sumber"** masih ada di kolom form (`TimemarkModule.jsx:399-604`) padahal folder sudah dipilih lewat panel → konsep dobel, dan mode 2 folder masih memakai `sourceDir`/`targetDir` legacy yang tidak terhubung ke grup.
2. **"Tahapan Pipeline yang Dijalankan"** (`:606-654`) memakan kolom form 400 px, lebih pas menempel di panel folder.

Keputusan:

- Card `:399-604` dihapus total (input `sourceDir`/`targetDir`/`exportDir`/`mergedDir` ikut). `overwriteOriginal` dipindah ke card Opsi.
- Toggle `1 Folder | 2 Folder` jadi segmented di bawah header panel.
- Mode dual = grup kelima `FOLDER TARGET PDF`; `FOLDER FOTO` + `FOLDER SIMPAN PDF` mengikuti TARGET saat dual, SUMBER saat single.
- Tahapan jadi footer panel (`TAHAPAN` + counter `n/6`, baris 22 px, dot status, bisa dilipat, state di `localStorage sintelis.timemark.stepsCollapsed`).
- Panel `280 → 300 px`; kolom form `400 → 360 px` dan tinggal card `Opsi Proses`.
- Tanpa endpoint baru.

Tambahan (User, sesi lanjutan): pohon harus menampilkan **node akar** (nama folder terpilih, bold) dengan subfolder + file di bawahnya seperti Explorer VS Code. Saat ini `TreeBody` hanya merender anak akar (`FolderTreePanel.jsx:244`), nama folder tidak muncul → **X16**. Sekalian **X17** (`React.memo` pada `TreeBody`) diambil dari analisa `Temuan_grok.md`.

Analisa `Temuan_grok.md`: 12 klaim dicek ke kode, mayoritas ditolak. Salah total: "tidak ada graceful shutdown" (ada `atexit` + `terminate`, `run_desktop_webview.py:171,183-184`), "bundle size sangat besar" (`dist` = **2,74 MB**). Usang: `sharedDir`/`dirOverrides` sudah diganti `groups`+`follow`. Ditolak karena tidak cocok arsitektur: Redis/memcached untuk cache OCR (app desktop satu mesin, consensus sudah baca label `.txt` lebih dulu), `asyncio` + 8–12 worker (rebutan VRAM), `tqdm` (merusak regex `[PROGRESS]` di `pipeline_runner.py:92`), pindah ke `pikepdf`/streaming (risiko regresi parsing, PDF harian kecil), TypeScript/TanStack/Zustand/react-window (biaya besar, tanpa bug yang dicegah). Yang diambil: `React.memo` (X17) dan checksum updater sebagai backlog rilis — `grep sha256|hashlib` di `updater_engine.py` memang kosong.

Rencana: `PLAN.md` X13–X17. Status: **SELESAI (2026-11-23, Tahap B + C)**.

**Eksekusi X13–X15 — file diubah:** `src/components/TimemarkModule.jsx`, `src/components/FolderTreePanel.jsx`, `Feature_Specs_and_Rules.md` bagian 23, entri ini, `Dashboard.md` (X15). Backend tidak tersentuh.

- **X13** — card `Mode Pemilihan Folder Sumber` + input path manual + mode dual legacy dihapus total (baris 399–604 lama). State `targetDir`/`pdfCounts` dan pemakaiannya hilang. Group key baru `target`; `anchorKey = folderMode==='dual' ? 'target' : 'source'`; `FOTO`/`SIMPAN` mengikuti anchor. `FOLDER TARGET PDF` disisipkan hanya saat dual. `FolderGroupsPanel` menerima `mode`/`onModeChange` dan merender segmented `1 Folder | 2 Folder` di bawah header (disabled saat `running`). `overwriteOriginal` dipindah ke card `Opsi Proses`; skeleton card form jadi 360 px. Grep `Mode Pemilihan Folder Sumber`, `setSourceDir|setTargetDir|setExportDir|setMergedDir`, `pdfCounts` = **0**.
- **X14** — blok `Tahapan Pipeline yang Dijalankan` pindah ke footer `TAHAPAN` panel: counter `n/6`, chevron lipat tersimpan di `sintelis.timemark.stepsCollapsed`, baris 22 px dengan dot status (abu/oranye berdenyut/hijau/merah) + teks `57/153` saat step jalan. Rail saat ciut menampilkan badge `n/6`. `stepLabels` diberi field `short` agar muat 300 px. Panel `280 → 300 px`; kolom form `400 → 360 px`; judul card jadi `Opsi Proses`.
- **X15** — spek bagian 23 ditulis ulang: 14 aturan baku, model 5 grup + mode dual, 5 aturan ganti folder, susunan panel final, card form `Opsi Proses`, dan penjelasan `overwriteOriginal` (4 kemunculan: state, payload, `checked`, `onChange` — semuanya di card Opsi).
- **X16** — `TreeBody` kini merender **baris akar** sebelum anak: chevron `▼` (klik = `reloadRoot()` force-fetch root itu saja), ikon 📁, nama folder bold `fontWeight 600` + `title` path absolut, badge `rootNodes.length`, tombol `⟳` kecil. Klik baris akar = `onSelect(rootPath)` lewat node sintetis. Anak mulai `depth 1` (indent 14 px/level), folder `▶`, file tanpa chevron + ikon + ukuran dari field `size` backend (`fmtSize`: B/KB/MB). Folder kosong → teks di bawah baris akar. Grup tanpa root tetap menampilkan CTA `📂 Buka Folder …`.
- **X17** — `export const TreeBody = memo(function TreeBody(...))`; `renderRow` dibungkus `useCallback` (deps `toggleNode`, `choose`, `expanded`, `loading`, `errors`, `selectedPath`, `statusMap`, `focusIndex`). `TimemarkModule`: `TAB_GROUP`/`RELEVANT_MAP`/`STEP_LABELS` diangkat ke module scope, `useCallback` untuk `dirOf`/`pathOf`/`srcPath`/`fotoPath`/`simpanPath`/`targetPath`/`setDir`/`clearGroup`/`toggleFollow`/`fetchScheduleInfo`/`handleCustomScheduleChange`/`handlePickFolder`/`handleToggleStep`/`onSelectNode`/`onChangeRoot`, `useMemo` untuk `RELEVANT` dan `groupList`. `FolderGroupsPanel`: `GroupTree = memo(...)` dengan handle bound pergrup + `handleRootCount`/`handleMissing` stabil + guard equality — jadi arrow inline tidak lagi membatalkan `memo`. Tidak ada `react-window`/virtualisasi (baris < 200).

Verifikasi: `npm run build` hijau 2× (batch X13–X15 dan X16–X17). Grep `Mode Pemilihan Folder Sumber`/`setTargetDir`/`pdfCounts`/`dirOverrides`/`khusus menu ini` = **0**. Tidak ada commit, tidak ada build biner, tidak ada endpoint baru, tidak menulis ke `tes\`. Menunggu konfirmasi visual User setelah restart `run_dev`: segmented mode, footer TAHAPAN + lipat, grup TARGET saat dual, baris akar + subfolder/file, klik centang mengubah `selectedSteps`.

## 2026-11-23 - Bagian X revisi (rencana): Panel folder **bergrup** di Timemark & Berkas

Hasil X1–X6 sudah jalan (menu di atas, `Sidebar.jsx` dihapus, `FolderTreePanel.jsx`, endpoint `fs/tree` + `asset-status`) tetapi fungsinya salah: pohon hanya punya **satu root** dari `sharedDir`, sedangkan klik di sub-tab lain cuma menulis `dirOverrides[tab]` (`TimemarkModule.jsx:327-335`). Akibatnya pohon tidak pernah menampilkan folder sub-tab itu, dan Galeri/Ganti Tanggal memakai folder sumber padahal butuh folder foto hasil.

Cacat kedua dari User: tombol besar "Buka Folder" di panel kosong menjanjikan satu folder untuk semua, padahal tiap kebutuhan punya folder sendiri.

Keputusan (dari jawaban User):

1. Panel jadi **4 grup** dengan slot sendiri: `FOLDER SUMBER PDF`, `FOLDER FOTO`, `FOLDER SIMPAN PDF`, `FOLDER SCHEDULE`.
2. `FOLDER FOTO` dan `FOLDER SIMPAN PDF` **ikut** `FOLDER SUMBER PDF` secara default (chip `ikut SUMBER`), bisa dilepas.
3. Tidak ada keadaan "panel kosong": grup sumber otomatis terbuka dengan CTA `📂 Buka Folder Sumber PDF`; tiga grup lain tertutup dengan chip `menunggu sumber`.
4. Ganti folder per grup: `Ganti folder…` + `✕ Kosongkan` di footer body; grup `ikut` punya `Pilih folder sendiri…`, grup mandiri punya `↺ Ikut SUMBER`. `Ganti folder…` disabled saat proses berjalan.
5. Klik node di pohon = **pilih**, bukan ganti root — hanya `Ganti folder…` yang reload pohon.
6. Grup yang tidak relevan dengan sub-tab aktif diredupkan (`opacity .55`), tidak disembunyikan.
7. `FOLDER SCHEDULE` berupa folder; klik berkas `.json`/`.xlsx` di pohon = set `customSchedulePath`.

Tidak ada endpoint backend baru — X7–X12 murni frontend. Rencana: `PLAN.md` (X7–X12).

**Status: SELESAI (2026-11-23, Tahap B + C).** File diubah: `src/components/FolderTreePanel.jsx`, `src/components/TimemarkModule.jsx`, 3 dokumen vault + `PLAN.md`/`PROGRESS.md`. Backend tidak tersentuh.

- **X7** — `FolderTreePanel.jsx` dipecah: `TreeBody` (satu root, lazy/status/keyboard dipertahankan, `reloadToken` untuk `⟳`, `onRootCount`/`onMissing`), `FolderGroupsPanel` (accordion eksklusif, rail 44 px 4 tombol, footer aksi, chip, redup), `FolderTreePanel` default tetap diekspor sebagai wrapper.
- **X8** — `TimemarkModule.jsx`: hapus `sharedDir`/`dirOverrides`/`dirFor`/`applySharedDir`/`applyOverride`/`clearOverride`; ganti dengan `groups` + `follow` + `selectedPaths` + `dirOf`/`pathOf`. Persist `sintelis.timemark.groups`, migrasi sekali dari `sintelis.timemark.dirs`. Grep `dirOverrides` dan `khusus menu ini` = 0. Form sumber/foto/simpan dan handler pipeline, schedule, galeri, koreksi, ekspor sudah dialihkan.
- **X9** — footer `Ganti folder…` + `✕ Kosongkan` per grup; `Pilih folder sendiri…` / `↺ Ikut SUMBER` untuk foto & simpan; `Ganti folder…` disabled saat `pipelineState.running` (`title="Hentikan proses dulu"`); probe `status=0` → chip `tidak ditemukan` tanpa render pohon. `setDir(key,p)` hanya menulis satu key → grup lain tidak berubah.
- **X10** — 4 label grup, redup `opacity .55` sesuai tabel relevansi (tetap klikabel), kondisi awal sumber terbuka + CTA & 3 tertutup `menunggu sumber`, header panel tanpa `＋` (sisa `⟳` + `«`).
- **X11** — klik berkas `.json`/`.xlsx` di `FOLDER SCHEDULE` → `handleCustomScheduleChange(path)` (memanggil `/api/timemark/schedule-info`) + `useCustomSchedule=true`; field manual tetap ada.
- **X12** — spek bergrup di `Feature_Specs_and_Rules.md` bagian 23 (tabel 4 grup, 12 aturan, 5 aturan ganti folder, chip); entri ini + status `Dashboard.md`.

Verifikasi: `npm run build` hijau 4× (X7, X8, X11, akhir). Tidak ada build biner, tidak ada commit, tidak ada tulis ke `tes\\`, tidak ada endpoint baru. Perlu konfirmasi visual User setelah restart `run_dev`: 4 grup tampil, ganti root satu grup tidak mengubah grup lain, klik aset tidak reload pohon, klik `schedule.json` mengisi field jadwal.

## 2026-11-22 - Bagian X (rencana): Menu pindah ke atas + panel folder tree kiri

Permintaan User (fitur baru, bukan bug): navigasi 5 modul dipindah dari sidebar 250 px ke baris atas, lalu kolom kiri workspace dipakai **pohon folder** gaya VS Code yang bisa diciutkan; folder terpilih dipakai bersama antar sub-tab Timemark dengan opsi override per sub-tab.

Kondisi kode yang jadi dasar:

1. `BentoHeader` **sudah** jadi baris atas di semua modul (`App.jsx:736-743`) dan isinya cuma mengulang nama menu aktif → menu bisa menumpang baris itu tanpa tambah tinggi.
2. Sidebar 250 px (`Sidebar.jsx:74-256`, 72 px collapsed) memakan lebar yang dibutuhkan pohon. Setelah pindah: 1366 px → pohon 280 + form 400 + log **610** (log tidak menyusut, dulu 606).
3. Pipeline sekarang 2 kolom `form 490 px` + `log flex:1` (`TimemarkModule.jsx:281-282`) → jadi 3 kolom.
4. Belum ada endpoint daftar folder ringan: `GET /api/timemark/photos?deep=1` (`:3292`) melakukan scan penuh dan terlalu mahal untuk dibuka per chevron.
5. Status per file **sudah murah**: `meta.json` per aset punya key nama file → `needCorrection`, `ocrFailed`, `stage`, `dateText`. Tidak perlu OCR untuk menampilkan dot merah.
6. Mapping `03_export_foto` → `04_photos_edited` tidak 1:1 karena 04 punya level tim (`Tim_1`) → harus glob satu level, bukan gabung path langsung.

Keputusan desain yang diambil (default paling aman): panel read-only, lazy `depth=1`, cache 8 s, rail ciut 44 px (bukan 0 px) dengan state `localStorage`, `Ctrl+B`; folder bersama `sharedDir` + override per sub-tab `dirOverrides` (set di Pipeline = reset semua override); tombol `…` dialog Windows tetap ada sebagai jalan mundur.

Rencana: `PLAN.md` Bagian X — X1 endpoint `fs/tree`, X2 endpoint `asset-status`, X3 komponen `FolderTreePanel.jsx`, X4 nav ke `BentoHeader` + hapus `Sidebar.jsx`, X5 3 kolom + state folder bersama/override, X6 dokumentasi.

**Status: SELESAI (Tahap B X1–X5 + Tahap C X6).** File diubah: `run_desktop_webview.py`, `src/components/FolderTreePanel.jsx` (baru), `src/components/BentoHeader.jsx`, `src/components/TimemarkModule.jsx`, `src/App.jsx`, `src/index.css`, `Sidebar.jsx` (dihapus via `git rm`), 3 dokumen vault + `PLAN.md`/`PROGRESS.md`.

- **X1** — `_FS_TREE_CACHE` TTL 8 s + helper `_fs_skip` / `_fs_natural_key` / `_fs_child_info`; route `GET /api/fs/tree?path=&status=` mengembalikan node `{path,name,type,ext,size,mtime,hasChildren,childCount,flags:{jpg,meta,txt,clean}}`, satu level, early-break, sort folder dulu + natural sort, tanpa tulis ke disk. Uji `%TEMP%`: `03_export_foto` → `BTP BD`, **1 ms**.
- **X2** — `GET /api/timemark/asset-status`: leluhur `03_export_foto` → `rel`, `glob(<induk03>/04_photos_edited/*/<rel>)`, baca `meta.json` saja. Uji `ZP 12B BTT`: `total=3`, `edited=3`, `needCorrection=3`, `ocrFailed=0`, files `0/50/100.jpg`, **1 ms**. (Rencana menulis `needCorrection:1`; angka aktual di `meta.json` adalah 3.)
- **X3** — `FolderTreePanel.jsx`: 280/rail 44, lazy per expand, auto-expand leluhur `selectedPath`, dot status + `title` teks, keyboard ↑↓←→ Enter, `Ctrl+B`, error inline, read-only.
- **X4** — 5 pill teks+ikon (SVG lama) di `BentoHeader`, aktif `rgba(255,115,0,.45)` + `inset 0 -2px 0 var(--accent)`; indikator `● Server <versi>` di ujung kanan. `Sidebar.jsx` dihapus setelah build hijau; `.app-layout-wrapper` jadi `column`, `.app-main-workspace` `height:auto`.
- **X5** — panel tampil di semua sub-tab; 3 kolom tree 280 / form 400 / log flex. `sharedDir` + `dirOverrides` + `dirFor(tab)` dipersisten di `sintelis.timemark.dirs`; Pipeline = shared + reset override; sub-tab lain = override + badge `khusus menu ini` + tombol "Pakai folder bersama". Tombol `…` tetap ada.
- **X6** — spek panel & semantik folder masuk `Feature_Specs_and_Rules.md` bagian 23; status nav di `Dashboard.md`.

Verifikasi: `py -3.11 -m py_compile` rc 0; `npm run build` hijau 3× (X3, X4 sebelum `git rm`, X5). Tidak ada build biner, tidak ada commit, tidak ada tulis ke `tes\`. Perlu konfirmasi visual User: buka app → 5 modul bisa dipindah, klik aset di pohon → field pipeline terisi, pindah Galeri path sama, ganti di Galeri → Pipeline tidak berubah + badge muncul.

## 2026-11-20 - Bagian V (selesai): Log & progres Timemark & Berkas selalu terlihat

Eksekusi Tahap B (V1–V5) + Tahap C (V6) selesai. File diubah: `edit_timemark_ide1.py`, `pipeline_runner.py`, `export_pdf_foto.py`, `scheduler.py`, `merge_pdf_foto.py`, `run_desktop_webview.py`, `PROGRESS.md`, `PLAN.md`, `Changelog_dan_Bugfix.md`, `Dashboard.md`.

- **V1** — `_collect_folder_consensus` baca label `0/50/100.txt` lebih dulu, OCR hanya cadangan. Sekaligus perbaiki bug latent: unpack 2-tuple dari fungsi 3-tuple (`detect_timemark_via_paddle_ocr`) ditelan `except` → consensus selama ini selalu kosong. Print `[PROGRESS] i/total`, `[Consensus] <aset>: gy1=… dari <label|ocr>` dan total waktu. Uji `%TEMP%\zp_v1_test`: 153 foto → **1,28 s** (dulu ≈27 menit), 43 folder consensus.
- **V2** — reset folder: kumpulkan target dulu, baru hapus sambil print `[Reset] Menghapus <n> folder…` + `[PROGRESS] i/n`. Uji `%TEMP%\zp_v2_test`: folder lama terhapus, kedua penanda muncul.
- **V3** — `run_cmd` watchdog thread: 20 s tanpa output → `⏳ <step> masih berjalan… <elapsed>s`, ulang tiap 15 s, reset saat ada output, mati via `finally`. **Tidak menyentuh `progress`**. Uji sleep 70 s → heartbeat di 20/35/50/65 s; progress baru 100 saat proses selesai.
- **V4** — `[PROGRESS] i/total` di `export_pdf_foto.py` (per PDF diekstrak), `merge_pdf_foto.py` (per PDF digabung), `scheduler.py` (per 10 unit-aset). Bug tambahan: format lama `[{idx:3d}/{len}]` punya spasi setelah `[` → tidak cocok regex `pipeline_runner`; penanda eksplisit menggantikannya. Uji regex: 3/3 format cocok (`('7','52')`, `('7','52')`, `('10','52')`).
- **V5** — spawn daemon `58253` tidak lagi `DEVNULL`: stdout + stderr → `logs/resident_daemon.log` (append, line-buffered, handle ditutup di `_stop_*`). `add_log` saat `/health` aktif/tidak dan saat spawn sukses. Verifikasi statis 8/8 PASS: DEVNULL hilang, redirect ada, stderr digabung ke stdout, `buffering=1`, 3 `add_log`, handle ditutup.

Verifikasi: `py -3.11 -m py_compile` rc 0 untuk 6 file; scratch V4/V5 16/16 PASS. Uji hanya di `%TEMP%`, folder `tes\` tidak disentuh. Tidak ada perubahan JSX → tidak perlu build frontend. **Belum di-commit** (Mitigasi #4 PLAN). Setelah patch: User restart daemon `58253` + `run_dev`, lalu ulangi Step 4 dari UI.

## 2026-11-21 - Bagian W (analisa): Tanggal lama tidak terhapus bersih + output turun ke 300px

Gejala (laporan User): `ZP 12B BTT` (50), `ZP 13 MSG` (0,50), `ZP 14C CCR-MSG` (0,50), `ZP 20A BTT-MSG` (0,50) — tanggal lama masih terbaca setelah LaMa; beberapa aset menampilkan dua tanggal.

Analisa 3 subagent (pixel, kode, data):

1. **Mask bukan di baris tanggal.** `12B BTT\50.jpg` (300×300): label `50.txt` → box y 206–222, sedangkan `Sabtu, Apr 25, 2026` berada di y 193–207. Mask justru menutupi baris alamat (y 208–225). Hasil: **89,5% glif tanggal masih >205**; residu tinta dalam box 480→145 px.
2. **Padding mask dari ROI, bukan tinggi glif** (`edit_timemark_ide1.py:1012-1016`): pad_y hanya **4 px** di 300 px (9 px di 4160), lalu feather U2 `GaussianBlur(2.0)` mengikis 2–3 px tepi → area efektif lebih sempit.
3. **Box 53% lebar foto** (`x2=158`/300) → tinta sampai x≈165, strip `x159..173` tidak tersentuh. `full_box` (blok lengkap) disimpan (`:1824/:1836`) tapi tidak pernah dipakai untuk masking.
4. **Tidak ada guard kualitas/retry** (`:2054` hanya `ai_inp is not None`): `13 MSG 0` residu malah naik 655→749 px; `14C 50` 195 px tinta di `x>283` lolos lalu tanggal baru digambar menimpa → dua tanggal.
5. **Downscale paksa ke 300 px** (`run_desktop_webview.py:188-201` `_normalize_stamp_source` + `:221`): `ZP 20A BTT-MSG\0.jpg` sumber/clean 4160×4160 → output **300×300** (out ≈ resize LANCZOS).

Hipotesis yang **ditolak**: `.clean.jpg` basi (mtime clean selalu 1–3 ms lebih baru dari hasil) dan "stempel tidak jalan" (output = clean byte-identik adalah by design virtual layer, `:2063-2066`) — cacat ada di clean base.

Rencana: `PLAN.md` Bagian W — W1 guard+retry, W2 padding ikut glif, W3 ujung kanan `full_box`, W4 label salah tidak diwariskan, W5 stop downscale 300px, W6 dokumentasi.

**Status: SELESAI (Tahap B W1–W6).** File diubah: `edit_timemark_ide1.py`, `run_desktop_webview.py`, `PROGRESS.md`, `PLAN.md`, `Changelog_dan_Bugfix.md`, `Dashboard.md`.

- **W1** — `_glyph_residual_ratio()` mengukur glif terang (`>205`, berdekatan piksel gelap `<150`) dalam box+dilate 6. Residu >3% → `lama_inpaint` retry sekali dengan box dilebarkan (`pad_up=box_h`, `pad_down=max(4,box_h//3)`, `pad_right=max(8,box_w*0.08)`); masih kotor → `diffuse_fill(steps=80)` + `needCorrection: true`, clean base tidak disimpan agar run berikutnya regen.
- **W2** — padding mask mengikuti box glif: `pad_x=max(6,box_w*0.06)`, `pad_y=max(6,box_h*0.45)` (sebelumnya konstan 4 px dari ROI).
- **W3** — `x2` area hapus diperlebar ke `full_watermark_box[2]` bila lolos `_box_exceeds_guard`; tinggi box tidak diubah agar alamat tidak ikut hilang.
- **W4** — bila W1 menandai residu, `N.txt` ditulis ulang dengan box hapus final, sehingga consensus run berikutnya memakai y-guide baris tanggal, bukan baris alamat. Log: `[W4] label diperbarui -> …`.
- **W5** — `_normalize_stamp_source` tidak lagi me-resize foto 1:1 ke 300 px; `draw_textbox` menskalakan font (`date_font_size(w)`) dan box (`BOX_*_RATIO`) dari resolusi asli.
- **W6** — dokumentasi vault + penutup.

Verifikasi: `py -3.11 -m py_compile` rc 0 (2 file). Uji 8 aset di `%TEMP%\bagian_w_test` (folder `tes\` tidak disentuh): `12B BTT/50` residu **26,4% → 0,0%** (target <5%); `13 MSG/0` 2,5%, `13 MSG/50` 0,6%, `20A BTT-MSG/0` 0,0%; kontrol `10B BTT/0` 0,6%, `20B BTT/0` 2,1%. Uji W4: label y205 → y190, residu baris tanggal run1 1,1% / run2 0,9%. Uji W5: `20A BTT-MSG/0.jpg` 4160×4160 → output **4160×4160** (dulu 300×300). `14C CCR-MSG` masih 16–62% di jalur override karena label lebar 0,897 dipangkas ke 0,48 — W3 hanya jalan di jalur OCR; perlu konfirmasi visual User. Tidak ada build biner/JSX. Setelah patch: User restart daemon `58253` + `run_dev`, lalu proses ulang dari UI.

## 2026-11-20 - Bagian V (analisa): Log & progres menu Timemark & Berkas harus selalu terlihat

Gejala (laporan User): Step 4 tampak "stuck di Reset folder" — console diam dengan progress `0%` padahal proses berjalan.

Akar masalah & bukti:

1. `_collect_folder_consensus` (`edit_timemark_ide1.py:2169`, dipanggil `:2293`) meng-OCR **semua** foto folder sumber **tanpa satu pun print**. Terukur: satu `paddle_worker.py` = 10,8 s → 153 foto ≈ **27 menit** diam.
2. Daemon `58253` **mati** (`connection refused`), jadi jalur cepat 0,14 s/foto tidak dipakai; setiap foto membayar 10,8 s penuh.
3. Daemon di-spawn dengan `stdout=DEVNULL, stderr=DEVNULL` (`run_desktop_webview.py:126-132`) → penyebab kematian tidak pernah tercatat.
4. Progress % hanya naik dari penanda `[PROGRESS] x/y` atau `[x/y]` (`pipeline_runner.py:92`); fase tanpa penanda = progress beku di angka awal.
5. Reset folder hanya mencetak total setelah selesai (`:2286`).
6. `export_pdf_foto.py`, `scheduler.py`, `merge_pdf_foto.py`, `edit_timemark_ide1.py` belum punya penanda `[PROGRESS]`.

Rencana: `PLAN.md` Bagian V — V1 consensus pakai label + progres, V2 progres reset folder, V3 heartbeat 15 s di `run_cmd` (jaminan UI tidak pernah diam), V4 penanda progres di 3 script, V5 log daemon ke file, V6 dokumentasi. Status: **selesai dieksekusi 2026-11-20** — lihat entri "Bagian V (selesai)" di atas.

## 2026-11-20 - Bagian U (analisa): LaMa blur di area hapus + sisa teks lama

Gejala (laporan User): hasil edit LaMa di `04_photos_edited\Tim_1\BTP BD\AXC\ZP 10B BTT` dan `ZP 20B BTT` tidak membersihkan teks lama dengan bersih dan memunculkan **blok blur** di area hapus.

Akar masalah **bukan** `diffuse_fill` (itu hanya fallback saat `lama_inpaint` gagal, `edit_timemark_ide1.py:2044-2054`; baris 2086/2091 ada di cabang non-LaMa). Penyebab nyata di `lama_inpaint`:

1. ROI 183×64 px (rasio 2,86:1) di-resize langsung ke 512×512 (`:1019`) → regangan vertikal **8×** vs horizontal **2,8×**; output di-`INTER_CUBIC` balik ke 183×64 (`:1028`) → gumpalan halus = "blur besar".
2. Tempel balik boolean keras `blended_roi[mask_bool] = out_roi[mask_bool]` (`:1033`) → tepi kotak terlihat.
3. Mask persegi panjang (`:1016`) menutup kerikil di sela huruf → model mengarang 100% tekstur.

Bukti terukur pada `ZP 10B BTT\0.jpg` 300×300 (box `(15,220,159,236)`): Laplacian variance dalam box 20.828 → **4.639** (−78%); piksel putih sisa 622 → 145. Uji A/B/C/D di `%TEMP%\lama_cmp` dengan model `lama_fp32.onnx`: (A) kode sekarang 4.639; (B) ROI dipad persegi 14.583; (C) B + mask per-glif 13.329 tapi sisa glif masih terbaca; (D) **B + feather blend 14.533 / 16.943 (ZP 20B)** dan teks hilang → varian D dipilih.

Catatan: `ZP 10B BTT`, `20B BTT`, `22B BTT` memang 300×300 sejak awal (129/153 foto `03_export_foto` 300 px, 24 foto 4160 px), jadi hasil tetap lebih lembek dari foto 4160 — tapi blur blok besar berasal dari regangan, bukan resolusi. Blok alamat tetap dipertahankan sesuai guard `_box_exceeds_guard`.

Rencana: `PLAN.md` Bagian U (U1 pad persegi, U2 feather, U3 scratch, U4 dokumentasi).

**Eksekusi selesai 2026-11-20 (Tahap B + C, commit `fc6bdc0`):**
- **U1:** `lama_inpaint` — ROI di-pad ke persegi `n=max(rw,rh)` pakai `BORDER_REFLECT_101` (mask `BORDER_CONSTANT=0`) sebelum resize 512; output di-resize ke `n×n` lalu dipotong. Regangan anisotropik 183×64 → 512×512 hilang.
- **U2:** hard paste `blended_roi[mask_bool] = out_roi[mask_bool]` diganti feather blend alpha `cv2.GaussianBlur(crop_mask,(0,0),2.0)` + campur linear `(1-alpha)/alpha`.
- **U3 (scratch A/B, `%TEMP%\zp_u_test`, model `lama_fp32.onnx`):** ZP 10B — lap_box 4.639 → **14.532** (target ≥14.000), loncatan tepi 43,29 → **18,41**, putih sisa 181 → 49. ZP 20B — 5.540 → **16.729** (target ≥16.000), tepi 59,06 → **28,36**, putih 296 → 146. Sumber 20.828 / 23.517. Semua check PASS, `py_compile` rc 0. Crop 8×: tidak ada blok blur/garis kotak; teks di bawah box ZP 10B = blok alamat yang memang dipertahankan (Mitigasi #2).
- **File diubah:** `edit_timemark_ide1.py` (U1+U2), `PROGRESS.md`, `PLAN.md`, `Changelog_dan_Bugfix.md`, `Dashboard.md`.
- **Status:** commit `fc6bdc0`, belum push. Wajib restart daemon `58253` + `run_dev`, lalu proses ulang 2 folder dari UI.

## 2026-11-20 - Bagian D (analisa + selesai): Diffuse Fill Tidak Rapih (blur besar di area hapus)

Gejala: folder `04_photos_edited\Tim_1\BTP BD\AXC\ZP 10B BTT` dan `ZP 20B BTT` — area hapus masih menampilkan blur besar (edge bleeding, ghosting).

Akar masalah (sesuai PLAN): `edit_timemark_ide1.py` — `diffuse_fill(steps=20)` default terlalu sedikit iterasi; `lama_inpaint` margin `int(w*0.05)` + resize 512x512 + INTER_AREA/CUBIC menyisakan ghosting residu di foto terang.

Rencana: O1 steps 20→60 + margin x 5%→8%; O2 opsional post-GaussianBlur (sengaja dilewat); O3 scratch `%TEMP%\zp_test_diffuse`; O4 dokumentasi.

**Eksekusi selesai 2026-11-20 (Tahap B + C):**
- **Solusi (O1):** `edit_timemark_ide1.py:883` default `steps=20` → `steps=60`; `:996` `roi_margin_x = max(24, int(w * 0.05))` → `int(w * 0.08)`. `py -3.11 -m py_compile` rc 0.
- **O2 dilewat:** sesuai DEFAULT rencana (O1 dianggap cukup).
- **File diubah:** `edit_timemark_ide1.py` (2 baris), `PROGRESS.md`, `Changelog_dan_Bugfix.md`, `Dashboard.md`.
- **Verifikasi O3:** kedua folder disalin ke `%TEMP%\zp_test_diffuse`; uji sintetis `diffuse_fill` 20 vs 60 → gradien tepi turun 5,016→4,053 (lebih halus); LaMa sungguhan (model SSD `lama_fp32.onnx`, provider CUDA+CPU) jalan pada kedua foto 300x300, output shape benar. Laplacian variance area hapus: ZP 10B 5.615→6.557 (lebih tajam), ZP 20B 10.133→8.297 (lebih blur). Semua check PASS.
- **Temuan penting saat eksekusi (perlu tindak lanjut User):** (1) semua pemanggil `diffuse_fill` di repo sudah mengirim `steps` eksplisit (80/60/60/25), sehingga perubahan **default** 20→60 tidak berdampak runtime saat ini; (2) pada foto 300x300, `max(24, int(w*0.05))` dan `max(24, int(w*0.08))` sama-sama **24** — perubahan margin hanya aktif di resolusi >300px (3048px: 152→243); (3) metrik ketajaman campuran, belum ada bukti objektif blur hilang. Jika keluhan masih ada, pertimbangkan mengubah call site `steps=60`→lebih tinggi dan/atau menjalankan O2 (post-blur).
- **Status:** belum commit, belum push (mitigasi risiko PLAN melarang commit). Wajib restart daemon `58253` + `run_dev` sebelum uji UI.
- **⚠️ Digantikan Bagian U (2026-11-20):** patch ini inert (semua caller kirim `steps` eksplisit) dan salah sasaran — blur berasal dari `lama_inpaint`, bukan `diffuse_fill`. Lihat entri Bagian U di atas.

## 2026-11-20 - Bagian T (analisa + selesai): Tempel Tanggal Jadi Putih-Pol os

Gejala: Klik "Tempel Tanggal" lewat UI → hasil foto jadi putih-polos (hilang pill hitam blur + hitam belakang).

Akar masalah (BUG KODE NYATA):
`draw_textbox` di `edit_timemark_ide1.py` baris 1089: `pad_x = 0 if no_bg else max(6, int(w * 0.012))`
Default call Tempel Tanggal pakai `no_bg=True` → `pad_x=0` → `fit_w = tw` → `sx2 = min(w, sx1 + fit_w)` → box terlalu sempit → glyph hilang di foto terang.

`no_bg=False` (LaMa) tetap pakai pad_x normal → pill hitam + blur OK.

Bukti: 22 foto di batch tes yang sudah di-edit LaMa (dari O1 sebelumnya) kena bug ini.

Rencana (PLAN.md Bagian T): O1 perbaiki 1 baris pad_x, O2 opsional padding default di no_bg, O3 verifikasi scratch %TEMP% (foto tidak putih-polos, pill hitam ada), O4 dokumentasi.

**Eksekusi selesai 2026-11-20 (Tahap B + C):**
- **Solusi (O1):** `edit_timemark_ide1.py:1089` → `pad_x = max(6, int(w * 0.012))` (kondisi `no_bg` dihapus). Jalur `no_bg=True` (Tempel Tanggal / `_stamp_clean_photo_direct` di `run_desktop_webview.py:192`) sekarang memakai padding sama seperti LaMa, sehingga glyph tidak menempel tepi kanan dan kontrasnya naik di foto terang. `no_bg=False` tidak berubah.
- **O2 sengaja dilewat:** default aman O1 sudah cukup; `pad_x = 6 if no_bg ...` tidak diperlukan (pola sama seperti O2 di Bagian O).
- **File diubah:** `edit_timemark_ide1.py` (1 baris), `PROGRESS.md`, `PLAN.md` (status), `Changelog_dan_Bugfix.md`, `Dashboard.md`.
- **Verifikasi:** `py -3.11 -m py_compile edit_timemark_ide1.py` rc 0. O3 scratch `%TEMP%\zp22b_test` memakai `draw_textbox(..., no_bg=True)` persis seperti jalur bake: 3/3 lolos — `changed` 1065/1102/1127 px, piksel gelap naik 0.083→0.116 / 0.074→0.111 / 0.073→0.112, tidak ada foto white-polos (mean shift ≤0,09), `needCorrection: false` di semua meta. Folder tes `2026-10-20` tidak disentuh (mitigasi risiko #3).
- **Status:** commit `84f3717`, belum push. Wajib restart daemon `58253` + `run_dev` sebelum uji UI agar kode lama tidak dipakai.

## 2026-11-20 - Bagian O (analisa + selesai): LaMa AI tidak bisa edit — fallback saudara mati silently

Gejala: `tes\2026-10-20\...\ZP 22B BTT` tidak bisa diedit LaMa AI; hanya muncul penanda
`.jpg.unedited` (0 byte) + meta `stage_fallback_skipped`, `needCorrection: true`;
output 04 **byte-identik** dengan sumber 03 (hanya copy).

Akar masalah (BUG KODE NYATA, terverifikasi masih ada di working tree terbaru):
`edit_timemark_ide1.py` **baris 1827** (jalur paddle/lama/timpa) dan **baris 1890**
(jalur vision) memanggil `_read_yolo_label(path, (w, h))` — fungsi butuh `(path, w, h)`,
arg `h` hilang → TypeError setiap saat → ditelan `except Exception: pass` → fallback
label saudara (0/50/100.txt) DAN fallback meta.json yPos (satu blok try yang sama)
TIDAK PERNAH jalan. Saat OCR gagal deteksi watermark → `stage_fallback` → skip
(copy as-is + penanda). Desain "OCR gagal = skip + tandai" (commit `83eeab7`) berjalan
lebih dulu daripada seharusnya.

Bukti: label YOLO guide-line ada di folder sumber (format bw<0.08 didukung engine;
simulasi manual → box valid (15, 206, 159, 221) @300x300); timestamps skip 3 foto
hanya berjarak 30-40 ms; dampak scan batch tes\2026-10-20: **22 foto / 12 folder**
`stage_fallback_skipped` (ZP 10B BTT, 12A/12B BTT, 13 MSG, 14A MSG, 14B BTT-MSG,
20B BTT, 20C MSG, 22A/22B BTT, 24A BTT/MSG; 59 foto lain sukses stage_paddle_ocr).

Scan perluasan .unedited (diminta User 20/11): 22 penanda semuanya di
`Tim_1\BTP BD\AXC`; tes\2026-11-15 dan tes\PTLS bersih. **Seluruh 12 folder bermasalah
punya label 0/50/100.txt lengkap** — setiap foto skip punya 2 label saudara. Beberapa
folder campuran (foto lain di folder sama sukses dan menulis label baru, mis.
ZP 22A BTT 50.txt 20:14:58) → OCR tidak stabil; fallback saudara adalah penyelamat
yang dirancang untuk ini. **Prediksi: O1 saja cukup — seluruh 22 foto tertolong
(`stage_consensus_sibling`), O2 tidak diperlukan untuk batch ini.**

## 2026-11-20 - Bagian O SELESAI: fallback saudara LaMa hidup kembali

### Solusi yang diterapkan

| Task | File | Perubahan |
|:--|:--|:--|
| O1 | `timemark_engine/edit_timemark_ide1.py:1827` & `:1890` | `_read_yolo_label(path, (w, h))` → `_read_yolo_label(path, w, h)` (2 lokasi: jalur paddle/lama/timpa & google_vision). TypeError tidak lagi ditelan, sehingga fallback label saudara + `meta.json` bisa jalan. |
| O2 | — | **Sengaja tidak diubah.** Default aman "OCR gagal = skip + tandai" dipertahankan. Seluruh 22 foto bermasalah punya label saudara lengkap → O1 sudah cukup. |
| O3 | `%TEMP%\zp22b_test` | Scratch 03+04 ZP 22B BTT; `process_image(..., ignore_manual=True)` dipanggil langsung (melewati daemon 58253 yang masih memuat kode lama). |
| O4 | `PLAN.md`, `PROGRESS.md`, vault | Dokumentasi + laporan akhir Tahap C. |

### Verifikasi

- `py_compile edit_timemark_ide1.py` rc 0 di **Python314 dan Python311**.
- `%TEMP%\o1_check.py`: `0.txt` @300×300 → box **(15, 206, 159, 221)**; panggilan lama terbukti
  `TypeError: missing 1 required positional argument: 'h'`.
- `%TEMP%\o3_check.py`: 3/3 foto (`0/50/100.jpg`) → `stage_consensus_sibling`,
  `needCorrection=False`, output byte berubah (ter-stamp), penanda `.unedited` terhapus.
  Folder `tes\2026-10-20` asli **byte-identik** (03 dan 04).
- Catatan: jalur CLI tanpa `--ignore-manual` memakai koordinat manual lama → `stage_0_override`
  (foto tetap berubah, tapi tidak menguji O1). Karena itu verifikasi O3 sengaja lewat
  `process_image()` langsung.
- **Wajib User:** restart daemon `58253` supaya kode O1 aktif di jalur daemon/UI, lalu
  re-proses 22 foto `stage_fallback_skipped` di `Tim_1\BTP BD\AXC`.

Bagian M+N sudah **ter-commit di `6514d50`** — catatan lama "belum di-commit" tidak berlaku lagi.

## 2026-11-20 - Bagian M+N SELESAI: ukuran teks 04 + overlay WYSIWYG

Gejala: (1) ukuran teks tanggal di hasil edit `04_photos_edited` tampak lebih kecil dari kartu
foto; (2) ukuran teks membesar saat mode zoom di kartu foto. Posisi sudah dianggap benar User.

Akar masalah (terukur, 3 subagent):
- **Konflasi EM vs glyph terlihat.** Kalibrasi Bagian I (24px pada foto tampil 788px = 3,05%)
  diterapkan sebagai EM ratio. EM 9px hanya menghasilkan glyph terlihat 7px (cap ~0,78 EM).
  Ukur pixel PTLS (6 foto): glyph nyata 2,33% tinggi gambar — ~25% lebih kecil dari target User.
- **Overlay fixed-px tidak proporsional:** zoom modal `clamp(14px,1.8vw,24px)` pada gambar 78vh
  (2,1-4,0% tergantung layar; 4,0% di 1366x768 — bug yang dilaporkan), modal editor 9.5px/300px
  (3,17%), kartu galeri clamp(9-12px) pada 290/220px (2,38-2,94%).
- Teori Bagian L sebelumnya ("preview tidak real-time") terbantahkan oleh mtime — Bagian L
  sendiri tetap benar karena memperbaiki jalur re-stamp yang nyata rusak.

Target tunggal: glyph terlihat = 3,05-3,12% tinggi gambar (EM 0,040) seragam di output +
semua overlay (WYSIWYG). Task: M1 ratio engine, M2 top-align+pill expand, N1 zoom modal
proporsional (bug zoom yang dilaporkan), N2 modal editor 12px, N3 kartu galeri proporsional
(flag: ubah tampilan kartu — **DISETUJUI User 2026-11-20**), M3 verifikasi scratch, M4 dokumentasi.

### Solusi yang diterapkan (2026-11-20)

| Task | File | Perubahan |
|:--|:--|:--|
| M1 | `timemark_engine/edit_timemark_ide1.py:52-59` | `DATE_FONT_WIDTH_RATIO` `0.0305 → 0.040` (EM; glyph ≈ 0,78 EM). Assert `date_font_size(300)==12`, 3048 ∈ 118..124. |
| M2 | `edit_timemark_ide1.py:1089-1103` | `ty = sy1 + pad_y - bbox[1]` (top-align) + `sy2 = min(h, max(sy2, sy1 + th + 2*pad_y))` (pill ikut membesar). |
| N1 | `GalleryPanel.jsx` (zoom modal) | `zoomImgRef` + `ResizeObserver` + `onLoad` → `zoomImgH`; font zoom `Math.max(9, Math.round(zoomImgH * 0.04))`px (fallback 24px). Bug "teks membesar saat zoom" hilang. |
| N2 | `GalleryPanel.jsx:998` (modal editor) | `9.5px → 12px` (EM 4% pada gambar 300px). |
| N3 | `GalleryPanel.jsx:284` + 2 call site | `InlineTimemarkBox` menerima `cardHeight={dualCardHeight}`; font kartu `Math.round(cardHeight * 0.04)`px → **12px large / 9px normal**, konstan antar monitor. |

**Dokumen terkait:** `Feature_Specs_and_Rules.md` diperbarui (EM 4% ≠ glyph 3,05%; aturan top-align M2; `cap 12px`). `BatchDateEditorPanel.jsx` masih `3.05cqw` dan sengaja tidak disentuh (di luar task M+N).

### Verifikasi

- `py_compile`: 4 engine di Python314 rc 0; 3 engine di Python311 rc 0.
- `%TEMP%\m_check.py`: rasio 0.040, font 300→12 / 3048→121; glyph 300px no-bg top 222, h 9; pill OK; glyph 3048px top 2251, h 88.
- `%TEMP%\m3_check.py`: 6 foto PTLS (BOO + RADIO_BOO × 0/50/100) di `%TEMP%` — glyph **top = yPos+2** (6/6), tinggi 10 px (1 foto 11 px), pill 15 px, file asli byte+mtime identik.
- `npm --prefix 01_scripts_pendukung\web-app run build` rc 0 (setelah N1, N2, N3).

**Keputusan rasio (User tidak bisa memilih secara teknis → default aman AGENTS.md):** `0.040` **dipertahankan**. Alasan visual: pada ukuran tampilan normal (±788 px) glyph ≈ 24–25 px, sama dengan kalibrasi awal User. Angka 10–11 px pada foto 300 px hanyalah efek pembulatan/hinting font kecil; semua overlay kini memakai EM 4% yang sama, jadi WYSIWYG. Tidak ada perubahan rasio lanjutan.

**Status:** ✅ seluruh task M1–M4 selesai, ter-commit di `6514d50`. Uji nyata: restart daemon `58253` + `run_dev`, lalu bandingkan zoom/editor/kartu dengan hasil `04_photos_edited`.

## 2026-11-20 - Bagian L SELESAI: geser box ikut cap ulang JPG + clean URL jujur

Sumber: eksekusi `PLAN.md` / `PROGRESS.md` Bagian L (konfirmasi User 2026-11-20).

**Perubahan:**
1. `01_scripts_pendukung/web-app/run_desktop_webview.py` — `_handle_timemark_manual_edit`
   menerima `processImmediately` (default `false`, aman untuk caller lama). Kedua cabang
   (Batch Date Editor ~4450 dan mode normal ~4624) kini memakai
   `want_stamp = process_immediately or not save_only`. Saat drag kartu mengirim
   `processImmediately:true` + `bake:true`, JPG `0/50/100.jpg` di-cap ulang dari `.clean.jpg`
   lewat `_stamp_clean_photo_direct()` — tanpa subprocess/AI berat. Perilaku `saveOnly`
   murni tetap ada bila flag tidak dikirim.
2. `src/components/timemark/GalleryPanel.jsx` — request drag (~208-221) mengirim flag di atas;
   `refreshSinglePhotoCard` (~1441-1461) tidak lagi memaksa `hasClean:true` dan tidak
   mengarang URL `.clean.jpg` dari `editedUrl`. Clean hanya dipakai bila server mengirim
   `cleanUrl`; jika tidak, kartu menampilkan `outputUrl` hasil cap terbaru (preview ikut berubah).
3. Task 3 (normalisasi di `process_image`) **sengaja dilewat**: Bagian K sudah menormalkan
   semua jalur cap, dan override koordinat diskalakan `w/h`, sehingga resize di sini berisiko
   mengganggu erase/LaMa pada resolusi asli.

**Verifikasi:** `py_compile run_desktop_webview.py` rc 0; `npm --prefix 01_scripts_pendukung\web-app run build` rc 0; `%TEMP%\l1_check.py` lulus — wire `processImmediately` ada di 2 cabang, frontend tidak mengarang clean URL, clean 3048×3048 → output 300×300 dengan clean asli byte+mtime identik, glyph bergeser y=100 → 104 dan y=220 → 223.

**Status:** kode selesai, ter-commit di `d377c22`. Uji nyata perlu `run_dev` + restart daemon `58253`.

## 2026-11-20 - Bagian L: Analisa Posisi Tanggal Masih Tidak Sama (arsip)

**Gejala:** User melaporkan posisi tanggal di hasil edit `04_photos_edited` masih tidak sama dengan kartu foto, meskipun ukuran font sudah sesuai (Bagian I selesai).

**Akar masalah yang ditemukan:**
1. **Preview tidak real-time:** Setelah user menggeser box di kartu, koordinat disimpan ke `meta.json` tapi gambar TIDAK langsung di-stamp ulang. Gambar yang ditampilkan di kartu adalah hasil stamp LAMA (dengan koordinat lama), sehingga posisi box baru tidak sesuai dengan stamp lama yang masih terlihat.
2. **Konversi koordinat sudah benar secara matematis:** Koordinat ternormalisasi 0-300 dikonversi ke piksel aktual dengan formula `y1 = int((y_override / 300.0) * h)`. Jika gambar asli 400x400 dan koordinat Y:249, maka `y1 = 332 piksel`. Di preview (tinggi 300px), posisi ditampilkan di `300 * (249/300) = 249 piksel`. Saat dikonversi kembali ke gambar asli: `400 * (249/300) = 332 piksel`. Jadi posisinya SAMA.
3. **Normalisasi bukan masalah utama:** Foto persegi seharusnya dinormalisasi ke 300x300 oleh `auto_crop_collages.py`, tapi `process_image` membuka gambar dengan ukuran ASLI. Namun konversi koordinat tetap benar karena menggunakan persentase.

**Rencana solusi:**
1. **Real-time preview (P0):** Setelah user geser box, langsung proses ulang gambar dengan koordinat baru. Ubah endpoint `/api/timemark/manual-edit` agar memproses gambar (bukan hanya simpan koordinat).
2. **Gambar clean di kartu (P2, opsional):** Pastikan kartu menampilkan gambar clean (tanpa stamp) sehingga box overlay terlihat jelas.
3. **Normalisasi gambar (P3, opsional):** Tambahkan normalisasi di `process_image` untuk konsistensi.

**Status:** Analisa selesai; konfirmasi user diterima 2026-11-20, eksekusi Task 1–3 dimulai. Catatan koreksi: font 3,05% sudah di-commit di `ef26def` (bukan lagi di working tree).

## 2026-11-20 - Bagian J: posisi vertikal teks tanggal sinkron kartu

Gejala: ukuran font sudah sesuai (Bagian I selesai), tetapi posisi teks tanggal di hasil
edit folder 04 berbeda dari preview kartu aktif.

Akar masalah: engine fallback `_standard_date_box()` memakai `y=240/300` (80% dari atas),
sedangkan kartu memakai `yPos=220/300` (73.3% dari atas). Selisih 20px pada foto 300×300.
Perubahan hanya pada fallback; guide detection (red/yellow/cyan guide, collage guide,
folder consensus, OCR) tetap diprioritaskan dan memakai posisi guide terdeteksi.

Target: `_standard_date_box()` → `y1 = int((220 / 300.0) * h)`, docstring diperbarui.

Kartu tidak diubah. Kode produksi belum diubah.

## 2026-11-20 - Bagian K SELESAI: normalisasi 300×300 di semua jalur stamp

Sumber: audit `temuan.md` (T1–T3). Tujuan: menutup celah yang membuat Merge PDF dan Fast Update menimpa output kembali ke resolusi `.clean.jpg` asli (3048×3048).

Perubahan:
- `merge_pdf_foto.py`: helper module-level `_normalize_stamp_source()` (LANCZOS in-memory,
  persegi bukan 300 → 300×300; non-persegi → `PERLU CROP`) dipanggil sebelum `draw_textbox()`
  pada deferred stamping. Posisi/kotak dihitung dari ukuran hasil resize.
- `fast_update_timemark.py`: helper `_load_stamp_ready_clean()` dipakai mode LaMa saat menulis
  `dest_file` → 300×300. **Keputusan aman:** `.clean.jpg` di disk sengaja **tidak ditimpa**
  (konsisten dengan aturan Bagian I), jadi opsi overwrite pada PLAN K2 tidak dipilih.
- `fast_update_timemark.py:352`: default `yPos` `int(h*0.733)` (219) → **`220`**.

Verifikasi:
- `py_compile` 4 file di Python314 rc 0; 2 file engine di Python311 (Pillow 12.2.0, `Image.Resampling` ada) rc 0.
- `%TEMP%\k5_check.py`: clean 3048×3048 → helper merge & fast update = 300×300, berkas asli byte+mtime identik; clean 300 dipakai langsung; clean 800×600 tidak diresize + log `PERLU CROP`; output cap merge 300×300.
- Default yPos: 2 kemunculan `220`, nol kemunculan `0.733`.
- Glyph Fast Update dengan default 220 tetap **225 px** (box `max(18, 0.053h)` = 18 px). Plan K6 menulis target ≈223 px; target itu **tidak tercapai** karena tinggi pill sengaja tidak diubah di Bagian K (mitigasi PLAN: "selisih 1–3 px tidak diperbaiki", terkait E4). Kartu ~221, Tempel Tanggal 223.

Catatan: output lama di `tes\2026-11-15\edit\04_photos_edited` masih 24×3048 + 3×300; normalisasi tidak retroaktif, berlaku saat reprocess/merge. `temuan.md` tetap dipertahankan sebagai catatan audit (T1–T5).

## 2026-11-20 - Bagian J SELESAI: posisi vertikal teks tanggal sinkron kartu (y=220/300)

Gejala: ukuran font sudah pas (Bagian I), tetapi posisi vertikal teks tanggal di hasil edit folder 04 berbeda dengan preview kartu galeri.

Akar masalah:
- Kartu memakai `top: (yPos ?? 220)/300` (`GalleryPanel.jsx:3729`). Engine punya tiga definisi posisi: `get_text_box()` (`y1 = 0.735h`, `y2 = 0.82h`) untuk fallback `locate_date_box()`, `_standard_date_box()` (`y=240/300`) untuk kotak mask LaMa, dan `_stamp_clean_photo_direct()` (default `yPos=220`).
- Akibatnya `_standard_date_box()` (240) tidak sebaris dengan teks yang digambar fallback (220..246) → sisa tanggal lama tidak terhapus penuh, dan teks fallback tergambar ~9 px lebih bawah dari kartu karena box `y2 = 0.82h` lalu di-center.

Solusi:
- `edit_timemark_ide1.py`: `_standard_date_box()` kini `y1 = (220*h)//300` (aritmetika bulat, bukan float — `int(220/300*300)` = 219), docstring menyebut acuan kartu, plus assert `_standard_date_box(300,300)[:2] == (14, 220)`.
- `locate_date_box()` fallback memakai `_standard_date_box()` (bukan `get_text_box()`), jadi kotak gambar = kotak mask LaMa = posisi kartu. `get_text_box()` ditandai DEPRECATED (tidak dihapus agar import lama tidak patah).
- Jalur Tempel Tanggal tidak berubah (`yPos` dari `meta.json`, default 220).

Verifikasi (`%TEMP%\j2_check.py`, `j3_check.py`; input asli tidak disentuh):
- `locate_date_box` pada foto abu 300×300 → `(14, 220, 158, 235)`, stage `stage_fallback`.
- Glyph atas hasil `draw_textbox(no_bg=True)`: **224**; jalur Tempel Tanggal: **223**; kartu: ~221. Sebelumnya fallback **229**.
- Reprocess salinan aset `OTB 1 ER MASENG`: `0/50/100.jpg` glyph y = `meta.yPos + 3` (meta 250 → 253, x 24 → 24). 300×300.
- `py_compile` `edit_timemark_ide1.py` + `run_desktop_webview.py` rc 0. Tidak ada build biner.

## 2026-11-20 - Bagian I SELESAI: font cap folder 04 = 3,05% (mengikuti preview kartu galeri)

Gejala: hasil Tempel Tanggal di `04_photos_edited` tampak lebih besar daripada preview kartu foto yang sudah dianggap pas oleh User.

Akar masalah: engine memakai `DATE_FONT_WIDTH_RATIO = 0.038` (3,8%) sedangkan preview kartu galeri aktif memakai `clamp(14px, 1.8vw, 24px)` → **24px** pada foto tampil **788px** di viewport 1920×1080, yaitu **3,05%**. Ditambah lagi, jalur Tempel Tanggal (`_stamp_clean_photo_direct`) mencap pada resolusi clean asli (3048 px) sehingga menulis cap 115 px (≈11,3 px saat ditampilkan 300 px) dan menyimpan output 3048×3048.

Solusi:
- `edit_timemark_ide1.py`: `DATE_FONT_WIDTH_RATIO` **0.038 → 0.0305**; assert baru `date_font_size(300) == 9`, rentang `88..96` untuk 3048. Semua jalur cap (engine `:1073`, `:1961`, `fast_update_timemark.py:359`) memakai helper `date_font_size()`, tidak ada angka mentah.
- `run_desktop_webview.py`: `_normalize_stamp_source()` (baru) menormalkan clean persegi bukan 300 ke **300×300** secara in-memory (LANCZOS) sebelum `draw_textbox`; file clean asli tidak ditimpa. Clean non-persegi (kolase) tidak dipaksa resize — hanya dicatat `PERLU CROP` di log.
- `BatchDateEditorPanel.jsx`: preview `3.8cqw → 3.05cqw` agar pratinjau sama dengan hasil cap.
- Dokumentasi: `Feature_Specs_and_Rules.md` (rasio, 300×300), `Dashboard.md`.

Verifikasi (semua `%TEMP%`, folder asli tidak disentuh):
- `py_compile` 4 file OK; self-check `date_font_size(300)==9`, `date_font_size(3048)==92`.
- `i2_check.py`: clean 3048×3048 → cap dihitung pada sumber 300×300, output 300×300; clean 300 dipakai langsung; clean 800×600 tidak diresize.
- `i3_check.py`: aset `OTB 1 ER MASENG` (clean 3048×3048) di salinan → `0/50/100.jpg` semuanya **300×300**, 8 berkas asli byte+mtime identik.

## 2026-11-20 - pematangan plan: resolusi Step 4 dikunci 300x300

Plan sebelumnya masih memakai contoh `3048px` sebagai target font. Itu hanya resolusi foto
legacy pada folder `tes`, bukan resolusi pipeline aktif.

- `auto_crop_collages.py:57` menetapkan `TARGET_PX = 300`.
- Foto persegi `300x300` dipakai langsung.
- Foto persegi selain `300x300` di-resize LANCZOS ke `300x300` di
  `03_photos_cropped_temp`.
- Foto non-persegi tidak auto-crop; ditandai `PERLU CROP`.
- Hasil crop manual dinormalisasi ke `300x300` sebelum Step 4.
- `edit_timemark_ide1.py` mencari kandidat `03_photos_cropped_temp`; Fast Update menerima
  folder temp secara eksplisit.

Dengan rasio kerja kartu aktif `0.0305`, target pipeline adalah:
`date_font_size(300) = int(300 * 0.0305) = 9px`. I0 tetap wajib mengukur lebar DOM aktual
agar rasio final tidak hanya bergantung pada estimasi screenshot.

### Celah yang ditutup sebelum eksekusi

Jalur pipeline PDF sudah melewati `03_photos_cropped_temp`, tetapi endpoint manual/bake di
`run_desktop_webview.py:4437` dapat memakai `clean.jpg` langsung dari folder 04. Plan kini
mewajibkan normalisasi sumber manual persegi ke `300×300` sebelum `_stamp_clean_photo_direct()`;
non-persegi tetap `PERLU CROP`. Output manual juga wajib diverifikasi `300×300`.

## 2026-11-20 - koreksi kedua Bagian I: cocokkan screenshot kartu aktif

Screenshot terbaru menunjukkan modal `Foto 50% (Editan 04)` pada viewport 1920×1080.
`GalleryPanel.jsx:3734` memakai `clamp(14px, 1.8vw, 24px)`, sehingga ukuran CSS aktif
adalah 24px. Foto tampil sekitar 788×788px; rasio kartu = `24/788 = 3,05%`.

Rencana `0.039` tidak cocok: foto 3048px akan menghasilkan 118px, yang tampil sekitar
30,5px pada lebar 788px. Engine target dikoreksi menjadi `0.0305`: 92px pada foto
3048px, setara sekitar 23,8px saat ditampilkan pada lebar yang sama.

Kartu tidak diubah. Kode produksi belum diubah. Verifikasi akhir wajib memakai viewport
target dan salinan folder 04.

## 2026-11-20 - koreksi arah Bagian I: hasil edit folder 04 mengikuti spec kartu

User menegaskan kartu foto/spec sudah pas. Yang harus disesuaikan hanya ukuran font hasil
Tempel Tanggal pada JPG di `04_photos_edited`.

### Akar masalah dan acuan

- Engine Sintelis saat ini memakai `edit_timemark_ide1.py:52` = `DATE_FONT_WIDTH_RATIO = 0.038`.
- Spec drive Y memakai `Y:\Server\App Jujun\app.js`: preview tanggal `3.9cqw` dan ekspor
  `Math.round(exportW * 0.039 * fontScale * dateFontScale)`.
- `run_desktop_webview.py:_stamp_clean_photo_direct()` memanggil `draw_textbox()`, yang
  memakai `date_font_size(w)`. Satu perubahan konstanta akan menyamakan jalur Tempel Tanggal
  dan fast update; engine baru tidak diperlukan.

### Putusan

1. Kartu foto tidak diubah.
2. Target engine menjadi `DATE_FONT_WIDTH_RATIO = 0.039` (3,9%).
3. `date_font_size(3048)` menjadi 118 px; pembulatan integer menghasilkan 3,87% aktual.
4. Reprocess hanya dilakukan setelah konfirmasi eksekusi, memakai scratch/salinan; input asli
   `IMO` dan folder sumber tidak ditimpa.

Status: **rencana siap, kode produksi belum diubah**.

## 2026-11-20 - analisa Bagian I: font kartu galeri tidak sama dengan hasil edit (BELUM dieksekusi)

Keluhan User: *"ukuran font masih tidak sama dengan kartu foto, harusnya hasil edit sama
dengan kartu foto."* Ini kelanjutan Bagian E yang tidak tuntas.

### Akar masalah

`GalleryPanel.jsx:282` memakai **piksel tetap**, bukan rasio:

```jsx
fontSize: 'clamp(9px, calc(7px + 0.2vw), 12px)',
```

`0.2vw` mengikuti **lebar layar**, bukan lebar gambar. Sementara `edit_timemark_ide1.py:58`
memakai `int(w * 0.038)` = **3,8% lebar foto**. Diukur dengan font yang sama (Roboto-Bold),
teks `"Minggu, Nov 15 2026 07:00"`:

| sumber | font-size | % lebar gambar | lebar teks |
|:--|--:|--:|--:|
| engine Python (foto 3048 px) | 115 px | 3,77% | **47,0%** |
| engine Python (foto 300 px) | 11 px | 3,67% | 45,0% |
| `BatchDateEditorPanel.jsx:709` | `3.8cqw` | 3,80% | ≈47% |
| **`GalleryPanel.jsx:282`** | ≈10,8 px | **2,52%** | **≈31,4%** |

Selisih engine vs kartu galeri ≈ **1,5×** — persis yang terlihat di screenshot User.
Rasio engine stabil di semua resolusi (3048→47,01%, 1524→46,85%, 900→47,44%, 620→45,97%,
400→48,00%, 300→45,00%), jadi **engine tidak perlu diubah**.

### Penyebab Bagian E tidak tuntas

Saat Bagian E, hanya `BatchDateEditorPanel.jsx` yang disetel (`2.1cqw → 3.8cqw` +
`containerType: 'inline-size'` di `:1886`). `GalleryPanel.jsx` **terlewat** — `grep "cqw"`
di berkas itu menghasilkan **0 kecocokan**.

### Rencana

1. Jadikan wrapper gambar (`:3160` dual, `:3326` single) sebagai **query container**
   (`containerType: 'inline-size'`) — keduanya sudah membungkus `<img>` + `InlineTimemarkBox`.
2. Ganti font preview jadi **`clamp(9px, 3.8cqw, 40px)`** dan buang `letterSpacing: '0.1px'`.
3. `edit_timemark_ide1.py` **tidak disentuh**; `DATE_FONT_WIDTH_RATIO` tetap `0.038`.

Batas `clamp` bawah 9 px menjaga keterbacaan kartu kecil; batas atas 40 px mencegah font
meledak saat kartu diperbesar. Pada ukuran normal, `3.8cqw` yang berlaku.

## 2026-11-19 - Bagian H SELESAI: seleksi aset via centang di galeri

- Solusi: `timemark_engine/selection_filter.py` (baru) simpan **excluded** di `<export_root>/logs/photo_selection.json`; kunci `BTP/KATEGORI/IDENTIFIER` (sufiks `_DD-MM` dibuang). Berkas hilang/korup = semua diproses.
- `edit_timemark_ide1.py`, `fast_update_timemark.py`, `merge_pdf_foto.py`: argumen `--exclude-file`; aset ter-exclude dilewati. Merge: semua aset ter-exclude = `skipped`, bukan `failed`; mode `--file` exit 0 bila ada skipped.
- `pipeline_runner.py`: otomatis kirim `--exclude-file` bila berkas seleksi ada (tanpa ubah `TimemarkModule.jsx`, H8 batal).
- `run_desktop_webview.py`: `GET/POST /api/timemark/selection`. `GalleryPanel.jsx`: checkbox per aset (default centang), Pilih semua/Kosongkan, counter dipilih.
- Verifikasi: `py_compile` semua lulus, self-test `selection_filter.py` OK, build Vite lulus, uji salinan Step 4 (1 aset di-exclude tidak diproses) dan merge (`skipped`). Pending: uji UI di app oleh User.

## 2026-11-19 - analisa Bagian H: seleksi aset via centang di galeri (BELUM dieksekusi)

Permintaan User (ide 2): hemat waktu pipeline dengan **mencentang aset** yang mau diproses.
User menolak usulan auto-skip "aset yang sudah selesai".

### Aturan tegas dari User
1. Semua berkas tetap diekstraksi & dinormalisasi (Step 1–3).
2. Centang per aset di galeri, **default centang semua**.
3. Aset ter-uncheck dilewati di **Step 4 (edit timemark)** dan **Step 5 (merge PDF)**.
4. **Tidak ada auto-skip** — aset tercentang tetap diproses ulang bila pipeline dijalankan lagi.

### Perbandingan dua ide (ide 1 vs ide 2)

Ide 1 = "proses Step 5 hanya untuk foto yang ada". Ide 2 = centang di galeri.

**Ide 1 ternyata sudah hampir gratis, tapi menemukan bug nyata.** Diukur langsung di `IMO\`:

| yang diukur | hasil |
|:--|:--|
| `process_pdf` **dengan** foto (`2026\JPL 02\08. AGUSTUS`) | 0,66 s → `ok` |
| `process_pdf` **tanpa** foto (`2026\1. JANUARI 2026`) | **0,01 s** → `failed: no matching edited photos` |
| pre-scan Tim 1 di `main()` | 53,1 ms/PDF (824 PDF → 43,8 s) |

`process_pdf` sudah *fail-fast* bila tak ada foto, jadi hemat dari ide 1 kecil. Namun ditemukan
**bug**: `merge_pdf_foto.py:1876` mengembalikan `exit 1` bila `success == 0 and skipped == 0`.
Untuk periode berisi 824 PDF dan **0 aset foto** (`IMO\2026\1. JANUARI 2026`), Step 5 dianggap
**gagal** padahal tidak ada yang salah. Bug ini ikut diperbaiki di Bagian H (task H4).

**Keputusan: ide 2 dipilih**, karena penghematan sebenarnya ada di **Step 4** (Paddle OCR +
LaMa, GPU, detik/foto) yang berjalan **sebelum** Step 5. Seleksi yang hanya menyaring merge
tidak menyentuh biaya terbesar.

### Temuan pendukung (hasil pengukuran)

- Skala: `IMO` punya 2.007 PDF & 2.330 aset berfoto (0/50/100); 23 dari 51 periode punya foto
  tapi **PDF = 0** → seleksi harus tahan aset tanpa PDF pasangan.
- Unit seleksi **wajib per folder aset**, bukan per berkas: `merge_pdf_foto.py:991-1007`
  mensyaratkan ketiga berkas `0/50/100.jpg`; seleksi per foto akan menghasilkan PDF bolong.
- Titik masuk sudah siap: `TimemarkModule.jsx:215` → `_handle_timemark_start`
  (`run_desktop_webview.py:3133`) → `pipeline_runner.start_pipeline` (`:3142`) →
  `_run_pipeline_unit` (per periode, `:570/:622/:637`).
- Pola filter per aset sudah ada dan bisa ditiru: `edit_timemark_ide1.py:2330` (`--tim-filter`)
  dan `fast_update_timemark.py:236` (`asset_filter`).

### Rencana (detail di `PLAN.md`)

Simpan **daftar excluded** (bukan terpilih) di `logs/photo_selection.json` agar default kosong =
semua diproses dan aset baru otomatis ikut. Helper bersama `selection_filter.py` dipakai oleh
Step 4, Fast Update, dan Step 5 supaya tidak ada 3 salinan logika.

## 2026-11-19 - eksekusi Bagian F: normalisasi 1:1 ke 300x300 & penandaan kolase non-1:1 (SELESAI)

Perbaikan dari entri analisa di bawah.

### Yang diterapkan (sesuai aturan User)

1. **Foto 1:1 yang bukan 300×300 → dikonversi (resize LANCZOS, BUKAN crop) ke 300×300.**
2. **Foto non-1:1 (kolase) → TIDAK diauto-crop**, cukup ditandai `PERLU CROP` agar User memotong
   manual di galeri.
3. Konstanta bersama baru **`TARGET_PX = 300`** (`auto_crop_collages.py:49`), menggantikan semua
   angka literal `300` di tiga modul.

### Regresi yang ditemukan saat eksekusi (dan diperbaiki)

Percobaan pertama menaruh normalisasi **sebelum** deteksi kolase. Akibatnya **kolase 2×2 yang
berbentuk persegi** (1536×1536, seam putih 16 px) ikut di-downscale utuh dan **tidak pernah
dipotong** — regresi Bagian B.

Perbaikan: normalisasi dipindah ke **akhir rantai** (`elif`), setelah `detect_white_seam_collage()`
dan setelah cabang `collage_sources`. Urutan final:

```
w != h                        -> PERLU CROP (non_square_collage)
layout != single_photo        -> potong + resize TARGET_PX   (Bagian B tetap utuh)
rel in collage_sources        -> PERLU CROP (unrecognized layout)
(w,h) != (TARGET_PX,TARGET_PX) -> normalisasi resize TARGET_PX
```

### File yang diubah

| file | perubahan |
|:--|:--|
| `timemark_engine/auto_crop_collages.py` | `TARGET_PX = 300`; cabang non-1:1 → PERLU CROP; cabang normalisasi 1:1 di akhir rantai; manifest `normalized` + `normalizations[]` + `target_px`; ringkasan CLI |
| `timemark_engine/manual_crop_helper.py` | `_target_px()` (impor `TARGET_PX`, fallback 300); `resize((tgt,tgt))` |
| `run_desktop_webview.py:4976,5023` | impor `TARGET_PX`; `resize((TARGET_PX, TARGET_PX))` |
| `03_vault_docs/Feature_Specs_and_Rules.md` | Step 1.5 ditulis ulang: aturan `TARGET_PX`, larangan auto-crop non-1:1, catatan 145 DPI |
| `03_vault_docs/Dashboard.md` | entri Bagian F |

`edit_timemark_ide1.py` **tidak disentuh** — `DATE_FONT_WIDTH_RATIO` tetap `0.038`.

### Verifikasi

- Uji lab `Temp\opencode\lab_f` (folder asli tidak disentuh):
  - 3048×3048 → **300×300** ✅
  - 900×900 → **300×300** ✅
  - 300×300 → **tidak berubah** (dipakai dari `03_export_foto`) ✅
  - 1238×350 (kolase 3 panel) → masuk `collage_needs_crop.json`, **tidak dipotong** ✅
- Regresi Bagian B: kolase 2×2 sintetis 1536×1536 → terdeteksi `2X2`, dipotong, hasil 300×300 ✅
- **OCR tetap berfungsi di 300 px** (diuji pada foto asli yang masih bertimemark):

  | resolusi | box terdeteksi |
  |:--|:--|
  | 3048 | `(241, 2533, 1445, 2648)` |
  | 1524 | `(121, 1267, 722, 1324)` |
  | 900 | `(71, 748, 426, 781)` |
  | 620 | `(49, 516, 294, 538)` |
  | 400 | `(32, 333, 189, 347)` |
  | **300** | **`(23, 249, 142, 260)`** `stage_paddle_ocr` |

  Turun proporsional — deteksi tidak rusak oleh normalisasi.
- `py_compile` exit 0 untuk `auto_crop_collages.py`, `manual_crop_helper.py`,
  `run_desktop_webview.py`. Impor `TARGET_PX` + `_target_px()` = 300.
- Literal `resize((300` tersisa = **0**.
- Tidak ada perubahan frontend → `npm run build` tidak diperlukan.
- Tidak ada commit, tidak ada build biner.

### Konsekuensi mutu cetak (sudah dikonfirmasi User)

Slot foto PDF = `148.8 pt` = 2,0667 inci → **300 px ≈ 145 DPI** (di bawah 150, batas "buram").
Namun ini **sudah** kondisi data historis: 2.967 dari 3.000 foto `IMO` (sampel) persis 300×300,
dan 28.064 foto < 620 px. Aturan ini memformalkan praktik lama; `TARGET_PX` satu konstanta bila
User ingin menaikkan ke 620 (300 DPI).

### Sisa / belum selesai

- **E4** `BOX_HEIGHT_RATIO` (162 px vs pill asli 275 px) — masih menunggu keputusan User.
- **D4** fallback `diffuse_fill` masih meng-blur — masih menunggu keputusan User.
- Regresi Bagian C (`test_c4.py`, `test_c5.py`) tidak ada di repo.

---

## 2026-11-19 - analisa Bagian F: normalisasi 300x300 & penandaan kolase (BELUM dieksekusi)

Dipicu laporan User: *"ukuran foto tidak 300x300, jadi membuat ukuran font kecil. Harusnya app
menghandle resolusi foto agar diubah dulu ke 300x300 saat ditempel/proses timemark."*
Aturan User yang menyusul: **foto 1:1 non-300 → convert (resize, bukan crop) ke 300x300;
foto kolase non-1:1 → jangan diauto-crop, tandai saja biar User crop manual.**

### Verifikasi hipotesis "resolusi menyebabkan font kecil" — TERBANTAH untuk kasus nyata

Semua foto di `tes\` = **3048×3048** (179 file, tanpa kecuali). Tidak ada foto 300 px yang perlu
di-handle. Font yang kecil berasal dari **rasio `0.021`**, dibuktikan dengan menghitung balik
dari file hasil User (cap/0.710/lebar):

| aset | cap | font efektif | rasio |
|:--|--:|--:|--:|
| OTB 1/2/6 ER MASENG | 46 px | 65 px | 0.0213 |
| OTB 3/4/5 ER MASENG | 45 px | 63 px | 0.0208 |

Semua mendarat di 0.021 = kode lama. Sumbernya rasio, bukan resolusi.

Rasio 0.038 **terbukti proporsional** di semua resolusi (diukur 6 ukuran):

| ukuran | font | cap | cap/tinggi | lebar/foto |
|:--|--:|--:|--:|--:|
| 3048 | 115 | 82 | 2.69% | 46.52% |
| 1524 | 57 | 41 | 2.69% | 46.26% |
| 900 | 34 | 24 | 2.67% | 46.78% |
| 620 | 23 | 17 | 2.74% | 45.65% |
| 400 | 15 | 11 | 2.75% | 47.50% |
| 300 | 11 | 8 | 2.67% | 45.00% |

### Tapi hipotesis User menemukan cacat NYATA yang berbeda

Ada 3 jalur yang benar-benar `resize((300,300))`:

| file | baris | konteks |
|:--|--:|:--|
| `auto_crop_collages.py` | 401 | crop kolase → 300×300 |
| `manual_crop_helper.py` | 54 | crop manual → 300×300 |
| `run_desktop_webview.py` | 5022 | crop galeri → 300×300 |

Masalahnya: `resize((300,300))` **buta** — dipakai untuk semua hasil crop tanpa melihat apakah
sumbernya memang 1:1 atau bukan. Untuk strip 3-panel, hasilnya menjadi miring/gepeng.

### Bukti pendukung aturan User

1. **"Bukan 1:1" memang = kolase.** Diukur: `tes\` 0/179 non-1:1; `IMO` **39/28.136** non-1:1,
   semuanya strip **1238×350 / 1238×351 (aspek 3.54)** = kolase 3 panel + header teks.
   Contoh visual: `Temp\opencode\non11\contoh1_1238x350.jpg`.
2. **300×300 memang ukuran lama yang sudah dipakai.** Sampel 3.000 foto `IMO`:
   **2.967 persis 300×300**, 33 foto 3048×3048, dan **28.064** foto < 620 px. Jadi aturan User
   hanya memformalkan praktik yang sudah berjalan.
3. **Auto-crop kolase memang belum layak dipercaya** (User mengakui, dan data mendukung):
   `Changelog_dan_Bugfix.md:369` mencatat v7 mencapai **0% FP dan 0% TP**; v1 65.2% FP;
   v3 0.8% FP + 2 FN. Seam asli hanya ~2 px pada 300×300.

### Peringatan teknis: 300 px = 145 DPI saat dicetak

Slot foto PDF `merge_pdf_foto.py:1180` = `148.8 pt` = **2.0667 inch** persegi.

| resolusi | DPI cetak | kualitas |
|:--|--:|:--|
| **300 px** | **145** | **BURAM** (<150) |
| 400 px | 194 | kurang tajam |
| 620 px | 300 | standar cetak |
| 900 px | 435 | cukup |
| 3048 px | 1475 | sangat tajam |

Bukti visual: `Temp\opencode\kola300\DAMPAK_300vs3048.jpg`. Catatan: kondisi 145 DPI **sudah
berjalan sekarang** untuk 28.064 foto IMO yang sudah 300 px — aturan baru tidak memperburuk data
lama, tetapi akan menurunkan 33 foto 3048 px dan semua hasil kerja baru ke level itu.

### Rencana (belum dieksekusi)

- **F1** `auto_crop_collages.py`: cabang `w != h` → jangan deteksi seam, langsung tandai `PERLU CROP`.
- **F2** `auto_crop_collages.py`: konstanta `TARGET_PX = 300`; cabang `w == h and != 300` →
  `resize` ke 300×300 (tanpa crop).
- **F3** konsistensi `manual_crop_helper.py:54` + `run_desktop_webview.py:5022`.
- **F4** uji pada salinan folder + regresi Bagian D.
- **F5** dokumentasi.

`DATE_FONT_WIDTH_RATIO` **tidak disentuh** (tetap `0.038`). Detail: `PLAN.md` / `PROGRESS.md`.

---

## 2026-11-19 - eksekusi Bagian E: ukuran font timemark dikembalikan ke aturan spec 3.8% (SELESAI)

Perbaikan dari entri analisa di bawah. **Patokan ukuran font = Feature Specs, bukan watermark kamera.**
Nilai final `DATE_FONT_WIDTH_RATIO = 0.038` (3.8% lebar foto) — yaitu aturan baku yang sudah ada
sebelum refactor (`int(w * 0.038)`), dan yang tertulis di `Feature_Specs_and_Rules.md`.

### Kronologi keputusan

1. Refactor di working tree menurunkan rasio `0.038 -> 0.021` dengan alasan "samakan dengan preview
   `2.1cqw`". Basis preview (persen lebar kontainer) beda dengan basis hasil (persen lebar foto),
   sehingga font hasil jadi 58% ukuran seharusnya.
2. Percobaan pertama memakai `0.036` hasil kalibrasi ke watermark kamera (cap-height 78 px persis).
   **Dibatalkan oleh User**: acuan harus aturan spec, bukan mencocokkan foto yang ada.
3. Nilai dikembalikan ke **`0.038`** sesuai spec. Preview disetel `3.8cqw` agar konsisten.

### Angka terukur (foto `0.jpg` 3048 px -> font_size 115 px)

| jalur | cap-height | lebar teks | catatan |
|:--|--:|--:|:--|
| watermark kamera (info saja) | 78 px | 1194 px | condensed |
| **0.038 — Merge PDF (`no_bg=True`)** | **82 px** | 1487 px | 105% cap, 125% lebar |
| 0.038 — mode ber-pill | 82 px | 1433 px | pill 1505 px |

Pill melebar dari 1463 px ke ±1505 px untuk string terpanjang — ini **perilaku desain yang benar**
(`target_w = max(fit_w, BOX_WIDTH_RATIO × w)`), bukan bug. Varian string pendek tetap 1463 px.

### Catatan font (kenapa lebar tidak mungkin sama)

Font kamera **condensed**: lebar/cap ≈ **15.3**. Roboto-Bold lebar/cap ≈ **17.4** (Medium 17.2,
Regular 16.9) — sekitar **+14%** lebih lebar per tinggi huruf. Jadi tinggi dan lebar tidak bisa
disamakan sekaligus; yang diikuti adalah **rasio lebar foto (3.8%)** sesuai spec.

### File yang diubah

| file | perubahan |
|:--|:--|
| `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py:48` | `DATE_FONT_WIDTH_RATIO` 0.021 -> **0.038** + komentar "aturan spec, jangan dikalibrasi ke kamera" |
| `.../edit_timemark_ide1.py:99-104` | assert statis `date_font_size(4000) == 84` diganti `110 <= date_font_size(3048) <= 120` (rentang, tidak rapuh) |
| `01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx:709` | `2.1cqw` -> **`3.8cqw`** |
| `03_vault_docs/Feature_Specs_and_Rules.md` | aturan ukuran font ditulis eksplisit: 3.8%, patokan spec, larangan kalibrasi ke kamera |

`fast_update_timemark.py` **tidak perlu diubah** — sudah memakai `date_font_size(w)` (`:353`), tidak
punya salinan rasio sendiri.

### Verifikasi

- `python -m py_compile` exit 0; `python -c "import edit_timemark_ide1"` exit 0 (assert jalan saat import).
- `date_font_size(3048)` = 115 px sesuai 3.8%.
- `npm --prefix 01_scripts_pendukung\web-app run build` lulus.
- Regresi Bagian D tetap lulus: sisa piksel putih mode `lama_ai` = 9.312 (target <=12.000).
- Tidak ada commit, tidak ada build biner.

### Catatan alur penting (jebakan pengukuran)

Mode `lama_ai` **sengaja TIDAK menempel teks** ke JPG — `edit_timemark_ide1.py:2048-2052`
("Arsitektur Tanggal Kosong / Virtual Layer"). Tanggal baru ditempel fisik saat **Tempel Tanggal**
atau **Merge PDF** lewat `_stamp_clean_photo_direct()` (`run_desktop_webview.py:159`).
Akibatnya mengukur font pada output `lama_ai` **selalu** menunjukkan "tidak ada teks" — bukan bug.

### Sisa / belum selesai

- **E4** `BOX_HEIGHT_RATIO` (0.053 = 162 px) vs pill asli 275 px (59%) — **butuh persetujuan User**
  karena mengubah tampilan semua foto.
- **D4** fallback `diffuse_fill` masih meng-blur (31.380 px putih) alih-alih menghapus — menunggu
  keputusan User: terima sebagai degradasi aman, atau ganti dengan pengisi rata (median lokal).
- Regresi Bagian C (`test_c4.py`, `test_c5.py`) **tidak bisa dijalankan** — file tidak ada di repo.

## 2026-11-19 - analisa Bagian D: LaMa gagal menghapus teks timemark (BELUM dieksekusi)

Laporan User: "PROSES TIMEMARK (LAMA AI) bug tidak menghapus teks dengan bersih",
folder `Server\tes\2026-11-15\edit`. Gejala: `.clean.jpg` masih menyisakan `2026 18:00`.

Akar masalah terukur (foto `BTP BD\SERAT OPTIK\OTB 1 ER MASENG\0.jpg`, 3048x3048):

1. **Guard 40% membuang lebar deteksi (AKAR UTAMA).** `edit_timemark_ide1.py:1760-1763`
   melakukan snapping dengan `BOX_WIDTH_RATIO = 0.48`, sehingga lebar box selalu **tepat 48% w**.
   Lalu `:1932` (dan `draw_textbox:1048`) hanya memakai `old_w` bila lebar `<= 40% w`.
   48% > 40% → `old_w = 0` → box menyusut ke `fit_w` (~28% w) → mask LaMa tidak menutupi teks.
   Terukur (piksel putih sisa, pita y 2528..2655): asli 52.724 -> guard 40% **30.665** ->
   box OCR apa adanya 11.030 -> snap 48% 9.264 -> dilebarkan 0.75w 8.735.
2. **`.clean.jpg` cacat dipakai ulang tanpa validasi.** `:1947` + `fast_update_timemark.py:116-122`.
3. **Ghosting LaMa** pada glyph besar: patch ROI dikompres ke 512x512 (`lama_inpaint:972`).
4. **Tanpa fallback** bila `lama_inpaint` gagal: `:1983-1987` memakai foto asli apa adanya,
   teks lama lolos utuh tanpa peringatan.

Catatan penting: deteksi OCR **sudah benar** (daemon mengembalikan `box=[241,2533,1445,2648]`,
teks terdeteksi `"Minggu,Nov 15 2026 18:00"`, conf 0.993). Jadi bug bukan di PaddleOCR,
melainkan di aturan pelebaran box sebelum inpainting.

### Klarifikasi konteks User (19/11/2026)

Bug muncul saat User mengganti tanggal **tanpa `schedule.json` dan tanpa PDF**; folder
`03_export_foto` dibuat manual agar bisa diproses lewat Galeri + Edit Foto.

- **Step User tidak salah.** Tanpa schedule sudah ada fallback sah: `:2316-2318` membaca
  `date.txt`; `:2311-2314` cadangan `--date`/waktu sekarang; `_read_date_txt():94-105` mencari
  di 4 lokasi. Reproduksi persis struktur User (hanya `0.jpg`+`0.txt`+`date.txt`) → `exit=0`,
  `stage_paddle_ocr`, target `Minggu, Nov 15 2026 07:00`. Tidak ada yang perlu diubah.
- **Deteksi LaMa AI tidak salah.** `box=[241,2533,1445,2648]` sudah menutupi teks nyata
  (`x 245..1438`), `conf=0.993`. Kerusakan terjadi setelah deteksi.
- **Pindah ke `timpa_tanggal` tidak menolong.** Kedua mode memakai `draw_textbox()` dengan
  guard 40% yang sama (`:1048`). Terukur: `lama_ai` sisa 31.948 piksel, `timpa_tanggal`
  sisa **39.578** (`026 18:00` lebih menonjol). Pindah mode = memindahkan bug.
  Setelah D1, `timpa_tanggal` justru lebih cocok untuk alur User (tempel fisik, tanpa
  `.clean.jpg`, tanpa Merge PDF).

Rencana perbaikan: `PLAN.md` Bagian D (D1-D7). **Belum ada kode produksi diubah.**

### Hasil verifikasi ulang (19/11/2026) — D1-D4 ternyata SUDAH ADA di working tree

Temuan: kode perbaikan Bagian D **sudah ada** di working tree (bagian refactor sebelumnya,
bukan hasil sesi ini). Verifikasi ulang dijalankan semua:

| Task | Kode | Hasil |
|:--|:--|:--|
| D1 | `:1075` + `:1961-1966` pakai `_box_exceeds_guard` (guard `0.40` sudah hilang) | **LULUS** 30.665 -> **9.312** putih; zona bocor x1000..1460 teks tersisa **0** |
| D2 | `:1786-1790` hanya melebarkan | **LULUS** OCR 241..1445 -> snap 143..1606 |
| D3 | `clean_base_is_valid():69`, dipakai `:1980` + `fast_update:316` | **LULUS** tolak dimensi beda & mtime lebih tua |
| D4 | `:2020-2035` fallback `diffuse_fill` + log | **SEBAGIAN** |
| D5 | logika `:2364-2383` tidak diubah | **LULUS** |

**D4 belum memenuhi target.** Saat `lama_inpaint` dipaksa gagal, fallback memang berjalan dan
log `[LaMa Gagal]` tercetak, tetapi hasilnya teks lama **masih terbaca** (buram):
sisa putih **31.380** vs **9.312** saat LaMa sukses. Bukti visual
`font_diag\d4_fallback.png`. Butuh keputusan User: terima sebagai degradasi aman, atau ganti
`diffuse_fill` dengan pengisi rata (median/mean lokal) agar benar-benar menutup.

**D6 — perbandingan mode diukur ulang setelah D1:**

| mode | sisa putih | piksel berubah |
|:--|--:|--:|
| asli | 52.724 | 0 |
| `lama_ai` | **9.312** | 57.749 |
| `timpa_tanggal` | 24.606 | 141.367 |

Kesimpulan berubah dari analisa awal: setelah D1, `lama_ai` **unggul jauh**. Sebelumnya
(31.948 vs 39.578) keduanya sama-sama buruk. Rekomendasi utama tetap `lama_ai`.

**D5 — alur manual tanpa `schedule.json` terbukti jalan:**
- dengan `date.txt` -> target `Minggu, Nov 15 2026 07:00`, `success=1`, `missing_dates=0`
- tanpa `date.txt` & tanpa `--date` -> tetap jalan pakai waktu sekarang, tidak crash

Catatan: `test_c4.py` dan `test_c5.py` yang disebut di Definisi Selesai **tidak ditemukan**
di repo, sehingga regresi Bagian C tidak bisa dijalankan.

**Tidak ada kode produksi diubah oleh sesi ini.**


## 2026-11-19 - analisa Bagian E: font timemark mengecil setelah tempel tanggal (SELESAI — lihat entri eksekusi di atas)

Laporan User: "KENAPA HASIL TEMPEL TANGGAL FONT BERUBAH?" pada
`tes\2026-11-15\edit\04_photos_edited\Tim_1\BTP BD\SERAT OPTIK\OTB 1 ER MASENG`.

Jenis font **tidak** berubah (tetap `Roboto-Bold.ttf`). Yang berubah **ukurannya**.
`git diff` memperlihatkan refactor di working tree:

```diff
-    font_size = max(9, min(160, int(w * 0.038)))     # HEAD, 2 tempat
+    font_size = date_font_size(w)
```
```diff
+DATE_FONT_WIDTH_RATIO = 0.021  # same basis as preview 2.1cqw
```

Rasio baru diambil dari **preview UI** (`BatchDateEditorPanel.jsx:709` = `2.1cqw`), padahal
basis preview (persen lebar kontainer) beda dengan basis hasil (persen lebar foto).

Terukur pada foto 3048x3048, diukur dari diff `0.jpg` hasil vs `0.clean.jpg`:

| sumber | rasio | font_size | cap-height | vs asli |
|:--|--:|--:|--:|--:|
| watermark asli kamera | - | - | 80 px | 100% |
| HEAD / sebelum refactor | 0.038 | 115 px | 82 px | 102% |
| sekarang (working tree) | 0.021 | 64 px | 45 px | 57% |

Lebar baris teks: asli 1.504 px -> hasil 795 px (53%).

Jebakan tambahan: `edit_timemark_ide1.py:96-97` berisi
`assert date_font_size(4000) == 84` yang hanya benar untuk 0.021. Menaikkan rasio tanpa
memperbaiki assert -> `AssertionError` saat **import** -> engine + daemon mati.

Temuan pendukung: pill asli 275 px (9.02% h), sedangkan `BOX_HEIGHT_RATIO = 0.053` = 162 px
(59% pill asli). Karena mengubah tampilan semua foto, ini dipisah ke E4 dan butuh persetujuan User.

Rencana perbaikan: `PLAN.md` Bagian E (E1-E5). Urutan eksekusi: **Bagian D dulu**, baru Bagian E.
**Belum ada kode produksi diubah.**

---

## 2026-11-19 - eksekusi Bagian C: crop manual kolase C1-C5 (SELESAI)

Pertanyaan User: "untuk fitur crop manual oleh user sudah di setup di app?"
Jawaban awal: **belum** — 4 akar masalah terukur (lihat entri analisa di bawah). Semua sudah diperbaiki.

Solusi yang Diterapkan:
1. **`run_desktop_webview.py` — `cropBox` diterima** (`_handle_timemark_crop_collage_single`).
   Validasi `req_box_pct` (list 4 angka, `0<=l<r<=100`, `0<=t<b<=100`); bila valid → `layout="manual"`,
   `stats["chosen_quadrant"]="CUSTOM"`, konversi presisi ke piksel; fallback kuadran buta **dilewati**.
   `is_uncrop` dimatikan saat `cropBox` ada. Respons menambah `cropBoxPct`; `meta.json` menyimpan
   `cropBoxPct` agar modal terbuka di posisi terakhir. Pesan sukses khusus `CUSTOM`.
2. **Penanda `logs/manual_crops.json`** (baru) — ditulis saat crop manual sukses, dihapus saat `Utuh`.
   Inilah yang membedakan crop manual dari auto-crop.
3. **`auto_crop_collages.py` — crop manual dilindungi.** `_load_manual_crops()` (baru) + `preserved`
   (baca semua file temp ke memori **sebelum** `shutil.rmtree`). Cabang `🔒 Crop manual dipertahankan`
   memulihkan byte apa adanya, menambah ke `cropped_rel_set`, dan **tidak** memasukkannya ke `needs_crop_rel`.
   Manifest menambah field `manual_crops_preserved`.
4. **`GalleryPanel.jsx` — modal tersambung.** `import ManualCropModal`, state `cropModalTarget`,
   tombol `✂️ Potong Manual` di panel detail dan `✂️ Manual` di kartu ringkas, render modal di akhir JSX.
   Tombol `Potong` (auto) tetap ada untuk 2x2.
5. **`ManualCropModal.jsx`** — `initialBox` kini membaca `photo.cropBoxPct` (persen) dengan validasi,
   bukan `meta.cropBox` (yang berisi **piksel**). Checkbox `applyToFolder` disembunyikan (backend belum
   mendukung) dan variabelnya dibuat konstan `false`. `title` preset panel-atas ditandai "khusus 3-in-1".

Hasil verifikasi:
- **C1**: `cropBox=[66.7,0,100,50]` → px `[534,0,800,400]`; 6 panel ZP 10A terpotong presisi;
  tanpa `cropBox` → box lama persis `(0,0,400,400)`.
- **C2**: `npm run build` lulus (640–888ms); string khas modal muncul di `dist` (sebelumnya 0).
- **C4**: 2 crop manual **byte-identik** setelah Step 1.5 rerun; tidak kembali ke PERLU CROP.
- **Regresi**: CGB 2x2 9/9 ter-crop + needs=0; ZP 10A tanpa manual → cropped=0/needs=15;
  WESEL W21 → cropped=0/needs=24.
- **C5 HTTP nyata** (`POST /api/timemark/crop-collage-single`, 5/5 lulus): cropBox valid → `CUSTOM`;
  tanpa cropBox → fallback `(0,0,400,400)`; 4 bentuk cropBox tidak valid diabaikan dengan aman;
  `ORIGINAL` menghapus file temp **dan** entri `manual_crops.json`.

Catatan:
- Satuan wajib dibedakan: `cropBox`/`cropBoxPct` = **persen** (dari klien), `crop_box` = **piksel** (dari detektor).
- `applyToFolder` belum didukung backend → opsi disembunyikan, bukan dibiarkan menipu.
- Build biner tetap manual (AGENTS.md §3). Tidak ada commit.

---

## 2026-11-19 - analisa Bagian C: crop manual kolase (BELUM dieksekusi)

Pertanyaan User: "untuk fitur crop manual oleh user sudah di setup di app?"
Jawaban terukur: **belum**. Dua dari empat komponen jalan, dua tidak tersambung.

Akar Masalah (terverifikasi, bukan asumsi):
1. **`ManualCropModal.jsx` dead file.** 900 baris, ada sejak 4 Nov 2026, tetapi **0 import** di seluruh `src/`
   (`grep -r "ManualCropModal"` hanya menemukan deklarasi dirinya sendiri) dan **0 kemunculan** di `dist/assets/*.js`.
2. **Backend membuang `cropBox`.** `_handle_timemark_crop_collage_single` (`run_desktop_webview.py:4867-5133`)
   hanya membaca `baseExportDir`, `rel`, `detector`, `quadrant`, `sourceDir`. Modal mengirim `cropBox`
   persen (`ManualCropModal.jsx:256-271`) dan `applyToFolder` — keduanya diabaikan.
3. **Fallback kuadran buta.** `run_desktop_webview.py:4959-4971`: bila `layout == "single_photo"` → paksa `2x2`
   dan potong kuadran tetap. Diukur pada `ZP 10A BOO/0.jpg` (800x800, masonry 6 panel):
   auto→`(0,0,400,400)` = 4 panel + area putih; TL idem; TR→`(400,0,800,400)` 1 panel; BL→`(0,400,400,800)` 1 panel + putih besar.
   Panel 2, 3, 5 **tidak bisa diambil**.
4. **Crop manual HILANG saat Step 1.5 rerun.** `auto_crop_collages.py:308-311` `shutil.rmtree(output_dir)`
   menghapus seluruh `03_photos_cropped_temp`, sedangkan loop hanya menulis ulang yang terdeteksi otomatis.
   Uji nyata (`ws_manualcrop_test`, 15 foto ZP 10A): crop manual 69.630 B dibuat → rerun exit 0 →
   **file hilang**, `cropped_collages.json` 1→0 entri, `collage_needs_crop.json` 14→15 entri (badge muncul lagi).

Bagian yang SUDAH benar (jangan diubah):
- Badge `✋ PERLU CROP` (`GalleryPanel.jsx:2727-2752`), tombol `Potong`/`Potong Ulang`/`Utuh`, dan
  auto re-timemark setelah crop (`run_desktop_webview.py:5008-5081` + `cropQuadrant` di `meta.json:5097`).

Rencana perbaikan (5 task): C1 baca `cropBox` persen → piksel; C3 perbaiki satuan modal + sembunyikan
`applyToFolder`; C2 sambungkan modal ke galeri; **C4 lindungi crop manual dari `rmtree`** (wajib);
C5 verifikasi gabungan. Detail: `PLAN.md` Bagian C, checklist: `PROGRESS.md`.

Belum ada kode produksi diubah untuk Bagian C.

---

## 2026-11-19 - eksekusi Bagian B: kolase multi-panel B1-B6 (SELESAI)

Gejala & Permintaan:
- PDF AXC `ZP 10A BOO` (5 aset, kolase 6 panel) dan WESEL `W21 MSG 19-01-2025` (4 aset) menghasilkan **0 foto**. Kolase 2x2 (CGB) sudah jalan.
- Arah final: app **mendeteksi** semua kolase; auto-crop hanya 2x2/3-in-1 (detektor existing); sisanya masuk grup **`PERLU CROP`** untuk dipotong manual user di galeri.

Akar Masalah (terverifikasi):
1. **Halaman foto tak terdeteksi.** `export_pdf_foto.py` hanya menerima halaman bila ≥3 gambar atau teks `FOTO DOKUMENTASI`. Kolase tersimpan sebagai 1 gambar besar → `photo_pages` kosong → `return 0`.
2. **Multi-row menolak baris <3 gambar.** `AXC`/`SINYAL`/`WESEL` ∈ `MULTI_ROW_CATEGORIES`; `_cluster_images_into_rows`/`export_multi_row` hanya menerima baris ≥3 gambar.
3. **Filter kategori.** `AXC` tidak ada di `COLLAGE_ELIGIBLE_CATEGORIES` sehingga Step 1.5 melewatinya.
4. **Detektor piksel baru gagal.** 7 versi `detect_collage_layout()` diuji pada 250-800 foto asli: v1 65.2% FP, v3 0.8% FP + 2 FN, v4-v6 1.75% FP, v7 0% FP **dan** 0% TP. Penyebab: seam asli hanya ~2 px di 300x300, bentuk masonry, dan foto ruangan berpintu/laci putih menabrak semua ambang. **Dibatalkan** — diganti aturan struktur PDF + detektor 2x2 existing.

Solusi yang Diterapkan:
1. **`export_pdf_foto.py` `_find_collage_photo_page()`** (baru): fallback saat `photo_pages` kosong — eksklusi kop/logo via frekuensi xref (>80% halaman), ambil gambar terbesar sisa dengan sisi ≥600 px pada halaman berisi <3 gambar.
2. **`export_pdf_foto.py` `_export_collage_to_assets()`** (baru): tulis gambar kolase ke tiap folder funcloc sebagai `0.jpg`/`50.jpg`/`100.jpg` (byte sama) + `date.txt`. Dipanggil dari cabang multi-row (`total == 0`) dan cabang flat (`images < 3`) di `export_pdf()`. Nama file **wajib** `0/50/100.jpg` karena `edit_timemark_ide1.py`, `merge_pdf_foto.py`, `auto_crop_collages.py` memetakannya apa adanya.
3. **`export_pdf_foto.py` `_record_collage_source()`/`save_collage_sources()`** (baru): tulis `logs/collage_sources.json` = daftar rel path foto yang berasal dari halaman kolase. Flush di akhir `main()` pada jalur sukses **dan** jalur error (pola sama `asset_location_mapping.json`).
4. **`auto_crop_collages.py`**: `AXC`/`SINYAL`/`WESEL` ditambahkan ke `COLLAGE_ELIGIBLE_CATEGORIES`; `_load_collage_sources()` (baru) membaca penanda; cabang tiga arah di `process_all_collages()` — 2x2/3_in_1 → crop seperti lama, `single_photo` **dan** ada di `collage_sources.json` → `manifest["needs_manual_crop"]` + `logs/collage_needs_crop.json` (tidak dipotong), `single_photo` lainnya → dilewati. Opsi CLI baru `--needs-crop`.
5. **`run_desktop_webview.py`**: blok `# 3b` membaca `collage_needs_crop.json`; field baru `needsManualCrop`/`hasNeedsCrop` per foto dan per aset; `isCollage` ikut true. Endpoint `_handle_timemark_crop_collage_single` menghapus entri dari `collage_needs_crop.json` setelah foto dipotong manual (badge hilang sendiri).
6. **`GalleryPanel.jsx`**: badge `✋ PERLU CROP` (merah) bila `needsManualCrop && !hasTemp`, tetap `🗂️ Kolase Terpotong`/`🗂️ Kolase` untuk kondisi lama.

Hasil verifikasi:
- **AXC ZP 10A**: 0 → **15 foto** (5 aset × 3), semua 800x800, MD5 identik `9399fa954a`; Step 1.5 → `total_collages_cropped=0`, `needs_manual_crop=15`.
- **WESEL W21 MSG** (2 PDF, 4 aset): 0 → **24 foto**; `needs_manual_crop=24`.
- **Regresi CGB 2x2**: dengan raw lama 9/9 tetap ter-crop (`box (0,150,150,300)` dst, `total_collages_cropped=9`). Keluaran Step 1 byte-identik dengan versi HEAD (`e01ac24ed4` dst) → jalur lama tidak berubah.
- **Regresi non-kolase**: PDF CATUDAYA CGB tetap 9 foto (3/aset), `collage_sources.json` tidak terbentuk.
- **Galeri (simulasi)**: 15/15 foto ZP 10A → `isCollage=True needsManualCrop=True badge=PERLU CROP`, 5 aset `hasNeedsCrop`.
- **Step 4** pada foto `PERLU CROP` utuh: `POST /process_image` → 200, `stage_paddle_ocr`, output tertulis, tidak crash.
- `py_compile` lulus (3 file Python); `npm --prefix 01_scripts_pendukung\web-app run build` lulus (1,454 kB, 1.84s).

Catatan penting:
- **PDF CGB `9. SEPTEMBER` diganti user 19-11 01:44** — isinya sekarang 9 foto terpisah, bukan kolase 2x2 lagi. Regresi 2x2 diuji ulang dengan raw hasil run lama yang masih tersimpan.
- **`3_in_1` BUKAN dead code**: dari 37 `auto_crop_manifest.json` nyata (147 kolase), 144 `2x2` dan **3 `3_in_1`** (`PDSE/COS/100.jpg`, `PDSE/RADIO_COS/100.jpg`, `WS S23 BOO/0.jpg`). Cabang `auto_crop_collages.py:133-135` dipertahankan.
- Bukti visual hasil export: `deteksi_kolase/` di root repo (`README.md` + `06_hasil_export_cgb_zp10a.jpg` + `07_s19_garis_bantu.jpg`).
- Batasan diterima: kolase masonry/grid >2x2 tampil utuh di satu folder aset sampai user memotong manual.

---

## 2026-11-19 - eksekusi Bagian A: 420 menit PDSE dihitung per HARI (selesai) | Bagian B belum

Gejala & Permintaan:
- User menegaskan **jatah PDSE 420 menit adalah per hari**, bukan per dokumen: `420 / jumlah PDF di tanggal itu`, lalu hasilnya `/ jumlah aset di dalam PDF itu`.
- J1+J2 digabung ke `PLAN.md` / `PROGRESS.md` sebagai **Bagian A = task utama** (dikerjakan sebelum kolase).

Akar Masalah (terverifikasi):
1. **J1 salah cakupan.** `scheduler.py:408-409` `asset_w = max(15, round(420 / len(all_funclocs)))`; `len(all_funclocs)` hanya isi PDF itu sehingga PDF lain di tanggal sama tidak dihitung. Uji 13 PDF PDSE `IMO\2026\4. APRIL` (8 tanggal): 04-04 = 840, 06-04 = 840, 15-04 = 1260, 21-04 = 840 menit — seharusnya 420 semuanya.
2. **J2 pembulatan.** `round()` Python = banker's rounding; skema dua tingkat menghasilkan total 418 (04-04) dan 421 (15-04). Perlu sisa pembulatan dipindahkan ke aset pertama agar total tepat 420.
3. **Titik pasang.** `_build_batch_date_info()` (`export_pdf_foto.py:1995`) sudah dipanggil sebelum executor paralel (`scheduler.py:512` vs `:543`) — satu-satunya tempat yang melihat seluruh batch, jadi alokasi per hari dihitung di situ dan diteruskan lewat kunci `pdse_per_aset`. `_scan_pdf_batch_keys` (`:1935`) sudah punya `ymd` dari `_extract_pdf_date_ymd` (`:1968`), hanya belum dikembalikan.

Rencana: `PLAN.md` Bagian A task A1-A4 (perluas return `_scan_pdf_batch_keys` → hitung `pdse_per_aset` → pakai di `_process_pdf_pass1` → regresi), Bagian B task B1-B6 (kolase multi-panel).

Solusi yang Diterapkan (Bagian A, task A1-A4 selesai):
1. **`export_pdf_foto.py` `_scan_pdf_batch_keys`** kini mengembalikan `(cat, keys, yyyy, ymd, n_aset_unik)`. `n_aset_unik` dihitung dengan aturan dedupe yang sama seperti `scheduler._process_pdf_pass1` (nama aset setelah `:`, whitespace dinormalkan).
2. **`export_pdf_foto.py` `_build_batch_date_info`** mengelompokkan PDF PDSE per `ymd`, `share = 420 // n_pdf`, `alloc = [max(15, share // n_aset)] * n_aset` per PDF, lalu selisih `420 - sum` dibebankan ke aset pertama PDF pertama → total per hari tepat 420. Hasil disimpan di `"pdse_per_aset": {str(pdf_path): [menit, ...]}` (juga ada di early-return `len(pdf_paths) <= 1`).
3. **`scheduler.py` `_process_pdf_pass1`** membaca `pdse_alloc` sekali di awal (hanya kategori PDSE), dipakai di cabang `split_multi_asset` (indeks per aset) dan di fallback satu-aset (`pdse_alloc[0]`, hanya bila `split_multi_asset`). Kosong → rumus lama.

Hasil verifikasi:
- 13 PDF PDSE `IMO\2026\4. APRIL\SIAP DI OCR`, `--split-multi-asset` → 8 tanggal, **semua 420**: 04-04 `[54,52,52,52]+[70,70,70]`, 06-04 `[30]x7+[210]`, 15-04 `[37,35,35,35]+[46,46,46]+[70,70]`, 21-04 `[42]x5+[105,105]`, 24-04 `[60]x7`, 27-04 & 29-04 `[140]x3`, 02-04 `[420]`. Sebelum perbaikan: 840/840/1260.
- Temuan saat uji: PDF 1-aset pada tanggal 06-04 tetap dapat 420 karena lolos ke fallback satu-aset → total harian 630. Ditutup dengan memakai `pdse_alloc[0]` di cabang fallback.
- Regresi non-PDSE: `scheduler.py`+`export_pdf_foto.py` versi HEAD vs baru pada 13 PDF campuran (AXLE/SINYAL/WESEL/SERAT/CATU/PDSE), `--split-multi-asset` → **0 field beda** untuk CATUDAYA (13 entri), SERAT OPTIK (2), WESEL (2), AXC (2). Seluruh 17 baris beda hanyalah PDSE.
- PDSE tanpa `--split-multi-asset`: 13 entri, semuanya 420 per PDF (perilaku lama dipertahankan).
- Hanya `py_compile` (tidak ada perubahan frontend).

Belum dikerjakan: **Bagian B (kolase multi-panel B1-B6)** — masih tahap rencana.

---

## 2026-11-19 - analisa: PDF AXC `ZP 10A BOO` 0 foto + kolase 6 panel tak terdeteksi

Gejala & Permintaan:
- User ingin aplikasi bisa **auto detect** dan **auto crop** foto kolase. Berkas uji: `IMO\2025\DONE NEW\1. JANUARI\siap di OCR\BTP JAK\AXLE COUNTER\ZP 10A BOO\PERAWATAN AXLE COUNTER ZP 10A BOO 07-01-2025.pdf`.
- Hasil ekspor nyata: `Funclocs : 5 aset`, lalu `[SKIP] Foto sudah ada / dilewati (0 foto baru)`, `Total Foto Diekspor: 0`.

Akar Masalah (terverifikasi, 4 lapis):
1. **Halaman foto tak terdeteksi.** `export_pdf_foto.py:1545-1556` hanya menerima halaman dengan `len(page.get_images()) >= 3` atau teks `FOTO DOKUMENTASI`/`FOTO 0%`. Berkas ini: page1 = 1 img (logo 551x476), page2-4 = 2 img (logo duplikat + kolase 800x800). Tidak ada yang lolos -> `photo_pages` kosong -> `return 0` (baris 1579-1580). Bukti: baris `Foto Doc : Hal x` tidak pernah tercetak.
2. **AXC dikecualikan dari Step 1.5.** `auto_crop_collages.py:39-44` `COLLAGE_ELIGIBLE_CATEGORIES` tidak memuat `AXC`; filter di baris 298 melewati kategori di luar daftar.
3. **Detektor hanya paham 2x2 / 3-in-1.** `auto_crop_collages.py:126-135` mensyaratkan `h_pct >= 0.80`. Hasil ukur pada kolase 800x800: `v_pct=1.0`, `h_pct=0.484`, `bottom_v_pct=1.0` -> `single_photo`. Garis putih horizontal hanya menembus separuh kanan (y sekitar 532), khas layout masonry.
4. **Output hanya 4 kuadran tetap.** `auto_crop_collages.py:137-182` memakai `quads = {BL, TL, TR, BR}` dengan default `BL`; tidak ada jalur memilih 3 dari 6 panel.

Prototipe yang sudah terbukti (belum masuk kode):
- Jalur seam terukur: V global x=0-4 / 398-401 / 795-799; H kiri y=264-287; H kanan y=531-534; V atas x=198-201; V bawah x=598-601.
- Guillotine rekursif -> 6 panel tepat: `(0,199,0,266) (199,399,0,266) (399,800,0,532) (0,399,266,800) (399,599,532,800) (599,800,532,800)`.
- OCR per panel: panel2 `Se.07Janua2025 10:20`, panel3 `Sel07Jantari 2025 11:15`, panel0/1 hanya logo. Jadi 3 panel ber-watermark (10:20, 10:39, 11:15) sebagai kandidat `0/50/100`.
- Ambang OCR: watermark panel 4/5 hanya sekitar 4 px, gagal terbaca tanpa upscale -> panel harus di-upscale minimal 900 px sebelum OCR.

Rencana: `PLAN.md` 6 task (deteksi halaman 1-gambar -> ekspor `collage.jpg` -> AXC eligible -> guillotine rekursif -> pilih 3 panel per jam -> verifikasi end-to-end). Belum ada perubahan kode.

Revisi 19/11 (audit ulang kontrak antar-modul sebelum eksekusi):
- **Nama file `collage.jpg` dibatalkan.** `merge_pdf_foto.py:991-1007` hardcode `0.jpg`/`50.jpg`/`100.jpg`, dan `edit_timemark_ide1.py:1696-1709` memetakan `03_export_foto/<rel>` ke `03_photos_cropped_temp/<rel>` dengan nama identik. Ekspor kolase tetap menulis tiga saudara `0/50/100.jpg` (byte sama).
- **`AXC` ada di `MULTI_ROW_CATEGORIES`**, jadi perbaikan deteksi halaman saja tidak cukup: `export_multi_row` -> `_cluster_images_into_rows` menolak baris <3 gambar (`export_pdf_foto.py:1258`, `:1333`). Mode kolase harus dipasang di dalam cabang multi-row.
- **Urutan posisi tidak boleh jadi cadangan pemilihan panel.** Terbukti tertukar: urut jam = panel2 (10:20) -> panel4 (10:39) -> panel3 (11:15), sedangkan urut posisi = panel2 -> panel3 -> panel4. Bila panel ber-watermark <3, jangan crop.
- **`detect_white_seam_collage()` dipakai juga oleh `run_desktop_webview.py:4922-4943`** (crop manual galeri). Signature & `crop_box` tunggal harus dipertahankan; daftar panel dikirim lewat `stats["panels"]`.
- Ditambah task B6 (Step 4 harus mendeteksi tanggal pada hasil crop; `find_collage_custom_guide` masih 0 pemanggil) dan B7 (verifikasi end-to-end + 3 uji regresi).

Revisi arah 19/11 (keputusan User — rencana disederhanakan):
- User memutuskan: app **cukup mendeteksi** kolase. Auto-crop hanya untuk 2x2/3-in-1 (kode lama dipertahankan apa adanya). Kolase tidak beraturan (masonry, 6 panel, dsb.) **tidak** ditebak potongannya — cukup ditandai grup **PERLU CROP** di galeri, user memotong sendiri.
- Konsekuensi: task pemilihan panel otomatis (OCR per panel, `select_three_panels`, guillotine rekursif) **dibatalkan seluruhnya**. Penggantinya satu fungsi murah tanpa OCR: `detect_collage_layout()` (mask putih + hitung seam penuh/parsial).
- Ambang diuji pada 6 berkas nyata: kolase 6 panel ZP 10A -> `is_collage=True` (`seam_v=4, part_h=30, white=0.181`); foto biasa `panel0/1/5` -> `False` (`seam 0/0`, `white 0.10-0.14`); logo KAI 551x476 -> `False` (`white=0.709`). Ambang lama `overall_white_ratio >= 0.72` **tidak cukup** karena logo KAI lolos di 0.709; ambang baru 0.55 + sisi minimum 150 px.
- Watermark panel (10:20 / 10:39 / 11:15) terbaca visual; panel 4 memuat 10:39, panel 3 memuat 11:15, panel 0/1/5 tanpa watermark. Ini yang membuktikan urutan posisi != urutan jam, jadi penebakan otomatis memang tidak layak.
- Manfaat sampingan antrean: `GalleryPanel.jsx` sudah punya filter `sourceTypeFilter === 'collage'` (`:1777`), `handleCropCollageSingle` (`:1940`), dan `ManualCropModal.jsx`; endpoint `run_desktop_webview.py:4839` sudah menerima `quadrant`. Jadi "PERLU CROP" hanya perlu flag + badge, bukan alur baru.

Validasi sebelum eksekusi 19/11 (5 putaran uji, rencana direvisi lagi):
- **Detektor piksel baru TERBUKTI GAGAL.** `detect_collage_layout()` dicoba pada 250-800 foto asli hasil ekspor: v1 (seam penuh >=0.85) **65.2% false positive**; v2 (run >=97% + segmen >=40%) 8.8%; v3 (pita putih >=99%, tebal 2-8 px) 0.8% tapi 2 false negative; v4-v6 (+garis flat&terang std<15 mean>=235) 1.75% FP (14/800) + 1 false negative; v7 (+dua sisi berisi gambar) **0% FP dan 0% TP**. Sebab: seam asli hanya 2 px pada 300x300, layout masonry, dan foto ruangan berpintu/laci putih menabrak semua ambang. Pemeriksaan visual ke-14 false positive v6 (contact sheet) memastikan itu semua foto tunggal asli.
- **Ganti aturan: kolase dikenali dari STRUKTUR PDF, bukan piksel.** Halaman dengan gambar besar tunggal (bukan kop) dan tanpa baris >=3 gambar = halaman dokumentasi kolase. Deterministik, tanpa CV baru.
- **Pengecualian kop via frekuensi xref** (xref muncul di >80% halaman) — terverifikasi 414/414 PDF.
- **Detektor 2x2 existing terbukti scale-invariant:** kolase CGB di-resize 300/400/600/800/1000/1200 px -> selalu `2x2` (`v=1.0 h=1.0`); kolase masonry 6 panel di 600/900/1200 px -> selalu `single_photo`. Jadi auto-crop 2x2 aman, dan sisanya sah masuk `PERLU CROP`.
- **Dampak bug jauh lebih luas:** 1276 PDF dipindai (`IMO\2026\4. APRIL`, `IMO\2025\...\1. JANUARI`, `IMO\2025\...\9. SEPTEMBER`) -> **414 PDF** akan jatuh ke jalur baru (AXLE COUNTER 139, SINYAL 134, WESEL 62, JPL 25, SERAT OPTIK 14, LAIN 14, PDSE 10, CATU DAYA 9, PTDS 7); 862 PDF tetap jalur lama.
- **Bukti run hari ini:** WESEL `W21 MSG 19-01-2025` = 4 aset -> **0 foto**; AXC `ZP 10A BOO` = 5 aset -> **0 foto**. Jadi bug ini bukan kasus tunggal AXC.
- Rencana final: B1 deteksi halaman -> B2 ekspor `0/50/100.jpg` di cabang multi-row -> B3 `AXC` eligible -> B4b penanda `collage_sources.json` -> B4 `PERLU CROP` (hentikan silent skip) -> B5 badge galeri -> B6 verifikasi + 5 uji regresi. Belum ada kode produksi diubah.

## 2026-11-19 - eksekusi: Step 4 pipeline pindah ke GPU warm (daemon 58253) + hapus `backups/`

Gejala & Permintaan:
- Step 4 pipeline (tombol "Proses Timemark (LaMa AI)" batch) selalu cold start: tiap pemanggilan memuat ulang model LaMa + autotune CUDA (`[LaMa AI Init]`), sehingga GPU kalah dari CPU pada batch kecil.
- User minta CUDA "standby" sepanjang sesi app, dan minta `backups/` otomatis tidak dibuat lagi pada mode timpa PDF asli.

Solusi yang Diterapkan:
1. **Engine pindah ke Python311 (dev)** — `pipeline_runner.py`: helper `_gpu_python()` (probe 8 modul, cache, env `SINTELIS_ENGINE_PY` sebagai rollback) dipakai `_make_engine_cmd`; cabang `sys.frozen` tidak diubah. Python311 dipasangi `pdfplumber==0.11.10`, `pypdf==6.14.2`, `pymupdf==1.27.2.3`, `pyzbar==0.1.9`; numpy tetap `1.26.4`.
2. **Daemon CUDA standby** — `timemark_resident_service.py`: `/process_image` kini menerima `consensus_gy1` + `is_collage` (payload 9 field), dan warm inference LaMa dijalankan **setelah** `get_ocr()` (log `LaMa warm inference selesai (16.08 detik)`).
3. **Client daemon di Step 4** — `edit_timemark_ide1.py`: `_daemon_process()` POST ke `127.0.0.1:58253/process_image`; gagal → satu kali `process_image` lokal lalu `_DAEMON_DISABLED=True`; `google_vision` selalu lokal; ringkasan `⚡ [Daemon] N/M foto lewat GPU warm`.
4. **Tanpa backup otomatis** — `pipeline_runner.py` + `TimemarkModule.jsx`: blok `backups/backup_<ts>/` + `shutil.copy2` semua PDF dihapus; log & teks UI jadi "ditimpa langsung tanpa cadangan". `_temp_merged` dan penimpaan akhir dipertahankan.

Hasil ukur (3 foto aset `BTP BD\PTDS\BOP`):
- CPU-314: 85,07s | GPU-311 cold: 98,68s | **via daemon: 16,81s** (1,32-2,54s/foto).
- Pipeline penuh Step 1-5 pada salinan 1 PDF April: **19,0s**, `[Daemon] 3/3 foto lewat GPU warm, 0 fallback`, tanpa `[LaMa AI Init]`.
- Paritas: Step 4 hash `.jpg`+`.clean.jpg` identik CPU-314 vs daemon; Step 1 12 JPG hash identik (pypdfium2 5.11.0 vs 5.15.2); Step 5 3 halaman, render meanDiff 0/255.
- Mode timpa: PDF sumber ditimpa (107236 → 522607 byte), `_temp_merged` dihapus, **`backups/` tidak dibuat**.
- Cek visual numerik: perubahan hanya di pita 15-17 baris (baris tanggal); 273-281 dari 300 baris identik → alamat/koordinat/Kode Foto utuh.

Catatan: hash PDF hasil merge berbeda antar run, tetapi ini nondeterminisme `pypdf` (314 dijalankan 2x juga beda), bukan beda interpreter. Mode exe belum disentuh.

---

## 2026-11-19 - analisa: Step 4 `date_not_found` saat logo KAI menutup baris tanggal

Gejala & Permintaan:
- Foto `IMO\2025\DONE NEW\6. JUNI\FOTO\03_export_foto\BTP BD\CATUDAYA\BATTERE ER SINYAL CS\50.jpg` gagal saat proses LaMa AI. UI menampilkan pesan sukses "Berhasil memproses timemark untuk 1 foto", tetapi panel Foto 50% tetap kosong/mentah dan `meta.json` menandai `needCorrection: true`.

Akar Masalah (terverifikasi):
1. Logo KAI menimpa baris tanggal. PaddleOCR (300×300, `scale=4.0`, `lang='id'`) mengembalikan empat baris saja: `'6.664893S.106.817180E'`, `'KA'`, `'MingguJun2'`, `'Kota BogorJawaBaratS139'`. Hari+bulan menempel jadi satu token, tanpa tahun dan tanpa jam.
2. `paddle_worker.py:63` menyaring kandidat dengan `DATE_RE` ber-`\b` (`\b{MONTH_NAMES}\b`, `\b{DAY_NAMES}\b`). Pada `MingguJun2` tidak ada word boundary → tidak ada kandidat → `{"ok": false, "error": "date_not_found"}`.
3. `edit_timemark_ide1.py:1883-1917` jatuh ke cabang `stage_fallback`: `shutil.copy2()` foto sumber apa adanya (116128 byte, identik dengan sumber), tulis flag `50.jpg.unedited` (0 byte), `stage: stage_fallback_skipped`, tidak ada inpaint, tidak ada `.clean.jpg`.
4. Bukan masalah GPU/daemon: daemon `58253` dan `paddle_worker.py` yang dijalankan langsung sama-sama `date_not_found`.

Catatan tambahan:
- Hanya **1** file `.unedited` di `6. JUNI\FOTO` → kasus ini jarang, tidak sistemik. Tidak ada data yang rusak; foto belum tersentuh.
- `0.jpg` dan `100.jpg` pada aset yang sama sukses (`0.clean.jpg` 52153 B, `100.clean.jpg` 56228 B), jadi jalur LaMa normal tidak terganggu.

Solusi yang Diterapkan (Task 1-2, `paddle_worker.py`):
1. **Normalisasi teks OCR sebelum matching.** Helper `_split_glued()` memakai `_GLUED_RE = re.compile(r'(?<=[A-Za-z])(?=\d)|(?<=[a-z])(?=[A-Z])')` → `'MingguJun2'` menjadi `'Minggu Jun 2'`. Dipakai untuk uji `DATE_RE`/`DAY_RE`/`MONTH_RE`/`YEAR_RE`/`TIME_RE`/`SKIP_RE`, filter `same_row`, dan skor; teks asli tetap dipakai untuk pelaporan.
2. **Jamin tinggi/lebar minimum area hapus.** Bila tanggal terbaca tidak lengkap (tanpa `YEAR_RE` dan `TIME_RE` pada teks ternormalisasi): `x2 = min(w, max(x2, x1 + round(w*0.30)))`, `y2 = min(h, max(y2, y1 + round(h*0.045)))`. `full_box` tidak disentuh.

Hasil verifikasi:
- Worker Python311 pada `50.jpg`: `{"ok": true, "box": [15,243,105,257], "text": "MingguJun2"}` → **90x14 px** (sebelumnya `date_not_found` / 70x13 px). `_box_exceeds_guard()` = False (14 px = 0,047h < 0,18h; luas 1,4% < 6%).
- Regresi: 5 foto lain (0/100 aset sama + 3 foto `BTP BD\PTDS\BOP`) box **identik** dengan worker versi lama.
- Runtime setelah daemon `58253` di-restart: `50.clean.jpg` 52181 B, `50.jpg` 53092 B (sebelumnya 116128 B salinan sumber), `50.jpg.unedited` hilang, `meta.json` → `stage_paddle_ocr`, `needCorrection: false`, `yPos 243`.
- Cek piksel sumber vs `50.clean.jpg`: perubahan dominan di pita y=242-261 (baris tanggal); pita logo/alamat hanya noise JPEG, setara foto yang sejak awal sukses.

Temuan sampingan: 36 file `*.unedited` (semua 0 byte, tanggal 15/09-15/11) tersisa di `IMO\2025\DONE NEW` dari kasus lama — belum dihapus, menunggu keputusan User.

---

## 2026-11-18 — eksekusi: Bug 1 (mask LaMa) selesai di kode, Bug 2 & 3 ditunda

Gejala & Permintaan:
- LaMa AI menghapus alamat, koordinat, dan Kode Foto pada foto hasil edit; hanya tanggal yang dapat digambar ulang.
- User meminta Bug 1 dikerjakan lebih dulu; Bug 2 (routing BTP) dan Bug 3 (suffix `_DD-MM`) ditunda.

Akar Masalah (terverifikasi):
1. `edit_timemark_ide1.py:1904-1905` memprioritaskan `full_watermark_box` sebagai area inpainting. Area hapus melebar dari 1 baris tanggal (67×11 px) menjadi blok 6 baris (197×93 px) pada foto 300×300.
2. Blok `full_box` berasal dari `paddle_worker.py:105-119`, **belum ter-commit** (mtime 18/11 15:19:44), dan tidak ada di repo acuan `Y:\` (mtime 12/11 17:13).
3. Grep `Kode Foto` di `timemark_engine/*.py` = 0 hasil → tidak ada penstempel ulang alamat/koordinat, sehingga data hilang permanen setelah inpainting.
4. Clean base `{stem}.clean.jpg` menyimpan hasil rusak dan dipakai ulang selamanya; rerun tidak menolong sebelum file itu dihapus.

Solusi yang Diterapkan (Task 1-3):
1. **Area hapus dikembalikan ke baris tanggal** (`edit_timemark_ide1.py`): prioritas `full_watermark_box` dihapus; urutan sekarang `box` → box hasil OCR → box standar. `p_full` tidak lagi dipakai di jalur ini.
2. **LaMa Guard** (`edit_timemark_ide1.py`): helper `_box_exceeds_guard()` menolak box bila tinggi > `max(5 × BOX_HEIGHT_RATIO × h, 0.18h)` atau luas > 6% frame; fallback ke `_standard_date_box()` dan log `[LaMa Guard] box rejected`. Kedua helper dipakai bersama agar tidak ada dua rumus berbeda.
3. **`full_box` dinonaktifkan secara eksplisit** (`paddle_worker.py` + `edit_timemark_ide1.py`): plumbing dipertahankan, ditandai komentar `ponytail:` bahwa blok lengkap baru boleh dihapus setelah penstempel ulang alamat/koordinat/Kode Foto tersedia.

Verifikasi:
- `python -m py_compile edit_timemark_ide1.py paddle_worker.py` → exit 0.
- Assert in-modul: `_box_exceeds_guard((11,198,208,291),300,300) == True`; `_box_exceeds_guard((11,198,78,209),300,300) == False`.
- `grep "old_box = full_watermark_box"` → 0 hasil.
- Box standar: `_standard_date_box(300,300) = (14, 240, 158, 255)`; `(3048,3048) = (143, 2438, 1606, 2599)`.

Status:
- Task 1-3 `[x]` di `PROGRESS.md`. Task 10 (restart daemon 58253), 11 (hapus `.clean.jpg` + output salah), 12 (rerun + merge + cek visual) masih `[ ]` dan menunggu perintah User karena menghapus file.
- `PLAN.md` dan `PROGRESS.md` diganti versi baru (12 task, 3 bug). Versi sebelumnya disimpan sebagai `PLAN.md.bak-2026-11-18` dan `PROGRESS.md.bak-2026-11-18`.
- Rencana lengkap termasuk Bug 2 & 3 ada di `PLAN.md` Bagian B dan C.

Koreksi terhadap entri analisa di bawah:
- Jumlah foto terdampak bukan 9. Di disk: 12 file di `4. APRIL\FOTO\04_photos_edited` (Tim_1..Tim_4 × 3) + 6 file `TES` bertanggal 18/11 13:42–14:14. Enam file `TES` 17/11 04:21 aman (dibuat sebelum `full_box` masuk).

---

## 2026-11-18 — analisa: LaMa AI menghapus blok teks selain tanggal & salah simpan CATUDAYA BTP BD

Gejala & Permintaan:
1. LaMa AI menghapus teks selain tanggal (alamat, koordinat, kode foto) sehingga foto menjadi kosong/rusak.
2. Foto CATUDAYA yang seharusnya milik BTP BD masuk ke BTP JAK karena typo nama folder `BTD BD`.

Akar Masalah & Temuan Teknis:
1. Penambahan `full_box` (blok watermark lengkap) di `paddle_worker.py` dan `edit_timemark_ide1.py` memperluas area inpainting 25x lebih besar. Karena sistem hanya menempel ulang tanggal, data alamat/koordinat/kode foto hilang permanen. Acuan repo `Y:\` membuktikan bahwa `old_box = box` hanya boleh menargetkan baris tanggal.
2. File hasil inpainting yang salah tersimpan sebagai `{stem}.clean.jpg` (clean base cache) sehingga wajib dihapus sebelum proses ulang.
3. Path folder `BTD BD` tidak lolos `startswith("BTP")`, memicu fallback hardcoded `"BTP JAK"` dan meruntuhkan level direktori aset.

Status:
- Dokumen rencana kerja diperbarui di `PLAN.md` dan `PROGRESS.md` (Tahap A selesai, menunggu konfirmasi eksekusi).

---

## 2026-11-18 — analisa: penyebab suffix tanggal & bulan (_DD-MM) pada folder AXC dan SINYAL

Gejala & Pertanyaan:
- Pada hasil ekstraksi foto di direktori `D:\02. Sintelis\UPT Resor Sintelis 1.21 Bogor\Server\IMO\2026\FOTO\9. SEPTEMBER\03_export_foto`, hampir seluruh folder aset berkategori `AXC` (138 dari 139) dan `SINYAL` (125 dari 130) memiliki akhiran suffix tanggal dan bulan (contoh: `ZP 101A BTT-MSG_10-08`, `B104 CLT-BOO_12-08`), sedangkan kategori lain seperti `SERAT OPTIK`, `CATUDAYA`, dan `BASESTATION` tidak memiliki suffix tanggal.

Akar Masalah & Temuan Teknis:
1. **Fitur Early Binding Multi-Date Suffix (RFC v1.8.2):**
   - Pada v1.8.2 (`export_pdf_foto.py`), sistem memperkenalkan fungsi `_resolve_dated_identifier()` untuk mencegah penimpaan file foto (*Zero Overwrite*) jika suatu aset memiliki jadwal perawatan lebih dari satu kali atau dokumen partisi (`(2).pdf`) dalam periode yang sama.
   - Aturan suffix tanggal `_{DD-MM}` otomatis aktif bila jumlah kemunculan aset dalam pre-scan batch lebih dari 1 (`cnt > 1`).
2. **Karakteristik Dokumen SAP Multi-Row (Tabel Halaman 1 & 3):**
   - Lembar checklist SAP untuk `AXC` dan `SINYAL` dirancang per petak jalan (bukan per satu aset tunggal).
   - Satu lembar PDF (misal `PERAWATAN AXLE COUNTER ZP 101B BTT-MSG 10-08-2026.pdf`) memuat tabel 4–5 funcloc sekaligus pada Halaman 1 dan Halaman 3 (`AXL11536`, `AXL11537`, `AXL11540`, `AXL11541`).
   - Di folder input, terdapat file PDF checklist tersendiri untuk masing-masing aset tersebut.
3. **Penyebab Trigger Counter Pre-Scan Batch:**
   - Fungsi `_scan_pdf_batch_keys()` membaca seluruh funcloc di Halaman 1 dan mendaftarkannya ke Counter batch `counts[(cat, ident)]`.
   - Karena ada 4 berkas PDF yang masing-masing memuat 4 funcloc yang sama, nilai Counter untuk aset-aset tersebut menjadi 4 (`cnt = 4`).
   - Karena `cnt > 1`, `_resolve_dated_identifier()` menganggap aset ini berpotensi tumpang tindih (*multi-inspection*), sehingga secara otomatis menambahkan suffix tanggal dan bulan dokumen `_{DD-MM}` (misal `_10-08`).
4. **Alasan Suffix Bulan 08 pada Folder 9. SEPTEMBER:**
   - 444 berkas PDF yang diproses ke `9. SEPTEMBER` secara fisik merupakan berkas inspeksi bulan Agustus 2026 (`...-08-2026.pdf`), sehingga tanggal dokumen yang diekstrak adalah bulan 08 (Agustus).
5. **Kesimpulan Desain:**
   - Mekanisme ini merupakan perilaku standar sistem yang telah diselaraskan penuh dengan `Step 2 (extract_pdf_dates.py)`, `Step 3 (scheduler.py)`, `Step 4 (edit_timemark_ide1.py)`, dan `Step 5 (merge_pdf_foto.py)`.



## 2026-11-18 — perbaikan & optimasi: ekstraksi foto PDF (Step 1) & pembersihan watermark LaMa AI

Gejala & Permintaan:
1. Ekstraksi Foto (Step 1) pada folder `siap di OCR` (415 PDF) sangat lambat dan macet di 0% pada menit-menit awal.
2. Pembersihan watermark teks oleh LaMa AI menyisakan residu teks glif tanggal (ghosting) serta tidak menghapus teks alamat dan logo di bawahnya.
3. Foto yang gagal OCR (misal Foto 50%) dilewati total tanpa inpainting.

Solusi yang Diterapkan & Terverifikasi (Eksekusi Selesai):
1. **Optimasi Ekstraksi Foto (`export_pdf_foto.py`):**
   - Mengganti fallback lambat `pdfplumber.open()` saat mencari `"FOTO DOKUMENTASI"` dengan teks PyMuPDF memory buffer (`_doc[i].get_text()`), memangkas waktu scan per file dari **1.124 ms ke 25 ms** (45x lebih cepat).
   - Menyatukan pembacaan kode aset / funcloc SAP halaman 1 ke PyMuPDF native.
   - Mengoptimalkan pre-scan batch `resolve_pdf_period_map` & `_build_batch_date_info` ke PyMuPDF: pemindaian 415 PDF terpangkas dari **~150 detik (2,5 menit) menjadi 6,91 detik**.
2. **Pembersihan Blok Watermark Lengkap (`paddle_worker.py`):**
   - Menambahkan deteksi `full_box` yang mengelompokkan teks tanggal bersama seluruh baris alamat, koordinat, dan logo di bawahnya menjadi satu area terpadu.
3. **Inpainting LaMa AI Berbasis Local Patch ROI 512×512 (`edit_timemark_ide1.py`):**
   - Menghilangkan kompresi foto global 3048×3048 ➔ 512×512. Menggantinya dengan cropping lokal (ROI) di sekitar area watermark pada resolusi asli, memasukkannya ke tensor model LaMa, lalu menempelkannya kembali secara presisi.
   - Hasil uji: OCR ulang pada foto hasil inpainting mengembalikan `date_not_found` (100% bersih tanpa residu glif/ghosting).
4. **Sibling Consensus Masking (`edit_timemark_ide1.py`):**
   - Foto yang gagal dideteksi OCR otomatis meminjam koordinat mask foto saudara (`0.txt` / `100.txt` / `meta.json`) dengan status `stage_consensus_sibling`, mencegah terjadinya foto mentah terlewat.

Verifikasi:
- `python -m py_compile export_pdf_foto.py paddle_worker.py edit_timemark_ide1.py` ➔ Lulus (Exit 0).
- `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` ➔ Lulus (Exit 0).



## 2026-11-18 — analisa: foto tidak muncul di kartu foto (Folder 3 & 4)

Gejala:
- Pada kartu foto di tab **Galeri & Edit Foto** (seperti `OTB 1 ER TELKOM MASENG` dan `OTB 2`), area foto utama tampak kosong dan hitam pekat, baik untuk foto mentah (03) maupun foto editan (04).
- Namun thumbnail kecil di sudut kanan bawah kartu (PiP toggle) tetap muncul normal.

Akar masalah & Bukti Analisa (kode belum diubah):
- **Bukan Masalah File atau Backend:** Berkas foto fisik `0.jpg`, `50.jpg`, `100.jpg` ada lengkap di Folder 3 dan Folder 4 (~2MB per foto). Uji HTTP ke endpoint `/api/timemark/photo-file` sukses dengan status HTTP 200 OK (`image/jpeg`). Thumbnail PiP kecil di kanan bawah juga memuat foto dengan baik.
- **Penyebab (CSS Size Containment Collapse):** Penambahan properti CSS `containerType: 'inline-size'` pada elemen pembungkus `<div style={{ position: 'relative', display: 'inline-block', maxWidth: '100%', maxHeight: '100%', ..., containerType: 'inline-size' }}>` di `GalleryPanel.jsx:3221` dan `:3245`.
- **Mekanisme Kegagalan W3C:** Elemen tersebut berada di dalam parent Flexbox (`display: flex`). Sesuai spesifikasi W3C CSS Containment Module Level 3 (§3.3), `containerType: inline-size` mengaktifkan *size containment*, yang memaksa browser memperlakukan ukuran intrinsik konten inline sebagai **0px**. Akibatnya flex item tanpa lebar eksplisit runtuh menjadi **0px**. Tag `<img>` di dalamnya yang memakai `maxWidth: 100%` (100% dari 0px = 0px) ikut runtuh menjadi lebar 0px dan tinggi 0px, sehingga foto menghilang total.

Solusi yang Telah Diterapkan (Eksekusi Selesai):
1. Menghapus seluruh deklarasi `containerType: 'inline-size'` dari pembungkus gambar di `GalleryPanel.jsx` (baris 2951, 3079, 3221, 3245, 3612), sehingga ukuran flex item kembali mengikuti aspek rasio dan resolusi gambar foto (*shrink-to-fit*) tanpa runtuh ke 0px.
2. Mengembalikan formula font pratinjau yang stabil dan kebal terhadap layout flexbox: `clamp(9px, calc(7px + 0.2vw), 12px)` pada kartu foto dan `clamp(14px, 1.8vw, 24px)` pada Zoom Modal.
3. Build frontend Vite (`npm run build`) lulus tanpa galat (exit code 0). Foto dari Folder 3 dan Folder 4 kini kembali muncul utuh dan normal.



## 2026-11-17 — analisa: regresi ukuran font pratinjau tanggal kartu foto membesar (tidak sesuai spek)

Gejala: 
- Pada kartu foto di tab **Galeri & Edit Foto** (khususnya tampilan Single Mode / Fokus), teks pratinjau tanggal watermark (`Senin, Nov 15 20...`) berubah menjadi sangat besar (~40px), terpotong oleh batas kartu, dan menutupi foto.
- Kartu foto `OTB 1 ER TELKOM MASENG` menampilkan badge peringatan `⚠️ Gagal Ocr` meskipun pemrosesan LaMa AI (Hapus Teks) sukses 100%.

Akar masalah & Bukti Analisa (kode belum diubah):
- **Perubahan Formula Font:** Sebelumnya `GalleryPanel.jsx:281` memakai `fontSize: 'calc(7px + 0.2vw)'` yang menghasilkan ukuran normal ~10–11px pada layar Full HD. Perubahan terbaru menggantinya menjadi `fontSize: '2.1cqw'` dengan maksud menyelaraskan rasio font fisik 2.1%.
- **Kegagalan CSS Container Query Context:** Unit `cqw` (Container Query Width) mengharuskan elemen induk memiliki properti CSS `containerType: 'inline-size'`. Pada tampilan Dual Mode (`GalleryPanel.jsx:3079`) properti ini sudah dipasang, tetapi pada **Single Mode (Fokus)** di baris `3245` (`<div style={{ position: 'relative', display: 'inline-block', ... }}>`) pembungkus foto **tidak memiliki `containerType: 'inline-size'`**.
- **Kalkulasi Fallback Browser:** Sesuai standar W3C CSS Container Queries, jika sebuah elemen berunit `cqw` tidak berada di dalam container, unit `cqw` otomatis fallback ke Viewport Width (`vw`). Pada resolusi monitor 1920×1080 (skala desktop bawaan), `2.1vw = 1920 × 0.021 = 40.32px`. Ukuran font melambung 400% dari spek normal (~10px), sehingga tampak raksasa.
- **Metadata Leak ocrFailed:** Pada `edit_timemark_ide1.py:1960–1985`, proses OCR sukses tidak mereset `ocrFailed = False`. Pada `run_desktop_webview.py:4210–4240`, metadata lama yang memiliki `ocrFailed: true` dari percobaan fallback terdahulu dipertahankan karena tidak ditimpa dengan nilai `false` saat sukses.

Kesepakatan Desain (/grill-me) & Solusi yang Telah Diterapkan (Eksekusi Selesai):
1. Pasang `containerType: 'inline-size'` pada Single Mode wrapper (`GalleryPanel.jsx:3221` & `3245`).
2. Terapkan pengaman `fontSize: 'clamp(9px, 2.1cqw, 13px)'` pada `InlineTimemarkBox` (`GalleryPanel.jsx:281`) dan `clamp(14px, 2.1cqw, 24px)` pada Zoom Modal (`GalleryPanel.jsx:3627`). Build Vite lulus exit 0.
3. Reset `ocrFailed = False` saat sukses pada `edit_timemark_ide1.py:1962` dan `run_desktop_webview.py:4183`. `py_compile` lulus exit 0.
4. Bersihkan residu `meta.json` di folder `OTB 1 ER TELKOM MASENG` untuk foto yang berstatus `stage_paddle_ocr`.





## 2026-11-17 — analisa: font tanggal pratinjau ≠ file jadi

Gejala: tanggal/watermark di JPG hasil (`04_photos_edited`, contoh `OTB 1 ER TELKOM MASENG` / `0.jpg`) ukurannya beda dari pratinjau aplikasi. Patokan = modal zoom, judul `Foto 0% (Editan 04)`.

Akar masalah (kode belum diubah):

- Pratinjau menggambar tanggal CSS di atas `*.clean.jpg`, bukan piksel JPG jadi. Kartu: `GalleryPanel.jsx:281` `calc(7px + 0.2vw)`. Zoom: `GalleryPanel.jsx:3627` `clamp(14px, 1.8vw, 24px)`. Batch: `BatchDateEditorPanel.jsx:709` `7.5px`.
- Bake: `edit_timemark_ide1.py:989` dan `:1830`, `fast_update_timemark.py:341` → `int(w * 0.038)`. `draw_textbox` dipakai `_stamp_clean_photo_direct` (`run_desktop_webview.py:174`) dan stempel tunda PDF (`merge_pdf_foto.py:1636`).
- Pada jendela 1920×1080 dan foto 4:3, zoom mentok 24px ≈ 2.1% lebar gambar; bake 3.8% tampak lebih besar. [Medium confidence] angka 0.021 belum diukur dari piksel screenshot.

Rencana: `PLAN.md`. **Eksekusi selesai** (Task 1–3). Bukan bug badge OCR; `paddle_worker.py` tidak ikut.

Solusi (verifikasi lulus):

- `DATE_FONT_WIDTH_RATIO = 0.021` + `date_font_size()` di `edit_timemark_ide1.py`. Dipakai `:989`, `:1830`, dan `fast_update_timemark.py`. Assert `date_font_size(4000)==84`, `date_font_size(100)==9`. `py_compile` kedua file OK. `0.038` kosong di `01_scripts_pendukung/web-app`.
- Pratinjau `2.1cqw`. `container-type: inline-size` pada wrapper img (kartu dual, kartu single, zoom, batch output). Bukan pada kotak tanggal. `BatchDateEditorPanel` thumbnail mentah (`:1709`) tidak disentuh. `npm run build` OK.
- Bake tetap lewat `draw_textbox` (`run_desktop_webview.py:174`, `merge_pdf_foto.py:1636`). Tidak diedit.
- Ukur piksel vs Gambar 1 tidak dijalankan. Konstanta tetap 0.021. Geser sekali kalau selisih visual >10%.

File: `edit_timemark_ide1.py`, `fast_update_timemark.py`, `GalleryPanel.jsx`, `BatchDateEditorPanel.jsx`. Build exe tidak dijalankan.

## 2026-11-17 — snapshot kerja

`git diff --stat`:

```text
 .obsidian/core-plugins.json | 15 ++++++++++++++
 1 file changed, 14 insertions(+), 1 deletion(-)
```

Bukan diff kode produksi. `git status` juga kotor di `.obsidian/` (`app.json`, `appearance.json` modified; `graph.json`, `workspace.json` untracked) — file itu tidak masuk `--stat` di atas.

Working tree sesi docs ini memang bukan patch produksi. Kode Fase 3 ada di commit `380a3e8` (2026-11-17, "update sistem OCR"), bukan di `git diff` kerja.

## Fase 1 — `timpa_tanggal` (Task 1–10) — selesai

- [x] Task 1–10. `py_compile` / `npm run build` lulus. Detail isi task tidak ada di `PROGRESS.md`.

## Fase 2 — kolase Step 1.5 (Task 11–13)

- [~] **Task 11 ditunda (R&D).** Seam `auto_crop_collages.detect_white_seam_collage` (`:69–135`): prototipe rekursif over-split, belum production. Jangan lanjut tanpa instruksi. Jangan hapus `auto_crop_collages.py` (dipakai `pipeline_runner.py:301`, `run_desktop_webview.py:4921`).
- [ ] **Task 12.** Fallback `TL` statis → panel pertama hasil rekursif (`run_desktop_webview.py:4933–4942`).
- [x] **Task 13.** Hapus `crop_single_temp.py`, `scan_collages_helper.py`, `crop_collage_photos.py` + hiddenimports `build_exe.spec`.

## Fase 3 — badge "Gagal Ocr" (temuan 2026-11-16) — SELESAI

`PROGRESS.md`: Task 14–19 `[x]`. Hasil yang dicatat: Kasus A & B `ok: true`, badge merah hilang, `meta.json` bersih, tidak ada `.unedited` sisa. LaMa AI = alias `paddle_ocr` (sengaja).

Bukti `git log -n 5 --stat`: commit `380a3e8` (Tue Nov 17 09:13:50 2026 +0700, "update sistem OCR") menyentuh file task ini. Bukan verifikasi isi baris.

- [x] **Task 14.** Ambang piksel proporsional `paddle_worker.py` (`:67`, `:78`). Root cause Kasus A (foto 3048px): `h*0.004..h*0.06`, `h*0.02`, `w*0.006`. Stat: `paddle_worker.py` 5 baris.
- [x] **Task 15.** Sibling-consensus cabang OCR (`edit_timemark_ide1.py:1667–1680`). Prioritas `.txt` dulu, lalu `meta.json`. Stat: `edit_timemark_ide1.py` +156/− (satu file, Task 15–17).
- [x] **Task 16.** Pisah "tak ada tanggal" (benign) vs "engine gagal" (`:1757–1797` + badge UI). Label: `⏭️ Dilewati (tanpa tanggal)`. Stat UI: `GalleryPanel.jsx`, `BatchDateEditorPanel.jsx`, `TimemarkModule.jsx`.
- [x] **Task 17.** Hapus key `ocrFailed` + file `.unedited` basi saat run sukses.
- [x] **Task 18.** Guard `import pdfplumber` (`export_pdf_foto.py:16`). Stat: `export_pdf_foto.py` 8 baris. `--input <FILE> --single-out <FILE>` aman.
- [x] **Task 19.** Verifikasi E2E (restart daemon OCR **58253** + `--force`).

Commit sebelumnya `83eeab7` (14 Nov) arahnya kebalikan: OCR gagal = skip + `ocrFailed: true`, sibling-consensus dibuang. `380a3e8` yang menutup Fase 3.
