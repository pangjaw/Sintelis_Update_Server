import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import GalleryPanel from './timemark/GalleryPanel';
import EmployeeManagerPanel from './timemark/EmployeeManagerPanel';
import CorrectionPanel from './timemark/CorrectionPanel';
import ExcelExportPanel from './timemark/ExcelExportPanel';
import ScheduleSheetPanel from './timemark/ScheduleSheetPanel';
import BatchDateEditorPanel from './timemark/BatchDateEditorPanel';
import { FolderGroupsPanel } from './FolderTreePanel';

// X8: model 4 grup folder. Migrasi sekali dari key lama sintelis.timemark.dirs.
const OLD_DIRS = (() => {
  try { return JSON.parse(localStorage.getItem('sintelis.timemark.dirs') || '{}'); }
  catch (_) { return {}; }
})();
function loadGroups() {
  try {
    const j = JSON.parse(localStorage.getItem('sintelis.timemark.groups') || '{}');
    if (j && j.groups) {
      return {
        groups: { source: '', target: '', foto: '', simpan: '', schedule: '', ...(j.groups || {}) },
        follow: { foto: true, simpan: true, ...(j.follow || {}) },
      };
    }
  } catch (_) {}
  return {
    groups: { source: OLD_DIRS.sharedDir || '', target: '', foto: '', simpan: '', schedule: '' },
    follow: { foto: true, simpan: true },
  };
}
const INITIAL_GROUPS = loadGroups();

// X17: konstanta modul — tidak dibuat ulang tiap render
const TAB_GROUP = {
  pipeline: 'source', schedule: 'schedule', gallery: 'foto', 'batch-date': 'foto',
  correction: 'source', export: 'simpan', employee: '',
};
const RELEVANT_MAP = {
  pipeline: ['source', 'target', 'foto', 'simpan', 'schedule'],
  schedule: ['source', 'target', 'schedule'],
  gallery: ['source', 'target', 'foto', 'schedule'],
  'batch-date': ['foto'],
  correction: ['source', 'target'],
  export: ['target', 'simpan'],
  employee: [],
};
const STEP_LABELS = [
  { id: '1', key: 'step1', short: 'Ekstrak & Ceklis PDF', name: 'Step 1: Ekstraksi Foto PDF' },
  { id: '1.5', key: 'step1_5', short: 'Crop Kolase', name: 'Step 1.5: Auto-Crop Kolase (White-Seam)' },
  { id: '2', key: 'step2', short: 'Ekstraksi Tanggal', name: 'Step 2: Ekstraksi Tanggal Checklist' },
  { id: '3', key: 'step3', short: 'Penjadwalan Tim', name: 'Step 3: Penjadwalan Tim & Alokasi Waktu' },
  { id: '4', key: 'step4', short: 'Timemark AI', name: 'Step 4: Edit Watermark Timemark Foto' },
  { id: '5', key: 'step5', short: 'Gabung PDF A4', name: 'Step 5: Penggabungan PDF Final A4' }
];
const INSPECTION_STEPS = [
  { id: '1', key: 'step1', short: 'Ekstrak Foto', name: 'Pemeriksaan: Ekstrak Foto' },
  { id: '2', key: 'step2', short: 'Ekstrak Tanggal', name: 'Pemeriksaan: Ekstrak Tanggal' },
  { id: '4', key: 'step4', short: 'Timemark', name: 'Pemeriksaan: Timemark' },
  { id: '5', key: 'step5', short: 'Gabung PDF', name: 'Pemeriksaan: Gabung PDF' },
];
const INSPECTION_SELECTED_STEPS = ['1', '2', '4', '5'];
const EMPTY_STATUS = {};

export default function TimemarkModule({ isActive = true, onProgress }) {
  const [activeSubTab, setActiveSubTab] = useState('pipeline'); // 'pipeline' | 'gallery' | 'employee' | 'correction' | 'export'

  // Folder state (X8: 4 grup)
  const [folderMode, setFolderMode] = useState('single'); // 'single' | 'dual'
  const [overwriteOriginal, setOverwriteOriginal] = useState(false);
  const [inspectionOverwrite, setInspectionOverwrite] = useState(false);
  const [activityType, setActivityType] = useState('perawatan'); // 'perawatan' | 'pemeriksaan'

  const [groups, setGroups] = useState(INITIAL_GROUPS.groups);
  const [follow, setFollow] = useState(INITIAL_GROUPS.follow);
  const [selectedPaths, setSelectedPaths] = useState({}); // folder kerja hasil klik node (bukan root)

  // Pemeriksaan selalu 1 folder, khusus tab Pipeline Proses; pilihan Perawatan (folderMode/steps/opsi) tetap tersimpan di state.
  const isInspection = activeSubTab === 'pipeline' && activityType === 'pemeriksaan';
  const effectiveFolderMode = isInspection ? 'single' : folderMode;
  // X13: foto/simpan mengikuti TARGET saat dual, SUMBER saat single
  const anchorKey = effectiveFolderMode === 'dual' ? 'target' : 'source';
  // Timpa Langsung (1 Folder): hasil merge = folder sumber, tanpa input simpan terpisah.
  // Pemeriksaan punya checkbox terpisah (default off) agar opsi Perawatan tidak terbawa.
  const isOverwriteActive = isInspection
    ? inspectionOverwrite
    : (folderMode === 'single' && overwriteOriginal);
  const inspectionSimpanPath = useCallback(() => {
    if (selectedPaths.simpan) return selectedPaths.simpan;
    if (!follow.simpan && groups.simpan) return groups.simpan;
    return '';
  }, [selectedPaths, follow.simpan, groups.simpan]);
  const dirOf = useCallback((key) => {
    const anchor = groups[anchorKey] || '';
    if (key === 'simpan' && isOverwriteActive) return anchor;
    if (key === 'simpan' && isInspection) {
      // Tujuan efektif: folder pilihan user, atau folder sumber (salinan samping sumber).
      return (!follow.simpan && groups.simpan) ? groups.simpan : anchor;
    }
    if (key === 'foto' && follow.foto && anchor) return `${anchor}\\03_export_foto`;
    if (key === 'simpan' && follow.simpan && anchor) return `${anchor}\\05_pdf_merged`;
    return groups[key] || '';
  }, [groups, follow, anchorKey, isOverwriteActive, isInspection]);
  const pathOf = useCallback((key) => {
    // Saat timpa langsung, folder simpan dikunci ke sumber (abaikan pilihan manual lama).
    if (key === 'simpan' && isOverwriteActive) return dirOf(key);
    return selectedPaths[key] || dirOf(key);
  }, [selectedPaths, dirOf, isOverwriteActive]);
  const srcPath = useCallback(() => pathOf('source'), [pathOf]);
  const fotoPath = useCallback(() => pathOf('foto'), [pathOf]);
  const simpanPath = useCallback(() => pathOf('simpan'), [pathOf]);
  const targetPath = useCallback(() => pathOf('target'), [pathOf]);

  // Panel tersembunyi memakai folder terakhir saat panel itu aktif. Ini mencegah
  // peralihan ke Ekspor mengganti folder Galeri/arsip yang tidak terlihat dan
  // memicu pemindaian ulang pada sumber yang salah.
  const panelFoldersRef = useRef({});
  const folderFor = useCallback((tab, kind, value) => {
    const key = `${tab}:${kind}`;
    if (activeSubTab === tab) panelFoldersRef.current[key] = value;
    return panelFoldersRef.current[key] ?? value;
  }, [activeSubTab]);

  useEffect(() => {
    try { localStorage.setItem('sintelis.timemark.groups', JSON.stringify({ groups, follow })); } catch (_) {}
  }, [groups, follow]);

  // Ganti root: hanya grup ini yang berubah; foto/simpan lepas dari "ikut SUMBER"
  const setDir = useCallback((key, p) => {
    setGroups((g) => ({ ...g, [key]: p }));
    setSelectedPaths((s) => ({ ...s, [key]: '' }));
    if (key === 'foto' || key === 'simpan') setFollow((f) => ({ ...f, [key]: false }));
  }, []);
  const clearGroup = useCallback((key) => {
    setGroups((g) => ({ ...g, [key]: '' }));
    setSelectedPaths((s) => ({ ...s, [key]: '' }));
    if (key === 'foto' || key === 'simpan') setFollow((f) => ({ ...f, [key]: true }));
  }, []);
  const toggleFollow = useCallback((key) => {
    setFollow((f) => ({ ...f, [key]: !f[key] }));
    setGroups((g) => ({ ...g, [key]: '' }));
    setSelectedPaths((s) => ({ ...s, [key]: '' }));
  }, []);

  const [selectedSteps, setSelectedSteps] = useState(['1', '1.5', '2', '3', '4', '5']);
  const [detector, setDetector] = useState('timpa_tanggal'); // 'timpa_tanggal' | 'google_vision'
  // Default mengikuti pilihan User (mode uncheck didukung penuh).
  const [splitMultiAssetRows, setSplitMultiAssetRows] = useState(false);
  const [includeTime, setIncludeTime] = useState(true);
  // Step 4: lewati foto yang sudah diedit & masih valid (default OFF).
  const [skipEdited, setSkipEdited] = useState(false);
  const [useCustomSchedule, setUseCustomSchedule] = useState(false);
  const [customSchedulePath, setCustomSchedulePath] = useState('');
  const [scheduleInfo, setScheduleInfo] = useState(null);
  const [syncVersion, setSyncVersion] = useState(0);
  const wasRunningRef = useRef(false);
  const isPickingFolderRef = useRef(false);

  const fetchScheduleInfo = useCallback(async (path) => {
    if (!path || !path.trim()) {
      setScheduleInfo(null);
      return;
    }
    try {
      const res = await fetch(`/api/timemark/schedule-info?path=${encodeURIComponent(path.trim())}`);
      const data = await res.json();
      setScheduleInfo(data);
    } catch (e) {
      setScheduleInfo({ ok: false, error: e.message });
    }
  }, []);

  const handleCustomScheduleChange = useCallback((val) => {
    setCustomSchedulePath(val);
    fetchScheduleInfo(val);
  }, [fetchScheduleInfo]);

  const handlePickCustomSchedule = async () => {
    try {
      const res = await fetch('/api/select-file', { method: 'POST' });
      const data = await res.json();
      if (data && data.path) {
        setCustomSchedulePath(data.path);
        fetchScheduleInfo(data.path);
      }
    } catch (err) {
      alert('Gagal memilih berkas: ' + err.message);
    }
  };
  const [pipelineState, setPipelineState] = useState({
    running: false,
    cancelled: false,
    current_step: 0,
    step_name: '',
    progress: 0,
    logs: [],
    step_statuses: {
      step1: 'pending',
      step1_5: 'pending',
      step2: 'pending',
      step3: 'pending',
      step4: 'pending',
      step5: 'pending'
    },
    error: null
  });

  const [copiedLog, setCopiedLog] = useState(false);
  const logEndRef = useRef(null);

  const handleCopyLogs = () => {
    if (!pipelineState.logs || !pipelineState.logs.length) return;
    const text = pipelineState.logs.map(l => `[${l.ts}] ${l.msg}`).join('\n');
    navigator.clipboard.writeText(text);
    setCopiedLog(true);
    setTimeout(() => setCopiedLog(false), 2000);
  };


  // Poll status when running
  useEffect(() => {
    let interval = null;
    const checkStatus = async () => {
      try {
        const res = await fetch('/api/timemark/status');
        if (res.ok) {
          const data = await res.json();
          if (wasRunningRef.current && !data.running) {
            setSyncVersion(v => v + 1);
            if (!useCustomSchedule) {
              setCustomSchedulePath('');
              setScheduleInfo(null);
            }
          }
          wasRunningRef.current = Boolean(data.running);
          setPipelineState(data);
          if (typeof onProgress === 'function') {
            const total = Number(data.sub_total || 0);
            const done = Number(data.sub_current || 0);
            onProgress('timemark', {
              running: Boolean(data.running),
              current: done,
              total,
              percentage: total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0,
            });
          }
        }
      } catch (err) {
        console.error('Error polling timemark status:', err);
      }
    };

    if (pipelineState.running) {
      interval = setInterval(checkStatus, 500);
    } else {
      checkStatus();
    }
    return () => { if (interval) clearInterval(interval); };
  }, [pipelineState.running, useCustomSchedule]);

  // Reset jadwal manual saat folder PDF target berubah (kecuali user sengaja mengunci Jadwal Eksternal)
  useEffect(() => {
    if (!useCustomSchedule) {
      setCustomSchedulePath('');
      setScheduleInfo(null);
    }
  }, [groups.source, groups.target, folderMode, useCustomSchedule]);

  // Auto-scroll log
  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [pipelineState.logs]);

  // Folder picking helper
  const handlePickFolder = useCallback(async (setter, type) => {
    if (isPickingFolderRef.current) return;
    isPickingFolderRef.current = true;
    try {
      const res = await fetch('/api/select-folder', { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        if (data && data.path) {
          setter(data.path);
        }
      }
    } catch (err) {
      alert('Gagal membuka dialog folder: ' + err.message);
    } finally {
      setTimeout(() => {
        isPickingFolderRef.current = false;
      }, 350);
    }
  }, []);

  const handleToggleStep = useCallback((stepId) => {
    setSelectedSteps(prev =>
      prev.includes(stepId)
        ? prev.filter(s => s !== stepId)
        : [...prev, stepId].sort((a, b) => parseFloat(a) - parseFloat(b))
    );
  }, []);

  const handleStartPipeline = async () => {
    if (!isInspection && useCustomSchedule && !customSchedulePath) {
      alert('Anda mengaktifkan opsi "Gunakan Jadwal Tersimpan (schedule.json)", silakan pilih berkas schedule.json terlebih dahulu!');
      return;
    }
    const isSingle = effectiveFolderMode === 'single';
    const effectiveSource = srcPath();
    const effectiveTarget = isSingle ? srcPath() : targetPath();
    const efoto = fotoPath();
    const esimpan = isInspection ? (inspectionSimpanPath() || undefined) : (simpanPath() || undefined);
    const effectiveSteps = isInspection ? INSPECTION_SELECTED_STEPS : selectedSteps;

    if (effectiveSteps.includes('1') && !effectiveSource) {
      alert(isSingle ? 'Silakan pilih Folder Dokumen PDF terlebih dahulu!' : 'Silakan pilih Folder PDF Sumber 2026 terlebih dahulu!');
      return;
    }
    if (!isSingle && effectiveSteps.some(s => ['2', '3', '5'].includes(s)) && !effectiveTarget) {
      alert('Silakan pilih Folder PDF Target 2025 terlebih dahulu!');
      return;
    }
    if (!effectiveSource && !effectiveTarget && !efoto) {
      alert('Silakan pilih minimal Folder PDF Target atau Folder Ekstraksi Foto terlebih dahulu!');
      return;
    }
    if (effectiveSteps.length === 0) {
      alert('Pilih minimal satu tahap untuk dijalankan!');
      return;
    }

    try {
      const res = await fetch('/api/timemark/start', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          activityType: activityType,
          mode: effectiveFolderMode,
          sourceDir: effectiveSource || effectiveTarget || efoto,
          targetDir: effectiveTarget || effectiveSource || efoto,
          exportDir: efoto || undefined,
          // Pemeriksaan: folder simpan kosong = server fallback ke samping PDF sumber.
          mergedDir: isOverwriteActive ? effectiveSource : esimpan,
          overwriteOriginal: isOverwriteActive,
          steps: effectiveSteps,
          detector: detector,
          splitMultiAssetRows: isInspection ? false : splitMultiAssetRows,
          includeTime: isInspection ? false : includeTime,
          skipEdited: isInspection ? false : skipEdited,
          customScheduleFile: !isInspection && useCustomSchedule ? customSchedulePath : undefined
        })
      });
      const data = await res.json();
      if (!data.ok) {
        alert('Gagal memulai pipeline: ' + (data.error || 'Terjadi kesalahan'));
      } else {
        setPipelineState(prev => ({ ...prev, running: true, error: null, logs: [] }));
      }
    } catch (err) {
      alert('Gagal menghubungi server: ' + err.message);
    }
  };

  const handleCancelPipeline = async () => {
    if (!confirm('Apakah Anda yakin ingin membatalkan proses pipeline?')) return;
    try {
      await fetch('/api/timemark/cancel', { method: 'POST' });
    } catch (err) {
      console.error('Cancel error:', err);
    }
  };

  // X17: daftar relevan di-useMemo agar array tidak dibuat ulang tiap render
  const RELEVANT = useMemo(() => RELEVANT_MAP[activeSubTab] || [], [activeSubTab]);

  // Mode 1 Folder: TAB_GROUP.gallery = 'foto' dulu membuat targetDir = ...\FOTO,
  // sehingga _resolve_target_schedule_file gagal menemukan schedule.json di aset sumber.
  // Galeri harus menerima folder PDF aktif (srcPath()) agar Step 2/3 terisi.
  const currentActiveTarget = activeSubTab === 'export'
    ? srcPath()
    : (effectiveFolderMode === 'single' ? srcPath() : (targetPath() || srcPath()));
  const currentActiveExport = activeSubTab === 'export'
    ? simpanPath()
    : (effectiveFolderMode === 'single' ? (fotoPath() || srcPath() || '') : (fotoPath() || ''));

  const displaySteps = isInspection ? INSPECTION_STEPS : STEP_LABELS;
  const displaySelectedSteps = isInspection ? INSPECTION_SELECTED_STEPS : selectedSteps;

  const chipOf = useCallback((key) => {
    if (key === 'simpan' && isOverwriteActive) {
      return groups[anchorKey] ? 'timpa SUMBER' : 'menunggu sumber';
    }
    if (key === 'simpan' && isInspection) {
      if (!groups[anchorKey]) return 'menunggu sumber';
      return inspectionSimpanPath() ? 'terisi' : 'samping SUMBER';
    }
    if ((key === 'foto' && follow.foto) || (key === 'simpan' && follow.simpan)) {
      if (!groups[anchorKey]) return anchorKey === 'target' ? 'menunggu target' : 'menunggu sumber';
      return anchorKey === 'target' ? 'ikut TARGET' : 'ikut SUMBER';
    }
    if (key === 'schedule' && !groups.schedule) return anchorKey === 'target' ? 'ikut TARGET' : 'ikut SUMBER';
    if (key === 'target' && !groups.target) return 'menunggu target';
    return groups[key] ? 'terisi' : 'belum';
  }, [groups, follow, anchorKey, isOverwriteActive, isInspection, inspectionSimpanPath]);
  const groupList = useMemo(() => [
    { key: 'source', label: 'FOLDER SUMBER PDF', icon: '📄', rootPath: groups.source, selectedPath: pathOf('source'), chip: chipOf('source'), dim: !RELEVANT.includes('source') },
    ...(effectiveFolderMode === 'dual' ? [{
      key: 'target', label: 'FOLDER TARGET PDF', icon: '🎯', rootPath: pathOf('target'), selectedPath: pathOf('target'), chip: chipOf('target'), dim: !RELEVANT.includes('target'),
    }] : []),
    { key: 'foto', label: 'FOLDER FOTO', icon: '🖼️', rootPath: dirOf('foto'), selectedPath: pathOf('foto'), chip: chipOf('foto'), followOf: follow.foto ? anchorKey : null, dim: !RELEVANT.includes('foto') },
    { key: 'simpan', label: 'FOLDER SIMPAN PDF', icon: '📦', rootPath: dirOf('simpan'), selectedPath: pathOf('simpan'), chip: chipOf('simpan'), followOf: !isInspection && follow.simpan ? anchorKey : null, dim: !RELEVANT.includes('simpan'), lockedReason: isOverwriteActive ? 'Otomatis mengikuti FOLDER SUMBER PDF (Mode Timpa Langsung aktif)' : '' },
  ], [groups, follow, effectiveFolderMode, anchorKey, RELEVANT, chipOf, dirOf, pathOf, isOverwriteActive, isInspection]);

  // X17: handler panel stabil — memo TreeBody tidak terpicu oleh arrow baru
  const onSelectNode = useCallback((key, path, node) => {
    if (key === 'schedule' && node.type !== 'dir' && /\.(json|xlsx)$/i.test(node.name || '')) {
      handleCustomScheduleChange(path);
      setUseCustomSchedule(true);
      return;
    }
    if (node.type === 'dir') setSelectedPaths((s) => ({ ...s, [key]: path }));
  }, [handleCustomScheduleChange]);
  const onChangeRoot = useCallback((key) => {
    const countType = { source: 'single', target: 'target', foto: 'export', simpan: 'merged', schedule: 'source' }[key];
    handlePickFolder((p) => setDir(key, p), countType);
  }, [handlePickFolder, setDir]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', width: '100%', gap: '1rem', overflow: 'hidden' }}>
      
      {/* 5 Floating Pill Sub-Tabs Navigation Bar */}
      <div className="floating-pill-container" style={{ width: '100%' }}>
        {[
          { id: 'pipeline', label: '🚀 Pipeline Proses' },
          { id: 'schedule', label: '📅 Schedule Sheet' },
          { id: 'gallery', label: '🖼️ Galeri & Edit Foto' },
          { id: 'batch-date', label: '🗓️ Ganti Tanggal Foto' },
          { id: 'employee', label: '👥 Profil Pegawai' },
          { id: 'correction', label: '📑 Koreksi Dokumen' },
          { id: 'export', label: '📊 Ekspor Dokumen Excel' }
        ].map(tab => (
          <button
            key={tab.id}
            type="button"
            className={`floating-pill-btn ${activeSubTab === tab.id ? 'active' : ''}`}
            onClick={() => setActiveSubTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* X8: 4 grup folder — tampil di semua sub-tab */}
      <div style={{ display: 'flex', flex: 1, minHeight: 0, gap: '1rem', width: '100%', overflow: 'hidden' }}>
        <FolderGroupsPanel
          groups={groupList}
          activeKey={TAB_GROUP[activeSubTab] || 'source'}
          running={pipelineState.running}
          isActive={isActive}
          storageKey="timemark"
          mode={effectiveFolderMode}
          onModeChange={setFolderMode}
          lockMode={isInspection}
          stepsReadOnly={isInspection}
          steps={displaySteps}
          selectedSteps={displaySelectedSteps}
          onToggleStep={handleToggleStep}
          stepStatus={pipelineState.step_statuses || EMPTY_STATUS}
          progress={pipelineState.running && pipelineState.sub_total > 0 ? `${pipelineState.sub_current}/${pipelineState.sub_total}` : ''}
          onSelectNode={onSelectNode}
          onChangeRoot={onChangeRoot}
          onClearGroup={clearGroup}
          onToggleFollow={toggleFollow}
        />
        <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0, minHeight: 0, overflow: 'hidden' }}>

      {/* SUB-TAB 1: PIPELINE PROSES */}
      <div style={{ display: activeSubTab === 'pipeline' ? 'flex' : 'none', gap: '1.25rem', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        
        {/* Kolom Kiri: Form Konfigurasi Folder & Step */}
        <div style={{ flex: '0 0 360px', display: 'flex', flexDirection: 'column', gap: '1rem', overflowY: 'auto', paddingRight: '0.5rem' }}>
          
          {/* X13/X14: card mode & tahapan pindah ke panel folder; form tinggal Opsi Proses */}
          <div style={{ background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '8px', padding: '1rem' }}>
            <h3 style={{ fontSize: '0.95rem', fontWeight: 600, color: 'var(--text-primary)', marginBottom: '0.75rem' }}>
              ⚙️ Opsi Proses
            </h3>
            {/* Jenis Kegiatan: Perawatan (perilaku lama) / Pemeriksaan */}
            <div style={{ marginBottom: '0.5rem' }}>
              <div style={{ fontSize: '0.8rem', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '0.5rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <span>🧾</span> Jenis Kegiatan:
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '0.5rem' }}>
                {[['perawatan', 'Perawatan'], ['pemeriksaan', 'Pemeriksaan']].map(([val, label]) => (
                  <button
                    key={val}
                    type="button"
                    disabled={pipelineState.running}
                    aria-pressed={activityType === val}
                    onClick={() => setActivityType(val)}
                    style={{
                      padding: '0.55rem 0.65rem',
                      borderRadius: '8px',
                      border: activityType === val ? '2px solid #f59e0b' : '1px solid var(--border-color)',
                      background: activityType === val ? 'rgba(245, 158, 11, 0.15)' : 'var(--bg-secondary)',
                      color: activityType === val ? '#fbbf24' : 'var(--text-secondary)',
                      cursor: pipelineState.running ? 'not-allowed' : 'pointer',
                      fontWeight: 700,
                      fontSize: '0.8rem',
                      textAlign: 'center',
                    }}
                  >
                    {label}
                  </button>
                ))}
              </div>
              {isInspection && (
                <div style={{ fontSize: '0.725rem', color: 'var(--text-secondary)', marginTop: '0.45rem', lineHeight: 1.4 }}>
                  Mode Pemeriksaan: 1 folder sumber, tanggal dari nama PDF, tanpa jam/jadwal. Foto dokumentasi diganti di posisi asli. Folder Simpan PDF kosong = salinan di samping PDF sumber.
                </div>
              )}
            </div>
            {/* Pilihan Metode Deteksi Timemark (Jika Step 4 Aktif) */}
            {displaySelectedSteps.includes('4') && (
              <div style={{ marginTop: '0.85rem', paddingTop: '0.85rem', borderTop: '1px solid var(--border-color)' }}>
                <div style={{ fontSize: '0.8rem', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '0.5rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  <span>🔍</span> Detektor Timemark (Step 4):
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '0.6rem' }}>
                  <button
                    type="button"
                    disabled={pipelineState.running}
                    onClick={() => setDetector('paddle_ocr')}
                    style={{
                      padding: '0.6rem 0.75rem',
                      borderRadius: '8px',
                      border: detector === 'paddle_ocr' ? '2px solid #10b981' : '1px solid var(--border-color)',
                      background: detector === 'paddle_ocr' ? 'rgba(16, 185, 129, 0.15)' : 'var(--bg-secondary)',
                      color: detector === 'paddle_ocr' ? '#34d399' : 'var(--text-secondary)',
                      cursor: pipelineState.running ? 'not-allowed' : 'pointer',
                      textAlign: 'left',
                      transition: 'all 0.2s',
                      boxShadow: detector === 'paddle_ocr' ? '0 0 12px rgba(16, 185, 129, 0.25)' : 'none'
                    }}
                  >
                    <div style={{ fontWeight: 800, fontSize: '0.8rem', display: 'flex', alignItems: 'center' }}>
                      LaMa AI (Hapus Teks)
                    </div>
                    <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginTop: '0.2rem', lineHeight: 1.3 }}>
                      AI inpainting hapus teks bersih + watermark teks murni tanpa box hitam, 100% offline
                    </div>
                  </button>

                  <button
                    type="button"
                    disabled={pipelineState.running}
                    onClick={() => setDetector('google_vision')}
                    style={{
                      padding: '0.6rem 0.75rem',
                      borderRadius: '8px',
                      border: detector === 'google_vision' ? '2px solid #a855f7' : '1px solid var(--border-color)',
                      background: detector === 'google_vision' ? 'rgba(168, 85, 247, 0.15)' : 'var(--bg-secondary)',
                      color: detector === 'google_vision' ? '#c084fc' : 'var(--text-secondary)',
                      cursor: pipelineState.running ? 'not-allowed' : 'pointer',
                      textAlign: 'left',
                      transition: 'all 0.2s',
                      boxShadow: detector === 'google_vision' ? '0 0 12px rgba(168, 85, 247, 0.25)' : 'none'
                    }}
                  >
                    <div style={{ fontWeight: 800, fontSize: '0.8rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <span>✨</span> Google AI Vision (Otomatis)
                    </div>
                    <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginTop: '0.2rem', lineHeight: 1.3 }}>
                      Deteksi bounding-box tulisan waktu via AI Cloud Vision
                    </div>
                  </button>

                  <button
                    type="button"
                    disabled={pipelineState.running}
                    onClick={() => setDetector('timpa_tanggal')}
                    style={{
                      padding: '0.6rem 0.75rem',
                      borderRadius: '8px',
                      border: detector === 'timpa_tanggal' ? '2px solid #0284c7' : '1px solid var(--border-color)',
                      background: detector === 'timpa_tanggal' ? 'rgba(2, 132, 199, 0.15)' : 'var(--bg-secondary)',
                      color: detector === 'timpa_tanggal' ? '#38bdf8' : 'var(--text-secondary)',
                      cursor: pipelineState.running ? 'not-allowed' : 'pointer',
                      textAlign: 'left',
                      transition: 'all 0.2s',
                      boxShadow: detector === 'timpa_tanggal' ? '0 0 12px rgba(2, 132, 199, 0.25)' : 'none'
                    }}
                  >
                    <div style={{ fontWeight: 800, fontSize: '0.8rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                      <span>🎯</span> Timpa Tanggal
                    </div>
                    <div style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', marginTop: '0.2rem', lineHeight: 1.3 }}>
                      PaddleOCR cari tanggal lama, lalu timpa box blur + teks baru langsung
                    </div>
                  </button>
                </div>
              </div>
            )}

            {/* Opsi Lewati Foto yang Sudah Diedit (khusus Step 4) */}
            {!isInspection && selectedSteps.includes('4') && (
              <div style={{ marginTop: '0.85rem' }}>
                <div style={{
                  background: skipEdited ? 'rgba(16, 185, 129, 0.12)' : 'var(--bg-secondary)',
                  border: skipEdited ? '1px solid #10b981' : '1px solid var(--border-color)',
                  borderRadius: '8px',
                  padding: '0.75rem 0.85rem',
                  transition: 'all 0.2s'
                }}>
                  <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.6rem', cursor: pipelineState.running ? 'not-allowed' : 'pointer' }}>
                    <input
                      type="checkbox"
                      disabled={pipelineState.running}
                      checked={skipEdited}
                      onChange={e => setSkipEdited(e.target.checked)}
                      style={{ marginTop: '0.2rem', accentColor: '#10b981' }}
                    />
                    <div>
                      <div style={{ fontSize: '0.825rem', fontWeight: 700, color: skipEdited ? '#34d399' : 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                        <span>⏭️</span> Lewati Foto yang Sudah Diedit (Step 4)
                      </div>
                      <div style={{ fontSize: '0.725rem', color: 'var(--text-secondary)', marginTop: '0.2rem', lineHeight: 1.35 }}>
                        Foto yang sudah berhasil diedit dan tanggalnya masih cocok akan dilewati (tidak dihapus/di-OCR ulang). Matikan bila ingin memproses ulang seluruh foto.
                      </div>
                    </div>
                  </label>
                </div>
              </div>
            )}

              {/* Opsi Jadwal Tersimpan / Eksternal (schedule.json) */}
              {!isInspection && (
              <div style={{
                marginTop: '0.55rem',
                background: useCustomSchedule ? 'rgba(99, 102, 241, 0.12)' : 'var(--bg-secondary)',
                border: useCustomSchedule ? '1px solid #6366f1' : '1px solid var(--border-color)',
                borderRadius: '8px',
                padding: '0.75rem 0.85rem',
                transition: 'all 0.2s'
              }}>
                <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.6rem', cursor: pipelineState.running ? 'not-allowed' : 'pointer' }}>
                  <input
                    type="checkbox"
                    disabled={pipelineState.running}
                    checked={useCustomSchedule}
                    onChange={e => setUseCustomSchedule(e.target.checked)}
                    style={{ marginTop: '0.2rem', cursor: pipelineState.running ? 'not-allowed' : 'pointer', accentColor: '#6366f1' }}
                  />
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: '0.85rem', fontWeight: 700, color: useCustomSchedule ? '#818cf8' : 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                      <span>📅</span> Folder Schedule (schedule.json) — {useCustomSchedule ? 'ON' : 'OFF'}
                    </div>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', marginTop: '0.2rem', lineHeight: 1.4 }}>
                      Sangat cocok untuk memproses sebagian file (misal 5 file). Step 3 otomatis dilewati, Step 4 & 5 langsung memakai tanggal & jam aset dari berkas jadwal ini.
                    </div>
                  </div>
                </label>

                {useCustomSchedule && (
                  <div style={{ marginTop: '0.65rem', display: 'flex', flexDirection: 'column', gap: '0.4rem', borderTop: '1px dashed var(--border-color)', paddingTop: '0.55rem' }}>
                    <div style={{ display: 'flex', gap: '0.4rem' }}>
                      <input
                        type="text"
                        placeholder="Pilih berkas schedule.json yang sudah ada..."
                        value={customSchedulePath}
                        onChange={e => handleCustomScheduleChange(e.target.value)}
                        disabled={pipelineState.running}
                        style={{
                          flex: 1,
                          padding: '0.45rem 0.65rem',
                          background: 'var(--bg-card)',
                          border: '1px solid var(--border-color)',
                          borderRadius: '6px',
                          color: 'var(--text-primary)',
                          fontSize: '0.8rem'
                        }}
                      />
                      <button
                        type="button"
                        disabled={pipelineState.running}
                        onClick={handlePickCustomSchedule}
                        style={{
                          padding: '0.45rem 0.75rem',
                          background: '#6366f1',
                          color: '#ffffff',
                          border: 'none',
                          borderRadius: '6px',
                          cursor: pipelineState.running ? 'not-allowed' : 'pointer',
                          fontSize: '0.8rem',
                          fontWeight: 600,
                          whiteSpace: 'nowrap'
                        }}
                      >
                        📄 Pilih Schedule…
                      </button>
                    </div>

                    {scheduleInfo && (
                      <div style={{
                        fontSize: '0.75rem',
                        color: scheduleInfo.ok ? '#22c55e' : '#ef4444',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.35rem',
                        padding: '0.3rem 0.5rem',
                        background: scheduleInfo.ok ? 'rgba(34, 197, 94, 0.12)' : 'rgba(239, 68, 68, 0.12)',
                        border: `1px solid ${scheduleInfo.ok ? 'rgba(34, 197, 94, 0.3)' : 'rgba(239, 68, 68, 0.3)'}`,
                        borderRadius: '6px'
                      }}>
                        {scheduleInfo.ok ? (
                          <span>✓ Berkas valid: <b>{scheduleInfo.recordCount} aset</b> terdaftar dalam <b>{scheduleInfo.dayCount} hari kerja</b>.</span>
                        ) : (
                          <span>⚠️ {scheduleInfo.error || 'Berkas jadwal tidak valid atau tidak terbaca.'}</span>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
              )}

            {/* Opsi Bagi Foto & Jam Multi-Baris Aset */}
            {!isInspection && (
            <div style={{ marginTop: '0.85rem', paddingTop: '0.85rem', borderTop: '1px solid var(--border-color)' }}>
              <div style={{
                background: splitMultiAssetRows ? 'rgba(59, 130, 246, 0.12)' : 'var(--bg-secondary)',
                border: splitMultiAssetRows ? '1px solid #3b82f6' : '1px solid var(--border-color)',
                borderRadius: '8px',
                padding: '0.75rem 0.85rem',
                transition: 'all 0.2s'
              }}>
                <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.6rem', cursor: pipelineState.running ? 'not-allowed' : 'pointer' }}>
                  <input
                    type="checkbox"
                    disabled={pipelineState.running}
                    checked={splitMultiAssetRows}
                    onChange={e => setSplitMultiAssetRows(e.target.checked)}
                    style={{ marginTop: '0.2rem', cursor: pipelineState.running ? 'not-allowed' : 'pointer', accentColor: '#3b82f6' }}
                  />
                  <div>
                    <div style={{ fontSize: '0.825rem', fontWeight: 700, color: splitMultiAssetRows ? '#60a5fa' : 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                      <span>📑</span> Bagi Foto & Jam Sesuai Jumlah Baris Aset
                    </div>
                    <div style={{ fontSize: '0.725rem', color: 'var(--text-secondary)', marginTop: '0.2rem', lineHeight: 1.35 }}>
                      Jika dokumen memiliki beberapa baris aset (misal PDSE), total durasi (420 menit) dibagi rata ke seluruh aset dan foto diduplikasi per baris pada lembar PDF.
                    </div>
                  </div>
                </label>
              </div>

              {/* Opsi Jam Watermark (ON / OFF) */}
              <div style={{
                marginTop: '0.55rem',
                background: includeTime ? 'rgba(16, 185, 129, 0.1)' : 'rgba(239, 68, 68, 0.08)',
                border: includeTime ? '1px solid rgba(16, 185, 129, 0.3)' : '1px solid rgba(239, 68, 68, 0.25)',
                borderRadius: '8px',
                padding: '0.75rem 0.85rem',
                transition: 'all 0.2s'
              }}>
                <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.6rem', cursor: pipelineState.running ? 'not-allowed' : 'pointer' }}>
                  <input
                    type="checkbox"
                    disabled={pipelineState.running}
                    checked={includeTime}
                    onChange={e => setIncludeTime(e.target.checked)}
                    style={{ marginTop: '0.2rem', cursor: pipelineState.running ? 'not-allowed' : 'pointer', accentColor: '#10b981' }}
                  />
                  <div>
                    <div style={{ fontSize: '0.825rem', fontWeight: 700, color: includeTime ? '#34d399' : '#f87171', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                      <span>⏰</span> Sertakan Jam pada Watermark ({includeTime ? 'ON / Ada Jam' : 'OFF / Tanggal Saja'})
                    </div>
                    <div style={{ fontSize: '0.725rem', color: 'var(--text-secondary)', marginTop: '0.2rem', lineHeight: 1.35 }}>
                      {includeTime
                        ? 'Watermark foto menyertakan tanggal dan jam dinas (contoh: Sabtu, 11 Januari 2025 08:30).'
                        : 'Watermark foto hanya mencantumkan hari dan tanggal tanpa jam (contoh: Sabtu, 11 Januari 2025).'}
                    </div>
                  </div>
                </label>
              </div>

            </div>
            )}
            {/* X13: Timpa PDF sumber dipindah dari card mode yang dihapus */}
            <div style={{ marginTop: '0.85rem', paddingTop: '0.85rem', borderTop: '1px solid var(--border-color)' }}>
              <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', cursor: effectiveFolderMode === 'single' ? 'pointer' : 'not-allowed', opacity: effectiveFolderMode === 'single' ? 1 : 0.55 }}>
                <input
                  type="checkbox"
                  checked={isOverwriteActive}
                  disabled={effectiveFolderMode !== 'single' || pipelineState.running}
                  onChange={e => (isInspection ? setInspectionOverwrite(e.target.checked) : setOverwriteOriginal(e.target.checked))}
                  style={{ marginTop: '0.2rem' }}
                />
                <div>
                  <strong style={{ fontSize: '0.825rem', color: 'var(--text-primary)', display: 'block' }}>
                    Timpa Langsung Berkas PDF di Folder Sumber
                  </strong>
                  <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', display: 'block', marginTop: '0.15rem' }}>
                    {effectiveFolderMode !== 'single'
                      ? 'Khusus mode 1 Folder. Pada mode 2 Folder, hasil merge tetap disimpan ke FOLDER SIMPAN PDF.'
                      : (isOverwriteActive
                        ? '⚠️ Aktif: Berkas PDF di folder sumber ditimpa langsung tanpa cadangan. FOLDER SIMPAN PDF otomatis mengikuti folder sumber.'
                        : (isInspection && !inspectionSimpanPath()
                          ? 'Tidak aktif: Hasil disalin di samping PDF sumber (<nama>_merged.pdf) tanpa menyentuh file asli.'
                          : 'Tidak aktif: Hasil merge disimpan ke folder output terpisah tanpa menyentuh file asli.'))}
                  </span>
                </div>
              </label>
            </div>
          </div>

          {/* Action Buttons */}
          <div style={{ display: 'flex', gap: '0.6rem', marginTop: 'auto', paddingBottom: '0.5rem' }}>
            {!pipelineState.running ? (
              <button
                onClick={handleStartPipeline}
                style={{
                  flex: 1,
                  padding: '0.75rem',
                  background: 'var(--accent)',
                  color: '#ffffff',
                  border: 'none',
                  borderRadius: '6px',
                  fontWeight: 600,
                  fontSize: '0.88rem',
                  cursor: 'pointer',
                  transition: 'background 0.2s'
                }}
              >
                🚀 Mulai Pipeline
              </button>
            ) : (
              <button
                onClick={handleCancelPipeline}
                style={{
                  flex: 1,
                  padding: '0.75rem',
                  background: '#dc2626',
                  color: '#ffffff',
                  border: 'none',
                  borderRadius: '6px',
                  fontWeight: 600,
                  fontSize: '0.9rem',
                  cursor: 'pointer'
                }}
              >
                🛑 Batalkan Proses
              </button>
            )}
          </div>

        </div>

        {/* Kolom Kanan: Progres & Terminal Log */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: '1rem', minHeight: 0, overflow: 'hidden' }}>
          
          {/* Progress Bar Card */}
          <div style={{ background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '8px', padding: '1rem 1.25rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
              <span style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                {pipelineState.running
                  ? `Sedang Berjalan: ${pipelineState.step_name}${pipelineState.sub_total > 0 ? ` (${pipelineState.sub_current}/${pipelineState.sub_total})` : ''}`
                  : 'Siap menjalankan proses'}
              </span>
              <strong style={{ fontSize: '0.9rem', color: 'var(--text-primary)' }}>
                {pipelineState.progress}%
              </strong>
            </div>
            <div style={{ width: '100%', height: '8px', background: 'var(--bg-secondary)', borderRadius: '4px', overflow: 'hidden' }}>
              <div
                style={{
                  width: `${pipelineState.progress}%`,
                  height: '100%',
                  background: pipelineState.error ? '#dc2626' : 'var(--accent)',
                  transition: 'width 0.3s ease'
                }}
              />
            </div>
          </div>

          {/* Terminal Console Log */}
          <div style={{
            flex: 1,
            background: '#090d16',
            border: '1px solid var(--border-color)',
            borderRadius: '8px',
            padding: '1rem',
            fontFamily: 'monospace',
            fontSize: '0.8rem',
            overflowY: 'auto',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.25rem',
            userSelect: 'text'
          }}>
            <div style={{
              color: '#64748b',
              borderBottom: '1px solid #1e293b',
              paddingBottom: '0.4rem',
              marginBottom: '0.4rem',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center'
            }}>
              <span style={{ fontWeight: 600 }}>
                Console Log Pipeline — Output Real-Time {pipelineState.logs.length > 0 ? `(${pipelineState.logs.length})` : ''}
              </span>
              {pipelineState.logs.length > 0 && (
                <button
                  type="button"
                  onClick={handleCopyLogs}
                  style={{
                    padding: '0.2rem 0.6rem',
                    background: copiedLog ? '#14532d' : 'var(--bg-secondary)',
                    color: copiedLog ? '#86efac' : 'var(--accent)',
                    border: `1px solid ${copiedLog ? '#22c55e' : 'var(--border-color)'}`,
                    borderRadius: '4px',
                    fontSize: '0.75rem',
                    cursor: 'pointer',
                    fontWeight: 600,
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.35rem',
                    transition: 'all 0.2s'
                  }}
                  title="Salin seluruh isi log terminal ke clipboard"
                >
                  <span>{copiedLog ? '✓' : '📋'}</span>
                  <span>{copiedLog ? 'Tersalin!' : 'Salin Log'}</span>
                </button>
              )}
            </div>
            {pipelineState.logs.map((lg, idx) => (
              <div key={idx} style={{
                color: lg.type === 'error' ? '#f87171' : lg.type === 'warn' ? '#fbbf24' : lg.type === 'success' ? '#4ade80' : '#e2e8f0',
                lineHeight: 1.45,
                wordBreak: 'break-all',
                userSelect: 'text'
              }}>
                <span style={{ color: '#64748b', marginRight: '0.5rem' }}>[{lg.ts}]</span>
                {lg.msg}
              </div>
            ))}
            {pipelineState.logs.length === 0 && (
              <div style={{ color: '#475569', fontStyle: 'italic', margin: 'auto' }}>
                Log aktivitas akan ditampilkan di sini saat proses dijalankan.
              </div>
            )}
            <div ref={logEndRef} />
          </div>


        </div>

      </div>

      {/* SUB-TAB: SCHEDULE SHEET & DAFTAR JADWAL */}
      <div style={{ display: activeSubTab === 'schedule' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', height: '100%', minHeight: 0, overflow: 'hidden' }}>
        <ScheduleSheetPanel
          isActive={isActive && activeSubTab === 'schedule'}
          targetDir={folderFor('schedule', 'target', currentActiveTarget)}
          exportDir={folderFor('schedule', 'export', currentActiveExport)}
          schedulePath={useCustomSchedule ? customSchedulePath : ''}
          syncVersion={syncVersion}
          onScheduleGenerated={() => setSyncVersion(v => v + 1)}
          onTargetDirChange={(newTarget) => setDir('source', newTarget)}
          onPickFolder={() => handlePickFolder((p) => setDir('source', p), 'single')}
        />
      </div>

      {/* SUB-TAB 2: GALERI & EDIT FOTO */}
      <div style={{ display: activeSubTab === 'gallery' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <GalleryPanel
          isActive={isActive && activeSubTab === 'gallery'}
          exportDir={folderFor('gallery', 'export', currentActiveExport)}
          targetDir={folderFor('gallery', 'target', currentActiveTarget)}
          onPickFolder={() => handlePickFolder((p) => setDir('foto', p), 'export')}
          schedulePath={useCustomSchedule ? customSchedulePath : ''}
          syncVersion={syncVersion}
        />
      </div>

      {/* SUB-TAB: GANTI TANGGAL FOTO */}
      <div style={{ display: activeSubTab === 'batch-date' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <BatchDateEditorPanel
          isActive={isActive && activeSubTab === 'batch-date'}
          onProgress={onProgress}
          defaultSourceDir={folderFor('batch-date', 'export', currentActiveExport)}
        />
      </div>

      {/* SUB-TAB 3: PROFIL PEGAWAI */}
      <div style={{ display: activeSubTab === 'employee' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <EmployeeManagerPanel />
      </div>

      {/* SUB-TAB 4: KOREKSI DOKUMEN */}
      <div style={{ display: activeSubTab === 'correction' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <CorrectionPanel
          targetDir={folderFor('correction', 'target', currentActiveTarget)}
          onPickFolder={() => handlePickFolder((p) => setDir('source', p), 'single')}
        />
      </div>

      {/* SUB-TAB 5: EKSPOR EXCEL */}
      <div style={{ display: activeSubTab === 'export' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <ExcelExportPanel
          isActive={isActive && activeSubTab === 'export'}
          targetDir={folderFor('export', 'target', currentActiveTarget)}
          exportDir={folderFor('export', 'export', currentActiveExport)}
        />
      </div>

        </div>
      </div>
    </div>
  );
}
