# PLAN — Bagian X (revisi): Panel folder bergrup di Timemark & Berkas

**Tanggal:** 2026-11-23 | **Status:** RENCANA — menunggu konfirmasi User untuk eksekusi (Tahap B)

## Riwayat singkat

X1–X6 (Bagian X awal) **sudah diterapkan**: menu pindah ke `BentoHeader`, `Sidebar.jsx` dihapus, endpoint `GET /api/fs/tree` + `GET /api/timemark/asset-status`, komponen `FolderTreePanel.jsx`, panel di kolom kiri.

Hasilnya **belum benar** secara fungsi karena modelnya satu pohon + satu root. Revisi X7–X12 menggantikan model itu dengan **grup folder**. Endpoint backend tidak berubah — tidak ada task backend baru.

## Masalah pada implementasi sekarang (bukti kode)

| Gejala | Penyebab | Bukti |
|:--|:--|:--|
| Klik folder di sub-tab Galeri tidak mengubah isi pohon | pohon hanya punya satu `rootPath` dari `sharedDir`; klik hanya menulis `dirOverrides[tab]` | `TimemarkModule.jsx:327-335` |
| Sub-tab Galeri/Ganti Tanggal memakai folder sumber, padahal butuh folder foto hasil | satu path dipakai untuk semua sub-tab | `dirFor()` `:36`, `:294-297` |
| User harus memilih folder berulang | tidak ada rantai "ikut folder sumber" | `applySharedDir` `:44-49` |
| Tombol besar "Buka Folder" di panel kosong menyesatkan | satu CTA untuk 4 slot berbeda | panel kosong di `FolderTreePanel.jsx` |

## Model grup final

Empat grup, satu slot state masing-masing:

| Grup (label UI) | Key state | Default | Dipakai sub-tab |
|:--|:--|:--|:--|
| `FOLDER SUMBER PDF` | `source` | kosong (wajib) | Pipeline, Galeri, Ganti Tanggal, Koreksi |
| `FOLDER FOTO` | `foto` | `ikut SUMBER` → `<sumber>\03_export_foto` + `04_photos_edited` | Pipeline (Step 1.5), Galeri, Ganti Tanggal |
| `FOLDER SIMPAN PDF` | `simpan` | `ikut SUMBER` → `<sumber>\05_pdf_merged` | Pipeline (Step 5), Ekspor Dokumen |
| `FOLDER SCHEDULE` | `schedule` | `menunggu sumber` | Schedule Sheet |

Bentuk state (menggantikan `sharedDir` + `dirOverrides`):

```js
const [groups, setGroups] = useState({
  source: '', foto: '', simpan: '', schedule: '',
});
const [follow, setFollow] = useState({ foto: true, simpan: true });
const dirOf = (key) => {
  if (key === 'foto' && follow.foto && groups.source)
    return `${groups.source}\\03_export_foto`;   // + 04_photos_edited di backend
  if (key === 'simpan' && follow.simpan && groups.source)
    return `${groups.source}\\05_pdf_merged`;
  return groups[key];
};
```

Persist ke `localStorage` key `sintelis.timemark.groups` = `{groups, follow}`. Parse gagal → objek kosong, jangan crash. Key lama `sintelis.timemark.dirs` dibaca sekali untuk migrasi `sharedDir → groups.source`, lalu diabaikan.

**Relevansi per sub-tab** (untuk aturan redup):

| Sub-tab aktif | Grup terang (opacity 1) |
|:--|:--|
| `pipeline` | keempat grup |
| `schedule` | `FOLDER SUMBER PDF`, `FOLDER SCHEDULE` |
| `gallery` | `FOLDER SUMBER PDF`, `FOLDER FOTO` |
| `batch-date` | `FOLDER FOTO` |
| `correction` | `FOLDER SUMBER PDF` |
| `export` | `FOLDER SIMPAN PDF` |
| `employee` | tidak ada (semua redup) |

Grup yang tidak relevan: `opacity: .55`, **tetap bisa diklik** (redup saja, bukan disembunyikan).

## Aturan ganti folder (wajib, ini yang ditanyakan User)

Setiap grup yang terisi punya footer berisi 2 tombol:

```
▾ 📁 FOLDER SUMBER PDF            153
   [ pohon 38vh ]
   ┌───────────────────────────────────┐
   │ Ganti folder…          ✕ Kosongkan│
   └───────────────────────────────────┘
```

| Aksi | Tombol | Efek |
|:--|:--|:--|
| Ganti root | `Ganti folder…` | dialog native → `groups[key]` diganti; `follow[key]` dimatikan untuk grup itu; pohon reload; grup turunan hitung ulang |
| Kosongkan | `✕ Kosongkan` | slot `''`; grup turunan kembali `menunggu sumber` |
| Lepas ikut | `Pilih folder sendiri…` (grup `ikut`) | `follow[key] = false`, grup jadi mandiri |
| Ikut lagi | `↺ Ikut SUMBER` (grup mandiri) | `follow[key] = true`, `groups[key]` dikosongkan |

Aturan tambahan:

1. **Klik node di pohon ≠ ganti root.** Klik node = pilih folder kerja di dalam root (tidak reload). Hanya `Ganti folder…` yang mengganti root.
2. `Ganti folder…` **disabled** saat `pipelineState.running`, dengan `title="Hentikan proses dulu"`.
3. Path di `localStorage` tidak ada saat start → grup tampil chip merah `tidak ditemukan` + tombol `Ganti folder…` / `✕ Kosongkan`. Jangan reset otomatis.
4. Ganti root `FOLDER SUMBER PDF` → reset aset terpilih (`selectedAsset`) dan grup `ikut` hitung ulang.
5. `FOLDER SCHEDULE` klik **berkas** di pohon (`.json` / `.xlsx`) → set `customSchedulePath` + `useCustomSchedule=true`. Klik **folder** → hanya navigasi.

## Spek tampilan (angka pasti)

1. Panel 280 px, rail ciut 44 px (sudah ada, pertahankan).
2. Header panel **tanpa tombol `＋`**; tinggal `⟳` (muat ulang root aktif) dan `«` (ciutkan). Tombol buka folder ada di dalam grup.
3. Header grup 26 px: chevron 9 px + ikon 13 px + nama `0.72rem` `letter-spacing .04em` + chip kanan `0.6rem` + hitungan anak `0.58rem`.
4. Grup **aktif** = garis kiri 2 px `var(--accent)` + `background rgba(255,115,0,.05)`.
5. Chip: `ikut SUMBER` (biru `#93C5FD`), `menunggu sumber` / `belum` (kuning `#eab308`), `tidak ditemukan` (merah `#ef4444`), mandiri/terisi (oranye `#FFB27A`).
6. Accordion **eksklusif**: maksimal satu grup terbuka.
7. Tree dalam grup `max-height: 38vh`, indent 14 px/level, dot status + `title` teks (sudah ada di `FolderTreePanel.jsx:43-50`).
8. Kondisi awal (belum ada folder): `FOLDER SUMBER PDF` otomatis terbuka, isinya tombol besar `📂 Buka Folder Sumber PDF` + 2 baris penjelasan; tiga grup lain tertutup dengan chip `menunggu sumber`. **Tidak ada** keadaan "panel kosong" terpisah.
9. Rail 44 px: 4 tombol ikon grup bertumpuk + dot kecil bila terisi, tiap tombol `title` nama grup + path.

## Daftar Task Berurutan

### X7 — `FolderTreePanel` mendukung banyak grup
File: `01_scripts_pendukung/web-app/src/components/FolderTreePanel.jsx` (komponen dipecah jadi 2 di file yang sama).
- Pisahkan badan pohon jadi `TreeBody({ rootPath, selectedPath, onSelect, storageKey })` — isi lama `fetchChildren`/`loaded`/`expanded`/`statusMap` dipindah ke sini, tidak berubah perilaku.
- Komponen export baru `FolderGroupsPanel({ groups, activeKey, onSelectNode, onChangeRoot, onClearGroup, onToggleFollow, running, storageKey })`.
- `groups` = array `[{key,label,icon,rootPath,followOf,chip,total,missing}]`.
- Accordion eksklusif: state `openKey`.
- `FolderTreePanel` lama tetap diekspor (dipakai modul lain nanti), implementasinya menjadi pembungkus `TreeBody` satu grup.
- Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` exit 0; `git diff` hanya menyentuh file ini.

### X8 — Ganti model state folder di `TimemarkModule`
File: `01_scripts_pendukung/web-app/src/components/TimemarkModule.jsx`.
- Hapus `sharedDir`, `dirOverrides`, `dirFor`, `applySharedDir`, `applyOverride`, `clearOverride` (`:34-62`).
- Tambah `groups` + `follow` + `dirOf(key)` + persist `sintelis.timemark.groups` + migrasi sekali dari `sintelis.timemark.dirs`.
- Ganti pemakaian: `dirFor(activeSubTab)` (`:294-297`), `rootPath` panel (`:327-335`), handler simpan/target (`:996`, `:1000`, `:1032`), form `sourceDir`/`targetDir`/`exportDir`/`mergedDir` (`:468-550`) → baca/tulis `dirOf('source'|'foto'|'simpan')`.
- Hapus badge `khusus menu ini` + tombol `Pakai folder bersama` (`:337-346`) — digantikan chip per grup.
- Verifikasi: build exit 0; grep `dirOverrides` dan `khusus menu ini` di file ini = 0.

### X9 — Footer aksi per grup + status aneh
File: `TimemarkModule.jsx` + `FolderTreePanel.jsx`.
- Footer `Ganti folder…` + `✕ Kosongkan`; grup `ikut` → `Pilih folder sendiri…`; grup mandiri → `↺ Ikut SUMBER`.
- `running` diteruskan dari `pipelineState.running` → nonaktifkan `Ganti folder…`.
- Grup dengan path hilang → chip `tidak ditemukan` + body berisi tombol (tanpa fetch pohon).
- `onChangeRoot` memanggil `handlePickFolder` yang sudah ada (`:186`) lalu `setGroups`.
- Verifikasi: build exit 0; cek manual: ganti root pada satu grup tidak mengubah grup lain.

### X10 — Tampilan awal, chip, redup, nama grup
File: `TimemarkModule.jsx` + `FolderTreePanel.jsx`.
- Label grup: `FOLDER SUMBER PDF`, `FOLDER FOTO`, `FOLDER SIMPAN PDF`, `FOLDER SCHEDULE`.
- Redup sesuai tabel relevansi sub-tab (opacity `.55`, tetap klikabel).
- Kondisi awal: grup sumber auto-open + CTA besar; grup lain chip `menunggu sumber`.
- Header panel: hapus `＋`, sisakan `⟳` + `«`.
- Verifikasi: build exit 0; buka app, panel awal menampilkan 1 grup terbuka + 3 tertutup.

### X11 — `FOLDER SCHEDULE` memakai pohon
File: `TimemarkModule.jsx`.
- Grup `schedule` root = `groups.schedule` (folder). Klik berkas `.json`/`.xlsx` → `setCustomSchedulePath(path)` + `setUseCustomSchedule(true)`.
- Panel Schedule Sheet membaca `customSchedulePath` (field `:783` tetap ada sebagai fallback input manual).
- Verifikasi: build exit 0; manual: buka grup schedule, klik `schedule.json` → field terisi, `schedule-info` terpanggil.

### X12 — Dokumentasi & penutup
- `03_vault_docs/Feature_Specs_and_Rules.md`: ganti bagian panel jadi spek **bergrup** (4 grup, tabel relevansi, aturan ganti folder 5 butir, chip).
- `03_vault_docs/Changelog_dan_Bugfix.md`: entri 2026-11-23 (revisi X7–X12 + alasan).
- `03_vault_docs/Dashboard.md`: status modul Timemark.
- `git status --short` + `git diff --stat`.

## Mitigasi Risiko

1. **Tidak ada endpoint baru** — X7–X12 murni frontend. Kalau ada yang butuh data status per grup, pakai `asset-status` yang sudah ada.
2. **Komponen lama tidak dihapus**: `FolderTreePanel` tetap diekspor agar modul lain (Audit Aset nanti) tidak ikut rusak.
3. **Migrasi state sekali jalan**: key lama `sintelis.timemark.dirs` dibaca untuk `groups.source`, setelah itu diabaikan. Kalau parse gagal → semua kosong, panel kondisi awal.
4. **Regresi layout**: hanya isi kolom kiri (280 px) yang berubah; kolom form 380–400 px dan log `flex:1` tidak disentuh.
5. **Pohon ganda = banyak fetch**: hanya grup yang terbuka memuat data (accordion eksklusif), `TreeBody` simpan cache `loaded` per root.
6. **Ganti root saat proses jalan** diblokir (tombol disabled) supaya tidak ada path campur di tengah Step 4.
7. **DILARANG**: build biner, `git commit`, `.bak-*`, menulis ke `tes\`, dependency baru.
8. Verifikasi wajib: `npm run build` exit 0 tiap task, `python -m py_compile` hanya kalau ada file Python tersentuh (tidak ada).

## Tertunda / tidak dikerjakan sekarang

- Menu kanan (klik kanan header grup) → `Buka di Explorer`, `Salin path`.
- Riwayat 5 folder terakhir per grup.
- Panel yang sama untuk modul `Audit Aset` / `Rename PDF` (speknya sudah siap, tinggal pasang).
