import { useState, useEffect, useMemo, useRef } from 'react';
import { FolderExplorer } from '../ExplorerPanel';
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
export default function BatchTimemarkEditorModal({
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
        onSaved(data);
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
