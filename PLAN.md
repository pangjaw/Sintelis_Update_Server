# PLAN — Auto-Deteksi Periode Ekspor Excel, Penolakan Mismatch, Default Root Bulan, & Matriks Dinasan (P/L)

## Goal
Menindaklanjuti [`ganti-nama-app/handover.md`](file:///D:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/ganti-nama-app/handover.md) serta konfirmasi keputusan User (2026-12-04):
1. **Auto-deteksi Bulan & Tahun dari sumber** (`schedule.json` / file PDF) agar dropdown Tahun & Bulan UI terisi otomatis saat sumber dipilih, **plus tolak keras (HTTP 400)** jika saat ekspor `0` jadwal cocok padahal sumber berisi jadwal periode lain (mencegah Tablo terisi `"P"` seluruh bulan).
   - *Catatan verifikasi User:* Hasil ekspor ulang `TABLO JUNI 2026.xlsx` dengan tahun yang benar (`2026`) terbukti sudah akurat — mesin hitung Tablo normal, akar insiden adalah salah pilih tahun `2025` tanpa proteksi UI/backend.
2. **Simpan Default di Folder Root Bulan:** Jika *Folder Simpan Output Excel* dikosongkan, simpan file hasil ke **Folder Root Bulan** sumber (mis. `IMO\2026\6. JUNI`), menggantikan fallback `logs/`.
3. **Pulihkan Matriks Dinasan Harian (`P` / `L`)** di [`export_dinasan_excel.py`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/export_dinasan_excel.py#L252-L253): hadir di ceklis = `"P"`, tidak ada di ceklis = `"L"` (tidak menebak `S`/`M`/`CT` otomatis).

---

## Akar Masalah & Bukti di `Sintelis_Update_Server`
1. **Tanpa Auto-Deteksi & Tanpa Penolakan Mismatch (`ExcelExportPanel.jsx:136-143`, `export_tablo_excel.py:286-298, 383, 523-536`):**
   - UI selalu mengirim `exportYear` & `exportMonth` tanpa membaca periode file sumber terlebih dahulu.
   - Saat `(year, month)` keliru (`2025-06` vs `2026-06`), `export_tablo_excel.py:383, 444` menghasilkan `0` jadwal cocok lalu mengisi `"P"` sebulan penuh (`L523-536`) tanpa error.
2. **Default Output ke `logs/` (`run_desktop_webview.py:6888, 6981`):**
   - Saat `outputDir` kosong, backend jatuh ke `BASE_DIR/logs` alih-alih folder root bulan sumber.
3. **Early-Return & Sel Kosong di `export_dinasan_excel.py:252-253, 606`:**
   - [`build_dinasan_workbook()`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/export_dinasan_excel.py#L252-L253) langsung memanggil `_build_simple_dinasan_workbook(...)`, memotong matriks harian `L254–780`. Pada matriks tersebut (`L606`), personil non-ceklis juga masih ditulis `None` alih-alih `"L"`.

---

## Daftar Task Berurutan

1. **Task 1 — Auto-Deteksi Periode, Validasi Tolak Mismatch, & Resolver Root Bulan (`export_tablo_excel.py`, `run_desktop_webview.py`)**
   - Target: [`export_tablo_excel.py:282-304, 377-399`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/export_tablo_excel.py#L282-L304) dan [`run_desktop_webview.py:6875-7048`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/run_desktop_webview.py#L6875-L7048)
   - Perubahan:
     - Di `export_tablo_excel.py`: tambah helper ringkasan periode jadwal (periode dominan + daftar `(year, month)` yang ada). Jika `year` & `month` diberikan tetapi `0` item cocok padahal `len(schedules) > 0`, **tolak** dengan `ValueError` informatif berisi periode asli di sumber.
     - Di `run_desktop_webview.py`: tambah helper `_resolve_month_root_dir(path_str)` (naik ke folder bulan `^\d{1,2}\.\s+(?:JANUARI|...|DESEMBER)$` atau induk sumber yang relevan) dan gunakan sebagai tujuan saat `outputDir` kosong di `_handle_timemark_export_tablo()` & `_handle_timemark_export_dinasan()`.
     - Tambah endpoint `POST /api/timemark/detect-excel-period` (baca `schedule.json` / PDF dari `folder`/`exportDir`, kembalikan `{ year, month, totalSchedules, matchedCount, periods, monthRootDir }`) dan tangkap `ValueError` mismatch sebagai HTTP `400`.
   - Verifikasi: `py -3.11 -m py_compile` pada `export_tablo_excel.py` & `run_desktop_webview.py`.

2. **Task 2 — Auto-Isi Tahun/Bulan Sumber & Info Folder Root Bulan di UI (`ExcelExportPanel.jsx`)**
   - Target: [`ExcelExportPanel.jsx:7-194, 300-410`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/src/components/timemark/ExcelExportPanel.jsx#L7-L194)
   - Perubahan:
     - Panggil `/api/timemark/detect-excel-period` secara otomatis saat `effectiveFolder` berubah / dipilih via `handlePickFolder` / `handlePickFile` atau saat komponen termuat dengan folder sumber terisi -> otomatis set `exportYear` & `exportMonth` ke periode dominan sumber + tampilkan info periode terdeteksi di panel.
     - Tampilkan pesan penolakan periode dari server secara jelas jika user tetap memaksa periode yang tidak cocok.
     - Perbarui keterangan kolom *Folder Simpan Output Excel* bahwa jika kosong otomatis disimpan di **Folder Root Bulan** sumber.
   - Verifikasi: `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` & `oxlint -D no-undef`.

3. **Task 3 — Pulihkan Matriks Dinasan (`P` / `L`) & Guard Periode (`export_dinasan_excel.py`, Vault Tahap C)**
   - Target: [`export_dinasan_excel.py:252-310, 591-615`](file:///d:/02.%20Sintelis/UPT%20Resor%20Sintelis%201.21%20Bogor/Server/Sintelis_Update_Server/01_scripts_pendukung/web-app/timemark_engine/export_dinasan_excel.py#L252-L310)
   - Perubahan:
     - Hapus *early-return* `return _build_simple_dinasan_workbook(...)` di baris `253` (pertahankan `_build_simple_dinasan_workbook` tetap utuh sebagai fungsi opsional `simple=False` untuk *Zero Regression*).
     - Di baris `605-606`, isi sel non-ceklis dengan `"L"` (sehingga di ceklis = `"P"`, tidak ada di ceklis = `"L"`, selaras dengan formula `=COUNTIF(..., "L")` & pewarnaan merah; user tetap dapat mengubah manual ke `S`/`M`/`CT` di Excel).
     - Tambah validasi tolak periode (`ValueError`) bila `len(schedules) > 0` namun `0` item cocok dengan `(year, month)`.
   - Verifikasi: `py -3.11 -m py_compile export_dinasan_excel.py` + dry-run Python ke `%TEMP%` memverifikasi: (a) penolakan `ValueError` saat mismatch (`2025` vs `2026`), (b) output Tablo valid, dan (c) output Matriks Dinasan mengisi `"P"` & `"L"` dengan formula total benar. Tutup dokumentasi Vault (`Tahap C`).

---

## Mitigasi Risiko
- **Zero Regression:** `_build_simple_dinasan_workbook` tetap dipertahankan; `outputDir` yang dipilih manual oleh user tetap diprioritaskan di atas fallback Folder Root Bulan.
- **Anti *Silent Data Drop*:** Salah pilih bulan/tahun di UI kini dicegah dua lapis: otomatis disinkronkan saat memilih sumber dan ditolak eksplisit jika masih terjadi `0` kecocokan jadwal.
