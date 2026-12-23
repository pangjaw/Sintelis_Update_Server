import { useState, useEffect, useRef, forwardRef, useImperativeHandle } from 'react';
import './Task13aPanels.css';

function compatiblePdfFiles(list) {
  if (!Array.isArray(list)) return [];
  return list
    .map(item => (typeof item === 'string' ? { name: item, path: '' } : item))
    .filter(item => item && typeof item.name === 'string' && /\.pdf$/i.test(item.name.trim()));
}

const INITIAL_ACCOUNTS = [
  {
    id: 'acc_default',
    name: 'Akun Utama',
    nipp: '',
    password: ''
  }
];

const PRESETS_STORAGE_KEY = 'sintelis_p3ste_asset_presets_v1';
const LAST_ASSETS_STORAGE_KEY = 'sintelis_p3ste_last_assets_v1';

function parseAssetNumbers(rawText) {
  if (!rawText) return [];
  const tokens = rawText.split(/[\s,;]+/);
  const seen = new Set();
  const result = [];
  for (const tok of tokens) {
    const clean = tok.trim().toUpperCase();
    if (clean && !seen.has(clean)) {
      seen.add(clean);
      result.push(clean);
    }
  }
  return result;
}

function InfoTooltip({ text }) {
  return (
    <span className="info-tooltip-wrap">
      <span className="info-icon">ℹ</span>
      <span className="tooltip-bubble">{text}</span>
    </span>
  );
}

const P3STEDownloader = forwardRef(function P3STEDownloader({ onSendToOCR, onSendToDoc, onSendToTimemark, onProgress }, ref) {
  // Accounts CRUD state (Multi-Akun NIPP & Password)
  const [accounts, setAccounts] = useState(() => {
    try {
      const savedV2 = localStorage.getItem('sintelis_p3ste_accounts_v2');
      if (savedV2) return JSON.parse(savedV2);
      
      // Fallback migration from older version
      const oldSaved = localStorage.getItem('sintelis_p3ste_accounts');
      if (oldSaved) {
        const parsed = JSON.parse(oldSaved);
        if (Array.isArray(parsed) && parsed.length > 0) {
          return parsed.map(a => ({
            id: a.id || 'acc_' + Date.now(),
            name: a.name || 'Akun P3-STE',
            nipp: a.nipp || '',
            password: a.password || ''
          }));
        }
      }
      return INITIAL_ACCOUNTS;
    } catch {
      return INITIAL_ACCOUNTS;
    }
  });

  const [selectedAccountId, setSelectedAccountId] = useState(() => {
    try {
      const saved = localStorage.getItem('sintelis_p3ste_selected_acc_v2');
      return saved || 'acc_default';
    } catch {
      return 'acc_default';
    }
  });

  // Modal State
  const [showAccountModal, setShowAccountModal] = useState(false);
  const [editingAcc, setEditingAcc] = useState(null);
  const [accFormName, setAccFormName] = useState('');
  const [accFormNipp, setAccFormNipp] = useState('');
  const [accFormPassword, setAccFormPassword] = useState('');
  const [showModalPassword, setShowModalPassword] = useState(false);

  // Date States (Single input per date: YYYY-MM-DD)
  const [dateAwal, setDateAwal] = useState(() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`;
  });
  const [dateAkhir, setDateAkhir] = useState(() => {
    const d = new Date();
    const lastDay = new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(lastDay).padStart(2, '0')}`;
  });

  // Download Submenu Mode: 'rekap' (Download per Tanggal) | 'report_asset' (Download per Aset)
  const [downloadMode, setDownloadMode] = useState('rekap');
  const [rawAssetText, setRawAssetText] = useState(() => {
    try {
      return localStorage.getItem(LAST_ASSETS_STORAGE_KEY) || '';
    } catch {
      return '';
    }
  });
  const [assetPresets, setAssetPresets] = useState(() => {
    try {
      const saved = localStorage.getItem(PRESETS_STORAGE_KEY);
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });
  const [selectedPresetId, setSelectedPresetId] = useState('');
  const [isSavingPreset, setIsSavingPreset] = useState(false);
  const [newPresetName, setNewPresetName] = useState('');
  const [filterHasil, setFilterHasil] = useState('baik'); // 'baik' | 'null' (semua) | 'tidak baik'
  const [filterResort, setFilterResort] = useState('170'); // '170' = UPT STL 1.21 BOO | '' = Semua Resor

  const parsedAssetList = parseAssetNumbers(rawAssetText);

  // Manual ID Range state & Dev options
  const [startId, setStartId] = useState('');
  const [endId, setEndId] = useState('');
  const [showBrowser, setShowBrowser] = useState(false); // Default Unchecked
  const [showDevOptions, setShowDevOptions] = useState(false); // Collapsible sub menu

  const [tipeChecklist, setTipeChecklist] = useState('2'); // 2 = Perawatan, 1 = Pemeriksaan
  const [targetFolder, setTargetFolder] = useState(null);
  
  const [isDownloading, setIsDownloading] = useState(false);
  const [statusMsg, setStatusMsg] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);
  const [progress, setProgress] = useState({ current: 0, total: 0, percentage: 0 });
  const [logs, setLogs] = useState([]);
  const [downloadedFiles, setDownloadedFiles] = useState([]);
  const [completedJob, setCompletedJob] = useState(null); // {id, folder, files, finishedAt}
  const [handoffReview, setHandoffReview] = useState(null); // {target, folder, files}
  const [jobOutcome, setJobOutcome] = useState('idle'); // idle | running | done | error | cancelled
  const [jobMeta, setJobMeta] = useState(null); // {mode, assets, label, tipe}
  const [logOpen, setLogOpen] = useState(false);
  const [lastFailedConfig, setLastFailedConfig] = useState(null);
  const [queueQuery, setQueueQuery] = useState('');
  const [copiedLog, setCopiedLog] = useState(false);
  const pollIntervalRef = useRef(null);
  const sessionSeqRef = useRef(0); // membatalkan respons start/status usang
  const pollingRef = useRef(false); // cegah polling tumpang tindih
  const currentJobRef = useRef(null); // snapshot pekerjaan aktif (folder & konfigurasi)
  const logTerminalRef = useRef(null);

  // Load accounts from backend file on mount (persistent across restarts)
  useEffect(() => {
    fetch('/api/accounts')
      .then(res => res.json())
      .then(data => {
        if (data && Array.isArray(data.accounts) && data.accounts.length > 0) {
          setAccounts(data.accounts);
          if (data.selected_id) {
            setSelectedAccountId(data.selected_id);
          }
        }
      })
      .catch(() => {});
  }, []);

  // Save accounts to localStorage AND backend disk (tahan restart aplikasi)
  useEffect(() => {
    try {
      localStorage.setItem('sintelis_p3ste_accounts_v2', JSON.stringify(accounts));
      localStorage.setItem('sintelis_p3ste_selected_acc_v2', selectedAccountId);
    } catch (e) {
      console.error(e);
    }

    fetch('/api/accounts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ accounts, selected_id: selectedAccountId })
    }).catch(() => {});
  }, [accounts, selectedAccountId]);

  // Non-intrusive auto-scroll (only inside container if already at bottom)
  useEffect(() => {
    if (logTerminalRef.current) {
      const el = logTerminalRef.current;
      const isNearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
      if (isNearBottom) {
        el.scrollTop = el.scrollHeight;
      }
    }
  }, [logs]);

  // Log otomatis terbuka saat ada aktivitas baru agar pesan penting terlihat.
  useEffect(() => {
    if (logs.length > 0) setLogOpen(true);
  }, [logs.length]);

  // Clean up polling interval on unmount
  useEffect(() => {
    return () => {
      sessionSeqRef.current += 1;
      if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    };
  }, []);

  const addLog = (type, msg) => {
    setLogs(prev => [...prev, { type, msg, ts: new Date().toLocaleTimeString() }]);
  };

  const handleCopyLogs = () => {
    if (!logs.length) return;
    const text = logs.map(l => `[${l.ts}] ${l.msg}`).join('\n');
    navigator.clipboard.writeText(text);
    setCopiedLog(true);
    setTimeout(() => setCopiedLog(false), 2000);
  };

  // Helper format YYYY-MM-DD -> DD/MM/YYYY
  const formatIsoToIndoDate = (isoStr) => {
    if (!isoStr) return '';
    const parts = isoStr.split('-');
    if (parts.length === 3) {
      return `${parts[2]}/${parts[1]}/${parts[0]}`;
    }
    return isoStr;
  };

  const activeAccount = accounts.find(a => a.id === selectedAccountId) || accounts[0] || INITIAL_ACCOUNTS[0];

  // Pick folder via Python native WebView endpoint
  const handleSelectFolder = async () => {
    try {
      addLog('info', 'Membuka dialog pemilihan folder...');
      const res = await fetch('/api/select-folder', { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        if (data.path) {
          setTargetFolder(data.path);
          addLog('info', `Folder target dipilih: ${data.path}`);
        } else {
          addLog('warn', 'Pemilihan folder dibatalkan.');
        }
      } else {
        const errData = await res.json().catch(() => ({}));
        addLog('error', `Gagal membuka dialog folder: ${errData.error || res.statusText}`);
      }
    } catch (err) {
      addLog('error', `Gagal memilih folder: ${err.message}`);
    }
  };

  // Account Modal CRUD Handlers
  const handleOpenNewAccountModal = () => {
    setEditingAcc(null);
    setAccFormName('');
    setAccFormNipp('');
    setAccFormPassword('');
    setShowModalPassword(false);
    setShowAccountModal(true);
  };

  const handleOpenEditAccountModal = (acc) => {
    setEditingAcc(acc);
    setAccFormName(acc.name);
    setAccFormNipp(acc.nipp || '');
    setAccFormPassword(acc.password || '');
    setShowModalPassword(false);
    setShowAccountModal(true);
  };

  const handleSaveAccountForm = () => {
    if (!accFormName.trim()) {
      alert('Harap isi Nama Akun.');
      return;
    }
    if (!accFormNipp.trim()) {
      alert('Harap isi NIPP.');
      return;
    }
    if (!accFormPassword.trim()) {
      alert('Harap isi Kata Sandi.');
      return;
    }

    if (editingAcc) {
      setAccounts(prev => prev.map(a => a.id === editingAcc.id ? {
        ...a,
        name: accFormName.trim(),
        nipp: accFormNipp.trim(),
        password: accFormPassword.trim()
      } : a));
    } else {
      const newAcc = {
        id: 'acc_' + Date.now(),
        name: accFormName.trim(),
        nipp: accFormNipp.trim(),
        password: accFormPassword.trim()
      };
      setAccounts(prev => [...prev, newAcc]);
      setSelectedAccountId(newAcc.id);
    }
    setShowAccountModal(false);
  };

  const handleDeleteAccount = (accId) => {
    if (accounts.length <= 1) {
      alert('Minimal harus ada 1 akun login terdaftar.');
      return;
    }
    if (confirm('Yakin ingin menghapus data akun login ini?')) {
      const remaining = accounts.filter(a => a.id !== accId);
      setAccounts(remaining);
      if (selectedAccountId === accId) {
        setSelectedAccountId(remaining[0].id);
      }
    }
  };

  // Persist last asset text & presets
  useEffect(() => {
    try {
      localStorage.setItem(LAST_ASSETS_STORAGE_KEY, rawAssetText);
    } catch {
      // ignore storage quota errors
    }
  }, [rawAssetText]);

  useEffect(() => {
    try {
      localStorage.setItem(PRESETS_STORAGE_KEY, JSON.stringify(assetPresets));
    } catch {
      // ignore storage quota errors
    }
  }, [assetPresets]);

  const handleSwitchMode = (nextMode) => {
    if (isDownloading) return;
    setDownloadMode(nextMode);
    setErrorMsg(null);
    setStatusMsg(null);
    if (nextMode === 'rekap' && tipeChecklist === '3') {
      setTipeChecklist('2');
    }
  };

  const handleSelectPreset = (presetId) => {
    setSelectedPresetId(presetId);
    const found = assetPresets.find(p => p.id === presetId);
    if (found) {
      setRawAssetText(found.assets.join('\n'));
    }
  };

  const handleConfirmSavePreset = () => {
    const cleanName = newPresetName.trim();
    if (!cleanName || parsedAssetList.length === 0) return;

    const existingIdx = assetPresets.findIndex(p => p.name.toLowerCase() === cleanName.toLowerCase());
    if (existingIdx >= 0) {
      const updated = assetPresets.map((p, idx) =>
        idx === existingIdx ? { ...p, name: cleanName, assets: parsedAssetList } : p
      );
      setAssetPresets(updated);
      setSelectedPresetId(updated[existingIdx].id);
    } else {
      const newPreset = {
        id: 'preset_' + Date.now(),
        name: cleanName,
        assets: parsedAssetList
      };
      setAssetPresets(prev => [...prev, newPreset]);
      setSelectedPresetId(newPreset.id);
    }
    setNewPresetName('');
    setIsSavingPreset(false);
  };

  const handleDeletePreset = () => {
    if (!selectedPresetId) return;
    setAssetPresets(prev => prev.filter(p => p.id !== selectedPresetId));
    setSelectedPresetId('');
  };

  const handleRemoveAssetChip = (codeToRemove) => {
    const remaining = parsedAssetList.filter(c => c !== codeToRemove);
    setRawAssetText(remaining.join('\n'));
  };

  // Jalankan pekerjaan unduhan dengan snapshot konfigurasi + folder milik pekerjaan ini.
  const beginDownload = async (jobConfig) => {
    const mySeq = ++sessionSeqRef.current;
    currentJobRef.current = { seq: mySeq, config: jobConfig, folder: jobConfig.folder, files: [] };
    setCompletedJob(null);
    setJobOutcome('running');
    setJobMeta({
      mode: jobConfig.payload.mode,
      assets: jobConfig.payload.asset_numbers || [],
      label: jobConfig.label,
      tipe: jobConfig.payload.type === '1' ? 'Pemeriksaan' : jobConfig.payload.type === '3' ? 'Gangguan' : 'Perawatan',
    });
    setLastFailedConfig(null);
    setIsDownloading(true);
    setProgress({ current: 0, total: 0, percentage: 0 });
    setLogs([]);
    setDownloadedFiles([]);
    addLog('info', `Memulai sesi login & unduh [${jobConfig.label}] menggunakan ${jobConfig.accountName} (NIPP: ${jobConfig.nipp})...`);

    try {
      const res = await fetch('/api/p3ste/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(jobConfig.payload)
      });

      const data = await res.json();
      if (mySeq !== sessionSeqRef.current) return; // dibatalkan / sesi baru saat start tertunda
      if (!res.ok) {
        throw new Error(data.error || 'Gagal memulai download.');
      }

      addLog('success', 'Permintaan dikirim ke layanan Unduh Checklist P3-STE. Memulai pemindaian PDF...');
      startPollingStatus(mySeq);

    } catch (err) {
      if (mySeq !== sessionSeqRef.current) return;
      setIsDownloading(false);
      setJobOutcome('error');
      setErrorMsg(err.message);
      setLastFailedConfig(jobConfig);
      addLog('error', `Error: ${err.message}`);
      if (typeof onProgress === 'function') {
        onProgress('downloader', { running: false, current: 0, total: 0, percentage: 0 });
      }
    }
  };

  // Start download batch
  const handleStartDownload = async () => {
    setErrorMsg(null);
    setStatusMsg(null);

    if (!activeAccount || !activeAccount.nipp?.trim() || !activeAccount.password?.trim()) {
      setErrorMsg('Akun yang dipilih belum memiliki NIPP / Kata Sandi. Harap klik tombol "✏️ Edit" untuk mengisi NIPP dan Kata Sandi.');
      return;
    }

    if (downloadMode === 'report_asset' && parsedAssetList.length === 0) {
      setErrorMsg('Harap masukkan minimal satu Nomor Aset (contoh: TLK10305, TLK10667, TLK11003).');
      return;
    }

    const finalAwal = formatIsoToIndoDate(dateAwal);
    const finalAkhir = formatIsoToIndoDate(dateAkhir);

    if (!finalAwal || !finalAkhir) {
      setErrorMsg('Harap tentukan Tanggal Awal dan Tanggal Akhir.');
      return;
    }

    if (!targetFolder) {
      setErrorMsg('Harap pilih Folder Penyimpanan tempat file PDF akan disimpan.');
      return;
    }

    const modeLabel = downloadMode === 'report_asset'
      ? `Download per Aset (${parsedAssetList.length} aset)`
      : 'Download per Tanggal (Rekap)';
    const jobFolder = targetFolder;
    const payload = {
      nipp: activeAccount.nipp.trim(),
      password: activeAccount.password.trim(),
      awal: finalAwal,
      akhir: finalAkhir,
      type: tipeChecklist,
      folder: jobFolder,
      start_id: downloadMode === 'rekap' && startId ? parseInt(startId) : null,
      end_id: downloadMode === 'rekap' && endId ? parseInt(endId) : null,
      show_browser: showBrowser,
      mode: downloadMode,
      asset_numbers: downloadMode === 'report_asset' ? parsedAssetList : [],
      hasil: filterHasil,
      resort: filterResort,
      daop: '1'
    };
    await beginDownload({
      payload,
      folder: jobFolder,
      label: modeLabel,
      accountName: activeAccount.name,
      nipp: activeAccount.nipp.trim(),
    });
  };

  const handleRetryFailed = async () => {
    if (!lastFailedConfig) return;
    setErrorMsg(null);
    setStatusMsg(null);
    await beginDownload(lastFailedConfig);
  };

  // Snapshot hasil selesai: hanya pekerjaan yang selesai tanpa error dan berkas PDF kompatibel.
  const getCompletedHandoff = () => {
    if (!completedJob || completedJob.status !== 'done') return null;
    const files = compatiblePdfFiles(completedJob.files);
    if (!files.length) return null;
    return { files, folder: completedJob.folder || '' };
  };

  const startPollingStatus = (seq) => {
    if (pollIntervalRef.current) clearInterval(pollIntervalRef.current);
    pollingRef.current = false;

    pollIntervalRef.current = setInterval(async () => {
      if (pollingRef.current || seq !== sessionSeqRef.current) return;
      pollingRef.current = true;
      try {
        const res = await fetch('/api/p3ste/status');
        if (res.ok) {
          const status = await res.json();
          if (seq !== sessionSeqRef.current) return; // abaikan status terlambat setelah batal/sesi baru
          if (status.logs && status.logs.length > 0) {
            setLogs(status.logs.map(l => ({ type: l.type || 'info', msg: l.msg, ts: l.ts || '' })));
          }

          const cur = status.current || 0;
          const tot = status.total || 0;
          const pct = tot > 0 ? Math.min(100, Math.round((cur / tot) * 100)) : 0;
          setProgress({ current: cur, total: tot, percentage: pct });
          if (typeof onProgress === 'function') {
            onProgress('downloader', { running: true, current: cur, total: tot, percentage: pct });
          }

          const filesFromStatus = compatiblePdfFiles(status.downloaded_files || []);
          if (status.downloaded_files) {
            setDownloadedFiles(filesFromStatus);
          }
          if (currentJobRef.current && currentJobRef.current.seq === seq) {
            if (status.downloaded_files) currentJobRef.current.files = filesFromStatus;
            if (currentJobRef.current.config) currentJobRef.current.config = currentJobRef.current.config;
          }

          if (!status.running) {
            clearInterval(pollIntervalRef.current);
            pollIntervalRef.current = null;
            setIsDownloading(false);
            if (typeof onProgress === 'function') {
              onProgress('downloader', { running: false, current: cur, total: tot, percentage: pct });
            }

            if (status.error) {
              setJobOutcome('error');
              setErrorMsg(status.error);
              setLastFailedConfig(currentJobRef.current?.config || null);
              addLog('error', `Download terhenti dengan error: ${status.error}`);
            } else {
              const finalFiles = compatiblePdfFiles(
                status.downloaded_files || currentJobRef.current?.files || []
              );
              setDownloadedFiles(finalFiles);
              setCompletedJob({
                id: seq,
                status: 'done',
                folder: currentJobRef.current?.folder || '',
                files: finalFiles,
                finishedAt: Date.now(),
              });
              setJobOutcome('done');
              setStatusMsg(`Selesai! Berhasil mengunduh ${finalFiles.length} file PDF.`);
              addLog('success', 'Semua proses pengunduhan telah selesai.');
            }
          }
        }
      } catch (e) {
        if (seq === sessionSeqRef.current) console.error('Status polling error:', e);
      } finally {
        if (seq === sessionSeqRef.current) pollingRef.current = false;
      }
    }, 1000);
  };

  // Jalur pembatalan bersama: tombol Hentikan Proses dan halaman Aktivitas.
  const cancelDownloadSession = async () => {
    const mySeq = ++sessionSeqRef.current; // batalkan respons start/status yang tertunda
    const wasRunning = isDownloading;
    const restoreOnFail = () => {
      if (!wasRunning || mySeq !== sessionSeqRef.current) return;
      if (currentJobRef.current) currentJobRef.current.seq = mySeq;
      setIsDownloading(true);
      setJobOutcome('running');
      if (typeof onProgress === 'function') {
        onProgress('downloader', { running: true, current: 0, total: 0, percentage: 0 });
      }
      startPollingStatus(mySeq);
    };
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
    pollingRef.current = false;
    setIsDownloading(false);
    setJobOutcome('cancelled');
    setCompletedJob(null);
    setHandoffReview(null);
    setLastFailedConfig(currentJobRef.current?.config || null);
    setStatusMsg('🛑 Unduhan P3-STE telah dihentikan.');
    addLog('warn', '🛑 Menghentikan unduhan P3-STE. Proses menu lain tetap berjalan.');
    if (typeof onProgress === 'function') {
      onProgress('downloader', { running: false, current: 0, total: 0, percentage: 0 });
    }

    let reported = false;
    try {
      // Hanya hentikan unduhan menu ini — jangan membatalkan Rename/Timemark.
      const cancelRes = await fetch('/api/p3ste/cancel', { method: 'POST' });
      if (!cancelRes.ok) {
        let detail = `HTTP ${cancelRes.status}`;
        try {
          const body = await cancelRes.json();
          detail = body.error || detail;
        } catch (_) {}
        reported = true;
        setErrorMsg(`Gagal menghentikan unduhan: ${detail}`);
        addLog('error', `✗ Gagal menghentikan unduhan P3-STE: ${detail}`);
        throw new Error(detail);
      }
    } catch (err) {
      if (!reported) {
        const message = err?.message || String(err);
        setErrorMsg(`Gagal menghentikan unduhan: ${message}`);
        addLog('error', `✗ Gagal menghentikan unduhan P3-STE: ${message}`);
      }
      restoreOnFail();
      throw err;
    }
  };

  const handleCancelDownload = async () => {
    try {
      await cancelDownloadSession();
    } catch (_) {}
  };

  useImperativeHandle(ref, () => ({
    cancel: cancelDownloadSession,
    isRunning: () => isDownloading,
  }), [isDownloading]);

  const handleSendToOCR = () => emitHandoff('rename');

  const emitHandoff = (target) => {
    const handoff = getCompletedHandoff();
    if (!handoff) {
      setErrorMsg('Belum ada hasil unduhan selesai yang kompatibel (PDF) untuk dialihkan.');
      addLog('warn', 'Handoff ditolak: belum ada hasil unduhan selesai yang kompatibel.');
      setHandoffReview(null);
      return;
    }
    setHandoffReview(null);
    if (target === 'rename') {
      if (typeof onSendToOCR === 'function') onSendToOCR(handoff.files, handoff.folder);
    } else if (target === 'doc') {
      if (typeof onSendToDoc === 'function') onSendToDoc(handoff.files, handoff.folder);
      else {
        setErrorMsg('Editor Dokumen belum siap menerima handoff.');
        addLog('warn', 'Handoff ke Editor Dokumen ditolak: penerima belum tersedia.');
      }
    } else if (target === 'process') {
      if (typeof onSendToTimemark === 'function') onSendToTimemark(handoff.files, handoff.folder);
      else {
        setErrorMsg('Proses Timemark belum siap menerima handoff.');
        addLog('warn', 'Handoff ke Proses Timemark ditolak: penerima belum tersedia.');
      }
    }
  };

  const requestHandoffReview = (target) => {
    const handoff = getCompletedHandoff();
    if (!handoff) {
      setErrorMsg('Belum ada hasil unduhan selesai yang kompatibel (PDF) untuk dialihkan.');
      addLog('warn', 'Handoff ditolak: belum ada hasil unduhan selesai yang kompatibel.');
      setHandoffReview(null);
      return;
    }
    setErrorMsg(null);
    setHandoffReview({ target, folder: handoff.folder, files: handoff.files });
  };

  const completedHandoff = getCompletedHandoff();
  const completedFiles = completedHandoff?.files || [];
  const tipeLabel = jobMeta?.tipe || (tipeChecklist === '1' ? 'Pemeriksaan' : tipeChecklist === '3' ? 'Gangguan' : 'Perawatan');
  let queueRows = [];
  if (jobMeta?.mode === 'report_asset' && (jobMeta.assets || []).length > 0) {
    queueRows = jobMeta.assets.map((asset, idx) => {
      const file = completedFiles[idx] || null;
      let status = 'Menunggu';
      if (file) status = 'Selesai';
      else if (jobOutcome === 'done' || jobOutcome === 'error') status = 'Gagal';
      else if (jobOutcome === 'cancelled') status = 'Dihentikan';
      else if (jobOutcome === 'running') {
        if (idx < (progress.current || 0)) status = 'Selesai';
        else if (idx === (progress.current || 0)) status = 'Mengunduh';
      }
      return { key: `${asset}-${idx}`, asset, job: tipeLabel, file: file ? file.name : '—', status };
    });
  } else if (completedFiles.length > 0) {
    queueRows = completedFiles.map((file, idx) => ({
      key: `${file.name}-${idx}`,
      asset: 'Rekap',
      job: tipeLabel,
      file: file.name,
      status: 'Selesai',
    }));
  } else if (jobMeta) {
    const status = isDownloading ? 'Mengunduh' : jobOutcome === 'cancelled' ? 'Dihentikan' : jobOutcome === 'error' ? 'Gagal' : jobOutcome === 'done' ? 'Selesai' : 'Menunggu';
    queueRows = [{ key: 'job', asset: '—', job: tipeLabel, file: '—', status }];
  }
  const queueFiltered = queueRows.filter(row => !queueQuery.trim() || `${row.asset} ${row.job} ${row.file} ${row.status}`.toLowerCase().includes(queueQuery.trim().toLowerCase()));
  const queueDone = queueRows.filter(row => row.status === 'Selesai').length;
  const statusClass = (value) => (value === 'Selesai' ? 'ok' : value === 'Gagal' ? 'bad' : (value === 'Mengunduh' || value === 'Menunggu' || value === 'Dihentikan') ? 'warn' : '');

  return (
    <div className="t13a-page t13a-download" data-panel="download">
      <div className="t13a-toolbar">
        <div className="t13a-group" role="tablist" aria-label="Mode Unduh Checklist P3-STE">
          <button
            type="button"
            role="tab"
            aria-selected={downloadMode === 'rekap'}
            aria-pressed={downloadMode === 'rekap'}
            className={downloadMode === 'rekap' ? 'active' : ''}
            onClick={() => handleSwitchMode('rekap')}
            disabled={isDownloading}
          >
            Periode
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={downloadMode === 'report_asset'}
            aria-pressed={downloadMode === 'report_asset'}
            className={downloadMode === 'report_asset' ? 'active' : ''}
            onClick={() => handleSwitchMode('report_asset')}
            disabled={isDownloading}
          >
            Nomor aset
          </button>
        </div>
        <div className="t13a-spacer" />
        <input
          type="search"
          className="t13a-search"
          placeholder="Cari di tabel…"
          aria-label="Cari di tabel antrean unduhan"
          value={queueQuery}
          onChange={e => setQueueQuery(e.target.value)}
        />
      </div>

      {errorMsg && (
        <div className="t13a-banner error" role="alert">
          <strong>Error:</strong> {errorMsg}
        </div>
      )}

      {statusMsg && (
        <div className="t13a-banner success" role="status">
          {statusMsg}
        </div>
      )}

      <div className="t13a-split">
        {/* Kolom utama: folder tujuan + antrean unduhan */}
        <div className="t13a-center">
          <div className="t13a-folder">
            <svg className="t13a-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
            <div className="t13a-grow">
              <b>Simpan unduhan</b>
              <input
                type="text"
                className="t13a-path-input"
                placeholder="Path folder penyimpanan (misal: D:\Checklist_Juli)"
                aria-label="Path folder penyimpanan"
                value={targetFolder || ''}
                onChange={e => setTargetFolder(e.target.value)}
                disabled={isDownloading}
              />
            </div>
            <button
              type="button"
              className="t13a-btn"
              onClick={handleSelectFolder}
              disabled={isDownloading}
            >
              Pilih Folder Penyimpanan
            </button>
          </div>

          <div className="t13a-row spread">
            <h2 className="t13a-title">Antrean unduhan</h2>
            <small className="t13a-note">
              {queueRows.length} checklist · {queueDone} selesai
            </small>
          </div>

          <div className="t13a-table-wrap">
            <table className="t13a-table">
              <thead>
                <tr>
                  <th>No. aset</th>
                  <th>Pekerjaan</th>
                  <th>Berkas</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {queueFiltered.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="t13a-empty">
                      {queueRows.length === 0 ? 'Belum ada antrean unduhan.' : 'Tidak ada baris yang cocok dengan pencarian.'}
                    </td>
                  </tr>
                ) : queueFiltered.map(row => (
                  <tr key={row.key}>
                    <td>{row.asset}</td>
                    <td className="t13a-muted">{row.job}</td>
                    <td>{row.file}</td>
                    <td><span className={`t13a-status ${statusClass(row.status)}`}>{row.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Panel kanan: konfigurasi unduhan */}
        <aside className="t13a-side" aria-label="Unduh checklist">
          <h3>Unduh checklist</h3>

          <div className="t13a-field">
            <label htmlFor="accountSelect">Akun login P3-STE</label>
            <div className="t13a-inline">
              <select
                id="accountSelect"
                value={selectedAccountId}
                onChange={(e) => setSelectedAccountId(e.target.value)}
                disabled={isDownloading}
              >
                {accounts.map(acc => (
                  <option key={acc.id} value={acc.id}>
                    {acc.name} {acc.nipp ? `(NIPP: ${acc.nipp})` : '(Belum diatur)'}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="t13a-btn compact"
                title="Edit data NIPP dan Kata Sandi akun ini"
                onClick={() => {
                  const acc = accounts.find(a => a.id === selectedAccountId);
                  if (acc) handleOpenEditAccountModal(acc);
                }}
                disabled={isDownloading}
              >
                Edit
              </button>
              <button
                type="button"
                className="t13a-btn compact"
                onClick={handleOpenNewAccountModal}
                disabled={isDownloading}
              >
                Tambah Akun
              </button>
            </div>
            {activeAccount && activeAccount.nipp ? (
              <small className="t13a-ok">Akun terpasang: NIPP {activeAccount.nipp}</small>
            ) : (
              <small className="t13a-warn">NIPP &amp; Kata Sandi belum diisi. Klik "Edit" untuk melengkapi.</small>
            )}
          </div>

          <div className="t13a-field">
            <label>{downloadMode === 'report_asset' ? 'Rentang tanggal checklist' : 'Periode'}</label>
            <div className="t13a-field-row">
              <label className="t13a-subfield" htmlFor="datePickerAwal">
                <span>Tanggal Awal</span>
                <input
                  id="datePickerAwal"
                  type="date"
                  value={dateAwal}
                  onChange={(e) => setDateAwal(e.target.value)}
                  disabled={isDownloading}
                />
              </label>
              <label className="t13a-subfield" htmlFor="datePickerAkhir">
                <span>Tanggal Akhir</span>
                <input
                  id="datePickerAkhir"
                  type="date"
                  value={dateAkhir}
                  onChange={(e) => setDateAkhir(e.target.value)}
                  disabled={isDownloading}
                />
              </label>
            </div>
          </div>

          {downloadMode === 'report_asset' && (
            <div className="t13a-field">
              <label htmlFor="assetNumbersInput">Daftar Nomor Aset</label>
              <div className="asset-preset-bar t13a-preset-bar">
                <select
                  value={selectedPresetId}
                  onChange={(e) => handleSelectPreset(e.target.value)}
                  disabled={isDownloading}
                  aria-label="Preset daftar aset"
                >
                  <option value="">-- Muat Preset Daftar Aset ({assetPresets.length}) --</option>
                  {assetPresets.map(p => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.assets.length} aset)
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="t13a-btn compact"
                  onClick={() => setIsSavingPreset(prev => !prev)}
                  disabled={isDownloading || parsedAssetList.length === 0}
                  title="Simpan daftar Nomor Aset saat ini sebagai Preset lokal"
                >
                  Simpan Preset
                </button>
                {selectedPresetId && (
                  <button
                    type="button"
                    className="t13a-btn compact danger"
                    onClick={handleDeletePreset}
                    disabled={isDownloading}
                    title="Hapus preset terpilih"
                  >
                    Hapus
                  </button>
                )}
              </div>
              {isSavingPreset && (
                <div className="asset-preset-save-row t13a-inline">
                  <input
                    type="text"
                    className="t13a-input"
                    placeholder="Nama Preset (misal: WS 3 & 6 Bulanan BOO)"
                    value={newPresetName}
                    onChange={(e) => setNewPresetName(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        handleConfirmSavePreset();
                      }
                    }}
                  />
                  <button
                    type="button"
                    className="t13a-btn compact primary"
                    onClick={handleConfirmSavePreset}
                    disabled={!newPresetName.trim()}
                  >
                    Simpan
                  </button>
                  <button
                    type="button"
                    className="t13a-btn compact"
                    onClick={() => {
                      setIsSavingPreset(false);
                      setNewPresetName('');
                    }}
                  >
                    Batal
                  </button>
                </div>
              )}
              <textarea
                id="assetNumbersInput"
                className="curl-textarea t13a-textarea"
                rows={2}
                placeholder={"Tempel Nomor Aset dari Excel atau ketik dipisah koma/baris baru:\nTLK10305\nTLK10667"}
                value={rawAssetText}
                onChange={(e) => setRawAssetText(e.target.value)}
                disabled={isDownloading}
              />
              <div className="asset-chips-header t13a-row spread">
                <small className="t13a-note">{parsedAssetList.length} Nomor Aset unik terdeteksi</small>
                {parsedAssetList.length > 0 && (
                  <button
                    type="button"
                    className="t13a-btn compact"
                    onClick={() => setRawAssetText('')}
                    disabled={isDownloading}
                  >
                    Kosongkan
                  </button>
                )}
              </div>
              {parsedAssetList.length > 0 && (
                <div className="asset-chips-wrap t13a-chips">
                  {parsedAssetList.map(code => (
                    <span key={code} className="asset-chip">
                      {code}
                      <button
                        type="button"
                        className="asset-chip-remove"
                        onClick={() => handleRemoveAssetChip(code)}
                        disabled={isDownloading}
                        title={`Hapus ${code}`}
                      >
                        ×
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="t13a-field">
            <label>Jenis pekerjaan</label>
            <div className="radio-segmented t13a-segmented">
              <label className={`segmented-option ${tipeChecklist === '2' ? 'active' : ''}`}>
                <input
                  type="radio"
                  name="tipeChecklist"
                  value="2"
                  checked={tipeChecklist === '2'}
                  onChange={() => setTipeChecklist('2')}
                  disabled={isDownloading}
                />
                Perawatan (2)
              </label>
              <label className={`segmented-option ${tipeChecklist === '1' ? 'active' : ''}`}>
                <input
                  type="radio"
                  name="tipeChecklist"
                  value="1"
                  checked={tipeChecklist === '1'}
                  onChange={() => setTipeChecklist('1')}
                  disabled={isDownloading}
                />
                Pemeriksaan (1)
              </label>
              {downloadMode === 'report_asset' && (
                <label className={`segmented-option ${tipeChecklist === '3' ? 'active' : ''}`}>
                  <input
                    type="radio"
                    name="tipeChecklist"
                    value="3"
                    checked={tipeChecklist === '3'}
                    onChange={() => setTipeChecklist('3')}
                    disabled={isDownloading}
                  />
                  Gangguan (3)
                </label>
              )}
            </div>
          </div>

          <div className="t13a-field-row">
            <label className="t13a-field" htmlFor="filterHasilSelect">
              <span>Hasil penilaian</span>
              <select
                id="filterHasilSelect"
                value={filterHasil}
                onChange={(e) => setFilterHasil(e.target.value)}
                disabled={isDownloading}
              >
                <option value="baik">Baik</option>
                <option value="null">Semua Hasil</option>
                <option value="tidak baik">Tidak Baik</option>
              </select>
            </label>
            {downloadMode === 'report_asset' && (
              <label className="t13a-field" htmlFor="filterResortSelect">
                <span>UPT Resor Sintelis</span>
                <select
                  id="filterResortSelect"
                  value={filterResort}
                  onChange={(e) => setFilterResort(e.target.value)}
                  disabled={isDownloading}
                >
                  <option value="170">UPT STL 1.21 BOO (170)</option>
                  <option value="">Semua Resor (DAOP 1)</option>
                </select>
              </label>
            )}
          </div>

          <details className="dev-options-box t13a-details">
            <summary>{downloadMode === 'rekap' ? 'Opsi pengembang & filter ID khusus' : 'Opsi pengembang'}</summary>
            <div className="dev-options-content t13a-details-body">
              {downloadMode === 'rekap' && (
                <div className="t13a-field-row">
                  <label className="t13a-subfield" htmlFor="startIdInput">
                    <span>ID Awal (Manual)</span>
                    <input
                      id="startIdInput"
                      type="number"
                      placeholder="Misal: 778961"
                      value={startId}
                      onChange={(e) => setStartId(e.target.value)}
                      disabled={isDownloading}
                    />
                  </label>
                  <label className="t13a-subfield" htmlFor="endIdInput">
                    <span>ID Akhir (Manual)</span>
                    <input
                      id="endIdInput"
                      type="number"
                      placeholder="Misal: 780000"
                      value={endId}
                      onChange={(e) => setEndId(e.target.value)}
                      disabled={isDownloading}
                    />
                  </label>
                </div>
              )}
              <label className="t13a-check">
                <input
                  type="checkbox"
                  checked={showBrowser}
                  onChange={(e) => setShowBrowser(e.target.checked)}
                  disabled={isDownloading}
                />
                <span>Tampilkan jendela Browser Edge (debug visual)</span>
              </label>
            </div>
          </details>

          <div className="t13a-button-stack">
            {!isDownloading ? (
              <button
                type="button"
                className="t13a-btn primary full"
                onClick={handleStartDownload}
              >
                {downloadMode === 'report_asset'
                  ? `Mulai Download (${parsedAssetList.length} Aset)`
                  : 'Mulai Download per Tanggal'}
              </button>
            ) : (
              <button
                type="button"
                className="t13a-btn danger full"
                onClick={handleCancelDownload}
              >
                Hentikan Proses
              </button>
            )}
            {lastFailedConfig && !isDownloading && (
              <button
                type="button"
                className="t13a-btn full"
                onClick={handleRetryFailed}
              >
                Ulangi yang gagal
              </button>
            )}
          </div>

          {(isDownloading || progress.current > 0 || jobOutcome !== 'idle') && (
            <div className="t13a-progress" aria-label="Progres unduhan">
              <div className="t13a-row spread">
                <span>Progres download</span>
                <strong>{progress.total > 0 ? `${progress.percentage}%` : (progress.current > 0 ? `${progress.current} file` : '0%')}</strong>
              </div>
              <div className="t13a-progress-track">
                <div
                  className={progress.total === 0 && isDownloading ? 'indeterminate' : ''}
                  style={{ width: `${progress.total > 0 ? progress.percentage : (progress.current > 0 ? 100 : 0)}%` }}
                />
              </div>
              <small className="t13a-note">
                {progress.total > 0
                  ? `Terunduh / terproses: ${progress.current} dari ${progress.total} file (${progress.percentage}%)`
                  : `Terunduh / terproses: ${progress.current} file${isDownloading ? ' (menghitung total data...)' : ''}`}
              </small>
            </div>
          )}
        </aside>
      </div>

      <details
        className="t13a-log"
        open={logOpen}
        onToggle={(e) => setLogOpen(e.currentTarget.open)}
      >
        <summary>
          <span>Log aktivitas</span>
          <small>{logs.length > 0 ? `${logs.length} baris` : 'belum ada log'}</small>
        </summary>
        <div className="t13a-log-body">
          {logs.length > 0 && (
            <div className="t13a-row">
              <div className="t13a-spacer" />
              <button
                type="button"
                className="t13a-btn compact"
                onClick={handleCopyLogs}
              >
                {copiedLog ? 'Tersalin' : 'Salin Log'}
              </button>
            </div>
          )}
          <div className="t13a-log-terminal" ref={logTerminalRef}>
            {logs.length === 0 ? (
              <div className="t13a-log-empty">Menunggu perintah download...</div>
            ) : (
              logs.map((item, idx) => (
                <div key={idx} className={`t13a-log-item ${item.type || 'info'}`}>
                  <span className="t13a-log-time">[{item.ts}]</span> {item.msg}
                </div>
              ))
            )}
          </div>
        </div>
      </details>

      {handoffReview && (
        <div className="t13a-handoff-review" role="region" aria-label="Tinjau handoff unduhan">
          <div className="t13a-hint">
            <strong>
              Tinjau sebelum kirim ke {handoffReview.target === 'doc' ? 'Editor Dokumen' : 'Proses Timemark'}
            </strong>
            <div className="t13a-path-text">Sumber: {handoffReview.folder || '(folder sumber)'}</div>
            <ul className="t13a-handoff-files">
              {handoffReview.files.map(f => (
                <li key={f.path} title={f.path}>{f.name}</li>
              ))}
            </ul>
            <small className="t13a-note">
              Hanya hasil unduhan selesai di folder di atas yang dibawa. Daftar dan tujuan aktif di menu tujuan tidak diganti otomatis.
            </small>
          </div>
          <div className="t13a-inline t13a-inline-wrap">
            <button
              type="button"
              className="t13a-btn primary compact"
              onClick={() => emitHandoff(handoffReview.target)}
            >
              Konfirmasi kirim ke {handoffReview.target === 'doc' ? 'Editor Dokumen' : 'Proses Timemark'}
            </button>
            <button
              type="button"
              className="t13a-btn compact"
              onClick={() => setHandoffReview(null)}
            >
              Batal
            </button>
          </div>
        </div>
      )}

      <div className="t13a-foot">
        <small className="t13a-note">
          {completedHandoff
            ? `Gunakan ${completedFiles.length} PDF selesai`
            : 'Hasil selesai yang kompatibel belum tersedia'}
        </small>
        <div className="t13a-spacer" />
        {completedHandoff && (
          <>
            <button
              type="button"
              className="t13a-btn"
              onClick={handleSendToOCR}
              disabled={isDownloading}
            >
              Langsung Rename ({completedFiles.length} PDF)
            </button>
            <button
              type="button"
              className="t13a-btn"
              onClick={() => requestHandoffReview('doc')}
              disabled={isDownloading}
            >
              Editor Dokumen ({completedFiles.length} PDF)
            </button>
            <button
              type="button"
              className="t13a-btn"
              onClick={() => requestHandoffReview('process')}
              disabled={isDownloading}
            >
              Proses Timemark ({completedFiles.length} PDF)
            </button>
          </>
        )}
      </div>

      {/* Account CRUD Modal */}

      {showAccountModal && (
        <div className="modal-overlay">
          <div className="modal-content">
            <div className="modal-header">
              <h3>{editingAcc ? '✏️ Edit Data Akun P3-STE' : '➕ Tambah Akun P3-STE Baru'}</h3>
              <button
                className="modal-close-btn"
                onClick={() => setShowAccountModal(false)}
              >
                ✕
              </button>
            </div>
            <div className="modal-body">
              <div className="field-group">
                <label className="field-label">Nama / Label Akun:</label>
                <input
                  type="text"
                  className="text-input"
                  placeholder="Contoh: Akun Resor Sintel 1.21 BOO"
                  value={accFormName}
                  onChange={(e) => setAccFormName(e.target.value)}
                />
              </div>

              <div className="field-group" style={{ marginTop: '12px' }}>
                <label className="field-label">NIPP (Nomor Induk Pegawai):</label>
                <input
                  type="text"
                  className="text-input"
                  placeholder="Masukkan NIPP Anda"
                  value={accFormNipp}
                  onChange={(e) => setAccFormNipp(e.target.value)}
                />
              </div>

              <div className="field-group" style={{ marginTop: '12px' }}>
                <label className="field-label">Kata Sandi (Password):</label>
                <div className="password-input-wrapper">
                  <input
                    type={showModalPassword ? 'text' : 'password'}
                    className="text-input"
                    placeholder="Masukkan Kata Sandi P3-STE"
                    value={accFormPassword}
                    onChange={(e) => setAccFormPassword(e.target.value)}
                  />
                  <button
                    type="button"
                    className="password-toggle-btn"
                    onClick={() => setShowModalPassword(prev => !prev)}
                    title={showModalPassword ? 'Sembunyikan sandi' : 'Tampilkan sandi'}
                  >
                    {showModalPassword ? '👁️' : '🙈'}
                  </button>
                </div>
                <small style={{ color: 'var(--text-secondary)', fontSize: '0.72rem', marginTop: '4px', display: 'block' }}>
                  🔒 Tersimpan secara aman di browser lokal komputer Anda.
                </small>
              </div>

              <div className="account-list-manager" style={{ marginTop: '18px' }}>
                <h5>Daftar Akun Tersimpan ({accounts.length}):</h5>
                <div className="accounts-list">
                  {accounts.map(acc => (
                    <div key={acc.id} className="account-card-item">
                      <div className="acc-info">
                        <strong>{acc.name}</strong>
                        <span className="acc-id">{acc.nipp ? `NIPP: ${acc.nipp}` : 'NIPP belum diatur'}</span>
                      </div>
                      <div className="acc-actions">
                        <button
                          type="button"
                          className="btn btn-secondary btn-xs"
                          onClick={() => handleOpenEditAccountModal(acc)}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-xs"
                          onClick={() => handleDeleteAccount(acc.id)}
                        >
                          Hapus
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setShowAccountModal(false)}
              >
                Batal
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleSaveAccountForm}
              >
                💾 Simpan Akun
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
});

export default P3STEDownloader;
