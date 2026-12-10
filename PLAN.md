# PLAN — Ganti Tanggal Foto dengan Struktur Folder Bebas

**Kasus:** 2026-12-09 · **Revisi:** 2026-12-10 · **Status:** rencana saja, eksekusi dihentikan sesuai arahan terbaru.

## Goal

Pindai folder sumber bebas secara rekursif, simpan hasil sesuai path relatif yang sama pada tujuan terpisah. Default tujuan `04_edited_photos` di induk sumber; pengguna bisa memilih tujuan lain. Jika folder yang dipilih langsung berisi foto, hasilnya masuk langsung ke akar tujuan. Aturan jam dan Virtual Layer tetap ada, tanpa folder Tim dan tanpa kewajiban membuat jadwal pipeline. Cap fisik tetap lewat tombol **Tempel Tanggal ke JPG**.

## Akar masalah & bukti

- Screenshot v1.9.0: kartu `BTP BD / ASET / WS S23 BOP` menampilkan tiga foto `Mentah (03)` dan `0 / 3 Foto Output`; panel kanan menampilkan `Rabu, Des 09, 2026 06:00`. Path pada log cocok dengan `03_export_foto/BTP BD/WAYSTATION 3 BULANAN/WS S23 BOP`.
- `%TEMP%\sintelis_utility.log` baris 316665–316698, 9 Desember 2026: scan awal 20:23:42 masih membawa target Oktober. Dua `POST /api/timemark/batch-update-date` diterima pukul 20:23:54 dan 20:25:42, selesai 20:24:02 dan 20:25:45 dengan `rc=0, folders=1, photos=0`. Setelah masing-masing percobaan, `refresh=1` memindai tujuan **Desember** (HTTP 200). Jadi salah target Oktober pada scan awal tidak menjelaskan dua hasil `photos=0`; refresh sudah terjadi.
- `01_scripts_pendukung/web-app/run_desktop_webview.py:3088–3158,6126–6188,6251–6259`: ketika folder aset dipilih langsung, path relatif terhadap folder scan adalah `.`. Pemindai mengisi kategori generik `ASET`, membangun `cleanRel = BTP BD/ASET/WS S23 BOP`, dan mencari hasil memakai path itu. Pembuat jadwal batch juga memakai `cleanRel` dan menjalankan engine dengan `--only-scheduled`.
- `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py:1352–1365,2781–2831`: engine mengambil kategori dari path setelah `03_export_foto`, yaitu `WAYSTATION 3 BULANAN`. Kunci jadwal mencakup kategori. Uji logika repo `c0a8366` di memori memakai path sintetis: kategori jadwal `ASET` lolos `0/3`, kategori `WAYSTATION 3 BULANAN` lolos `3/3`. Filter melewati foto sebelum OCR/LaMa dan tidak menambah catatan `not in schedule`; keluar normal tetap mungkin (baris 3293–3302). Log desktop mencatat hasil batch, bukan kunci per foto.
- `01_scripts_pendukung/web-app/run_desktop_webview.py:6288–6322`: `photos` menghitung event `stage`; `rc=0` saat ini dianggap sukses meski tidak ada event. `folders=1` berarti satu entri jadwal, bukan satu folder berhasil. `POST /api/timemark/manual-edit` pukul 20:25:55 juga HTTP 200, tanpa jumlah output pada log. Ada jalur kode yang bisa memberi respons sukses meski `processed_count=0` ketika path sumber salah (baris 5106–5116,5163–5168,5253–5269).
- `01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx:840–845,1909–1924,2035–2091,2339–2342`: panel kanan memformat teks input. Kartu sumber hanya merender gambar asli. Overlay kartu baru dirender pada mode edit jika tersedia `outputUrl` atau `cleanUrl` dengan status hasil yang sesuai. Root cause batch: identitas kategori tidak konsisten. Gejala UI: kartu tetap pada foto mentah karena hasil edit tidak tersedia dalam scan.

## Usulan pekerjaan — hanya jika diminta pada sesi berikutnya

1. **Scan dan tujuan relatif khusus menu ini.** `01_scripts_pendukung/web-app/run_desktop_webview.py:3040–3339,3787–3826` dan `01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx:762–925,1301–1406`. Gunakan `relDir` terhadap sumber; lookup output tepat pada tujuan + `relDir`. Refresh pertama memakai tujuan terbaru. Uji root foto langsung, folder bersarang, nama folder bebas, dan pengecualian tujuan dari scan.
2. **Jalankan batch berdasarkan daftar file dan tanggal.** `01_scripts_pendukung/web-app/run_desktop_webview.py:6051–6348`, `01_scripts_pendukung/web-app/timemark_engine/edit_timemark_ide1.py:2636–3083` dan `timemark_resident_service.py:175–215`. Beri engine daftar foto terpilih + tanggal per file. Gunakan path itu langsung dan pertahankan OCR/LaMa serta progres. Verifikasi hasil `3/3`, nol hasil, dan tidak ada penulisan ke sumber atau `schedule.json` pipeline.
3. **Selaraskan edit manual, tempel, dan kartu.** `01_scripts_pendukung/web-app/run_desktop_webview.py:5046–5272,6353–6464`, `01_scripts_pendukung/web-app/src/components/timemark/BatchDateEditorPanel.jsx:117–147,662–689,1149–1274,1909–2091,2290–2418`. Gunakan mapping relatif yang sama dan batasi tulis/cap ke tujuan. Uji overlay dan cap terpisah, jalankan kompilasi dan build, perbarui vault Tahap C.

## Mitigasi risiko

- Gunakan log sebagai data kejadian; Tahap A hanya membaca log, kode relevan, dan menguji logika path sintetis. Tidak membuka JPG, metadata output, atau jadwal live.
- Uji dengan foto sintetis. Batasi path operasi ke sumber/tujuan masing-masing, kecualikan tujuan dari scan, dan jangan menjalankan reset folder Step 4 atau menulis sidecar ke sumber pada mode ini.
- Identitas BTP/kategori hanya untuk tampilan atau perhitungan durasi; pencocokan file selalu memakai jalur relatif lengkap.
