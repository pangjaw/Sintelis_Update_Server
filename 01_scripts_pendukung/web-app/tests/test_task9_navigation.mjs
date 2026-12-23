// Run with `node 01_scripts_pendukung/web-app/tests/test_task9_navigation.mjs`.
// Kontrak statis Task 9: navigasi kiri 14 tujuan, kelompok, tema, panel baru.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8');
const header = read('components/BentoHeader.jsx');
const app = read('App.jsx');
const timemark = read('components/TimemarkModule.jsx');
const panels = read('components/WorkspacePanels.jsx');
const css = read('index.css');

const labels = [
  ['download', 'Unduh Checklist P3-STE'],
  ['rename', 'Rename PDF'],
  ['doc', 'Editor Dokumen'],
  ['core', 'Editor Core Serat Optik'],
  ['check', 'Cek Kelengkapan Aset'],
  ['process', 'Proses Timemark'],
  ['pos', 'Editor Posisi Tanggal per File'],
  ['photo', 'Editor Tanggal Per Foto'],
  ['calendar', 'Jadwal Pekerjaan'],
  ['sheet', 'Export Data Checklist'],
  ['users', 'Data Pegawai'],
  ['jobs', 'Aktivitas'],
  ['prefs', 'Pengaturan'],
  ['about', 'Tentang & Pembaruan'],
];

for (const [key, label] of labels) {
  assert(header.includes(`${key}: '${label}'`), `label tidak sesuai: ${label}`);
  assert(app.includes(`${key}: { title: '${label}'`), `judul halaman hilang: ${label}`);
}

// Kelompok menu dan urutan acuan.
for (const title of ['Dokumen', 'Foto & Timemark', 'Data & laporan']) {
  assert(header.includes(`title: '${title}'`), `kelompok navigasi hilang: ${title}`);
}
assert(header.includes("keys: ['download', 'rename', 'doc', 'core', 'check']"));
assert(header.includes("keys: ['process', 'pos', 'photo']"));
assert(header.includes("keys: ['calendar', 'sheet', 'users']"));
assert(header.includes("keys: ['jobs', 'prefs', 'about']"));

// Sidebar dapat diciutkan, tombol nyata, ikon garis, preferensi lama dipertahankan.
assert(header.includes('<aside') && header.includes('aria-label="Navigasi utama"'));
assert(header.includes("localStorage.getItem('sintelis_bento_collapsed')"));
assert(header.includes("localStorage.setItem('sintelis_bento_collapsed'"));
assert(header.includes("aria-expanded={!isCollapsed}"));
assert(header.includes("aria-current={active ? 'page' : undefined}"));
assert(header.includes("aria-label={label}"));
assert(header.includes("fill=\"none\" stroke=\"currentColor\""));
assert(header.includes("type=\"button\""));

// ID internal lama, endpoint, dan tab Timemark dikendalikan dari App.
for (const legacy of ["setMainTab('downloader')", "setMainTab('ocr')", "setMainTab('ubah_tanggal')", "setMainTab('audit_aset')", "setMainTab('timemark')"]) {
  assert(app.includes(legacy), `pemetaan ID lama hilang: ${legacy}`);
}
assert(app.includes("timemarkSubTab, setTimemarkSubTab] = useState('pipeline')"));
assert(app.includes("case 'core': setTimemarkSubTab('correction')"));
assert(app.includes("case 'process': setTimemarkSubTab('pipeline')"));
assert(app.includes("case 'pos': setTimemarkSubTab('gallery')"));
assert(app.includes("case 'photo': setTimemarkSubTab('batch-date')"));
assert(app.includes("case 'calendar': setTimemarkSubTab('schedule')"));
assert(app.includes("case 'sheet': setTimemarkSubTab('export')"));
assert(app.includes("case 'users': setTimemarkSubTab('employee')"));
assert(app.includes('subTab={timemarkSubTab}') && app.includes('onSubTabChange={setTimemarkSubTab}'));
assert(timemark.includes('subTab = null, onSubTabChange = null'));
assert(!timemark.includes("fetch('/api/timemark/audit-personil'"));
assert(!app.includes('onStopAllProcesses'));

// Panel Aktivitas memakai progres & kontrol nyata Task 3.
assert(panels.includes('menuProgress') && panels.includes('timemark_batch'));
assert(panels.includes('Jeda Proses') && panels.includes('Lanjutkan Proses') && panels.includes('Batalkan Rename'));
assert(panels.includes('Hentikan Unduhan') && panels.includes('Batalkan Proses Timemark'));
assert(!panels.includes('onStopAllProcesses'));
assert(app.includes('onCancelDownloader={handleCancelDownloader}'));
assert(app.includes('onCancelTimemark={handleCancelTimemark}'));

// Pengaturan dan Tentang menghormati URL kustom via layanan update bersama.
assert(panels.includes('getStoredUpdateUrl') && panels.includes('setStoredUpdateUrl'));
assert(panels.includes('checkForUpdate({ force: true, urlOverride: trimmed })'));
assert(panels.includes('subscribeUpdate'));
assert(panels.includes('Buka Jendela Pembaruan'));
assert(app.includes('onOpenUpdateModal={() => setShowUpdateModal(true)}'));

// Tema gelap netral + aksen oranye, sidebar responsif tanpa scroll horizontal.
assert(css.includes('--bg-primary: #1c1e22'));
assert(css.includes('--accent: #ff9a54'));
for (const rule of ['.app-sidebar', '.app-sidebar.collapsed', '.sidebar-nav', '.app-topbar', '.workspace-page']) {
  assert(css.includes(rule), `aturan CSS hilang: ${rule}`);
}
assert(css.includes('overflow-x: hidden'));

console.log('test_task9_navigation: PASS');
