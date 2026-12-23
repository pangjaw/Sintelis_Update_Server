// =============================================================================
// App.jsx — Main React Component for Sintelis Utility Client-Side App
// =============================================================================

import { useState, useRef, useCallback, useEffect } from 'react';
import { detectDoc, buildFilename } from './utils/detector';
import { processSingleFile, computeSha256, renderPage1 } from './utils/pdfProcessor';
import { buildAssetDestination } from './utils/assetFolderMapper';
import { pickDirectory, pickPdfFiles, readPdfPath, readPdfFile, fileFromDownloadedBytes, writeFileToDir, createZipBlob, triggerDownload, saveFileWithDialog } from './utils/fsHandler';
import P3STEDownloader from './components/P3STEDownloader';
import AssetAuditPanel from './components/AssetAuditPanel';
import TimemarkModule from './components/TimemarkModule';
import DateChangerPanel from './components/DateChangerPanel';
import UpdateBanner from './components/UpdateBanner';
import UpdateModal from './components/UpdateModal';
import BentoHeader from './components/BentoHeader';
import { ActivityPanel, SettingsPanel, AboutPanel } from './components/WorkspacePanels';
import { subscribeUpdate } from './utils/updateService';
import * as XLSX from 'xlsx';

const TIMEMARK_PAGE_MAP = {
  pipeline: 'process',
  gallery: 'pos',
  'batch-date': 'photo',
  schedule: 'calendar',
  export: 'sheet',
  employee: 'users',
  correction: 'core',
};

const PAGE_META = {
  download: { title: 'Unduh Checklist P3-STE', sub: 'Otomatisasi pengunduhan checklist PDF bulanan dari portal P3-STE' },
  rename: { title: 'Rename PDF', sub: 'Standardisasi penamaan dokumen otomatis sesuai format BTP JAK & BTP BD' },
  doc: { title: 'Editor Dokumen', sub: 'Ubah tanggal dokumen dan personil / Nomor SC pada berkas PDF' },
  core: { title: 'Editor Core Serat Optik', sub: 'Koreksi nilai core Serat Optik / OTB dan log koreksi' },
  check: { title: 'Cek Kelengkapan Aset', sub: 'Pemeriksaan kelengkapan dokumen checklist pemeliharaan per periode & stasiun' },
  process: { title: 'Proses Timemark', sub: 'Pipeline Timemark, jadwal dinasan, dan penggabungan PDF final A4' },
  pos: { title: 'Editor Posisi Tanggal per File', sub: 'Galeri, perbandingan foto, dan editor posisi tanggal per file' },
  photo: { title: 'Editor Tanggal Per Foto', sub: 'Penggantian tanggal per foto lapangan secara batch' },
  calendar: { title: 'Jadwal Pekerjaan', sub: 'Jadwal pekerjaan dan daftar dinasan tim' },
  sheet: { title: 'Export Data Checklist', sub: 'Ekspor data checklist ke dokumen Excel' },
  users: { title: 'Data Pegawai', sub: 'Profil pegawai, KUPT, dan roster personil lapangan' },
  jobs: { title: 'Aktivitas', sub: 'Progres dan kendali proses yang sedang berjalan' },
  prefs: { title: 'Pengaturan', sub: 'Server pembaruan dan informasi sesi aplikasi' },
  about: { title: 'Tentang & Pembaruan', sub: 'Informasi versi dan status pembaruan aplikasi' },
};

export default function App() {
  const [mainTab, setMainTab] = useState('ocr'); // 'ocr' | 'audit_aset' | 'downloader' | 'timemark' | 'ubah_tanggal' | 'aktivitas' | 'pengaturan' | 'tentang'
  const [timemarkSubTab, setTimemarkSubTab] = useState('pipeline');
  const [showUpdateModal, setShowUpdateModal] = useState(false);
  const [files, setFiles] = useState([]);
  const [processing, setProcessing] = useState(false);
  const [progress, setProgress] = useState({ current: 0, total: 0 });
  const [menuProgress, setMenuProgress] = useState({});
  const [message, setMessage] = useState(null);

  const [jenisKegiatan, setJenisKegiatan] = useState('Perawatan');
  const [instansi, setInstansi] = useState('BTP JAK');
  const [outputMode, setOutputMode] = useState('root');
  const [conflictMode, setConflictMode] = useState('rename');
  const [dirHandle, setDirHandle] = useState(null);
  const [results, setResults] = useState([]);
  const [errors, setErrors] = useState([]);
  const [logs, setLogs] = useState([]);
  const [activeTab, setActiveTab] = useState('hasil');
  const [renameQuery, setRenameQuery] = useState('');
  const [paused, setPaused] = useState(false);
  const [errorFileNames, setErrorFileNames] = useState([]);
  const [failedSaveItems, setFailedSaveItems] = useState([]);
  const [savedBundle, setSavedBundle] = useState(null); // {folder, files:[{name,path}]} hasil rename yang benar-benar tersimpan
  const [incomingDocJob, setIncomingDocJob] = useState(null); // {id, folder, files:[{name,path}]}
  const [incomingPdfJob, setIncomingPdfJob] = useState(null);
  const [pdfPreview, setPdfPreview] = useState({ status: 'idle', key: '', name: '', error: '' });
  const [renameHandoffReview, setRenameHandoffReview] = useState(null); // {target:'doc'|'process', folder, files}
  const [currentVersion, setCurrentVersion] = useState('v1.8.0');
  const [serverVersion, setServerVersion] = useState(null);
  const [updateAvailable, setUpdateAvailable] = useState(false);
  const [activePresetName, setActivePresetName] = useState('');
  const logEndRef = useRef();
  const inputRef = useRef();
  const cancelledRef = useRef(false);
  const pausedRef = useRef(false);
  const resumeRef = useRef(null);
  const processRef = useRef(null); // ref ke handleProcess agar handleRetryErrors tidak stale
  const downloaderRef = useRef(null);
  const timemarkRef = useRef(null);
  const previewCanvasRef = useRef(null);
  const previewSeqRef = useRef(0);
  const pdfJobSeqRef = useRef(0);

  const closePdfPreview = useCallback(() => {
    previewSeqRef.current += 1;
    const canvas = previewCanvasRef.current;
    if (canvas) {
      try { canvas.width = 0; canvas.height = 0; } catch (_) {}
    }
    setPdfPreview(prev => (prev.status === 'idle' && !prev.key && !prev.name ? prev : { status: 'idle', key: '', name: '', error: '' }));
  }, []);

  // Sinkronisasi update status, versi biner aktif, & preset aktif
  useEffect(() => {
    // 1. Ambil versi biner aplikasi yang sedang berjalan secara instan dari backend
    fetch('/api/version')
      .then(r => r.json())
      .then(d => {
        if (d && d.version) {
          const v = d.version.startsWith('v') ? d.version : `v${d.version}`;
          setCurrentVersion(v);
        }
      })
      .catch(() => {});

    // 2. Status update mengikuti layanan bersama (satu cek untuk URL efektif sama).
    const unsubscribeUpdate = subscribeUpdate((state) => {
      const d = state.data;
      if (d) {
        if (d.currentVersion) {
          const v = d.currentVersion.startsWith('v') ? d.currentVersion : `v${d.currentVersion}`;
          setCurrentVersion(v);
        }
        if (d.serverVersion) {
          const sv = d.serverVersion.startsWith('v') ? d.serverVersion : `v${d.serverVersion}`;
          setServerVersion(sv);
        }
        setUpdateAvailable(Boolean(d.updateAvailable));
      } else {
        setUpdateAvailable(false);
        if (state.error || !state.loading) setServerVersion(null);
      }
    });

    fetch('/api/timemark/pegawai')
      .then(r => r.json())
      .then(d => {
        if (d && d.active_preset_name) {
          setActivePresetName(d.active_preset_name);
        }
      })
      .catch(() => {});

    return () => unsubscribeUpdate();
  }, []);

  // Force re-render key — digunakan saat window jadi visible lagi setelah minimize
  // Bug WebView2: React state changes saat window hidden tidak di-paint.
  // Increment key ini memaksa React mount ulang komponen hasil/error.
  const [visibilityKey, setVisibilityKey] = useState(0);

  const formatBd = instansi === 'BTP BD';

  // Visibility listener: force re-render saat window restore dari minimize
  useEffect(() => {
    const handleVisibility = () => {
      if (document.visibilityState === 'visible') {
        // Force re-render dengan increment key
        // Delay sedikit agar compositor WebView2 siap
        setTimeout(() => {
          setVisibilityKey(k => k + 1);
        }, 150);
      }
    };
    document.addEventListener('visibilitychange', handleVisibility);
    return () => document.removeEventListener('visibilitychange', handleVisibility);
  }, []);

  // Auto-scroll log
  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logs]);

  // Tutup pratinjau PDF dengan Escape dan bersihkan saat unmount.
  useEffect(() => {
    const onKeyDown = (ev) => {
      if (ev.key === 'Escape') closePdfPreview();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      previewSeqRef.current += 1;
    };
  }, [closePdfPreview]);

  const addLog = useCallback((type, msg) => {
    setLogs(prev => [...prev, { type, msg, ts: Date.now() }]);
  }, []);

  // Indikator ringkas: hanya update saat angka benar-benar berubah, tanpa polling tambahan.
  const updateMenuProgress = useCallback((id, value) => {
    setMenuProgress(prev => {
      const old = prev[id];
      if (old && old.running === value.running && old.percentage === value.percentage
          && old.current === value.current && old.total === value.total) return prev;
      return { ...prev, [id]: value };
    });
  }, []);

  useEffect(() => {
    updateMenuProgress('ocr', {
      running: processing,
      current: progress.current,
      total: progress.total,
      percentage: progress.total > 0 ? Math.min(100, Math.round(progress.current / progress.total * 100)) : 0,
    });
  }, [processing, progress, updateMenuProgress]);

  const handleFileSelect = useCallback((e) => {
    const selected = Array.from(e.target.files || []);
    closePdfPreview();
    setSavedBundle(null);
    setRenameHandoffReview(null);
    setFiles(prev => {
      const existingNames = new Set(prev.map(f => f.name));
      const newFiles = selected.filter(f => !existingNames.has(f.name));
      return [...prev, ...newFiles];
    });
    setMessage(null); setResults([]); setErrors([]); setLogs([]); setFailedSaveItems([]);
  }, [closePdfPreview]);

  const handlePickFiles = useCallback(async () => {
    const picked = await pickPdfFiles();
    if (!picked) {
      inputRef.current?.click();
      return;
    }
    const nativeFiles = picked.filter(f => f.path && f.name?.toLowerCase().endsWith('.pdf'));
    if (nativeFiles.length !== picked.length) {
      addLog('warn', 'Beberapa file dilewati: hanya PDF dengan path valid didukung.');
    }
    closePdfPreview();
    setSavedBundle(null);
    setRenameHandoffReview(null);
    setFiles(prev => {
      const existingNames = new Set(prev.map(f => f.name));
      return [...prev, ...nativeFiles.filter(f => !existingNames.has(f.name)).map(f => ({
        name: f.name, size: f.size || 0, nativePath: f.path,
        arrayBuffer: async () => (await readPdfPath(f.path)).arrayBuffer(),
      }))];
    });
    setMessage(null); setResults([]); setErrors([]); setLogs([]); setFailedSaveItems([]);
  }, [addLog, closePdfPreview]);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    // Jalur React File: drop WebView2 menyediakan objek File asli (bukan path).
    // Pakai jalur File yang sama dengan browser: byte baru dibaca saat hash/OCR.
    const all = Array.from(e.dataTransfer.files || []);
    const dropped = all.filter(f => f.name.toLowerCase().endsWith('.pdf'));
    if (!dropped.length) {
      // Jangan hapus hasil/log lama bila tidak ada PDF baru.
      if (all.length) addLog('warn', `${all.length} file non-PDF dilewati.`);
      return;
    }
    closePdfPreview();
    setSavedBundle(null);
    setRenameHandoffReview(null);
    setFiles(prev => {
      const names = new Set(prev.map(f => f.name));
      const newFiles = dropped.filter(f => {
        if (names.has(f.name)) return false;
        names.add(f.name); // cegah duplikat dalam satu kali drop
        return true;
      });
      return [...prev, ...newFiles];
    });
    setMessage(null); setResults([]); setErrors([]); setLogs([]); setFailedSaveItems([]);
    if (all.length > dropped.length) addLog('warn', `${all.length - dropped.length} file non-PDF dilewati.`);
  }, [addLog, closePdfPreview]);

  const removeFile = useCallback((name) => {
    closePdfPreview();
    setSavedBundle(null);
    setRenameHandoffReview(null);
    setFiles(prev => prev.filter(f => f.name !== name));
  }, [closePdfPreview]);

  const handlePickDir = useCallback(async () => {
    const handle = await pickDirectory();
    setDirHandle(handle);
    if (handle) addLog('success', `Folder dipilih: ${handle.name}`);
    else addLog('info', 'Mode ZIP (folder tidak dipilih).');
  }, [addLog]);

  const handleCancel = useCallback(() => {
    cancelledRef.current = true;
    // Jika sedang pause, resume dulu agar loop bisa keluar
    pausedRef.current = false;
    if (resumeRef.current) { resumeRef.current(); resumeRef.current = null; }
    setPaused(false);
    addLog('error', 'Proses dibatalkan pengguna.');
  }, [addLog]);

  const handlePause = useCallback(() => {
    pausedRef.current = true;
    setPaused(true);
    addLog('info', 'Proses dijeda. Klik Lanjutkan untuk melanjutkan.');
  }, [addLog]);

  const handleResume = useCallback(() => {
    pausedRef.current = false;
    setPaused(false);
    if (resumeRef.current) { resumeRef.current(); resumeRef.current = null; }
    addLog('info', 'Proses dilanjutkan.');
  }, [addLog]);

  // Kontrol nyata dari halaman Aktivitas — memakai jalur batal milik panel pemilik
  // agar sesi/polling dan respons lama ikut diinvalidasi (tanpa pembatalan lintas menu).
  const handleCancelDownloader = useCallback(async () => {
    if (!downloaderRef.current?.cancel) throw new Error('Panel unduhan belum siap.');
    await downloaderRef.current.cancel();
    addLog('error', 'Unduhan P3-STE dihentikan pengguna.');
  }, [addLog]);

  const handleCancelTimemark = useCallback(async () => {
    if (!timemarkRef.current?.cancelTimemark) throw new Error('Panel Timemark belum siap.');
    const cancelled = await timemarkRef.current.cancelTimemark();
    if (cancelled) addLog('info', 'Proses Timemark dibatalkan pengguna.');
  }, [addLog]);

  const handleNavigate = useCallback((page) => {
    switch (page) {
      case 'download': setMainTab('downloader'); break;
      case 'rename': setMainTab('ocr'); break;
      case 'doc': setMainTab('ubah_tanggal'); break;
      case 'core': setTimemarkSubTab('correction'); setMainTab('timemark'); break;
      case 'check': setMainTab('audit_aset'); break;
      case 'process': setTimemarkSubTab('pipeline'); setMainTab('timemark'); break;
      case 'pos': setTimemarkSubTab('gallery'); setMainTab('timemark'); break;
      case 'photo': setTimemarkSubTab('batch-date'); setMainTab('timemark'); break;
      case 'calendar': setTimemarkSubTab('schedule'); setMainTab('timemark'); break;
      case 'sheet': setTimemarkSubTab('export'); setMainTab('timemark'); break;
      case 'users': setTimemarkSubTab('employee'); setMainTab('timemark'); break;
      case 'jobs': setMainTab('aktivitas'); break;
      case 'prefs': setMainTab('pengaturan'); break;
      case 'about': setMainTab('tentang'); break;
      default: setMainTab('ocr');
    }
  }, []);

  const activePage = mainTab === 'timemark'
    ? (TIMEMARK_PAGE_MAP[timemarkSubTab] || 'process')
    : mainTab === 'ubah_tanggal'
      ? 'doc'
      : mainTab === 'downloader'
        ? 'download'
        : mainTab === 'audit_aset'
          ? 'check'
          : mainTab === 'aktivitas'
            ? 'jobs'
            : mainTab === 'pengaturan'
              ? 'prefs'
              : mainTab === 'tentang'
                ? 'about'
                : 'rename';
  const pageMeta = PAGE_META[activePage] || PAGE_META.rename;

  // handleProcess: opsional terima fileList untuk retry-error-only
  const handleProcess = useCallback(async (fileList) => {
    const isRetry = Array.isArray(fileList);
    const targetFiles = isRetry ? fileList : files;
    if (!targetFiles.length) return;

    closePdfPreview();
    setSavedBundle(null);
    setRenameHandoffReview(null);
    cancelledRef.current = false;
    pausedRef.current = false;
    setPaused(false);
    setErrorFileNames([]);
    setProcessing(true);
    setLogs([]);
    setProgress({ current: 0, total: targetFiles.length });
    setMessage(null);
    // Saat retry: JANGAN reset results — snapshot dulu untuk di-merge nanti
    // Saat proses normal: reset semua
    if (!isRetry) { setResults([]); setErrors([]); setFailedSaveItems([]); }

    const TIMEOUT_MS = 30000; // 30 detik per file
    addLog('info', `Mulai analisis duplikasi & proses ${targetFiles.length} file...`);
    const allResultItems = [];
    const soErAssets = [];
    const soBulananAssets = [];
    const errorList = [];
    const erroredFiles = []; // track File objects yang error untuk retry

    // -------------------------------------------------------------
    // Tahap 1: Pre-OCR Fast Binary Deduplication (Level 1)
    // Lewati file yang memiliki hash SHA-256 byte biner yang 100% identik
    // HANYA jika nama filenya terindikasi duplikat unduhan (akhiran (1), (2), - Copy, _1).
    // Jika nama filenya berbeda secara substantif (misal menargetkan aset berbeda seperti JPL 07 vs JPL BNR),
    // berikan kesempatan untuk diproses; Level 2 (Post-OCR Signature Check) akan menyaring jika ternyata hasilnya duplikat.
    // -------------------------------------------------------------
    const isCopyOrDownloadDuplicate = (nameA, nameB) => {
      const stripExt = (n) => n.replace(/\.[^/.]+$/, '');
      const cleanSuffixes = (n) => stripExt(n)
        .replace(/\s*\(\d+\)$/, '')
        .replace(/\s*-\s*Copy(?:\s*\(\d+\))?$/i, '')
        .replace(/_\d+$/, '')
        .trim()
        .toLowerCase();
      return cleanSuffixes(nameA) === cleanSuffixes(nameB);
    };

    const seenBinaryHashes = new Map(); // hash -> originalFilename
    const seenContentSignatures = new Map(); // contentSig -> originalFilename
    let binaryDupCount = 0;
    let contentDupCount = 0;
    const inputBytes = targetFiles.reduce((total, file) => total + (file.size || 0), 0);
    addLog('info', `[MEM] Input: ${targetFiles.length} PDF, ${(inputBytes / 1024 / 1024).toFixed(1)} MB.`);

    // Satu kali baca per PDF: hash biner dan OCR memakai buffer yang sama,
    // berurutan per file. Buffer dilepas setelah file selesai agar batch besar
    // tidak menumpuk di heap V8.
    for (let idx = 0; idx < targetFiles.length; idx++) {
      if (cancelledRef.current) {
        setProcessing(false);
        setProgress({ current: 0, total: 0 });
        return;
      }
      while (pausedRef.current && !cancelledRef.current) {
        await new Promise(resolve => { resumeRef.current = resolve; });
      }
      if (cancelledRef.current) {
        setProcessing(false);
        setProgress({ current: 0, total: 0 });
        return;
      }

      const file = targetFiles[idx];
      const counter = idx + 1;
      if (idx === 0 || idx === targetFiles.length - 1 || (idx + 1) % 25 === 0) {
        addLog('info', `[MEM] Hash ${idx + 1}/${targetFiles.length}: ${file.name} (${(file.size / 1024 / 1024).toFixed(1)} MB).`);
      }
      try {
        let arrayBuffer = file._arrayBuffer;
        if (!arrayBuffer) {
          const source = await readPdfFile(file);
          arrayBuffer = await source.arrayBuffer();
        }
        const binHash = await computeSha256(arrayBuffer);
        if (seenBinaryHashes.has(binHash)) {
          const original = seenBinaryHashes.get(binHash);
          if (isCopyOrDownloadDuplicate(file.name, original)) {
            binaryDupCount++;
            addLog('warn', `[DUPLIKAT DILEWATI] "${file.name}" dilewati (duplikat unduhan dari "${original}")`);
            setProgress({ current: counter, total: targetFiles.length });
            continue;
          }
        } else {
          seenBinaryHashes.set(binHash, file.name);
        }

        // Pause/batal juga dihormati saat hash selesai sebelum OCR dimulai.
        if (cancelledRef.current) {
          setProcessing(false);
          setProgress({ current: 0, total: 0 });
          return;
        }
        while (pausedRef.current && !cancelledRef.current) {
          await new Promise(resolve => { resumeRef.current = resolve; });
        }
        if (cancelledRef.current) {
          setProcessing(false);
          setProgress({ current: 0, total: 0 });
          return;
        }

        addLog('processing', `[${counter}/${targetFiles.length}] OCR ${file.name}`);
        addLog('info', `[MEM] OCR ${counter}/${targetFiles.length}: ${file.name} (${(file.size / 1024 / 1024).toFixed(1)} MB).`);

        // Pakai buffer yang sama untuk hash dan OCR (sekali baca per PDF).
        const settledRes = await Promise.race([
          processSingleFile(file, (flat, crop, upper) => detectDoc(flat, crop, upper, formatBd), arrayBuffer),
          new Promise((_, reject) =>
            setTimeout(() => reject(new Error(`TIMEOUT: proses file >30 detik`)), TIMEOUT_MS)
          ),
        ]);
        try { delete file._arrayBuffer; } catch (e) {}
        setProgress({ current: counter, total: targetFiles.length });
        const res = settledRes;

        if (res.status === 'skip') { continue; }
        if (res.status === 'error' || res.status === 'exception') {
          errorList.push(`ERROR|${res.filename}|${res.error}`);
          erroredFiles.push(file);
          addLog('error', `[${counter}/${targetFiles.length}] ${res.filename}: ${res.error}`);
          continue;
        }

        const { filename, kode, kategori, assets, tglFull, prefixPeriode, textFlat } = res;
        addLog('info', `[OCR TEXT] ${filename}: "${textFlat ? textFlat.substring(0, 120) : '(KOSONG)'}"`);
        if (assets && assets.length > 0) {
          addLog('info', `[ASSETS] ${filename}: ${assets.map(a => `${a.id || '(TANPA ID)'} (${a.loc || '(TANPA LOKASI)'})`).join(', ')}`);
        }
        if (!assets || !assets.length) {
          errorList.push(`ERROR|${filename}|Jenis dokumen tidak terdeteksi.`);
          erroredFiles.push(file);
          addLog('error', `[${counter}/${targetFiles.length}] ${filename}: tidak terdeteksi`);
          continue;
        }

        // --- Level 2 Content Signature Check ---
        // Jika tanggal, kategori, daftar aset, dan teks checklist alfanumerik sama persis
        const normText = (textFlat || '').toLowerCase().replace(/[^a-z0-9]/g, '');
        if (normText.length >= 30) {
          const assetFingerprint = assets.map(a => `${a.id || ''}_${a.loc || ''}`).sort().join(';');
          const contentSig = `${tglFull}|${kategori}|${assetFingerprint}|${normText}`;
          if (seenContentSignatures.has(contentSig)) {
            const originalFile = seenContentSignatures.get(contentSig);
            contentDupCount++;
            addLog('warn', `[DUPLIKAT DILEWATI] "${filename}" dilewati (isi checklist identik dengan "${originalFile}")`);
            continue;
          }
          seenContentSignatures.set(contentSig, filename);
        }

        addLog('success', `[${counter}/${targetFiles.length}] ${filename} → ${kategori} (${assets.length} aset)`);

        for (const asset of assets) {
          const aid = asset.id || '';
          const loc = asset.loc || '';
          let identitas = aid ? `${kategori} ${aid} ${loc}` : `${kategori} ${loc}`;
          identitas = identitas.replace(/\s+/g, ' ').trim();

          if (asset.firstOtb !== undefined && asset.erType !== undefined) {
            soErAssets.push({ fileObj: file, fname: filename, firstOtb: asset.firstOtb, erType: asset.erType, loc, kode, kategori, tglFull, prefixPeriode, jenisKegiatan, formatBd, otbMin: asset.otbMin ?? asset.firstOtb, otbMax: asset.otbMax ?? asset.firstOtb, hasOtbNumbers: asset.hasOtbNumbers });
          } else if (asset.isBulanan) {
            soBulananAssets.push({ fileObj: file, fname: filename, seqNum: asset.seqNum ?? 1, loc, kode, kategori, tglFull, prefixPeriode, jenisKegiatan, formatBd });
          } else {
            allResultItems.push({ fileObj: file, identitas, kode, kategori, jenisKegiatan, tglFull, prefixPeriode, formatBd });
          }
        }
      } catch (e) {
        const errMsg = e?.message || 'Unknown error';
        errorList.push(`ERROR|${file.name}|${errMsg}`);
        erroredFiles.push(file);
        addLog('error', `[${counter}/${targetFiles.length}] ${file.name}: ${errMsg}`);
        setProgress({ current: counter, total: targetFiles.length });
        try { delete file._arrayBuffer; } catch (err) {}
      }
    }

    // Bersihkan buffer cache file
    for (const f of targetFiles) {
      try { delete f._arrayBuffer; } catch (e) {}
    }

    if (cancelledRef.current) {
      setProcessing(false);
      setProgress({ current: 0, total: 0 });
      return;
    }

    // Simpan daftar file error untuk fitur retry
    setErrorFileNames(erroredFiles);

    // SO ER grouping
    const erGroups = {};
    for (const item of soErAssets) {
      const key = `${item.erType}|${item.loc}`;
      if (!erGroups[key]) erGroups[key] = [];
      erGroups[key].push(item);
    }
    for (const items of Object.values(erGroups)) {
      items.sort((a, b) => a.firstOtb - b.firstOtb);
      for (const item of items) {
        let identitas;
        if (item.hasOtbNumbers) {
          const rangeStr = item.otbMin !== item.otbMax ? `${item.otbMin}-${item.otbMax}` : String(item.otbMin);
          identitas = `${item.kategori} OTB ${rangeStr} ${item.erType} ${item.loc}`.replace(/\s+/g, ' ').trim();
        } else {
          identitas = `${item.kategori} OTB ${item.erType} ${item.loc}`.replace(/\s+/g, ' ').trim();
        }
        allResultItems.push({ fileObj: item.fileObj, identitas, kode: item.kode, kategori: item.kategori, jenisKegiatan: item.jenisKegiatan, tglFull: item.tglFull, prefixPeriode: item.prefixPeriode, formatBd: item.formatBd });
      }
    }

    // SO Bulanan grouping
    const bulananGroups = {};
    for (const item of soBulananAssets) {
      if (!bulananGroups[item.loc]) bulananGroups[item.loc] = [];
      bulananGroups[item.loc].push(item);
    }
    for (const items of Object.values(bulananGroups)) {
      items.sort((a, b) => a.seqNum - b.seqNum);
      items.forEach((item, idx) => {
        const suffix = idx > 0 ? ` (${idx + 1})` : '';
        const identitas = `${item.kategori} ${item.loc}${suffix}`.replace(/\s+/g, ' ').trim();
         allResultItems.push({ fileObj: item.fileObj, identitas, kode: item.kode, kategori: item.kategori, jenisKegiatan: item.jenisKegiatan, tglFull: item.tglFull, prefixPeriode: item.prefixPeriode, formatBd: item.formatBd });
      });
    }

    // Build filenames + dedup
    // Build filenames + penanganan duplikat otomatis dengan (2), (3), dst.
    const uniqueNames = new Set();
    const finalNames = [];
    for (const item of allResultItems) {
       let newName = buildFilename(item.prefixPeriode, item.kode, item.jenisKegiatan, item.identitas, item.tglFull, item.formatBd);
       newName = newName.replace(/[<>:"\\/\\|?*]/g, '_');
       const mapped = outputMode === 'asset' ? buildAssetDestination({ kategori: item.kategori || item.kode, asset: { id: item.identitas, loc: '' }, filename: newName }) : null;
       let relativePath = mapped?.ok ? mapped.relativePath : newName;
       
       let finalName = newName;
      if (uniqueNames.has(finalName)) {
        let counter = 2;
        const baseName = newName.replace(/\.pdf$/i, '');
        while (uniqueNames.has(`${baseName} (${counter}).pdf`)) {
          counter++;
        }
        finalName = `${baseName} (${counter}).pdf`;
        addLog('info', `Dokumen sejenis dengan isi berbeda terdeteksi, diberi penomoran: ${finalName}`);
      }
       uniqueNames.add(finalName);
       if (outputMode === 'asset' && !mapped?.ok) addLog('warn', `${newName}: mapping folder aset gagal, disimpan di root.`);
        finalNames.push({ fileObj: item.fileObj, name: finalName, relativePath: outputMode === 'asset' && mapped?.ok ? relativePath : finalName });
    }

    setProgress({ current: targetFiles.length, total: targetFiles.length });

    const totalSkippedDups = binaryDupCount + contentDupCount;
    const dupSummary = totalSkippedDups > 0 ? `, ${totalSkippedDups} duplikat dieliminasi otomatis` : '';

    if (isRetry) {
      // Merge hasil retry dengan hasil lama — dedup by name
      setResults(prev => {
        const existingNames = new Set(prev.map(r => r.name));
        const newUnique = finalNames.filter(r => !existingNames.has(r.name));
        return [...prev, ...newUnique];
      });
      // Ganti errors lama dengan errors dari retry (file yg masih gagal)
      setErrors(errorList);
      if (erroredFiles.length > 0) {
        addLog('info', `Retry selesai: ${finalNames.length} berhasil, ${erroredFiles.length} masih error${dupSummary}.`);
      } else {
        addLog('info', `Retry selesai: semua file berhasil diproses${dupSummary}.`);
      }
    } else {
      setResults(finalNames);
      setErrors(errorList);
      if (erroredFiles.length > 0) {
        addLog('info', `Selesai: ${finalNames.length} berhasil, ${erroredFiles.length} error${dupSummary}.`);
      } else {
        const dupNote = totalSkippedDups > 0 ? ` (${totalSkippedDups} duplikat dieliminasi otomatis)` : '';
        addLog('info', `Selesai deteksi: ${finalNames.length} file siap disimpan${dupNote}.`);
      }
    }

    setProcessing(false);
    setPaused(false);
    pausedRef.current = false;
  }, [files, jenisKegiatan, instansi, outputMode, addLog, closePdfPreview]);

  // Simpan versi terbaru handleProcess ke ref setiap render
  // Ini menghindari stale closure di handleRetryErrors
  useEffect(() => { processRef.current = handleProcess; });

  // Retry hanya file yang error — pakai processRef agar tidak stale
  const handleRetryErrors = useCallback(() => {
    if (!errorFileNames.length) return;
    addLog('info', `Retry ${errorFileNames.length} file error...`);
    processRef.current(errorFileNames);
  }, [errorFileNames, addLog]);

  const handleCopyLogs = useCallback(() => {
    if (!logs.length) return;
    const text = logs.map(l => {
      const time = new Date(l.ts).toLocaleTimeString();
      return `[${time}] [${l.type.toUpperCase()}] ${l.msg}`;
    }).join('\n');
    navigator.clipboard.writeText(text);
    setMessage({ type: 'success', text: 'Log berhasil disalin ke clipboard.' });
  }, [logs]);

  const handleExportLogs = useCallback(async () => {
    if (!logs.length) return;
    try {
      const text = logs.map(l => {
        const time = new Date(l.ts).toLocaleTimeString();
        return `[${time}] [${l.type.toUpperCase()}] ${l.msg}`;
      }).join('\n');
      const filename = `SintelisUtility_Log_${new Date().toISOString().slice(0, 10)}.txt`;
      const b64 = btoa(unescape(encodeURIComponent(text)));
      const res = await saveFileWithDialog(filename, b64);
      if (res && res.ok) {
        addLog('success', `Log diekspor ke: ${res.path}`);
        setMessage({ type: 'success', text: `Log berhasil disimpan ke: ${res.path}` });
      } else if (res && res.cancelled) {
        addLog('info', 'Penyimpanan log dibatalkan.');
      } else {
        const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
        triggerDownload(blob, filename);
        addLog('success', 'Log diekspor.');
      }
    } catch (err) {
      addLog('error', `Gagal ekspor log: ${err.message}`);
    }
  }, [logs, addLog]);

  const handleSave = useCallback(async (customItems = null) => {
    const isRetrySave = Array.isArray(customItems) && customItems.length > 0;
    const targetItems = isRetrySave ? customItems : results;
    if (!targetItems.length || processing) return;
    setProcessing(true);
    setProgress({ current: 0, total: targetItems.length });
    if (dirHandle) {
      let savedCount = 0;
      let skippedCount = 0;
      let failCount = 0;
      const currentFailed = [];
      const SAVE_CONCURRENCY = 4;
      const desktopFolder = dirHandle.isDesktop && typeof dirHandle.path === 'string' && dirHandle.path
        ? dirHandle.path.replace(/[\\/]+$/, '')
        : '';
      const savedEntries = new Array(targetItems.length).fill(null);
      for (let i = 0; i < targetItems.length; i += SAVE_CONCURRENCY) {
        const chunk = targetItems.slice(i, i + SAVE_CONCURRENCY);
        await Promise.all(chunk.map(async (f, offset) => {
          try {
            const fileData = await (await readPdfFile(f.fileObj)).arrayBuffer();
            const writeResult = await writeFileToDir(dirHandle, f.name, fileData, f.relativePath || f.name, conflictMode);
            const writeStatus = writeResult && typeof writeResult.status === 'string' ? writeResult.status : '';
            const written = !writeResult || (
              writeResult.ok !== false && writeStatus !== 'skipped' && writeStatus !== 'busy'
            );
            if (!written) {
              if (writeStatus === 'skipped') {
                skippedCount++;
                addLog('warn', `Dilewati "${f.name}": berkas tujuan sudah ada (mode Lewati).`);
              } else {
                failCount++;
                currentFailed.push(f);
                addLog('error', `Gagal simpan "${f.name}": ${(writeResult && writeResult.reason) || 'Berkas sedang ditulis pekerjaan lain.'}`);
              }
              return;
            }
            savedCount++;
            if (desktopFolder) {
              const backendPath = writeResult && typeof writeResult.path === 'string' && writeResult.path
                ? writeResult.path
                : '';
              const relative = String(f.relativePath || f.name).replace(/\//g, '\\').replace(/^\\+/, '');
              const savedPath = backendPath || `${desktopFolder}\\${relative}`;
              const pathName = savedPath.split(/[\\/]/).filter(Boolean).pop() || '';
              const actualName = backendPath && pathName ? pathName : f.name;
              savedEntries[i + offset] = { name: actualName, path: savedPath };
            }
          } catch (err) {
            failCount++;
            currentFailed.push(f);
            addLog('error', `Gagal simpan "${f.name}": ${err.message}`);
          }
        }));
        setProgress({ current: savedCount + skippedCount + failCount, total: targetItems.length });
      }
      setFailedSaveItems(currentFailed);
      const knownFiles = savedEntries.filter(Boolean);
      setSavedBundle(prev => {
        if (!desktopFolder || knownFiles.length === 0) {
          return isRetrySave ? prev : null;
        }
        if (!isRetrySave || !prev || prev.folder !== desktopFolder) {
          return { folder: desktopFolder, files: knownFiles };
        }
        const merged = new Map(prev.files.map(item => [item.path, item]));
        knownFiles.forEach(item => merged.set(item.path, item));
        return { folder: desktopFolder, files: Array.from(merged.values()) };
      });
      if (failCount === 0 && skippedCount === 0) {
        addLog('success', `${savedCount} file tersimpan ke "${dirHandle.name}"`);
        setMessage({ type: 'success', text: `${savedCount} file tersimpan ke "${dirHandle.name}"` });
        // Bebaskan data biner file dari memori UI setelah tersimpan di disk
        setFiles(prev => prev.map(f => { try { delete f._arrayBuffer; } catch (e) {} return f; }));
      } else if (failCount === 0) {
        addLog('warning', `Selesai: ${savedCount} tersimpan, ${skippedCount} dilewati.`);
        setMessage({ type: 'warning', text: `Selesai: ${savedCount} tersimpan, ${skippedCount} dilewati (lihat log).` });
        setFiles(prev => prev.map(f => { try { delete f._arrayBuffer; } catch (e) {} return f; }));
      } else {
        const skippedNote = skippedCount > 0 ? `${skippedCount} dilewati, ` : '';
        addLog('warning', `${savedCount} file berhasil disimpan, ${skippedNote}${failCount} gagal.`);
        setMessage({ type: 'warning', text: `${savedCount} file berhasil disimpan, ${skippedNote}${failCount} gagal (lihat log). Klik tombol "Simpan Ulang Gagal" untuk mencoba lagi.` });
      }
    } else {
      setSavedBundle(null);
      try {
        const zipBytes = targetItems.reduce((total, item) => total + (item.fileObj?.size || 0), 0);
        if (zipBytes > 100 * 1024 * 1024) {
          throw new Error(`Batch ZIP terlalu besar (${(zipBytes / 1024 / 1024).toFixed(1)} MB). Pilih folder output agar file disimpan satu per satu.`);
        }
        const zipItems = await Promise.all(targetItems.map(async item => ({
          name: item.name,
          data: await (await readPdfFile(item.fileObj)).arrayBuffer(),
        })));
        const blob = await createZipBlob(zipItems);
        const reader = new FileReader();
        reader.onloadend = async () => {
          const b64data = reader.result.split(',')[1];
          const res = await saveFileWithDialog('Hasil_Rename.zip', b64data);
          if (res && res.ok) {
            setFailedSaveItems([]);
            addLog('success', `ZIP tersimpan: ${res.path}`);
            setMessage({ type: 'success', text: `ZIP berhasil disimpan ke: ${res.path}` });
          } else if (res && res.cancelled) {
            addLog('info', 'Penyimpanan ZIP dibatalkan.');
          } else {
            triggerDownload(blob, 'Hasil_Rename.zip');
            setFailedSaveItems([]);
            addLog('success', `ZIP diunduh (${targetItems.length} file)`);
            setMessage({ type: 'success', text: `${targetItems.length} file dalam ZIP diunduh.` });
          }
        };
        reader.readAsDataURL(blob);
      } catch (zipErr) {
        addLog('error', `Gagal membuat ZIP: ${zipErr.message}`);
      }
    }
    setProcessing(false);
  }, [results, dirHandle, addLog, processing, conflictMode]);

  const handleRetrySaveFailed = useCallback(() => {
    if (!failedSaveItems.length || processing) return;
    addLog('info', `Mencoba menyimpan ulang ${failedSaveItems.length} file yang gagal...`);
    handleSave(failedSaveItems);
  }, [failedSaveItems, processing, handleSave, addLog]);

  const handleExportExcel = useCallback(async () => {
    if (!results.length) return;
    try {
      const wsData = [['No', 'Nama File Baru']];
      results.forEach((r, i) => wsData.push([i + 1, r.name]));
      const ws = XLSX.utils.aoa_to_sheet(wsData);
      const wb = XLSX.utils.book_new();
      XLSX.utils.book_append_sheet(wb, ws, 'Hasil Rename');
      const filename = `Hasil_Rename_${new Date().toISOString().slice(0, 10)}.xlsx`;
      
      const b64 = XLSX.write(wb, { bookType: 'xlsx', type: 'base64' });
      const res = await saveFileWithDialog(filename, b64);
      if (res && res.ok) {
        addLog('success', `Excel tersimpan: ${res.path}`);
        setMessage({ type: 'success', text: `Excel berhasil disimpan ke: ${res.path}` });
      } else if (res && res.cancelled) {
        addLog('info', 'Penyimpanan Excel dibatalkan.');
      } else {
        XLSX.writeFile(wb, filename);
        addLog('success', `Excel diekspor (${results.length} file)`);
        setMessage({ type: 'success', text: 'Excel berhasil diekspor.' });
      }
    } catch (err) {
      addLog('error', `Gagal ekspor Excel: ${err.message}`);
      setMessage({ type: 'error', text: `Gagal ekspor Excel: ${err.message}` });
    }
  }, [results, addLog]);

  const handleHandoffFromDownloader = useCallback(async (downloadedFiles, folderPath) => {
    const fileTargets = Array.isArray(downloadedFiles)
      ? downloadedFiles.filter(df => df && typeof df.name === 'string' && typeof df.path === 'string' && /\.pdf$/i.test(df.name.trim()))
      : [];

    // Hanya hasil unduhan selesai yang dikirim eksplisit; jangan pernah memindai
    // seluruh folder atau mengganti pilihan/target/pekerjaan yang sudah ada.
    if (!fileTargets.length) {
      setMessage({
        type: 'info',
        text: 'Tidak ada hasil unduhan selesai yang kompatibel untuk dialihkan ke Rename PDF.'
      });
      addLog('warn', 'Handoff diabaikan: daftar berkas selesai kosong atau bukan PDF.');
      return;
    }

    setMainTab('ocr');
    closePdfPreview();
    setSavedBundle(null);
    setRenameHandoffReview(null);
    setMessage({
      type: 'info',
      text: `Memuat file PDF dari folder unduhan: ${folderPath}...`
    });
    addLog('info', `Diterima sinyal alih dokumen dari Unduh Checklist P3-STE. Folder: ${folderPath || '(tidak diketahui)'}`);

    // Jangan timpa folder tujuan Rename yang sudah dipilih, terutama bila antrean
    // masih berisi pekerjaan lain.
    if (folderPath && !dirHandle && files.length === 0) {
      const folderName = folderPath.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || folderPath;
      setDirHandle({ name: folderName, isDesktop: true, path: folderPath });
    }

    try {
      addLog('info', `Mengambil data ${fileTargets.length} file PDF ke Rename PDF...`);
      const loadedFiles = [];
      for (const df of fileTargets) {
        try {
          const res = await fetch(`/api/get-file?path=${encodeURIComponent(df.path)}`);
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const blob = await res.blob();
          loadedFiles.push(fileFromDownloadedBytes(df.name, blob));
        } catch (fErr) {
          addLog('warn', `Gagal memuat ${df.name}: ${fErr.message}`);
        }
      }

      if (loadedFiles.length > 0) {
        const knownNames = new Set(files.map(f => f.name));
        const added = [];
        let duplicateCount = 0;
        for (const f of loadedFiles) {
          if (knownNames.has(f.name)) {
            duplicateCount += 1;
            continue;
          }
          knownNames.add(f.name);
          added.push(f);
        }
        if (added.length > 0) {
          setFiles(prev => {
            const existingNames = new Set(prev.map(f => f.name));
            return [...prev, ...added.filter(f => !existingNames.has(f.name))];
          });
        }
        const duplicateNote = duplicateCount > 0 ? ` ${duplicateCount} nama duplikat dilewati.` : '';
        setMessage(added.length > 0
          ? {
              type: 'success',
              text: `Berhasil memuat ${added.length} file PDF dari Unduh Checklist P3-STE.${duplicateNote} Klik tombol "Proses File" untuk memulai rename.`
            }
          : {
              type: 'info',
              text: `Tidak ada berkas baru: ${duplicateCount} nama duplikat sudah ada di antrean Rename.`
            });
        addLog(added.length > 0 ? 'success' : 'warn',
          `✓ ${added.length} file PDF ditambahkan ke Rename PDF${duplicateNote ? `;${duplicateNote.trim()}` : ''}!`);
      } else {
        setMessage({
          type: 'error',
          text: `Gagal membaca isi file PDF dari folder: ${folderPath}`
        });
      }
    } catch (err) {
      addLog('error', `Gagal menghubungkan file dari Unduh Checklist P3-STE: ${err.message}`);
      setMessage({
        type: 'error',
        text: `Error alih file: ${err.message}`
      });
    }
  }, [addLog, files, dirHandle, closePdfPreview]);

  const normalizePdfJobFiles = useCallback((list) => {
    if (!Array.isArray(list)) return [];
    const seen = new Set();
    const out = [];
    for (const item of list) {
      if (!item) continue;
      const rawName = typeof item === 'string' ? item : item.name;
      const rawPath = typeof item === 'string' ? '' : item.path;
      const name = typeof rawName === 'string' ? rawName.trim() : '';
      const path = typeof rawPath === 'string' ? rawPath.trim() : '';
      if (!name || !path || !/\.pdf$/i.test(name)) continue;
      const key = `${name}|${path}`.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push({ name, path });
    }
    return out;
  }, []);

  const makeIncomingPdfJob = useCallback((files, folder) => {
    const validFiles = normalizePdfJobFiles(files);
    if (!validFiles.length) return null;
    pdfJobSeqRef.current += 1;
    const unique = `pdfjob-${Date.now().toString(36)}-${pdfJobSeqRef.current}`;
    let sourceFolder = typeof folder === 'string' ? folder.replace(/[\\/]+$/, '') : '';
    if (!sourceFolder) {
      const firstPath = validFiles[0].path.replace(/[\\/]+$/, '');
      const cut = Math.max(firstPath.lastIndexOf('\\'), firstPath.lastIndexOf('/'));
      sourceFolder = cut > 0 ? firstPath.slice(0, cut) : '';
    }
    return { id: unique, folder: sourceFolder, files: validFiles };
  }, [normalizePdfJobFiles]);

  const handleHandoffFromDownloaderToDoc = useCallback((downloadedFiles, folderPath) => {
    const job = makeIncomingPdfJob(downloadedFiles, folderPath);
    if (!job) {
      setMessage({ type: 'info', text: 'Tidak ada hasil unduhan selesai yang kompatibel untuk dialihkan ke Editor Dokumen.' });
      addLog('warn', 'Handoff ke Editor Dokumen diabaikan: daftar PDF selesai kosong atau path tidak diketahui.');
      return;
    }
    if (incomingDocJob && incomingDocJob.id !== job.id) {
      addLog('warn', 'Handoff Editor Dokumen ditahan: tinjauan handoff sebelumnya belum diselesaikan atau diabaikan.');
      setMessage({ type: 'warning', text: 'Tinjauan handoff Editor Dokumen sebelumnya masih menunggu. Selesaikan atau abaikan dulu.' });
      return;
    }
    setIncomingDocJob(job);
    setMainTab('ubah_tanggal');
    addLog('info', `Handoff ${job.files.length} PDF selesai ke Editor Dokumen dari ${job.folder || '(folder sumber)'}. Menunggu tinjauan pengguna.`);
  }, [makeIncomingPdfJob, addLog, incomingDocJob]);

  const handleHandoffFromDownloaderToTimemark = useCallback((downloadedFiles, folderPath) => {
    const job = makeIncomingPdfJob(downloadedFiles, folderPath);
    if (!job) {
      setMessage({ type: 'info', text: 'Tidak ada hasil unduhan selesai yang kompatibel untuk dialihkan ke Proses Timemark.' });
      addLog('warn', 'Handoff ke Proses Timemark diabaikan: daftar PDF selesai kosong atau path tidak diketahui.');
      return;
    }
    if (incomingPdfJob && incomingPdfJob.id !== job.id) {
      addLog('warn', 'Handoff Proses Timemark ditahan: tinjauan handoff sebelumnya belum diselesaikan atau diabaikan.');
      setMessage({ type: 'warning', text: 'Tinjauan handoff Proses Timemark sebelumnya masih menunggu. Selesaikan atau abaikan dulu.' });
      return;
    }
    setIncomingPdfJob(job);
    setTimemarkSubTab('pipeline');
    setMainTab('timemark');
    addLog('info', `Handoff ${job.files.length} PDF selesai ke Proses Timemark dari ${job.folder || '(folder sumber)'}. Menunggu tinjauan pengguna.`);
  }, [makeIncomingPdfJob, addLog, incomingPdfJob]);

  const handleHandoffSavedToDoc = useCallback(() => {
    const bundle = savedBundle;
    const job = bundle ? makeIncomingPdfJob(bundle.files, bundle.folder) : null;
    if (!job) {
      setMessage({ type: 'info', text: 'Belum ada hasil Rename yang tersimpan di disk untuk dialihkan ke Editor Dokumen.' });
      addLog('warn', 'Handoff Rename ke Editor Dokumen diabaikan: belum ada berkas selesai tersimpan dengan path yang diketahui.');
      return;
    }
    if (incomingDocJob && incomingDocJob.id !== job.id) {
      addLog('warn', 'Handoff Editor Dokumen ditahan: tinjauan handoff sebelumnya belum diselesaikan atau diabaikan.');
      setMessage({ type: 'warning', text: 'Tinjauan handoff Editor Dokumen sebelumnya masih menunggu. Selesaikan atau abaikan dulu.' });
      return;
    }
    setIncomingDocJob(job);
    setMainTab('ubah_tanggal');
    addLog('info', `Handoff ${job.files.length} PDF tersimpan ke Editor Dokumen dari ${job.folder}. Menunggu tinjauan pengguna.`);
  }, [savedBundle, makeIncomingPdfJob, addLog, incomingDocJob]);

  const handleHandoffSavedToTimemark = useCallback(() => {
    const bundle = savedBundle;
    const job = bundle ? makeIncomingPdfJob(bundle.files, bundle.folder) : null;
    if (!job) {
      setMessage({ type: 'info', text: 'Belum ada hasil Rename yang tersimpan di disk untuk dialihkan ke Proses Timemark.' });
      addLog('warn', 'Handoff Rename ke Proses Timemark diabaikan: belum ada berkas selesai tersimpan dengan path yang diketahui.');
      return;
    }
    if (incomingPdfJob && incomingPdfJob.id !== job.id) {
      addLog('warn', 'Handoff Proses Timemark ditahan: tinjauan handoff sebelumnya belum diselesaikan atau diabaikan.');
      setMessage({ type: 'warning', text: 'Tinjauan handoff Proses Timemark sebelumnya masih menunggu. Selesaikan atau abaikan dulu.' });
      return;
    }
    setIncomingPdfJob(job);
    setTimemarkSubTab('pipeline');
    setMainTab('timemark');
    addLog('info', `Handoff ${job.files.length} PDF tersimpan ke Proses Timemark dari ${job.folder}. Menunggu tinjauan pengguna.`);
  }, [savedBundle, makeIncomingPdfJob, addLog, incomingPdfJob]);

  const openSavedHandoffReview = useCallback((target) => {
    const bundle = savedBundle;
    if (!bundle || !Array.isArray(bundle.files) || bundle.files.length === 0) {
      setMessage({ type: 'info', text: 'Belum ada hasil Rename yang tersimpan di disk untuk dialihkan.' });
      addLog('warn', 'Handoff Rename diabaikan: belum ada berkas selesai tersimpan dengan path yang diketahui.');
      return;
    }
    const files = normalizePdfJobFiles(bundle.files);
    if (!files.length) {
      setMessage({ type: 'info', text: 'Daftar hasil Rename tersimpan tidak memuat path PDF yang valid.' });
      return;
    }
    setRenameHandoffReview({ target, folder: bundle.folder, files });
  }, [savedBundle, normalizePdfJobFiles, addLog]);

  const confirmSavedHandoff = useCallback(() => {
    const review = renameHandoffReview;
    if (!review) return;
    setRenameHandoffReview(null);
    if (review.target === 'doc') handleHandoffSavedToDoc();
    else if (review.target === 'process') handleHandoffSavedToTimemark();
  }, [renameHandoffReview, handleHandoffSavedToDoc, handleHandoffSavedToTimemark]);

  const handleIncomingDocJobHandled = useCallback((id) => {
    setIncomingDocJob(prev => (!prev || !id || prev.id === id ? null : prev));
  }, []);

  const handleIncomingPdfJobHandled = useCallback((id) => {
    setIncomingPdfJob(prev => (!prev || !id || prev.id === id ? null : prev));
  }, []);

  const renderPdfPreview = useCallback(async (row) => {
    const source = row?.source;
    if (!source) return;
    const seq = ++previewSeqRef.current;
    const canvas = previewCanvasRef.current;
    if (canvas) {
      try { canvas.width = 0; canvas.height = 0; } catch (_) {}
    }
    setPdfPreview({ status: 'loading', key: row.key, name: row.original, error: '' });
    try {
      const blob = await readPdfFile(source);
      if (seq !== previewSeqRef.current) return;
      const buffer = await blob.arrayBuffer();
      if (seq !== previewSeqRef.current) return;
      const offscreen = await renderPage1(buffer, 180);
      if (seq !== previewSeqRef.current) {
        try { offscreen.width = 0; offscreen.height = 0; } catch (_) {}
        return;
      }
      const target = previewCanvasRef.current;
      if (!target) return;
      target.width = offscreen.width;
      target.height = offscreen.height;
      const ctx = target.getContext('2d');
      if (ctx) {
        ctx.clearRect(0, 0, target.width, target.height);
        ctx.drawImage(offscreen, 0, 0);
      }
      try { offscreen.width = 0; offscreen.height = 0; } catch (_) {}
      if (seq !== previewSeqRef.current) return;
      setPdfPreview(prev => (seq === previewSeqRef.current && prev.key === row.key
        ? { status: 'ready', key: row.key, name: row.original, error: '' }
        : prev));
    } catch (err) {
      if (seq !== previewSeqRef.current) return;
      setPdfPreview({ status: 'error', key: row.key, name: row.original, error: err?.message || 'Gagal merender halaman pertama PDF.' });
    }
  }, []);

  const renameRows = (() => {
    const baseRows = results.length > 0
      ? results.map((r, i) => ({
          key: `res-${i}`,
          original: r.fileObj?.name || '—',
          preview: r.name || '—',
          status: 'Siap',
          tone: 'ok',
          canRemove: false,
          source: r.fileObj || null,
        }))
      : files.map((f, i) => {
          const isErr = errors.some(e => (e.split('|')[1] || '') === f.name);
          return {
            key: `file-${i}`,
            original: f.name,
            preview: '—',
            status: processing ? 'Diproses' : isErr ? 'Perlu dicek' : 'Menunggu',
            tone: processing ? 'warn' : isErr ? 'bad' : 'note',
            canRemove: true,
            source: f,
          };
        });
    const q = renameQuery.trim().toLowerCase();
    return q
      ? baseRows.filter(r => `${r.original} ${r.preview} ${r.status}`.toLowerCase().includes(q))
      : baseRows;
  })();

  const runningIds = ['ocr', 'downloader', 'timemark', 'timemark_batch'].filter((id) =>
    id === 'ocr' ? (Boolean(menuProgress.ocr?.running) || processing) : Boolean(menuProgress[id]?.running)
  );
  const lastLog = logs.length > 0 ? logs[logs.length - 1] : null;
  const statusNotice = message?.text
    || (lastLog && lastLog.msg)
    || (runningIds.length > 0 ? `${runningIds.length} proses berjalan` : 'Siap');

  return (
    <div className="app-layout-wrapper">
      <BentoHeader
        activePage={activePage}
        onNavigate={handleNavigate}
        menuProgress={menuProgress}
      />

      {/* ── Main Workspace ── */}
      <main className="app-main-workspace">
        <header className="app-topbar">
          <div className="app-topbar-title">
            <h1>{pageMeta.title}</h1>
            <p>{pageMeta.sub}</p>
          </div>
          <div className="app-topbar-tools">
            <button
              type="button"
              className={`topbar-version${updateAvailable ? ' has-update' : ''}`}
              onClick={() => setShowUpdateModal(true)}
              title={updateAvailable ? `Versi aktif: ${currentVersion}. Versi baru ${serverVersion || ''} tersedia. Klik untuk memperbarui.` : `Versi aktif: ${currentVersion} (Terkini). Klik untuk memeriksa pembaruan.`}
            >
              <span>Versi</span>
              <strong>{currentVersion}</strong>
              {updateAvailable ? (
                <span className="topbar-update-tag">UPDATE{serverVersion ? ` ${serverVersion}` : ''}</span>
              ) : (
                <span className="topbar-ok">Terbaru</span>
              )}
            </button>
            <span className="topbar-preset" title={`Preset Aktif: ${activePresetName || 'Standar (Resor 1.21 Bogor)'}`}>
              Preset: <strong>{activePresetName || 'Standar (Resor 1.21 Bogor)'}</strong>
            </span>
          </div>
        </header>

        {/* Hidden UpdateBanner for automated background check */}
        <div style={{ display: 'none' }}>
          <UpdateBanner
            onOpenModal={() => setShowUpdateModal(true)}
            onAutoOpen={(data) => {
              if (data) {
                if (data.currentVersion) {
                  const v = data.currentVersion.startsWith('v') ? data.currentVersion : `v${data.currentVersion}`;
                  setCurrentVersion(v);
                }
                if (data.serverVersion) {
                  const sv = data.serverVersion.startsWith('v') ? data.serverVersion : `v${data.serverVersion}`;
                  setServerVersion(sv);
                }
                if (data.updateAvailable) setUpdateAvailable(true);
              }
              setShowUpdateModal(true);
            }}
          />
        </div>

      {/* Timemark Tab View (Persisted in DOM) */}
      <div style={{ display: mainTab === 'timemark' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <TimemarkModule
          ref={timemarkRef}
          isActive={mainTab === 'timemark'}
          onProgress={updateMenuProgress}
          subTab={timemarkSubTab}
          onSubTabChange={setTimemarkSubTab}
          incomingPdfJob={incomingPdfJob}
          onIncomingPdfJobHandled={handleIncomingPdfJobHandled}
        />
      </div>

      {/* Editor Dokumen Tab View (Persisted in DOM) */}
      <div style={{ display: mainTab === 'ubah_tanggal' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflow: 'hidden' }}>
        <DateChangerPanel
          isActive={mainTab === 'ubah_tanggal'}
          incomingJob={incomingDocJob}
          onIncomingJobHandled={handleIncomingDocJobHandled}
        />
      </div>

      {/* Cek Kelengkapan Aset Tab View (Standalone Full Page) */}
      <div style={{ display: mainTab === 'audit_aset' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflowY: 'auto', padding: '0.25rem 0.5rem' }}>
        <AssetAuditPanel
          active={mainTab === 'audit_aset'}
          results={results}
          onLog={addLog}
          onMessage={setMessage}
          onReviewMissing={() => handleNavigate('download')}
        />
      </div>

      {/* Aktivitas Tab View */}
      <div className="workspace-panel" style={{ display: mainTab === 'aktivitas' ? 'flex' : 'none' }}>
        <ActivityPanel
          menuProgress={menuProgress}
          processing={processing}
          paused={paused}
          progress={progress}
          onPause={handlePause}
          onResume={handleResume}
          onCancel={handleCancel}
          onCancelDownloader={handleCancelDownloader}
          onCancelTimemark={handleCancelTimemark}
          onNavigate={handleNavigate}
        />
      </div>

      {/* Pengaturan Tab View */}
      <div className="workspace-panel" style={{ display: mainTab === 'pengaturan' ? 'flex' : 'none' }}>
        <SettingsPanel
          currentVersion={currentVersion}
          activePreset={activePresetName || 'Standar (Resor 1.21 Bogor)'}
        />
      </div>

      {/* Tentang & Pembaruan Tab View */}
      <div className="workspace-panel" style={{ display: mainTab === 'tentang' ? 'flex' : 'none' }}>
        <AboutPanel
          currentVersion={currentVersion}
          serverVersion={serverVersion}
          updateAvailable={updateAvailable}
          activePreset={activePresetName || 'Standar (Resor 1.21 Bogor)'}
          onOpenUpdateModal={() => setShowUpdateModal(true)}
        />
      </div>

      {/* Unduh Checklist P3-STE Tab View (Persisted in DOM to avoid reset on tab switch) */}
      <div style={{ display: mainTab === 'downloader' ? 'flex' : 'none', flexDirection: 'column', flex: 1, width: '100%', minHeight: 0, overflowY: 'auto' }}>
        <P3STEDownloader
          ref={downloaderRef}
          onSendToOCR={handleHandoffFromDownloader}
          onSendToDoc={handleHandoffFromDownloaderToDoc}
          onSendToTimemark={handleHandoffFromDownloaderToTimemark}
          onProgress={updateMenuProgress}
        />
      </div>

      {/* OCR / Rename PDF Tab View (Persisted in DOM) */}
      <div className="t13a-page t13a-rename" data-panel="rename" style={{ display: mainTab === 'ocr' ? 'flex' : 'none' }}>
        <div className="t13a-toolbar">
          <button
            type="button"
            className="t13a-btn"
            onClick={() => window.pywebview ? handlePickFiles() : inputRef.current?.click()}
            disabled={processing}
          >
            + Tambah PDF
          </button>
          <div className="t13a-spacer" />
          <input
            type="search"
            className="t13a-search"
            placeholder="Cari berkas atau nama baru…"
            aria-label="Cari berkas Rename PDF"
            value={renameQuery}
            onChange={e => setRenameQuery(e.target.value)}
          />
        </div>

        <div className="t13a-split t13a-split-rename">
          <div className="t13a-center">
            <div
              className="t13a-folder dropzone"
              onClick={() => window.pywebview ? handlePickFiles() : inputRef.current?.click()}
              onDragOver={e => { e.preventDefault(); e.currentTarget.classList.add('active'); }}
              onDragLeave={e => e.currentTarget.classList.remove('active')}
              onDrop={e => { e.stopPropagation(); e.currentTarget.classList.remove('active'); handleDrop(e); }}
            >
              <svg className="t13a-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
              <div className="t13a-grow">
                <b>Sumber PDF</b>
                <div className="t13a-path-text">
                  {files.length > 0 ? `${files.length} file PDF dipilih` : 'Klik atau tarik PDF ke sini'}
                </div>
                <small className="t13a-note">
                  <strong>{files.length > 0 ? 'Pilih ulang file' : 'Klik untuk pilih file'}</strong>{' '}
                  {window.pywebview ? '(native picker) atau drag & drop PDF di sini' : 'atau drag & drop file PDF di sini'}
                </small>
                <input ref={inputRef} type="file" multiple accept=".pdf" style={{ display: 'none' }} onChange={handleFileSelect} />
              </div>
            </div>

            {files.length > 0 && (
              <div className="t13a-row">
                <small className="t13a-note">{files.length} file dipilih</small>
                <div className="t13a-spacer" />
                <button
                  type="button"
                  className="t13a-btn compact"
                  disabled={processing}
                  onClick={() => { closePdfPreview(); setFiles([]); setResults([]); setErrors([]); setMessage(null); setLogs([]); setFailedSaveItems([]); setSavedBundle(null); setRenameHandoffReview(null); }}
                >
                  Hapus semua
                </button>
              </div>
            )}

            {message && (
              <div className={`message ${message.type} t13a-banner`} role="status">{message.text}</div>
            )}

            {formatBd && <div className="message info t13a-banner">BTP BD KHUSUS SINTEL BOO</div>}

            <div className="t13a-row spread">
              <h2 className="t13a-title">Berkas &amp; pratinjau nama</h2>
              <div className="t13a-group" role="tablist" aria-label="Tampilan hasil Rename PDF">
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'hasil'}
                  aria-pressed={activeTab === 'hasil'}
                  className={activeTab === 'hasil' ? 'active' : ''}
                  onClick={() => setActiveTab('hasil')}
                >
                  Hasil{results.length > 0 ? ` (${results.length})` : ''}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'error'}
                  aria-pressed={activeTab === 'error'}
                  className={activeTab === 'error' ? 'active' : ''}
                  onClick={() => setActiveTab('error')}
                >
                  Error{errors.length > 0 ? ` (${errors.length})` : ''}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === 'audit'}
                  aria-pressed={activeTab === 'audit'}
                  className={activeTab === 'audit' ? 'active' : ''}
                  onClick={() => setActiveTab('audit')}
                >
                  Cek Kelengkapan Aset
                </button>
              </div>
            </div>

            {activeTab === 'hasil' && (
              <div className="t13a-table-wrap">
                <table className="t13a-table">
                  <thead>
                    <tr>
                      <th>Nama asli</th>
                      <th>Pratinjau nama baru</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {renameRows.length === 0 ? (
                      <tr>
                        <td colSpan={3} className="t13a-empty">
                          {files.length === 0 ? 'Belum ada PDF dipilih.' : 'Belum ada hasil; klik Proses File untuk memulai.'}
                        </td>
                      </tr>
                    ) : renameRows.map(row => (
                      <tr key={row.key}>
                        <td title={row.original}>{row.original}</td>
                        <td title={row.preview}>{row.preview}</td>
                        <td>
                          <span className={`t13a-status ${row.tone}`}>{row.status}</span>
                          <button
                            type="button"
                            className="t13a-btn compact"
                            style={{ marginLeft: '0.4rem' }}
                            disabled={!row.source}
                            onClick={() => renderPdfPreview(row)}
                            title={`Pratinjau halaman pertama ${row.original}`}
                          >
                            Pratinjau
                          </button>
                          {row.canRemove && (
                            <button
                              type="button"
                              className="t13a-btn compact"
                              style={{ marginLeft: '0.4rem' }}
                              disabled={processing}
                              onClick={() => removeFile(row.original)}
                              title={`Hapus ${row.original}`}
                            >
                              ✕
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {activeTab === 'error' && (
              <div className="t13a-table-wrap">
                <table className="t13a-table">
                  <thead>
                    <tr>
                      <th>Berkas</th>
                      <th>Keterangan</th>
                    </tr>
                  </thead>
                  <tbody>
                    {errors.length === 0 ? (
                      <tr><td colSpan={2} className="t13a-empty">Tidak ada error</td></tr>
                    ) : errors.map((e, i) => {
                      const parts = e.split('|');
                      const srcFile = parts[1] || '';
                      const msg = parts[2] || e;
                      return (
                        <tr key={i}>
                          <td>{srcFile}</td>
                          <td className="t13a-muted">{msg}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {activeTab === 'audit' && (
              <div className="t13a-audit-embed">
                <AssetAuditPanel
                  active={mainTab === 'ocr' && activeTab === 'audit'}
                  results={results}
                  onLog={addLog}
                  onMessage={setMessage}
                  onReviewMissing={() => handleNavigate('download')}
                />
              </div>
            )}
          </div>

          <aside className="t13a-side" aria-label="Konfigurasi dan aksi Rename PDF">
            <h3>Preview halaman 1</h3>
            <div className="t13a-preview" aria-live="polite">
              {pdfPreview.status === 'idle' && (
                <div className="t13a-hint">
                  Pilih tombol <strong>Pratinjau</strong> pada baris berkas untuk memuat halaman pertama PDF. Tidak ada berkas dibaca sebelum diminta.
                </div>
              )}
              {pdfPreview.status === 'loading' && (
                <div className="t13a-hint">Memuat halaman pertama {pdfPreview.name}…</div>
              )}
              {pdfPreview.status === 'error' && (
                <div className="t13a-banner error" role="alert">Gagal memuat pratinjau {pdfPreview.name}: {pdfPreview.error}</div>
              )}
              <canvas
                ref={previewCanvasRef}
                className="t13a-preview-canvas"
                aria-label="Pratinjau halaman pertama PDF"
                style={{ display: pdfPreview.status === 'ready' ? 'block' : 'none' }}
              />
              {pdfPreview.status === 'ready' && (
                <div className="t13a-row spread">
                  <small className="t13a-note">{pdfPreview.name}</small>
                  <button type="button" className="t13a-btn compact" onClick={closePdfPreview}>Tutup</button>
                </div>
              )}
            </div>

            <div className="t13a-field">
              <label>Preset deteksi</label>
              <div className="t13a-field-row">
                <label className="t13a-subfield">
                  <span>Jenis Kegiatan</span>
                  <select value={jenisKegiatan} onChange={e => setJenisKegiatan(e.target.value)} disabled={processing}>
                    <option>Perawatan</option>
                    <option>Pemeriksaan</option>
                  </select>
                </label>
                <label className="t13a-subfield">
                  <span>Instansi</span>
                  <select value={instansi} onChange={e => setInstansi(e.target.value)} disabled={processing}>
                    <option value="BTP JAK">BTP JAK</option>
                    <option value="BTP BD">BTP BD {formatBd ? '— KHUSUS SINTEL BOO' : ''}</option>
                  </select>
                </label>
              </div>
              <div className="t13a-field-row">
                <label className="t13a-subfield">
                  <span>Lokasi output</span>
                  <select value={outputMode} onChange={e => setOutputMode(e.target.value)} disabled={processing}>
                    <option value="root">Folder root</option>
                    <option value="asset">Folder per aset</option>
                  </select>
                </label>
                <label className="t13a-subfield">
                  <span>Jika file sudah ada</span>
                  <select value={conflictMode} onChange={e => setConflictMode(e.target.value)} disabled={processing}>
                    <option value="rename">Tambah nama otomatis</option>
                    <option value="skip">Lewati</option>
                    <option value="overwrite">Timpa</option>
                  </select>
                </label>
              </div>
            </div>

            <div className="t13a-folder t13a-folder-result">
              <svg className="t13a-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
              <div className="t13a-grow">
                <b>Folder hasil</b>
                <div className="t13a-path-text">
                  {dirHandle ? dirHandle.name : 'Mode ZIP (belum pilih folder)'}
                </div>
              </div>
              <button
                type="button"
                className="t13a-btn"
                onClick={handlePickDir}
                disabled={processing}
              >
                Pilih Folder Tujuan
              </button>
            </div>

            {renameHandoffReview && (
              <div className="t13a-handoff-review" role="region" aria-label="Tinjau handoff hasil Rename">
                <div className="t13a-hint">
                  <strong>
                    Tinjau sebelum kirim ke {renameHandoffReview.target === 'doc' ? 'Editor Dokumen' : 'Proses Timemark'}
                  </strong>
                  <div className="t13a-path-text">Sumber: {renameHandoffReview.folder || '(folder sumber)'}</div>
                  <ul className="t13a-handoff-files">
                    {renameHandoffReview.files.map(f => (
                      <li key={f.path} title={f.path}>{f.name}</li>
                    ))}
                  </ul>
                  <small className="t13a-note">
                    Hanya berkas yang sudah tersimpan di disk di atas yang dibawa. Daftar dan tujuan aktif di menu tujuan tidak diganti otomatis.
                  </small>
                </div>
                <div className="t13a-inline t13a-inline-wrap">
                  <button
                    type="button"
                    className="t13a-btn primary compact"
                    onClick={confirmSavedHandoff}
                  >
                    Konfirmasi kirim ke {renameHandoffReview.target === 'doc' ? 'Editor Dokumen' : 'Proses Timemark'}
                  </button>
                  <button
                    type="button"
                    className="t13a-btn compact"
                    onClick={() => setRenameHandoffReview(null)}
                  >
                    Batal
                  </button>
                </div>
              </div>
            )}

            <div className="t13a-button-stack">
              <button
                type="button"
                className="t13a-btn primary full"
                disabled={!files.length || processing}
                onClick={() => handleProcess()}
              >
                {processing ? 'Memproses...' : 'Proses File'}
              </button>
              {processing && !paused && (
                <button type="button" className="t13a-btn full" onClick={handlePause}>
                  ⏸ Pause
                </button>
              )}
              {processing && paused && (
                <button type="button" className="t13a-btn primary full" onClick={handleResume}>
                  ▶ Lanjutkan
                </button>
              )}
              {processing && (
                <button type="button" className="t13a-btn danger full" onClick={handleCancel}>
                  ✕ Batal
                </button>
              )}
              {results.length > 0 && (
                <button
                  type="button"
                  className="t13a-btn primary full"
                  disabled={processing}
                  onClick={() => handleSave()}
                >
                  {processing ? `Menyimpan (${progress.current}/${progress.total || results.length})...` : `Simpan ${results.length} File`}
                </button>
              )}
            </div>

            {processing && (
              <div className="t13a-progress" aria-label="Progres Rename PDF">
                <div className="t13a-row spread">
                  <span>Progres rename</span>
                  <strong>{progress.total > 0 ? `${Math.round((progress.current / progress.total) * 100)}%` : '0%'}</strong>
                </div>
                <div className="t13a-progress-track">
                  <div
                    style={{ width: `${progress.total > 0 ? Math.min(100, (progress.current / progress.total) * 100) : 0}%` }}
                  />
                </div>
                <small className="t13a-note">{progress.current} / {progress.total || results.length || files.length} file</small>
              </div>
            )}

            {results.length > 0 && (
              <div className="t13a-inline t13a-inline-wrap">
                <button
                  type="button"
                  className="t13a-btn compact"
                  disabled={processing}
                  onClick={handleExportExcel}
                >
                  Ekspor Excel
                </button>
                <button
                  type="button"
                  className={`t13a-btn compact ${activeTab === 'audit' ? 'primary' : ''}`}
                  onClick={() => setActiveTab('audit')}
                >
                  Cek Kelengkapan
                </button>
                {!processing && errorFileNames.length > 0 && (
                  <button
                    type="button"
                    className="t13a-btn compact danger"
                    onClick={handleRetryErrors}
                  >
                    Proses Ulang Error ({errorFileNames.length} file)
                  </button>
                )}
                {!processing && failedSaveItems.length > 0 && (
                  <button
                    type="button"
                    className="t13a-btn compact danger"
                    onClick={handleRetrySaveFailed}
                  >
                    Simpan Ulang Gagal ({failedSaveItems.length} file)
                  </button>
                )}
              </div>
            )}
          </aside>
        </div>

        <details className="t13a-log" open>
          <summary>
            <span>Log aktivitas</span>
            <small>{logs.length > 0 ? `${logs.length} baris` : 'belum ada log'}</small>
            {logs.length > 0 && (
              <button
                type="button"
                className="t13a-btn compact"
                style={{ marginLeft: 'auto' }}
                onClick={handleCopyLogs}
              >
                Salin
              </button>
            )}
            {logs.length > 0 && (
              <button
                type="button"
                className="t13a-btn compact"
                onClick={handleExportLogs}
              >
                Ekspor TXT
              </button>
            )}
          </summary>
          <div className="t13a-log-body">
            <div className="t13a-log-terminal">
              {logs.length === 0 && (
                <div className="t13a-log-empty">Log akan muncul saat proses berjalan</div>
              )}
              {logs.map((l, i) => (
                <div key={i} className={`t13a-log-item ${l.type === 'success' ? 'success' : l.type === 'error' ? 'error' : l.type === 'warning' ? 'warn' : 'info'}`}>
                  <span className="t13a-log-time">[{new Date(l.ts).toLocaleTimeString()}]</span> {l.msg}
                </div>
              ))}
              <div ref={logEndRef} />
            </div>
          </div>
        </details>

        <div className="t13a-foot">
          <small className="t13a-note">
            {results.length > 0 ? `${results.length} nama siap · ${errors.length} perlu dicek` : 'Setelah simpan: tinjau kelengkapan aset'}
          </small>
          <div className="t13a-spacer" />
          {savedBundle && (
            <>
              <button
                type="button"
                className="t13a-btn"
                onClick={() => openSavedHandoffReview('doc')}
              >
                Editor Dokumen ({savedBundle.files.length} PDF)
              </button>
              <button
                type="button"
                className="t13a-btn"
                onClick={() => openSavedHandoffReview('process')}
              >
                Proses Timemark ({savedBundle.files.length} PDF)
              </button>
            </>
          )}
          <button
            type="button"
            className="t13a-btn"
            onClick={() => setActiveTab('audit')}
          >
            Cek kelengkapan
          </button>
        </div>
      </div>
    </main>

      <footer className="app-statusbar" aria-label="Status aplikasi">
        <button
          type="button"
          className="statusbar-activity"
          onClick={() => handleNavigate('jobs')}
          aria-label="Buka Aktivitas"
          title="Buka halaman Aktivitas"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M2 12h5l3-8 4 16 3-8h5" />
          </svg>
          <span>{runningIds.length} proses aktif</span>
        </button>
        <span className="statusbar-divider" aria-hidden="true" />
        <span className="statusbar-notice" role="status">{statusNotice}</span>
        <small className="statusbar-meta">
          {updateAvailable ? `Pembaruan ${serverVersion || ''} tersedia` : 'Data lokal · berkas asli utuh'}
        </small>
      </footer>

      <UpdateModal isOpen={showUpdateModal} onClose={() => setShowUpdateModal(false)} />
    </div>
  );
}
