// Run with `node 01_scripts_pendukung/web-app/tests/test_update_service.mjs`.
// Kontrak Task 7: satu permintaan update/check per URL efektif, cache dipakai
// ulang, cek paksa tetap tersedia, URL kustom dihormati, audit tertunda & lazy.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const store = new Map();
globalThis.localStorage = {
  getItem: (key) => (store.has(key) ? store.get(key) : null),
  setItem: (key, value) => store.set(key, String(value)),
  removeItem: (key) => store.delete(key),
};

const calls = [];
let nextResponse = { ok: true, data: { ok: true, updateAvailable: false, currentVersion: '1.0.0', serverVersion: '1.0.0' } };
globalThis.fetch = async (url) => {
  calls.push(String(url));
  if (nextResponse.throw) throw new Error(nextResponse.message || 'offline');
  return {
    ok: nextResponse.ok !== false,
    status: nextResponse.ok === false ? 503 : 200,
    json: async () => nextResponse.data,
  };
};

const svc = await import('../src/utils/updateService.js');

// 1. Dua panggilan bersamaan untuk URL default: satu fetch, hasil sama.
svc.resetUpdateServiceForTests();
calls.length = 0;
nextResponse = { ok: true, data: { ok: true, updateAvailable: true, currentVersion: '1.0.0', serverVersion: '1.0.1', changelog: ['UJI'] } };
const [a, b] = await Promise.all([svc.checkForUpdate(), svc.checkForUpdate()]);
assert.equal(calls.length, 1, 'dua cek bersamaan harus berbagi satu permintaan');
assert.equal(calls[0], '/api/update/check');
assert.deepEqual(a.data, b.data);
assert.equal(svc.getCachedUpdate().serverVersion, '1.0.1');

// 2. Panggilan non-paksa setelah selesai memakai cache (tanpa fetch baru).
await svc.checkForUpdate();
assert.equal(calls.length, 1, 'hasil sukses harus di-cache');

// 3. Cek manual/paksa tetap meminta ulang ke server.
nextResponse = { ok: true, data: { ok: true, updateAvailable: true, currentVersion: '1.0.0', serverVersion: '1.0.2' } };
const forced = await svc.checkForUpdate({ force: true });
assert.equal(calls.length, 2, 'cek paksa harus meminta ulang');
assert.equal(forced.data.serverVersion, '1.0.2');

// 4. URL kustom disimpan, perbedaannya dipakai sebagai kunci cache & query.
const custom = 'https://update.fixture.invalid/version.json';
svc.setStoredUpdateUrl(custom);
svc.resetUpdateServiceForTests();
calls.length = 0;
nextResponse = { ok: true, data: { ok: true, updateAvailable: false, currentVersion: '1.0.0', serverVersion: '1.0.0' } };
await svc.checkForUpdate();
await svc.checkForUpdate();
assert.equal(calls.length, 1, 'URL kustom juga harus dedupe');
assert.equal(calls[0], `/api/update/check?url=${encodeURIComponent(custom)}`);

// 5. Ganti URL efektif → kunci cache berbeda, permintaan baru dengan URL baru.
const other = 'https://update.lain.invalid/version.json';
svc.setStoredUpdateUrl(other);
await svc.checkForUpdate();
assert.equal(calls.length, 2);
assert.equal(calls[1], `/api/update/check?url=${encodeURIComponent(other)}`);
assert.equal(svc.getCachedUpdate(custom).serverVersion, '1.0.0');
assert.equal(svc.getCachedUpdate(other).serverVersion, '1.0.0');

// 6. Kegagalan di-cache per URL dan tidak menggandakan permintaan non-paksa.
svc.resetUpdateServiceForTests();
calls.length = 0;
nextResponse = { throw: true, message: 'mati' };
const failed = await svc.checkForUpdate();
assert.equal(failed.error, 'mati');
await svc.checkForUpdate();
assert.equal(calls.length, 1, 'kegagalan non-paksa tidak diulang terus-menerus');
svc.resetUpdateServiceForTests();
svc.setStoredUpdateUrl('');
store.clear();

// 7. Respons lama lintas URL tidak boleh mengubah state global/subscriber.
const deferredFetch = () => {
  const pending = [];
  globalThis.fetch = (url) => new Promise((resolve, reject) => {
    calls.push(String(url));
    pending.push({ url: String(url), resolve, reject });
  });
  return pending;
};
const okResponse = (data) => ({ ok: true, status: 200, json: async () => data });

const seenStates = [];
const unsubscribeUpdates = svc.subscribeUpdate((state) => {
  seenStates.push({
    url: state.url,
    loading: state.loading,
    serverVersion: state.data?.serverVersion || null,
    error: state.error || null,
  });
});

svc.resetUpdateServiceForTests();
svc.setStoredUpdateUrl('');
calls.length = 0;
seenStates.length = 0;
let pending = deferredFetch();
const oldUrl = 'https://old.invalid';
const newUrl = 'https://new.invalid';
const oldPromise = svc.checkForUpdate({ force: true, urlOverride: oldUrl });
const newPromise = svc.checkForUpdate({ force: true, urlOverride: newUrl });
assert.equal(pending.length, 2, 'kedua URL harus memulai permintaan sendiri');
pending[1].resolve(okResponse({ ok: true, updateAvailable: true, currentVersion: '1.0.0', serverVersion: '2.0.0' }));
await newPromise;
assert.equal(svc.getUpdateState().url, newUrl);
assert.equal(svc.getUpdateState().data.serverVersion, '2.0.0');
seenStates.length = 0;
pending[0].resolve(okResponse({ ok: true, updateAvailable: false, currentVersion: '1.0.0', serverVersion: '1.0.1' }));
await oldPromise;
assert.equal(svc.getUpdateState().url, newUrl, 'URL lama tidak boleh mengembalikan state URL');
assert.equal(svc.getUpdateState().data.serverVersion, '2.0.0', 'data URL lama tidak boleh menimpa URL aktif');
assert.equal(svc.getUpdateState().error, null);
assert.equal(seenStates.length, 0, 'subscriber tidak boleh menerima publikasi URL usang');

// 8. Error URL lama juga tidak boleh mencemari URL aktif yang sudah sukses.
svc.resetUpdateServiceForTests();
calls.length = 0;
pending = deferredFetch();
const oldErrorUrl = 'https://error.invalid';
const okUrl = 'https://ok.invalid';
const oldErrorPromise = svc.checkForUpdate({ force: true, urlOverride: oldErrorUrl });
const okPromise = svc.checkForUpdate({ force: true, urlOverride: okUrl });
pending[1].resolve(okResponse({ ok: true, updateAvailable: false, currentVersion: '1.0.0', serverVersion: '3.0.0' }));
await okPromise;
seenStates.length = 0;
pending[0].reject(new Error('mati'));
const staleErrorEntry = await oldErrorPromise;
assert.equal(staleErrorEntry.error, 'mati');
assert.equal(svc.getUpdateState().url, okUrl);
assert.equal(svc.getUpdateState().data.serverVersion, '3.0.0');
assert.equal(svc.getUpdateState().error, null);
assert.equal(seenStates.length, 0, 'error URL usang tidak boleh mengubah subscriber');

// 9. Urutan A -> B -> A: hasil A yang tertunda tetap sah saat A kembali aktif.
svc.resetUpdateServiceForTests();
calls.length = 0;
pending = deferredFetch();
const urlA = 'https://a.invalid';
const urlB = 'https://b.invalid';
const aFirst = svc.checkForUpdate({ force: true, urlOverride: urlA });
const bFirst = svc.checkForUpdate({ force: true, urlOverride: urlB });
pending[1].resolve(okResponse({ ok: true, updateAvailable: false, currentVersion: '1.0.0', serverVersion: 'B-1', downloadUrl: 'https://b.invalid/app.exe' }));
await bFirst;
const aSecond = svc.checkForUpdate({ force: true, urlOverride: urlA });
assert.equal(pending.length, 2, 'kembali ke A memakai permintaan A yang masih berjalan');
pending[0].resolve(okResponse({ ok: true, updateAvailable: true, currentVersion: '1.0.0', serverVersion: 'A-1', downloadUrl: 'https://a.invalid/app.exe' }));
await aFirst;
await aSecond;
assert.equal(svc.getUpdateState().url, urlA);
assert.equal(svc.getUpdateState().data.serverVersion, 'A-1');
assert.equal(svc.getCachedUpdate(urlA).downloadUrl, 'https://a.invalid/app.exe');

// 10. Ganti server aktif menghapus data lama dari state/subscriber.
svc.resetUpdateServiceForTests();
svc.setStoredUpdateUrl(urlA);
svc.resetUpdateServiceForTests();
calls.length = 0;
nextResponse = { ok: true, data: { ok: true, updateAvailable: true, currentVersion: '1.0.0', serverVersion: 'A-2', downloadUrl: 'https://a.invalid/app.exe' } };
globalThis.fetch = async (url) => {
  calls.push(String(url));
  return okResponse(nextResponse.data);
};
await svc.checkForUpdate({ force: true });
assert.equal(svc.getUpdateState().data.serverVersion, 'A-2');
seenStates.length = 0;
svc.setStoredUpdateUrl(urlB);
assert.equal(svc.getUpdateState().url, urlB);
assert.equal(svc.getUpdateState().data, null, 'data server lama tidak boleh tertinggal');
assert.equal(svc.getUpdateState().error, null);
assert.ok(seenStates.length >= 1 && seenStates.at(-1).url === urlB && seenStates.at(-1).serverVersion === null);
unsubscribeUpdates();

svc.resetUpdateServiceForTests();
svc.setStoredUpdateUrl('');
store.clear();

// 11. Audit aset hanya dihitung saat panel aktif; gambar galeri memakai lazy loading & modal menjaga URL aktif.
const audit = readFileSync(new URL('../src/components/AssetAuditPanel.jsx', import.meta.url), 'utf8');
assert.match(audit, /if \(!active\) return EMPTY_AUDIT;/);

const modal = readFileSync(new URL('../src/components/UpdateModal.jsx', import.meta.url), 'utf8');
assert.match(modal, /updateDataUrl !== activeUrl/);
assert.match(modal, /getEffectiveUpdateUrl\(\) !== startUrl/);
assert.match(modal, /checkSeqRef\.current/);

const gallery = readFileSync(new URL('../src/components/timemark/GalleryPanel.jsx', import.meta.url), 'utf8');
const imgCount = (gallery.match(/<img\b/g) || []).length;
const lazyCount = (gallery.match(/loading="lazy"/g) || []).length;
assert.ok(imgCount > 0, 'GalleryPanel harus memiliki gambar');
assert.equal(lazyCount, imgCount, 'semua gambar GalleryPanel harus lazy loading');

const app = readFileSync(new URL('../src/App.jsx', import.meta.url), 'utf8');
assert.match(app, /active=\{mainTab === 'audit_aset'\}/);
assert.match(app, /active=\{mainTab === 'ocr' && activeTab === 'audit'\}/);
assert.doesNotMatch(app, /fetch\('\/api\/update\/check/);

console.log('test_update_service: PASS');
