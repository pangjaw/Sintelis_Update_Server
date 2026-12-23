import { useState, useEffect, useMemo, useRef } from 'react';
import { FolderExplorer } from '../ExplorerPanel';
import { MASTER_CATEGORIES, CATEGORY_LABEL_MAP, normalizeCategory } from '../../utils/masterAssets';
import BatchTimemarkEditorModal from './BatchTimemarkEditorModal';
import './GalleryPanel.css';
import './BatchDateEditorPanel.css';

const DAYS_ID = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
const MONTHS_ID = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
const DEFAULT_COORD = { x: 14, y: 220 };
const RESET_COORD = { x: 14, y: 279 };
const BATCH_STATUS_MAX_FAILURES = 3;

// Kunci path relatif foto (pemisah '/' tanpa garis miring di ujung).
const normalizePathKey = (s) => String(s || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');

function formatDateIndo(dateStr) {
  if (!dateStr) return '';
  const parts = dateStr.split('-');
  if (parts.length !== 3) return dateStr;
  const [year, month, day] = parts.map(Number);
  if (!year || !month || !day) return dateStr;
  const dt = new Date(year, month - 1, day);
  const dayName = DAYS_ID[dt.getDay()] || 'Senin';
  const monthName = MONTHS_ID[month - 1] || 'Jan';
  const padDay = String(day).padStart(2, '0');
  return `${dayName}, ${monthName} ${padDay}, ${year}`;
}

function parseDateTextToIso(text) {
  const s = String(text || '').trim();
  if (!s) return '';
  const iso = s.match(/(\d{4})-(\d{2})-(\d{2})/);
  if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`;
  const dmy = s.match(/(\d{1,2})[-/](\d{1,2})[-/](\d{4})/);
  if (dmy) return `${dmy[3]}-${dmy[2].padStart(2, '0')}-${dmy[1].padStart(2, '0')}`;
  const m = s.match(/(Jan|Feb|Mar|Apr|Mei|Jun|Jul|Agu|Sep|Okt|Nov|Des)\s+(\d{1,2})\s+(\d{4})/i);
  if (m) {
    const mi = MONTHS_ID.findIndex(x => x.toLowerCase() === m[1].toLowerCase());
    if (mi >= 0) return `${m[3]}-${String(mi + 1).padStart(2, '0')}-${m[2].padStart(2, '0')}`;
  }
  return '';
}

function coordToPct(v) {
  const n = Number(v);
  if (!Number.isFinite(n)) return 0;
  return Math.min(100, Math.max(0, Math.round((n / 300) * 100)));
}

function pctToCoord(v) {
  const n = Number(v);
  if (!Number.isFinite(n)) return 0;
  return Math.min(280, Math.max(0, Math.round((n / 100) * 300)));
}

// Bidang foto utuh sesuai rasio asli (sama seperti PhotoStage GalleryPanel).
function PhotoStage({ src, alt, containerProps = {}, imgProps = {}, children }) {
  const boxRef = useRef(null);
  const naturalRef = useRef({ w: 0, h: 0 });
  const fitRef = useRef({ w: 0, h: 0 });
  const [fit, setFit] = useState(null);

  const applyFit = (nw, nh) => {
    const box = boxRef.current;
    if (!box || !(nw > 0) || !(nh > 0)) return;
    const bw = box.clientWidth;
    const bh = box.clientHeight;
    if (bw <= 0 || bh <= 0) return;
    const scale = Math.min(bw / nw, bh / nh);
    const w = Math.max(1, Math.min(bw, nw * scale));
    const h = Math.max(1, Math.min(bh, nh * scale));
    const prev = fitRef.current;
    if (Math.abs(prev.w - w) < 0.05 && Math.abs(prev.h - h) < 0.05) return;
    fitRef.current = { w, h };
    setFit({ w, h });
  };

  useEffect(() => {
    const box = boxRef.current;
    if (!box) return undefined;
    const onResize = () => applyFit(naturalRef.current.w, naturalRef.current.h);
    let ro = null;
    if (typeof ResizeObserver !== 'undefined') {
      ro = new ResizeObserver(onResize);
      ro.observe(box);
    }
    window.addEventListener('resize', onResize);
    return () => {
      if (ro) ro.disconnect();
      window.removeEventListener('resize', onResize);
    };
  }, [src]);

  const handleLoad = (e) => {
    const img = e.currentTarget;
    naturalRef.current = { w: img.naturalWidth, h: img.naturalHeight };
    fitRef.current = { w: 0, h: 0 };
    applyFit(img.naturalWidth, img.naturalHeight);
  };

  return (
    <div className="photo" ref={boxRef} {...containerProps}>
      {src ? (
        <div className="photoField" style={fit ? { width: `${fit.w}px`, height: `${fit.h}px` } : { width: '100%', height: '100%' }}>
          <img
            src={src}
            alt={alt}
            loading="lazy"
            decoding="async"
            onLoad={handleLoad}
            {...imgProps}
          />
          {children}
        </div>
      ) : (
        <span className="bdThumbEmpty">Foto belum tersedia</span>
      )}
    </div>
  );
}

export default function BatchDateEditorPanel({ defaultSourceDir = '', isActive = true, onProgress }) {
  const [sourceDir, setSourceDir] = useState(defaultSourceDir || '');
  const [customTargetDir, setTargetDir] = useState('');
  const [explorerRole, setExplorerRole] = useState(null);
  const defaultTargetFor = (source) => {
    const path = String(source || '').trim().replace(/[\\/]+$/, '');
    if (!path) return '';
    const lastSeparator = Math.max(path.lastIndexOf('\\'), path.lastIndexOf('/'));
    const isShareRoot = /^\\\\[^\\/]+[\\/][^\\/]+$/.test(path);
    const alreadyOutput = /[\\/]04_edited_photos$/i.test(path);
    const parent = lastSeparator < 0 || isShareRoot || alreadyOutput ? path : path.slice(0, lastSeparator);
    return `${parent}\\04_edited_photos`;
  };
  const targetDir = customTargetDir || defaultTargetFor(sourceDir);
  const manualSourceRef = useRef(false);
  const lastAutoScanRef = useRef('');
  const sourceDirRef = useRef(sourceDir);
  sourceDirRef.current = sourceDir;
  const targetDirRef = useRef(targetDir);
  targetDirRef.current = targetDir;

  const [assets, setAssets] = useState([]);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);

  // View / tab / compare per foto (migrasi visual Task 12).
  const [viewMode, setViewMode] = useState('editor'); // editor | gallery
  const [compareMode, setCompareMode] = useState('edit'); // raw | edit | both
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [cardSize, setCardSize] = useState('besar'); // standar | besar | ekstra
  const [photoViewOverrides, setPhotoViewOverrides] = useState({}); // { [coordKey]: 'edited' | 'raw' }
  const [activeKey, setActiveKey] = useState('');
  const [applyScope, setApplyScope] = useState('photo'); // photo | folder
  const [bakeModal, setBakeModal] = useState(null); // { scope }

  const [selectedFolderRels, setSelectedFolderRels] = useState(new Set());

  const todayStr = new Date().toISOString().split('T')[0];
  const [inputDate, setInputDate] = useState(todayStr);
  const [dateText, setDateText] = useState(() => formatDateIndo(todayStr));
  const [timeMode, setTimeMode] = useState('auto');
  const [startTime, setStartTime] = useState('06:00');
  const [detector, setDetector] = useState('paddle_ocr');

  const [selectedStation, setSelectedStation] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedStatus, setSelectedStatus] = useState('');

  const [previewPhoto, setPreviewPhoto] = useState(null);
  const [editingModal, setEditingModal] = useState(null);
  const [erasingKeys, setErasingKeys] = useState({});
  const setErasingFor = (tKey, on) => {
    setErasingKeys(prev => {
      if (Boolean(prev[tKey]) === on) return prev;
      const next = { ...prev };
      if (on) next[tKey] = true;
      else delete next[tKey];
      return next;
    });
  };

  // Draft koordinat & tanggal per foto; dipakai agar perubahan terbaru bertahan saat navigasi.
  const [photoCoordsMap, setPhotoCoordsMap] = useState({});
  const [photoDateDrafts, setPhotoDateDrafts] = useState({});
  const [savingPhoto, setSavingPhoto] = useState(false);
  const localPhotoUpdatesRef = useRef({});
  const photoWriteLocksRef = useRef(new Map());
  const galleryIdentityRef = useRef(`${sourceDir}|||${targetDir}`);
  useEffect(() => {
    galleryIdentityRef.current = `${sourceDir}|||${targetDir}`;
  }, [sourceDir, targetDir]);
  const gallerySeqRef = useRef(0);
  const scanSeqRef = useRef(0);

  const normalizeRel = normalizePathKey;

  const updatePhotoLocalPos = (tKey, coords) => {
    if (!tKey || !coords) return;
    const norm = normalizeRel(tKey);
    const upd = { ...coords, ts: Date.now() };
    localPhotoUpdatesRef.current[tKey] = { ...(localPhotoUpdatesRef.current[tKey] || {}), ...upd };
    localPhotoUpdatesRef.current[norm] = localPhotoUpdatesRef.current[tKey];
    setPhotoCoordsMap(prev => ({
      ...prev,
      [tKey]: { ...coords, ts: upd.ts },
      [norm]: { ...coords, ts: upd.ts }
    }));
  };

  const updatePhotoDateDraft = (tKey, next) => {
    if (!tKey) return;
    const norm = normalizeRel(tKey);
    setPhotoDateDrafts(prev => ({ ...prev, [tKey]: next, [norm]: next }));
  };

  // Processing / batch state
  const [processing, setProcessing] = useState(false);
  const [progressMsg, setProgressMsg] = useState('');
  const [batchProgress, setBatchProgress] = useState({ done: 0, total: 0, phase: 'idle' });
  const [processingRel, setProcessingRel] = useState(null);
  const [bakingRel, setBakingRel] = useState(null);
  const [batchBaking, setBatchBaking] = useState(false);
  const [cancelRequested, setCancelRequested] = useState(false);
  const cancelRequestedRef = useRef(false);
  const batchRunIdRef = useRef('');

  const handleDateInputChange = (e) => {
    const val = e.target.value;
    const nextText = formatDateIndo(val);
    setInputDate(val);
    setDateText(nextText);
    if (activeKey) updatePhotoDateDraft(activeKey, { inputDate: val, dateText: nextText });
  };
  const handleDateTextChange = (val) => {
    setDateText(val);
    if (activeKey) updatePhotoDateDraft(activeKey, { inputDate, dateText: val });
  };

  const applySourceDir = (chosen) => {
    if (!chosen) return;
    setSourceDir(chosen);
    manualSourceRef.current = true;
    const chosenTarget = customTargetDir || defaultTargetFor(chosen);
    lastAutoScanRef.current = `${chosen}|${chosenTarget}`;
    fetchPhotos(chosen, chosenTarget);
  };
  const applyTargetDir = (chosen) => {
    if (!chosen) return;
    setTargetDir(chosen);
    lastAutoScanRef.current = `${sourceDir}|${chosen}`;
    fetchPhotos(sourceDir, chosen);
  };

  const handlePickFolder = async (setter, isSource = false) => {
    setExplorerRole(isSource ? 'source' : 'target');
  };

  const fetchPhotos = async (dirToFetch, targetDirToFetch, forceRefresh = false) => {
    const dir = dirToFetch ?? sourceDir;
    const tDir = targetDirToFetch ?? targetDir;
    if (!dir || !dir.trim()) {
      setFeedback({ type: 'error', text: 'Harap masukkan jalur folder sumber foto.' });
      return;
    }
    const gSeq = ++gallerySeqRef.current;
    const sSeq = ++scanSeqRef.current;
    const requestedIdentity = `${dir}|||${tDir}`;
    setLoading(true);
    setFeedback(null);
    try {
      const targetParam = tDir ? `&targetFolder=${encodeURIComponent(tDir.trim())}` : '';
      const refreshParam = forceRefresh ? '&refresh=1' : '';
      const res = await fetch(`/api/timemark/photos?folder=${encodeURIComponent(dir.trim())}&deep=1&archive=1${targetParam}${refreshParam}`);
      const data = await res.json();
      if (gSeq !== gallerySeqRef.current) return;
      if (res.ok) {
        if (data.resolvedPath && data.resolvedPath !== dir) {
          setSourceDir(data.resolvedPath);
          if (!customTargetDir && tDir === defaultTargetFor(dir) && tDir !== defaultTargetFor(data.resolvedPath)) {
            return await fetchPhotos(data.resolvedPath, defaultTargetFor(data.resolvedPath), forceRefresh);
          }
        }
        const assetList = data.assets || [];
        if (requestedIdentity !== `${sourceDirRef.current}|||${targetDirRef.current}` &&
            requestedIdentity !== `${dir}|||${tDir}`) {
          // folder sudah berganti saat scan berjalan; hasil lama diabaikan pemanggil.
        }
        setAssets(assetList);
        setCurrentPage(1);
        if (assetList.length === 0) {
          setFeedback({
            type: 'error',
            text: data.message || `Tidak ditemukan folder aset foto di dalam: ${data.resolvedPath || dir}`
          });
        } else {
          setFeedback({
            type: 'success',
            text: data.message || `Berhasil memindai ${assetList.length} folder aset foto.`
          });
        }
      } else {
        setAssets([]);
        setFeedback({ type: 'error', text: data.error || 'Gagal membaca berkas foto dari folder sumber.' });
      }
    } catch (err) {
      if (gSeq === gallerySeqRef.current) {
        setFeedback({ type: 'error', text: 'Koneksi gagal: ' + err.message });
      }
    } finally {
      if (sSeq === scanSeqRef.current) setLoading(false);
    }
  };

  const refreshAssetsSoft = async (dirToFetch, targetDirToFetch, clearLocal = false) => {
    const dir = dirToFetch ?? sourceDir;
    const tDir = targetDirToFetch ?? targetDir;
    if (!dir || !dir.trim()) return;
    const gSeq = ++gallerySeqRef.current;
    const startedAt = Date.now();
    try {
      const targetParam = tDir ? `&targetFolder=${encodeURIComponent(tDir.trim())}` : '';
      const res = await fetch(`/api/timemark/photos?folder=${encodeURIComponent(dir.trim())}&deep=1&archive=1${targetParam}&refresh=1`);
      const data = await res.json();
      if (gSeq !== gallerySeqRef.current) return;
      if (`${dir}|||${tDir}` !== galleryIdentityRef.current) return;
      if (!res.ok) {
        setFeedback({ type: 'error', text: data.error || 'Gagal menyegarkan galeri setelah menyimpan.' });
        return;
      }
      const newer = {};
      Object.entries(localPhotoUpdatesRef.current).forEach(([k, upd]) => {
        if (upd && upd.ts >= startedAt) newer[k] = upd;
      });
      localPhotoUpdatesRef.current = newer;
      const assetList = (data.assets || []).map(a => ({
        ...a,
        photos: (a.photos || []).map(p =>
          applyPhotoUpdate(p, newer[`${normalizeRel(a.relDir)}/${p.name}`])
        )
      }));
      setAssets(assetList);
      if (clearLocal) {
        const refreshedKeys = new Set();
        assetList.forEach(a => (a.photos || []).forEach(p => refreshedKeys.add(normalizeRel(`${a.relDir}/${p.name}`))));
        setPhotoViewOverrides(prev => Object.fromEntries(
          Object.entries(prev).filter(([k]) => !refreshedKeys.has(normalizeRel(k)))
        ));
        setPhotoCoordsMap(Object.fromEntries(
          Object.entries(newer).map(([k, u]) => [k, { x: u.x, y: u.y, ts: u.ts }])
        ));
      }
      setFeedback({ type: 'success', text: data.message || `Berhasil menyegarkan ${assetList.length} folder aset foto.` });
    } catch (err) {
      if (gSeq === gallerySeqRef.current) {
        setFeedback({ type: 'error', text: 'Gagal menyegarkan galeri: ' + err.message });
      }
    }
  };

  // Gabungkan pembaruan lokal satu foto (drag/Hapus/simpan) ke objek foto dari galeri.
  const applyPhotoUpdate = (p, upd) => {
    if (!upd) return p;
    const base = p.outputMeta || p.meta || {};
    const xNum = Number(upd.x);
    const yNum = Number(upd.y);
    const merged = {
      ...base,
      ...(upd.meta || {}),
      ...(Number.isFinite(xNum) ? { xPos: xNum } : {}),
      ...(Number.isFinite(yNum) ? { yPos: yNum } : {}),
      ...(upd.dateText ? { dateText: upd.dateText } : {}),
      ...(upd.baked !== undefined && upd.baked !== null ? { baked: upd.baked } : {}),
      updatedAt: upd.updatedAt || base.updatedAt || new Date().toISOString()
    };
    const next = {
      ...p,
      meta: merged,
      outputMeta: merged
    };
    if ('outputUrl' in upd) {
      next.outputUrl = upd.outputUrl || null;
      if (upd.outputUrl) next.hasOutput = true;
    }
    if ('cleanUrl' in upd) next.cleanUrl = upd.cleanUrl || null;
    if ('hasClean' in upd) next.hasClean = Boolean(upd.hasClean);
    return next;
  };

  // Terapkan respons manual-edit tanpa scan ulang (single photo / scope folder).
  const applySaveResponse = (targetKey, response, opts = {}) => {
    const resp = response || {};
    const metaMap = resp.meta && typeof resp.meta === 'object' ? resp.meta : {};
    const parts = normalizeRel(targetKey).split('/').filter(Boolean);
    const fname = opts.fname || parts[parts.length - 1];
    const relDir = opts.relDir || parts.slice(0, -1).join('/');
    if (!relDir) return;
    const names = Object.keys(metaMap).filter(n => !n.startsWith('_'));
    const effectiveNames = names.length ? names : (fname ? [fname] : []);
    setAssets(prev => prev.map(a => {
      if (normalizeRel(a.relDir) !== relDir) return a;
      return {
        ...a,
        photos: (a.photos || []).map(p => {
          if (!effectiveNames.includes(p.name)) return p;
          const respMeta = metaMap[p.name] || {};
          const xPos = Number.isFinite(Number(respMeta.xPos)) ? Number(respMeta.xPos) : (opts.xPos ?? null);
          const yPos = Number.isFinite(Number(respMeta.yPos)) ? Number(respMeta.yPos) : (opts.yPos ?? null);
          const upd = {
            ts: Date.now(),
            meta: respMeta,
            updatedAt: respMeta.updatedAt,
            ...(xPos !== null ? { x: xPos } : {}),
            ...(yPos !== null ? { y: yPos } : {}),
            ...(respMeta.dateText ? { dateText: respMeta.dateText } : (opts.dateText ? { dateText: opts.dateText } : {})),
            ...('baked' in resp && effectiveNames.length === 1 ? { baked: resp.baked } : {}),
            ...('baked' in resp && effectiveNames.length === 1 ? {} : {})
          };
          if ('outputUrl' in resp && effectiveNames.length === 1) upd.outputUrl = resp.outputUrl || null;
          if ('cleanUrl' in resp && effectiveNames.length === 1) upd.cleanUrl = resp.cleanUrl || null;
          if ('hasClean' in resp && effectiveNames.length === 1) upd.hasClean = resp.hasClean;
          localPhotoUpdatesRef.current[`${relDir}/${p.name}`] = upd;
          return applyPhotoUpdate(p, upd);
        })
      };
    }));
  };

  // Sticky presisi terakhir (dipertahankan dari kemampuan lama).
  const [lastTimemarkPos, setLastTimemarkPos] = useState(() => {
    try {
      if (localStorage.getItem('sintelis_keep_timemark_pos') === '0') return DEFAULT_COORD;
      const raw = localStorage.getItem('sintelis_last_timemark_pos');
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed.x === 'number' && typeof parsed.y === 'number' && parsed.x >= 0 && parsed.x <= 295 && parsed.y >= 0 && parsed.y <= 295) {
          return { x: parsed.x, y: parsed.y };
        }
      }
      return DEFAULT_COORD;
    } catch {
      return DEFAULT_COORD;
    }
  });
  const updateLastTimemarkPos = (newPos) => {
    if (!newPos || typeof newPos.x !== 'number' || typeof newPos.y !== 'number') return;
    setLastTimemarkPos(newPos);
    try {
      if (newPos.x >= 0 && newPos.x <= 295 && newPos.y >= 0 && newPos.y <= 295 && localStorage.getItem('sintelis_keep_timemark_pos') !== '0') {
        localStorage.setItem('sintelis_last_timemark_pos', JSON.stringify(newPos));
      }
    } catch {}
  };

  const effectiveAutoSource = manualSourceRef.current ? sourceDir : defaultSourceDir;
  useEffect(() => {
    if (!isActive) return;
    const key = `${effectiveAutoSource}|${targetDir}`;
    if (lastAutoScanRef.current === key) return;
    lastAutoScanRef.current = key;
    if (effectiveAutoSource) fetchPhotos(effectiveAutoSource, targetDir);
  }, [isActive, effectiveAutoSource, targetDir]);

  const uniqueStations = useMemo(() => {
    const s = new Set();
    assets.forEach(a => { if (a.station) s.add(a.station); });
    return Array.from(s).sort();
  }, [assets]);

  const uniqueCategories = useMemo(() => {
    const cMap = new Map();
    MASTER_CATEGORIES.forEach(c => {
      cMap.set(normalizeCategory(c), CATEGORY_LABEL_MAP[c] || c);
    });
    assets.forEach(a => {
      const rawCat = a.category;
      if (rawCat && !cMap.has(normalizeCategory(rawCat))) {
        cMap.set(normalizeCategory(rawCat), rawCat);
      }
    });
    return Array.from(cMap.entries()).map(([k, label]) => ({ key: k, label }));
  }, [assets]);

  const filteredAssets = useMemo(() => {
    return assets.filter(a => {
      if (selectedStation && a.station !== selectedStation) return false;
      if (selectedCategory && normalizeCategory(a.category) !== selectedCategory) return false;
      if (searchQuery) {
        const q = searchQuery.toLowerCase().trim();
        const hay = `${a.station} ${a.category} ${a.detail || a.identifier} ${a.relDir} ${a.tim || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (selectedStatus === 'ocrfailed' && !(a.photos || []).some(p => (p.outputMeta || p.meta)?.ocrFailed)) return false;
      return true;
    });
  }, [assets, selectedStation, selectedCategory, searchQuery, selectedStatus]);

  const [pageSize, setPageSize] = useState(15);
  const [currentPage, setCurrentPage] = useState(1);
  useEffect(() => {
    setCurrentPage(1);
  }, [selectedStation, selectedCategory, searchQuery, selectedStatus]);
  const totalPages = Math.ceil(filteredAssets.length / (pageSize || 1)) || 1;
  useEffect(() => {
    setCurrentPage(p => Math.min(p, totalPages));
  }, [totalPages]);
  const paginatedAssets = useMemo(() => {
    if (pageSize === 0) return filteredAssets;
    const start = (currentPage - 1) * pageSize;
    return filteredAssets.slice(start, start + pageSize);
  }, [filteredAssets, currentPage, pageSize]);

  const getAssetKey = (a) => a.absPath || a.relDir;
  const makePhotoKey = (asset, photo) => `${normalizeRel(asset.relDir)}|||${photo.name}`;

  // Daftar foto datar untuk Editor/filmstrip; nama sama di folder berbeda tetap terpisah.
  const allPhotos = useMemo(() => {
    const list = [];
    filteredAssets.forEach(asset => {
      (asset.photos || []).forEach(photo => {
        list.push({
          key: makePhotoKey(asset, photo),
          asset,
          photo,
          coordKey: `${normalizeRel(asset.relDir)}/${photo.name}`,
          relDir: normalizeRel(asset.relDir),
        });
      });
    });
    return list;
  }, [filteredAssets]);

  const activeEntry = useMemo(() => {
    if (!allPhotos.length) return null;
    return allPhotos.find(e => e.key === activeKey) || allPhotos[0];
  }, [allPhotos, activeKey]);
  const activeIdx = activeEntry ? allPhotos.findIndex(e => e.key === activeEntry.key) : -1;
  const activeKeyResolved = activeEntry ? activeEntry.key : '';

  useEffect(() => {
    if (!allPhotos.length) {
      if (activeKey) setActiveKey('');
      return;
    }
    if (!allPhotos.some(e => e.key === activeKey)) {
      setActiveKey(allPhotos[0].key);
    }
  }, [allPhotos, activeKey]);

  // Sinkronkan input tanggal saat berpindah foto memakai draft/saved terbaru.
  useEffect(() => {
    if (!activeEntry) return;
    const draft = photoDateDrafts[activeEntry.key] || photoDateDrafts[activeEntry.coordKey];
    if (draft && (draft.inputDate || draft.dateText)) {
      if (draft.inputDate) setInputDate(draft.inputDate);
      if (draft.dateText !== undefined) setDateText(draft.dateText);
      return;
    }
    const savedText = activeEntry.photo.outputMeta?.dateText || activeEntry.photo.meta?.dateText || '';
    if (savedText) {
      const iso = parseDateTextToIso(savedText);
      if (iso) setInputDate(iso);
      setDateText(savedText);
    }
  }, [activeKeyResolved]);

  const getEntryCoord = (entry) => {
    if (!entry) return DEFAULT_COORD;
    const local = photoCoordsMap[entry.coordKey] || photoCoordsMap[entry.key];
    if (local && Number.isFinite(Number(local.x)) && Number.isFinite(Number(local.y))) {
      return { x: Number(local.x), y: Number(local.y) };
    }
    const meta = entry.photo.outputMeta || entry.photo.meta || {};
    const x = Number.isFinite(Number(meta.xPos)) ? Number(meta.xPos) : DEFAULT_COORD.x;
    const y = Number.isFinite(Number(meta.yPos)) ? Number(meta.yPos) : DEFAULT_COORD.y;
    return { x, y };
  };

  const getEntryDateText = (entry) => {
    if (!entry) return dateText;
    if (entry.key === activeKeyResolved) return dateText;
    const draft = photoDateDrafts[entry.key] || photoDateDrafts[entry.coordKey];
    if (draft?.dateText) return draft.dateText;
    const meta = entry.photo.outputMeta || entry.photo.meta || {};
    return meta.dateText || dateText;
  };

  const activeCoord = activeEntry ? getEntryCoord(activeEntry) : DEFAULT_COORD;
  const activeMeta = activeEntry ? (activeEntry.photo.outputMeta || activeEntry.photo.meta || {}) : {};
  const activeIsBaked = Boolean(activeMeta.baked);
  const activeOutUrl = activeEntry
    ? (activeIsBaked ? (activeEntry.photo.outputUrl || activeEntry.photo.rawUrl) : (activeEntry.photo.cleanUrl || activeEntry.photo.outputUrl))
    : null;
  const activeHasOut = Boolean(activeEntry && activeEntry.photo.hasOutput && activeOutUrl);
  const activeAssetPhotos = activeEntry?.asset?.photos || [];
  const activeAssetAllHaveOut = Boolean(
    activeEntry && activeAssetPhotos.length > 0 && activeAssetPhotos.every(p => p.hasOutput && (p.outputUrl || p.cleanUrl))
  );
  const saveBlockedMissingOutput = Boolean(
    activeEntry && (applyScope === 'folder' ? !activeAssetAllHaveOut : !activeHasOut)
  );
  const activeRawUrl = activeEntry ? (activeEntry.photo.rawUrl || activeEntry.photo.url) : null;
  const activeOutVersion = activeEntry?.photo.outputMeta?.updatedAt ? new Date(activeEntry.photo.outputMeta.updatedAt).getTime() : 1;

  // Simpan Virtual Layer (saveOnly) satu foto / satu folder tanpa scan ulang untuk foto tunggal.
  const savePhotoEntry = async (entry, opts = {}) => {
    if (!entry) return false;
    if (!sourceDir || !targetDir) {
      setFeedback({ type: 'error', text: 'Folder sumber dan tujuan wajib diisi sebelum menyimpan.' });
      return false;
    }
    const dateVal = String(opts.dateText !== undefined ? opts.dateText : getEntryDateText(entry)).trim();
    if (!dateVal) {
      setFeedback({ type: 'error', text: 'Teks tanggal watermark tidak boleh kosong.' });
      return false;
    }
    const coords = opts.coords || getEntryCoord(entry);
    const lockKey = normalizeRel(entry.coordKey);
    const lockOwner = photoWriteLocksRef.current.get(lockKey);
    if (lockOwner === 'erase' || lockOwner === 'save') {
      setFeedback({ type: 'error', text: 'Foto ini sedang menyimpan perubahan lain. Tunggu sebentar lalu coba lagi.' });
      return false;
    }
    const identity = `${sourceDir}|||${targetDir}`;
    photoWriteLocksRef.current.set(lockKey, opts.lockOwner || 'save');
    if (!opts.silent) setSavingPhoto(true);
    try {
      const payload = {
        sourceDir,
        targetDir,
        rawRelPath: entry.coordKey,
        archive: true,
        dateText: dateVal,
        xPos: Number(coords.x),
        yPos: Number(coords.y),
        detector,
        eraseBehindBox: false,
        bakeStamp: false,
        saveOnly: true,
        processImmediately: false,
        applyToFolder: Boolean(opts.applyToFolder)
      };
      const res = await fetch('/api/timemark/manual-edit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (identity !== galleryIdentityRef.current) return false;
      if (!res.ok || !data.ok) {
        throw new Error(data.error || 'Gagal menyimpan perubahan timemark');
      }
      applySaveResponse(entry.coordKey, data, {
        xPos: coords.x,
        yPos: coords.y,
        dateText: dateVal,
        relDir: entry.relDir,
        fname: entry.photo.name
      });
      updatePhotoLocalPos(entry.coordKey, { x: Number(coords.x), y: Number(coords.y) });
      updatePhotoDateDraft(entry.key, { inputDate: parseDateTextToIso(dateVal) || inputDate, dateText: dateVal });
      setFeedback({ type: 'success', text: opts.applyToFolder ? `Tanggal & posisi disimpan ke Virtual Layer folder ini (${data.message || 'metadata diperbarui'}).` : `Tanggal & posisi ${entry.photo.name} disimpan ke Virtual Layer.` });
      return true;
    } catch (err) {
      if (identity === galleryIdentityRef.current) {
        setFeedback({ type: 'error', text: err.message || 'Gagal menyimpan perubahan.' });
      }
      return false;
    } finally {
      if (photoWriteLocksRef.current.get(lockKey) === (opts.lockOwner || 'save')) photoWriteLocksRef.current.delete(lockKey);
      if (!opts.silent) setSavingPhoto(false);
    }
  };

  const handleSaveActive = () => savePhotoEntry(activeEntry, { applyToFolder: applyScope === 'folder' });

  const handleCancelBatch = async () => {
    if (!processing || cancelRequestedRef.current || !batchRunIdRef.current) return;
    const runId = batchRunIdRef.current;
    cancelRequestedRef.current = true;
    setCancelRequested(true);
    setProgressMsg('Meminta pembatalan aman di batas foto...');
    try {
      const res = await fetch('/api/timemark/batch-date-cancel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ runId })
      });
      const data = await res.json();
      if (!res.ok || data.ok === false || (data.runId && data.runId !== runId)) {
        cancelRequestedRef.current = false;
        setCancelRequested(false);
        setFeedback({ type: 'error', text: data.error || 'Gagal meminta pembatalan batch.' });
        return;
      }
      setProgressMsg(data.message || 'Permintaan pembatalan diterima; menunggu batas foto aman.');
    } catch (err) {
      cancelRequestedRef.current = false;
      setCancelRequested(false);
      setFeedback({ type: 'error', text: 'Gagal meminta pembatalan batch: ' + err.message });
    }
  };

  // Drag kotak tanggal pada bidang foto (koordinat 300x300 mengikuti bidang foto utuh).
  const handleOverlayPointerDown = (e, entry) => {
    if (!entry) return;
    if (e.button !== 0 && e.pointerType === 'mouse') return;
    const lockKey = normalizeRel(entry.coordKey);
    if (photoWriteLocksRef.current.has(lockKey)) return;
    e.stopPropagation();
    e.preventDefault();
    const boxEl = e.currentTarget;
    const fieldEl = boxEl.parentElement;
    if (!fieldEl) return;
    const fieldW = fieldEl.clientWidth;
    const fieldH = fieldEl.clientHeight;
    if (fieldW <= 0 || fieldH <= 0) return;
    const startX = e.clientX;
    const startY = e.clientY;
    const startCoord = getEntryCoord(entry);
    const startLeft = (startCoord.x / 300) * fieldW;
    const startTop = (startCoord.y / 300) * fieldH;
    const boxW = boxEl.offsetWidth;
    const boxH = boxEl.offsetHeight;
    let moved = false;
    let last = startCoord;

    const onMove = (ev) => {
      ev.preventDefault();
      const dx = ev.clientX - startX;
      const dy = ev.clientY - startY;
      if (Math.abs(dx) > 2 || Math.abs(dy) > 2) moved = true;
      const maxLeft = Math.max(0, fieldW - boxW);
      const maxTop = Math.max(0, fieldH - boxH);
      const nLeft = Math.max(0, Math.min(maxLeft, startLeft + dx));
      const nTop = Math.max(0, Math.min(maxTop, startTop + dy));
      last = {
        x: Math.min(280, Math.max(0, Math.round((nLeft / fieldW) * 300))),
        y: Math.min(280, Math.max(0, Math.round((nTop / fieldH) * 300)))
      };
      updatePhotoLocalPos(entry.coordKey, last);
      updateLastTimemarkPos(last);
    };
    const onUp = async () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onUp);
      if (!moved) {
        setEditingModal({ asset: entry.asset, photo: entry.photo });
        return;
      }
      const ok = await savePhotoEntry(entry, { coords: last, applyToFolder: false, silent: true });
      if (!ok) updatePhotoLocalPos(entry.coordKey, startCoord);
    };
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onUp);
  };

  const handleSelectAllFiltered = () => {
    setSelectedFolderRels(prev => {
      const next = new Set(prev);
      filteredAssets.forEach(a => next.add(getAssetKey(a)));
      return next;
    });
  };
  const handleDeselectAll = () => setSelectedFolderRels(new Set());
  const toggleFolderSelection = (key) => {
    setSelectedFolderRels(prev => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };
  const selectedFoldersList = useMemo(() => assets.filter(a => selectedFolderRels.has(getAssetKey(a))), [assets, selectedFolderRels]);
  const totalSelectedPhotos = useMemo(() => selectedFoldersList.reduce((sum, a) => sum + (a.photos?.length || 0), 0), [selectedFoldersList]);

  const runBatchUpdateForFolders = async (folderAssets, scopeLabel = '') => {
    const list = Array.isArray(folderAssets) ? folderAssets : [];
    if (!sourceDir) {
      setFeedback({ type: 'error', text: 'Harap pilih folder sumber foto terlebih dahulu.' });
      return;
    }
    if (!targetDir) {
      setFeedback({ type: 'error', text: 'Harap tentukan folder tujuan penyimpanan hasil.' });
      return;
    }
    if (!dateText) {
      setFeedback({ type: 'error', text: 'Harap tentukan tanggal baru untuk watermark.' });
      return;
    }
    if (list.length === 0) {
      setFeedback({ type: 'error', text: 'Belum ada folder aset yang dicentang.' });
      return;
    }
    const totalPhotos = list.reduce((sum, a) => sum + (a.photos?.length || 0), 0);
    setProcessing(true);
    setCancelRequested(false);
    cancelRequestedRef.current = false;
    batchRunIdRef.current = '';
    setProgressMsg(`${scopeLabel}Memproses ${list.length} folder (${totalPhotos} foto)...`);
    setFeedback(null);
    try {
      const payload = {
        sourceDir,
        targetDir,
        dateText,
        inputDate,
        timeMode,
        startTime,
        includeTime: timeMode !== 'none',
        detector,
        folders: list.map(a => ({
          relDir: a.relDir,
          category: a.category,
          photos: (a.photos || []).map(p => p.name)
        }))
      };
      const res = await fetch('/api/timemark/batch-update-date', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (res.ok && data.ok && data.started) {
        const startedRunId = typeof data.runId === 'string' ? data.runId.trim() : '';
        if (!startedRunId) {
          setProgressMsg('');
          setFeedback({
            type: 'error',
            text: `${scopeLabel}Status batch tidak dapat dipastikan: server memulai proses tanpa ID sesi. Pemantauan dihentikan; pekerjaan tidak dibatalkan otomatis.`,
          });
          if (typeof onProgress === 'function') {
            onProgress('timemark_batch', { running: false, current: 0, total: 0, percentage: 0 });
          }
          return;
        }
        batchRunIdRef.current = startedRunId;
        const activeRunId = startedRunId;
        setBatchProgress({ done: 0, total: data.total || totalPhotos, phase: 'starting_daemon' });
        setProgressMsg(`${scopeLabel}Menyiapkan backend AI...`);
        let finished = false;
        let consecutiveStatusFailures = 0;
        const stopUnknownStatus = (reason) => {
          setProgressMsg('');
          setFeedback({
            type: 'error',
            text: `${scopeLabel}Status batch tidak dapat dipastikan: ${reason} Pemantauan dihentikan; pekerjaan lain tidak dibatalkan maupun diadopsi.`,
          });
          if (typeof onProgress === 'function') {
            onProgress('timemark_batch', { running: false, current: 0, total: 0, percentage: 0 });
          }
        };
        while (!finished) {
          await new Promise(r => setTimeout(r, 700));
          let st = null;
          try {
            const stRes = await fetch('/api/timemark/batch-date-status');
            if (!stRes.ok) throw new Error(`HTTP ${stRes.status}`);
            try {
              st = await stRes.json();
            } catch {
              throw new Error('respons status tidak valid');
            }
            if (
              !st || typeof st !== 'object' || st.ok === false
              || typeof st.running !== 'boolean'
              || typeof st.runId !== 'string' || !st.runId.trim()
            ) {
              throw new Error('respons status tidak valid');
            }
          } catch (err) {
            consecutiveStatusFailures += 1;
            if (consecutiveStatusFailures >= BATCH_STATUS_MAX_FAILURES) {
              stopUnknownStatus(`gagal membaca status batch ${consecutiveStatusFailures} kali berturut-turut (${err?.message || 'kesalahan jaringan'}).`);
              break;
            }
            continue;
          }
          consecutiveStatusFailures = 0;
          if (st.runId !== activeRunId) {
            stopUnknownStatus('sesi batch aktif sudah berganti ke pekerjaan lain.');
            break;
          }
          const phase = st.phase || 'processing';
          const cancelPending = Boolean(st.cancelRequested) || cancelRequestedRef.current;
          const backend = st.resident || {};
          const bp = backend.phase;
          const tag = phase === 'starting_daemon'
            ? (bp === 'warming_up' ? 'Memanaskan model AI' : 'Menyiapkan worker AI')
            : (bp === 'cuda' ? 'CUDA aktif' : bp === 'cpu' ? 'CPU aktif'
              : (bp === 'unavailable' || bp === 'failed') ? 'Fallback lokal'
                : 'Menyiapkan backend AI');
          const reuse = backend.reused && phase !== 'starting_daemon' ? 'Reuse · ' : '';
          setBatchProgress({ done: st.done || 0, total: st.total || totalPhotos, phase });
          setProgressMsg(cancelPending
            ? `${scopeLabel}Menunggu batas foto aman: ${st.done || 0} / ${st.total || totalPhotos} foto`
            : `${scopeLabel}${reuse}${tag}: ${st.done || 0} / ${st.total || totalPhotos} foto (${st.currentFolder || '...'})`);
          if (typeof onProgress === 'function') {
            const done = Number(st.done || 0);
            const total = Number(st.total || totalPhotos || 0);
            onProgress('timemark_batch', {
              running: Boolean(st.running),
              current: done,
              total,
              percentage: total > 0 ? Math.min(100, Math.round(done / total * 100)) : 0,
            });
          }
          if (!st.running) {
            finished = true;
            await fetchPhotos(sourceDir, targetDir, true);
            if (st.processedPhotos > 0) {
              setPhotoViewOverrides({});
              setPhotoCoordsMap({});
            }
            const backendNote = backend.message ? ` — backend: ${backend.message}` : '';
            if (st.cancelled || st.phase === 'cancelled') {
              const cancelMsg = st.message || `Dibatalkan aman di batas foto: ${st.processedPhotos || 0}/${totalPhotos} foto selesai. Klik Terapkan lagi untuk mengulang.`;
              setFeedback({ type: 'error', text: scopeLabel + cancelMsg + backendNote });
            } else if (st.phase === 'error' || st.error) {
              setFeedback({ type: 'error', text: (st.error || st.message || 'Proses gagal.') + backendNote });
            } else {
              setFeedback({
                type: st.processedPhotos === totalPhotos ? 'success' : 'error',
                text: scopeLabel + (st.message || `${st.processedPhotos}/${totalPhotos} foto berhasil diproses.`) + backendNote
              });
            }
          }
        }
      } else if (res.ok && data.ok) {
        setFeedback({
          type: 'success',
          text: scopeLabel + (data.message || `Berhasil memperbarui tanggal pada ${data.processedFolders} folder!`)
        });
        fetchPhotos(sourceDir, targetDir, true);
      } else {
        setFeedback({ type: 'error', text: data.error || 'Gagal memproses pembaruan tanggal pada beberapa foto.' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Terjadi kesalahan sistem: ' + err.message });
    } finally {
      setProcessing(false);
      setProgressMsg('');
      setCancelRequested(false);
      cancelRequestedRef.current = false;
      batchRunIdRef.current = '';
      if (typeof onProgress === 'function') {
        onProgress('timemark_batch', { running: false, current: 0, total: 0, percentage: 0 });
      }
    }
  };

  const handleExecuteBatchUpdate = () => {
    if (selectedFoldersList.length === 0) {
      setFeedback({ type: 'error', text: 'Belum ada folder aset yang dicentang.' });
      return;
    }
    return runBatchUpdateForFolders(selectedFoldersList);
  };

  const handleProcessSingleAsset = async (asset) => {
    if (!asset) return;
    const key = getAssetKey(asset);
    setProcessingRel(key);
    try {
      await runBatchUpdateForFolders([asset], `Aset ${asset.detail || asset.identifier}: `);
    } finally {
      setProcessingRel(null);
    }
  };

  // Hapus objek/tanggal lama di belakang kotak (LaMa) untuk satu foto.
  const handleEraseBehindCard = async (asset, photo) => {
    if (!sourceDir || !targetDir) return;
    const targetKey = `${normalizeRel(asset.relDir)}/${photo.name}`;
    const lockKey = normalizeRel(targetKey);
    const lockOwner = photoWriteLocksRef.current.get(lockKey);
    if (lockOwner === 'erase') return;
    if (lockOwner) {
      setFeedback({ type: 'error', text: 'Foto ini sedang menyimpan perubahan lain. Tunggu sebentar lalu coba lagi.' });
      return;
    }
    const identity = `${sourceDir}|||${targetDir}`;
    const local = photoCoordsMap[targetKey] || photoCoordsMap[`${normalizeRel(asset.relDir)}|||${photo.name}`];
    const meta = photo.outputMeta || photo.meta || {};
    const xPos = local?.x ?? (Number.isFinite(Number(meta.xPos)) ? Number(meta.xPos) : DEFAULT_COORD.x);
    const yPos = local?.y ?? (Number.isFinite(Number(meta.yPos)) ? Number(meta.yPos) : DEFAULT_COORD.y);
    const draftDate = photoDateDrafts[makePhotoKey(asset, photo)]?.dateText || photoDateDrafts[targetKey]?.dateText;
    const effText = draftDate || meta.dateText || dateText || '';
    photoWriteLocksRef.current.set(lockKey, 'erase');
    setErasingFor(targetKey, true);
    try {
      const res = await fetch('/api/timemark/manual-edit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sourceDir,
          targetDir,
          rawRelPath: targetKey,
          archive: true,
          dateText: effText,
          xPos: Number(xPos),
          yPos: Number(yPos),
          applyToFolder: false,
          detector: 'paddle_ocr',
          eraseBehindBox: true,
          bakeStamp: false,
          saveOnly: true,
          processImmediately: false,
        })
      });
      const data = await res.json();
      if (identity !== galleryIdentityRef.current) return;
      if (res.ok && data.ok) {
        const fname = photo.name;
        const respMeta = (data.meta && data.meta[fname]) || {};
        const upd = {
          x: Number(respMeta.xPos ?? xPos),
          y: Number(respMeta.yPos ?? yPos),
          ts: Date.now(),
          dateText: respMeta.dateText || effText,
          meta: respMeta,
          updatedAt: respMeta.updatedAt,
          outputUrl: data.outputUrl || null,
          cleanUrl: data.cleanUrl || null,
          hasClean: data.hasClean,
          baked: data.baked
        };
        localPhotoUpdatesRef.current[targetKey] = upd;
        setAssets(prev => prev.map(a => {
          if (normalizeRel(a.relDir) !== normalizeRel(asset.relDir)) return a;
          return {
            ...a,
            photos: (a.photos || []).map(p => (p.name === fname ? applyPhotoUpdate(p, upd) : p))
          };
        }));
        setFeedback({ type: 'success', text: `Area belakang tanggal pada ${asset.detail || asset.identifier}/${photo.name} dihapus.` });
      } else {
        setFeedback({ type: 'error', text: data.error || 'Gagal menghapus area tanggal.' });
      }
    } catch (err) {
      if (identity === galleryIdentityRef.current) {
        setFeedback({ type: 'error', text: 'Galat hapus LaMa GPU: ' + err.message });
      }
    } finally {
      if (photoWriteLocksRef.current.get(lockKey) === 'erase') photoWriteLocksRef.current.delete(lockKey);
      setErasingFor(targetKey, false);
    }
  };

  // Tempel Tanggal ke JPG: tindakan fisik terpisah dengan konfirmasi lokasi + cakupan.
  const openBakeModal = (scopeOverride) => {
    if (!sourceDir || !targetDir) {
      setFeedback({ type: 'error', text: 'Folder sumber & tujuan wajib diisi sebelum menempel tanggal.' });
      return;
    }
    const defaultScope = scopeOverride || (applyScope === 'folder' ? 'folder' : 'photo');
    setBakeModal({ scope: defaultScope });
  };

  const executeBake = async (scope) => {
    if (!sourceDir || !targetDir) {
      setFeedback({ type: 'error', text: 'Folder sumber & tujuan wajib diisi sebelum menempel tanggal.' });
      return;
    }
    setBakeModal(null);
    if (scope === 'photo') {
      if (!activeEntry) {
        setFeedback({ type: 'error', text: 'Tidak ada foto aktif untuk ditempel tanggalnya.' });
        return;
      }
      const lockKey = normalizeRel(activeEntry.coordKey);
      if (photoWriteLocksRef.current.has(lockKey)) {
        setFeedback({ type: 'error', text: 'Foto ini sedang diproses aksi lain.' });
        return;
      }
      const coords = getEntryCoord(activeEntry);
      const dateVal = getEntryDateText(activeEntry).trim();
      if (!dateVal) {
        setFeedback({ type: 'error', text: 'Teks tanggal watermark tidak boleh kosong.' });
        return;
      }
      photoWriteLocksRef.current.set(lockKey, 'save');
      setBakingRel(activeEntry.key);
      try {
        const res = await fetch('/api/timemark/manual-edit', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            sourceDir,
            targetDir,
            rawRelPath: activeEntry.coordKey,
            archive: true,
            dateText: dateVal,
            xPos: Number(coords.x),
            yPos: Number(coords.y),
            detector,
            applyToFolder: false,
            eraseBehindBox: false,
            bakeStamp: true,
            saveOnly: false,
            processImmediately: false
          })
        });
        const data = await res.json();
        if (res.ok && data.ok) {
          applySaveResponse(activeEntry.coordKey, data, {
            xPos: coords.x,
            yPos: coords.y,
            dateText: dateVal,
            relDir: activeEntry.relDir,
            fname: activeEntry.photo.name
          });
          setFeedback({ type: 'success', text: data.message || `Tanggal ditempel permanen ke JPG ${activeEntry.photo.name}.` });
        } else {
          setFeedback({ type: 'error', text: data.error || 'Gagal menempelkan tanggal ke JPG fisik.' });
        }
      } catch (err) {
        setFeedback({ type: 'error', text: 'Galat tempel tanggal: ' + err.message });
      } finally {
        photoWriteLocksRef.current.delete(lockKey);
        setBakingRel(null);
      }
      return;
    }

    // Satu folder / folder tercentang memakai bake-stamp archive.
    let relPaths = [];
    if (scope === 'batch') {
      if (selectedFoldersList.length === 0) {
        setFeedback({ type: 'error', text: 'Pilih minimal 1 folder untuk ditempel tanggalnya.' });
        return;
      }
      relPaths = selectedFoldersList.map(a => a.relDir);
    } else if (activeEntry) {
      relPaths = [activeEntry.asset.relDir];
    }
    if (!relPaths.length) {
      setFeedback({ type: 'error', text: 'Tidak ada folder aktif untuk ditempel tanggalnya.' });
      return;
    }
    const isBatch = scope === 'batch';
    if (isBatch) setBatchBaking(true);
    else setBakingRel(activeEntry.key);
    try {
      const res = await fetch('/api/timemark/bake-stamp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ archive: true, sourceDir, targetDir, assetRelPaths: relPaths })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        await fetchPhotos(sourceDir, targetDir, true);
        if (Number(data.stampedCount || 0) > 0) {
          setFeedback({ type: 'success', text: data.message || `Tanggal berhasil ditempel ke ${data.stampedCount} foto JPG fisik.` });
        } else {
          setFeedback({ type: 'error', text: data.message || 'Tidak ada foto yang tertempel. Proses folder terpilih terlebih dahulu.' });
        }
      } else {
        setFeedback({ type: 'error', text: data.error || 'Gagal menempelkan tanggal ke JPG fisik.' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat tempel tanggal: ' + err.message });
    } finally {
      if (isBatch) setBatchBaking(false);
      else setBakingRel(null);
    }
  };

  const activeAssetKey = activeEntry ? getAssetKey(activeEntry.asset) : '';
  const activeChecked = activeAssetKey ? selectedFolderRels.has(activeAssetKey) : false;
  const compareLabel = compareMode === 'raw' ? 'Asli' : compareMode === 'both' ? 'Bandingkan' : 'Edit';
  const bakeScopeLabel = bakeModal?.scope === 'batch'
    ? `Folder tercentang (${selectedFoldersList.length})`
    : bakeModal?.scope === 'folder'
      ? `Satu folder (${activeEntry?.asset.relDir || '-'})`
      : `Foto ini (${activeEntry?.coordKey || '-'})`;
  const bakeLocations = bakeModal?.scope === 'batch'
    ? selectedFoldersList.map(a => `${targetDir}\\${a.relDir}`)
    : bakeModal?.scope === 'folder'
      ? [`${targetDir}\\${activeEntry?.asset.relDir || ''}`]
      : [`${targetDir}\\${activeEntry?.coordKey || ''}`];

  const renderOverlay = (entry, coord) => (
    <div
      className="inline-timemark-box bdStampBox"
      draggable={false}
      onDragStart={(e) => { e.preventDefault(); e.stopPropagation(); }}
      onPointerDown={(e) => handleOverlayPointerDown(e, entry)}
      title="Tahan dan geser untuk memindahkan tanggal, atau klik untuk edit presisi"
      style={{
        position: 'absolute',
        top: `${(coord.y / 300) * 100}%`,
        left: `${(coord.x / 300) * 100}%`,
        minWidth: '32%',
        maxWidth: '92%',
        border: '1.5px solid #10b981',
        background: 'rgba(16, 185, 129, 0.22)',
        color: '#fff',
        padding: '1px 4px',
        borderRadius: '3px',
        cursor: 'grab',
        zIndex: 25,
        display: 'flex',
        alignItems: 'flex-start',
        userSelect: 'none',
        touchAction: 'none',
        boxSizing: 'border-box',
        overflow: 'hidden',
        whiteSpace: 'nowrap',
        fontFamily: '"Roboto", "Segoe UI", sans-serif',
        fontSize: 'clamp(9px, calc(7px + 0.2vw), 12px)',
        fontWeight: 700,
        textShadow: '0 1px 2px rgba(0,0,0,0.95)',
      }}
    >
      <span style={{ pointerEvents: 'none', overflow: 'hidden', textOverflow: 'ellipsis' }}>{dateText || 'Tanggal'}</span>
    </div>
  );

  return (
    <div className="bdShell" style={{ flex: 1, minHeight: 0 }}>
      {/* Toolbar: Editor/Galeri + perbandingan + opsi lanjutan */}
      <div className="bdToolbar">
        <div className="bdToolbarGroup group">
          <button id="bdTabEditor" type="button" aria-pressed={viewMode === 'editor'} onClick={() => setViewMode('editor')}>Editor</button>
          <button id="bdTabGaleri" type="button" aria-pressed={viewMode === 'gallery'} onClick={() => setViewMode('gallery')}>Galeri</button>
        </div>
        <div className="bdToolbarGroup group">
          <button id="bdCmpAsli" type="button" aria-pressed={compareMode === 'raw'} onClick={() => setCompareMode('raw')}>Asli</button>
          <button id="bdCmpEdit" type="button" aria-pressed={compareMode === 'edit'} onClick={() => setCompareMode('edit')}>Edit</button>
          <button id="bdCmpBanding" type="button" aria-pressed={compareMode === 'both'} onClick={() => setCompareMode('both')}>Bandingkan</button>
        </div>
        <span className="spacer" />
        <button id="bdAdvancedToggle" type="button" className="bdAdvToggle" aria-expanded={showAdvanced} onClick={() => setShowAdvanced(v => !v)}>Opsi lanjutan</button>
      </div>

      {/* Filter lokal (tanpa scan ulang) */}
      <div className="bdFilters">
        <div className="row">
          <input id="bdSearch" type="search" placeholder="Cari aset / subfolder..." value={searchQuery} onChange={e => setSearchQuery(e.target.value)} />
          <select id="bdStation" value={selectedStation} onChange={e => setSelectedStation(e.target.value)}>
            <option value="">Semua Stasiun</option>
            {uniqueStations.map(stn => <option key={stn} value={stn}>{stn}</option>)}
          </select>
          <select id="bdCategory" value={selectedCategory} onChange={e => setSelectedCategory(e.target.value)}>
            <option value="">Semua Kategori</option>
            {uniqueCategories.map(cat => <option key={cat.key} value={cat.key}>{cat.label}</option>)}
          </select>
          <select id="bdStatus" value={selectedStatus} onChange={e => setSelectedStatus(e.target.value)}>
            <option value="">Semua Status</option>
            <option value="ocrfailed">Gagal Ocr</option>
          </select>
          <select id="bdPageSize" value={pageSize} onChange={e => { setPageSize(Number(e.target.value)); setCurrentPage(1); }}>
            <option value={15}>15 per hal</option>
            <option value={30}>30 per hal</option>
            <option value={50}>50 per hal</option>
            <option value={100}>100 per hal</option>
          </select>
          <button id="bdSelectAll" type="button" onClick={handleSelectAllFiltered}>Centang Semua ({filteredAssets.length})</button>
          <button id="bdDeselectAll" type="button" onClick={handleDeselectAll} disabled={selectedFolderRels.size === 0}>Batal Pilihan</button>
          <span id="bdCount" className="note">{filteredAssets.length} folder · {allPhotos.length} foto · {selectedFoldersList.length} dipilih</span>
        </div>
        {showAdvanced && (
          <div className="row">
            <label className="note bdCardSizeLabel">Ukuran kartu
              <select id="bdCardSize" value={cardSize} onChange={e => setCardSize(e.target.value)}>
                <option value="standar">Standar</option>
                <option value="besar">Besar</option>
                <option value="ekstra">Ekstra</option>
              </select>
            </label>
            <button type="button" onClick={() => openBakeModal('batch')} disabled={selectedFoldersList.length === 0 || processing || batchBaking}>Tempel Tanggal JPG (batch terpilih)</button>
            <button type="button" onClick={() => fetchPhotos(sourceDir, targetDir, true)} disabled={loading || !sourceDir}>Refresh</button>
          </div>
        )}
      </div>

      {feedback && (
        <div className={`bdFeedback ${feedback.type === 'error' ? 'error' : 'success'}`} role="status">
          <span>{feedback.text}</span>
          <button type="button" onClick={() => setFeedback(null)} style={{ marginLeft: 8, background: 'transparent', border: 0 }}>Tutup</button>
        </div>
      )}
      {processing && (
        <div className="bdFeedback success" role="status">
          <span>{progressMsg || 'Memproses...'}</span>
          {batchProgress.total > 0 ? <span> · {batchProgress.done}/{batchProgress.total}</span> : null}
          <button
            id="bdCancelBatch"
            type="button"
            className="bdCancelBatch"
            disabled={cancelRequested || !batchRunIdRef.current}
            onClick={handleCancelBatch}
          >
            {cancelRequested ? 'Menunggu batas aman...' : 'Batalkan batch'}
          </button>
        </div>
      )}

      <div className="bdWorkspace">
        <div className="bdView">
          {/* Sumber foto bebas: input manual + Explorer internal + scan */}
          <div className="bdEditorActions bdFolderRow">
            <span className="bdFolderChip" title={sourceDir}>
              <b>Sumber foto</b>
              <input id="bdSourceInput" type="text" placeholder="Pilih folder foto sumber..." value={sourceDir}
                disabled={loading || processing}
                onChange={e => { setSourceDir(e.target.value); }}
                onKeyDown={e => { if (e.key === 'Enter') fetchPhotos(); }} />
            </span>
            <button id="bdPickSource" type="button" disabled={loading || processing} onClick={() => handlePickFolder(null, true)}>Pilih...</button>
            <button id="bdScanBtn" type="button" disabled={loading || !sourceDir || processing} onClick={() => fetchPhotos(sourceDir, targetDir, true)}>{loading ? 'Memindai...' : 'Scan Subfolder'}</button>
            <button id="bdRefreshBtn" type="button" disabled={loading || !sourceDir || processing} onClick={() => fetchPhotos(sourceDir, targetDir, true)}>Refresh</button>
            <small className="note">Termasuk subfolder</small>
          </div>

          {loading && <div className="bdLoading">Memindai foto di folder sumber dan subfoldernya...</div>}
          {!loading && filteredAssets.length === 0 && (
            <div className="hint">{assets.length === 0 ? 'Belum ada foto yang terdeteksi. Pilih folder yang berisi foto atau subfolder foto.' : 'Tidak ada folder aset yang cocok dengan filter pencarian.'}</div>
          )}

          {!loading && viewMode === 'editor' && activeEntry && (
            <>
              <div className="row bdFrameHeader">
                <h2>{activeEntry.photo.name}</h2>
                <small>{activeEntry.asset.station} / {activeEntry.asset.category} / {activeEntry.asset.detail || activeEntry.asset.identifier} · {activeEntry.relDir}</small>
                <span className="spacer" />
                <small id="bdPhotoIndex">{activeIdx + 1} / {allPhotos.length}</small>
                <button id="bdPrev" type="button" onClick={() => {
                  if (!allPhotos.length) return;
                  const i = (activeIdx - 1 + allPhotos.length) % allPhotos.length;
                  setActiveKey(allPhotos[i].key);
                }}>‹</button>
                <button id="bdNext" type="button" onClick={() => {
                  if (!allPhotos.length) return;
                  const i = (activeIdx + 1) % allPhotos.length;
                  setActiveKey(allPhotos[i].key);
                }}>›</button>
                <label className="bdSelectAll">
                  <input type="checkbox" checked={activeChecked} onChange={() => toggleFolderSelection(activeAssetKey)} />
                  Pilih folder
                </label>
              </div>

              <div className="row bdEditorPhotos bdEditorPhotos">
                {compareMode === 'both' ? (
                  <div className="bdCompare">
                    <div className="bdPhotoCol">
                      <small>Asli</small>
                      <PhotoStage src={activeRawUrl} alt={`Asli ${activeEntry.photo.name}`} />
                    </div>
                    <div className="bdPhotoCol">
                      <small>Hasil edit</small>
                      <PhotoStage src={activeHasOut ? `${activeOutUrl}${activeOutUrl.includes('?') ? '&' : '?'}_v=${activeOutVersion}` : activeRawUrl} alt={`Hasil edit ${activeEntry.photo.name}`}
                        imgProps={{ draggable: false }}>
                        {activeHasOut && !activeIsBaked && renderOverlay(activeEntry, activeCoord)}
                      </PhotoStage>
                      {!activeHasOut && <small className="warn">Belum diproses ke folder tujuan (04). Gunakan tombol Ekspor / Proses Timemark di panel kanan untuk ekspor.</small>}
                    </div>
                  </div>
                ) : compareMode === 'raw' ? (
                  <PhotoStage src={activeRawUrl} alt={`Asli ${activeEntry.photo.name}`} />
                ) : (
                  <div className="bdPhotoCol" style={{ width: '100%' }}>
                    {!activeHasOut && <small className="warn">Belum diproses ke folder tujuan (04). Gunakan tombol Ekspor / Proses Timemark di panel kanan untuk ekspor.</small>}
                    <PhotoStage src={activeHasOut ? `${activeOutUrl}${activeOutUrl.includes('?') ? '&' : '?'}_v=${activeOutVersion}` : activeRawUrl}
                      alt={`Hasil edit ${activeEntry.photo.name}`}
                      imgProps={{ draggable: false }}
                      containerProps={{ onClick: () => { if (!activeHasOut) setEditingModal({ asset: activeEntry.asset, photo: activeEntry.photo }); } }}>
                      {activeHasOut && !activeIsBaked && renderOverlay(activeEntry, activeCoord)}
                    </PhotoStage>
                  </div>
                )}
              </div>

              <div className="bdEditorActions bdEditorActions">
                <button id="bdErasePhoto" type="button" disabled={!activeHasOut || Boolean(erasingKeys[activeEntry.coordKey])} onClick={() => handleEraseBehindCard(activeEntry.asset, activeEntry.photo)}>
                  {erasingKeys[activeEntry.coordKey] ? 'Menghapus...' : 'Hapus'}
                </button>
                <button id="bdEditModal" type="button" onClick={() => setEditingModal({ asset: activeEntry.asset, photo: activeEntry.photo })}>Edit</button>
                <button id="bdZoomPhoto" type="button" disabled={!(activeOutUrl || activeRawUrl)} onClick={() => {
                  const showEdited = compareMode !== 'raw' && activeHasOut;
                  const zoomUrl = showEdited ? activeOutUrl : activeRawUrl;
                  if (zoomUrl) setPreviewPhoto({
                    url: zoomUrl,
                    name: activeEntry.photo.name,
                    title: `Perbesar (${showEdited ? 'Editan 04' : 'Mentah 03'}): ${activeEntry.asset.station} / ${activeEntry.asset.category} / ${activeEntry.asset.detail || activeEntry.asset.identifier} — ${activeEntry.photo.name}`,
                    ...(showEdited && !activeIsBaked && dateText ? { overlayText: dateText, overlayX: activeCoord.x, overlayY: activeCoord.y } : {})
                  });
                }}>Perbesar</button>
              </div>

              {/* Filmstrip semua foto terfilter; nama sama di folder berbeda tetap dibedakan */}
              <div className="bdStrip" id="bdFilmstrip">
                {allPhotos.map(entry => {
                  const m = entry.photo.outputMeta || entry.photo.meta || {};
                  const isBaked = Boolean(m.baked);
                  const outU = isBaked ? entry.photo.outputUrl : (entry.photo.cleanUrl || entry.photo.outputUrl);
                  const hasOut = Boolean(entry.photo.hasOutput && outU);
                  const showSrc = compareMode === 'raw' ? (entry.photo.rawUrl || entry.photo.url) : (hasOut ? outU : (entry.photo.rawUrl || entry.photo.url));
                  return (
                    <button key={entry.key} type="button" className={`bdThumb ${entry.key === activeKeyResolved ? 'active' : ''}`} onClick={() => setActiveKey(entry.key)} title={`${entry.relDir}/${entry.photo.name}`}>
                      <span className="bdThumbImg">
                        {showSrc ? <img src={showSrc} alt={entry.photo.name} loading="lazy" /> : <span className="bdThumbEmpty">-</span>}
                      </span>
                      <span className="bdThumbCaption">{entry.photo.name} · {entry.relDir}</span>
                    </button>
                  );
                })}
              </div>
            </>
          )}

          {!loading && viewMode === 'gallery' && filteredAssets.length > 0 && (
            <>
              <div className="row">
                <span className="note">Menampilkan <b>{paginatedAssets.length}</b> dari <b>{filteredAssets.length}</b> folder aset</span>
                <span className="spacer" />
                {totalPages > 1 && (
                  <>
                    <button id="bdPagePrev" type="button" disabled={currentPage === 1} onClick={() => setCurrentPage(p => Math.max(1, p - 1))}>‹ Sebelumnya</button>
                    <span id="bdPageInfo">Hal {currentPage} / {totalPages}</span>
                    <button id="bdPageNext" type="button" disabled={currentPage === totalPages} onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}>Selanjutnya ›</button>
                  </>
                )}
              </div>
              {paginatedAssets.map(asset => {
                const aKey = getAssetKey(asset);
                const isChecked = selectedFolderRels.has(aKey);
                const photos = asset.photos || [];
                const outputCount = photos.filter(p => p.hasOutput).length;
                const isRowProcessing = processingRel === aKey;
                return (
                  <div key={aKey} className="bdAssetBlock">
                    <div className="row bdAssetHeader">
                      <input type="checkbox" checked={isChecked} onChange={() => toggleFolderSelection(aKey)} aria-label={`Pilih aset ${asset.detail || asset.identifier}`} />
                      <b>{asset.station} / {asset.category} / {asset.detail || asset.identifier}</b>
                      <small>{outputCount}/{photos.length} output · {asset.relDir}{asset.tim ? ` · ${asset.tim}` : ''}</small>
                      <span className="spacer" />
                      <button type="button" onClick={() => handleProcessSingleAsset(asset)} disabled={isRowProcessing || processing || photos.length === 0}>{isRowProcessing ? 'Memproses...' : 'Proses Timemark'}</button>
                      <button type="button" onClick={() => openBakeModal('folder')} disabled={isRowProcessing || processing || !photos.length}>Tempel Tanggal</button>
                      <button type="button" onClick={() => {
                        const firstPhoto = photos.find(p => p.name === '0.jpg') || photos[0];
                        if (firstPhoto) setEditingModal({ asset, photo: firstPhoto });
                      }}>Edit Timemark</button>
                    </div>
                    <div className="bdPhotoGrid" style={{ '--bd-card-min': cardSize === 'standar' ? '150px' : cardSize === 'ekstra' ? '280px' : '200px' }}>
                      {photos.map(p => {
                        const key = makePhotoKey(asset, p);
                        const m = p.outputMeta || p.meta || {};
                        const isBaked = Boolean(m.baked);
                        const outU = isBaked ? p.outputUrl : (p.cleanUrl || p.outputUrl);
                        const hasOut = Boolean(p.hasOutput && outU);
                        const coordKey = `${normalizeRel(asset.relDir)}/${p.name}`;
                        const override = photoViewOverrides[coordKey];
                        const showRaw = override ? override === 'raw' : compareMode === 'raw';
                        const showSrc = showRaw ? (p.rawUrl || p.url) : (hasOut ? outU : (p.rawUrl || p.url));
                        const ocrFailed = Boolean(m.ocrFailed);
                        return (
                          <div key={p.name} className="bdPhotoCard" data-photo={p.name}>
                            <button type="button" className="bdPhotoPick" onClick={() => { setActiveKey(key); setViewMode('editor'); }} title={`Edit ${p.name}`}>
                              {showSrc ? <img src={showSrc} alt={p.name} loading="lazy" /> : <span className="bdThumbEmpty">Foto belum tersedia</span>}
                            </button>
                            <span className="bdThumbCaption">{p.name}</span>
                            <small>{hasOut ? 'Output 04' : 'Belum output'}{isBaked ? ' · baked' : ''}{ocrFailed ? ' · gagal OCR' : ''}</small>
                            <div className="row bdCardActions">
                              <button type="button" aria-pressed={showRaw} title="Tampilkan foto asli (03)" onClick={() => setPhotoViewOverrides(prev => ({ ...prev, [coordKey]: 'raw' }))}>03</button>
                              <button type="button" aria-pressed={!showRaw && hasOut} disabled={!hasOut} title="Tampilkan hasil edit (04)" onClick={() => setPhotoViewOverrides(prev => ({ ...prev, [coordKey]: 'edited' }))}>04</button>
                              <button type="button" onClick={() => handleEraseBehindCard(asset, p)} disabled={!hasOut || Boolean(erasingKeys[coordKey])}>{erasingKeys[coordKey] ? '...' : 'Hapus'}</button>
                              <button type="button" onClick={() => setEditingModal({ asset, photo: p })}>Edit</button>
                              <button type="button" onClick={() => {
                                const zoomUrl = showRaw ? (p.rawUrl || p.url) : (outU || p.rawUrl || p.url);
                                if (zoomUrl) setPreviewPhoto({ url: zoomUrl, name: p.name, title: `${asset.station} / ${asset.category} / ${asset.detail || asset.identifier} — ${p.name}` });
                              }}>Perbesar</button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </>
          )}
        </div>

        {/* Panel kanan: tanggal, posisi 300x300, cakupan, folder hasil */}
        <aside className="bdSide">
          <h3>Tanggal foto</h3>
          {activeEntry ? (
            <div className="stack bdSideInfo">
              <small>{activeEntry.asset.detail || activeEntry.asset.identifier} · {activeEntry.photo.name}</small>
              <small>{dateText || 'Belum ada tanggal'}</small>
            </div>
          ) : (
            <small>Pilih foto untuk mengedit.</small>
          )}

          <label className="stack">
            <span>Tanggal baru</span>
            <input id="bdDateInput" type="date" value={inputDate} onChange={handleDateInputChange} disabled={processing} />
          </label>
          {showAdvanced && (
            <div className="stack">
              <label className="stack">
                <span>Teks watermark</span>
                <input id="bdDateText" type="text" value={dateText} onChange={e => handleDateTextChange(e.target.value)} placeholder="Misal: Selasa, Okt 20 2026" />
              </label>
              <label className="stack">
                <span>Jam watermark</span>
                <select id="bdTimeMode" value={timeMode} onChange={e => setTimeMode(e.target.value)}>
                  <option value="auto">Jam Otomatis (06:00–18:00)</option>
                  <option value="fixed">Jam Tetap (Sama Semua)</option>
                  <option value="none">Tanpa Jam (Tanggal Saja)</option>
                </select>
              </label>
              {timeMode !== 'none' && (
                <label className="stack">
                  <span>Mulai</span>
                  <input id="bdStartTime" type="time" value={startTime} onChange={e => setStartTime(e.target.value)} />
                </label>
              )}
              <label className="stack">
                <span>Mesin detektor</span>
                <select id="bdDetector" value={detector} onChange={e => setDetector(e.target.value)}>
                  <option value="paddle_ocr">LaMa AI GPU (Hapus Teks Lama + Tulis Baru)</option>
                  <option value="google_vision">Google Vision AI (Inpainting Bersih)</option>
                  <option value="timpa_tanggal">Timpa Tanggal (OCR + Box)</option>
                </select>
              </label>
            </div>
          )}

          <div className="stack">
            <label className="ranges" htmlFor="bdRangeX">
              <span>X</span>
              <input id="bdRangeX" type="range" min="0" max="100" value={coordToPct(activeCoord.x)}
                disabled={!activeEntry}
                onChange={e => {
                  if (!activeEntry) return;
                  const next = { x: pctToCoord(e.target.value), y: activeCoord.y };
                  updatePhotoLocalPos(activeEntry.coordKey, next);
                }} />
              <output>{coordToPct(activeCoord.x)}%</output>
            </label>
            <label className="ranges" htmlFor="bdRangeY">
              <span>Y</span>
              <input id="bdRangeY" type="range" min="0" max="100" value={coordToPct(activeCoord.y)}
                disabled={!activeEntry}
                onChange={e => {
                  if (!activeEntry) return;
                  const next = { x: activeCoord.x, y: pctToCoord(e.target.value) };
                  updatePhotoLocalPos(activeEntry.coordKey, next);
                }} />
              <output>{coordToPct(activeCoord.y)}%</output>
            </label>
            <button id="bdResetPos" type="button" disabled={!activeEntry}
              onClick={() => {
                if (!activeEntry) return;
                updatePhotoLocalPos(activeEntry.coordKey, RESET_COORD);
                updateLastTimemarkPos(RESET_COORD);
              }}>Atur ulang posisi</button>
          </div>

          <div className="group bdScopeGroup">
            <button id="bdScopePhoto" type="button" aria-pressed={applyScope === 'photo'} onClick={() => setApplyScope('photo')}>Foto ini</button>
            <button id="bdScopeFolder" type="button" aria-pressed={applyScope === 'folder'} onClick={() => setApplyScope('folder')}>Satu folder</button>
          </div>

          <div className="stack bdSideInfo bdTargetBox">
            <div className="row">
              <b>Simpan hasil foto</b>
              <span className="spacer" />
              <button id="bdPickTarget" type="button" disabled={loading || processing} onClick={() => handlePickFolder(null, false)}>Pilih...</button>
            </div>
            <small>{customTargetDir ? 'Manual' : 'Otomatis'}</small>
            <input id="bdTargetInput" type="text" value={targetDir}
              disabled={loading || processing}
              onChange={e => { setTargetDir(e.target.value); }}
              onKeyDown={e => { if (e.key === 'Enter') fetchPhotos(); }} />
            <small>Struktur subfolder dipertahankan.</small>
            {activeEntry && <small className="bdExample">Contoh hasil: {`${targetDir}\\${activeEntry.coordKey}`}</small>}
          </div>

          {saveBlockedMissingOutput && (
            <div className="hint bdMissingOutput" role="note">
              <small>
                {applyScope === 'folder'
                  ? 'Sebagian foto di folder ini belum memiliki hasil edit. Simpan Virtual Layer folder tidak dijalankan agar tidak sukses parsial.'
                  : 'Hasil edit foto ini belum tersedia. Simpan Virtual Layer menunggu hasil ekspor.'}
              </small>
              <button
                id="bdExportMissing"
                type="button"
                disabled={processing || loading}
                onClick={() => handleProcessSingleAsset(activeEntry.asset)}
              >
                Ekspor / Proses Timemark folder ini
              </button>
            </div>
          )}

          <button id="bdSaveChange" type="button" className="primary"
            disabled={!activeEntry || savingPhoto || processing || !targetDir || saveBlockedMissingOutput}
            title={saveBlockedMissingOutput ? 'Ekspor hasil edit terlebih dahulu sebelum menyimpan Virtual Layer' : undefined}
            onClick={handleSaveActive}>
            {savingPhoto ? 'Menyimpan...' : applyScope === 'folder' ? 'Simpan perubahan (satu folder)' : 'Simpan perubahan'}
          </button>

          <hr />
          <div className="stack bdBatchBox">
            <small><b>{selectedFoldersList.length} folder</b> ({totalSelectedPhotos} foto) tercentang</small>
            <button id="bdApplyBatch" type="button" disabled={selectedFoldersList.length === 0 || processing || !dateText} onClick={handleExecuteBatchUpdate}>
              {processing ? 'Memproses...' : `Terapkan ke ${selectedFoldersList.length} folder (${totalSelectedPhotos} foto)`}
            </button>
            <button id="bdBakeBatch" type="button" disabled={selectedFoldersList.length === 0 || processing || batchBaking} onClick={() => openBakeModal('batch')}>
              {batchBaking ? 'Menempel ke JPG...' : 'Tempel Tanggal ke JPG (tercentang)'}
            </button>
          </div>
          {selectedFoldersList.length > 0 && (
            <div className="stack bdSelectedList">
              {selectedFoldersList.map(item => (
                <div key={getAssetKey(item)} className="entry">
                  <span className="grow">
                    <b>{item.station} / {item.category} / {item.detail || item.identifier}</b>
                    <br /><small>{item.photos?.length || 0} foto · {item.relDir}</small>
                  </span>
                  <button type="button" title="Hapus dari pilihan" onClick={() => toggleFolderSelection(getAssetKey(item))}>x</button>
                </div>
              ))}
            </div>
          )}
        </aside>
      </div>

      {/* Footer Virtual Layer + aksi fisik terpisah */}
      <div className="bdToolbar bdFooter">
        <span className="note">Virtual Layer · Foto asli tetap utuh</span>
        <span className="note">{compareLabel} · {targetDir || 'folder hasil belum dipilih'}</span>
        <span className="spacer" />
        <button id="bdBakeJpg" type="button" disabled={!activeEntry && selectedFoldersList.length === 0 || processing || batchBaking} onClick={() => openBakeModal(null)}>
          Tempel Tanggal ke JPG
        </button>
      </div>

      {/* Modal konfirmasi Tempel Tanggal ke JPG: lokasi + cakupan jelas */}
      {bakeModal && (
        <div className="bdModalOverlay" role="dialog" aria-modal="true" aria-label="Konfirmasi Tempel Tanggal ke JPG" onClick={() => setBakeModal(null)}>
          <div className="bdModal" onClick={e => e.stopPropagation()}>
            <div className="row">
              <h2>Tempel Tanggal ke JPG</h2>
              <span className="spacer" />
              <button id="bdBakeCancelX" type="button" onClick={() => setBakeModal(null)}>x</button>
            </div>
            <p className="note">Tindakan ini mencetak tanggal secara permanen pada JPG hasil. Periksa lokasi dan cakupan sebelum melanjutkan.</p>
            <div className="group bdBakeScope">
              <button id="bdBakeScopePhoto" type="button" disabled={!activeEntry} aria-pressed={bakeModal.scope === 'photo'} onClick={() => setBakeModal({ scope: 'photo' })}>Foto ini</button>
              <button id="bdBakeScopeFolder" type="button" disabled={!activeEntry} aria-pressed={bakeModal.scope === 'folder'} onClick={() => setBakeModal({ scope: 'folder' })}>Satu folder</button>
              <button id="bdBakeScopeBatch" type="button" disabled={selectedFoldersList.length === 0} aria-pressed={bakeModal.scope === 'batch'} onClick={() => setBakeModal({ scope: 'batch' })}>Folder tercentang ({selectedFoldersList.length})</button>
            </div>
            <div className="hint bdBakeInfo">
              <div><b>Cakupan:</b> <span id="bdBakeScopeLabel">{bakeScopeLabel}</span></div>
              <div><b>Sumber:</b> <span>{sourceDir}</span></div>
              <div><b>Lokasi hasil:</b></div>
              <div id="bdBakeLocations" className="note">
                {bakeLocations.map((loc, i) => <div key={i}>{loc}</div>)}
              </div>
            </div>
            <div className="row">
              <button id="bdBakeCancel" type="button" onClick={() => setBakeModal(null)}>Batal</button>
              <span className="spacer" />
              <button id="bdBakeConfirm" type="button" className="primary" onClick={() => executeBake(bakeModal.scope)}>Tempel Tanggal ke JPG</button>
            </div>
          </div>
        </div>
      )}

      {/* Fullscreen preview */}
      {previewPhoto && (
        <div className="bdModalOverlay" onClick={() => setPreviewPhoto(null)}>
          <div className="bdModal bdPreviewModal" onClick={e => e.stopPropagation()}>
            <div className="row">
              <b>{previewPhoto.title}</b>
              <span className="spacer" />
              <button type="button" onClick={() => setPreviewPhoto(null)}>x</button>
            </div>
            <div className="bdPreviewImgWrap">
              <div style={{ position: 'relative', display: 'inline-block', lineHeight: 0 }}>
                <img src={previewPhoto.url} alt={previewPhoto.name} style={{ maxWidth: '100%', maxHeight: '78vh', objectFit: 'contain' }} />
                {previewPhoto.overlayText ? (
                  <div style={{
                    position: 'absolute',
                    top: `${((previewPhoto.overlayY ?? 220) / 300) * 100}%`,
                    left: `${((previewPhoto.overlayX ?? 14) / 300) * 100}%`,
                    minWidth: '32%', maxWidth: '92%', padding: '1px 4px',
                    border: '1.5px solid #10b981', background: 'rgba(16, 185, 129, 0.22)',
                    borderRadius: '3px', color: '#fff', fontWeight: 700,
                    fontSize: 'clamp(9px, calc(7px + 0.2vw), 12px)', lineHeight: 1.25, minHeight: '16px',
                    whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                    pointerEvents: 'none', boxSizing: 'border-box'
                  }}>{previewPhoto.overlayText}</div>
                ) : null}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Interactive Timemark Editor Modal */}
      {editingModal && (
        <BatchTimemarkEditorModal
          isOpen={Boolean(editingModal)}
          onClose={() => setEditingModal(null)}
          asset={editingModal.asset}
          photo={editingModal.photo}
          sourceDir={sourceDir}
          targetDir={targetDir}
          batchDateText={dateText}
          defaultDetector={detector}
          writeLocks={photoWriteLocksRef}
          onSaved={(result) => {
            const savedMeta = editingModal || {};
            if (result && result.ok && savedMeta.asset && savedMeta.photo) {
              applySaveResponse(`${normalizeRel(savedMeta.asset.relDir)}/${savedMeta.photo.name}`, result, {
                relDir: normalizeRel(savedMeta.asset.relDir),
                fname: savedMeta.photo.name
              });
              setFeedback({ type: 'success', text: result.message || `Timemark ${savedMeta.photo.name} disimpan.` });
            } else {
              refreshAssetsSoft(sourceDir, targetDir, true);
            }
          }}
        />
      )}

      {/* Explorer internal lokasi foto bebas (terpisah dari pipeline) */}
      {explorerRole && (
        <FolderExplorer
          open
          title={explorerRole === 'source' ? 'Pilih Folder Sumber Foto' : 'Pilih Folder Tujuan Foto'}
          onClose={() => setExplorerRole(null)}
          mode="maintenance"
          dual={1}
          showModeToggle={false}
          availableRoleKeys={['source', 'out']}
          initialRole={explorerRole === 'source' ? 'source' : 'out'}
          initialPath={explorerRole === 'source' ? sourceDir : (customTargetDir || targetDir)}
          roles={{ source: sourceDir, out: customTargetDir }}
          manual={{ photos: false, out: Boolean(customTargetDir) }}
          autoPaths={{ photos: '', out: defaultTargetFor(sourceDir) }}
          overwrite={false}
          showOverwrite={false}
          showExample
          roleLabels={{
            source: { label: 'Sumber foto', badge: 'Sumber', title: 'Sumber foto', icon: 'photo', desc: 'Termasuk subfolder aset foto. Berkas asli tidak diubah saat menjelajah.' },
            out: { label: 'Folder hasil edit', badge: 'Hasil', title: 'Folder hasil edit', icon: 'save', desc: 'Tujuan relatif 04_edited_photos. Boleh kosong saat menjelajah.' },
          }}
          validate={({ roles, manual, values, getListing }) => {
            const errors = [];
            const warnings = [];
            const src = roles.source || '';
            const out = values.outDir || '';
            const norm = (p) => String(p || '').trim().replace(/\//g, '\\').replace(/\\+$/, '').toLowerCase();
            if (!src) errors.push('Folder sumber foto belum dipilih.');
            if (manual.out && !roles.out) errors.push('Folder hasil edit belum dipilih pada mode manual.');
            if (src && out && norm(src) === norm(out)) errors.push('Konflik: folder hasil edit sama dengan sumber foto.');
            const nodes = src ? getListing(src) : null;
            if (Array.isArray(nodes) && nodes.length === 0) warnings.push('Folder sumber tampak kosong pada pemeriksaan satu tingkat.');
            return { errors, warnings, values };
          }}
          onAssignRole={(role, path) => {
            if (role === 'source') { applySourceDir(path); return { ok: true }; }
            if (role === 'out') { applyTargetDir(path); return { ok: true }; }
            return { ok: false, error: 'Peran tidak dikenal.' };
          }}
          onClearRole={(role) => {
            if (role === 'source') { setSourceDir(''); setAssets([]); }
            else if (role === 'out') setTargetDir('');
          }}
          onSetManual={(role, next) => {
            if (role === 'out') setTargetDir(next ? targetDir : '');
          }}
        />
      )}
    </div>
  );
}
