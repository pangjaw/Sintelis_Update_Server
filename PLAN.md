# PLAN.md — Sintelis Timemark

> Rencana aktif: **Bagian H** (2026-11-19). Riwayat A–G ringkas di bawah.
> Detail historis lengkap: `03_vault_docs/Changelog_dan_Bugfix.md`.

---

## 📌 Status Ringkas A–G

| bagian | isi | status |
|:--|:--|:--|
| A | 420 menit PDSE dihitung per HARI | ✅ selesai |
| B | Deteksi kolase multi-panel (ekspor 0/50/100 per aset) | ✅ selesai |
| C | Crop manual kolase via `ManualCropModal.jsx` | ✅ selesai |
| D | LaMa menghapus baris tanggal (sisa putih 30.665 → 9.312) | ✅ selesai, **D4 pending** |
| E | Font timemark `DATE_FONT_WIDTH_RATIO = 0.038` (aturan spec) | ✅ selesai, **E4 pending** |
| F | Normalisasi 1:1 → 300×300 + penandaan kolase non-1:1 | ✅ selesai |
| G | Auto-crop dimatikan; normalisasi berlaku semua kategori | 🟡 G1–G4 selesai, **G5–G9 pending** |

**D4 pending** = fallback `diffuse_fill` masih meng-blur, menunggu keputusan User.
**E4 pending** = `BOX_HEIGHT_RATIO` 162 px vs pill asli 275 px, menunggu keputusan User.

---

## 🎯 Goal Bagian H

**Seleksi aset lewat centang di galeri** (ide 2 User), dengan aturan tegas:

1. Semua berkas & foto **tetap diproses** oleh Step 1–3 (ekstraksi, normalisasi, tanggal, jadwal).
2. Di galeri ada **centang per aset**. **Default: centang semua.**
3. Aset yang **tidak** dicentang dilewati pada **Step 4 (edit timemark)** dan **Step 5 (merge PDF)**.
4. **Tidak ada auto-skip** berdasarkan status "sudah selesai". Kalau User menjalankan ulang
   pipeline, aset tetap diproses ulang — persis seperti sekarang. Centang adalah satu-satunya
   penentu, bukan deteksi "sudah pernah diproses".

Tujuan: memangkas waktu Step 4/5 saat User memang hanya butuh sebagian aset.

---

## 🔍 Akar Masalah & Bukti (hasil pengukuran nyata)

Semua angka di bawah diukur langsung dari data User di `IMO\`, bukan perkiraan.

### Bukti 1 — Biaya Step 5 nyaris nol; biaya Step 4 yang besar

| yang diukur | hasil |
|:--|:--|
| `process_pdf` **dengan** foto (`2026\JPL 02\08. AGUSTUS`) | **0,66 s** → `ok` |
| `process_pdf` **tanpa** foto (`2026\1. JANUARI 2026`) | **0,01 s** → `failed: no matching edited photos` |
| pre-scan Tim 1 di `main()` | **53,1 ms/PDF** (824 PDF → 43,8 s) |

Kesimpulan: menyaring **hanya di merge** hematnya hampir nol. Yang benar-benar mahal adalah
**Step 4** (`edit_timemark_ide1.py`: Paddle OCR + LaMa AI per foto, GPU, detik/foto) dan itu
berjalan **sebelum** Step 5. Maka seleksi **wajib** menggerbangi Step 4, bukan cuma merge.

### Bukti 2 — Skala arsip

| lokasi | PDF | aset berfoto 0/50/100 |
|:--|--:|--:|
| `IMO` (semua periode ber-`04_photos_edited`) | 2.007 | 2.330 |
| `IMO\2026\1. JANUARI 2026` | 824 | **0** |
| `IMO\2025\DONE NEW` | 14.339 | 0 |

24 dari 51 periode punya PDF > 0; 23 periode punya foto tapi PDF = 0. Artinya seleksi harus
**tahan terhadap aset tanpa PDF pasangan** (tidak boleh error).

### Bukti 3 — Titik masuk pipeline sudah siap

`run_desktop_webview.py:3133` `_handle_timemark_start` menerima `data["steps"]` dari
`TimemarkModule.jsx:215`, lalu meneruskan ke `pipeline_runner.start_pipeline(...)` (`:3142`).
`pipeline_runner.py:509` menyimpan `steps_to_run`, lalu memecah pekerjaan per periode
(`:570`, `:622`, `:637`) dan memanggil `_run_pipeline_unit(...)`. Jadi parameter seleksi
cukup diteruskan pada rantai yang sudah ada — tidak perlu jalur baru.

### Bukti 4 — Galeri sudah punya baris per aset

`GalleryPanel.jsx:2485-2645` sudah merender satu baris per aset dengan tombol
Edit/Merge/Bake dan badge `✅ Lengkap (3 Foto)`. Checkbox cukup ditambahkan di baris itu,
tanpa membongkar layout.

### Bukti 5 — Unit seleksi harus **per aset**, bukan per foto

`merge_pdf_foto.py:991-1007` `_check_folder_photos()` mensyaratkan **ketiga** berkas
`0.jpg`, `50.jpg`, `100.jpg` ada. Kalau seleksi per foto, merge bisa menerima 2 dari 3 foto
dan menghasilkan PDF bolong. Maka unit centang = **satu folder aset** (`BTP/KATEGORI/IDENTIFIER`).

### Bukti 6 — Filter yang sudah ada bisa ditiru

`edit_timemark_ide1.py:2330` sudah punya pola filter per aset:
```python
if args.tim_filter is not None and (not schedule_lookup or asset_key not in schedule_lookup):
    continue
```
`fast_update_timemark.py:236` juga punya `asset_filter`. Pola yang sama dipakai untuk seleksi,
sehingga tidak ada mesin baru.

---

## 📋 Daftar Task Berurutan

### Tahap 1 — Sumber kebenaran seleksi

- [ ] **H1** Berkas baru `logs/photo_selection.json` (di `export_root`), format:
      `{"excluded": ["BTP BD/SERAT OPTIK/OTB 1 ER MASENG", ...], "updated_at": "..."}`
      Simpan **yang dikecualikan**, bukan yang dipilih — supaya default kosong = **semua diproses**
      (sesuai aturan User: default centang semua). Aset baru otomatis ikut terproses.
  - Helper baca/tulis ditempatkan di `timemark_engine/selection_filter.py` (baru, ±40 baris)
    agar `edit_timemark_ide1.py`, `fast_update_timemark.py`, dan `merge_pdf_foto.py` memakai
    logika yang sama (hindari 3 salinan).
  - Verifikasi: `python -m py_compile`.

### Tahap 2 — Gerbangi Step 4 (inti penghematan)

- [ ] **H2** `timemark_engine/edit_timemark_ide1.py:2282` — di dalam loop, setelah
      `identifier` dan `btp` diketahui (`:2325-2329`), tambahkan:
      `if not selection.is_selected(btp, category, identifier): continue`
      Diteruskan lewat argumen baru `--exclude-file <path>` (`:2165-2179`).
  - **Jangan** mengubah logika deteksi/penempelan apa pun. Hanya `continue` di depan.
  - Verifikasi: `py_compile`; jalankan 2 aset dengan 1 dikecualikan →
        `04_photos_edited` hanya bertambah untuk aset yang dipilih.

- [ ] **H3** `timemark_engine/fast_update_timemark.py:150,236` — terima `excluded` yang sama
      pada `fast_update(..., excluded=...)`, agar mode **Fast Update** ikut menghormati centang.
  - Verifikasi: `py_compile`; uji `--filter` yang sudah ada tidak rusak.

### Tahap 3 — Gerbangi Step 5

- [ ] **H4** `timemark_engine/merge_pdf_foto.py` — saring `photo_paths` sebelum dipakai:
      aset yang dikecualikan dibuang (`:1095-1106` area `missing`/`photo_paths`).
      Tambah `--exclude-file` di `parse_args()` (`:1513-1522`).
  - Bila setelah disaring `photo_paths` kosong → `return "skipped: no selected asset"`
    (**bukan** `failed`). Ini sekaligus memperbaiki `merge_pdf_foto.py:1876` yang mengembalikan
    exit 1 saat semua PDF tidak punya foto.
  - Verifikasi: `py_compile`; uji 1 PDF dengan aset dikecualikan → keluaran `skipped`, exit 0.

### Tahap 4 — Rantai parameter

- [ ] **H5** `pipeline_runner.py` — `start_pipeline(...)` dan `_run_pipeline_unit(...)`
      menerima `exclude_file` (default `None` = semua diproses), lalu menambahkannya ke
      `step4_args` (`:415-420`), `fast_args` (`:438-444`), dan `step5_args` (`:461-466`).
- [ ] **H6** `run_desktop_webview.py:3142` — `_handle_timemark_start` meneruskan
      `data.get("excludeFile")`; endpoint baru `POST /api/timemark/selection` untuk
      menyimpan centang (ditulis ke `logs/photo_selection.json`).
  - Verifikasi: `py_compile`.

### Tahap 5 — UI galeri

- [ ] **H7** `src/components/timemark/GalleryPanel.jsx` —
      checkbox per baris aset di `:2485` area, default **checked**; header
      "Pilih semua / kosongkan" per kategori & global. State awal dibaca dari
      `photo_selection.json` lewat payload `:3741`.
  - [ ] verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` lulus
  - [ ] verifikasi: uncheck 1 aset → badge baris jadi redup + counter "N aset dipilih"
- [ ] **H8** `src/components/TimemarkModule.jsx:205-221` — sertakan `excludeFile` /
      daftar aset terpilih di body `/api/timemark/start`; tombol Run menampilkan
      "Jalankan (12 dari 15 aset)".

### Tahap 6 — Verifikasi

- [ ] **H9** uji pada **salinan** `tes\2026-11-15` (folder asli tidak disentuh):
  - [ ] semua dicentang → hasil **identik** dengan perilaku sekarang (regresi nol)
  - [ ] 1 aset di-uncheck → aset itu **tidak** muncul di `04_photos_edited`
  - [ ] aset di-uncheck → **tidak** ikut ter-merge, PDF lain tetap `ok`
  - [ ] jalankan ulang pipeline tanpa mengubah centang → aset yang dicentang **diproses ulang**
        (mtime berubah), membuktikan tidak ada auto-skip
  - [ ] semua di-uncheck → Step 4 & 5 selesai dengan pesan jelas, **bukan** gagal
- [ ] **H10** dokumentasi: `Feature_Specs_and_Rules.md`, `Dashboard.md`,
      `Changelog_dan_Bugfix.md`, `PROGRESS.md`.

---

## 🛡️ Mitigasi Risiko

| Risiko | Mitigasi |
|:--|:--|
| Default "centang semua" = hemat nol untuk rutin | Diterima User. Nilainya = **seleksi**, bukan percepatan otomatis |
| Aset di-uncheck tapi Step 4 dilewati → Step 5 memakai foto **lama** | H2 dan H4 membaca berkas seleksi yang **sama**; aset ter-uncheck dibuang di kedua step |
| Seleksi per foto → PDF bolong (2 dari 3 foto) | Unit seleksi = **folder aset** (Bukti 5), bukan berkas |
| `photo_selection.json` hilang / korup | Anggap kosong = semua diproses (fail-open). Tidak pernah menyebabkan data hilang |
| Aset baru tidak ikut tercentang | Karena kita menyimpan **excluded**, aset baru otomatis diproses |
| Nama aset berubah → entri excluded basi | Baca-cocokkan dengan normalisasi path yang sama seperti `cropped_collages.json` (`:228`) |
| Salah gerbang membuat deteksi timemark rusak | H2 hanya `continue` sebelum proses; `--tim-filter` test lama wajib tetap lulus |
| Sisa G5–G9 belum selesai | Bagian H tidak menyentuh label kolase/normalisasi; aman dikerjakan terpisah |
| Build biner terpicu | Tidak menjalankan `build_and_deploy.bat` / `pyinstaller` (AGENTS.md §3) |

---

## ✅ Definisi Selesai Bagian H

1. Ada centang per aset di galeri, **default semua tercentang**. — bukti: H7.
2. Aset ter-uncheck **tidak** masuk `04_photos_edited`. — bukti: H9.
3. Aset ter-uncheck **tidak** ikut merge. — bukti: H9.
4. Pipeline ulang **tetap memproses** aset tercentang (tidak ada auto-skip). — bukti: H9.
5. Semua dicentang → perilaku **identik** dengan sebelum perubahan. — bukti: H9.
6. `DATE_FONT_WIDTH_RATIO` tetap **0.038**; auto-crop tetap mati. — bukti: `grep`.
7. Tidak ada commit, tidak ada build biner. — bukti: `git status --short`.
