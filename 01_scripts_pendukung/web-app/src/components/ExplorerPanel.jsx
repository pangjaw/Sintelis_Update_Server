import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import './ExplorerPanel.css';

/**
 * Explorer folder internal multi-peran (Task 10).
 *
 * Satu pohon folder nyata via /api/fs/tree (satu tingkat per buka, read-only)
 * untuk semua peran. Pilihan disimpan di parent per pekerjaan/mode; komponen
 * ini tidak membuat pohon terpisah per peran dan tidak menulis folder.
 */

const FP_RECENT_KEY = 'sintelis.folderPicker.recent';
const DRAG_MIME = 'application/x-sintelis-folder';

const ICON_PATHS = {
  source: 'M5 3h10l4 4v14H5zM9 12h6M12 9v6',
  target: 'M12 3v4M12 17v4M3 12h4M17 12h4M12 8a4 4 0 1 1 0 8 4 4 0 0 1 0-8z',
  photo: 'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15 9h.01',
  save: 'M5 4h12l2 2v14H5zM8 4v5h8V4M8 20v-6h8v6',
  folder: 'M3 6.5h6l2 2.5h10v10.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 19.5z',
  folderOpen: 'M3 8V6.2A1.2 1.2 0 0 1 4.2 5h5.3l2 2.5H19a1.5 1.5 0 0 1 1.5 1.5V10M3 10h19l-2.2 9.2a1.5 1.5 0 0 1-1.5 1.1H4.7a1.5 1.5 0 0 1-1.5-1.2z',
  filePdf: 'M6 3h8l5 5v13H6zM14 3v5h5M9 13h6M9 17h6',
  fileImg: 'M5 4h14v16H5zM5 16l4-4 3 3 3-3 4 4M15 8.5h.01',
  chevRight: 'M9 6l6 6-6 6',
  dots: 'M6 12h.01M12 12h.01M18 12h.01',
  up: 'M12 20V5M5 12l7-7 7 7',
  back: 'M19 12H5M11 6l-6 6 6 6',
  refresh: 'M20 11a8 8 0 1 0-2.3 6.3M20 4v7h-7',
  reset: 'M4 11l8-7 8 7M6 10v9h12v-9',
  search: 'M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14zM20 20l-4-4',
  close: 'M6 6l12 12M6 18L18 6',
  check: 'M5 12l5 5 9-11',
  alert: 'M12 4l9 16H3zM12 10v4M12 17h.01',
  lock: 'M7 11V8a5 5 0 0 1 10 0v3M5 11h14v9H5z',
  menu: 'M4 7h16M4 12h16M4 17h16'
};

function Icon({ name, className = '' }) {
  return (
    <svg className={`i ${className}`} aria-hidden="true" viewBox="0 0 24 24">
      <path d={ICON_PATHS[name] || ''} />
    </svg>
  );
}

function fpNormPath(p) {
  let s = String(p || '').trim().replace(/\//g, '\\').toLowerCase();
  if (!s) return '';
  let prefix = '';
  let rest = s;
  const drive = /^([a-z]:)(?:\\|$)/.exec(s);
  if (drive) {
    prefix = `${drive[1]}\\`;
    rest = s.slice(drive[1].length).replace(/^\\+/, '');
  } else if (s.startsWith('\\\\')) {
    const unc = /^(\\\\[^\\]+\\[^\\]+)(?:\\|$)/.exec(s);
    if (unc) {
      prefix = `${unc[1]}\\`;
      rest = s.slice(unc[1].length).replace(/^\\+/, '');
    } else {
      prefix = '\\\\';
      rest = s.slice(2);
    }
  }
  const parts = [];
  rest.split('\\').forEach((seg) => {
    if (!seg || seg === '.') return;
    if (seg === '..') {
      if (parts.length && parts[parts.length - 1] !== '..') parts.pop();
      else if (!prefix) parts.push('..');
      return;
    }
    parts.push(seg);
  });
  const body = parts.join('\\');
  if (!prefix) return body;
  return body ? `${prefix}${body}` : prefix;
}

function fpCleanPath(p) {
  let s = String(p || '').trim();
  if (!s) return '';
  s = s.replace(/\//g, '\\').replace(/\\+$/, '');
  if (/^[A-Za-z]:$/.test(s)) return `${s}\\`;
  if (!s) return '\\';
  return s;
}

function samePath(a, b) {
  return !!a && !!b && fpNormPath(a) === fpNormPath(b);
}

function pathContains(parent, child) {
  const p = fpNormPath(parent);
  const c = fpNormPath(child);
  if (!p || !c || p === c) return false;
  const prefix = p.endsWith('\\') ? p : `${p}\\`;
  return c.startsWith(prefix);
}

function photoEditConflict(photos, edited) {
  if (!photos || !edited) return false;
  if (samePath(photos, edited)) return true;
  // Folder hasil edit tidak boleh menjadi induk folder foto mentah (termasuk periode).
  return pathContains(edited, photos);
}

function fpParentPath(p) {
  const s = fpCleanPath(p);
  if (!s) return '';
  if (/^[A-Za-z]:\\$/.test(s)) return '';
  if (/^\\\\[^\\]+\\[^\\]+$/.test(s)) return '';
  const i = s.lastIndexOf('\\');
  if (i <= 0) return '';
  const parent = s.slice(0, i);
  return /^[A-Za-z]:$/.test(parent) ? `${parent}\\` : parent;
}

function fpBaseName(p) {
  const s = fpCleanPath(p);
  const parts = s.split(/[\\/]/).filter(Boolean);
  return parts[parts.length - 1] || s;
}

function fpAncestors(p) {
  const out = [];
  let cur = fpCleanPath(p);
  let guard = 0;
  while (cur && guard < 64) {
    out.unshift(cur);
    const next = fpParentPath(cur);
    if (!next || next === cur) break;
    cur = next;
    guard += 1;
  }
  return out;
}

function fpReadRecent() {
  try {
    const raw = JSON.parse(localStorage.getItem(FP_RECENT_KEY) || '[]');
    return Array.isArray(raw) ? raw.filter((x) => typeof x === 'string' && x.trim()) : [];
  } catch (_) {
    return [];
  }
}

function fpPushRecent(path) {
  const clean = fpCleanPath(path);
  if (!clean) return;
  try {
    const next = [clean, ...fpReadRecent().filter((p) => fpNormPath(p) !== fpNormPath(clean))].slice(0, 8);
    localStorage.setItem(FP_RECENT_KEY, JSON.stringify(next));
  } catch (_) {}
}

function naturalKey(name) {
  return String(name).split(/(\d+)/).map((t) => (/^\d+$/.test(t) ? Number(t) : t.toLowerCase()));
}

function sortNodes(nodes) {
  return [...(nodes || [])].sort((a, b) => {
    if (a.type !== b.type) return a.type === 'dir' ? -1 : 1;
    const ka = naturalKey(a.name), kb = naturalKey(b.name);
    for (let i = 0; i < Math.max(ka.length, kb.length); i++) {
      if (ka[i] === undefined) return -1;
      if (kb[i] === undefined) return 1;
      if (ka[i] === kb[i]) continue;
      return typeof ka[i] === 'number' && typeof kb[i] === 'number'
        ? ka[i] - kb[i]
        : String(ka[i]).localeCompare(String(kb[i]));
    }
    return 0;
  });
}

function summarizeNodes(nodes) {
  const safe = Array.isArray(nodes) ? nodes : [];
  const dirs = safe.filter((n) => n.type === 'dir');
  const files = safe.filter((n) => n.type !== 'dir');
  const pdfs = files.filter((n) => String(n.ext || '').toLowerCase() === 'pdf');
  const jpgs = files.filter((n) => ['jpg', 'jpeg'].includes(String(n.ext || '').toLowerCase()) || Number(n.flags?.jpg) > 0);
  const subPhotos = dirs.reduce((sum, d) => sum + (Number(d.flags?.jpg) || 0), 0);
  return { dirs, files, pdfs, jpgs, subPhotos };
}

/* ========================================================================== */
/* Validasi lama (kompatibilitas ekspor)                                      */
/* ========================================================================== */

export function evaluateFolderChoice({ role, path, nodes, ctx = {} }) {
  const clean = fpCleanPath(path);
  if (!clean) return { valid: false, message: 'Pilih folder terlebih dahulu.' };
  if (!Array.isArray(nodes)) return { valid: false, message: 'Memeriksa isi folder…' };
  const norm = fpNormPath(clean);
  const isNet = clean.startsWith('\\\\');
  const { dirs, pdfs, jpgs, subPhotos } = summarizeNodes(nodes);
  const netNote = isNet ? ' · folder jaringan diperiksa satu tingkat' : '';

  if (role === 'output' || role === 'out') {
    const sameInput = (ctx.sourcePath && norm === fpNormPath(ctx.sourcePath))
      || (ctx.mode === 'dual' && ctx.targetPath && norm === fpNormPath(ctx.targetPath));
    if (sameInput && !ctx.overwriteOriginal) {
      return {
        valid: false,
        message: 'Folder sama dengan sumber. Pilih folder lain atau gunakan opsi Timpa Langsung di halaman utama.',
      };
    }
    return {
      valid: true,
      tone: 'ok',
      message: `Folder hasil boleh kosong · ${dirs.length} subfolder · ${pdfs.length} PDF · ${jpgs.length + subPhotos} foto${netNote}.`,
    };
  }

  if (role === 'photos') {
    if (pdfs.length > 0 && jpgs.length === 0 && dirs.length === 0) {
      return { valid: false, message: 'Lokasi ini berisi PDF. Pilih folder foto, misalnya 03_export_foto.' };
    }
    if (jpgs.length > 0 || subPhotos > 0) {
      return {
        valid: true,
        tone: 'ok',
        message: `${jpgs.length + subPhotos} foto · ${dirs.length} subfolder · berkas asli tetap di lokasi ini${netNote}.`,
      };
    }
    if (dirs.length > 0) {
      return {
        valid: true,
        tone: 'warn',
        message: `Berisi ${dirs.length} subfolder${netNote} · periksa isi subfolder sebelum memulai.`,
      };
    }
    if (nodes.length === 0) {
      return { valid: false, message: 'Folder ini kosong. Pilih folder yang berisi foto.' };
    }
    return { valid: false, message: 'Tidak ada foto di folder ini. Pilih folder yang berisi foto.' };
  }

  if (role === 'source' && ctx.mode === 'dual' && ctx.targetPath && norm === fpNormPath(ctx.targetPath)) {
    return { valid: false, message: 'Folder sama dengan PDF target. Pilih sumber lain.' };
  }
  if (role === 'target' && ctx.sourcePath && norm === fpNormPath(ctx.sourcePath)) {
    return { valid: false, message: 'PDF target sama dengan sumber. Gunakan mode 1 folder atau pilih target lain.' };
  }
  if (role === 'source' && ctx.outputPath && !ctx.overwriteOriginal && norm === fpNormPath(ctx.outputPath)) {
    return { valid: false, message: 'Lokasi ini sudah dipakai untuk hasil. Pilih sumber yang berbeda.' };
  }
  if (pdfs.length > 0) {
    return {
      valid: true,
      tone: 'ok',
      message: `${pdfs.length} PDF · ${dirs.length} subfolder${netNote} · berkas asli tetap di lokasi ini.`,
    };
  }
  if (jpgs.length > 0 && dirs.length === 0) {
    return { valid: false, message: 'Folder ini berisi foto. Pilih folder PDF.' };
  }
  if (dirs.length > 0) {
    return {
      valid: true,
      tone: 'warn',
      message: `Berisi ${dirs.length} subfolder${netNote} · periksa isi subfolder sebelum memulai.`,
    };
  }
  if (nodes.length === 0) {
    return { valid: false, message: 'Folder ini kosong. Pilih folder yang berisi PDF.' };
  }
  return { valid: false, message: 'Tidak ada PDF di folder ini. Pilih folder PDF.' };
}

/* ========================================================================== */
/* Multi-peran: nilai lokasi otomatis/manual & validasi                       */
/* ========================================================================== */

export const DEFAULT_ROLE_DEFS = {
  source: {
    label: 'Sumber PDF', badge: 'Sumber PDF', icon: 'source', title: 'Sumber PDF',
    desc: 'Wajib. PDF bertanda tangan boleh diproses.'
  },
  target: {
    label: 'PDF target', badge: 'PDF target', icon: 'target', title: 'PDF target',
    desc: 'Wajib untuk mode 2 folder. Foto dan simpan PDF otomatis mengikuti folder ini.'
  },
  photos: {
    label: 'Foto ekstraksi', badge: 'Foto', icon: 'photo', title: 'Foto hasil ekstraksi',
    desc: 'Lokasi foto hasil ekstraksi.'
  },
  edited: {
    label: 'Foto hasil edit', badge: 'Foto edit', icon: 'photo', title: 'Foto hasil edit',
    desc: 'Lokasi foto hasil edit (Timemark).'
  },
  out: {
    label: 'Simpan PDF', badge: 'Simpan PDF', icon: 'save', title: 'Simpan PDF',
    desc: 'Lokasi penyimpanan hasil PDF.'
  }
};

export function computeExplorerValues({ mode = 'maintenance', dual = 1, roles = {}, manual = {}, autoPaths = {}, overwrite = false }) {
  const isMaint = mode === 'maintenance';
  const isDual = isMaint && Number(dual) === 2;
  const anchor = isDual ? (roles.target || '') : (roles.source || '');
  const auto = {
    photos: autoPaths.photos !== undefined ? autoPaths.photos : (anchor ? `${anchor}\\03_export_foto` : ''),
    edited: autoPaths.edited !== undefined ? autoPaths.edited : (anchor ? `${anchor}\\04_photos_edited` : ''),
    out: autoPaths.out !== undefined ? autoPaths.out : (
      mode === 'inspection'
        ? (roles.source || '')
        : (anchor ? `${anchor}\\05_pdf_merged` : '')
    ),
  };
  const photos = manual.photos ? (roles.photos || '') : auto.photos;
  const edited = manual.edited ? (roles.edited || '') : auto.edited;
  const outDir = overwrite ? (roles.source || '') : (manual.out ? (roles.out || '') : auto.out);
  const outMode = overwrite ? 'overwrite' : (manual.out ? 'manual' : 'auto');
  return { isMaint, isDual, anchor, auto, photos, edited, outDir, outMode };
}

export function validateExplorerRoles({
  mode = 'maintenance', dual = 1, roles = {}, manual = {}, overwrite = false,
  autoPaths = {}, roleDefs = DEFAULT_ROLE_DEFS, getListing = () => null
}) {
  const values = computeExplorerValues({ mode, dual, roles, manual, autoPaths, overwrite });
  const errors = [];
  const warnings = [];
  const isMaint = mode === 'maintenance';
  const isDual = isMaint && Number(dual) === 2;
  const src = roles.source || '';
  const tgt = roles.target || '';
  const labelSource = roleDefs.source?.title || 'Sumber PDF';
  const labelTarget = roleDefs.target?.title || 'PDF target';

  if (!src) errors.push(`${labelSource} belum dipilih.`);
  if (isDual && !tgt) errors.push(`${labelTarget} belum dipilih untuk mode 2 folder.`);
  if (isDual && src && tgt && samePath(src, tgt)) {
    errors.push(`Konflik: ${labelSource} dan ${labelTarget} menunjuk folder yang sama.`);
  }
  if (isMaint && manual.photos && !roles.photos) {
    errors.push('Folder foto ekstraksi belum dipilih pada mode manual.');
  }
  if (isMaint && manual.edited && !roles.edited) {
    errors.push('Folder foto hasil edit belum dipilih pada mode manual.');
  }
  if (isMaint && values.photos && values.edited && photoEditConflict(values.photos, values.edited)) {
    errors.push('Konflik: Folder foto ekstraksi dan folder foto hasil edit menunjuk folder yang sama. Pilih folder lain.');
  }
  if (manual.out && !overwrite && !roles.out) {
    errors.push('Folder simpan PDF belum dipilih pada mode manual.');
  }
  if (isMaint && !overwrite && values.outDir) {
    if (src && samePath(values.outDir, src)) {
      errors.push('Konflik: Folder simpan PDF sama dengan Sumber PDF. Pilih folder lain atau aktifkan Timpa Langsung.');
    }
    if (isDual && tgt && samePath(values.outDir, tgt)) {
      errors.push('Konflik: Folder simpan PDF sama dengan PDF target. Pilih folder lain atau gunakan akhiran 05_pdf_merged.');
    }
  }
  if (overwrite) {
    warnings.push('Timpa Langsung aktif: berkas asli di folder sumber akan diganti hanya setelah hasil valid.');
  } else if (values.outMode === 'auto' && mode === 'inspection' && src) {
    warnings.push('Hasil Pemeriksaan default disimpan di samping PDF sumber dengan akhiran _merged.pdf.');
  }

  // Hitungan hanya dari listing satu tingkat yang sudah tersedia (tanpa scan ulang).
  const noteNet = (p) => (String(p || '').startsWith('\\\\') ? ' · folder jaringan diperiksa satu tingkat' : '');
  if (src) {
    const nodes = getListing(src);
    if (Array.isArray(nodes)) {
      const s = summarizeNodes(nodes);
      if (s.pdfs.length === 0) {
        warnings.push(`Folder sumber belum berisi berkas PDF pada pemeriksaan satu tingkat${noteNet(src)}.`);
      }
      if (s.pdfs.length > 0 && s.jpgs.length === 0 && s.dirs.length > 0) {
        // tetap sah: PDF bisa berada di subfolder.
      } else if (s.pdfs.length > 0 && s.jpgs.length > 0) {
        warnings.push(`Folder sumber berisi campuran PDF (${s.pdfs.length}) dan foto (${s.jpgs.length + s.subPhotos}).`);
      }
    }
  }
  if (isDual && tgt) {
    const nodes = getListing(tgt);
    if (Array.isArray(nodes)) {
      const t = summarizeNodes(nodes);
      if (t.pdfs.length === 0) {
        warnings.push(`PDF target belum berisi berkas PDF pada pemeriksaan satu tingkat${noteNet(tgt)}.`);
      }
    }
  }
  if (isMaint && values.photos) {
    const nodes = getListing(values.photos);
    if (Array.isArray(nodes)) {
      const p = summarizeNodes(nodes);
      if (p.jpgs.length === 0 && p.subPhotos === 0 && p.dirs.length === 0 && p.pdfs.length > 0) {
        warnings.push('Lokasi foto ekstraksi berisi PDF dan belum menampilkan foto.');
      }
    }
  }
  return { errors, warnings, values };
}

function buildRoleDefs(overrides = {}) {
  const out = {};
  Object.keys(DEFAULT_ROLE_DEFS).forEach((k) => {
    const custom = overrides[k] || {};
    out[k] = {
      ...DEFAULT_ROLE_DEFS[k],
      ...custom,
      customDesc: Boolean(custom.desc),
    };
  });
  return out;
}

/* ========================================================================== */
/* FolderExplorer — satu Explorer internal untuk banyak peran                 */
/* ========================================================================== */

export function FolderExplorer({
  open = true,
  inline = false,
  active = true,
  onClose = null,
  title = 'Explorer',
  mode = 'maintenance',
  dual = 1,
  onModeChange = null,
  onDualChange = null,
  showModeToggle = true,
  actionBar = null,
  explorerFooter = null,
  layoutFooter = null,
  roles = {},
  manual = {},
  autoPaths = {},
  overwrite = false,
  roleLabels = {},
  availableRoleKeys = null,
  initialPath = '',
  initialRole = 'source',
  running = false,
  onAssignRole = null,
  onClearRole = null,
  onSetManual = null,
  onOverwriteChange = null,
  onListing = null,
  validate = null,
  cache = null,
  showOverwrite = true,
  showExample = true,
}) {
  const roleDefs = useMemo(() => buildRoleDefs(roleLabels), [roleLabels]);
  const available = useMemo(() => {
    if (Array.isArray(availableRoleKeys) && availableRoleKeys.length) return availableRoleKeys;
    const list = ['source'];
    if (mode === 'maintenance' && Number(dual) === 2) list.push('target');
    if (mode === 'maintenance') list.push('photos', 'edited');
    list.push('out');
    return list;
  }, [availableRoleKeys, mode, dual]);

  const cacheRef = useRef(cache || new Map());
  const loadedRef = useRef({});
  const initialBrowseRef = useRef(null);
  if (initialBrowseRef.current === null) {
    const start = fpCleanPath(
      initialPath || roles[initialRole] || roles.source || roles.target || roles.out || fpReadRecent()[0] || ''
    );
    initialBrowseRef.current = start;
  }

  const [browsePath, setBrowsePath] = useState(initialBrowseRef.current);
  const [address, setAddress] = useState(initialBrowseRef.current);
  const [history, setHistory] = useState([]);
  const [expanded, setExpanded] = useState(() => new Set());
  const [loaded, setLoaded] = useState({});
  const [loading, setLoading] = useState({});
  const [errors, setErrors] = useState({});
  const [search, setSearch] = useState('');
  const [pending, setPending] = useState(null);
  const [roleChoice, setRoleChoice] = useState(() => (available.includes(initialRole) ? initialRole : (available[0] || 'source')));
  const [lastError, setLastError] = useState('');
  const [toast, setToast] = useState('');
  const [menu, setMenu] = useState(null);
  const [dragPath, setDragPath] = useState(null);
  const [dropRole, setDropRole] = useState(null);
  const [listVersion, setListVersion] = useState(0);
  const locked = Boolean(running);

  const treeRef = useRef(null);
  const pendingBarRef = useRef(null);
  const menuRef = useRef(null);
  const menuReturnFocus = useRef(null);
  const dragPathRef = useRef(null);
  const toastTimerRef = useRef(0);
  const lpRef = useRef({ timer: 0, start: null, suppressUntil: 0 });
  const browseSeqRef = useRef(0);

  if (open && cache && cacheRef.current !== cache) cacheRef.current = cache;

  const showToast = useCallback((msg) => {
    setToast(msg);
    clearTimeout(toastTimerRef.current);
    toastTimerRef.current = setTimeout(() => setToast(''), 3600);
  }, []);

  useEffect(() => () => clearTimeout(toastTimerRef.current), []);

  const loadPath = useCallback(async (rawPath, { force = false } = {}) => {
    const clean = fpCleanPath(rawPath);
    if (!clean) return [];
    const key = fpNormPath(clean);
    if (!force && cacheRef.current.has(key)) {
      const hit = cacheRef.current.get(key);
      if (!loadedRef.current[key]) {
        loadedRef.current[key] = hit;
        setLoaded((p) => ({ ...p, [key]: hit }));
        setListVersion((v) => v + 1);
      }
      return hit;
    }
    setLoading((p) => ({ ...p, [key]: true }));
    setErrors((p) => ({ ...p, [key]: '' }));
    try {
      const url = `/api/fs/tree?path=${encodeURIComponent(clean)}&status=1${force ? `&_=${Date.now()}` : ''}`;
      const res = await fetch(url);
      const js = await res.json().catch(() => ({}));
      if (!res.ok || !js.ok) throw new Error(js.error || 'Folder tidak dapat dibaca');
      const list = sortNodes(js.nodes || []);
      cacheRef.current.set(key, list);
      loadedRef.current[key] = list;
      setLoaded((p) => ({ ...p, [key]: list }));
      setListVersion((v) => v + 1);
      if (typeof onListing === 'function') onListing(js.path || clean, list);
      return list;
    } catch (err) {
      const msg = err.message || String(err);
      setErrors((p) => ({ ...p, [key]: msg }));
      return null;
    } finally {
      setLoading((p) => ({ ...p, [key]: false }));
    }
  }, [onListing]);

  // Muat satu tingkat untuk leluhur + folder yang sedang dijelajahi.
  // Hanya saat Explorer aktif (terlihat); mount tersembunyi tidak memicu scan.
  useEffect(() => {
    if (!active || !browsePath) return undefined;
    const chain = fpAncestors(browsePath);
    setExpanded((prev) => {
      const next = new Set(prev);
      chain.forEach((p) => next.add(fpNormPath(p)));
      return next;
    });
    const seq = ++browseSeqRef.current;
    (async () => {
      for (const p of chain) {
        if (seq !== browseSeqRef.current) return;
        await loadPath(p);
      }
    })();
    return () => {};
  }, [active, browsePath, loadPath]);

  // Pilihan peran tetap sah saat mode/dual berubah.
  const availableSig = available.join('|');
  useEffect(() => {
    if (!available.includes(roleChoice)) setRoleChoice(available[0] || 'source');
    setPending(null);
    setLastError('');
  }, [availableSig, mode, dual]); // eslint-disable-line react-hooks/exhaustive-deps

  const values = useMemo(
    () => computeExplorerValues({ mode, dual, roles, manual, autoPaths, overwrite }),
    [mode, dual, roles, manual, autoPaths, overwrite]
  );

  const getListing = useCallback((path) => {
    if (!path) return null;
    const key = fpNormPath(path);
    return loadedRef.current[key] || cacheRef.current.get(key) || null;
  }, []);

  const validation = useMemo(() => {
    const ctx = {
      mode, dual, roles, manual, overwrite, autoPaths, values, roleDefs,
      getListing, samePath: (a, b) => samePath(a, b),
    };
    if (typeof validate === 'function') {
      const res = validate(ctx) || {};
      return { errors: res.errors || [], warnings: res.warnings || [], values };
    }
    return validateExplorerRoles({
      mode, dual, roles, manual, overwrite, autoPaths, roleDefs, getListing,
    });
  }, [mode, dual, roles, manual, overwrite, autoPaths, values, roleDefs, validate, getListing, listVersion]);

  const samplePdfName = useMemo(() => {
    const candidates = [roles.source, roles.target];
    for (const p of candidates) {
      const nodes = getListing(p);
      if (!Array.isArray(nodes)) continue;
      const pdf = nodes.find((n) => n.type !== 'dir' && String(n.ext || '').toLowerCase() === 'pdf');
      if (pdf) return pdf.name;
    }
    return '(nama PDF)';
  }, [roles.source, roles.target, getListing, listVersion]);

  const outExample = useMemo(() => {
    let outName = samplePdfName;
    if (mode === 'inspection' && values.outMode === 'auto' && !overwrite) {
      outName = samplePdfName.replace(/\.pdf$/i, '') + '_merged.pdf';
    }
    const dir = values.outDir ? values.outDir.replace(/[\\/]+$/, '') : '';
    const outPath = dir ? `${dir}\\${outName}` : '';
    return { outName, outPath };
  }, [samplePdfName, mode, values.outMode, values.outDir, overwrite]);

  const closeMenu = useCallback((focusBack) => {
    setMenu(null);
    const back = menuReturnFocus.current;
    menuReturnFocus.current = null;
    if (focusBack && back && typeof document !== 'undefined' && document.contains(back)) {
      try { back.focus({ preventScroll: true }); } catch (_) {}
    }
  }, []);

  const openMenu = useCallback((path, anchorEl, point) => {
    if (!path) return;
    setLastError('');
    menuReturnFocus.current = anchorEl || null;
    const sheet = typeof window !== 'undefined' && window.innerWidth < 700;
    const rect = anchorEl && anchorEl.getBoundingClientRect ? anchorEl.getBoundingClientRect() : null;
    const x = point ? point.x : (rect ? rect.right : 16);
    const y = point ? point.y : (rect ? rect.bottom + 4 : 16);
    setMenu({ path, sheet, x, y });
  }, []);

  useEffect(() => {
    if (menu && !menu.sheet && menuRef.current) {
      const first = menuRef.current.querySelector('button');
      if (first) first.focus({ preventScroll: true });
    }
  }, [menu]);

  const applyRole = useCallback((role, path) => {
    setLastError('');
    const clean = fpCleanPath(path);
    if (!clean) {
      const msg = 'Pilih folder terlebih dahulu.';
      setLastError(msg);
      showToast(msg);
      return false;
    }
    if (!available.includes(role)) {
      const msg = `Peran ${roleDefs[role]?.label || role} tidak tersedia untuk mode ini.`;
      setLastError(msg);
      showToast(msg);
      return false;
    }
    const isDual = mode === 'maintenance' && Number(dual) === 2;
    if (isDual && ((role === 'source' && roles.target && samePath(clean, roles.target))
      || (role === 'target' && roles.source && samePath(clean, roles.source)))) {
      const msg = 'Konflik: Sumber PDF dan PDF target menunjuk folder yang sama. Pilih folder lain.';
      setLastError(msg);
      showToast(msg);
      return false;
    }
    if (role === 'out' && !overwrite) {
      if (roles.source && samePath(clean, roles.source)) {
        const msg = 'Konflik: Folder simpan PDF sama dengan Sumber PDF. Pilih folder lain atau aktifkan Timpa Langsung.';
        setLastError(msg);
        showToast(msg);
        return false;
      }
      if (isDual && roles.target && samePath(clean, roles.target)) {
        const msg = 'Konflik: Folder simpan PDF sama dengan PDF target. Pilih folder lain atau gunakan akhiran 05_pdf_merged.';
        setLastError(msg);
        showToast(msg);
        return false;
      }
    }
    if (mode === 'maintenance') {
      const tentativeManual = { ...manual };
      if (role === 'photos' || role === 'edited' || role === 'out') tentativeManual[role] = true;
      const tentative = computeExplorerValues({
        mode, dual, roles: { ...roles, [role]: clean }, manual: tentativeManual, autoPaths, overwrite,
      });
      if (tentative.photos && tentative.edited && photoEditConflict(tentative.photos, tentative.edited)) {
        const msg = 'Konflik: Folder foto ekstraksi dan folder foto hasil edit menunjuk folder yang sama. Pilih folder lain.';
        setLastError(msg);
        showToast(msg);
        return false;
      }
    }
    let res = true;
    try {
      if (typeof onAssignRole === 'function') res = onAssignRole(role, clean);
    } catch (err) {
      res = { ok: false, error: err.message || String(err) };
    }
    if (res === false || (res && res.ok === false)) {
      const msg = (res && res.error) || 'Folder tidak dapat ditetapkan.';
      setLastError(msg);
      showToast(msg);
      return false;
    }
    setPending(null);
    fpPushRecent(clean);
    showToast(`Peran ${roleDefs[role]?.label || role} ditetapkan: ${fpBaseName(clean) || clean}`);
    return true;
  }, [available, roleDefs, onAssignRole, showToast, mode, dual, roles, manual, autoPaths, overwrite]);

  const clearPending = useCallback(() => {
    if (!pending) return false;
    setPending(null);
    showToast('Pilihan folder dibatalkan. Pilihan peran sebelumnya tetap.');
    return true;
  }, [pending, showToast]);

  const selectPending = useCallback((path) => {
    const clean = fpCleanPath(path);
    if (!clean) return;
    setPending({ path: clean });
    setLastError('');
    if (pendingBarRef.current && typeof window !== 'undefined' && window.innerWidth < 760) {
      try { pendingBarRef.current.scrollIntoView({ block: 'nearest' }); } catch (_) {}
    }
  }, []);

  const browseTo = useCallback((path, { pushHistory = true, clearPending: clear = true } = {}) => {
    const clean = fpCleanPath(path);
    if (!clean) return false;
    if (pushHistory && browsePath && !samePath(browsePath, clean)) {
      setHistory((h) => {
        const next = [...h, browsePath];
        return next.length > 40 ? next.slice(next.length - 40) : next;
      });
    }
    setBrowsePath(clean);
    setAddress(clean);
    setExpanded((prev) => {
      const next = new Set(prev);
      fpAncestors(clean).forEach((p) => next.add(fpNormPath(p)));
      return next;
    });
    if (clear) setPending(null);
    setLastError('');
    return true;
  }, [browsePath]);

  const goUp = useCallback(() => {
    const parent = fpParentPath(browsePath);
    if (!parent) {
      showToast('Sudah berada di folder teratas.');
      return;
    }
    browseTo(parent);
  }, [browsePath, browseTo, showToast]);

  const goBack = useCallback(() => {
    if (!history.length) {
      showToast('Belum ada riwayat lokasi sebelumnya.');
      return;
    }
    const target = history[history.length - 1];
    setHistory((h) => h.slice(0, -1));
    browseTo(target, { pushHistory: false });
    showToast('Kembali ke riwayat lokasi.');
  }, [history, browseTo, showToast]);

  const resetExplorer = useCallback(() => {
    setSearch('');
    setHistory([]);
    setPending(null);
    setLastError('');
    const start = initialBrowseRef.current || '';
    setBrowsePath(start);
    setAddress(start);
    setExpanded(new Set());
    const first = available.includes(initialRole) ? initialRole : (available[0] || 'source');
    setRoleChoice(first);
    showToast('Penjelajah direset ke lokasi awal.');
  }, [available, initialRole, showToast]);

  const toggleExpand = useCallback((path) => {
    const clean = fpCleanPath(path);
    if (!clean) return;
    const key = fpNormPath(clean);
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.add(key);
        fpAncestors(clean).forEach((p) => next.add(fpNormPath(p)));
      }
      return next;
    });
    if (!expanded.has(key)) browseTo(clean);
    else setLastError('');
  }, [expanded, browseTo]);

  const refresh = useCallback(async () => {
    if (!browsePath) {
      showToast('Belum ada folder untuk disegarkan.');
      return;
    }
    setLastError('');
    await loadPath(browsePath, { force: true });
    showToast('Tampilan penjelajah disegarkan.');
  }, [browsePath, loadPath, showToast]);

  const submitAddress = useCallback(async (e) => {
    if (e && e.preventDefault) e.preventDefault();
    const clean = fpCleanPath(address);
    if (!clean) {
      showToast('Alamat folder kosong.');
      setAddress(browsePath);
      return;
    }
    const list = await loadPath(clean, { force: false });
    if (list === null) {
      showToast('Alamat folder tidak dapat dibuka. Alamat dikembalikan.');
      setAddress(browsePath);
      return;
    }
    browseTo(clean);
    setRoleChoice((rc) => (available.includes(rc) ? rc : (available[0] || 'source')));
  }, [address, browsePath, loadPath, browseTo, available, showToast]);

  const pickNative = useCallback(async () => {
    if (locked) return;
    try {
      setLastError('');
      const res = await fetch('/api/select-folder', { method: 'POST' });
      const js = await res.json().catch(() => ({}));
      if (js.busy) {
        showToast('Dialog folder lain sedang terbuka.');
        return;
      }
      if (js.error) throw new Error(js.error);
      const chosen = fpCleanPath(js.path || js.folder || '');
      if (!chosen) return;
      const list = await loadPath(chosen, { force: false });
      if (list === null) {
        const msg = 'Folder dari picker Windows tidak dapat dibaca.';
        setLastError(msg);
        showToast(msg);
        return;
      }
      browseTo(chosen);
      selectPending(chosen);
    } catch (err) {
      const msg = `Gagal membuka picker Windows: ${err.message || err}`;
      setLastError(msg);
      showToast(msg);
    }
  }, [locked, loadPath, browseTo, selectPending, showToast]);

  const clearRole = useCallback((role) => {
    setLastError('');
    setPending(null);
    if (typeof onClearRole === 'function') onClearRole(role);
    showToast(`Peran ${roleDefs[role]?.label || role} dikosongkan.`);
  }, [onClearRole, roleDefs, showToast]);

  const toggleManual = useCallback((role) => {
    setLastError('');
    setPending(null);
    if (typeof onSetManual !== 'function') return;
    const next = !manual[role];
    onSetManual(role, next);
    if (next) setRoleChoice(role);
    showToast(next
      ? `Mode manual: pilih folder untuk ${roleDefs[role]?.label || role} lewat peran lalu Konfirmasi.`
      : `Lokasi ${roleDefs[role]?.label || role} kembali otomatis.`);
  }, [manual, onSetManual, roleDefs, showToast]);

  const setRoleChoiceSafe = useCallback((role) => {
    if (!available.includes(role)) return;
    setRoleChoice(role);
    setPending((p) => p);
    showToast(`Peran ${roleDefs[role]?.label || role} dipilih. Ketuk folder di penjelajah lalu Konfirmasi.`);
    if (typeof window !== 'undefined' && window.innerWidth < 760) {
      const el = treeRef.current;
      if (el && el.scrollIntoView) { try { el.scrollIntoView({ block: 'start' }); } catch (_) {} }
    }
  }, [available, roleDefs, showToast]);

  // Escape: menu -> pending -> tutup Explorer. Pilihan peran aktif tetap utuh.
  useEffect(() => {
    const onKey = (e) => {
      if (e.key !== 'Escape') return;
      if (menu) {
        e.preventDefault();
        e.stopPropagation();
        closeMenu(true);
        return;
      }
      if (pending) {
        e.preventDefault();
        e.stopPropagation();
        clearPending();
        return;
      }
      if (!inline && typeof onClose === 'function') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [menu, pending, clearPending, closeMenu, onClose, inline]);

  // Klik di luar menu konteks menutup menu.
  useEffect(() => {
    if (!menu) return undefined;
    const onDown = (e) => {
      if (menuRef.current && menuRef.current.contains(e.target)) return;
      closeMenu(false);
    };
    document.addEventListener('pointerdown', onDown, true);
    return () => document.removeEventListener('pointerdown', onDown, true);
  }, [menu, closeMenu]);

  const onTreeClick = useCallback((e) => {
    if (Date.now() < lpRef.current.suppressUntil) {
      if (e.target.closest && e.target.closest('.row-item')) return;
    }
    const more = e.target.closest ? e.target.closest('.more') : null;
    if (more) {
      e.stopPropagation();
      const p = more.dataset.path;
      if (menu && samePath(menu.path, p)) {
        closeMenu(true);
      } else {
        openMenu(p, more);
      }
      return;
    }
    const chev = e.target.closest ? e.target.closest('.chev') : null;
    if (chev) {
      e.stopPropagation();
      toggleExpand(chev.dataset.path);
      return;
    }
    const name = e.target.closest ? e.target.closest('.name') : null;
    if (name) {
      if (name.dataset.type === 'folder') selectPending(name.dataset.path);
      else showToast('Berkas hanya ditampilkan. Pilih folder untuk menetapkan peran.');
      return;
    }
    const row = e.target.closest ? e.target.closest('.row-item.folder') : null;
    if (row) selectPending(row.dataset.path);
  }, [menu, closeMenu, openMenu, toggleExpand, selectPending, showToast]);

  const onTreeContext = useCallback((e) => {
    const row = e.target.closest ? e.target.closest('.row-item.folder') : null;
    if (!row) return;
    e.preventDefault();
    openMenu(row.dataset.path, null, { x: e.clientX, y: e.clientY });
  }, [openMenu]);

  const onTouchStart = useCallback((e) => {
    const row = e.target.closest ? e.target.closest('.row-item.folder') : null;
    if (!row || (e.target.closest && e.target.closest('.chev,.more'))) return;
    const t = e.touches && e.touches[0];
    if (!t) return;
    lpRef.current.start = { x: t.clientX, y: t.clientY, path: row.dataset.path };
    clearTimeout(lpRef.current.timer);
    lpRef.current.timer = setTimeout(() => {
      const start = lpRef.current.start;
      if (!start) return;
      lpRef.current.suppressUntil = Date.now() + 800;
      if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
        try { navigator.vibrate(10); } catch (_) {}
      }
      openMenu(start.path, row, { x: start.x, y: start.y });
      lpRef.current.start = null;
    }, 520);
  }, [openMenu]);

  const onTouchMove = useCallback((e) => {
    const start = lpRef.current.start;
    if (!start) return;
    const t = e.touches && e.touches[0];
    if (t && Math.hypot(t.clientX - start.x, t.clientY - start.y) > 12) {
      clearTimeout(lpRef.current.timer);
      lpRef.current.start = null;
    }
  }, []);

  const onTouchEnd = useCallback(() => {
    clearTimeout(lpRef.current.timer);
    lpRef.current.start = null;
  }, []);

  const internalDragAllowed = useCallback((dt) => {
    if (!dragPathRef.current || !dt) return false;
    const types = Array.prototype.slice.call(dt.types || []);
    if (types.indexOf(DRAG_MIME) < 0 || types.indexOf('Files') >= 0) return false;
    if (dt.files && dt.files.length) return false;
    if (dt.items) {
      for (let i = 0; i < dt.items.length; i++) {
        if (dt.items[i] && dt.items[i].kind === 'file') return false;
      }
    }
    return true;
  }, []);

  const clearDrag = useCallback(() => {
    dragPathRef.current = null;
    setDragPath(null);
    setDropRole(null);
  }, []);

  const onRowDragStart = useCallback((e, path) => {
    if (typeof window !== 'undefined' && !window.matchMedia('(min-width:760px)').matches) {
      e.preventDefault();
      return;
    }
    const dt = e.dataTransfer;
    if (!dt) {
      e.preventDefault();
      return;
    }
    if ((dt.files && dt.files.length) || Array.prototype.slice.call(dt.types || []).indexOf('Files') >= 0) {
      e.preventDefault();
      return;
    }
    dragPathRef.current = path;
    setDragPath(path);
    dt.effectAllowed = 'move';
    dt.setData(DRAG_MIME, path);
    dt.setData('text/plain', path);
  }, []);

  const onCardDragOver = useCallback((e, key) => {
    if (!internalDragAllowed(e.dataTransfer)) {
      if (dropRole === key) setDropRole(null);
      return;
    }
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    if (dropRole !== key) setDropRole(key);
  }, [internalDragAllowed, dropRole]);

  const onCardDragLeave = useCallback((e, key) => {
    if (dropRole !== key) return;
    if (e.relatedTarget && e.currentTarget.contains(e.relatedTarget)) return;
    setDropRole(null);
  }, [dropRole]);

  const onCardDrop = useCallback((e, key) => {
    if (!internalDragAllowed(e.dataTransfer)) return;
    e.preventDefault();
    const path = dragPathRef.current;
    clearDrag();
    if (path) applyRole(key, path);
  }, [internalDragAllowed, clearDrag, applyRole]);

  const onOverlayDragOver = useCallback((e) => {
    // Berkas/data dari luar diabaikan (tetap cegah navigasi browser).
    const types = Array.prototype.slice.call((e.dataTransfer && e.dataTransfer.types) || []);
    if (types.indexOf('Files') >= 0) e.preventDefault();
  }, []);

  const onOverlayDrop = useCallback((e) => {
    const types = Array.prototype.slice.call((e.dataTransfer && e.dataTransfer.types) || []);
    if (types.indexOf('Files') >= 0) e.preventDefault();
  }, []);

  const browseLoaded = useMemo(() => {
    if (!browsePath) return null;
    return loadedRef.current[fpNormPath(browsePath)] || loaded[browsePath] || cacheRef.current.get(fpNormPath(browsePath)) || null;
  }, [browsePath, loaded, listVersion]);

  const rolesAt = useCallback((path) => {
    const list = [];
    if (roles.source && samePath(roles.source, path)) list.push('source');
    if (mode === 'maintenance' && Number(dual) === 2 && roles.target && samePath(roles.target, path)) list.push('target');
    if (mode === 'maintenance') {
      if (manual.photos && roles.photos && samePath(roles.photos, path)) list.push('photos');
      if (manual.edited && roles.edited && samePath(roles.edited, path)) list.push('edited');
    }
    if (manual.out && roles.out && samePath(roles.out, path) && !overwrite) list.push('out');
    return list;
  }, [roles, mode, dual, manual, overwrite]);

  const q = search.trim().toLowerCase();

  const subtreeMatch = useCallback((node) => {
    if (!q) return true;
    if (String(node.name || '').toLowerCase().includes(q)) return true;
    if (node.type !== 'dir') return false;
    const children = loadedRef.current[fpNormPath(node.path)] || [];
    return children.some((c) => subtreeMatch(c));
  }, [q]);

  const renderFolder = (node, depth, ancestorMatched) => {
    const key = fpNormPath(node.path);
    const name = node.name || fpBaseName(node.path);
    const selfMatch = q ? name.toLowerCase().includes(q) : false;
    const childShowAll = ancestorMatched || selfMatch;
    if (q && !childShowAll && !subtreeMatch(node)) return null;
    const children = loaded[fpNormPath(node.path)] || loadedRef.current[key] || cacheRef.current.get(key) || [];
    let kids = children;
    if (q && !childShowAll) {
      kids = children.filter((c) => (c.type === 'dir' ? subtreeMatch(c) : String(c.name || '').toLowerCase().includes(q)));
    }
    const hasKids = Boolean(node.hasChildren) || children.length > 0;
    const open = q ? (kids.length > 0 || Boolean(selfMatch && children.length > 0)) : expanded.has(key);
    const assigned = rolesAt(node.path);
    const badges = assigned.length ? (
      <span className="badges">
        {assigned.map((r) => (
          <span key={r} className={`badge ${r}`}>{roleDefs[r]?.badge || roleDefs[r]?.label || r}</span>
        ))}
      </span>
    ) : null;
    const cls = `row-item folder${samePath(node.path, browsePath) ? ' browse' : ''}${pending && samePath(pending.path, node.path) ? ' pending' : ''}${dragPath && samePath(dragPath, node.path) ? ' dragging' : ''}`;
    const isOpen = open && hasKids;
    const icon = isOpen ? <Icon name="folderOpen" /> : <Icon name="folder" />;
    const chev = hasKids ? (
      <button
        type="button"
        className="chev"
        data-path={node.path}
        aria-expanded={open}
        aria-label={`${open ? 'Tutup' : 'Buka'} subfolder ${name}`}
        title={`${open ? 'Tutup' : 'Buka'} subfolder`}
      >
        <Icon name="chevRight" />
      </button>
    ) : <span className="chev-spacer" aria-hidden="true" />;
    return (
      <React.Fragment key={node.path}>
        <div
          className={cls}
          role="treeitem"
          aria-expanded={open}
          data-path={node.path}
          data-type="folder"
          data-name={name}
          style={{ paddingLeft: depth * 12 }}
          draggable
          onDragStart={(e) => onRowDragStart(e, node.path)}
          onDragEnd={clearDrag}
        >
          {chev}
          <span className="ficon" aria-hidden="true">{icon}</span>
          <button
            type="button"
            className="name"
            data-path={node.path}
            data-type="folder"
            aria-label={`Folder ${name}`}
          >
            <span className="nm">{name}</span>
            {badges}
          </button>
          <button
            type="button"
            className="more"
            data-path={node.path}
            aria-label={`Tetapkan peran untuk folder ${name}`}
            title="Tetapkan peran"
          >
            <Icon name="dots" />
          </button>
        </div>
        {open && (
          <div role="group">
            {loading[key] && !children.length && (
              <div className="row-item file" style={{ paddingLeft: (depth + 1) * 12 }}>
                <span className="chev-spacer" />
                <span className="fx-tree-state">Memuat isi folder…</span>
              </div>
            )}
            {errors[key] && !children.length && (
              <div className="row-item file fx-row-error" role="alert" style={{ paddingLeft: (depth + 1) * 12 }}>
                <span className="chev-spacer" />
                <span className="fx-tree-state">⚠ {errors[key]}</span>
              </div>
            )}
            {kids.map((child) => {
              if (child.type === 'dir') return renderFolder(child, depth + 1, childShowAll);
              const ext = String(child.ext || '').toLowerCase();
              const isPdf = ext === 'pdf';
              return (
                <div
                  key={child.path || child.name}
                  className="row-item file"
                  data-type="file"
                  data-name={child.name}
                  style={{ paddingLeft: depth * 12 }}
                >
                  <span className="chev-spacer" aria-hidden="true" />
                  <span className={`ficon ${isPdf ? 'pdf' : 'img'}`} aria-hidden="true">
                    <Icon name={isPdf ? 'filePdf' : 'fileImg'} />
                  </span>
                  <button
                    type="button"
                    className="name"
                    data-type="file"
                    data-name={child.name}
                    aria-label={`Berkas ${child.name}`}
                  >
                    <span className="nm">{child.name}</span>
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </React.Fragment>
    );
  };

  if (!open) return null;

  const rootPath = browsePath ? fpAncestors(browsePath)[0] : '';
  const rootChildren = rootPath
    ? (loaded[fpNormPath(rootPath)] || loadedRef.current[fpNormPath(rootPath)] || cacheRef.current.get(fpNormPath(rootPath)) || [])
    : [];
  const rootNode = rootPath ? { type: 'dir', path: rootPath, name: fpBaseName(rootPath) || rootPath, hasChildren: true } : null;
  let treeContent;
  if (!browsePath) {
    treeContent = <div className="empty">Masukkan alamat folder, buka picker Windows, atau pilih folder dari riwayat.</div>;
  } else if (errors[fpNormPath(rootPath)] && !rootChildren.length) {
    treeContent = <div className="empty">⚠ {errors[fpNormPath(rootPath)]}</div>;
  } else if (loading[fpNormPath(rootPath)] && !rootChildren.length) {
    treeContent = <div className="empty">Memuat isi folder…</div>;
  } else if (!rootChildren.length && q) {
    treeContent = <div className="empty">Tidak ada folder atau berkas yang cocok dengan pencarian.</div>;
  } else if (!rootChildren.length) {
    treeContent = <div className="empty">Folder kosong. Pilih folder ini lewat Konfirmasi atau naik ke induk.</div>;
  } else if (q && !renderFolder(rootNode, 0, false)) {
    treeContent = <div className="empty">Tidak ada folder atau berkas yang cocok dengan pencarian.</div>;
  } else {
    treeContent = renderFolder(rootNode, 0, false);
  }
  const browseStats = browseLoaded ? summarizeNodes(browseLoaded) : null;
  const parentAvailable = Boolean(fpParentPath(browsePath));
  const statusLabel = mode === 'inspection' ? 'Pemeriksaan' : `Perawatan · ${Number(dual)} folder`;

  const renderCardButton = (label, action, role, cls = 'small', disabled = false) => (
    <button
      type="button"
      className={cls}
      data-action={action}
      data-role={role}
      disabled={disabled}
      onClick={() => {
        if (action === 'focus-role') setRoleChoiceSafe(role);
        else if (action === 'clear-role') clearRole(role);
        else if (action === 'toggle-manual') toggleManual(role);
      }}
    >{label}</button>
  );

  const renderRoleCard = (key) => {
    const def = roleDefs[key] || DEFAULT_ROLE_DEFS[key] || { label: key, title: key, badge: key, icon: 'folder' };
    let path = '';
    let emptyText = 'Belum dipilih';
    let tags = null;
    let desc = def.desc || '';
    let actions = null;
    if (key === 'source' || key === 'target') {
      path = roles[key] || '';
      tags = path ? <span className="tag auto">Terisi</span> : null;
      if (key === 'source') desc = def.desc || 'Wajib. PDF bertanda tangan boleh diproses.';
      actions = (
        <>
          {renderCardButton(path ? 'Ganti folder' : 'Pilih folder', 'focus-role', key, 'small', locked)}
          {path && renderCardButton('Kosongkan', 'clear-role', key, 'small bare', locked)}
        </>
      );
    } else if (key === 'photos' || key === 'edited') {
      const isManual = Boolean(manual[key]);
      const suffix = key === 'photos' ? '03_export_foto' : '04_photos_edited';
      path = isManual ? (roles[key] || '') : values.auto[key];
      emptyText = isManual ? 'Belum dipilih' : 'Menunggu lokasi induk';
      tags = isManual ? <span className="tag manual">Manual</span> : <span className="tag auto">Otomatis</span>;
      desc = def.customDesc
        ? def.desc
        : (isManual
          ? `Lokasi manual. Pilih folder lewat peran ${def.label} bila perlu.`
          : `Mengikuti ${values.isDual ? 'PDF target' : 'Sumber PDF'} · akhiran ${suffix}.`);
      actions = isManual ? (
        <>
          {renderCardButton('Pilih folder', 'focus-role', key, 'small', locked)}
          {renderCardButton('Otomatiskan', 'toggle-manual', key, 'small bare', locked)}
        </>
      ) : renderCardButton('Atur manual', 'toggle-manual', key, 'small', locked);
    } else if (key === 'out') {
      if (values.outMode === 'overwrite') {
        path = values.outDir || roles.source || '';
        tags = <span className="tag warn">Timpa Langsung</span>;
        desc = def.customDesc
          ? def.desc
          : `Berkas asli di folder sumber diganti setelah hasil valid. Contoh berkas: ${outExample.outName}.`;
        actions = null;
      } else if (values.outMode === 'manual') {
        path = roles.out || '';
        tags = <span className="tag manual">Manual</span>;
        desc = def.customDesc ? def.desc : `Berkas contoh: ${outExample.outName}.`;
        actions = (
          <>
            {renderCardButton('Pilih folder', 'focus-role', key, 'small', locked)}
            {renderCardButton('Otomatiskan', 'toggle-manual', key, 'small bare', locked)}
          </>
        );
      } else {
        path = values.outDir || '';
        tags = <span className="tag auto">Otomatis</span>;
        if (def.customDesc) desc = def.desc;
        else if (mode === 'inspection') desc = `Di samping sumber · ${outExample.outName}`;
        else desc = `Mengikuti ${values.isDual ? 'PDF target' : 'Sumber PDF'} · akhiran 05_pdf_merged. Berkas: ${outExample.outName}.`;
        actions = renderCardButton('Atur manual', 'toggle-manual', key, 'small', locked);
      }
    }
    const dragOver = dropRole === key;
    return (
      <article
        className={`card role-card${dragOver ? ' drag-over' : ''}`}
        data-card={key}
        key={key}
        onDragOver={(e) => onCardDragOver(e, key)}
        onDragLeave={(e) => onCardDragLeave(e, key)}
        onDrop={(e) => onCardDrop(e, key)}
      >
        <div className="card-title">
          <Icon name={def.icon || 'folder'} />
          <h3>{def.title || def.label}</h3>
          {tags}
        </div>
        <div className="path">{path ? path : <span className="muted">{emptyText}</span>}</div>
        {desc && <small>{desc}</small>}
        {actions && <div className="row">{actions}</div>}
      </article>
    );
  };

  const overwriteDisabled = locked || (mode === 'maintenance' && Number(dual) === 2);
  const owNote = (mode === 'maintenance' && Number(dual) === 2)
    ? 'Tidak tersedia untuk mode 2 folder.'
    : (mode === 'inspection'
      ? 'Default mati. Hasil default memakai akhiran _merged.pdf; bila aktif, PDF sumber diganti setelah hasil valid.'
      : 'Default mati. Bila aktif, PDF asli di folder sumber diganti setelah hasil valid.');
  const menuSheets = menu && menu.sheet;
  const menuStyle = menu && !menu.sheet
    ? {
      left: Math.max(8, Math.min(menu.x, (typeof window !== 'undefined' ? window.innerWidth : 1000) - 286)),
      top: Math.max(8, Math.min(menu.y, (typeof window !== 'undefined' ? window.innerHeight : 700) - 340)),
    }
    : undefined;

  let messages = null;
  if (lastError || validation.errors.length || validation.warnings.length || !validation.errors.length) {
    messages = (
      <>
        {lastError && (
          <div className="msg err" role="alert"><Icon name="alert" /><span>{lastError}</span></div>
        )}
        {!validation.errors.length && !lastError && (
          <div className="msg ok"><Icon name="check" /><span>Siap digunakan. Lokasi dan validasi sudah sesuai.</span></div>
        )}
        {validation.errors.map((t) => (
          <div className="msg err" key={t}><Icon name="alert" /><span>{t}</span></div>
        ))}
        {validation.warnings.map((t) => (
          <div className="msg warn" key={t}><Icon name="alert" /><span>{t}</span></div>
        ))}
      </>
    );
  }

  const dialogBody = (
    <>
        <header className="fx-topbar">
          <div className="fx-brand"><Icon name="menu" /><b>Sintelis Utility</b></div>
          <span className="fx-topbar-title" id="fx-title">{title}</span>
          <span className="tag">{statusLabel}</span>
          <span className="spacer" />
          {!inline && (
            <button type="button" className="fx-done" onClick={() => { if (typeof onClose === 'function') onClose(); }}>
              Selesai
            </button>
          )}
        </header>

        <main className="fx-layout">
          <section id="explorer" className="panel explorer" aria-label="Penjelajah folder internal">
            <div className="panel-head">
              <h1>Explorer</h1>
              {showModeToggle && typeof onModeChange === 'function' && (
                <div className="seg" role="group" aria-label="Jenis kegiatan">
                  <button
                    type="button"
                    id="mode-maintenance"
                    aria-pressed={mode !== 'inspection'}
                    disabled={locked}
                    onClick={() => onModeChange('maintenance')}
                  >Perawatan</button>
                  <button
                    type="button"
                    id="mode-inspection"
                    aria-pressed={mode === 'inspection'}
                    disabled={locked}
                    onClick={() => onModeChange('inspection')}
                  >Pemeriksaan</button>
                </div>
              )}
              {showModeToggle && typeof onDualChange === 'function' && mode === 'maintenance' && (
                <div className="seg" role="group" aria-label="Jumlah folder">
                  <button
                    type="button"
                    id="dual-1"
                    aria-pressed={Number(dual) !== 2}
                    disabled={locked}
                    onClick={() => onDualChange(1)}
                  >1 folder</button>
                  <button
                    type="button"
                    id="dual-2"
                    aria-pressed={Number(dual) === 2}
                    disabled={locked}
                    onClick={() => onDualChange(2)}
                  >2 folder</button>
                </div>
              )}
              <span className="spacer" />
              <small className="fx-readonly" hidden>{statusLabel}</small>
            </div>

            <div className="role-row">
              <label htmlFor="role-select">Peran</label>
              <select
                id="role-select"
                aria-label="Pilih peran folder"
                value={roleChoice}
                disabled={locked}
                onChange={(e) => setRoleChoiceSafe(e.target.value)}
              >
                {available.map((key) => (
                  <option key={key} value={key}>{roleDefs[key]?.label || key}</option>
                ))}
              </select>
              <small className="hint">Pilih peran lalu ketuk folder, lalu Konfirmasi. Atau ketuk ⋯ pada folder untuk menetapkan langsung.</small>
              <small className="hint desktop-hint">Desktop: seret baris folder ke kartu peran di Pengaturan. Berkas/data luar diabaikan.</small>
            </div>

            <div className="toolbar" role="toolbar" aria-label="Navigasi penjelajah">
              <button type="button" id="btn-up" title="Kembali ke induk" aria-label="Kembali ke induk" onClick={goUp}><Icon name="up" /></button>
              <button type="button" id="btn-back" title="Riwayat lokasi" aria-label="Riwayat lokasi" onClick={goBack}><Icon name="back" /></button>
              <button type="button" id="btn-refresh" title="Segarkan tampilan" aria-label="Segarkan tampilan" onClick={refresh}><Icon name="refresh" /></button>
              <button type="button" id="btn-reset" title="Reset penjelajah" aria-label="Reset penjelajah" onClick={resetExplorer}><Icon name="reset" /></button>
              <button type="button" id="btn-native" title="Picker Windows (opsional)" aria-label="Picker Windows" onClick={pickNative} disabled={locked}>Picker Windows…</button>
            </div>

            <form id="address-form" className="address-row" autoComplete="off" onSubmit={submitAddress}>
              <input
                id="address"
                type="text"
                spellCheck="false"
                aria-label="Alamat folder"
                placeholder="Masukkan alamat folder, mis. D:\Dinasan\2026"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
              />
              <button type="submit" id="btn-go" title="Buka alamat folder" aria-label="Buka alamat folder">Buka</button>
            </form>

            <div className="search-wrap">
              <span id="search-icon" aria-hidden="true"><Icon name="search" /></span>
              <input
                id="search"
                type="search"
                aria-label="Cari folder atau berkas"
                placeholder="Cari folder atau berkas…"
                autoComplete="off"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <button
                type="button"
                id="btn-clear-search"
                title="Hapus pencarian"
                aria-label="Hapus pencarian"
                hidden={!search}
                onClick={() => { setSearch(''); const el = document.getElementById('search'); if (el && el.focus) el.focus(); }}
              >
                <Icon name="close" />
              </button>
            </div>

            <div id="pending-bar" className="pending" ref={pendingBarRef} hidden={!pending}>
              <div>
                <small>Dipilih</small>
                <div id="pending-path" className="path">{pending ? pending.path : ''}</div>
              </div>
              <div className="row">
                <small>Peran: <b id="pending-role">{roleDefs[roleChoice]?.label || roleChoice}</b></small>
                <button
                  type="button"
                  id="btn-confirm"
                  className="primary small"
                  disabled={locked || !pending}
                  onClick={() => { if (pending) applyRole(roleChoice, pending.path); }}
                >Konfirmasi</button>
                <button type="button" id="btn-cancel" className="small" onClick={clearPending}>Batal</button>
              </div>
            </div>

            <div
              id="tree"
              className="tree"
              role="tree"
              aria-label="Pohon folder"
              ref={treeRef}
              onClick={onTreeClick}
              onContextMenu={onTreeContext}
              onTouchStart={onTouchStart}
              onTouchMove={onTouchMove}
              onTouchEnd={onTouchEnd}
              onTouchCancel={onTouchEnd}
            >
              {treeContent}
            </div>
            <div className="tree-foot">
              <small id="browse-info">
                {browsePath
                  ? `Lokasi dijelajahi: ${browsePath} · ${browseStats ? `${browseStats.dirs.length} subfolder, ${browseStats.files.length} berkas` : (errors[fpNormPath(browsePath)] ? errors[fpNormPath(browsePath)] : 'memuat isi folder…')}${parentAvailable ? ' · Induk tersedia' : ' · Folder teratas'}`
                  : 'Belum ada lokasi yang dijelajahi.'}
                {q ? ' · Pencarian hanya mencakup folder yang sudah dimuat.' : ''}
              </small>
            </div>
            {explorerFooter && <div className="fx-explorer-footer">{explorerFooter}</div>}
          </section>

          <section id="settings" className="panel settings" aria-label="Pengaturan peran dan hasil">
            <div id="settings-body">
              <div className="settings-head">
                <h2>Pengaturan</h2>
                <span className="tag warn">{statusLabel}</span>
              </div>
              <div className="cards">
                {available.map((key) => renderRoleCard(key))}
              </div>

              {showOverwrite && (
                <div className="card">
                  <label className="check" htmlFor="overwrite">
                    <input
                      id="overwrite"
                      type="checkbox"
                      checked={overwrite === true && !overwriteDisabled}
                      disabled={overwriteDisabled}
                      onChange={(e) => { if (typeof onOverwriteChange === 'function') onOverwriteChange(e.target.checked === true); }}
                    />
                    <span><b>Timpa Langsung</b><small>{owNote}</small></span>
                  </label>
                </div>
              )}

              {showExample && (
                <div className="card example">
                  <div className="card-title">
                    <Icon name="save" />
                    <h3>Contoh hasil</h3>
                    <span className="tag">{mode === 'inspection' ? 'Pemeriksaan' : 'Perawatan'}</span>
                  </div>
                  <div className="path">
                    {outExample.outPath
                      ? outExample.outPath
                      : <span className="muted">Belum ada lokasi hasil</span>}
                  </div>
                  <small>
                    {(mode === 'inspection' ? 'Pemeriksaan' : 'Perawatan')} · {overwrite ? 'Timpa Langsung aktif' : 'Timpa Langsung mati'}
                  </small>
                </div>
              )}

              <div className="validation" id="validation" aria-live="polite">{messages}</div>
              {actionBar && <div className="start-bar">{actionBar}</div>}
            </div>
          </section>
        </main>
        {layoutFooter && <div className="fx-layout-footer">{layoutFooter}</div>}

        <div
          id="ctx-menu"
          className={`ctx${menuSheets ? ' sheet' : ''}`}
          role="menu"
          aria-label="Tetapkan peran folder"
          hidden={!menu}
          ref={menuRef}
          style={menuStyle}
        >
          {menu && (
            <>
              <div className="ctx-head">
                <b>{fpBaseName(menu.path) || menu.path}</b>
                <small>{menu.path}</small>
              </div>
              {available.map((r) => (
                <button
                  key={r}
                  type="button"
                  role="menuitem"
                  className="ctx-item"
                  data-menu-role={r}
                  onClick={() => {
                    const p = menu.path;
                    closeMenu(true);
                    applyRole(r, p);
                  }}
                >
                  <Icon name={roleDefs[r]?.icon || 'folder'} />
                  <span>Tetapkan sebagai {roleDefs[r]?.label || r}</span>
                </button>
              ))}
              <div className="ctx-sep" />
              <button type="button" role="menuitem" className="ctx-item cancel" data-menu-cancel="1" onClick={() => closeMenu(true)}>
                <Icon name="close" /><span>Batal</span>
              </button>
            </>
          )}
        </div>

        <div id="toast" className="fx-toast" role="status" aria-live="polite" hidden={!toast}>{toast}</div>
    </>
  );

  if (inline) {
    return (
      <div className="fx-embed" onDragOver={onOverlayDragOver} onDrop={onOverlayDrop}>
        {dialogBody}
      </div>
    );
  }

  return (
    <div className="fx-overlay" onDragOver={onOverlayDragOver} onDrop={onOverlayDrop}>
      <div
        className="fx-dialog"
        role="dialog"
        aria-modal="true"
        aria-label="Penjelajah folder internal"
      >
        {dialogBody}
      </div>
    </div>
  );
}

export default FolderExplorer;
