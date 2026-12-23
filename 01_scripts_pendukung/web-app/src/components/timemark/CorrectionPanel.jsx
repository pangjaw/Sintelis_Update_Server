import { useState, useRef, useEffect } from 'react';
import '../Task13aPanels.css';
import '../DocCorePanels.css';

export default function CorrectionPanel({ targetDir, onPickFolder }) {
  // State Koreksi Core Serat Optik
  const [soScanning, setSoScanning] = useState(false);
  const [soItems, setSoItems] = useState([]);
  const [soScanFolder, setSoScanFolder] = useState(null);
  const [soFeedback, setSoFeedback] = useState(null);
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [coreQuery, setCoreQuery] = useState('');
  const reqSeqRef = useRef(0);

  // State Window Log Koreksi & Serat Optik
  const [corrLogs, setCorrLogs] = useState([]);
  const [copiedLog, setCopiedLog] = useState(false);
  const logEndRef = useRef(null);

  const addLog = (type, msg) => {
    const ts = new Date().toLocaleTimeString();
    setCorrLogs(prev => [...prev, { ts, type, msg }]);
  };

  const handleCopyLogs = () => {
    if (!corrLogs.length) return;
    const text = corrLogs.map(l => `[${l.ts}] ${l.msg}`).join('\n');
    navigator.clipboard.writeText(text);
    setCopiedLog(true);
    setTimeout(() => setCopiedLog(false), 2000);
  };

  const handleClearLogs = () => {
    setCorrLogs([]);
  };

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [corrLogs]);

  // Hasil pindai hanya sah untuk folder target saat ini; ganti folder membatalkan tinjauan.
  useEffect(() => {
    reqSeqRef.current += 1;
    setSoScanning(false);
    setSoItems([]);
    setSoScanFolder(null);
    setSoFeedback(null);
    setSelectedIdx(0);
  }, [targetDir]);

  const describeItemLog = (it) => {
    if (it.applied) {
      addLog('success', `[TERKOREKSI] ${it.filename} (${it.tipe || '-'}): ${it.current_core || '-'} Core -> ${it.target_core || '-'} Core (${it.message || 'Sukses'})`);
    } else if (it.error || (it.needs_correction && !it.applied)) {
      addLog('error', `[GAGAL] ${it.filename} (${it.tipe || '-'}): ${it.error || it.message || 'Koreksi gagal'}`);
    } else if (it.needs_correction) {
      addLog('warn', `[PERLU KOREKSI] ${it.filename} (${it.tipe || '-'}): Terbaca ${it.current_core || '-'} Core, Target: ${it.target_core} Core`);
    } else {
      addLog('info', `[SESUAI] ${it.filename} (${it.tipe || '-'}): Sudah ${it.target_core || '-'} Core (${it.message || 'Standar valid'})`);
    }
  };

  // Handler Koreksi Core Serat Optik
  // (Fitur personil hanya tersedia lewat API/CLI/Editor Dokumen;
  // panduan pemulihan UI ada di 03_vault_docs/Architecture.md bagian 7.)
  const handleScanSeratOptik = async () => {
    const folder = targetDir;
    if (!folder) {
      setSoFeedback({ type: 'error', text: 'Silakan tentukan Folder Target PDF terlebih dahulu!' });
      addLog('error', 'Silakan tentukan Folder Target PDF terlebih dahulu!');
      return;
    }
    const token = ++reqSeqRef.current;
    setSoScanning(true);
    setSoFeedback(null);
    addLog('info', `[SERAT OPTIK] Memulai pemindaian berkas pada: ${folder}`);
    try {
      const res = await fetch('/api/timemark/koreksi-serat-optik', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder, apply: false })
      });
      const data = await res.json();
      if (token !== reqSeqRef.current || folder !== targetDir) return;
      if (res.ok && data.ok) {
        const items = Array.isArray(data.items) ? data.items : [];
        setSoItems(items);
        setSoScanFolder(folder);
        setSelectedIdx(0);
        const needed = items.filter(i => i.needs_correction).length;
        items.forEach(describeItemLog);
        const txt = items.length
          ? `Pemindaian selesai: Ditemukan ${items.length} berkas Serat Optik (${needed} perlu koreksi).`
          : 'Pemindaian selesai: Tidak ada PDF Serat Optik/OTB di folder ini.';
        setSoFeedback({ type: 'info', text: txt });
        addLog('info', `[SERAT OPTIK] ${txt}`);
      } else {
        setSoItems([]);
        setSoScanFolder(null);
        setSelectedIdx(0);
        const errTxt = data.error || 'Terjadi kesalahan';
        setSoFeedback({ type: 'error', text: 'Gagal memindai: ' + errTxt });
        addLog('error', `[SERAT OPTIK] Gagal memindai: ${errTxt}`);
      }
    } catch (err) {
      if (token !== reqSeqRef.current) return;
      setSoItems([]);
      setSoScanFolder(null);
      setSelectedIdx(0);
      setSoFeedback({ type: 'error', text: 'Galat: ' + err.message });
      addLog('error', `[SERAT OPTIK] Galat: ${err.message}`);
    } finally {
      if (token === reqSeqRef.current) setSoScanning(false);
    }
  };

  const handleApplyCore = async () => {
    const folder = targetDir;
    if (!folder || soScanning || soScanFolder !== folder) return;
    const pending = soItems.filter(i => i.needs_correction && !i.applied);
    if (!pending.length) return;
    const confirmed = window.confirm(
      `Terapkan koreksi nilai core pada ${pending.length} PDF di folder:\n${folder}\n\n` +
      'Jumlah itu mencakup seluruh hasil pindai yang perlu diubah (termasuk yang tidak tampil di filter). ' +
      'Cadangan dibuat sebelum berkas diubah. Lanjutkan?'
    );
    if (!confirmed) {
      setSoFeedback({ type: 'info', text: 'Koreksi core dibatalkan. Tidak ada berkas diubah.' });
      addLog('info', '[SERAT OPTIK] Koreksi dibatalkan oleh pengguna; tidak ada berkas ditulis.');
      return;
    }
    const token = ++reqSeqRef.current;
    setSoScanning(true);
    setSoFeedback(null);
    addLog('info', `[SERAT OPTIK] Menerapkan koreksi nilai core pada ${pending.length} PDF di: ${folder}`);
    try {
      const res = await fetch('/api/timemark/koreksi-serat-optik', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          folder,
          apply: true,
          confirmed: pending.map(it => ({
            path: it.file || it.path,
            size: it.size,
            mtime_ns: it.mtime_ns,
          }))
        })
      });
      const data = await res.json();
      if (token !== reqSeqRef.current || folder !== targetDir) return;
      if (res.ok && data.ok) {
        const items = Array.isArray(data.items) ? data.items : [];
        setSoItems(items);
        setSoScanFolder(folder);
        setSelectedIdx(0);
        items.forEach(describeItemLog);
        const appliedCount = items.filter(i => i.applied).length;
        const failedCount = items.filter(i => i.error || (i.needs_correction && !i.applied)).length;
        const skipped = items.filter(i => !i.applied && !i.error && !i.needs_correction).length;
        if (failedCount > 0) {
          const txt = appliedCount > 0
            ? `Koreksi selesai sebagian: ${appliedCount} berkas berhasil, ${failedCount} gagal, ${skipped} dilewati.`
            : `Koreksi gagal: ${failedCount} berkas gagal diproses, ${skipped} dilewati.`;
          setSoFeedback({ type: 'error', text: txt });
          addLog('error', `[SERAT OPTIK] ${txt}`);
        } else if (appliedCount > 0) {
          const txt = `Koreksi nilai core Serat Optik selesai: ${appliedCount} berkas berhasil disesuaikan${skipped ? `, ${skipped} dilewati` : ''}.`;
          setSoFeedback({ type: 'success', text: txt });
          addLog('success', `[SERAT OPTIK] ${txt}`);
        } else {
          const txt = `Tidak ada berkas yang perlu diubah (${skipped} dilewati).`;
          setSoFeedback({ type: 'info', text: txt });
          addLog('info', `[SERAT OPTIK] ${txt}`);
        }
      } else {
        const errTxt = data.error || 'Terjadi kesalahan';
        setSoFeedback({ type: 'error', text: 'Gagal memproses: ' + errTxt });
        addLog('error', `[SERAT OPTIK] Gagal memproses: ${errTxt}`);
      }
    } catch (err) {
      if (token !== reqSeqRef.current) return;
      setSoFeedback({ type: 'error', text: 'Galat: ' + err.message });
      addLog('error', `[SERAT OPTIK] Galat: ${err.message}`);
    } finally {
      if (token === reqSeqRef.current) setSoScanning(false);
    }
  };

  const neededCount = soItems.filter(i => i.needs_correction).length;
  const pendingCount = soItems.filter(i => i.needs_correction && !i.applied).length;
  const scanValidForFolder = Boolean(targetDir) && soScanFolder === targetDir && soItems.length > 0;
  const selectedItem = soItems[selectedIdx] || soItems[0] || null;
  const q = coreQuery.trim().toLowerCase();
  const shownItems = soItems
    .map((it, idx) => ({ it, idx }))
    .filter(({ it }) => !q || `${it.filename} ${it.tipe || ''} ${it.current_core ?? ''} ${it.target_core ?? ''}`.toLowerCase().includes(q));

  return (
    <div className="t13a-page core-panel" data-panel="core">
      <div className="t13a-toolbar">
        <button
          type="button"
          className="t13a-btn primary"
          onClick={handleScanSeratOptik}
          disabled={soScanning}
        >
          {soScanning ? 'Memindai...' : 'Pindai PDF'}
        </button>
        <span className="t13a-note">Koreksi Nilai Core Serat Optik &amp; OTB</span>
        <div className="t13a-spacer" />
        <input
          type="search"
          className="t13a-search"
          placeholder="Cari berkas core/OTB…"
          aria-label="Cari berkas Serat Optik"
          value={coreQuery}
          onChange={(e) => setCoreQuery(e.target.value)}
        />
      </div>

      <div className="t13a-split core-split">
        <div className="t13a-center core-center">
          <div className="t13a-folder core-folder">
            <svg className="t13a-ico folder" viewBox="0 0 24 24" aria-hidden="true"><path d="M2 5h8l2 3h10v12H2zM2 10h20" /></svg>
            <div className="t13a-grow">
              <b>PDF Serat Optik / OTB</b>
              <div className="t13a-path-text">
                {targetDir || 'Belum dipilih (Pilih folder di Tab Pipeline atau klik Ganti Folder)'}
              </div>
              <small className="t13a-note">
                Aturan standar: Master Database (Cilebut/Bogor: 12/24/48, Stasiun lain default: 24, JPL: 12). Angka saja, redaksi aman multi-kolom.
              </small>
            </div>
            <button
              type="button"
              className="t13a-btn"
              onClick={onPickFolder}
            >
              Ganti Folder...
            </button>
          </div>

          {soFeedback && (
            <div className={`message ${soFeedback.type} t13a-banner`} role="status">
              {soFeedback.text}
            </div>
          )}

          <div className="t13a-row spread">
            <h2 className="t13a-title">Hasil pemeriksaan core</h2>
            <small className="t13a-note">
              {soItems.length > 0 ? `${shownItems.length} dari ${soItems.length} PDF` : 'Belum ada hasil pemindaian'}
            </small>
          </div>

          {soItems.length > 0 ? (
            <div className="t13a-table-wrap core-table-wrap">
              <table className="t13a-table core-table">
                <thead>
                  <tr>
                    <th>Berkas</th>
                    <th style={{ width: '108px' }}>Jenis</th>
                    <th style={{ width: '90px' }}>Terbaca</th>
                    <th style={{ width: '100px' }}>Acuan aset</th>
                    <th style={{ width: '130px' }}>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {shownItems.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="t13a-empty">Tidak ada berkas yang cocok dengan pencarian.</td>
                    </tr>
                  ) : shownItems.map(({ it, idx }) => (
                    <tr
                      key={`${it.filename}-${idx}`}
                      className={idx === selectedIdx ? 'core-row-selected' : ''}
                    >
                      <td title={it.filename}>
                        <button
                          type="button"
                          className="core-file-btn"
                          onClick={() => setSelectedIdx(idx)}
                        >
                          {it.filename}
                        </button>
                      </td>
                      <td className="t13a-muted">{it.tipe || '-'}</td>
                      <td className={it.needs_correction ? 't13a-bad' : 't13a-ok'} style={{ fontWeight: 600 }}>
                        {it.current_core || '-'}
                      </td>
                      <td style={{ fontWeight: 600, color: '#ffb27a' }}>{it.target_core}</td>
                      <td>
                        {it.applied ? (
                          <span className="t13a-status ok">⚡ Terkoreksi</span>
                        ) : it.needs_correction ? (
                          <span className="t13a-status warn">⚠️ Perlu koreksi</span>
                        ) : (
                          <span className="t13a-status ok">✅ Sesuai</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : !soScanning ? (
            <div className="t13a-hint core-empty">
              Klik tombol <strong>Pindai PDF</strong> untuk memeriksa nilai core berkas Serat Optik pada folder target.
            </div>
          ) : (
            <div className="t13a-hint core-empty">Memindai berkas Serat Optik / OTB…</div>
          )}
        </div>

        <aside className="t13a-side core-side" aria-label="Detail koreksi core">
          <h3>Detail koreksi</h3>
          {selectedItem ? (
            <>
              <h2 className="core-detail-file">{selectedItem.filename}</h2>
              <div className="t13a-hint core-detail-hint">
                <small>Jumlah Core</small>
                <div className="core-detail-row">
                  <span>Terbaca</span>
                  <strong className={selectedItem.needs_correction ? 't13a-bad' : 't13a-ok'}>
                    {selectedItem.current_core || '-'}
                  </strong>
                </div>
                <div className="core-detail-row">
                  <span>Acuan aset</span>
                  <strong className="t13a-ok">{selectedItem.target_core}</strong>
                </div>
                <div className="core-detail-meta">Jenis: {selectedItem.tipe || '-'}</div>
              </div>
              <p className="t13a-note core-detail-note">
                Periksa nilai acuan sebelum mengubah isi formulir. Redaksi aman multi-kolom; nilai ditulis sebagai angka.
              </p>
              <div className="t13a-hint core-detail-status">
                {selectedItem.applied
                  ? '⚡ Berkas sudah terkoreksi pada pemindaian ini.'
                  : selectedItem.needs_correction
                    ? '⚠️ Berkas perlu koreksi core sebelum diproses lebih lanjut.'
                    : '✅ Nilai core sudah sesuai acuan aset.'}
                {selectedItem.message ? ` ${selectedItem.message}` : ''}
              </div>
            </>
          ) : (
            <div className="t13a-hint">
              Pilih baris pada tabel atau jalankan <strong>Pindai PDF</strong> untuk melihat detail koreksi.
            </div>
          )}
        </aside>
      </div>

      <div className="t13a-foot core-foot">
        <small className="t13a-note">
          {soItems.length} PDF · {neededCount} perlu koreksi
        </small>
        <div className="t13a-spacer" />
        <button
          type="button"
          className="t13a-btn primary"
          onClick={handleApplyCore}
          disabled={soScanning || !scanValidForFolder || pendingCount === 0}
          title={!scanValidForFolder ? 'Pindai ulang folder target sebelum menerapkan koreksi' : undefined}
        >
          {soScanning ? 'Memproses...' : `⚡ Terapkan koreksi core (${pendingCount})`}
        </button>
      </div>

      <details className="t13a-log core-log" open>
        <summary>
          <span>🖥️ Window Log Koreksi &amp; Audit ({corrLogs.length})</span>
          <small>Core Serat Optik</small>
          <span className="t13a-spacer" />
          {corrLogs.length > 0 && (
            <>
              <button
                type="button"
                className="t13a-btn compact"
                onClick={(e) => { e.preventDefault(); e.stopPropagation(); handleCopyLogs(); }}
                title="Salin seluruh isi log terminal koreksi ke clipboard"
              >
                {copiedLog ? '✓ Tersalin!' : '📋 Salin Log'}
              </button>
              <button
                type="button"
                className="t13a-btn compact"
                onClick={(e) => { e.preventDefault(); e.stopPropagation(); handleClearLogs(); }}
                title="Bersihkan catatan log"
              >
                🗑️ Bersihkan
              </button>
            </>
          )}
        </summary>
        <div className="t13a-log-body">
          <div className="t13a-log-terminal core-log-terminal">
            {corrLogs.map((lg, idx) => (
              <div
                key={idx}
                className={`t13a-log-item ${lg.type === 'error' ? 'error' : lg.type === 'warn' ? 'warn' : lg.type === 'success' ? 'success' : 'info'}`}
              >
                <span className="t13a-log-time">[{lg.ts}]</span>
                {lg.msg}
              </div>
            ))}
            {corrLogs.length === 0 && (
              <div className="t13a-log-empty">
                Log aktivitas koreksi akan ditampilkan di sini saat Pindai PDF dijalankan.
              </div>
            )}
            <div ref={logEndRef} />
          </div>
        </div>
      </details>
    </div>
  );
}
