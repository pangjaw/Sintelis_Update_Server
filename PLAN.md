# PLAN — Bagian Z3: suffix folder palsu pada PDF multi-aset yang diduplikat per aset

**Tanggal:** 2026-11-23 | **Status:** rencana saja, belum ada perubahan kode
**Laporan User:** hasil export foto `5. MEI` untuk JPL 27 & JPL 28 memakai nama folder bersuffix (`OTB FO JPL 27 BOO-CLT_19-05`). Suffix hanya sah bila **aset yang sama dikerjakan 2x dalam satu bulan pada waktu berbeda**.

**Klarifikasi User (penting):** duplikat PDF **disengaja**. Satu dokumen memuat JPL 27 + JPL 28; PDF wajib mencantumkan semua nama aset lengkap, jadi User menyalin file itu dan mengganti nama per aset. **Jangan buang file duplikat, jangan dedupe.**

---

## 1. Goal

1. Suffix `_DD-MM` hanya muncul bila aset sama punya **>1 tanggal berbeda** dalam satu periode — bukan karena ada 2 file PDF.
2. Nama folder hasil `force_per_row` konsisten dengan bulan lain: `JPL 27 BOO-CLT`, bukan `OTB FO JPL 27 BOO-CLT`.
3. Setiap PDF (meski isinya sama) tetap diproses **utuh**: PDF JPL 27 menghasilkan folder `JPL 27 BOO-CLT` **dan** `JPL 28 BOO-CLT`; PDF JPL 28 juga menghasilkan keduanya. Jadi tiap folder aset ditulis dua kali dengan isi identik — itu benar, bukan bug.
4. Data `5. MEI` (juga `6. JUNI`, `7. JULI`) dirapikan tanpa menghapus foto.

## 2. Akar Masalah & Bukti

### 2.1 Dua PDF berisi sama (disengaja) → hitungan PDF jadi 2 → suffix

`5. MEI\SIAP DI OCR`:
```
MD5 099AE0FC6C… 403498 B  PERAWATAN SERAT OPTIK JPL 27 CLT-BOO 19-05-2026.pdf
MD5 099AE0FC6C… 403498 B  PERAWATAN SERAT OPTIK JPL 28 CLT-BOO 19-05-2026.pdf
```
Duplikat **by design**: isi PDF mencantumkan `TRA11347 : OTB FO JPL 28 BOO-CLT` + `TRA11346 : OTB FO JPL 27 BOO-CLT`, `Tanggal : 2026-05-19`, `Nama ODF/OTB : otb jpl 27 28`. Pola sama Juni (JPL 01/02) dan Juli (JPL 27/28).

Konsekuensi di `export_pdf_foto.py`:
- `_build_batch_date_info` (`:2221-2247`) menambah `counts[(cat,k)] += 1` untuk setiap PDF; `_scan_pdf_batch_keys` (`:2188-2218`) memakai `set`, jadi +1 per PDF.
- `_resolve_dated_identifier` (`:426-463`): `cnt = 2 > 1` → suffix ditempel (`:451`, `:459`), padahal `ymd` kedua PDF sama (`19-05`).
- Hasil: dua folder aset berisi gambar identik (karena memang satu halaman foto dipakai dua aset), tetapi namanya diberi tanggal — seolah aset dikerjakan 2x di bulan itu.

Aturan yang diinginkan: suffix = penanda **waktu kerja berbeda**. Tanggal sama ⇒ tidak ada suffix, meski file PDF ada dua.

### 2.2 Nama folder `force_per_row` memakai `asset_name`, bukan identifier

`export_pdf_foto.py:1946-1962`:
```python
target_id = asset_name or row_id      # "OTB FO JPL 28 BOO-CLT"
dated_tid = _resolve_dated_identifier(tid, ...)
row_out_dir = identifier_output_dir(output_root, t_btp, category, dated_tid)
```
Bulan lain (PDF 1 aset) lewat jalur primer `:1713-1726` memakai `identifier` hasil `extract_identifier` → `JPL 27 BOO-CLT`. Jadi satu aset bisa punya dua nama folder berbeda tergantung bentuk PDF-nya. Ini juga memutus `build_schedule_lookup` (`edit_timemark_ide1.py:1378-1402`, key `(btp,category,identifier,photo)`), karena identifier folder ≠ identifier schedule.

### 2.3 `asset_location_mapping.json` merekam lokasi yang salah untuk PDF multi-aset

Bukti `5. MEI\logs\asset_location_mapping.json`:
- `pdf_to_location["PERAWATAN SERAT OPTIK JPL 27 CLT-BOO 19-05-2026.pdf"] = "JPL 28 BOO-CLT_19-05"`
- `pdf_to_assets` kedua PDF = `["OTB FO JPL 28 BOO-CLT","OTB FO JPL 27 BOO-CLT"]`
- `by_location` hanya punya `JPL 28 …` (tidak ada kunci JPL 27)

Penyebab: nama lokasi yang direkam memakai satu identifier utama (urutan `loc_id`, `:996-1015`), bukan aset yang tertulis di **nama file PDF**. `merge_pdf_foto.py` memakai mapping ini (`get_identifier_candidates:575-579`) → PDF JPL 27 bisa di-merge dengan folder JPL 28. Pada kasus Mei fotonya identik sehingga tidak terlihat; pada kasus lain foto antar aset berbeda → foto tertukar.

### 2.4 Semantik suffix: benar vs sekarang

| Kasus | Semestinya | Sekarang |
|---|---|---|
| Aset sama, 2 tanggal beda | suffix `_DD-MM` | suffix (benar) |
| Aset sama, 2 PDF tanggal sama (duplikat per aset) | **tanpa suffix** | suffix + folder kembar |
| 1 PDF, 2 aset beda, 1 tanggal | **tanpa suffix** | suffix (karena jumlah PDF) |
| Aset sama, 2 berkas tanggal sama `(2).pdf` | `_DD-MM_part2` | `_part2` (benar) |

## 3. Daftar Task

### Z3-1 — Suffix berdasarkan tanggal berbeda, bukan jumlah PDF

File: `01_scripts_pendukung/web-app/timemark_engine/export_pdf_foto.py`.

- `_build_batch_date_info` (`:2221-2265`): tambahkan `dates: dict[key, set[str-ymd]]` (kunci `(cat,k)` dan `(pref,cat,k)`); simpan `counts`/`years` yang lama agar pemanggil lain tidak pecah, dan kembalikan `dates` di dict hasil (`"dates"`).
- `_resolve_dated_identifier` (`:426-463`): keputusan pindah ke `dates` — `if len(dates_for_key) <= 1: return base_ident`. `ymd` tetap diambil dari nama PDF/halaman 1 (`:454`) dan `years` tetap dipakai untuk memilih format `_DD-MM` vs `_DD-MM-YYYY` (`:459`).
- Jangan ubah jalur WESEL (`_extract_date_suffix:80-104`) — WESEL memang 2x/bulan.
  Verifikasi: `python -m py_compile timemark_engine/export_pdf_foto.py`; uji fungsi: 2 entry `ymd` sama → `base_ident` tanpa suffix; 2 `ymd` beda → `_19-05`.

### Z3-2 — Nama folder = identifier aset

File: sama, `:1946-1962`.

- Hitung himpunan identifier baris: `row_ids = {extract_identifier(fc, category) for fc in all_funclocs}`.
- `target_id = row_id if (row_id and jumlahnya 1 dalam himpunan) else (asset_name or row_id)`.
  Verifikasi: export `5. MEI` ke `%TEMP%` → folder `JPL 27 BOO-CLT` dan `JPL 28 BOO-CLT`, `date.txt` = `19 Mei 2026`.

### Z3-3 — Mapping per PDF mengikuti nama file

File: sama, `record_asset_location_mapping` dipanggil `:1729` (jalur primer) dan `:1988-1994` (force_per_row).

- Saat PDF memuat >1 aset, kunci `pdf_to_location[<nama pdf>]` dan `folder` harus memakai identifier aset **yang namanya muncul di nama file PDF** (mis. `JPL 27 BOO-CLT` untuk `... JPL 27 CLT-BOO 19-05-2026.pdf`); baru jatuh ke identifier utama bila tak ada yang cocok.
- `by_location` lalu berisi kedua aset (`JPL 27 BOO-CLT`, `JPL 28 BOO-CLT`), bukan hanya satu.
  Verifikasi: isi `logs\asset_location_mapping.json` setelah export uji → `pdf_to_location` benar per PDF, `by_location` memuat 2 kunci, tanpa suffix.

### Z3-4 — Pastikan penulisan ganda idempoten

File: sama, `written_targets` (`:1936`, `:1950-1951`, `:1955-1956`).

- Karena 2 PDF menulis folder aset yang sama, pastikan perilaku sekarang aman: setiap PDF tetap mengekstrak **semua** baris aset di dalamnya (PDF JPL 27 → folder `JPL 27 BOO-CLT` + `JPL 28 BOO-CLT`, begitu pula PDF JPL 28), jadi tiap folder ditulis 2x dengan isi identik; file ditimpa isi sama, `date.txt` ditulis ulang, log CSV boleh punya baris ganda (informatif).
- Tidak perlu dedupe PDF. Cukup tambahkan catatan di log: `ℹ️ [Aset Ganda] <ident> ditulis ulang oleh <nama pdf>` saat folder target sudah ditulis pada PDF lain dalam batch yang sama.
  Verifikasi: export uji 2x → jumlah file di folder aset tetap 7, `py_compile` rc 0.

### Z3-5 — Rapikan data terdampak (Mei, Juni, Juli)

Backup dulu ke `%TEMP%\opencode\z3_before_<stamp>\` (salin, bukan pindah).

1. `5. MEI\03_export_foto\BTP JAK\SERAT OPTIK`: rename `OTB FO JPL 27 BOO-CLT_19-05` → `JPL 27 BOO-CLT`, `OTB FO JPL 28 BOO-CLT_19-05` → `JPL 28 BOO-CLT`.
2. `5. MEI\04_photos_edited\Tim_1\...`: rename dua folder dengan nama yang sama persis (pasangan 03↔04 wajib identik — `run_desktop_webview.py:2851-2867`, `_asset_status_summary:396-399`).
3. `6. JUNI` (`OTB FO JPL 01 BOO_25-06`, `OTB FO JPL 02 BOO_25-06`) dan `7. JULI` (`OTB FO JPL 27 BOO-CLT_25-07`, `OTB FO JPL 28 BOO-CLT_25-07`): pola sama, rename dengan aturan yang sama.
4. `logs\asset_location_mapping.json` per bulan: perbaiki kunci agar tanpa suffix dan `pdf_to_location` sesuai nama PDF (atau hapus, lalu buat ulang lewat export uji Z3-2/Z3-3).
5. Foto tidak dihapus. Dua folder aset berisi foto identik karena satu halaman foto dipakai dua baris aset — itu wajar, bukan duplikasi cacat.

Verifikasi: tidak ada folder bersuffix di 3 bulan; setiap folder berisi `0/50/100.jpg` + `date.txt`.

### Z3-6 — Regenerasi schedule & cek Step 4

- `scheduler.py:427-430` / `_apply_sched_date_suffix:318-346` menulis nama bersuffix ke `schedule.json`. Setelah rename, regenerasi schedule Mei (Juni/Juli bila dirapikan) dan pastikan `identifier` = `JPL 27 BOO-CLT` (tanpa `_19-05`).
- Cek `build_schedule_lookup` (`edit_timemark_ide1.py:1378-1402`) menemukan `(BTP JAK, SERAT OPTIK, JPL 27 BOO-CLT, 0.jpg)`.
  Verifikasi: `04_photos_edited\...\meta.json` JPL 27/28 `dateText` = `Selasa, Mei 19 2026 …` (bukan Okt 2025).

### Z3-7 — Merge uji (tanpa menimpa)

- Merge `PERAWATAN SERAT OPTIK JPL 27 CLT-BOO 19-05-2026.pdf` dan `... JPL 28 ...` dengan `--photos 04_photos_edited` ke `%TEMP%`; periksa halaman 3: 3 foto bertanggal 19 Mei 2026, `Jumlah Core` sesuai, dan PDF JPL 27 memakai folder JPL 27 (bukan JPL 28) sebagai bukti Z3-3.
- `merge_pdf_foto.py:650-693` sudah toleran nama bersuffix (strip + fallback kemiripan), jadi rename tidak memutus merge.
- Menimpa PDF asli di `SIAP DI OCR` hanya setelah User setuju (backup ke `%TEMP%\opencode\pdf_backup_z3_<stamp>\`).

### Z3-8 — Catat isu terbuka (tidak dieksekusi)

- `date.txt` JPL 01/02/26N di `5. MEI` masih `Senin, Okt 27 2025` / `Minggu, Okt 19 2025` → tanggal halaman foto salah; butuh `schedule.json` Mei yang cocok (kelas bug identifier Bagian Z).
- Regex penghapus suffix tidak seragam: `run_desktop_webview.py` 6 tempat hanya `_\d{2}-\d{2}$` (tidak menangani `-YYYY`/`_partN`), `fast_update_timemark.py:65-66` juga.
- `fast_update_timemark.py:291-292` menamai folder tujuan dari identifier schedule; bila schedule masih bersuffix, folder bersuffix bisa lahir kembali (tertutup oleh Z3-6).

## 4. Pembagian Tugas Subagent

| Subagent | Tugas | Output |
|---|---|---|
| builder A | Z3-1 (`dates` + `_resolve_dated_identifier`) | diff + self-check fungsi |
| builder B | Z3-2 + Z3-4 (naming identifier, log aset ganda) — setelah A, file sama | diff |
| builder C | Z3-3 (`record_asset_location_mapping` per nama PDF) — setelah B | diff + isi mapping uji |
| builder D | Z3-5 rename 03+04 di 3 bulan + backup `%TEMP%` (data, bukan repo) | daftar rename + verifikasi isi folder |
| builder E | Z3-6 regenerasi schedule + cek `meta.json` Step 4 | tabel `dateText` |
| reviewer | Z3-7 merge uji + review diff Z3-1..Z3-4 (WESEL tetap bersuffix, 3 bulan lain tak berubah) | laporan |

Aturan: `export_pdf_foto.py` disentuh berurutan (A → B → C), tidak paralel.

## 5. Mitigasi Risiko

| Risiko | Mitigasi |
|---|---|
| Aset sama benar-benar dikerjakan 2x sebulan → suffix hilang | Z3-1 memakai himpunan tanggal; 2 tanggal tetap bersuffix; WESEL tidak diubah |
| Duplikat PDF sengaja → jangan sampai terbuang | Tidak ada dedupe di rencana; hanya Z3-1 yang berubah soal penamaan |
| Penulisan ganda merusak foto | Z3-4 memverifikasi isi folder tetap 7 file, isi identik |
| Nama folder berubah → Step 4/merge/gallery gagal temukan | 03 dan 04 di-rename identik; Z3-6 + Z3-7 membuktikan lookup; merge toleran suffix |
| Mapping salah → foto aset tertukar saat merge | Z3-3 memperbaiki sumber nama lokasi; Z3-7 membuktikannya per PDF |
| Menimpa PDF asli | hanya setelah persetujuan + backup `%TEMP%` |

## 6. Larangan (tetap)

`build_and_deploy.bat`, `build_release.py`, `pyinstaller`, `git commit/add/push` tanpa perintah, `.bak-*` di repo, menulis ke `Server\tes\`, dependency/endpoint baru, ganti port `58253`, menghapus/men-dedupe PDF sumber.
