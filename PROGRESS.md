# PROGRESS

Sumber rencana: [PLAN.md](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/PLAN.md)

Status: **SELESAI (Tahap B + C) — 2026-12-04**

- [x] **Task 1:** Tambah deteksi periode sumber (`/api/timemark/detect-excel-period`), tolak mismatch `0` jadwal (`ValueError`/HTTP 400), & fallback output ke Folder Root Bulan di `export_tablo_excel.py` + `run_desktop_webview.py`.
  - Verifikasi: `py -3.11 -m py_compile` pada 3 file **rc 0**.
  - Bukti: `summarize_schedule_periods()` + `validate_schedule_period()`; `_resolve_month_root_dir()` naik ke `IMO\2026\6. JUNI`; endpoint detect teruji pada folder nyata (`6. JUNI` → JUNI 2026 1027/1027, `8. AGUSTUS` → AGUSTUS 2026 443/443, `7. JULI` → JULI 2025 1555/1556, sumber kosong → HTTP 400).
- [x] **Task 2:** Auto-isi Tahun & Bulan saat sumber dipilih, tampilkan info periode terdeteksi/penolakan, & update info simpan Folder Root Bulan di `ExcelExportPanel.jsx`.
  - Verifikasi: `npm run build` **rc 0**; `oxlint -D no-undef` tidak menemukan pelanggaran baru (semua temuan `fetch/alert/setTimeout` adalah global browser yang sudah ada sebelumnya & tidak terdefinisi di config oxlint, bukan regresi).
- [x] **Task 3:** Hapus *early-return* baris `253` di `export_dinasan_excel.py` (matriks `P`/`L` + tolak mismatch), uji dry-run ke `%TEMP%`, & tutup dokumentasi Vault (`Tahap C`).
  - Verifikasi: `verify_export_period.py` **11/11 PASS** (mismatch 2025 ditolak pada Tablo & Dinasan; output Tablo JUNI 2026 valid; matriks dinasan P=37, L=206, formula COUNTIF L/P ada; resolver folder bulan & fallback tahun benar).

## Hasil Ukur Nyata

| Uji | Hasil |
|---|---|
| Tablo `2025-06` untuk data `2026-06` | **ditolak** — `Periode JUNI 2025 tidak cocok ... Gunakan JUNI 2026.` |
| Dinasan `2025-06` untuk data `2026-06` | **ditolak** (HTTP 400 di endpoint) |
| Tablo `2026-06` | `TABLO JUNI 2026.xlsx` terbentuk |
| Matriks Dinasan | `P`=37, `L`=206 (bukan sel kosong), formula `=COUNTIF(...,"L")` & `"P"` utuh |
| `_resolve_month_root_dir()` | `IMO\2026\6. JUNI` ✓ ; fallback `IMO\2026` ✓ ; path asing → `None` ✓ |
| Endpoint detect (folder nyata) | JUNI 2026 / AGUSTUS 2026 / JULI 2025 terbaca benar |
| Output default (outputDir kosong) | ke **Folder Root Bulan** sumber; berkas `temp_*` tetap di `logs/` |

## Catatan
- `_build_simple_dinasan_workbook` tetap utuh & bisa dipakai via `simple=True` (Zero Regression).
- Endpoint `export-tablo`/`export-dinasan` kini menangkap `ValueError` → HTTP **400** dengan pesan periode tersedia.
