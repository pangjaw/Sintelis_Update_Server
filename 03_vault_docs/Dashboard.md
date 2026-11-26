# 🧭 SINTELIS UTILITY & UPDATE SERVER DASHBOARD
> **Pusat Kendali Aplikasi Desktop & Peladen Pembaruan Otomatis (Cloudflare Auto-Updater)**
> Terakhir Diperbarui: 2026-11-23 | Versi Aktif: **v1.8.7**

## Ringkasan status kerja (2026-11-17)

Sumber: `PROGRESS.md` + `git diff --stat`. Repo sesi: `D:\02. Sintelis\UPT Resor Sintelis 1.21 Bogor\Server\Sintelis_Update_Server` (`main...origin/main`).

- **2026-11-26 (Task 1-5 selesai, belum commit):** PDF multi-fungsi (`SERAT OPTIK`, `PTPP`) kini menulis identitas & folder **per aset** di `schedule.json` (bukan identitas baris pertama `OTB FO ...`); writer mempertahankan `folder`/`base_identifier`/`alt_identifiers`. `build_schedule_lookup` & indeks Galeri memiliki alias defensif `OTB FO `→nama folder (alias folder hanya bila unik, mencegah jam tertukar), sehingga `dateText` `"Senin, Jul 23..."` terisi untuk `JPL 01/02 BOO` **tanpa regenerasi jadwal**. Pesan `[MISS]` kini membedakan folder kosong. Uji read-only 4 PDF nyata + `tempfile` 5/5 lulus; `py_compile` rc 0. Backup `%TEMP%\opencode\plan_multiasset_before_20261126_020718\`.
- **2026-11-26 (Task 1-5 selesai, belum commit):** Mode 1 Folder kini mengirim `srcPath()` sebagai `targetDir` ke Galeri (bukan `...\FOTO`), sehingga Step 2/3 menemukan `schedule.json` di folder aset dan `FOLDER SCHEDULE` tidak lagi "menunggu sumber". Filter Step 3 `scheduler.py` memakai `btp` per-aset; `pipeline_runner` tidak memaksa `03_export_foto` kosong / `period_filter` kosong untuk 1 bulan. `--erase-behind-box` sekarang **non-destructive** (`baked: false`, basis bersih `.clean.jpg`, `cleanUrl` segar) — kotak tanggal tetap bisa digeser di Galeri. Indeks Galeri: alias kategori, sufiks `_DD-MM`/`_partN`, pasangan stasiun `CLT-BOO`↔`BOO-CLT`, `sourceFiles[]` multi-PDF, resolver jadwal fallback aman; `Simpan & Merge PDF` menyertakan Tim_3/4 + `--schedule`. Uji assert-based 5/5 lulus; `py_compile`/`build`/`lint` rc 0. Backup `%TEMP%\opencode\plan_gallery_erase_before_20261126_002924\`.
- **2026-11-25 (PLAN v2 lanjutan, Task 1-4 selesai):** Step 5 kini pra-filter PDF & `all_period_pdfs` menurut seleksi checkbox SEBELUM scan Tim 1/thread pool, dengan helper `_pdf_matches_selection` (fail-open untuk PDF tak terbaca) dan identitas aset `#idx`-normal; Deferred Stamping melewati aset ter-exclude sebelum menimpa foto. `photo_selection.json` dicari juga di root induk Galeri (multi-periode) via `_find_selection_file`. Tombol `Proses LaMa AI` dengan `eraseBehindBox` kini memanggil `/manual-edit` dengan koordinat User & `applyToFolder:false`, response menyertakan `meta`/`xPos`/`yPos`/`cleanUrl`; preview memakai hasil terbaru. Drag modal 60fps via `translate3d` + rAF, `backdropFilter blur(6px)` dihapus. Uji assert-based 5 kelompok lulus; `py_compile`/`build`/`lint` rc 0. Backup `%TEMP%\opencode\planstep5_before_20261125_232618\`. Belum commit.
- **2026-11-25 (PLAN v2, Task 1-4 selesai):** sibling consensus sekarang murni validasi `meta.json` 03/04 (tanpa asumsi urutan `0→100→50`, `.txt` difilter menurut status saudara); semua foto gagal OCR konsisten `ocrFailed=True`/`needCorrection=True`/`stage_fallback_skipped` + `.unedited`, tanpa `.txt`/`.clean.jpg` palsu. `_try_resident_lama` kini mengembalikan `(ok, stage)` dan daemon `stage_fallback_skipped` tidak dianggap sukses; propagasi status ke `Tim_1..4` tidak lagi menimpa `ocrFailed`; guard `ocrFailed`/`.unedited` ditambahkan di `_ensure_asset_photos_stamped` dan loop cap paksa `merge_pdf_foto`. Cache OCR ikut `mtime_ns`+ukuran. Audit UI: kontrak sudah benar, tanpa perubahan frontend. Uji assert-based 2 skrip lulus; `py_compile` + `npm run build` rc 0. Backup `%TEMP%\opencode\planv2_before_20261125_223426\`. Belum commit. Perlu restart daemon 58253 agar kode baru aktif.
- **2026-11-23 (Penyelarasan ke `E:\`, Task 1-4 selesai, Task 5 tidak dieksekusi):** sesuai keputusan User, logika Z2 di `edit_timemark_ide1.py` diganti ke mask kotak solid ala `E:\` (tanpa Otsu/glif/Telea/diffuse fallback), `paddle_worker.py` buang `full_box`, parser BTP toleran `BTD` & aset `CS`, font preview galeri dikunci clamp. `py_compile` + `npm run build` rc 0. Backup `%TEMP%\opencode\plan_before_20261123_163659\`. Task 5 batal: 374 `.clean.jpg` diaudit, 0 cacat — tidak ada file untuk dihapus. Z3 di `export_pdf_foto.py` sengaja tidak disentuh. Belum commit.
- **2026-11-23 (Bagian Z3 selesai & ter-commit `b2c99b3`, Z3-1…Z3-8):** suffix folder kini ditentukan dari **himpunan tanggal berbeda** (`_build_batch_date_info()["dates"]`), bukan jumlah PDF — PDF duplikat per aset dengan tanggal sama tidak lagi memunculkan `_DD-MM`. `force_per_row` memakai identifier aset (`JPL 27 BOO-CLT`), `asset_location_mapping.json` per aset, dan log `ℹ️ [Aset Ganda]` untuk folder yang ditulis ulang. Data 5. MEI/6. JUNI/7. JULI dirapikan (10 folder di-rename, backup `%TEMP%\opencode\z3_before_20261123_131256\`), 3 `schedule.json` dinormalisasi (backup `%TEMP%\opencode\z3_schedule_backup_20261123_131611\`) agar lookup Step 4 tidak jatuh ke `date.txt` basi. Merge uji JPL 27/28 ke `%TEMP%` sukses 2/2, halaman 3 bertanggal `19 Mei 2026`, folder tidak tertukar. `py_compile` rc 0. Belum commit; detail + isu terbuka: Changelog Bagian Z3, spek Step 1 butir 3.
- Fase 1 Task 1–10: selesai (`py_compile` / `npm run build`).
- Fase 2: Task 13 selesai (hapus 3 skrip crop + hiddenimports). Task 11 ditunda (seam rekursif over-split). Task 12 belum.
- Fase 3 badge "Gagal Ocr": Task 14–19 `[x]`. Kode di commit `380a3e8` (2026-11-17, "update sistem OCR"): `paddle_worker.py`, `edit_timemark_ide1.py`, `export_pdf_foto.py`, badge UI.
- Font tanggal pratinjau vs file: Task 1–3 `[x]`. Rasio `0.021` / `2.1cqw`. `py_compile` + `npm run build` lulus. Ukur vs screenshot belum.
- `git diff` kerja juga berisi `.obsidian/`, `AGENTS.md`, `PLAN.md`, `PROGRESS.md`, `Dashboard.md`. Bukan sisa patch OCR.
- Log lengkap: [[Changelog_dan_Bugfix]].
- **2026-11-23 (Bagian X revisi 2 selesai, X13–X17):** card `Mode Pemilihan Folder Sumber` + input path manual dihapus; toggle `1 Folder | 2 Folder` pindah jadi segmented di bawah header panel. Mode dual menambah grup kelima `FOLDER TARGET PDF`; `FOLDER FOTO`/`FOLDER SIMPAN PDF` mengikuti `TARGET` saat dual, `SUMBER` saat single (anchor). `Tahapan Pipeline` pindah ke footer panel `TAHAPAN` (counter `n/6`, baris 22 px, dot status, chevron lipat tersimpan di `sintelis.timemark.stepsCollapsed`, badge `n/6` di rail). Kolom form tinggal card `Opsi Proses` (360 px) — `overwriteOriginal` dipindah ke sini; panel melebar 280→300 px. Pohon kini menampilkan **baris akar** (nama folder bold, `⟳`, badge isi) + anak dengan ukuran file; `TreeBody`/`GroupTree` di-`memo`, callback & `groupList` distabilisasi (`useCallback`/`useMemo`) tanpa virtualisasi. Backend tidak berubah; `npm run build` hijau. Belum commit; perlu restart `run_dev` + konfirmasi visual. Spek: [[Feature_Specs_and_Rules]] bagian 23.
- **2026-11-23 (Bagian X revisi selesai, X7–X12):** model satu-pohon-satu-root diganti **4 grup folder** (`FOLDER SUMBER PDF`, `FOLDER FOTO`, `FOLDER SIMPAN PDF`, `FOLDER SCHEDULE`) dengan accordion eksklusif. `FolderTreePanel.jsx` dipecah jadi `TreeBody` + `FolderGroupsPanel` + wrapper lama; `TimemarkModule.jsx` memakai `groups`/`follow`/`selectedPaths` (persist `sintelis.timemark.groups`, migrasi sekali dari `dirs`). `FOTO`/`SIMPAN` default `ikut SUMBER`; footer `Ganti folder…` (disabled saat running) + `✕ Kosongkan` + `↺ Ikut SUMBER`; klik node = pilih folder kerja (bukan ganti root); klik `.json`/`.xlsx` di grup schedule mengisi jadwal eksternal. Chip `tidak ditemukan` untuk path hilang; grup tak relevan redup `opacity .55`. `npm run build` hijau 4×; backend tidak berubah. Belum commit; perlu konfirmasi visual UI. Spek: [[Feature_Specs_and_Rules]] bagian 23.
- **2026-11-22 (Bagian X selesai, X1–X6):** navigasi 5 modul pindah dari sidebar vertikal ke 5 pill teks+ikon di `BentoHeader` (`Sidebar.jsx` dihapus via `git rm`); workspace Timemark jadi 3 kolom: `FolderTreePanel.jsx` 280 px / form 400 px / log flex. Backend baru `GET /api/fs/tree` (satu level, early-break, cache 8 s, 1 ms pada `03_export_foto`) dan `GET /api/timemark/asset-status` (mapping 03→04 via glob level tim, baca `meta.json` saja, 1 ms). Folder bersama `sharedDir` + override per sub-tab (`sintelis.timemark.dirs`) dengan badge `khusus menu ini` + tombol "Pakai folder bersama". `npm run build` hijau 3×, `py_compile` rc 0. Belum commit; perlu konfirmasi visual UI (pindah modul, klik aset di pohon, override Galeri tidak mengubah Pipeline). Spek: [[Feature_Specs_and_Rules]] bagian 23.
- **2026-11-21 (Bagian W selesai, W1–W6):** tanggal lama tidak terhapus bersih + output turun ke 300 px. `edit_timemark_ide1.py`: W1 guard residu glif + retry LaMa + fallback `diffuse_fill`/`needCorrection`; W2 padding mask mengikuti ukuran glif; W3 ujung kanan area hapus dari `full_box` (guard); W4 label `N.txt` ditulis ulang dengan box final saat residu agar consensus tidak mewarisi box baris alamat. `run_desktop_webview.py`: W5 hapus downscale LANCZOS ke 300 px — cap memakai resolusi asli. Uji `%TEMP%` (folder `tes\` tidak disentuh): `12B BTT/50` residu 26,4%→**0,0%**, `20A BTT-MSG` output **4160×4160** (dulu 300), W4 label y205→y190 & residu 1,1%/0,9%, `py_compile` 2 file rc 0. Belum commit; wajib restart daemon `58253` + `run_dev`, lalu proses ulang dari UI. ⚠️ `14C CCR-MSG` jalur override masih perlu cek visual.
- **2026-11-20 (Bagian V selesai, belum commit):** Step 4 tampak stuck 0% karena consensus OCR 153 foto ≈27 menit tanpa log, daemon `58253` mati dengan `DEVNULL`, dan fase tanpa `[PROGRESS]` membekukan progress bar. V1 consensus baca label lebih dulu → **1,28 s** (dulu 27 menit) + bug 2-tuple unpack diperbaiki; V2 reset folder print `[Reset]`/`[PROGRESS]`; V3 watchdog di `run_cmd` → heartbeat 20/35/50/65 s tanpa memalsukan progress; V4 `[PROGRESS]` di export/merge/scheduler (format `[{idx:3d}/…]` lama tidak cocok regex); V5 log daemon → `logs/resident_daemon.log` + `add_log` health/spawn. `py_compile` 6 file rc 0, scratch 16/16 PASS. Folder tes tidak disentuh, tidak perlu build frontend. **Belum di-commit**; wajib restart daemon `58253` + `run_dev`, lalu ulangi Step 4 dari UI.
- **2026-11-23 (Bagian Z selesai):** Step 4 "blur besar + residu teks" di JPL 01/02/26N/28. Akar: mask persegi `box + pad_y 0,45·box_h` (pita blur 44–75 px menelan baris alamat) + verifikasi residu buta ghost (hanya `gray_out > 205`). Kini mask glif (Otsu lokal + CLOSE 7×5 + dilate) + Telea radius 3, dan residu diukur high-pass lokal + syarat piksel berubah (retry `0,12`, flag `0,20`). Retry tidak lagi melebarkan box; `diffuse_fill` hanya bila LaMa `None`; `.clean.jpg` hanya disimpan bila bersih. Run 15 foto: 15/15 sukses, `needCorrection=false`, residu 0,000–0,137. Merge 5 PDF dari `IMO\2025\DONE NEW\3. MARET\Siap di OCR` (schedule `temp_custom_schedule.json`) ditimpa setelah backup `%TEMP%`; halaman 1–2 utuh, halaman foto diganti layout 3 foto standar. Detail: Changelog Bagian Z.
- **2026-11-20 (Bagian U selesai, commit `fc6bdc0`):** blur blok LaMa berasal dari ROI 183×64 di-stretch anisotropik ke 512×512. `lama_inpaint` kini me-`pad` ROI ke persegi `n=max(rw,rh)` (reflect) sebelum resize & memotong padding setelahnya (U1), plus feather blend alpha Gaussian σ=2 menggantikan hard paste (U2). Scratch A/B `%TEMP%\zp_u_test`: lap_box ZP 10B 4.639→**14.532**, ZP 20B 5.540→**16.729** (target ≥14k/≥16k); loncatan tepi 43,29→18,41 / 59,06→28,36; putih sisa 181→49 / 296→146. Semua check PASS, crop 8× bersih. Folder tes tidak disentuh. Wajib restart daemon `58253` + `run_dev`, lalu proses ulang 2 folder dari UI.
- **2026-11-20 (Bagian D selesai, commit `fc6bdc0`; ⚠️ digantikan Bagian U):** diffuse fill di area hapus (`ZP 10B BTT`, `ZP 20B BTT`) terlihat tidak rapih. O1: `edit_timemark_ide1.py:883` default `steps=20→60`, `:996` margin x `w*0.05→w*0.08`. py_compile rc 0. Verifikasi `%TEMP%\zp_test_diffuse`: synthetic gradien tepi 5,016→4,053, LaMa nyata jalan di 2 foto 300x300 (Laplacian ZP 10B 5.615→6.557, ZP 20B 10.133→8.297). Semua check PASS, folder tes tidak disentuh. **Catatan:** semua caller `diffuse_fill` mengirim `steps` eksplisit (80/60/60/25) jadi default 20→60 belum berdampak; margin juga tidak berubah di 300px (24→24, baru aktif >300px). Perlu konfirmasi visual User + restart daemon `58253` / `run_dev`.
- **2026-11-20 (Bagian T selesai, commit `84f3717`):** "Tempel Tanggal" menghasilkan teks putih-polos tak terlihat karena `draw_textbox` memakai `pad_x=0` saat `no_bg=True` → box terlalu sempit. Diperbaiki 1 baris di `edit_timemark_ide1.py:1089` (`pad_x = max(6, int(w * 0.012))`), jadi padding jalur bake sama dengan LaMa. Uji scratch: py_compile rc 0, 3/3 foto lolos kontras & tidak white-polos, `needCorrection: false`. O2 sengaja dilewat. Folder tes tidak disentuh; wajib restart daemon `58253` + `run_dev` sebelum uji UI.
- **2026-11-20 (Bagian O selesai, commit `3e97533`):** fallback saudara LaMa mati karena `_read_yolo_label(path, (w, h))` (arg `h` hilang) ditelan `except` → 22 foto di `Tim_1\BTP BD\AXC` jadi `stage_fallback_skipped`. Diperbaiki di 2 baris (`edit_timemark_ide1.py:1827/1890`). Uji: py_compile rc 0 (Py314+Py311), label → box (15,206,159,221), 3/3 foto scratch `stage_consensus_sibling` + `.unedited` terhapus + asli identik. O2 (stamp posisi standar) sengaja tidak diubah. **Wajib restart daemon 58253** lalu re-proses 22 foto dari UI.
- **2026-11-20 (Bagian M+N selesai, ter-commit `6514d50`):** ukuran teks tanggal sekarang WYSIWYG. Engine EM `0.040` (font 300px = 12px) + `draw_textbox` top-align & pill ikut membesar; zoom modal memakai `ResizeObserver` 4% tinggi gambar (bug "teks membesar saat zoom" hilang), modal editor 12px, kartu galeri `cardHeight*0.04` → 12px large / 9px normal. N3 disetujui User. Uji: py_compile 4 engine rc 0, 6 foto PTLS top = yPos+2 & asli identik, build rc 0. Rasio 0,040 dipertahankan (pada tampilan ±788px glyph ≈24–25px sesuai kalibrasi User). Perlu restart daemon `58253`.
- **2026-11-20 (Bagian L selesai, ter-commit `d377c22`):** drag box di kartu kini ikut men-cap ulang JPG. `manual-edit` menerima `processImmediately` (default `false`) + frontend mengirimnya bersama `bake:true`, jadi `0/50/100.jpg` berubah seketika lewat `_stamp_clean_photo_direct()` (tanpa subprocess AI). `GalleryPanel` tidak lagi memaksa `hasClean:true`/mengarang URL clean — bila clean tidak ada, preview memakai `outputUrl` hasil cap. Task 3 (normalisasi `process_image`) dilewat karena sudah dicakup Bagian K. Uji: py_compile & build rc 0, clean 3048→300, glyph 104 vs 223. Perlu restart daemon `58253` saat uji nyata.
- **2026-11-20 (Bagian K selesai):** aturan 300×300 kini dipakai semua jalur stamp: `merge_pdf_foto.py` (_normalize_stamp_source sebelum `draw_textbox`) dan `fast_update_timemark.py` (_load_stamp_ready_clean, mode LaMa). `.clean.jpg` di disk tidak ditimpa; non-persegi → `PERLU CROP`. Default `yPos` Fast Update 219 → 220. Uji: 3048 → 300, asli identik. Output lama masih 3048 (tidak retroaktif). Sisa: fast update glyph 225 vs kartu 221 (tinggi pill 18 px, terkait E4).
- **2026-11-20 (Bagian J selesai):** posisi teks tanggal disamakan dengan kartu: `_standard_date_box()` **240/300 → 220/300** (`y1 = (220*h)//300`, aritmetika bulat) dan fallback `locate_date_box()` kini memakai kotak yang sama (bukan `get_text_box()` lama dengan `y2 = 0.82h`). Glyph atas hasil fallback turun dari 229 → **224** pada foto 300×300 (kartu ~221; jalur Tempel Tanggal 223). Kotak mask LaMa otomatis sebaris dengan teks. `get_text_box()` jadi DEPRECATED.
- **2026-11-20 (Bagian I selesai):** font cap folder 04 disamakan dengan preview kartu galeri: `DATE_FONT_WIDTH_RATIO` **0.038 → 0.0305** (24px pada foto tampil 788px = 3,05%). Jalur Tempel Tanggal kini menormalkan clean persegi ke **300×300** sebelum cap (`_normalize_stamp_source`), jadi output `0/50/100.jpg` = 300×300 dengan cap 9px, bukan 3048×3048 cap 115px. Preview `BatchDateEditorPanel` ikut `3.05cqw`. Diuji: aset clean 3048 → output 300×300, file asli tidak berubah. **(Superseded oleh Bagian M: EM sekarang 0,040 / font 12px.)**
- **2026-11-19 (Bagian H selesai):** centang per aset di galeri (default semua tercentang). Aset yang tidak dicentang dilewati di Step 4, Fast Update, dan Merge (`logs/photo_selection.json`, fail-open). Merge yang semua asetnya dikecualikan kini `skipped`, bukan gagal.
- **2026-11-19:** Step 4 pipeline kini lewat resident daemon CUDA (warm) — 3 foto 16,81s vs 85,07s CPU; fallback lokal otomatis. Engine dev dipindah ke Python311 (`_gpu_python()`, rollback `SINTELIS_ENGINE_PY`). Pembuatan `backups/` pada mode timpa PDF dihapus.
- **2026-11-19 (Bagian A selesai):** jatah 420 menit PDSE kini dihitung **per HARI** (`420 / jumlah PDF di tanggal itu`, lalu `/ jumlah aset`). Februari-April: 8 tanggal uji semua tepat 420 (sebelumnya 840/840/1260). Non-PDSE tidak berubah 1 field pun.
- **2026-11-19 (Bagian B selesai):** deteksi kolase multi-panel. Halaman kolase (1 gambar besar tanpa baris ≥3 gambar) kini terdeteksi dan diekspor sebagai `0/50/100.jpg` per aset. AXC `ZP 10A BOO` 0→15 foto, WESEL `W21 MSG` 0→24 foto. Auto-crop tetap hanya 2x2/3-in-1 (detektor existing, 9/9 regresi OK); sisanya ditandai **`PERLU CROP`** lewat `logs/collage_needs_crop.json` dan badge merah di galeri.
- **2026-11-19 (Bagian C selesai):** crop manual kolase tersambung. `ManualCropModal.jsx` (sebelumnya dead file, 0 import) kini dipakai lewat tombol **`✂️ Potong Manual`**; backend menerima `cropBox` persen (sebelumnya dibuang) sehingga user bisa mengambil panel mana pun secara presisi. Crop manual dicatat di `logs/manual_crops.json` dan **dilindungi** dari `shutil.rmtree` di Step 1.5 — tanpa ini potongan user hilang setiap pipeline dijalankan ulang. Diuji: 2 crop manual byte-identik setelah rerun, CGB 2x2 tetap 9/9, 5/5 skenario HTTP lulus.
- **2026-11-19 (Bagian D diverifikasi):** bug LaMa menyisakan `2026 18:00` ternyata **sudah terperbaiki** di working tree — guard `0.40` sudah diganti `_box_exceeds_guard`, jadi mask kini menutup seluruh baris tanggal. Terukur: sisa putih **30.665 → 9.312**, zona yang dulu bocor (x 1000..1460) teks tersisa **0**. `clean_base_is_valid()` menolak `.clean.jpg` cacat (dimensi/mtime). Alur manual tanpa `schedule.json` (fallback `date.txt`) terbukti jalan. **Sisa masalah:** fallback `diffuse_fill` saat LaMa gagal hanya meng-blur (31.380 putih, teks masih terbaca) — butuh keputusan.
- **2026-11-19 (Bagian F selesai):** normalisasi resolusi & penandaan kolase. **Foto 1:1 yang bukan 300×300 kini dikonversi (resize LANCZOS, bukan crop) ke 300×300**; **foto non-1:1 (kolase) tidak lagi diauto-crop**, hanya ditandai `PERLU CROP` agar user memotong manual. Konstanta baru `TARGET_PX = 300` (`auto_crop_collages.py:49`) menggantikan semua literal `300` di 3 modul. **Regresi ditemukan & diperbaiki:** normalisasi sempat ditaruh sebelum deteksi kolase sehingga kolase 2×2 **persegi** ikut di-downscale utuh dan tidak dipotong — kini normalisasi di akhir rantai, Bagian B utuh (uji 2×2 1536px → `2X2` terdeteksi). OCR terbukti tetap jalan di 300 px (`(23,249,142,260)` `stage_paddle_ocr`, turun proporsional dari 3048 px). Catatan cetak: slot PDF 148.8 pt = 2,07 in → **300 px ≈ 145 DPI**; ini sudah kondisi data lama (2.967/3.000 foto IMO = 300×300), naikkan `TARGET_PX` ke 620 bila mau 300 DPI. `DATE_FONT_WIDTH_RATIO` tidak disentuh (tetap `0.038`). Sisa: E4 & D4 masih menunggu keputusan User.
- **2026-11-19 (Bagian E selesai, E4 pending):** font timemark mengecil jadi ±58% setelah tempel tanggal karena `DATE_FONT_WIDTH_RATIO` diturunkan ke `0.021` (disamakan dengan preview UI `2.1cqw`, padahal basisnya beda). **Dikembalikan ke `0.038` sesuai aturan Feature Specs (3.8% lebar foto)**, bukan kalibrasi ke watermark kamera — patokan = spec. Sempat dicoba `0.036` (hasil kalibrasi ke watermark kamera) tetapi dibatalkan User. Assert statis `date_font_size(4000) == 84` diganti `110 <= date_font_size(3048) <= 120` agar import tidak pernah gagal. Preview UI disetel `2.1cqw → 3.8cqw`. Catatan: mode `lama_ai` memang **tidak** menempel teks (Virtual Layer) — tanggal ditempel saat Merge PDF via `_stamp_clean_photo_direct()`, jadi mengukur font pada output `lama_ai` selalu salah. Sisa: E4 (`BOX_HEIGHT_RATIO` 162 px vs pill asli 275 px) butuh persetujuan User.
- Build biner tetap manual (AGENTS.md §3). Jangan jalankan `build_and_deploy.bat` dari agen.

---

## ⚡ Status Sistem Terintegrasi
- **Lokasi Utama Proyek & Server:** `C:\Users\SINTEL 1.21 BOO\Documents\Server\Sintelis_Update_Server`
- **Direktori Output Rilis & HTTP Server:** `C:\Users\SINTEL 1.21 BOO\Documents\Server\Sintelis_Update_Server\02_server_update` (Port 8085)
- **Status Cloudflare Zero Trust Tunnel:** Forwarding `https://update.sintelboo.my.id` -> `127.0.0.1:8085`
- **Target Rilis Biner:** `SintelisUtility.exe` (v1.8.7)
- **Buku Pedoman Arsitektur & Aturan Baku Fitur:** [[Feature_Specs_and_Rules.md]] *(Wajib dibaca sebelum migrasi/refactoring)*
- **Catatan Migrasi:** Jalur lama `D:\Sintelis_Update_Server` telah dinonaktifkan/dipindahkan sepenuhnya ke direktori ini.

---

## 📂 Struktur Direktori Proyek

```text
Sintelis_Update_Server/
│
├── 📁 01_scripts_pendukung/        <-- Source Code & Utilitas Desktop App
│   ├── web-app/                    <-- Frontend Vite/React & Backend run_desktop_webview.py
│   ├── Aplikasi/                   <-- Pustaka Eksternal Poppler DLL
│   ├── data-aset/                  <-- Acuan Master Aset Resor 1.21 BOO
│   ├── build_release.py            <-- Skrip Otomasi Kompilasi PyInstaller (Target: 02_server_update)
│   └── requirements.txt            <-- Ketergantungan Modul Python
│
├── 📁 02_server_update/            <-- SATU-SATUNYA TARGET OUTPUT RILIS & SERVER UPDATE
│   ├── SintelisUtility.exe         <-- Biner Rilis Aktif v1.8.7 (182.85 MB)
│   ├── version.json                <-- Manifest Versi & Changelog Klien


│   ├── server_update.py            <-- Script HTTP Server Port 8085 (CORS Enabled)
│   ├── start_update_server.bat     <-- Skrip Start Server Manual
│   └── run_update_server.vbs       <-- Silent Background Launcher
│
├── 📁 03_vault_docs/               <-- Dokumentasi Obsidian & SOP
│   ├── Dashboard.md                <-- File Ini (Beranda Utama Vault)
│   ├── Changelog_dan_Bugfix.md     <-- Riwayat task PROGRESS + git diff --stat
│   ├── Feature_Specs_and_Rules.md  <-- BUKU PANDUAN EMAS: Flowchart & Aturan Baku Fitur (Anti-Lupa/Anti-Bug)
│   ├── Architecture.md             <-- Spesifikasi Arsitektur Sistem
│   ├── Update_SOP.md               <-- SOP 6 Aturan Emas Rilis Biner
│   └── Notes/                      <-- Catatan Harian & Log Perubahan
│
├── 📁 .agents/                     <-- Konfigurasi Peran Sub-Agen
│   ├── dika-reviewer.md            <-- Agen DIKA (Reviewer & QA Architect - Basis: OCR-FOTO-P3STE)
│   └── fathur-executor.md          <-- Agen FATHUR (Eksekutor & Lead Builder)
│
├── 📁 .obsidian/                   <-- Konfigurasi Obsidian Vault
├── 📄 build_and_deploy.bat         <-- Skrip Eksekusi 1-Klik Build & Deploy
└── 📄 README.md                    <-- Panduan Cepat Proyek
```

---

## 🚀 Panduan Operasional Cepat

### Cara Build dan Rilis Versi Baru (1-Klik)
Cukup jalankan file batch di root folder:
```cmd
build_and_deploy.bat
```
Skrip akan secara otomatis:
1. Mengompilasi frontend React & membungkus Python backend via PyInstaller di `01_scripts_pendukung`.
2. Memvalidasi ukuran file biner (180–195 MB).
3. Menyalin biner langsung ke `02_server_update\SintelisUtility.exe`.
4. Memperbarui timestamp dan ukuran di `02_server_update\version.json`.
5. Me-restart proses peladen pembaruan port 8085.

---

## 🔗 Tautan Navigasi Vault
- [[Changelog_dan_Bugfix|Changelog dan Bugfix]]
- [[Architecture|Arsitektur Sistem]]
- [[Update_SOP|SOP 6 Aturan Emas Pembaruan]]
- [[Notes/Daily/2026-11-13|Log Pembaruan: Reset Per-Aset Folder 04, Native Drag & Drop WebView2, Personil Beda Tanggal, & Fix Duplikasi Tim]]
- [[Notes/Daily/2026-10-18|Log Pembaruan & Fix Bug v1.8.4 – v1.8.7 (Personil, Alias 2025, Audit PTLS, Font Ganti Tanggal)]]
- [[Notes/Daily/2026-10-17|Log Ekspor Foto PDSE/PTDS/PTLS & Auto-Crop Kolase v1.8.0]]
- [[Notes/Daily/2026-10-16|Log Pemindahan & Penataan Direktori]]
