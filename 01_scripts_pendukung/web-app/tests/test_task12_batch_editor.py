"""Uji perilaku Task 12 (Editor Tanggal Per Foto) di Chromium.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task12_batch_editor.py`.
Memakai dist Vite + fixture sintetis; tidak menyentuh data produksi.
"""

import base64
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DIST = (ROOT / "dist").resolve()
PANEL = (ROOT / "src/components/timemark/BatchDateEditorPanel.jsx").resolve()
PANEL_CSS = (ROOT / "src/components/timemark/BatchDateEditorPanel.css").resolve()
MODULE = (ROOT / "src/components/TimemarkModule.jsx").resolve()
GALLERY_CSS = (ROOT / "src/components/timemark/GalleryPanel.css").resolve()
MODAL = (ROOT / "src/components/timemark/BatchTimemarkEditorModal.jsx").resolve()

assert (DIST / "index.html").is_file(), "jalankan build Vite terlebih dahulu"

PNG_4X3 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAIAAAA7ljmRAAAAE0lEQVR4nGM0cAlhgAEmOAudAwAdYADOrLolEQAAAABJRU5ErkJggg=="
)
SOURCE = r"C:\Fixture\Foto"
TARGET = r"C:\Fixture\04_edited_photos"
BATCH_RUN_ID = "run-test-12b"


def photo(rel_dir, name, date_text, x, y):
    return {
        "name": name,
        "rawUrl": f"/fixture/raw/{rel_dir}/{name}",
        "editedUrl": f"/fixture/edited/{rel_dir}/{name}",
        "cleanUrl": f"/fixture/clean/{rel_dir}/{name}",
        "outputUrl": f"/fixture/out/{rel_dir}/{name}",
        "tempUrl": "",
        "url": f"/fixture/out/{rel_dir}/{name}",
        "hasRaw": True,
        "hasEdited": True,
        "hasClean": True,
        "hasTemp": False,
        "hasBackup": False,
        "hasOutput": True,
        "isCollage": False,
        "meta": {"dateText": date_text, "xPos": x, "yPos": y},
        "outputMeta": {"dateText": date_text, "xPos": x, "yPos": y},
    }


def assets_fixture():
    return [
        {
            "relDir": "A1", "relPath": "A1", "detail": "D1", "station": "STN A",
            "tim": "Tim A", "dateText": "28-11-2026", "category": "AXC",
            "targetFiles": [], "sourceFile": "", "hasEdited": True, "hasRaw": True,
            "isCollage": False,
            "photos": [
                photo("A1", "0.jpg", "28 November 2026", 14, 220),
                photo("A1", "50.jpg", "28 November 2026", 18, 230),
            ],
        },
        {
            "relDir": "B1", "relPath": "B1", "detail": "D2", "station": "STN B",
            "tim": "Tim B", "dateText": "29-11-2026", "category": "SINYAL",
            "targetFiles": [], "sourceFile": "", "hasEdited": True, "hasRaw": True,
            "isCollage": False,
            "photos": [
                photo("B1", "0.jpg", "29 November 2026", 20, 240),
                photo("B1", "50.jpg", "29 November 2026", 22, 242),
            ],
        },
    ]


def make_handler(state):
    def handler(route):
        req = route.request
        parsed = urlparse(req.url)
        path = unquote(parsed.path)
        if "/api/" not in path:
            if path.startswith("/fixture/"):
                return route.fulfill(body=PNG_4X3, content_type="image/png")
            file = (DIST / (path.strip("/") or "index.html")).resolve()
            if file.is_relative_to(DIST) and file.is_file():
                return route.fulfill(path=file)
            return route.abort()
        api = path.split("/api/")[-1]
        state["calls"].append(api)
        if api == "timemark/photos":
            qs = parse_qs(parsed.query)
            folder = unquote(qs.get("folder", [""])[0])
            state["photo_requests"].append(folder)
            if folder == SOURCE:
                assets = assets_fixture()
                if state.get("missing_output"):
                    assets[0]["photos"][0]["hasOutput"] = False
                    assets[0]["photos"][0]["outputUrl"] = ""
                    assets[0]["photos"][0]["cleanUrl"] = ""
            else:
                assets = []
            return route.fulfill(json=dict(ok=True, assets=assets, total=len(assets),
                                           message=f"Berhasil memindai {len(assets)} folder aset foto."))
        if api == "timemark/manual-edit":
            body = req.post_data_json or {}
            state["manual"].append(body)
            raw = str(body.get("rawRelPath") or "")
            fname = raw.split("/")[-1]
            meta = {
                fname: {
                    "xPos": body.get("xPos"), "yPos": body.get("yPos"),
                    "dateText": body.get("dateText"), "manualEdit": True,
                }
            }
            if body.get("applyToFolder"):
                meta["50.jpg"] = {"xPos": body.get("xPos"), "yPos": body.get("yPos"),
                                  "dateText": body.get("dateText"), "manualEdit": True}
            baked = bool(body.get("bakeStamp"))
            return route.fulfill(json={
                "ok": True, "meta": meta,
                "outputUrl": f"/fixture/out/updated/{fname}",
                "cleanUrl": f"/fixture/clean/updated/{fname}",
                "hasClean": True, "baked": baked,
                "message": "Tanggal berhasil ditempel ke JPG." if baked else "Tersimpan.",
            })
        if api == "timemark/bake-stamp":
            state["bake"].append(req.post_data_json or {})
            return route.fulfill(json={"ok": True, "stampedCount": 2, "message": "2 foto JPG ditempel."})
        if api == "timemark/batch-update-date":
            state["batch"].append(req.post_data_json or {})
            if state.get("batch_started"):
                state["status_polls"] = 0
                if state.get("delay_start"):
                    state["delayed_start"] = route
                    return
                start_payload = {"ok": True, "started": True, "total": 4,
                                 "message": "Memproses 4 foto..."}
                if not state.get("missing_run_id"):
                    start_payload["runId"] = BATCH_RUN_ID
                return route.fulfill(json=start_payload)
            return route.fulfill(json={"ok": True, "message": "Berhasil memperbarui tanggal pada 2 folder.",
                                       "processedFolders": 2})
        if api == "timemark/batch-date-status":
            state["status_polls"] = state.get("status_polls", 0) + 1
            if state.get("batch_started"):
                if state.get("status_http_fail"):
                    return route.fulfill(status=503, json={"ok": False, "error": "Status batch sementara tidak tersedia"})
                if state.get("status_malformed"):
                    return route.fulfill(status=200, body="{bukan json", content_type="application/json")
                fail_first = int(state.get("status_fail_first", 0))
                if fail_first and state["status_polls"] <= fail_first:
                    return route.fulfill(status=503, json={"ok": False, "error": "Gangguan sementara"})
                if state.get("status_mismatch"):
                    return route.fulfill(json={
                        "ok": True, "running": True, "phase": "processing",
                        "runId": "run-lain-14", "done": 2, "total": 4,
                        "processedPhotos": 1, "currentFolder": "Lain",
                        "cancelRequested": False, "resident": {"phase": "cpu", "message": "CPU aktif"},
                    })
                if state.get("batch_finish"):
                    return route.fulfill(json={
                        "ok": True, "running": False, "phase": "done", "runId": BATCH_RUN_ID,
                        "done": 4, "total": 4, "processedPhotos": 4, "processedFolders": 2,
                        "message": "4/4 foto berhasil diproses.",
                        "resident": {"phase": "cpu", "message": "CPU aktif"},
                    })
                if state.get("cancel_called"):
                    return route.fulfill(json={
                        "ok": True, "running": False, "phase": "cancelled", "cancelled": True,
                        "cancelRequested": True, "runId": BATCH_RUN_ID, "done": 1, "total": 4, "processedPhotos": 1,
                        "message": "Dibatalkan aman di batas foto: 1/4 foto selesai. Sisa foto belum diproses; klik Terapkan lagi untuk mengulang.",
                    })
                return route.fulfill(json={
                    "ok": True, "running": True, "phase": "processing", "runId": BATCH_RUN_ID,
                    "done": 0, "total": 4, "processedPhotos": 0, "currentFolder": "A1",
                    "cancelRequested": False, "resident": {"phase": "cpu", "message": "CPU aktif"},
                })
            return route.fulfill(json={"ok": True, "running": False, "phase": "idle", "runId": BATCH_RUN_ID})
        if api == "timemark/batch-date-cancel":
            state["cancel"].append(req.post_data_json or {})
            state["cancel_called"] = True
            return route.fulfill(json={
                "ok": True, "cancelled": True, "runId": BATCH_RUN_ID,
                "message": "Permintaan pembatalan diterima; berhenti aman di batas foto yang sedang selesai.",
            })
        if api in ("timemark/selection",):
            return route.fulfill(json={"ok": True, "excluded": []})
        if api == "fs/tree":
            return route.fulfill(json={"ok": True, "exists": True, "children": [], "items": [], "nodes": []})
        if api in ("timemark/status", "p3ste/status"):
            return route.fulfill(json={"running": False, "logs": [], "step_statuses": {}})
        return route.fulfill(json={"ok": True, "running": False, "logs": [], "assets": [], "files": [], "items": []})
    return handler


def new_page(browser, flags=None):
    page = browser.new_page(viewport=dict(width=1366, height=768), service_workers="block")
    page.set_default_timeout(12000)
    page.add_init_script(
        r"""localStorage.setItem('sintelis.timemark.groups', JSON.stringify({
            groups: {source: 'C:\\Fixture\\PDF', foto: 'C:\\Fixture\\Foto', edited: 'C:\\Fixture\\Foto\\edited', simpan: 'C:\\Fixture\\Output'},
            follow: {foto: false, edited: false, simpan: false}
        }))"""
    )
    state = dict(calls=[], photo_requests=[], manual=[], bake=[], batch=[], cancel=[], errors=[])
    if flags:
        state.update(flags)
    page.on("pageerror", lambda exc: state["errors"].append(str(exc)))
    page.route("**/*", make_handler(state))
    page.goto("https://fixture.invalid/")
    page.locator('nav [aria-label="Editor Tanggal Per Foto"]').click()
    page.wait_for_selector("#bdSourceInput")
    page.locator("#bdSourceInput").fill(SOURCE)
    page.locator("#bdSourceInput").press("Enter")
    page.wait_for_selector("#bdPhotoIndex")
    page.locator("#bdAdvancedToggle").click()
    page.wait_for_selector("#bdDateText")
    return page, state


def test_static_contract():
    src = PANEL.read_text(encoding="utf8")
    css = PANEL_CSS.read_text(encoding="utf8")
    modal = MODAL.read_text(encoding="utf8")
    for needle in [
        'id="bdTabEditor"', 'id="bdTabGaleri"', 'id="bdCmpAsli"', 'id="bdCmpEdit"',
        'id="bdCmpBanding"', 'id="bdPrev"', 'id="bdNext"', 'id="bdSourceInput"',
        'id="bdPickSource"', 'id="bdTargetInput"', 'id="bdPickTarget"',
        'id="bdDateInput"', 'id="bdRangeX"', 'id="bdRangeY"', 'id="bdResetPos"',
        'id="bdScopePhoto"', 'id="bdScopeFolder"', 'id="bdSaveChange"',
        'id="bdErasePhoto"', 'id="bdEditModal"', 'id="bdFilmstrip"',
        'id="bdApplyBatch"', 'id="bdBakeJpg"', 'id="bdBakeConfirm"', 'id="bdBakeCancel"',
        'id="bdBakeLocations"', 'id="bdBakeScopeLabel"', 'className="bdShell"',
        'id="bdCancelBatch"', 'id="bdExportMissing"', 'batch-date-cancel',
        'saveBlockedMissingOutput', 'Dibatalkan aman di batas foto',
        'className="photoField"', 'saveOnly: true', 'processImmediately: false',
        'bakeStamp: false', 'bakeStamp: true', 'applyToFolder',
    ]:
        assert needle in src, f"kontrak statis hilang: {needle}"
    assert "from './BatchTimemarkEditorModal'" in src, "modal harus menjadi komponen terpisah"
    assert "import { FolderExplorer } from '../ExplorerPanel'" in src
    assert "availableRoleKeys={['source', 'out']}" in src
    assert "04_edited_photos" in src
    assert ".bdModalOverlay" in css and ".bdPhotoCard" in css and ".bdCompare" in css
    assert ".photoField" in GALLERY_CSS.read_text(encoding="utf8")
    assert "export default function BatchTimemarkEditorModal" in modal
    assert "onSaved(data)" in modal and "bakeStamp: false" in modal
    module_src = MODULE.read_text(encoding="utf8")
    assert "FolderGroupsPanel" not in module_src, "panel folder lama tidak boleh dirender/diimpor"
    print("test_task12_batch_editor static: PASS")


def test_behavior_flow(browser):
    page, state = new_page(browser)
    try:
        # Panel folder lama tidak boleh tampil di Editor Tanggal Per Foto.
        assert page.locator(".fx-embed:visible").count() == 0, "Explorer pipeline lama tampil di batch-date"
        assert page.locator("aside[title^='Panel folder']:visible").count() == 0, "panel grup folder lama tampil di batch-date"
        assert page.get_by_text("FOLDER SUMBER PDF", exact=True).count() == 0, "grup folder lama tampil di batch-date"
        assert page.locator(".bdShell").bounding_box()["width"] >= 1000, "editor harus memakai lebar penuh"

        # Dua folder dengan nama JPG sama tetap terpisah.
        expect(page.locator("#bdFilmstrip button")).to_have_count(4)
        expect(page.locator("#bdPhotoIndex")).to_contain_text("1 / 4")
        captions = page.locator("#bdFilmstrip .bdThumbCaption").all_inner_texts()
        assert any("A1" in c and "0.jpg" in c for c in captions), captions
        assert any("B1" in c and "0.jpg" in c for c in captions), captions

        # Pilih B1/0.jpg lewat filmstrip; tanggal & posisi dari metadata B1.
        page.locator("#bdFilmstrip button", has_text="B1").first.click()
        expect(page.locator("#bdPhotoIndex")).to_contain_text("3 / 4")
        expect(page.locator("#bdDateText")).to_have_value("29 November 2026")
        expect(page.locator("#bdTargetInput")).to_have_value(TARGET)

        # Mode perbandingan Asli / Edit / Bandingkan.
        page.locator("#bdCmpAsli").click()
        expect(page.locator(".bdView .photo img").first).to_have_attribute("src", re_match(r"^/fixture/raw/B1/0\.jpg"))
        page.locator("#bdCmpEdit").click()
        expect(page.locator(".bdView .photo img").first).to_have_attribute("src", re_match(r"^/fixture/clean/B1/0\.jpg"))
        page.locator("#bdCmpBanding").click()
        expect(page.locator(".bdCompare .bdPhotoCol")).to_have_count(2)
        page.locator("#bdCmpEdit").click()

        # Ubah tanggal + slider X/Y lalu pindah foto dan kembali: draft bertahan.
        page.locator("#bdDateInput").fill("2026-12-01")
        page.locator("#bdRangeX").evaluate(
            "el => { const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; setter.call(el, '20'); el.dispatchEvent(new Event('input', { bubbles: true })); }"
        )
        expect(page.locator("#bdRangeX")).to_have_value("20")
        # Navigasi ke A1/0.jpg lalu kembali ke B1/0.jpg.
        page.locator("#bdFilmstrip button", has_text="A1").first.click()
        expect(page.locator("#bdPhotoIndex")).to_contain_text("1 / 4")
        page.locator("#bdFilmstrip button", has_text="B1").first.click()
        expect(page.locator("#bdPhotoIndex")).to_contain_text("3 / 4")
        expect(page.locator("#bdDateText")).to_have_value("Selasa, Des 01, 2026")

        # Drag kotak tanggal: Virtual Layer saja, tidak scan ulang, tidak bake.
        photos_before = len([c for c in state["calls"] if c == "timemark/photos"])
        box = page.locator(".bdStampBox").first
        bb = box.bounding_box()
        assert bb and bb["width"] > 10 and bb["height"] > 10, bb
        cx, cy = bb["x"] + 12, bb["y"] + bb["height"] / 2
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(cx + 26, cy + 12, steps=4)
        page.mouse.up()
        expect(page.locator(".bdFeedback")).to_contain_text("disimpan ke Virtual Layer")
        drag_body = state["manual"][-1]
        assert drag_body["rawRelPath"] == "B1/0.jpg", drag_body
        assert drag_body["saveOnly"] is True and drag_body["processImmediately"] is False, drag_body
        assert drag_body["bakeStamp"] is False and drag_body["eraseBehindBox"] is False, drag_body
        assert drag_body["applyToFolder"] is False, drag_body
        after_drag = len([c for c in state["calls"] if c == "timemark/photos"])
        assert after_drag == photos_before, "drag tidak boleh memicu scan ulang"

        # Hapus (LaMa) per foto: juga Virtual Layer murni, tanpa bake/scan ulang.
        page.locator("#bdErasePhoto").click()
        expect(page.locator(".bdFeedback")).to_contain_text("Area belakang tanggal")
        erase_body = state["manual"][-1]
        assert erase_body["eraseBehindBox"] is True, erase_body
        assert erase_body["saveOnly"] is True and erase_body["processImmediately"] is False, erase_body
        assert erase_body["bakeStamp"] is False, erase_body
        after_erase = len([c for c in state["calls"] if c == "timemark/photos"])
        assert after_erase == photos_before, "Hapus tidak boleh memicu scan ulang"

        # Simpan perubahan satu foto: applyToFolder false + pakai respons lokal.
        page.locator("#bdScopePhoto").click()
        page.locator("#bdSaveChange").click()
        expect(page.locator(".bdFeedback")).to_contain_text("Virtual Layer")
        save_body = state["manual"][-1]
        assert save_body["rawRelPath"] == "B1/0.jpg" and save_body["applyToFolder"] is False, save_body
        assert save_body["saveOnly"] is True and save_body["processImmediately"] is False, save_body
        assert save_body["bakeStamp"] is False, save_body
        after_save = len([c for c in state["calls"] if c == "timemark/photos"])
        assert after_save == photos_before, "simpan satu foto tidak boleh memicu scan ulang"

        # Simpan cakupan satu folder: applyToFolder true.
        page.locator("#bdScopeFolder").click()
        page.locator("#bdSaveChange").click()
        expect(page.locator(".bdFeedback")).to_contain_text("Virtual Layer folder")
        folder_save = state["manual"][-1]
        assert folder_save["applyToFolder"] is True and folder_save["saveOnly"] is True, folder_save
        after_folder_save = len([c for c in state["calls"] if c == "timemark/photos"])
        assert after_folder_save == photos_before, "simpan satu folder tidak perlu scan ulang"

        # Galeri menampilkan kedua folder dengan nama 0.jpg sama.
        page.locator("#bdTabGaleri").click()
        expect(page.locator(".bdAssetBlock")).to_have_count(2)
        expect(page.locator('.bdPhotoCard[data-photo="0.jpg"]')).to_have_count(2)
        expect(page.locator(".bdPhotoCard").first).to_be_visible()
        # Kembali ke editor lewat kartu foto.
        page.locator('.bdPhotoCard[data-photo="0.jpg"] .bdPhotoPick').nth(1).click()
        expect(page.locator("#bdPhotoIndex")).to_contain_text("/ 4")

        # Centang semua lalu Terapkan ke beberapa folder.
        page.locator("#bdSelectAll").click()
        page.locator("#bdApplyBatch").click()
        for _ in range(120):
            if state["batch"]:
                break
            page.wait_for_timeout(100)
        assert state["batch"], "batch-update-date tidak dipanggil"
        batch_body = state["batch"][-1]
        assert [f["relDir"] for f in batch_body["folders"]] == ["A1", "B1"], batch_body
        assert sorted(p for f in batch_body["folders"] for p in f["photos"]) == ["0.jpg", "0.jpg", "50.jpg", "50.jpg"], batch_body
        assert batch_body["sourceDir"] == SOURCE and batch_body["targetDir"] == TARGET, batch_body
        expect(page.locator("#bdApplyBatch")).to_be_enabled()
        page.wait_for_timeout(400)

        # Tempel Tanggal ke JPG: konfirmasi lokasi + cakupan, Batal tidak mengirim API fisik.
        page.locator("#bdFilmstrip button", has_text="A1").first.click()
        before_manual = len(state["manual"])
        before_bake = len(state["bake"])
        page.locator("#bdBakeJpg").click()
        expect(page.locator('[role="dialog"][aria-label="Konfirmasi Tempel Tanggal ke JPG"]')).to_be_visible()
        expect(page.locator("#bdBakeScopeLabel")).to_be_visible()
        expect(page.locator("#bdBakeLocations")).to_contain_text(TARGET)
        expect(page.locator("#bdBakeLocations")).to_contain_text(r"A1")
        page.locator("#bdBakeCancel").click()
        expect(page.locator('[role="dialog"][aria-label="Konfirmasi Tempel Tanggal ke JPG"]')).to_have_count(0)
        assert len(state["manual"]) == before_manual and len(state["bake"]) == before_bake, "Batal tidak boleh menempel JPG"

        # Konfirmasi cakupan foto -> manual-edit bakeStamp true (fisik).
        page.locator("#bdBakeJpg").click()
        page.locator("#bdBakeScopePhoto").click()
        expect(page.locator("#bdBakeScopeLabel")).to_contain_text("Foto ini")
        page.locator("#bdBakeConfirm").click()
        expect(page.locator(".bdFeedback")).to_contain_text("ditempel")
        photo_bake = state["manual"][-1]
        assert photo_bake["bakeStamp"] is True and photo_bake["saveOnly"] is False, photo_bake
        assert photo_bake["rawRelPath"].startswith("A1/"), photo_bake

        # Konfirmasi cakupan satu folder -> bake-stamp archive.
        page.locator("#bdBakeJpg").click()
        page.locator("#bdBakeScopeFolder").click()
        expect(page.locator("#bdBakeLocations")).to_contain_text(r"A1")
        page.locator("#bdBakeConfirm").click()
        expect(page.locator(".bdFeedback")).to_contain_text("2 foto JPG ditempel")
        bake_body = state["bake"][-1]
        assert bake_body["archive"] is True and bake_body["sourceDir"] == SOURCE, bake_body
        assert bake_body["targetDir"] == TARGET and bake_body["assetRelPaths"] == ["A1"], bake_body
        page.wait_for_timeout(200)

        # Modal Edit Posisi Timemark: simpan memakai respons tanpa scan ulang galeri.
        page.wait_for_selector("#bdEditModal")
        photos_before_modal = len([c for c in state["calls"] if c == "timemark/photos"])
        page.locator("#bdEditModal").click()
        expect(page.get_by_text("Edit Posisi Timemark")).to_be_visible()
        page.get_by_role("button", name="Simpan & Ekspor Foto Baru").click()
        expect(page.get_by_text(re_match("Timemark berhasil disimpan"))).to_be_visible()
        page.wait_for_timeout(300)
        photos_after_modal = len([c for c in state["calls"] if c == "timemark/photos"])
        assert photos_after_modal == photos_before_modal, "modal satu foto tidak boleh refresh/scan galeri penuh"

        # Explorer internal untuk sumber foto bebas.
        page.locator("#bdPickSource").click()
        expect(page.locator("#address:visible")).to_have_count(1)
        expect(page.locator("#address:visible")).to_have_value(SOURCE)
        page.keyboard.press("Escape")
        expect(page.locator("#address:visible")).to_have_count(0)

        assert not state["errors"], state["errors"]
        assert state["errors"] == []
    finally:
        page.close()
    print("test_task12_batch_editor behavior: PASS")


def test_missing_output_flow(browser):
    page, state = new_page(browser, {"missing_output": True})
    try:
        # Foto tanpa hasil edit: Simpan Virtual Layer dinonaktifkan, ada petunjuk + aksi ekspor jelas.
        expect(page.locator("#bdSaveChange")).to_be_disabled()
        expect(page.locator(".bdMissingOutput")).to_contain_text("Hasil edit foto ini belum tersedia")
        expect(page.locator("#bdExportMissing")).to_be_visible()
        page.locator("#bdScopeFolder").click()
        expect(page.locator("#bdSaveChange")).to_be_disabled()
        expect(page.locator(".bdMissingOutput")).to_contain_text("folder ini belum memiliki hasil edit")
        before_manual = len(state["manual"])
        page.locator("#bdExportMissing").click()
        for _ in range(120):
            if state["batch"]:
                break
            page.wait_for_timeout(100)
        assert state["batch"], "tombol ekspor harus memanggil Proses Timemark/batch"
        assert [f["relDir"] for f in state["batch"][-1]["folders"]] == ["A1"], state["batch"][-1]
        assert len(state["manual"]) == before_manual, "simpan Virtual Layer tidak boleh terkirim saat hasil kosong"
        # Folder B1 lengkap: simpan satu folder kembali tersedia.
        page.locator("#bdFilmstrip button", has_text="B1").first.click()
        expect(page.locator("#bdSaveChange")).to_be_enabled()
        expect(page.locator(".bdMissingOutput")).to_have_count(0)
        page.locator("#bdScopePhoto").click()
        expect(page.locator("#bdSaveChange")).to_be_enabled()
        assert not state["errors"], state["errors"]
    finally:
        page.close()
    print("test_task12_batch_editor missing output: PASS")


def test_batch_cancel_flow(browser):
    page, state = new_page(browser, {"batch_started": True, "delay_start": True})
    try:
        page.locator("#bdSelectAll").click()
        page.locator("#bdApplyBatch").click()
        cancel_btn = page.locator("#bdCancelBatch")
        expect(cancel_btn).to_be_visible()
        # Respons awal (berisi runId) belum diterima: batal tidak boleh aktif dulu.
        expect(cancel_btn).to_be_disabled()
        for _ in range(60):
            if state.get("delayed_start"):
                break
            page.wait_for_timeout(100)
        start_route = state.get("delayed_start")
        assert start_route, "permintaan start batch tidak tertahan untuk uji respons awal"
        state["delay_start"] = False
        start_route.fulfill(json={
            "ok": True, "started": True, "total": 4, "runId": BATCH_RUN_ID,
            "message": "Memproses 4 foto...",
        })
        expect(cancel_btn).to_be_enabled(timeout=12000)
        cancel_btn.click()
        for _ in range(60):
            if state["cancel"]:
                break
            page.wait_for_timeout(100)
        assert state["cancel"], "pembatalan batch harus memanggil endpoint terpisah"
        assert state["cancel"][-1].get("runId") == BATCH_RUN_ID, state["cancel"][-1]
        assert state["batch"], state["batch"]
        assert not state["errors"], state["errors"]
        expect(cancel_btn).to_be_disabled()
        expect(page.locator(".bdFeedback").first).to_contain_text("Dibatalkan aman", timeout=12000)
        expect(page.locator("#bdCancelBatch")).to_have_count(0)
        expect(page.locator("#bdApplyBatch")).to_be_enabled()
        # Ulangi setelah batal: pekerjaan yang sama bisa dijalankan lagi.
        state["batch_started"] = False
        before = len(state["batch"])
        page.locator("#bdApplyBatch").click()
        for _ in range(120):
            if len(state["batch"]) > before:
                break
            page.wait_for_timeout(100)
        assert len(state["batch"]) == before + 1, "retry batch tidak terkirim"
        expect(page.locator("#bdApplyBatch")).to_be_enabled()
        assert not state["errors"], state["errors"]
    finally:
        page.close()
    print("test_task12_batch_editor batch cancel: PASS")


def test_batch_missing_id_stops(browser):
    page, state = new_page(browser, {"batch_started": True, "missing_run_id": True})
    try:
        page.locator("#bdSelectAll").click()
        page.locator("#bdApplyBatch").click()
        feedback = page.locator(".bdFeedback").first
        expect(feedback).to_contain_text("Status batch tidak dapat dipastikan", timeout=5000)
        expect(feedback).to_contain_text("tanpa ID sesi")
        expect(page.locator("#bdCancelBatch")).to_have_count(0)
        expect(page.locator("#bdApplyBatch")).to_be_enabled()
        assert len(state["batch"]) == 1, state["batch"]
        assert state.get("status_polls", 0) == 0, state.get("status_polls")
        assert state["cancel"] == [], state["cancel"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()
    print("test_task12_batch_editor missing runId: PASS")


def test_batch_mismatch_stops(browser):
    page, state = new_page(browser, {"batch_started": True, "status_mismatch": True})
    try:
        page.locator("#bdSelectAll").click()
        page.locator("#bdApplyBatch").click()
        feedback = page.locator(".bdFeedback").first
        expect(feedback).to_contain_text("Status batch tidak dapat dipastikan", timeout=5000)
        expect(feedback).to_contain_text("sudah berganti")
        expect(page.locator("#bdCancelBatch")).to_have_count(0)
        expect(page.locator("#bdApplyBatch")).to_be_enabled()
        assert state.get("status_polls", 0) >= 1, state.get("status_polls")
        assert state["cancel"] == [], state["cancel"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()
    print("test_task12_batch_editor status mismatch: PASS")


def test_batch_status_failures_stop(browser):
    for flag, expected in (
        ("status_http_fail", "3 kali berturut-turut"),
        ("status_malformed", "respons status tidak valid"),
    ):
        page, state = new_page(browser, {"batch_started": True, flag: True})
        try:
            page.locator("#bdSelectAll").click()
            page.locator("#bdApplyBatch").click()
            feedback = page.locator(".bdFeedback").first
            expect(feedback).to_contain_text("Status batch tidak dapat dipastikan", timeout=8000)
            expect(feedback).to_contain_text("3 kali berturut-turut")
            expect(feedback).to_contain_text(expected)
            expect(page.locator("#bdCancelBatch")).to_have_count(0)
            expect(page.locator("#bdApplyBatch")).to_be_enabled()
            assert state.get("status_polls", 0) == 3, state.get("status_polls")
            page.wait_for_timeout(900)
            assert state.get("status_polls", 0) == 3, "polling harus berhenti setelah gagal berulang"
            assert state["cancel"] == [], state["cancel"]
            assert not state["errors"], state["errors"]
        finally:
            page.close()
    print("test_task12_batch_editor status failure: PASS")


def test_batch_transient_failure_recovers(browser):
    page, state = new_page(browser, {
        "batch_started": True, "status_fail_first": 2, "batch_finish": True,
    })
    try:
        page.locator("#bdSelectAll").click()
        page.locator("#bdApplyBatch").click()
        expect(page.locator(".bdFeedback").first).to_contain_text(
            "4/4 foto berhasil diproses", timeout=10000
        )
        expect(page.locator("#bdApplyBatch")).to_be_enabled()
        assert state.get("status_polls", 0) == 3, state.get("status_polls")
        assert state["cancel"] == [], state["cancel"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()
    print("test_task12_batch_editor transient status failure: PASS")


def test_batch_valid_status_keeps_monitoring(browser):
    page, state = new_page(browser, {"batch_started": True})
    try:
        page.locator("#bdSelectAll").click()
        page.locator("#bdApplyBatch").click()
        for _ in range(120):
            if state.get("status_polls", 0) >= 4:
                break
            page.wait_for_timeout(100)
        assert state.get("status_polls", 0) >= 4, state.get("status_polls")
        expect(page.locator("#bdCancelBatch")).to_be_enabled()
        expect(page.locator("#bdApplyBatch")).to_be_disabled()
        assert state["cancel"] == [], state["cancel"]
        state["batch_finish"] = True
        expect(page.locator(".bdFeedback").first).to_contain_text(
            "4/4 foto berhasil diproses", timeout=6000
        )
        expect(page.locator("#bdApplyBatch")).to_be_enabled()
        assert state.get("status_polls", 0) >= 5, state.get("status_polls")
        assert not state["errors"], state["errors"]
    finally:
        page.close()
    print("test_task12_batch_editor valid status keeps monitoring: PASS")


def re_match(pattern):
    import re
    return re.compile(pattern, re.I)


def main():
    test_static_contract()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            test_behavior_flow(browser)
            test_missing_output_flow(browser)
            test_batch_cancel_flow(browser)
            test_batch_missing_id_stops(browser)
            test_batch_mismatch_stops(browser)
            test_batch_status_failures_stop(browser)
            test_batch_transient_failure_recovers(browser)
            test_batch_valid_status_keeps_monitoring(browser)
        finally:
            browser.close()
    print("test_task12_batch_editor: PASS")


if __name__ == "__main__":
    main()
