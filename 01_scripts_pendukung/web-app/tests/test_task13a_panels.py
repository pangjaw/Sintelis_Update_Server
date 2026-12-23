"""Uji perilaku Task 13a di Chromium: panel pratinjau, handoff aman, tanpa impor folder.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task13a_panels.py`.
Memakai dist Vite dan fixture sintetis; tidak menyentuh data lapangan.
"""

import base64
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import fitz
from playwright.sync_api import expect, sync_playwright

DIST = (Path(__file__).resolve().parents[1] / "dist").resolve()
assert (DIST / "index.html").is_file(), "jalankan build Vite terlebih dahulu"

PDF_NAME = "28-11-2026_SIMULASI.pdf"
FOLDER = r"C:\Fixture\Unduhan"
TARGET = r"C:\Fixture\TujuanRename"
NEXT_FOLDER = r"C:\Fixture\UnduhanBerikut"


def make_pdf(extra=""):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((30, 45), "PERAWATAN PERALATAN DALAM PERSINYALAN ELEKTRIK\nRESOR STL BOGOR LOKASI BOGOR")
        if extra:
            page.insert_text((30, 90), extra)
        return doc.tobytes()


def make_color_pdf(rgb):
    with fitz.open() as doc:
        page = doc.new_page(width=400, height=550)
        page.draw_rect(page.rect, fill=rgb)
        return doc.tobytes()


PDF = make_pdf()
PDF_B = make_pdf("CATATAN SINTETIS CHECKLIST KEDUA")
PDF_RED = make_color_pdf((1, 0, 0))
PDF_BLUE = make_color_pdf((0, 0, 1))


def new_page(browser, mode, state, gate=True):
    state.update(calls=[], saves=[], errors=[])
    page = browser.new_page(viewport=dict(width=1366, height=768), service_workers="block")
    page.set_default_timeout(12000)
    page.on("pageerror", lambda exc: state["errors"].append(str(exc)))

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
        if api == "select-files":
            return route.fulfill(json=dict(items=[dict(name=PDF_NAME, size=len(PDF), path=f"{FOLDER}\\{PDF_NAME}")], token="fixture"))
        if api == "select-folder":
            chosen = TARGET if state["calls"].count("select-folder") == 1 and mode == "handoff" else FOLDER
            return route.fulfill(json=dict(path=chosen))
        if api == "read-pdf":
            return route.fulfill(body=PDF, content_type="application/pdf")
        if api == "get-file":
            queried = parse_qs(urlparse(req.url).query).get("path", [""])[0]
            body = PDF_B if "BARU" in queried else PDF
            return route.fulfill(body=body, content_type="application/pdf")
        if api in ("save-file", "save-dialog-file"):
            body = req.post_data_json or {}
            state["saves"].append(body)
            save_mode = state.get("save_mode")
            filename = str(body.get("filename") or "")
            if save_mode == "skipped":
                return route.fulfill(json=dict(
                    ok=True, status="skipped", path=f"{TARGET}\\{filename}",
                ))
            if save_mode == "renamed":
                actual = re.sub(r"\.pdf$", " (2).pdf", filename, flags=re.I)
                state["renamed_to"] = actual
                return route.fulfill(json=dict(
                    ok=True, status="saved", path=f"{TARGET}\\{actual}",
                ))
            return route.fulfill(json=dict(ok=True, success=True))
        if api == "date-changer/scan":
            paths = (req.post_data_json or {}).get("paths") or []
            items = [dict(
                filename=p.split("\\")[-1], path=p, detected_date="2026-12-01",
            ) for p in paths if p.lower().endswith(".pdf")]
            return route.fulfill(json=dict(ok=True, items=items))
        if api == "p3ste/status":
            files = []
            if mode == "handoff":
                files = [
                    dict(name=PDF_NAME, path=f"{FOLDER}\\{PDF_NAME}"),
                    dict(name="28-11-2026_BARU.pdf", path=f"{FOLDER}\\28-11-2026_BARU.pdf"),
                ]
            elif mode == "docflow":
                files = [dict(name=PDF_NAME, path=f"{FOLDER}\\{PDF_NAME}")]
            elif mode == "empty":
                files = []
            elif mode == "nonpdf":
                files = [dict(name="catatan.txt", path=f"{FOLDER}\\catatan.txt")]
            return route.fulfill(json=dict(
                running=False, current=3, total=3, downloaded_files=files,
            ))
        return route.fulfill(json=dict(
            ok=True, success=True, running=False, logs=[], step_statuses={},
            files=[], accounts=[dict(id="t", name="Fixture", nipp="000", password="test")],
            selected_id="t", presets=[],
        ))

    page.route("**/*", handler)
    gate_js = "window.reading=true;await gate;" if gate else ""
    page.add_init_script("""window.pdfReads=0;const orig=File.prototype.arrayBuffer;
        const gate=new Promise(r=>window.releaseFile=r);
        File.prototype.arrayBuffer=async function(){window.pdfReads++;%sreturn orig.call(this)}""" % gate_js)
    page.goto("https://fixture.invalid/")
    return page


def button(page, label):
    return page.get_by_role("button", name=re.compile(label, re.I)).first


def test_preview_surfaces_and_audit_navigation(browser):
    state = {}
    page = new_page(browser, "preview", state)
    try:
        expect(page.get_by_text("Preview halaman 1")).to_be_visible()
        expect(button(page, "Pilih Folder Tujuan")).to_be_visible()
        expect(button(page, "^Proses File$")).to_be_visible()
        expect(page.locator(".dropzone:visible")).to_have_count(1)
        button(page, "^Unduh Checklist P3-STE").click()
        expect(page.get_by_text("Antrean unduhan").first).to_be_visible()
        expect(page.get_by_text("Simpan unduhan").first).to_be_visible()
        expect(button(page, "Pilih Folder Penyimpanan")).to_be_visible()
        expect(page.get_by_placeholder(re.compile("Path folder penyimpanan"))).to_be_visible()
        expect(button(page, "Mulai Download per Tanggal")).to_be_visible()
        button(page, "^Cek Kelengkapan Aset$").click()
        expect(page.get_by_text(re.compile("Hasil Rename")).first).to_be_visible()
        expect(page.get_by_text(re.compile("Folder arsip")).first).to_be_visible()
        expect(page.get_by_text("Hanya yang kurang").first).to_be_visible()
        expect(button(page, "Periksa kelengkapan")).to_be_visible()
        expect(button(page, "Ekspor daftar")).to_be_visible()
        button(page, "Tinjau unduhan yang kurang").click()
        assert page.locator("nav .nav-item.active").get_attribute("aria-label") == "Unduh Checklist P3-STE"
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_pdf_preview_on_demand_out_of_order_and_error(browser):
    state = {}
    page = new_page(browser, "preview", state, gate=False)
    try:
        panel = page.locator('[data-panel="rename"]')
        page.locator('input[type=file][accept=".pdf"]').first.set_input_files([
            dict(name="MERAH.pdf", mimeType="application/pdf", buffer=PDF_RED),
            dict(name="BIRU.pdf", mimeType="application/pdf", buffer=PDF_BLUE),
        ])
        row_merah = panel.locator("tbody tr").filter(has_text="MERAH.pdf").first
        row_biru = panel.locator("tbody tr").filter(has_text="BIRU.pdf").first
        expect(row_merah.get_by_role("button", name=re.compile("pratinjau", re.I))).to_be_visible()
        expect(row_biru.get_by_role("button", name=re.compile("pratinjau", re.I))).to_be_visible()
        assert page.evaluate("window.pdfReads") == 0, "pratinjau tidak boleh membaca sebelum diminta"
        assert "read-pdf" not in state["calls"], state["calls"]

        def pixel(index):
            return """index => [...document.querySelectorAll('canvas')].some(c => {
                if (!c.offsetWidth || c.width < 2 || c.height < 2) return false;
                const d = c.getContext('2d').getImageData(c.width >> 1, c.height >> 1, 1, 1).data;
                return d[index] > 230 && d[(index + 1) % 3] < 30 && d[(index + 2) % 3] < 30;
            })"""

        row_merah.get_by_role("button", name=re.compile("pratinjau", re.I)).click()
        page.wait_for_function(pixel(0), arg=0)
        assert page.evaluate("window.pdfReads") == 1
        page.keyboard.press("Escape")
        page.wait_for_function("() => ![...document.querySelectorAll('canvas')].some(c => c.offsetWidth > 0)")

        # Klik baris lambat lalu cepat: hasil cepat harus menang, hasil lama tidak menimpa.
        page.evaluate("""() => {
            const base = File.prototype.arrayBuffer;
            File.prototype.arrayBuffer = async function () {
                if (this.name === 'BIRU.pdf') await new Promise(r => setTimeout(r, 350));
                return base.call(this);
            };
        }""")
        row_biru.get_by_role("button", name=re.compile("pratinjau", re.I)).click()
        row_merah.get_by_role("button", name=re.compile("pratinjau", re.I)).click()
        page.wait_for_function(pixel(0), arg=0)
        page.wait_for_timeout(450)
        assert page.evaluate(pixel(0), 0), "hasil pratinjau lama menimpa pilihan baru"
        expect(panel.locator(".t13a-preview").get_by_text("MERAH.pdf", exact=True)).to_be_visible()

        # Ganti berkas menutup dan membersihkan pratinjau.
        page.locator('input[type=file][accept=".pdf"]').first.set_input_files(
            dict(name="ERROR.pdf", mimeType="application/pdf", buffer=PDF_RED))
        expect(panel.get_by_text("Pilih tombol", exact=False).first).to_be_visible()
        assert page.evaluate("() => ![...document.querySelectorAll('canvas')].some(c => c.offsetWidth > 0)")

        # Galat render ditampilkan pada baris terkait tanpa membuat layar crash.
        page.evaluate("""() => {
            const base = File.prototype.arrayBuffer;
            File.prototype.arrayBuffer = async function () {
                if (this.name === 'ERROR.pdf') throw new Error('PDF rusak');
                return base.call(this);
            };
        }""")
        row_error = panel.locator("tbody tr").filter(has_text="ERROR.pdf").first
        row_error.get_by_role("button", name=re.compile("pratinjau", re.I)).click()
        expect(panel.get_by_text(re.compile("Gagal memuat pratinjau ERROR.pdf", re.I))).to_be_visible()
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_downloader_handoff_review_to_doc_and_process(browser):
    state = {}
    page = new_page(browser, "docflow", state, gate=False)
    try:
        button(page, "^Unduh Checklist P3-STE").click()
        downloader = page.locator('[data-panel="download"]')
        button(page, "Pilih Folder Penyimpanan").click()
        expect(page.get_by_text("Folder target dipilih:", exact=False).first).to_be_visible()
        button(page, "Mulai Download per Tanggal").click()
        expect(downloader.get_by_role("button", name=re.compile("Langsung Rename"))).to_be_visible()
        doc_btn = downloader.get_by_role("button", name=re.compile("Editor Dokumen"))
        process_btn = downloader.get_by_role("button", name=re.compile("Proses Timemark"))
        expect(doc_btn).to_be_visible()
        expect(process_btn).to_be_visible()
        assert state["calls"].count("date-changer/scan") == 0

        doc_btn.click()
        region = downloader.get_by_role("region", name="Tinjau handoff unduhan")
        expect(region).to_be_visible()
        expect(region.get_by_text(PDF_NAME, exact=True)).to_be_visible()
        expect(region.get_by_text(FOLDER, exact=False)).to_be_visible()
        assert state["calls"].count("date-changer/scan") == 0
        region.get_by_role("button", name=re.compile("Konfirmasi kirim ke Editor Dokumen")).click()

        doc = page.locator('[data-panel="doc"]')
        doc_region = doc.get_by_role("region", name="Tinjau handoff Editor Dokumen")
        expect(doc_region).to_be_visible()
        expect(page.locator("nav .nav-item.active")).to_have_attribute("aria-label", "Editor Dokumen")
        expect(doc_region.get_by_text(PDF_NAME, exact=True)).to_be_visible()
        assert state["calls"].count("date-changer/scan") == 0, "handoff tidak boleh memindai folder otomatis"
        doc_region.get_by_role("button", name=re.compile("Muat daftar PDF")).click()
        expect(doc.locator("tbody:visible tr")).to_have_count(1)
        assert state["calls"].count("date-changer/scan") == 1
        expect(doc.get_by_role("region", name="Tinjau handoff Editor Dokumen")).to_have_count(0)

        button(page, "^Unduh Checklist P3-STE").click()
        process_btn.click()
        process_region = downloader.get_by_role("region", name="Tinjau handoff unduhan")
        expect(process_region.get_by_text(PDF_NAME, exact=True)).to_be_visible()
        process_region.get_by_role("button", name=re.compile("Konfirmasi kirim ke Proses Timemark")).click()
        expect(page.locator("nav .nav-item.active")).to_have_attribute("aria-label", "Proses Timemark")
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_handoff_next_preserves_target_and_skips_directory_import(browser):
    state = {}
    page = new_page(browser, "handoff", state)
    try:
        page.locator('input[type=file][accept=".pdf"]').first.set_input_files(
            dict(name=PDF_NAME, mimeType="application/pdf", buffer=PDF))
        button(page, "^Proses File$").click()
        page.wait_for_function("window.reading")
        page.evaluate("window.releaseFile()")
        expect(button(page, "^Simpan 1 File$")).to_be_enabled()
        button(page, "Pilih Folder Tujuan").click()

        button(page, "^Unduh Checklist P3-STE").click()
        button(page, "Pilih Folder Penyimpanan").click()
        expect(page.get_by_text("Folder target dipilih:", exact=False).first).to_be_visible()
        button(page, "Mulai Download per Tanggal").click()
        expect(button(page, "Langsung Rename")).to_be_visible()
        page.get_by_placeholder(re.compile("Path folder penyimpanan")).fill(NEXT_FOLDER)
        button(page, "Langsung Rename").click()

        expect(page.get_by_text(re.compile("Berhasil memuat 1 file PDF")).first).to_be_visible()
        expect(page.get_by_text(re.compile("1 nama duplikat dilewati")).first).to_be_visible()
        assert "list-folder-pdfs" not in state["calls"], state["calls"]
        button(page, "^Proses File$").click()
        expect(button(page, "^Simpan 2 File$")).to_be_enabled()
        button(page, "^Simpan 2 File$").click()
        expect(page.get_by_text(re.compile("2 file tersimpan ke")).first).to_be_visible()
        assert len(state["saves"]) == 2, state["saves"]
        assert all(s["folder"] == TARGET for s in state["saves"]), state["saves"]
        assert state["calls"].count("get-file") == 2, state["calls"]

        # Hasil Rename yang tersimpan dapat dialihkan lewat tinjauan eksplisit.
        rename_panel = page.locator('[data-panel="rename"]')
        doc_btn = rename_panel.get_by_role("button", name=re.compile("Editor Dokumen \\(2 PDF\\)"))
        process_btn = rename_panel.get_by_role("button", name=re.compile("Proses Timemark \\(2 PDF\\)"))
        expect(doc_btn).to_be_visible()
        expect(process_btn).to_be_visible()
        doc_btn.click()
        region = rename_panel.get_by_role("region", name="Tinjau handoff hasil Rename")
        expect(region).to_be_visible()
        expect(region.get_by_text("Sumber:", exact=False)).to_contain_text(TARGET)
        expect(region.locator(".t13a-handoff-files li")).to_have_count(2)
        expect(region.get_by_text("PERAWATAN PDSE BOO 28-11-2026.pdf", exact=True)).to_be_visible()
        assert "date-changer/scan" not in state["calls"], state["calls"]
        region.get_by_role("button", name=re.compile("Konfirmasi kirim ke Editor Dokumen")).click()
        doc_panel = page.locator('[data-panel="doc"]')
        expect(doc_panel.get_by_role("region", name="Tinjau handoff Editor Dokumen")).to_be_visible()
        expect(doc_panel.get_by_text("PERAWATAN PDSE BOO 28-11-2026.pdf", exact=True).first).to_be_visible()
        assert "date-changer/scan" not in state["calls"], "Rename handoff tidak boleh scan otomatis"
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_empty_or_non_pdf_results_do_not_import_directory(browser):
    for mode in ("empty", "nonpdf"):
        state = {}
        page = new_page(browser, mode, state)
        try:
            button(page, "^Unduh Checklist P3-STE").click()
            button(page, "Pilih Folder Penyimpanan").click()
            expect(page.get_by_text("Folder target dipilih:", exact=False).first).to_be_visible()
            button(page, "Mulai Download per Tanggal").click()
            page.wait_for_timeout(1300)
            assert button(page, "Langsung Rename").count() == 0, f"{mode}: handoff tidak boleh tersedia"
            assert "list-folder-pdfs" not in state["calls"], state["calls"]
            assert "get-file" not in state["calls"], state["calls"]
            assert not state["errors"], state["errors"]
        finally:
            page.close()


def test_rename_skipped_is_not_counted_or_offered_for_handoff(browser):
    state = {"save_mode": "skipped"}
    page = new_page(browser, "handoff", state)
    try:
        page.locator('input[type=file][accept=".pdf"]').first.set_input_files(
            dict(name=PDF_NAME, mimeType="application/pdf", buffer=PDF))
        button(page, "^Proses File$").click()
        page.wait_for_function("window.reading")
        page.evaluate("window.releaseFile()")
        expect(button(page, "^Simpan 1 File$")).to_be_enabled()
        button(page, "Pilih Folder Tujuan").click()
        expect(page.get_by_text("Mode ZIP (belum pilih folder)")).to_have_count(0)
        button(page, "^Simpan 1 File$").click()

        expect(button(page, "^Proses File$")).to_be_enabled()
        assert len(state["saves"]) == 1, state["saves"]
        panel = page.locator('[data-panel="rename"]')
        body = panel.inner_text()
        assert "1 file tersimpan ke" not in body, body[-500:]
        assert re.search(r"dilewati|terlewati|dilewatkan", body, re.I), body[-500:]
        expect(panel.get_by_role("status").first).to_contain_text(re.compile("dilewati", re.I))
        assert panel.get_by_role("button", name=re.compile(r"Editor Dokumen \(1 PDF\)")).count() == 0
        assert panel.get_by_role("button", name=re.compile(r"Proses Timemark \(1 PDF\)")).count() == 0
        assert not state["errors"], state["errors"]
    finally:
        page.close()
    print("test_task13a_panels rename skip: PASS")


def test_rename_handoff_uses_backend_actual_name_and_path(browser):
    state = {"save_mode": "renamed"}
    page = new_page(browser, "handoff", state)
    try:
        page.locator('input[type=file][accept=".pdf"]').first.set_input_files(
            dict(name=PDF_NAME, mimeType="application/pdf", buffer=PDF))
        button(page, "^Proses File$").click()
        page.wait_for_function("window.reading")
        page.evaluate("window.releaseFile()")
        expect(button(page, "^Simpan 1 File$")).to_be_enabled()
        button(page, "Pilih Folder Tujuan").click()
        expect(page.get_by_text("Mode ZIP (belum pilih folder)")).to_have_count(0)
        button(page, "^Simpan 1 File$").click()

        expect(page.get_by_text(re.compile("1 file tersimpan ke")).first).to_be_visible()
        actual = state.get("renamed_to")
        assert actual and actual.endswith(" (2).pdf"), state
        assert state["saves"][0]["filename"] != actual, "backend mengubah nama aktual"
        panel = page.locator('[data-panel="rename"]')
        expect(panel.get_by_role("button", name=re.compile(r"Editor Dokumen \(1 PDF\)"))).to_be_visible()
        expect(panel.get_by_role("button", name=re.compile(r"Proses Timemark \(1 PDF\)"))).to_be_visible()

        panel.get_by_role("button", name=re.compile(r"Editor Dokumen \(1 PDF\)")).click()
        region = panel.get_by_role("region", name="Tinjau handoff hasil Rename")
        expect(region).to_be_visible()
        expect(region.get_by_text("Sumber:", exact=False)).to_contain_text(TARGET)
        items = region.locator(".t13a-handoff-files li")
        expect(items).to_have_count(1)
        expect(items.first).to_have_text(actual)
        assert items.first.get_attribute("title") == f"{TARGET}\\{actual}"
        assert not state["errors"], state["errors"]
    finally:
        page.close()
    print("test_task13a_panels rename actual backend name/path: PASS")


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_preview_surfaces_and_audit_navigation(browser)
            print("OK: panel pratinjau Downloader/Rename/Cek Kelengkapan & navigasi tinjau")
            test_pdf_preview_on_demand_out_of_order_and_error(browser)
            print("OK: pratinjau PDF saat diminta, urutan terbalik, galat & pembersihan")
            test_downloader_handoff_review_to_doc_and_process(browser)
            print("OK: handoff Downloader ke Editor Dokumen/Proses Timemark dengan tinjauan")
            test_handoff_next_preserves_target_and_skips_directory_import(browser)
            print("OK: handoff memakai folder hasil unduhan & mempertahankan target")
            test_empty_or_non_pdf_results_do_not_import_directory(browser)
            print("OK: daftar hasil kosong/non-PDF tidak memicu impor folder")
            test_rename_skipped_is_not_counted_or_offered_for_handoff(browser)
            print("OK: simpan dilewati tidak dihitung tersimpan & tidak ditawarkan handoff")
            test_rename_handoff_uses_backend_actual_name_and_path(browser)
            print("OK: handoff Rename memakai nama & path aktual dari backend")
        finally:
            browser.close()
    print("Lulus: uji perilaku Task 13a.")
