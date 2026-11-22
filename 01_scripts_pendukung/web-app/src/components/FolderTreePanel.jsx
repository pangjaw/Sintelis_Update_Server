import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

/**
 * Panel pohon folder read-only, gaya VS Code. Dipakai ulang lintas modul.
 *
 * Props:
 *   rootPath          path absolut node akar
 *   selectedPath      path yang disorot (leluhurnya auto-expand)
 *   onSelect(path, node)
 *   onToggleCollapse(collapsed)
 *   storageKey        key localStorage: sintelis.tree.<key>.collapsed
 *
 * Aturan: read-only, lazy 1 level/fetch, tanpa scan rekursif, rail 44 px,
 * status dot + title teks, skip nama sistem, sort folder dulu + natural sort,
 * error tampil di baris (bukan alert), tidak pernah menulis ke disk.
 */

const RAIL_PX = 44;
const TREE_PX = 280;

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

  const setCollapsedBoth = useCallback((val) => {
    setCollapsed(val);
    try { localStorage.setItem(lsKey, val ? '1' : '0'); } catch (_) {}
    if (typeof onToggleCollapse === 'function') onToggleCollapse(val);
  }, [lsKey, onToggleCollapse]);

  // Ctrl+B — toggle ciut/terbuka (skala global panel)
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

  const fetchChildren = useCallback(async (path, { force = false } = {}) => {
    if (!force && loadedRef.current[path]) return loadedRef.current[path];
    setLoading((p) => ({ ...p, [path]: true }));
    setErrors((p) => ({ ...p, [path]: '' }));
    try {
      const res = await fetch(`/api/fs/tree?path=${encodeURIComponent(path)}&status=1`);
      const js = await res.json();
      if (!js.ok) throw new Error(js.error || 'Gagal memuat folder');
      const nodes = sortNodes(js.nodes || []);
      loadedRef.current[path] = nodes;
      setLoaded((p) => ({ ...p, [path]: nodes }));
      return nodes;
    } catch (err) {
      setErrors((p) => ({ ...p, [path]: err.message || String(err) }));
      return [];
    } finally {
      setLoading((p) => ({ ...p, [path]: false }));
    }
  }, []);

  // Muat akar saat rootPath berubah
  useEffect(() => {
    let alive = true;
    if (!rootPath) { setRootNodes([]); setRootError(''); return; }
    (async () => {
      setRootError('');
      const nodes = await fetchChildren(rootPath, { force: true });
      if (alive) setRootNodes(nodes);
    })();
    return () => { alive = false; };
  }, [rootPath, fetchChildren]);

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

  const choose = useCallback((node) => {
    if (node.type !== 'dir') return;
    if (typeof onSelect === 'function') onSelect(node.path, node);
  }, [onSelect]);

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
    walk(rootNodes, 0);
    return out;
  }, [rootNodes, loaded, expanded]);

  const onKeyDown = (e) => {
    if (collapsed) return;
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

  const renderRow = (row, idx) => {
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
          display: 'flex', alignItems: 'center', gap: 5, cursor: isDir ? 'pointer' : 'default',
          padding: `4px 8px 4px ${6 + row.depth * 14}px`,
          background: isSelected ? 'rgba(59,130,246,.18)' : (idx === focusIndex ? 'rgba(148,163,184,.12)' : 'transparent'),
          borderLeft: isSelected ? '2px solid var(--accent, #3b82f6)' : '2px solid transparent',
          color: isDir ? '#e2e8f0' : '#94a3b8', fontSize: 12, lineHeight: '18px',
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
        {st && <span title={st.title} style={{
          marginLeft: 'auto', flex: '0 0 auto', width: 8, height: 8, borderRadius: '50%',
          background: st.color, animation: st.pulse ? 'sintelisTreePulse 1.2s ease-in-out infinite' : 'none',
        }} />}
        {isDir && n.childCount > 0 && <span style={{ marginLeft: st ? 2 : 'auto', fontSize: 10, color: '#64748b' }}>{n.childCount}</span>}
      </div>
    );
  };

  if (collapsed) {
    return (
      <aside
        title="Panel folder (Ctrl+B untuk membuka)"
        style={{ flex: `0 0 ${RAIL_PX}px`, width: RAIL_PX, minWidth: RAIL_PX, background: 'rgba(15,23,42,.55)', borderRight: '1px solid var(--border-color)', display: 'flex', flexDirection: 'column', alignItems: 'center', paddingTop: 8, gap: 10, transition: 'flex-basis .22s' }}
      >
        <button type="button" title="Buka panel folder (Ctrl+B)" onClick={() => setCollapsedBoth(false)}
          style={{ background: 'transparent', border: '1px solid var(--border-color)', color: '#e2e8f0', borderRadius: 6, width: 28, height: 28, cursor: 'pointer' }}>»</button>
        <span title={`Akar: ${rootPath || '-'}`} style={{ fontSize: 10, color: '#64748b', writingMode: 'vertical-rl', textOrientation: 'mixed', letterSpacing: 1 }}>
          FOLDER · {rootNodes.length}
        </span>
      </aside>
    );
  }

  return (
    <aside
      onKeyDown={onKeyDown}
      tabIndex={0}
      style={{ flex: `0 0 ${TREE_PX}px`, width: TREE_PX, minWidth: TREE_PX, maxWidth: TREE_PX, background: 'rgba(15,23,42,.55)', borderRight: '1px solid var(--border-color)', display: 'flex', flexDirection: 'column', transition: 'flex-basis .22s', outline: 'none' }}
    >
      <style>{`@keyframes sintelisTreePulse{0%,100%{opacity:1}50%{opacity:.25}}`}</style>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '7px 8px', borderBottom: '1px solid var(--border-color)' }}>
        <span style={{ fontSize: 11, fontWeight: 700, color: '#94a3b8', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
          title={rootPath}>FOLDER · {rootPath ? rootPath.split(/[\\/]/).filter(Boolean).pop() : '-'}</span>
        <button type="button" title="Ciutkan panel (Ctrl+B)" onClick={() => setCollapsedBoth(true)}
          style={{ marginLeft: 'auto', background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer', fontSize: 14 }}>«</button>
      </div>
      <div style={{ flex: 1, overflowY: 'auto', overflowX: 'hidden', padding: '4px 0' }}>
        {!rootPath && <div style={{ padding: 10, fontSize: 11, color: '#64748b' }}>Pilih folder untuk mulai menjelajah.</div>}
        {rootError && <div style={{ padding: 10, fontSize: 11, color: '#f87171' }}>⚠ {rootError}</div>}
        {rootNodes.map((n, i) => renderRow({ node: n, depth: 0, placeholder: false }, i))}
        {!rootNodes.length && rootPath && !rootError && <div style={{ padding: 10, fontSize: 11, color: '#64748b' }}>Folder kosong.</div>}
      </div>
      <div style={{ padding: '5px 8px', borderTop: '1px solid var(--border-color)', fontSize: 10, color: '#64748b' }}>
        ↑↓ pilih · → buka · Enter pakai · Ctrl+B ciutkan
      </div>
    </aside>
  );
}
