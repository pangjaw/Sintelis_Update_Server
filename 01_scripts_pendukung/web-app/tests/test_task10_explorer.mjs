// Run with `node 01_scripts_pendukung/web-app/tests/test_task10_explorer.mjs`.
// Kontrak statis Task 10: Explorer internal multi-peran + integrasi Proses Timemark.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), 'utf8');
const explorer = read('components/ExplorerPanel.jsx');
const explorerCss = read('components/ExplorerPanel.css');
const timemark = read('components/TimemarkModule.jsx');
const batch = read('components/timemark/BatchDateEditorPanel.jsx');
const folderTree = read('components/FolderTreePanel.jsx');

// Satu Explorer internal nyata via /api/fs/tree, bukan simulasi/preview.
assert(explorer.includes('/api/fs/tree?path='), 'Explorer harus memakai /api/fs/tree');
assert(explorer.includes('encodeURIComponent(clean)') && explorer.includes('status=1'), 'Endpoint tree butuh path + status=1');
assert(explorer.includes('drilling') === false);
assert(explorer.includes("const DRAG_MIME = 'application/x-sintelis-folder'"), 'MIME seret internal hilang');
assert(explorer.includes('onContextMenu') && explorer.includes('onTouchStart'), 'Menu klik kanan / tekan lama hilang');
assert(explorer.includes('aria-label="Pilih peran folder"'), 'Pemilih peran hilang');
assert(explorer.includes("'Konflik: Sumber PDF dan PDF target menunjuk folder yang sama"), 'Validasi konflik peran hilang');
assert(explorer.includes('photoEditConflict') && explorer.includes('Konflik: Folder foto ekstraksi dan folder foto hasil edit menunjuk folder yang sama'), 'Validasi konflik foto mentah vs hasil edit hilang');
assert(timemark.includes('validateExplorerRoles') && timemark.includes('pipelineErrors.length > 0'), 'Validasi frontend sebelum mengirim hilang');
assert(explorer.includes("role === 'out' && !overwrite"), 'Konflik folder hasil harus berbasis aturan mode');
assert(explorer.includes('next === true') || explorer.includes('=== true'), 'Normalisasi boolean ketat hilang');
assert(explorer.includes('#role-select') || explorer.includes('id="role-select"'));
assert(explorer.includes('id="btn-confirm"') && explorer.includes('id="btn-cancel"'), 'Konfirmasi/Batal belum ada');
assert(explorer.includes('id="address"') && explorer.includes('id="search"'));
assert(explorer.includes('id="overwrite"') && explorer.includes('disabled={overwriteDisabled}'));
// 2 folder: Timpa Langsung tidak tersedia.
assert(explorer.includes("mode === 'maintenance' && Number(dual) === 2"), 'Aturan 2 folder hilang');
assert(explorer.includes("_merged.pdf"), 'Contoh hasil Pemeriksaan _merged.pdf hilang');

// Gaya responsif mengikuti preview dan tidak memaksa lebar.
for (const rule of ['.fx-overlay', '.fx-embed', '.fx-layout', '.row-item', '.role-card', '.ctx', '@media (max-width: 759px)']) {
  assert(explorerCss.includes(rule), `CSS Explorer hilang: ${rule}`);
}

// Integrasi Proses Timemark: Explorer inline + mode/dual + role otomatis/manual.
assert(timemark.includes("import { FolderExplorer } from './ExplorerPanel'"));
assert(timemark.includes('<FolderExplorer') && timemark.includes('inline'), 'Explorer inline belum dipasang di Proses Timemark');
assert(timemark.includes('onModeChange={handleExplorerMode}') && timemark.includes('onDualChange={handleExplorerDual}'));
assert(timemark.includes('onAssignRole={handleExplorerAssign}') && timemark.includes('onSetManual={handleExplorerManual}'));
assert(timemark.includes('onOverwriteChange={handleExplorerOverwrite}'));
assert(timemark.includes('next === true'), 'Timemark harus mengirim boolean ketat');
assert(timemark.includes('overwriteOriginal: isOverwriteActive'));
assert(timemark.includes('Tahapan proses') && timemark.includes('Log aktivitas'));

// BatchDateEditor memakai Explorer internal, terpisah dari pipeline.
assert(batch.includes("import { FolderExplorer } from '../ExplorerPanel'"));
assert(batch.includes('<FolderExplorer') && batch.includes("availableRoleKeys={['source', 'out']}"));
assert(batch.includes("manualSourceRef.current = true"));
assert(batch.includes('04_edited_photos'));
assert(batch.includes('setExplorerRole'), 'Tombol pilih folder bebas belum membuka Explorer internal');

// WIP picker lama tidak boleh tertinggal/terpasang ganda.
assert(!folderTree.includes('FolderPickerModal'), 'FolderPickerModal WIP masih ada');
assert(!timemark.includes('FolderPickerModal') && !batch.includes('FolderPickerModal'));
assert(folderTree.includes('FolderGroupsPanel'), 'Ekspor kompatibilitas FolderGroupsPanel harus tetap ada');

console.log('test_task10_explorer: PASS');
