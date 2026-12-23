import { useEffect, useRef, useState } from 'react';
import {
  DEFAULT_UPDATE_URL,
  checkForUpdate,
  getCachedUpdateResult,
  getEffectiveUpdateUrl,
  getStoredUpdateUrl,
  setStoredUpdateUrl,
  subscribeUpdate,
} from '../utils/updateService';

const clampPercent = (value) => Math.max(0, Math.min(100, Number(value) || 0));
const SIDEBAR_KEY = 'sintelis_bento_collapsed';
const KEEP_POS_KEY = 'sintelis_keep_timemark_pos';
const AUTO_LOG_KEY = 'sintelis_auto_open_conflict_log';

function readBoolPref(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    if (raw === null) return fallback;
    return raw !== '0' && raw !== 'false';
  } catch (_) {
    return fallback;
  }
}

function writeBoolPref(key, value) {
  try {
    localStorage.setItem(key, value ? '1' : '0');
  } catch (_) {}
}

function readSidebarCollapsed() {
  try {
    const raw = localStorage.getItem(SIDEBAR_KEY);
    return raw === null ? false : Boolean(JSON.parse(raw));
  } catch (_) {
    return false;
  }
}

function readRecentFolders() {
  try {
    const stored = JSON.parse(localStorage.getItem('sintelis.timemark.groups') || '{}');
    const groups = stored?.groups || {};
    const list = [groups.source, groups.target, groups.foto, groups.simpan, groups.schedule]
      .map(v => String(v || '').trim())
      .filter(Boolean);
    return [...new Set(list)];
  } catch (_) {
    return [];
  }
}

// =============================================================================
// Aktivitas — memakai progres dan kontrol riil Task 3 (tanpa polling baru).
// =============================================================================
export function ActivityPanel({
  menuProgress = {},
  processing = false,
  paused = false,
  progress = { current: 0, total: 0 },
  onPause,
  onResume,
  onCancel,
  onCancelDownloader,
  onCancelTimemark,
  onNavigate,
}) {
  const [pending, setPending] = useState('');
  const [actionError, setActionError] = useState('');

  const ocrState = menuProgress.ocr || {
    running: processing,
    current: progress.current || 0,
    total: progress.total || 0,
    percentage: progress.total > 0 ? Math.min(100, Math.round((progress.current / progress.total) * 100)) : 0,
  };

  const runAction = async (name, fn) => {
    if (typeof fn !== 'function') return;
    setPending(name);
    setActionError('');
    try {
      await fn();
    } catch (err) {
      setActionError(err?.message || String(err));
    } finally {
      setPending('');
    }
  };

  const openButton = (job) => (
    <button type="button" className="btn btn-secondary" onClick={() => onNavigate?.(job.page)}>
      Buka {job.label}
    </button>
  );

  const jobs = [
    {
      id: 'ocr',
      label: 'Rename PDF',
      page: 'rename',
      detail: ocrState.total > 0 ? `${ocrState.current || 0} / ${ocrState.total} berkas` : 'Pemrosesan berkas Rename PDF',
      state: ocrState,
      controls: ocrState.running ? (
        <>
          {!paused ? (
            <button type="button" className="btn btn-secondary" onClick={onPause}>Jeda Proses</button>
          ) : (
            <button type="button" className="btn btn-secondary" onClick={onResume}>Lanjutkan Proses</button>
          )}
          <button type="button" className="btn btn-danger" onClick={onCancel}>Batalkan Rename</button>
          {openButton({ page: 'rename', label: 'Rename PDF' })}
        </>
      ) : openButton({ page: 'rename', label: 'Rename PDF' }),
    },
    {
      id: 'downloader',
      label: 'Unduh Checklist P3-STE',
      page: 'download',
      state: menuProgress.downloader,
      detail: menuProgress.downloader
        ? `${menuProgress.downloader.current ?? 0} / ${menuProgress.downloader.total ?? 0} PDF`
        : 'Pengunduhan checklist P3-STE',
      controls: menuProgress.downloader?.running ? (
        <>
          <button
            type="button"
            className="btn btn-danger"
            disabled={pending === 'downloader'}
            onClick={() => runAction('downloader', onCancelDownloader)}
          >
            {pending === 'downloader' ? 'Menghentikan...' : 'Hentikan Unduhan'}
          </button>
          {openButton({ page: 'download', label: 'Unduh Checklist P3-STE' })}
        </>
      ) : openButton({ page: 'download', label: 'Unduh Checklist P3-STE' }),
    },
    {
      id: 'timemark',
      label: 'Proses Timemark',
      page: 'process',
      state: menuProgress.timemark,
      detail: menuProgress.timemark?.total > 0
        ? `${menuProgress.timemark.current ?? 0} / ${menuProgress.timemark.total} item`
        : 'Pipeline Timemark',
      controls: menuProgress.timemark?.running ? (
        <>
          <button
            type="button"
            className="btn btn-danger"
            disabled={pending === 'timemark'}
            onClick={() => runAction('timemark', onCancelTimemark)}
          >
            {pending === 'timemark' ? 'Membatalkan...' : 'Batalkan Proses Timemark'}
          </button>
          {openButton({ page: 'process', label: 'Proses Timemark' })}
        </>
      ) : openButton({ page: 'process', label: 'Proses Timemark' }),
    },
    {
      id: 'timemark_batch',
      label: 'Editor Tanggal Per Foto',
      page: 'photo',
      state: menuProgress.timemark_batch,
      detail: menuProgress.timemark_batch?.total > 0
        ? `${menuProgress.timemark_batch.current ?? 0} / ${menuProgress.timemark_batch.total} foto`
        : 'Pembaruan tanggal foto',
      controls: menuProgress.timemark_batch?.running ? (
        <>
          <span className="workspace-hint">Kendali proses ada di Editor Tanggal Per Foto.</span>
          <button type="button" className="btn btn-secondary" onClick={() => onNavigate?.('photo')}>
            Buka Editor Tanggal Per Foto
          </button>
        </>
      ) : openButton({ page: 'photo', label: 'Editor Tanggal Per Foto' }),
    },
  ];

  const activeCount = jobs.filter(job => job.state?.running).length;

  return (
    <section className="workspace-page has-split" aria-label="Aktivitas">
      {actionError && <div className="message error" role="alert">{actionError}</div>}

      <div className="workspace-split">
        <div className="workspace-center stack">
          <div className="workspace-section-row">
            <h3 className="workspace-section-title">Pekerjaan saat ini</h3>
            <span className="workspace-badge" role="status">{activeCount} proses aktif</span>
          </div>
          {jobs.map(job => {
            const st = job.state;
            const running = Boolean(st?.running);
            const pct = clampPercent(st?.percentage);
            return (
              <article key={job.id} className={`activity-job${running ? ' running' : ''}`} data-job={job.id}>
                <div className="activity-job-head">
                  <h3>{job.label}</h3>
                  <span className="activity-percent" aria-label={`Progres ${job.label}`}>
                    {st ? `${pct}%` : '-'}
                  </span>
                </div>
                <progress value={pct} max="100" aria-label={`Progres ${job.label}`} />
                <div className="activity-job-meta">
                  <span>{st?.total > 0 ? `${st.current ?? 0} / ${st.total}` : job.detail}</span>
                  <span className={`activity-status${running ? ' running' : ''}`}>
                    {running ? (job.id === 'ocr' && paused ? 'Dijeda' : 'Sedang berjalan') : 'Tidak berjalan'}
                  </span>
                </div>
                <div className="workspace-row activity-controls">
                  {job.controls}
                </div>
              </article>
            );
          })}
        </div>

        <aside className="workspace-side stack" aria-label="Ringkasan aktivitas">
          <div>
            <h3>Ringkasan</h3>
            <p className="workspace-hint">Angka diambil dari progres aktual tiap menu tanpa pemeriksaan tambahan.</p>
          </div>
          <hr className="workspace-divider" />
          <div className="workspace-kv">
            <span>Proses aktif</span>
            <strong>{activeCount}</strong>
          </div>
          <div className="workspace-kv">
            <span>Jenis pekerjaan</span>
            <strong>{jobs.length}</strong>
          </div>
          <div>
            <h3>Kendali mandiri</h3>
            <p className="workspace-hint">
              Menghentikan satu pekerjaan hanya memengaruhi menu tersebut. Rename PDF, unduhan P3-STE,
              dan Timemark tetap dapat berjalan bersamaan.
            </p>
          </div>
        </aside>
      </div>
    </section>
  );
}

// =============================================================================
// Pengaturan — ruang kerja, preferensi nyata, dan URL server pembaruan kustom.
// =============================================================================
export function SettingsPanel({ currentVersion = 'v1.8.0', activePreset = '' }) {
  const [urlInput, setUrlInput] = useState(() => getStoredUpdateUrl() || DEFAULT_UPDATE_URL);
  const [updateState, setUpdateState] = useState({
    data: null,
    error: null,
    loading: false,
    url: getEffectiveUpdateUrl(),
  });
  const [message, setMessage] = useState('');
  const [checking, setChecking] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => readSidebarCollapsed());
  const [keepPos, setKeepPos] = useState(() => readBoolPref(KEEP_POS_KEY, true));
  const [autoLog, setAutoLog] = useState(() => readBoolPref(AUTO_LOG_KEY, true));
  const checkSeqRef = useRef(0);

  useEffect(() => subscribeUpdate((state) => setUpdateState(state)), []);

  useEffect(() => {
    const sync = (event) => {
      if (event?.detail && typeof event.detail.collapsed === 'boolean') {
        setSidebarCollapsed(event.detail.collapsed);
      }
    };
    window.addEventListener('sintelis:sidebar-collapsed-changed', sync);
    return () => window.removeEventListener('sintelis:sidebar-collapsed-changed', sync);
  }, []);

  const effectiveUrl = updateState?.url || getEffectiveUpdateUrl();
  const storedCustom = getStoredUpdateUrl();
  const recentFolders = readRecentFolders();

  const validateUrl = (value) => {
    const trimmed = String(value || '').trim();
    if (trimmed && !/^https?:\/\//i.test(trimmed)) {
      setMessage('URL server harus diawali http:// atau https://');
      return null;
    }
    return trimmed;
  };

  const toggleSidebarNow = () => {
    const next = !readSidebarCollapsed();
    try { localStorage.setItem(SIDEBAR_KEY, JSON.stringify(next)); } catch (_) {}
    window.dispatchEvent(new CustomEvent('sintelis:sidebar-collapsed-changed', { detail: { collapsed: next } }));
    setSidebarCollapsed(next);
  };

  const handleSavePreferences = () => {
    try { localStorage.setItem(SIDEBAR_KEY, JSON.stringify(sidebarCollapsed)); } catch (_) {}
    window.dispatchEvent(new CustomEvent('sintelis:sidebar-collapsed-changed', { detail: { collapsed: sidebarCollapsed } }));
    writeBoolPref(KEEP_POS_KEY, keepPos);
    writeBoolPref(AUTO_LOG_KEY, autoLog);
    setMessage('Pengaturan ruang kerja disimpan.');
  };

  const handleSave = () => {
    const trimmed = validateUrl(urlInput);
    if (trimmed === null) return;
    checkSeqRef.current += 1;
    setChecking(false);
    setStoredUpdateUrl(trimmed);
    setMessage(trimmed ? 'URL server kustom disimpan. Cek otomatis dan manual memakai URL ini.' : 'URL dikosongkan; aplikasi kembali memakai server pembaruan bawaan.');
  };

  const handleSaveAndCheck = async () => {
    const trimmed = validateUrl(urlInput);
    if (trimmed === null) return;
    const seq = ++checkSeqRef.current;
    setStoredUpdateUrl(trimmed);
    setChecking(true);
    setMessage('Memeriksa pembaruan...');
    const entry = await checkForUpdate({ force: true, urlOverride: trimmed });
    if (seq !== checkSeqRef.current || entry?.url !== getEffectiveUpdateUrl()) return;
    setChecking(false);
    if (entry?.error) {
      setMessage(`Gagal memeriksa pembaruan: ${entry.error}`);
    } else {
      const data = entry?.data || {};
      const latest = data.serverVersion || data.latestVersion || '-';
      setMessage(data.updateAvailable
        ? `Versi baru tersedia: v${latest}.`
        : `Aplikasi sudah terkini (server v${latest}).`);
    }
  };

  const resetToDefault = () => {
    checkSeqRef.current += 1;
    setChecking(false);
    setUrlInput(DEFAULT_UPDATE_URL);
    setStoredUpdateUrl('');
    setMessage('URL kustom dihapus; memakai server pembaruan bawaan.');
  };

  return (
    <section className="workspace-page has-split" aria-label="Pengaturan">
      <div className="workspace-split">
        <div className="workspace-center stack">
          <div className="workspace-block stack">
            <div className="workspace-section-row">
              <h3 className="workspace-section-title">Tampilan ruang kerja</h3>
              <span className="workspace-hint">
                {sidebarCollapsed ? 'Navigasi kiri sedang diciutkan.' : 'Navigasi kiri sedang terbuka.'}
              </span>
            </div>
            <div className="workspace-row">
              <button type="button" className="btn btn-secondary" onClick={toggleSidebarNow}>
                Buka / ciutkan navigasi
              </button>
              <span className="workspace-hint">Versi {currentVersion} · Profil {activePreset || 'Belum dimuat'}</span>
            </div>
          </div>

          <hr className="workspace-divider" />

          <div className="workspace-block stack">
            <h3 className="workspace-block-title">Folder yang terakhir digunakan</h3>
            {recentFolders.length > 0 ? (
              <div className="workspace-folder-list">
                {recentFolders.map((folder, idx) => (
                  <div className="workspace-folder-row" key={`${folder}-${idx}`}>
                    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <path d="M2 5h8l2 3h10v12H2zM2 10h20" />
                    </svg>
                    <span className="path">{folder}</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="workspace-hint">Belum ada folder tersimpan dari sesi sebelumnya.</p>
            )}
            <p className="workspace-hint">Daftar berasal dari lokasi Timemark yang tersimpan di perangkat ini.</p>
          </div>

          <hr className="workspace-divider" />

          <div className="workspace-block stack">
            <h3 className="workspace-block-title">Server Pembaruan</h3>
            <p className="workspace-hint">
              URL kustom berlaku untuk cek otomatis saat aplikasi dibuka dan cek manual di jendela pembaruan.
            </p>
            <label className="workspace-field">
              <span>Alamat URL Server Update</span>
              <input
                type="text"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                placeholder={DEFAULT_UPDATE_URL}
                aria-label="Alamat URL server update"
                spellCheck="false"
              />
            </label>
            <div className="workspace-row">
              <button type="button" className="btn btn-primary" disabled={checking} onClick={handleSaveAndCheck}>
                {checking ? 'Memeriksa...' : 'Simpan URL & Periksa'}
              </button>
              <button type="button" className="btn btn-secondary" disabled={checking} onClick={handleSave}>
                Simpan URL
              </button>
              <button type="button" className="btn btn-secondary" onClick={resetToDefault}>
                Pakai Server Bawaan
              </button>
            </div>
            {message && <div className="message info" role="status">{message}</div>}
            <div className="workspace-kv">
              <span>URL efektif</span>
              <strong>{effectiveUrl}</strong>
            </div>
            <div className="workspace-kv">
              <span>Status URL</span>
              <strong>{storedCustom ? 'Kustom' : 'Bawaan'}</strong>
            </div>
            {updateState?.error && !updateState?.data && (
              <div className="message error" role="status">Tidak dapat terhubung ke server pembaruan: {updateState.error}</div>
            )}
          </div>
        </div>

        <aside className="workspace-side stack" aria-label="Preferensi">
          <h3>Preferensi</h3>
          <div className="workspace-field">
            <span>Tema</span>
            <strong className="workspace-static">Gelap netral · aksen oranye</strong>
          </div>
          <label className="workspace-check">
            <input
              type="checkbox"
              checked={sidebarCollapsed}
              onChange={(e) => setSidebarCollapsed(e.target.checked)}
            />
            <span>Ciutkan navigasi kiri</span>
          </label>
          <label className="workspace-check">
            <input
              type="checkbox"
              checked={keepPos}
              onChange={(e) => setKeepPos(e.target.checked)}
            />
            <span>Pertahankan posisi tanggal terakhir</span>
          </label>
          <label className="workspace-check">
            <input
              type="checkbox"
              checked={autoLog}
              onChange={(e) => setAutoLog(e.target.checked)}
            />
            <span>Buka log saat ada konflik</span>
          </label>
          <p className="workspace-hint">
            Posisi tanggal dipakai bersama Editor Posisi Tanggal per File dan Editor Tanggal Per Foto.
          </p>
          <button type="button" className="btn btn-primary" onClick={handleSavePreferences}>
            Simpan pengaturan
          </button>
        </aside>
      </div>
    </section>
  );
}

// =============================================================================
// Tentang & Pembaruan — versi ringkas, URL kustom, dan modal pembaruan bersama.
// =============================================================================
export function AboutPanel({
  currentVersion = 'v1.8.0',
  serverVersion = null,
  updateAvailable = false,
  activePreset = '',
  onOpenUpdateModal,
}) {
  const [updateState, setUpdateState] = useState(() => {
    const cached = getCachedUpdateResult();
    return {
      data: cached?.data || null,
      error: cached?.error || null,
      loading: false,
      url: getEffectiveUpdateUrl(),
    };
  });
  const [checking, setChecking] = useState(false);
  const [message, setMessage] = useState('');
  const checkSeqRef = useRef(0);

  useEffect(() => subscribeUpdate((state) => setUpdateState(state)), []);

  const effectiveUrl = updateState?.url || getEffectiveUpdateUrl();
  const data = updateState?.data;
  const latestVersion = data?.serverVersion || data?.latestVersion || serverVersion;
  const hasUpdate = Boolean(data?.updateAvailable ?? updateAvailable);

  const handleCheck = async () => {
    const seq = ++checkSeqRef.current;
    setChecking(true);
    setMessage('');
    const entry = await checkForUpdate({ force: true });
    if (seq !== checkSeqRef.current || entry?.url !== getEffectiveUpdateUrl()) return;
    setChecking(false);
    if (entry?.error) {
      setMessage(`Gagal memeriksa pembaruan: ${entry.error}`);
    } else {
      setMessage('Pemeriksaan pembaruan selesai.');
    }
  };

  return (
    <section className="workspace-page" aria-label="Tentang &amp; Pembaruan">
      <div className="about-card stack">
        <h2>Sintelis Utility</h2>
        <p className="about-sub">Resor Sintelis 1.21 Bogor</p>
        <hr className="workspace-divider" />
        <p className="about-facts">
          <span>Versi terpasang <strong>{currentVersion}</strong></span>
          <span>Versi server <strong>{latestVersion ? `v${String(latestVersion).replace(/^v/i, '')}` : '-'}</strong></span>
          <span>Status <strong className={hasUpdate ? 'accent' : 'ok'}>{hasUpdate ? 'Pembaruan tersedia' : 'Terkini'}</strong></span>
        </p>
        <div className="workspace-kv">
          <span>Server pembaruan</span>
          <strong className="about-url">{effectiveUrl}</strong>
        </div>
        <div className="workspace-row">
          <button type="button" className="btn btn-primary" onClick={onOpenUpdateModal}>
            Buka Jendela Pembaruan
          </button>
          <button type="button" className="btn btn-secondary" disabled={checking} onClick={handleCheck}>
            {checking ? 'Memeriksa...' : 'Periksa Pembaruan'}
          </button>
        </div>
        {message && <div className="message info" role="status">{message}</div>}
        {updateState?.error && !data && (
          <div className="message error" role="status">Tidak dapat terhubung ke server pembaruan: {updateState.error}</div>
        )}
        <p className="workspace-hint">
          Aplikasi desktop lokal untuk penamaan ceklis PDF, unduhan P3-STE, pemrosesan Timemark,
          editor dokumen, dan pelaporan data lapangan. Berkas asli tetap utuh.
        </p>
      </div>
    </section>
  );
}
