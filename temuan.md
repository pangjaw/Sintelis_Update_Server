# Temuan — Eksekusi PLAN PaddleOCR GPU (ONNX CUDA) & Step 4 Dua Fase

Tanggal: 2026-12-02
Cakupan: Task 1–5 (`PLAN.md` versi PaddleOCR GPU + eksekusi 2 fase)
Status akhir: 5/5 Task `[x]`, `py_compile` rc 0, uji scratch 10/10 PASS

---

## A. Temuan Kritis (mengubah desain)

### A1. `paddleocr.check_gpu()` membatalkan `use_gpu=True` secara diam-diam
- **Gejala:** `PaddleOCR(use_onnx=True, use_gpu=True, ...)` sukses tanpa error, tetapi sesi ORT internal memakai `['CPUExecutionProvider']` dan justru **lebih lambat** dari CPU MKLDNN (300px: 419 ms vs 254 ms; 3048px: 1108 ms vs 756 ms).
- **Akar:** `paddleocr/tools/infer/utility.py:check_gpu()` berisi
  `if use_gpu and (not paddle.is_compiled_with_cuda() or paddle.device.get_device() == "cpu"): use_gpu = False`.
  Paddle yang terpasang (`paddlepaddle 2.6.2`) **CPU-only**, jadi bendera GPU selalu dimatikan — padahal jalur ONNX tidak memakai paddle untuk inferensi sama sekali, hanya `onnxruntime`.
- **Perbaikan:** patch lokal di `paddle_worker.get_ocr()`:
  `_pocr.check_gpu = lambda use_gpu: use_gpu` (idempoten via `_sintelis_gpu_patch`), lalu verifikasi nyata lewat `_session_on_cuda()` yang membaca `predictor.session.get_providers()`.
- **Hasil:** 300×300 **66 ms**, 3048×3048 **188 ms**, median 8 sampel **117 ms** (≈4× lebih cepat). Akurasi box identik.
- **Risiko sisa:** patch menyentuh simbol library pihak ketiga. Bila `paddleocr` di-upgrade, `check_gpu` bisa berpindah modul → `_session_on_cuda()` akan melaporkan `cuda_unverified` dan tetap jalan (tidak crash).

### A2. `paddle2onnx 2.1.0` tidak kompatibel dengan `paddlepaddle 2.6.2`
- **Gejala:** `import paddle2onnx` → `ValueError: The paddlepaddle version should not be less than 3.0.0.dev20250426`.
- **Perbaikan:** pin `paddle2onnx==1.3.1`. Alternatif (upgrade paddle ke 3.x) **ditolak** karena berisiko merusak alur PaddleOCR 2.9.1 yang terbukti benar.
- **Catatan API:** di 1.3.1, `paddle2onnx.convert` adalah **modul**, bukan fungsi → `TypeError: 'module' object is not callable`. Fungsi yang benar: `paddle2onnx.convert.export(model_filename, params_filename, save_file=None, opset_version=...)`.

### A3. `cv2` tidak diimpor di level modul
- **Gejala:** `NameError`/`AttributeError` pada `cv2.imdecode` saat Fase 1 ditulis.
- **Akar:** `edit_timemark_ide1.py` hanya melakukan `import cv2` **di dalam** fungsi (baris 1008, 1069), bukan global.
- **Perbaikan:** `import cv2 as _cv2` lokal di dalam `_phase1()`.

### A4. Indentasi `box, stage = initial_box, initial_stage` salah level
- **Gejala:** endpoint `/process_image` mengembalikan HTTP 500 `cannot access local variable 'stage' where it is not associated with a value`.
- **Akar:** setelah cabang `precomputed_box` ditambahkan, baris penugasan `box/stage` masih berada **di dalam** blok `if True:` milik jalur OCR, sehingga jalur precomputed tidak pernah menetapkannya.
- **Perbaikan:** turunkan indentasi ke level `else:` (setelah kedua cabang). Sudah terverifikasi: `stage=stage_paddle_ocr` dan `meta.json` benar.

### A5. `pipeline_runner.prog_re` tidak mengenali label baru
- **Gejala:** progress bar UI akan berhenti bergerak selama Fase 1 (`[OCR i/N]`) dan Fase 2 (`[LaMa i/N]`).
- **Akar:** regex lama hanya `\[PROGRESS\] i/N` dan `\[i/N\]`.
- **Perbaikan:** `\[(?:[A-Za-z]+ )?(\d+)\s*/\s*(\d+)\]` — label opsional, format lama tetap cocok.

---

## B. Temuan Operasional

### B1. Daemon `58253` menyimpan kode lama di memori
- Setiap perubahan `edit_timemark_ide1.py` / `paddle_worker.py` **wajib** diikuti restart daemon. Tanpa restart, perbaikan A4 tidak terlihat dan error 500 terus berulang meski `py_compile` sudah bersih.
- Sudah dicatat di Changelog. Daemon saat ini **dimatikan** (sesuai instruksi User).

### B2. Cold start GPU ONNX mahal di GTX 1050
- Init GPU ONNX **8–9 detik** (kompilasi kernel CUDA + load DLL `nvidia-*`) vs CPU MKLDNN ~1 detik.
- Konsekuensi: warm-up daemon jadi lebih lama (total warm-up LaMa + OCR ≈ 15,7 detik). Untuk sekali-jalan CLI tanpa daemon, biaya init bisa menelan keuntungan.
- Mitigasi yang sudah ada: daemon warm + `precomputed_box` (Fase 2 tidak memuat OCR lagi).

### B3. ORT memindahkan sebagian node ke CPU
- Log: `Some nodes were not assigned to the preferred execution providers... ORT explicitly assigns shape related ops to CPU`.
- Ini normal (operasi shape/dimensi tidak punya implementasi CUDA), bukan kegagalan; performa tetap 4× lebih baik.

### B4. `paddle`/`paddleocr` tetap butuh env protobuf
- `PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python` harus ada sebelum import paddle (protobuf 7.36.2 terlalu baru untuk proto Paddle 2.6.2). Sudah di-set di baris 2 `paddle_worker.py`; skrip uji lain wajib meniru.

### B5. Hasil `date_not_found` pada `0.jpg` bukan bug
- `ZP 101A BTT-MSG\0.jpg` memang tanpa tanggal tercetak. Diverifikasi GPU dan CPU memberi hasil sama (`None`). Jangan "diperbaiki" dengan melonggarkan threshold — akan menurunkan presisi.

---

## C. Temuan pada Harness Uji (bukan bug produksi)

### C1. Output bertumpuk saat uji tanpa `--schedule`
- Uji pertama melaporkan "10 file untuk 6 foto" lalu gagal pada asersi jumlah, karena dua folder aset (`ZP 101A BTT-MSG`, `ZP 101A MSG-CCR`) punya nama foto identik (`0/50/100.jpg`) dan tanpa `--schedule` output dipetakan ke `out/Tim_1/<nama>.jpg`.
- **Ini perilaku lama yang benar** (dengan `schedule.json` nyata, folder aset dipisah). Harness diperbaiki menghitung nama unik, bukan jumlah file mentah.

### C2. Benchmark awal salah menyimpulkan "GPU lebih lambat"
- Benchmark pertama (3 iterasi, tanpa inspeksi provider) menyimpulkan GPU kalah. Penyebab sebenarnya A1. **Pelajaran:** selalu verifikasi `get_providers()` sebelum menyimpulkan performa backend.

---

## D. Batasan & Catatan Rilis

1. **Rerun data asli belum dilakukan.** Step 4 pada `IMO\2026\6. JUNI` dijalankan User, sesuai permintaan. Semua uji memakai salinan di `%TEMP%` dan data baca-saja `7. JULI`.
2. **VRAM 3 GB:** OCR ONNX + LaMa tidak terbukti OOM pada uji 6 foto, tetapi arsitektur 2 fase (OCR semua → LaMa semua) memang dirancang agar keduanya tidak aktif bersamaan. Beban puncak nyata pada batch besar belum diukur.
3. **Mode `--erase-behind-box`** tidak melewati daemon (diproses lokal), jadi tidak memanfaatkan Fase 1. Tidak diubah pada plan ini.
4. **`--skip-edited`** tetap kompatibel: job yang dilewati tidak masuk `pending_jobs`, sehingga tidak ikut Fase 1/2.
5. **Model ONNX** disimpan di `%LOCALAPPDATA%\Sintelis\models\ocr\` (SSD C:). Bila file dihapus, `paddle_worker` otomatis fallback ke CPU MKLDNN tanpa error — hanya kehilangan kecepatan.
6. **Belum di-commit.** Perubahan menunggu perintah User; `git status` masih memuat file tak terkait dari sesi sebelumnya (`logs/*`, `temuan.md`, `version.json`, dll.) yang tidak boleh ikut ter-commit.
