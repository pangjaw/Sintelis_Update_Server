import { useState, useEffect, useRef } from 'react';
import {
  DEFAULT_UPDATE_URL,
  checkForUpdate,
  getCachedUpdateResult,
  getEffectiveUpdateUrl,
  getStoredUpdateUrl,
  setStoredUpdateUrl,
} from '../utils/updateService';

export default function UpdateModal({ isOpen, onClose }) {
  const [serverUrl, setServerUrl] = useState(() => {
    return getStoredUpdateUrl() || DEFAULT_UPDATE_URL;
  });
  const [showSettings, setShowSettings] = useState(false);

  const [updateData, setUpdateData] = useState(null);
  const [updateDataUrl, setUpdateDataUrl] = useState(null);
  const [loadingCheck, setLoadingCheck] = useState(false);
  const [downloadProgress, setDownloadProgress] = useState({ percent: 0, downloaded: 0, status: 'idle' });
  const [isApplying, setIsApplying] = useState(false);
  const checkSeqRef = useRef(0);
  const pollTimerRef = useRef(null);

  const clearPollTimer = () => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  useEffect(() => {
    clearPollTimer();
    if (!isOpen) return;
    const stored = getStoredUpdateUrl();
    const shown = stored || DEFAULT_UPDATE_URL;
    setServerUrl(shown);
    setDownloadProgress({ percent: 0, downloaded: 0, status: 'idle' });
    clearPollTimer();
    const cached = getCachedUpdateResult(shown);
    if (cached) {
      setUpdateData(cached.data || (cached.error ? { error: cached.error, offline: true } : null));
      setUpdateDataUrl(cached.url || shown);
      setLoadingCheck(false);
    } else {
      checkUpdate(false, shown);
    }
  }, [isOpen]);

  useEffect(() => () => clearPollTimer(), []);

  // Otomatis pasang pembaruan dan restart saat download selesai (status === 'ready')
  useEffect(() => {
    let timerId;
    if (downloadProgress.status === 'ready' && !isApplying) {
      timerId = setTimeout(() => {
        handleApplyUpdate();
      }, 1500);
    }
    return () => {
      if (timerId) clearTimeout(timerId);
    };
  }, [downloadProgress.status, isApplying]);

  const checkUpdate = async (force = false, overrideUrl = null) => {
    const seq = ++checkSeqRef.current;
    const target = overrideUrl !== null ? overrideUrl : serverUrl;
    setLoadingCheck(true);
    try {
      const entry = await checkForUpdate({ force, urlOverride: target });
      if (seq !== checkSeqRef.current) return;
      if (entry?.data) {
        setUpdateData(entry.data);
        setUpdateDataUrl(entry.url || getEffectiveUpdateUrl(target));
      } else if (entry?.error) {
        setUpdateData({ error: entry.error, offline: true });
        setUpdateDataUrl(entry.url || getEffectiveUpdateUrl(target));
      }
    } catch (e) {
      if (seq === checkSeqRef.current) setUpdateData({ error: e.message, offline: true });
    } finally {
      if (seq === checkSeqRef.current) setLoadingCheck(false);
    }
  };

  const handleSaveUrl = (newUrl) => {
    checkSeqRef.current += 1;
    clearPollTimer();
    setServerUrl(newUrl);
    setStoredUpdateUrl(newUrl);
    setUpdateData(null);
    setUpdateDataUrl(null);
    setDownloadProgress({ percent: 0, downloaded: 0, status: 'idle' });
  };

  const handleSaveAndCheck = () => {
    handleSaveUrl(serverUrl);
    checkUpdate(true, getEffectiveUpdateUrl(serverUrl));
  };

  const handleStartDownload = async () => {
    if (!updateData || !updateData.downloadUrl) return;
    const activeUrl = getEffectiveUpdateUrl();
    const activeCached = getCachedUpdateResult(activeUrl);
    if (updateDataUrl !== activeUrl || !activeCached?.data || activeCached.data.downloadUrl !== updateData.downloadUrl) {
      setUpdateData({ error: 'Server pembaruan aktif berubah. Periksa ulang sebelum mengunduh.', offline: true });
      setUpdateDataUrl(activeUrl);
      return;
    }
    const startUrl = activeUrl;
    try {
      clearPollTimer();
      setDownloadProgress({ percent: 1, downloaded: 0, status: 'downloading' });
      await fetch('/api/update/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ downloadUrl: updateData.downloadUrl })
      });
      if (getEffectiveUpdateUrl() !== startUrl) {
        setDownloadProgress({ percent: 0, downloaded: 0, status: 'idle' });
        setUpdateData({ error: 'Server pembaruan aktif berubah saat unduhan dimulai. Periksa ulang.', offline: true });
        setUpdateDataUrl(getEffectiveUpdateUrl());
        return;
      }

      pollTimerRef.current = setInterval(async () => {
        if (!isOpen || getEffectiveUpdateUrl() !== startUrl) {
          clearPollTimer();
          if (getEffectiveUpdateUrl() !== startUrl) {
            setDownloadProgress({ percent: 0, downloaded: 0, status: 'idle' });
            setUpdateData({ error: 'Server pembaruan aktif berubah saat mengunduh. Periksa ulang.', offline: true });
            setUpdateDataUrl(getEffectiveUpdateUrl());
          }
          return;
        }
        try {
          const res = await fetch('/api/update/progress');
          if (res.ok) {
            const data = await res.json();
            if (getEffectiveUpdateUrl() !== startUrl) return;
            setDownloadProgress({
              percent: data.percent || 0,
              downloaded: data.downloaded_bytes || 0,
              status: data.status
            });
            if (data.status === 'ready' || data.status === 'error') {
              clearPollTimer();
            }
          }
        } catch {
          clearPollTimer();
        }
      }, 500);
    } catch (err) {
      alert('Gagal memulai unduhan: ' + err.message);
    }
  };

  const handleApplyUpdate = async () => {
    if (isApplying) return;
    setIsApplying(true);
    try {
      await fetch('/api/update/apply', { method: 'POST' });
    } catch (err) {
      // Pemutusan koneksi HTTP adalah wajar karena aplikasi keluar untuk digantikan proses baru
      console.log('Update apply trigger sent:', err);
    }
  };

  if (!isOpen) return null;

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0,0,0,0.75)',
        backdropFilter: 'blur(4px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 9999
      }}
      onClick={(e) => {
        // Jangan izinkan tutup modal jika sedang memasang pembaruan
        if (!isApplying && e.target === e.currentTarget) onClose();
      }}
    >
      <style>{`
        @keyframes sintelis-spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
        @keyframes sintelis-pulse {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.85; transform: scale(1.02); }
        }
      `}</style>
      <div style={{ width: '520px', background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '14px', padding: '1.5rem', boxShadow: '0 25px 50px -12px rgba(0,0,0,0.7)' }}>
        
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.25rem' }}>
          <h2 style={{ fontSize: '1.25rem', fontWeight: 700, color: 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <span>🚀</span> Pembaruan Aplikasi Sintelis Utility
          </h2>
          {!isApplying && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <button
                type="button"
                onClick={() => checkUpdate(true)}
                disabled={loadingCheck}
                style={{ background: 'none', border: '1px solid var(--border-color)', color: 'var(--text-secondary)', borderRadius: '6px', padding: '0.25rem 0.6rem', fontSize: '0.78rem', cursor: loadingCheck ? 'default' : 'pointer' }}
                title="Periksa ulang pembaruan dari server"
              >
                {loadingCheck ? 'Memeriksa...' : 'Periksa Ulang'}
              </button>
              <button onClick={onClose} style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', fontSize: '1.25rem', cursor: 'pointer' }} title="Tutup">
                ✕
              </button>
            </div>
          )}
        </div>

        {/* Content */}
        {isApplying ? (
          <div style={{ textAlign: 'center', padding: '2.5rem 1rem', background: 'var(--bg-secondary)', borderRadius: '10px', border: '1px solid var(--border-color)' }}>
            <div style={{ fontSize: '3rem', marginBottom: '1rem', display: 'inline-block', animation: 'sintelis-spin 1.5s linear infinite' }}>
              ⚙️
            </div>
            <div style={{ fontSize: '1.15rem', fontWeight: 700, color: 'var(--accent)', marginBottom: '0.5rem' }}>
              Memasang Pembaruan & Memuat Ulang...
            </div>
            <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', lineHeight: 1.6, maxWidth: '380px', margin: '0 auto' }}>
              Aplikasi sedang menimpa berkas biner dan akan membuka kembali versi terbaru secara otomatis dalam beberapa detik.
              <br />
              <span style={{ fontSize: '0.78rem', color: '#e2e8f0', marginTop: '0.5rem', display: 'inline-block' }}>
                Mohon tidak menutup jendela ini.
              </span>
            </div>
          </div>
        ) : loadingCheck ? (
          <div style={{ textAlign: 'center', padding: '2rem', color: 'var(--text-secondary)' }}>
            Memeriksa pembaruan ke server Cloudflare...
          </div>
        ) : updateData?.error ? (
          <div style={{ padding: '1rem', background: 'rgba(255, 94, 125, 0.1)', border: '1px solid var(--danger)', borderRadius: '8px', color: 'var(--danger)', fontSize: '0.9rem', marginBottom: '1rem' }}>
            Tidak dapat terhubung ke server pembaruan: {updateData.error}
          </div>
        ) : updateData?.updateAvailable ? (
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', padding: '0.75rem', background: 'var(--bg-secondary)', borderRadius: '8px', marginBottom: '1rem', fontSize: '0.88rem' }}>
              <div>Versi Saat Ini: <strong style={{ color: 'var(--text-secondary)' }}>v{updateData.currentVersion}</strong></div>
              <div>Versi Terbaru: <strong style={{ color: 'var(--accent)' }}>v{updateData.serverVersion}</strong></div>
            </div>

            {Array.isArray(updateData.changelog) && updateData.changelog.length > 0 && (
              <div style={{ marginBottom: '1rem' }}>
                <div style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '0.5rem' }}>
                  Catatan Pembaruan (Changelog):
                </div>
                <ul style={{ paddingLeft: '1.25rem', color: 'var(--text-primary)', fontSize: '0.85rem', lineHeight: 1.6, maxHeight: '180px', overflowY: 'auto' }}>
                  {updateData.changelog.map((c, i) => (
                    <li key={i}>{c}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Download Progress Bar */}
            {downloadProgress.status === 'downloading' && (
              <div style={{ marginBottom: '1rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem', marginBottom: '0.35rem' }}>
                  <span>Mengunduh biner baru...</span>
                  <span style={{ fontWeight: 600, color: 'var(--accent)' }}>{downloadProgress.percent}%</span>
                </div>
                <div style={{ width: '100%', height: '8px', background: 'var(--bg-secondary)', borderRadius: '4px', overflow: 'hidden' }}>
                  <div style={{ width: `${downloadProgress.percent}%`, height: '100%', background: 'var(--accent)', transition: 'width 0.2s' }} />
                </div>
              </div>
            )}

            {/* Ready Status Banner */}
            {downloadProgress.status === 'ready' && (
              <div style={{ marginBottom: '1rem', padding: '0.75rem', background: 'rgba(34, 197, 94, 0.1)', border: '1px solid #22c55e', borderRadius: '8px', textAlign: 'center', animation: 'sintelis-pulse 1.2s infinite' }}>
                <div style={{ fontWeight: 600, color: '#4ade80', fontSize: '0.9rem', marginBottom: '0.2rem' }}>
                  ✓ Unduhan Selesai (100%)
                </div>
                <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                  Memasang pembaruan & memuat ulang aplikasi...
                </div>
              </div>
            )}

            {/* Actions */}
            <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.25rem' }}>
              {downloadProgress.status === 'ready' ? (
                <button
                  onClick={handleApplyUpdate}
                  disabled={true}
                  style={{ flex: 1, padding: '0.75rem', background: 'var(--accent)', color: '#0b0d15', border: 'none', borderRadius: '8px', fontWeight: 700, cursor: 'not-allowed', opacity: 0.9 }}
                >
                  🔄 Memasang & Membuka Ulang...
                </button>
              ) : downloadProgress.status === 'downloading' ? (
                <button disabled style={{ flex: 1, padding: '0.75rem', background: 'var(--bg-card-hover)', color: 'var(--text-secondary)', border: 'none', borderRadius: '8px' }}>
                  Mengunduh ({downloadProgress.percent}%)...
                </button>
              ) : (
                <button
                  onClick={handleStartDownload}
                  style={{ flex: 1, padding: '0.75rem', background: 'var(--accent)', color: '#0b0d15', border: 'none', borderRadius: '8px', fontWeight: 700, cursor: 'pointer' }}
                >
                  ⬇️ Unduh & Perbarui
                </button>
              )}
            </div>
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: '1.5rem', color: 'var(--text-secondary)' }}>
            <div style={{ fontSize: '2rem', marginBottom: '0.5rem' }}>✓</div>
            <div style={{ fontWeight: 600, color: 'var(--text-primary)', marginBottom: '0.25rem' }}>
              Aplikasi Anda Sudah Terkini!
            </div>
            <div style={{ fontSize: '0.85rem' }}>Versi yang terpasang saat ini adalah v{updateData?.currentVersion || '1.8.6'}</div>
          </div>
        )}

        {/* Setting URL Collapse */}
        {!isApplying && (
          <div style={{ marginTop: '1.25rem', paddingTop: '0.75rem', borderTop: '1px solid var(--border-color)' }}>
            <button
              onClick={() => setShowSettings(!showSettings)}
              style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', fontSize: '0.8rem', cursor: 'pointer', textDecoration: 'underline' }}
            >
              {showSettings ? '▲ Sembunyikan Pengaturan URL Server' : '⚙️ Pengaturan Alamat URL Server Update'}
            </button>
            {showSettings && (
              <div style={{ marginTop: '0.5rem', display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                <input
                  type="text"
                  value={serverUrl}
                  onChange={e => setServerUrl(e.target.value)}
                  style={{ width: '100%', padding: '0.4rem 0.65rem', background: 'var(--bg-secondary)', border: '1px solid var(--border-color)', borderRadius: '6px', color: 'var(--text-primary)', fontSize: '0.82rem' }}
                  placeholder={DEFAULT_UPDATE_URL}
                  aria-label="Alamat URL server update"
                />
                <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
                  <button
                    type="button"
                    onClick={handleSaveAndCheck}
                    disabled={loadingCheck}
                    style={{ padding: '0.35rem 0.75rem', background: 'var(--accent)', color: '#21160d', border: 'none', borderRadius: '6px', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer' }}
                  >
                    Simpan URL & Periksa
                  </button>
                  <span style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                    URL kustom dipakai untuk cek otomatis dan manual.
                  </span>
                </div>
              </div>
            )}
          </div>
        )}

      </div>
    </div>
  );
}
