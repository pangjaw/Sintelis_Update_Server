# PROGRESS — Bagian X revisi 2: card mode dihapus, Tahapan pindah ke panel (X13–X15)

**Tanggal:** 2026-11-23 | **Status:** SELESAI — X13–X17 terverifikasi (Tahap B + C)

X1–X12 sudah diterapkan (panel bergrup ada). Revisi ini membuang card folder lama di kolom form dan memindahkan isinya ke panel folder.
Rencana lengkap: `PLAN.md` (keputusan desain, susunan panel, X13–X15).

Aturan: maksimal 2–3 task per giliran, verifikasi tiap task, `[ ]` → `[x]` setelah lulus build.

- [x] **X13 — Hapus card Mode Pemilihan Folder + toggle ke panel**
  - File: `01_scripts_pendukung/web-app/src/components/TimemarkModule.jsx`, `FolderTreePanel.jsx`
  - Anchor: hapus `:399-604`; hapus state `:29-32`; pakai `:323-326`; `groupList` `:335-340`; `dirOf`/`follow` `:39-40`
  - Isi: toggle `1 Folder | 2 Folder` jadi segmented di bawah header panel; tambah grup `FOLDER TARGET PDF` hanya saat dual; `FOLDER FOTO` + `FOLDER SIMPAN PDF` mengikuti `TARGET` saat dual; `overwriteOriginal` dipindah ke card Opsi
  - Verifikasi: build exit 0; grep `Mode Pemilihan Folder Sumber` = 0; grep `setSourceDir|setTargetDir|setExportDir|setMergedDir` = 0

- [x] **X14 — Tahapan pipeline ke footer panel**
  - File: `TimemarkModule.jsx`, `FolderTreePanel.jsx`
  - Anchor: pindahkan `:606-654`; card opsi tetap `:655-800`; lebar kolom form `:397` `400px` → `360px`
  - Isi: footer `TAHAPAN` + counter `n/6` + chevron lipat (`localStorage sintelis.timemark.stepsCollapsed`), baris 22 px dengan dot status; rail panel badge `n/6`; judul card opsi jadi `Opsi Proses`
  - Verifikasi: build exit 0; centang tahap di panel mengubah `selectedSteps`

- [x] **X15 — Rapikan + dokumentasi**
  - File: `03_vault_docs/Feature_Specs_and_Rules.md`, `Changelog_dan_Bugfix.md`, `Dashboard.md`
  - Isi: spek panel final (5 grup + mode dual, footer TAHAPAN, aturan lipat, satu-satunya jalan pilih folder = panel), entri changelog revisi 2
  - Verifikasi: build exit 0; `git status --short` + `git diff --stat`; `overwriteOriginal` hanya tersisa 1 tempat (card Opsi)

- [x] **X16 — Pohon menampilkan node akar + isi folder**
  - File: `FolderTreePanel.jsx` (`TreeBody`), `TimemarkModule.jsx`
  - Anchor: `TreeBody` render `rootNodes.map(... depth: 0)` `:244`; `rootNodes`/`rootError` `:64-65`; `rows` `:164`
  - Isi: baris akar (bold, `▼`, `title` path, badge jumlah anak, tombol `⟳`) lalu anak-anak `depth + 1`; klik akar = `onSelect(rootPath)`; chevron akar = reload root; file tampil ikon + ukuran; folder kosong → teks setelah baris akar
  - Verifikasi: build exit 0; pilih folder berisi subfolder + file → baris akar dan isinya tampil, chevron subfolder `▶` jalan

- [x] **X17 — `React.memo` pada `TreeBody` + `renderRow`**
  - File: `FolderTreePanel.jsx`
  - Isi: `React.memo(TreeBody)`, `renderRow` jadi `useCallback` dengan dependensi benar; tanpa library virtualisasi
  - Verifikasi: build exit 0; buka/tutup grup lain tidak me-render ulang pohon grup lain
