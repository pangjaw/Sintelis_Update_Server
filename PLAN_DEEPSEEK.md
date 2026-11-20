# PLAN_DEEPSEEK.md — Analisa & Rencana Perbaikan (2 Temuan)

> Analisa oleh DeepSeek (agent `lead`) — 18/11/2026.
> Acuan pembanding: backup `Y:\Server\Sintelis_Update_Server` (12/11/2026 17:13, **read-only**).
> Berkas ini hanya rencana. `PLAN.md` dan `PROGRESS.md` sengaja tidak diubah.

**Daftar isi**

- [Analisa #1 — LaMa AI menghapus blok watermark selain tanggal](#-analisa-1--lama-ai-menghapus-blok-watermark-selain-tanggal) → Task 1–6
- [Analisa #2 — Foto CATUDAYA (BTP BD) tersimpan ke BTP JAK](#-analisa-2--foto-catudaya-btp-bd-tersimpan-ke-btp-jak) → Task 7–11

---

## 🎯 Goal (keseluruhan)

1. Menghentikan LaMa AI menghapus alamat/koordinat/Kode Foto (hanya tanggal yang boleh hilang), lalu memulihkan 9 foto terdampak.
2. Memperbaiki foto CATUDAYA yang salah simpan ke `BTP JAK` (folder `BTD BD`) sehingga 6 aset bisa masuk ke PDF `PERAWATAN CATU DAYA ER RADIO COS 22-04-2025.pdf` di `Siap di OCR\aset 2`.

---

# 🔍 Analisa #1 — LaMa AI Menghapus Blok Watermark Selain Tanggal

> Status: analisa sudah diverifikasi dengan OCR langsung + vision + pembanding backup Y.
> Lokasi terdampak: `IMO\2025\DONE NEW\4. APRIL\FOTO` dan `IMO\2026\FOTO\TES`. Tanggal kejadian: 18/11/2026 17:00–21:05.

---

## 🎯 Goal

Menghentikan kerusakan foto hasil LaMa AI yang menghapus **alamat, koordinat, dan Kode Foto** pada blok watermark Timemark — bukan hanya baris tanggal — lalu memulihkan 9 foto yang sudah terdampak tanpa kehilangan data.

---

## 🔍 Akar Masalah & Bukti

### 1. Deteksi blok benar, pengganti teksnya tidak ada (akar utama)

Perubahan **belum ter-commit** tanggal 18/11/2026 15:19–15:30 menambahkan `full_box` (blok watermark lengkap) dan memprioritaskannya sebagai area inpainting LaMa.

Masalah: area yang dihapus menjadi 6 baris (logo + tanggal + alamat 2 baris + koordinat + kode foto), tetapi Timemark baru hanya berisi **satu baris tanggal** (`dateText`, mis. `"Rabu, Nov 18 2026 17:06"`). Tidak ada kode yang menstempel ulang alamat/koordinat/Kode Foto (grep `Kode Foto|koordinat|alamat` di `timemark_engine/*.py`: nol penghasil teks).

Konsekuensi: setelah LaMa, alamat + koordinat + Kode Foto **hilang permanen** dari foto. Tanggal digambar ulang sebagai layer virtual saat Merge PDF; sisanya tidak pernah kembali.

### 2. Bukti OCR langsung (foto sumber 300×300, `03_export_foto`, CATUDAYA)

```
y 52.6-60.4%  'KA'                                (logo KAI)
y 66.2-69.9%  'Agu10,2026'                        (tanggal)
y 73.2-77.4%  'RT.03/R.06 ... Kec.Bogor Sel.'     (alamat)
y 78.2-81.9%  'Kota Bogor Jawa Barat 16139'       (alamat)
y 85.9-89.1%  '6.664887S 106.817188E'             (koordinat)
y 94.5-97.0%  'KOde Foto.YPYPX6ETBUCTXC'          (kode foto)
```

Keluaran detektor versi sekarang pada foto yang sama:

```
box      = [11,198,78,209]     -> 67 x 11  = 737 px    (baris tanggal)
full_box = [11,198,208,291]    -> 197 x 93 = 18.321 px (24.9x lebih luas)
```

Jadi deteksi **tidak salah** — seluruh baris itu memang watermark. Yang salah adalah **cakupan penghapusan tidak diimbangi kemampuan menstempel ulang**.

### 3. Bukti visual hasil edit vs sumber

- Sumber: `KAI`, `Agt 10, 2025 2:...`, `RT.03/RW.06 ... Kec.Bogor Sel.`, `Kota Bogor, Jawa Barat 16138`, `6.664887°S, 106.817188°E`, `Kode Foto: YPYX6ETBUTXC`
- Hasil LaMa: **hanya `KAI`** yang tersisa.

Cocok dengan keluhan User: "LaMa AI rusak, malah menghapus selain tanggal".

### 4. Perbandingan tiga lapis (bukti regresi)

| Lapis | `paddle_worker.py` | Mask LaMa | Perilaku |
| :-- | :-- | :-- | :-- |
| **Backup Y (12/11 17:13)** | 115 baris, **tanpa `full_box`**, threshold absolut (7px / 20px / 7–60px) | `old_box = box` (baris tanggal saja) + pad 3–4px, resize global 512 | Tanggal lama dihapus, alamat/koordinat/Kode Foto **utuh** |
| **HEAD `380a3e8` (17/11 "update sistem OCR")** | +threshold proporsional (`h*0.02`, `w*0.006`), tanpa `full_box` | `old_box = box` | Sama (benar) |
| **Working tree 18/11 (belum commit)** | +`full_box` (18 baris) + plumbing 3-tuple | **`old_box = full_watermark_box`** + local ROI 512 | Seluruh blok dihapus → data hilang |

Regresi berada di working tree, belum masuk commit mana pun (`git status`: `M` pada `paddle_worker.py` dan `edit_timemark_ide1.py`).

### 5. Skala kerusakan

`*.clean.jpg` dibuat hari ini: **9 file** (3 aset × 3 foto):

```
IMO\2025\DONE NEW\4. APRIL\FOTO\04_photos_edited\Tim_1\BTP JAK\BTD BD\CATUDAYA
IMO\2026\FOTO\TES\04_photos_edited\BTP BD\SERAT OPTIK\OTB 1 ER TELKOM MASENG
IMO\2026\FOTO\TES\04_photos_edited\Tim_1\BTP BD\SERAT OPTIK\OTB 1 ER TELKOM MASENG
```

- CATUDAYA (300×300): 14.2–19.1% piksel berubah, bbox x 2–70%, y 65–98%.
- OTB TELKOM MASENG (3048×3048): 0.6–1.1% piksel berubah, bbox y 73–88%.
- Clean base lama (≤17/11): 1675 file, **aman** (dibuat dengan mask tanggal saja).

Sumber asli seluruh foto masih utuh di `03_export_foto` → pemulihan memungkinkan.

### 6. Kerusakan bersifat permanen karena clean base

`arr_clean` yang sudah dirusak disimpan sebagai `{stem}.clean.jpg` dan dipakai ulang selamanya (arsitektur clean base). Menjalankan ulang "Proses Timemark" **tidak** memperbaiki foto selama `.clean.jpg` masih ada.

---

## 📋 Daftar Task Berurutan

### Task 1 — Balik prioritas mask LaMa (inti, ~3 baris)
- **File:** `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (baris ~1903–1907)
- **Aksi:** hapus cabang `if full_watermark_box is not None: old_box = full_watermark_box`; kembalikan `old_box = box` seperti HEAD/backup Y.
- **Verifikasi:** `python -m py_compile edit_timemark_ide1.py` exit 0; deteksi 1 foto CATUDAYA → area inpainting harus `(11,198,78,209)`, bukan 197×93.

### Task 2 — Tangani `full_box` sebagai fitur yang belum boleh dipakai
- **File:** `paddle_worker.py` (baris ~105–119), `edit_timemark_ide1.py` (plumbing baris ~1585–1630, ~1700, ~1713)
- **Pilihan (ambil yang paling kecil risikonya):**
  - **a)** Biarkan plumbing, jangan dipakai; tambah komentar `ponytail:` bahwa `full_box` baru dipakai setelah stempel blok lengkap tersedia.
  - **b)** Hapus 18 baris `full_box` di `paddle_worker.py` bila ingin bersih total.
- **Verifikasi:** grep `full_watermark_box` → tidak ada pemakaian untuk `old_box`.

### Task 3 — Pulihkan 9 foto terdampak
- **Target:** 3 folder aset pada daftar bagian 5 di atas.
- **Aksi:** hapus `0.clean.jpg`, `50.clean.jpg`, `100.clean.jpg` **dan** file `0/50/100.jpg` di `04_photos_edited` (isinya salinan bersih yang sudah rusak), lalu jalankan ulang "Proses Timemark" untuk kedua aset dari `03_export_foto`.
- **Verifikasi:** buka hasil → alamat, koordinat, dan `Kode Foto` muncul kembali; tanggal lama hilang tanpa sisa glif.

### Task 4 — Restart resident daemon 58253
- **File:** `timemark_resident_service.py` (baris ~51–54) — impor `paddle_detect` sekali saat start.
- **Aksi:** restart daemon via aplikasi (bukan build ulang) sebelum menguji Task 1/3.
- **Verifikasi:** log daemon memuat `[Resident Service] LaMa AI Session siap`.

### Task 5 — Guard proporsi (pengaman regresi, opsional tapi murah)
- **File:** `edit_timemark_ide1.py` (baris ~1919–1921)
- **Aksi:** sebelum `lama_inpaint`, tolak `old_box` jika tinggi > `max(5 * BOX_HEIGHT_RATIO * h, h*0.18)` atau luas > 6% frame → fallback ke `box` + log `[LaMa Guard] box rejected`.
- **Verifikasi:** paksa `full_box` besar, pastikan guard aktif dan tidak ada wipe.

### Task 6 — (Baru setelah ada data) Stempel blok lengkap
- **Syarat:** tersedia alamat per stasiun, koordinat per aset, dan Kode Foto baru per foto.
- **Aksi:** bangun penstempel alamat/koordinat/Kode Foto dulu, baru aktifkan penghapusan `full_box`. Tanpa ini, PLAN.md Task 4 & 5 jangan diaktifkan.
- **Verifikasi:** hasil akhir memuat 6 baris watermark baru, tidak ada area kosong.

---

## 🛡️ Mitigasi Risiko

1. **Jangan copy `paddle_worker.py` dari backup Y utuh.** Y gagal total pada foto 3048×3048 (`{"ok": false, "error": "date_not_found"}`) karena threshold absolut 7–60 px. Perbaikan proporsional 17/11 wajib dipertahankan.
2. **Local Patch ROI 512 (Task 5 PLAN.md lama) tetap dipakai.** Itu perbaikan kualitas; yang diregresikan hanya cakupan mask, bukan tekniknya.
3. **Clean base harus dihapus sebelum rerun.** Tanpa itu, rerun tidak berefek dan bisa menimbulkan kesimpulan palsu "perbaikan gagal".
4. **Tanggal baru lebih lebar dari tanggal lama.** `date_font_size(300) = 9px` vs tinggi glif lama ~11px; teks baru ("Rabu, Nov 18 2026 17:06") melebar ke kanan tetapi area kanan itu kosong (alamat ada di baris bawah). Aman.
5. **Zero build.** Perbaikan tidak butuh build biner; verifikasi cukup `py_compile` + uji 1 aset. Build rilis tetap di tangan User.
6. **Jangan commit kondisi sekarang.** Commit working tree apa adanya akan mengabadikan regresi; Task 1 dulu, baru commit.

---

## 📌 Ringkasan Analisa #1

LaMa tidak rusak dan detektor tidak salah membaca. Perubahan 18/11 memperluas area hapus dari 1 baris tanggal menjadi 6 baris blok watermark (logo, tanggal, 2 baris alamat, koordinat, kode foto), sementara aplikasi hanya mampu menggambar ulang baris tanggal. Solusi minimal: kembalikan area hapus ke baris tanggal saja (Task 1), hapus clean base 9 foto terdampak lalu rerun (Task 3), restart daemon (Task 4). Perluasan blok baru boleh diaktifkan kembali setelah penstempel alamat/koordinat/Kode Foto ada (Task 6).

---
---

# 🔍 Analisa #2 — Foto CATUDAYA (BTP BD) Tersimpan ke BTP JAK

> User melihat di `03_export_foto` ada CATUDAYA milik **BTP BD** tetapi hasilnya masuk ke **BTP JAK**.
> Lokasi: `IMO\2025\DONE NEW\4. APRIL\FOTO`. Kejadian: 18/11/2026 17:00–21:05.

## Goal

6 aset CATUDAYA CS (`BATTERE BANK / GENSET / UPS` × `ER RADIO CS` / `ER SINYAL CS`) masuk ke PDF yang benar di `Siap di OCR\aset 2`, dengan struktur `04_photos_edited\Tim_N\BTP BD\CATUDAYA\<aset>\{0,50,100}.jpg`.

## Akar Masalah & Bukti

### 1. Folder sumber typo `BTD BD` (bukan `BTP BD`)

Isi `03_export_foto` April hanya satu folder:

```
D:\...\4. APRIL\FOTO\03_export_foto\BTD BD\CATUDAYA\{6 aset}\{0,50,100}.jpg + date.txt
```

String `BTD` **tidak ada di kode mana pun** di repo (grep `*.py`, `*.js`, `*.jsx`, `*.json`: nol hit selain berkas rencana ini). Kode hanya menghasilkan literal `'BTP BD'` / `'BTP JAK'` (`export_pdf_foto.py:1093–1128`). Jadi nama folder itu dibuat manual (copy antar-workspace + rename `BTP`→`BTD`), bukan oleh aplikasi.

### 2. Foto berasal dari workspace September 2026, bukan ekstraksi April

Hash SHA-256 foto di April identik byte-per-byte dengan:

```
IMO\2026\FOTO\9. SEPTEMBER\03_export_foto\BTP BD\CATUDAYA\BATTERE BANK ER RADIO CS\0.jpg
```

Step 1 (ekstraksi PDF) hari ini berjalan 16:44–16:50 ke `9. SEPTEMBER` dan menulis `BTP BD` dengan benar. Copy ke April terjadi ±17:00 (creation time folder `BTD BD` = 17:00:50). `date.txt` ikut terbawa dan berisi `10 Agt 2026` (tanggal foto asli September), bukan tanggal April.

### 3. Parser Step 4 memakai fallback hardcoded `"BTP JAK"`

`edit_timemark_ide1.py:2198–2223`:

```python
btp_shift = 1 if parts and parts[0].startswith("BTP") else 0
...
btp = parts[0] if btp_shift else "BTP JAK"   # fallback hardcoded
category = parts[0 + btp_shift]
identifier = parts[1 + btp_shift]
photo_name = parts[2 + btp_shift]
```

`"BTD BD".startswith("BTP")` = False → `btp_shift = 0` → seluruh segmen path bergeser satu tingkat. Hasil eksekusi logika yang sama dengan path asli:

```
BTD BD\CATUDAYA\BATTERE BANK ER RADIO CS\0.jpg
   shift=0  btp='BTP JAK'  category='BTD BD'  identifier='CATUDAYA'  photo='BATTERE BANK ER RADIO CS'
   dst = Tim_N/BTP JAK/BTD BD/CATUDAYA/BATTERE BANK ER RADIO CS     <- level aset hilang

BTD BD\CATUDAYA\0.jpg
   dst = Tim_N/BTP JAK/BTD BD/CATUDAYA/0.jpg                        <- PERSIS struktur di disk

BTP BD\CATUDAYA\BATTERE BANK ER RADIO CS\0.jpg   (nama benar)
   shift=1  btp='BTP BD'  category='CATUDAYA'  identifier='BATTERE BANK ER RADIO CS'  photo='0.jpg'
   dst = Tim_N/BTP BD/CATUDAYA/BATTERE BANK ER RADIO CS/0.jpg       <- seharusnya ini
```

### 4. Empat cacat kode yang menumpuk

| # | Cacat | Lokasi | Bukti |
| :-- | :-- | :-- | :-- |
| 1 | Prefix dicek `startswith("BTP")` saja; `BTD` dianggap bukan BTP | `edit_timemark_ide1.py:2198`, `fast_update_timemark.py:454`, `edit_photo_coordinate_only.py:1087`, `edit_photo_time_only.py:202` | `shift=0` pada path `BTD BD\...` |
| 2 | BTP hilang → diisi hardcoded `"BTP JAK"`, bukan diturunkan dari data | `edit_timemark_ide1.py:2219`, `2202` | output `BTP JAK\BTD BD\CATUDAYA` |
| 3 | `determine_btp()` (yang akan bilang **BTP BD** karena identifier berakhiran `CS`) tidak pernah dipanggil di jalur ini | `export_pdf_foto.py:1109–1128` | fungsi ada tapi hanya dipakai Step 1/merge |
| 4 | Tidak ada validasi kategori; `category='BTD BD'` bukan kategori sah tapi lolos tanpa error | — | run selesai "sukses" |

### 5. Kerusakan data: 6 aset runtuh jadi 1, saling menimpa

Karena `identifier` menjadi `CATUDAYA` (bukan nama aset), keenam aset menulis ke path tujuan yang sama:

```
Tim_1\BTP JAK\BTD BD\CATUDAYA\0.jpg 50.jpg 100.jpg meta.json   <- hanya 1 set (3 entri)
```

Padahal sumbernya 6 aset × 3 foto. Disk juga memuat sisa rusak lain:

```
04_photos_edited\BTD BD\CATUDAYA                  (kosong)
04_photos_edited\Tim_1..4\BTD BD\CATUDAYA         (kosong)
04_photos_edited\Tim_2..4\BTP JAK\BTD BD\CATUDAYA  (duplikat identik, ukuran byte sama)
```

Konsekuensi lanjut: `merge_pdf_foto` mencari `Tim_N/BTP BD/CATUDAYA/<aset>` (`merge_pdf_foto.py:1014`); path itu tidak ada → foto tidak pernah masuk ke PDF.

### 6. Target yang benar

`schedule.json` di `aset 2` sudah benar — 6 entri, semuanya `BTP BD`:

```
BTP BD  BATTERE BANK ER RADIO CS      BTP BD  BATTERE ER SINYAL CS
BTP BD  GENSET ER RADIO CS            BTP BD  GENSET ER SINYAL CS
BTP BD  UPS ER RADIO CS               BTP BD  UPS ER SINYAL CS
```

`photo_target_mapping.json` memetakan `RADIO CS` **dan** `SINYAL CS` ke satu PDF: `PERAWATAN CATU DAYA ER RADIO COS 22-04-2025.pdf` (tidak ada PDF "SINYAL COS" untuk April). Jadi 6 aset → **1 PDF**, bukan 2.

## Daftar Task Berurutan (Analisa #2)

### Task 7 — Rename folder sumber ke `BTP BD`
- **Target:** `IMO\2025\DONE NEW\4. APRIL\FOTO\03_export_foto\BTD BD` → `BTP BD`
- **Aksi:** rename satu folder. Sebelumnya pastikan tidak ada folder `BTP BD` di lokasi yang sama (sudah dicek: tidak ada).
- **Verifikasi:** `Get-ChildItem` menampilkan `BTP BD\CATUDAYA\{6 aset}`.

### Task 8 — Bersihkan output yang salah (butuh konfirmasi User, hapus file)
- **Target:** `04_photos_edited` di April.
- **Aksi:** hapus `Tim_*\BTP JAK`, `BTD BD`, `Tim_*\BTD BD`, `Tim_*\BTP JAK\BTD BD`. **Jangan** sentuh `03_export_foto` (foto sumber utuh).
- **Verifikasi:** `04_photos_edited` hanya berisi folder `Tim_N` yang relevan / kosong.

### Task 9 — Jalankan ulang Proses Timemark + Merge PDF
- **Aksi:** Proses Timemark dengan schedule `aset 2` (BTP BD), lalu Merge PDF ke `Siap di OCR\aset 2`.
- **Verifikasi:** hasil `Tim_N\BTP BD\CATUDAYA\{6 aset}\0|50|100.jpg`; PDF `PERAWATAN CATU DAYA ER RADIO COS 22-04-2025.pdf` terisi 6 aset.

### Task 10 — Perbaiki parser BTP (kode, diff kecil)
- **File:** `edit_timemark_ide1.py:2198`, `fast_update_timemark.py:454`, `edit_photo_coordinate_only.py:1087`, `edit_photo_time_only.py:202`.
- **Aksi:**
  1. Toleransi typo: `seg.upper().startswith(("BTP", "BTD"))` + normalisasi `BTD`→`BTP` saat dipakai.
  2. Hapus fallback hardcoded `"BTP JAK"`: bila segmen BTP tidak ada, turunkan lewat `determine_btp(identifier)`; hasil `UNKNOWN` → tolak dengan pesan jelas.
  3. Validasi kategori terhadap daftar kategori sah (`CATUDAYA`, `WESEL`, `SINYAL`, `AXC`, `PTLS`, WES/BASESTATION, …). Kategori tidak dikenal → gagal keras, jangan meneruskan.
- **Verifikasi:** `python -m py_compile` 4 file; uji path `BTD BD\CATUDAYA\<aset>\0.jpg` → hasil `BTP BD/CATUDAYA/<aset>/0.jpg`; uji path ngawur (`FOO BAR\...`) → ditolak dengan error.

### Task 11 — Guard anti-timpa antar aset
- **File:** `edit_timemark_ide1.py` (saat menulis `dst_dir`).
- **Aksi:** sebelum menulis, jika `dst_dir` sudah dipakai aset lain pada run yang sama (identifier berbeda tapi path sama) → log `[GUARD] collision` dan batalkan aset tersebut.
- **Verifikasi:** simulasikan 2 aset dengan identifier sama, pastikan run berhenti dengan pesan, bukan menimpa diam-diam.

## 🛡️ Mitigasi Risiko (Analisa #2)

1. **`date.txt` masih `10 Agt 2026`** (tanggal September). Ganti tanggal sesuai jadwal April sebelum Merge PDF, atau pakai kolom `timemark` dari `schedule.json` yang akan menimpa.
2. **Jangan percaya folder sebagai sumber BTP.** BTP harus diturunkan dari identifier (station code) via `determine_btp`, folder hanya dipakai untuk membaca struktur.
3. **Jangan menelan error diam-diam.** Silently default ke `BTP JAK` adalah penyebab utama foto "hilang"; gagal keras lebih murah daripada foto tercecer.
4. **Task 8 menghapus file.** Tunggu konfirmasi User; foto sumber di `03_export_foto` tidak dihapus sehingga rollback selalu mungkin.
5. **Zero build.** Task 7–9 tidak butuh build biner; Task 10–11 cukup verifikasi `py_compile` + 1 aset uji.

## 📌 Ringkasan Analisa #2

Folder sumber dinamai `BTD BD` (typo manual, bukan dari aplikasi), sehingga pengecekan prefix `startswith("BTP")` gagal dan parser jatuh ke fallback hardcoded `BTP JAK` sambil menggeser nama kategori/identifier. Akibatnya 6 aset CATUDAYA CS masuk ke `Tim_N\BTP JAK\BTD BD\CATUDAYA` sebagai satu identifier yang saling menimpa, lalu Merge PDF tidak menemukan apa pun. Perbaikan: rename folder ke `BTP BD` (Task 7), bersihkan output salah (Task 8), rerun (Task 9); di kode: toleransi/ normalisasi `BTD`, hapus fallback `BTP JAK`, validasi kategori, dan guard anti-timpa (Task 10–11).

