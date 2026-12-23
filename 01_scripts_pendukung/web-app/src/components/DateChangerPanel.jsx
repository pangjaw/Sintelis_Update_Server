// =============================================================================
// DateChangerPanel.jsx — Komponen Editor Dokumen PDF & Nama Berkas
// =============================================================================

import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import PersonnelChangerSubTab from './PersonnelChangerSubTab';
import './Task13aPanels.css';
import './DocCorePanels.css';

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

export default function DateChangerPanel({ isActive = true, incomingJob = null, onIncomingJobHandled = null }) {
  const [activeSubTab, setActiveSubTab] = useState('date'); // 'date' | 'personnel'
  const [personnelMounted, setPersonnelMounted] = useState(false);
  const [personnelBusy, setPersonnelBusy] = useState(false);
  const personnelRef = useRef(null);
  const handleSubTabChange = (tab) => {
    setActiveSubTab(tab);
    if (tab === 'personnel') setPersonnelMounted(true);
  };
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
  const [logOpen, setLogOpen] = useState(false);
  const [logFilter, setLogFilter] = useState('conflict');
  const [focusKey, setFocusKey] = useState('');
  const [copyState, setCopyState] = useState('Salin log');
  const checkSeq = useRef(0);
  const lastCheckedSig = useRef('');
  const frozenCheckSig = useRef(''); // log akhir bertahan sampai pilihan berubah
  const logListRef = useRef(null);

  // Master datepicker state (default: hari ini)
  const [masterDate, setMasterDate] = useState(() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  });
  const [manualPath, setManualPath] = useState('');
  const [docQuery, setDocQuery] = useState('');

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

  const handleLoadIncomingJob = async () => {
    if (!incomingJob) return;
    const paths = (incomingJob.files || [])
      .map(f => (f && typeof f.path === 'string' ? f.path.trim() : ''))
      .filter(p => /\.pdf$/i.test(p));
    if (paths.length === 0) {
      if (typeof onIncomingJobHandled === 'function') onIncomingJobHandled(incomingJob.id);
      setFeedback({ type: 'error', text: 'Handoff tidak memuat path PDF yang valid; tidak ada berkas yang dimuat.' });
      return;
    }
    if (activeSubTab === 'personnel') {
      if (personnelRef.current && typeof personnelRef.current.loadPaths === 'function') {
        await personnelRef.current.loadPaths(paths);
      }
    } else {
      await handleScanPaths(paths);
    }
    if (typeof onIncomingJobHandled === 'function') onIncomingJobHandled(incomingJob.id);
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

        // Log akhir membedakan berhasil, dilewati, dan gagal. Hasil apply
        // mengungguli status/judul/detail preflight, termasuk konflik yang baru
        // muncul saat publikasi atau kegagalan tulis.
        const resultTime = nowLabel();
        setLogEntries(prev => prev.map(e => {
          const r = resultMap[e.key];
          if (!r) return e;
          if (r.ok) {
            return {
              ...e,
              time: resultTime,
              ok: true,
              execStatus: 'success',
              execReason: r.reason || '',
              title: 'Berhasil disimpan',
              reason: r.reason || '',
              action: r.action || '',
              suggestion: r.suggestion || '',
              sources: r.conflicts_with || e.sources,
              target: r.new_path || r.target_path || r.target_name || e.target
            };
          }
          const skipped = !!r.conflict;
          return {
            ...e,
            time: resultTime,
            ok: false,
            execStatus: skipped ? 'skipped' : 'failed',
            execReason: r.reason || r.error || '',
            title: skipped ? 'Dilewati' : 'Gagal',
            reason: r.reason || r.error || '',
            action: r.action || '',
            suggestion: r.suggestion || '',
            sources: r.conflicts_with || e.sources,
            target: r.target_path || r.target_name || e.target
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
        // Hasil eksekusi bukan hasil pemeriksaan baru: kunci log akhir dengan
        // signature pasca-apply agar tidak memicu check tambahan, dan tombol
        // dinonaktifkan sampai pengguna mengubah pilihan secara efektif.
        frozenCheckSig.current = postSig;
        lastCheckedSig.current = postSig;
        setCheckAppliedSig(postSig);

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
      lastCheckedSig.current = '';
      frozenCheckSig.current = '';
      setLogEntries([]);
      setCheckAppliedSig('');
      setChecking(false);
      return;
    }
    if (processing) return; // jangan kirim pemeriksaan saat eksekusi berjalan
    if (lastCheckedSig.current === checkSignature) {
      setChecking(false);
      return;
    }
    if (frozenCheckSig.current && frozenCheckSig.current === checkSignature) {
      lastCheckedSig.current = checkSignature;
      setCheckAppliedSig(checkSignature);
      setChecking(false);
      return; // pertahankan log akhir hasil eksekusi
    }

    // Satu cek per perubahan efektif; refs tidak memicu effect kedua.
    frozenCheckSig.current = '';
    lastCheckedSig.current = '';
    setCheckAppliedSig('');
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
        lastCheckedSig.current = checkSignature;
        setCheckAppliedSig(checkSignature);
        // Status tabel mengikuti pemeriksaan baru, bukan hasil apply sebelumnya.
        setItems(prev => prev.map(i => (
          i.execution_status === 'conflict' || i.execution_status === 'success' || i.execution_status === 'error'
            ? { ...i, execution_status: 'ready', error_msg: null }
            : i
        )));
        let autoOpenLog = true;
        try { autoOpenLog = localStorage.getItem('sintelis_auto_open_conflict_log') !== '0'; } catch (_) {}
        if (autoOpenLog && (data.items || []).some(e => !e.ok)) setLogOpen(true);
      })
      .catch(err => {
        if (seq !== checkSeq.current) return;
        setFeedback({ type: 'error', text: 'Gagal memeriksa berkas: ' + err.message });
        setCheckAppliedSig('');
        setLogEntries([]);
      })
      .finally(() => { if (seq === checkSeq.current) setChecking(false); });
  }, [checkSignature, processing]);

  const checkCurrent = !checking && checkAppliedSig === checkSignature;
  const selectedCount = useMemo(() => items.filter(i => i.selected).length, [items]);
  const isConflictEntry = (e) => !e.ok || e.execStatus === 'skipped' || e.execStatus === 'failed';
  // Saat log akhir hasil eksekusi dibekukan, keberhasilan tidak dihitung sebagai "siap".
  const readyCount = checkCurrent
    ? logEntries.filter(e => e.ok && !e.execStatus).length
    : 0;
  const skippedCount = checkCurrent
    ? logEntries.filter(e => e.execStatus === 'skipped' || (!e.execStatus && !e.ok)).length
    : 0;
  const failedCount = checkCurrent ? logEntries.filter(e => e.execStatus === 'failed').length : 0;
  const conflictCount = checkCurrent ? logEntries.filter(isConflictEntry).length : 0;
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
    ? logEntries.filter(isConflictEntry)
    : logEntries;

  const shownItems = useMemo(() => {
    const q = docQuery.trim().toLowerCase();
    return items
      .map((item, idx) => ({ item, idx }))
      .filter(({ item }) => !q || `${item.filename} ${item.path || ''} ${item.detected_date || ''}`.toLowerCase().includes(q));
  }, [items, docQuery]);

  const handleCopyLog = async () => {
    const text = visibleEntries.map(e =>
      `[${e.time}] ${e.execStatus === 'success' ? 'Berhasil' : e.execStatus === 'skipped' ? 'Dilewati' : e.execStatus === 'failed' ? 'Gagal' : (e.ok ? 'Siap' : 'Konflik')} — ${e.source}\n` +
      `${e.reason}${e.target ? `\nTujuan: ${e.target}` : ''}${e.action ? `\nTindakan: ${e.action}` : ''}${e.suggestion ? `\n${e.suggestion}` : ''}`
    ).join('\n\n');
    try {
      await navigator.clipboard.writeText(text);
      setCopyState('Tersalin');
    } catch {
      setCopyState('Gagal menyalin');
    }
  };

  return (
    <div className="t13a-page doc-panel" data-panel="doc">
      <div className="t13a-toolbar">
        <div className="t13a-group" role="tablist" aria-label="Alat Editor Dokumen">
          <button
            type="button"
            role="tab"
            aria-selected={activeSubTab === 'date'}
            aria-pressed={activeSubTab === 'date'}
            className={activeSubTab === 'date' ? 'active' : ''}
            onClick={() => handleSubTabChange('date')}
          >
            📅 Tanggal
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeSubTab === 'personnel'}
            aria-pressed={activeSubTab === 'personnel'}
            className={activeSubTab === 'personnel' ? 'active' : ''}
            onClick={() => handleSubTabChange('personnel')}
          >
            👥 Ubah Personil &amp; No. SC
          </button>
        </div>
        {activeSubTab === 'date' && (
          <>
            <button
              type="button"
              className="t13a-btn primary"
              onClick={handleSelectFiles}
              disabled={loading || processing}
            >
              + PDF
            </button>
            {items.length > 0 && (
              <button
                type="button"
                className="t13a-btn compact"
                onClick={() => { setItems([]); setDocQuery(''); }}
                disabled={loading || processing}
                title="Bersihkan daftar berkas"
              >
                Bersihkan
              </button>
            )}
            <div className="t13a-spacer" />
            <input
              type="search"
              className="t13a-search"
              placeholder="Cari berkas dokumen…"
              aria-label="Cari berkas Editor Dokumen"
              value={docQuery}
              onChange={(e) => setDocQuery(e.target.value)}
            />
          </>
        )}
      </div>

      {incomingJob && (
        <div className="t13a-handoff-review doc-handoff-review" role="region" aria-label="Tinjau handoff Editor Dokumen">
          <div className="t13a-hint">
            <strong>Tinjau berkas dari {incomingJob.folder || '(folder sumber)'}</strong>
            <div className="t13a-path-text">Tujuan: Editor Dokumen (Tanggal / Personil &amp; No. SC)</div>
            <ul className="t13a-handoff-files">
              {(incomingJob.files || []).map(f => (
                <li key={f.path} title={f.path}>{f.name}</li>
              ))}
            </ul>
            <small className="t13a-note">
              Daftar dan pilihan aktif di bawah tidak diganti otomatis; berkas hanya ditambahkan setelah Anda meninjau dan mengonfirmasi.
            </small>
          </div>
          <div className="t13a-inline t13a-inline-wrap">
            <button
              type="button"
              className="t13a-btn primary compact"
              onClick={handleLoadIncomingJob}
              disabled={activeSubTab === 'personnel' ? personnelBusy : (loading || processing)}
            >
              Muat daftar PDF
            </button>
            <button
              type="button"
              className="t13a-btn compact"
              onClick={() => { if (typeof onIncomingJobHandled === 'function') onIncomingJobHandled(incomingJob.id); }}
            >
              Abaikan
            </button>
          </div>
        </div>
      )}

      <div
        className="doc-date-slot"
        style={{ display: activeSubTab === 'date' ? 'flex' : 'none' }}
      >
          <div
            className="t13a-split doc-split"
            onDrop={handleDrop}
            onDragOver={handleDragOver}
          >
            <div className="t13a-center doc-center">
              <div className="t13a-folder dropzone doc-source">
                <svg className="t13a-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
                <div className="t13a-grow">
                  <b>Sumber PDF</b>
                  <div className="t13a-path-text">
                    {items.length > 0
                      ? `${items.length} berkas PDF dipilih`
                      : 'Pilih berkas PDF, folder, atau tarik PDF ke sini'}
                  </div>
                  <div className="t13a-inline t13a-inline-wrap doc-source-actions">
                    <button
                      type="button"
                      className="t13a-btn"
                      onClick={handleSelectFiles}
                      disabled={loading || processing}
                    >
                      📄 Pilih Berkas PDF
                    </button>
                    <button
                      type="button"
                      className="t13a-btn"
                      onClick={handleSelectFolder}
                      disabled={loading || processing}
                    >
                      📁 Pilih Folder
                    </button>
                    <input
                      type="text"
                      className="t13a-path-input doc-path-input"
                      placeholder="Masukkan path folder / berkas PDF di PC..."
                      value={manualPath}
                      onChange={(e) => setManualPath(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter') handleManualScan(); }}
                      disabled={loading || processing}
                    />
                    <button
                      type="button"
                      className="t13a-btn"
                      onClick={handleManualScan}
                      disabled={loading || processing || !manualPath.trim()}
                    >
                      🔍 Pindai Path
                    </button>
                  </div>
                  <small className="t13a-note">
                    Mengganti nama berkas (DD-MM-YYYY), formulir Halaman 1, dan header Halaman Foto. Watermark foto tetap asli.
                  </small>
                </div>
              </div>

              {feedback && (
                <div className={`message ${feedback.type} t13a-banner`} role="status">
                  {feedback.text}
                </div>
              )}

              {items.length > 0 && (
                <div className="t13a-toolbar doc-batch" aria-label="Kontrol tanggal massal">
                  <label className="t13a-inline doc-master-date">
                    <span className="t13a-note">Tanggal target bersama</span>
                    <input
                      type="date"
                      className="t13a-input doc-date-input"
                      value={masterDate}
                      onChange={(e) => setMasterDate(e.target.value)}
                      disabled={processing}
                      aria-label="Tanggal target bersama"
                    />
                  </label>
                  <button
                    type="button"
                    className="t13a-btn"
                    onClick={handleApplyMasterDate}
                    disabled={processing}
                  >
                    Terapkan ke Semua ({selectedCount})
                  </button>
                  <span className="t13a-note">
                    Terpilih: <strong>{selectedCount}</strong> dari <strong>{items.length}</strong> berkas
                  </span>
                </div>
              )}

              <div className="t13a-row spread">
                <h2 className="t13a-title">Daftar berkas</h2>
                <small className="t13a-note">
                  {items.length > 0 ? `${shownItems.length} dari ${items.length} berkas ditampilkan` : 'Belum ada berkas'}
                </small>
              </div>

              {items.length === 0 ? (
                <div className="t13a-hint doc-empty">
                  <h4 style={{ margin: 0, color: 'var(--text-primary)', fontSize: '0.95rem' }}>
                    Belum ada berkas PDF yang dipilih
                  </h4>
                  <p style={{ margin: '0.35rem 0 0', fontSize: '0.8rem', lineHeight: 1.5 }}>
                    Klik tombol <strong>Pilih Berkas PDF</strong> untuk memilih berkas satuan/banyak, atau <strong>Pilih Folder</strong> untuk memindai seluruh direktori. Tarik &amp; lepas PDF juga didukung.
                  </p>
                </div>
              ) : (
                <div className="t13a-table-wrap doc-table-wrap">
                  <table className="t13a-table doc-table">
                    <thead>
                      <tr>
                        <th style={{ width: '34px', textAlign: 'center' }}>
                          <input
                            type="checkbox"
                            checked={allSelected}
                            onChange={handleToggleSelectAll}
                            disabled={processing}
                            aria-label="Pilih semua berkas"
                            style={{ cursor: 'pointer' }}
                          />
                        </th>
                        <th>Nama Berkas Asli</th>
                        <th style={{ width: '112px' }}>Tanggal Asli</th>
                        <th style={{ width: '132px' }}>Tanggal Baru</th>
                        <th>Pratinjau Nama Berkas Baru</th>
                        <th style={{ width: '108px', textAlign: 'center' }}>Status</th>
                        <th style={{ width: '44px', textAlign: 'center' }}>Aksi</th>
                      </tr>
                    </thead>
                    <tbody>
                      {shownItems.length === 0 ? (
                        <tr>
                          <td colSpan={7} className="t13a-empty">Tidak ada berkas yang cocok dengan pencarian.</td>
                        </tr>
                      ) : shownItems.map(({ item, idx }) => {
                        const previewName = computePreviewFilename(item.filename, item.new_date);
                        const isModified = previewName !== item.filename;
                        const entry = entryForItem(item);

                        return (
                          <tr
                            key={item.path || idx}
                            className={item.selected ? '' : 'doc-row-unselected'}
                          >
                            <td style={{ textAlign: 'center' }}>
                              <input
                                type="checkbox"
                                checked={item.selected}
                                onChange={() => handleToggleSelectItem(idx)}
                                disabled={processing}
                                aria-label={`Pilih ${item.filename}`}
                                style={{ cursor: 'pointer' }}
                              />
                            </td>
                            <td title={item.path || item.filename}>
                              {item.filename}
                            </td>
                            <td>
                              {item.detected_date ? (
                                <span className="t13a-status note">{item.detected_date}</span>
                              ) : (
                                <span className="t13a-muted">-</span>
                              )}
                            </td>
                            <td>
                              <input
                                type="date"
                                className="doc-date-input"
                                value={item.new_date || ''}
                                onChange={(e) => handleUpdateItemDate(idx, e.target.value)}
                                disabled={processing || !item.selected}
                                aria-label={`Tanggal baru ${item.filename}`}
                              />
                            </td>
                            <td className={isModified ? 'doc-preview-name modified' : 'doc-preview-name'} title={previewName}>
                              {previewName}
                            </td>
                            <td style={{ textAlign: 'center' }}>
                              {item.execution_status === 'ready' && (
                                entry && !entry.ok ? (
                                  <button
                                    type="button"
                                    className="doc-status-btn conflict"
                                    onClick={(e) => focusEntry(entry.key, e)}
                                    title={entry.reason}
                                  >
                                    Konflik ↘
                                  </button>
                                ) : (
                                  <span className="doc-status-text ok">✓ Siap</span>
                                )
                              )}
                              {item.execution_status === 'processing' && (
                                <span className="doc-status-text warn">⏳ Memproses...</span>
                              )}
                              {item.execution_status === 'success' && (
                                <span className="doc-status-text ok">✓ Berhasil</span>
                              )}
                              {item.execution_status === 'conflict' && (
                                <button
                                  type="button"
                                  className="doc-status-btn conflict"
                                  onClick={(e) => focusEntry(entry ? entry.key : normPathKey(item.path), e)}
                                  title={item.error_msg || (entry && entry.reason) || 'Dilewati karena konflik'}
                                >
                                  ⚠ Dilewati ↘
                                </button>
                              )}
                              {item.execution_status === 'error' && (
                                <span className="doc-status-text bad" title={item.error_msg || 'Gagal'}>✗ Gagal</span>
                              )}
                            </td>
                            <td style={{ textAlign: 'center' }}>
                              <button
                                type="button"
                                className="t13a-btn compact"
                                onClick={() => handleRemoveItem(idx)}
                                disabled={processing}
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

            <aside className="t13a-side doc-side" aria-label="Ringkasan dan aksi Editor Dokumen">
              <h3>Ringkasan dokumen</h3>
              {(() => {
                const primary = items.find(i => i.selected) || items[0];
                const primaryPreview = primary ? computePreviewFilename(primary.filename, primary.new_date) : '';
                if (!primary) {
                  return (
                    <div className="t13a-hint doc-empty">
                      Belum ada berkas dipilih. Ringkasan data asli akan tampil setelah PDF dipindai; panel ini tidak merender pratinjau halaman PDF.
                    </div>
                  );
                }
                return (
                  <div className="doc-summary" aria-label="Ringkasan berkas terpilih">
                    <div><span>Berkas</span><b>{primary.filename}</b></div>
                    <div><span>Lokasi</span><b>{primary.path || '—'}</b></div>
                    <div><span>Tanggal asli</span><b>{primary.detected_date || '—'}</b></div>
                    <div><span>Tanggal baru</span><b>{primary.new_date || '—'}</b></div>
                    <div><span>Pratinjau nama</span><b>{primaryPreview}</b></div>
                    <small className="t13a-note">
                      Data di atas berasal dari hasil pindai. Nama baru dihitung dari nama berkas dan tanggal; halaman PDF tidak dipratinjau di panel ini.
                    </small>
                  </div>
                );
              })()}
              <div className="t13a-field">
                <label>Tanggal baru (massal)</label>
                <div className="t13a-hint doc-master-display">{masterDate || '—'}</div>
              </div>
              <label className="t13a-check">
                <input
                  type="checkbox"
                  checked={createBackup}
                  onChange={(e) => setCreateBackup(e.target.checked)}
                  disabled={processing}
                />
                Buat salinan cadangan (.bak)
              </label>
              <div className="t13a-hint t13a-note">
                Pemeriksaan konflik berjalan otomatis sebelum perubahan. Berkas asli tetap utuh bila konflik ditemukan.
              </div>
            </aside>
          </div>

          {items.length > 0 && (
            <div className="t13a-log doc-log">
              <button
                type="button"
                className="doc-log-head"
                onClick={() => setLogOpen(v => !v)}
                aria-expanded={logOpen}
              >
                <span className="doc-log-caret">{logOpen ? '▾' : '▸'}</span>
                <strong>Log pemeriksaan berkas</strong>
                {skippedCount > 0 && (
                  <span className="doc-log-conflict-count">{skippedCount} berkas konflik</span>
                )}
                {checking && <span className="t13a-note">Memeriksa…</span>}
                <span className="t13a-spacer" />
                <small className="t13a-note">Klik untuk buka / tutup</small>
              </button>

              {logOpen && (
                <div className="doc-log-body">
                  <div className="doc-log-filters">
                    <button
                      type="button"
                      aria-pressed={logFilter === 'conflict'}
                      className={`doc-log-filter ${logFilter === 'conflict' ? 'active' : ''}`}
                      onClick={() => { setLogFilter('conflict'); setFocusKey(''); }}
                    >
                      Konflik ({conflictCount})
                    </button>
                    <button
                      type="button"
                      aria-pressed={logFilter === 'all'}
                      className={`doc-log-filter ${logFilter === 'all' ? 'active' : ''}`}
                      onClick={() => { setLogFilter('all'); setFocusKey(''); }}
                    >
                      Semua ({logEntries.length})
                    </button>
                    <button
                      type="button"
                      className="t13a-btn compact doc-log-copy"
                      onClick={handleCopyLog}
                    >
                      {copyState}
                    </button>
                  </div>

                  <div
                    ref={logListRef}
                    tabIndex={0}
                    aria-label="Catatan pemeriksaan berkas"
                    className="doc-log-list"
                  >
                    {visibleEntries.length === 0 ? (
                      <div className="t13a-note doc-log-empty">
                        {checking ? 'Memeriksa berkas…' : 'Tidak ada catatan konflik. Semua berkas siap diproses.'}
                      </div>
                    ) : visibleEntries.map((e) => {
                      const tone = entryTone(e);
                      const focused = focusKey && focusKey === e.key;
                      return (
                        <div
                          key={e.key + (e.time || '')}
                          data-log-key={e.key}
                          className={`doc-log-entry${focused ? ' focused' : ''}`}
                          style={{ borderLeftColor: tone.border }}
                        >
                          <time>{e.time}</time>
                          <strong style={{ color: tone.color }}>{tone.label}</strong>
                          {e.source && <div className="doc-log-source">{e.source}</div>}
                          {e.sources.length > 0 && (
                            <div className="t13a-note">Bersama: {e.sources.join(', ')}</div>
                          )}
                          {(e.reason || e.execReason) && (
                            <div className="t13a-note">{e.reason || e.execReason}</div>
                          )}
                          {e.target && <div className="t13a-note">Tujuan: {e.target}</div>}
                          {e.action && <div className="t13a-note">Tindakan: {e.action}</div>}
                          {e.suggestion && <div className="t13a-note" style={{ fontStyle: 'italic' }}>{e.suggestion}</div>}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {items.length > 0 && (
            <div className="t13a-foot doc-foot">
              <small className="t13a-note">
                {selectedCount} dipilih · <strong className="t13a-ok">{readyCount} siap</strong> · <strong className="t13a-warn">{skippedCount} dilewati</strong>
                {failedCount > 0 && <strong className="t13a-bad"> · {failedCount} gagal</strong>}
                {createBackup && <span className="doc-backup-badge"> · Mode Cadangan (.bak) Aktif</span>}
              </small>
              <div className="t13a-spacer" />
              <button
                type="button"
                className="t13a-btn primary"
                onClick={handleExecute}
                disabled={cannotRun}
              >
                {processing ? '⏳ Sedang Memproses...' : `🚀 Mulai Ubah Tanggal (${readyCount} Berkas)`}
              </button>
            </div>
          )}
      </div>
      {personnelMounted && (
        <div
          className="doc-personnel-slot"
          style={{ display: activeSubTab === 'personnel' ? 'flex' : 'none' }}
        >
          <PersonnelChangerSubTab
            apiRef={personnelRef}
            isActive={isActive && activeSubTab === 'personnel'}
            onBusyChange={setPersonnelBusy}
          />
        </div>
      )}
    </div>
  );
}
