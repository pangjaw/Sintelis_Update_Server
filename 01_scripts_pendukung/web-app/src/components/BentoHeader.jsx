import React, { useState, useEffect } from 'react';

// Menu utama 14 tujuan — 3 kelompok + blok bawah. ID internal lama di App
// (ocr/audit_aset/downloader/timemark/ubah_tanggal) tetap dipertahankan.
const ICONS = {
  download: 'M12 3v12m0 0l-4-4m4 4l4-4M4 19h16',
  rename: 'M4 20h16M6 16l9-9 3 3-9 9H6v-3z',
  doc: 'M6 3h9l5 5v13H6V3zm9 0v5h5M9 13h7M9 17h7',
  core: 'M12 3a9 9 0 100 18 9 9 0 000-18zm0 5a4 4 0 100 8 4 4 0 000-8zm0-5v3m0 12v3M3 12h3m12 0h3',
  check: 'M4 12l5 5L20 6M4 19h16',
  process: 'M4 6h16M4 12h10M4 18h7m6-3l3 3 3-3',
  pos: 'M4 5h16v14H4V5zm4 0v14m-4-9h4m0 4h16',
  photo: 'M4 5h16v14H4V5zm3 10l3-3 3 3 3-4 3 4M8 9h.01',
  calendar: 'M4 6h16v14H4V6zm0 5h16M8 3v5m8-5v5',
  sheet: 'M4 4h16v16H4V4zm0 6h16M4 15h16M10 4v16',
  users: 'M9 11a4 4 0 100-8 4 4 0 000 8zm-6 9a6 6 0 0112 0m3-9a3 3 0 100-6m1 15a5 5 0 00-2-4',
  jobs: 'M12 3a9 9 0 100 18 9 9 0 000-18zm0 5v4l3 2M4 6l2 2m12-2l-2 2',
  prefs: 'M12 8a4 4 0 100 8 4 4 0 000-8zm0-5v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1',
  about: 'M12 3a9 9 0 100 18 9 9 0 000-18zm0 8v6m0-9h.01',
};

const GROUPS = [
  { title: 'Dokumen', keys: ['download', 'rename', 'doc', 'core', 'check'] },
  { title: 'Foto & Timemark', keys: ['process', 'pos', 'photo'] },
  { title: 'Data & laporan', keys: ['calendar', 'sheet', 'users'] },
  { title: null, keys: ['jobs', 'prefs', 'about'] },
];

export const NAV_LABELS = {
  download: 'Unduh Checklist P3-STE',
  rename: 'Rename PDF',
  doc: 'Editor Dokumen',
  core: 'Editor Core Serat Optik',
  check: 'Cek Kelengkapan Aset',
  process: 'Proses Timemark',
  pos: 'Editor Posisi Tanggal per File',
  photo: 'Editor Tanggal Per Foto',
  calendar: 'Jadwal Pekerjaan',
  sheet: 'Export Data Checklist',
  users: 'Data Pegawai',
  jobs: 'Aktivitas',
  prefs: 'Pengaturan',
  about: 'Tentang & Pembaruan',
};

// Progres aktual Task 3 per tujuan (tanpa polling tambahan).
const PROGRESS_IDS = {
  download: ['downloader'],
  rename: ['ocr'],
  process: ['timemark'],
  photo: ['timemark_batch'],
};

export default function BentoHeader({
  mainTab = 'ocr',
  activePage = 'rename',
  onNavigate = null,
  menuProgress = {},
}) {
  const [isCollapsed, setIsCollapsed] = useState(() => {
    try {
      const saved = localStorage.getItem('sintelis_bento_collapsed');
      if (saved !== null) return JSON.parse(saved);
      return false;
    } catch (_) {
      return false;
    }
  });

  useEffect(() => {
    const handler = (event) => {
      if (event?.detail && typeof event.detail.collapsed === 'boolean') {
        setIsCollapsed(event.detail.collapsed);
      }
    };
    window.addEventListener('sintelis:sidebar-collapsed-changed', handler);
    return () => window.removeEventListener('sintelis:sidebar-collapsed-changed', handler);
  }, []);

  const handleToggleCollapse = () => {
    setIsCollapsed((prev) => {
      const next = !prev;
      try { localStorage.setItem('sintelis_bento_collapsed', JSON.stringify(next)); } catch (_) {}
      window.dispatchEvent(new CustomEvent('sintelis:sidebar-collapsed-changed', { detail: { collapsed: next } }));
      return next;
    });
  };

  const go = (key) => {
    if (typeof onNavigate === 'function') onNavigate(key);
  };

  return (
    <aside className={`app-sidebar${isCollapsed ? ' collapsed' : ''}`} aria-label="Navigasi utama">
      <div className="sidebar-brand">
        <button
          type="button"
          className="sidebar-toggle"
          onClick={handleToggleCollapse}
          aria-label="Buka atau ciutkan menu"
          title="Buka atau ciutkan menu"
          aria-expanded={!isCollapsed}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
            <path d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <div className="sidebar-brand-text">
          <svg width="18" height="20" viewBox="0 0 22 24" fill="currentColor" aria-hidden="true">
            <path d="M5 2h16l-3 5H2zm-3 8h14l-3 5H0zm3 8h16l-3 5H2z" />
          </svg>
          <div>
            <strong>Sintelis Utility</strong>
            <small>Resor 1.21 Bogor</small>
          </div>
        </div>
      </div>

      <nav className="sidebar-nav" aria-label="Menu utama">
        {GROUPS.map((group, idx) => (
          <React.Fragment key={group.title || idx}>
            {group.title ? (
              <h3 className="nav-group-title">{group.title}</h3>
            ) : (
              <hr className="nav-divider" />
            )}
            {group.keys.map((key) => {
              const label = NAV_LABELS[key];
              const active = activePage === key;
              const progressIds = PROGRESS_IDS[key] || [];
              const job = progressIds.map(id => menuProgress[id]).find(p => p?.running)
                || progressIds.map(id => menuProgress[id]).find(Boolean);
              return (
                <button
                  key={key}
                  type="button"
                  className={`nav-item${active ? ' active' : ''}`}
                  aria-current={active ? 'page' : undefined}
                  aria-label={label}
                  title={label}
                  onClick={() => go(key)}
                >
                  <span className="nav-icon" aria-hidden="true">
                    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                      <path d={ICONS[key]} />
                    </svg>
                  </span>
                  <span className="nav-label">{label}</span>
                  {job?.running && (
                    <span className="nav-progress" title="Proses berjalan">
                      {job.total > 0 ? `${job.percentage || 0}%` : 'Jalan'}
                    </span>
                  )}
                </button>
              );
            })}
          </React.Fragment>
        ))}
      </nav>
    </aside>
  );
}
