// =============================================================================
// AssetAuditPanel.jsx — Panel Audit Kelengkapan File Aset Pemeliharaan
// =============================================================================

import React, { useState, useMemo } from 'react';
import { performAssetAudit, exportAuditToExcel } from '../utils/masterAssets.js';
import { pickDirectory, listPdfsInFolder, saveFileWithDialog, triggerDownload } from '../utils/fsHandler.js';
import * as XLSX from 'xlsx';
import './Task13aPanels.css';

const EMPTY_AUDIT = {
  assetDetails: [],
  categorySummary: [],
  summary: { totalFound: 0, totalTarget: 0, percentComplete: 0, totalMissing: 0, totalFilesProcessed: 0 },
};

export default function AssetAuditPanel({ results = [], onLog, onMessage, active = true, onReviewMissing }) {
  // Source: 'current' (hasil rename saat ini) atau 'folder' (folder arsip lokal)
  const [sourceMode, setSourceMode] = useState('current');
  const [folderData, setFolderData] = useState({ name: '', path: '', files: [] });
  const [folderLoading, setFolderLoading] = useState(false);

  // Filter state
  const [periodFilter, setPeriodFilter] = useState('BULANAN');
  const [viewMode, setViewMode] = useState('detail'); // 'detail' | 'category'
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL'); // 'ALL' | 'MISSING' | 'COMPLETE'
  const [searchQuery, setSearchQuery] = useState('');
  const [auditNonce, setAuditNonce] = useState(0);

  // Tentukan file sumber yang diaudit
  const filesToAudit = useMemo(() => {
    if (sourceMode === 'current') {
      return results.map(r => r.name);
    }
    return folderData.files;
  }, [sourceMode, results, folderData.files]);

  // Jalankan kalkulasi audit hanya saat panel aktif/terlihat; filter tiap panel tetap independen.
  const audit = useMemo(() => {
    if (!active) return EMPTY_AUDIT;
    return performAssetAudit(filesToAudit, periodFilter);
  }, [active, filesToAudit, periodFilter, auditNonce]);

  const handleRunAudit = () => {
    setAuditNonce(n => n + 1);
    if (onLog) onLog('info', `Pemeriksaan kelengkapan dijalankan untuk periode ${periodFilter}.`);
    if (onMessage) onMessage({ type: 'info', text: `Kelengkapan aset diperiksa kembali (${periodFilter}).` });
  };

  // Handler Pilih Folder Komputer
  const handlePickFolder = async () => {
    try {
      setFolderLoading(true);
      const dir = await pickDirectory();
      if (!dir) {
        setFolderLoading(false);
        return;
      }

      const files = await listPdfsInFolder(dir);
      setFolderData({
        name: dir.name,
        path: dir.path || dir.name,
        files: files || []
      });
      setSourceMode('folder');
      if (onLog) onLog('info', `Folder audit dipilih: ${dir.path || dir.name} (${files.length} file PDF)`);
      if (onMessage) onMessage({ type: 'info', text: `Memuat ${files.length} file PDF dari folder ${dir.name}` });
    } catch (err) {
      if (onLog) onLog('error', `Gagal membaca folder audit: ${err.message}`);
      if (onMessage) onMessage({ type: 'error', text: `Gagal membaca folder: ${err.message}` });
    } finally {
      setFolderLoading(false);
    }
  };

  // Handler Ekspor Excel Audit
  const handleExportExcel = async () => {
    try {
      const title = `Audit_Kelengkapan_${periodFilter}_${sourceMode === 'folder' ? (folderData.name || 'Folder') : 'Hasil_Rename'}`;
      const { b64, filename, wb } = exportAuditToExcel(audit, title);

      // Coba dialog native pywebview jika di desktop
      const res = await saveFileWithDialog(filename, b64);
      if (res && res.ok) {
        if (onLog) onLog('success', `Laporan audit Excel disimpan ke: ${res.path}`);
        if (onMessage) onMessage({ type: 'success', text: `Laporan Excel berhasil disimpan ke: ${res.path}` });
      } else if (res && res.cancelled) {
        if (onLog) onLog('info', 'Penyimpanan Excel dibatalkan.');
      } else {
        // Fallback browser download
        XLSX.writeFile(wb, filename);
        if (onLog) onLog('success', `Laporan audit Excel diekspor (${filename})`);
        if (onMessage) onMessage({ type: 'success', text: `Laporan audit berhasil diekspor.` });
      }
    } catch (err) {
      if (onLog) onLog('error', `Gagal ekspor Excel audit: ${err.message}`);
      if (onMessage) onMessage({ type: 'error', text: `Gagal ekspor Excel: ${err.message}` });
    }
  };

  // Filter aset untuk tampilan detail
  const filteredAssets = useMemo(() => {
    return audit.assetDetails.filter(a => {
      // Filter Kategori
      if (selectedCategory !== 'ALL' && a.category !== selectedCategory) {
        return false;
      }
      // Filter Status
      if (statusFilter === 'MISSING' && a.isComplete) return false;
      if (statusFilter === 'COMPLETE' && !a.isComplete) return false;

      // Filter Search
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase().trim();
        const str = `${a.category} ${a.id} ${a.loc} ${a.statusLabel}`.toLowerCase();
        if (!str.includes(q)) return false;
      }
      return true;
    });
  }, [audit.assetDetails, selectedCategory, statusFilter, searchQuery]);

  // Daftar kategori unik untuk dropdown filter
  const categoryOptions = useMemo(() => {
    const cats = new Set(audit.assetDetails.map(a => a.category));
    return Array.from(cats).sort();
  }, [audit.assetDetails]);

  const { summary } = audit;
  const isAllDone = summary.totalMissing === 0 && summary.totalTarget > 0;

  if (!active) return null;

  const periodLabelMap = {
    BULANAN: 'Bulanan',
    '3_BULANAN': '3 Bulanan',
    '6_BULANAN': '6 Bulanan',
    '1_TAHUNAN': '1 Tahunan',
    ALL: 'Semua Periode',
  };
  const periodLabel = periodLabelMap[periodFilter] || periodFilter;
  const completeCount = summary.totalTarget - summary.totalMissing;

  return (
    <div className="t13a-page t13a-check asset-audit-panel" data-panel="check">
      <div className="t13a-toolbar">
        <div className="t13a-group" role="tablist" aria-label="Sumber audit kelengkapan">
          <button
            type="button"
            role="tab"
            aria-selected={sourceMode === 'current'}
            aria-pressed={sourceMode === 'current'}
            className={sourceMode === 'current' ? 'active' : ''}
            onClick={() => setSourceMode('current')}
          >
            Hasil Rename ({results.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={sourceMode === 'folder'}
            aria-pressed={sourceMode === 'folder'}
            className={sourceMode === 'folder' ? 'active' : ''}
            onClick={() => {
              setSourceMode('folder');
              if (folderData.files.length === 0) handlePickFolder();
            }}
          >
            Folder arsip {folderData.files.length > 0 ? `(${folderData.files.length})` : ''}
          </button>
        </div>
        <div className="t13a-spacer" />
        <input
          type="search"
          className="t13a-search"
          placeholder="Cari ID aset / stasiun…"
          aria-label="Cari ID aset / stasiun"
          value={searchQuery}
          onChange={e => setSearchQuery(e.target.value)}
        />
      </div>

      <div className="t13a-split">
        <div className="t13a-center">
          {sourceMode === 'folder' ? (
            <div className="t13a-folder">
              <svg className="t13a-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
              <div className="t13a-grow">
                <b>Arsip checklist</b>
                <div className="t13a-path-text">{folderData.path || 'Pilih folder arsip untuk diaudit'}</div>
                {folderData.name && <small className="t13a-note">{folderData.name} · {folderData.files.length} file PDF</small>}
              </div>
              <button
                type="button"
                className="t13a-btn"
                onClick={handlePickFolder}
                disabled={folderLoading}
              >
                {folderLoading ? 'Memuat...' : 'Ganti Folder...'}
              </button>
            </div>
          ) : (
            <div className="t13a-hint">
              Hasil Rename PDF · {results.length > 0 ? `${results.length} nama berkas dari antrean Rename` : 'belum ada hasil rename'}
            </div>
          )}

          <div className="t13a-row spread">
            <h2 className="t13a-title">Kelengkapan {periodLabel}</h2>
            <small className="t13a-note">
              {summary.totalFound} lengkap · {summary.totalMissing} kurang
            </small>
          </div>

          <div className="t13a-summary-card">
            <div className="t13a-row spread">
              <span className="t13a-note">Kelengkapan Target Pemeliharaan</span>
              <strong>{summary.totalFound} / {summary.totalTarget} File ({summary.percentComplete}%)</strong>
            </div>
            <div className="t13a-progress-track" style={{ marginTop: '0.4rem' }}>
              <div
                className={isAllDone ? 'ok' : 'warn'}
                style={{ width: `${Math.min(100, summary.percentComplete)}%` }}
              />
            </div>
            <div className="t13a-kpi-grid">
              <div>
                <small>Target Total</small>
                <b>{summary.totalTarget}</b>
              </div>
              <div>
                <small>Realisasi (Ada)</small>
                <b className="ok">{summary.totalFound}</b>
              </div>
              <div>
                <small>Kekurangan</small>
                <b className={summary.totalMissing > 0 ? 'bad' : ''}>{summary.totalMissing}</b>
              </div>
              <div>
                <small>File Terproses</small>
                <b>{summary.totalFilesProcessed}</b>
              </div>
            </div>
          </div>

          <div className="t13a-table-wrap">
            {viewMode === 'category' ? (
              <table className="t13a-table">
                <thead>
                  <tr>
                    <th>Kategori Aset</th>
                    <th>Periode</th>
                    <th style={{ textAlign: 'center' }}>Target</th>
                    <th style={{ textAlign: 'center' }}>Ada</th>
                    <th style={{ textAlign: 'center' }}>Selisih</th>
                    <th style={{ textAlign: 'center' }}>Progress</th>
                    <th style={{ textAlign: 'center' }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.categorySummary
                    .filter(c => selectedCategory === 'ALL' || c.category === selectedCategory)
                    .map(item => (
                      <tr
                        key={item.category}
                        style={{ cursor: 'pointer' }}
                        onClick={() => {
                          setSelectedCategory(item.category);
                          setViewMode('detail');
                        }}
                        title="Klik untuk melihat detail aset kategori ini"
                      >
                        <td>{item.categoryDisplay}</td>
                        <td className="t13a-muted">{item.period}</td>
                        <td style={{ textAlign: 'center' }}>{item.target}</td>
                        <td style={{ textAlign: 'center', fontWeight: 700 }}>{item.found}</td>
                        <td style={{ textAlign: 'center', color: item.missing > 0 ? '#ffa29a' : 'var(--text-secondary)' }}>
                          {item.missing > 0 ? `-${item.missing}` : '0'}
                        </td>
                        <td style={{ textAlign: 'center' }}>{item.percent}%</td>
                        <td style={{ textAlign: 'center' }}>
                          {item.isComplete ? (
                            <span className="t13a-status ok">Lengkap</span>
                          ) : (
                            <span className="t13a-status bad">Kurang {item.missing}</span>
                          )}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            ) : (
              <table className="t13a-table">
                <thead>
                  <tr>
                    <th>Aset</th>
                    <th>Kategori</th>
                    <th>Checklist</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredAssets.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="t13a-empty">
                        Tidak ada aset yang cocok dengan filter.
                      </td>
                    </tr>
                  ) : filteredAssets.map(a => (
                    <tr key={a.key} title={`${a.category} ${a.id} ${a.loc} · ${a.found}/${a.target} file`}>
                      <td>
                        <strong>{a.id}</strong>{' '}
                        <span className="t13a-loc">{a.loc}</span>
                      </td>
                      <td className="t13a-muted">{a.category}</td>
                      <td className="t13a-muted" title={a.matchedFiles.join('\n')}>
                        {a.matchedFiles.length > 0
                          ? `${a.matchedFiles[0]}${a.matchedFiles.length > 1 ? ` (+${a.matchedFiles.length - 1} file)` : ''}`
                          : '—'}
                      </td>
                      <td>
                        {a.isComplete ? (
                          <span className="t13a-status ok">Lengkap</span>
                        ) : (
                          <span className="t13a-status warn">Kurang {a.missing}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        <aside className="t13a-side" aria-label="Filter kelengkapan">
          <h3>Filter</h3>

          <label className="t13a-field">
            <span>Periode</span>
            <select value={periodFilter} onChange={e => setPeriodFilter(e.target.value)}>
              <option value="BULANAN">Rutin Bulanan (398 File)</option>
              <option value="3_BULANAN">3 Bulanan — Radio Waystation (9 File)</option>
              <option value="6_BULANAN">6 Bulanan — Radio Basestation (5 File)</option>
              <option value="1_TAHUNAN">1 Tahunan — Sistem Waystation (1 File)</option>
              <option value="ALL">Semua Periode</option>
            </select>
          </label>

          <label className="t13a-field">
            <span>Kategori</span>
            <select value={selectedCategory} onChange={e => setSelectedCategory(e.target.value)}>
              <option value="ALL">Semua kategori ({categoryOptions.length})</option>
              {categoryOptions.map(cat => (
                <option key={cat} value={cat}>{cat}</option>
              ))}
            </select>
          </label>

          <label className="t13a-check">
            <input
              type="checkbox"
              checked={statusFilter === 'MISSING'}
              onChange={e => setStatusFilter(e.target.checked ? 'MISSING' : 'ALL')}
            />
            <span>Hanya yang kurang</span>
          </label>

          <div className="t13a-field">
            <span>Status</span>
            <div className="t13a-group" role="group" aria-label="Filter status kelengkapan">
              <button
                type="button"
                aria-pressed={statusFilter === 'ALL'}
                className={statusFilter === 'ALL' ? 'active' : ''}
                onClick={() => setStatusFilter('ALL')}
              >
                Semua ({audit.assetDetails.length})
              </button>
              <button
                type="button"
                aria-pressed={statusFilter === 'MISSING'}
                className={statusFilter === 'MISSING' ? 'active' : ''}
                onClick={() => setStatusFilter('MISSING')}
              >
                Kurang ({audit.assetDetails.filter(a => !a.isComplete).length})
              </button>
              <button
                type="button"
                aria-pressed={statusFilter === 'COMPLETE'}
                className={statusFilter === 'COMPLETE' ? 'active' : ''}
                onClick={() => setStatusFilter('COMPLETE')}
              >
                Lengkap ({audit.assetDetails.filter(a => a.isComplete).length})
              </button>
            </div>
          </div>

          <div className="t13a-field">
            <span>Tampilan</span>
            <div className="t13a-group" role="group" aria-label="Tampilan hasil kelengkapan">
              <button
                type="button"
                aria-pressed={viewMode === 'detail'}
                className={viewMode === 'detail' ? 'active' : ''}
                onClick={() => setViewMode('detail')}
              >
                Detail Per Aset
              </button>
              <button
                type="button"
                aria-pressed={viewMode === 'category'}
                className={viewMode === 'category' ? 'active' : ''}
                onClick={() => setViewMode('category')}
              >
                Ringkasan Kategori
              </button>
            </div>
          </div>

          <button
            type="button"
            className="t13a-btn primary full"
            onClick={handleRunAudit}
          >
            Periksa kelengkapan
          </button>
        </aside>
      </div>

      <div className="t13a-foot">
        <button type="button" className="t13a-btn" onClick={handleExportExcel} title="Ekspor daftar audit ke Excel (.xlsx)">
          Ekspor daftar
        </button>
        <div className="t13a-spacer" />
        {typeof onReviewMissing === 'function' && (
          <button type="button" className="t13a-btn" onClick={onReviewMissing}>
            Tinjau unduhan yang kurang
          </button>
        )}
      </div>
    </div>
  );
}
