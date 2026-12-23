import React, { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';

/**
 * Panel pohon folder read-only, gaya VS Code.
 *
 * Ekspor:
 *   TreeBody          — badan pohon satu root (dipakai ulang tiap grup)
 *   FolderGroupsPanel — grup folder + toggle mode + footer TAHAPAN (Bagian X revisi 2)
 *   FolderTreePanel   — pembungkus lama satu root (default export, kompatibilitas)
 *
 * Aturan: read-only, lazy 1 level/fetch, tanpa scan rekursif, rail 44 px,
 * status dot + title teks, skip nama sistem, sort folder dulu + natural sort,
 * error tampil di baris (bukan alert), tidak pernah menulis ke disk.
 */

const RAIL_PX = 46;
const TREE_PX = 345;

const norm = (p) => String(p || '').replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();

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

function statusOf(node, statusMap) {
  const s = statusMap[node.path] || node.status;
  if (!s || typeof s !== 'object') return null;
  if (s.processing) return { color: '#3b82f6', title: 'Sedang diproses', pulse: true };
  if (s.needCorrection > 0) return { color: '#ef4444', title: `Perlu koreksi: ${s.needCorrection} foto`, pulse: false };
  if (s.edited > 0) return { color: '#22c55e', title: `Sudah diedit: ${s.edited}/${s.total}`, pulse: false };
  return { color: '#eab308', title: `Belum diproses (${s.total || 0} foto)`, pulse: false };
}

const fmtSize = (n) => {
  const b = Number(n) || 0;
  if (b < 1024) return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(0)} KB`;
  return `${(b / 1024 / 1024).toFixed(1)} MB`;
};

/* ========================================================================== */
/* TreeBody — satu root, semua logika lazy / status / keyboard ada di sini     */
/* ========================================================================== */

export const TreeBody = memo(function TreeBody({
  rootPath = '',
  selectedPath = '',
  onSelect = null,
  storageKey = 'default',
  reloadToken = 0,
  onRootCount = null,
  onMissing = null,
  maxHeight = null,
  isActive = true,
}) {
  const [rootNodes, setRootNodes] = useState([]);
  const [rootError, setRootError] = useState('');
  const [loaded, setLoaded] = useState({});       // path -> nodes[]
  const [expanded, setExpanded] = useState({});   // path -> bool
  const [loading, setLoading] = useState({});     // path -> bool
  const [errors, setErrors] = useState({});       // path -> pesan
  const [statusMap, setStatusMap] = useState({}); // path -> asset-status
  const [focusIndex, setFocusIndex] = useState(-1);
  const loadedRef = useRef({});

  useEffect(() => { loadedRef.current = loaded; }, [loaded]);

  const fetchChildren = useCallback(async (path, { force = false } = {}) => {
    if (!force && loadedRef.current[path]) return loadedRef.current[path];
    setLoading((p) => ({ ...p, [path]: true }));
    setErrors((p) => ({ ...p, [path]: '' }));
    try {
      const res = await fetch(`/api/fs/tree?path=${encodeURIComponent(path)}&status=1`);
      const js = await res.json();
      if (!js.ok) throw new Error(js.error || 'Folder tidak ditemukan');
      const nodes = sortNodes(js.nodes || []);
      loadedRef.current[path] = nodes;
      setLoaded((p) => ({ ...p, [path]: nodes }));
      if (path === norm(rootPath) || path === rootPath) {
        if (typeof onMissing === 'function') onMissing(false);
        if (typeof onRootCount === 'function') onRootCount(nodes.length);
      }
      return nodes;
    } catch (err) {
      const msg = err.message || String(err);
      setErrors((p) => ({ ...p, [path]: msg }));
      if (path === norm(rootPath) || path === rootPath) {
        if (typeof onMissing === 'function') onMissing(msg);
        if (typeof onRootCount === 'function') onRootCount(0);
      }
      return [];
    } finally {
      setLoading((p) => ({ ...p, [path]: false }));
    }
  }, [rootPath, onMissing, onRootCount]);

  // Muat akar saat rootPath / token reload berubah, hanya saat panel aktif.
  useEffect(() => {
    if (!isActive) return undefined;
    let alive = true;
    if (!rootPath) { setRootNodes([]); setRootError(''); return undefined; }
    (async () => {
      setRootError('');
      const nodes = await fetchChildren(rootPath, { force: true });
      if (alive) setRootNodes(nodes);
    })();
    return () => { alive = false; };
  }, [isActive, rootPath, reloadToken, fetchChildren]);

  // Dot status: endpoint khusus saat node aset di-expand (fallback bila status=1 belum ada)
  const ensureStatus = useCallback(async (node) => {
    if (!node || node.type !== 'dir' || !(node.flags?.jpg > 0)) return;
    if (statusMap[node.path] || node.status) return;
    try {
      const res = await fetch(`/api/timemark/asset-status?path=${encodeURIComponent(node.path)}`);
      const js = await res.json();
      if (js.ok) setStatusMap((p) => ({ ...p, [node.path]: js }));
    } catch (_) { /* dot tetap memakai node.status bila ada */ }
  }, [statusMap]);

  // Auto-expand leluhur selectedPath
  useEffect(() => {
    let alive = true;
    if (!selectedPath || !rootNodes.length) return;
    (async () => {
      const target = norm(selectedPath);
      let list = rootNodes;
      for (let guard = 0; guard < 12 && alive; guard++) {
        const cand = list
          .filter((n) => n.type === 'dir' && norm(n.path) !== target && target.startsWith(`${norm(n.path)}/`))
          .sort((a, b) => String(b.path).length - String(a.path).length)[0];
        if (!cand) break;
        setExpanded((p) => (p[cand.path] ? p : { ...p, [cand.path]: true }));
        list = await fetchChildren(cand.path);
        if (!list.length) break;
      }
    })();
    return () => { alive = false; };
  }, [selectedPath, rootNodes, fetchChildren]);

  const toggleNode = useCallback(async (node) => {
    const path = node.path;
    if (expanded[path]) {
      setExpanded((p) => ({ ...p, [path]: false }));
      return;
    }
    setExpanded((p) => ({ ...p, [path]: true }));
    await Promise.all([fetchChildren(path), ensureStatus(node)]);
  }, [expanded, fetchChildren, ensureStatus]);

  // X11: onSelect menerima folder DAN berkas, keputusan ada di parent
  const choose = useCallback((node) => {
    if (typeof onSelect === 'function') onSelect(node.path, node);
  }, [onSelect]);

  // X16: baris akar memakai node sintetis; chevron/⟳ memuat ulang root ini saja
  const reloadRoot = useCallback(async () => {
    if (!rootPath) return;
    const nodes = await fetchChildren(rootPath, { force: true });
    setRootNodes(nodes);
  }, [rootPath, fetchChildren]);
  const rootName = rootPath ? (rootPath.split(/[\\/]/).filter(Boolean).pop() || rootPath) : '';
  const rootNode = useMemo(() => ({ path: rootPath, name: rootName, type: 'dir', ext: '' }), [rootPath, rootName]);

  // Baris yang terlihat (flatten) untuk keyboard navigasi
  const rows = useMemo(() => {
    const out = [];
    const walk = (nodes, depth) => {
      (nodes || []).forEach((n) => {
        out.push({ node: n, depth, placeholder: false });
        if (expanded[n.path]) {
          if (loaded[n.path]) walk(loaded[n.path], depth + 1);
          else out.push({ path: n.path, depth: depth + 1, placeholder: true });
        }
      });
    };
    walk(rootNodes, 1); // X16: anak mulai depth 1, depth 0 dipakai baris akar
    return out;
  }, [rootNodes, loaded, expanded]);

  const onKeyDown = (e) => {
    if (!['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Enter'].includes(e.key)) return;
    e.preventDefault();
    if (e.key === 'ArrowUp') setFocusIndex((i) => Math.max(0, i - 1));
    else if (e.key === 'ArrowDown') setFocusIndex((i) => Math.min(rows.length - 1, i + 1));
    else if (e.key === 'Enter' && rows[focusIndex]?.node) choose(rows[focusIndex].node);
    else if (rows[focusIndex]?.node) {
      const n = rows[focusIndex].node;
      if (e.key === 'ArrowRight' && n.type === 'dir' && !expanded[n.path]) toggleNode(n);
      if (e.key === 'ArrowLeft' && n.type === 'dir' && expanded[n.path]) toggleNode(n);
    }
  };

  const renderRow = useCallback((row, idx) => {
    if (row.placeholder) {
      return (
        <div key={`p-${row.path}`} style={{ padding: `3px 8px 3px ${8 + row.depth * 14}px`, fontSize: 11, color: '#64748b' }}>
          {loading[row.path] ? 'Memuat…' : (errors[row.path] ? `⚠ ${errors[row.path]}` : 'Kosong')}
        </div>
      );
    }
    const n = row.node;
    const isDir = n.type === 'dir';
    const isOpen = !!expanded[n.path];
    const isSelected = norm(selectedPath) === norm(n.path);
    const st = statusOf(n, statusMap);
    const canExpand = isDir && (n.hasChildren || loaded[n.path]?.length > 0);
    return (
      <div
        key={n.path}
        title={st?.title || n.path}
        onClick={() => choose(n)}
        style={{
          display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer',
          padding: `4px 8px 4px ${6 + row.depth * 14}px`,
          background: isSelected ? 'rgba(59,130,246,.18)' : (idx === focusIndex ? 'rgba(148,163,184,.12)' : 'transparent'),
          borderLeft: isSelected ? '2px solid var(--accent, #3b82f6)' : '2px solid transparent',
          color: isDir ? '#e2e8f0' : '#94a3b8', fontSize: 13, lineHeight: '21px',
          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
        }}
      >
        {isDir ? (
          <span
            onClick={(e) => { e.stopPropagation(); if (canExpand) toggleNode(n); }}
            title={canExpand ? (isOpen ? 'Tutup' : 'Buka') : 'Folder kosong'}
            style={{ width: 13, flex: '0 0 13px', textAlign: 'center', color: canExpand ? '#94a3b8' : '#475569', fontSize: 10 }}
          >{canExpand ? (isOpen ? '▼' : '▶') : '·'}</span>
        ) : <span style={{ width: 13, flex: '0 0 13px' }} />}
        <span style={{ flex: '0 0 auto' }}>{isDir ? '📁' : (n.ext === 'jpg' || n.ext === 'jpeg' ? '🖼️' : '📄')}</span>
        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{n.name}</span>
        {!isDir && n.size > 0 && <span style={{ marginLeft: 'auto', flex: '0 0 auto', fontSize: 10, color: '#64748b' }}>{fmtSize(n.size)}</span>}
        {st && <span title={st.title} style={{
          marginLeft: 'auto', flex: '0 0 auto', width: 8, height: 8, borderRadius: '50%',
          background: st.color, animation: st.pulse ? 'sintelisTreePulse 1.2s ease-in-out infinite' : 'none',
        }} />}
        {isDir && n.childCount > 0 && <span style={{ marginLeft: st ? 2 : 'auto', fontSize: 10, color: '#64748b' }}>{n.childCount}</span>}
      </div>
    );
  }, [toggleNode, choose, expanded, loading, errors, selectedPath, statusMap, focusIndex]); // X17

  return (
    <div onKeyDown={onKeyDown} tabIndex={0} style={{ display: 'flex', flexDirection: 'column', minHeight: 0, outline: 'none' }}>
      <style>{`@keyframes sintelisTreePulse{0%,100%{opacity:1}50%{opacity:.25}}`}</style>
      <div style={{ flex: 1, overflowY: 'auto', overflowX: 'hidden', padding: '4px 0', maxHeight: maxHeight || undefined }}>
        {!rootPath && <div style={{ padding: 10, fontSize: 11, color: '#64748b' }}>Pilih folder untuk mulai menjelajah.</div>}
        {rootError && <div style={{ padding: 10, fontSize: 11, color: '#f87171' }}>⚠ {rootError}</div>}

        {/* X16: baris akar — nama folder terpilih, selalu terbuka */}
        {rootPath && !rootError && (
          <div
            title={rootPath}
            onClick={() => choose(rootNode)}
            style={{
              display: 'flex', alignItems: 'center', gap: 5, cursor: 'pointer', padding: '5px 8px',
              background: 'rgba(148,163,184,.10)', color: '#f8fafc', fontSize: 13, fontWeight: 600,
              lineHeight: '21px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
              borderBottom: '1px solid var(--border-color)',
            }}
          >
            <span
              title="Muat ulang root ini"
              onClick={(e) => { e.stopPropagation(); reloadRoot(); }}
              style={{ width: 13, flex: '0 0 13px', textAlign: 'center', color: '#94a3b8', fontSize: 10 }}
            >▼</span>
            <span style={{ flex: '0 0 auto' }}>📁</span>
            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{rootName}</span>
            <span title="Jumlah isi folder" style={{ marginLeft: 'auto', flex: '0 0 auto', fontSize: 10, color: '#94a3b8' }}>{rootNodes.length}</span>
            <button
              type="button"
              title="Muat ulang root ini"
              onClick={(e) => { e.stopPropagation(); reloadRoot(); }}
              style={{ flex: '0 0 auto', background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: 11, padding: '0 2px' }}
            >⟳</button>
          </div>
        )}

        {rootNodes.map((n, i) => renderRow({ node: n, depth: 1, placeholder: false }, i))}
        {!rootNodes.length && rootPath && !rootError && <div style={{ padding: '4px 8px 4px 20px', fontSize: 11, color: '#64748b' }}>Folder kosong.</div>}
      </div>
    </div>
  );
}); // X17: memo

/* ========================================================================== */
/* GroupTree — pembungkus group dengan callback stabil (X17)                  */
/* ========================================================================== */

const GroupTree = memo(function GroupTree({ g, reloadToken, onSelectNode, onRootCount, onMissing, storageKey, maxHeight, isActive }) {
  const handleSelect = useCallback((path, node) => {
    if (typeof onSelectNode === 'function') onSelectNode(g.key, path, node);
  }, [onSelectNode, g.key]);
  const handleCount = useCallback((n) => {
    if (typeof onRootCount === 'function') onRootCount(g.key, n);
  }, [onRootCount, g.key]);
  const handleMissing = useCallback((v) => {
    if (typeof onMissing === 'function') onMissing(g.key, !!v);
  }, [onMissing, g.key]);
  return (
    <TreeBody
      rootPath={g.rootPath}
      selectedPath={g.selectedPath || ''}
      onSelect={handleSelect}
      storageKey={`${storageKey}.${g.key}`}
      reloadToken={reloadToken}
      onRootCount={handleCount}
      onMissing={handleMissing}
      maxHeight={maxHeight}
      isActive={isActive}
    />
  );
});

/* ========================================================================== */
/* FolderGroupsPanel — grup folder + mode + footer TAHAPAN                    */
/* ========================================================================== */

function chipColor(chip = '') {
  const c = String(chip).toLowerCase();
  if (c.includes('tidak ditemukan')) return '#ef4444';
  if (c.includes('ikut sumber') || c.includes('ikut target')) return '#93C5FD';
  if (c.includes('menunggu') || c.includes('belum')) return '#eab308';
  return '#FFB27A';
}

function stepDot(status = 'pending') {
  if (status === 'done') return { color: '#22c55e', title: 'Selesai', pulse: false };
  if (status === 'running') return { color: '#FF7300', title: 'Berjalan', pulse: true };
  if (status === 'error') return { color: '#ef4444', title: 'Galat', pulse: false };
  return { color: '#64748b', title: 'Menunggu', pulse: false };
}

export function FolderGroupsPanel({
  groups = [],
  activeKey = '',
  onSelectNode = null,
  onChangeRoot = null,
  onClearGroup = null,
  onToggleFollow = null,
  running = false,
  storageKey = 'groups',
  mode = 'single',
  onModeChange = null,
  lockMode = false,
  stepsReadOnly = false,
  isActive = true,
  steps = [],
  selectedSteps = [],
  onToggleStep = null,
  stepStatus = {},
  progress = '',
}) {
  const lsKey = `sintelis.tree.${storageKey}.collapsed`;
  const stepsLsKey = `sintelis.${storageKey}.stepsCollapsed`;
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem(lsKey) === '1'; } catch (_) { return false; }
  });
  const [stepsCollapsed, setStepsCollapsed] = useState(() => {
    try { return localStorage.getItem(stepsLsKey) === '1'; } catch (_) { return false; }
  });
  const [openKey, setOpenKey] = useState(() => activeKey || groups[0]?.key || '');
  const [counts, setCounts] = useState({});
  const [missing, setMissing] = useState({});
  const [reloadToken, setReloadToken] = useState(0);

  const setCollapsedBoth = useCallback((val) => {
    setCollapsed(val);
    try { localStorage.setItem(lsKey, val ? '1' : '0'); } catch (_) {}
  }, [lsKey]);

  const toggleSteps = useCallback(() => {
    setStepsCollapsed((v) => {
      const next = !v;
      try { localStorage.setItem(stepsLsKey, next ? '1' : '0'); } catch (_) {}
      return next;
    });
  }, [stepsLsKey]);

  // X17: callback stabil supaya memo TreeBody tidak jadi placebo
  const handleRootCount = useCallback((key, n) => {
    setCounts((prev) => (prev[key] === n ? prev : { ...prev, [key]: n }));
  }, []);
  const handleMissing = useCallback((key, v) => {
    setMissing((prev) => (!!prev[key] === !!v ? prev : { ...prev, [key]: !!v }));
  }, []);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'b' || e.key === 'B')) {
        e.preventDefault();
        setCollapsedBoth(!collapsed);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [collapsed, setCollapsedBoth]);

  // Probe keberadaan root sekali per perubahan path, hanya saat panel aktif
  // (termasuk mount awal tersembunyi tidak memicu scan).
  const rootsSig = groups.map((g) => `${g.key}:${g.rootPath || ''}`).join('|');
  const lastProbeRef = useRef('');
  useEffect(() => {
    if (!isActive) return undefined;
    if (lastProbeRef.current === rootsSig) return undefined;
    lastProbeRef.current = rootsSig;
    let alive = true;
    (async () => {
      const next = {};
      for (const g of groups) {
        if (!g.rootPath) { next[g.key] = false; continue; }
        // Root terbuka sudah diambil TreeBody lewat status=1 (isi + onMissing);
        // jangan pindai ulang akar yang sama dengan probe status=0.
        if (g.key === openKey) continue;
        try {
          const res = await fetch(`/api/fs/tree?path=${encodeURIComponent(g.rootPath)}&status=0`);
          const js = await res.json();
          next[g.key] = !js.ok;
        } catch (_) { next[g.key] = true; }
      }
      if (alive) setMissing((prev) => ({ ...prev, ...next }));
    })();
    return () => { alive = false; };
  }, [isActive, rootsSig, openKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const railButton = (g) => {
    const filled = !!(g.rootPath && !missing[g.key]);
    return (
      <button
        key={g.key}
        type="button"
        title={`${g.label}${g.rootPath ? ` — ${g.rootPath}` : ''}`}
        onClick={() => { setOpenKey(g.key); setCollapsedBoth(false); }}
        style={{ position: 'relative', background: openKey === g.key ? 'rgba(255,115,0,.16)' : 'transparent', border: '1px solid var(--border-color)', borderRadius: 6, width: 28, height: 28, cursor: 'pointer', color: '#e2e8f0', fontSize: 13 }}
      >
        {g.icon || '📁'}
        {filled && <span style={{ position: 'absolute', right: 1, top: 1, width: 5, height: 5, borderRadius: '50%', background: '#FF7300' }} />}
      </button>
    );
  };

  if (collapsed) {
    return (
      <aside
        title="Panel folder (Ctrl+B untuk membuka)"
        style={{ flex: `0 0 ${RAIL_PX}px`, width: RAIL_PX, minWidth: RAIL_PX, background: 'rgba(15,23,42,.55)', borderRight: '1px solid var(--border-color)', display: 'flex', flexDirection: 'column', alignItems: 'center', paddingTop: 8, gap: 8, transition: 'flex-basis .22s' }}
      >
        <button type="button" title="Buka panel folder (Ctrl+B)" onClick={() => setCollapsedBoth(false)}
          style={{ background: 'transparent', border: '1px solid var(--border-color)', color: '#e2e8f0', borderRadius: 6, width: 28, height: 28, cursor: 'pointer' }}>»</button>
        <span title="Tahapan terpilih" style={{ fontSize: 9, color: '#FFB27A', fontWeight: 700 }}>{selectedSteps.length}/{steps.length}</span>
        {groups.map(railButton)}
      </aside>
    );
  }

  return (
    <aside
      style={{ flex: `0 0 ${TREE_PX}px`, width: TREE_PX, minWidth: TREE_PX, maxWidth: TREE_PX, background: 'rgba(15,23,42,.55)', borderRight: '1px solid var(--border-color)', display: 'flex', flexDirection: 'column', transition: 'flex-basis .22s', outline: 'none', minHeight: 0 }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '7px 8px', borderBottom: '1px solid var(--border-color)' }}>
        <span style={{ fontSize: 12.5, fontWeight: 700, color: '#94a3b8', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title="Folder Timemark">FOLDER</span>
        <button type="button" title="Muat ulang root aktif" onClick={() => setReloadToken((t) => t + 1)}
          style={{ marginLeft: 'auto', background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: 13 }}>⟳</button>
        <button type="button" title="Ciutkan panel (Ctrl+B)" onClick={() => setCollapsedBoth(true)}
          style={{ background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: 14 }}>«</button>
      </div>

      {/* X13: segmented mode, tepat di bawah header (disembunyikan saat mode terkunci) */}
      {!lockMode && (
      <div style={{ display: 'flex', gap: 4, padding: '6px 7px', borderBottom: '1px solid var(--border-color)' }}>
        {[['single', '1 Folder'], ['dual', '2 Folder']].map(([key, label]) => (
          <button
            key={key}
            type="button"
            disabled={running}
            title={running ? 'Hentikan proses dulu' : `Pakai mode ${label}`}
            onClick={() => { if (!running && typeof onModeChange === 'function') onModeChange(key); }}
            style={{
              flex: 1, fontSize: 12.5, padding: '5px 6px', borderRadius: 5,
              background: mode === key ? 'var(--accent)' : 'var(--bg-secondary)',
              color: mode === key ? '#ffffff' : 'var(--text-secondary)',
              border: `1px solid ${mode === key ? 'var(--accent)' : 'var(--border-color)'}`,
              cursor: running ? 'not-allowed' : 'pointer', opacity: running ? 0.55 : 1,
            }}
          >{label}</button>
        ))}
      </div>
      )}

      <div style={{ flex: 1, minHeight: 0, overflowY: 'auto', overflowX: 'hidden' }}>
        {groups.map((g) => {
          const isOpen = openKey === g.key;
          const isGroupActive = g.key === activeKey;
          const isMissing = !!missing[g.key];
          const count = counts[g.key] ?? g.total ?? 0;
          const canFollow = g.key === 'foto' || g.key === 'simpan';
          return (
            <div key={g.key} style={{ opacity: g.dim ? 0.55 : 1, borderLeft: isGroupActive ? '2px solid var(--accent, #FF7300)' : '2px solid transparent', background: isGroupActive ? 'rgba(255,115,0,.05)' : 'transparent' }}>
              <div
                role="button"
                tabIndex={0}
                title={`${g.label}${g.rootPath ? ` — ${g.rootPath}` : ''}`}
                onClick={() => setOpenKey(isOpen ? '' : g.key)}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpenKey(isOpen ? '' : g.key); } }}
                style={{ display: 'flex', alignItems: 'center', gap: 5, height: 34, padding: '0 8px', cursor: 'pointer', color: '#e2e8f0' }}
              >
                <span style={{ width: 9, flex: '0 0 9px', fontSize: 8, color: '#94a3b8' }}>{isOpen ? '▼' : '▶'}</span>
                <span style={{ width: 14, flex: '0 0 14px', fontSize: 14 }}>{g.icon || '📁'}</span>
                <span style={{ fontSize: 12.5, letterSpacing: '.03em', fontWeight: 700, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{g.label}</span>
                <span title={isMissing ? (g.rootPath || '') : (g.chip || '')} style={{ marginLeft: 'auto', flex: '0 0 auto', fontSize: 11, fontWeight: 600, color: chipColor(isMissing ? 'tidak ditemukan' : g.chip) }}>{isMissing ? 'tidak ditemukan' : (g.chip || 'belum')}</span>
                {count > 0 && <span style={{ flex: '0 0 auto', fontSize: 11.5, color: '#64748b' }}>{count}</span>}
              </div>

              {isOpen && (
                <div style={{ paddingBottom: 6 }}>
                  {g.rootPath && !isMissing ? (
                    <GroupTree
                      g={g}
                      reloadToken={reloadToken}
                      onSelectNode={onSelectNode}
                      onRootCount={handleRootCount}
                      onMissing={handleMissing}
                      storageKey={storageKey}
                      maxHeight="30vh"
                      isActive={isActive}
                    />
                  ) : (
                    <div style={{ padding: '8px 10px' }}>
                      {isMissing && (
                        <div style={{ fontSize: 11, color: '#ef4444', marginBottom: 8 }} title={g.rootPath}>⚠ tidak ditemukan: {g.rootPath}</div>
                      )}
                      {!g.rootPath && (
                        <>
                          <div style={{ fontSize: 12, color: '#cbd5e1', marginBottom: 4 }}>📂 Buka Folder {g.label}</div>
                          <div style={{ fontSize: 10, color: '#64748b', lineHeight: 1.5 }}>
                            Pilih root folder untuk grup ini.<br />Grup lain tidak ikut berubah.
                          </div>
                        </>
                      )}
                    </div>
                  )}

                  {g.lockedReason && (
                    <div style={{ padding: '5px 8px', borderTop: '1px solid var(--border-color)', fontSize: 10.5, color: '#34d399', lineHeight: 1.45 }}>
                      🔒 {g.lockedReason}
                    </div>
                  )}

                  {!g.lockedReason && (
                  <div style={{ display: 'flex', gap: 4, padding: '4px 7px', borderTop: '1px solid var(--border-color)' }}>
                    <button
                      type="button"
                      disabled={running}
                      title={running ? 'Hentikan proses dulu' : 'Ganti root folder grup ini'}
                      onClick={() => { if (!running && typeof onChangeRoot === 'function') onChangeRoot(g.key); }}
                      style={{ flex: 1, fontSize: 12, padding: '4px 5px', background: 'rgba(255,115,0,.12)', border: '1px solid rgba(255,115,0,.35)', color: '#FFB27A', borderRadius: 4, cursor: running ? 'not-allowed' : 'pointer', opacity: running ? 0.5 : 1 }}
                    >Ganti folder…</button>
                    <button
                      type="button"
                      title="Kosongkan slot grup ini"
                      onClick={() => { if (typeof onClearGroup === 'function') onClearGroup(g.key); }}
                      style={{ fontSize: 12, padding: '4px 6px', background: 'transparent', border: '1px solid var(--border-color)', color: '#94a3b8', borderRadius: 4, cursor: 'pointer' }}
                    >✕ Kosongkan</button>
                  </div>
                  )}
                  {canFollow && !g.lockedReason && (
                    <div style={{ padding: '0 7px 2px' }}>
                      <button
                        type="button"
                        title={g.followOf ? 'Lepas ikut folder anchor' : 'Ikut lagi folder anchor'}
                        onClick={() => { if (typeof onToggleFollow === 'function') onToggleFollow(g.key); }}
                        style={{ width: '100%', fontSize: 11.5, padding: '4px 4px', background: 'transparent', border: '1px dashed var(--border-color)', color: g.followOf ? '#93C5FD' : '#94a3b8', borderRadius: 4, cursor: 'pointer' }}
                      >{g.followOf ? 'Pilih folder sendiri…' : `↺ Ikut ${mode === 'dual' ? 'TARGET' : 'SUMBER'}`}</button>
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      <div style={{ padding: '5px 8px', borderTop: '1px solid var(--border-color)', fontSize: 11.5, color: '#64748b' }}>
        klik pilih · ▸ buka · Ganti folder = root · Ctrl+B ciutkan
      </div>

      {/* X14: footer TAHAPAN bisa dilipat sendiri */}
      <div style={{ flex: '0 0 auto', borderTop: '1px solid var(--border-color)' }}>
        <div
          role="button"
          tabIndex={0}
          title="Tampilkan/sembunyikan daftar tahapan"
          onClick={toggleSteps}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleSteps(); } }}
          style={{ display: 'flex', alignItems: 'center', gap: 6, height: 28, padding: '0 8px', cursor: 'pointer', color: '#cbd5e1' }}
        >
          <span style={{ fontSize: 12.5, fontWeight: 700, letterSpacing: '.03em' }}>TAHAPAN</span>
          <span style={{ fontSize: 11.5, color: '#FFB27A', fontWeight: 700 }}>{selectedSteps.length}/{steps.length}</span>
          <span style={{ marginLeft: 'auto', fontSize: 9, color: '#94a3b8' }}>{stepsCollapsed ? '▶' : '▼'}</span>
        </div>
        {!stepsCollapsed && (
          <div style={{ paddingBottom: 4 }}>
            {steps.map((s) => {
              const checked = selectedSteps.includes(s.id);
              const dot = stepDot(stepStatus[s.key] || 'pending');
              return (
                <div
                  key={s.id}
                  title={s.name}
                  onClick={() => { if (!running && !stepsReadOnly && typeof onToggleStep === 'function') onToggleStep(s.id); }}
                  style={{
                    display: 'flex', alignItems: 'center', gap: 6, height: 26, padding: '0 8px',
                    cursor: (running || stepsReadOnly) ? 'default' : 'pointer', opacity: checked ? 1 : 0.6,
                  }}
                >
                  <input type="checkbox" checked={checked} disabled={running} readOnly style={{ width: 15, height: 15, margin: 0, flex: '0 0 15px' }} />
                  <span style={{ fontSize: 12.5, color: checked ? '#e2e8f0' : '#94a3b8', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{s.short || s.name}</span>
                  {(stepStatus[s.key] === 'running' && progress) && (
                    <span style={{ marginLeft: 'auto', fontSize: 11, color: '#94a3b8', flex: '0 0 auto' }}>{progress}</span>
                  )}
                  <span title={dot.title} style={{
                    marginLeft: (stepStatus[s.key] === 'running' && progress) ? 2 : 'auto',
                    flex: '0 0 6px', width: 6, height: 6, borderRadius: '50%', background: dot.color,
                    animation: dot.pulse ? 'sintelisTreePulse 1.2s ease-in-out infinite' : 'none',
                  }} />
                </div>
              );
            })}
          </div>
        )}
      </div>
    </aside>
  );
}

/* ========================================================================== */
/* FolderTreePanel — pembungkus lama satu root (default export)               */
/* ========================================================================== */

export default function FolderTreePanel({
  rootPath = '',
  selectedPath = '',
  onSelect = null,
  onToggleCollapse = null,
  storageKey = 'default',
}) {
  const lsKey = `sintelis.tree.${storageKey}.collapsed`;
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem(lsKey) === '1'; } catch (_) { return false; }
  });
  const [reloadToken, setReloadToken] = useState(0);

  const setCollapsedBoth = useCallback((val) => {
    setCollapsed(val);
    try { localStorage.setItem(lsKey, val ? '1' : '0'); } catch (_) {}
    if (typeof onToggleCollapse === 'function') onToggleCollapse(val);
  }, [lsKey, onToggleCollapse]);

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === 'b' || e.key === 'B')) {
        e.preventDefault();
        setCollapsedBoth(!collapsed);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [collapsed, setCollapsedBoth]);

  if (collapsed) {
    return (
      <aside
        title="Panel folder (Ctrl+B untuk membuka)"
        style={{ flex: `0 0 ${RAIL_PX}px`, width: RAIL_PX, minWidth: RAIL_PX, background: 'rgba(15,23,42,.55)', borderRight: '1px solid var(--border-color)', display: 'flex', flexDirection: 'column', alignItems: 'center', paddingTop: 8, gap: 10, transition: 'flex-basis .22s' }}
      >
        <button type="button" title="Buka panel folder (Ctrl+B)" onClick={() => setCollapsedBoth(false)}
          style={{ background: 'transparent', border: '1px solid var(--border-color)', color: '#e2e8f0', borderRadius: 6, width: 28, height: 28, cursor: 'pointer' }}>»</button>
        <span title={`Akar: ${rootPath || '-'}`} style={{ fontSize: 10, color: '#64748b', writingMode: 'vertical-rl', textOrientation: 'mixed', letterSpacing: 1 }}>FOLDER</span>
      </aside>
    );
  }

  return (
    <aside
      style={{ flex: `0 0 ${TREE_PX}px`, width: TREE_PX, minWidth: TREE_PX, maxWidth: TREE_PX, background: 'rgba(15,23,42,.55)', borderRight: '1px solid var(--border-color)', display: 'flex', flexDirection: 'column', transition: 'flex-basis .22s', outline: 'none', minHeight: 0 }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '7px 8px', borderBottom: '1px solid var(--border-color)' }}>
        <span style={{ fontSize: 11, fontWeight: 700, color: '#94a3b8', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
          title={rootPath}>FOLDER · {rootPath ? rootPath.split(/[\\/]/).filter(Boolean).pop() : '-'}</span>
        <button type="button" title="Muat ulang root" onClick={() => setReloadToken((t) => t + 1)}
          style={{ marginLeft: 'auto', background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: 13 }}>⟳</button>
        <button type="button" title="Ciutkan panel (Ctrl+B)" onClick={() => setCollapsedBoth(true)}
          style={{ background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: 14 }}>«</button>
      </div>
      <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
        <TreeBody rootPath={rootPath} selectedPath={selectedPath} onSelect={onSelect} storageKey={storageKey} reloadToken={reloadToken} />
      </div>
      <div style={{ padding: '5px 8px', borderTop: '1px solid var(--border-color)', fontSize: 10, color: '#64748b' }}>
        ↑↓ pilih · → buka · Enter pakai · Ctrl+B ciutkan
      </div>
    </aside>
  );
}
