// =============================================================================
// updateService.js — Shared update check cache/dedupe per effective URL
// =============================================================================
// Semua komponen (App, UpdateBanner, UpdateModal, halaman Tentang) memakai
// layanan ini agar satu URL efektif hanya memicu satu permintaan /api/update/check
// pada saat mount. Cek manual/berpaksa tetap tersedia lewat `force: true`.
// Respons untuk URL yang sudah tidak aktif tidak boleh memengaruhi state global.

export const DEFAULT_UPDATE_URL = 'https://update.sintelboo.my.id/version.json';
export const UPDATE_URL_STORAGE_KEY = 'sintelis_update_server_url';

const resultCache = new Map(); // effectiveUrl -> { data, error, timestamp, url }
const inflight = new Map(); // effectiveUrl -> Promise
const listeners = new Set();

let activeUrl = getEffectiveUpdateUrl();

function safeStorageGet() {
  try {
    return (localStorage.getItem(UPDATE_URL_STORAGE_KEY) || '').trim();
  } catch (_) {
    return '';
  }
}

function safeStorageSet(url) {
  const value = String(url || '').trim();
  try {
    if (value) localStorage.setItem(UPDATE_URL_STORAGE_KEY, value);
    else localStorage.removeItem(UPDATE_URL_STORAGE_KEY);
  } catch (_) {}
}

export function getStoredUpdateUrl() {
  return safeStorageGet();
}

export function getEffectiveUpdateUrl(rawUrl = safeStorageGet()) {
  return String(rawUrl || '').trim() || DEFAULT_UPDATE_URL;
}

export function setStoredUpdateUrl(url) {
  safeStorageSet(url);
  activeUrl = getEffectiveUpdateUrl();
  const cached = resultCache.get(activeUrl) || null;
  const pending = inflight.get(activeUrl) || null;
  publish({
    data: cached?.data || null,
    error: cached?.error || null,
    loading: Boolean(pending),
    url: activeUrl,
    storedUrl: safeStorageGet(),
  });
  if (pending) {
    pending.then((entry) => {
      if (activeUrl !== entry.url) return;
      publish({
        data: entry.data || null,
        error: entry.error || null,
        loading: false,
        url: activeUrl,
        storedUrl: safeStorageGet(),
      });
    });
  }
}

let currentState = {
  data: null,
  error: null,
  loading: false,
  url: activeUrl,
  storedUrl: safeStorageGet(),
};

function publish(patch) {
  currentState = { ...currentState, ...patch };
  for (const listener of listeners) {
    try {
      listener(currentState);
    } catch (_) {}
  }
}

export function subscribeUpdate(listener) {
  if (typeof listener !== 'function') return () => {};
  listeners.add(listener);
  listener(currentState);
  return () => listeners.delete(listener);
}

export function getUpdateState() {
  return currentState;
}

// Hasil terakhir (sukses maupun gagal) untuk URL efektif tertentu.
export function getCachedUpdateResult(rawUrl) {
  const effective = getEffectiveUpdateUrl(rawUrl === undefined ? safeStorageGet() : rawUrl);
  return resultCache.get(effective) || null;
}

export function getCachedUpdate(rawUrl) {
  const entry = getCachedUpdateResult(rawUrl);
  return entry?.data || null;
}

function startRequest(effective, stored) {
  const existing = inflight.get(effective);
  if (existing) return existing;

  const query = stored ? `?url=${encodeURIComponent(stored)}` : '';
  const promise = fetch(`/api/update/check${query}`)
    .then(async (res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const entry = { data, error: null, timestamp: Date.now(), url: effective };
      resultCache.set(effective, entry);
      return entry;
    })
    .catch((err) => {
      const message = err?.message || 'Tidak dapat terhubung ke server pembaruan.';
      const entry = { data: null, error: message, timestamp: Date.now(), url: effective };
      resultCache.set(effective, entry);
      return entry;
    })
    .finally(() => {
      if (inflight.get(effective) === promise) inflight.delete(effective);
    });

  inflight.set(effective, promise);
  return promise;
}

export function checkForUpdate({ force = false, urlOverride = undefined } = {}) {
  const explicit = urlOverride !== undefined && urlOverride !== null ? String(urlOverride).trim() : null;
  const stored = explicit === null ? safeStorageGet() : explicit;
  const effective = getEffectiveUpdateUrl(stored);
  const switching = activeUrl !== effective;
  activeUrl = effective;

  const cached = resultCache.get(effective);
  if (!force && cached) {
    publish({
      data: cached.data || null,
      error: cached.error || null,
      loading: false,
      url: effective,
      storedUrl: stored,
    });
    return Promise.resolve(cached);
  }

  const promise = startRequest(effective, stored);
  publish({
    ...(switching ? { data: cached?.data || null, error: cached?.error || null } : { error: null }),
    loading: true,
    url: effective,
    storedUrl: stored,
  });

  promise.then((entry) => {
    if (activeUrl !== effective) return;
    publish({
      data: entry.data || null,
      error: entry.error || null,
      loading: false,
      url: effective,
      storedUrl: stored,
    });
  });

  return promise;
}

// Untuk pengujian: bersihkan cache/inflight tanpa menyentuh localStorage.
export function resetUpdateServiceForTests() {
  resultCache.clear();
  inflight.clear();
  activeUrl = getEffectiveUpdateUrl();
  publish({
    data: null,
    error: null,
    loading: false,
    url: activeUrl,
    storedUrl: safeStorageGet(),
  });
}
