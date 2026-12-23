// =============================================================================
// ScheduleSheetPanel.jsx — Panel Tabel Interaktif Jadwal Pekerjaan & Ekspor Excel
// Diadopsi dari OCR-FOTO-P3STE untuk Sintelis Utility Desktop App
// =============================================================================

import React, { useState, useEffect, useMemo, useRef } from 'react';
import { FolderExplorer } from '../ExplorerPanel';

const rowKey = (r) => `${r.itemIndex}:${r.assetIndex}:${r.no}`;

function toInputDate(raw) {
  const str = String(raw || '').trim();
  if (/^\d{4}-\d{2}-\d{2}/.test(str)) return str.slice(0, 10);
  const m = str.match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/);
  if (m) return `${m[3]}-${m[1].padStart(2, '0')}-${m[2].padStart(2, '0')}`;
  return '';
}

function baseName(p) {
  return String(p || '').split(/[\\/]/).filter(Boolean).pop() || '';
}

function setPhotoTime(photos, key, date, time) {
  if (!photos || typeof photos !== 'object') return;
  const existing = photos[key];
  if (typeof existing === 'string' && existing) {
    photos[key] = `${date}T${time}:00`;
  } else if (existing === undefined) {
    photos[key] = `${date}T${time}:00`;
  } else {
    photos[key] = `${date}T${time}:00`;
  }
}

export default function ScheduleSheetPanel({ targetDir, exportDir, onPickFolder, schedulePath = '', onScheduleChange, onTargetDirChange, onSubTabChange, syncVersion = 0, onScheduleGenerated, isActive = true }) {
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [scheduleData, setScheduleData] = useState(null);
  const [sourcePath, setSourcePath] = useState('');
  const [feedback, setFeedback] = useState(null);

  // Filters
  const [timFilter, setTimFilter] = useState('ALL'); // 'ALL' | '1' | '2' | '3'
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('ALL');

  // Folder & File Selection State (Default menggunakan folder yang di-set di pipeline)
  const [activeTargetDir, setActiveTargetDir] = useState(targetDir || '');
  const [activeExportDir, setActiveExportDir] = useState(exportDir || '');
  const [activeScheduleFile, setActiveScheduleFile] = useState(schedulePath || '');
  const [isCustomMode, setIsCustomMode] = useState(false);
  const [splitMultiAssetRows, setSplitMultiAssetRows] = useState(true);
  const [explorerOpen, setExplorerOpen] = useState(false);

  // Edit jadwal terpilih
  const [selectedKey, setSelectedKey] = useState('');
  const [editDraft, setEditDraft] = useState({ date: '', tim: 1, start: '', end: '' });
  const [savingEdit, setSavingEdit] = useState(false);

  // Sinkronisasi otomatis dari props pipeline jika belum dalam mode kustom, dan reset saat folder target atau pipeline berubah
  useEffect(() => {
    setIsCustomMode(false);
    setActiveTargetDir(targetDir || '');
    setActiveExportDir(exportDir || '');
    setActiveScheduleFile(schedulePath || '');
  }, [targetDir, syncVersion]);

  useEffect(() => {
    if (!isCustomMode) {
      setActiveExportDir(exportDir || '');
      setActiveScheduleFile(schedulePath || '');
    }
  }, [exportDir, schedulePath, isCustomMode]);

  // Handler memilih folder target PDF secara mandiri
  const handlePickTargetFolder = async () => {
    try {
      const res = await fetch('/api/select-folder', { method: 'POST' });
      const data = await res.json();
      if (data && data.path) {
        setActiveTargetDir(data.path);
        setIsCustomMode(true);
        if (onTargetDirChange) onTargetDirChange(data.path);
        setFeedback({ type: 'info', text: `📁 Folder target PDF diatur ke: ${data.path}` });
        fetchScheduleList(data.path, undefined, undefined);
      }
    } catch (err) {
      alert('Gagal memilih folder: ' + err.message);
    }
  };

  // Handler memilih berkas schedule.json spesifik
  const handlePickScheduleFile = async () => {
    try {
      const res = await fetch('/api/select-file', { method: 'POST' });
      const data = await res.json();
      if (data && data.path) {
        const filePath = data.path.trim();
        setActiveScheduleFile(filePath);
        setIsCustomMode(true);
        if (onScheduleChange) onScheduleChange(filePath);

        // Jika folder target masih kosong, otomatis isi dengan direktori induk file schedule
        let targetCandidate = activeTargetDir;
        if (!targetCandidate) {
          const parentDir = filePath.replace(/[\\/][^\\/]+$/, '');
          if (parentDir) {
            targetCandidate = parentDir;
            setActiveTargetDir(parentDir);
          }
        }

        setFeedback({ type: 'info', text: `📄 Berkas jadwal dipilih: ${filePath}` });
        // Langsung muat daftar jadwal dengan path yang baru dipilih
        fetchScheduleList(targetCandidate, undefined, filePath);
      }
    } catch (err) {
      alert('Gagal memilih berkas: ' + err.message);
    }
  };

  // Handler reset kembali ke folder bawaan Pipeline Runner
  const handleResetToPipeline = () => {
    setActiveTargetDir(targetDir || '');
    setActiveExportDir(exportDir || '');
    setActiveScheduleFile(schedulePath || '');
    setIsCustomMode(false);
    if (onScheduleChange) onScheduleChange(schedulePath || '');
    setFeedback({ type: 'info', text: '🔄 Lokasi dikembalikan ke pengaturan default Pipeline Runner.' });
    fetchScheduleList(targetDir || '', exportDir || '', schedulePath || '');
  };

  // 1. Ambil data schedule dari backend
  const fetchScheduleList = async (overrideTarget, overrideExport, overrideSched) => {
    const tDir = overrideTarget !== undefined ? overrideTarget : activeTargetDir;
    const eDir = overrideExport !== undefined ? overrideExport : activeExportDir;
    const sFile = overrideSched !== undefined ? overrideSched : activeScheduleFile;

    setLoading(true);
    setFeedback(null);
    try {
      const params = new URLSearchParams();
      if (tDir) params.append('folder', tDir);
      if (eDir) params.append('exportDir', eDir);
      if (sFile) params.append('schedule', sFile);
      const q = params.toString() ? `?${params.toString()}` : '';
      const res = await fetch(`/api/timemark/schedule-list${q}`);
      const data = await res.json();
      if (res.ok && data.ok) {
        setScheduleData(data.data);
        setSourcePath(data.source || '');
      } else {
        setScheduleData(null);
        setFeedback({
          type: 'info',
          text: data.error || 'Berkas jadwal (schedule.json) belum ditemukan. Anda dapat membuat jadwal secara otomatis dengan mengklik tombol "Buat otomatis".'
        });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat memuat jadwal: ' + err.message });
    } finally {
      setLoading(false);
    }
  };

  // Generate Schedule On-demand menggunakan activeTargetDir
  const handleGenerateSchedule = async () => {
    if (!activeTargetDir) {
      alert('Silakan pilih Folder PDF Target terlebih dahulu!');
      return;
    }
    if (rows.length > 0) {
      const ok = window.confirm(`Jadwal saat ini sudah memuat ${rows.length} data aset.\nMenyusun ulang jadwal dari ratusan berkas PDF jaringan dapat memakan waktu 30-60 detik.\n\nApakah Anda yakin ingin menyusun ulang (re-generate) jadwal?`);
      if (!ok) return;
    }
    setGenerating(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/timemark/generate-schedule', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          pdfDir: activeTargetDir,
          exportDir: activeExportDir || activeTargetDir,
          splitMultiAssetRows: splitMultiAssetRows
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        setScheduleData(data.data);
        setSourcePath(data.source || '');
        setFeedback({ type: 'success', text: `✓ ${data.message}` });
        if (onScheduleGenerated) onScheduleGenerated();
      } else {
        setFeedback({ type: 'error', text: data.error || 'Gagal membuat jadwal.' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat generate jadwal: ' + err.message });
    } finally {
      setGenerating(false);
    }
  };

  // Tunda pemuatan jadwal saat panel tersembunyi, termasuk mount awal.
  const lastAutoLoadRef = useRef('');
  useEffect(() => {
    if (!isActive) return;
    const key = `${activeTargetDir}|${activeExportDir}|${activeScheduleFile}|${syncVersion}`;
    if (lastAutoLoadRef.current === key) return;
    lastAutoLoadRef.current = key;
    fetchScheduleList();
  }, [isActive, activeTargetDir, activeExportDir, activeScheduleFile, syncVersion]);

  // 2. Parse rekord jadwal ke daftar baris tabel yang seragam
  const rows = useMemo(() => {
    const result = [];
    if (!scheduleData) return result;

    let counter = 1;

    // A. Format standar schedule.json (ada array 'schedules')
    if (scheduleData.schedules && Array.isArray(scheduleData.schedules)) {
      scheduleData.schedules.forEach((item, sIdx) => {
        const file = item.file || '';
        const date = item.date || '';
        const tim = item.tim || 1;
        const btp = item.btp || 'BTP JAK';
        const category = item.category || '-';
        const duration = item.waktu_menit || 45;

        // Cek assets anak atau single item
        if (item.assets && Array.isArray(item.assets) && item.assets.length > 0) {
          item.assets.forEach((asset, aIdx) => {
            const photos = asset.photos || {};
            const t0 = photos['0.jpg'] ? photos['0.jpg'].split('T')[1]?.slice(0, 5) : '';
            const t50 = photos['50.jpg'] ? photos['50.jpg'].split('T')[1]?.slice(0, 5) : '';
            const t100 = photos['100.jpg'] ? photos['100.jpg'].split('T')[1]?.slice(0, 5) : '';

            result.push({
              no: counter++,
              file,
              date,
              dateIso: item.iso_date || toInputDate(date),
              tim,
              btp,
              category: asset.type || category,
              detail_aset: asset.detail || asset.code || '-',
              code: asset.code || '-',
              duration: asset.waktu_menit || duration,
              jam0: t0 || '-',
              jam50: t50 || '-',
              jam100: t100 || '-',
              rentang: (t0 && t100) ? `${t0} - ${t100}` : '-',
              personnel: item.personnel || [],
              itemIndex: sIdx,
              assetIndex: aIdx
            });
          });
        } else {
          // Format single flat schedule record
          const photos = item.photos || {};
          const t0 = photos['0.jpg'] ? photos['0.jpg'].split('T')[1]?.slice(0, 5) : '';
          const t50 = photos['50.jpg'] ? photos['50.jpg'].split('T')[1]?.slice(0, 5) : '';
          const t100 = photos['100.jpg'] ? photos['100.jpg'].split('T')[1]?.slice(0, 5) : '';

          result.push({
            no: counter++,
            file,
            date,
            dateIso: item.iso_date || toInputDate(date),
            tim,
            btp,
            category,
            detail_aset: item.identifier || item.detail || '-',
            code: item.code || '-',
            duration,
            jam0: t0 || '-',
            jam50: t50 || '-',
            jam100: t100 || '-',
            rentang: (t0 && t100) ? `${t0} - ${t100}` : '-',
            personnel: item.personnel || [],
            itemIndex: sIdx,
            assetIndex: -1
          });
        }
      });
    } else if (scheduleData.files && Array.isArray(scheduleData.files)) {
      // B. Format fallback dari file_personnel_cache.json
      scheduleData.files.forEach((item) => {
        result.push({
          no: item.no || counter++,
          file: item.file || '',
          date: item.date || item.iso_date || '-',
          dateIso: item.iso_date || toInputDate(item.date),
          tim: item.tim || 1,
          btp: item.btp || 'BTP JAK',
          category: item.category || '-',
          detail_aset: item.detail_aset || item.detail || '-',
          code: item.code || '-',
          duration: 45,
          jam0: '-',
          jam50: '-',
          jam100: '-',
          rentang: '-',
          personnel: item.personnel || [],
          itemIndex: -1,
          assetIndex: -1
        });
      });
    }

    return result;
  }, [scheduleData]);

  // Kategori unik untuk dropdown filter
  const availableCategories = useMemo(() => {
    const set = new Set();
    rows.forEach(r => {
      if (r.category && r.category !== '-') set.add(r.category);
    });
    return Array.from(set).sort();
  }, [rows]);

  // Filtered rows
  const filteredRows = useMemo(() => {
    return rows.filter(r => {
      // Filter Tim
      if (timFilter === '1' && r.tim !== 1) return false;
      if (timFilter === '2' && r.tim !== 2) return false;
      if (timFilter === '3' && r.tim !== 3) return false;

      // Filter Kategori
      if (categoryFilter !== 'ALL' && r.category !== categoryFilter) return false;

      // Filter Pencarian Teks Bebas
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const str = `${r.file} ${r.date} ${r.category} ${r.detail_aset} ${r.btp} ${Array.isArray(r.personnel) ? r.personnel.join(' ') : ''}`.toLowerCase();
        if (!str.includes(q)) return false;
      }

      return true;
    });
  }, [rows, timFilter, categoryFilter, searchQuery]);

  const selectedRow = useMemo(
    () => rows.find((r) => rowKey(r) === selectedKey) || null,
    [rows, selectedKey]
  );

  const selectRow = (row) => {
    if (!row) return;
    setSelectedKey(rowKey(row));
    setEditDraft({
      date: row.dateIso || toInputDate(row.date),
      tim: Number(row.tim) || 1,
      start: row.jam0 !== '-' ? row.jam0 : '',
      end: row.jam100 !== '-' ? row.jam100 : ''
    });
  };

  // Pilih baris pertama yang tampil bila belum ada / terfilter keluar.
  useEffect(() => {
    if (selectedKey && rows.some((r) => rowKey(r) === selectedKey)) return;
    if (filteredRows.length > 0) {
      const first = filteredRows[0];
      setSelectedKey(rowKey(first));
      setEditDraft({
        date: first.dateIso || toInputDate(first.date),
        tim: Number(first.tim) || 1,
        start: first.jam0 !== '-' ? first.jam0 : '',
        end: first.jam100 !== '-' ? first.jam100 : ''
      });
    } else {
      setSelectedKey('');
    }
  }, [filteredRows, rows, selectedKey]);

  // Simpan perubahan jadwal terpilih (Tanggal / Tim / Mulai / Selesai)
  const handleSaveSchedule = async () => {
    if (!selectedRow || selectedRow.itemIndex < 0) {
      setFeedback({ type: 'warning', text: 'Jadwal dalam format cadangan ini tidak dapat diedit.' });
      return;
    }
    const { date, tim, start, end } = editDraft;
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      setFeedback({ type: 'error', text: 'Tanggal tidak valid. Gunakan format YYYY-MM-DD.' });
      return;
    }
    if (!/^\d{2}:\d{2}$/.test(start) || !/^\d{2}:\d{2}$/.test(end)) {
      setFeedback({ type: 'error', text: 'Jam mulai dan selesai wajib diisi dengan format JJ:MM.' });
      return;
    }
    if (start >= end) {
      setFeedback({ type: 'error', text: 'Jam selesai harus lebih besar daripada jam mulai.' });
      return;
    }
    if (!scheduleData || !Array.isArray(scheduleData.schedules)) {
      setFeedback({ type: 'error', text: 'Data schedule.json tidak tersedia untuk disimpan.' });
      return;
    }

    const next = JSON.parse(JSON.stringify(scheduleData));
    const item = next.schedules[selectedRow.itemIndex];
    if (!item) {
      setFeedback({ type: 'error', text: 'Baris jadwal sudah tidak tersedia. Muat ulang jadwal.' });
      return;
    }
    const [yyyy, mm, dd] = date.split('-');
    item.date = `${dd}-${mm}-${yyyy}`;
    item.iso_date = date;
    item.tim = Number(tim) || 1;
    const asset = selectedRow.assetIndex >= 0 && Array.isArray(item.assets)
      ? item.assets[selectedRow.assetIndex]
      : null;
    const photos = asset ? (asset.photos = asset.photos || {}) : (item.photos = item.photos || {});
    setPhotoTime(photos, '0.jpg', date, start);
    setPhotoTime(photos, '100.jpg', date, end);
    const midMatch = typeof photos['50.jpg'] === 'string'
      ? photos['50.jpg'].match(/T(\d{2}:\d{2})/)
      : null;
    if (midMatch) photos['50.jpg'] = `${date}T${midMatch[1]}:00`;

    setSavingEdit(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/timemark/export-schedule-json', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          folder: activeTargetDir,
          exportDir: activeExportDir,
          customJson: next
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        setScheduleData(next);
        if (data.path) setSourcePath(data.path);
        setEditDraft({ date, tim: Number(tim) || 1, start, end });
        setFeedback({
          type: 'success',
          text: `✓ Jadwal berhasil disimpan ke: ${data.path || '(berkas schedule.json)'}`
        });
      } else if (!data.cancelled) {
        setFeedback({ type: 'error', text: data.error || 'Gagal menyimpan jadwal.' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat menyimpan jadwal: ' + err.message });
    } finally {
      setSavingEdit(false);
    }
  };

  // Ekspor ke format JSON (schedule.json) untuk digunakan kembali di Pipeline atau folder parsial
  const handleExportScheduleJson = async () => {
    setExporting(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/timemark/export-schedule-json', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          folder: activeTargetDir,
          exportDir: activeExportDir,
          customJson: scheduleData || undefined
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        setFeedback({
          type: 'success',
          text: `🎉 Berkas schedule.json berhasil disimpan ke: ${data.path}`
        });
      } else if (!data.cancelled) {
        setFeedback({ type: 'error', text: data.error || 'Gagal mengekspor berkas schedule.json' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat ekspor schedule.json: ' + err.message });
    } finally {
      setExporting(false);
    }
  };

  // 3. Ekspor ke Excel (.xlsx)
  const handleExportExcel = async () => {
    setExporting(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/timemark/export-schedule-excel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder: activeTargetDir })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        setFeedback({
          type: 'success',
          text: `🎉 Laporan Jadwal Perawatan Excel berhasil disimpan ke: ${data.path}`
        });
      } else if (!data.cancelled) {
        setFeedback({ type: 'error', text: data.error || 'Gagal mengekspor berkas Excel' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat ekspor Excel: ' + err.message });
    } finally {
      setExporting(false);
    }
  };

  const scheduleFileLabel = activeScheduleFile || sourcePath
    ? baseName(activeScheduleFile || sourcePath)
    : 'schedule.json';
  const canEditSelected = Boolean(selectedRow && selectedRow.itemIndex >= 0);
  const exportDisabled = exporting || (!scheduleData && rows.length === 0);

  return (
    <div className="t13c-page" data-panel="calendar">
      <div className="t13c-toolbar">
        <button type="button" className="t13c-btn" onClick={() => fetchScheduleList()} disabled={loading}>
          {loading ? 'Memuat…' : 'Buka jadwal'}
        </button>
        <button type="button" className="t13c-btn" onClick={handleGenerateSchedule} disabled={generating}>
          {generating ? 'Menyusun…' : 'Buat otomatis'}
        </button>
        <input
          type="search"
          className="t13c-search t13c-grow"
          aria-label="Cari di tabel jadwal"
          placeholder="Cari di tabel..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
        <span className={`t13c-status ${isCustomMode ? 'warn' : 'note'}`}>
          {isCustomMode ? 'Folder kustom' : 'Default pipeline'}
        </span>
        {isCustomMode && (
          <button type="button" className="t13c-btn compact" onClick={handleResetToPipeline}>
            Reset ke default
          </button>
        )}
      </div>

      {feedback && (
        <div className={`t13c-banner ${feedback.type === 'success' ? 'success' : feedback.type === 'error' ? 'error' : feedback.type === 'warning' ? 'warning' : 'info'}`} role="status">
          {feedback.text}
        </div>
      )}

      <div className="t13c-split">
        <section className="t13c-center" aria-label="Daftar jadwal pekerjaan">
          <div className="t13c-folder">
            <svg className="t13c-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
            <div className="t13c-grow">
              <b>Lokasi jadwal</b>
              <input
                type="text"
                className="t13c-path-input"
                readOnly
                value={activeTargetDir || ''}
                placeholder="Belum ada folder target..."
                aria-label="Lokasi jadwal"
              />
              <small>Berkas: {scheduleFileLabel}</small>
              <div className="t13c-folder-actions">
                <button type="button" className="t13c-btn compact" onClick={() => setExplorerOpen(true)}>
                  Jelajahi lokasi
                </button>
                <button type="button" className="t13c-btn compact" onClick={handlePickTargetFolder}>
                  Pilih folder…
                </button>
                <button type="button" className="t13c-btn compact" onClick={handlePickScheduleFile}>
                  Pilih berkas .json…
                </button>
              </div>
            </div>
            <span className="t13c-tag">{rows.length} rekod</span>
          </div>

          <div className="t13c-filters" role="group" aria-label="Filter jadwal">
            <div className="t13c-group" role="group" aria-label="Filter tim">
              <button type="button" aria-pressed={timFilter === 'ALL'} onClick={() => setTimFilter('ALL')}>Semua Tim ({rows.length})</button>
              <button type="button" aria-pressed={timFilter === '1'} onClick={() => setTimFilter('1')}>Tim 1 ({rows.filter(r => r.tim === 1).length})</button>
              <button type="button" aria-pressed={timFilter === '2'} onClick={() => setTimFilter('2')}>Tim 2 ({rows.filter(r => r.tim === 2).length})</button>
              <button type="button" aria-pressed={timFilter === '3'} onClick={() => setTimFilter('3')}>Tim 3 ({rows.filter(r => r.tim === 3).length})</button>
            </div>
            {availableCategories.length > 0 && (
              <select
                aria-label="Filter kategori"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
              >
                <option value="ALL">Semua Kategori</option>
                {availableCategories.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            )}
          </div>

          <div className="t13c-table-wrap">
            {filteredRows.length === 0 ? (
              <div className="t13c-hint">
                {rows.length === 0 ? (
                  <>
                    <b>Berkas jadwal (schedule.json) belum ditemukan.</b>
                    <div className="t13c-note" style={{ marginTop: 4 }}>
                      Jadwal pemeliharaan belum dibuat untuk folder target ini atau pipeline Step 3 belum dijalankan.
                    </div>
                    <div style={{ marginTop: 8 }}>
                      <button type="button" className="t13c-btn primary" onClick={handleGenerateSchedule} disabled={generating}>
                        {generating ? 'Sedang menyusun jadwal…' : 'Buat otomatis sekarang'}
                      </button>
                    </div>
                  </>
                ) : (
                  <span>Tidak ada data jadwal yang cocok dengan kata kunci atau filter yang dipilih.</span>
                )}
              </div>
            ) : (
              <table className="t13c-table" aria-label="Tabel jadwal pekerjaan">
                <thead>
                  <tr>
                    <th>Tanggal</th>
                    <th>Tim</th>
                    <th>Aset</th>
                    <th>Mulai</th>
                    <th>Selesai</th>
                    <th>Kategori</th>
                    <th>Berkas</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredRows.map((r) => {
                    const key = rowKey(r);
                    const isSel = key === selectedKey;
                    return (
                      <tr
                        key={key}
                        className={isSel ? 'selected' : ''}
                        aria-selected={isSel}
                        onClick={() => selectRow(r)}
                      >
                        <td>{r.date}</td>
                        <td><span className={`t13c-status ${r.tim === 1 ? 'ok' : r.tim === 2 ? 'warn' : 'note'}`}>Tim {r.tim}</span></td>
                        <td title={r.detail_aset}>{r.detail_aset}</td>
                        <td>{r.jam0 !== '-' ? r.jam0 : '-'}</td>
                        <td>{r.jam100 !== '-' ? r.jam100 : '-'}</td>
                        <td>{r.category}</td>
                        <td className="t13c-muted" title={r.file}>{r.file}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        </section>

        <aside className="t13c-side" aria-label="Jadwal terpilih">
          <h3>Jadwal terpilih</h3>
          <h2 className="t13c-title">{selectedRow ? selectedRow.detail_aset : 'Pilih jadwal'}</h2>
          {selectedRow && (
            <small className="t13c-note">
              {selectedRow.date} · Tim {selectedRow.tim} · {selectedRow.btp}
            </small>
          )}
          <div className="t13c-field">
            <label htmlFor="t13c-sched-date">Tanggal</label>
            <input
              id="t13c-sched-date"
              type="date"
              value={editDraft.date}
              disabled={!canEditSelected}
              onChange={(e) => setEditDraft((d) => ({ ...d, date: e.target.value }))}
            />
          </div>
          <div className="t13c-field">
            <label htmlFor="t13c-sched-tim">Tim</label>
            <select
              id="t13c-sched-tim"
              value={editDraft.tim}
              disabled={!canEditSelected}
              onChange={(e) => setEditDraft((d) => ({ ...d, tim: Number(e.target.value) }))}
            >
              <option value={1}>Tim 1</option>
              <option value={2}>Tim 2</option>
              <option value={3}>Tim 3</option>
            </select>
          </div>
          <div className="t13c-field-row">
            <div className="t13c-subfield">
              <label htmlFor="t13c-sched-start">Mulai</label>
              <input
                id="t13c-sched-start"
                type="time"
                value={editDraft.start}
                disabled={!canEditSelected}
                onChange={(e) => setEditDraft((d) => ({ ...d, start: e.target.value }))}
              />
            </div>
            <div className="t13c-subfield">
              <label htmlFor="t13c-sched-end">Selesai</label>
              <input
                id="t13c-sched-end"
                type="time"
                value={editDraft.end}
                disabled={!canEditSelected}
                onChange={(e) => setEditDraft((d) => ({ ...d, end: e.target.value }))}
              />
            </div>
          </div>
          <button
            type="button"
            className="t13c-btn primary full"
            disabled={!canEditSelected || savingEdit}
            onClick={handleSaveSchedule}
          >
            {savingEdit ? 'Menyimpan jadwal…' : 'Simpan jadwal'}
          </button>
          <small className="t13c-note">
            Menyimpan membuka dialog berkas schedule.json melalui layanan ekspor yang tersedia.
          </small>

          <div className="t13c-section">
            <label className="t13c-check">
              <input
                type="checkbox"
                checked={splitMultiAssetRows}
                onChange={(e) => setSplitMultiAssetRows(e.target.checked)}
              />
              <span>Bagi jam per OTB (Serat Optik) &amp; multi-row PDSE</span>
            </label>
            <div className="t13c-grid2">
              <button
                type="button"
                className="t13c-btn compact"
                onClick={handleExportScheduleJson}
                disabled={exportDisabled}
                title="Ekspor dan simpan struktur jadwal (schedule.json) ke berkas eksternal"
              >
                Ekspor schedule.json
              </button>
              <button
                type="button"
                className="t13c-btn compact"
                onClick={handleExportExcel}
                disabled={exporting || rows.length === 0}
            >
                Ekspor Jadwal Pekerjaan (.xlsx)
              </button>
            </div>
          </div>
        </aside>
      </div>

      <footer className="t13c-foot">
        <div className="t13c-foot-links">
          <button type="button" className="t13c-link" onClick={() => onSubTabChange && onSubTabChange('gallery')}>Periksa foto</button>
          <button type="button" className="t13c-link" onClick={() => onSubTabChange && onSubTabChange('pipeline')}>Proses Timemark</button>
          <button type="button" className="t13c-link" onClick={() => onSubTabChange && onSubTabChange('export')}>Export Data Checklist</button>
        </div>
        <span className="t13c-spacer" />
        <small className="t13c-note">{rows.length} rekod jadwal · {sourcePath ? baseName(sourcePath) : 'schedule.json'}</small>
      </footer>

      {explorerOpen && (
        <FolderExplorer
          open
          inline={false}
          active={isActive && explorerOpen}
          onClose={() => setExplorerOpen(false)}
          title="Lokasi Jadwal"
          mode="maintenance"
          dual={1}
          showModeToggle={false}
          showOverwrite={false}
          showExample={false}
          availableRoleKeys={['source']}
          roleLabels={{
            source: {
              label: 'Lokasi jadwal',
              title: 'Lokasi jadwal',
              desc: 'Folder PDF target dan berkas schedule.json.'
            }
          }}
          roles={{ source: activeTargetDir || '' }}
          manual={{}}
          autoPaths={{}}
          initialPath={activeTargetDir || ''}
          initialRole="source"
          onAssignRole={(role, path) => {
            if (role !== 'source') return { ok: false, error: 'Peran tidak dikenal.' };
            setActiveTargetDir(path);
            setIsCustomMode(true);
            if (onTargetDirChange) onTargetDirChange(path);
            setExplorerOpen(false);
            fetchScheduleList(path, undefined, undefined);
            return { ok: true };
          }}
        />
      )}
    </div>
  );
}
