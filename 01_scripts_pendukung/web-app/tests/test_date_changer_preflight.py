"""Run with `py -3 01_scripts_pendukung/web-app/tests/test_date_changer_preflight.py`.

Fixture sintetis: tidak menyentuh data lapangan, tidak menjalankan aplikasi.
"""

import atexit
import http.server
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen

try:
    import pymupdf as fitz
except ImportError:
    import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_desktop_webview as desktop
from timemark_engine import date_changer_engine as engine

atexit.unregister(desktop._cleanup_on_exit)


def make_pdf(path, marker, p1_date="2026-12-01"):
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), p1_date, fontsize=10)
    page.insert_text((72, 140), marker, fontsize=10)
    doc.save(str(path))
    doc.close()


def pdf_text(path):
    doc = fitz.open(str(path))
    text = "".join(page.get_text() for page in doc)
    doc.close()
    return text


def check_preflight():
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)

        def item(name, date="2026-12-02"):
            path = folder / name
            path.write_bytes(b"%PDF-1.4 fixture")
            return {"path": str(path), "new_date": date}

        # Semua aman.
        safe = item("01-12-2026_AMAN.pdf")
        result = engine.preflight_date_changes([safe])
        assert result[0]["ok"] and result[0]["target_name"] == "02-12-2026_AMAN.pdf", result

        # Nama tujuan sudah dipakai berkas di luar batch.
        occupied = item("01-12-2026_PAKAI.pdf")
        (folder / "02-12-2026_PAKAI.pdf").write_bytes(b"pemilik lama")
        result = engine.preflight_date_changes([occupied])
        assert not result[0]["ok"] and "sudah dipakai" in result[0]["reason"], result

        # Dua input menuju satu nama -> keduanya dilewati, dihitung per berkas.
        first = item("01-12-2026_JPL.pdf", "2026-12-04")
        second = item("05-12-2026_JPL.pdf", "2026-12-04")
        result = engine.preflight_date_changes([first, second])
        assert all(not e["ok"] for e in result), result
        assert all(e["conflicts_with"] for e in result), result
        assert sum(1 for e in result if not e["ok"]) == 2, result

        # Tujuan adalah sumber lain dalam batch (A->B, B->C): kedua sumber utuh.
        a = item("01-12-2026_BOGOR.pdf", "2026-12-02")
        b = item("02-12-2026_BOGOR.pdf", "2026-12-03")
        result = engine.preflight_date_changes([a, b])
        assert all(not e["ok"] for e in result), result
        assert "dalam daftar" in result[0]["reason"] and "tujuan dari berkas lain" in result[1]["reason"], result

        # Sumber hilang dan tanggal tidak valid.
        missing = {"path": str(folder / "tidak-ada.pdf"), "new_date": "2026-12-02"}
        invalid = item("01-12-2026_INVALID.pdf", "bukan-tanggal")
        result = engine.preflight_date_changes([missing, invalid])
        assert all(not e["ok"] for e in result), result

        # Sumber ganda dengan tanggal kosong/tidak valid tetap memblokir pasangan
        # valid dan rantai terkait; alasan tanggal tidak valid dipertahankan dan
        # entri independen tidak ikut terblokir. Uji kedua urutan.
        chain_a = item("01-12-2026_GANDA.pdf")["path"]
        chain_b = item("02-12-2026_GANDA.pdf")["path"]
        free = item("10-12-2026_BEBAS.pdf")["path"]
        for bad_date in ("", "bukan-tanggal"):
            entries = [
                {"path": chain_a, "new_date": bad_date},
                {"path": chain_a, "new_date": "2026-12-02"},
                {"path": chain_b, "new_date": "2026-12-03"},
                {"path": free, "new_date": "2026-12-11"},
            ]
            for order in (entries, list(reversed(entries))):
                result = engine.preflight_date_changes(order)
                assert sum(1 for e in result if e["ok"]) == 1, (bad_date, order, result)
                free_entry = next(e for e in result if e["new_date"] == "2026-12-11")
                assert free_entry["ok"], result
                bad_entries = [e for e in result if e["new_date"] == bad_date]
                assert len(bad_entries) == 1 and "Tanggal baru tidak valid" in bad_entries[0]["reason"], bad_entries
                assert any("sumber yang sama" in e["reason"] for e in result if not e["ok"]), result
                assert any(e["conflicts_with"] for e in result if not e["ok"]), result


def check_apply_engine():
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)

        # Rename aman, isi penanda tetap utuh, sumber lama hilang.
        source = folder / "01-12-2026_UJI.pdf"
        make_pdf(source, "MARKER_A")
        result = engine.apply_date_change(str(source), "2026-12-02", create_backup=False)
        target = folder / "02-12-2026_UJI.pdf"
        assert result["ok"] and target.is_file() and not source.exists(), result
        assert "MARKER_A" in pdf_text(target), pdf_text(target)

        # Nama tetap: edit in-place, none of the file identities change.
        same = folder / "02-12-2026_SAME.pdf"
        make_pdf(same, "MARKER_SAME")
        result = engine.apply_date_change(str(same), "2026-12-02", create_backup=False)
        assert result["ok"] and same.is_file(), result
        assert "MARKER_SAME" in pdf_text(same), pdf_text(same)

        # Tujuan sudah ada -> dilewati, kedua berkas utuh.
        src = folder / "01-12-2026_CLASH.pdf"
        make_pdf(src, "MARKER_SRC")
        other = folder / "02-12-2026_CLASH.pdf"
        make_pdf(other, "MARKER_OTHER")
        original_other = other.read_bytes()
        result = engine.apply_date_change(str(src), "2026-12-02", create_backup=False)
        assert not result["ok"] and result["conflict"], result
        assert src.is_file() and other.read_bytes() == original_other, result
        assert "MARKER_SRC" in pdf_text(src), pdf_text(src)

        # Cadangan gagal -> edit dihentikan, sumber tidak berubah.
        backup_src = folder / "01-12-2026_BACKUP.pdf"
        make_pdf(backup_src, "MARKER_BACKUP")
        before = backup_src.read_bytes()
        real_open = os.open

        def fail_backup_open(path, *args, **kwargs):
            if ".bak" in str(path):
                raise OSError("disk penuh")
            return real_open(path, *args, **kwargs)

        with patch.object(engine.os, "open", side_effect=fail_backup_open):
            result = engine.apply_date_change(str(backup_src), "2026-12-02", create_backup=True)
        assert not result["ok"] and "cadangan" in (result["error"] or ""), result
        assert backup_src.read_bytes() == before and not (folder / "02-12-2026_BACKUP.pdf").exists(), result

        # Race pada batas operasi final diuji terpisah di check_atomic_boundary().


def check_http_endpoints():
    with tempfile.TemporaryDirectory() as temporary, \
            __import__("http.server", fromlist=["ThreadingHTTPServer"]).ThreadingHTTPServer(
                ("127.0.0.1", 0), desktop.ApiHandler
            ) as server, patch.object(desktop, "_log"):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/api/date-changer/"

        def request(endpoint, payload):
            with urlopen(Request(base + endpoint, data=json.dumps(payload).encode("utf-8")), timeout=20) as response:
                return json.load(response)

        source = Path(temporary) / "01-12-2026_HTTP.pdf"
        make_pdf(source, "MARKER_HTTP")
        occupied = Path(temporary) / "01-12-2026_HTTP2.pdf"
        make_pdf(occupied, "MARKER_HTTP2")
        (Path(temporary) / "02-12-2026_HTTP2.pdf").write_bytes(b"pemilik")

        payload = {
            "items": [
                {"path": str(source), "new_date": "2026-12-02"},
                {"path": str(occupied), "new_date": "2026-12-02"},
            ],
            "create_backup": False
        }
        try:
            checked = request("check", payload)
            assert checked["ok"] and checked["ready_count"] == 1 and checked["skipped_count"] == 1, checked

            applied = request("apply", payload)
            assert applied["ok"] and applied["success_count"] == 1 and applied["skipped_count"] == 1, applied
            assert (Path(temporary) / "02-12-2026_HTTP.pdf").is_file(), applied
            assert not source.exists(), applied
            assert occupied.is_file() and (Path(temporary) / "02-12-2026_HTTP2.pdf").read_bytes() == b"pemilik", applied

            # Tidak ada perubahan kedua saat pemeriksaan ulang setelah sukses.
            again = request("check", {
                "items": [{"path": str(Path(temporary) / "02-12-2026_HTTP.pdf"), "new_date": "2026-12-02"}]
            })
            assert again["ready_count"] == 1, again
        finally:
            server.shutdown()


def check_atomic_boundary():
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        source = folder / "01-12-2026_ATOM.pdf"
        target = folder / "02-12-2026_ATOM.pdf"
        make_pdf(source, "MARKER_A")

        real_rename = os.rename
        real_link = os.link
        injected = {"done": False}

        def inject_b(src, dst, *args, **kwargs):
            if not injected["done"] and os.path.normcase(str(dst)) == os.path.normcase(str(target)):
                make_pdf(target, "MARKER_B")
                injected["done"] = True
            if os.name == "nt":
                return real_rename(src, dst, *args, **kwargs)
            return real_link(src, dst, *args, **kwargs)

        with patch.object(engine.os, "rename", side_effect=inject_b), \
                patch.object(engine.os, "link", side_effect=inject_b), \
                patch.object(engine.os, "replace", side_effect=real_rename):
            result = engine.apply_date_change(str(source), "2026-12-02", create_backup=False)

        assert injected["done"], "injeksi B pada batas final tidak terjadi"
        assert not result["ok"] and result["conflict"], result
        assert source.is_file() and target.is_file(), "A dan B wajib tetap ada"
        assert "MARKER_A" in pdf_text(source) and "MARKER_B" in pdf_text(target), "isi A/B berubah"
        assert not list(folder.glob("_temp_dt_*")), "temp file tertinggal"

        # Cadangan lama tidak boleh ditimpa; cadangan baru memakai nama unik.
        old_bak = folder / "01-12-2026_BAK.pdf.bak"
        old_bak.write_bytes(b"OLD_BACKUP")
        bak_source = folder / "01-12-2026_BAK.pdf"
        make_pdf(bak_source, "MARKER_BAK")
        result = engine.apply_date_change(str(bak_source), "2026-12-02", create_backup=True)
        assert result["ok"] and result["backup_path"] != str(old_bak), result
        assert old_bak.read_bytes() == b"OLD_BACKUP", "cadangan lama tertimpa"
        assert Path(result["backup_path"]).is_file(), "cadangan baru tidak dibuat"

        # Kegagalan menghapus sumber dilaporkan, tidak diklaim terhapus.
        rm_source = folder / "01-12-2026_RMFAIL.pdf"
        make_pdf(rm_source, "MARKER_RMFAIL")
        real_remove = os.remove

        def fail_source_remove(path):
            if os.path.normcase(str(path)) == os.path.normcase(str(rm_source)):
                raise OSError("source locked")
            return real_remove(path)

        with patch.object(engine.os, "remove", side_effect=fail_source_remove):
            result = engine.apply_date_change(str(rm_source), "2026-12-02", create_backup=False)
        assert result["ok"] and result["source_removed"] is False and result["warning"], result
        assert rm_source.is_file() and (folder / "02-12-2026_RMFAIL.pdf").is_file(), result


def check_chain_three_sources_and_write_errors():
    import itertools

    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        a = folder / "01-12-2026_RANTAI.pdf"
        b = folder / "02-12-2026_RANTAI.pdf"
        c = folder / "03-12-2026_RANTAI.pdf"
        d = folder / "05-12-2026_RANTAI.pdf"
        free = folder / "10-12-2026_BEBAS.pdf"
        for path in (a, b, c, d):
            path.write_bytes(b"%PDF-1.4 fixture")
        make_pdf(free, "MARKER_FREE")

        chain = [
            {"path": str(a), "new_date": "2026-12-02"},  # A -> B
            {"path": str(b), "new_date": "2026-12-03"},  # B -> C
            {"path": str(c), "new_date": "2026-12-04"},  # C -> D
        ]
        independent = {"path": str(free), "new_date": "2026-12-11"}
        for perm in itertools.permutations(chain):
            entries = engine.preflight_date_changes(list(perm) + [independent])
            assert all(not e["ok"] for e in entries[:3]), (perm, entries)
            assert entries[3]["ok"], (perm, entries)
            assert all(e["conflicts_with"] for e in entries[:3]), (perm, entries)

        # Satu entri bebas di luar rantai tetap dapat diterapkan lewat endpoint apply.
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), desktop.ApiHandler) as server, \
                patch.object(desktop, "_log"):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}/api/date-changer/"
            payload = {"items": chain + [independent], "create_backup": False}
            try:
                with urlopen(Request(base + "check", data=json.dumps(payload).encode("utf-8")), timeout=20) as response:
                    checked = json.load(response)
                assert checked["ready_count"] == 1 and checked["skipped_count"] == 3, checked
                with urlopen(Request(base + "apply", data=json.dumps(payload).encode("utf-8")), timeout=20) as response:
                    applied = json.load(response)
                assert applied["success_count"] == 1 and applied["skipped_count"] == 3, applied
                assert all(p.is_file() for p in (a, b, c, d)), applied
                assert not (folder / "04-12-2026_RANTAI.pdf").exists(), applied
                assert (folder / "11-12-2026_BEBAS.pdf").is_file() and not free.exists(), applied
            finally:
                server.shutdown()

        # Kegagalan tulis/izin dibedakan dari bentrok, dan temp yang tak terbentuk bukan sukses.
        write_src = folder / "01-12-2026_TULIS.pdf"
        make_pdf(write_src, "MARKER_TULIS")
        real_save = engine.fitz.Document.save

        def fail_save(self, *args, **kwargs):
            raise PermissionError("akses ditolak")

        with patch.object(engine.fitz.Document, "save", autospec=True, side_effect=fail_save):
            result = engine.apply_date_change(str(write_src), "2026-12-02")
        assert not result["ok"] and not result["conflict"] and result["error"], result
        assert "gagal" in (result["reason"] or "").lower(), result
        assert write_src.is_file() and not (folder / "02-12-2026_TULIS.pdf").exists(), result
        assert "MARKER_TULIS" in pdf_text(write_src)

        real_isfile = os.path.isfile

        def only_temp_missing(path):
            return False if "_temp_dt_" in str(path) else real_isfile(path)

        with patch.object(engine.fitz.Document, "save", autospec=True, return_value=None), \
                patch.object(engine.os.path, "isfile", side_effect=only_temp_missing):
            result = engine.apply_date_change(str(write_src), "2026-12-02")
        assert not result["ok"] and not result["conflict"] and "sementara" in (result["error"] or ""), result
        assert write_src.is_file(), result


def check_chain_and_duplicate():
    with tempfile.TemporaryDirectory() as temporary, \
            http.server.ThreadingHTTPServer(("127.0.0.1", 0), desktop.ApiHandler) as server, \
            patch.object(desktop, "_log"):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/api/date-changer/"
        folder = Path(temporary)
        a = folder / "01-12-2026_CHAIN.pdf"
        b = folder / "02-12-2026_CHAIN.pdf"
        c = folder / "03-12-2026_CHAIN.pdf"
        d = folder / "05-12-2026_CHAIN.pdf"
        for path, marker in ((a, "A"), (b, "B"), (c, "C"), (d, "D")):
            make_pdf(path, f"MARKER_{marker}")

        payload = {
            "items": [
                {"path": str(a), "new_date": "2026-12-02"},  # A -> B
                {"path": str(b), "new_date": "2026-12-03"},  # B -> C
                {"path": str(a), "new_date": "2026-12-02"},  # sumber ganda
                {"path": str(d), "new_date": "2026-12-04"},  # aman
            ],
            "create_backup": False
        }
        try:
            with urlopen(Request(base + "check", data=json.dumps(payload).encode("utf-8")), timeout=20) as response:
                checked = json.load(response)
            assert checked["ready_count"] == 1 and checked["skipped_count"] == 3, checked
            assert "sumber yang sama" in checked["items"][2]["reason"], checked

            with urlopen(Request(base + "apply", data=json.dumps(payload).encode("utf-8")), timeout=20) as response:
                applied = json.load(response)
            assert applied["success_count"] == 1 and applied["skipped_count"] == 3, applied
            assert all(x.is_file() for x in (a, b, c, folder / "04-12-2026_CHAIN.pdf")), applied
            assert not d.exists(), applied
            assert "MARKER_A" in pdf_text(a) and "MARKER_B" in pdf_text(b) and "MARKER_C" in pdf_text(c), applied
            assert "MARKER_D" in pdf_text(folder / "04-12-2026_CHAIN.pdf"), applied
        finally:
            server.shutdown()


if __name__ == "__main__":
    check_preflight()
    check_apply_engine()
    check_http_endpoints()
    check_atomic_boundary()
    check_chain_and_duplicate()
    check_chain_three_sources_and_write_errors()
    print("Lulus: preflight, rename aman, nama tetap, proteksi tujuan, cadangan gagal/lama, race batas final, sumber ganda, rantai A->B/B->C, rantai 3 sumber semua permutasi, error tulis vs bentrok, endpoint check/apply.")
