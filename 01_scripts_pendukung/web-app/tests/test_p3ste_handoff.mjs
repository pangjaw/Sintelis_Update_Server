// Run with `node 01_scripts_pendukung/web-app/tests/test_p3ste_handoff.mjs`.
// Sintetis: tidak membaca data lapangan dan tidak menjalankan aplikasi.

import assert from 'node:assert/strict';
import {
  pickPdfFiles,
  readPdfFile,
  readPdfPath,
  fileFromDownloadedBytes,
  writeFileToDir,
  createZipBlob,
} from '../src/utils/fsHandler.js';

const bytes = new TextEncoder().encode('%PDF-1.4 fixture handoff');
const path = 'C:\\Contoh\\01-12-2026_UJI.pdf';
const calls = [];
const realFetch = globalThis.fetch;

globalThis.fetch = async (url, options = {}) => {
  const target = String(url);
  calls.push({ target, options });
  if (target.includes('/api/select-files')) {
    return new Response(JSON.stringify({
      items: [{ name: '01-12-2026_UJI.pdf', path, size: bytes.length }],
      token: 'TOKEN-PICKER',
    }), { status: 200 });
  }
  if (target.includes('/api/read-pdf')) {
    if (options.headers?.['X-Sintelis-Desktop'] !== 'TOKEN-PICKER') {
      return new Response('forbidden', { status: 403 });
    }
    return new Response(new Blob([bytes]), { status: 200 });
  }
  if (target.includes('/api/save-file')) {
    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  }
  return realFetch(url, options);
};

// 1. Sesi baru tanpa picker: handoff memakai byte yang sudah diterima.
const handoff = fileFromDownloadedBytes('01-12-2026_UJI.pdf', new Blob([bytes]));
assert.equal(handoff.nativePath, undefined);
const before = calls.length;
const result = await readPdfFile(handoff);
assert.equal(result, handoff);
assert.equal((await result.arrayBuffer()).byteLength, bytes.length);
assert.equal(calls.length, before, 'handoff tidak boleh memanggil /api/read-pdf');

// 3. Simpan hasil handoff ke folder dan ZIP tanpa pembacaan ulang via path.
await writeFileToDir({ isDesktop: true, path: 'C:\\Contoh\\Hasil' }, handoff.name, bytes.buffer);
assert(calls.some(c => c.target.includes('/api/save-file')));
const zip = await createZipBlob([{ name: handoff.name, data: bytes.buffer }]);
assert(zip.size > 0);
assert.equal(calls.filter(c => c.target.includes('/api/read-pdf')).length, 0);

// 2. Sesudah picker: jalur nativePath tetap memakai token izin desktop.
const picked = await pickPdfFiles();
assert.equal(picked[0].path, path);
const pickerFile = {
  name: picked[0].name,
  nativePath: picked[0].path,
  arrayBuffer: async () => (await readPdfPath(picked[0].path)).arrayBuffer(),
};
const readResult = await readPdfFile(pickerFile);
assert.equal((await readResult.arrayBuffer()).byteLength, bytes.length);
const readCall = calls.filter(c => c.target.includes('/api/read-pdf')).at(-1);
assert.equal(readCall.options.headers['X-Sintelis-Desktop'], 'TOKEN-PICKER');

// Tanpa token (atau token salah) tetap ditolak — bukan fallback ke path.
globalThis.fetch = async () => new Response('forbidden', { status: 403 });
await assert.rejects(() => readPdfPath(path), /HTTP 403/);
globalThis.fetch = realFetch;

console.log('Lulus: handoff tanpa picker, izin picker tetap, simpan folder/ZIP tanpa baca ulang.');
