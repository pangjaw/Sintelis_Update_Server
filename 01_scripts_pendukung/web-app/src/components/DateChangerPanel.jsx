// =============================================================================
// DateChangerPanel.jsx — Komponen Ganti Tanggal Dokumen PDF & Nama Berkas
// =============================================================================

import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import PersonnelChangerSubTab from './PersonnelChangerSubTab';

const INDONESIAN_MONTHS = [
  "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
  "Juli", "Agustus", "September", "Oktober", "November", "Desember"
];

// Helper kalkulasi live preview nama berkas baru
function computePreviewFilename(origName, newDateStr) {
  if (!newDateStr || !origName) return origName;
  const parts = newDateStr.split('-');
  if (parts.length !== 3) return origName;
  const year = parseInt(parts[0], 10);
  const month = parseInt(parts[1], 10);
  const day = parseInt(parts[2], 10);

  const dmyDash = `${String(day).padStart(2, '0')}-${String(month).padStart(2, '0')}-${year}`;
  const indoStr = `${String(day).padStart(2, '0')} ${INDONESIAN_MONTHS[month] || ''} ${year}`;

  const lastDot = origName.lastIndexOf('.');
  const name = lastDot !== -1 ? origName.slice(0, lastDot) : origName;
  const ext = lastDot !== -1 ? origName.slice(lastDot) : '';

  // 1. Cek prefix DD-MM-YYYY_
  const preMatch = name.match(/^(\d{2}-\d{2}-\d{4})(_.*)$/i);
  if (preMatch) {
    return `${dmyDash}${preMatch[2]}${ext}`;
  }

  // 2. Cek teks bulan Indonesia
  const idnMatch = name.match(/\b\d{1,2}\s+(?:JANUARI|FEBRUARI|MARET|APRIL|MEI|JUNI|JULI|AGUSTUS|SEPTEMBER|OKTOBER|NOVEMBER|DESEMBER)\s+\d{4}\b/i);
  if (idnMatch) {
    const newName = name.slice(0, idnMatch.index) + indoStr + name.slice(idnMatch.index + idnMatch[0].length);
    return `${newName}${ext}`;
  }

  // 3. Cek suffix / embedded DD-MM-YYYY
  const stdMatch = name.match(/\b(\d{2})[-/.](\d{2})[-/.](\d{4})\b/);
  if (stdMatch) {
    const newName = name.slice(0, stdMatch.index) + dmyDash + name.slice(stdMatch.index + stdMatch[0].length);
    return `${newName}${ext}`;
  }

  return `${name}_${dmyDash}${ext}`;
}

// Samakan identitas path dengan aturan normpath/normcase di backend Windows.
function normPathKey(path) {
  return String(path || '').replace(/\//g, '\\').toLowerCase();
}

const nowLabel = () => new Date().toLocaleTimeString('id-ID', { hour12: false });

export default function DateChangerPanel({ isActive = true }) {
  const [activeSubTab, setActiveSubTab] = useState('date'); // 'date' | 'personnel'
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [progress, setProgress] = useState({ current: 0, total: 0 });
  const [feedback, setFeedback] = useState(null);
  const [createBackup, setCreateBackup] = useState(false);

  // Log pemeriksaan berkas (Task 1): satu entri per berkas, bukan per kelompok konflik.
  const [logEntries, setLogEntries] = useState([]);
  const [checking, setChecking] = useState(false);
  const [checkAppliedSig, setCheckAppliedSig] = useState('');
  const [frozenCheckSig, setFrozenCheckSig] = useState(''); // log akhir bertahan sampai pilihan berubah
  const [logOpen, setLogOpen] = useState(false);
  const [logFilter, setLogFilter] = useState('conflict');
  const [focusKey, setFocusKey] = useState('');
  const [copyState, setCopyState] = useState('Salin log');
  const checkSeq = useRef(0);
  const logListRef = useRef(null);

  // Master datepicker state (default: hari ini)
  const [masterDate, setMasterDate] = useState(() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  });
  const [manualPath, setManualPath] = useState('');

  // Handler Pindai Input Path Manual (SSH/Web friendly)
  const handleManualScan = () => {
    const p = manualPath.trim().replace(/^["']|["']$/g, '');
    if (!p) {
      setFeedback({ type: 'error', text: 'Silakan masukkan path folder atau berkas PDF terlebih dahulu.' });
      return;
    }
    if (p.toLowerCase().endsWith('.pdf')) {
      handleScanPaths([p]);
    } else {
      handleScanPaths([], p);
    }
  };

  // 1. Handler Pemindaian Berkas dari Backend
  const handleScanPaths = async (paths, folder = null) => {
    setLoading(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/date-changer/scan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ paths, folder })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        const scanned = (data.items || []).map(item => ({
          ...item,
          selected: true,
          // Gunakan detected_date atau masterDate sebagai default new_date
          new_date: item.detected_date || masterDate,
          execution_status: 'ready' // 'ready' | 'processing' | 'success' | 'error'
        }));

        setItems(prev => {
          // Gabungkan berkas baru tanpa duplikasi path
          const existingPaths = new Set(prev.map(i => i.path));
          const newUnique = scanned.filter(i => !existingPaths.has(i.path));
          return [...prev, ...newUnique];
        });

        setFeedback({
          type: 'info',
          text: `✓ Pemindaian selesai: Ditemukan ${scanned.length} berkas PDF siap diubah tanggalnya.`
        });
      } else {
        setFeedback({ type: 'error', text: 'Gagal memindai berkas: ' + (data.error || 'Terjadi kesalahan') });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat pemindaian: ' + err.message });
    } finally {
      setLoading(false);
    }
  };

  // 2. Pilih Banyak File PDF Sekaligus
  const handleSelectFiles = async () => {
    try {
      const res = await fetch('/api/select-files', { method: 'POST' });
      const data = await res.json();
      if (data && data.paths && data.paths.length > 0) {
        await handleScanPaths(data.paths);
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Gagal membuka pemilih berkas: ' + err.message });
    }
  };

  // 3. Pilih Folder Penuh
  const handleSelectFolder = async () => {
    try {
      const res = await fetch('/api/select-folder', { method: 'POST' });
      const data = await res.json();
      if (data && data.path) {
        await handleScanPaths([], data.path);
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Gagal membuka pemilih folder: ' + err.message });
    }
  };

  // 4. Drag and Drop Handler
  const processDroppedPaths = useCallback(async (rawPaths) => {
    const clean = (rawPaths || []).filter(Boolean);
    if (clean.length === 0) return;
    const pdfPaths = clean.filter(p => p.toLowerCase().endsWith('.pdf'));
    const dirPaths = clean.filter(p => !p.toLowerCase().endsWith('.pdf'));
    if (pdfPaths.length > 0) {
      await handleScanPaths(pdfPaths);
    }
    for (const dirP of dirPaths) {
      await handleScanPaths([], dirP);
    }
  }, []);

  useEffect(() => {
    if (!isActive || activeSubTab !== 'date') return;
    const onNativeDrop = (ev) => {
      const paths = ev?.detail?.paths || [];
      if (paths.length > 0) {
        processDroppedPaths(paths);
      }
    };
    window.addEventListener('sintelis-native-drop', onNativeDrop);
    return () => window.removeEventListener('sintelis-native-drop', onNativeDrop);
  }, [isActive, activeSubTab, processDroppedPaths]);

  const handleDrop = useCallback(async (e) => {
    e.preventDefault();
    const droppedFiles = Array.from(e.dataTransfer.files || []).filter(f => f.name.toLowerCase().endsWith('.pdf'));
    if (droppedFiles.length === 0) return;

    // Ambil path jika tersedia langsung di browser/webview
    const paths = droppedFiles.map(f => f.pywebviewFullPath || f.path).filter(Boolean);
    if (paths.length > 0) {
      await processDroppedPaths(paths);
    }
  }, [processDroppedPaths]);

  const handleDragOver = (e) => {
    e.preventDefault();
  };

  // 5. Terapkan Master Date ke Semua Berkas Terpilih
  const handleApplyMasterDate = () => {
    if (!masterDate) return;
    setItems(prev => prev.map(item => item.selected ? { ...item, new_date: masterDate } : item));
    setFeedback({
      type: 'info',
      text: `✓ Tanggal target ${masterDate} diterapkan ke semua berkas yang dicentang.`
    });
  };

  // 6. Toggle Select All
  const allSelected = useMemo(() => items.length > 0 && items.every(i => i.selected), [items]);
  const handleToggleSelectAll = () => {
    const target = !allSelected;
    setItems(prev => prev.map(i => ({ ...i, selected: target })));
  };

  // 7. Update Tanggal Baru per Baris
  const handleUpdateItemDate = (idx, newDate) => {
    setItems(prev => {
      const copy = [...prev];
      copy[idx] = { ...copy[idx], new_date: newDate };
      return copy;
    });
  };

  // 8. Toggle Select per Baris
  const handleToggleSelectItem = (idx) => {
    setItems(prev => {
      const copy = [...prev];
      copy[idx] = { ...copy[idx], selected: !copy[idx].selected };
      return copy;
    });
  };

  // 9. Hapus Berkas dari Daftar
  const handleRemoveItem = (idx) => {
    setItems(prev => prev.filter((_, i) => i !== idx));
  };

  // 10. Eksekusi Pengubahan Tanggal
  const handleExecute = async () => {
    const selectedItems = items.filter(i => i.selected && i.new_date);
    if (selectedItems.length === 0 || !checkCurrent || readyCount === 0) {
      alert('Belum ada berkas yang aman diproses. Periksa log konflik terlebih dahulu.');
      return;
    }

    setProcessing(true);
    setProgress({ current: 0, total: selectedItems.length });
    setFeedback(null);

    // Tandai status baris
    setItems(prev => prev.map(i => i.selected ? { ...i, execution_status: 'processing' } : i));

    try {
      const payload = {
        items: selectedItems.map(i => ({ path: i.path, new_date: i.new_date })),
        create_backup: createBackup
      };

      const res = await fetch('/api/date-changer/apply', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();

      if (res.ok && data.ok) {
        const resultMap = {};
        (data.results || []).forEach(r => {
          resultMap[normPathKey(r.old_path)] = r;
        });

        // Log akhir membedakan berhasil, dilewati, dan gagal.
        const resultTime = nowLabel();
        setLogEntries(prev => prev.map(e => {
          const r = resultMap[e.key];
          if (!r) return e;
          return {
            ...e,
            time: resultTime,
            execStatus: r.ok ? 'success' : (r.conflict ? 'skipped' : 'failed'),
            execReason: r.reason || r.error || '',
            reason: r.reason || r.error || e.reason,
            target: r.new_path || e.target
          };
        }));
        setLogOpen(true);

        // Bekukan log akhir sampai pengguna mengubah tanggal/pilihan/daftar.
        // Tanpa ini, perubahan path pasca-simpan memicu check baru dan menghapus
        // rincian berhasil/dilewati/gagal dari log.
        const postSig = JSON.stringify(
          items.filter(i => i.selected && i.path && i.new_date).map(i => {
            const r = resultMap[normPathKey(i.path)];
            return [normPathKey(r && r.ok ? (r.new_path || i.path) : i.path), i.new_date];
          })
        );
        setFrozenCheckSig(postSig);

        setItems(prev => prev.map(i => {
          const r = resultMap[normPathKey(i.path)];
          if (!r) return i;
          if (!r.ok) {
            // Jangan pernah mengadopsi new_path/new_name dari hasil gagal:
            // itu bisa mengalihkan baris ke berkas milik orang lain.
            return {
              ...i,
              execution_status: r.conflict ? 'conflict' : 'error',
              error_msg: r.reason || r.error
            };
          }
          return {
            ...i,
            path: r.new_path || i.path,
            filename: r.new_name || i.filename,
            detected_date: i.new_date,
            execution_status: 'success',
            error_msg: null
          };
        }));

        const done = data.success_count || 0;
        const skipped = data.skipped_count || 0;
        const failed = data.error_count || 0;
        setFeedback({
          type: done > 0 ? 'success' : 'error',
          text: done > 0
            ? `🎉 Selesai! Berhasil memperbarui ${done} berkas PDF.` +
              (skipped > 0 ? ` ${skipped} dilewati.` : '') +
              (failed > 0 ? ` ${failed} gagal.` : '')
            : `Tidak ada berkas yang diubah. ${skipped} dilewati, ${failed} gagal. Lihat log pemeriksaan.`
        });
      } else {
        setFeedback({ type: 'error', text: 'Gagal menjalankan pembaruan: ' + (data.error || 'Terjadi galat') });
        setItems(prev => prev.map(i => i.selected ? { ...i, execution_status: 'error' } : i));
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat eksekusi: ' + err.message });
      setItems(prev => prev.map(i => i.selected ? { ...i, execution_status: 'error' } : i));
    } finally {
      setProcessing(false);
    }
  };

  // Periksa ulang seluruh pilihan SEBELUM menulis; abaikan respons lama.
  const checkSignature = useMemo(() => JSON.stringify(
    items.filter(i => i.selected && i.path && i.new_date)
      .map(i => [normPathKey(i.path), i.new_date])
  ), [items]);

  useEffect(() => {
    const seq = ++checkSeq.current;
    if (items.length === 0) {
      setLogEntries([]);
      setCheckAppliedSig('');
      setFrozenCheckSig('');
      setChecking(false);
      return;
    }
    if (frozenCheckSig && checkSignature === frozenCheckSig) {
      setChecking(false);
      return; // pertahankan log akhir hasil eksekusi
    }
    if (processing) return; // jangan kirim pemeriksaan saat eksekusi berjalan

    setChecking(true);
    fetch('/api/date-changer/check', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items: items.filter(i => i.selected && i.path && i.new_date).map(i => ({ path: i.path, new_date: i.new_date })) })
    })
      .then(r => r.json())
      .then(data => {
        if (seq !== checkSeq.current) return;
        if (!data.ok) throw new Error(data.error || 'Pemeriksaan gagal');
        const time = nowLabel();
        setLogEntries((data.items || []).map(e => ({
          key: normPathKey(e.path),
          time,
          ok: !!e.ok,
          title: e.ok ? 'Siap diproses' : (e.reason || 'Konflik'),
          source: e.source_name || '',
          sources: e.conflicts_with || [],
          target: e.target_path || e.target_name || '',
          reason: e.reason || '',
          action: e.action || '',
          suggestion: e.suggestion || '',
          execStatus: null,
          execReason: ''
        })));
        setCheckAppliedSig(checkSignature);
        setFrozenCheckSig('');
        if ((data.items || []).some(e => !e.ok)) setLogOpen(true);
      })
      .catch(err => {
        if (seq !== checkSeq.current) return;
        setFeedback({ type: 'error', text: 'Gagal memeriksa berkas: ' + err.message });
        setCheckAppliedSig('');
        setLogEntries([]);
      })
      .finally(() => { if (seq === checkSeq.current) setChecking(false); });
  }, [checkSignature, processing, frozenCheckSig]);

  const checkCurrent = !checking && (checkAppliedSig === checkSignature || (!!frozenCheckSig && frozenCheckSig === checkSignature));
  const selectedCount = useMemo(() => items.filter(i => i.selected).length, [items]);
  const readyCount = checkCurrent
    ? logEntries.filter(e => e.ok && e.execStatus !== 'skipped' && e.execStatus !== 'failed').length
    : 0;
  const skippedCount = checkCurrent
    ? logEntries.filter(e => !e.ok || e.execStatus === 'skipped').length
    : 0;
  const failedCount = checkCurrent ? logEntries.filter(e => e.execStatus === 'failed').length : 0;
  const cannotRun = processing || !checkCurrent || readyCount === 0;
  const entryForItem = (item) => logEntries.find(e => e.key === normPathKey(item.path));

  const entryTone = (e) => {
    if (e.execStatus === 'success') return { color: '#22c55e', border: '#22c55e', label: '✓ Berhasil disimpan' };
    if (e.execStatus === 'skipped') return { color: '#eab308', border: '#eab308', label: e.title || 'Dilewati' };
    if (e.execStatus === 'failed') return { color: '#ef4444', border: '#ef4444', label: '✗ Gagal' };
    if (e.ok) return { color: '#22c55e', border: '#22c55e', label: '✓ Siap diproses' };
    return { color: '#eab308', border: '#eab308', label: e.title || 'Konflik' };
  };

  const focusEntry = (key, e) => {
    if (e) e.stopPropagation();
    setLogOpen(true);
    setLogFilter('conflict');
    setFocusKey(key);
    requestAnimationFrame(() => {
      const node = Array.from(logListRef.current?.querySelectorAll('[data-log-key]') || [])
        .find(el => el.getAttribute('data-log-key') === key);
      node?.scrollIntoView({ block: 'nearest' });
    });
  };

  const visibleEntries = logFilter === 'conflict'
    ? logEntries.filter(e => !e.ok || e.execStatus === 'skipped' || e.execStatus === 'failed')
    : logEntries;

  const handleCopyLog = async () => {
    const text = visibleEntries.map(e =>
      `[${e.time}] ${e.execStatus === 'success' ? 'Berhasil' : e.execStatus === 'skipped' ? 'Dilewati' : e.execStatus === 'failed' ? 'Gagal' : (e.ok ? 'Siap' : 'Konflik')} — ${e.source}\n` +
      `${e.reason}${e.target ? `\nTujuan: ${e.target}` : ''}${e.suggestion ? `\n${e.suggestion}` : ''}`
    ).join('\n\n');
    try {
      await navigator.clipboard.writeText(text);
      setCopyState('Tersalin');
    } catch {
      setCopyState('Gagal menyalin');
    }
  };

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: '0.75rem',
        height: '100%',
        width: '100%',
        padding: '0.25rem 0.5rem 1rem 0.25rem',
        boxSizing: 'border-box',
        overflow: 'hidden'
      }}
    >
      {/* ── Sub-Tabs Navigation Bar ── */}
      <div className="floating-pill-container" style={{ width: '100%' }}>
        <button
          type="button"
          className={`floating-pill-btn ${activeSubTab === 'date' ? 'active' : ''}`}
          onClick={() => setActiveSubTab('date')}
        >
          📅 Ubah Tanggal Dokumen
        </button>
        <button
          type="button"
          className={`floating-pill-btn ${activeSubTab === 'personnel' ? 'active' : ''}`}
          onClick={() => setActiveSubTab('personnel')}
        >
          👥 Ubah Personil & No. SC
        </button>
      </div>

      {activeSubTab === 'personnel' ? (
        <PersonnelChangerSubTab isActive={isActive && activeSubTab === 'personnel'} />
      ) : (
        <div
          onDrop={handleDrop}
          onDragOver={handleDragOver}
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '1rem',
            height: '100%',
            width: '100%',
            overflowY: 'auto'
          }}
        >
          {/* ── HEADER BANNER ── */}
      <div
        style={{
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
          borderRadius: '10px',
          padding: '1rem 1.25rem',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '1rem'
        }}
      >
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <span style={{ fontSize: '1.25rem' }}>📅</span>
            <h3 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 700, color: 'var(--text-primary)' }}>
              Ubah Tanggal Dokumen & File PDF
            </h3>
          </div>
          <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.825rem', color: 'var(--text-secondary)' }}>
            Mengganti nama berkas PDF (format DD-MM-YYYY), formulir Halaman 1 (sel Tanggal: YYYY-MM-DD), dan header Halaman Foto (DD Bulan YYYY rata tengah). Watermark foto tetap asli.
          </p>
        </div>

        <div style={{ display: 'flex', gap: '0.6rem', alignItems: 'center' }}>
          <button
            onClick={handleSelectFiles}
            disabled={loading || processing}
            style={{
              padding: '0.5rem 0.9rem',
              background: 'var(--accent)',
              color: '#ffffff',
              border: 'none',
              borderRadius: '7px',
              cursor: (loading || processing) ? 'not-allowed' : 'pointer',
              fontSize: '0.825rem',
              fontWeight: 600,
              display: 'flex',
              alignItems: 'center',
              gap: '0.4rem',
              boxShadow: '0 2px 4px rgba(255, 115, 0, 0.2)'
            }}
          >
            📄 Pilih Berkas PDF...
          </button>
          <button
            onClick={handleSelectFolder}
            disabled={loading || processing}
            style={{
              padding: '0.5rem 0.9rem',
              background: 'var(--bg-secondary)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-color)',
              borderRadius: '7px',
              cursor: (loading || processing) ? 'not-allowed' : 'pointer',
              fontSize: '0.825rem',
              fontWeight: 500,
              display: 'flex',
              alignItems: 'center',
              gap: '0.4rem'
            }}
          >
            📁 Pilih Folder...
          </button>
          {items.length > 0 && (
            <button
              onClick={() => setItems([])}
              disabled={loading || processing}
              style={{
                padding: '0.5rem 0.75rem',
                background: 'transparent',
                color: 'var(--text-muted)',
                border: '1px solid var(--border-color)',
                borderRadius: '7px',
                cursor: 'pointer',
                fontSize: '0.825rem'
              }}
              title="Bersihkan daftar berkas"
            >
              Bersihkan
            </button>
          )}
        </div>

        {/* ── Manual Path Input (SSH / Remote Web) ── */}
        <div style={{ width: '100%', display: 'flex', gap: '0.5rem', alignItems: 'center', paddingTop: '0.6rem', borderTop: '1px dashed var(--border-color)' }}>
          <input
            type="text"
            placeholder="Ketik atau tempel path folder / berkas PDF di PC (misal: C:\Dokumen\Checklist atau D:\file.pdf)..."
            value={manualPath}
            onChange={(e) => setManualPath(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') handleManualScan(); }}
            disabled={loading || processing}
            style={{
              flex: 1,
              padding: '0.45rem 0.75rem',
              borderRadius: '7px',
              border: '1px solid var(--border-color)',
              background: 'var(--bg-input, var(--bg-secondary))',
              color: 'var(--text-primary)',
              fontSize: '0.825rem',
              fontFamily: 'monospace'
            }}
          />
          <button
            onClick={handleManualScan}
            disabled={loading || processing || !manualPath.trim()}
            style={{
              padding: '0.45rem 0.9rem',
              background: 'var(--accent)',
              color: '#ffffff',
              border: 'none',
              borderRadius: '7px',
              cursor: (loading || processing || !manualPath.trim()) ? 'not-allowed' : 'pointer',
              fontSize: '0.825rem',
              fontWeight: 600,
              whiteSpace: 'nowrap',
              display: 'flex',
              alignItems: 'center',
              gap: '0.35rem'
            }}
          >
            🔍 Pindai Path
          </button>
        </div>
      </div>

      {/* ── FEEDBACK ALERT ── */}
      {feedback && (
        <div
          style={{
            padding: '0.75rem 1rem',
            borderRadius: '8px',
            fontSize: '0.85rem',
            fontWeight: 500,
            background: feedback.type === 'success' ? 'rgba(34, 197, 94, 0.15)' :
                        feedback.type === 'error' ? 'rgba(239, 68, 68, 0.15)' : 'rgba(59, 130, 246, 0.15)',
            color: feedback.type === 'success' ? '#22c55e' :
                   feedback.type === 'error' ? '#ef4444' : '#3b82f6',
            border: `1px solid ${feedback.type === 'success' ? '#22c55e' : feedback.type === 'error' ? '#ef4444' : '#3b82f6'}`
          }}
        >
          {feedback.text}
        </div>
      )}

      {/* ── BATCH CONTROLS & MASTER DATE PICKER ── */}
      {items.length > 0 && (
        <div
          style={{
            background: 'var(--bg-card)',
            border: '1px solid var(--border-color)',
            borderRadius: '10px',
            padding: '0.85rem 1.25rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '1rem'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--text-secondary)' }}>
              Set Tanggal Target Bersama:
            </span>
            <input
              type="date"
              value={masterDate}
              onChange={(e) => setMasterDate(e.target.value)}
              style={{
                padding: '0.4rem 0.6rem',
                borderRadius: '6px',
                border: '1px solid var(--border-color)',
                background: 'var(--bg-input, var(--bg-secondary))',
                color: 'var(--text-primary)',
                fontSize: '0.85rem',
                outline: 'none'
              }}
            />
            <button
              onClick={handleApplyMasterDate}
              disabled={processing}
              style={{
                padding: '0.4rem 0.75rem',
                background: 'var(--bg-secondary)',
                color: 'var(--accent)',
                border: '1px solid var(--accent)',
                borderRadius: '6px',
                cursor: 'pointer',
                fontSize: '0.825rem',
                fontWeight: 600
              }}
            >
              Terapkan ke Semua ({selectedCount})
            </button>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '1.25rem' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', cursor: 'pointer', fontSize: '0.825rem', color: 'var(--text-secondary)' }}>
              <input
                type="checkbox"
                checked={createBackup}
                onChange={(e) => setCreateBackup(e.target.checked)}
                disabled={processing}
                style={{ cursor: 'pointer' }}
              />
              Buat salinan cadangan (.bak)
            </label>

            <span style={{ fontSize: '0.825rem', color: 'var(--text-muted)' }}>
              Terpilih: <strong>{selectedCount}</strong> dari <strong>{items.length}</strong> berkas
            </span>
          </div>
        </div>
      )}

      {/* ── TABEL BERKAS / DROPZONE CONTAINER ── */}
      <div
        style={{
          flex: 1,
          minHeight: '180px',
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
          borderRadius: '10px',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden'
        }}
      >
        {items.length === 0 ? (
          <div
            style={{
              flex: 1,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '3rem',
              color: 'var(--text-muted)',
              textAlign: 'center'
            }}
          >
            <div style={{ fontSize: '3rem', marginBottom: '1rem', opacity: 0.6 }}>📑</div>
            <h4 style={{ margin: 0, color: 'var(--text-primary)', fontSize: '1.1rem' }}>
              Belum ada berkas PDF yang dipilih
            </h4>
            <p style={{ margin: '0.5rem 0 1.5rem 0', fontSize: '0.85rem', maxWidth: '420px', lineHeight: 1.5 }}>
              Klik tombol <strong>Pilih Berkas PDF</strong> untuk memilih berkas satuan/banyak, atau <strong>Pilih Folder</strong> untuk memindai seluruh direktori.
            </p>
            <button
              onClick={handleSelectFiles}
              style={{
                padding: '0.6rem 1.25rem',
                background: 'var(--accent)',
                color: '#ffffff',
                border: 'none',
                borderRadius: '8px',
                cursor: 'pointer',
                fontSize: '0.875rem',
                fontWeight: 600
              }}
            >
              Pilih Berkas PDF...
            </button>
          </div>
        ) : (
          <div style={{ flex: 1, minHeight: 0, overflowY: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.825rem' }}>
              <thead
                style={{
                  position: 'sticky',
                  top: 0,
                  background: 'var(--bg-card)',
                  borderBottom: '2px solid var(--border-color)',
                  zIndex: 10,
                  color: 'var(--text-secondary)'
                }}
              >
                <tr>
                  <th style={{ padding: '0.65rem 0.75rem', width: '40px', textAlign: 'center' }}>
                    <input
                      type="checkbox"
                      checked={allSelected}
                      onChange={handleToggleSelectAll}
                      disabled={processing}
                      style={{ cursor: 'pointer' }}
                    />
                  </th>
                  <th style={{ padding: '0.65rem 0.75rem' }}>Nama Berkas Asli</th>
                  <th style={{ padding: '0.65rem 0.75rem', width: '130px' }}>Tanggal Asli</th>
                  <th style={{ padding: '0.65rem 0.75rem', width: '160px' }}>Tanggal Baru</th>
                  <th style={{ padding: '0.65rem 0.75rem' }}>Pratinjau Nama Berkas Baru</th>
                  <th style={{ padding: '0.65rem 0.75rem', width: '110px', textAlign: 'center' }}>Status</th>
                  <th style={{ padding: '0.65rem 0.75rem', width: '50px', textAlign: 'center' }}>Aksi</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item, idx) => {
                  const previewName = computePreviewFilename(item.filename, item.new_date);
                  const isModified = previewName !== item.filename;

                  return (
                    <tr
                      key={item.path || idx}
                      style={{
                        borderBottom: '1px solid var(--border-color)',
                        background: item.selected ? 'transparent' : 'rgba(0, 0, 0, 0.05)',
                        opacity: item.selected ? 1 : 0.65
                      }}
                    >
                      {/* Checkbox */}
                      <td style={{ padding: '0.65rem 0.75rem', textAlign: 'center' }}>
                        <input
                          type="checkbox"
                          checked={item.selected}
                          onChange={() => handleToggleSelectItem(idx)}
                          disabled={processing}
                          style={{ cursor: 'pointer' }}
                        />
                      </td>

                      {/* Nama Asli */}
                      <td style={{ padding: '0.65rem 0.75rem', color: 'var(--text-primary)', fontWeight: 500, wordBreak: 'break-all' }}>
                        {item.filename}
                      </td>

                      {/* Tanggal Terdeteksi */}
                      <td style={{ padding: '0.65rem 0.75rem' }}>
                        {item.detected_date ? (
                          <span
                            style={{
                              display: 'inline-block',
                              padding: '0.2rem 0.45rem',
                              borderRadius: '4px',
                              background: 'rgba(59, 130, 246, 0.12)',
                              color: '#3b82f6',
                              fontWeight: 600,
                              fontSize: '0.775rem'
                            }}
                          >
                            {item.detected_date}
                          </span>
                        ) : (
                          <span style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>-</span>
                        )}
                      </td>

                      {/* Input Tanggal Baru */}
                      <td style={{ padding: '0.65rem 0.75rem' }}>
                        <input
                          type="date"
                          value={item.new_date || ''}
                          onChange={(e) => handleUpdateItemDate(idx, e.target.value)}
                          disabled={processing || !item.selected}
                          style={{
                            padding: '0.25rem 0.45rem',
                            borderRadius: '5px',
                            border: '1px solid var(--border-color)',
                            background: 'var(--bg-input, var(--bg-secondary))',
                            color: 'var(--text-primary)',
                            fontSize: '0.8rem',
                            outline: 'none',
                            width: '100%',
                            boxSizing: 'border-box'
                          }}
                        />
                      </td>

                      {/* Pratinjau Nama Baru */}
                      <td
                        style={{
                          padding: '0.65rem 0.75rem',
                          color: isModified ? 'var(--accent)' : 'var(--text-secondary)',
                          fontWeight: isModified ? 600 : 400,
                          wordBreak: 'break-all'
                        }}
                      >
                        {previewName}
                      </td>

                      {/* Status */}
                      <td style={{ padding: '0.65rem 0.75rem', textAlign: 'center' }}>
                        {item.execution_status === 'ready' && (() => {
                          const entry = entryForItem(item);
                          return entry && !entry.ok ? (
                            <button
                              type="button"
                              onClick={(e) => focusEntry(entry.key, e)}
                              title={entry.reason}
                              style={{
                                background: 'rgba(234, 179, 8, 0.15)',
                                color: '#eab308',
                                border: '1px solid rgba(234, 179, 8, 0.5)',
                                borderRadius: '5px',
                                padding: '0.2rem 0.45rem',
                                cursor: 'pointer',
                                fontSize: '0.75rem',
                                fontWeight: 600
                              }}
                            >
                              Konflik ↘
                            </button>
                          ) : (
                            <span style={{ color: '#22c55e', fontWeight: 600, fontSize: '0.75rem' }}>✓ Siap</span>
                          );
                        })()}
                        {item.execution_status === 'processing' && (
                          <span style={{ color: '#eab308', fontWeight: 600, fontSize: '0.75rem' }}>⏳ Memproses...</span>
                        )}
                        {item.execution_status === 'success' && (
                          <span style={{ color: '#22c55e', fontWeight: 600, fontSize: '0.75rem' }}>✓ Berhasil</span>
                        )}
                        {item.execution_status === 'conflict' && (() => {
                          const entry = entryForItem(item);
                          return (
                            <button
                              type="button"
                              onClick={(e) => focusEntry(entry ? entry.key : normPathKey(item.path), e)}
                              title={item.error_msg || (entry && entry.reason) || 'Dilewati karena konflik'}
                              style={{
                                background: 'rgba(234, 179, 8, 0.15)',
                                color: '#eab308',
                                border: '1px solid rgba(234, 179, 8, 0.5)',
                                borderRadius: '5px',
                                padding: '0.2rem 0.45rem',
                                cursor: 'pointer',
                                fontSize: '0.75rem',
                                fontWeight: 600
                              }}
                            >
                              ⚠ Dilewati ↘
                            </button>
                          );
                        })()}
                        {item.execution_status === 'error' && (
                          <span style={{ color: '#ef4444', fontWeight: 600, fontSize: '0.75rem' }} title={item.error_msg || 'Gagal'}>
                            ✗ Gagal
                          </span>
                        )}
                      </td>

                      {/* Aksi Hapus */}
                      <td style={{ padding: '0.65rem 0.75rem', textAlign: 'center' }}>
                        <button
                          onClick={() => handleRemoveItem(idx)}
                          disabled={processing}
                          style={{
                            background: 'transparent',
                            border: 'none',
                            color: 'var(--text-muted)',
                            cursor: 'pointer',
                            fontSize: '0.9rem'
                          }}
                          title="Hapus dari daftar"
                        >
                          ✕
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── LOG PEMERIKSAAN BERKAS (Task 1) ── */}
      {items.length > 0 && (
        <div style={{
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
          borderRadius: '10px',
          overflow: 'hidden',
          flexShrink: 0
        }}>
          <button
            type="button"
            onClick={() => setLogOpen(v => !v)}
            style={{
              width: '100%',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem',
              padding: '0.7rem 0.9rem',
              background: 'transparent',
              border: 'none',
              color: 'var(--text-primary)',
              cursor: 'pointer',
              textAlign: 'left',
              fontSize: '0.875rem'
            }}
          >
            <span style={{ color: 'var(--accent)' }}>{logOpen ? '▾' : '▸'}</span>
            <strong>Log pemeriksaan berkas</strong>
            {skippedCount > 0 && (
              <span style={{ color: '#eab308', fontSize: '0.8rem', fontWeight: 600 }}>
                {skippedCount} berkas konflik
              </span>
            )}
            {checking && <span style={{ color: 'var(--text-muted)', fontSize: '0.75rem' }}>Memeriksa…</span>}
            <span style={{ marginLeft: 'auto', color: 'var(--text-muted)', fontSize: '0.75rem' }}>
              Klik untuk buka / tutup
            </span>
          </button>

          {logOpen && (
            <>
              <div style={{
                display: 'flex', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap',
                padding: '0 0.9rem 0.65rem', fontSize: '0.8rem'
              }}>
                <button
                  type="button"
                  aria-pressed={logFilter === 'conflict'}
                  onClick={() => { setLogFilter('conflict'); setFocusKey(''); }}
                  style={{
                    padding: '0.3rem 0.6rem', borderRadius: '5px', cursor: 'pointer',
                    background: logFilter === 'conflict' ? 'rgba(234,179,8,0.15)' : 'var(--bg-secondary)',
                    color: logFilter === 'conflict' ? '#eab308' : 'var(--text-secondary)',
                    border: '1px solid var(--border-color)', fontWeight: logFilter === 'conflict' ? 600 : 400
                  }}
                >
                  Konflik ({logEntries.filter(e => !e.ok || e.execStatus === 'skipped' || e.execStatus === 'failed').length})
                </button>
                <button
                  type="button"
                  aria-pressed={logFilter === 'all'}
                  onClick={() => { setLogFilter('all'); setFocusKey(''); }}
                  style={{
                    padding: '0.3rem 0.6rem', borderRadius: '5px', cursor: 'pointer',
                    background: logFilter === 'all' ? 'rgba(234,179,8,0.15)' : 'var(--bg-secondary)',
                    color: logFilter === 'all' ? '#eab308' : 'var(--text-secondary)',
                    border: '1px solid var(--border-color)', fontWeight: logFilter === 'all' ? 600 : 400
                  }}
                >
                  Semua ({logEntries.length})
                </button>
                <button
                  type="button"
                  onClick={handleCopyLog}
                  style={{
                    marginLeft: 'auto', padding: '0.3rem 0.6rem', borderRadius: '5px',
                    cursor: 'pointer', background: 'var(--bg-secondary)',
                    color: 'var(--text-secondary)', border: '1px solid var(--border-color)'
                  }}
                >
                  {copyState}
                </button>
              </div>

              <div
                ref={logListRef}
                tabIndex={0}
                aria-label="Catatan pemeriksaan berkas"
                style={{ maxHeight: '200px', overflowY: 'auto', padding: '0 0.9rem 0.6rem' }}
              >
                {visibleEntries.length === 0 ? (
                  <div style={{ color: 'var(--text-muted)', fontSize: '0.8rem', padding: '0.5rem 0' }}>
                    {checking ? 'Memeriksa berkas…' : 'Tidak ada catatan konflik. Semua berkas siap diproses.'}
                  </div>
                ) : visibleEntries.map((e) => {
                  const tone = entryTone(e);
                  const focused = focusKey && focusKey === e.key;
                  return (
                    <div
                      key={e.key + (e.time || '')}
                      data-log-key={e.key}
                      style={{
                        borderLeft: `3px solid ${tone.border}`,
                        padding: '0.5rem 0 0.5rem 0.7rem',
                        margin: '0.5rem 0',
                        background: focused ? 'rgba(234,179,8,0.12)' : 'transparent',
                        overflowWrap: 'anywhere',
                        fontSize: '0.8rem'
                      }}
                    >
                      <time style={{ color: 'var(--text-muted)', fontFamily: 'monospace', fontSize: '0.72rem', marginRight: '0.5rem' }}>
                        {e.time}
                      </time>
                      <strong style={{ color: tone.color }}>{tone.label}</strong>
                      {e.source && <div style={{ color: 'var(--text-primary)' }}>{e.source}</div>}
                      {e.sources.length > 0 && (
                        <div style={{ color: 'var(--text-secondary)' }}>
                          Bersama: {e.sources.join(', ')}
                        </div>
                      )}
                      {(e.reason || e.execReason) && (
                        <div style={{ color: 'var(--text-secondary)' }}>{e.reason || e.execReason}</div>
                      )}
                      {e.target && <div style={{ color: 'var(--text-muted)' }}>Tujuan: {e.target}</div>}
                      {e.action && <div style={{ color: 'var(--text-muted)' }}>Tindakan: {e.action}</div>}
                      {e.suggestion && <div style={{ color: 'var(--text-muted)', fontStyle: 'italic' }}>{e.suggestion}</div>}
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      )}

      {/* ── BOTTOM ACTION BAR ── */}
      {items.length > 0 && (
        <div
          style={{
            background: 'var(--bg-card)',
            border: '1px solid var(--border-color)',
            borderRadius: '10px',
            padding: '0.85rem 1.25rem',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '1rem',
            flexWrap: 'wrap'
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
              {selectedCount} dipilih · <strong style={{ color: '#22c55e' }}>{readyCount} siap</strong> · <strong style={{ color: '#eab308' }}>{skippedCount} dilewati</strong>
              {failedCount > 0 && <strong style={{ color: '#ef4444' }}> · {failedCount} gagal</strong>}
            </span>
            {createBackup && (
              <span style={{ fontSize: '0.75rem', padding: '0.2rem 0.5rem', borderRadius: '4px', background: 'rgba(234, 179, 8, 0.15)', color: '#ca8a04', fontWeight: 500 }}>
                Mode Cadangan (.bak) Aktif
              </span>
            )}
          </div>

          <button
            onClick={handleExecute}
            disabled={cannotRun}
            style={{
              padding: '0.65rem 1.5rem',
              background: cannotRun ? 'var(--bg-secondary)' : 'linear-gradient(135deg, #FF7300 0%, #E05300 100%)',
              color: cannotRun ? 'var(--text-muted)' : '#ffffff',
              border: 'none',
              borderRadius: '8px',
              cursor: cannotRun ? 'not-allowed' : 'pointer',
              fontSize: '0.875rem',
              fontWeight: 700,
              boxShadow: cannotRun ? 'none' : '0 3px 8px rgba(255, 115, 0, 0.3)',
              display: 'flex',
              alignItems: 'center',
              gap: '0.5rem'
            }}
          >
            {processing ? '⏳ Sedang Memproses...' : `🚀 Mulai Ubah Tanggal (${readyCount} Berkas)`}
          </button>
        </div>
      )}
        </div>
      )}
    </div>
  );
}
