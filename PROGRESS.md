# PROGRESS — Bagian X revisi: panel folder bergrup (X7–X12)

**Tanggal:** 2026-11-23 | **Status:** Menunggu konfirmasi User untuk mulai eksekusi (Tahap B)

X1–X6 sudah diterapkan. Revisi ini mengganti model satu-pohon-satu-root menjadi 4 grup folder.
Rencana lengkap: `PLAN.md` (model grup, tabel relevansi, aturan ganti folder, spek tampilan, X7–X12).

Aturan: maksimal 2–3 task per giliran, verifikasi tiap task, `[ ]` → `[x]` setelah lulus build.

- [ ] **X7 — `FolderTreePanel` mendukung banyak grup**
  - File: `01_scripts_pendukung/web-app/src/components/FolderTreePanel.jsx`
  - Isi: pecah jadi `TreeBody({rootPath,selectedPath,onSelect,storageKey})` + export baru `FolderGroupsPanel({groups,activeKey,onSelectNode,onChangeRoot,onClearGroup,onToggleFollow,running,storageKey})`; accordion eksklusif; `FolderTreePanel` lama tetap diekspor sebagai pembungkus `TreeBody`
  - Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` exit 0

- [ ] **X8 — Ganti model state folder di `TimemarkModule`**
  - File: `src/components/TimemarkModule.jsx`
  - Anchor: `:34-62` (hapus `sharedDir`/`dirOverrides`/`dirFor`/`applySharedDir`/`applyOverride`/`clearOverride`), `:294-297`, `:327-335`, `:337-346`, `:468-550`, `:996`, `:1000`, `:1032`
  - Isi: `groups` + `follow` + `dirOf(key)`, persist `sintelis.timemark.groups`, migrasi sekali dari `sintelis.timemark.dirs`; hapus badge `khusus menu ini` + tombol `Pakai folder bersama`
  - Verifikasi: build exit 0; grep `dirOverrides` dan `khusus menu ini` di file itu = 0

- [ ] **X9 — Footer aksi per grup + path hilang**
  - File: `TimemarkModule.jsx` + `FolderTreePanel.jsx`
  - Isi: `Ganti folder…` + `✕ Kosongkan`; grup `ikut` → `Pilih folder sendiri…`; grup mandiri → `↺ Ikut SUMBER`; `Ganti folder…` disabled saat `pipelineState.running`; path hilang → chip `tidak ditemukan` tanpa fetch
  - Verifikasi: build exit 0; ganti root satu grup tidak mengubah grup lain

- [ ] **X10 — Tampilan awal, chip, redup, nama grup**
  - File: `TimemarkModule.jsx` + `FolderTreePanel.jsx`
  - Isi: label `FOLDER SUMBER PDF` / `FOLDER FOTO` / `FOLDER SIMPAN PDF` / `FOLDER SCHEDULE`; redup `opacity .55` sesuai tabel relevansi; kondisi awal 1 grup terbuka + 3 tertutup; header panel tanpa `＋`
  - Verifikasi: build exit 0; panel awal tampil sesuai kondisi awal

- [ ] **X11 — `FOLDER SCHEDULE` memakai pohon**
  - File: `TimemarkModule.jsx`
  - Isi: klik berkas `.json`/`.xlsx` di grup schedule → `setCustomSchedulePath` + `setUseCustomSchedule(true)`; field manual `:783` tetap
  - Verifikasi: build exit 0; klik `schedule.json` → field terisi + `schedule-info` terpanggil

- [ ] **X12 — Dokumentasi & penutup**
  - File: `03_vault_docs/Feature_Specs_and_Rules.md`, `Changelog_dan_Bugfix.md`, `Dashboard.md`
  - Isi: spek bergrup (4 grup, tabel relevansi, 5 aturan ganti folder, chip), entri changelog 2026-11-23, status Dashboard
  - Verifikasi: `git status --short` + `git diff --stat`
