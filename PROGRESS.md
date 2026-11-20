# 📊 PROGRESS — Bagian L: Perbaikan Posisi Tanggal

**Tanggal:** 20 November 2026  
**Status:** ✅ SELESAI untuk Task 1–2. Task 3 (opsional) sengaja tidak dilakukan. Belum di-commit.

---

## Riwayat ringkas (sudah aman di git)

- Bagian I — font cap `3,05%` → commit `ef26def`
- Bagian J — posisi `y = 220/300` → commit `ef26def`
- Bagian K — normalisasi 300×300 di semua jalur stamp → commit `bb02b08`

---

## Eksekusi Bagian L

- [x] **Task 1 — Real-time preview setelah geser box (P0)**
  - File: `01_scripts_pendukung/web-app/run_desktop_webview.py`
    (`_handle_timemark_manual_edit`, ~4354; cabang Batch Editor ~4450 & normal ~4624)
  - Perubahan:
    - param baru `processImmediately` (default `false` → perilaku lama tetap ada)
    - `want_stamp = process_immediately or not save_only` dipakai di **kedua** cabang
    - saat `true` + `bake:true`, cap ulang JPG via `_stamp_clean_photo_direct()` tanpa subprocess AI
    - frontend `GalleryPanel.jsx` (~208-221) mengirim `processImmediately: true`, `bake: true`
  - Verifikasi: `py_compile run_desktop_webview.py` rc 0; `%TEMP%\l1_check.py` lulus
    (btn 3048 → output 300×300, clean asli byte+mtime identik, glyph y=100 → **104**, y=220 → **223**);
    `npm run build` rc 0.

- [x] **Task 2 — Kartu memakai clean asli, fallback ke JPG baru (P2)**
  - File: `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx`
    (`refreshSinglePhotoCard` ~1441-1461; `targetCleanUrl` ~2744; `<img>` ~3162/3328)
  - Perubahan: `cleanUrl` hanya dipakai jika server benar-benar mengirimnya;
    `hasClean = Boolean(freshCleanUrl)`. Sebelumnya `hasClean: true` dipaksa dan URL clean
    dikarang dari `editedUrl` → gambar bisa 404 dan preview tidak berubah setelah cap.
    Kini jika clean tidak ada, kartu menampilkan `outputUrl` JPG hasil cap terbaru.
  - Verifikasi: `npm run build` rc 0; assert sumber di `l1_check.py` lulus.

- [x] **Task 3 — Normalisasi di `process_image` (P3, opsional) — TIDAK DILAKUKAN**
  - File yang semula ditargetkan: `timemark_engine/edit_timemark_ide1.py:1761-1763`
  - Alasan: Bagian K sudah menormalkan **semua jalur cap** (`merge_pdf_foto.py`,
    `fast_update_timemark.py`, `_stamp_clean_photo_direct`). Override koordinat di
    `process_image` sudah diskalakan `w/h`, jadi resize di sini hanya berisiko merusak
    alur erase/LaMa yang bekerja pada resolusi asli. Sesuai AGENTS.md: pilih opsi paling aman.

---

## File yang diubah (Bagian L)

| file | perubahan |
|:--|:--|
| `01_scripts_pendukung/web-app/run_desktop_webview.py` | `processImmediately` + `want_stamp` di 2 cabang manual-edit |
| `01_scripts_pendukung/web-app/src/components/timemark/GalleryPanel.jsx` | drag kirim `processImmediately`/`bake`; clean URL tidak mengarang |
| `PLAN.md`, `PROGRESS.md`, `03_vault_docs/Changelog_dan_Bugfix.md` | status eksekusi & dokumentasi |

## Sisa / catatan

- Belum ada commit untuk Bagian L — menunggu perintah User.
- `PLAN_ARSIP.md` masih berstatus `D` di working tree (keputusan User belum ada).
- `temuan.md` masih untracked.
- Uji nyata: jalankan `run_dev` **dan restart daemon `58253`** agar handler Python baru dipakai,
  lalu geser box di kartu → lepas → JPG `0/50/100.jpg` ikut berubah (bukan hanya `meta.json`).
