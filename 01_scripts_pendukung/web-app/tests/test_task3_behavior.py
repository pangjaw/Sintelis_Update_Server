"""Uji perilaku Task 3 di Chromium: permintaan terhitung, respons tertunda, tiga pekerjaan.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task3_behavior.py`.
Memakai dist hasil build Vite dan fixture sintetis; tidak menyentuh data lapangan.
"""

import base64
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import fitz
from playwright.sync_api import expect, sync_playwright

DIST = (Path(__file__).resolve().parents[1] / "dist").resolve()
assert (DIST / "index.html").is_file(), "jalankan build Vite terlebih dahulu"

def make_pdf(extra="", metadata=None):
    with fitz.open() as doc:
        if metadata:
            doc.set_metadata(metadata)
        page = doc.new_page()
        page.insert_text((30, 45), "PERAWATAN PERALATAN DALAM PERSINYALAN ELEKTRIK\nRESOR STL BOGOR LOKASI BOGOR")
        if extra:
            page.insert_text((30, 90), extra)
        return doc.tobytes()


PDF = make_pdf()
PDF_B = make_pdf("CATATAN SINTETIS CHECKLIST KEDUA")
PDF_SAME_TEXT = make_pdf(metadata={"title": "Variasi metadata sintetis"})

FOLDER = r"C:\Fixture\Unduhan"
NAME = "28-11-2026_SIMULASI.pdf"


def make_handler(page, mode, state):
    state["advance"] = False
    gate_file = mode in ("jobs", "cancel-late", "cancel-fail") or mode.startswith("handoff")

    def handler(route):
        req = route.request
        path = unquote(urlparse(req.url).path)
        if "/api/" not in path:
            file = (DIST / (path.strip("/") or "index.html")).resolve()
            if file.is_relative_to(DIST) and file.is_file():
                return route.fulfill(path=file)
            return route.abort()
        api = path.split("/api/")[-1]
        state["calls"].append(api)
        if api == "timemark/photos":
            state["photos"].append(parse_qs(urlparse(req.url).query))
            return route.fulfill(json=dict(ok=True, assets=[], total=0))
        if api == "fs/tree":
            return route.fulfill(json=dict(ok=True, exists=True, children=[], items=[], nodes=[]))
        if api == "select-files":
            return route.fulfill(json=dict(items=[dict(name=NAME, size=len(PDF), path=f"{FOLDER}\\{NAME}")], token="fixture"))
        if api == "select-folder":
            chosen = FOLDER
            if mode.startswith("handoff"):
                # Panggilan pertama: folder tujuan Rename; berikutnya: folder unduhan.
                chosen = r"C:\Fixture\TujuanRename" if state["calls"].count("select-folder") == 1 else FOLDER
            return route.fulfill(json=dict(path=chosen))
        if api == "read-pdf":
            return route.fulfill(body=PDF, content_type="application/pdf")
        if api == "get-file":
            queried = parse_qs(urlparse(req.url).query).get("path", [""])[0]
            if mode == "handoff-dedup":
                body = PDF_SAME_TEXT
            elif "BARU" in queried:
                body = PDF_B
            else:
                body = PDF
            return route.fulfill(body=body, content_type="application/pdf")
        if api in ("save-file", "save-dialog-file"):
            state["saves"].append(req.post_data_json)
            return route.fulfill(json=dict(ok=True, success=True))
        if api == "timemark/status":
            return route.fulfill(json=dict(
                running="timemark/cancel" not in state["calls"],
                logs=[], step_statuses={}, current_step=2,
                progress=60 if state["advance"] else 40,
                sub_current=3 if state["advance"] else 2, sub_total=5,
            ))
        if api == "p3ste/status":
            if mode == "cancel-late" and state["status_remaining"] > 0:
                state["status_remaining"] -= 1
                state["delayed_status"].append(route)
                return
            files = [dict(name=NAME, path=f"{FOLDER}\\{NAME}")]
            if mode.startswith("handoff"):
                files.append(dict(name="28-11-2026_BARU.pdf", path=f"{FOLDER}\\28-11-2026_BARU.pdf"))
            return route.fulfill(json=dict(
                running=(True if mode == "cancel-fail" else False if mode.startswith("handoff")
                         else "p3ste/cancel" not in state["calls"]),
                current=4 if state["advance"] else 3, total=5,
                downloaded_files=files,
            ))
        if api == "p3ste/download" and mode == "cancel-late":
            state["delayed_start"].append(route)
            return
        if api == "p3ste/cancel" and mode == "cancel-fail":
            return route.fulfill(status=500, json=dict(error="simulasi gagal batal"))
        return route.fulfill(json=dict(
            ok=True, success=True, running=False, logs=[], step_statuses={},
            files=[], accounts=[dict(id="t", name="Fixture", nipp="000", password="test")],
            selected_id="t", presets=[],
        ))

    return handler, gate_file


def new_page(browser, mode, state):
    page = browser.new_page(viewport=dict(width=1366, height=768), service_workers="block")
    page.set_default_timeout(12000)
    if mode == "scans":
        page.add_init_script(r"""localStorage.setItem('sintelis.timemark.groups',JSON.stringify({groups:{source:'C:\\Fixture\\PDF',foto:'C:\\Fixture\\Foto',simpan:'C:\\Fixture\\Output'},follow:{foto:false,simpan:false}}))""")
    state.update(calls=[], photos=[], saves=[], errors=[], delayed_status=[], delayed_start=[], status_remaining=1)
    page.on("pageerror", lambda exc: state["errors"].append(str(exc)))
    handler, gate_file = make_handler(page, mode, state)
    page.route("**/*", handler)
    if gate_file:
        page.add_init_script("""const orig=File.prototype.arrayBuffer;
            const gate=new Promise(r=>window.releaseFile=r);
            File.prototype.arrayBuffer=async function(){window.reading=true;await gate;return orig.call(this)}""")
    page.goto("https://fixture.invalid/")
    return page


def button(page, label):
    return page.get_by_role("button", name=re.compile(label, re.I)).first


def test_hidden_scans(browser):
    state = {}
    page = new_page(browser, "scans", state)
    try:
        page.wait_for_load_state("networkidle", timeout=12000)
        hidden = [c for c in state["calls"] if c in ("timemark/photos", "timemark/schedule-list", "fs/tree") or "excel" in c]
        assert not hidden, f"pemindaian saat mount tersembunyi: {hidden}"
        button(page, "^Proses Timemark").click()
        for tab in ("Editor Posisi Tanggal per File", "Export Data Checklist", "Editor Posisi Tanggal per File", "Editor Tanggal Per Foto"):
            button(page, tab).click()
            page.wait_for_load_state("networkidle", timeout=12000)
        field = page.get_by_placeholder("Pilih folder foto sumber...")
        field.fill(FOLDER)
        field.press("Enter")
        page.wait_for_load_state("networkidle", timeout=12000)
        for tab in ("Jadwal Pekerjaan", "^Rename PDF", "^Proses Timemark", "Editor Tanggal Per Foto"):
            button(page, tab).click()
            page.wait_for_load_state("networkidle", timeout=12000)
        assert field.input_value() == FOLDER, "pilihan manual sumber hilang setelah pindah tab"
        assert [p["folder"][0] for p in state["photos"]] == [r"C:\Fixture\Foto", r"C:\Fixture\Foto", FOLDER], state["photos"]
        assert state["calls"].count("timemark/schedule-list") == 1, state["calls"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_three_jobs(browser):
    state = {}
    page = new_page(browser, "jobs", state)
    try:
        page.locator('input[type=file][accept=".pdf"]').first.set_input_files(
            dict(name=NAME, mimeType="application/pdf", buffer=PDF))
        button(page, "^Proses File$").click()
        page.wait_for_function("window.reading")
        button(page, "Pause").click()

        button(page, "^Unduh Checklist P3-STE").click()
        button(page, "Pilih Folder Penyimpanan").click()
        button(page, "Mulai Download per Tanggal").click()
        expect(button(page, "^Unduh Checklist P3-STE")).to_contain_text("60%")
        for tab in ("^Proses Timemark", "^Rename PDF", "^Editor Dokumen", "^Unduh Checklist P3-STE") * 2:
            button(page, tab).click()
        expect(button(page, "^Rename PDF")).to_contain_text("0%")
        expect(button(page, "^Proses Timemark")).to_contain_text("40%")

        button(page, "Hentikan Proses").click()
        expect(button(page, "^Unduh Checklist P3-STE")).not_to_contain_text("60%")
        assert "p3ste/cancel" in state["calls"] and "timemark/cancel" not in state["calls"], state["calls"]
        assert state["status_remaining"] == 1

        state["advance"] = True
        page.evaluate("window.releaseFile()")
        expect(button(page, "^Proses Timemark")).to_contain_text("60%")
        expect(button(page, "^Unduh Checklist P3-STE")).not_to_contain_text("%")
        button(page, "^Rename PDF").click()
        button(page, "Lanjutkan").click()
        button(page, "^Unduh Checklist P3-STE").click()
        expect(button(page, "^Rename PDF")).not_to_contain_text("%")
        assert state["calls"].count("timemark/status") >= 3, "progres aktual tidak dipantau"
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_cancel_late_start_and_status(browser):
    state = {}
    page = new_page(browser, "cancel-late", state)
    try:
        button(page, "^Unduh Checklist P3-STE").click()
        button(page, "Pilih Folder Penyimpanan").click()
        button(page, "Mulai Download per Tanggal").click()
        assert len(state["delayed_start"]) == 1, "respons start harus tertunda untuk uji ini"
        button(page, "Hentikan Proses").click()
        state["delayed_start"][0].fulfill(json=dict(ok=True))
        # Start terlambat sesudah batal tidak boleh menyalakan indikator.
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        assert "Jalan" not in button(page, "^Unduh Checklist P3-STE").inner_text()
        # Restart: status tertunda dikembalikan running sesudah batal kedua.
        state["status_remaining"] = 2
        button(page, "Mulai Download per Tanggal").click()
        assert len(state["delayed_start"]) == 2
        state["delayed_start"][1].fulfill(json=dict(ok=True))
        page.wait_for_timeout(1300)  # jeda polling status 1 detik
        assert len(state["delayed_status"]) >= 1, "respons status harus tertunda untuk uji ini"
        button(page, "Hentikan Proses").click()
        for route in state["delayed_status"]:
            route.fulfill(json=dict(current=1, total=5, running=True))
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        badge = button(page, "^Unduh Checklist P3-STE").inner_text()
        assert "20%" not in badge and "Jalan" not in badge, badge
        assert state["calls"].count("p3ste/cancel") == 2, state["calls"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_cancel_failure_reported(browser):
    state = {}
    page = new_page(browser, "cancel-fail", state)
    try:
        button(page, "^Unduh Checklist P3-STE").click()
        button(page, "Pilih Folder Penyimpanan").click()
        button(page, "Mulai Download per Tanggal").click()
        expect(button(page, "^Unduh Checklist P3-STE")).to_contain_text("60%")
        button(page, "Hentikan Proses").click()
        expect(page.get_by_text(re.compile("Gagal menghentikan unduhan", re.I)).first).to_be_visible()
        expect(button(page, "^Unduh Checklist P3-STE")).to_contain_text("60%")
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_activity_cancel_and_links(browser):
    state = {}
    page = new_page(browser, "activity-cancel", state)
    try:
        page.wait_for_load_state("networkidle", timeout=12000)
        button(page, "^Aktivitas$").click()
        expect(button(page, "Batalkan Proses Timemark")).to_be_visible()
        button(page, "Batalkan Proses Timemark").click()
        expect(button(page, "Batalkan Proses Timemark")).not_to_be_visible()
        assert state["calls"].count("timemark/cancel") == 1, state["calls"]
        assert "p3ste/cancel" not in state["calls"], state["calls"]
        page.wait_for_timeout(650)
        expect(button(page, "^Proses Timemark")).not_to_contain_text("%")
        button(page, "Buka Editor Tanggal Per Foto").click()
        assert page.locator("nav .nav-item.active").get_attribute("aria-label") == "Editor Tanggal Per Foto"
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_handoff_duplicate_and_target(browser):
    state = {}
    page = new_page(browser, "handoff", state)
    try:
        page.locator('input[type=file][accept=".pdf"]').first.set_input_files(
            dict(name=NAME, mimeType="application/pdf", buffer=PDF))
        button(page, "^Proses File$").click()
        page.wait_for_function("window.reading")
        page.evaluate("window.releaseFile()")
        expect(button(page, "^Simpan 1 File$")).to_be_enabled()
        button(page, "Pilih Folder Tujuan").click()
        button(page, "^Unduh Checklist P3-STE").click()
        button(page, "Pilih Folder Penyimpanan").click()
        button(page, "Mulai Download per Tanggal").click()
        button(page, "Langsung Rename").click()
        expect(page.get_by_text(re.compile("1 nama duplikat dilewati")).first).to_be_visible()
        button(page, "^Proses File$").click()
        expect(button(page, "^Simpan 2 File$")).to_be_enabled()
        button(page, "^Simpan 2 File$").click()
        expect(page.get_by_text(re.compile("2 file tersimpan")).first).to_be_visible()
        assert len(state["saves"]) == 2, state["saves"]
        assert all(s["folder"] == r"C:\Fixture\TujuanRename" for s in state["saves"]), state["saves"]
        saved = [base64.b64decode(s["data"]) for s in state["saves"]]
        assert sorted(saved) == sorted([PDF, PDF_B]), [len(b) for b in saved]
        assert len({s["filename"] for s in state["saves"]}) == 2, [s["filename"] for s in state["saves"]]
        assert state["calls"].count("get-file") == 2, state["calls"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_handoff_identical_content_dedup(browser):
    state = {}
    page = new_page(browser, "handoff-dedup", state)
    try:
        page.locator('input[type=file][accept=".pdf"]').first.set_input_files(
            dict(name=NAME, mimeType="application/pdf", buffer=PDF))
        button(page, "^Proses File$").click()
        page.wait_for_function("window.reading")
        page.evaluate("window.releaseFile()")
        expect(button(page, "^Simpan 1 File$")).to_be_enabled()
        button(page, "Pilih Folder Tujuan").click()
        button(page, "^Unduh Checklist P3-STE").click()
        button(page, "Pilih Folder Penyimpanan").click()
        button(page, "Mulai Download per Tanggal").click()
        button(page, "Langsung Rename").click()
        expect(page.get_by_text(re.compile("1 nama duplikat dilewati")).first).to_be_visible()
        button(page, "^Proses File$").click()
        expect(button(page, "^Simpan 1 File$")).to_be_enabled()
        assert button(page, "^Simpan 2 File$").count() == 0
        assert state["calls"].count("get-file") == 2, state["calls"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_hidden_scans(browser)
            print("OK: scan tersembunyi & sumber manual bertahan")
            test_three_jobs(browser)
            print("OK: tiga pekerjaan simulasi & pembatalan mandiri")
            test_cancel_late_start_and_status(browser)
            print("OK: start/status terlambat sesudah batal")
            test_cancel_failure_reported(browser)
            print("OK: gagal batal dilaporkan")
            test_activity_cancel_and_links(browser)
            print("OK: batal Timemark dari Aktivitas & tautan batch")
            test_handoff_duplicate_and_target(browser)
            print("OK: duplikat handoff & folder tujuan dipertahankan")
            test_handoff_identical_content_dedup(browser)
            print("OK: deduplikasi isi checklist identik dipertahankan")
        finally:
            browser.close()
    print("Lulus: uji perilaku Task 3.")
