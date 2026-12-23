// Run with `node 01_scripts_pendukung/web-app/tests/test_task8_ui_removal.mjs`.
// Kontrak Task 8: UI Audit Personil dilepas dari CorrectionPanel, tetapi API,
// mesin, cache, koreksi core, dan akses lewat Editor Dokumen tetap ada.

import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';

const root = new URL('../../../', import.meta.url);
const read = (rel) => readFileSync(new URL(rel, root), 'utf8');

const panel = read('01_scripts_pendukung/web-app/src/components/timemark/CorrectionPanel.jsx');
assert.doesNotMatch(panel, /\/api\/timemark\/audit-personil/);
assert.doesNotMatch(panel, /handleAuditPersonil/);
assert.doesNotMatch(panel, /Audit & Koreksi Personil/);
assert.doesNotMatch(panel, /persScanning|persReport|persFeedback/);
assert.match(panel, /\/api\/timemark\/koreksi-serat-optik/);
assert.match(panel, /Window Log Koreksi/);
assert.match(panel, /onPickFolder/);

const handler = read('01_scripts_pendukung/web-app/run_desktop_webview.py');
assert.match(handler, /\/api\/timemark\/audit-personil/);
assert.match(handler, /_handle_timemark_audit_personil/);

assert.ok(existsSync(new URL('01_scripts_pendukung/web-app/timemark_engine/audit_and_correct_personnel.py', root)));
const engine = read('01_scripts_pendukung/web-app/timemark_engine/audit_and_correct_personnel.py');
assert.match(engine, /def audit_folder/);
assert.match(engine, /def auto_correct_files/);
assert.match(engine, /def correct_no_sc_file/);

const personnel = read('01_scripts_pendukung/web-app/src/components/PersonnelChangerSubTab.jsx');
const dateChanger = read('01_scripts_pendukung/web-app/src/components/DateChangerPanel.jsx');
assert.match(personnel, /export default function PersonnelChangerSubTab/);
assert.match(dateChanger, /<PersonnelChangerSubTab/);

const architecture = read('03_vault_docs/Architecture.md');
assert.match(architecture, /Panduan Pemulihan Audit & Koreksi Personil/);
assert.match(architecture, /4abfdfb/);

console.log('test_task8_ui_removal: PASS');
