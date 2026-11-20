# PROGRESS — Bagian O: LaMa AI Tidak Bisa Edit Foto (Fallback Saudara Mati)

**Tanggal:** 2026-11-20 | **Status:** ✅ SELESAI (O1 + O3 + O4; O2 sengaja tidak diubah) — Tahap C selesai

Riwayat: Bagian M+N (ukuran font EM 4% + overlay WYSIWYG) sudah SELESAI dan ter-commit di `6514d50`.

---

## Checklist Task

- [x] **O1 — Perbaiki signature `_read_yolo_label` (2 lokasi)** ✅ 2026-11-20
  - File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (baris 1827 dan 1890)
  - Ubah: `_read_yolo_label(path, (w, h))` → `_read_yolo_label(path, w, h)` di kedua baris
  - Verifikasi: `python -m py_compile edit_timemark_ide1.py` rc 0
  - Verifikasi mini: panggil `_read_yolo_label` dengan label `ZP 22B BTT\0.txt` @300x300 → box (15, 206, 159, 221)

- [x] **O2 — (OPSIONAL, perlu persetujuan User) stamp posisi standar saat semua deteksi gagal** ⏭️ 2026-11-20 (sengaja dilewat — default aman "skip + tandai" dipertahankan, O1 cukup)
  - File: sama (baris 1935)
  - Ubah: bila tak ada box manapun saat user memaksa proses → pakai `_standard_date_box` (220/300), bukan skip
  - DEFAULT: tidak diubah (desain lama "skip + tandai" dipertahankan)

- [x] **O3 — Verifikasi scratch (tanpa timpa folder tes asli)** ✅ 2026-11-20
  - Salin `tes\2026-10-20\03_export_foto\BTP BD\AXC\ZP 22B BTT` dan `04_photos_edited\Tim_1\BTP BD\AXC\ZP 22B BTT` ke `%TEMP%\zp22b_test`:
    - `robocopy` / `Copy-Item -Recurse`
  - Jalankan engine pada salinan:
    - `python edit_timemark_ide1.py --input <salinan>\0.jpg --single-out <salinan_out>\0.jpg --detector paddle_ocr --date "Selasa, Okt 20 2026 09:00"` (ulang untuk 50/100)
  - Target lulus:
    - meta salinan: `stage == "stage_consensus_sibling"`, `needCorrection == false`
    - output ≠ sumber (teks tanggal ter-stamp)
    - file `.unedited` terhapus dari salinan output
  - Catatan: daemon 58253 harus di-restart agar kode baru aktif di jalur daemon

- [x] **O4 — Dokumentasi & penutup** ✅ 2026-11-20 (Tahap C: Changelog, Dashboard, PLAN/PROGRESS)
  - `03_vault_docs/Changelog_dan_Bugfix.md`: lengkapi entri Bagian O (solusi + file + status)
  - Laporan akhir: `git status --short` + `git diff --stat`

### Bukti eksekusi (O1 + O3 + O4)

- O1: 2 panggilan `_read_yolo_label(path, (w, h))` → `(path, w, h)` di `edit_timemark_ide1.py:1827` & `:1890`.
  `py_compile` rc 0 di Python314 **dan** Python311.
- `%TEMP%\o1_check.py`: label asli ZP 22B BTT `0.txt` @300×300 → box **(15, 206, 159, 221)**;
  panggilan lama terbukti `TypeError: missing 1 required positional argument: 'h'`.
- O3: `%TEMP%\o3_check.py` memanggil `process_image(..., ignore_manual=True)` langsung (melewati
  daemon 58253 yang masih memuat kode lama). Scratch 03+04 di `%TEMP%\zp22b_test`.
  Hasil 3/3 foto (`0/50/100.jpg`): `stage_consensus_sibling`, `needCorrection=False`,
  output byte berubah, `.unedited` terhapus. Folder `tes\2026-10-20` asli **byte-identik**.
- Catatan: CLI biasa (tanpa `--ignore-manual`) memakai koordinat manual lama → `stage_0_override`;
  ini juga berhasil, tapi tidak menguji O1. Karena itu O3 sengaja lewat `process_image()` langsung.
- O2 tidak diubah sesuai default aman; seluruh 22 foto bermasalah punya label saudara → O1 cukup.

---

## Bukti Kunci (ringkas)

- Output 04 ZP 22B BTT **byte-identik** dengan sumber 03 → run 20:16 hanya copy (skip).
- meta: `stage_fallback_skipped`, `ocrFailed: false`, timestamps 3 foto berjarak 30-40 ms.
- Bug: `edit_timemark_1.py:1827` & `:1890` memanggil `_read_yolo_label(path, (w, h))` — arg `h` hilang → TypeError ditelan `except: pass` → fallback label saudara + meta.json (satu blok try) mati total.
- Label YOLO sumber ada (format guide-line, didukung engine) → dengan O1, foto akan diproses `stage_consensus_sibling`.
- Dampak batch tes\2026-10-20: 22 foto / 12 folder `stage_fallback_skipped` — SEMUA punya label saudara lengkap → O1 saja cukup, O2 tidak diperlukan.
- Scan perluasan: 22 penanda `.unedited` semuanya di `Tim_1\BTP BD\AXC`; tes\2026-11-15 dan tes\PTLS bersih (0 penanda).
- Folder campuran (sebagian foto OCR sukses + sebagian skip) menunjukkan OCR tidak stabil → fallback saudara adalah penyelamat yang dirancang, tapi mati karena bug.

## Catatan Eksekusi

- Maks 2-3 task per giliran (O1 → O3 → O4).
- DILARANG: build biner, membuat `.bak-*`, menimpa folder `tes/` atau pohon IMO.
- Setelah O1+O3 lulus, User perlu restart daemon 58253 lalu re-proses folder bermasalah dari UI.
