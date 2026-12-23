import { useState, useEffect, useMemo, useCallback, useRef, forwardRef, useImperativeHandle } from 'react';
import './Task13cPanels.css';
import GalleryPanel from './timemark/GalleryPanel';
import EmployeeManagerPanel from './timemark/EmployeeManagerPanel';
import CorrectionPanel from './timemark/CorrectionPanel';
import ExcelExportPanel from './timemark/ExcelExportPanel';
import ScheduleSheetPanel from './timemark/ScheduleSheetPanel';
import BatchDateEditorPanel from './timemark/BatchDateEditorPanel';
import { FolderExplorer } from './ExplorerPanel';
import { validateExplorerRoles } from './ExplorerPanel';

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
        groups: { source: '', target: '', foto: '', edited: '', simpan: '', schedule: '', ...(j.groups || {}) },
        follow: { foto: true, edited: true, simpan: true, ...(j.follow || {}) },
      };
    }
  } catch (_) {}
  return {
    groups: { source: OLD_DIRS.sharedDir || '', target: '', foto: '', edited: '', simpan: '', schedule: '' },
    follow: { foto: true, edited: true, simpan: true },
  };
}
const INITIAL_GROUPS = loadGroups();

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

const TimemarkModule = forwardRef(function TimemarkModule({ isActive = true, onProgress, subTab = null, onSubTabChange = null, incomingPdfJob = null, onIncomingPdfJobHandled = null }, ref) {
  const [internalSubTab, setInternalSubTab] = useState('pipeline'); // 'pipeline' | 'gallery' | 'employee' | 'correction' | 'export'
  const activeSubTab = subTab || internalSubTab;
  const setActiveSubTab = useCallback((id) => {
    if (typeof onSubTabChange === 'function') onSubTabChange(id);
    else setInternalSubTab(id);
  }, [onSubTabChange]);

  // Folder state (X8: 4 grup)
  const [folderMode, setFolderMode] = useState('single'); // 'single' | 'dual'
  const [overwriteOriginal, setOverwriteOriginal] = useState(false);
  const [inspectionOverwrite, setInspectionOverwrite] = useState(false);
  const [activityType, setActivityType] = useState('perawatan'); // 'perawatan' | 'pemeriksaan'

  const [groups, setGroups] = useState(INITIAL_GROUPS.groups);
  const [follow, setFollow] = useState(INITIAL_GROUPS.follow);
  const [selectedPaths, setSelectedPaths] = useState({}); // folder kerja hasil klik node (bukan root)
  const [coreFolder, setCoreFolder] = useState('');
  const [coreExplorerOpen, setCoreExplorerOpen] = useState(false);
  const [pendingIncomingJob, setPendingIncomingJob] = useState(null);
  const incomingSeenRef = useRef(null);

  // Pemeriksaan selalu 1 folder, khusus tab Proses Timemark; pilihan Perawatan (folderMode/steps/opsi) tetap tersimpan di state.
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
    if (key === 'edited' && follow.edited && anchor) return `${anchor}\\04_photos_edited`;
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
  const editedPath = useCallback(() => pathOf('edited'), [pathOf]);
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
    if (key === 'foto' || key === 'edited' || key === 'simpan') setFollow((f) => ({ ...f, [key]: false }));
  }, []);
  const clearGroup = useCallback((key) => {
    setGroups((g) => ({ ...g, [key]: '' }));
    setSelectedPaths((s) => ({ ...s, [key]: '' }));
    if (key === 'foto' || key === 'edited' || key === 'simpan') setFollow((f) => ({ ...f, [key]: true }));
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
  const [galleryExplorerOpen, setGalleryExplorerOpen] = useState(false);
  const wasRunningRef = useRef(false);
  const isPickingFolderRef = useRef(false);
  const statusEpochRef = useRef(0); // abaikan respons status usang sesudah batal
  const statusInFlightEpochRef = useRef(null);
  const suppressRunningRef = useRef(false); // sesudah batal, jangan hidupkan lagi dari status lama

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

  // Handoff dari Unduh/Rename: tinjau folder & daftar berkas sebelum mengganti lokasi.
  useEffect(() => {
    if (!incomingPdfJob || typeof incomingPdfJob !== 'object') return;
    const jobId = incomingPdfJob.id ?? `${incomingPdfJob.folder || ''}|${(incomingPdfJob.files || []).length}`;
    if (incomingSeenRef.current === jobId) return;
    incomingSeenRef.current = jobId;
    const files = Array.isArray(incomingPdfJob.files)
      ? incomingPdfJob.files
        .filter((f) => f && (f.name || f.path))
        .map((f) => ({ name: String(f.name || f.path || ''), path: String(f.path || '') }))
      : [];
    setPendingIncomingJob({
      id: jobId,
      folder: String(incomingPdfJob.folder || '').trim(),
      files
    });
  }, [incomingPdfJob]);

  const finishIncomingJob = useCallback((job) => {
    setPendingIncomingJob(null);
    if (typeof onIncomingPdfJobHandled === 'function') {
      try { onIncomingPdfJobHandled(job ? job.id : undefined); } catch (_) {}
    }
  }, [onIncomingPdfJobHandled]);

  const handleIncomingCancel = useCallback(() => {
    // Batal: nol mutasi folder/pilihan/proses dan tidak memulai apa pun.
    finishIncomingJob(pendingIncomingJob);
  }, [finishIncomingJob, pendingIncomingJob]);

  const handleIncomingConfirm = useCallback(() => {
    if (!pendingIncomingJob || !pendingIncomingJob.folder) return;
    if (pipelineState.running) return;
    setDir('source', pendingIncomingJob.folder);
    setSyncVersion((v) => v + 1);
    finishIncomingJob(pendingIncomingJob);
  }, [pendingIncomingJob, pipelineState.running, setDir, finishIncomingJob]);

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
      const epoch = statusEpochRef.current;
      if (statusInFlightEpochRef.current === epoch) return;
      statusInFlightEpochRef.current = epoch;
      try {
        const res = await fetch('/api/timemark/status');
        if (epoch !== statusEpochRef.current) return;
        if (res.ok) {
          const data = await res.json();
          if (epoch !== statusEpochRef.current) return;
          if (data.running && suppressRunningRef.current) return;
          if (!data.running) suppressRunningRef.current = false;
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
        if (epoch === statusEpochRef.current) console.error('Error polling timemark status:', err);
      } finally {
        if (statusInFlightEpochRef.current === epoch) statusInFlightEpochRef.current = null;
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
    const eedited = isInspection ? '' : editedPath();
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
    if (pipelineErrors.length > 0) {
      alert(pipelineErrors[0]);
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
          editedDir: eedited || undefined,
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
        suppressRunningRef.current = false;
        setPipelineState(prev => ({ ...prev, running: true, error: null, logs: [] }));
      }
    } catch (err) {
      alert('Gagal menghubungi server: ' + err.message);
    }
  };

  const cancelPipeline = async ({ ask = false } = {}) => {
    if (ask && !window.confirm('Apakah Anda yakin ingin membatalkan proses pipeline?')) return false;
    const res = await fetch('/api/timemark/cancel', { method: 'POST' });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        detail = body.error || detail;
      } catch (_) {}
      throw new Error(detail);
    }
    statusEpochRef.current += 1;
    statusInFlightEpochRef.current = null;
    suppressRunningRef.current = true;
    wasRunningRef.current = false;
    setPipelineState(prev => ({ ...prev, running: false, cancelled: true }));
    if (typeof onProgress === 'function') {
      onProgress('timemark', { running: false, current: 0, total: 0, percentage: 0 });
    }
    return true;
  };

  const handleCancelPipeline = async () => {
    try {
      await cancelPipeline({ ask: true });
    } catch (err) {
      console.error('Cancel error:', err);
    }
  };

  useImperativeHandle(ref, () => ({ cancelTimemark: cancelPipeline }));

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
  const coreTargetDir = coreFolder || folderFor('correction', 'target', currentActiveTarget);

  // Task 10: Explorer internal multi-peran untuk Proses Timemark.
  const explorerMode = isInspection ? 'inspection' : 'maintenance';
  const explorerDual = effectiveFolderMode === 'dual' ? 2 : 1;
  const explorerManual = {
    photos: !isInspection && !follow.foto,
    edited: !isInspection && !follow.edited,
    out: !follow.simpan,
  };
  const explorerRoles = {
    source: groups.source || '',
    target: explorerMode === 'maintenance' && explorerDual === 2 ? (groups.target || '') : '',
    photos: explorerManual.photos ? (groups.foto || '') : '',
    edited: explorerManual.edited ? (groups.edited || '') : '',
    out: explorerManual.out ? (groups.simpan || '') : '',
  };
  const explorerAutoPaths = {
    photos: isInspection ? '' : dirOf('foto'),
    edited: isInspection ? '' : dirOf('edited'),
    out: dirOf('simpan'),
  };
  const pipelineValidation = validateExplorerRoles({
    mode: explorerMode,
    dual: explorerDual,
    roles: explorerRoles,
    manual: explorerManual,
    overwrite: isOverwriteActive,
    autoPaths: explorerAutoPaths,
  });
  const pipelineErrors = pipelineValidation.errors || [];

  const handleExplorerAssign = useCallback((role, path) => {
    const map = { photos: 'foto', edited: 'edited', out: 'simpan' };
    if (map[role]) {
      setDir(map[role], path);
      return { ok: true };
    }
    if (role === 'source' || role === 'target') {
      setDir(role, path);
      return { ok: true };
    }
    return { ok: false, error: 'Peran tidak dikenal.' };
  }, [setDir]);

  const handleExplorerClear = useCallback((role) => {
    const map = { photos: 'foto', edited: 'edited', out: 'simpan' };
    clearGroup(map[role] || role);
  }, [clearGroup]);

  const handleExplorerManual = useCallback((role, next) => {
    const map = { photos: 'foto', edited: 'edited', out: 'simpan' };
    const key = map[role];
    if (!key) return;
    if (next) setFollow((f) => ({ ...f, [key]: false }));
    else clearGroup(key);
  }, [clearGroup]);

  const handleExplorerOverwrite = useCallback((next) => {
    if (isInspection) setInspectionOverwrite(next === true);
    else if (folderMode === 'single') setOverwriteOriginal(next === true);
  }, [isInspection, folderMode]);

  const handleExplorerMode = useCallback((nextMode) => {
    if (pipelineState.running) return;
    setActivityType(nextMode === 'inspection' ? 'pemeriksaan' : 'perawatan');
  }, [pipelineState.running]);

  const handleExplorerDual = useCallback((n) => {
    if (pipelineState.running) return;
    const nextDual = Number(n) === 2;
    setFolderMode(nextDual ? 'dual' : 'single');
    if (nextDual) setOverwriteOriginal(false);
  }, [pipelineState.running]);

  const pipelineActionBar = (
    <div className="tm-action-bar">
      <div className="tm-progress-line">
        <small>
          {pipelineState.running
            ? `Sedang berjalan: ${pipelineState.step_name || 'proses'}${pipelineState.sub_total > 0 ? ` (${pipelineState.sub_current}/${pipelineState.sub_total})` : ''}`
            : 'Siap menjalankan proses'}
        </small>
        <b>{pipelineState.progress}%</b>
      </div>
      <div className="tm-progress-track">
        <div className="tm-progress-fill" style={{ width: `${pipelineState.progress}%`, background: pipelineState.error ? '#dc2626' : 'var(--accent)' }} />
      </div>
      <div className="row">
        {!pipelineState.running && typeof onSubTabChange === 'function' && (
          <>
            <button type="button" className="small bare" onClick={() => onSubTabChange('schedule')}>Lihat jadwal</button>
            <button type="button" className="small bare" onClick={() => onSubTabChange('gallery')}>Periksa posisi tanggal</button>
          </>
        )}
      </div>
      {!pipelineState.running ? (
        <button type="button" id="btn-start" className="primary wide" disabled={pipelineErrors.length > 0} onClick={handleStartPipeline}>
          Mulai {isInspection ? 'Pemeriksaan' : 'Perawatan'} · {displaySelectedSteps.length} tahap
        </button>
      ) : (
        <button type="button" id="btn-cancel" className="wide tm-cancel-btn" onClick={handleCancelPipeline}>
          Batalkan Proses
        </button>
      )}
    </div>
  );

  const pipelineExplorerFooter = (
    <>
      <details className="tm-details" open>
        <summary>Tahapan proses · {displaySelectedSteps.length} dari {displaySteps.length} dipilih</summary>
        <div className="tm-steps">
          {displaySteps.map((s) => {
            const checked = displaySelectedSteps.includes(s.id);
            const status = pipelineState.step_statuses?.[s.key] || 'pending';
            return (
              <label className="tm-step" key={s.id}>
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={pipelineState.running || isInspection}
                  onChange={() => handleToggleStep(s.id)}
                />
                <span className="tm-step-name">
                  {s.short || s.name}
                  <small>{status === 'done' ? 'selesai' : status === 'running' ? 'berjalan' : 'tahap ' + s.id}</small>
                </span>
              </label>
            );
          })}
        </div>
      </details>
      <details className="tm-details">
        <summary>Opsi lanjutan dan pengaturan Timemark</summary>
        <div className="tm-options">
          {displaySelectedSteps.includes('4') && (
            <div className="tm-option-box">
              <strong style={{ display: 'block', marginBottom: 6 }}>Detektor Timemark (Step 4)</strong>
              <div className="tm-detectors">
                {[
                  ['paddle_ocr', 'LaMa AI (Hapus Teks)', 'Inpainting offline'],
                  ['google_vision', 'Google AI Vision', 'Deteksi bounding-box online'],
                  ['timpa_tanggal', 'Timpa Tanggal', 'PaddleOCR + timpa box blur'],
                ].map(([val, label, desc]) => (
                  <button
                    key={val}
                    type="button"
                    aria-pressed={detector === val}
                    disabled={pipelineState.running}
                    onClick={() => setDetector(val)}
                  >
                    <b>{label}</b>
                    <small>{desc}</small>
                  </button>
                ))}
              </div>
            </div>
          )}

          {!isInspection && selectedSteps.includes('4') && (
            <div className="tm-option-box">
              <label>
                <input type="checkbox" disabled={pipelineState.running} checked={skipEdited} onChange={(e) => setSkipEdited(e.target.checked)} />
                <span><b>Lewati Foto yang Sudah Diedit (Step 4)</b><small>Foto yang sudah berhasil diedit dan tanggalnya cocok dilewati.</small></span>
              </label>
            </div>
          )}

          {!isInspection && (
            <div className="tm-option-box">
              <label>
                <input type="checkbox" disabled={pipelineState.running} checked={useCustomSchedule} onChange={(e) => setUseCustomSchedule(e.target.checked)} />
                <span><b>Folder Schedule (schedule.json) — {useCustomSchedule ? 'ON' : 'OFF'}</b><small>Step 3 dilewati; Step 4 &amp; 5 memakai tanggal dan jam dari jadwal.</small></span>
              </label>
              {useCustomSchedule && (
                <div style={{ marginTop: 7, display: 'flex', flexDirection: 'column', gap: 5 }}>
                  <div style={{ display: 'flex', gap: 5 }}>
                    <input
                      type="text"
                      placeholder="Pilih berkas schedule.json yang sudah ada..."
                      value={customSchedulePath}
                      disabled={pipelineState.running}
                      onChange={(e) => handleCustomScheduleChange(e.target.value)}
                      style={{ flex: 1, minWidth: 0 }}
                    />
                    <button type="button" className="small" disabled={pipelineState.running} onClick={handlePickCustomSchedule}>Pilih Schedule…</button>
                  </div>
                  {scheduleInfo && (
                    <small style={{ color: scheduleInfo.ok ? '#22c55e' : '#ef4444' }}>
                      {scheduleInfo.ok
                        ? `✓ Valid: ${scheduleInfo.recordCount} aset dalam ${scheduleInfo.dayCount} hari kerja.`
                        : `⚠ ${scheduleInfo.error || 'Berkas jadwal tidak valid atau tidak terbaca.'}`}
                    </small>
                  )}
                </div>
              )}
            </div>
          )}

          {!isInspection && (
            <>
              <div className="tm-option-box">
                <label>
                  <input type="checkbox" disabled={pipelineState.running} checked={splitMultiAssetRows} onChange={(e) => setSplitMultiAssetRows(e.target.checked)} />
                  <span><b>Bagi Foto &amp; Jam Sesuai Jumlah Baris Aset</b><small>Durasi dibagi rata ke seluruh aset dan foto diduplikasi per baris.</small></span>
                </label>
              </div>
              <div className="tm-option-box">
                <label>
                  <input type="checkbox" disabled={pipelineState.running} checked={includeTime} onChange={(e) => setIncludeTime(e.target.checked)} />
                  <span><b>Sertakan Jam pada Watermark ({includeTime ? 'ON' : 'OFF'})</b><small>Matikan untuk watermark tanggal saja tanpa jam.</small></span>
                </label>
              </div>
            </>
          )}

          {isInspection && (
            <div className="tm-option-box">
              <small>
                Mode Pemeriksaan: satu folder sumber, tanggal dari nama PDF, tanpa jam/personil/No. SC/jadwal.
                Hasil default disimpan di samping sumber dengan akhiran _merged.pdf. Timpa Langsung terpisah, default mati.
              </small>
            </div>
          )}
        </div>
      </details>
    </>
  );

  const pipelineLogFooter = (
    <details className="fx-log-details" open={pipelineState.running || pipelineState.logs.length > 0}>
      <summary>
        Log aktivitas{pipelineState.logs.length > 0 ? ` (${pipelineState.logs.length})` : ''}
      </summary>
      <div className="tm-log-toolbar">
        {pipelineState.logs.length > 0 && (
          <button type="button" className="small" onClick={handleCopyLogs}>
            {copiedLog ? '✓ Tersalin!' : 'Salin Log'}
          </button>
        )}
      </div>
      <div className="tm-log">
        {pipelineState.logs.map((lg, idx) => (
          <div
            key={idx}
            className="tm-log-line"
            style={{
              color: lg.type === 'error' ? '#f87171' : lg.type === 'warn' ? '#fbbf24' : lg.type === 'success' ? '#4ade80' : '#e2e8f0',
            }}
          >
            <span style={{ color: '#64748b', marginRight: 6 }}>[{lg.ts}]</span>
            {lg.msg}
          </div>
        ))}
        {pipelineState.logs.length === 0 && (
          <div style={{ color: '#64748b', fontStyle: 'italic' }}>Log aktivitas akan ditampilkan di sini saat proses dijalankan.</div>
        )}
        <div ref={logEndRef} />
      </div>
    </details>
  );

  const pipelineView = (
    <div style={{ flex: 1, minHeight: 0, minWidth: 0, width: '100%', display: activeSubTab === 'pipeline' ? 'flex' : 'none', flexDirection: 'column', overflow: 'hidden' }}>
      <FolderExplorer
        inline
        open
        active={isActive && activeSubTab === 'pipeline'}
        title="Proses Timemark"
        mode={explorerMode}
        dual={explorerDual}
        onModeChange={handleExplorerMode}
        onDualChange={handleExplorerDual}
        roles={explorerRoles}
        manual={explorerManual}
        autoPaths={explorerAutoPaths}
        overwrite={isOverwriteActive}
        initialPath={explorerRoles.source || explorerRoles.target || explorerRoles.out || ''}
        initialRole="source"
        running={pipelineState.running}
        onAssignRole={handleExplorerAssign}
        onClearRole={handleExplorerClear}
        onSetManual={handleExplorerManual}
        onOverwriteChange={handleExplorerOverwrite}
        actionBar={pipelineActionBar}
        explorerFooter={pipelineExplorerFooter}
        layoutFooter={pipelineLogFooter}
      />
    </div>
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', width: '100%', gap: '1rem', overflow: 'hidden' }}>

      {/* Navigasi sub-tab kini berada di sidebar kiri (14 tujuan Task 9). */}
      {pipelineView}

      {/* Task 11: lokasi Galeri diubah lewat Explorer internal yang disetujui */}
      {galleryExplorerOpen && activeSubTab === 'gallery' && (
        <FolderExplorer
          open
          inline={false}
          active={isActive}
          onClose={() => setGalleryExplorerOpen(false)}
          title="Lokasi Foto Galeri"
          mode={explorerMode}
          dual={explorerDual}
          onModeChange={handleExplorerMode}
          onDualChange={handleExplorerDual}
          roles={explorerRoles}
          manual={explorerManual}
          autoPaths={explorerAutoPaths}
          overwrite={isOverwriteActive}
          initialPath={folderFor('gallery', 'export', currentActiveExport) || explorerRoles.source || explorerRoles.photos || ''}
          initialRole="photos"
          running={pipelineState.running}
          onAssignRole={handleExplorerAssign}
          onClearRole={handleExplorerClear}
          onSetManual={handleExplorerManual}
          onOverwriteChange={handleExplorerOverwrite}
        />
      )}

      {coreExplorerOpen && activeSubTab === 'correction' && (
        <FolderExplorer
          open
          inline={false}
          active={isActive}
          onClose={() => setCoreExplorerOpen(false)}
          title="Folder PDF Core"
          mode="maintenance"
          dual={1}
          showModeToggle={false}
          availableRoleKeys={['source']}
          initialRole="source"
          initialPath={coreTargetDir || explorerRoles.source || ''}
          roles={{ source: coreTargetDir }}
          manual={{}}
          autoPaths={{}}
          overwrite={false}
          showOverwrite={false}
          showExample={false}
          onAssignRole={(role, path) => {
            if (role === 'source') {
              setCoreFolder(path);
              return { ok: true };
            }
            return { ok: false, error: 'Peran tidak dikenal.' };
          }}
          onClearRole={(role) => {
            if (role === 'source') setCoreFolder('');
          }}
        />
      )}

      <div style={{ display: activeSubTab === 'pipeline' ? 'none' : 'flex', flex: 1, minHeight: 0, gap: '1rem', width: '100%', overflow: 'hidden' }}>
        <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0, minHeight: 0, overflow: 'hidden' }}>

      {/* SUB-TAB: JADWAL PEKERJAAN */}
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
          onSubTabChange={setActiveSubTab}
        />
      </div>

      {/* SUB-TAB 2: EDITOR POSISI TANGGAL PER FILE */}
      <div style={{ display: activeSubTab === 'gallery' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <GalleryPanel
          isActive={isActive && activeSubTab === 'gallery'}
          exportDir={folderFor('gallery', 'export', currentActiveExport)}
          editedDir={folderFor('gallery', 'edited', editedPath())}
          targetDir={folderFor('gallery', 'target', currentActiveTarget)}
          onPickFolder={() => setGalleryExplorerOpen(true)}
          schedulePath={useCustomSchedule ? customSchedulePath : ''}
          syncVersion={syncVersion}
        />
      </div>

      {/* SUB-TAB: EDITOR TANGGAL PER FOTO */}
      <div style={{ display: activeSubTab === 'batch-date' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <BatchDateEditorPanel
          isActive={isActive && activeSubTab === 'batch-date'}
          onProgress={onProgress}
          defaultSourceDir={folderFor('batch-date', 'export', currentActiveExport)}
        />
      </div>

      {/* SUB-TAB 3: DATA PEGAWAI */}
      <div style={{ display: activeSubTab === 'employee' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <EmployeeManagerPanel onSubTabChange={setActiveSubTab} />
      </div>

      {/* SUB-TAB 4: EDITOR CORE SERAT OPTIK */}
      <div style={{ display: activeSubTab === 'correction' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <CorrectionPanel
          targetDir={coreTargetDir}
          onPickFolder={() => setCoreExplorerOpen(true)}
        />
      </div>

      {/* SUB-TAB 5: EKSPOR EXCEL */}
      <div style={{ display: activeSubTab === 'export' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <ExcelExportPanel
          isActive={isActive && activeSubTab === 'export'}
          targetDir={folderFor('export', 'target', currentActiveTarget)}
          exportDir={folderFor('export', 'export', currentActiveExport)}
          onSubTabChange={setActiveSubTab}
          onSourceDirChange={(p) => setDir('source', p)}
        />
      </div>

        </div>
      </div>

      {pendingIncomingJob && (
        <div className="t13c-modal-backdrop" role="presentation">
          <div
            className="t13c-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="t13c-incoming-title"
            data-testid="incoming-pdf-review"
          >
            <h2 id="t13c-incoming-title">Tinjau hasil PDF sebelum diterapkan</h2>
            <div className="t13c-field">
              <label htmlFor="t13c-incoming-folder">Folder hasil</label>
              <input
                id="t13c-incoming-folder"
                type="text"
                className="t13c-path-input"
                readOnly
                value={pendingIncomingJob.folder || '(folder tidak diketahui)'}
              />
            </div>
            <div className="t13c-field">
              <span>Lokasi saat ini</span>
              <div className="t13c-hint">{srcPath() || '(belum ada folder sumber)'}</div>
            </div>
            <div>
              <b>Daftar berkas ({pendingIncomingJob.files.length})</b>
              <div className="t13c-file-list">
                {pendingIncomingJob.files.length === 0 ? (
                  <div className="t13c-file-item"><span>Tidak ada rincian berkas dari pekerjaan ini.</span></div>
                ) : (
                  pendingIncomingJob.files.map((f, idx) => (
                    <div className="t13c-file-item" key={`${f.path}-${idx}`}>
                      <span>{f.name}</span>
                      <small>{f.path}</small>
                    </div>
                  ))
                )}
              </div>
            </div>
            <div className="t13c-scope-warning">
              <strong>Perhatian cakupan folder:</strong> Pipeline Timemark memproses seluruh isi folder yang dipilih, bukan hanya berkas yang diunduh atau terdaftar di atas. Subfolder dan PDF lain di folder ini juga akan terbaca. Periksa lokasi sebelum melanjutkan.
            </div>
            {pipelineState.running && (
              <div className="t13c-banner warning" style={{ margin: 0 }} role="alert">
                Proses Timemark sedang berjalan. Lokasi tidak dapat diganti sampai proses selesai atau dibatalkan. Tidak ada perubahan yang diterapkan.
              </div>
            )}
            <div className="t13c-hint">
              Tidak ada folder, pilihan, atau proses yang diganti sebelum Anda menekan "Terapkan lokasi". Membatalkan tidak mengubah apa pun dan tidak memulai proses otomatis.
            </div>
            <div className="t13c-modal-actions">
              <button type="button" className="t13c-btn" onClick={handleIncomingCancel}>
                Batal
              </button>
              <span className="t13c-spacer" />
              <button
                type="button"
                className="t13c-btn primary"
                onClick={handleIncomingConfirm}
                disabled={pipelineState.running || !pendingIncomingJob.folder}
              >
                Terapkan lokasi
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
});

export default TimemarkModule;
