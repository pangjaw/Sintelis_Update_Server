# PLAN — Bagian O: LaMa AI Tidak Bisa Edit Foto (Fallback Saudara Mati Silently)

**Tanggal:** 2026-11-20 | **Status:** ✅ SELESAI (O1 + O3 + O4; O2 sengaja tidak diubah) — Tahap C selesai
**Kasus:** `tes\2026-10-20\04_photos_edited\Tim_1\BTP BD\AXC\ZP 22B BTT` — tidak bisa diedit dengan LaMa AI

---

## Gejala

Klik "Proses (LaMa AI)" → foto tidak berubah sama sekali; hanya muncul file penanda
`{0,50,100}.jpg.unedited` (0 byte) dan meta `stage: stage_fallback_skipped`,
`needCorrection: true`. Output 04 **byte-identik** dengan sumber 03 (hanya copy).

## Akar Masalah & Bukti

### Bug 1 (UTAMA — kode nyata): panggilan `_read_yolo_label` salah signature
`01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`:
- **Baris 1827** (jalur paddle_ocr / lama_ai / timpa_tanggal)
- **Baris 1890** (jalur google_vision)

```python
sib_b = _read_yolo_label(path, (w, h))   # SALAH: butuh (path, w, h) — h hilang
```

- Definisi fungsi (baris 1346): `_read_yolo_label(image_path, w, h)`.
- Panggilan mengirim tuple `(w,h)` sebagai arg `w` dan tidak mengirim `h` → **TypeError** setiap saat.
- TypeError ditelan `except Exception: pass` (baris 1844) → `sibling_box = None`.
- **Akibat rantai:** fallback label saudara (0.txt/50.txt/100.txt) DAN fallback `meta.json`
  (yPos saudara, baris 1831-1843 — satu blok try yang sama) TIDAK PERNAH jalan.
- Saat OCR gagal pada foto → `stage_fallback` → kondisi baris 1935 terpenuhi →
  **skip: copy as-is + .unedited + meta fallback_skipped**.

### Konteks foto ZP 22B BTT
- Sumber 300x300 ada; folder sumber punya label YOLO `0/50/100.txt` (39 byte, ditulis
  09/11/2026) berformat **guide-line vertikal** (`bw=0.003333` ≈ 1px, `bh=0.203333`).
  Format ini DIDUKUNG `_read_yolo_label` (bw < 0.08 → `place_textbox_fixed_offset`).
- Simulasi manual label → box hasil: (15, 206, 159, 221) @300x300 — valid, lolos
  `_box_exceeds_guard`. Artinya fallback saudara akan menyelematkan foto ini
  → `stage_consensus_sibling` → LaMa erase + stamp tanggal → foto berubah.
- Alur gagal sebenarnya: OCR tidak menemukan teks tanggal → fallback saudara crash
  (Bug 1) → skip total. Timestamps 3 foto hanya 30-40 ms berjauanan = konsisten skip cepat.

### Dampak terukur (scan batch tes\2026-10-20)
- **22 foto / 12 folder** `stage_fallback_skipped`: ZP 10B BTT, ZP 12A BTT, ZP 12B BTT,
  ZP 13 MSG, ZP 14A MSG, ZP 14B BTT-MSG, ZP 20B BTT, ZP 20C MSG, ZP 22A BTT,
  ZP 22B BTT, ZP 24A BTT, ZP 24A MSG. (59 foto lain sukses `stage_paddle_ocr`.)

### Scan penanda .unedited (perluasan analisa, diminta User)
- 22 file `.jpg.unedited` — **semuanya** di `Tim_1\BTP BD\AXC` (tidak ada di Tim lain),
  cocok 1:1 dengan 22 foto `stage_fallback_skipped`.
- Pohon tes lain BERSIH: `tes\2026-11-15\edit` = 0 penanda, `tes\PTLS` = 0 penanda.
- **Semua 12 folder bermasalah punya label saudara LENGKAP di sumber**
  (0.txt, 50.txt, 100.txt semuanya ada). Setiap foto yang skip selalu punya minimal
  2 label saudara untuk dipinjam (label milik sendama tidak dipakai, tapi dua saudaranya ada).
- Folder yang sama bisa CAMPUR: sebagian foto sukses OCR, sebagian skip (mis. ZP 12A BTT:
  0.jpg sukses, 50/100 skip; ZP 22A BTT: 50.jpg sukses menulis label baru 20:14:58,
  0/100 skip 20:16) → OCR tidak stabil pada foto-foto ini; fallback saudara memang
  dirancang untuk kasus ini, tapi mati karena Bug 1.
- **Prediksi pasca-O1:** seluruh 22 foto tertolong via label saudara → `stage_consensus_sibling`
  (atau minimal via fallback meta.json yPos yang kini terisi 220). **O2 tidak diperlukan
  untuk batch ini.**

### Bug 2 (SEKUNDER — desain, opsional): foto tanpa watermark terdeteksi → skip total
Kebijakan lama (commit `83eeab7` "OCR gagal = skip + tandai"). Folder TANPA label
saudara/meta akan tetap skip meski Bug 1 diperbaiki. Opsi: saat user memaksa proses
LaMa dan tidak ada box apa pun → stamp di posisi standar (220/300) daripada skip.
**Perlu persetujuan User** (mengubah desain lama).
**Catatan hasil scan:** seluruh 22 foto bermasalah di tes\2026-10-20 punya label saudara
lengkap → O2 TIDAK diperlukan untuk kasus ini.

---

## Daftar Task Berurutan

### O1 — Perbaiki signature panggilan (2 lokasi)
File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`
- Baris 1827: `_read_yolo_label(..., (w, h))` → `_read_yolo_label(..., w, h)`
- Baris 1890: sama.
- Verifikasi: `python -m py_compile` + unit mini: baca label ZP 22B BTT → box (15, 206, 159, 221).

### O2 — (OPSIONAL, menunggu persetujuan User) stamp posisi standar saat semua deteksi gagal
- Ubah kondisi baris 1935: bila user memaksa proses (non-batch?) dan tak ada box
  manapun → pakai `_standard_date_box(w, h)` (220/300, konsisten kartu) → LaMa erase
  ringan + stamp, bukan copy murni.
- DEFAULT AMAN: TIDAK diubah dulu (pertahankan desain "skip + tandai"); cukup O1.

### O3 — Verifikasi scratch (TIDAK menimpa folder tes asli)
- Salin `03_export_foto\...\ZP 22B BTT` + `04_photos_edited\...\ZP 22B BTT` ke `%TEMP%\zp22b_test`.
- Jalankan `edit_timemark_ide1.py --input <salinan 03> --single-out <salinan 04> --detector paddle_ocr --date "Selasa, Okt 20 2026 09:00"`.
- Target: meta `stage_consensus_sibling`, teks ter-stamp (output ≠ sumber), `.unedited` terhapus.
- Catatan: daemon 58253 harus di-restart agar kode engine baru aktif di jalur daemon;
  jalur subprocess langsung pakai kode baru.

### O4 — Dokumentasi
- `03_vault_docs/Changelog_dan_Bugfix.md` (Bagian O: akar masalah + solusi + verifikasi).
- Laporan akhir: `git status --short` + `git diff --stat`.

---

## Mitigasi Risiko

1. Perbaikan O1 sangat kecil (hapus tuple di 2 baris) — risiko regresi rendah.
2. Fallback saudara kini aktif → foto yang dulu skip akan diproses dengan box dari label
   saudara/meta — posisi hasil mungkin butuh cek visual user (label guide-line lama).
3. O2 sengaja default TIDAK diubah (desain lama "skip + tandai" dipertahankan).
4. DILARANG build biner; hanya py_compile. Uji manual oleh User setelah eksekusi.
5. Jangan menimpa folder `tes\` saat verifikasi — hanya salinan di %TEMP%.

---

## Status Rencana Lain

Bagian M+N (ukuran font EM 4% + WYSIWYG overlay) sudah DIEKSEKUSI dan **ter-commit di
`6514d50`**. Perubahan Bagian O tidak merevert/mengubah hasil M+N.

---

## Panduan Eksekusi untuk Agent (presisi)

### Patch O1 (satu edit, 2 lokasi identik)
File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`
Baris 1827 & 1890 (teks identik, gunakan replaceAll):

GANTI:
```
sib_b = _read_yolo_label(actual_input_path.with_name(sib_name.replace(".txt", ".jpg")), (w, h))
```
MENJADI:
```
sib_b = _read_yolo_label(actual_input_path.with_name(sib_name.replace(".txt", ".jpg")), w, h)
```

### Urutan eksekusi
1. O1 patch (di atas) → `python -m py_compile` rc 0.
2. O3 verifikasi scratch di `%TEMP%\zp22b_test` (salin folder 03 + 04 ZP 22B BTT,
   jalankan engine pada salinan, target `stage_consensus_sibling`, `.unedited` terhapus).
3. O4: centang checkbox PROGRESS.md, lengkapi entri Bagian O di changelog, laporkan
   `git status --short` + `git diff --stat`.
4. Minta User restart daemon 58253 lalu re-proses folder bermasalah dari UI.

### Larangan
- JANGAN build biner, JANGAN commit, JANGAN buat `.bak-*`, JANGAN timpa folder `tes\` / IMO.
- O2 (stamp posisi standar) TIDAK dieksekusi — hanya O1, O3, O4.
