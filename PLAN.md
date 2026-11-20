# PLAN — Bagian V: Semua aktivitas menu Timemark & Berkas wajib tampil di log

**Tanggal:** 2026-11-20 | **Status:** Menunggu konfirmasi User untuk eksekusi (Tahap B)
**Kasus:** Step 4 tampak "stuck di Reset folder" (UI diam, progress 0%) padahal proses jalan. UI harus selalu memberi tanda aktivitas.

## Gejala

Console Step 4 hanya menampilkan 6 baris, lalu diam puluhan menit dengan progress `0%`:
```
[23:25:37] Memulai Step 4: Edit Watermark Timemark Foto (LaMa AI)
[23:25:40] [INFO] Reset 52 folder aset lama di 04_photos_edited (lintas Tim) sebelum rerun Step 4.
(… diam 27 menit …)
```

## Akar Masalah & Bukti

1. **`_collect_folder_consensus` (`edit_timemark_ide1.py:2169`) tidak mencetak apa pun.** Dipanggil di `:2293` sebelum loop foto, dan meng-OCR **semua** foto di folder sumber.
   - Terukur: satu spawn `paddle_worker.py` = **10,8 s** (`ok:false, date_not_found`, exit 0).
   - 153 foto × 10,8 s ≈ **27 menit** tanpa satu baris log.
2. **Daemon `58253` mati** (`connection refused`), jadi jalur cepat 0,14 s/foto tidak dipakai dan setiap foto membayar 10,8 s.
   - `run_desktop_webview.py:126-132` men-spawn daemon dengan `stdout=DEVNULL, stderr=DEVNULL` → penyebab mati tidak pernah tercatat.
3. **Progress % hanya naik dari penanda `[PROGRESS] x/y` atau `[x/y]`** (`pipeline_runner.py:92`). Fase tanpa penanda = progress beku di angka awal (`:89`).
4. Beberapa script step belum punya penanda progres sama sekali: `export_pdf_foto.py` (0), `scheduler.py` (0), `merge_pdf_foto.py` (0), `edit_timemark_ide1.py` (0).
5. Reset folder hanya mencetak **total** setelah selesai (`:2286`); selama `shutil.rmtree` 52 folder berjalan, UI diam.

Kesimpulan: satu-satunya jaminan "UI tidak pernah diam" harus dibuat di `run_cmd`, bukan bergantung pada disiplin tiap script.

## Daftar Task Berurutan

### V1 — Consensus pakai label + progres per foto
File: `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py`, `_collect_folder_consensus` **baris 2169–2194** dan pemanggilanya di **:2293**.
- Baca `y1` dari label saudara `0.txt` / `50.txt` / `100.txt` di folder foto **lebih dulu**; OCR hanya untuk foto yang labelnya tidak ada.
- Print `[PROGRESS] i/total` per foto (maks 1 baris/10 foto agar tidak spam) + `[Consensus] <aset>: gy1=<n> dari <label|ocr> (<n> foto)` per folder + total waktu di akhir.
- Verifikasi: `python -m py_compile` rc 0; jalankan di salinan `%TEMP%`, fase consensus 153 foto harus **< 5 s** (labels lengkap) dan console menampilkan progres.

### V2 — Reset folder dengan progres
File: sama, **baris 2265–2286**.
- Print saat mulai (`[Reset] Menghapus <n> folder aset lama…`) dan `[PROGRESS] i/n` per folder yang benar-benar dihapus, plus ringkasan di akhir (tetap seperti sekarang).
- Verifikasi: py_compile rc 0 + uji pada salinan `%TEMP%` (folder asli `tes\` tidak disentuh).

### V3 — Heartbeat anti-diam di semua step (jaminan utama)
File: `01_scripts_pendukung/web-app/timemark_engine/pipeline_runner.py`, `run_cmd` **baris 80–180**.
- Thread pengawas: kalau tidak ada baris stdout selama **20 s**, `add_log("info", f"⏳ {step_name} masih berjalan… {elapsed}s")` lalu ulangi tiap **15 s**; reset timer setiap ada output baru; matikan saat proses selesai.
- Tidak mengubah `progress` (jangan memalsukan persen).
- Verifikasi: py_compile rc 0 + uji dengan perintah tidur `python -c "import time; time.sleep(70)"` → minimal 3 baris heartbeat muncul di `/api/timemark/status`.

### V4 — Penanda progres di 3 script yang belum punya
File & titik:
- `export_pdf_foto.py` — `[PROGRESS] i/total` per PDF yang diekstrak.
- `scheduler.py` — `[PROGRESS] i/total` per unit/aset yang dijadwalkan.
- `merge_pdf_foto.py` — `[PROGRESS] i/total` per PDF hasil gabungan.
- Verifikasi: py_compile rc 0 tiap file; progress bar naik bertahap (bukan 0% → 100%).

### V5 — Log daemon ke file (penyebab kematian tidak hilang)
File: `01_scripts_pendukung/web-app/run_desktop_webview.py`, **baris 126–132**.
- Ganti `stdout=DEVNULL, stderr=DEVNULL` → buka `logs/resident_daemon.log` (`a`, line-buffered) sebagai stdout & stderr.
- Tambah `add_log` saat spawn sukses dan saat `/health` sudah/tidak aktif.
- Verifikasi: hapus/lupakan daemon, jalankan UI, `logs/resident_daemon.log` terisi traceback saat crash.

### V6 — Dokumentasi & penutup
- `03_vault_docs/Changelog_dan_Bugfix.md`: entri Bagian V (penyebab + solusi + bukti waktu).
- `03_vault_docs/Dashboard.md`: perbarui status modul Timemark.
- Laporan akhir: `git status --short` + `git diff --stat`.

## Mitigasi Risiko
1. V1 hanya mengubah **sumber nilai** consensus (label dulu, OCR cadangan). Perilaku deteksi tanggal per foto tidak berubah; bila label tidak ada, OCR tetap jalan seperti sekarang.
2. V3 tidak memalsukan progress dan tidak menyentuh logika step; hanya menambah baris info.
3. Volume log dibatasi: maksimal 1 baris per 10 foto (V1/V2/V4) dan 1 baris tiap 15 s saat diam (V3) — tidak membanjiri panel.
4. DILARANG: build biner, commit, `.bak-*`, menimpa folder `tes\`. Uji hanya di `%TEMP%`.
5. Tidak perlu build frontend: tidak ada perubahan JSX (panel log & progress sudah membaca `/api/timemark/status`).
6. Setelah patch: User restart daemon `58253` + `run_dev`, lalu jalankan ulang Step 4 dari UI.

## Status Rencana Lain
Bagian U (ROI persegi + feather di `lama_inpaint`) **sudah dieksekusi dan hasilnya bersih** (verifikasi visual User). Bagian D (diffuse fill) inert — tidak diubah lagi. Bagian M+N, O, T selesai & ter-commit.
