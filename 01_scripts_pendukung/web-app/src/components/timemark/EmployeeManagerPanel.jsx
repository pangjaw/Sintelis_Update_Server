import { useState, useEffect, useMemo } from 'react';

function employeeKey(kind, index) {
  return `${kind}:${index}`;
}

export default function EmployeeManagerPanel({ onSubTabChange }) {
  const [presets, setPresets] = useState([]);
  const [activePresetId, setActivePresetId] = useState('');
  const [resor, setResor] = useState({ nama: '', nipp: '', no_sc: '' });
  const [kaurList, setKaurList] = useState([]);
  const [pncList, setPncList] = useState([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedEmployee, setSelectedEmployee] = useState(null);

  // Load employee data from backend
  const fetchEmployeeData = async () => {
    setLoading(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/timemark/pegawai');
      if (res.ok) {
        const data = await res.json();
        if (data.presets) {
          setPresets(data.presets);
          setActivePresetId(data.active_preset_id || (data.presets[0]?.id || ''));
        }
        if (data.daftar_pegawai) {
          setResor(data.daftar_pegawai.resor || { nama: '', nipp: '', no_sc: '' });
          setKaurList(data.daftar_pegawai.kaur || []);
          setPncList(data.daftar_pegawai.pnc || []);
        }
        setSelectedEmployee({ kind: 'resor', index: 0 });
      } else {
        setFeedback({ type: 'error', text: 'Gagal memuat data profil pegawai dari server.' });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Koneksi gagal: ' + err.message });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchEmployeeData();
  }, []);

  // Switch preset
  const handleSelectPreset = (presetId) => {
    setActivePresetId(presetId);
    const selected = presets.find(p => p.id === presetId);
    if (selected && selected.data) {
      setResor(selected.data.resor || { nama: '', nipp: '', no_sc: '' });
      setKaurList(selected.data.kaur || []);
      setPncList(selected.data.pnc || []);
      setSelectedEmployee({ kind: 'resor', index: 0 });
      setFeedback({ type: 'info', text: `Preset "${selected.name}" dimuat. Klik "Simpan data" untuk mengaktifkan.` });
    }
  };

  // Daftar gabungan KUPT/KAUR/PNC untuk tabel dan detail
  const allEmployees = useMemo(() => {
    const list = [];
    list.push({
      key: employeeKey('resor', 0),
      kind: 'resor',
      index: 0,
      data: resor || {},
      jabatan: (resor && (resor.jabatan || 'KUPT')) || 'KUPT',
      tim: (resor && resor.tim) || '—'
    });
    (Array.isArray(kaurList) ? kaurList : []).forEach((k, idx) => {
      list.push({
        key: employeeKey('kaur', idx),
        kind: 'kaur',
        index: idx,
        data: k || {},
        jabatan: (k && (k.jabatan || 'KAUR')) || 'KAUR',
        tim: (k && k.tim) || '—'
      });
    });
    (Array.isArray(pncList) ? pncList : []).forEach((p, idx) => {
      list.push({
        key: employeeKey('pnc', idx),
        kind: 'pnc',
        index: idx,
        data: p || {},
        jabatan: (p && (p.jabatan || 'PNC')) || 'PNC',
        tim: (p && p.tim) || '—'
      });
    });
    return list;
  }, [resor, kaurList, pncList]);

  const filteredEmployees = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return allEmployees;
    return allEmployees.filter((e) => {
      const d = e.data || {};
      return `${d.nama || ''} ${d.nipp || ''} ${d.no_sc || ''} ${e.jabatan || ''} ${e.tim || ''}`.toLowerCase().includes(q);
    });
  }, [allEmployees, searchQuery]);

  const selectedEntry = useMemo(() => {
    if (selectedEmployee) {
      const hit = allEmployees.find(
        (e) => e.kind === selectedEmployee.kind && e.index === selectedEmployee.index
      );
      if (hit) return hit;
    }
    return allEmployees[0] || null;
  }, [allEmployees, selectedEmployee]);

  const selectRow = (entry) => {
    setSelectedEmployee({ kind: entry.kind, index: entry.index });
  };

  // Update field pegawai terpilih; perubahan Jabatan KAUR/PNC memindahkan daftar.
  const updateSelected = (field, value) => {
    if (!selectedEntry) return;
    const { kind, index } = selectedEntry;
    if (field === 'jabatan' && kind !== 'resor' && (value === 'KAUR' || value === 'PNC')) {
      const targetKind = value === 'KAUR' ? 'kaur' : 'pnc';
      if (targetKind !== kind) {
        const sourceList = kind === 'kaur' ? kaurList : pncList;
        const item = { ...sourceList[index], jabatan: value };
        const nextSource = sourceList.filter((_, i) => i !== index);
        if (kind === 'kaur') {
          setKaurList(nextSource);
          const newIndex = pncList.length;
          setPncList((prev) => [...prev, item]);
          setSelectedEmployee({ kind: 'pnc', index: newIndex });
        } else {
          setPncList(nextSource);
          const newIndex = kaurList.length;
          setKaurList((prev) => [...prev, item]);
          setSelectedEmployee({ kind: 'kaur', index: newIndex });
        }
        return;
      }
    }
    if (kind === 'resor') {
      setResor((prev) => ({ ...prev, [field]: value }));
    } else if (kind === 'kaur') {
      setKaurList((prev) => prev.map((x, i) => (i === index ? { ...x, [field]: value } : x)));
    } else {
      setPncList((prev) => prev.map((x, i) => (i === index ? { ...x, [field]: value } : x)));
    }
  };

  const handleAddPegawai = () => {
    const newIndex = pncList.length;
    setPncList((prev) => [...prev, { nama: '', nipp: '', no_sc: '', jabatan: 'PNC', tim: 'Tim 1', ttd: '' }]);
    setSelectedEmployee({ kind: 'pnc', index: newIndex });
    setFeedback({ type: 'info', text: 'Pegawai baru ditambahkan. Lengkapi detail lalu klik "Simpan data".' });
  };

  const handleRemoveSelected = () => {
    if (!selectedEntry) return;
    if (selectedEntry.kind === 'resor') {
      setFeedback({ type: 'error', text: 'KUPT/Resor tidak dapat dihapus. Ubah datanya melalui detail pegawai.' });
      return;
    }
    const { kind, index } = selectedEntry;
    if (kind === 'kaur') setKaurList((prev) => prev.filter((_, i) => i !== index));
    else setPncList((prev) => prev.filter((_, i) => i !== index));
    setSelectedEmployee(null);
    setFeedback({ type: 'info', text: 'Pegawai dihapus dari daftar. Klik "Simpan data" untuk menyimpan perubahan.' });
  };

  const handlePickSignature = async () => {
    if (!selectedEntry) return;
    try {
      const res = await fetch('/api/select-file', { method: 'POST' });
      const data = await res.json();
      if (data && data.path) {
        updateSelected('ttd', data.path);
        setFeedback({ type: 'info', text: `Tanda tangan dipilih: ${data.path}` });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Gagal memilih tanda tangan: ' + err.message });
    }
  };

  const validateEmployees = () => {
    if (!String(resor.nama || '').trim()) return 'Nama KUPT/Resor wajib diisi.';
    for (let i = 0; i < kaurList.length; i += 1) {
      if (!String(kaurList[i]?.nama || '').trim()) return `Nama KAUR baris ${i + 1} wajib diisi.`;
    }
    for (let i = 0; i < pncList.length; i += 1) {
      if (!String(pncList[i]?.nama || '').trim()) return `Nama PNC baris ${i + 1} wajib diisi.`;
    }
    return '';
  };

  // Save current changes to the active/opened preset
  const handleSaveCurrentPreset = async () => {
    if (!activePresetId) {
      alert('Pilih preset terlebih dahulu.');
      return;
    }
    const presetIndex = presets.findIndex(p => p.id === activePresetId);
    if (presetIndex === -1) {
      alert('Preset tidak ditemukan dalam daftar.');
      return;
    }
    const validationError = validateEmployees();
    if (validationError) {
      setFeedback({ type: 'error', text: validationError });
      return;
    }

    setSaving(true);
    setFeedback(null);
    try {
      const updatedPresets = [...presets];
      const targetPreset = updatedPresets[presetIndex];
      updatedPresets[presetIndex] = {
        ...targetPreset,
        updated_at: new Date().toISOString(),
        data: {
          resor,
          kaur: kaurList,
          pnc: pncList
        }
      };

      const payload = {
        active_preset_id: activePresetId,
        presets: updatedPresets,
        daftar_pegawai: {
          resor,
          kaur: kaurList,
          pnc: pncList
        }
      };

      const res = await fetch('/api/timemark/pegawai', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      const result = await res.json();
      if (res.ok && result.ok) {
        setPresets(updatedPresets);
        setFeedback({
          type: 'success',
          text: `✓ Perubahan berhasil disimpan ke preset "${targetPreset.name}" dan aktif sebagai profil utama!`
        });
      } else {
        setFeedback({
          type: 'error',
          text: 'Gagal menyimpan preset: ' + (result.error || 'Terjadi kesalahan')
        });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat penyimpanan: ' + err.message });
    } finally {
      setSaving(false);
    }
  };

  // Save current profile to backend
  const handleSaveActive = async () => {
    const validationError = validateEmployees();
    if (validationError) {
      setFeedback({ type: 'error', text: validationError });
      return;
    }
    setSaving(true);
    setFeedback(null);
    try {
      let updatedPresets = presets;
      if (activePresetId) {
        const pIdx = presets.findIndex(p => p.id === activePresetId);
        if (pIdx !== -1) {
          updatedPresets = [...presets];
          updatedPresets[pIdx] = {
            ...updatedPresets[pIdx],
            updated_at: new Date().toISOString(),
            data: { resor, kaur: kaurList, pnc: pncList }
          };
          setPresets(updatedPresets);
        }
      }

      const payload = {
        active_preset_id: activePresetId,
        presets: updatedPresets,
        daftar_pegawai: {
          resor,
          kaur: kaurList,
          pnc: pncList
        }
      };

      const res = await fetch('/api/timemark/pegawai', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      const result = await res.json();
      if (res.ok && result.ok) {
        setFeedback({ type: 'success', text: '✓ Profil pegawai berhasil disimpan dan otomatis aktif untuk seluruh fitur!' });
      } else {
        setFeedback({ type: 'error', text: 'Gagal menyimpan: ' + (result.error || 'Terjadi kesalahan') });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat penyimpanan: ' + err.message });
    } finally {
      setSaving(false);
    }
  };

  // Create new preset
  const handleSaveNewPreset = async () => {
    const validationError = validateEmployees();
    if (validationError) {
      setFeedback({ type: 'error', text: validationError });
      return;
    }
    const name = prompt('Masukkan nama preset baru (contoh: Reguler Shift Pagi, Roster 2026):');
    if (!name || !name.trim()) return;

    setSaving(true);
    try {
      const newPreset = {
        id: 'preset_' + Date.now(),
        name: name.trim(),
        created_at: new Date().toISOString(),
        data: {
          resor,
          kaur: kaurList,
          pnc: pncList
        }
      };

      const updatedPresets = [...presets, newPreset];
      const res = await fetch('/api/timemark/pegawai', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          active_preset_id: newPreset.id,
          presets: updatedPresets,
          daftar_pegawai: {
            resor,
            kaur: kaurList,
            pnc: pncList
          }
        })
      });

      if (res.ok) {
        setPresets(updatedPresets);
        setActivePresetId(newPreset.id);
        setFeedback({ type: 'success', text: `✓ Preset "${name}" berhasil dibuat dan diaktifkan.` });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Gagal membuat preset: ' + err.message });
    } finally {
      setSaving(false);
    }
  };

  // Export / Backup all presets to JSON file
  const handleExportPresets = async () => {
    setLoading(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/timemark/export-presets', { method: 'POST' });
      const data = await res.json();
      if (res.ok && data.ok) {
        setFeedback({
          type: 'success',
          text: `✓ ${data.message || 'Cadangan preset berhasil disimpan!'}`
        });
      } else if (data.cancelled) {
        // User cancelled dialog
      } else {
        setFeedback({
          type: 'error',
          text: 'Gagal mengekspor cadangan: ' + (data.error || 'Terjadi kesalahan')
        });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat ekspor: ' + err.message });
    } finally {
      setLoading(false);
    }
  };

  // Import / Restore presets from JSON backup file
  const handleImportPresets = async () => {
    setLoading(true);
    setFeedback(null);
    try {
      const res = await fetch('/api/timemark/import-presets', { method: 'POST' });
      const data = await res.json();
      if (res.ok && data.ok) {
        if (data.presets) {
          setPresets(data.presets);
          const actId = data.active_preset_id || data.presets[0]?.id;
          setActivePresetId(actId);
          const activeObj = data.presets.find(p => p.id === actId);
          if (activeObj && activeObj.data) {
            setResor(activeObj.data.resor || { nama: '', nipp: '', no_sc: '' });
            setKaurList(activeObj.data.kaur || []);
            setPncList(activeObj.data.pnc || []);
            setSelectedEmployee({ kind: 'resor', index: 0 });
          }
        }
        setFeedback({
          type: 'success',
          text: `✓ ${data.message || 'Preset berhasil dipulihkan dari cadangan!'}`
        });
      } else if (data.cancelled) {
        // User cancelled dialog
      } else {
        setFeedback({
          type: 'error',
          text: 'Gagal memulihkan preset: ' + (data.error || 'Terjadi kesalahan')
        });
      }
    } catch (err) {
      setFeedback({ type: 'error', text: 'Galat pemulihan: ' + err.message });
    } finally {
      setLoading(false);
    }
  };

  const detailData = selectedEntry?.data || {};
  const detailKind = selectedEntry?.kind || 'resor';
  const detailJabatan = detailKind === 'resor'
    ? (detailData.jabatan || 'KUPT')
    : (detailKind === 'kaur'
      ? (detailData.jabatan === 'PNC' ? 'PNC' : 'KAUR')
      : (detailData.jabatan === 'KAUR' ? 'KAUR' : 'PNC'));
  const detailTim = detailData.tim || '';

  return (
    <div className="t13c-page" data-panel="users">
      <div className="t13c-toolbar">
        <button type="button" className="t13c-btn primary" onClick={handleAddPegawai} disabled={saving}>
          + Tambah pegawai
        </button>
        <input
          type="search"
          className="t13c-search t13c-grow"
          aria-label="Cari pegawai"
          placeholder="Cari di tabel..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
        <span className="t13c-spacer" />
        <span className="t13c-note">{allEmployees.length} pegawai</span>
      </div>

      {feedback && (
        <div className={`t13c-banner ${feedback.type === 'success' ? 'success' : feedback.type === 'error' ? 'error' : 'info'}`} role="status">
          {feedback.text}
        </div>
      )}

      <div className="t13c-split">
        <section className="t13c-center" aria-label="Daftar pegawai">
          <div className="t13c-table-wrap">
            <table className="t13c-table" aria-label="Tabel data pegawai">
              <thead>
                <tr>
                  <th>Nama</th>
                  <th>Jabatan</th>
                  <th>Tim</th>
                  <th aria-label="Edit" />
                </tr>
              </thead>
              <tbody>
                {filteredEmployees.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="t13c-empty">
                      {loading ? 'Memuat data pegawai…' : 'Tidak ada pegawai yang cocok dengan pencarian.'}
                    </td>
                  </tr>
                ) : (
                  filteredEmployees.map((entry) => {
                    const isSel = selectedEntry && selectedEntry.key === entry.key;
                    return (
                      <tr
                        key={entry.key}
                        className={isSel ? 'selected' : ''}
                        aria-selected={isSel}
                        onClick={() => selectRow(entry)}
                      >
                        <td title={entry.data.nama || ''}>{entry.data.nama || '(belum diisi)'}</td>
                        <td>{entry.jabatan}</td>
                        <td>{entry.tim}</td>
                        <td>
                          <button
                            type="button"
                            className="t13c-btn compact"
                            aria-label={`Edit ${entry.data.nama || 'pegawai'}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              selectRow(entry);
                            }}
                          >
                            Edit
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>

        <aside className="t13c-side" aria-label="Detail pegawai">
          <h3>Detail pegawai</h3>
          {selectedEntry ? (
            <>
              <div className="t13c-field">
                <label htmlFor="t13c-emp-nama">Nama</label>
                <input
                  id="t13c-emp-nama"
                  type="text"
                  value={detailData.nama || ''}
                  placeholder="Nama lengkap pegawai"
                  onChange={(e) => updateSelected('nama', e.target.value)}
                />
              </div>
              <div className="t13c-grid2">
                <div className="t13c-field">
                  <label htmlFor="t13c-emp-nipp">NIPP</label>
                  <input
                    id="t13c-emp-nipp"
                    type="text"
                    value={detailData.nipp || ''}
                    placeholder="NIPP"
                    onChange={(e) => updateSelected('nipp', e.target.value)}
                  />
                </div>
                <div className="t13c-field">
                  <label htmlFor="t13c-emp-sc">No. SC</label>
                  <input
                    id="t13c-emp-sc"
                    type="text"
                    value={detailData.no_sc || ''}
                    placeholder="No. SC"
                    onChange={(e) => updateSelected('no_sc', e.target.value)}
                  />
                </div>
              </div>
              <div className="t13c-field">
                <label htmlFor="t13c-emp-jabatan">Jabatan</label>
                {detailKind === 'resor' ? (
                  <select id="t13c-emp-jabatan" value={detailJabatan} disabled>
                    <option value={detailJabatan}>{detailJabatan}</option>
                  </select>
                ) : (
                  <select
                    id="t13c-emp-jabatan"
                    value={detailJabatan}
                    onChange={(e) => updateSelected('jabatan', e.target.value)}
                  >
                    <option value="KAUR">KAUR</option>
                    <option value="PNC">PNC</option>
                  </select>
                )}
              </div>
              <div className="t13c-field">
                <label htmlFor="t13c-emp-tim">Tim</label>
                <select
                  id="t13c-emp-tim"
                  value={detailTim}
                  disabled={detailKind === 'resor'}
                  onChange={(e) => updateSelected('tim', e.target.value)}
                >
                  <option value="">—</option>
                  <option value="Tim 1">Tim 1</option>
                  <option value="Tim 2">Tim 2</option>
                  <option value="Tim 3">Tim 3</option>
                </select>
              </div>
              <div className="t13c-field">
                <span>Tanda tangan</span>
                <div className="t13c-signature" title={detailData.ttd || ''}>
                  {detailData.ttd || 'Belum ada berkas tanda tangan'}
                </div>
                <button type="button" className="t13c-btn compact" onClick={handlePickSignature}>
                  Pilih tanda tangan
                </button>
              </div>

              <button
                type="button"
                className="t13c-btn primary full"
                onClick={handleSaveActive}
                disabled={saving}
              >
                {saving ? 'Menyimpan...' : 'Simpan data'}
              </button>
              {detailKind !== 'resor' && (
                <button type="button" className="t13c-btn danger compact" onClick={handleRemoveSelected} disabled={saving}>
                  Hapus pegawai
                </button>
              )}

              <div className="t13c-section">
                <h3>Profil &amp; preset</h3>
                <div className="t13c-field">
                  <label htmlFor="t13c-emp-preset">Profil pegawai</label>
                  <select
                    id="t13c-emp-preset"
                    value={activePresetId}
                    onChange={(e) => handleSelectPreset(e.target.value)}
                  >
                    {presets.length === 0 && <option value="">Standar</option>}
                    {presets.map((p) => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </select>
                </div>
                <div className="t13c-grid2">
                  <button
                    type="button"
                    className="t13c-btn compact"
                    onClick={handleSaveCurrentPreset}
                    disabled={saving || !activePresetId}
                    title="Simpan perubahan langsung ke preset yang sedang dibuka ini"
                  >
                    Simpan preset
                  </button>
                  <button
                    type="button"
                    className="t13c-btn compact"
                    onClick={handleSaveNewPreset}
                    disabled={saving}
                    title="Simpan data saat ini sebagai preset baru"
                  >
                    + Preset baru
                  </button>
                  <button
                    type="button"
                    className="t13c-btn compact"
                    onClick={handleExportPresets}
                    disabled={saving || loading}
                    title="Ekspor seluruh preset ke berkas JSON cadangan"
                  >
                    Cadangkan
                  </button>
                  <button
                    type="button"
                    className="t13c-btn compact"
                    onClick={handleImportPresets}
                    disabled={saving || loading}
                    title="Pulihkan preset dari berkas JSON cadangan"
                  >
                    Pulihkan
                  </button>
                </div>
                <button type="button" className="t13c-btn compact" onClick={fetchEmployeeData} disabled={saving || loading}>
                  Muat ulang
                </button>
              </div>
            </>
          ) : (
            <div className="t13c-hint">Belum ada data pegawai. Klik "+ Tambah pegawai".</div>
          )}
        </aside>
      </div>

      <footer className="t13c-foot">
        <div className="t13c-foot-links">
          <button type="button" className="t13c-link" onClick={() => onSubTabChange && onSubTabChange('schedule')}>Jadwal Pekerjaan</button>
          <button type="button" className="t13c-link" onClick={() => onSubTabChange && onSubTabChange('export')}>Export Data Checklist</button>
        </div>
        <span className="t13c-spacer" />
        <small className="t13c-note">{allEmployees.length} pegawai · {presets.length} preset</small>
      </footer>
    </div>
  );
}
