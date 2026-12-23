// Run with `node 01_scripts_pendukung/web-app/tests/test_task3_multitask.mjs`.
// Kontrak statis tambahan; perilaku diuji di tests/test_task3_behavior.py.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8');
const downloader = read('components/P3STEDownloader.jsx');
const app = read('App.jsx');
const header = read('components/BentoHeader.jsx');
const timemark = read('components/TimemarkModule.jsx');
const gallery = read('components/timemark/GalleryPanel.jsx');
const batch = read('components/timemark/BatchDateEditorPanel.jsx');
const guard = read('../timemark_engine/file_guard.py');

// Pembatalan mandiri: Hentikan Proses P3-STE tidak boleh menyentuh Rename/Timemark.
assert(!downloader.includes('onStopAllProcesses'), 'downloader masih membatalkan menu lain');
assert(downloader.includes("fetch('/api/p3ste/cancel'"), 'downloader harus tetap membatalkan unduhannya');
const handoffBlock = app.slice(app.indexOf('<P3STEDownloader'), app.indexOf('/>', app.indexOf('<P3STEDownloader')));
assert(handoffBlock.includes('onProgress='), 'App perlu menerima progres downloader');
assert(!handoffBlock.includes('onStopAllProcesses='), 'App tidak boleh mengirim pembatalan lintas menu');
assert(app.includes('const handleCancel = useCallback'), 'pembatalan Rename tetap tersedia');

// Indikator memakai progres aktual (Task 3), tanpa polling tambahan.
assert(header.includes("download: ['downloader']"));
assert(header.includes("rename: ['ocr']"));
assert(header.includes("process: ['timemark']"));
assert(header.includes("photo: ['timemark_batch']"));
assert(header.includes('job?.running'));
assert(!timemark.includes('floating-pill-container'), 'sub-tab lama diganti navigasi kiri');
assert(app.includes("updateMenuProgress('ocr'"));
assert(downloader.includes("onProgress('downloader'"));
assert(timemark.includes("onProgress('timemark'"));
assert(batch.includes("onProgress('timemark_batch'"));

// Navigasi 14 tujuan + halaman Aktivitas memakai kontrol nyata Task 3.
for (const label of [
  'Unduh Checklist P3-STE', 'Rename PDF', 'Editor Dokumen', 'Editor Core Serat Optik',
  'Cek Kelengkapan Aset', 'Proses Timemark', 'Editor Posisi Tanggal per File',
  'Editor Tanggal Per Foto', 'Jadwal Pekerjaan', 'Export Data Checklist',
  'Data Pegawai', 'Aktivitas', 'Pengaturan', 'Tentang & Pembaruan',
]) assert(header.includes(`'${label}'`), `label navigasi hilang: ${label}`);
const panels = read('components/WorkspacePanels.jsx');
assert(app.includes('onCancelDownloader={handleCancelDownloader}'));
assert(app.includes('onCancelTimemark={handleCancelTimemark}'));
assert(app.includes('onPause={handlePause}'));
assert(app.includes('onResume={handleResume}'));
assert(app.includes('onCancel={handleCancel}'));
assert(app.includes('downloaderRef.current.cancel()'), 'Aktivitas memakai jalur batal Downloader bersama');
assert(app.includes('timemarkRef.current.cancelTimemark()'), 'Aktivitas memakai jalur batal Timemark bersama');
assert(downloader.includes('useImperativeHandle') && downloader.includes('cancelDownloadSession'));
assert(downloader.includes("fetch('/api/p3ste/cancel'"), 'downloader harus tetap membatalkan unduhannya');
assert(timemark.includes("fetch('/api/timemark/cancel'"), 'Timemark harus tetap membatalkan prosesnya sendiri');
assert(timemark.includes('statusEpochRef') && timemark.includes('suppressRunningRef'), 'status Timemark usang harus diabaikan sesudah batal');
assert(panels.includes("onCancelDownloader") && panels.includes("onCancelTimemark"));
assert(panels.includes('Jeda Proses') && panels.includes('Lanjutkan Proses') && panels.includes('Batalkan Rename'));

// Panel tersembunyi tidak memindai saat mount awal maupun pindah tab.
assert(timemark.includes("isActive={isActive && activeSubTab === 'gallery'}"));
assert(timemark.includes("isActive={isActive && activeSubTab === 'schedule'}"));
assert(timemark.includes("isActive={isActive && activeSubTab === 'export'}"));
assert(gallery.includes('if (seq !== scanSeqRef.current) return; // cek ulang sesudah await res.json()'));
assert(gallery.includes("const curSched = String(scheduleOverride || manualSchedulePath || schedulePath || '').trim()"));
assert(batch.includes('manualSourceRef.current = true'));
assert(guard.includes('msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)'));

console.log('Lulus: kontrak pembatalan mandiri, indikator progres, prioritas jadwal, scan tertunda.');
