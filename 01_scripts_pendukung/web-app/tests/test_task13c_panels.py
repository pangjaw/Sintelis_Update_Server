"""Uji perilaku Task 13c di Chromium headless: Jadwal, Export, Pegawai, handoff PDF.

Run with `python -X utf8 01_scripts_pendukung/web-app/tests/test_task13c_panels.py`.
Memakai dist Vite dan route sintetis; tidak menyentuh data lapangan.
"""

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from playwright.sync_api import expect, sync_playwright

DIST = (Path(__file__).resolve().parents[1] / "dist").resolve()
assert (DIST / "index.html").is_file(), "jalankan build Vite terlebih dahulu"

PDF_NAME = "28-11-2026_SIMULASI.pdf"
SOURCE = r"C:\Fixture\PDF"
FOTO = r"C:\Fixture\Foto"
OUTPUT = r"C:\Fixture\Output"
UNDUHAN = r"C:\Fixture\Unduhan"
TTD = r"C:\Fixture\ttd.png"

SCHEDULE_DATA = {
    "version": 3,
    "schedules": [
        {
            "file": "28-11-2026_A.pdf",
            "date": "01-11-2026",
            "iso_date": "2026-11-01",
            "tim": 1,
            "btp": "BTP JAK",
            "category": "Perawatan",
            "waktu_menit": 45,
            "assets": [
                {
                    "type": "PDSE",
                    "detail": "Aset Alpha",
                    "code": "A1",
                    "waktu_menit": 45,
                    "photos": {
                        "0.jpg": "2026-11-01T08:00:00",
                        "50.jpg": "2026-11-01T08:30:00",
                        "100.jpg": "2026-11-01T08:45:00",
                    },
                },
                {
                    "type": "GENSET",
                    "detail": "Aset Beta",
                    "code": "B1",
                    "waktu_menit": 30,
                    "photos": {
                        "0.jpg": "2026-11-01T09:00:00",
                        "50.jpg": "2026-11-01T09:15:00",
                        "100.jpg": "2026-11-01T09:30:00",
                    },
                },
            ],
        },
        {
            "file": "02-11-2026_B.pdf",
            "date": "02-11-2026",
            "iso_date": "2026-11-02",
            "tim": 2,
            "btp": "BTP JAK",
            "category": "Gangguan",
            "detail": "Aset Gamma",
            "code": "G1",
            "waktu_menit": 45,
            "photos": {
                "0.jpg": "2026-11-02T10:00:00",
                "50.jpg": "2026-11-02T10:30:00",
                "100.jpg": "2026-11-02T10:45:00",
            },
        },
    ],
}

PEGAWAI = {
    "resor": {"nama": "Budi", "nipp": "123", "no_sc": ""},
    "kaur": [{"nama": "Sari", "nipp": "456", "no_sc": "SC-1", "jabatan": "KAUR", "tim": "Tim 1", "ttd": ""}],
    "pnc": [{"nama": "Dedi", "nipp": "789", "no_sc": "", "jabatan": "PNC", "tim": "Tim 2", "ttd": ""}],
}
PRESETS = [
    {
        "id": "preset_a",
        "name": "Reguler",
        "data": json.loads(json.dumps(PEGAWAI)),
    }
]


def new_page(browser, state, tm_running=False):
    state.update(calls=[], posts={}, errors=[], tm_running=tm_running)
    page = browser.new_page(viewport=dict(width=1366, height=768), service_workers="block")
    page.set_default_timeout(12000)
    page.on("pageerror", lambda exc: state["errors"].append(str(exc)))
    groups = {
        "groups": {"source": SOURCE, "target": "", "foto": FOTO, "edited": "", "simpan": OUTPUT, "schedule": ""},
        "follow": {"foto": False, "edited": True, "simpan": False},
    }
    page.add_init_script(
        "localStorage.setItem('sintelis.timemark.groups'," + json.dumps(json.dumps(groups)) + ");"
    )

    def record_post(key, req):
        state["posts"].setdefault(key, []).append(req.post_data_json)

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

        if api == "fs/tree":
            return route.fulfill(json=dict(
                ok=True,
                path=parse_qs(urlparse(req.url).query).get("path", [""])[0],
                nodes=[dict(type="dir", path=SOURCE + r"\Sub", name="Sub", hasChildren=False)],
            ))
        if api == "select-folder":
            return route.fulfill(json=dict(path=UNDUHAN))
        if api == "select-file":
            return route.fulfill(json=dict(path=TTD))
        if api == "timemark/schedule-list":
            state.setdefault("queries", {}).setdefault("schedule-list", []).append(
                parse_qs(urlparse(req.url).query)
            )
            return route.fulfill(json=dict(ok=True, source=SOURCE + r"\schedule.json", data=SCHEDULE_DATA))
        if api == "timemark/generate-schedule":
            record_post("generate-schedule", req)
            return route.fulfill(json=dict(
                ok=True,
                data=SCHEDULE_DATA,
                source=SOURCE + r"\schedule.json",
                message="Jadwal otomatis berhasil dibuat (uji).",
            ))
        if api == "timemark/export-schedule-json":
            record_post("export-schedule-json", req)
            return route.fulfill(json=dict(ok=True, path=OUTPUT + r"\schedule.json"))
        if api == "timemark/export-schedule-excel":
            record_post("export-schedule-excel", req)
            return route.fulfill(json=dict(ok=True, path=OUTPUT + r"\Schedule Sheet.xlsx"))
        if api == "timemark/detect-excel-period":
            record_post("detect-excel-period", req)
            return route.fulfill(json=dict(
                ok=True,
                year=2026,
                month=11,
                monthName="November",
                matchedCount=2,
                totalSchedules=2,
                monthRootDir=OUTPUT + r"\November 2026",
            ))
        if api == "timemark/schedule-info":
            return route.fulfill(json=dict(
                ok=True,
                filename="schedule.json",
                path=SOURCE + r"\schedule.json",
                recordCount=2,
                dayCount=2,
                dates=["01-11-2026", "02-11-2026"],
            ))
        if api == "timemark/pegawai":
            if req.method == "POST":
                record_post("pegawai", req)
                return route.fulfill(json=dict(ok=True))
            return route.fulfill(json=dict(
                ok=True,
                presets=PRESETS,
                active_preset_id="preset_a",
                active_preset_name="Reguler",
                daftar_pegawai=PEGAWAI,
            ))
        if api == "timemark/set-active-preset":
            record_post("set-active-preset", req)
            return route.fulfill(json=dict(ok=True))
        if api == "timemark/export-tablo":
            record_post("export-tablo", req)
            return route.fulfill(json=dict(ok=True, filePath=OUTPUT + r"\Tablo November 2026.xlsx"))
        if api == "timemark/export-dinasan":
            record_post("export-dinasan", req)
            return route.fulfill(json=dict(ok=True, filePath=OUTPUT + r"\Dinasan November 2026.xlsx"))
        if api == "timemark/open-file":
            record_post("open-file", req)
            return route.fulfill(json=dict(ok=True))
        if api == "timemark/status":
            return route.fulfill(json=dict(
                running=bool(state["tm_running"]),
                logs=[],
                step_statuses={},
                current_step=0,
                step_name="",
                progress=0,
                sub_current=0,
                sub_total=0,
            ))
        if api == "timemark/start":
            record_post("timemark-start", req)
            return route.fulfill(json=dict(ok=True))
        if api == "timemark/photos":
            return route.fulfill(json=dict(ok=True, assets=[], total=0))
        if api == "p3ste/status":
            return route.fulfill(json=dict(
                running=False,
                current=3,
                total=3,
                downloaded_files=[dict(name=PDF_NAME, path=UNDUHAN + "\\" + PDF_NAME)],
            ))
        return route.fulfill(json=dict(
            ok=True,
            success=True,
            running=False,
            logs=[],
            step_statuses={},
            files=[],
            accounts=[dict(id="t", name="Fixture", nipp="000", password="test")],
            selected_id="t",
            presets=[],
        ))

    page.route("**/*", handler)
    page.goto("https://fixture.invalid/")
    return page


def nav(page, label):
    page.locator(f'nav .nav-item[aria-label="{label}"]').click()


def button(page, label):
    return page.get_by_role("button", name=re.compile(label, re.I)).first


def panel(page, name):
    return page.locator(f'[data-panel="{name}"]')


def stored_groups(page):
    return page.evaluate("JSON.parse(localStorage.getItem('sintelis.timemark.groups') || '{}')")


def test_calendar_panel_schedule_edit_and_links(browser):
    state = {}
    page = new_page(browser, state)
    cal = panel(page, "calendar")
    try:
        nav(page, "Jadwal Pekerjaan")
        expect(cal).to_be_visible()
        expect(cal.get_by_text("Lokasi jadwal", exact=False).first).to_be_visible()
        expect(cal.get_by_text("Berkas: schedule.json", exact=False)).to_be_visible()
        expect(cal.get_by_placeholder("Cari di tabel...")).to_be_visible()
        expect(cal.get_by_role("columnheader", name="Tanggal", exact=True)).to_be_visible()
        expect(cal.get_by_role("columnheader", name="Tim", exact=True)).to_be_visible()
        expect(cal.get_by_role("columnheader", name="Aset", exact=True)).to_be_visible()
        expect(cal.get_by_role("columnheader", name="Mulai", exact=True)).to_be_visible()
        expect(cal.get_by_role("columnheader", name="Selesai", exact=True)).to_be_visible()
        expect(cal.get_by_role("heading", name=re.compile("Jadwal terpilih", re.I))).to_be_visible()
        expect(cal.get_by_role("button", name="Simpan jadwal", exact=True)).to_be_visible()
        expect(cal.get_by_role("button", name="Periksa foto", exact=True)).to_be_visible()
        expect(cal.get_by_role("button", name="Proses Timemark", exact=True)).to_be_visible()
        expect(cal.get_by_role("button", name="Export Data Checklist", exact=True)).to_be_visible()

        rows = cal.locator("tbody tr")
        expect(rows).to_have_count(3)
        expect(rows.nth(0)).to_contain_text("Aset Alpha")
        expect(rows.nth(2)).to_contain_text("Aset Gamma")
        assert page.locator("text=/^FOLDER ·/").count() == 0, "pohon folder lama tidak boleh tampil"

        cal.get_by_role("searchbox", name="Cari di tabel jadwal").fill("Beta")
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("Aset Beta")
        cal.get_by_role("searchbox", name="Cari di tabel jadwal").fill("")
        expect(rows).to_have_count(3)

        button(page, r"^Tim 2 \(\d+\)$").click()
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("Aset Gamma")
        button(page, r"^Semua Tim \(\d+\)$").click()
        expect(rows).to_have_count(3)

        expect(cal.locator("#t13c-sched-date")).to_have_value("2026-11-01")
        expect(cal.locator("#t13c-sched-start")).to_have_value("08:00")
        expect(cal.locator("#t13c-sched-end")).to_have_value("08:45")

        cal.get_by_role("button", name="Jelajahi lokasi", exact=True).click()
        dialog = page.get_by_role("dialog", name="Penjelajah folder internal")
        expect(dialog).to_be_visible()
        dialog.get_by_role("button", name="Selesai", exact=True).click()
        expect(dialog).to_have_count(0)

        cal.locator("#t13c-sched-start").fill("10:00")
        cal.locator("#t13c-sched-end").fill("09:00")
        cal.get_by_role("button", name="Simpan jadwal", exact=True).click()
        expect(cal.get_by_role("status")).to_contain_text("Jam selesai harus lebih besar")
        assert "timemark/export-schedule-json" not in state["calls"]

        cal.locator("#t13c-sched-date").fill("2026-11-03")
        cal.locator("#t13c-sched-tim").select_option("2")
        cal.locator("#t13c-sched-start").fill("08:15")
        cal.locator("#t13c-sched-end").fill("09:15")
        cal.get_by_role("button", name="Simpan jadwal", exact=True).click()
        expect(cal.get_by_role("status")).to_contain_text("Jadwal berhasil disimpan")
        body = state["posts"]["export-schedule-json"][-1]
        saved = body["customJson"]["schedules"][0]
        assert saved["iso_date"] == "2026-11-03", saved
        assert saved["date"] == "03-11-2026", saved
        assert saved["tim"] == 2, saved
        photos = saved["assets"][0]["photos"]
        assert photos["0.jpg"] == "2026-11-03T08:15:00", photos
        assert photos["50.jpg"] == "2026-11-03T08:30:00", photos
        assert photos["100.jpg"] == "2026-11-03T09:15:00", photos
        expect(rows.first).to_contain_text("03-11-2026")

        state.setdefault("dialogs", [])

        def accept_dialog(dlg):
            state["dialogs"].append((dlg.type, dlg.message))
            dlg.accept()

        page.on("dialog", accept_dialog)
        button(page, r"^Buat otomatis$").click()
        for _ in range(80):
            if state["posts"].get("generate-schedule"):
                break
            page.wait_for_timeout(100)
        assert state["posts"].get("generate-schedule"), state["posts"]
        assert state["dialogs"] and state["dialogs"][-1][0] == "confirm", state
        gen = state["posts"]["generate-schedule"][-1]
        assert gen["pdfDir"] == SOURCE and gen["splitMultiAssetRows"] is True, gen
        expect(rows).to_have_count(3)

        with page.expect_request("**/api/timemark/export-schedule-excel"):
            cal.get_by_role("button", name="Ekspor Jadwal Pekerjaan (.xlsx)", exact=True).click()
        expect(cal.get_by_role("status")).to_contain_text("Laporan Jadwal Perawatan Excel berhasil disimpan")

        cal.get_by_role("button", name="Export Data Checklist", exact=True).click()
        expect(panel(page, "sheet")).to_be_visible()
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_sheet_panel_period_validation_preview_and_export(browser):
    state = {}
    page = new_page(browser, state)
    sheet = panel(page, "sheet")
    try:
        nav(page, "Export Data Checklist")
        expect(sheet).to_be_visible()
        expect(sheet.get_by_text("Sumber checklist", exact=True)).to_be_visible()
        expect(sheet.get_by_text("Simpan Excel", exact=True)).to_be_visible()
        expect(sheet.get_by_text("Pratinjau · November 2026", exact=False)).to_be_visible()
        expect(sheet.get_by_text("Sesuai periode jadwal", exact=True)).to_be_visible()
        expect(sheet.get_by_role("group", name="Jenis dokumen Excel")).to_be_visible()
        expect(sheet.locator("#t13c-period-month")).to_have_value("2026-11")
        expect(sheet.locator("#t13c-preset")).to_have_value("preset_a")
        expect(sheet.locator('[aria-label="Pratinjau Tablo Checklist"]')).to_be_visible()
        expect(sheet.locator('[aria-label="Pratinjau Jadwal Dinasan"]')).to_be_visible()
        expect(sheet.get_by_role("button", name=re.compile("Lihat data pegawai", re.I))).to_be_visible()

        sheet.get_by_role("button", name="Tablo Checklist", exact=True).click()
        expect(sheet.get_by_role("button", name="Tablo Checklist", exact=True)).to_have_attribute("aria-pressed", "true")
        expect(sheet.locator('[aria-label="Pratinjau Jadwal Dinasan"]')).to_have_count(0)
        sheet.get_by_role("button", name="Jadwal Dinasan", exact=True).click()
        expect(sheet.locator('[aria-label="Pratinjau Tablo Checklist"]')).to_have_count(0)
        sheet.get_by_role("button", name="Keduanya", exact=True).click()
        expect(sheet.locator('[aria-label="Pratinjau Tablo Checklist"]')).to_be_visible()
        expect(sheet.locator('[aria-label="Pratinjau Jadwal Dinasan"]')).to_be_visible()

        export_btn = sheet.get_by_role("button", name="Buat Tablo & Jadwal Dinasan Excel", exact=True)
        expect(export_btn).to_be_enabled()
        sheet.locator("#t13c-period-month").fill("2026-12")
        expect(sheet.get_by_role("alert").first).to_contain_text("tidak ada di sumber")
        expect(export_btn).to_be_disabled()
        assert "timemark/export-tablo" not in state["calls"]

        sheet.locator("#t13c-period-month").fill("2026-11")
        expect(sheet.get_by_text("Sesuai periode jadwal", exact=True)).to_be_visible()
        expect(export_btn).to_be_enabled()
        expect(sheet.get_by_text("2 berkas Excel", exact=True)).to_be_visible()
        export_btn.click()
        expect(sheet.get_by_role("status")).to_contain_text("Tablo Checklist:")
        expect(sheet.get_by_role("status")).to_contain_text("Jadwal Dinasan:")
        tablo = state["posts"]["export-tablo"][-1]
        dinasan = state["posts"]["export-dinasan"][-1]
        assert tablo["folder"] == SOURCE and tablo["year"] == 2026 and tablo["month"] == 11, tablo
        assert tablo["presetId"] == "preset_a" and tablo["exportDir"] == OUTPUT, tablo
        assert dinasan["withPersonnel"] is True and dinasan["month"] == 11, dinasan
        assert tablo["folder"] == SOURCE and dinasan["folder"] == SOURCE

        with page.expect_request("**/api/timemark/open-file"):
            sheet.get_by_role("button", name="Buka Berkas", exact=True).first.click()
        assert state["posts"]["open-file"][0]["filePath"].endswith("Tablo November 2026.xlsx")

        sheet.get_by_role("button", name="Lihat data pegawai", exact=True).click()
        expect(panel(page, "users")).to_be_visible()
        assert page.locator('nav .nav-item[aria-label="Data Pegawai"]').get_attribute("aria-current") == "page"
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_employee_panel_flat_table_signature_save_and_presets(browser):
    state = {}
    page = new_page(browser, state)
    users = panel(page, "users")
    try:
        nav(page, "Data Pegawai")
        expect(users).to_be_visible()
        expect(users.get_by_role("button", name="+ Tambah pegawai", exact=True)).to_be_visible()
        expect(users.get_by_role("searchbox", name="Cari pegawai")).to_be_visible()
        expect(users.get_by_role("columnheader", name="Nama", exact=True)).to_be_visible()
        expect(users.get_by_role("columnheader", name="Jabatan", exact=True)).to_be_visible()
        expect(users.get_by_role("columnheader", name="Tim", exact=True)).to_be_visible()
        expect(users.get_by_role("columnheader", name="Edit", exact=True)).to_be_visible()
        expect(users.get_by_role("heading", name=re.compile("Detail pegawai", re.I))).to_be_visible()
        rows = users.locator("tbody tr")
        expect(rows).to_have_count(3)
        expect(rows.nth(0)).to_contain_text("Budi")
        expect(rows.nth(1)).to_contain_text("Sari")
        expect(rows.nth(2)).to_contain_text("Dedi")
        assert page.locator("text=/^FOLDER ·/").count() == 0, "pohon folder lama tidak boleh tampil"

        users.get_by_role("button", name="Edit Sari", exact=True).click()
        expect(users.locator("#t13c-emp-nama")).to_have_value("Sari")
        users.locator("#t13c-emp-nama").fill("Sari Ubah")
        users.locator("#t13c-emp-nipp").fill("4567")
        users.locator("#t13c-emp-tim").select_option("Tim 2")
        users.get_by_role("button", name="Pilih tanda tangan", exact=True).click()
        expect(users.locator(".t13c-signature")).to_contain_text(TTD)

        users.get_by_role("searchbox", name="Cari pegawai").fill("Dedi")
        expect(rows).to_have_count(1)
        users.get_by_role("searchbox", name="Cari pegawai").fill("")
        expect(rows).to_have_count(3)

        users.get_by_role("button", name="Simpan data", exact=True).click()
        expect(users.get_by_role("status")).to_contain_text("Profil pegawai berhasil disimpan")
        payload = state["posts"]["pegawai"][-1]
        saved = payload["daftar_pegawai"]["kaur"][0]
        assert saved["nama"] == "Sari Ubah" and saved["nipp"] == "4567", saved
        assert saved["tim"] == "Tim 2" and saved["ttd"] == TTD, saved
        assert payload["active_preset_id"] == "preset_a", payload
        assert payload["presets"][0]["data"]["kaur"][0]["nama"] == "Sari Ubah", payload

        users.get_by_role("button", name="+ Tambah pegawai", exact=True).click()
        expect(rows).to_have_count(4)
        users.get_by_role("button", name="Simpan data", exact=True).click()
        expect(users.get_by_role("status")).to_contain_text("Nama PNC baris 2 wajib diisi")
        assert len(state["posts"]["pegawai"]) == 1, "validasi harus menahan simpan"
        users.get_by_role("button", name="Hapus pegawai", exact=True).click()
        expect(rows).to_have_count(3)

        expect(users.get_by_role("button", name="Jadwal Pekerjaan", exact=True)).to_be_visible()
        expect(users.get_by_role("button", name="Export Data Checklist", exact=True)).to_be_visible()
        users.get_by_role("button", name="Jadwal Pekerjaan", exact=True).click()
        expect(panel(page, "calendar")).to_be_visible()
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def trigger_timemark_handoff(page):
    nav(page, "Unduh Checklist P3-STE")
    process_btn = page.get_by_role("button", name=re.compile(r"^Proses Timemark \(\d+ PDF\)$"))
    if not process_btn.first.is_visible():
        button(page, "^Pilih Folder Penyimpanan$").click()
        expect(page.get_by_text("Folder target dipilih:", exact=False).first).to_be_visible()
        button(page, "^Mulai Download per Tanggal$").click()
    expect(process_btn.first).to_be_visible(timeout=10000)
    process_btn.first.click()
    expect(page.get_by_text("Tinjau sebelum kirim ke Proses Timemark", exact=True)).to_be_visible()
    button(page, "^Konfirmasi kirim ke Proses Timemark$").click()
    modal = page.get_by_test_id("incoming-pdf-review")
    expect(modal).to_be_visible()
    return modal


def test_handoff_cancel_is_zero_mutation_and_confirm_changes_source_only(browser):
    state = {}
    page = new_page(browser, state, tm_running=False)
    try:
        modal = trigger_timemark_handoff(page)
        expect(modal).to_contain_text(UNDUHAN)
        expect(modal).to_contain_text(PDF_NAME)
        expect(modal).to_contain_text("seluruh isi folder")
        expect(modal.locator("#t13c-incoming-folder")).to_have_value(UNDUHAN)
        expect(modal.get_by_role("button", name="Terapkan lokasi", exact=True)).to_be_enabled()

        modal.get_by_role("button", name="Batal", exact=True).click()
        expect(modal).to_have_count(0)
        groups = stored_groups(page)
        assert groups["groups"]["source"] == SOURCE, groups
        assert groups["groups"]["foto"] == FOTO and groups["groups"]["simpan"] == OUTPUT, groups
        assert "timemark/start" not in state["calls"], state["calls"]
        expect(page.get_by_role("dialog", name="Tinjau hasil PDF sebelum diterapkan")).to_have_count(0)

        modal = trigger_timemark_handoff(page)
        modal.get_by_role("button", name="Terapkan lokasi", exact=True).click()
        expect(modal).to_have_count(0)
        page.wait_for_function(
            "(src) => JSON.parse(localStorage.getItem('sintelis.timemark.groups') || '{}').groups?.source === src",
            arg=UNDUHAN,
        )
        groups = stored_groups(page)
        assert groups["groups"]["source"] == UNDUHAN, groups
        assert groups["groups"]["foto"] == FOTO and groups["groups"]["simpan"] == OUTPUT, groups
        assert "timemark/start" not in state["calls"], state["calls"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()


def test_handoff_active_job_blocks_apply_and_cancel_keeps_source(browser):
    state = {}
    page = new_page(browser, state, tm_running=True)
    try:
        modal = trigger_timemark_handoff(page)
        alert = modal.get_by_role("alert")
        expect(alert).to_contain_text("Proses Timemark sedang berjalan")
        apply_btn = modal.get_by_role("button", name="Terapkan lokasi", exact=True)
        expect(apply_btn).to_be_disabled()
        modal.get_by_role("button", name="Batal", exact=True).click()
        expect(modal).to_have_count(0)
        groups = stored_groups(page)
        assert groups["groups"]["source"] == SOURCE, groups
        assert "timemark/start" not in state["calls"], state["calls"]
        assert not state["errors"], state["errors"]
    finally:
        page.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            test_calendar_panel_schedule_edit_and_links(browser)
            print("OK: Jadwal Pekerjaan — tabel, edit, validasi, simpan, buat otomatis, ekspor, tautan")
            test_sheet_panel_period_validation_preview_and_export(browser)
            print("OK: Export Data Checklist — pratinjau, periode, ekspor, berkas, tautan pegawai")
            test_employee_panel_flat_table_signature_save_and_presets(browser)
            print("OK: Data Pegawai — tabel datar, edit, tanda tangan, simpan, validasi, hapus")
            test_handoff_cancel_is_zero_mutation_and_confirm_changes_source_only(browser)
            print("OK: handoff PDF — tinjauan, batal nol mutasi, konfirmasi hanya sumber")
            test_handoff_active_job_blocks_apply_and_cancel_keeps_source(browser)
            print("OK: handoff PDF — proses aktif memblokir penerapan lokasi")
        finally:
            browser.close()
    print("Lulus: uji perilaku Task 13c.")
