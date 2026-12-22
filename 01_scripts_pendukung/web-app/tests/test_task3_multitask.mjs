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

// Indikator memakai progres aktual (pipeline dan batch), tanpa polling tambahan.
assert(header.includes("const progressIds = item.id === 'timemark' ? ['timemark', 'timemark_batch'] : [item.id]"));
assert(header.includes('job?.running'));
assert(app.includes("updateMenuProgress('ocr'"));
assert(downloader.includes("onProgress('downloader'"));
assert(timemark.includes("onProgress('timemark'"));
assert(batch.includes("onProgress('timemark_batch'"));

// Panel tersembunyi tidak memindai saat mount awal maupun pindah tab.
assert(timemark.includes("isActive={isActive && activeSubTab === 'gallery'}"));
assert(timemark.includes("isActive={isActive && activeSubTab === 'schedule'}"));
assert(timemark.includes("isActive={isActive && activeSubTab === 'export'}"));
assert(gallery.includes('if (seq !== scanSeqRef.current) return; // cek ulang sesudah await res.json()'));
assert(gallery.includes("const curSched = String(scheduleOverride || manualSchedulePath || schedulePath || '').trim()"));
assert(batch.includes('manualSourceRef.current = true'));
assert(guard.includes('msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)'));

console.log('Lulus: kontrak pembatalan mandiri, indikator progres, prioritas jadwal, scan tertunda.');
