"""Uji perilaku Task 14 — subtab Personil & No. SC Editor Dokumen.

Memastikan toolbar aktif dipisahkan per subtab, handoff Editor Dokumen mengikuti
subtab yang ditampilkan, isian/daftar/proses Personil bertahan saat pindah
subtab (lazy mount), kontrol Personil terjangkau di 1366x768 skala 125%, dan
tidak ada drop/pindai tersembunyi. Semua data sintetis di memori.
"""

import re
from pathlib import Path
from urllib.parse import unquote, urlparse

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1]
SRC = WEB / "src" / "components"
DIST = (WEB / "dist").resolve()
assert (DIST / "index.html").is_file(), "jalankan build Vite terlebih dahulu"

PERSONNEL_PATH = r"C:\Fixture\Personil\SC-awal.pdf"
HANDOFF_NAME = "28-11-2026_HANDOFF.pdf"
HANDOFF_PATH = r"C:\Fixture\Unduhan" + "\\" + HANDOFF_NAME


def test_static_contract():
    date_src = (SRC / "DateChangerPanel.jsx").read_text(encoding="utf-8")
    personnel_src = (SRC / "PersonnelChangerSubTab.jsx").read_text(encoding="utf-8")
    toolbar = date_src.split('<div className="t13a-toolbar">', 1)[1].split("{incomingJob && (", 1)[0]
    assert "activeSubTab === 'date' && (" in toolbar
    assert "+ PDF" in toolbar and "Cari berkas dokumen" in toolbar
    assert toolbar.index("activeSubTab === 'date' && (") < toolbar.index("+ PDF")
    assert toolbar.index("activeSubTab === 'date' && (") < toolbar.index("Cari berkas dokumen")
    assert "handleSubTabChange('personnel')" in toolbar
    assert "personnelMounted" in date_src
    assert "display: activeSubTab === 'date' ? 'flex' : 'none'" in date_src
    assert "display: activeSubTab === 'personnel' ? 'flex' : 'none'" in date_src
    assert "isActive={isActive && activeSubTab === 'personnel'}" in date_src
    assert "personnelRef.current.loadPaths(paths)" in date_src
    assert "activeSubTab === 'personnel' ? personnelBusy : (loading || processing)" in date_src
    assert "apiRef.current = { loadPaths:" in personnel_src
    assert "apiRef={personnelRef}" in date_src
    assert "overflowY: 'auto'" in personnel_src
    assert "onBusyChange(loading || processing)" in personnel_src
    print("OK: kontrak statis subtab & handoff Personil")


def make_page(browser):
    state = {
        "calls": [], "personnel_scans": [], "date_scans": [], "errors": [],
        "held_route": None, "hold_scan": False,
    }
    page = browser.new_page(
        viewport=dict(width=1092, height=614),
        device_scale_factor=1.25,
        service_workers="block",
        reduced_motion="reduce",
    )
    page.set_default_timeout(12000)
    page.on("pageerror", lambda exc: state["errors"].append(str(exc)))

    def handler(route):
        req = route.request
        parsed = urlparse(req.url)
        path = unquote(parsed.path)
        if "/api/" not in path:
            file = (DIST / (path.strip("/") or "index.html")).resolve()
            if file.is_relative_to(DIST) and file.is_file():
                return route.fulfill(path=file)
            return route.abort()
        api = path.split("/api/")[-1]
        state["calls"].append(api)
        body = req.post_data_json or {}
        if api == "timemark/pegawai":
            return route.fulfill(json=dict(
                presets=[], active_preset_id="",
                daftar_pegawai=dict(
                    resor=dict(nama="RESOR UJI", no_sc="PRP-RES", nipp="111"),
                    kaur=[dict(nama="KAUR UJI", no_sc="PRP-KAUR", nipp="222")],
                    pnc=[dict(nama="PNC UJI", no_sc="PRP-PNC", nipp="333")],
                ),
            ))
        if api == "personnel-changer/scan":
            state["personnel_scans"].append(body)
            if state["hold_scan"]:
                state["hold_scan"] = False
                state["held_route"] = route
                return
            paths = body.get("paths") or []
            items = [dict(
                filename=p.split("\\")[-1], path=p, date="28-11-2026",
                personnel_str="PERSONIL LAMA", detected_resor="RESOR LAMA",
            ) for p in paths if p.lower().endswith(".pdf")]
            return route.fulfill(json=dict(ok=True, items=items))
        if api == "date-changer/scan":
            state["date_scans"].append(body)
            return route.fulfill(json=dict(ok=True, items=[]))
        if api == "select-folder":
            return route.fulfill(json=dict(path=r"C:\Fixture\Unduhan"))
        if api == "p3ste/status":
            return route.fulfill(json=dict(
                running=False, current=1, total=1,
                downloaded_files=[dict(name=HANDOFF_NAME, path=HANDOFF_PATH)],
            ))
        if api == "accounts":
            return route.fulfill(json=dict(
                accounts=[dict(id="t", name="Fixture", nipp="000", password="test")],
                selected_id="t",
            ))
        return route.fulfill(json=dict(
            ok=True, success=True, running=False, logs=[], step_statuses={}, files=[],
        ))

    page.route("**/*", handler)
    page.goto("https://fixture.invalid/")
    page.wait_for_load_state("networkidle")
    return page, state


def open_menu(page, label):
    page.locator("nav .nav-item").filter(has_text=label).first.click()
    page.wait_for_load_state("networkidle")
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")


def assert_reachable(page, locator, label):
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    assert box, f"{label}: tidak punya bounding box"
    vp = page.viewport_size
    assert box["x"] >= -1 and box["y"] >= -1, f"{label}: terpotong {box}"
    assert box["x"] + box["width"] <= vp["width"] + 1, f"{label}: kanan {box}"
    assert box["y"] + box["height"] <= vp["height"] + 1, f"{label}: bawah {box}"


def test_personnel_subtab_behavior(browser):
    page, state = make_page(browser)
    try:
        open_menu(page, "Editor Dokumen")
        doc = page.locator('[data-panel="doc"]')
        expect(doc).to_be_visible()
        # Lazy mount: Personil belum ada di DOM sebelum tab dibuka.
        assert page.locator(".doc-personnel-slot").count() == 0
        expect(doc.get_by_role("button", name="+ PDF", exact=True)).to_be_visible()
        expect(doc.locator(".t13a-search")).to_be_visible()
        expect(doc.locator(".doc-date-slot")).to_be_visible()

        person_tab = doc.get_by_role("tab", name=re.compile("Personil"))
        date_tab = doc.get_by_role("tab", name=re.compile("Tanggal"))
        person_tab.click()
        slot = doc.locator(".doc-personnel-slot")
        expect(slot).to_be_visible()
        expect(doc.locator(".doc-date-slot")).to_be_hidden()
        expect(doc.get_by_role("button", name="+ PDF", exact=True)).to_have_count(0)
        expect(doc.locator(".t13a-search")).to_have_count(0)
        expect(slot.get_by_role("button", name=re.compile("Pilih Berkas PDF"))).to_be_visible()
        pegawai_calls = state["calls"].count("timemark/pegawai")

        box = slot.get_by_placeholder(re.compile("Ketik atau tempel path"))
        box.fill(PERSONNEL_PATH)
        box.press("Enter")
        expect(slot.locator("tbody tr")).to_have_count(1)
        assert len(state["personnel_scans"]) == 1
        assert state["personnel_scans"][0].get("paths") == [PERSONNEL_PATH]
        assert not state["date_scans"], state["date_scans"]
        assert "date-changer/scan" not in state["calls"]

        # Isian manual Personil (pegawai kustom + No. SC) masuk target.
        slot.get_by_placeholder("Nama Pegawai Baru...").fill("PETUGAS UJI")
        slot.get_by_placeholder("No. SC (PRP...)...").fill("PRP-UJI-01")
        slot.get_by_role("button", name="+ Tambah", exact=True).click()
        expect(slot.get_by_text("PETUGAS UJI", exact=True).first).to_be_visible()

        # Pindah ke Tanggal lalu kembali: daftar, path manual, target, status tetap.
        date_tab.click()
        expect(doc.locator(".doc-date-slot")).to_be_visible()
        expect(slot).to_be_hidden()
        expect(doc.get_by_role("button", name="+ PDF", exact=True)).to_be_visible()
        expect(doc.locator(".t13a-search")).to_be_visible()
        assert not state["date_scans"], "pindah tab tidak boleh memicu scan Tanggal"
        person_tab.click()
        expect(slot).to_be_visible()
        assert slot.get_by_placeholder(re.compile("Ketik atau tempel path")).input_value() == PERSONNEL_PATH
        expect(slot.locator("tbody tr")).to_have_count(1)
        expect(slot.get_by_text("PETUGAS UJI", exact=True).first).to_be_visible()
        expect(slot.locator("tbody tr").first).to_contain_text("SC-awal.pdf")
        assert len(state["personnel_scans"]) == 1, "tidak ada pemuatan ulang tersembunyi"
        assert state["calls"].count("timemark/pegawai") == pegawai_calls, "profil pegawai tidak dimuat ulang"
        assert not state["date_scans"], state["date_scans"]

        # Kontrol Personil terjangkau di 1366x768 skala 125% (viewport CSS 1092x614).
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        assert_reachable(page, slot.get_by_role("button", name=re.compile("Pilih Berkas PDF")), "pilih berkas")
        assert_reachable(page, slot.get_by_placeholder(re.compile("Ketik atau tempel path")), "path manual")
        assert_reachable(page, slot.get_by_role("button", name=re.compile("Pindai Path")), "pindai path")
        assert_reachable(page, slot.get_by_placeholder("Nama Pegawai Baru..."), "nama kustom")
        assert_reachable(page, slot.get_by_role("button", name="+ Tambah", exact=True), "tambah kustom")
        assert_reachable(page, slot.get_by_role("button", name=re.compile("Terapkan Personil Baru")), "terapkan")
        assert_reachable(page, slot.get_by_role("button", name=re.compile("Terapkan Personil Baru")), "terapkan ulang")
        assert_reachable(page, slot.locator("tbody tr").first.get_by_title("Hapus dari daftar"), "hapus baris")
        assert_reachable(page, date_tab, "tab Tanggal")
        assert_reachable(page, person_tab, "tab Personil")

        # Handoff Editor Dokumen dikonfirmasi saat subtab Personil tampil.
        open_menu(page, "Unduh Checklist P3-STE")
        down = page.locator('[data-panel="download"]')
        down.get_by_role("button", name=re.compile("Pilih Folder Penyimpanan")).click()
        expect(page.get_by_text("Folder target dipilih:", exact=False).first).to_be_visible()
        down.get_by_role("button", name=re.compile("Mulai Download per Tanggal")).click()
        doc_handoff = down.get_by_role("button", name=re.compile(r"Editor Dokumen \(1 PDF\)"))
        expect(doc_handoff).to_be_visible()
        doc_handoff.click()
        review = down.get_by_role("region", name="Tinjau handoff unduhan")
        expect(review).to_be_visible()
        review.get_by_role("button", name=re.compile("Konfirmasi kirim ke Editor Dokumen")).click()

        # Kembali ke Editor Dokumen: subtab aktif tetap Personil, daftar & isian utuh.
        expect(doc).to_be_visible()
        expect(slot).to_be_visible()
        expect(doc.locator(".doc-date-slot")).to_be_hidden()
        expect(doc.get_by_role("region", name="Tinjau handoff Editor Dokumen")).to_be_visible()
        assert slot.get_by_placeholder(re.compile("Ketik atau tempel path")).input_value() == PERSONNEL_PATH
        expect(slot.locator("tbody tr")).to_have_count(1)
        expect(slot.get_by_text("PETUGAS UJI", exact=True).first).to_be_visible()
        assert not state["date_scans"], "handoff tidak boleh ke date-changer saat Personil aktif"

        load_btn = doc.get_by_role("region", name="Tinjau handoff Editor Dokumen").get_by_role(
            "button", name=re.compile("Muat daftar PDF")
        )
        state["hold_scan"] = True
        load_btn.click()
        expect(load_btn).to_be_disabled()
        for _ in range(50):
            if state["held_route"] is not None:
                break
            page.wait_for_timeout(20)
        assert state["held_route"] is not None, "scan Personil tidak terkirim"
        state["held_route"].fulfill(json=dict(ok=True, items=[dict(
            filename=HANDOFF_NAME, path=HANDOFF_PATH, date="28-11-2026",
            personnel_str="PERSONIL LAMA", detected_resor="RESOR LAMA",
        )]))
        state["held_route"] = None
        expect(slot.locator("tbody tr")).to_have_count(2)
        expect(doc.get_by_role("region", name="Tinjau handoff Editor Dokumen")).to_have_count(0)
        assert len(state["personnel_scans"]) == 2
        assert state["personnel_scans"][-1].get("paths") == [HANDOFF_PATH]
        assert not state["date_scans"], state["date_scans"]
        assert "date-changer/scan" not in state["calls"], state["calls"]
        # Daftar lama tidak terganti; path manual dan target kustom tetap.
        expect(slot.locator("tbody tr").first).to_contain_text("SC-awal.pdf")
        expect(slot.locator("tbody tr").nth(1)).to_contain_text(HANDOFF_NAME)
        assert slot.get_by_placeholder(re.compile("Ketik atau tempel path")).input_value() == PERSONNEL_PATH
        expect(slot.get_by_text("PETUGAS UJI", exact=True).first).to_be_visible()
        assert not state["errors"], state["errors"]

        # Tanggal tetap memakai kontrol Tanggal (handoff Tanggal diuji test_task13a).
        date_tab.click()
        expect(doc.locator(".doc-date-slot")).to_be_visible()
        expect(slot).to_be_hidden()
        expect(doc.get_by_role("button", name="+ PDF", exact=True)).to_be_visible()
        expect(doc.locator(".t13a-search")).to_be_visible()
        expect(doc.locator("tbody:visible tr")).to_have_count(0)
    finally:
        page.close()
    print("OK: perilaku subtab Personil, handoff, retensi, dan keterjangkauan")


if __name__ == "__main__":
    test_static_contract()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_personnel_subtab_behavior(browser)
        finally:
            browser.close()
    print("Lulus: uji perilaku Task 14 Personil.")
