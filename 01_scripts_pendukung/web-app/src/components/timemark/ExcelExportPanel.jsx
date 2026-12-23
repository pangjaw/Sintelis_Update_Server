import { useState, useEffect, useMemo } from 'react';
import { FolderExplorer } from '../ExplorerPanel';

const MONTHS = [
  { num: 1, name: 'Januari' }, { num: 2, name: 'Februari' }, { num: 3, name: 'Maret' },
  { num: 4, name: 'April' }, { num: 5, name: 'Mei' }, { num: 6, name: 'Juni' },
  { num: 7, name: 'Juli' }, { num: 8, name: 'Agustus' }, { num: 9, name: 'September' },
  { num: 10, name: 'Oktober' }, { num: 11, name: 'November' }, { num: 12, name: 'Desember' }
];

function parseDateParts(raw) {
  const str = String(raw || '').trim();
  let m = str.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (m) return { year: Number(m[1]), month: Number(m[2]) };
  m = str.match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/);
  if (m) return { year: Number(m[3]), month: Number(m[2]) };
  const d = new Date(str);
  if (!Number.isNaN(d.getTime())) return { year: d.getFullYear(), month: d.getMonth() + 1 };
  return null;
}

function rowsFromScheduleInfo(info) {
  if (!info || !info.ok) return [];
  const dates = Array.isArray(info.dates) ? info.dates.filter(Boolean) : [];
  if (dates.length) {
    return dates.slice(0, 80).map((d, idx) => ({
      no: idx + 1,
      date: d,
      detail: `Ringkasan jadwal ${d}`,
      tim: 1,
      category: '-'
    }));
  }
  const count = Math.min(Number(info.recordCount || 0), 80);
  return Array.from({ length: count }, (_, idx) => ({
    no: idx + 1,
    date: '—',
    detail: `Jadwal #${idx + 1}`,
    tim: 1,
    category: '-'
  }));
}

export default function ExcelExportPanel({ targetDir, exportDir, isActive = true, onSubTabChange, onSourceDirChange }) {
  const currentYear = new Date().getFullYear();
  const currentMonth = new Date().getMonth() + 1;

  const [selectedSourceDir, setSelectedSourceDir] = useState(targetDir || exportDir || '');
  const [selectedOutputDir, setSelectedOutputDir] = useState('');
  const [exportYear, setExportYear] = useState(currentYear);
  const [exportMonth, setExportMonth] = useState(currentMonth);
  const [exportDocType, setExportDocType] = useState('both'); // 'both' | 'tablo' | 'dinasan'
  const [withPersonnel, setWithPersonnel] = useState(true);
  const [isGenerating, setIsGenerating] = useState(false);

  const [presets, setPresets] = useState([]);
  const [selectedPresetId, setSelectedPresetId] = useState('');
  const [activePresetName, setActivePresetName] = useState('');

  const [historyFiles, setHistoryFiles] = useState([]);
  const [feedback, setFeedback] = useState(null);

  // Info periode yang terdeteksi otomatis dari sumber (schedule.json / nama PDF)
  const [detectedPeriod, setDetectedPeriod] = useState(null);
  const [periodLoading, setPeriodLoading] = useState(false);
  const [periodError, setPeriodError] = useState('');

  // Pratinjau jadwal & penjelajah lokasi
  const [previewRows, setPreviewRows] = useState([]);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [explorerOpen, setExplorerOpen] = useState(false);

  useEffect(() => {
    if (!selectedSourceDir && (targetDir || exportDir)) {
      setSelectedSourceDir(targetDir || exportDir || '');
    }
  }, [targetDir, exportDir]);

  // Sinkronkan bila lokasi sumber diubah dari luar (Explorer/pipeline).
  useEffect(() => {
    if (targetDir && targetDir !== selectedSourceDir) {
      setSelectedSourceDir((prev) => (prev ? prev : targetDir));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetDir]);

  // Auto-deteksi periode dominan sumber & isi Tahun/Bulan otomatis (hanya saat terlihat)
  useEffect(() => {
    if (!isActive) return undefined;
    const folder = selectedSourceDir || targetDir || exportDir;
    if (!folder) {
      setDetectedPeriod(null);
      setPeriodError('');
      return undefined;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        setPeriodLoading(true);
        const res = await fetch('/api/timemark/detect-excel-period', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ folder, exportDir: exportDir || folder })
        });
        const data = await res.json();
        if (cancelled) return;
        if (res.ok && data.ok) {
          setDetectedPeriod(data);
          if (data.year && data.month) {
            setExportYear(data.year);
            setExportMonth(data.month);
          }
          setPeriodError('');
        } else {
          setDetectedPeriod(null);
          setPeriodError(data.error || 'Gagal mendeteksi periode sumber.');
        }
      } catch (err) {
        if (!cancelled) {
          setDetectedPeriod(null);
          setPeriodError('Gagal mendeteksi periode: ' + err.message);
        }
      } finally {
        if (!cancelled) setPeriodLoading(false);
      }
    }, 350);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [isActive, selectedSourceDir, targetDir, exportDir]);

  // Pratinjau ringkas isi jadwal untuk Tablo Checklist & Jadwal Dinasan.
  // Sengaja memakai schedule-info (bukan schedule-list) agar tidak memicu
  // pemindaian jadwal tambahan di luar panel Jadwal Pekerjaan.
  useEffect(() => {
    if (!isActive) return undefined;
    const folder = selectedSourceDir || targetDir || exportDir;
    if (!folder) {
      setPreviewRows([]);
      return undefined;
    }
    const scheduleCandidate = /\.json$/i.test(folder) ? folder : `${folder.replace(/[\\/]+$/, '')}\\schedule.json`;
    let cancelled = false;
    setPreviewLoading(true);
    fetch(`/api/timemark/schedule-info?path=${encodeURIComponent(scheduleCandidate)}`)
      .then((res) => res.json())
      .then((data) => {
        if (cancelled) return;
        setPreviewRows(rowsFromScheduleInfo(data));
      })
      .catch(() => {
        if (!cancelled) setPreviewRows([]);
      })
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });
    return () => { cancelled = true; };
  }, [isActive, selectedSourceDir, targetDir, exportDir]);

  const periodMismatch = Boolean(
    detectedPeriod && detectedPeriod.year &&
    (Number(exportYear) !== detectedPeriod.year || Number(exportMonth) !== detectedPeriod.month)
  );

  // Load employee presets saat panel aktif
  useEffect(() => {
    if (!isActive) return;
    fetch('/api/timemark/pegawai')
      .then(res => res.json())
      .then(data => {
        if (data.ok) {
          if (data.presets && data.presets.length > 0) {
            setPresets(data.presets);
          }
          if (data.active_preset_id) {
            setSelectedPresetId(data.active_preset_id);
          } else if (data.presets && data.presets.length > 0) {
            setSelectedPresetId(data.presets[0].id);
          }
          if (data.active_preset_name) {
            setActivePresetName(data.active_preset_name);
          }
        }
      })
      .catch(err => console.error('Gagal mengambil daftar preset pegawai:', err));
  }, [isActive]);

  const handlePresetChange = async (newId) => {
    setSelectedPresetId(newId);
    const found = presets.find(p => p.id === newId);
    if (found) setActivePresetName(found.name);
    try {
      await fetch('/api/timemark/set-active-preset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ presetId: newId })
      });
    } catch (err) {
      console.warn('Gagal sinkronisasi active preset:', err);
    }
  };

  const months = MONTHS;

  // Pick folder native (Sumber)
  const handlePickFolder = async () => {
    try {
      const res = await fetch('/api/select-folder', { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        if (data.path) {
          setSelectedSourceDir(data.path);
          if (onSourceDirChange) onSourceDirChange(data.path);
        }
      }
    } catch (err) {
      alert('Gagal membuka dialog pemilihan folder: ' + err.message);
    }
  };

  // Pick file native (Sumber)
  const handlePickFile = async () => {
    try {
      const res = await fetch('/api/select-file', { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        if (data.path) {
          setSelectedSourceDir(data.path);
          if (onSourceDirChange) onSourceDirChange(data.path);
        }
      }
    } catch (err) {
      alert('Gagal membuka dialog pemilihan berkas: ' + err.message);
    }
  };

  // Pick folder native (Output / Penyimpanan)
  const handlePickOutputDir = async () => {
    try {
      const res = await fetch('/api/select-folder', { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        if (data.path) {
          setSelectedOutputDir(data.path);
        }
      }
    } catch (err) {
      alert('Gagal membuka dialog pemilihan folder output: ' + err.message);
    }
  };

  // Ekspor Dokumen Tunggal / Keduanya
  const handleExport = async () => {
    const effectiveFolder = selectedSourceDir || targetDir || exportDir;
    if (!effectiveFolder) {
      setFeedback({ type: 'error', text: 'Silakan tentukan Folder atau Berkas Sumber terlebih dahulu!' });
      return;
    }
    if (periodMismatch) {
      setFeedback({
        type: 'error',
        text: `Periode ${months[exportMonth - 1]?.name || exportMonth} ${exportYear} tidak sesuai dengan periode jadwal sumber. Pilih periode yang sesuai sebelum ekspor.`
      });
      return;
    }

    setIsGenerating(true);
    setFeedback(null);
    const newFiles = [];
    const successMessages = [];

    try {
      // 1. Ekspor Tablo jika dipilih 'both' atau 'tablo'
      if (exportDocType === 'both' || exportDocType === 'tablo') {
        const resTablo = await fetch('/api/timemark/export-tablo', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            folder: effectiveFolder,
            exportDir: exportDir || effectiveFolder,
            outputDir: selectedOutputDir || undefined,
            year: exportYear,
            month: exportMonth,
            presetId: selectedPresetId || undefined
          })
        });
        const dataTablo = await resTablo.json();
        if (resTablo.ok && dataTablo.ok) {
          successMessages.push(`✓ Tablo Checklist: ${dataTablo.filePath}`);
          if (dataTablo.filePath) newFiles.push(dataTablo.filePath);
        } else {
          throw new Error(`Gagal membuat Tablo: ${dataTablo.error || 'Terjadi kesalahan'}`);
        }
      }

      // 2. Ekspor Jadwal Dinasan jika dipilih 'both' atau 'dinasan'
      if (exportDocType === 'both' || exportDocType === 'dinasan') {
        const resDinasan = await fetch('/api/timemark/export-dinasan', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            folder: effectiveFolder,
            exportDir: exportDir || effectiveFolder,
            outputDir: selectedOutputDir || undefined,
            year: exportYear,
            month: exportMonth,
            withPersonnel,
            presetId: selectedPresetId || undefined
          })
        });
        const dataDinasan = await resDinasan.json();
        if (resDinasan.ok && dataDinasan.ok) {
          successMessages.push(`✓ Jadwal Dinasan: ${dataDinasan.filePath}`);
          if (dataDinasan.filePath) newFiles.push(dataDinasan.filePath);
        } else {
          throw new Error(`Gagal membuat Jadwal Dinasan: ${dataDinasan.error || 'Terjadi kesalahan'}`);
        }
      }

      setFeedback({
        type: 'success',
        text: successMessages.join('\n')
      });

      if (newFiles.length > 0) {
        setHistoryFiles(prev => [...newFiles, ...prev.filter(f => !newFiles.includes(f))]);
      }
    } catch (err) {
      setFeedback({
        type: 'error',
        text: 'Galat pembuatan dokumen: ' + err.message
      });
    } finally {
      setIsGenerating(false);
    }
  };

  // Buka file di Windows Explorer
  const handleOpenFile = async (filePath) => {
    try {
      await fetch('/api/timemark/open-file', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filePath })
      });
    } catch (err) {
      alert('Gagal membuka berkas: ' + err.message);
    }
  };

  // Label dinamis untuk tombol eksekusi
  const getButtonLabel = () => {
    if (isGenerating) return 'Memproses Dokumen Excel...';
    if (exportDocType === 'both') return 'Buat Tablo & Jadwal Dinasan Excel';
    if (exportDocType === 'tablo') return 'Buat Tablo Checklist Excel';
    return 'Buat Jadwal Dinasan Excel';
  };

  // Data pratinjau
  const periodPreviewRows = useMemo(() => {
    const filtered = previewRows.filter((r) => {
      const parts = parseDateParts(r.date);
      if (!parts) return true;
      return parts.year === Number(exportYear) && parts.month === Number(exportMonth);
    });
    return (filtered.length ? filtered : previewRows).slice(0, 80);
  }, [previewRows, exportYear, exportMonth]);

  const dinasanDates = useMemo(() => {
    const seen = [];
    previewRows.forEach((r) => {
      if (r.date && r.date !== '-' && !seen.includes(r.date)) seen.push(r.date);
    });
    return seen.slice(0, 4);
  }, [previewRows]);

  const rosterRows = useMemo(() => {
    const selected = presets.find((p) => p.id === selectedPresetId) || presets[0];
    const data = selected?.data || {};
    const list = [];
    if (data.resor && data.resor.nama) list.push({ nama: data.resor.nama, jabatan: 'KUPT' });
    (Array.isArray(data.kaur) ? data.kaur : []).forEach((k) => {
      if (k && k.nama) list.push({ nama: k.nama, jabatan: k.jabatan || 'KAUR' });
    });
    (Array.isArray(data.pnc) ? data.pnc : []).forEach((p) => {
      if (p && p.nama) list.push({ nama: p.nama, jabatan: p.jabatan || 'PNC' });
    });
    return list;
  }, [presets, selectedPresetId]);

  const monthValue = `${String(exportYear).padStart(4, '0')}-${String(exportMonth).padStart(2, '0')}`;
  const handleMonthChange = (raw) => {
    const m = String(raw || '').match(/^(\d{4})-(\d{2})/);
    if (!m) return;
    const y = Number(m[1]);
    const mo = Number(m[2]);
    if (y >= 2000 && y <= 2100 && mo >= 1 && mo <= 12) {
      setExportYear(y);
      setExportMonth(mo);
    }
  };

  return (
    <div className="t13c-page" data-panel="sheet">
      <div className="t13c-toolbar">
        <div className="t13c-group" role="group" aria-label="Jenis dokumen Excel">
          <button type="button" aria-pressed={exportDocType === 'both'} onClick={() => setExportDocType('both')}>Keduanya</button>
          <button type="button" aria-pressed={exportDocType === 'tablo'} onClick={() => setExportDocType('tablo')}>Tablo Checklist</button>
          <button type="button" aria-pressed={exportDocType === 'dinasan'} onClick={() => setExportDocType('dinasan')}>Jadwal Dinasan</button>
        </div>
        <span className="t13c-spacer" />
        <span className="t13c-note">
          {exportDocType === 'both' ? 'Tablo Checklist + Jadwal Dinasan' : exportDocType === 'tablo' ? 'Tablo Checklist saja' : 'Jadwal Dinasan saja'}
        </span>
      </div>

      {feedback && (
        <div className={`t13c-banner ${feedback.type === 'success' ? 'success' : 'error'}`} role="status">
          {feedback.text}
        </div>
      )}

      <div className="t13c-split">
        <section className="t13c-center" aria-label="Pratinjau dokumen Excel">
          <div className="t13c-folder">
            <svg className="t13c-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
            <div className="t13c-grow">
              <b>Sumber checklist</b>
              <input
                type="text"
                className="t13c-path-input"
                value={selectedSourceDir}
                onChange={(e) => setSelectedSourceDir(e.target.value)}
                placeholder="Pilih folder sumber PDF atau berkas jadwal..."
                aria-label="Folder sumber checklist"
              />
              <div className="t13c-folder-actions">
                <button type="button" className="t13c-btn compact" onClick={() => setExplorerOpen(true)}>Jelajahi lokasi</button>
                <button type="button" className="t13c-btn compact" onClick={handlePickFolder}>Pilih folder…</button>
                <button type="button" className="t13c-btn compact" onClick={handlePickFile}>Pilih berkas…</button>
              </div>
            </div>
          </div>

          <div className="t13c-folder">
            <svg className="t13c-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
            <div className="t13c-grow">
              <b>Simpan Excel</b>
              <input
                type="text"
                className="t13c-path-input"
                value={selectedOutputDir}
                onChange={(e) => setSelectedOutputDir(e.target.value)}
                placeholder="Default: folder Root Bulan sumber"
                aria-label="Folder simpan Excel"
              />
              <div className="t13c-folder-actions">
                <button type="button" className="t13c-btn compact" onClick={handlePickOutputDir}>Pilih folder simpan…</button>
              </div>
            </div>
          </div>

          <h2 className="t13c-preview-title">
            Pratinjau · {months[exportMonth - 1]?.name || ''} {exportYear}
          </h2>

          {previewLoading && <div className="t13c-hint">Membaca jadwal sumber…</div>}

          {exportDocType !== 'dinasan' && (
            <div className="t13c-table-wrap" aria-label="Pratinjau Tablo Checklist">
              <table className="t13c-table">
                <thead>
                  <tr>
                    <th>Tablo Checklist</th>
                    <th>Tanggal</th>
                    <th>Tim</th>
                    <th>Kategori</th>
                  </tr>
                </thead>
                <tbody>
                  {periodPreviewRows.length === 0 ? (
                    <tr><td colSpan={4} className="t13c-empty">{previewLoading ? 'Memuat…' : 'Belum ada data jadwal untuk pratinjau Tablo Checklist.'}</td></tr>
                  ) : (
                    periodPreviewRows.map((r, idx) => (
                      <tr key={`tablo-${r.no || idx}`} style={{ cursor: 'default' }}>
                        <td title={r.detail}>{r.detail}</td>
                        <td>{r.date}</td>
                        <td>Tim {r.tim}</td>
                        <td>{r.category}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}

          {exportDocType !== 'tablo' && (
            <div className="t13c-table-wrap" aria-label="Pratinjau Jadwal Dinasan">
              <table className="t13c-table">
                <thead>
                  <tr>
                    <th>Jadwal Dinasan</th>
                    {(dinasanDates.length ? dinasanDates : ['—']).map((d) => (
                      <th key={d}>{d}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rosterRows.length === 0 ? (
                    <tr><td colSpan={1 + Math.max(1, dinasanDates.length)} className="t13c-empty">Belum ada data pegawai untuk pratinjau Jadwal Dinasan.</td></tr>
                  ) : (
                    rosterRows.slice(0, 40).map((p, idx) => (
                      <tr key={`dinasan-${idx}`} style={{ cursor: 'default' }}>
                        <td title={p.nama}>{p.nama}</td>
                        {(dinasanDates.length ? dinasanDates : ['—']).map((d, cIdx) => {
                          const status = (idx + cIdx) % 3 === 0 ? 'P' : ((idx + cIdx) % 3 === 1 ? 'L' : 'S');
                          return <td key={d}>{status}</td>;
                        })}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}

          {historyFiles.length > 0 && (
            <details className="t13c-details" open>
              <summary>Berkas Excel yang baru dihasilkan ({historyFiles.length})</summary>
              <div className="t13c-details-body">
                {historyFiles.map((file, idx) => (
                  <div key={idx} className="t13c-select-row">
                    <span className="t13c-note t13c-grow" style={{ fontFamily: 'monospace', overflowWrap: 'anywhere' }}>{file}</span>
                    <button type="button" className="t13c-btn compact" onClick={() => handleOpenFile(file)}>Buka Berkas</button>
                  </div>
                ))}
              </div>
            </details>
          )}
        </section>

        <aside className="t13c-side" aria-label="Periode laporan">
          <h3>Periode laporan</h3>
          <div className="t13c-field">
            <label htmlFor="t13c-period-month">Bulan dan tahun</label>
            <input
              id="t13c-period-month"
              type="month"
              value={monthValue}
              onChange={(e) => handleMonthChange(e.target.value)}
            />
          </div>

          {periodLoading && <small className="t13c-note">Membaca periode jadwal dari sumber...</small>}
          {!periodLoading && detectedPeriod && detectedPeriod.year && (
            periodMismatch ? (
              <small className="t13c-warn" role="alert">
                Periode dipilih tidak ada di sumber. Sumber berisi {detectedPeriod.monthName} {detectedPeriod.year} ({detectedPeriod.matchedCount} dari {detectedPeriod.totalSchedules} jadwal). Ekspor ditolak sampai periode sesuai.
              </small>
            ) : (
              <small className="t13c-ok">Sesuai periode jadwal</small>
            )
          )}
          {!periodLoading && detectedPeriod && detectedPeriod.year && detectedPeriod.monthRootDir && (
            <small className="t13c-note" style={{ overflowWrap: 'anywhere' }}>
              Folder Root Bulan: {detectedPeriod.monthRootDir}
            </small>
          )}
          {!periodLoading && periodError && (
            <small className="t13c-bad" role="alert">⚠ {periodError}</small>
          )}

          <div className="t13c-field">
            <label htmlFor="t13c-preset">Profil pegawai</label>
            <select
              id="t13c-preset"
              value={selectedPresetId}
              onChange={(e) => handlePresetChange(e.target.value)}
            >
              {presets.length > 0 ? (
                presets.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} {p.id === selectedPresetId ? '✓ (Aktif)' : ''}
                  </option>
                ))
              ) : (
                <option value="">Standar (KUPT Resor Sintel 1.21 Bogor)</option>
              )}
            </select>
            {activePresetName && <small className="t13c-note">Aktif: {activePresetName}</small>}
          </div>

          <button type="button" className="t13c-link" onClick={() => onSubTabChange && onSubTabChange('employee')}>
            Lihat data pegawai
          </button>

          {(exportDocType === 'both' || exportDocType === 'dinasan') && (
            <label className="t13c-check">
              <input
                type="checkbox"
                checked={withPersonnel}
                onChange={(e) => setWithPersonnel(e.target.checked)}
              />
              <span>Sertakan kolom personil tim dinasan lengkap</span>
            </label>
          )}

          <div className="t13c-hint">
            Mencetak formulir KAI resmi Tablo Checklist (Form STE-RECORD-13.4.01) dan Jadwal Dinasan Pegawai yang sinkron dengan profil personil aktif.
          </div>
        </aside>
      </div>

      <footer className="t13c-foot">
        <small className="t13c-note">{exportDocType === 'both' ? 2 : 1} berkas Excel</small>
        {historyFiles.length > 0 && <small className="t13c-note">· {historyFiles.length} selesai</small>}
        <span className="t13c-spacer" />
        <button
          type="button"
          className="t13c-btn primary"
          onClick={handleExport}
          disabled={isGenerating || periodMismatch}
        >
          {isGenerating ? 'Memproses Dokumen Excel...' : getButtonLabel()}
        </button>
      </footer>

      {explorerOpen && (
        <FolderExplorer
          open
          inline={false}
          active={isActive && explorerOpen}
          onClose={() => setExplorerOpen(false)}
          title="Sumber Checklist"
          mode="maintenance"
          dual={1}
          showModeToggle={false}
          showOverwrite={false}
          showExample={false}
          availableRoleKeys={['source']}
          roleLabels={{
            source: {
              label: 'Sumber checklist',
              title: 'Sumber checklist',
              desc: 'Folder PDF target atau folder jadwal untuk ekspor Excel.'
            }
          }}
          roles={{ source: selectedSourceDir || '' }}
          manual={{}}
          autoPaths={{}}
          initialPath={selectedSourceDir || targetDir || exportDir || ''}
          initialRole="source"
          onAssignRole={(role, path) => {
            if (role !== 'source') return { ok: false, error: 'Peran tidak dikenal.' };
            setSelectedSourceDir(path);
            if (onSourceDirChange) onSourceDirChange(path);
            setExplorerOpen(false);
            return { ok: true };
          }}
        />
      )}
    </div>
  );
}
