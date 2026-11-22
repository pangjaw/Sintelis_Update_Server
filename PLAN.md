# PLAN — Bagian X revisi 2: hapus card "Mode Pemilihan Folder" + pindahkan Tahapan ke panel folder

**Tanggal:** 2026-11-23 | **Status:** SELESAI — X13–X17 terverifikasi (Tahap B + C)

## Riwayat

- X1–X6: menu ke atas, `Sidebar.jsx` dihapus, endpoint `fs/tree` + `asset-status`, panel pohon kiri. **Selesai.**
- X7–X12: panel bergrup (`FOLDER SUMBER PDF`, `FOLDER FOTO`, `FOLDER SIMPAN PDF`, `FOLDER SCHEDULE`), footer ganti folder, redup per sub-tab, schedule via pohon. **Selesai.**
- Revisi 2 (X13–X17): card lama di kolom form dibuang, isinya dipindah ke panel folder; pohon menampilkan node akar.

## Masalah yang dilaporkan User

| Gejala | Bukti kode |
|:--|:--|
| Card "Mode Pemilihan Folder Sumber" masih ada di kolom form padahal folder sudah dipilih lewat panel | `TimemarkModule.jsx:399-604` |
| Toggle `1 Folder (Tunggal)` / `2 Folder (Tim)` dobel konsep dengan grup panel | `:405-442`, `folderMode` `:36` |
| "Tahapan Pipeline yang Dijalankan" memakan kolom form, padahal lebih pas menempel di panel folder | `:606-654` |
| Mode 2 folder memakai `sourceDir`/`targetDir` legacy, tidak terhubung ke grup | `:498-604`, `:323-326` |

Kolom form 400 px setelah dua blok itu dibuang hanya menyisakan detektor + opsi (split multi-aset, jam watermark, jadwal) → 360 px cukup.

## Keputusan desain

1. **Card `:399-604` dihapus seluruhnya** (termasuk input `sourceDir`, `targetDir`, `exportDir`, `mergedDir`, dan saklar `overwriteOriginal` yang ada di dalamnya — saklar itu dipindah ke card opsi).
2. **Toggle mode pindah ke panel**, tepat di bawah header panel (`FOLDER` → segmented `1 Folder | 2 Folder`).
3. **Mode 2 folder = grup kelima** `FOLDER TARGET PDF` yang hanya muncul saat mode dual. Rantai `ikut` berpindah: `FOLDER FOTO` dan `FOLDER SIMPAN PDF` mengikuti `TARGET` saat dual, mengikuti `SUMBER` saat single.
4. **Tahapan pipeline pindah ke footer panel**, di bawah daftar grup: header `TAHAPAN` + 6 baris centang (22 px/baris) + indikator status per baris.
5. Kolom form tinggal satu card `Opsi Proses` (`Detektor Timemark`, `Bagi Foto Multi-Aset`, `Jam Watermark`, `Jadwal tersimpan`, `Timpa PDF sumber`), lebar `400 → 360 px`.
6. Panel `280 → 300 px` supaya segmented toggle dan label tahap tidak terpotong; log kehilangan 20 px (masih `590+` @1366).

## Susunan panel setelah revisi

```
┌──────────────────────────────┐ 300px
│ FOLDER                 ⟳  «  │ 32px
├──────────────────────────────┤
│ [1 Folder] [2 Folder]        │ 30px segmented
├──────────────────────────────┤
│ ▾ 📁 FOLDER SUMBER PDF    153│ 26px  ← scroll
│   ▾ 📁 ZP 12B BTT       7 ⟳ │       ← baris akar (bold) = folder terpilih
│      ▶ 📁 BTP BD             │       ← anak: subfolder (tertutup)
│      📄 0.jpg           94 KB│       ← anak: file
│      📄 meta.json        2 KB│
│   Ganti folder…  ✕ Kosongkan │
│ ▸ 🖼 FOLDER FOTO  ikut SUMBER│
│ ▸ 📦 FOLDER SIMPAN PDF  ikut │
│ ▸ 📅 FOLDER SCHEDULE         │
│                              │
├──────────────────────────────┤
│ TAHAPAN                 4/6  │ 24px  ← footer tetap
│ ☑ 1 · Ekstrak & Ceklis PDF   │ 22px  ●selesai
│ ☑ 1.5 · Crop Kolase          │
│ ☑ 2 · Rename Foto            │
│ ☑ 3 · Group & Aset           │
│ ☑ 4 · Timemark AI    57/153  │
│ ☐ 5 · Ekspor Excel           │
└──────────────────────────────┘
```

Aturan detail:

1. Footer `TAHAPAN` `flex: 0 0 auto`; grup di atasnya yang scroll (`flex:1; overflow-y:auto`).
2. Baris tahap 22 px: checkbox 14 px + label `0.7rem` + status di kanan (dot 6 px: abu belum, oranye pulsing jalan, hijau selesai, merah gagal). Teks `57/153` hanya untuk Step 4 yang sedang jalan.
3. Footer bisa dilipat sendiri (chevron di header `TAHAPAN`) dengan state `localStorage` `sintelis.timemark.stepsCollapsed` — supaya 4 grup tetap muat di layar 768 px.
4. Panel diciutkan (rail 44 px): footer ikut hilang; rail menampilkan badge `4/6` supaya user tahu ada tahap terpilih.
5. Mode dual → grup `FOLDER TARGET PDF` disisipkan setelah `SUMBER`; chip grup turunan berubah `ikut TARGET`. Saat pindah single→dual, `TARGET` kosong → chip `menunggu target`.
6. Tidak ada perubahan backend.

## Daftar Task Berurutan

### X13 — Hapus card mode pemilihan + toggle ke panel
File: `01_scripts_pendukung/web-app/src/components/TimemarkModule.jsx`, `FolderTreePanel.jsx`.
- Hapus blok `:399-604` (card Mode + kedua blok mode + saklar `overwriteOriginal`). Pindahkan `overwriteOriginal` ke card Opsi.
- Hapus state `sourceDir`/`targetDir`/`exportDir`/`mergedDir` (`:29-32`) dan pemakaiannya di `:323-326`.
- `FolderGroupsPanel` dapat prop `mode`, `onModeChange`; render segmented di bawah header panel.
- Tambah grup `target` ke `groupList` (`:335-340`) hanya saat `folderMode === 'dual'`.
- Ubah `dirOf`/`follow`: `foto` & `simpan` mengikuti `groups.target` saat dual, `groups.source` saat single.
- Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` exit 0; grep `Mode Pemilihan Folder Sumber` = 0; grep `setSourceDir|setTargetDir|setExportDir|setMergedDir` = 0.

### X14 — Tahapan pipeline ke footer panel
File: `TimemarkModule.jsx`, `FolderTreePanel.jsx`.
- Pindahkan blok `:606-654` (daftar langkah + status) jadi footer `TAHAPAN` di `FolderGroupsPanel` (props `steps`, `selectedSteps`, `onToggleStep`, `stepStatus`, `progress`).
- Header `TAHAPAN` + counter `n/6`, chevron lipat (`localStorage sintelis.timemark.stepsCollapsed`), baris 22 px dengan dot status.
- Sisakan detektor + opsi di kolom form; ganti judul card jadi `Opsi Proses`; lebar `400 → 360`.
- Rail panel: badge `n/6` saat ciut.
- Verifikasi: build exit 0; klik centang di panel mengubah `selectedSteps` (cek lewat `status` request ke `/api/timemark/start` di console/network).

### X15 — Rapikan + dokumentasi
- Hapus sisa style/var mati dari card yang dibuang (pencarian `overwriteOriginal` hanya 1 tempat).
- `03_vault_docs/Feature_Specs_and_Rules.md`: perbarui spek panel (5 grup + mode dual, footer TAHAPAN, aturan lipat).
- `03_vault_docs/Changelog_dan_Bugfix.md`: entri revisi 2.
- `03_vault_docs/Dashboard.md` bila perlu.
- `git status --short` + `git diff --stat`.

## Mitigasi Risiko

1. Card yang dihapus memuat input path manual. Setelah dihapus, satu-satunya jalan memilih folder = panel (dialog native tetap ada lewat `Ganti folder…`). Ini disengaja; tidak ada field teks path di kolom form.
2. `overwriteOriginal` wajib tetap ada di card Opsi — kalau hilang, fitur timpa PDF sumber tidak bisa dipakai.
3. Mode dual menambah grup, bukan mengubah grup lama → `groups.foto`/`simpan` yang sudah diisi user tidak hilang; hanya rantai `ikut` yang berubah.
4. Footer TAHAPAN dapat dilipat; kalau tidak, di layar 768 px hanya 2 grup terlihat.
5. Kolom form 360 px: pastikan toggle detektor (2 pilihan) tidak meluber; kalau meluber, turunkan padding card dari `1.25rem` → `1rem`.
6. DILARANG: build biner, `git commit`, `.bak-*`, menulis ke `tes\`, dependency baru, endpoint baru.

### X16 — Pohon menampilkan node akar + isi folder (gaya VS Code Explorer)
File: `FolderTreePanel.jsx` (`TreeBody`), `TimemarkModule.jsx` (label grup).
- Sekarang `TreeBody` hanya merender **anak** akar (`rootNodes.map(... depth: 0)`, `:244`) — nama folder yang dipilih tidak muncul. Ubah: render baris akar dulu, lalu anak-anaknya dengan `depth + 1`.
- Baris akar: chevron `▼` (selalu terbuka, karena anaknya = `rootNodes`), ikon folder, nama **bold** (`fontWeight 600`), `title` = path absolut, badge jumlah anak, tombol `⟳` kecil di kanan (muat ulang root itu saja).
- Klik baris akar = `onSelect(rootPath)` (bukan buka-tutup). Chevron akar memicu `reloadToken` +1.
- Anak-anak: folder dengan chevron `▶`, file tanpa chevron + ikon + ukuran. Indent 14 px/level, mulai `depth 1`.
- Folder kosong → di bawah baris akar tampil `Folder kosong.` (sudah ada, pindahkan setelah baris akar).
- Grup tanpa root → tetap tampil tombol `Buka Folder …` (tidak dirender baris akar).
- Verifikasi: build exit 0; pilih folder berisi subfolder+file → baris akar (nama folder) terlihat dengan anak-anak di bawahnya, chevron subfolder `▶` berfungsi.

### X17 — `React.memo` pada `TreeBody` + callback stabil
File: `FolderTreePanel.jsx`, `TimemarkModule.jsx`.
- `export const TreeBody = memo(function TreeBody(...) {...})`.
- **`memo` saja tidak cukup**: `groupList` dibangun ulang tiap render tanpa memo (`TimemarkModule.jsx:335`) dan tiap grup mengoper arrow baru (`onSelect={(path, node) => ...}` `FolderTreePanel.jsx:388`). Tanpa perbaikan ini semua grup tetap re-render → memo jadi placebo. Jadi: `useMemo` untuk `groupList`, `useCallback` untuk `onSelectNode`/`onChangeRoot`/`onClearGroup`/`onToggleFollow` di `TimemarkModule`, dan `renderRow` dibungkus `useCallback` benar.
- Jangan menambah `react-window`/`react-virtualized` — pohon lazy, baris terlihat < 200.
- Verifikasi: build exit 0; buka/tutup grup lain terasa instan.

## Analisa `Temuan_grok.md` (2026-11-23) — yang dipakai vs ditolak

Dokumen itu campuran saran umum dan temuan yang tidak diverifikasi. Hasil cek kode:

| Klaim | Status | Bukti | Keputusan |
|:--|:--|:--|:--|
| Cache OCR pakai Redis/memcached | **Ditolak** | aplikasi desktop satu mesin, distribusi `.exe`; sudah ada `_PADDLE_CACHE` in-process di `edit_timemark_ide1.py` dan consensus baca label `.txt` lebih dulu (V1: 153 foto 1,28 s) | jangan tambah server eksternal |
| `asyncio` + 8–12 worker untuk OCR/LaMa | **Ditolak** | inferensi LaMa/ONNX rebutan VRAM; Paddle sudah daemon resident `58253` | tetap sequential; paralel hanya kalau pindah ke batching GPU |
| `tqdm` untuk progress | **Ditolak** | UI membaca regex `[PROGRESS] x/y` dari stdout (`pipeline_runner.py:92`) | pakai penanda `[PROGRESS]` yang sudah ada |
| "Tidak ada graceful shutdown" | **Salah** | `atexit.register(_stop_timemark_resident_daemon)` (`run_desktop_webview.py:183-184`), `terminate()` `:171` | tidak ada tugas |
| "Updater tanpa checksum" | **Benar** | `grep sha256|hashlib` di `updater_engine.py` = 0 hasil | catat sebagai backlog rilis, bukan sekarang |
| Ganti PDF ke `pikepdf` + streaming | **Ditolak** | `export_pdf_foto.py` pakai `pypdf`, `merge_pdf_foto.py` pakai `pdfplumber`; parsing tanggal/koordinat bergantung perilaku library itu | risiko regresi besar, untung kecil |
| "Bundle size sangat besar" | **Salah** | `dist` total **2,74 MB** | tidak ada tugas |
| `sharedDir` + `dirOverrides` messy | **Usang** | sudah diganti `groups` + `follow` (X7–X12) | sudah dikerjakan |
| "Tidak ada `useMemo`/`useCallback`" di `FolderTreePanel` | **Sebagian** | sudah ada `useMemo` (`rows` `:164`), `useCallback`; yang kurang `React.memo` pada `TreeBody` | diambil → X17 |
| Migrasi TypeScript / TanStack Query / Zustand | **Ditolak** | satu app internal, 1 komponen besar dipakai 1 tempat; 40+ endpoint sudah pakai `fetch` manual | biaya besar, bug tidak berkurang |
| `react-window` untuk pohon | **Ditolak** | accordion eksklusif + lazy 1 level → baris terlihat < 200 | tidak perlu |
| "Hard-coded path & magic number" | **Sebagian** | `DEFAULT_INPUT` di `edit_timemark_ide1.py`; sebagian besar path sudah dari UI/localStorage | backlog rendah |

Yang tetap diambil dari dokumen itu: **X17 (`React.memo`)** dan **checksum updater** sebagai backlog rilis. Sisanya ditolak dengan alasan di atas.

## Tidak dikerjakan sekarang

- **Y1 — checksum updater** (satu-satunya temuan `Temuan_grok.md` yang sah). `build_release.py:128-142` menambah `"sha256"` ke JSON versi; `updater_engine.py:_download_task` (`:94-131`) menghitung sha256 sambil menulis chunk, beda → `status="error"` + hapus `SintelisUtility_update.exe`. **Kompatibel mundur wajib**: JSON lama tanpa `sha256` → lewati verifikasi. Terpisah dari panel folder, menyentuh jalur rilis, uji manual oleh User (AI dilarang build biner).
- Panel yang sama untuk `Audit Aset` / `Rename PDF`.
- Menu klik kanan grup (`Buka di Explorer`, `Salin path`).
- Riwayat folder terakhir.
- Prompt koreksi untuk agent pembuat `Temuan_grok.md` → `PROMPT_KOREKSI_Temuan_Grok.md`.
