import { useState, useEffect, useMemo, useRef } from 'react';
import { MASTER_CATEGORIES, CATEGORY_LABEL_MAP, normalizeCategory } from '../../utils/masterAssets';

const DAYS_ID = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
const MONTHS_ID = ['Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];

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

// =============================================================================
// Modal Editor Timemark Interaktif (Draggable Box & Presisi Slider)
// =============================================================================
function BatchTimemarkEditorModal({
  isOpen,
  onClose,
  asset,
  photo,
  sourceDir,
  targetDir,
  batchDateText,
  defaultDetector = 'paddle_ocr',
  writeLocks,
  onSaved
}) {
  if (!isOpen || !asset || !photo) return null;

  const metaX = photo.outputMeta?.xPos ?? photo.meta?.xPos;
  const metaY = photo.outputMeta?.yPos ?? photo.meta?.yPos;
  const initialX = (metaX !== undefined && metaX !== null && !isNaN(Number(metaX))) ? Number(metaX) : 14;
  const initialY = (metaY !== undefined && metaY !== null && !isNaN(Number(metaY))) ? Number(metaY) : 220;
  const initialDate = photo.outputMeta?.dateText || photo.meta?.dateText || batchDateText || asset.targetDateText || asset.dateText || '';

  const [xPos, setXPos] = useState(initialX);
  const [yPos, setYPos] = useState(initialY);
  const [dateText, setDateText] = useState(initialDate);
  const [detector, setDetector] = useState(photo.outputMeta?.detector || defaultDetector || 'paddle_ocr');
  const [eraseBehindBox, setEraseBehindBox] = useState(Boolean(photo.outputMeta?.ocrFailed || photo.meta?.ocrFailed));
  const [applyToFolder, setApplyToFolder] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // Pratinjau gambar: prioritaskan foto output jika ada, atau foto sumber asli
  const isBaked = Boolean(photo.outputMeta?.baked ?? photo.meta?.baked);
  const photoUrl = isBaked
    ? (photo.outputUrl || photo.url || photo.rawUrl)
    : (photo.cleanUrl || photo.outputUrl || photo.url || photo.rawUrl);

  // Handler Pointer Dragging untuk Kotak Watermark Interaktif pada Canvas
  const handlePointerDown = (e) => {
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

    setIsDragging(true);

    const onPointerMove = (ev) => {
      ev.preventDefault();
      const dx = ev.clientX - startPointerX;
      const dy = ev.clientY - startPointerY;
      const maxLeft = containerEl.clientWidth - boxEl.offsetWidth;
      const maxTop = containerEl.clientHeight - boxEl.offsetHeight;
      const newLeft = Math.max(0, Math.min(maxLeft, startLeft + dx));
      const newTop = Math.max(0, Math.min(maxTop, startTop + dy));

      const normX = Math.min(280, Math.max(0, Math.round((newLeft / containerEl.clientWidth) * 300)));
      const normY = Math.min(280, Math.max(0, Math.round((newTop / containerEl.clientHeight) * 300)));
      setXPos(normX);
      setYPos(normY);
    };

    const onPointerUp = () => {
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerup', onPointerUp);
      window.removeEventListener('pointercancel', onPointerUp);
      setIsDragging(false);
    };

    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    window.addEventListener('pointercancel', onPointerUp);
  };

  const handleSave = async () => {
    if (!dateText.trim()) {
      setErrorMsg('Teks tanggal watermark tidak boleh kosong!');
      return;
    }
    if (!targetDir) {
      setErrorMsg('Folder tujuan penyimpanan belum ditentukan!');
      return;
    }
    const lockKey = normalizePathKey(`${asset.relDir}/${photo.name}`);
    if (writeLocks?.current?.has(lockKey)) {
      setErrorMsg('Foto ini sedang diproses aksi lain (Hapus/simpan). Tunggu sebentar lalu coba lagi.');
      return;
    }
    writeLocks?.current?.set(lockKey, 'save');

    setSaving(true);
    setErrorMsg('');
    setSuccessMsg('');

    try {
      const payload = {
        sourceDir,
        targetDir,
        rawRelPath: `${asset.relDir}/${photo.name}`,
        archive: true,
        dateText: dateText.trim(),
        xPos: Number(xPos),
        yPos: Number(yPos),
        detector,
        eraseBehindBox,
        bakeStamp: false,
        applyToFolder
      };

      const res = await fetch('/api/timemark/manual-edit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || 'Gagal menyimpan perubahan timemark');
      }

      setSuccessMsg('✓ Timemark berhasil disimpan dan diekspor ke folder tujuan!');
      if (onSaved) {
        onSaved();
      }
      setTimeout(() => {
        onClose();
      }, 700);
    } catch (err) {
      setErrorMsg(err.message || 'Terjadi kesalahan sistem saat menyimpan');
    } finally {
      setSaving(false);
      writeLocks?.current?.delete(lockKey);
    }
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        background: 'rgba(0, 0, 0, 0.85)',
        backdropFilter: 'blur(6px)',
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
          maxWidth: '920px',
          maxHeight: '92vh',
          background: 'var(--bg-card, #131b2e)',
          border: '1px solid var(--border-color, #22304d)',
          borderRadius: '12px',
          boxShadow: '0 25px 60px rgba(0,0,0,0.5)',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden'
        }}
        onClick={e => e.stopPropagation()}
      >
        {/* Header Modal */}
        <div style={{
          padding: '0.85rem 1.25rem',
          background: 'var(--bg-secondary)',
          borderBottom: '1px solid var(--border-color)',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center'
        }}>
          <div>
            <h3 style={{ margin: 0, fontSize: '1rem', fontWeight: 800, color: 'var(--text-primary)', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span>✏️</span> Edit Posisi Timemark: {asset.station} / {asset.category} / {asset.detail || asset.identifier}
            </h3>
            <span style={{ fontSize: '0.725rem', color: 'var(--text-secondary)', fontFamily: 'monospace' }}>
              Foto Aktif: {photo.name} · Subfolder: {asset.relDir}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{
              background: 'transparent',
              border: 'none',
              color: 'var(--text-secondary)',
              fontSize: '1.3rem',
              cursor: 'pointer',
              padding: '0.2rem 0.5rem'
            }}
          >
            ✕
          </button>
        </div>

        {/* Body Modal (Grid: Preview Canvas Kiri vs Kontrol Kanan) */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: '1fr 340px',
          gap: '1rem',
          padding: '1.25rem',
          overflowY: 'auto',
          flex: 1
        }}>
          {/* Kolom Kiri: Canvas Interaktif dengan Kotak Timemark */}
          <div style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '0.65rem',
            background: '#090d16',
            padding: '0.85rem',
            borderRadius: '8px',
            border: '1px solid var(--border-color)'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontSize: '0.75rem', fontWeight: 700, color: '#38bdf8', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                <span>✥</span> Geser Kotak Timemark Menggunakan Mouse:
              </span>
              <span style={{ fontSize: '0.72rem', background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8', padding: '1px 8px', borderRadius: '4px', fontWeight: 700, fontFamily: 'monospace' }}>
                X: {xPos}px · Y: {yPos}px
              </span>
            </div>

            {/* Container Foto + Overlay Draggable Watermark */}
            <div style={{
              width: '100%',
              height: '380px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              background: '#000000',
              borderRadius: '6px',
              overflow: 'hidden',
              position: 'relative'
            }}>
              {photoUrl ? (
                <div style={{
                  position: 'relative',
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  maxWidth: '100%',
                  maxHeight: '100%'
                }}>
                  <img
                    src={photoUrl}
                    alt="Pratinjau Foto"
                    draggable={false}
                    style={{
                      maxWidth: '100%',
                      maxHeight: '380px',
                      width: 'auto',
                      height: 'auto',
                      objectFit: 'contain',
                      userSelect: 'none',
                      pointerEvents: 'none',
                      display: 'block'
                    }}
                  />

                  {/* Kotak Watermark Draggable */}
                  <div
                    draggable={false}
                    onPointerDown={handlePointerDown}
                    style={{
                      position: 'absolute',
                      top: `${(yPos / 300) * 100}%`,
                      left: `${(xPos / 300) * 100}%`,
                      width: '42%',
                      height: '7%',
                      minHeight: '20px',
                      maxHeight: '30px',
                      border: isDragging ? '2px solid #f59e0b' : '2px solid #38bdf8',
                      background: isDragging ? 'rgba(245, 158, 11, 0.65)' : 'rgba(56, 189, 248, 0.45)',
                      boxShadow: isDragging ? '0 0 16px rgba(245, 158, 11, 0.95)' : '0 0 10px rgba(56, 189, 248, 0.75)',
                      borderRadius: '4px',
                      cursor: isDragging ? 'grabbing' : 'grab',
                      zIndex: 20,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      padding: '0 8px',
                      userSelect: 'none',
                      touchAction: 'none',
                      boxSizing: 'border-box'
                    }}
                    title="✥ Klik & seret kotak ini untuk mengubah letak watermark"
                  >
                    <span style={{
                      fontSize: '9px',
                      fontWeight: 700,
                      color: '#ffffff',
                      textShadow: '0 1px 2px #000',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      pointerEvents: 'none'
                    }}>
                      {dateText || 'Watermark Baru'}
                    </span>
                    <span style={{
                      fontSize: '8px',
                      color: '#ffffff',
                      opacity: 0.9,
                      fontWeight: 700,
                      pointerEvents: 'none',
                      marginLeft: '4px'
                    }}>
                      ✥ {xPos},{yPos}
                    </span>
                  </div>
                </div>
              ) : (
                <div style={{ color: '#64748b', fontSize: '0.8rem' }}>Foto tidak tersedia</div>
              )}
            </div>

            <span style={{ fontSize: '0.7rem', color: '#94a3b8', textAlign: 'center' }}>
              💡 Petunjuk: Tarik kotak biru di atas ke posisi tulisan tanggal pada foto, atau gunakan slider koordinat di sebelah kanan.
            </span>
          </div>

          {/* Kolom Kanan: Pengaturan Presisi Koordinat, Tanggal, & Eksekusi */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            
            {/* Status Pesan */}
            {errorMsg && (
              <div style={{ padding: '0.5rem 0.75rem', background: 'rgba(239, 68, 68, 0.15)', border: '1px solid #ef4444', borderRadius: '6px', color: '#ef4444', fontSize: '0.75rem' }}>
                {errorMsg}
              </div>
            )}
            {successMsg && (
              <div style={{ padding: '0.5rem 0.75rem', background: 'rgba(34, 197, 94, 0.15)', border: '1px solid #22c55e', borderRadius: '6px', color: '#22c55e', fontSize: '0.75rem' }}>
                {successMsg}
              </div>
            )}

            {/* Slider Koordinat Y (Vertikal) */}
            <div style={{ background: 'var(--bg-secondary)', padding: '0.65rem 0.85rem', borderRadius: '6px', border: '1px solid var(--border-color)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                <label style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-secondary)' }}>
                  Posisi Vertikal (Y):
                </label>
                <span style={{ fontSize: '0.75rem', fontWeight: 800, color: 'var(--accent)', fontFamily: 'monospace' }}>
                  {yPos} px
                </span>
              </div>
              <input
                type="range"
                min="0"
                max="280"
                value={yPos}
                onChange={e => setYPos(Number(e.target.value))}
                style={{ width: '100%', cursor: 'pointer' }}
              />
              <div style={{ display: 'flex', gap: '0.3rem', marginTop: '0.35rem' }}>
                <button type="button" onClick={() => setYPos(p => Math.max(0, p - 10))} style={stepperBtnStyle}>-10</button>
                <button type="button" onClick={() => setYPos(p => Math.max(0, p - 1))} style={stepperBtnStyle}>-1</button>
                <button type="button" onClick={() => setYPos(p => Math.min(280, p + 1))} style={stepperBtnStyle}>+1</button>
                <button type="button" onClick={() => setYPos(p => Math.min(280, p + 10))} style={stepperBtnStyle}>+10</button>
              </div>
            </div>

            {/* Slider Koordinat X (Horizontal) */}
            <div style={{ background: 'var(--bg-secondary)', padding: '0.65rem 0.85rem', borderRadius: '6px', border: '1px solid var(--border-color)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.35rem' }}>
                <label style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-secondary)' }}>
                  Posisi Horizontal (X):
                </label>
                <span style={{ fontSize: '0.75rem', fontWeight: 800, color: 'var(--accent)', fontFamily: 'monospace' }}>
                  {xPos} px
                </span>
              </div>
              <input
                type="range"
                min="0"
                max="280"
                value={xPos}
                onChange={e => setXPos(Number(e.target.value))}
                style={{ width: '100%', cursor: 'pointer' }}
              />
              <div style={{ display: 'flex', gap: '0.3rem', marginTop: '0.35rem' }}>
                <button type="button" onClick={() => setXPos(p => Math.max(0, p - 10))} style={stepperBtnStyle}>-10</button>
                <button type="button" onClick={() => setXPos(p => Math.max(0, p - 1))} style={stepperBtnStyle}>-1</button>
                <button type="button" onClick={() => setXPos(p => Math.min(280, p + 1))} style={stepperBtnStyle}>+1</button>
                <button type="button" onClick={() => setXPos(p => Math.min(280, p + 10))} style={stepperBtnStyle}>+10</button>
              </div>
            </div>

            {/* Input Tanggal Watermark */}
            <div>
              <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-secondary)', marginBottom: '0.25rem' }}>
                Teks Watermark:
              </label>
              <input
                type="text"
                value={dateText}
                onChange={e => setDateText(e.target.value)}
                placeholder="Misal: Selasa, Okt 20 2026"
                style={{
                  width: '100%',
                  padding: '0.45rem 0.65rem',
                  fontSize: '0.8rem',
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-color)',
                  borderRadius: '4px'
                }}
              />
            </div>

            {/* Mesin Detektor Watermark */}
            <div>
              <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-secondary)', marginBottom: '0.25rem' }}>
                Metode Mesin Detektor:
              </label>
              <select
                value={detector}
                onChange={e => setDetector(e.target.value)}
                style={{
                  width: '100%',
                  padding: '0.4rem 0.6rem',
                  fontSize: '0.775rem',
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-color)',
                  borderRadius: '4px'
                }}
              >
                <option value="paddle_ocr">LaMa AI (Hapus Teks)</option>
                <option value="google_vision">Google Vision AI (Inpainting Bersih)</option>
                <option value="timpa_tanggal">Timpa Tanggal (OCR + Box)</option>
              </select>
            </div>

            {/* Opsi Hapus Objek/Tanggal Lama di Belakang Posisi Baru */}
            <div style={{
              background: eraseBehindBox ? 'rgba(239, 68, 68, 0.12)' : 'rgba(148, 163, 184, 0.08)',
              padding: '0.55rem 0.85rem',
              borderRadius: '6px',
              border: `1px solid ${eraseBehindBox ? 'rgba(239, 68, 68, 0.4)' : 'rgba(148, 163, 184, 0.25)'}`
            }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer', fontSize: '0.76rem', color: eraseBehindBox ? '#fca5a5' : 'var(--text-primary)', fontWeight: 600 }}>
                <input
                  type="checkbox"
                  checked={eraseBehindBox}
                  onChange={e => setEraseBehindBox(e.target.checked)}
                  style={{ width: '15px', height: '15px', cursor: 'pointer' }}
                />
                🧹 Hapus objek/tulisan lama di belakang tanggal (LaMa AI)
              </label>
            </div>

            {/* Opsi Terapkan ke Seluruh Foto dalam Aset */}
            <div style={{
              background: 'rgba(59, 130, 246, 0.08)',
              padding: '0.65rem 0.85rem',
              borderRadius: '6px',
              border: '1px solid rgba(59, 130, 246, 0.25)'
            }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer', fontSize: '0.775rem', color: 'var(--text-primary)', fontWeight: 600 }}>
                <input
                  type="checkbox"
                  checked={applyToFolder}
                  onChange={e => setApplyToFolder(e.target.checked)}
                  style={{ width: '15px', height: '15px', cursor: 'pointer' }}
                />
                Terapkan ke semua foto aset (0%, 50%, 100%)
              </label>
              <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', display: 'block', marginTop: '0.2rem' }}>
                Semua foto dalam folder aset ini akan menggunakan koordinat Y yang seragam.
              </span>
            </div>

            {/* Tombol Simpan & Terapkan */}
            <button
              type="button"
              onClick={handleSave}
              disabled={saving}
              style={{
                marginTop: 'auto',
                padding: '0.75rem',
                background: saving ? 'var(--bg-secondary)' : '#059669',
                color: '#ffffff',
                border: 'none',
                borderRadius: '6px',
                fontWeight: 700,
                fontSize: '0.85rem',
                cursor: saving ? 'not-allowed' : 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '0.5rem',
                boxShadow: '0 2px 8px rgba(5, 150, 105, 0.35)'
              }}
            >
              <span>{saving ? '⏳' : '💾'}</span>
              <span>{saving ? 'Menyimpan...' : 'Simpan & Ekspor Foto Baru'}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

const stepperBtnStyle = {
  flex: 1,
  padding: '0.2rem 0.3rem',
  fontSize: '0.7rem',
  background: 'var(--bg-primary)',
  color: 'var(--text-primary)',
  border: '1px solid var(--border-color)',
  borderRadius: '3px',
  cursor: 'pointer'
};


// =============================================================================
// Komponen Geser Posisi Timemark Langsung pada Thumbnail Kartu Foto (Draggable Box)
// =============================================================================
function InlineTimemarkBox({
  asset,
  photo,
  photoName,
  targetKey,
  localCoord,
  sourceDir,
  targetDir,
  activeDetector = 'paddle_ocr',
  lastTimemarkPos,
  writeLocks,
  onPosChange,
  onSaved,
  onOpenModal
}) {
  const boxRef = useRef(null);
  const meta = photo?.outputMeta || photo?.meta || {};
  const isValidCoord = (n) => typeof n === 'number' && !isNaN(n) && n >= 0 && n <= 295;

  const validMetaX = (meta.xPos !== undefined && meta.xPos !== null) ? Number(meta.xPos) : null;
  const validMetaY = (meta.yPos !== undefined && meta.yPos !== null) ? Number(meta.yPos) : null;

  const initialX = isValidCoord(localCoord?.x) ? localCoord.x : (isValidCoord(validMetaX) ? validMetaX : 14);
  const initialY = isValidCoord(localCoord?.y) ? localCoord.y : (isValidCoord(validMetaY) ? validMetaY : 220);

  const [pos, setPos] = useState({ x: initialX, y: initialY });
  const [dragging, setDragging] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);
  const savingRef = useRef(false); // cegah simpan drag bertumpuk pada foto yang sama

  useEffect(() => {
    let nextPos;
    if (isValidCoord(localCoord?.x) && isValidCoord(localCoord?.y)) {
      nextPos = { x: localCoord.x, y: localCoord.y };
    } else {
      const curMeta = photo?.outputMeta || photo?.meta || {};
      const curX = (curMeta.xPos !== undefined && curMeta.xPos !== null) ? Number(curMeta.xPos) : null;
      const curY = (curMeta.yPos !== undefined && curMeta.yPos !== null) ? Number(curMeta.yPos) : null;
      if (isValidCoord(curX) && isValidCoord(curY)) {
        nextPos = { x: curX, y: curY };
      } else if (!isValidCoord(pos.x) || !isValidCoord(pos.y)) {
        nextPos = { x: 14, y: 220 };
      } else {
        nextPos = pos;
      }
    }
    setPos(nextPos);
    if (boxRef.current) {
      boxRef.current.style.left = `${(nextPos.x / 300) * 100}%`;
      boxRef.current.style.top = `${(nextPos.y / 300) * 100}%`;
    }
  }, [localCoord?.x, localCoord?.y, localCoord?.ts, photo?.outputMeta?.xPos, photo?.outputMeta?.yPos, photo?.meta?.xPos, photo?.meta?.yPos]);

  const handlePointerDown = (e) => {
    if (e.button !== 0 && e.pointerType === 'mouse') return;
    const lockKey = normalizePathKey(targetKey || `${asset.relDir}/${photoName}`);
    if (savingRef.current) return;
    if (writeLocks?.current?.has(lockKey)) return; // foto sedang ditulis aksi lain
    e.stopPropagation();
    e.preventDefault();

    const boxEl = boxRef.current || e.currentTarget;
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
      if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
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

      const previousPos = { x: pos.x, y: pos.y };
      setPos({ x: lastNormX, y: lastNormY });
      if (boxRef.current) {
        boxRef.current.style.left = `${(lastNormX / 300) * 100}%`;
        boxRef.current.style.top = `${(lastNormY / 300) * 100}%`;
      }
      if (onPosChange) {
        onPosChange(targetKey, { x: lastNormX, y: lastNormY });
      }

      const dateText = meta.dateText || asset.targetDateText || '';
      if (writeLocks?.current?.has(lockKey)) {
        // Aksi tulis lain mulai saat drag berjalan: batalkan tanpa POST bertumpuk.
        setPos(previousPos);
        if (boxRef.current) {
          boxRef.current.style.left = `${(previousPos.x / 300) * 100}%`;
          boxRef.current.style.top = `${(previousPos.y / 300) * 100}%`;
        }
        if (onPosChange) onPosChange(targetKey, previousPos);
        return;
      }
      writeLocks?.current?.set(lockKey, 'save');
      savingRef.current = true;
      setSaving(true);
      try {
        const rawRelPath = targetKey || `${asset.relDir}/${photoName}`;
        const res = await fetch('/api/timemark/manual-edit', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            sourceDir,
            targetDir,
            rawRelPath,
            archive: true,
            dateText,
            yPos: lastNormY,
            xPos: lastNormX,
            applyToFolder: false,
            detector: activeDetector,
            saveOnly: true,
            bakeStamp: false
          })
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          throw new Error(data.error || 'Gagal menyimpan posisi timemark');
        }
        setSavedFlash(true);
        setTimeout(() => setSavedFlash(false), 1200);
        // Tidak scan ulang: kirim metadata dari respons agar kartu memakai koordinat tersimpan.
        if (onSaved) {
          onSaved({
            ok: true,
            targetKey: rawRelPath,
            xPos: lastNormX,
            yPos: lastNormY,
            dateText,
            sourceDir,
            targetDir,
            response: data
          });
        }
      } catch (err) {
        console.error('Error saving inline box pos:', err);
        // Posisi gagal disimpan harus kembali ke koordinat tersimpan, bukan tampil sebagai sukses.
        setSavedFlash(false);
        setPos(previousPos);
        if (boxRef.current) {
          boxRef.current.style.left = `${(previousPos.x / 300) * 100}%`;
          boxRef.current.style.top = `${(previousPos.y / 300) * 100}%`;
        }
        if (onPosChange) onPosChange(targetKey, previousPos);
        if (onSaved) onSaved({ ok: false, targetKey, sourceDir, targetDir });
      } finally {
        savingRef.current = false;
        setSaving(false);
        writeLocks?.current?.delete(lockKey);
      }
    };

    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', onPointerUp);
    window.addEventListener('pointercancel', onPointerUp);
  };

  const displayText = meta.dateText || asset.targetDateText || 'Terupdate';

  // Jika tanggal sudah dibakar ke JPG fisik, kotak pratinjau virtual tidak perlu tampil.
  if (Boolean(meta?.baked)) return null;

  return (
    <div
      ref={boxRef}
      className="inline-timemark-box"
      draggable={false}
      onDragStart={(e) => { e.preventDefault(); e.stopPropagation(); }}
      onPointerDown={handlePointerDown}
      title="Tahan dan geser untuk memindahkan posisi timemark di foto, atau klik untuk edit presisi"
      style={{
        position: 'absolute',
        top: `${(pos.y / 300) * 100}%`,
        left: `${(pos.x / 300) * 100}%`,
        minWidth: '32%',
        width: 'fit-content',
        maxWidth: '92%',
        height: 'auto',
        minHeight: '14px',
        border: dragging ? '1.5px solid #f0883e' : saving ? '1.5px solid #eab308' : savedFlash ? '1.5px solid #22c55e' : '1.5px solid #10b981',
        background: dragging ? 'rgba(240, 136, 62, 0.5)' : saving ? 'rgba(234, 179, 8, 0.45)' : savedFlash ? 'rgba(34, 197, 94, 0.4)' : 'rgba(16, 185, 129, 0.22)',
        boxShadow: dragging ? '0 0 10px rgba(240, 136, 62, 0.95)' : savedFlash ? '0 0 10px rgba(34, 197, 94, 0.95)' : '0 0 6px rgba(16, 185, 129, 0.6)',
        color: '#ffffff',
        padding: '1px 4px',
        borderRadius: '3px',
        cursor: dragging ? 'grabbing' : 'grab',
        zIndex: 25,
        display: 'flex',
        alignItems: 'flex-start',
        justifyContent: 'flex-start',
        userSelect: 'none',
        touchAction: 'none',
        boxSizing: 'border-box',
        overflow: 'hidden'
      }}
    >
      <span style={{
        fontFamily: '"Roboto", "Segoe UI", sans-serif',
        fontSize: 'clamp(9px, calc(7px + 0.2vw), 12px)',
        fontWeight: 700,
        color: '#ffffff',
        textShadow: '0 1px 2px rgba(0,0,0,0.95), 0 0 1.5px #000',
        lineHeight: 1.15,
        letterSpacing: '0.1px',
        whiteSpace: 'nowrap',
        overflow: 'hidden',
        textOverflow: 'ellipsis',
        pointerEvents: 'none'
      }}>
        {saving ? '⏳ Menyimpan...' : displayText}
      </span>
    </div>
  );
}

// Komponen Utama: BatchDateEditorPanel (Format Kartu 3x2)
// =============================================================================
export default function BatchDateEditorPanel({ defaultSourceDir = '', isActive = true, onProgress }) {
  // Folder states
  const [sourceDir, setSourceDir] = useState(defaultSourceDir || '');
  const [customTargetDir, setTargetDir] = useState('');
  const defaultTargetFor = (source) => {
    const path = source.trim().replace(/[\\/]+$/, '');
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

  // Assets and gallery data
  const [assets, setAssets] = useState([]);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState(null);

  // Selection state
  const [selectedFolderRels, setSelectedFolderRels] = useState(new Set());

  // Date & Time input state
  const todayStr = new Date().toISOString().split('T')[0];
  const [inputDate, setInputDate] = useState(todayStr);
  const [dateText, setDateText] = useState(() => formatDateIndo(todayStr));
  const [timeMode, setTimeMode] = useState('auto'); // 'auto' (Step 4 06:00-18:00) | 'fixed' | 'none'
  const [startTime, setStartTime] = useState('06:00');
  const [intervalMinutes, setIntervalMinutes] = useState(10);
  const [detector, setDetector] = useState('paddle_ocr'); // 'paddle_ocr' (LaMa GPU) | 'timpa_tanggal' | 'google_vision'

  // Filter states
  const [selectedStation, setSelectedStation] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedStatus, setSelectedStatus] = useState(''); // '' | 'ocrfailed'

  // UI View Size & Fullscreen Preview & Interactive Modal
  const [cardSize, setCardSize] = useState('besar'); // 'standar' (220px) | 'besar' (300px) | 'ekstra' (380px)
  const [previewPhoto, setPreviewPhoto] = useState(null); // { url, name, title }
  const [editingModal, setEditingModal] = useState(null); // { asset, photo }
  const [photoViewOverrides, setPhotoViewOverrides] = useState({}); // { [coordKey]: 'edited' | 'raw' }
  const [erasingKeys, setErasingKeys] = useState({}); // { [coordKey]: true } foto yang sedang dihapus (bisa bersamaan)
  const setErasingFor = (tKey, on) => {
    setErasingKeys(prev => {
      if (Boolean(prev[tKey]) === on) return prev;
      const next = { ...prev };
      if (on) next[tKey] = true;
      else delete next[tKey];
      return next;
    });
  };

  // Peta Koordinat Lokal Per-Foto Terkunci (Mencegah Foto 0 Terpengaruh Foto 50/100)
  const [photoCoordsMap, setPhotoCoordsMap] = useState({});
  // Sumber kebenaran lokal dengan waktu simpan; dipakai agar respons refresh lama tidak menimpa drag yang lebih baru.
  const localPhotoUpdatesRef = useRef({}); // { [key]: { x, y, ts, dateText?, meta?, outputUrl?, cleanUrl? } }
  // Kunci tulis per foto (path -> 'save' | 'erase'): cegah Hapus ganda dan simpan drag/modal bertumpuk.
  const photoWriteLocksRef = useRef(new Map());

  const updatePhotoLocalPos = (tKey, coords) => {
    if (!tKey || !coords) return;
    const norm = tKey.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
    const upd = { ...coords, ts: Date.now() };
    localPhotoUpdatesRef.current[tKey] = upd;
    localPhotoUpdatesRef.current[norm] = upd;
    setPhotoCoordsMap(prev => ({
      ...prev,
      [tKey]: { ...coords, ts: upd.ts },
      [norm]: { ...coords, ts: upd.ts }
    }));
  };

  // Guard race: identitas galeri aktif dan nomor permintaan terbaru.
  const galleryIdentityRef = useRef(`${sourceDir}|||${targetDir}`);
  useEffect(() => {
    galleryIdentityRef.current = `${sourceDir}|||${targetDir}`;
  }, [sourceDir, targetDir]);
  const gallerySeqRef = useRef(0); // semua pembaruan isi galeri
  const scanSeqRef = useRef(0); // hanya scan eksplisit yang menguasai state loading

  const normalizeRel = normalizePathKey;

  // Gabungkan pembaruan lokal satu foto (drag/Hapus) ke objek foto dari galeri.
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
    // Bedakan properti tidak diberikan (pertahankan nilai kartu) vs eksplisit null dari server.
    if ('outputUrl' in upd) {
      next.outputUrl = upd.outputUrl || null;
      if (upd.outputUrl) next.hasOutput = true;
    }
    if ('cleanUrl' in upd) next.cleanUrl = upd.cleanUrl || null;
    if ('hasClean' in upd) next.hasClean = Boolean(upd.hasClean);
    return next;
  };

  // Drag sukses: gabungkan metadata satu foto dari respons tanpa scan ulang atau reset halaman.
  const applyInlineSaveResult = (result) => {
    if (!result) return;
    if (result.sourceDir !== undefined &&
        `${result.sourceDir}|||${result.targetDir}` !== galleryIdentityRef.current) {
      return; // folder berganti ketika simpan masih berjalan
    }
    if (!result.ok) {
      setFeedback({ type: 'error', text: 'Gagal menyimpan posisi timemark. Posisi belum tersimpan.' });
      return;
    }
    const parts = normalizeRel(result.targetKey).split('/').filter(Boolean);
    const fname = parts[parts.length - 1];
    const relDir = parts.slice(0, -1).join('/');
    if (!fname) return;
    const respMeta = (result.response && result.response.meta && result.response.meta[fname]) || {};
    const xPos = Number.isFinite(Number(result.xPos)) ? Number(result.xPos) : null;
    const yPos = Number.isFinite(Number(result.yPos)) ? Number(result.yPos) : null;
    const resp = result.response || {};
    const upd = {
      ts: Date.now(),
      meta: respMeta,
      updatedAt: respMeta.updatedAt,
      ...(xPos !== null ? { x: xPos } : {}),
      ...(yPos !== null ? { y: yPos } : {}),
      ...(result.dateText ? { dateText: result.dateText } : {}),
      // Hanya bawa properti yang benar-benar ada di respons; nilai null tetap dihormati.
      ...('outputUrl' in resp ? { outputUrl: resp.outputUrl } : {}),
      ...('cleanUrl' in resp ? { cleanUrl: resp.cleanUrl } : {}),
      ...('hasClean' in resp ? { hasClean: resp.hasClean } : {}),
      ...('baked' in resp ? { baked: resp.baked } : {})
    };
    localPhotoUpdatesRef.current[`${relDir}/${fname}`] = upd;
    setAssets(prev => prev.map(a => {
      if (normalizeRel(a.relDir) !== relDir) return a;
      return {
        ...a,
        photos: (a.photos || []).map(p => (p.name === fname ? applyPhotoUpdate(p, upd) : p))
      };
    }));
  };

  // Sticky Preserved Coordinates across cards (Hanya simpan jika koordinat valid di pojok kiri bawah)
  const [lastTimemarkPos, setLastTimemarkPos] = useState(() => {
    try {
      const raw = localStorage.getItem('sintelis_last_timemark_pos');
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed.x === 'number' && typeof parsed.y === 'number' && parsed.x >= 0 && parsed.x <= 295 && parsed.y >= 0 && parsed.y <= 295) {
          return parsed;
        }
      }
      return { x: 14, y: 220 };
    } catch {
      return { x: 14, y: 220 };
    }
  });

  const updateLastTimemarkPos = (newPos) => {
    if (!newPos || typeof newPos.x !== 'number' || typeof newPos.y !== 'number') return;
    setLastTimemarkPos(newPos);
    try {
      if (newPos.x >= 0 && newPos.x <= 295 && newPos.y >= 0 && newPos.y <= 295) {
        localStorage.setItem('sintelis_last_timemark_pos', JSON.stringify(newPos));
      }
    } catch {}
  };

  // Processing state
  const [processing, setProcessing] = useState(false);
  const [progressMsg, setProgressMsg] = useState('');
  const [batchProgress, setBatchProgress] = useState({ done: 0, total: 0, phase: 'idle' });

  // Update dateText when inputDate changes
  const handleDateInputChange = (e) => {
    const val = e.target.value;
    setInputDate(val);
    setDateText(formatDateIndo(val));
  };

  // Pick folder dialog helper
  const handlePickFolder = async (setter, isSource = false) => {
    try {
      const res = await fetch('/api/select-folder', { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        const chosen = data.path || data.folder;
        if (chosen) {
          setter(chosen);
          if (isSource) {
            manualSourceRef.current = true;
            const chosenTarget = customTargetDir || defaultTargetFor(chosen);
            lastAutoScanRef.current = `${chosen}|${chosenTarget}`;
            fetchPhotos(chosen, chosenTarget);
          } else {
            lastAutoScanRef.current = `${sourceDir}|${chosen}`;
            fetchPhotos(sourceDir, chosen);
          }
        }
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Gagal membuka dialog folder: ' + err.message });
    }
  };

  // Fetch photos from sourceDir with deep=1 and targetFolder parameter
  const fetchPhotos = async (dirToFetch, targetDirToFetch, forceRefresh = false) => {
    const dir = dirToFetch ?? sourceDir;
    const tDir = targetDirToFetch ?? targetDir;

    if (!dir || !dir.trim()) {
      setFeedback({ type: 'error', text: 'Harap masukkan jalur folder sumber foto.' });
      return;
    }
    const gSeq = ++gallerySeqRef.current;
    const sSeq = ++scanSeqRef.current;
    setLoading(true);
    setFeedback(null);
    try {
      const targetParam = tDir ? `&targetFolder=${encodeURIComponent(tDir.trim())}` : '';
      const refreshParam = forceRefresh ? '&refresh=1' : '';
      const res = await fetch(`/api/timemark/photos?folder=${encodeURIComponent(dir.trim())}&deep=1&archive=1${targetParam}${refreshParam}`);
      const data = await res.json();
      if (gSeq !== gallerySeqRef.current) return; // scan lama tidak boleh menimpa folder baru
      if (res.ok) {
        if (data.resolvedPath && data.resolvedPath !== dir) {
          setSourceDir(data.resolvedPath);
          if (!customTargetDir && tDir === defaultTargetFor(dir) && tDir !== defaultTargetFor(data.resolvedPath)) {
            return await fetchPhotos(data.resolvedPath, defaultTargetFor(data.resolvedPath), forceRefresh);
          }
        }
        const assetList = data.assets || [];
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

  // Segarkan hasil simpan modal tanpa melepas galeri dari kontainer gulir.
  // Galeri lama dipertahankan bila refresh gagal; halaman aktif tidak di-reset.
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
      if (gSeq !== gallerySeqRef.current) return; // folder/scan baru sudah berjalan
      if (`${dir}|||${tDir}` !== galleryIdentityRef.current) return; // folder berganti saat refresh berjalan
      if (!res.ok) {
        setFeedback({ type: 'error', text: data.error || 'Gagal menyegarkan galeri setelah menyimpan.' });
        return; // pertahankan galeri lama
      }
      // Hanya update lokal yang lebih baru dari awal refresh yang boleh menang.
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

  // Pindai otomatis hanya saat panel terlihat dan hanya bila belum ada pilihan
  // manual mandiri; folder yang dipilih use tidak boleh dikembalikan ke default.
  const effectiveAutoSource = manualSourceRef.current ? sourceDir : defaultSourceDir;
  useEffect(() => {
    if (!isActive) return;
    const key = `${effectiveAutoSource}|${targetDir}`;
    if (lastAutoScanRef.current === key) return;
    lastAutoScanRef.current = key;
    if (effectiveAutoSource) fetchPhotos(effectiveAutoSource, targetDir);
  }, [isActive, effectiveAutoSource, targetDir]);

  // Unique lists for filters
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

  // Filtered assets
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

  // Pagination states for high-performance gallery rendering
  const [pageSize, setPageSize] = useState(15);
  const [currentPage, setCurrentPage] = useState(1);

  useEffect(() => {
    setCurrentPage(1);
  }, [selectedStation, selectedCategory, searchQuery]);

  const totalPages = Math.ceil(filteredAssets.length / (pageSize || 1)) || 1;

  // Batasi halaman bila hasil filter/refresh menyusut (termasuk perubahan status OCR).
  useEffect(() => {
    setCurrentPage(p => Math.min(p, totalPages));
  }, [totalPages]);

  const paginatedAssets = useMemo(() => {
    if (pageSize === 0) return filteredAssets;
    const start = (currentPage - 1) * pageSize;
    return filteredAssets.slice(start, start + pageSize);
  }, [filteredAssets, currentPage, pageSize]);

  // Unique identifier for selection: prefer relDir or absPath
  const getAssetKey = (a) => a.absPath || a.relDir;

  // Toggle selection for a single folder asset
  const toggleFolderSelection = (key) => {
    setSelectedFolderRels(prev => {
      const next = new Set(prev);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.add(key);
      }
      return next;
    });
  };

  // Select all currently filtered folders
  const handleSelectAllFiltered = () => {
    setSelectedFolderRels(prev => {
      const next = new Set(prev);
      filteredAssets.forEach(a => next.add(getAssetKey(a)));
      return next;
    });
  };

  // Deselect all
  const handleDeselectAll = () => {
    setSelectedFolderRels(new Set());
  };

  // Map of selected folder objects
  const selectedFoldersList = useMemo(() => {
    return assets.filter(a => selectedFolderRels.has(getAssetKey(a)));
  }, [assets, selectedFolderRels]);

  // Total count of photos across selected folders
  const totalSelectedPhotos = useMemo(() => {
    return selectedFoldersList.reduce((sum, a) => sum + (a.photos?.length || 0), 0);
  }, [selectedFoldersList]);

  // Indikator proses per-kartu (tombol header: Proses Timemark & Tempel Tanggal)
  const [processingRel, setProcessingRel] = useState(null);
  const [bakingRel, setBakingRel] = useState(null);
  const [batchBaking, setBatchBaking] = useState(false);

  // Helper tunggal eksekusi /api/timemark/batch-update-date untuk daftar folder aset.
  // Dipakai bersama oleh handleExecuteBatchUpdate (banyak folder) & handleProcessSingleAsset (1 kartu).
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
        setBatchProgress({ done: 0, total: data.total || totalPhotos, phase: 'starting_daemon' });
        setProgressMsg(`${scopeLabel}⏳ Menyiapkan backend AI...`);
        let finished = false;
        while (!finished) {
          await new Promise(r => setTimeout(r, 700));
          const stRes = await fetch('/api/timemark/batch-date-status');
          if (!stRes.ok) continue;
          const st = await stRes.json();
          const phase = st.phase || 'processing';
          const backend = st.resident || {};
          const bp = backend.phase;
          // Label mengikuti bukti backend dari health sesi, bukan klaim GPU.
          const tag = phase === 'starting_daemon'
            ? (bp === 'warming_up' ? '⏳ Memanaskan model AI' : '⏳ Menyiapkan worker AI')
            : (bp === 'cuda' ? '⚡ CUDA aktif' : bp === 'cpu' ? '⚡ CPU aktif'
              : (bp === 'unavailable' || bp === 'failed') ? '⚠️ Fallback lokal'
              : '⏳ Menyiapkan backend AI');
          const reuse = backend.reused && phase !== 'starting_daemon' ? '♻️ ' : '';
          setBatchProgress({ done: st.done || 0, total: st.total || totalPhotos, phase });
          setProgressMsg(`${scopeLabel}${reuse}${tag}: ${st.done || 0} / ${st.total || totalPhotos} foto (${st.currentFolder || '...'})`);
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
            if (st.phase === 'error' || st.error) {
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
        setFeedback({
          type: 'error',
          text: data.error || 'Gagal memproses pembaruan tanggal pada beberapa foto.'
        });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Terjadi kesalahan sistem: ' + err.message });
    } finally {
      setProcessing(false);
      setProgressMsg('');
      if (typeof onProgress === 'function') {
        onProgress('timemark_batch', { running: false, current: 0, total: 0, percentage: 0 });
      }
    }
  };

  // Execute Batch Update Date (semua folder tercentang)
  const handleExecuteBatchUpdate = () => {
    if (selectedFoldersList.length === 0) {
      setFeedback({ type: 'error', text: 'Belum ada folder aset yang dicentang.' });
      return;
    }
    return runBatchUpdateForFolders(selectedFoldersList);
  };

  // Proses Timemark untuk 1 kartu aset saja (tombol header kartu gaya Galeri)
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

  // Tempel Tanggal ke file fisik JPG (bake virtual overlay) untuk 1 kartu aset
  const handleBakeStampAsset = async (asset) => {
    if (!asset) return;
    const key = getAssetKey(asset);
    setBakingRel(key);
    try {
      const res = await fetch('/api/timemark/bake-stamp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          archive: true,
          sourceDir,
          targetDir,
          assetRelPaths: [asset.relDir]
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        await fetchPhotos(sourceDir, targetDir, true);
        if (Number(data.stampedCount || 0) > 0) {
          setFeedback({
            type: 'success',
            text: data.message || `💾 Tanggal berhasil ditempel ke JPG fisik (${asset.detail || asset.identifier}).`
          });
        } else {
          setFeedback({
            type: 'error',
            text: data.message || `Tidak ada foto yang tertempel pada ${asset.detail || asset.identifier}.`
          });
        }
      } else {
        setFeedback({ type: 'error', text: data.error || 'Gagal menempelkan tanggal ke JPG fisik.' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat tempel tanggal: ' + err.message });
    } finally {
      setBakingRel(null);
    }
  };

  // Tempel tanggal ke JPG fisik untuk SEMUA folder yang dicentang sekaligus
  const handleBakeStampBatch = async () => {
    if (!sourceDir || !targetDir) {
      setFeedback({ type: 'error', text: 'Folder sumber & tujuan wajib diisi sebelum menempel tanggal.' });
      return;
    }
    if (selectedFoldersList.length === 0) {
      setFeedback({ type: 'error', text: 'Pilih minimal 1 folder untuk ditempel tanggalnya.' });
      return;
    }
    setBatchBaking(true);
    try {
      const res = await fetch('/api/timemark/bake-stamp', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          archive: true,
          sourceDir,
          targetDir,
          assetRelPaths: selectedFoldersList.map(a => a.relDir)
        })
      });
      const data = await res.json();
      if (res.ok && data.ok) {
        await fetchPhotos(sourceDir, targetDir, true);
        if (Number(data.stampedCount || 0) > 0) {
          setFeedback({
            type: 'success',
            text: data.message || `🔥 Tanggal berhasil ditempel ke ${data.stampedCount} foto JPG fisik.`
          });
        } else {
          setFeedback({
            type: 'error',
            text: data.message || 'Tidak ada foto yang tertempel. Proses folder terpilih terlebih dahulu.'
          });
        }
      } else {
        setFeedback({ type: 'error', text: data.error || 'Gagal menempelkan tanggal ke JPG fisik (batch).' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat tempel tanggal (batch): ' + err.message });
    } finally {
      setBatchBaking(false);
    }
  };

  // Hapus objek/tanggal lama di belakang posisi kotak langsung dari kartu per foto (LaMa GPU).
  // Hasil diterapkan per foto dari respons API: tanpa scan galeri, halaman/gulir/filter tetap.
  const handleEraseBehindCard = async (asset, photo) => {
    if (!sourceDir || !targetDir) return;
    const tKey = `${asset.relDir}/${photo.name}`;
    const lockKey = normalizeRel(tKey);
    const lockOwner = photoWriteLocksRef.current.get(lockKey);
    if (lockOwner === 'erase') return; // cegah POST Hapus ganda
    if (lockOwner) {
      setFeedback({ type: 'error', text: 'Foto ini sedang menyimpan perubahan lain. Tunggu sebentar lalu coba lagi.' });
      return;
    }
    const identity = `${sourceDir}|||${targetDir}`;
    const localCoord = photoCoordsMap[tKey];
    const meta = photo.outputMeta || photo.meta || {};
    const xPos = localCoord?.x ?? meta.xPos ?? 14;
    const yPos = localCoord?.y ?? meta.yPos ?? 220;
    const effText = meta.dateText || dateText || '';
    photoWriteLocksRef.current.set(lockKey, 'erase');
    setErasingFor(tKey, true);
    try {
      const res = await fetch('/api/timemark/manual-edit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sourceDir,
          targetDir,
          rawRelPath: tKey,
          archive: true,
          dateText: effText,
          xPos: Number(xPos),
          yPos: Number(yPos),
          applyToFolder: false,
          detector: 'paddle_ocr',
          eraseBehindBox: true,
          bakeStamp: false,
        })
      });
      const data = await res.json();
      if (identity !== galleryIdentityRef.current) return; // folder berganti saat POST tertunda
      if (res.ok && data.ok) {
        const parts = lockKey.split('/').filter(Boolean);
        const fname = parts[parts.length - 1];
        const relDir = parts.slice(0, -1).join('/');
        if (!fname) return;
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
        localPhotoUpdatesRef.current[`${relDir}/${fname}`] = upd;
        setAssets(prev => prev.map(a => {
          if (normalizeRel(a.relDir) !== relDir) return a;
          return {
            ...a,
            photos: (a.photos || []).map(p => (p.name === fname ? applyPhotoUpdate(p, upd) : p))
          };
        }));
        setFeedback({ type: 'success', text: `🧹 Berhasil menghapus area belakang tanggal pada ${asset.detail || asset.identifier}/${photo.name}!` });
      } else {
        setFeedback({ type: 'error', text: data.error || 'Gagal menghapus area tanggal.' });
      }
    } catch (err) {
      if (identity === galleryIdentityRef.current) {
        setFeedback({ type: 'error', text: 'Galat hapus LaMa GPU: ' + err.message });
      }
    } finally {
      if (photoWriteLocksRef.current.get(lockKey) === 'erase') photoWriteLocksRef.current.delete(lockKey);
      setErasingFor(tKey, false);
    }
  };

  const sizeConfig = {
    standar: { imgHeight: '200px' },
    besar: { imgHeight: '260px' },
    ekstra: { imgHeight: '340px' }
  }[cardSize] || { imgHeight: '260px' };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', width: '100%', gap: '0.75rem', overflow: 'hidden' }}>
      
      {/* 1. Bar Konfigurasi Folder (Sumber & Tujuan) */}
      <div style={{
        background: 'var(--bg-card)',
        border: '1px solid var(--border-color)',
        borderRadius: '8px',
        padding: '0.85rem 1rem',
        display: 'grid',
        gridTemplateColumns: '1fr 1fr auto',
        gap: '1rem',
        alignItems: 'end'
      }}>
        {/* Folder Sumber */}
        <div>
          <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '0.35rem' }}>
            📁 Folder Sumber Foto (termasuk subfolder)*
          </label>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <input
              type="text"
              placeholder="Pilih folder foto sumber..."
              value={sourceDir}
              disabled={loading || processing}
              onChange={e => { setSourceDir(e.target.value); setAssets([]); }}
              onKeyDown={e => { if (e.key === 'Enter') fetchPhotos(); }}
              style={{
                flex: 1,
                padding: '0.45rem 0.65rem',
                background: 'var(--bg-secondary)',
                border: '1px solid var(--border-color)',
                borderRadius: '6px',
                color: 'var(--text-primary)',
                fontSize: '0.825rem'
              }}
            />
            <button
              type="button"
              disabled={loading || processing}
              onClick={() => handlePickFolder(setSourceDir, true)}
              style={{
                padding: '0.45rem 0.85rem',
                background: 'var(--accent)',
                color: '#fff',
                border: 'none',
                borderRadius: '6px',
                cursor: 'pointer',
                fontWeight: 600,
                fontSize: '0.8rem',
                whiteSpace: 'nowrap'
              }}
            >
              Pilih...
            </button>
          </div>
        </div>

        {/* Folder Tujuan */}
        <div>
          <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '0.35rem' }}>
            💾 Folder Tujuan (struktur sama dengan sumber)*
          </label>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <input
              type="text"
              placeholder="Pilih folder tujuan penyimpanan..."
              value={targetDir}
              disabled={loading || processing}
              onChange={e => { setTargetDir(e.target.value); setAssets([]); }}
              onKeyDown={e => { if (e.key === 'Enter') fetchPhotos(); }}
              style={{
                flex: 1,
                padding: '0.45rem 0.65rem',
                background: 'var(--bg-secondary)',
                border: '1px solid var(--border-color)',
                borderRadius: '6px',
                color: 'var(--text-primary)',
                fontSize: '0.825rem'
              }}
            />
            <button
              type="button"
              disabled={loading || processing}
              onClick={() => handlePickFolder(setTargetDir, false)}
              style={{
                padding: '0.45rem 0.85rem',
                background: 'var(--accent)',
                color: '#fff',
                border: 'none',
                borderRadius: '6px',
                cursor: 'pointer',
                fontWeight: 600,
                fontSize: '0.8rem',
                whiteSpace: 'nowrap'
              }}
            >
              Pilih...
            </button>
          </div>
        </div>

        {/* Tombol Reload / Scan & Refresh */}
        <div style={{ display: 'flex', gap: '0.45rem', alignItems: 'center' }}>
          <button
            type="button"
            onClick={() => fetchPhotos(sourceDir, targetDir, true)}
            disabled={loading || !sourceDir}
            style={{
              padding: '0.5rem 0.9rem',
              background: loading ? 'var(--bg-secondary)' : 'var(--accent)',
              color: '#fff',
              border: 'none',
              borderRadius: '6px',
              cursor: loading || !sourceDir ? 'not-allowed' : 'pointer',
              fontWeight: 600,
              fontSize: '0.825rem',
              display: 'flex',
              alignItems: 'center',
              gap: '0.4rem',
              height: '34px'
            }}
          >
            <span>{loading ? '⏳' : '📂'}</span> {loading ? 'Memindai...' : 'Scan Subfolder'}
          </button>
          <button
            type="button"
            onClick={() => fetchPhotos(sourceDir, targetDir, true)}
            disabled={loading || !sourceDir}
            style={{
              padding: '0.5rem 0.85rem',
              background: loading ? 'var(--bg-secondary)' : 'rgba(16, 185, 129, 0.16)',
              color: loading ? 'var(--text-secondary)' : '#34d399',
              border: '1px solid rgba(16, 185, 129, 0.4)',
              borderRadius: '6px',
              cursor: loading || !sourceDir ? 'not-allowed' : 'pointer',
              fontWeight: 600,
              fontSize: '0.825rem',
              display: 'flex',
              alignItems: 'center',
              gap: '0.35rem',
              height: '34px'
            }}
            title="Muat ulang daftar foto & output terbaru dari disk (lewati cache)"
          >
            <span>🔄</span> Refresh
          </button>
        </div>
      </div>

      {/* Feedback Alert */}
      {feedback && (
        <div style={{
          padding: '0.65rem 1rem',
          borderRadius: '6px',
          fontSize: '0.85rem',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          background: feedback.type === 'error' ? 'rgba(239, 68, 68, 0.15)' : 'rgba(34, 197, 94, 0.15)',
          color: feedback.type === 'error' ? '#ef4444' : '#22c55e',
          border: `1px solid ${feedback.type === 'error' ? '#ef4444' : '#22c55e'}`
        }}>
          <span>{feedback.text}</span>
          <button
            type="button"
            onClick={() => setFeedback(null)}
            style={{ background: 'none', border: 'none', color: 'inherit', cursor: 'pointer', fontWeight: 'bold' }}
          >
            ✕
          </button>
        </div>
      )}

      {/* 2. Main Content Split: Left (Gallery with 3x2 Folder Cards) vs Right (Execution Side Panel) */}
      <div style={{ display: 'flex', gap: '1rem', flex: 1, minHeight: 0, overflow: 'hidden' }}>
        
        {/* KOLOM KIRI: Galeri Folder Aset 3x2 (72% - 75%) */}
        <div style={{
          flex: '1 1 70%',
          display: 'flex',
          flexDirection: 'column',
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
          borderRadius: '8px',
          overflow: 'hidden'
        }}>
          
          {/* Toolbar Filter & Batch Select */}
          <div style={{
            padding: '0.65rem 0.85rem',
            background: 'var(--bg-secondary)',
            borderBottom: '1px solid var(--border-color)',
            display: 'flex',
            flexWrap: 'wrap',
            gap: '0.5rem',
            alignItems: 'center',
            justifyContent: 'space-between'
          }}>
            <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
              <span style={{ fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-secondary)' }}>Filter:</span>
              
              {/* Stasiun Dropdown */}
              <select
                value={selectedStation}
                onChange={e => setSelectedStation(e.target.value)}
                style={{
                  padding: '0.35rem 0.6rem',
                  fontSize: '0.8rem',
                  background: 'var(--bg-primary)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-color)',
                  borderRadius: '4px'
                }}
              >
                <option value="">Semua Stasiun</option>
                {uniqueStations.map(stn => (
                  <option key={stn} value={stn}>{stn}</option>
                ))}
              </select>

              {/* Kategori Dropdown */}
              <select
                value={selectedCategory}
                onChange={e => setSelectedCategory(e.target.value)}
                style={{
                  padding: '0.35rem 0.6rem',
                  fontSize: '0.8rem',
                  background: 'var(--bg-primary)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-color)',
                  borderRadius: '4px'
                }}
              >
                <option value="">Semua Kategori</option>
                {uniqueCategories.map(cat => (
                  <option key={cat.key} value={cat.key}>{cat.label}</option>
                ))}
              </select>

              {/* Search Query */}
              <input
                type="text"
                placeholder="Cari aset / subfolder..."
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
                style={{
                  padding: '0.35rem 0.6rem',
                  fontSize: '0.8rem',
                  background: 'var(--bg-primary)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-color)',
                  borderRadius: '4px',
                  width: '160px'
                }}
              />

              {/* Filter Status (Gagal Ocr) */}
              <select
                value={selectedStatus}
                onChange={e => setSelectedStatus(e.target.value)}
                style={{ padding: '0.35rem 0.6rem', fontSize: '0.8rem', background: 'var(--bg-primary)', color: 'var(--text-primary)', border: '1px solid var(--border-color)', borderRadius: '4px' }}
              >
                <option value="">Semua Status</option>
                <option value="ocrfailed">⚠️ Gagal Ocr</option>
              </select>

              {/* Ukuran Tampilan Kartu Foto */}
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.2rem', background: 'var(--bg-primary)', padding: '0.15rem 0.35rem', borderRadius: '4px', border: '1px solid var(--border-color)' }}>
                <span style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', marginRight: '0.15rem' }}>Ukuran:</span>
                <button
                  type="button"
                  onClick={() => setCardSize('standar')}
                  style={{
                    padding: '0.18rem 0.45rem',
                    fontSize: '0.72rem',
                    fontWeight: cardSize === 'standar' ? 600 : 400,
                    borderRadius: '3px',
                    border: 'none',
                    background: cardSize === 'standar' ? 'var(--accent)' : 'transparent',
                    color: cardSize === 'standar' ? '#fff' : 'var(--text-secondary)',
                    cursor: 'pointer'
                  }}
                >
                  Standar
                </button>
                <button
                  type="button"
                  onClick={() => setCardSize('besar')}
                  style={{
                    padding: '0.18rem 0.45rem',
                    fontSize: '0.72rem',
                    fontWeight: cardSize === 'besar' ? 600 : 400,
                    borderRadius: '3px',
                    border: 'none',
                    background: cardSize === 'besar' ? 'var(--accent)' : 'transparent',
                    color: cardSize === 'besar' ? '#fff' : 'var(--text-secondary)',
                    cursor: 'pointer'
                  }}
                >
                  Besar
                </button>
                <button
                  type="button"
                  onClick={() => setCardSize('ekstra')}
                  style={{
                    padding: '0.18rem 0.45rem',
                    fontSize: '0.72rem',
                    fontWeight: cardSize === 'ekstra' ? 600 : 400,
                    borderRadius: '3px',
                    border: 'none',
                    background: cardSize === 'ekstra' ? 'var(--accent)' : 'transparent',
                    color: cardSize === 'ekstra' ? '#fff' : 'var(--text-secondary)',
                    cursor: 'pointer'
                  }}
                >
                  Ekstra
                </button>
              </div>
            </div>

            {/* Tombol Centang Semua & Batal */}
            <div style={{ display: 'flex', gap: '0.4rem' }}>
              <button
                type="button"
                onClick={handleSelectAllFiltered}
                style={{
                  padding: '0.35rem 0.65rem',
                  fontSize: '0.775rem',
                  fontWeight: 600,
                  background: 'var(--accent)',
                  color: '#fff',
                  border: 'none',
                  borderRadius: '4px',
                  cursor: 'pointer'
                }}
              >
                ☑️ Centang Semua ({filteredAssets.length})
              </button>
              <button
                type="button"
                onClick={handleDeselectAll}
                disabled={selectedFolderRels.size === 0}
                style={{
                  padding: '0.35rem 0.65rem',
                  fontSize: '0.775rem',
                  background: 'var(--bg-primary)',
                  color: 'var(--text-secondary)',
                  border: '1px solid var(--border-color)',
                  borderRadius: '4px',
                  cursor: selectedFolderRels.size === 0 ? 'not-allowed' : 'pointer'
                }}
              >
                Batal Pilihan
              </button>
            </div>
          </div>

          {/* List Scrollable Folder Aset (Layout 3x2) */}
          <div style={{
            flex: 1,
            minHeight: 0,
            overflowY: 'auto',
            padding: '0.85rem',
            display: 'flex',
            flexDirection: 'column',
            gap: '1.25rem'
          }}>
            {loading && (
              <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-secondary)' }}>
                <span>Memindai foto di folder sumber dan subfoldernya...</span>
              </div>
            )}

            {!loading && filteredAssets.length === 0 && (
              <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-secondary)' }}>
                {assets.length === 0
                  ? 'Belum ada foto yang terdeteksi. Pilih folder yang berisi foto atau subfolder foto.'
                  : 'Tidak ada folder aset yang cocok dengan filter pencarian.'}
              </div>
            )}

            {/* Pagination & Summary Bar */}
            {!loading && filteredAssets.length > 0 && (
              <div style={{
                flexShrink: 0,
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                padding: '0.5rem 0.75rem',
                background: 'rgba(0,0,0,0.2)',
                borderRadius: '6px',
                fontSize: '0.8rem',
                color: 'var(--text-secondary)',
                border: '1px solid var(--border-color)'
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                  <span>
                    Menampilkan <strong style={{ color: 'var(--text-primary)' }}>{paginatedAssets.length}</strong> dari <strong style={{ color: 'var(--text-primary)' }}>{filteredAssets.length}</strong> folder aset
                  </span>
                  <select
                    value={pageSize}
                    onChange={e => { setPageSize(Number(e.target.value)); setCurrentPage(1); }}
                    style={{
                      padding: '0.2rem 0.4rem',
                      fontSize: '0.75rem',
                      background: 'var(--bg-primary)',
                      color: 'var(--text-primary)',
                      border: '1px solid var(--border-color)',
                      borderRadius: '4px'
                    }}
                  >
                    <option value={15}>15 per hal</option>
                    <option value={30}>30 per hal</option>
                    <option value={50}>50 per hal</option>
                    <option value={100}>100 per hal</option>
                  </select>
                </div>
                {totalPages > 1 && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                    <button
                      type="button"
                      onClick={() => setCurrentPage(p => Math.max(1, p - 1))}
                      disabled={currentPage === 1}
                      style={{
                        padding: '0.25rem 0.6rem',
                        fontSize: '0.75rem',
                        fontWeight: 600,
                        background: 'var(--bg-secondary)',
                        color: 'var(--text-primary)',
                        border: '1px solid var(--border-color)',
                        borderRadius: '4px',
                        cursor: currentPage === 1 ? 'not-allowed' : 'pointer'
                      }}
                    >
                      ◀ Sebelumnya
                    </button>
                    <span style={{ fontWeight: 600, color: 'var(--text-primary)', padding: '0 0.3rem' }}>
                      Hal {currentPage} / {totalPages}
                    </span>
                    <button
                      type="button"
                      onClick={() => setCurrentPage(p => Math.min(totalPages, p + 1))}
                      disabled={currentPage === totalPages}
                      style={{
                        padding: '0.25rem 0.6rem',
                        fontSize: '0.75rem',
                        fontWeight: 600,
                        background: 'var(--bg-secondary)',
                        color: 'var(--text-primary)',
                        border: '1px solid var(--border-color)',
                        borderRadius: '4px',
                        cursor: currentPage === totalPages ? 'not-allowed' : 'pointer'
                      }}
                    >
                      Selanjutnya ▶
                    </button>
                  </div>
                )}
              </div>
            )}

            {/* List Kartu Aset gaya Galeri: header aksi per aset + grid 3 kolom Asli | Editan */}
            {!loading && paginatedAssets.map(asset => {
              const aKey = getAssetKey(asset);
              const isChecked = selectedFolderRels.has(aKey);
              const photos = asset.photos || [];
              const outputCount = photos.filter(p => p.hasOutput).length;
              const hasAllOutput = photos.length > 0 && outputCount === photos.length;
              const isRowProcessing = processingRel === aKey;
              const isRowBaking = bakingRel === aKey;

              return (
                <div
                  key={aKey}
                  style={{
                    flexShrink: 0,
                    width: '100%',
                    background: isChecked ? 'rgba(59, 130, 246, 0.08)' : 'var(--bg-secondary)',
                    border: `1.5px solid ${isChecked ? 'var(--accent)' : 'var(--border-color)'}`,
                    borderRadius: '10px',
                    overflow: 'hidden',
                    transition: 'all 0.15s ease',
                    boxShadow: '0 3px 12px rgba(0,0,0,0.18)'
                  }}
                >
                  {/* Header Kartu Aset gaya Galeri: seleksi batch, badge status, & aksi per aset */}
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', borderBottom: '1px solid var(--border-color)', paddingBottom: '0.75rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap', flex: 1, minWidth: 0 }}>
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => toggleFolderSelection(aKey)}
                        title="Centang = ikut diproses batch (Proses Timemark / Panel Ubah Tanggal)"
                        aria-label={`Pilih aset ${asset.detail || asset.identifier}`}
                        style={{ width: '18px', height: '18px', cursor: 'pointer' }}
                      />
                      <span style={{ fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.55rem', borderRadius: '4px', background: 'rgba(56, 189, 248, 0.15)', color: '#38bdf8', border: '1px solid rgba(56, 189, 248, 0.3)' }}>
                        {asset.station}
                      </span>
                      <span style={{ fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.55rem', borderRadius: '4px', background: 'rgba(52, 211, 153, 0.15)', color: '#34d399', border: '1px solid rgba(52, 211, 153, 0.3)' }}>
                        {asset.category}
                      </span>
                      <h4 style={{ fontSize: '1.15rem', fontWeight: 800, color: 'var(--text-primary)', margin: 0, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                        {asset.detail || asset.identifier}
                      </h4>

                      {/* Proses Timemark 1 Aset (pakai tanggal, jam, & detector dari Panel Ubah Tanggal) */}
                      <button
                        type="button"
                        onClick={() => handleProcessSingleAsset(asset)}
                        disabled={isRowProcessing || processing || photos.length === 0}
                        style={{
                          padding: '0.25rem 0.75rem',
                          borderRadius: '6px',
                          background: photos.length === 0
                            ? 'rgba(100, 116, 139, 0.25)'
                            : isRowProcessing
                              ? 'rgba(147, 51, 234, 0.4)'
                              : 'linear-gradient(135deg, #7c3aed 0%, #a855f7 100%)',
                          color: photos.length === 0 ? '#94a3b8' : '#ffffff',
                          border: 'none',
                          fontSize: '0.75rem',
                          fontWeight: 800,
                          cursor: isRowProcessing || processing || photos.length === 0 ? 'not-allowed' : 'pointer',
                          display: 'flex',
                          alignItems: 'center',
                          gap: '0.35rem',
                          boxShadow: photos.length === 0 ? 'none' : '0 2px 6px rgba(124, 58, 237, 0.4)',
                          transition: 'all 0.2s',
                          whiteSpace: 'nowrap'
                        }}
                        title={photos.length === 0 ? 'Belum ada foto mentah yang dapat diproses' : `Terapkan tanggal & jam dari Panel Ubah Tanggal ke 3 foto aset ini`}
                      >
                        {isRowProcessing ? <><span>⏳</span><span>Memproses...</span></> : <><span>⚡</span><span>Proses Timemark</span></>}
                      </button>

                      {/* Tempel Tanggal ke file fisik JPG (bake virtual overlay) */}
                      <button
                        type="button"
                        onClick={() => handleBakeStampAsset(asset)}
                        disabled={isRowBaking || isRowProcessing || processing || photos.length === 0}
                        style={{
                          padding: '0.25rem 0.65rem',
                          borderRadius: '6px',
                          background: photos.length === 0 ? 'rgba(100, 116, 139, 0.25)' : (isRowBaking ? 'rgba(234, 179, 8, 0.4)' : '#d97706'),
                          color: photos.length === 0 ? '#94a3b8' : '#ffffff',
                          border: 'none',
                          fontSize: '0.75rem',
                          fontWeight: 800,
                          cursor: isRowBaking || isRowProcessing || processing || photos.length === 0 ? 'not-allowed' : 'pointer',
                          display: 'flex',
                          alignItems: 'center',
                          gap: '0.35rem',
                          boxShadow: photos.length === 0 ? 'none' : '0 2px 6px rgba(217, 119, 6, 0.4)',
                          transition: 'all 0.2s',
                          whiteSpace: 'nowrap'
                        }}
                        title="Tempelkan posisi watermark tanggal sekarang langsung ke file fisik JPG di folder tujuan"
                      >
                        {isRowBaking ? <><span className="spinner-border spinner-border-sm" style={{ width: '12px', height: '12px', borderWidth: '2px' }} /><span>Menempel...</span></> : <><span>💾</span><span>Tempel Tanggal</span></>}
                      </button>

                      {/* Buka modal editor timemark interaktif semua foto aset */}
                      <button
                        type="button"
                        onClick={() => {
                          const firstPhoto = photos.find(p => p.name === '0.jpg') || photos[0];
                          if (firstPhoto) {
                            setEditingModal({ asset, photo: firstPhoto });
                          }
                        }}
                        style={{
                          padding: '0.25rem 0.65rem',
                          fontSize: '0.75rem',
                          fontWeight: 700,
                          background: 'rgba(56, 189, 248, 0.12)',
                          color: '#38bdf8',
                          border: '1px solid rgba(56, 189, 248, 0.35)',
                          borderRadius: '6px',
                          cursor: 'pointer',
                          display: 'flex',
                          alignItems: 'center',
                          gap: '0.35rem',
                          whiteSpace: 'nowrap',
                          transition: 'all 0.18s ease'
                        }}
                        title="Buka kanvas interaktif untuk menggeser posisi watermark semua foto dalam folder aset ini"
                      >
                        <span>✏️</span> Edit Timemark Semua Foto
                      </button>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                      {asset.tim && (
                        <span style={{ fontSize: '0.72rem', fontWeight: 600, color: '#f59e0b', background: 'rgba(245, 158, 11, 0.15)', padding: '0.1rem 0.45rem', borderRadius: '4px' }}>
                          ⏱️ {asset.tim}
                        </span>
                      )}
                      <span style={{
                        fontSize: '0.72rem',
                        fontWeight: 700,
                        color: hasAllOutput ? '#22c55e' : (outputCount > 0 ? '#f59e0b' : '#94a3b8'),
                        background: hasAllOutput ? 'rgba(34, 197, 94, 0.15)' : 'rgba(0, 0, 0, 0.2)',
                        padding: '0.1rem 0.45rem',
                        borderRadius: '4px'
                      }}>
                        {outputCount} / {photos.length} Foto Output
                      </span>
                      {asset.targetDateText && (
                        <span style={{ fontSize: '0.72rem', color: '#10b981', background: 'rgba(16, 185, 129, 0.15)', padding: '0.1rem 0.45rem', borderRadius: '4px', fontWeight: 600 }}>
                          📅 {asset.targetDateText}
                        </span>
                      )}
                      {asset.hasMeta && (
                        <span style={{ fontSize: '0.72rem', color: '#38bdf8', background: 'rgba(56, 189, 248, 0.15)', border: '1px solid rgba(56, 189, 248, 0.35)', padding: '0.1rem 0.45rem', borderRadius: '4px', fontWeight: 600 }}>
                          📍 meta.json Presisi
                        </span>
                      )}
                      <span style={{ fontSize: '0.72rem', color: '#94a3b8', fontFamily: 'monospace', maxWidth: '320px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={asset.relDir}>
                        📁 {asset.relDir}
                      </span>
                      <span style={{ fontSize: '0.72rem', fontWeight: 700, color: isChecked ? '#60a5fa' : 'var(--text-secondary)', flexShrink: 0 }}>
                        {isChecked ? '✓ Tercentang' : ''}
                      </span>
                    </div>
                  </div>

                  {/* Body Kartu: grid 3 kolom (0% | 50% | 100%), tiap kolom berpasangan Asli (03) | Editan (04) */}
                  <div style={{ padding: '0.85rem', display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '1rem' }}>
                      {photos.map(p => {
                        const stem = p.name ? p.name.replace(/\.[^/.]+$/, '') : '';
                        const stepLabel = stem === '0' ? 'Foto 0%' : stem === '50' ? 'Foto 50%' : stem === '100' ? 'Foto 100%' : p.name;
                        const rawUrl = p.url || p.rawUrl;
                        const isBaked = Boolean((p.outputMeta || p.meta)?.baked);
                        const outUrl = isBaked ? p.outputUrl : (p.cleanUrl || p.outputUrl);
                        const hasOut = Boolean(p.hasOutput && outUrl);
                        const ocrFailed = Boolean((p.outputMeta || p.meta)?.ocrFailed);
                        const overlayMeta = p.outputMeta || p.meta || {};
                        const coordKey = `${asset.relDir}/${p.name}`;
                        const localCoord = photoCoordsMap[coordKey];
                        const currentSingleView = photoViewOverrides[coordKey] || (hasOut ? 'edited' : 'raw');
                        const outVer = p.outputMeta?.updatedAt ? new Date(p.outputMeta.updatedAt).getTime() : 1;
                        const outSrc = outUrl ? `${outUrl}${outUrl.includes('?') ? '&' : '?'}_v=${outVer}` : null;
                        const overlayText = hasOut && !isBaked ? (overlayMeta.dateText || '') : '';
                        const overlayX = (localCoord?.x !== undefined && localCoord?.x !== null && Number.isFinite(Number(localCoord.x)))
                          ? Number(localCoord.x)
                          : (Number.isFinite(Number(overlayMeta.xPos)) ? Number(overlayMeta.xPos) : 14);
                        const overlayY = (localCoord?.y !== undefined && localCoord?.y !== null && Number.isFinite(Number(localCoord.y)))
                          ? Number(localCoord.y)
                          : (Number.isFinite(Number(overlayMeta.yPos)) ? Number(overlayMeta.yPos) : 220);

                        return (
                          <div
                            key={'photo_' + p.name}
                            style={{
                              background: 'var(--bg-secondary)',
                              border: hasOut ? '1px solid rgba(16, 185, 129, 0.35)' : '1px solid var(--border-color)',
                              borderRadius: '8px',
                              padding: '0.75rem',
                              display: 'flex',
                              flexDirection: 'column',
                              gap: '0.6rem',
                              position: 'relative',
                              minWidth: 0
                            }}
                          >
                            {/* Photo Top Badge & Quick Flip Toggle (identik GalleryPanel.jsx Mode Tunggal) */}
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '0.8rem', color: 'var(--text-secondary)', gap: '0.35rem', flexWrap: 'wrap' }}>
                              <strong style={{ color: 'var(--text-primary)', fontSize: '0.85rem' }}>{stepLabel}</strong>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', flexWrap: 'wrap' }}>
                                {ocrFailed && (
                                  <button
                                    type="button"
                                    onClick={() => setEditingModal({ asset, photo: p })}
                                    style={{
                                      fontSize: '0.7rem',
                                      padding: '1px 6px',
                                      borderRadius: '4px',
                                      background: 'rgba(248, 113, 113, 0.2)',
                                      color: '#f87171',
                                      border: '1px solid #ef4444',
                                      fontWeight: 700,
                                      cursor: 'pointer'
                                    }}
                                    title="Gagal mendeteksi timemark lama. Klik untuk atur posisi manual & hapus."
                                  >
                                    ⚠️ Gagal Ocr
                                  </button>
                                )}

                                {rawUrl && hasOut ? (
                                  <div style={{ display: 'flex', alignItems: 'center', background: 'rgba(0,0,0,0.3)', borderRadius: '5px', padding: '1px', border: '1px solid rgba(255,255,255,0.1)' }}>
                                    <button
                                      type="button"
                                      onClick={() => setPhotoViewOverrides(prev => ({ ...prev, [coordKey]: 'edited' }))}
                                      style={{
                                        border: 'none',
                                        padding: '1px 6px',
                                        borderRadius: '4px',
                                        fontSize: '0.68rem',
                                        fontWeight: 700,
                                        cursor: 'pointer',
                                        background: currentSingleView === 'edited' ? '#10b981' : 'transparent',
                                        color: currentSingleView === 'edited' ? '#ffffff' : '#94a3b8'
                                      }}
                                      title="Tampilkan Foto Editan Timemark (04)"
                                    >
                                      ✨ 04
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => setPhotoViewOverrides(prev => ({ ...prev, [coordKey]: 'raw' }))}
                                      style={{
                                        border: 'none',
                                        padding: '1px 6px',
                                        borderRadius: '4px',
                                        fontSize: '0.68rem',
                                        fontWeight: 700,
                                        cursor: 'pointer',
                                        background: currentSingleView === 'raw' ? '#38bdf8' : 'transparent',
                                        color: currentSingleView === 'raw' ? '#ffffff' : '#94a3b8'
                                      }}
                                      title="Tampilkan Foto Mentah Ekspor (03)"
                                    >
                                      📷 03
                                    </button>
                                  </div>
                                ) : currentSingleView === 'edited' && hasOut ? (
                                  <span style={{ fontSize: '0.7rem', padding: '1px 6px', borderRadius: '4px', background: 'rgba(34, 197, 94, 0.2)', color: '#4ade80', border: '1px solid #22c55e', fontWeight: 600 }}>
                                    ✨ Editan (04)
                                  </span>
                                ) : (
                                  <span style={{ fontSize: '0.7rem', padding: '1px 6px', borderRadius: '4px', background: 'rgba(148, 163, 184, 0.2)', color: '#94a3b8', border: '1px solid rgba(148, 163, 184, 0.4)', fontWeight: 600 }}>
                                    📷 Mentah (03)
                                  </span>
                                )}
                              </div>
                            </div>

                            {/* Mode Tunggal: Foto 04 (default bila tersedia) + Mini PiP 03 di pojok kanan bawah */}
                            <div
                              style={{
                                width: '100%',
                                height: sizeConfig.imgHeight,
                                background: '#090d16',
                                borderRadius: '6px',
                                overflow: 'hidden',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                border: '1px solid rgba(255,255,255,0.06)',
                                position: 'relative'
                              }}
                            >
                              {currentSingleView === 'raw' ? (
                                rawUrl ? (
                                  <div style={{ position: 'relative', display: 'inline-block', maxWidth: '100%', maxHeight: '100%', lineHeight: 0, textAlign: 'center' }}>
                                    <img
                                      src={rawUrl}
                                      alt={`${asset.detail || asset.identifier} - ${stepLabel} (Mentah 03)`}
                                      style={{ maxWidth: '100%', maxHeight: sizeConfig.imgHeight, width: 'auto', height: 'auto', objectFit: 'contain', display: 'block', cursor: 'zoom-in' }}
                                      loading="lazy"
                                      onClick={() => setPreviewPhoto({
                                        url: rawUrl,
                                        name: p.name,
                                        title: `Foto Sumber (03): ${asset.station} / ${asset.category} / ${asset.detail || asset.identifier} — ${p.name} (${stepLabel})`
                                      })}
                                    />
                                  </div>
                                ) : (
                                  <div style={{ textAlign: 'center', color: '#64748b', fontSize: '0.8rem', padding: '1rem' }}>
                                    <div style={{ fontSize: '1.5rem', marginBottom: '0.25rem' }}>📷</div>
                                    Foto mentah (03) belum tersedia
                                  </div>
                                )
                              ) : hasOut ? (
                                <div style={{ position: 'relative', display: 'inline-block', maxWidth: '100%', maxHeight: '100%', lineHeight: 0, textAlign: 'center' }}>
                                  <img
                                    src={outSrc}
                                    alt={`${asset.detail || asset.identifier} - ${stepLabel} (Editan 04)`}
                                    style={{ maxWidth: '100%', maxHeight: sizeConfig.imgHeight, width: 'auto', height: 'auto', objectFit: 'contain', display: 'block', cursor: 'zoom-in' }}
                                    loading="lazy"
                                    onClick={() => setPreviewPhoto({
                                      url: outUrl,
                                      name: p.name,
                                      title: `Hasil Editan (04): ${asset.station} / ${asset.category} / ${asset.detail || asset.identifier} — ${p.name} (${stepLabel})`,
                                      overlayText,
                                      overlayX,
                                      overlayY
                                    })}
                                  />

                                  {/* Kotak Timemark Interaktif yang Terkunci Tepat pada Foto */}
                                  <InlineTimemarkBox
                                    key={`${coordKey}-${outVer}`}
                                    asset={asset}
                                    photo={p}
                                    photoName={p.name}
                                    targetKey={coordKey}
                                    localCoord={localCoord}
                                    sourceDir={sourceDir}
                                    targetDir={targetDir}
                                    activeDetector={detector}
                                    lastTimemarkPos={lastTimemarkPos}
                                    writeLocks={photoWriteLocksRef}
                                    onPosChange={(k, c) => {
                                      updatePhotoLocalPos(k, c);
                                      updateLastTimemarkPos(c);
                                    }}
                                    onSaved={applyInlineSaveResult}
                                    onOpenModal={() => setEditingModal({ asset, photo: p })}
                                  />
                                </div>
                              ) : (
                                <div style={{ textAlign: 'center', color: '#f59e0b', fontSize: '0.8rem', padding: '1rem', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.4rem' }}>
                                  <div style={{ fontSize: '1.6rem' }}>⚠️</div>
                                  <div>Belum diproses ke folder tujuan (04)</div>
                                  <button
                                    type="button"
                                    onClick={() => setEditingModal({ asset, photo: p })}
                                    style={{
                                      marginTop: '0.2rem',
                                      padding: '0.35rem 0.75rem',
                                      background: 'rgba(245, 158, 11, 0.16)',
                                      color: '#fbbf24',
                                      border: '1px solid rgba(245, 158, 11, 0.45)',
                                      borderRadius: '6px',
                                      fontSize: '0.72rem',
                                      fontWeight: 700,
                                      cursor: 'pointer'
                                    }}
                                  >
                                    ⚡ Edit & Ekspor Sekarang
                                  </button>
                                </div>
                              )}

                              {/* Mini PiP Thumbnail pojok kanan bawah untuk intip/ganti preview ke foto 03 (atau 04) */}
                              {rawUrl && hasOut && (
                                <div
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setPhotoViewOverrides(prev => ({
                                      ...prev,
                                      [coordKey]: currentSingleView === 'edited' ? 'raw' : 'edited'
                                    }));
                                  }}
                                  style={{
                                    position: 'absolute',
                                    bottom: '10px',
                                    right: '10px',
                                    width: '64px',
                                    height: '48px',
                                    borderRadius: '6px',
                                    border: currentSingleView === 'edited' ? '2px solid #38bdf8' : '2px solid #10b981',
                                    background: '#000000',
                                    overflow: 'hidden',
                                    cursor: 'pointer',
                                    boxShadow: '0 4px 12px rgba(0,0,0,0.7)',
                                    zIndex: 20,
                                    display: 'flex',
                                    alignItems: 'center',
                                    justifyContent: 'center',
                                    transition: 'transform 0.15s ease'
                                  }}
                                  title={`Klik untuk beralih ke Foto ${currentSingleView === 'edited' ? 'Mentah (03)' : 'Editan (04)'}`}
                                  onMouseEnter={e => { e.currentTarget.style.transform = 'scale(1.1)'; }}
                                  onMouseLeave={e => { e.currentTarget.style.transform = 'scale(1)'; }}
                                >
                                  <img
                                    src={currentSingleView === 'edited' ? rawUrl : outSrc}
                                    alt={currentSingleView === 'edited' ? 'Preview Mentah 03' : 'Preview Editan 04'}
                                    style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                                  />
                                  <span
                                    style={{
                                      position: 'absolute',
                                      top: '2px',
                                      left: '2px',
                                      fontSize: '0.55rem',
                                      fontWeight: 800,
                                      padding: '1px 3px',
                                      borderRadius: '3px',
                                      background: currentSingleView === 'edited' ? 'rgba(56, 189, 248, 0.9)' : 'rgba(16, 185, 129, 0.9)',
                                      color: '#ffffff',
                                      lineHeight: 1
                                    }}
                                  >
                                    {currentSingleView === 'edited' ? '03' : '04'}
                                  </span>
                                </div>
                              )}
                            </div>

                            {/* Bar kontrol bawah kolom */}
                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', justifyContent: 'space-between', paddingTop: '0.1rem' }}>
                              <button
                                type="button"
                                onClick={() => handleEraseBehindCard(asset, p)}
                                disabled={!hasOut || Boolean(erasingKeys[coordKey])}
                                style={{ padding: '0.35rem 0.5rem', background: 'rgba(239, 68, 68, 0.16)', color: hasOut ? '#fca5a5' : '#64748b', border: '1px solid rgba(239, 68, 68, 0.45)', borderRadius: '6px', cursor: hasOut && !erasingKeys[coordKey] ? 'pointer' : 'not-allowed', fontSize: '0.72rem', fontWeight: 700, whiteSpace: 'nowrap' }}
                                title="Hapus tanggal/objek lama di belakang posisi kotak ini pakai LaMa GPU"
                              >
                                {erasingKeys[coordKey] ? '⏳ Menghapus...' : '🧹 Hapus'}
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingModal({ asset, photo: p })}
                                style={{ flex: 1, padding: '0.35rem 0.5rem', background: '#10b981', color: '#ffffff', border: 'none', borderRadius: '6px', cursor: 'pointer', fontSize: '0.72rem', fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.3rem', boxShadow: '0 2px 6px rgba(16, 185, 129, 0.3)' }}
                                title="Edit posisi & tanggal timemark foto ini"
                              >
                                <span>✏️</span> Edit
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  const isShowingEdited = currentSingleView === 'edited' && hasOut;
                                  const zoomUrl = isShowingEdited ? outUrl : rawUrl;
                                  if (zoomUrl) {
                                    setPreviewPhoto({
                                      url: zoomUrl,
                                      name: p.name,
                                      title: `Perbesar (${isShowingEdited ? 'Editan 04' : 'Mentah 03'}): ${asset.station} / ${asset.category} / ${asset.detail || asset.identifier} — ${p.name} (${stepLabel})`,
                                      ...(isShowingEdited && overlayText ? { overlayText, overlayX, overlayY } : {})
                                    });
                                  }
                                }}
                                style={{ padding: '0.35rem 0.5rem', background: 'rgba(56, 189, 248, 0.12)', color: '#7dd3fc', border: '1px solid rgba(56, 189, 248, 0.4)', borderRadius: '6px', cursor: 'pointer', fontSize: '0.72rem', fontWeight: 700, whiteSpace: 'nowrap' }}
                                title="Perbesar foto aktif"
                              >
                                🔍 Perbesar
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* KOLOM KANAN: Panel Eksekusi & Folder Terpilih (28% - 30%) */}
        <div style={{
          flex: '0 0 320px',
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
          borderRadius: '8px',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden'
        }}>
          {/* Header Panel */}
          <div style={{
            padding: '0.75rem 1rem',
            background: 'var(--bg-secondary)',
            borderBottom: '1px solid var(--border-color)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center'
          }}>
            <h4 style={{ margin: 0, fontSize: '0.9rem', fontWeight: 700, color: 'var(--text-primary)' }}>
              Panel Ubah Tanggal
            </h4>
            <span style={{
              background: 'var(--accent)',
              color: '#fff',
              fontSize: '0.75rem',
              fontWeight: 700,
              padding: '0.2rem 0.5rem',
              borderRadius: '12px'
            }}>
              {selectedFoldersList.length} Folder ({totalSelectedPhotos} Foto)
            </span>
          </div>

          {/* Form Pengaturan Tanggal & Tombol Eksekusi */}
          <div style={{ padding: '0.85rem', display: 'flex', flexDirection: 'column', gap: '0.75rem', borderBottom: '1px solid var(--border-color)' }}>
            
            {/* Box Input Tanggal */}
            <div>
              <label style={{ display: 'block', fontSize: '0.775rem', fontWeight: 700, color: 'var(--text-secondary)', marginBottom: '0.3rem' }}>
                📅 TANGGAL WATERMARK BARU:
              </label>
              <input
                type="date"
                value={inputDate}
                onChange={handleDateInputChange}
                style={{
                  width: '100%',
                  padding: '0.5rem 0.65rem',
                  background: 'var(--bg-secondary)',
                  border: '1px solid var(--accent)',
                  borderRadius: '6px',
                  color: 'var(--text-primary)',
                  fontSize: '0.85rem',
                  fontWeight: 600
                }}
              />
            </div>

            {/* Opsi Jam (HH:MM) */}
            <div>
              <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '0.25rem' }}>
                ⏰ Jam Watermark:
              </label>
              <select
                value={timeMode}
                onChange={e => setTimeMode(e.target.value)}
                style={{
                  width: '100%',
                  padding: '0.4rem 0.6rem',
                  fontSize: '0.8rem',
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-color)',
                  borderRadius: '4px',
                  marginBottom: timeMode !== 'none' ? '0.45rem' : 0
                }}
              >
                <option value="auto">Jam Otomatis (06:00–18:00)</option>
                <option value="fixed">Jam Tetap (Sama Semua)</option>
                <option value="none">Tanpa Jam (Tanggal Saja)</option>
              </select>
              {timeMode !== 'none' && (
                <div style={{ display: 'flex', gap: '0.4rem', alignItems: 'center' }}>
                  <input
                    type="time"
                    value={startTime}
                    onChange={e => setStartTime(e.target.value)}
                    style={{
                      flex: 1,
                      padding: '0.35rem 0.5rem',
                      fontSize: '0.8rem',
                      background: 'var(--bg-secondary)',
                      color: 'var(--text-primary)',
                      border: '1px solid var(--border-color)',
                      borderRadius: '4px'
                    }}
                  />
                  {timeMode === 'auto' && (
                    <span style={{ fontSize: '0.72rem', color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                      Maks 18:00
                    </span>
                  )}
                </div>
              )}
            </div>

            {/* Preview Teks Tanggal Baku */}
            <div style={{
              background: 'rgba(59, 130, 246, 0.1)',
              border: '1px dashed var(--accent)',
              borderRadius: '6px',
              padding: '0.5rem 0.65rem'
            }}>
              <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', display: 'block' }}>
                Preview Watermark ({timeMode === 'none' ? 'Tanpa Jam' : timeMode === 'fixed' ? 'Jam Tetap' : `Mulai ${startTime}`}):
              </span>
              <strong style={{ fontSize: '0.85rem', color: 'var(--accent)', display: 'block', marginTop: '0.15rem' }}>
                {dateText ? `${dateText}${timeMode !== 'none' ? ` ${startTime}` : ''}` : '(Pilih tanggal)'}
              </strong>
            </div>

            {/* Pilihan Mesin Watermark */}
            <div>
              <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 600, color: 'var(--text-secondary)', marginBottom: '0.25rem' }}>
                Mesin Detektor Watermark:
              </label>
              <select
                value={detector}
                onChange={e => setDetector(e.target.value)}
                style={{
                  width: '100%',
                  padding: '0.4rem 0.6rem',
                  fontSize: '0.8rem',
                  background: 'var(--bg-secondary)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-color)',
                  borderRadius: '4px'
                }}
              >
                <option value="paddle_ocr">LaMa AI GPU (Hapus Teks Lama + Tulis Baru)</option>
                <option value="google_vision">Google Vision AI (Inpainting Bersih)</option>
                <option value="timpa_tanggal">Timpa Tanggal (OCR + Box)</option>
              </select>
            </div>

            {/* Big Action Button */}
            <button
              type="button"
              onClick={handleExecuteBatchUpdate}
              disabled={processing || selectedFoldersList.length === 0 || !dateText}
              style={{
                marginTop: '0.25rem',
                padding: '0.75rem 1rem',
                background: processing || selectedFoldersList.length === 0 ? 'var(--bg-secondary)' : '#059669',
                color: processing || selectedFoldersList.length === 0 ? 'var(--text-secondary)' : '#ffffff',
                border: 'none',
                borderRadius: '6px',
                cursor: processing || selectedFoldersList.length === 0 ? 'not-allowed' : 'pointer',
                fontWeight: 700,
                fontSize: '0.85rem',
                textAlign: 'center',
                boxShadow: selectedFoldersList.length > 0 ? '0 2px 8px rgba(5, 150, 105, 0.3)' : 'none',
                transition: 'all 0.15s ease'
              }}
            >
              {processing ? '⏳ Sedang Memproses...' : `⚡ TERAPKAN KE ${selectedFoldersList.length} FOLDER (${totalSelectedPhotos} FOTO)`}
            </button>

            {/* Tempel Tanggal ke JPG Fisik (Batch) */}
            <button
              type="button"
              onClick={handleBakeStampBatch}
              disabled={batchBaking || selectedFoldersList.length === 0 || !sourceDir || !targetDir}
              style={{
                marginTop: '0.25rem',
                padding: '0.6rem 1rem',
                background: batchBaking || selectedFoldersList.length === 0 ? 'var(--bg-secondary)' : '#b45309',
                color: batchBaking || selectedFoldersList.length === 0 ? 'var(--text-secondary)' : '#ffffff',
                border: 'none',
                borderRadius: '6px',
                cursor: batchBaking || selectedFoldersList.length === 0 ? 'not-allowed' : 'pointer',
                fontWeight: 700,
                fontSize: '0.8rem',
                textAlign: 'center',
                boxShadow: selectedFoldersList.length > 0 ? '0 2px 8px rgba(180, 83, 9, 0.3)' : 'none',
                transition: 'all 0.15s ease'
              }}
              title="Bakar tanggal ke file JPG fisik untuk semua folder terpilih"
            >
              {batchBaking ? '⏳ Menempel ke JPG...' : '🔥 Tempel Tanggal ke JPG'}
            </button>

            <span style={{ fontSize: '0.72rem', color: '#10b981', display: 'flex', alignItems: 'center', gap: '0.3rem' }}>
              ✓ Hasil disimpan di folder tujuan dengan struktur subfolder yang sama.
            </span>
            {progressMsg && (
              <span style={{ fontSize: '0.75rem', color: 'var(--accent)', textAlign: 'center' }}>
                {progressMsg}
              </span>
            )}
          </div>

          {/* List Scrollable Folder yang Dicentang */}
          <div style={{ flex: 1, overflowY: 'auto', padding: '0.75rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            <span style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--text-secondary)', marginBottom: '0.25rem' }}>
              Daftar Folder yang Dicentang:
            </span>

            {selectedFoldersList.length === 0 && (
              <div style={{ padding: '1.5rem', textAlign: 'center', color: 'var(--text-secondary)', fontSize: '0.8rem' }}>
                Belum ada folder yang dicentang. Centang folder aset di kolom kiri untuk memasukkannya ke daftar ini.
              </div>
            )}

            {selectedFoldersList.map(item => {
              const aKey = getAssetKey(item);
              return (
                <div
                  key={aKey}
                  style={{
                    background: 'var(--bg-secondary)',
                    border: '1px solid var(--border-color)',
                    borderRadius: '6px',
                    padding: '0.5rem 0.65rem',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '0.5rem'
                  }}
                >
                  <div style={{ overflow: 'hidden' }}>
                    <strong style={{ fontSize: '0.8rem', color: 'var(--text-primary)', display: 'block', textOverflow: 'ellipsis', overflow: 'hidden', whiteSpace: 'nowrap' }}>
                      {item.station} / {item.category} / {item.detail || item.identifier}
                      {item.tim ? ` (${item.tim})` : ''}
                    </strong>
                    <span style={{ fontSize: '0.7rem', color: 'var(--accent)', display: 'block' }}>
                      {item.photos?.length || 0} Foto
                    </span>
                    <span style={{ fontSize: '0.68rem', color: '#64748b', display: 'block', textOverflow: 'ellipsis', overflow: 'hidden', whiteSpace: 'nowrap' }}>
                      📁 {item.relDir}
                    </span>
                  </div>

                  <button
                    type="button"
                    title="Hapus dari pilihan"
                    onClick={() => toggleFolderSelection(aKey)}
                    style={{
                      background: '#ef4444',
                      color: '#fff',
                      border: 'none',
                      borderRadius: '4px',
                      width: '22px',
                      height: '22px',
                      cursor: 'pointer',
                      fontWeight: 'bold',
                      fontSize: '0.75rem',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      flexShrink: 0
                    }}
                  >
                    ✕
                  </button>
                </div>
              );
            })}
          </div>

          {/* Footer of Right Panel: Clear All Selection */}
          {selectedFoldersList.length > 0 && (
            <div style={{ padding: '0.5rem 0.85rem', background: 'var(--bg-secondary)', borderTop: '1px solid var(--border-color)' }}>
              <button
                type="button"
                onClick={handleDeselectAll}
                style={{
                  width: '100%',
                  padding: '0.4rem',
                  fontSize: '0.75rem',
                  background: 'transparent',
                  color: 'var(--text-secondary)',
                  border: '1px dashed var(--border-color)',
                  borderRadius: '4px',
                  cursor: 'pointer'
                }}
              >
                Kosongkan Pilihan
              </button>
            </div>
          )}

        </div>

      </div>

      {/* Fullscreen Photo Preview Modal */}
      {previewPhoto && (
        <div
          onClick={() => setPreviewPhoto(null)}
          style={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            background: 'rgba(0, 0, 0, 0.85)',
            backdropFilter: 'blur(4px)',
            zIndex: 9999,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '1.5rem'
          }}
        >
          <div
            onClick={e => e.stopPropagation()}
            style={{
              maxWidth: '92vw',
              maxHeight: '92vh',
              background: 'var(--bg-card)',
              border: '1px solid var(--border-color)',
              borderRadius: '8px',
              overflow: 'hidden',
              display: 'flex',
              flexDirection: 'column',
              boxShadow: '0 8px 32px rgba(0,0,0,0.5)'
            }}
          >
            <div style={{ padding: '0.65rem 1rem', background: 'var(--bg-secondary)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--border-color)' }}>
              <strong style={{ fontSize: '0.85rem', color: 'var(--text-primary)' }}>{previewPhoto.title}</strong>
              <button
                type="button"
                onClick={() => setPreviewPhoto(null)}
                style={{ background: 'none', border: 'none', color: 'var(--text-primary)', fontSize: '1.2rem', cursor: 'pointer', fontWeight: 'bold' }}
              >
                ✕
              </button>
            </div>
            <div style={{ flex: 1, overflow: 'auto', display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#090d16', padding: '1rem' }}>
              <div style={{ position: 'relative', display: 'inline-block', lineHeight: 0 }}>
                <img
                  src={previewPhoto.url}
                  alt={previewPhoto.name}
                  style={{ maxWidth: '100%', maxHeight: '80vh', objectFit: 'contain', borderRadius: '4px' }}
                />
                {previewPhoto.overlayText ? (
                  <div
                    style={{
                      position: 'absolute',
                      top: `${((previewPhoto.overlayY ?? 220) / 300) * 100}%`,
                      left: `${((previewPhoto.overlayX ?? 14) / 300) * 100}%`,
                      minWidth: '32%',
                      width: 'fit-content',
                      maxWidth: '92%',
                      padding: '1px 4px',
                      border: '1.5px solid #10b981',
                      background: 'rgba(16, 185, 129, 0.22)',
                      borderRadius: '3px',
                      color: '#ffffff',
                      fontFamily: '"Roboto", "Segoe UI", sans-serif',
                      fontWeight: 700,
                      fontSize: 'clamp(9px, calc(7px + 0.2vw), 12px)',
                      lineHeight: 1.15,
                      letterSpacing: '0.1px',
                      textShadow: '0 1px 2px rgba(0,0,0,0.95), 0 0 1.5px #000',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      pointerEvents: 'none',
                      boxSizing: 'border-box',
                      zIndex: 5
                    }}
                  >
                    {previewPhoto.overlayText}
                  </div>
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
          onSaved={() => refreshAssetsSoft(sourceDir, targetDir, true)}
        />
      )}

    </div>
  );
}
