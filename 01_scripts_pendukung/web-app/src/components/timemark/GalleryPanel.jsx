import { useState, useEffect, useMemo, useRef } from 'react';
import { MASTER_CATEGORIES, CATEGORY_LABEL_MAP, normalizeCategory } from '../../utils/masterAssets';
import ManualCropModal from './ManualCropModal';
import './GalleryPanel.css';

// =============================================================================
// Helper Tanggal Pekerjaan (format Indonesia, multi-tanggal, tanpa jam)
// =============================================================================
const MISSING_FILTER_VALUE = '__missing__';
const ID_MONTHS = [
  'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
  'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'
];
const MONTH_ALIASES = {
  jan: 0, januari: 0, january: 0,
  feb: 1, februari: 1, february: 1, peb: 1,
  mar: 2, maret: 2, march: 2,
  apr: 3, april: 3,
  mei: 4, may: 4,
  jun: 5, juni: 5, june: 5,
  jul: 6, juli: 6, july: 6,
  agu: 7, agt: 7, ags: 7, agustus: 7, aug: 7, august: 7,
  sep: 8, sept: 8, september: 8,
  okt: 9, oktober: 9, oct: 9, october: 9,
  nov: 10, nop: 10, november: 10,
  des: 11, desember: 11, dec: 11, december: 11
};

function makeIsoDate(year, monthIndex, day) {
  const y = Number(year);
  const m = Number(monthIndex);
  const d = Number(day);
  if (!Number.isInteger(y) || !Number.isInteger(m) || !Number.isInteger(d)) return '';
  if (y < 1900 || y > 2200 || m < 0 || m > 11 || d < 1 || d > 31) return '';
  const dt = new Date(Date.UTC(y, m, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m || dt.getUTCDate() !== d) return '';
  return `${String(y).padStart(4, '0')}-${String(m + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function monthIndexFromName(token) {
  const key = String(token || '').toLowerCase().replace(/\./g, '').trim();
  return Object.prototype.hasOwnProperty.call(MONTH_ALIASES, key) ? MONTH_ALIASES[key] : -1;
}

function parseDateStrings(text) {
  const out = [];
  const push = (iso) => { if (iso && !out.includes(iso)) out.push(iso); };
  const src = String(text || '');
  if (!src.trim()) return out;

  let m;
  const isoRe = /\b(\d{4})-(\d{1,2})-(\d{1,2})\b/g;
  while ((m = isoRe.exec(src))) push(makeIsoDate(m[1], Number(m[2]) - 1, m[3]));

  const dmyRe = /\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b/g;
  while ((m = dmyRe.exec(src))) {
    const a = Number(m[1]);
    const b = Number(m[2]);
    // Data Indonesia hari-bulan; fallback bulan-hari hanya bila jelas valid.
    let iso = makeIsoDate(m[3], b - 1, a);
    if (!iso && b <= 12) iso = makeIsoDate(m[3], a - 1, b);
    push(iso);
  }

  const dMonYRe = /\b(\d{1,2})\s+([A-Za-zÀ-ÿ]+)\.?\s+(\d{4})\b/g;
  while ((m = dMonYRe.exec(src))) {
    const mi = monthIndexFromName(m[2]);
    if (mi >= 0) push(makeIsoDate(m[3], mi, m[1]));
  }

  const monDYRe = /\b([A-Za-zÀ-ÿ]+)\.?\s+(\d{1,2}),?\s+(\d{4})\b/g;
  while ((m = monDYRe.exec(src))) {
    const mi = monthIndexFromName(m[1]);
    if (mi >= 0) push(makeIsoDate(m[3], mi, m[2]));
  }

  return out;
}

function formatDateId(iso) {
  const m = String(iso || '').match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return '';
  const monthIdx = Number(m[2]) - 1;
  if (monthIdx < 0 || monthIdx > 11) return '';
  return `${Number(m[3])} ${ID_MONTHS[monthIdx]} ${m[1]}`;
}

function getPhotoDateText(asset, photo, photoName) {
  const direct = photo?.meta?.dateText;
  if (direct && String(direct).trim()) return String(direct).trim();
  const base = String(asset?.dateText || '').trim();
  if (!base) return '';
  if (photoName === '50.jpg') return helperCalculateDate(base, '50');
  if (photoName === '100.jpg') return helperCalculateDate(base, '100');
  return base;
}

// =============================================================================
// Helper Kalkulasi Tanggal Otomatis (0%, 50%, 100%)
// =============================================================================
function helperCalculateDate(baseDate, photoStem) {
  let cleanDate = (baseDate || '').trim();
  const m = cleanDate.match(/^(.*?\d{4})\s+(\d{2}):(\d{2})$/);
  if (!m) {
    if (cleanDate) {
      const defaultTime = photoStem === '50' ? '08:22' : (photoStem === '100' ? '08:45' : '08:00');
      return `${cleanDate} ${defaultTime}`;
    }
    return cleanDate;
  }

  const [_, datePart, hh, mm] = m;
  let totalMin = parseInt(hh, 10) * 60 + parseInt(mm, 10);
  let pct = 0;
  if (photoStem === '50') pct = 50;
  else if (photoStem === '100') pct = 100;
  const duration = 45;
  totalMin += Math.round((pct * duration) / 100);

  const newHH = String(Math.floor(totalMin / 60) % 24).padStart(2, '0');
  const newMM = String(totalMin % 60).padStart(2, '0');
  return `${datePart} ${newHH}:${newMM}`;
}

const getDetectorInfo = (det) => {
  if (det === 'paddle_ocr' || det === 'lama_ai') {
    return {
      label: 'LaMa AI (Hapus Teks)',
      shortLabel: 'LaMa AI',
      icon: '',
      gradient: 'linear-gradient(135deg, #059669 0%, #10b981 100%)',
      btnBg: 'rgba(16, 185, 129, 0.2)',
      btnColor: '#34d399',
      border: '1px solid #10b981',
      shadow: '0 2px 6px rgba(16, 185, 129, 0.4)'
    };
  }
  if (det === 'timpa_tanggal') {
    return {
      label: 'Timpa Tanggal',
      shortLabel: 'Timpa',
      icon: '🎯',
      gradient: 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
      btnBg: 'rgba(2, 132, 199, 0.2)',
      btnColor: '#38bdf8',
      border: '1px solid #0284c7',
      shadow: '0 2px 6px rgba(2, 132, 199, 0.4)'
    };
  }
  if (det === 'google_vision') {
    return {
      label: 'Google AI Vision',
      shortLabel: 'AI Vision',
      icon: '✨',
      gradient: 'linear-gradient(135deg, #7e22ce 0%, #9333ea 100%)',
      btnBg: 'rgba(168, 85, 247, 0.2)',
      btnColor: '#c084fc',
      border: '1px solid #a855f7',
      shadow: '0 2px 6px rgba(147, 51, 234, 0.4)'
    };
  }
  return {
    label: 'Metode Biasa (HSV)',
    shortLabel: 'HSV',
    icon: '⚡',
    gradient: 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
    btnBg: 'rgba(2, 132, 199, 0.2)',
    btnColor: '#38bdf8',
    border: '1px solid #0284c7',
    shadow: '0 2px 6px rgba(2, 132, 199, 0.4)'
  };
};

// =============================================================================
// PhotoStage — bidang foto utuh aktual (rasio asli) di dalam kotak .photo.
// Overlay, stempel 300x300, dan drag memakai .photoField ini, bukan kotak luar.
// =============================================================================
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
        <div
          className="photoField"
          style={fit ? { width: `${fit.w}px`, height: `${fit.h}px` } : { width: '100%', height: '100%' }}
        >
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
        <span className="posThumbEmpty">Foto belum tersedia</span>
      )}
    </div>
  );
}

// =============================================================================
// Komponen Kotak Timemark Interaktif yang Dapat Digeser (Inline Draggable Box)
// =============================================================================
function InlineTimemarkBox({
  asset,
  photo,
  photoName,
  targetKey,
  localCoord,
  exportDir,
  editedDir = '',
  activeDetector = 'paddle_ocr',
  cardHeight = 220, // Bagian N3: tinggi kartu tampil, dipakai untuk EM 4% proporsional
  lastTimemarkPos,
  onPosChange,
  onSaved,
  onOpenModal,
  stampId = '',
  variant = 'card'
}) {
  const boxRef = useRef(null);
  const editedDirRef = useRef(editedDir);
  editedDirRef.current = editedDir;
  const isValidCoord = (n) => typeof n === 'number' && !isNaN(n) && n >= 0 && n <= 295;
  const validMetaX = (photo?.meta?.xPos !== undefined && photo?.meta?.xPos !== null) ? Number(photo.meta.xPos) : null;
  const validMetaY = (photo?.meta?.yPos !== undefined && photo?.meta?.yPos !== null) ? Number(photo.meta.yPos) : null;

  // Prioritaskan koordinat lokal yang baru saja digeser user pada foto ini
  const initialX = isValidCoord(localCoord?.x) ? localCoord.x : (isValidCoord(validMetaX) ? validMetaX : 14);
  const initialY = isValidCoord(localCoord?.y) ? localCoord.y : (isValidCoord(validMetaY) ? validMetaY : 220);
  const [pos, setPos] = useState({
    x: initialX,
    y: initialY
  });
  const [dragging, setDragging] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);

  useEffect(() => {
    // Sinkronisasi posisi jika foto ini memiliki koordinat lokal tersimpan sendiri atau meta tersimpan
    if (isValidCoord(localCoord?.x) && isValidCoord(localCoord?.y)) {
      setPos({ x: localCoord.x, y: localCoord.y });
    } else {
      const curX = (photo?.meta?.xPos !== undefined && photo?.meta?.xPos !== null) ? Number(photo.meta.xPos) : null;
      const curY = (photo?.meta?.yPos !== undefined && photo?.meta?.yPos !== null) ? Number(photo.meta.yPos) : null;
      if (isValidCoord(curX) && isValidCoord(curY)) {
        setPos({ x: curX, y: curY });
      } else if (!isValidCoord(pos.x) || !isValidCoord(pos.y)) {
        setPos({ x: 14, y: 220 });
      }
    }
    if (boxRef.current) {
      const targetPos = isValidCoord(localCoord?.x) && isValidCoord(localCoord?.y)
        ? { x: localCoord.x, y: localCoord.y }
        : pos;
      boxRef.current.style.left = `${(targetPos.x / 300) * 100}%`;
      boxRef.current.style.top = `${(targetPos.y / 300) * 100}%`;
    }
  }, [localCoord?.x, localCoord?.y, localCoord?.ts, photo?.meta?.xPos, photo?.meta?.yPos, photo?.meta?.timestamp, photo?.meta?.updatedAt]);

  const handlePointerDown = (e) => {
    if (e.button !== 0 && e.pointerType === 'mouse') return;
    e.stopPropagation();
    e.preventDefault();

    const boxEl = e.currentTarget;
    const containerEl = boxEl.parentElement;
    if (!containerEl) return;

    const imgEl = containerEl.querySelector('img');
    const containerW = (imgEl && imgEl.clientWidth > 10) ? imgEl.clientWidth : containerEl.clientWidth;
    const containerH = (imgEl && imgEl.clientHeight > 10) ? imgEl.clientHeight : containerEl.clientHeight;

    const startPointerX = e.clientX;
    const startPointerY = e.clientY;
    const startLeft = boxEl.offsetLeft;
    const startTop = boxEl.offsetTop;
    let hasMoved = false;

    setDragging(true);

    let lastNormX = pos.x;
    let lastNormY = pos.y;

    const onPointerMove = (ev) => {
      ev.preventDefault();
      const dx = ev.clientX - startPointerX;
      const dy = ev.clientY - startPointerY;
      if (Math.abs(dx) > 2 || Math.abs(dy) > 2) {
        hasMoved = true;
      }
      const maxLeft = Math.max(0, containerW - boxEl.offsetWidth);
      const maxTop = Math.max(0, containerH - boxEl.offsetHeight);
      const newLeft = Math.max(0, Math.min(maxLeft, startLeft + dx));
      const newTop = Math.max(0, Math.min(maxTop, startTop + dy));

      lastNormX = Math.min(280, Math.max(0, Math.round((newLeft / (containerW || 1)) * 300)));
      lastNormY = Math.min(280, Math.max(0, Math.round((newTop / (containerH || 1)) * 300)));

      boxEl.style.left = `${(newLeft / (containerW || 1)) * 100}%`;
      boxEl.style.top = `${(newTop / (containerH || 1)) * 100}%`;
    };

    const onPointerUp = async (ev) => {
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      window.removeEventListener('pointercancel', onPointerUp);
      setDragging(false);

      if (!hasMoved) {
        if (onOpenModal) onOpenModal();
        return;
      }

      // Kunci koordinat ternormalisasi (0 - 300) di memori foto ini secara permanen
      setPos({ x: lastNormX, y: lastNormY });
      if (boxRef.current) {
        boxRef.current.style.left = `${(lastNormX / 300) * 100}%`;
        boxRef.current.style.top = `${(lastNormY / 300) * 100}%`;
      }
      if (onPosChange) {
        onPosChange(targetKey, { x: lastNormX, y: lastNormY });
      }

      let dateText = photo?.meta?.dateText || asset.dateText || '';
      if (!photo?.meta?.dateText && asset.dateText) {
        if (photoName === '50.jpg') dateText = helperCalculateDate(asset.dateText, '50');
        else if (photoName === '100.jpg') dateText = helperCalculateDate(asset.dateText, '100');
      }

      setSaving(true);
      try {
        const rawRelPath = targetKey || `${asset.relDir}/${photoName}`;
        const res = await fetch('/api/timemark/manual-edit', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            baseExportDir: exportDir,
            editedDir: editedDirRef.current || undefined,
            rawRelPath,
            dateText,
            yPos: lastNormY,
            xPos: lastNormX,
            applyToFolder: false, // HANYA FOTO INI
            saveOnly: true,       // Virtual Layer: simpan koordinat ke meta.json
            processImmediately: false,
            detector: activeDetector
          })
        });
        const data = await res.json();
        if (res.ok && data.ok) {
          setSavedFlash(true);
          setTimeout(() => setSavedFlash(false), 900);
          if (onSaved) onSaved({ targetKey: rawRelPath, xPos: lastNormX, yPos: lastNormY, dateText });
        }
      } catch (err) {
        console.error('Error saving inline box pos:', err);
      } finally {
        setSaving(false);
      }
    };

    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    window.addEventListener('pointercancel', onPointerUp);
  };

  const displayText = photo?.meta?.dateText || (
    photoName === '50.jpg' ? helperCalculateDate(asset.dateText, '50') :
    photoName === '100.jpg' ? helperCalculateDate(asset.dateText, '100') :
    asset.dateText || ''
  );

  if (photo?.meta?.baked) {
    if (!stampId) return null;
    return (
      <span
        id={stampId}
        className="posStamp"
        aria-hidden="true"
        style={{
          position: 'absolute',
          top: `${(pos.y / 300) * 100}%`,
          left: `${(pos.x / 300) * 100}%`,
          visibility: 'hidden',
          pointerEvents: 'none'
        }}
      >
        {displayText || 'Timemark'}
      </span>
    );
  }

  const isPosVariant = variant === 'pos';
  return (
    <div
      ref={boxRef}
      id={stampId || undefined}
      className={isPosVariant ? 'inline-timemark-box posStamp' : 'inline-timemark-box'}
      draggable={false}
      onDragStart={(e) => { e.preventDefault(); e.stopPropagation(); }}
      onPointerDown={handlePointerDown}
      style={{
        position: 'absolute',
        top: `${(pos.y / 300) * 100}%`,
        left: `${(pos.x / 300) * 100}%`,
        minWidth: isPosVariant ? '0' : '32%',
        width: 'fit-content',
        maxWidth: '92%',
        height: 'auto',
        minHeight: isPosVariant ? '0' : '14px',
        border: isPosVariant
          ? (dragging ? '1px solid #38bdf8' : savedFlash ? '1px solid #22c55e' : '1px dashed transparent')
          : (dragging ? '1.5px solid #38bdf8' : savedFlash ? '1.5px solid #22c55e' : '1px dashed rgba(56, 189, 248, 0.4)'),
        background: isPosVariant
          ? (dragging ? 'rgba(15, 23, 42, 0.55)' : 'transparent')
          : (dragging ? 'rgba(15, 23, 42, 0.78)' : savedFlash ? 'rgba(34, 197, 94, 0.25)' : 'transparent'),
        boxShadow: dragging ? '0 0 10px rgba(56, 189, 248, 0.75)' : savedFlash ? '0 0 8px rgba(34, 197, 94, 0.75)' : 'none',
        borderRadius: '3px',
        cursor: dragging ? 'grabbing' : 'grab',
        zIndex: 25,
        display: 'flex',
        alignItems: 'center',
        gap: '3px',
        padding: isPosVariant ? '3px 4px' : '1px 4px',
        userSelect: 'none',
        touchAction: 'none',
        boxSizing: 'border-box',
        transition: dragging ? 'none' : 'border 0.2s, background 0.2s'
      }}
      title="✥ Watermark Timemark: Geser bebas ke posisi yang diinginkan. Tanggal akan ditempel saat klik Merge PDF."
    >
      <span
        style={{
          fontFamily: '"Roboto", "Segoe UI", sans-serif',
          fontSize: isPosVariant ? 'clamp(10px, 1.2vw, 20px)' : 'clamp(9px, calc(7px + 0.2vw), 12px)',
          fontWeight: 700,
          color: dragging ? '#38bdf8' : '#f8f8f8',
          textShadow: '0 1px 2px rgba(0,0,0,0.95), 0 0 1.5px #000',
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          pointerEvents: 'none',
          lineHeight: 1.15,
          letterSpacing: '0.1px'
        }}
      >
        {displayText || 'Tanggal kosong'}
      </span>
      {savedFlash && (
        <span style={{ fontSize: '7px', background: '#22c55e', color: '#fff', padding: '0 3px', borderRadius: '2px', fontWeight: 800 }}>
          ✓
        </span>
      )}
    </div>
  );
}

// =============================================================================
// Komponen Modal Edit Tanggal Baris Aset (Langsung 3 Foto: 0%, 50%, 100%)
// =============================================================================
function RowDateEditorModal({ isOpen, onClose, asset, exportDir, editedDir = '', onSaved }) {
  if (!isOpen || !asset) return null;

  const [baseDate, setBaseDate] = useState(asset.dateText || '');
  const [autoInterval, setAutoInterval] = useState(true);
  const [customDates, setCustomDates] = useState({
    '0.jpg': asset.dateText || '',
    '50.jpg': helperCalculateDate(asset.dateText || '', '50'),
    '100.jpg': helperCalculateDate(asset.dateText || '', '100')
  });
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState(null);

  const computed0 = baseDate.trim();
  const computed50 = autoInterval ? helperCalculateDate(baseDate.trim(), '50') : customDates['50.jpg'];
  const computed100 = autoInterval ? helperCalculateDate(baseDate.trim(), '100') : customDates['100.jpg'];

  const handleUseCurrentTime = () => {
    const now = new Date();
    const days = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
    const dayName = days[now.getDay()];
    const monName = months[now.getMonth()];
    const dd = String(now.getDate()).padStart(2, '0');
    const yyyy = now.getFullYear();
    const hh = String(now.getHours()).padStart(2, '0');
    const mm = String(now.getMinutes()).padStart(2, '0');
    const str = `${dayName}, ${monName} ${dd} ${yyyy} ${hh}:${mm}`;
    setBaseDate(str);
    if (!autoInterval) {
      setCustomDates({
        '0.jpg': str,
        '50.jpg': helperCalculateDate(str, '50'),
        '100.jpg': helperCalculateDate(str, '100')
      });
    }
  };

  const handleSave = async () => {
    if (!baseDate.trim()) {
      setErrorMsg('Tanggal acuan tidak boleh kosong.');
      return;
    }
    setSaving(true);
    setErrorMsg(null);
    try {
      const datesPayload = {
        '0.jpg': computed0,
        '50.jpg': computed50,
        '100.jpg': computed100
      };
      const res = await fetch('/api/timemark/manual-edit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDir || undefined,
          rawRelPath: asset.relDir,
          dateText: baseDate.trim(),
          datesPerPhoto: datesPayload,
          applyToFolder: true,
          saveOnly: true,
          timGroup: 'Tim_1'
        })
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || 'Gagal menyimpan tanggal');
      }
      if (onSaved) {
        onSaved({
          assetRel: asset.relDir,
          baseDate: baseDate.trim(),
          dates: datesPayload
        });
      }
      onClose();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(0, 0, 0, 0.75)',
        backdropFilter: 'blur(4px)',
        zIndex: 9999,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '1rem'
      }}
      onClick={onClose}
    >
      <div
        style={{
          background: 'var(--bg-card, #1e293b)',
          border: '1px solid var(--border-color, #334155)',
          borderRadius: '12px',
          width: '100%',
          maxWidth: '540px',
          boxShadow: '0 20px 40px rgba(0,0,0,0.5)',
          color: 'var(--text-primary, #f8fafc)',
          overflow: 'hidden',
          display: 'flex',
          flexDirection: 'column'
        }}
        onClick={e => e.stopPropagation()}
      >
        {/* Header */}
        <div style={{ padding: '1rem 1.25rem', borderBottom: '1px solid var(--border-color, #334155)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h3 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 800, color: '#38bdf8', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span>🗓️</span> Edit Tanggal 3 Foto Sekaligus
            </h3>
            <div style={{ fontSize: '0.75rem', color: '#94a3b8', marginTop: '0.2rem' }}>
              {asset.station} • {asset.category || asset.asset_type} • <strong style={{ color: '#f1f5f9' }}>{asset.detail}</strong>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{ background: 'transparent', border: 'none', color: '#94a3b8', fontSize: '1.25rem', cursor: 'pointer', lineHeight: 1 }}
          >
            ✕
          </button>
        </div>

        {/* Body */}
        <div style={{ padding: '1.25rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {errorMsg && (
            <div style={{ padding: '0.6rem 0.8rem', borderRadius: '6px', background: 'rgba(239, 68, 68, 0.15)', border: '1px solid #ef4444', color: '#f87171', fontSize: '0.8rem' }}>
              ⚠️ {errorMsg}
            </div>
          )}

          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.4rem' }}>
              <label style={{ fontSize: '0.85rem', fontWeight: 700, color: '#f8fafc' }}>
                Tanggal & Jam Acuan (Foto 0%)
              </label>
              <button
                type="button"
                onClick={handleUseCurrentTime}
                style={{ fontSize: '0.72rem', color: '#38bdf8', background: 'rgba(56, 189, 248, 0.12)', border: '1px solid rgba(56, 189, 248, 0.3)', padding: '0.2rem 0.5rem', borderRadius: '4px', cursor: 'pointer' }}
              >
                ⚡ Waktu Sekarang
              </button>
            </div>
            <input
              type="text"
              value={baseDate}
              onChange={e => setBaseDate(e.target.value)}
              placeholder="Contoh: Senin, Apr 28 2025 08:00"
              style={{
                width: '100%',
                padding: '0.6rem 0.8rem',
                borderRadius: '6px',
                background: 'rgba(15, 23, 42, 0.6)',
                border: '1px solid rgba(56, 189, 248, 0.4)',
                color: '#ffffff',
                fontSize: '0.9rem',
                fontWeight: 600,
                outline: 'none',
                boxSizing: 'border-box'
              }}
            />
            <div style={{ fontSize: '0.7rem', color: '#64748b', marginTop: '0.3rem' }}>
              Format standar: <code style={{ color: '#34d399' }}>Hari, Bulan Tgl Tahun JJ:MM</code>
            </div>
          </div>

          <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.8rem', color: '#cbd5e1', cursor: 'pointer', userSelect: 'none' }}>
            <input
              type="checkbox"
              checked={autoInterval}
              onChange={e => setAutoInterval(e.target.checked)}
              style={{ cursor: 'pointer', accentColor: '#10b981' }}
            />
            <span>Otomatis beri jeda menit standar dinasan (+22 mnt Foto 50%, +45 mnt Foto 100%)</span>
          </label>

          {/* Realtime 3 Photo Previews / Inputs */}
          <div style={{ background: 'rgba(15, 23, 42, 0.4)', border: '1px solid rgba(100, 116, 139, 0.25)', borderRadius: '8px', padding: '0.8rem', display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
            <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              Pratinjau Nilai Tanggal Pada 3 Foto:
            </div>

            {/* 0% */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.5rem', fontSize: '0.8rem' }}>
              <span style={{ fontWeight: 700, color: '#38bdf8', minWidth: '70px' }}>Foto 0%:</span>
              <span style={{ flex: 1, color: '#f1f5f9', background: 'rgba(255,255,255,0.05)', padding: '0.3rem 0.6rem', borderRadius: '4px', fontFamily: 'monospace' }}>
                {computed0 || <em style={{ color: '#64748b' }}>Belum diisi</em>}
              </span>
            </div>

            {/* 50% */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.5rem', fontSize: '0.8rem' }}>
              <span style={{ fontWeight: 700, color: '#34d399', minWidth: '70px' }}>Foto 50%:</span>
              {autoInterval ? (
                <span style={{ flex: 1, color: '#f1f5f9', background: 'rgba(255,255,255,0.05)', padding: '0.3rem 0.6rem', borderRadius: '4px', fontFamily: 'monospace', display: 'flex', justifyContent: 'space-between' }}>
                  <span>{computed50 || <em style={{ color: '#64748b' }}>-</em>}</span>
                  <span style={{ fontSize: '0.7rem', color: '#34d399', opacity: 0.8 }}>+22 mnt</span>
                </span>
              ) : (
                <input
                  type="text"
                  value={customDates['50.jpg'] || ''}
                  onChange={e => setCustomDates(prev => ({ ...prev, '50.jpg': e.target.value }))}
                  placeholder="Tanggal Foto 50%"
                  style={{ flex: 1, padding: '0.3rem 0.6rem', borderRadius: '4px', background: 'rgba(15, 23, 42, 0.8)', border: '1px solid #475569', color: '#fff', fontSize: '0.8rem' }}
                />
              )}
            </div>

            {/* 100% */}
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '0.5rem', fontSize: '0.8rem' }}>
              <span style={{ fontWeight: 700, color: '#a78bfa', minWidth: '70px' }}>Foto 100%:</span>
              {autoInterval ? (
                <span style={{ flex: 1, color: '#f1f5f9', background: 'rgba(255,255,255,0.05)', padding: '0.3rem 0.6rem', borderRadius: '4px', fontFamily: 'monospace', display: 'flex', justifyContent: 'space-between' }}>
                  <span>{computed100 || <em style={{ color: '#64748b' }}>-</em>}</span>
                  <span style={{ fontSize: '0.7rem', color: '#a78bfa', opacity: 0.8 }}>+45 mnt</span>
                </span>
              ) : (
                <input
                  type="text"
                  value={customDates['100.jpg'] || ''}
                  onChange={e => setCustomDates(prev => ({ ...prev, '100.jpg': e.target.value }))}
                  placeholder="Tanggal Foto 100%"
                  style={{ flex: 1, padding: '0.3rem 0.6rem', borderRadius: '4px', background: 'rgba(15, 23, 42, 0.8)', border: '1px solid #475569', color: '#fff', fontSize: '0.8rem' }}
                />
              )}
            </div>
          </div>
          
          <div style={{ fontSize: '0.72rem', color: '#94a3b8', background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.2)', borderRadius: '6px', padding: '0.5rem 0.75rem', display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
            <span>💡</span>
            <span>Tanggal baru langsung aktif seketika di kartu foto & tersimpan di meta.json tanpa perlu deteksi ulang.</span>
          </div>
        </div>

        {/* Footer */}
        <div style={{ padding: '0.85rem 1.25rem', borderTop: '1px solid var(--border-color, #334155)', display: 'flex', justifyContent: 'flex-end', gap: '0.75rem', background: 'rgba(15, 23, 42, 0.3)' }}>
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            style={{ padding: '0.45rem 1rem', borderRadius: '6px', border: '1px solid #475569', background: 'transparent', color: '#cbd5e1', cursor: 'pointer', fontSize: '0.8rem', fontWeight: 600 }}
          >
            Batal
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={saving || !baseDate.trim()}
            style={{
              padding: '0.45rem 1.2rem',
              borderRadius: '6px',
              border: 'none',
              background: saving ? '#64748b' : 'linear-gradient(135deg, #059669 0%, #10b981 100%)',
              color: '#ffffff',
              cursor: saving ? 'not-allowed' : 'pointer',
              fontSize: '0.8rem',
              fontWeight: 800,
              boxShadow: saving ? 'none' : '0 2px 8px rgba(16, 185, 129, 0.4)',
              display: 'flex',
              alignItems: 'center',
              gap: '0.4rem'
            }}
          >
            <span>{saving ? '⏳' : '💾'}</span>
            <span>{saving ? 'Menyimpan...' : 'Simpan ke 3 Foto'}</span>
          </button>
        </div>
      </div>
    </div>
  );
}

// =============================================================================
// Modal Editor Timemark Interaktif & Komparasi Berdampingan
// =============================================================================
function TimemarkEditorModal({
  isOpen,
  onClose,
  asset,
  photo,
  exportDir,
  editedDir = '',
  targetDir = '',
  schedulePath = '',
  defaultDetector = 'paddle_ocr',
  lastTimemarkPos,
  onPosChange,
  onSaved
}) {
  if (!isOpen || !asset || !photo) return null;

  const isSecondOrThird = photo.name === '50.jpg' || photo.name === '100.jpg';
  let calculatedDefaultDate = photo.meta?.dateText || (
    photo.name === '50.jpg' ? helperCalculateDate(asset.dateText, '50') :
    photo.name === '100.jpg' ? helperCalculateDate(asset.dateText, '100') :
    asset.dateText
  ) || '';
  if (calculatedDefaultDate && !/:\d{2}$/.test(calculatedDefaultDate.trim())) {
    const defaultTime = photo.name === '50.jpg' ? '08:22' : (photo.name === '100.jpg' ? '08:45' : '08:00');
    calculatedDefaultDate = `${calculatedDefaultDate.trim()} ${defaultTime}`;
  }

  const rawRelPath = `${asset.relDir}/${photo.name}`;
  const [detector, setDetector] = useState(photo.meta?.detector || defaultDetector || 'paddle_ocr');
  const [yPos, setYPos] = useState(photo.meta?.yPos ?? lastTimemarkPos?.y ?? 220);
  const [xPos, setXPos] = useState(photo.meta?.xPos ?? lastTimemarkPos?.x ?? 14);
  const [dateText, setDateText] = useState(calculatedDefaultDate);
  // B5: foto yang sudah baked memakai hasil edit/output, bukan clean base lama.
  const [previewUrl, setPreviewUrl] = useState(
    photo.meta?.baked ? (photo.editedUrl || photo.outputUrl || null) : (photo.cleanUrl || photo.editedUrl || photo.outputUrl || null));
  const [applyToFolder, setApplyToFolder] = useState(false);
  const [eraseBehindBox, setEraseBehindBox] = useState(Boolean(photo.meta?.ocrFailed));
  const [saving, setSaving] = useState(false);
  const [processingAuto, setProcessingAuto] = useState(false);
  const [remerging, setRemerging] = useState(false);
  const [msg, setMsg] = useState(null);
  const [isModalDragging, setIsModalDragging] = useState(false);
  const coordTagRef = useRef(null);

  // Drag Pointer Handler — B6: ukur dimensi sekali, geser via translate3d dalam
  // requestAnimationFrame (tanpa React re-render per piksel), commit state di pointerup.
  const handleModalPointerDown = (e) => {
    if (e.button !== 0 && e.pointerType === 'mouse') return;
    e.stopPropagation();
    e.preventDefault();

    const boxEl = e.currentTarget;
    const containerEl = boxEl.parentElement;
    if (!containerEl) return;

    const startPointerX = e.clientX;
    const startPointerY = e.clientY;
    const startLeft = boxEl.offsetLeft;
    const startTop = boxEl.offsetTop;
    // Ukur sekali saat pointerdown, bukan di setiap pointermove.
    const cw = containerEl.clientWidth || 1;
    const ch = containerEl.clientHeight || 1;
    const bw = boxEl.offsetWidth;
    const bh = boxEl.offsetHeight;
    const maxLeft = Math.max(0, cw - bw);
    const maxTop = Math.max(0, ch - bh);

    try { boxEl.setPointerCapture?.(e.pointerId); } catch (_) { /* noop */ }
    setIsModalDragging(true);

    let curNormX = xPos;
    let curNormY = yPos;
    let pendingLeft = startLeft;
    let pendingTop = startTop;
    let rafId = 0;

    const flush = () => {
      rafId = 0;
      boxEl.style.transform = `translate3d(${pendingLeft - startLeft}px, ${pendingTop - startTop}px, 0)`;
      if (coordTagRef.current) {
        coordTagRef.current.textContent = `x ${curNormX} · y ${curNormY}`;
      }
    };

    const onPointerMove = (ev) => {
      ev.preventDefault();
      pendingLeft = Math.max(0, Math.min(maxLeft, startLeft + (ev.clientX - startPointerX)));
      pendingTop = Math.max(0, Math.min(maxTop, startTop + (ev.clientY - startPointerY)));
      curNormX = Math.min(280, Math.max(0, Math.round((pendingLeft / cw) * 300)));
      curNormY = Math.min(280, Math.max(0, Math.round((pendingTop / ch) * 300)));
      if (!rafId) rafId = requestAnimationFrame(flush);
    };

    const onPointerUp = () => {
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      window.removeEventListener('pointercancel', onPointerUp);
      if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
      // Reset transform sebelum React menggambar posisi final.
      boxEl.style.transform = '';
      setIsModalDragging(false);
      setXPos(curNormX);
      setYPos(curNormY);
      if (onPosChange) onPosChange({ x: curNormX, y: curNormY });
    };

    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    window.addEventListener('pointercancel', onPointerUp);
  };

  // Quick Time Adjuster Helper
  const adjustMinutes = (deltaMin) => {
    const m = (dateText || '').match(/^(.*?\d{4})\s+(\d{2}):(\d{2})$/);
    if (!m) return;
    const [_, datePart, hh, mm] = m;
    let totalMin = parseInt(hh, 10) * 60 + parseInt(mm, 10) + deltaMin;
    if (totalMin < 0) totalMin += 24 * 60;
    const newHH = String(Math.floor(totalMin / 60) % 24).padStart(2, '0');
    const newMM = String(totalMin % 60).padStart(2, '0');
    setDateText(`${datePart} ${newHH}:${newMM}`);
  };

  // Proses Otomatis Menggunakan Google Vision / HSV
  const handleQuickProcess = async () => {
    setProcessingAuto(true);
    setMsg(null);
    try {
      // B7/A6: mode eraseBehindBox memakai /manual-edit (mendukung --erase-behind-box,
      // clean base baru, baked) dan MEMPERTAHANKAN koordinat User. Tidak memakai
      // /process-single yang mengembalikan koordinat OCR bawah dan mengubah saudara.
      const useManual = Boolean(eraseBehindBox);
      const endpoint = useManual ? '/api/timemark/manual-edit' : '/api/timemark/process-single';
      const payload = useManual
        ? {
            baseExportDir: exportDir,
            editedDir: editedDir || undefined,
            rawRelPath,
            dateText: dateText.trim(),
            xPos: Number(xPos),
            yPos: Number(yPos),
            detector,
            applyToFolder: false,
            timGroup: 'Tim_1',
            eraseBehindBox: true
          }
        : {
            baseExportDir: exportDir,
            editedDir: editedDir || undefined,
            rawRelPath,
            photoName: photo.name,
            detector,
            dateText: dateText.trim() || undefined
          };
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || 'Gagal memproses timemark otomatis');
      }

      let updatedX = xPos;
      let updatedY = yPos;
      if (data.xPos != null) { setXPos(data.xPos); updatedX = data.xPos; }
      if (data.yPos != null) { setYPos(data.yPos); updatedY = data.yPos; }
      const respMeta = data.meta?.[photo.name] || data.meta;
      if (respMeta?.xPos != null) { setXPos(respMeta.xPos); updatedX = respMeta.xPos; }
      if (respMeta?.yPos != null) { setYPos(respMeta.yPos); updatedY = respMeta.yPos; }
      if (onPosChange) {
        onPosChange({ x: Number(updatedX), y: Number(updatedY) });
      }

      // Perbarui preview dengan hasil terbaru (outputUrl > cleanUrl > cache-bust).
      const ts = Date.now();
      if (data.outputUrl) {
        setPreviewUrl(data.outputUrl);
      } else if (data.cleanUrl) {
        setPreviewUrl(`${data.cleanUrl}${data.cleanUrl.includes('?') ? '&' : '?'}_v=${ts}`);
      } else {
        const baseSrc = photo.editedUrl || photo.outputUrl || photo.rawUrl || '';
        const cleanSrc = baseSrc.replace(/03_export_foto/i, '04_photos_edited').replace(/03_photos_export/i, '04_photos_edited');
        const cleanNoT = cleanSrc.replace(/&t=\d+/i, '').replace(/\?t=\d+&?/i, '?');
        const sep = cleanNoT.includes('?') ? (cleanNoT.endsWith('?') ? '' : '&') : '?';
        setPreviewUrl(`${cleanNoT}${sep}t=${ts}`);
      }
      setMsg({
        type: 'success',
        text: `✓ Foto berhasil diproses menggunakan ${useManual ? 'LaMa AI (Hapus & Proses)' : (detector === 'paddle_ocr' ? 'LaMa AI' : (detector === 'google_vision' ? 'Vision AI' : 'Timpa'))}!`
      });
      if (onSaved) onSaved({
        targetKey: rawRelPath,
        xPos: Number(updatedX), yPos: Number(updatedY),
        dateText: dateText.trim(), applyToFolder: false,
        outputUrl: data.outputUrl, cleanUrl: data.cleanUrl,
        baked: Boolean(respMeta?.baked), ocrFailed: Boolean(respMeta?.ocrFailed)
      });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setProcessingAuto(false);
    }
  };

  const handleSave = async (andRemerge = false) => {
    if (!dateText.trim()) {
      alert('Teks tanggal & waktu tidak boleh kosong!');
      return;
    }
    setSaving(true);
    setMsg(null);
    try {
      const res = await fetch('/api/timemark/manual-edit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDir || undefined,
          targetDir: targetDir || undefined,
          schedulePath: schedulePath || undefined,
          rawRelPath,
          dateText: dateText.trim(),
          yPos: Number(yPos),
          xPos: Number(xPos),
          detector: detector,
          applyToFolder,
          timGroup: 'Tim_1',
          eraseBehindBox: Boolean(eraseBehindBox)
        })
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || 'Gagal menyimpan timemark');
      }

      const ts = Date.now();
      if (data.outputUrl) {
        setPreviewUrl(data.outputUrl);
      } else if (data.cleanUrl) {
        setPreviewUrl(`${data.cleanUrl}${data.cleanUrl.includes('?') ? '&' : '?'}_v=${ts}`);
      } else {
        const baseSrc = photo.editedUrl || photo.outputUrl || photo.rawUrl || '';
        const cleanSrc = baseSrc.replace(/03_export_foto/i, '04_photos_edited').replace(/03_photos_export/i, '04_photos_edited');
        const cleanNoT = cleanSrc.replace(/&t=\d+/i, '').replace(/\?t=\d+&?/i, '?');
        const sep = cleanNoT.includes('?') ? (cleanNoT.endsWith('?') ? '' : '&') : '?';
        setPreviewUrl(`${cleanNoT}${sep}t=${ts}`);
      }

      if (andRemerge) {
        setRemerging(true);
        const targetPdfs = (asset.targetFiles && asset.targetFiles.length > 0) ? asset.targetFiles : [];
        const mergeRes = await fetch('/api/timemark/remerge-single', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            rawRelPath,
            baseExportDir: exportDir,
            editedDir: editedDir || undefined,
            targetDir: targetDir || undefined,
            schedulePath: schedulePath || undefined,
            pdfName: targetPdfs[0] || undefined,
            pdfNames: targetPdfs
          })
        });
        const mergeData = await mergeRes.json();
        if (!mergeRes.ok || !mergeData.ok) {
          throw new Error(mergeData.error || 'Gagal re-merge PDF target');
        }
        setMsg({
          type: 'success',
          text: `✓ Timemark disimpan dan PDF ${mergeData.pdfName} berhasil digabung ulang!`
        });
      } else {
        setMsg({
          type: 'success',
          text: '✓ Timemark berhasil diperbarui dan disimpan!'
        });
      }

      if (onSaved) onSaved({ targetKey: rawRelPath, xPos: Number(xPos), yPos: Number(yPos), dateText: dateText.trim(), applyToFolder, outputUrl: data.outputUrl, cleanUrl: data.cleanUrl, ocrFailed: eraseBehindBox ? false : photo.meta?.ocrFailed, needCorrection: false, manualEdit: true, baked: data.baked !== undefined ? Boolean(data.baked) : true });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setSaving(false);
      setRemerging(false);
    }
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        background: 'rgba(0, 0, 0, 0.82)',
        // B6: backdropFilter blur(6px) dihapus — memicu repaint mahal saat drag.
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '1.25rem'
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: '100%',
          maxWidth: '960px',
          maxHeight: '92vh',
          background: 'var(--bg-card, #131b2e)',
          border: '1px solid var(--border-color, #22304d)',
          borderRadius: '14px',
          boxShadow: '0 25px 60px rgba(0,0,0,0.5)',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden'
        }}
        onClick={e => e.stopPropagation()}
      >
        {/* Header Modal */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: '1rem 1.5rem',
            borderBottom: '1px solid var(--border-color, #22304d)',
            background: 'rgba(0,0,0,0.2)'
          }}
        >
          <div>
            <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 800, color: 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span>⚙️</span> Editor Timemark Manual: {asset.detail} ({photo.name})
            </h3>
            <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', fontFamily: 'monospace' }}>
              {rawRelPath}
            </span>
          </div>
          <button
            onClick={onClose}
            style={{
              background: 'transparent',
              border: 'none',
              color: 'var(--text-secondary)',
              fontSize: '1.25rem',
              cursor: 'pointer',
              padding: '0.25rem 0.5rem',
              borderRadius: '6px'
            }}
          >
            ✕
          </button>
        </div>

        {/* Body Modal */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem', padding: '1.25rem 1.5rem', overflowY: 'auto' }}>
          
          {/* Side-by-Side Comparison Box */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1rem' }}>
            
            {/* Sisi Kiri: Foto Asli */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', background: '#090d16', padding: '0.75rem', borderRadius: '10px', border: '1px solid var(--border-color)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '0.75rem', fontWeight: 700, color: '#94a3b8' }}>📷 Foto Asli / Sebelum Edit</span>
                <span style={{ fontSize: '0.7rem', color: '#64748b' }}>Ekspor Mentah</span>
              </div>
              <div style={{ width: '100%', height: '300px', display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'hidden', borderRadius: '6px', background: '#000000' }}>
                <img
                  src={photo.rawUrl}
                  alt="Foto Asli"
                  loading="lazy"
                  decoding="async"
                  style={{ maxWidth: '100%', maxHeight: '300px', width: 'auto', height: 'auto', objectFit: 'contain', display: 'block' }}
                />
              </div>
            </div>

            {/* Sisi Kanan: Foto Hasil Timemark */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', background: '#090d16', padding: '0.75rem', borderRadius: '10px', border: previewUrl ? '1px solid #10b981' : '1px dashed #f59e0b' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span style={{ fontSize: '0.75rem', fontWeight: 800, color: previewUrl ? '#34d399' : '#f59e0b', display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
                  <span>{previewUrl ? '✨' : '⚠️'}</span> {previewUrl ? 'Foto Hasil Timemark (Aktif)' : 'Belum Ada Hasil Edit (04)'}
                </span>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                  <span style={{ fontSize: '0.68rem', background: detector === 'google_vision' ? 'rgba(168, 85, 247, 0.2)' : 'rgba(2, 132, 199, 0.2)', color: detector === 'google_vision' ? '#c084fc' : '#38bdf8', padding: '1px 6px', borderRadius: '4px', fontWeight: 700, border: `1px solid ${detector === 'google_vision' ? '#a855f7' : '#0284c7'}` }}>
                    {detector === 'google_vision' ? '✨ Vision AI' : '🎯 Timpa'}
                  </span>
                  <span ref={coordTagRef} style={{ fontSize: '0.7rem', background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8', padding: '1px 6px', borderRadius: '4px', fontWeight: 700 }}>
                    X:{xPos}px · Y:{yPos}px
                  </span>
                </div>
              </div>
              <div style={{ width: '100%', height: '300px', display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'hidden', borderRadius: '6px', background: '#000000', position: 'relative' }}>
                {previewUrl || photo.rawUrl ? (
                  <div style={{ position: 'relative', display: 'inline-block', maxWidth: '100%', maxHeight: '100%', lineHeight: 0, textAlign: 'center' }}>
                    <img
                      src={previewUrl || ((photo.hasClean && photo.cleanUrl) ? photo.cleanUrl : photo.rawUrl)}
                      alt="Foto Preview Timemark"
                      loading="lazy"
                      decoding="async"
                      draggable={false}
                      onError={(ev) => {
                        // B5: jangan jatuh kembali ke cleanUrl lama; pakai foto asli.
                        if (ev.currentTarget.src !== photo.rawUrl) {
                          ev.currentTarget.src = photo.rawUrl;
                        }
                        setPreviewUrl(photo.rawUrl);
                      }}
                      style={{ maxWidth: '100%', maxHeight: '300px', width: 'auto', height: 'auto', objectFit: 'contain', userSelect: 'none', pointerEvents: 'none', display: 'block' }}
                    />

                    {/* Draggable Timemark Box di Modal Preview */}
                    <div
                      className="modal-timemark-box"
                      draggable={false}
                      onDragStart={(e) => { e.preventDefault(); e.stopPropagation(); }}
                      onPointerDown={handleModalPointerDown}
                      style={{
                        position: 'absolute',
                        top: `${(yPos / 300) * 100}%`,
                        left: `${(xPos / 300) * 100}%`,
                        minWidth: '135px',
                        maxWidth: '90%',
                        width: 'fit-content',
                        height: 'auto',
                        minHeight: '22px',
                        border: isModalDragging ? '2px solid #f0883e' : '2px solid #38bdf8',
                        background: isModalDragging ? 'rgba(240, 136, 62, 0.95)' : 'rgba(15, 23, 42, 0.95)',
                        boxShadow: isModalDragging ? '0 0 16px rgba(240, 136, 62, 0.95)' : '0 0 12px rgba(56, 189, 248, 0.85)',
                        borderRadius: '4px',
                        cursor: isModalDragging ? 'grabbing' : 'grab',
                        zIndex: 20,
                        display: 'flex',
                        alignItems: 'center',
                        padding: '3px 8px',
                        userSelect: 'none',
                        touchAction: 'none',
                        boxSizing: 'border-box',
                        lineHeight: 1.2
                      }}
                      title="✥ Klik & geser kotak ini langsung di foto untuk memindahkan posisi timemark (X & Y)"
                    >
                      {/* Floating Coordinate Tag */}
                      <div
                        style={{
                          position: 'absolute',
                          top: '-18px',
                          left: '0',
                          background: isModalDragging ? '#ea580c' : '#0284c7',
                          color: '#ffffff',
                          fontSize: '8px',
                          fontWeight: 800,
                          padding: '1px 5px',
                          borderRadius: '3px',
                          whiteSpace: 'nowrap',
                          boxShadow: '0 2px 4px rgba(0,0,0,0.5)',
                          pointerEvents: 'none',
                          lineHeight: '1.2'
                        }}
                      >
                        ✥ X:{xPos} · Y:{yPos}
                      </div>

                      <span
                        style={{
                          fontSize: '12px', // Bagian N2: EM 4% pada gambar tampil 300px
                          fontWeight: 800,
                          color: '#ffffff',
                          textShadow: '0 1px 3px rgba(0,0,0,0.9)',
                          whiteSpace: 'nowrap',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          pointerEvents: 'none',
                          lineHeight: '1.2',
                          display: 'inline-block'
                        }}
                      >
                        {dateText || 'Pilih Tanggal'}
                      </span>
                    </div>

                    </div>
                  ) : (
                  <div style={{ textAlign: 'center', color: '#f59e0b', fontSize: '0.75rem', padding: '1rem', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.5rem' }}>
                    <div style={{ fontSize: '1.75rem' }}>⚠️</div>
                    <div>Foto hasil editan belum tersedia.</div>
                    <button
                      type="button"
                      onClick={handleQuickProcess}
                      disabled={processingAuto}
                      style={{
                        padding: '0.45rem 0.85rem',
                        background: detector === 'google_vision' ? 'linear-gradient(135deg, #7e22ce 0%, #9333ea 100%)' : 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
                        color: '#ffffff',
                        border: 'none',
                        borderRadius: '6px',
                        fontSize: '0.75rem',
                        fontWeight: 700,
                        cursor: processingAuto ? 'not-allowed' : 'pointer',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '0.4rem',
                        boxShadow: '0 2px 8px rgba(0,0,0,0.4)'
                      }}
                    >
                      <span>{processingAuto ? '⏳' : detector === 'google_vision' ? '✨' : '⚡'}</span>
                      <span>{processingAuto ? 'Memproses...' : `Jalankan Timemark Sekarang (${detector === 'paddle_ocr' ? 'LaMa AI' : (detector === 'google_vision' ? 'Google AI Vision' : 'Timpa Tanggal')})`}</span>
                    </button>
                  </div>
                )}

                {processingAuto && (
                  <div style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.75)', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', color: '#4ade80', zIndex: 30, gap: '0.4rem' }}>
                    <span style={{ fontSize: '1.75rem', animation: 'spin 1s linear infinite' }}>⏳</span>
                    <strong style={{ fontSize: '0.8rem' }}>Memproses Timemark ({detector === 'paddle_ocr' ? 'LaMa AI' : (detector === 'google_vision' ? 'Vision AI' : 'Timpa')})...</strong>
                  </div>
                )}
              </div>
            </div>

          </div>

          {/* Controls: Detektor, Tanggal, Slider Y-Offset & Options */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', background: 'var(--bg-secondary)', padding: '1rem', borderRadius: '10px', border: '1px solid var(--border-color)' }}>
            
            {/* Pilihan Metode Detektor di Modal */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.6rem', borderBottom: '1px solid var(--border-color)', paddingBottom: '0.75rem' }}>
              <label style={{ fontSize: '0.8rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                🔍 Metode Detektor Timemark:
              </label>
              <div style={{ display: 'flex', gap: '0.4rem' }}>
                <button
                  type="button"
                  onClick={() => setDetector('paddle_ocr')}
                  style={{
                    padding: '0.35rem 0.75rem',
                    borderRadius: '6px',
                    border: detector === 'paddle_ocr' ? '1px solid #10b981' : '1px solid var(--border-color)',
                    background: detector === 'paddle_ocr' ? 'rgba(16, 185, 129, 0.2)' : 'var(--bg-card)',
                    color: detector === 'paddle_ocr' ? '#34d399' : 'var(--text-secondary)',
                    fontWeight: detector === 'paddle_ocr' ? 800 : 500,
                    fontSize: '0.75rem',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.3rem'
                  }}
                >
                  LaMa AI (Hapus Teks)
                </button>
                <button
                  type="button"
                  onClick={() => setDetector('google_vision')}
                  style={{
                    padding: '0.35rem 0.75rem',
                    borderRadius: '6px',
                    border: detector === 'google_vision' ? '1px solid #a855f7' : '1px solid var(--border-color)',
                    background: detector === 'google_vision' ? 'rgba(168, 85, 247, 0.2)' : 'var(--bg-card)',
                    color: detector === 'google_vision' ? '#c084fc' : 'var(--text-secondary)',
                    fontWeight: detector === 'google_vision' ? 800 : 500,
                    fontSize: '0.75rem',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.3rem'
                  }}
                >
                  <span>✨</span> Google Vision AI
                </button>
              </div>
            </div>
            
            {/* Input Tanggal & Jam */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
              <label style={{ fontSize: '0.8rem', fontWeight: 700, color: 'var(--text-primary)' }}>
                📅 Teks Tanggal & Jam Watermark:
              </label>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                <input
                  type="text"
                  value={dateText}
                  onChange={e => setDateText(e.target.value)}
                  placeholder="Contoh: Sabtu, 08 Februari 2025 08:30"
                  style={{
                    flex: 1,
                    minWidth: '240px',
                    padding: '0.55rem 0.85rem',
                    background: 'var(--bg-card)',
                    border: '1px solid var(--border-color)',
                    borderRadius: '6px',
                    color: 'var(--text-primary)',
                    fontSize: '0.85rem',
                    fontWeight: 600
                  }}
                />
                <button
                  type="button"
                  onClick={() => adjustMinutes(-15)}
                  style={{ padding: '0.4rem 0.65rem', background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '6px', color: 'var(--text-secondary)', cursor: 'pointer', fontSize: '0.75rem', fontWeight: 600 }}
                  title="Kurangi 15 Menit"
                >
                  -15m
                </button>
                <button
                  type="button"
                  onClick={() => adjustMinutes(15)}
                  style={{ padding: '0.4rem 0.65rem', background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '6px', color: 'var(--text-secondary)', cursor: 'pointer', fontSize: '0.75rem', fontWeight: 600 }}
                  title="Tambah 15 Menit"
                >
                  +15m
                </button>
                <button
                  type="button"
                  onClick={() => adjustMinutes(30)}
                  style={{ padding: '0.4rem 0.65rem', background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '6px', color: 'var(--text-secondary)', cursor: 'pointer', fontSize: '0.75rem', fontWeight: 600 }}
                  title="Tambah 30 Menit"
                >
                  +30m
                </button>
              </div>
            </div>

            {/* Posisi Koordinat & Panduan Geser Timemark */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: 'var(--bg-card)', padding: '0.65rem 0.85rem', borderRadius: '8px', border: '1px solid var(--border-color)', flexWrap: 'wrap', gap: '0.6rem' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '0.8rem', fontWeight: 700, color: 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                  <span>✥</span> Posisi Watermark:
                </span>
                <span style={{ fontSize: '0.75rem', fontWeight: 800, color: '#38bdf8', background: 'rgba(56, 189, 248, 0.15)', padding: '2px 8px', borderRadius: '4px', border: '1px solid rgba(56, 189, 248, 0.3)' }}>
                  X: {xPos} px
                </span>
                <span style={{ fontSize: '0.75rem', fontWeight: 800, color: '#34d399', background: 'rgba(52, 211, 153, 0.15)', padding: '2px 8px', borderRadius: '4px', border: '1px solid rgba(52, 211, 153, 0.3)' }}>
                  Y: {yPos} px
                </span>
                <span style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                  (Geser langsung kotak timemark pada foto preview di atas)
                </span>
              </div>
              <div style={{ display: 'flex', gap: '0.4rem' }}>
                <button
                  type="button"
                  onClick={() => { setXPos(14); setYPos(220); }}
                  style={{ padding: '0.3rem 0.65rem', background: 'var(--bg-secondary)', border: '1px solid var(--border-color)', borderRadius: '5px', color: 'var(--text-secondary)', cursor: 'pointer', fontSize: '0.72rem', fontWeight: 600 }}
                  title="Kembalikan posisi timemark ke default (X: 14, Y: 220)"
                >
                  ↺ Reset Posisi Standar
                </button>
              </div>
            </div>

            {/* Checkbox Hapus Objek di Belakang Posisi Tanggal */}
            <label style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', fontSize: '0.8rem', color: 'var(--text-primary)', cursor: 'pointer', userSelect: 'none', background: eraseBehindBox ? 'rgba(239, 68, 68, 0.1)' : 'transparent', padding: '0.4rem 0.6rem', borderRadius: '6px', border: eraseBehindBox ? '1px solid rgba(239, 68, 68, 0.3)' : '1px solid transparent' }}>
              <input
                type="checkbox"
                checked={eraseBehindBox}
                onChange={e => setEraseBehindBox(e.target.checked)}
                style={{ width: '16px', height: '16px', accentColor: '#ef4444', cursor: 'pointer' }}
              />
              <span>
                <strong style={{ color: eraseBehindBox ? '#f87171' : 'inherit' }}>🧹 Hapus objek/tulisan lama di belakang posisi tanggal (LaMa AI)</strong>
                <span style={{ display: 'block', fontSize: '0.72rem', color: 'var(--text-secondary)' }}>
                  Geser kotak tanggal di atas tepat menutupi tulisan lama. AI akan membersihkan area di belakangnya sebelum mencap tanggal baru.
                </span>
              </span>
            </label>

            {/* Checkbox Apply to Siblings */}
            <label style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', fontSize: '0.8rem', color: 'var(--text-primary)', cursor: 'pointer', userSelect: 'none' }}>
              <input
                type="checkbox"
                checked={applyToFolder}
                onChange={e => setApplyToFolder(e.target.checked)}
                style={{ width: '16px', height: '16px', accentColor: '#10b981', cursor: 'pointer' }}
              />
              <span>
                <strong>Terapkan ke seluruh foto aset ini (0%, 50%, 100%)</strong>
                <span style={{ display: 'block', fontSize: '0.72rem', color: applyToFolder ? 'var(--text-secondary)' : '#38bdf8' }}>
                  {applyToFolder
                    ? 'Otomatis menyinkronkan posisi dan menghitung jeda waktu: 0% waktu awal, 50% (+23m), 100% (+45m).'
                    : `HANYA terapkan posisi dan jam ini khusus untuk foto ${photo.name} saja (posisi foto lain tidak akan terpengaruh).`}
                </span>
              </span>
            </label>

          </div>

          {msg && (
            <div style={{
              padding: '0.65rem 0.95rem',
              borderRadius: '6px',
              fontSize: '0.8rem',
              background: msg.type === 'success' ? '#14532d' : '#7f1d1d',
              color: msg.type === 'success' ? '#86efac' : '#fca5a5',
              border: `1px solid ${msg.type === 'success' ? '#22c55e' : '#ef4444'}`
            }}>
              {msg.text}
            </div>
          )}

        </div>

        {/* Footer Modal Buttons */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: '1rem 1.5rem',
            borderTop: '1px solid var(--border-color, #22304d)',
            background: 'rgba(0,0,0,0.2)',
            flexWrap: 'wrap',
            gap: '0.75rem'
          }}
        >
          <button
            type="button"
            onClick={onClose}
            disabled={saving || remerging}
            style={{
              padding: '0.55rem 1rem',
              background: 'var(--bg-secondary)',
              color: 'var(--text-secondary)',
              border: '1px solid var(--border-color)',
              borderRadius: '8px',
              cursor: 'pointer',
              fontSize: '0.8rem',
              fontWeight: 600
            }}
          >
            Tutup
          </button>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={handleQuickProcess}
              disabled={processingAuto || saving || remerging}
              style={{
                padding: '0.55rem 1.15rem',
                background: detector === 'google_vision' ? 'linear-gradient(135deg, #7e22ce 0%, #9333ea 100%)' : 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
                color: '#ffffff',
                border: 'none',
                borderRadius: '8px',
                cursor: processingAuto ? 'not-allowed' : 'pointer',
                fontSize: '0.8rem',
                fontWeight: 700,
                display: 'flex',
                alignItems: 'center',
                gap: '0.4rem',
                boxShadow: detector === 'google_vision' ? '0 2px 10px rgba(147, 51, 234, 0.4)' : '0 2px 10px rgba(2, 132, 199, 0.4)'
              }}
              title={`Jalankan proses deteksi otomatis dengan ${detector === 'paddle_ocr' ? 'LaMa AI' : (detector === 'google_vision' ? 'Google AI Vision' : 'Timpa Tanggal')}`}
            >
              <span>{processingAuto ? '⏳' : detector === 'google_vision' ? '✨' : '⚡'}</span>
              <span>{processingAuto ? 'Memproses...' : (eraseBehindBox ? '🧹 Hapus & Proses LaMa AI' : `⚡ Proses ${detector === 'paddle_ocr' ? 'LaMa AI' : (detector === 'google_vision' ? 'AI Vision' : 'Timpa')}`)}</span>
            </button>

            <button
              type="button"
              onClick={() => handleSave(false)}
              disabled={saving || remerging || processingAuto}
              style={{
                padding: '0.55rem 1.25rem',
                background: '#10b981',
                color: '#ffffff',
                border: 'none',
                borderRadius: '8px',
                cursor: 'pointer',
                fontSize: '0.8rem',
                fontWeight: 700,
                display: 'flex',
                alignItems: 'center',
                gap: '0.4rem',
                boxShadow: '0 2px 10px rgba(16, 185, 129, 0.4)'
              }}
            >
              {saving && !remerging ? '⏳ Menyimpan...' : '💾 Simpan Timemark'}
            </button>

            <button
              type="button"
              onClick={() => handleSave(true)}
              disabled={saving || remerging}
              style={{
                padding: '0.55rem 1.25rem',
                background: 'linear-gradient(135deg, #0284c7 0%, #0369a1 100%)',
                color: '#ffffff',
                border: 'none',
                borderRadius: '8px',
                cursor: 'pointer',
                fontSize: '0.8rem',
                fontWeight: 800,
                display: 'flex',
                alignItems: 'center',
                gap: '0.4rem',
                boxShadow: '0 2px 10px rgba(2, 132, 199, 0.4)'
              }}
              title="Simpan perubahan watermark dan langsung perbarui file PDF target terkait"
            >
              {remerging ? '⚡ Sedang Merge PDF...' : '⚡ Simpan & Merge PDF'}
            </button>
          </div>
        </div>

      </div>
    </div>
  );
}

// =============================================================================
// Komponen Utama GalleryPanel
// =============================================================================
export default function GalleryPanel({ exportDir, editedDir = '', targetDir = '', onPickFolder, schedulePath = '', onPickSchedule, onScheduleChange, syncVersion = 0, isActive = true }) {
  const editedDirRef = useRef(editedDir);
  editedDirRef.current = editedDir;
  const scanSeqRef = useRef(0);
  const selectionSeqRef = useRef(0);
  const needsScanRef = useRef(true);
  const lastAutoScanKeyRef = useRef('');
  const lastBaseKeyRef = useRef('');
  const [excludedAssets, setExcludedAssets] = useState(() => new Set());
  // Paritas penuh dengan selection_filter.asset_key() (Python) agar tidak ada
  // "ghost exclusion": kunci lama (ELEKTRIK, JPL 02, CLT-BOO) tetap cocok.
  const selKey = (a) => {
    let ident = String(a.detail || '').trim().toUpperCase();
    ident = ident.replace(/#\d+$/, '');
    ident = ident.replace(/_\d{2}-\d{2}(?:-\d{4})?(?:_part\d+)?$/, '');
    ident = ident.replace(/\s+ELEKTRIK\s+/, ' ').trim();
    ident = ident.replace(/\bJPL\s+0+(\d+[A-Z]?)\b/g, 'JPL $1');
    ident = ident.replace(/\b([A-Z]{3})-([A-Z]{3})\b/g, (_m, x, y) => `${x < y ? x : y}-${x < y ? y : x}`);
    let cat = String(a.category || a.asset_type || '').trim().toUpperCase().replace(/\s+/g, ' ');
    if (cat === 'PINTU_PERLINTASAN' || cat === 'PERLINTASAN' || cat === 'PINTU') cat = 'JPL';
    return `${String(a.station || '').trim().toUpperCase()}/${cat}/${ident}`;
  };
  const saveExcluded = async (next) => {
    setExcludedAssets(next);
    try {
      await fetch('/api/timemark/selection', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder: exportDir, excluded: [...next] }),
      });
    } catch (err) {
      setFeedback({ type: 'error', text: 'Gagal menyimpan pilihan aset: ' + err.message });
    }
  };
  const toggleAsset = (a) => {
    const next = new Set(excludedAssets);
    const k = selKey(a);
    next.has(k) ? next.delete(k) : next.add(k);
    saveExcluded(next);
  };
  const setAllVisible = (checked) => {
    // Tanpa filter, "Pilih semua" harus membersihkan SEMUA kunci ghost usang,
    // bukan hanya kunci yang sedang terlihat di daftar ter-filter.
    if (checked && !isFilterActive) {
      saveExcluded(new Set());
      return;
    }
    const next = new Set(excludedAssets);
    filteredAssets.forEach((a) => (checked ? next.delete(selKey(a)) : next.add(selKey(a))));
    saveExcluded(next);
  };
  const loadSelection = () => {
    if (!exportDir) return;
    const seq = ++selectionSeqRef.current;
    fetch(`/api/timemark/selection?folder=${encodeURIComponent(exportDir)}`)
      .then((r) => r.json())
      .then((d) => {
        if (seq !== selectionSeqRef.current) return; // abaikan respons lama
        setExcludedAssets(new Set((d.excluded || []).map((s) => s.toUpperCase())));
      })
      .catch(() => {});
  };
  const [assets, setAssets] = useState([]);
  const [targetFiles, setTargetFiles] = useState([]);
  const [sourceFiles, setSourceFiles] = useState([]);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);

  // Mode States (Sama Persis dengan Web App)
  const [pipelineMode, setPipelineMode] = useState('standard'); // 'standard' | 'time' | 'coord'
  const [viewMode, setViewMode] = useState('edited'); // Default: 'edited' (04) | 'dual' | 'raw'
  const [cardSize, setCardSize] = useState('large'); // 'normal' | 'large'
  const [photoViewOverrides, setPhotoViewOverrides] = useState({}); // { [targetKey]: 'edited' | 'raw' }
  const [sourceTypeFilter, setSourceTypeFilter] = useState('all'); // 'timemark' | 'export' | 'all'
  const [activeDetector, setActiveDetector] = useState('paddle_ocr'); // 'paddle_ocr' | 'timpa_tanggal' | 'google_vision'
  // Target modal crop manual: { asset, photo, targetKey } | null
  const [cropModalTarget, setCropModalTarget] = useState(null);

  // Filter States
  const [selectedFile, setSelectedFile] = useState('');
  const [selectedStation, setSelectedStation] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [selectedStatus, setSelectedStatus] = useState(''); // '' | 'complete' | 'incomplete' | 'ocrfailed'
  const [selectedTeam, setSelectedTeam] = useState('');
  const [selectedDate, setSelectedDate] = useState('');
  const [searchQuery, setSearchQuery] = useState('');

  // Tampilan Editor Posisi Tanggal per File (posView)
  const [viewTab, setViewTab] = useState('editor'); // 'editor' | 'gallery'
  const [compareMode, setCompareMode] = useState(1); // 0 Asli | 1 Edit | 2 Bandingkan
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [activePhotoKey, setActivePhotoKey] = useState('');
  const gridScrollRef = useRef(0);
  const editorScrollRef = useRef(0);
  const stripScrollRef = useRef(0);
  const centerRef = useRef(null);
  const stripRef = useRef(null);
  const allVisibleRef = useRef(null);

  // Status ciutkan/tampilkan bar filter pencarian (Default: tersembunyi agar galeri luas maksimal)
  const [showFilters, setShowFilters] = useState(() => {
    try {
      const s = localStorage.getItem('sintelis_gallery_show_filters');
      return s !== null ? JSON.parse(s) : false;
    } catch (_) {
      return false;
    }
  });

  const toggleFilters = () => {
    setShowFilters(prev => {
      const next = !prev;
      try { localStorage.setItem('sintelis_gallery_show_filters', JSON.stringify(next)); } catch (_) {}
      return next;
    });
  };

  const activeFilterCount = useMemo(() => {
    return [
      Boolean(selectedFile),
      Boolean(selectedStation),
      Boolean(selectedCategory),
      Boolean(selectedStatus),
      Boolean(selectedTeam),
      Boolean(selectedDate),
      Boolean(searchQuery.trim()),
      sourceTypeFilter !== 'all'
    ].filter(Boolean).length;
  }, [selectedFile, selectedStation, selectedCategory, selectedStatus, selectedTeam, selectedDate, searchQuery, sourceTypeFilter]);

  // Drag & Drop State
  const [dragOverRel, setDragOverRel] = useState(null);
  const [actionLoadingKeys, setActionLoadingKeys] = useState({}); // { [targetKey]: true }
  const [photoCardVersions, setPhotoCardVersions] = useState({}); // { [targetKey]: timestamp }

  // Fast targeted refresh: Memperbarui 1 foto lokal tanpa reload seluruh network drive
  const refreshSinglePhotoCard = (targetKey, newMeta = null) => {
    if (!targetKey) return;
    const now = Date.now();
    // Normalisasi slash agar tahan terhadap Windows (\) dan Unix (/)
    const normTarget = targetKey.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    setPhotoCardVersions(prev => ({ ...prev, [targetKey]: now, [normTarget]: now }));
    setAssets(prevAssets => {
      const parts = normTarget.split('/');
      const pName = parts[parts.length - 1];
      const relDir = parts.slice(0, -1).join('/');
      return prevAssets.map(a => {
        const normAssetRel = (a.relDir || a.relPath || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
        if (normAssetRel !== relDir) return a;
        const nextPhotos = (a.photos || []).map(p => {
          if (p.name !== pName && !newMeta?.applyToFolder) return p;
          const mergedMeta = {
            ...(p.meta || {}),
            ...(newMeta || {}),
            xPos: newMeta?.xPos !== undefined && newMeta?.xPos !== null ? Number(newMeta.xPos) : p.meta?.xPos,
            yPos: newMeta?.yPos !== undefined && newMeta?.yPos !== null ? Number(newMeta.yPos) : p.meta?.yPos,
            manualEdit: (newMeta && newMeta.manualEdit !== undefined) ? Boolean(newMeta.manualEdit) : Boolean(p.meta?.manualEdit),
            updatedAt: new Date().toISOString()
          };
          const bustUrl = (u) => {
            if (!u) return u;
            const clean = u.replace(/([?&])(_v|t)=\d+/g, '');
            const sep = clean.includes('?') ? '&' : '?';
            return `${clean}${sep}_v=${now}`;
          };
          const resolvedEditedUrl = (p.name === pName && newMeta?.outputUrl) ? newMeta.outputUrl : (
            p.editedUrl || p.outputUrl || (
              p.rawUrl ? p.rawUrl.replace(/03_export_foto/i, '04_photos_edited').replace(/03_photos_export/i, '04_photos_edited') : null
            )
          );
          const freshEditedUrl = bustUrl(resolvedEditedUrl);
          // Bagian L: clean hanya dipakai kalau server memang mengirim cleanUrl.
          // Kalau tidak ada, tampilkan JPG hasil cap terbaru (preview ikut berubah).
          const freshCleanUrl = p.cleanUrl ? bustUrl(p.cleanUrl) : null;
          return {
            ...p,
            hasEdited: true,
            hasClean: Boolean(freshCleanUrl),
            editedUrl: freshEditedUrl,
            outputUrl: freshEditedUrl,
            cleanUrl: freshCleanUrl,
            url: freshCleanUrl || freshEditedUrl || p.url,
            meta: mergedMeta
          };
        });
        return {
          ...a,
          hasEdited: true,
          photos: nextPhotos
        };
      });
    });
  };
  const [draggedPhotoInfo, setDraggedPhotoInfo] = useState(null); // { rel, photoName, assetRel }

  // Peta Koordinat Lokal Per-Foto Terkunci (Mencegah Foto 0 Terpengaruh Foto 50/100)
  const [photoCoordsMap, setPhotoCoordsMap] = useState({});

  const updatePhotoLocalPos = (tKey, coords) => {
    if (!tKey || !coords) return;
    const norm = tKey.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    setPhotoCoordsMap(prev => ({
      ...prev,
      [tKey]: { ...coords, ts: Date.now() },
      [norm]: { ...coords, ts: Date.now() }
    }));
  };

  // Persistent Last Timemark Box Position (X, Y)
  const [lastTimemarkPos, setLastTimemarkPos] = useState(() => {
    try {
      if (localStorage.getItem('sintelis_keep_timemark_pos') === '0') {
        return { x: 14, y: 220 };
      }
      const raw = localStorage.getItem('sintelis_last_timemark_pos');
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed.x === 'number' && typeof parsed.y === 'number' && parsed.x >= 0 && parsed.x <= 295 && parsed.y >= 0 && parsed.y <= 295) {
          return parsed;
        }
      }
      return { x: 14, y: 220 };
    } catch (_) {
      return { x: 14, y: 220 };
    }
  });

  const updateLastTimemarkPos = (newPos) => {
    if (!newPos || typeof newPos.x !== 'number' || typeof newPos.y !== 'number') return;
    setLastTimemarkPos(newPos);
    try {
      if (newPos.x >= 0 && newPos.x <= 295 && newPos.y >= 0 && newPos.y <= 295
          && localStorage.getItem('sintelis_keep_timemark_pos') !== '0') {
        localStorage.setItem('sintelis_last_timemark_pos', JSON.stringify(newPos));
      }
    } catch (_) {}
  };

  // Zoom Preview Modal State
  const [zoomPhoto, setZoomPhoto] = useState(null); // { url, title }
  // Bagian N1: ukuran teks zoom mengikuti tinggi gambar tampil (EM 4%), bukan viewport.
  const [zoomImgH, setZoomImgH] = useState(24);
  const zoomImgRef = useRef(null);
  useEffect(() => {
    if (!zoomPhoto) return;
    setZoomImgH(24); // fallback sebelum gambar terukur
    const el = zoomImgRef.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(([entry]) => {
      const h = entry?.contentRect?.height || el.clientHeight;
      if (h > 0) setZoomImgH(h);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [zoomPhoto]);

  // Timemark Editor Modal State
  const [editingModal, setEditingModal] = useState(null); // { asset, photo }
  const [editingRowDateAsset, setEditingRowDateAsset] = useState(null); // { asset }

  const handleRowDateSaved = ({ assetRel, baseDate, dates }) => {
    const normRel = (assetRel || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    const now = Date.now();

    setAssets(prevAssets => {
      return prevAssets.map(a => {
        const aNorm = (a.relDir || a.relPath || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
        if (aNorm !== normRel) return a;

        const nextPhotos = (a.photos || []).map(p => {
          const pDate = (dates && dates[p.name]) || (
            p.name === '50.jpg' ? helperCalculateDate(baseDate, '50') :
            p.name === '100.jpg' ? helperCalculateDate(baseDate, '100') :
            baseDate
          );
          return {
            ...p,
            hasEdited: true,
            meta: {
              ...(p.meta || {}),
              dateText: pDate,
              manualEdit: true,
              updatedAt: new Date().toISOString()
            }
          };
        });

        return {
          ...a,
          hasEdited: true,
          dateText: baseDate,
          photos: nextPhotos
        };
      });
    });

    setPhotoCardVersions(prev => ({
      ...prev,
      [`${normRel}/0.jpg`]: now,
      [`${normRel}/50.jpg`]: now,
      [`${normRel}/100.jpg`]: now
    }));

    setFeedback({
      type: 'success',
      text: `✓ Tanggal 3 foto berhasil diperbarui menjadi: ${baseDate}`
    });
  };

  // Single Merge State per Asset Row
  const [mergingRel, setMergingRel] = useState(null);
  const [bakingRel, setBakingRel] = useState(null);

  const handleBakeStamp = async (asset) => {
    if (!asset || !asset.relDir) return;
    setBakingRel(asset.relDir);
    try {
      const res = await fetch('/api/timemark/bake-stamp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDirRef.current || undefined,
          rawRelPath: asset.relDir
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        fetchPhotos();
        alert(data.message || '✓ Berhasil menempelkan tanggal ke foto fisik JPG!');
      } else {
        alert(data.error || 'Gagal menempelkan tanggal.');
      }
    } catch (err) {
      alert('Error bake stamp: ' + err.message);
    } finally {
      setBakingRel(null);
    }
  };

  const [manualSchedulePath, setManualSchedulePath] = useState('');
  const [loadedScheduleInfo, setLoadedScheduleInfo] = useState('');

  // Reset jadwal manual dan pemindaian ulang digabung dalam satu efek di bawah
  // agar perubahan folder tidak memicu dua scan (sebelum dan sesudah reset).

  const handlePickScheduleFile = async () => {
    try {
      if (onPickSchedule) {
        onPickSchedule();
        return;
      }
      const res = await fetch('/api/select-file', { method: 'POST' });
      const data = await res.json();
      if (data && data.path) {
        setManualSchedulePath(data.path);
        if (onScheduleChange) onScheduleChange(data.path);
      }
    } catch (err) {
      alert('Gagal memilih berkas jadwal: ' + err.message);
    }
  };

  // Fetch photos and metadata from backend
  const fetchPhotos = async (isManualRefresh = false, scheduleOverride = null) => {
    if (!exportDir) return;
    const seq = ++scanSeqRef.current;
    setLoading(true);
    setFeedback(null);
    try {
      // Prioritas: pilihan manual nonkosong, lalu jadwal induk. String kosong
      // tidak boleh menghilangkan jadwal induk (?? sebelumnya melakukan itu).
      const curSched = String(scheduleOverride || manualSchedulePath || schedulePath || '').trim();
      const targetQuery = targetDir ? `&targetDir=${encodeURIComponent(targetDir)}` : '';
      const editedQuery = editedDir ? `&editedDir=${encodeURIComponent(editedDir)}` : '';
      const schedQuery = curSched ? `&schedule=${encodeURIComponent(curSched)}` : '';
      const refreshQuery = isManualRefresh ? '&refresh=1' : '';
      const res = await fetch(`/api/timemark/photos?folder=${encodeURIComponent(exportDir)}${editedQuery}${targetQuery}${schedQuery}${refreshQuery}`);
      if (seq !== scanSeqRef.current) return; // abaikan respons lama
      if (res.ok) {
        const data = await res.json();
        if (seq !== scanSeqRef.current) return; // cek ulang sesudah await res.json()
        const loadedAssets = data.assets || [];
        setAssets(loadedAssets);
        setTargetFiles(data.targetFiles || []);
        setSourceFiles(data.sourceFiles || []);
        setLoadedScheduleInfo(data.loadedSchedule || '');
      } else {
        setFeedback({ type: 'error', text: 'Gagal memuat galeri foto dari folder ekspor.' });
      }
    } catch (err) {
      if (seq === scanSeqRef.current) setFeedback({ type: 'error', text: 'Koneksi gagal: ' + err.message });
    } finally {
      if (seq === scanSeqRef.current) setLoading(false);
    }
  };

  const [isFastUpdating, setIsFastUpdating] = useState(false);

  const handleTriggerFastUpdate = async () => {
    const activeSched = (manualSchedulePath || schedulePath || loadedScheduleInfo || '').trim();
    if (!activeSched) {
      alert('Silakan pilih berkas schedule.json terlebih dahulu dengan menekan tombol "Pilih Jadwal" di sebelah kiri!');
      handlePickScheduleFile();
      return;
    }
    if (!exportDir) {
      alert('Folder foto belum dipilih!');
      return;
    }

    const schedFileName = activeSched.split(/[\\/]/).filter(Boolean).pop();
    const confirmMsg = `Jalankan Fast Update Timemark?\n\n• Jadwal Acuan: ${schedFileName}\n• Folder Foto: ${exportDir}\n\nSistem akan langsung menempelkan teks tanggal & jam dinas dari jadwal ke seluruh foto menggunakan koordinat (xPos, yPos) yang tersimpan di meta.json tanpa deteksi AI lagi (instan).\n\nLanjutkan?`;
    if (!confirm(confirmMsg)) return;

    setIsFastUpdating(true);
    setFeedback({ type: 'info', text: '⚡ Menjalankan Fast Update Timemark (membaca meta.json)... Mohon tunggu.' });
    try {
      const res = await fetch('/api/timemark/fast-update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          folder: exportDir,
          editedDir: editedDirRef.current || undefined,
          schedulePath: activeSched,
          includeTime: true,
          force: true,
          detector: activeDetector
        })
      });
      if (!res.ok) {
        const text = await res.text();
        let errMsg = `Error ${res.status}`;
        try {
          const j = JSON.parse(text);
          errMsg = j.error || errMsg;
        } catch (_) {
          if (res.status === 404) {
            errMsg = 'Endpoint Fast Update belum aktif pada proses backend. Mohon tutup aplikasi Sintelis Utility dan jalankan kembali via run_dev.bat.';
          }
        }
        throw new Error(errMsg);
      }
      const data = await res.json();
      if (data.ok) {
        setFeedback({ type: 'success', text: `✅ Fast Update Timemark Selesai! ${data.message || ''}` });
        alert(`⚡ Fast Update Timemark Selesai!\n\n${data.message || ''}`);
        await fetchPhotos(true);
      } else {
        setFeedback({ type: 'error', text: `❌ Gagal Fast Update: ${data.error || 'Terjadi kesalahan'}` });
        alert(`Gagal Fast Update: ${data.error || 'Terjadi kesalahan'}`);
      }
    } catch (err) {
      setFeedback({ type: 'error', text: `❌ Error: ${err.message}` });
      alert(`Gagal menghubungi server: ${err.message}`);
    } finally {
      setIsFastUpdating(false);
    }
  };

  useEffect(() => {
    const base = `${exportDir}|${editedDir}|${targetDir}|${syncVersion}`;
    const baseChanged = lastBaseKeyRef.current !== base;
    lastBaseKeyRef.current = base;
    const manualReset = baseChanged ? '' : null;
    if (baseChanged && manualSchedulePath) setManualSchedulePath('');

    const key = `${base}|${manualReset ?? manualSchedulePath}|${schedulePath}`;
    // Menu tersembunyi: tunda scan hanya bila input relevan berubah, bukan
    // sekadar pindah tab dengan keadaan yang sudah sama seperti terakhir scan.
    if (!isActive) {
      if (key !== lastAutoScanKeyRef.current) needsScanRef.current = true;
      return;
    }
    if (!needsScanRef.current && lastAutoScanKeyRef.current === key) return;
    needsScanRef.current = false;
    lastAutoScanKeyRef.current = key;
    fetchPhotos(syncVersion > 0, manualReset);
    loadSelection();
  }, [isActive, exportDir, editedDir, targetDir, manualSchedulePath, schedulePath, syncVersion]);

  // Counts
  const editedCount = useMemo(() => assets.filter(a => a.hasEdited).length, [assets]);
  const exportCount = useMemo(() => assets.length, [assets]);

  // Unique lists for dropdowns
  const uniqueStations = useMemo(() => {
    const set = new Set();
    assets.forEach(a => { if (String(a.station || '').trim()) set.add(String(a.station).trim()); });
    return Array.from(set).sort((a, b) => a.localeCompare(b));
  }, [assets]);

  const uniqueCategories = useMemo(() => {
    const canonMap = new Map();

    // 1. Inisialisasi Kategori Master Sintelis Resor 1.21 BOO
    MASTER_CATEGORIES.forEach(cat => {
      const norm = normalizeCategory(cat);
      canonMap.set(norm, {
        key: cat,
        label: CATEGORY_LABEL_MAP[cat] || cat,
        count: 0
      });
    });

    // 2. Tambahkan kategori dari targetFiles / schedule jika ada
    targetFiles.forEach(t => {
      if (t.category) {
        const norm = normalizeCategory(t.category);
        if (!canonMap.has(norm)) {
          canonMap.set(norm, {
            key: t.category,
            label: CATEGORY_LABEL_MAP[t.category] || t.category,
            count: 0
          });
        }
      }
    });

    // 3. Tambahkan kategori riil dari folder assets
    assets.forEach(a => {
      const rawCat = a.category || a.asset_type;
      if (rawCat) {
        const norm = normalizeCategory(rawCat);
        if (!canonMap.has(norm)) {
          canonMap.set(norm, {
            key: rawCat,
            label: CATEGORY_LABEL_MAP[rawCat] || rawCat,
            count: 0
          });
        }
      }
    });

    // 4. Hitung jumlah aset riil untuk tiap kategori
    assets.forEach(a => {
      const norm = normalizeCategory(a.category || a.asset_type);
      if (canonMap.has(norm)) {
        canonMap.get(norm).count += 1;
      }
    });

    return Array.from(canonMap.values())
      .filter(c => c.count > 0 || assets.length === 0 && MASTER_CATEGORIES.length === 0)
      .sort((a, b) => a.label.localeCompare(b.label));
  }, [assets, targetFiles]);

  // Combined File List
  const allFileOptions = useMemo(() => {
    const options = [];
    const seen = new Set();

    targetFiles.forEach(t => {
      if (t.file && !seen.has(t.file)) {
        seen.add(t.file);
        options.push({ value: t.file, label: `📄 ${t.file}`, category: t.category, btp: t.btp });
      }
    });

    sourceFiles.forEach(s => {
      if (s && !seen.has(s)) {
        seen.add(s);
        options.push({ value: s, label: `📥 ${s}` });
      }
    });

    return options.sort((a, b) => a.value.localeCompare(b.value));
  }, [targetFiles, sourceFiles]);

  // Tanggal jadwal dari daftar target PDF (iso_date) sebagai pelengkap dateText.
  const targetFileDates = useMemo(() => {
    const map = new Map();
    targetFiles.forEach(t => {
      if (!t || !t.file) return;
      const vals = parseDateStrings(t.date || '');
      if (vals.length) map.set(t.file, vals);
    });
    return map;
  }, [targetFiles]);

  const getAssetDates = (a) => {
    const set = new Set();
    const addText = (txt) => parseDateStrings(txt).forEach(iso => set.add(iso));
    addText(a?.dateText || '');
    (a?.photos || []).forEach(p => addText(p?.meta?.dateText || ''));
    (a?.targetFiles || []).forEach(fn => {
      const vals = targetFileDates.get(fn);
      if (vals) vals.forEach(iso => set.add(iso));
    });
    return Array.from(set).sort();
  };

  const teamOptions = useMemo(() => {
    const set = new Set();
    let anyEmpty = false;
    assets.forEach(a => {
      const t = String(a.tim || '').trim();
      if (t) set.add(t); else anyEmpty = true;
    });
    const list = Array.from(set).sort((a, b) => a.localeCompare(b));
    if (anyEmpty && list.length > 0) list.push(MISSING_FILTER_VALUE);
    return list;
  }, [assets]);

  const dateOptions = useMemo(() => {
    const set = new Set();
    let anyEmpty = false;
    assets.forEach(a => {
      const dates = getAssetDates(a);
      if (dates.length) dates.forEach(iso => set.add(iso)); else anyEmpty = true;
    });
    const list = Array.from(set).sort().reverse();
    if (anyEmpty && list.length > 0) list.push(MISSING_FILTER_VALUE);
    return list;
  }, [assets, targetFileDates]);

  // Filtered Assets (lokal, tanpa scan ulang)
  const filteredAssets = useMemo(() => {
    return assets.filter(a => {
      // 0. Filter Tipe Sumber Foto (Hasil Timemark vs Ekspor Asli vs Kolase)
      if (sourceTypeFilter === 'timemark' && !a.hasEdited) return false;
      if (sourceTypeFilter === 'export' && !a.hasRaw) return false;
      if (sourceTypeFilter === 'collage' && !a.isCollage) return false;

      // 1. Filter File (Target PDF atau Source PDF termasuk multi-file)
      if (selectedFile) {
        const inTargets = (a.targetFiles || []).includes(selectedFile);
        const isSource = a.sourceFile === selectedFile
          || (Array.isArray(a.sourceFiles) && a.sourceFiles.includes(selectedFile));
        if (!inTargets && !isSource) return false;
      }

      // 2. Filter Stasiun / BTP
      if (selectedStation && String(a.station || '').trim() !== selectedStation) {
        return false;
      }

      // 3. Filter Kategori Aset (Normalisasi Alias agar AXC/AXLE COUNTER, SINYAL/PERAGA, dll cocok bolak-balik)
      const cat = a.category || a.asset_type || '';
      if (selectedCategory) {
        const normAssetCat = normalizeCategory(cat);
        const normSelectedCat = normalizeCategory(selectedCategory);
        if (normAssetCat !== normSelectedCat && cat !== selectedCategory) {
          return false;
        }
      }

      // 4. Filter Status Kelengkapan Foto & Gagal OCR
      const photoCount = (a.photos || []).length;
      if (selectedStatus === 'complete' && photoCount < 3) return false;
      if (selectedStatus === 'incomplete' && photoCount >= 3) return false;
      if (selectedStatus === 'ocrfailed' && !(a.photos || []).some(p => p?.meta?.ocrFailed)) return false;

      // 5. Filter Tim
      if (selectedTeam) {
        const team = String(a.tim || '').trim();
        if (selectedTeam === MISSING_FILTER_VALUE) {
          if (team) return false;
        } else if (team !== selectedTeam) {
          return false;
        }
      }

      // 6. Filter Tanggal Pekerjaan (bagian tanggal valid, multi-tanggal, tanpa jam)
      if (selectedDate) {
        const dates = getAssetDates(a);
        if (selectedDate === MISSING_FILTER_VALUE) {
          if (dates.length > 0) return false;
        } else if (!dates.includes(selectedDate)) {
          return false;
        }
      }

      // 7. Search Query (aset, detail, kategori, stasiun, nama PDF)
      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        const normCat = normalizeCategory(cat).toLowerCase();
        const labelCat = (CATEGORY_LABEL_MAP[normalizeCategory(cat)] || CATEGORY_LABEL_MAP[cat] || '').toLowerCase();
        const matchStation = (a.station || '').toLowerCase().includes(q);
        const matchCat = (cat && cat.toLowerCase().includes(q)) || normCat.includes(q) || labelCat.includes(q);
        const matchDetail = (a.detail || '').toLowerCase().includes(q);
        const pdfNames = [
          ...(a.targetFiles || []),
          a.sourceFile || '',
          ...(a.sourceFiles || [])
        ].filter(Boolean);
        const matchPdf = pdfNames.some(fn => String(fn).toLowerCase().includes(q));
        if (!matchStation && !matchCat && !matchDetail && !matchPdf) return false;
      }

      return true;
    });
  }, [assets, sourceTypeFilter, selectedFile, selectedStation, selectedCategory, selectedStatus,
      selectedTeam, selectedDate, searchQuery, targetFileDates, allFileOptions]);

  const isFilterActive = Boolean(
    selectedFile || selectedStation || selectedCategory || selectedStatus ||
    selectedTeam || selectedDate || searchQuery.trim() ||
    sourceTypeFilter !== 'all'
  );

  const resetAllFilters = () => {
    setSelectedFile('');
    setSelectedStation('');
    setSelectedCategory('');
    setSelectedStatus('');
    setSelectedTeam('');
    setSelectedDate('');
    setSearchQuery('');
    setSourceTypeFilter('all');
  };

  const clearFilter = (key) => {
    if (key === 'q' || key === 'search') setSearchQuery('');
    else if (key === 'source') setSourceTypeFilter('all');
    else if (key === 'pdf' || key === 'file') setSelectedFile('');
    else if (key === 'station') setSelectedStation('');
    else if (key === 'category') setSelectedCategory('');
    else if (key === 'status') setSelectedStatus('');
    else if (key === 'team') setSelectedTeam('');
    else if (key === 'date') setSelectedDate('');
  };

  // Direct Drag & Drop Handler
  const handleDirectDrop = async (assetRel, photoName, file) => {
    if (!file.type.startsWith('image/') && !file.name.match(/\.(jpe?g|png|webp|bmp)$/i)) {
      alert('Harap masukkan berkas gambar (JPG, PNG, atau WEBP)!');
      return;
    }

    const targetKey = `${assetRel}/${photoName}`;
    setActionLoadingKeys(prev => ({ ...prev, [targetKey]: true }));
    try {
      const reader = new FileReader();
      reader.onload = async () => {
        const base64Data = reader.result.split(',')[1];
        const res = await fetch('/api/timemark/replace-photo', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            baseExportDir: exportDir,
            editedDir: editedDirRef.current || undefined,
            assetRelPath: assetRel,
            photoName,
            imageBase64: base64Data,
            xPos: lastTimemarkPos?.x,
            yPos: lastTimemarkPos?.y
          })
        });
        const data = await res.json();
        if (res.ok && data.ok) {
          setFeedback({ type: 'success', text: `✓ Foto ${photoName} untuk ${assetRel} berhasil diperbarui.` });
          refreshSinglePhotoCard(targetKey, { xPos: lastTimemarkPos?.x, yPos: lastTimemarkPos?.y, manualEdit: true });
        } else {
          alert('Gagal mengganti foto: ' + (data.error || 'Terjadi kesalahan'));
        }
        setActionLoadingKeys(prev => { const n = { ...prev }; delete n[targetKey]; return n; });
      };
      reader.readAsDataURL(file);
    } catch (err) {
      alert('Galat baca berkas: ' + err.message);
      setActionLoadingKeys(prev => { const n = { ...prev }; delete n[targetKey]; return n; });
    }
  };

  // Revert Foto Asli Handler
  const handleRevert = async (assetRel, photoName) => {
    if (!confirm(`Kembalikan foto ${photoName} untuk ${assetRel} ke versi aslinya?`)) return;
    const targetKey = `${assetRel}/${photoName}`;
    setActionLoadingKeys(prev => ({ ...prev, [targetKey]: true }));
    try {
      const res = await fetch('/api/timemark/revert-photo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDirRef.current || undefined,
          assetRelPath: assetRel,
          photoName
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        setFeedback({ type: 'success', text: `✓ Foto ${photoName} berhasil dipulihkan ke versi asli.` });
        await fetchPhotos();
      } else {
        alert('Gagal memulihkan foto: ' + (data.error || 'Terjadi kesalahan'));
      }
    } catch (err) {
      alert('Galat: ' + err.message);
    } finally {
      setActionLoadingKeys(prev => { const n = { ...prev }; delete n[targetKey]; return n; });
    }
  };

  // Tukar Posisi Foto (Swap Photos) Handler
  const handleSwapPhotos = async (sourceRel, targetRel) => {
    if (!sourceRel || !targetRel || sourceRel === targetRel) return;
    setActionLoadingKeys(prev => ({ ...prev, [sourceRel]: true }));
    try {
      const res = await fetch('/api/timemark/swap-photo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDirRef.current || undefined,
          sourceRel,
          targetRel,
          detector: activeDetector
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        setFeedback({
          type: 'success',
          text: `✓ ${data.message || 'Posisi foto berhasil ditukar!'}`
        });
        await fetchPhotos();
      } else {
        alert('Gagal menukar posisi foto: ' + (data.error || 'Terjadi kesalahan'));
      }
    } catch (err) {
      alert('Galat tukar foto: ' + err.message);
    } finally {
      setActionLoadingKeys(prev => { const n = { ...prev }; delete n[sourceRel]; return n; });
    }
  };

  // Potong Kolase Per Foto (Crop Single Collage) Handler
  const handleCropCollageSingle = async (targetKey, quadrant = null) => {
    if (!targetKey) return;
    setActionLoadingKeys(prev => ({ ...prev, [targetKey]: true }));
    try {
      const res = await fetch('/api/timemark/crop-collage-single', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDirRef.current || undefined,
          rel: targetKey,
          quadrant: quadrant || undefined,
          detector: activeDetector
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        setFeedback({
          type: 'success',
          text: `✓ ${data.message || 'Kolase berhasil dipotong dan disimpan!'}`
        });
        await fetchPhotos();
      } else {
        alert('Gagal memotong kolase: ' + (data.error || 'Terjadi kesalahan'));
      }
    } catch (err) {
      alert('Galat potong kolase: ' + err.message);
    } finally {
      setActionLoadingKeys(prev => { const n = { ...prev }; delete n[targetKey]; return n; });
    }
  };

  // Proses Timemark Otomatis (Per Foto atau Per Folder Aset)
  const handleProcessTimemark = async (asset, photoName = null) => {
    const targetKey = photoName ? `${asset.relDir}/${photoName}` : asset.relDir;
    setActionLoadingKeys(prev => ({ ...prev, [targetKey]: true }));
    try {
      const res = await fetch('/api/timemark/process-single', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDirRef.current || undefined,
          targetDir: targetDir || undefined,
          schedulePath: (manualSchedulePath || schedulePath || loadedScheduleInfo || '').trim() || undefined,
          assetRelPath: asset.relDir,
          photoName: photoName || undefined,
          detector: activeDetector,
          dateText: asset.dateText || undefined
        })
      });
      const data = await res.json();
      if (res.ok && (data.ok || data.success)) {
        setFeedback({
          type: 'success',
          text: `✓ ${data.message}`
        });
        const metaObj = data.meta || {};
        if (photoName) {
          const tKey = `${asset.relDir}/${photoName}`;
          const normKey = tKey.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
          setPhotoCoordsMap(prev => {
            const next = { ...prev };
            delete next[tKey];
            delete next[normKey];
            return next;
          });
          const pMeta = metaObj[photoName] || { detector: activeDetector };
          refreshSinglePhotoCard(tKey, pMeta);
        } else {
          setPhotoCoordsMap(prev => {
            const next = { ...prev };
            (asset.photos || []).forEach(p => {
              const k = `${asset.relDir}/${p.name}`;
              delete next[k];
              delete next[k.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '')];
            });
            return next;
          });
          const fnames = (asset.photos && asset.photos.length > 0)
            ? asset.photos.map(p => p.name)
            : ['0.jpg', '50.jpg', '100.jpg'];
          fnames.forEach(pName => {
            const pMeta = metaObj[pName] || { detector: activeDetector };
            refreshSinglePhotoCard(`${asset.relDir}/${pName}`, pMeta);
          });
        }
      } else {
        alert('Gagal memproses timemark: ' + (data.error || 'Terjadi kesalahan'));
      }
    } catch (err) {
      alert('Galat proses timemark: ' + err.message);
    } finally {
      setActionLoadingKeys(prev => {
        const next = { ...prev };
        delete next[targetKey];
        return next;
      });
    }
  };

  // Hapus Objek/Tulisan Lama Langsung di Belakang Posisi Kotak Kartu (1 Foto via Daemon GPU)
  const handleEraseBehindCard = async (asset, photoName, photoObj) => {
    const targetKey = `${asset.relDir}/${photoName}`;
    const normKey = targetKey.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    const localCoord = photoCoordsMap[targetKey] || photoCoordsMap[normKey];
    const xPos = Number(localCoord?.x ?? photoObj?.meta?.xPos ?? 14);
    const yPos = Number(localCoord?.y ?? photoObj?.meta?.yPos ?? 220);

    let dateText = photoObj?.meta?.dateText || asset.dateText || '';
    if (!photoObj?.meta?.dateText && asset.dateText) {
      if (photoName === '50.jpg') dateText = helperCalculateDate(asset.dateText, '50');
      else if (photoName === '100.jpg') dateText = helperCalculateDate(asset.dateText, '100');
    }

    setActionLoadingKeys(prev => ({ ...prev, [targetKey]: true }));
    try {
      const res = await fetch('/api/timemark/manual-edit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDirRef.current || undefined,
          rawRelPath: targetKey,
          dateText: dateText.trim(),
          xPos,
          yPos,
          applyToFolder: false,
          saveOnly: false,
          processImmediately: true,
          eraseBehindBox: true,
          detector: activeDetector,
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        setFeedback({ type: 'success', text: `✓ Objek/tanggal lama pada ${photoName} berhasil dihapus via LaMa AI!` });
        refreshSinglePhotoCard(targetKey, {
          targetKey,
          xPos,
          yPos,
          dateText: dateText.trim(),
          outputUrl: data.outputUrl,
          cleanUrl: data.cleanUrl,
          ocrFailed: false,
          needCorrection: false,
          manualEdit: true,
          baked: data.baked !== undefined ? Boolean(data.baked) : false,
          detector: 'lama_ai',
        });
      } else {
        alert('Gagal menghapus objek: ' + (data.error || 'Terjadi kesalahan'));
      }
    } catch (err) {
      alert('Galat hapus objek: ' + err.message);
    } finally {
      setActionLoadingKeys(prev => {
        const next = { ...prev };
        delete next[targetKey];
        return next;
      });
    }
  };

  // Instant Merge PDF Per Row Handler
  const handleMergeRow = async (asset) => {
    setMergingRel(asset.relDir);
    try {
      const firstPhotoRel = `${asset.relDir}/0.jpg`;
      const targetPdfs = (asset.targetFiles && asset.targetFiles.length > 0) ? asset.targetFiles : [];
      const res = await fetch('/api/timemark/remerge-single', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          rawRelPath: firstPhotoRel,
          baseExportDir: exportDir,
          editedDir: editedDirRef.current || undefined,
          targetDir: targetDir || undefined,
          pdfName: targetPdfs[0] || undefined,
          pdfNames: targetPdfs
        })
      });
      const data = await res.json();
      if (res.ok && (data.ok || data.success)) {
        if (data.fileUrl) {
          window.open(data.fileUrl, '_blank');
        }
        setFeedback({
          type: 'success',
          text: `✓ Berkas PDF target (${targetPdfs.length > 0 ? targetPdfs.join(', ') : data.pdfName}) berhasil digabung dengan foto Timemark!`
        });
      } else {
        alert('Gagal merge PDF: ' + (data.error || 'Terjadi kesalahan'));
      }
    } catch (err) {
      alert('Galat merge PDF: ' + err.message);
    } finally {
      setMergingRel(null);
    }
  };

  const normKey = (k) => String(k || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
  const frameKeyOf = (a, photoName) => `${normKey(a?.relDir || a?.relPath || '')}/${photoName}`;

  const orderedPhotoNames = (a) => {
    const photos = Array.isArray(a?.photos) ? a.photos : [];
    const present = new Set(photos.map(p => p.name));
    const ordered = ['0.jpg', '50.jpg', '100.jpg'].filter(n => present.has(n));
    photos.forEach(p => { if (p?.name && !ordered.includes(p.name)) ordered.push(p.name); });
    return ordered;
  };

  const frames = useMemo(() => {
    const out = [];
    filteredAssets.forEach(a => {
      const photos = Array.isArray(a.photos) ? a.photos : [];
      const byName = new Map(photos.map(p => [p.name, p]));
      const present = new Set(photos.map(p => p.name));
      const ordered = ['0.jpg', '50.jpg', '100.jpg'].filter(n => present.has(n));
      photos.forEach(p => { if (p?.name && !ordered.includes(p.name)) ordered.push(p.name); });
      ordered.forEach(name => {
        const photo = byName.get(name);
        if (!photo) return;
        out.push({
          key: `${normKey(a.relDir || a.relPath || '')}/${name}`,
          asset: a,
          photo,
          photoName: name,
          label: `${a.detail} ${a.station} · ${name}`
        });
      });
    });
    return out;
  }, [filteredAssets]);

  const totalPhotos = useMemo(() => assets.reduce((n, a) => n + (Array.isArray(a.photos) ? a.photos.length : 0), 0), [assets]);

  const activeFrame = frames.find(f => f.key === activePhotoKey) || frames[0] || null;
  const activeIndex = activeFrame ? frames.findIndex(f => f.key === activeFrame.key) : -1;
  const activeAsset = activeFrame?.asset || null;
  const activePhoto = activeFrame?.photo || null;
  const activePhotoName = activeFrame?.photoName || '';
  const activeTargetKey = activeFrame?.key || '';
  const activeLocalCoord = activeTargetKey
    ? (photoCoordsMap[activeTargetKey] || photoCoordsMap[normKey(activeTargetKey)])
    : null;

  const coordOf = (key, photo) => {
    const local = photoCoordsMap[key] || photoCoordsMap[normKey(key)] || {};
    const parse = (v, fallback) => {
      const n = Number(v);
      if (!Number.isFinite(n)) return fallback;
      return Math.max(0, Math.min(295, Math.round(n)));
    };
    return {
      x: parse(local.x ?? photo?.meta?.xPos, parse(lastTimemarkPos?.x, 14)),
      y: parse(local.y ?? photo?.meta?.yPos, parse(lastTimemarkPos?.y, 220))
    };
  };
  const activeCoord = activeFrame ? coordOf(activeTargetKey, activePhoto) : { x: 14, y: 220 };
  const activeDateText = activeFrame ? (getPhotoDateText(activeAsset, activePhoto, activePhotoName) || '') : '';
  const activeAssetDates = activeAsset ? getAssetDates(activeAsset).map(formatDateId).filter(Boolean) : [];
  const activeAssetDateLabel = activeAssetDates.length ? activeAssetDates.join(' · ') : 'Tanggal kosong';
  const activeAssetTeam = String(activeAsset?.tim || '').trim();

  const visibleSelected = filteredAssets.filter(a => !excludedAssets.has(selKey(a))).length;
  const totalSelected = assets.filter(a => !excludedAssets.has(selKey(a))).length;
  const allFilteredSelected = filteredAssets.length > 0 && visibleSelected === filteredAssets.length;
  const hasNoResults = !loading && frames.length === 0;

  const pickedDateLabel = (val) => (val === MISSING_FILTER_VALUE ? 'Belum tersedia' : formatDateId(val));

  const appliedTags = [];
  if (searchQuery.trim()) appliedTags.push({ key: 'q', label: `Cari: ${searchQuery.trim()}` });
  if (sourceTypeFilter !== 'all') {
    const srcLabel = sourceTypeFilter === 'timemark' ? 'Hasil Timemark'
      : sourceTypeFilter === 'collage' ? 'Kolase' : 'Ekspor Asli';
    appliedTags.push({ key: 'source', label: `Sumber foto: ${srcLabel}` });
  }
  if (selectedFile) appliedTags.push({ key: 'pdf', label: `File PDF: ${selectedFile}` });
  if (selectedStation) appliedTags.push({ key: 'station', label: `Stasiun / BTP: ${selectedStation}` });
  if (selectedCategory) appliedTags.push({ key: 'category', label: `Kategori aset: ${CATEGORY_LABEL_MAP[selectedCategory] || selectedCategory}` });
  if (selectedStatus) {
    const statusLabel = selectedStatus === 'complete' ? 'Lengkap (≥3 foto)'
      : selectedStatus === 'incomplete' ? 'Belum lengkap (<3 foto)' : 'Gagal OCR';
    appliedTags.push({ key: 'status', label: `Status foto: ${statusLabel}` });
  }
  if (selectedTeam) appliedTags.push({ key: 'team', label: `Tim: ${selectedTeam === MISSING_FILTER_VALUE ? 'Belum tersedia' : selectedTeam}` });
  if (selectedDate) appliedTags.push({ key: 'date', label: `Tanggal pekerjaan: ${pickedDateLabel(selectedDate)}` });

  useEffect(() => {
    if (allVisibleRef.current) {
      allVisibleRef.current.indeterminate = visibleSelected > 0 && visibleSelected < filteredAssets.length;
    }
  }, [visibleSelected, filteredAssets.length]);

  useEffect(() => {
    if (viewTab === 'gallery' && centerRef.current) {
      centerRef.current.scrollTop = gridScrollRef.current;
    }
    if (viewTab === 'editor' && centerRef.current) {
      centerRef.current.scrollTop = editorScrollRef.current;
    }
  }, [viewTab, filteredAssets.length]);

  useEffect(() => {
    if (viewTab === 'editor' && stripRef.current) {
      const strip = stripRef.current;
      strip.scrollLeft = stripScrollRef.current;
      const activeEl = strip.querySelector('.thumb.active');
      if (activeEl) {
        const left = activeEl.offsetLeft - strip.offsetLeft;
        const right = left + activeEl.offsetWidth;
        if (left < strip.scrollLeft || right > strip.scrollLeft + strip.clientWidth) {
          strip.scrollLeft = left - (strip.clientWidth / 2) + (activeEl.offsetWidth / 2);
        }
      }
    }
  }, [viewTab, activeFrame?.key, frames.length]);

  const pickFrame = (f) => {
    if (!f) return;
    setActivePhotoKey(f.key);
    setViewTab('editor');
  };

  const stepFrame = (delta) => {
    if (!activeFrame) return;
    const next = frames[activeIndex + delta];
    if (next) setActivePhotoKey(next.key);
  };

  const setActiveAxis = (axis, percentValue) => {
    if (!activeFrame || compareMode === 0) return;
    const coord = Math.max(0, Math.min(295, Math.round(Number(percentValue) * 3)));
    updatePhotoLocalPos(activeTargetKey, {
      x: axis === 'x' ? coord : activeCoord.x,
      y: axis === 'y' ? coord : activeCoord.y
    });
  };

  const resetActivePosition = () => {
    if (!activeFrame) return;
    updatePhotoLocalPos(activeTargetKey, { x: 14, y: 220 });
  };

  const handleSavePosition = async () => {
    if (!activeFrame || !activeAsset) return false;
    const targetKey = activeTargetKey;
    const targetKeyForApi = `${String(activeAsset.relDir || activeAsset.relPath || '').replace(/\\/g, '/').replace(/\/+$/g, '')}/${activePhotoName}`;
    const xPos = activeCoord.x;
    const yPos = activeCoord.y;
    const dateText = activeDateText;
    setActionLoadingKeys(prev => ({ ...prev, [targetKey]: true }));
    try {
      const res = await fetch('/api/timemark/manual-edit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          baseExportDir: exportDir,
          editedDir: editedDirRef.current || undefined,
          rawRelPath: targetKeyForApi,
          dateText,
          xPos,
          yPos,
          applyToFolder: false,
          saveOnly: true,
          processImmediately: false,
          detector: activeDetector
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        const metaPhoto = data.meta?.[activePhotoName];
        const wasBaked = metaPhoto ? Boolean(metaPhoto.baked) : Boolean(activePhoto?.meta?.baked);
        updatePhotoLocalPos(targetKey, { x: xPos, y: yPos });
        updateLastTimemarkPos({ x: xPos, y: yPos });
        refreshSinglePhotoCard(targetKey, {
          targetKey,
          xPos,
          yPos,
          dateText,
          manualEdit: true,
          baked: wasBaked,
          outputUrl: data.outputUrl,
          cleanUrl: data.cleanUrl,
          ocrFailed: false,
          needCorrection: false
        });
        setFeedback({ type: 'success', text: '✓ Posisi tanggal disimpan sebagai Virtual Layer. Foto asli tetap utuh.' });
        return true;
      }
      alert('Gagal menyimpan posisi tanggal: ' + (data.error || 'Terjadi kesalahan'));
      return false;
    } catch (err) {
      alert('Gagal menghubungi server: ' + err.message);
      return false;
    } finally {
      setActionLoadingKeys(prev => { const next = { ...prev }; delete next[targetKey]; return next; });
    }
  };

  const handleZoomActive = (rawView = false) => {
    if (!activeFrame || !activeAsset || !activePhoto) return;
    const targetZoom = rawView
      ? ((activePhoto.hasTemp && activePhoto.tempUrl) || activePhoto.rawUrl || activePhoto.editedUrl || activePhoto.url)
      : ((activePhoto.hasClean && activePhoto.cleanUrl) || activePhoto.editedUrl || activePhoto.rawUrl || activePhoto.tempUrl || activePhoto.url);
    if (!targetZoom) return;
    const pct = activePhotoName.replace('.jpg', '');
    setZoomPhoto({
      url: targetZoom,
      title: `${activeAsset.detail} - Foto ${pct}% (${rawView ? (activePhoto.hasTemp ? 'Mentah Terpotong' : 'Mentah 03') : 'Editan 04'})`,
      dateText: rawView ? null : activeDateText,
      xPos: activeCoord.x,
      yPos: activeCoord.y
    });
  };

  const photoDragProps = (asset, photoName, targetKey) => ({
    onDragOver: (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (dragOverRel !== targetKey) setDragOverRel(targetKey);
    },
    onDragLeave: (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (e.currentTarget.contains(e.relatedTarget)) return;
      setDragOverRel(null);
    },
    onDrop: (e) => {
      e.preventDefault();
      e.stopPropagation();
      setDragOverRel(null);
      const swapData = e.dataTransfer.getData('application/x-sintelis-photo');
      if (swapData) {
        try {
          const parsed = JSON.parse(swapData);
          if (parsed.rel && parsed.rel !== targetKey) {
            handleSwapPhotos(parsed.rel, targetKey);
            return;
          }
        } catch (_) {}
      }
      const f = e.dataTransfer.files?.[0];
      if (f) handleDirectDrop(asset.relDir, photoName, f);
    }
  });

  const photoDragStart = (e, f) => {
    if (!f) return;
    e.stopPropagation();
    try {
      e.dataTransfer.setData('application/x-sintelis-photo', JSON.stringify({
        rel: f.key,
        assetRel: f.asset.relDir,
        photoName: f.photoName
      }));
      e.dataTransfer.effectAllowed = 'move';
    } catch (_) {}
    setDraggedPhotoInfo({ rel: f.key, assetRel: f.asset.relDir, photoName: f.photoName });
  };

  const thumbSrcOf = (f) => {
    const p = f.photo;
    if (!p) return '';
    const override = photoViewOverrides[f.key];
    const pref = override || (viewMode === 'raw' ? 'raw' : 'edited');
    if (pref === 'raw') return (p.hasTemp && p.tempUrl) || p.rawUrl || p.editedUrl || p.cleanUrl || p.url || '';
    return (p.hasClean && p.cleanUrl) || p.editedUrl || p.rawUrl || p.tempUrl || p.url || '';
  };

  const renderThumb = (f, isGrid) => {
    const isActive = Boolean(activeFrame && f.key === activeFrame.key);
    const label = isGrid ? f.photoName : f.label;
    const frameTitle = `${f.asset.detail} ${f.asset.station} · ${f.photoName}`;
    return (
      <button
        key={`thumb-${f.key}`}
        type="button"
        className={`thumb ${isActive ? 'active' : ''}`}
        title={frameTitle}
        aria-label={frameTitle}
        draggable
        onDragStart={(e) => photoDragStart(e, f)}
        onDragEnd={() => setDraggedPhotoInfo(null)}
        onClick={() => pickFrame(f)}
        {...photoDragProps(f.asset, f.photoName, f.key)}
      >
        <span className="posThumbImg">
          {thumbSrcOf(f) ? (
            <img src={thumbSrcOf(f)} alt={frameTitle} loading="lazy" decoding="async" />
          ) : (
            <span className="posThumbEmpty">Tidak ada foto</span>
          )}
        </span>
        <span className="posThumbCaption">{label}</span>
      </button>
    );
  };

  const renderPhotoPanel = (kind) => {
    if (!activeFrame || !activeAsset || !activePhoto) return null;
    const isRaw = kind === 'raw';
    const src = isRaw
      ? ((activePhoto.hasTemp && activePhoto.tempUrl) || activePhoto.rawUrl || activePhoto.editedUrl || activePhoto.url || '')
      : ((activePhoto.hasClean && activePhoto.cleanUrl) || activePhoto.editedUrl || activePhoto.rawUrl || activePhoto.tempUrl || activePhoto.url || '');
    const isDragOver = dragOverRel === activeTargetKey;
    const isActionLoading = Boolean(actionLoadingKeys[activeTargetKey]);
    const frameTitle = `${activeAsset.detail} ${activeAsset.station} · ${activePhotoName}`;
    return (
      <div className="stack grow posPhotoCol" key={`panel-${kind}`}>
        <small>{isRaw ? 'Asli' : (activeAsset.hasEdited ? 'Hasil edit' : 'Pratinjau posisi')}</small>
        <PhotoStage
          src={src}
          alt={frameTitle}
          containerProps={photoDragProps(activeAsset, activePhotoName, activeTargetKey)}
          imgProps={{
            draggable: true,
            onDragStart: (e) => photoDragStart(e, activeFrame),
            onDragEnd: () => setDraggedPhotoInfo(null),
            onDoubleClick: () => handleZoomActive(isRaw)
          }}
        >
          {!isRaw && (
            <InlineTimemarkBox
              asset={activeAsset}
              photo={activePhoto}
              photoName={activePhotoName}
              targetKey={activeTargetKey}
              localCoord={activeLocalCoord}
              exportDir={exportDir}
              editedDir={editedDir}
              activeDetector={activeDetector}
              lastTimemarkPos={lastTimemarkPos}
              onPosChange={(tKey, coords) => {
                updatePhotoLocalPos(tKey, coords);
                updateLastTimemarkPos(coords);
              }}
              onSaved={({ targetKey, xPos, yPos, dateText }) => {
                updatePhotoLocalPos(targetKey, { x: Number(xPos), y: Number(yPos) });
                updateLastTimemarkPos({ x: Number(xPos), y: Number(yPos) });
                refreshSinglePhotoCard(targetKey, {
                  targetKey,
                  xPos: Number(xPos),
                  yPos: Number(yPos),
                  dateText,
                  manualEdit: true
                });
              }}
              onOpenModal={() => setEditingModal({ asset: activeAsset, photo: activePhoto })}
              stampId="posStamp"
              variant="pos"
            />
          )}
          {isDragOver && (
            <div className="posPhotoOverlay">
              <span>📥</span>
              <strong>Lepaskan untuk ganti foto</strong>
            </div>
          )}
          {isActionLoading && (
            <div className="posPhotoOverlay">
              <span>⏳</span>
              <strong>Memproses foto...</strong>
            </div>
          )}
        </PhotoStage>
      </div>
    );
  };

  return (
    <div className="posShell">
      {/* Toolbar utama: Editor/Galeri, lokasi & jadwal, perbandingan */}
      <div className="posToolbar">
        <div className="group" role="group" aria-label="Tampilan Editor atau Galeri">
          <button
            id="tab-editor"
            type="button"
            aria-pressed={viewTab === 'editor'}
            onClick={() => setViewTab('editor')}
          >Editor</button>
          <button
            id="tab-galeri"
            type="button"
            aria-pressed={viewTab === 'gallery'}
            onClick={() => setViewTab('gallery')}
          >Galeri</button>
        </div>

        <div className="row posToolbarGroup">
          <div className="posFolderChip" title={`Folder Foto: ${exportDir || 'Belum dipilih'}`}>
            <span>📁</span>
            <span>{exportDir ? exportDir.split(/[\\/]/).filter(Boolean).slice(-2).join('/') : 'Belum dipilih'}</span>
          </div>
          {onPickFolder && (
            <button
              type="button"
              onClick={onPickFolder}
              title="Ganti folder foto"
            >📂 Ganti</button>
          )}
          <button
            type="button"
            onClick={() => fetchPhotos(true)}
            disabled={loading}
            title="Refresh daftar foto"
          >🔄 Refresh</button>
          <div
            className={`posScheduleChip ${(loadedScheduleInfo || manualSchedulePath || schedulePath) ? 'active' : ''}`}
            title={(loadedScheduleInfo || manualSchedulePath || schedulePath)
              ? `Jadwal aktif: ${loadedScheduleInfo || manualSchedulePath || schedulePath}`
              : `Menunggu Step 2 & 3 — belum ada schedule.json di DIR PDF Target${targetDir ? ` (${targetDir})` : ''}`}
          >
            <span>{(loadedScheduleInfo || manualSchedulePath || schedulePath) ? '📅' : '⏳'}</span>
            <span>{(loadedScheduleInfo || manualSchedulePath || schedulePath)
              ? (loadedScheduleInfo || manualSchedulePath || schedulePath).split(/[\\/]/).filter(Boolean).slice(-2).join('/')
              : 'Menunggu Step 2 & 3'}</span>
          </div>
          <button
            type="button"
            onClick={handlePickScheduleFile}
            title="Pilih berkas schedule.json manual untuk folder ini"
          >🗓️ {(loadedScheduleInfo || manualSchedulePath || schedulePath) ? 'Ganti Jadwal' : 'Pilih Jadwal'}</button>
          <button
            type="button"
            disabled={isFastUpdating || loading}
            onClick={handleTriggerFastUpdate}
            title="Stempel ulang seluruh foto menggunakan koordinat meta.json dan acuan schedule.json (Proses Instan)"
          >⚡ {isFastUpdating ? 'Memproses Fast Update...' : 'Fast Update Timemark'}</button>
        </div>

        <span className="spacer" />
        <small id="selectedTotal" className="posSelectedTotal">
          {visibleSelected} aset terpilih di hasil ini · {totalSelected} total
        </small>
        <div className="group" role="group" aria-label="Perbandingan foto">
          <button
            id="cmp-asli"
            type="button"
            aria-pressed={compareMode === 0}
            onClick={() => setCompareMode(0)}
          >Asli</button>
          <button
            id="cmp-edit"
            type="button"
            aria-pressed={compareMode === 1}
            onClick={() => setCompareMode(1)}
          >Edit</button>
          <button
            id="cmp-banding"
            type="button"
            aria-pressed={compareMode === 2}
            onClick={() => setCompareMode(2)}
          >Bandingkan</button>
        </div>
        <button
          id="toggleAdvanced"
          type="button"
          className="posAdvToggle"
          aria-expanded={showAdvanced}
          aria-controls="posAdvanced"
          aria-label="Opsi lanjutan"
          onClick={() => setShowAdvanced(v => !v)}
          title="Tampilkan opsi lanjutan: ukuran kartu, detektor, mode watermark, dan seleksi"
        >⚙ Opsi lanjutan {showAdvanced ? '▴' : '▾'}</button>
      </div>

      {/* Opsi lanjutan: sumber/mentah, ukuran, detektor, mode, seleksi */}
      {showAdvanced && (
        <div id="posAdvanced" className="posToolbar posToolbarAdvanced" aria-label="Opsi lanjutan">
          <div className="group" role="group" aria-label="Mode tampilan foto">
            {[
              { id: 'edited', label: '✓ Edited (04)' },
              { id: 'dual', label: '⚡ Dual' },
              { id: 'raw', label: '📄 Mentah (03)' }
            ].map(v => (
              <button key={v.id} type="button" aria-pressed={viewMode === v.id} onClick={() => setViewMode(v.id)}>{v.label}</button>
            ))}
          </div>
          <div className="group" role="group" aria-label="Ukuran kartu">
            {[
              { id: 'normal', label: 'Standar' },
              { id: 'large', label: '🔍 Fokus' }
            ].map(s => (
              <button key={s.id} type="button" aria-pressed={cardSize === s.id} onClick={() => setCardSize(s.id)} title={s.id === 'large' ? 'Perbesar tampilan foto agar detail terbaca jelas' : 'Tampilan proporsional'}>{s.label}</button>
            ))}
          </div>
          <div className="group" role="group" aria-label="Detektor timemark">
            {[
              { id: 'paddle_ocr', label: 'LaMa AI (Hapus Teks)' },
              { id: 'google_vision', label: '✨ Vision AI' },
              { id: 'timpa_tanggal', label: '🎯 Timpa Tanggal' }
            ].map(d => (
              <button
                key={d.id}
                type="button"
                aria-pressed={activeDetector === d.id}
                onClick={() => setActiveDetector(d.id)}
                title={d.id === 'google_vision' ? 'Deteksi Google Cloud Vision AI' : d.id === 'timpa_tanggal' ? 'Deteksi tanggal lama via PaddleOCR lalu timpa' : 'Deteksi garis warna HSV'}
              >{d.label}</button>
            ))}
          </div>
          <div className="group" role="group" aria-label="Mode posisi watermark">
            {[
              { id: 'standard', label: 'Standar' },
              { id: 'time', label: 'Jam' },
              { id: 'coord', label: 'Koordinat' }
            ].map(m => (
              <button key={m.id} type="button" aria-pressed={pipelineMode === m.id} onClick={() => setPipelineMode(m.id)}>{m.label}</button>
            ))}
          </div>
          <span className="spacer" />
          <button type="button" onClick={() => setAllVisible(true)}>Pilih semua</button>
          <button type="button" onClick={() => setAllVisible(false)}>Kosongkan</button>
        </div>
      )}

      {/* Pencarian dan filter lokal (selalu terlihat) */}
      <section id="filters" className="posFilters" aria-label="Pencarian dan filter">
        <div className="row">
          <input
            id="query"
            type="search"
            aria-label="Cari aset, stasiun, atau nama PDF"
            placeholder="Cari aset, stasiun, atau nama PDF…"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          <button
            id="expandFilters"
            type="button"
            aria-controls="criteria"
            aria-expanded={showFilters}
            onClick={toggleFilters}
          >
            ⚙ Filter{activeFilterCount ? ` (${activeFilterCount})` : ''} {showFilters ? '▴' : '▾'}
          </button>
          <small id="count" aria-live="polite">
            {filteredAssets.length}/{assets.length} aset · {frames.length}/{totalPhotos} foto
          </small>
        </div>

        <div id="criteria" hidden={!showFilters}>
          <label>
            Sumber foto
            <select id="f-source" value={sourceTypeFilter} onChange={(e) => setSourceTypeFilter(e.target.value)}>
              <option value="all">Semua sumber</option>
              <option value="export">Ekspor Asli</option>
              <option value="timemark">Hasil Timemark</option>
              <option value="collage">Kolase</option>
            </select>
          </label>

          {allFileOptions.length > 0 && (
            <label>
              File PDF
              <select id="f-pdf" value={selectedFile} onChange={(e) => setSelectedFile(e.target.value)} title="Filter berkas PDF target/sumber">
                <option value="">Semua PDF</option>
                {allFileOptions.map((opt, idx) => (
                  <option key={idx} value={opt.value} title={opt.value}>{opt.label}</option>
                ))}
              </select>
            </label>
          )}

          {uniqueStations.length > 0 && (
            <label>
              Stasiun / BTP
              <select id="f-station" value={selectedStation} onChange={(e) => setSelectedStation(e.target.value)}>
                <option value="">Semua stasiun</option>
                {uniqueStations.map(stn => {
                  const count = assets.filter(a => String(a.station || '').trim() === stn).length;
                  return <option key={stn} value={stn}>{stn} ({count})</option>;
                })}
              </select>
            </label>
          )}

          {uniqueCategories.length > 0 && (
            <label>
              Kategori aset
              <select id="f-category" value={selectedCategory} onChange={(e) => setSelectedCategory(e.target.value)}>
                <option value="">Semua kategori</option>
                {uniqueCategories.map(cat => (
                  <option key={cat.key} value={cat.key}>{cat.label} ({cat.count})</option>
                ))}
              </select>
            </label>
          )}

          <label>
            Status foto
            <select id="f-status" value={selectedStatus} onChange={(e) => setSelectedStatus(e.target.value)}>
              <option value="">Semua status</option>
              <option value="complete">Lengkap (≥3 foto)</option>
              <option value="incomplete">Belum lengkap (&lt; 3 foto)</option>
              <option value="ocrfailed">Gagal OCR</option>
            </select>
          </label>

          {teamOptions.length > 0 && (
            <label>
              Tim
              <select id="f-team" value={selectedTeam} onChange={(e) => setSelectedTeam(e.target.value)}>
                <option value="">Semua tim</option>
                {teamOptions.map(t => (
                  <option key={t} value={t}>{t === MISSING_FILTER_VALUE ? 'Belum tersedia' : t}</option>
                ))}
              </select>
            </label>
          )}

          {dateOptions.length > 0 && (
            <label>
              Tanggal pekerjaan
              <select id="f-date" value={selectedDate} onChange={(e) => setSelectedDate(e.target.value)}>
                <option value="">Semua tanggal</option>
                {dateOptions.map(d => (
                  <option key={d} value={d}>{pickedDateLabel(d)}</option>
                ))}
              </select>
            </label>
          )}
        </div>

        <div className="row" id="tags">
          {appliedTags.map(t => (
            <button key={t.key} type="button" onClick={() => clearFilter(t.key)} title={`Hapus filter ${t.label}`}>
              {t.label} ×
            </button>
          ))}
          {appliedTags.length > 0 && (
            <button type="button" className="posResetLink" onClick={resetAllFilters}>Reset semua</button>
          )}
        </div>
      </section>

      {feedback && (
        <div className={`posFeedback ${feedback.type === 'success' ? 'success' : 'error'}`}>
          {feedback.text}
        </div>
      )}

      {loading && (
        <div className="posLoading">⏳ Memuat daftar foto aset dari disk...</div>
      )}

      <div className="posWorkspace">
        <div
          ref={centerRef}
          className={`posView center ${viewTab === 'gallery' ? 'galleryMode' : 'editorMode'}`}
          onScroll={(e) => {
            if (viewTab === 'gallery') gridScrollRef.current = e.currentTarget.scrollTop;
            else editorScrollRef.current = e.currentTarget.scrollTop;
          }}
        >
          {hasNoResults ? (
            <div className="hint stack">
              <h2>{assets.length === 0 ? 'Belum ada foto yang diekstraksi' : 'Tidak ada foto yang cocok'}</h2>
              <p className="note">
                {assets.length === 0
                  ? 'Belum ada foto yang diekstraksi di folder ini. Jalankan Step 1 pada Tab Pipeline terlebih dahulu.'
                  : 'Hapus salah satu filter atau ubah kata pencarian.'}
              </p>
              {assets.length > 0 && (
                <div>
                  <button type="button" onClick={resetAllFilters}>Reset semua</button>
                </div>
              )}
            </div>
          ) : viewTab === 'editor' ? (
            activeFrame ? (
              <>
                <div className="row posFrameHeader">
                  <h2>{activeAsset.detail} {activeAsset.station} · {activePhotoName}</h2>
                  <small className="spacer">{activeIndex + 1} / {frames.length}</small>
                  <button
                    id="prevPhoto"
                    type="button"
                    aria-label="Foto sebelumnya"
                    disabled={activeIndex <= 0}
                    onClick={() => stepFrame(-1)}
                  >‹</button>
                  <button
                    id="nextPhoto"
                    type="button"
                    aria-label="Foto berikutnya"
                    disabled={activeIndex >= frames.length - 1}
                    onClick={() => stepFrame(1)}
                  >›</button>
                  <button type="button" title="Perbesar Pratinjau Foto" onClick={() => handleZoomActive(false)}>🔍</button>
                </div>

                <div className="row posEditorPhotos">
                  {(compareMode === 0 || compareMode === 2) && renderPhotoPanel('raw')}
                  {(compareMode === 1 || compareMode === 2) && renderPhotoPanel('edited')}
                </div>

                <div className="row posEditorActions">
                  <button
                    type="button"
                    onClick={() => setEditingModal({ asset: activeAsset, photo: activePhoto })}
                  >⚙️ Edit Timemark</button>
                  <button
                    type="button"
                    disabled={Boolean(actionLoadingKeys[activeTargetKey])}
                    onClick={() => handleProcessTimemark(activeAsset, activePhotoName)}
                    title={`Proses timemark foto ini sekarang menggunakan ${getDetectorInfo(activeDetector).label}`}
                  >{getDetectorInfo(activeDetector).icon} {getDetectorInfo(activeDetector).shortLabel}</button>
                  <label className="posFileBtn" title="Ganti foto mentah dengan file gambar dari komputer">
                    📤 Ganti Foto
                    <input
                      type="file"
                      accept="image/*"
                      className="posHiddenInput"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        e.target.value = '';
                        if (f) handleDirectDrop(activeAsset.relDir, activePhotoName, f);
                      }}
                    />
                  </label>
                  {activePhoto?.hasBackup && (
                    <button
                      type="button"
                      onClick={() => handleRevert(activeAsset.relDir, activePhotoName)}
                      title="Kembalikan foto ini ke versi sebelum diganti"
                    >↩️ Pulihkan Asli</button>
                  )}
                  {activePhoto?.isCollage && (
                    <>
                      <button
                        type="button"
                        disabled={Boolean(actionLoadingKeys[activeTargetKey])}
                        onClick={() => handleCropCollageSingle(activeTargetKey)}
                        title={activePhoto.hasTemp ? "Klik untuk ganti kuadran potong (Kiri-Atas ➔ Kanan-Atas ➔ Kiri-Bawah ➔ Kanan-Bawah ➔ Utuh)" : "Potong otomatis foto kolase ini (auto-crop 300x300)"}
                      >✂️ {activePhoto.hasTemp ? 'Potong Ulang' : 'Potong Kolase'}</button>
                      <button
                        type="button"
                        disabled={Boolean(actionLoadingKeys[activeTargetKey])}
                        onClick={() => setCropModalTarget({ asset: activeAsset, photo: activePhoto, targetKey: activeTargetKey })}
                        title="Pilih sendiri area potongan (drag & resize) — untuk kolase masonry/grid yang tidak bisa dipotong otomatis"
                      >✂️ Potong Manual</button>
                      {activePhoto.hasTemp && (
                        <button
                          type="button"
                          disabled={Boolean(actionLoadingKeys[activeTargetKey])}
                          onClick={() => handleCropCollageSingle(activeTargetKey, 'ORIGINAL')}
                          title="Kembalikan ke foto utuh (batal potong kolase) dan perbarui timemark"
                        >↩️ Utuh</button>
                      )}
                    </>
                  )}
                  {activePhoto?.hasRaw && activePhoto?.hasEdited && (
                    <button
                      type="button"
                      onClick={() => setPhotoViewOverrides(prev => ({
                        ...prev,
                        [activeTargetKey]: (prev[activeTargetKey] || 'edited') === 'edited' ? 'raw' : 'edited'
                      }))}
                      title="Tampilkan Foto Mentah Ekspor (03) / Editan Timemark (04)"
                    >04 / 03</button>
                  )}
                  {activePhoto?.meta?.ocrFailed && (
                    <button
                      type="button"
                      className="posWarnBtn"
                      onClick={() => setEditingModal({ asset: activeAsset, photo: activePhoto })}
                      title="PaddleOCR tidak menemukan teks timemark. Klik untuk atur posisi tanggal & hapus objek di belakangnya."
                    >⚠️ Gagal Ocr</button>
                  )}
                  <button
                    type="button"
                    onClick={() => setEditingRowDateAsset(activeAsset)}
                    title="Klik untuk ubah tanggal & jam dinas langsung untuk 3 foto (0%, 50%, 100%)"
                  >📅 Edit Tanggal 3 Foto</button>
                  <button
                    type="button"
                    disabled={mergingRel === activeAsset.relDir || Boolean(actionLoadingKeys[activeAsset.relDir]) || !(activeAsset.photos || []).length}
                    onClick={() => handleMergeRow(activeAsset)}
                    title="Gabungkan 1 baris aset ini langsung ke file PDF target terkait"
                  >{mergingRel === activeAsset.relDir ? '⏳ Merging...' : '⚡ Simpan & perbarui PDF'}</button>
                </div>

                <div
                  className="strip"
                  ref={stripRef}
                  onScroll={(e) => { stripScrollRef.current = e.currentTarget.scrollLeft; }}
                >
                  {frames.map(f => renderThumb(f, false))}
                </div>
              </>
            ) : null
          ) : (
            <>
              <label className="note posSelectAll">
                <input
                  type="checkbox"
                  id="allAssets"
                  ref={allVisibleRef}
                  checked={allFilteredSelected}
                  onChange={(e) => setAllVisible(e.target.checked)}
                />
                Pilih semua hasil ({filteredAssets.length} aset)
              </label>
              {filteredAssets.map((asset) => {
                const assetPhotos = Array.isArray(asset.photos) ? asset.photos : [];
                const isComplete = assetPhotos.length >= 3;
                const hasOcrFail = assetPhotos.some(p => p?.meta?.ocrFailed);
                const isAssetSelected = !excludedAssets.has(selKey(asset));
                const isRowMerging = mergingRel === asset.relDir;
                const isRowProcessing = Boolean(actionLoadingKeys[asset.relDir]);
                const isRowBaking = bakingRel === asset.relDir;
                const teamLabel = String(asset.tim || '').trim() || 'Tim kosong';
                const datesLabel = getAssetDates(asset).map(formatDateId).filter(Boolean).join(' · ') || 'Tanggal kosong';
                const statusParts = [isComplete ? 'Lengkap' : 'Belum lengkap'];
                if (hasOcrFail) statusParts.push('Gagal OCR');
                if (asset.isCollage) statusParts.push('Kolase');
                const assetFrames = frames.filter(f => f.asset === asset);
                return (
                  <div className="posAssetBlock" key={asset.relDir || asset.detail} data-asset={asset.relDir}>
                    <label className="entry posAssetEntry">
                      <input
                        type="checkbox"
                        checked={isAssetSelected}
                        onChange={() => toggleAsset(asset)}
                        title="Centang = ikut diproses pipeline (Step 4 & Merge)"
                        aria-label={`Proses aset ${asset.detail}`}
                      />
                      <b>{asset.detail} {asset.station}</b>
                      <small>{teamLabel} · {datesLabel}</small>
                      <small className={`spacer ${hasOcrFail || !isComplete ? 'warn' : ''}`}>{statusParts.join(' · ')}</small>
                    </label>
                    <div className="row posAssetTools">
                      <button
                        type="button"
                        disabled={isRowProcessing || isRowMerging || assetPhotos.length === 0}
                        onClick={() => handleProcessTimemark(asset)}
                        title={assetPhotos.length === 0 ? 'Belum ada foto mentah yang dapat diproses' : `Edit otomatis 3 foto aset ini menggunakan ${getDetectorInfo(activeDetector).label}`}
                      >{isRowProcessing ? '⏳ Memproses...' : `${getDetectorInfo(activeDetector).icon} Proses Timemark (${getDetectorInfo(activeDetector).shortLabel})`}</button>
                      <button
                        type="button"
                        disabled={isRowMerging || isRowProcessing || assetPhotos.length === 0}
                        onClick={() => handleMergeRow(asset)}
                        title="Gabungkan 1 baris aset ini langsung ke file PDF target terkait"
                      >{isRowMerging ? '⏳ Merging...' : '⚡ Simpan & perbarui PDF'}</button>
                      <button
                        type="button"
                        disabled={isRowBaking || isRowMerging || isRowProcessing || assetPhotos.length === 0}
                        onClick={() => handleBakeStamp(asset)}
                        title="Tempelkan posisi watermark tanggal sekarang langsung ke file fisik JPG (04_photos_edited)"
                      >{isRowBaking ? '⏳ Menempel...' : '💾 Tempel Tanggal ke JPG'}</button>
                      <button
                        type="button"
                        onClick={() => setEditingRowDateAsset(asset)}
                        title="Klik untuk ubah tanggal & jam dinas langsung untuk 3 foto (0%, 50%, 100%)"
                      >📅 {asset.dateText || 'Belum ada tanggal'} ✏️</button>
                      {(asset.targetFiles || []).length > 0 && (
                        <small className="posPdfBadge" title={`Digunakan pada ${asset.targetFiles.length} berkas target:\n${asset.targetFiles.join('\n')}`}>
                          📄 {asset.targetFiles.join(', ')}
                        </small>
                      )}
                      {asset.sourceFile && (
                        <small className="posSourceBadge" title={`Sumber: ${asset.sourceFile}`}>📥 {asset.sourceFile}</small>
                      )}
                    </div>
                    <div className="photoGrid">
                      {assetFrames.map(f => renderThumb(f, true))}
                    </div>
                  </div>
                );
              })}
            </>
          )}
        </div>

        <aside className="side posSide stack">
          {hasNoResults || !activeFrame ? (
            <>
              <h3>Posisi tanggal</h3>
              <small>Pilih foto untuk mengatur posisinya.</small>
            </>
          ) : viewTab === 'gallery' ? (
            <>
              <h3>Seleksi aset</h3>
              <h2>{visibleSelected} dari {filteredAssets.length} dipilih</h2>
              <p className="note">
                Pilih semua hanya berlaku pada hasil filter. {Math.max(0, totalSelected - visibleSelected)} aset di luar hasil ini tetap dipilih.
              </p>
              <hr />
              <small>Klik satu foto untuk mengatur posisi tanggal. Kembali ke Galeri untuk melanjutkan seleksi.</small>
            </>
          ) : (
            <>
              <h3>Posisi tanggal</h3>
              <div className="stack posSideInfo">
                <h2>{activeAsset.detail} {activeAsset.station}</h2>
                <p className="note">{activeAssetTeam || 'Tim kosong'} · {activeAssetDateLabel}</p>
                <p className="note">
                  {(activeAsset.targetFiles || []).length > 0
                    ? activeAsset.targetFiles.map((fn, i) => (
                      <span key={fn}>{i > 0 && <br />}{fn}</span>
                    ))
                    : (activeAsset.sourceFile || 'Belum ada PDF terkait')}
                </p>
                {activePhoto?.meta?.ocrFailed && (
                  <p className="note warn">⚠️ Gagal OCR — atur posisi tanggal atau hapus objek lama.</p>
                )}
                {activePhoto?.meta?.manualEdit && (
                  <p className="note">Manual (Y:{activePhoto.meta.yPos ?? activeCoord.y})</p>
                )}
              </div>
              <hr />
              <label className="ranges">
                X
                <input
                  type="range"
                  min="0"
                  max="100"
                  value={Math.round(activeCoord.x / 3)}
                  disabled={compareMode === 0}
                  aria-label="Posisi X watermark"
                  onChange={(e) => setActiveAxis('x', e.target.value)}
                />
                <output>{Math.round(activeCoord.x / 3)}%</output>
              </label>
              <label className="ranges">
                Y
                <input
                  type="range"
                  min="0"
                  max="100"
                  value={Math.round(activeCoord.y / 3)}
                  disabled={compareMode === 0}
                  aria-label="Posisi Y watermark"
                  onChange={(e) => setActiveAxis('y', e.target.value)}
                />
                <output>{Math.round(activeCoord.y / 3)}%</output>
              </label>
              {compareMode === 0 && <small>Buka Edit atau Bandingkan untuk menggeser tanggal.</small>}
              <button
                id="resetBox"
                type="button"
                onClick={resetActivePosition}
                title="Kembalikan posisi timemark ke default (X: 14, Y: 220)"
              >Atur ulang posisi</button>
              <button
                type="button"
                disabled={Boolean(actionLoadingKeys[activeTargetKey])}
                onClick={() => handleEraseBehindCard(activeAsset, activePhotoName, activePhoto)}
                title="Hapus tanggal lama/objek tepat di posisi kotak tanggal kartu ini via LaMa AI"
              >🧹 Hapus watermark</button>
              <hr />
              <p className="note">Virtual Layer · Posisi dipakai untuk PDF akhir. Foto asli tetap utuh.</p>
              <button
                id="savePos"
                type="button"
                className="primary"
                disabled={Boolean(actionLoadingKeys[activeTargetKey])}
                onClick={handleSavePosition}
              >{actionLoadingKeys[activeTargetKey] ? '⏳ Menyimpan...' : 'Simpan posisi'}</button>
              <button
                type="button"
                disabled={mergingRel === activeAsset.relDir || Boolean(actionLoadingKeys[activeAsset.relDir]) || !(activeAsset.photos || []).length}
                onClick={() => handleMergeRow(activeAsset)}
              >{mergingRel === activeAsset.relDir ? '⏳ Merging...' : 'Simpan & perbarui PDF'}</button>
              <button
                type="button"
                disabled={bakingRel === activeAsset.relDir || mergingRel === activeAsset.relDir || Boolean(actionLoadingKeys[activeAsset.relDir]) || !(activeAsset.photos || []).length}
                onClick={() => handleBakeStamp(activeAsset)}
                title="Tempelkan posisi watermark tanggal ke file fisik JPG (eksplisit)"
              >{bakingRel === activeAsset.relDir ? '⏳ Menempel...' : '💾 Tempel Tanggal ke JPG'}</button>
            </>
          )}
        </aside>
      </div>

      {/* ── Zoom Preview Modal ── */}
      {zoomPhoto && (
        <div
          onClick={() => setZoomPhoto(null)}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.85)',
            backdropFilter: 'blur(8px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 99999,
            padding: '2rem'
          }}
        >
          <div
            onClick={e => e.stopPropagation()}
            style={{
              position: 'relative',
              maxWidth: '90vw',
              maxHeight: '90vh',
              background: '#0a0f1d',
              border: '1px solid var(--border-color)',
              borderRadius: '12px',
              padding: '1rem',
              display: 'flex',
              flexDirection: 'column',
              gap: '0.75rem',
              boxShadow: '0 20px 50px rgba(0,0,0,0.6)'
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong style={{ fontSize: '1rem', color: 'var(--text-primary)' }}>{zoomPhoto.title}</strong>
              <button
                onClick={() => setZoomPhoto(null)}
                style={{ background: 'transparent', border: 'none', color: 'var(--text-secondary)', fontSize: '1.25rem', cursor: 'pointer' }}
              >
                ✕
              </button>
            </div>
            <div style={{ maxWidth: '85vw', maxHeight: '80vh', overflow: 'auto', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <div style={{ position: 'relative', display: 'inline-block' }}>
                <img
                  ref={zoomImgRef}
                  src={zoomPhoto.url}
                  alt={zoomPhoto.title}
                  loading="lazy"
                  decoding="async"
                  onLoad={(e) => setZoomImgH(e.currentTarget.clientHeight)}
                  style={{ maxWidth: '100%', maxHeight: '78vh', objectFit: 'contain', borderRadius: '6px', display: 'block' }}
                />
                {zoomPhoto.dateText && (
                  <div
                    style={{
                      position: 'absolute',
                      top: `${((zoomPhoto.yPos ?? 220) / 300) * 100}%`,
                      left: `${((zoomPhoto.xPos ?? 14) / 300) * 100}%`,
                      fontFamily: '"Roboto", "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif',
                      fontWeight: 700,
                      color: '#f8f8f8',
                      fontSize: 'clamp(14px, 1.8vw, 24px)',
                      lineHeight: 1.15,
                      textShadow: '0 1px 2px rgba(0, 0, 0, 0.95), 0 0 1.5px #000, 0 0 1px #000',
                      pointerEvents: 'none',
                      whiteSpace: 'nowrap',
                      userSelect: 'none'
                    }}
                  >
                    {zoomPhoto.dateText}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ── Timemark Editor Modal Interaktif ── */}
      {editingModal && (
        <TimemarkEditorModal
          isOpen={Boolean(editingModal)}
          onClose={() => setEditingModal(null)}
          asset={editingModal.asset}
          photo={editingModal.photo}
          exportDir={exportDir}
          editedDir={editedDir}
          targetDir={targetDir}
          schedulePath={manualSchedulePath || schedulePath || ''}
          defaultDetector={activeDetector}
          lastTimemarkPos={lastTimemarkPos}
          onPosChange={updateLastTimemarkPos}
          onSaved={(info) => {
            if (info?.targetKey && !info.applyToFolder) {
              refreshSinglePhotoCard(info.targetKey, info);
            } else {
              fetchPhotos();
            }
          }}
        />
      )}

      {/* ── Modal Edit Tanggal Baris Aset (3 Foto Sekaligus: 0%, 50%, 100%) ── */}
      {editingRowDateAsset && (
        <RowDateEditorModal
          isOpen={Boolean(editingRowDateAsset)}
          onClose={() => setEditingRowDateAsset(null)}
          asset={editingRowDateAsset}
          exportDir={exportDir}
          editedDir={editedDir}
          onSaved={handleRowDateSaved}
        />
      )}

      {/* Modal Crop Manual Kolase (drag & resize area potong) */}
      {cropModalTarget && (
        <ManualCropModal
          isOpen={Boolean(cropModalTarget)}
          onClose={() => setCropModalTarget(null)}
          asset={cropModalTarget.asset}
          photo={{
            ...(cropModalTarget.photo || {}),
            rel: cropModalTarget.targetKey,
            rawUrl: cropModalTarget.photo?.rawUrl || cropModalTarget.photo?.url || ''
          }}
          exportDir={exportDir}
          editedDir={editedDir}
          activeDetector={activeDetector}
          onCropApplied={(msg) => {
            setFeedback({ type: 'success', text: msg || 'Crop manual berhasil disimpan.' });
            setCropModalTarget(null);
            fetchPhotos();
          }}
        />
      )}
    </div>
  );
}
