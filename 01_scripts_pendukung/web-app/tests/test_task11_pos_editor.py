"""Uji perilaku Task 11 (Editor Posisi Tanggal per File) di Chromium.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task11_pos_editor.py`.
Memakai dist hasil build Vite + data sintetis; tidak menyentuh data lapangan.
"""

import base64
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DIST = (ROOT / "dist").resolve()
GALLERY = (ROOT / "src/components/timemark/GalleryPanel.jsx").resolve()
GALLERY_CSS = (ROOT / "src/components/timemark/GalleryPanel.css").resolve()
TIMEMARK = (ROOT / "src/components/TimemarkModule.jsx").resolve()
CROP_MODAL = (ROOT / "src/components/timemark/ManualCropModal.jsx").resolve()

assert (DIST / "index.html").is_file(), "jalankan build Vite terlebih dahulu"

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Z1ZkAAAAASUVORK5CYII="
)
PNG_4X3 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAIAAAA7ljmRAAAAE0lEQVR4nGM0cAlhgAEmOAudAwAdYADOrLolEQAAAABJRU5ErkJggg=="
)

FIXTURE = r"C:\Fixture\PDF"
FOTO = r"C:\Fixture\Foto"
TARGET = r"C:\Fixture\PDF"
EDITED = r"C:\Fixture\Foto\edited"
ACTION_APIS = {
    "timemark/manual-edit", "timemark/process-single", "timemark/remerge-single",
    "timemark/bake-stamp", "timemark/fast-update", "timemark/replace-photo",
    "timemark/revert-photo", "timemark/swap-photo", "timemark/crop-collage-single",
}


def photo(name, date_text="", extra=None):
    item = {
        "name": name,
        "rawUrl": f"/fixture/raw/{name}",
        "editedUrl": f"/fixture/edited/{name}",
        "cleanUrl": f"/fixture/clean/{name}",
        "tempUrl": "",
        "url": f"/fixture/edited/{name}",
        "hasRaw": True,
        "hasEdited": True,
        "hasClean": True,
        "hasTemp": False,
        "hasBackup": False,
        "isCollage": False,
        "meta": {"dateText": date_text},
    }
    if extra:
        item.update(extra)
    return item


def mixed_assets():
    return [
        {
            "relDir": "A1", "relPath": "A1", "detail": "A1", "station": "STN A",
            "tim": "Tim A", "dateText": "28-11-2026", "category": "AXC",
            "targetFiles": ["fileA.pdf"], "sourceFile": "srcA.pdf", "sourceFiles": ["srcA.pdf"],
            "hasEdited": True, "hasRaw": True, "isCollage": False,
            "photos": [
                photo("0.jpg", "28 November 2026"),
                photo("50.jpg", "28 November 2026"),
                photo("100.jpg", "28 November 2026"),
            ],
        },
        {
            "relDir": "B1", "relPath": "B1", "detail": "B2", "station": "STN B",
            "tim": "Tim B", "dateText": "29-11-2026", "category": "SINYAL",
            "targetFiles": ["fileB.pdf"], "sourceFile": "srcB.pdf", "sourceFiles": ["srcB.pdf"],
            "hasEdited": True, "hasRaw": True, "isCollage": False,
            "photos": [
                photo("0.jpg", "28 November 2026"),
                photo("50.jpg", "29 November 2026"),
            ],
        },
        {
            "relDir": "C1", "relPath": "C1", "detail": "C3", "station": "STN A",
            "tim": "", "dateText": "", "category": "",
            "targetFiles": [], "sourceFile": "srcC.pdf", "sourceFiles": ["srcC.pdf"],
            "hasEdited": False, "hasRaw": True, "isCollage": False,
            "photos": [
                photo("0.jpg", "", {"meta": {"ocrFailed": True}}),
            ],
        },
    ]


def empty_meta_assets():
    return [
        {
            "relDir": "D1", "relPath": "D1", "detail": "D1", "station": "STN D",
            "tim": "", "dateText": "", "category": "",
            "targetFiles": [], "sourceFile": "srcD.pdf", "sourceFiles": ["srcD.pdf"],
            "hasEdited": True, "hasRaw": True, "isCollage": False,
            "photos": [photo("0.jpg", "")],
        }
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
        if api in ACTION_APIS:
            body = req.post_data_json or {}
            state["action_posts"].append({"api": api, "body": body})
        if api == "timemark/photos":
            state["photos"].append(parse_qs(parsed.query))
            assets = mixed_assets() if state["mode"] == "mixed" else empty_meta_assets()
            return route.fulfill(json=dict(
                ok=True, assets=assets, total=len(assets),
                targetFiles=[
                    {"file": "fileA.pdf", "date": "Senin, Nov 28 2026 08:00", "btp": "STN A"},
                    {"file": "fileB.pdf", "date": "29-11-2026", "btp": "STN B"},
                ] if state["mode"] == "mixed" else [],
                sourceFiles=["srcA.pdf"] if state["mode"] == "mixed" else [],
                loadedSchedule="C:\\Fixture\\schedule.json",
            ))
        if api == "timemark/selection":
            if req.method == "POST":
                state["selection_posts"].append(req.post_data_json)
            return route.fulfill(json=dict(ok=True, excluded=[]))
        if api == "timemark/manual-edit":
            body = req.post_data_json or {}
            state["manual_edits"].append(body)
            photo_name = str(body.get("rawRelPath") or "").split("/")[-1]
            return route.fulfill(json=dict(
                ok=True,
                meta={photo_name: {
                    "xPos": body.get("xPos"), "yPos": body.get("yPos"),
                    "dateText": body.get("dateText"), "manualEdit": True,
                }},
                outputUrl="/fixture/edited/out.jpg",
                cleanUrl="/fixture/clean/out.jpg",
            ))
        if api == "fs/tree":
            return route.fulfill(json=dict(ok=True, exists=True, children=[], items=[], nodes=[]))
        if api == "timemark/status":
            return route.fulfill(json=dict(running=False, logs=[], step_statuses={}))
        if api == "p3ste/status":
            return route.fulfill(json=dict(running=False, logs=[]))
        return route.fulfill(json=dict(ok=True, running=False, logs=[], assets=[], files=[], items=[]))
    return handler


def new_page(browser, mode="mixed"):
    page = browser.new_page(viewport=dict(width=1366, height=768), service_workers="block")
    page.set_default_timeout(12000)
    page.add_init_script(
        r"""localStorage.setItem('sintelis.timemark.groups', JSON.stringify({
            groups: {source: 'C:\\Fixture\\PDF', foto: 'C:\\Fixture\\Foto', edited: 'C:\\Fixture\\Foto\\edited', simpan: 'C:\\Fixture\\Output'},
            follow: {foto: false, edited: false, simpan: false}
        }))"""
    )
    state = dict(mode=mode, calls=[], photos=[], selection_posts=[], manual_edits=[], action_posts=[], errors=[])
    page.on("pageerror", lambda exc: state["errors"].append(str(exc)))
    page.route("**/*", make_handler(state))
    page.goto("https://fixture.invalid/")
    page.locator('nav [aria-label="Editor Posisi Tanggal per File"]').click()
    try:
        page.wait_for_selector("#query")
    except Exception:
        print("PAGE ERRORS:", state["errors"])
        print("API CALLS:", state["calls"][-15:])
        print("BODY:", page.locator("body").inner_text()[:800])
        raise
    return page, state


def test_static_contract():
    src = GALLERY.read_text(encoding="utf8")
    css = GALLERY_CSS.read_text(encoding="utf8")
    mod = TIMEMARK.read_text(encoding="utf8")

    for selector in [
        'id="query"', 'id="expandFilters"', 'id="criteria"', 'id="count"', 'id="tags"',
        'id="f-source"', 'id="f-pdf"', 'id="f-station"', 'id="f-category"', 'id="f-status"',
        'id="f-team"', 'id="f-date"', 'id="allAssets"', 'id="selectedTotal"',
        'stampId="posStamp"', 'className="posStamp"', 'id="resetBox"', 'id="savePos"', 'posView center',
        'id="tab-editor"', 'id="tab-galeri"', 'id="cmp-asli"', 'id="cmp-edit"',
        'id="cmp-banding"', 'id="prevPhoto"', 'id="nextPhoto"',
        'id="toggleAdvanced"', 'id="posAdvanced"', 'className="photoField"',
    ]:
        assert selector in src, f"selector Task 11 hilang: {selector}"
    for cls in [".posView", ".posWorkspace", ".posSide", ".posFilters", ".posToolbar", ".strip", ".photo", ".photoField"]:
        assert cls in css, f"CSS Task 11 hilang: {cls}"
    assert "posStaticStamp" not in src and "posStaticStamp" not in css, "stempel palsu pada mode Asli harus dihapus"

    # Virtual Layer: simpan posisi tidak mem-bake cap fisik (bake hanya dari aksi eksplisit).
    save_fn = src[src.index("const handleSavePosition"):src.index("const handleZoomActive")]
    assert "saveOnly: true" in save_fn and "processImmediately: false" in save_fn
    assert not re.search(r"\bbake(?:Stamp)?\s*:", save_fn), "Simpan posisi masih memaksa bake fisik"
    box_part = src[src.index("function InlineTimemarkBox"):src.index("function TimemarkEditorModal")]
    assert "saveOnly: true" in box_part and "processImmediately: false" in box_part
    assert not re.search(r"\bbake(?:Stamp)?\s*:\s*true", box_part), "Drag InlineTimemarkBox masih bake fisik"

    # Jangan merender pohon folder lama di Galeri; lokasi diubah via Explorer disetujui.
    # Visibilitas panel lama diperiksa di Chromium (test_pos_layout_filters_and_selection).
    assert "<FolderExplorer" in mod and "title=\"Lokasi Foto Galeri\"" in mod
    assert "FolderGroupsPanel" not in mod, "panel folder lama masih diimpor/dirender"

    # Semua gambar lazy (kontrak test_update_service).
    assert src.count("<img") == src.count('loading="lazy"')

    # editedDir Explorer harus ikut semua payload aksi 04 (manual/auto, drag, Hapus,
    # simpan, PDF, bake, fast update, ganti/pulihkan/tukar/crop) dan modal anak.
    crop = CROP_MODAL.read_text(encoding="utf8")
    assert crop.count("editedDir") >= 4, "ManualCropModal tidak meneruskan editedDir"
    assert "cropBox: cropBoxArray" in crop and "quadrant: 'ORIGINAL'" in crop
    blocks = {
        "InlineTimemarkBox": ("function InlineTimemarkBox", "function RowDateEditorModal"),
        "RowDateEditorModal": ("function RowDateEditorModal", "// ==="),
        "TimemarkEditorModal": ("function TimemarkEditorModal", "export default function GalleryPanel"),
        "handleBakeStamp": ("const handleBakeStamp", "const [manualSchedulePath"),
        "handleTriggerFastUpdate": ("const handleTriggerFastUpdate", "useEffect(() => {"),
        "handleDirectDrop": ("const handleDirectDrop", "const handleRevert"),
        "handleRevert": ("const handleRevert", "const handleSwapPhotos"),
        "handleSwapPhotos": ("const handleSwapPhotos", "const handleCropCollageSingle"),
        "handleCropCollageSingle": ("const handleCropCollageSingle", "const handleProcessTimemark"),
        "handleProcessTimemark": ("const handleProcessTimemark", "const handleEraseBehindCard"),
        "handleEraseBehindCard": ("const handleEraseBehindCard", "const handleMergeRow"),
        "handleMergeRow": ("const handleMergeRow", "const normKey"),
        "handleSavePosition": ("const handleSavePosition", "const handleZoomActive"),
    }
    for name, (start, end) in blocks.items():
        part = src[src.index(start):src.index(end, src.index(start))]
        assert "editedDir" in part, f"payload {name} tidak membawa editedDir"
        assert "editedDir: editedDir" in part or "editedDir: editedDirRef.current" in part, (
            f"payload {name} tidak mengisi body editedDir"
        )
    for prop in ["editingModal", "editingRowDateAsset", "cropModalTarget"]:
        assert prop in src
    assert src.count("editedDir={editedDir}") >= 4, "komponen anak tidak menerima editedDir terbaru"
    assert "editedDirRef.current = editedDir" in src, "stale closure editedDir belum dijaga"


def test_pos_layout_filters_and_selection(browser):
    page, state = new_page(browser, "mixed")
    try:
        expect(page.locator("#filters")).to_be_visible()
        expect(page.locator("#count")).to_have_text("3/3 aset · 6/6 foto")
        expect(page.locator("#selectedTotal")).to_contain_text("3 aset terpilih di hasil ini · 3 total")

        # Layout pos: panel kanan + editor besar, pohon folder lama tidak mengambil ruang.
        expect(page.locator(".posWorkspace")).to_be_visible()
        expect(page.locator("#posStamp")).to_be_visible()
        assert page.locator(".posSide").bounding_box()["width"] <= 360
        assert page.locator(".posView").bounding_box()["width"] >= 700
        assert page.locator(".fx-embed:visible").count() == 0, "pohon folder lama masih tampil di Galeri"
        assert page.locator("aside[title^='Panel folder']:visible").count() == 0, "panel grup folder lama masih tampil di Galeri"
        assert page.get_by_text("FOLDER SUMBER PDF", exact=True).count() == 0, "grup folder lama masih tampil di Galeri"
        assert page.locator(".posShell").bounding_box()["width"] >= 1000, "editor harus memakai lebar penuh tanpa pohon lama"

        # Kriteria selalu tersedia lewat tombol filter; Tim & Tanggal pekerjaan lengkap.
        expect(page.locator("#criteria")).to_be_hidden()
        page.locator("#expandFilters").click()
        expect(page.locator("#criteria")).to_be_visible()
        team_options = page.locator("#f-team option").all_inner_texts()
        assert "Tim A" in team_options and "Tim B" in team_options and "Belum tersedia" in team_options, team_options
        date_values = page.locator("#f-date option").evaluate_all("els => els.map(e => e.value)")
        date_labels = page.locator("#f-date option").all_inner_texts()
        assert "2026-11-28" in date_values and "2026-11-29" in date_values and "__missing__" in date_values, date_values
        assert "28 November 2026" in date_labels and "29 November 2026" in date_labels, date_labels
        assert "Belum tersedia" in date_labels, date_labels

        # Filter Tim lokal tanpa scan ulang.
        scans_before = len(state["photos"])
        page.locator("#f-team").select_option("Tim A")
        expect(page.locator("#count")).to_have_text("1/3 aset · 3/6 foto")
        expect(page.locator("#tags")).to_contain_text("Tim: Tim A")
        assert len(state["photos"]) == scans_before, "filter lokal tidak boleh memicu scan ulang"

        # Multi-tanggal: B2 punya 0.jpg tanggal 28 Nov dan dateText 29 Nov.
        page.locator("#f-team").select_option("")
        page.locator("#f-date").select_option("2026-11-28")
        expect(page.locator("#count")).to_have_text("2/3 aset · 5/6 foto")
        expect(page.locator("#tags")).to_contain_text("Tanggal pekerjaan: 28 November 2026")

        # Tanggal kosong dari data -> Belum tersedia; jangan menebak dari mtime.
        page.locator("#f-date").select_option("__missing__")
        expect(page.locator("#count")).to_have_text("1/3 aset · 1/6 foto")

        # Filter Tim kosong -> Belum tersedia.
        page.locator("#f-date").select_option("")
        page.locator("#f-team").select_option("__missing__")
        expect(page.locator("#count")).to_have_text("1/3 aset · 1/6 foto")
        page.locator("#f-team").select_option("Tim B")

        # Pindah ke Galeri: hasil filter sama, seleksi lintas filter aman.
        page.locator("#tab-galeri").click()
        expect(page.locator("#tab-galeri")).to_have_attribute("aria-pressed", "true")
        expect(page.locator(".posAssetBlock")).to_have_count(1)
        expect(page.locator(".posAssetBlock")).to_contain_text("B2")
        expect(page.locator(".posAssetBlock .photoGrid .thumb")).to_have_count(2)

        # Opsi lanjutan dapat dibuka dan memuat seluruh fungsi lama.
        expect(page.locator("#posAdvanced")).to_have_count(0)
        page.locator("#toggleAdvanced").click()
        expect(page.locator("#toggleAdvanced")).to_have_attribute("aria-expanded", "true")
        expect(page.locator("#posAdvanced")).to_be_visible()
        adv_text = page.locator("#posAdvanced").inner_text()
        for label in ["Edited (04)", "Dual", "Mentah (03)", "Standar", "Fokus",
                      "LaMa AI", "Vision AI", "Timpa Tanggal", "Jam", "Koordinat",
                      "Pilih semua", "Kosongkan"]:
            assert label in adv_text, f"opsi lanjutan hilang: {label}"

        # Kosongkan saat filter aktif hanya mengubah aset di hasil filter (B2).
        page.get_by_role("button", name="Kosongkan").click()
        expect(page.locator("#selectedTotal")).to_contain_text("0 aset terpilih di hasil ini · 2 total")
        page.locator("#toggleAdvanced").click()
        expect(page.locator("#posAdvanced")).to_have_count(0)

        # Reset semua filter; B2 tetap tidak terpilih, A1 & C3 tetap terpilih.
        page.get_by_role("button", name=re.compile("Reset semua")).click()
        expect(page.locator("#count")).to_have_text("3/3 aset · 6/6 foto")
        expect(page.locator("#selectedTotal")).to_contain_text("2 aset terpilih di hasil ini · 2 total")
        blocks = page.locator(".posAssetBlock")
        checked_states = []
        for i in range(blocks.count()):
            block = blocks.nth(i)
            checked_states.append((block.get_attribute("data-asset"), block.locator('input[type="checkbox"]').first.is_checked()))
        assert checked_states == [("A1", True), ("C1", True), ("B1", False)] or \
            sorted(checked_states) == [("A1", True), ("B1", False), ("C1", True)], checked_states
        assert page.locator("#allAssets").evaluate("el => el.indeterminate") is True

        # Filter + seleksi bertahan saat pindah tab Galeri -> Editor -> Galeri.
        page.locator("#query").fill("fileA.pdf")
        expect(page.locator("#count")).to_have_text("1/3 aset · 3/6 foto")
        page.locator("#tab-editor").click()
        expect(page.locator("#posStamp")).to_be_visible()
        expect(page.locator(".posFrameHeader")).to_contain_text("A1 STN A · 0.jpg")
        page.locator("#tab-galeri").click()
        expect(page.locator("#query")).to_have_value("fileA.pdf")
        expect(page.locator("#count")).to_have_text("1/3 aset · 3/6 foto")

        # Pencarian stasiun/kategori/detail.
        page.locator("#query").fill("STN B")
        expect(page.locator("#count")).to_have_text("1/3 aset · 2/6 foto")
        page.locator("#query").fill("AXC")
        expect(page.locator("#count")).to_have_text("1/3 aset · 3/6 foto")
        page.locator("#query").fill("")
        expect(page.locator("#count")).to_have_text("3/3 aset · 6/6 foto")
        assert not state["errors"], state["errors"]

        # Posisi gulir Galeri dan filter bertahan saat pindah tab.
        page.set_viewport_size({"width": 1366, "height": 520})
        page.locator("#tab-galeri").click()
        grid = page.locator(".posView")
        max_scroll = grid.evaluate("el => el.scrollHeight - el.clientHeight")
        assert max_scroll > 20, f"Galeri harus dapat digulir untuk uji ini: {max_scroll}"
        grid.evaluate("el => { el.scrollTop = 45; el.dispatchEvent(new Event('scroll', { bubbles: true })); }")
        page.wait_for_timeout(80)
        page.locator("#tab-editor").click()
        expect(page.locator(".posFrameHeader")).to_be_visible()
        page.locator("#tab-galeri").click()
        page.wait_for_function(
            "() => document.querySelector('.posView')?.scrollTop >= 40"
        )
        assert page.locator("#query").input_value() == ""
        expect(page.locator("#count")).to_have_text("3/3 aset · 6/6 foto")
    finally:
        page.close()


def test_pos_editor_photo_navigation_and_virtual_save(browser):
    page, state = new_page(browser, "mixed")
    try:
        expect(page.locator(".posFrameHeader")).to_contain_text("A1 STN A · 0.jpg")
        expect(page.locator("#posStamp")).to_be_visible()

        # Prev/next dan pemilihan foto aktif di filmstrip.
        page.locator("#nextPhoto").click()
        expect(page.locator(".posFrameHeader")).to_contain_text("A1 STN A · 50.jpg")
        page.locator("#prevPhoto").click()
        expect(page.locator(".posFrameHeader")).to_contain_text("A1 STN A · 0.jpg")

        # Filter yang mengeluarkan foto aktif -> fallback; reset mengembalikan foto aktif.
        page.locator("#nextPhoto").click()
        expect(page.locator(".posFrameHeader")).to_contain_text("A1 STN A · 50.jpg")
        page.locator("#expandFilters").click()
        page.locator("#f-team").select_option("Tim B")
        expect(page.locator(".posFrameHeader")).to_contain_text("B2 STN B · 0.jpg")
        page.locator("#f-team").select_option("")
        expect(page.locator(".posFrameHeader")).to_contain_text("A1 STN A · 50.jpg")

        # Tab Galeri -> Editor mempertahankan foto aktif.
        page.locator("#tab-galeri").click()
        expect(page.locator("#allAssets")).to_be_visible()
        page.locator("#tab-editor").click()
        expect(page.locator(".posFrameHeader")).to_contain_text("A1 STN A · 50.jpg")

        # Mode Bandingkan menampilkan dua panel; Asli tanpa watermark palsu.
        expect(page.locator(".posEditorPhotos .photo")).to_have_count(1)
        page.locator("#cmp-banding").click()
        expect(page.locator(".posEditorPhotos .photo")).to_have_count(2)
        expect(page.locator("#posStamp")).to_have_count(1)
        assert page.locator(".posStaticStamp").count() == 0
        page.locator("#cmp-asli").click()
        expect(page.locator(".posEditorPhotos .photo")).to_have_count(1)
        assert page.locator(".posStaticStamp").count() == 0, "Asli tidak boleh punya stempel palsu"
        expect(page.locator("#posStamp")).to_have_count(0)
        raw_text = page.locator(".posEditorPhotos .photo").inner_text()
        assert raw_text.strip() in ("", "Asli", "Foto belum tersedia"), raw_text
        page.locator("#cmp-edit").click()
        expect(page.locator("#posStamp")).to_be_visible()

        # Atur ulang posisi mengembalikan X/Y ke default 14/220 -> 5%/73%.
        page.locator("#resetBox").click()
        sliders = page.locator(".posSide input[type=range]")
        assert sliders.nth(0).input_value() == "5" and sliders.nth(1).input_value() == "73", (
            sliders.nth(0).input_value(), sliders.nth(1).input_value())

        # Ubah posisi lewat slider lalu Simpan posisi: Virtual Layer, bukan bake fisik.
        page.locator(".posSide input[type=range]").nth(0).evaluate(
            "el => { const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
            " setter.call(el, '40'); el.dispatchEvent(new Event('input', { bubbles: true })); }")
        page.locator(".posSide input[type=range]").nth(1).evaluate(
            "el => { const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
            " setter.call(el, '20'); el.dispatchEvent(new Event('input', { bubbles: true })); }")
        page.locator("#savePos").click()
        expect(page.locator(".posFeedback")).to_contain_text("Virtual Layer")
        assert len(state["manual_edits"]) == 1, state["manual_edits"]
        body = state["manual_edits"][0]
        assert body["saveOnly"] is True and body["processImmediately"] is False, body
        assert "bake" not in body and "bakeStamp" not in body, body
        assert body["applyToFolder"] is False, body
        assert body.get("editedDir") == EDITED, body
        assert body["rawRelPath"].endswith("A1/50.jpg"), body["rawRelPath"]
        assert 100 <= body["xPos"] <= 140 and 40 <= body["yPos"] <= 80, body
        assert "2026" in str(body["dateText"]) or "November" in str(body["dateText"]), body

        # Aksi aset/foto lama tetap tersedia.
        for label in ["Edit Timemark", "Ganti Foto", "Edit Tanggal 3 Foto", "Simpan & perbarui PDF",
                      "Tempel Tanggal ke JPG", "Hapus watermark", "Pilih Jadwal|Ganti Jadwal", "Fast Update Timemark"]:
            assert re.search(label, page.locator("body").inner_text(), re.I), f"aksi hilang: {label}"
        page.locator("#tab-galeri").click()
        for label in ["Proses Timemark", "Simpan & perbarui PDF", "Tempel Tanggal ke JPG",
                      "28-11-2026"]:
            assert re.search(label, page.locator("body").inner_text(), re.I), f"aksi galeri hilang: {label}"

        # Lokasi tetap dapat diubah dari Explorer yang disetujui (modal), bukan pohon lama.
        page.get_by_role("button", name=re.compile("Ganti")).first.click()
        expect(page.locator(".fx-overlay")).to_be_visible()
        expect(page.locator(".fx-overlay")).to_contain_text("Lokasi Foto Galeri")
        page.locator(".fx-done").click()
        expect(page.locator(".fx-overlay")).to_have_count(0)

        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_pos_hides_empty_criteria(browser):
    page, state = new_page(browser, "empty-meta")
    try:
        expect(page.locator("#count")).to_have_text("1/1 aset · 1/1 foto")
        page.locator("#expandFilters").click()
        expect(page.locator("#criteria")).to_be_visible()
        assert page.locator("#f-team").count() == 0, "Tim kosong semua harus disembunyikan"
        assert page.locator("#f-date").count() == 0, "Tanggal kosong semua harus disembunyikan"
        assert page.locator("#f-pdf").count() == 0, "PDF kosong semua harus disembunyikan"
        expect(page.locator("#posStamp")).to_be_visible()
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_pos_photo_field_fit_resize_and_drag(browser):
    page, state = new_page(browser, "mixed")
    try:
        expect(page.locator(".posEditorPhotos .photo")).to_have_count(1)
        page.wait_for_function('document.querySelector(".posEditorPhotos .photoField img")?.naturalWidth>0')

        def measure():
            return page.evaluate(r'''() => {
                const photo = document.querySelector('.posEditorPhotos .photo');
                const field = photo.querySelector('.photoField');
                const img = field.querySelector('img');
                const p = photo.getBoundingClientRect();
                const f = field.getBoundingClientRect();
                const i = img.getBoundingClientRect();
                return {
                    photo: {x: p.x, y: p.y, w: p.width, h: p.height},
                    field: {x: f.x, y: f.y, w: f.width, h: f.height},
                    img: {x: i.x, y: i.y, w: i.width, h: i.height},
                    ratio: img.naturalWidth / img.naturalHeight
                };
            }''')

        def check_geometry(label):
            m = measure()
            margin = 1.5
            assert m["field"]["x"] >= m["photo"]["x"] - margin, (label, m)
            assert m["field"]["y"] >= m["photo"]["y"] - margin, (label, m)
            assert m["field"]["x"] + m["field"]["w"] <= m["photo"]["x"] + m["photo"]["w"] + margin, (label, m)
            assert m["field"]["y"] + m["field"]["h"] <= m["photo"]["y"] + m["photo"]["h"] + margin, (label, m)
            assert abs(m["img"]["x"] - m["field"]["x"]) <= margin, (label, m)
            assert abs(m["img"]["y"] - m["field"]["y"]) <= margin, (label, m)
            assert abs(m["img"]["w"] - m["field"]["w"]) <= margin, (label, m)
            assert abs(m["img"]["h"] - m["field"]["h"]) <= margin, (label, m)
            assert abs(m["field"]["w"] / m["field"]["h"] - m["ratio"]) < 0.03, (label, m)
            return m

        def check_stamp(m, fx, fy, label):
            stamp = page.locator("#posStamp").bounding_box()
            ex = m["field"]["x"] + fx * m["field"]["w"]
            ey = m["field"]["y"] + fy * m["field"]["h"]
            tol = max(m["field"]["w"], m["field"]["h"]) * 0.006 + 2
            assert abs(stamp["x"] - ex) <= tol, (label, stamp, ex, ey)
            assert abs(stamp["y"] - ey) <= tol, (label, stamp, ex, ey)

        m = check_geometry("awal-1366")

        # Slider 40/20 -> koordinat 120/60 dari 300 => 40%/20% bidang foto utuh.
        sliders = page.locator(".posSide input[type=range]")
        for idx, val in [(0, "40"), (1, "20")]:
            sliders.nth(idx).evaluate(
                "el => { const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
                f" setter.call(el, '{val}'); el.dispatchEvent(new Event('input', {{ bubbles: true }})); }}")
        page.wait_for_timeout(100)
        check_stamp(m, 0.40, 0.20, "slider")

        # Resize viewport: bidang mengikuti rasio asli, stempel tetap selaras.
        page.set_viewport_size({"width": 1100, "height": 660})
        page.wait_for_timeout(250)
        m2 = check_geometry("resize-1100")
        assert m2["field"]["w"] != m["field"]["w"] or m2["field"]["h"] != m["field"]["h"], (m, m2)
        check_stamp(m2, 0.40, 0.20, "resize")

        # Drag berdasarkan bidang 300x300: payload mengikuti posisi baru.
        before = page.locator("#posStamp").bounding_box()
        dx = m2["field"]["w"] * 0.10
        dy = -m2["field"]["h"] * 0.08
        sx, sy = before["x"] + 6, before["y"] + 6
        page.mouse.move(sx, sy)
        page.mouse.down()
        page.mouse.move(sx + dx, sy + dy, steps=6)
        page.mouse.up()
        page.wait_for_timeout(400)
        assert len(state["manual_edits"]) >= 1, state["manual_edits"]
        body = state["manual_edits"][-1]
        assert body["saveOnly"] is True and body["processImmediately"] is False, body
        assert "bake" not in body and "bakeStamp" not in body, body
        assert body.get("editedDir") == EDITED, body
        assert 0 <= body["xPos"] <= 300 and 0 <= body["yPos"] <= 300, body
        after = page.locator("#posStamp").bounding_box()
        ex = m2["field"]["x"] + (body["xPos"] / 300.0) * m2["field"]["w"]
        ey = m2["field"]["y"] + (body["yPos"] / 300.0) * m2["field"]["h"]
        assert abs(after["x"] - ex) <= 2.5, (after, ex, body)
        assert abs(after["y"] - ey) <= 2.5, (after, ey, body)
        assert after["x"] >= m2["field"]["x"] - 1 and after["y"] >= m2["field"]["y"] - 1, (after, m2)
        assert abs(body["xPos"] - 120) >= 15, "drag harus mengubah koordinat X"
        assert abs(body["yPos"] - 60) >= 15, "drag harus mengubah koordinat Y"
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_pos_edited_dir_actions(browser):
    page, state = new_page(browser, "mixed")
    page.on("dialog", lambda d: d.accept())
    try:
        assert state["photos"], "GET photos belum terjadi"
        assert state["photos"][-1].get("editedDir") == [EDITED], state["photos"][-1]

        def wait_post(api, prev):
            for _ in range(120):
                hits = [a for a in state["action_posts"][prev:] if a["api"] == api]
                if hits:
                    body = hits[-1]["body"]
                    assert body.get("editedDir") == EDITED, (api, body)
                    return body
                page.wait_for_timeout(50)
            raise AssertionError(f"tidak ada POST {api}: {state['action_posts'][prev:]}")

        def mark():
            return len(state["action_posts"])

        prev = mark()
        page.locator("#savePos").click()
        body = wait_post("timemark/manual-edit", prev)
        assert body["saveOnly"] is True and body["processImmediately"] is False, body

        prev = mark()
        page.locator(".posSide").get_by_role("button", name=re.compile("Hapus watermark")).click()
        body = wait_post("timemark/manual-edit", prev)
        assert body["eraseBehindBox"] is True and body["saveOnly"] is False, body
        assert body["processImmediately"] is True, body

        prev = mark()
        page.locator(".posSide").get_by_role("button", name=re.compile("Tempel Tanggal ke JPG")).click()
        wait_post("timemark/bake-stamp", prev)

        prev = mark()
        page.locator(".posSide").get_by_role("button", name=re.compile("Simpan & perbarui PDF")).click()
        wait_post("timemark/remerge-single", prev)

        prev = mark()
        page.get_by_role("button", name=re.compile("Edit Timemark")).click()
        page.get_by_role("button", name=re.compile("Simpan Timemark")).click()
        wait_post("timemark/manual-edit", prev)

        prev = mark()
        page.get_by_role("button", name=re.compile("Simpan & Merge PDF")).click()
        wait_post("timemark/remerge-single", prev)
        page.get_by_role("button", name="Tutup").click()

        prev = mark()
        page.get_by_role("button", name=re.compile("Fast Update Timemark")).first.click()
        wait_post("timemark/fast-update", prev)

        prev = mark()
        page.locator(".posHiddenInput").first.set_input_files(
            {"name": "foto.png", "mimeType": "image/png", "buffer": PNG_1X1})
        wait_post("timemark/replace-photo", prev)

        page.locator("#tab-galeri").click()
        row_btn = page.locator(".posAssetTools button").filter(has_text="28-11-2026").first
        row_btn.click()
        prev = mark()
        page.get_by_role("button", name=re.compile("Simpan ke 3 Foto")).click()
        body = wait_post("timemark/manual-edit", prev)
        assert body["applyToFolder"] is True and body["saveOnly"] is True, body

        assert not state["errors"], state["errors"]
    finally:
        page.close()


def main():
    test_static_contract()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_pos_layout_filters_and_selection(browser)
            test_pos_editor_photo_navigation_and_virtual_save(browser)
            test_pos_edited_dir_actions(browser)
            test_pos_hides_empty_criteria(browser)
            test_pos_photo_field_fit_resize_and_drag(browser)
        finally:
            browser.close()
    print("test_task11_pos_editor: PASS")


if __name__ == "__main__":
    main()
