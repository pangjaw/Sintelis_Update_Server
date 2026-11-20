# PROGRESS.md — Bagian K: Normalisasi 300×300 di Semua Jalur Stamp

> Rencana lengkap: `PLAN.md` (Bagian K). Aturan kerja: `AGENTS.md`.
> Status: **EKSEKUSI SELESAI** (2026-11-20) untuk K1–K7. K8/K9 menunggu User.

**Putusan User (2026-11-20):** audit `temuan.md` mengungkap Merge PDF dan Fast Update LaMa
masih menimpa output ke resolusi asli `.clean.jpg` (3048×3048), melanggar aturan "output
`0/50/100.jpg` = 300×300".

**Akar masalah:**
- T1: `merge_pdf_foto.py:1627-1652` tidak normalisasi `.clean.jpg` sebelum stamp.
- T3: `fast_update_timemark.py:313-329` salin `.clean.jpg` apa adanya.
- T2: `fast_update_timemark.py:352` default yPos = `int(h * 0.733) = 219`, bukan 220.

**Putusan arah:** normalisasi 300×300 di semua jalur stamp + fix default yPos 220.

**Keputusan K2 (default paling aman, AGENTS.md Tahap A):** `.clean.jpg` di disk **tidak ditimpa**.
Hanya `dest_file` (0/50/100.jpg) yang ditulis 300×300 dari hasil resize in-memory. Opsi
overwrite pada PLAN K2 tidak dipilih karena bertentangan dengan aturan Bagian I.

---

## Tahap 1 — Normalisasi Merge PDF

- [x] **K1** `merge_pdf_foto.py` — normalisasi in-memory sebelum `draw_textbox`:
  - [x] helper module-level `_normalize_stamp_source()` (bisa dipanggil test harness)
  - [x] clean persegi bukan `300×300` di-resize LANCZOS ke `300×300`
  - [x] clean non-persegi dibiarkan + log `PERLU CROP`
  - [x] `_w, _h` dihitung dari hasil resize sebelum hitung `_y1/_x1/_bh/_bw`
  - [x] `.clean.jpg` asli tidak ditimpa (bukti byte+mtime di `k5_check.py`)
  - [x] output `stem.jpg` = `300×300` untuk sumber persegi

## Tahap 2 — Normalisasi Fast Update LaMa

- [x] **K2** `fast_update_timemark.py` — helper `_load_stamp_ready_clean()`:
  - [x] clean persegi 3048 → 300×300 in-memory (LANCZOS), ditulis ke `dest_file`
  - [x] `.clean.jpg` di disk sengaja tidak ditimpa (lihat keputusan di atas)
  - [x] clean non-persegi dibiarkan + log `PERLU CROP`

## Tahap 3 — Fix default yPos 220

- [x] **K3** `fast_update_timemark.py:352` — `int(h * 0.733)` → **`220`**
      (2 kemunculan default 220, nol kemunculan `0.733` di file)

## Tahap 4 — Verifikasi

- [x] **K4** `py_compile` 4 file di Python314 rc 0; 2 file engine di Python311 (Pillow 12.2.0) rc 0
- [x] **K5** `%TEMP%\k5_check.py`: clean 3048 → helper merge = 300×300, `draw_textbox` output
      300×300, clean asli identik; clean 300 dipakai langsung; 800×600 tidak diresize + `PERLU CROP`
- [x] **K6** `%TEMP%\k5_check.py`: clean 3048 → helper fast update = 300×300, clean asli identik;
      default yPos 220. Catatan jujur: glyph Fast Update = **225 px**, bukan ≈223 px di PLAN,
      karena `box_h = max(18, 0.053h)` = 18 px sengaja tidak diubah (mitigasi PLAN; terkait E4).
      Kartu ~221, Tempel Tanggal 223.

## Tahap 5 — Dokumentasi & Git

- [x] **K7** `Feature_Specs_and_Rules.md`, `Changelog_dan_Bugfix.md`, `Dashboard.md`,
      `PROGRESS.md` (PLAN.md diperbarui di bagian status)
- [ ] **K8** tanya User soal `PLAN_ARSIP.md` (restore atau ikut hapus)
- [ ] **K9** commit Bagian K (setelah User setuju; Bagian I+J sudah di-commit `ef26def`)

---

## Perintah verifikasi cepat

```powershell
# Python syntax
& "C:\Python314\python.exe" -m py_compile `
  "01_scripts_pendukung\web-app\timemark_engine\edit_timemark_ide1.py" `
  "01_scripts_pendukung\web-app\timemark_engine\merge_pdf_foto.py" `
  "01_scripts_pendukung\web-app\timemark_engine\fast_update_timemark.py" `
  "01_scripts_pendukung\web-app\run_desktop_webview.py"

# akhir
git status --short; git diff --stat
```

## Catatan penting

- Kartu foto/spec tidak diubah.
- **Dilarang** membuat `PLAN.md.bak-*` / `PROGRESS.md.bak-*` (AGENTS.md revisi 2026-11-20).
- Uji hanya di salinan folder; jangan menimpa `IMO` atau `tes\2026-11-15\edit`.
