# RESUME.md — Titik Pulih Sesi (19/11/2026)

> Dibaca pertama kali setelah `/new` atau compact. Berisi konteks yang **tidak** tersimpan di PLAN.md.
> Status: **belum ada perubahan kode untuk plan ini.** Repo hanya berisi perbaikan Bug 1 (sudah selesai).

---

## 1. Posisi sekarang

| Item | Status |
| :-- | :-- |
| Bug 1 (mask LaMa) | **SELESAI di kode** — `edit_timemark_ide1.py` + `paddle_worker.py` dimodifikasi, `py_compile` lulus, assert guard ada |
| Bug 1 runtime (Task 6-7) | **BELUM** — hapus `.clean.jpg` + rerun, menunggu perintah User |
| Bug 2 (routing BTP) | **DIBATALKAN** atas permintaan User. Folder sumber sudah di-rename manual `BTD BD` → `BTP BD` |
| Bug 3 (suffix `_DD-MM`) | **DIBATALKAN** atas permintaan User |
| Step 4 GPU | **PLAN BARU** — lihat `PLAN.md`, belum dieksekusi |
| Timpa PDF tanpa backup | **PLAN BARU** — belum dieksekusi |

**Repo `PLAN.md` dan `PROGRESS.md` masih versi LAMA** (13 task, 3 bug) — belum disalin dari folder rencana. Backup versi agy ada di `PLAN.md.bak-2026-11-18` / `PROGRESS.md.bak-2026-11-18`.

---

## 2. Temuan kunci yang wajib diingat

### Kenapa Step 4 di CPU

- Aplikasi dev berjalan di `C:\Python314\python.exe` (tanpa CUDA). Modus exe juga 3.14 (embedded).
- `pipeline_runner.py:183-187` `_make_engine_cmd` memakai `sys.executable` — **tidak ada pemilihan Python GPU**.
- Pemilihan GPU ada di `run_desktop_webview.py:75-91` (`make_script_cmd` + `_find_gpu_python`), hanya untuk edit 1 foto / batch galeri.
- Kode Step 4 **identik** dengan `Y:\` (beda hanya 3 baris nama detektor). Jadi "dulu terasa GPU" bukan karena kode, tapi karena interpreter aplikasi dulu punya CUDA.

### Kenapa edit 1 foto sudah GPU tapi Step 4 tidak

`edit_timemark_ide1.py:2089` mengimpor `export_pdf_foto` hanya `if not args.single_out and args.input.is_dir()`. Edit 1 foto pakai `--single-out` → tidak butuh `pdfplumber` → bisa jalan di Python311. Step 4 batch butuh → `export_pdf_foto.py:17-21` `sys.exit(1)`.

### Environment PC ini

```
py -0p
  -V:3.14 *   C:\Python314\python.exe            dipakai aplikasi (dev), TANPA CUDA
  -V:3.12     ...\Python312\python.exe            kosong
  -V:3.11     ...\Python311\python.exe            OCR + GPU
```

Python311 sudah punya: `onnxruntime-gpu 1.18.0` (CUDA terverifikasi jalan), `paddleocr 2.9.1`, `paddlepaddle 2.6.2`, `numpy 1.26.4`, `opencv 4.11.0`, `pypdfium2 5.15.2`, `openpyxl`, `Pillow`, `pytesseract`, `requests`, `shapely`, `docx`, `matplotlib`.

**Kurang 4 paket:** `pdfplumber`, `pypdf`, `pymupdf`, `pyzbar`.

### Benchmark Step 4 (3 foto 300×300)

```
CPU (314): 7,43s import + 25,97s load = 33,4s, lalu 4,72s/foto  -> 3 foto 40,5s
GPU (311): 2,55s import + 15,36s load = 17,9s, inf#1 16,84s, lalu 0,73s/foto
Titik impas: n ≈ 2,2 foto
400 foto: CPU ~32 menit, GPU ~5,5 menit
```

### Versi library berbeda antar interpreter (RISIKO)

```
Paket        314        311
numpy        2.3.5      1.26.4
opencv       5.0.0.93   4.11.0
pypdfium2    5.11.0     5.15.2
pdfplumber   0.11.10    0.11.10 (akan dipasang, dikunci)
pymupdf      1.27.2.3   1.27.2.3 (akan dipasang, dikunci)
```

Pindah interpreter = pindah versi cv2 dan pypdfium2. **Karena itu Task 1b (pra-uji paritas) wajib lulus sebelum Task 2.**

### Jangan upgrade numpy ke 2.x di 311

`paddlepaddle 2.6.2` menolak numpy ≥ 2 → PaddleOCR mati.

### Aplikasi TIDAK dipindah ke 311

`run_desktop_webview.py` butuh `webview` (pywebview), `pdf2image`, `pythonnet` — tidak ada di 311. Biarkan app di 314, script engine di 311.

---

## 3. File yang sudah dimodifikasi (Bug 1, jangan di-revert)

- `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`
  - Helper baru `_standard_date_box(w,h)` dan `_box_exceeds_guard(b,w,h)` (~L55-72)
  - Prioritas `full_watermark_box` dihapus; `old_box` = `box` → OCR → fallback standar (L1907-1925)
  - Guard `[LaMa Guard] box rejected` sebelum `lama_inpaint`
  - `p_full` tidak dipakai lagi di jalur itu
- `01_scripts_pendukung/web-app/timemark_engine/paddle_worker.py`
  - Komentar `ponytail:` di blok `full_box` (belum boleh dipakai sebagai area hapus)
- `03_vault_docs/Changelog_dan_Bugfix.md` — entri 2026-11-18 (ditulis, status untracked)

Working tree juga memuat perubahan lama yang **bukan** dari sesi ini (`run_desktop_webview.py`, `export_pdf_foto.py`, jsx, dll). Jangan commit sembarangan.

---

## 4. Langkah berikutnya (urutan tegas)

1. **User:** jalankan install 4 paket ke Python311
   ```
   & "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m pip install pdfplumber==0.11.10 pypdf==6.14.2 pymupdf==1.27.2.3 pyzbar==0.1.9
   ```
   Verifikasi: impor semua + `numpy` harus tetap `1.26.4`.

2. **Task 1b:** pra-uji paritas tanpa ubah kode (jalankan Step 4 dengan 311 vs 314 pada 3 foto sama, bandingkan `yPos`/`xPos` + hash).

3. **Task 2:** ubah `_make_engine_cmd` (`pipeline_runner.py` L183-187) + rollback `SINTELIS_ENGINE_PY`.

4. **Task 3:** hapus `backups/` pada mode timpa.

5. **Task 4-7:** restart daemon, cek efek samping, hapus clean base, rerun + merge + cek visual.

---

## 5. Aturan yang tetap berlaku

- Mode Rencana: tulis hanya di `C:\Users\dikarm\.opencode\plan`.
- AI **tidak** menjalankan build biner (`build_and_deploy.bat`, `pyinstaller`). Frontend `npm run build` boleh.
- AI **tidak** menghapus file tanpa izin eksplisit (Task 6 menghapus `.clean.jpg`).
- **Jangan** copy `paddle_worker.py` dari `Y:\` utuh — threshold absolut Y gagal di foto 3048×3048; perbaikan proporsional 17/11 wajib dipertahankan.
- Daemon 58253 mengimpor modul sekali saat start → wajib restart setelah ubah kode engine.
- `Y:\Server\Sintelis_Update_Server` hanya untuk dibaca.

---

## 6. Sisa pekerjaan yang tidak masuk plan

- Warning `zbar_decoder/databar.c:1250` — noise `pyzbar` saat Step 5, tidak merusak. Dibiarkan atas permintaan User.
- 402 "Gagal Merge" di log 18/11 — karena User memproses subset file, wajar. Dibiarkan.
- Folder sisa `Tim_*\BTP JAK\BTD BD\` di April — masuk Task 6.
- `assert date_font_size(...)` di level modul `edit_timemark_ide1.py:62` — pra-ada, tidak berbahaya, bisa dibersihkan kapan-kapan.
- Sampah uji `%TEMP%\lama_bench` (±600 KB) — boleh dihapus.
