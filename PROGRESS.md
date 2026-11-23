# PROGRESS — Bagian Z3 (rencana; eksekusi oleh agent lain)

Sumber: `PLAN.md` Bagian Z3. Kode produksi **belum** diubah.
Catatan: duplikat PDF **disengaja** User (satu dokumen 2 aset, di-rename per aset) — jangan dedupe, jangan hapus.

- [x] **Z3-0** Analisa akar masalah: JPL 27 & JPL 28 dikirim sebagai 2 PDF berisi sama (MD5 `099AE0FC6C…`, 403498 B), 2 funcloc + 1 tanggal `2026-05-19`; `counts` per PDF = 2 → suffix `_19-05`; nama folder dari `asset_name`; mapping merekam lokasi salah. Pola sama Juni (01/02), Juli (27/28).

- [x] **Z3-1** Suffix ditentukan dari himpunan tanggal berbeda — `01_scripts_pendukung/web-app/timemark_engine/export_pdf_foto.py`: `_build_batch_date_info` (`:2221-2265`, tambah `dates`) + `_resolve_dated_identifier` (`:426-463`).
  Verifikasi: `python -m py_compile timemark_engine/export_pdf_foto.py`; 2 entry `ymd` sama → tanpa suffix; 2 `ymd` beda → `_19-05`; WESEL tidak berubah.

- [x] **Z3-2** Nama folder `force_per_row` = identifier aset (`:1946-1962`), fallback `asset_name` bila identifier tidak unik.
  Verifikasi: export `5. MEI` ke `%TEMP%` → `JPL 27 BOO-CLT`, `JPL 28 BOO-CLT`, `date.txt` = `19 Mei 2026`.

- [x] **Z3-3** `record_asset_location_mapping` per nama PDF (`:1729`, `:1988-1994`): `pdf_to_location` mengikuti aset di nama file; `by_location` memuat 2 kunci; tanpa suffix.
  Verifikasi: isi `logs\asset_location_mapping.json` hasil export uji.

- [x] **Z3-4** Pastikan penulisan ganda idempoten + log `ℹ️ [Aset Ganda]` (`written_targets` `:1936`, `:1950-1956`).
  Verifikasi: export 2x → folder tetap 7 file; log menampilkan baris aset ganda.

- [x] **Z3-5** Rapikan data `5. MEI`, `6. JUNI`, `7. JULI` (rename 03+04 identik, perbaiki/hapus `logs\asset_location_mapping.json`), backup ke `%TEMP%\opencode\z3_before_<stamp>\`.
  Verifikasi: tidak ada folder bersuffix di 3 bulan; `0/50/100.jpg` + `date.txt` utuh.

- [x] **Z3-6** Regenerasi schedule Mei (Juni/Juli bila dirapikan) + cek `meta.json` Step 4.
  Verifikasi: `schedule.json` `identifier` tanpa `_19-05`; `meta.json` JPL 27/28 `dateText` = `Selasa, Mei 19 2026 …`.

- [x] **Z3-7** Merge uji JPL 27 & JPL 28 ke `%TEMP%` (tanpa menimpa PDF asli); buktikan PDF JPL 27 memakai folder JPL 27.
  Verifikasi: 3 foto bertanggal 19 Mei 2026, `Jumlah Core` benar.

- [x] **Z3-8** Catat isu terbuka: `date.txt` JPL 01/02/26N Mei masih Okt 2025; regex strip suffix tidak seragam (`run_desktop_webview.py` 6 tempat, `fast_update_timemark.py:65-66`); `fast_update_timemark.py:291-292` memakai identifier schedule sebagai nama folder.
