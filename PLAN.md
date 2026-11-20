# PLAN.md — Sintelis Timemark

> Rencana aktif: **Bagian K — normalisasi 300×300 di semua jalur stamp** (2026-11-20).
> Status: **K1–K7 SELESAI** — bukti ukur di `PROGRESS.md`. K8/K9 menunggu User.
> Detail historis lengkap: `03_vault_docs/Changelog_dan_Bugfix.md`.

---

## 📌 Status Ringkas A–K

| bagian | isi | status |
|:--|:--|:--|
| A | 420 menit PDSE dihitung per HARI | ✅ selesai |
| B | Deteksi kolase multi-panel | ✅ selesai |
| C | Crop manual kolase via `ManualCropModal.jsx` | ✅ selesai |
| D | LaMa menghapus baris tanggal | ✅ selesai, **D4 pending** |
| E | Font timemark mengikuti spec kartu | ✅ selesai (Bagian I) |
| F | Normalisasi 1:1 → 300×300 + penandaan kolase | ✅ selesai |
| G | Auto-crop dimatikan; normalisasi semua kategori | 🟡 G1–G4 selesai, G5–G9 pending |
| H | Seleksi aset via centang di galeri | ✅ selesai (2026-11-19) |
| I | Ukuran font cap fisik sinkron kartu | ✅ selesai (2026-11-20) |
| J | Posisi vertikal teks tanggal sinkron kartu | ✅ selesai (2026-11-20) |
| K | Normalisasi 300×300 di semua jalur stamp | ✅ K1–K7 selesai; K8/K9 pending |

**D4 pending** = fallback `diffuse_fill` masih meng-blur, menunggu keputusan User.
**E4 pending** = `BOX_HEIGHT_RATIO` 162 px vs pill asli 275 px, menunggu keputusan User.

---

## 🎯 Goal Bagian K — Normalisasi 300×300 di Semua Jalur Stamp (2026-11-20)

**Bagian I dan J sudah selesai (font 3,05% dan posisi Y 220/300), tetapi audit `temuan.md`
mengungkap celah: jalur Merge PDF dan Fast Update LaMa masih menimpa output ke resolusi
asli `.clean.jpg` (3048×3048), melanggar aturan "output `0/50/100.jpg` = 300×300".**

Selain itu, Fast Update non-LaMa memakai default `yPos = int(h * 0.733) = 219`, bukan 220,
menyebabkan selisih 1px dari kartu.

---

## 🔍 Akar Masalah & Bukti

### Bukti 1 — Merge PDF tidak normalisasi 300×300 (T1 dari temuan.md)

**Lokasi:** `timemark_engine/merge_pdf_foto.py:1627-1652`

```python
from edit_timemark_ide1 import draw_textbox, BOX_HEIGHT_RATIO, BOX_WIDTH_RATIO
...
yp = p_info.get("yPos", 220)
xp = p_info.get("xPos", 14)
with Image.open(clean_p) as _cim:          # ukuran mengikuti clean base
    _cim = _cim.convert("RGB")
    _w, _h = _cim.size
    _y1 = int((yp / 300.0) * _h) if yp <= 300 else yp
    _x1 = int((xp / 300.0) * _w) if xp <= 300 else xp
    _bh = max(10, int(_h * BOX_HEIGHT_RATIO))
    _bw = max(20, int(_w * BOX_WIDTH_RATIO))
    _box = (_x1, _y1, min(_w, _x1 + _bw), min(_h, _y1 + _bh))
    _out = draw_textbox(_cim, _box, d_text, no_bg=True)
    _out.save(target_p, quality=95, subsampling=0)
```

**Masalah:** `_normalize_stamp_source()` (`run_desktop_webview.py:161`) hanya dipakai jalur
Tempel Tanggal. Merge berjalan **sesudah** Tempel Tanggal dan menulis ke `stem.jpg` yang
sama di folder `04_photos_edited`, sehingga hasil 300×300 bisa ditimpa kembali menjadi
3048×3048 bila `.clean.jpg` masih besar.

**Bukti empiris:** scan `D:\...\Server\tes\2026-11-15\edit\04_photos_edited` (read-only):
```
{(3048, 3048): 24, (300, 300): 3}
```

Output lama masih mayoritas 3048 px; normalisasi hanya berlaku saat reprocess, tidak retroaktif.

**Batasan teknis:** `merge_pdf_foto.py` dijalankan di Python311 (engine) dan tidak bisa
mengimpor `run_desktop_webview`. Helper normalisasi harus diduplikasi lokal (resize LANCZOS
ke 300 untuk sumber persegi; non-persegi dibiarkan + log `PERLU CROP`).

### Bukti 2 — Fast Update LaMa salin `.clean.jpg` apa adanya (T3 dari temuan.md)

**Lokasi:** `timemark_engine/fast_update_timemark.py:313-329`

```python
clean_dest = dest_file.parent / f"{dest_file.stem}.clean.jpg"
...
if found_clean and found_clean.is_file():
    if found_clean.resolve() != clean_dest.resolve():
        shutil.copy2(found_clean, clean_dest)
    shutil.copy2(clean_dest, dest_file)   # ukuran mengikuti clean base
```

Kalau `.clean.jpg` warisan 3048, `dest_file` (0/50/100.jpg) juga 3048. Tidak ada normalisasi
300 di jalur ini.

### Bukti 3 — Fast Update default yPos 219 (T2 dari temuan.md)

**Lokasi A:** `fast_update_timemark.py:307` vs `:352`

```python
raw_y = cached_meta.get("yPos", 220)              # :307 (mode LaMa)
raw_y = cached_meta.get("yPos", int(h * 0.733))   # :352 (mode non-LaMa) -> 219 pada h=300
```

`220/300 = 0,73333…`, jadi `int(h*0.733)` = **219**, bukan 220. Dua default berbeda dalam
satu file.

**Dampak visual:**
| Jalur | Glyph Y |
|---|---|
| Kartu | 221px |
| Tempel Tanggal | 223px |
| Fast Update non-LaMa | **225px** (selisih 2px) |

---

## 📋 Daftar Task Berurutan

### Tahap 1 — Normalisasi 300×300 di Merge PDF

- [x] **K1** `merge_pdf_foto.py:1627-1652` — tambahkan normalisasi in-memory sebelum `draw_textbox`:
  - Buka `.clean.jpg` dengan `Image.open(clean_p)`.
  - Jika persegi dan ukuran bukan `300×300`, resize LANCZOS ke `300×300`.
  - Jika non-persegi, biarkan + log `PERLU CROP` (jangan resize paksa).
  - Hitung posisi Y/X berdasarkan ukuran hasil resize (bukan ukuran asli).
  - `.clean.jpg` asli tidak ditimpa; normalisasi hanya in-memory.
  - Output `stem.jpg` wajib `300×300` (untuk persegi).

### Tahap 2 — Normalisasi 300×300 di Fast Update LaMa

- [x] **K2** `fast_update_timemark.py:313-329` — tambahkan normalisasi in-memory sebelum `shutil.copy2`:
  - Jika `found_clean` persegi dan bukan `300×300`, buka dengan PIL, resize LANCZOS ke `300×300`.
  - Simpan hasil resize ke `clean_dest` (overwrite `.clean.jpg` dengan versi 300×300).
  - `dest_file` (0/50/100.jpg) juga disalin dari `clean_dest` yang sudah 300×300.
  - Jika `found_clean` non-persegi, biarkan + log `PERLU CROP`.
  - **Keputusan eksekusi:** opsi overwrite `.clean.jpg` **tidak dipilih** (default paling aman
    sesuai AGENTS.md). `_load_stamp_ready_clean()` me-resize in-memory, hanya `dest_file`
    yang 300×300; `.clean.jpg` di disk tidak berubah (bukti byte+mtime di `k5_check.py`).

### Tahap 3 — Fix default yPos 220 di Fast Update

- [x] **K3** `fast_update_timemark.py:352` — ubah default dari `int(h * 0.733)` menjadi `220`:
  - Sebelum: `raw_y = cached_meta.get("yPos", int(h * 0.733))`
  - Sesudah: `raw_y = cached_meta.get("yPos", 220)`
  - Ini menghilangkan selisih 1px antara mode LaMa dan non-LaMa.

### Tahap 4 — Verifikasi

- [x] **K4** `py_compile` 3 file: `merge_pdf_foto.py`, `fast_update_timemark.py`, `run_desktop_webview.py`.
- [x] **K5** render scratch:
  - Salin aset ber-`.clean.jpg` 3048 ke `%TEMP%`.
  - Jalankan merge (atau panggil fungsi stamp-nya langsung).
  - Pastikan `0/50/100.jpg` = `300×300` dan `.clean.jpg` asli byte+mtime identik (untuk K1).
  - Untuk K2: `.clean.jpg` sengaja tidak diubah; `dest_file` = 300×300 (bukti `k5_check.py`).
- [x] **K6** uji Fast Update non-LaMa: default yPos = 220, glyph Y ≈ 223px.
  - **Hasil ukur:** default 220 ✓, glyph **225 px** (bukan 223). `box_h = max(18, 0.053h)`
    sengaja tidak diubah di Bagian K (lihat mitigasi); selisih dengan kartu (~221) tetap 4 px
    dan masuk ke catatan E4. Ini disebut jujur di `PROGRESS.md` / `Changelog_dan_Bugfix.md`.

### Tahap 5 — Dokumentasi & Git

- [x] **K7** update `Feature_Specs_and_Rules.md`, `Changelog_dan_Bugfix.md`, `PROGRESS.md`.
- [ ] **K8** tanya User soal `PLAN_ARSIP.md` (restore atau ikut hapus).
- [ ] **K9** commit Bagian K (setelah User setuju; Bagian I+J sudah masuk `ef26def`).

---

## 🛡️ Mitigasi Risiko

| Risiko | Mitigasi |
|:--|:--|
| `.clean.jpg` asli ditimpa (K2) | Tanya User: overwrite `.clean.jpg` ke 300×300 atau biarkan 3048 dan hanya `dest_file` yang 300×300? |
| Merge berjalan di Python311, tidak bisa impor `run_desktop_webview` | Duplikasi logika normalisasi lokal di `merge_pdf_foto.py` (resize LANCZOS, cek persegi, log `PERLU CROP`) |
| Non-persegi dipaksa resize | Cek aspect ratio sebelum resize; non-persegi dibiarkan + log `PERLU CROP` |
| Build biner terpicu | Tidak menjalankan `build_and_deploy.bat` / `pyinstaller` (AGENTS.md §3) |
| Selisih 1–3px glyph Y tetap ada | Tidak diperbaiki di Bagian K (berkaitan dengan E4 dan desain `draw_textbox` yang center teks) |

---

## ✅ Definisi Selesai Bagian K

1. Merge PDF menghasilkan `0/50/100.jpg` = `300×300` (untuk sumber persegi).
2. Fast Update LaMa menghasilkan `0/50/100.jpg` = `300×300` (untuk sumber persegi).
3. Fast Update non-LaMa memakai default `yPos = 220` (bukan 219).
4. `.clean.jpg` asli tidak ditimpa (K1) atau ditimpa ke 300×300 dengan persetujuan User (K2).
5. Non-persegi tidak dipaksa resize; ditandai `PERLU CROP`.
6. `py_compile` lulus; tidak ada build biner.
7. Tidak ada commit sampai User setuju (K9).
8. Tidak ada `*.bak-*`. — bukti: `git status --short`.
