# PLAN — Percepatan Step 4, Skip Foto Teredit, Tata Ulang UI Folder, & Sinkronisasi Timpa PDF

## Goal
1. Memangkas durasi **Step 4** dari rata-rata **~2.5–4.2s/foto** menjadi **< 1s/foto** tanpa menurunkan akurasi `4× LANCZOS4` maupun integritas `meta.json`.
2. Menambahkan opsi **Skip Foto yang Sudah Diedit Step 4** yang muncul saat Step 4 diklik/aktif.
3. Menata ulang **UI & ukuran font menu Folder** pada *Timemark & Berkas* agar nyaman dibaca (tidak kekecilan).
4. Memperbaiki opsi **Timpa Langsung Berkas PDF di Folder Sumber** agar `FOLDER SIMPAN PDF` otomatis mengikuti `FOLDER SUMBER PDF` tanpa meminta input folder terpisah.

---

## Akar Masalah & Bukti Terukur (`Tahap A`)
1. **PaddleOCR CPU ~74% Waktu Step 4 (`paddle_worker.py`, `timemark_resident_service.py`):**
   - `MKL_NUM_THREADS=1`, `enable_mkldnn=False`, dan scan gambar penuh menelan `2.15–2.27s/foto`.
   - **Wajib dipertahankan:** `scale = 4.0 (<=400) / 2.0 (<=800) / 1.0 (>800)` + `INTER_LANCZOS4` (`paddle_worker.py:49-50`), karena `2.0× INTER_LINEAR` gagal pada `ZP 10A BTT-BOP/0.jpg`. `enable_mkldnn=True, cpu_threads=4` + ROI separuh bawah (fallback *full-image*) tetap akurat sekaligus lebih cepat (`1.18–1.45s` → `0.43–1.16s`).
2. **Eksekusi Sekuensial + Lock Kasar + Startup Race (`edit_timemark_ide1.py`, `timemark_resident_service.py`, `run_desktop_webview.py`):**
   - Loop Step 4 sekuensial tanpa keep-alive/thread pool; `_INFERENCE_LOCK` mengunci I/O disk/PIL + OCR + LaMa sekaligus; daemon bind port `58253` baru setelah `36–63s` warm-up sehingga memicu `WinError 10061` -> `_DAEMON_DISABLED = True`; `fast_update_timemark.py` & `process-single` belum optimal; Google Vision (`:1657`) kurang `import io`.
3. **I/O HDD `D:` Berulang (`sintelis_utility.log`, hardware check):**
   - Model LaMa (`lama_fp32.onnx`) & PaddleOCR sudah terbukti dimuat dari **SSD `C:`** (`NVMe ADATA`), tetapi data foto/`meta.json`/logs berada di **HDD `D:`** (`WDC WD20SPZX`). Reset penuh `shutil.rmtree`, `rglob` pra-filter, encode JPEG 2×, dan tulis ulang `meta.json` tiap foto memperberat I/O HDD.
4. **Belum Ada Opsi Skip Foto Teredit di Step 4 (`TimemarkModule.jsx:418-497`, `edit_timemark_ide1.py:2526-2553`):**
   - Ketika Step 4 dicentang, belum ada tombol toggle untuk melewati foto yang sudah sukses diedit; `edit_timemark_ide1.py` selalu menghapus seluruh subfolder di `04_photos_edited` sebelum memproses ulang.
5. **Font Menu Folder Terlalu Kecil & UI Sempit (`FolderTreePanel.jsx:17,211-292,461-615`, `TimemarkModule.jsx:410-580`):**
   - Sidebar `FolderGroupsPanel` sempit (`TREE_PX = 300`), memakai font `0.58rem–0.72rem` (`8.4–10.4px`) pada chip, header grup, tombol (`10px`), dan checklist `TAHAPAN` (`0.7rem`), sementara kolom tengah `Opsi Proses` kaku `360px` dengan deskripsi `0.7rem–0.725rem`.
6. **`FOLDER SIMPAN PDF` Tidak Mengikuti `FOLDER SUMBER PDF` Saat Timpa Langsung Dicentang (`TimemarkModule.jsx:69-74,286,327-344,648-666`):**
   - `dirOf('simpan')` tetap mengembalikan `${anchor}\05_pdf_merged` walaupun `overwriteOriginal === true`, tombol `Ganti folder…` masih aktif seolah wajib diisi, dan di mode `2 Folder` checkbox tidak memberi indikasi bahwa fitur ini eksklusif untuk `1 Folder`.

---

## Daftar Task Berurutan

### Task 1 — Percepat PaddleOCR CPU (`MKLDNN` + ROI) Tanpa Menurunkan `4× LANCZOS4` & Hilangkan Decode Ganda
- **Target:** `01_scripts_pendukung/web-app/timemark_engine/timemark_resident_service.py` (`~11–15`), `01_scripts_pendukung/web-app/timemark_engine/paddle_worker.py` (`~8–55`), `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (`~1838–1878, ~2050–2090`)
- **Langkah:** Pertahankan `4.0/2.0/1.0` + `INTER_LANCZOS4`; aktifkan `enable_mkldnn=True, cpu_threads=4` (biarkan `MKL_NUM_THREADS` bebas saat `OMP_NUM_THREADS=1`); terima `img_arr` in-memory; ROI separuh bawah (`y >= 0.45*h`) dulu lalu fallback penuh otomatis; patuhi `_DAEMON_DISABLED` sebelum `/ocr`.
- **Verifikasi:** `py -3.11 -m py_compile` ketiga file.

### Task 2 — Bind Awal Daemon, Pecah Lock CPU/GPU, Keep-Alive HTTP/1.1, & Konkurensi Step 4
- **Target:** `01_scripts_pendukung/web-app/timemark_engine/timemark_resident_service.py` (`~55–197`), `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (`~1884–1925, ~2585–2765`), `01_scripts_pendukung/web-app/timemark_engine/pipeline_runner.py` (`~462–484`)
- **Langkah:** Bind `ThreadingHTTPServer` (`HTTP/1.1`) lebih awal dengan warm-up background (`/health` status + wait event); pecah `_INFERENCE_LOCK` menjadi `_OCR_LOCK`, `_LAMA_LOCK`, `_META_LOCK` di luar I/O disk/PIL; gunakan HTTP keep-alive per thread + retry `warming_up` + `ThreadPoolExecutor(max_workers=2)` di `edit_timemark_ide1.py`; tunggu `/health` singkat sebelum Step 4 di `pipeline_runner.py`.
- **Verifikasi:** `py -3.11 -m py_compile` ketiga file.

### Task 3 — Optimasi I/O Step 4: Filter Pra-Scan, Cache `meta.json`, Single JPEG Encode, & Fix `import io`
- **Target:** `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (`~150–165, ~1496–1555, ~1655–1670, ~2300–2405, ~2523–2690`)
- **Langkah:** Skip `*.clean.jpg` di `rglob`; terapkan `_excluded` & `--tim-filter` sebelum `_reset_asset_rels`; cache `meta.json` per folder & hapus loop ganda `_find_valid_sibling_box`; di mode LaMa simpan `.clean.jpg` 1× lalu `shutil.copy2` ke `output_path`; tambah `import io` di Google Vision.
- **Verifikasi:** `py -3.11 -m py_compile "01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py"`.

### Task 4 — Optimasi Pendamping di `fast_update_timemark.py` & `run_desktop_webview.py`
- **Target:** `01_scripts_pendukung/web-app/timemark_engine/fast_update_timemark.py` (`~164–174, ~305–345`), `01_scripts_pendukung/web-app/run_desktop_webview.py` (`~47–73, ~4595–4670`)
- **Langkah:** Panggil `find_source_photo()` 1× per foto + HTTP keep-alive & circuit-breaker di `fast_update_timemark.py`; cek modul AI di `_find_gpu_python()` & `ThreadPoolExecutor(max_workers=2)` pada `process-single` di `run_desktop_webview.py`.
- **Verifikasi:** `py -3.11 -m py_compile` kedua file.

### Task 5 — Tambah Tombol & Logika "Lewati Foto yang Sudah Diedit (Skip Edited)" Saat Step 4 Diklik
- **Target:** `01_scripts_pendukung/web-app/src/components/TimemarkModule.jsx` (`~102–115, ~275–296, ~418–498`), `01_scripts_pendukung/web-app/run_desktop_webview.py` (`~3377–3399`), `01_scripts_pendukung/web-app/timemark_engine/pipeline_runner.py` (`~462–485, ~534, ~768`), `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py` (`~2470–2477, ~2525–2555, ~2675–2725`)
- **Langkah:**
  1. Di `TimemarkModule.jsx`: tambah state `skipEdited` (default `false`), tampilkan tombol/toggle **"⏭️ Lewati Foto yang Sudah Diedit (Step 4)"** tepat di blok `{selectedSteps.includes('4') && (...)}` saat Step 4 aktif, dan kirim `skipEdited` ke `/api/timemark/start`.
  2. Di backend (`run_desktop_webview.py` → `pipeline_runner.py` → flag `--skip-edited` di `edit_timemark_ide1.py`): saat `--skip-edited` aktif, **jangan** jalankan `_reset_asset_rels` (`rmtree`); periksa apakah `dst` ada, tidak ber-`.unedited`, tercatat valid di `meta.json` (`not ocrFailed`, `not needCorrection`, `stage` bukan `stage_fallback*`), serta `dateText` cocok dengan `timemark_text` (plus `.clean.jpg` ada jika mode LaMa) — jika valid, tetap isi `tim_mapping`, catat ringkasan `skipped_edited`, dan lewati OCR/LaMa.
- **Verifikasi:** `py -3.11 -m py_compile` pada backend + uji unit Task 8.

### Task 6 — Sinkronkan Otomatis `FOLDER SIMPAN PDF` ke `FOLDER SUMBER PDF` Saat "Timpa Langsung" Dicentang
- **Target:** `01_scripts_pendukung/web-app/src/components/TimemarkModule.jsx` (`~60–101, ~248–296, ~327–345, ~646–667`), `01_scripts_pendukung/web-app/src/components/FolderTreePanel.jsx` (`~539–566`), `01_scripts_pendukung/web-app/timemark_engine/pipeline_runner.py` (`~600–611, ~728–752`)
- **Langkah:**
  1. Di `TimemarkModule.jsx`: ketika `overwriteOriginal` dicentang di mode `1 Folder`, `dirOf('simpan')` dan `pathOf('simpan')` otomatis mengembalikan `groups.source` (`srcPath()`, **tanpa** `\05_pdf_merged`); chip `FOLDER SIMPAN PDF` menjadi `'timpa SUMBER'` / `'menunggu sumber'`; properti `lockedReason` dikirim ke `FolderGroupsPanel` sehingga tombol `Ganti folder…`/`✕ Kosongkan`/`Pilih folder sendiri…` pada grup `simpan` diganti keterangan *"Otomatis mengikuti FOLDER SUMBER PDF (Mode Timpa Langsung aktif)"*.
  2. Jika berada di mode `2 Folder`, tampilkan status nonaktif/catatan pada checkbox *Timpa Langsung* agar tidak membingungkan; di `handleStartPipeline`, kirim `mergedDir: isOverwriteActive ? effectiveSource : (esimpan || undefined)`.
- **Verifikasi:** Audit alur payload `handleStartPipeline` + `npm run build` di Task 8.

### Task 7 — Tata Ulang UI, Pindahkan `Folder Schedule` ke Bawah Opsi Step 4, & Perbesar Font Menu Folder
- **Target:** `01_scripts_pendukung/web-app/src/components/FolderTreePanel.jsx` (`~16–17, ~208–293, ~442–623`), `01_scripts_pendukung/web-app/src/components/TimemarkModule.jsx` (`~38–44, ~336–345, ~406–670`)
- **Langkah:**
  1. Perlebar `TREE_PX` (`300` → `345px`, `RAIL_PX = 46px`) dan naikkan skala font seluruh `FolderGroupsPanel` + `TreeBody`: header `FOLDER`/`TAHAPAN` `12.5px`, tombol `1 Folder / 2 Folder` `12.5px`, header grup (`height: 34px`) judul `12.5–13px` + pill chip `11px` + count `11.5px`, baris tree `13px` (`lineHeight: 21px`), tombol aksi `12px`, checklist `TAHAPAN` (`height: 28px`) `12.5px` + checkbox `15×15`, teks bantu `11.5px`.
  2. Keluarkan slot `FOLDER SCHEDULE` dari daftar grup sidebar kiri `FolderGroupsPanel`, lalu pindahkan kontrol **Folder Schedule (`schedule.json`)** tepat ke **bawah Opsi Step 4** di `⚙️ Opsi Proses` dengan status **default OFF**; ketika diklik (ON), memunculkan input path + tombol **`📄 Pilih Schedule…`** (dan verifikasi info jadwal).
  3. Tata ulang kolom `⚙️ Opsi Proses` di `TimemarkModule.jsx` (`flex: '0 0 clamp(350px, 27vw, 430px)'`), rapikan jarak antar blok, dan naikkan deskripsi dari `0.7–0.725rem` ke `0.8rem`.
- **Verifikasi:** `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"` & inspeksi layout UI.

### Task 8 — Verifikasi Menyeluruh (Python Test/Benchmark & Vite Frontend Build)
- **Target:** `C:\Users\dikarm\.gemini\antigravity\brain\b347ff0f-a3b2-4c97-9901-721170ffcd2d\scratch\verify_step4_speed_and_accuracy.py`
- **Langkah:** Uji `paddle_worker.detect()` ROI bawah + atas + benchmark kecepatan; uji filter/reset, concurrency `meta.json`, single JPEG encode, `--skip-edited` (lewatkan yang valid + proses ulang bila `dateText` beda / `needCorrection`), Google Vision `import io`; jalankan `py -3.11 -m py_compile` semua file Python diubah + `cmd /c "npm --prefix 01_scripts_pendukung\web-app run build"`.

---

## Mitigasi Risiko
- **Akurasi OCR Terjaga:** Skala `4× LANCZOS4` dipertahankan dan ROI separuh bawah otomatis fallback ke gambar penuh jika kandidat tanggal tidak ketemu.
- **Zero Regression `--skip-edited`:** Default tombol `OFF`; saat `ON`, hanya melewati foto yang benar-benar cocok `dateText` terbaru & bebas flag error/koreksi, sehingga perubahan jadwal atau `--no-time` tetap memproses ulang foto terkait.
- **Thread-Safety `meta.json`:** Lock per folder di daemon & client mencegah race condition saat paralel 2–3 worker.
