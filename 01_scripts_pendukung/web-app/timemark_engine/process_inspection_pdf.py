"""process_inspection_pdf.py — Pipeline Pemeriksaan per PDF (satu alur).

Ekstrak foto halaman FOTO DOKUMENTASI, edit tanggal dari nama PDF tanpa jam,
lalu ganti gambar pada posisi asli tanpa membangun ulang halaman.

Aturan tujuan Step 5:
- --output-dir dipilih user  -> simpan dengan path relatif sumber.
- tanpa --output-dir         -> salin di samping PDF sumber: <nama>_merged.pdf.
- --overwrite-original       -> ganti PDF sumber secara atomik setelah validasi.

ponytail: penggantian memakai page.replace_image (global per xref); PDF dengan
xref dipakai di lebih dari satu slot/posisi dilewati (fail closed).
"""
import argparse
import http.client
import json
import os
import sys
import uuid
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

_ENGINE_DIR = Path(__file__).resolve().parent
for _path in (_ENGINE_DIR.parent, _ENGINE_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

try:
    from timemark_engine import file_guard
except ImportError:  # CLI langsung tanpa paket timemark_engine
    import file_guard

import fitz  # PyMuPDF
from PIL import Image

from extract_pdf_dates import parse_date_from_filename
from edit_timemark_ide1 import format_timemark, process_image

EXCLUDE_DIRS = {
    "backups", "backup", "_temp_merged", "05_pdf_merged",
    "03_export_foto", "03_photos_export",
    "04_photos_edited", "04_foto_edited",
    ".git", "node_modules",
}
DETECTORS = ("paddle_ocr", "lama_ai", "google_vision", "timpa_tanggal")

_PREFIX_RE = None
_SUFFIX_RE = None
_DATE_TOKEN_RE = None


def _date_regexes():
    global _PREFIX_RE, _SUFFIX_RE, _DATE_TOKEN_RE
    import re
    if _PREFIX_RE is None:
        _PREFIX_RE = re.compile(r"^(\d{2}-\d{2}-\d{4})(?:_|$)")
        _SUFFIX_RE = re.compile(r"(?:^|\s)(\d{2}-\d{2}-\d{4})$")
        _DATE_TOKEN_RE = re.compile(r"\b\d{2}-\d{2}-\d{4}\b")
    return _PREFIX_RE, _SUFFIX_RE, _DATE_TOKEN_RE


def parse_filename_date(filename: str):
    """Return (date, error_reason). Tanggal hanya dari prefix/suffix nama PDF."""
    prefix_re, suffix_re, token_re = _date_regexes()
    stem = Path(filename).stem
    if stem.lower().endswith(".pdf"):
        stem = stem[:-4]

    prefix = prefix_re.match(stem)
    suffix = suffix_re.search(stem)
    chosen = []
    if prefix:
        chosen.append(prefix.group(1))
    if suffix:
        chosen.append(suffix.group(1))
    if not chosen:
        return None, "tanggal nama PDF tidak ditemukan"

    unique = set(chosen)
    if len(unique) > 1:
        return None, f"tanggal nama PDF bentrok: {sorted(unique)}"
    ds = next(iter(unique))

    extra = [t for t in token_re.findall(stem) if t != ds]
    if extra:
        return None, f"tanggal nama PDF bentrok: {sorted(set(extra + [ds]))}"

    dt = parse_date_from_filename(ds)
    if dt is None:
        return None, f"tanggal nama PDF tidak valid: {ds}"
    return dt, ""


def _page_text(page) -> str:
    try:
        return page.get_text() or ""
    except Exception:
        return ""


def detect_activity(doc, pdf_path: Path):
    """Return (kind, reason). kind: 'pemeriksaan' | None."""
    name = pdf_path.name.upper()
    has_pem = "PEMERIKSAAN" in name
    has_per = "PERAWATAN" in name
    if has_pem and not has_per:
        return "pemeriksaan", ""
    if has_per and not has_pem:
        return None, "dokumen Perawatan dilewati"
    if has_pem and has_per:
        return None, "jenis dokumen ambigu pada nama berkas (PEMERIKSAAN + PERAWATAN)"

    # Fallback judul halaman pertama untuk berkas tanpa penanda jenis di nama.
    try:
        first = _page_text(doc[0]) if len(doc) > 0 else ""
    except Exception:
        first = ""
    lines = [ln.strip().upper() for ln in first.splitlines() if ln.strip()][:8]
    head = " ".join(lines)
    pem = "PEMERIKSAAN" in head
    per = "PERAWATAN" in head
    if pem and not per:
        return "pemeriksaan", ""
    if per and not pem:
        return None, "dokumen Perawatan dilewati"
    return None, "jenis dokumen tidak teridentifikasi (bukan Pemeriksaan)"


def _heading_rect(page):
    """Bounding box teks FOTO DOKUMENTASI pada halaman, atau None."""
    try:
        blocks = page.get_text("dict").get("blocks", [])
    except Exception:
        return None
    rects = []
    for block in blocks:
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                if "FOTO DOKUMENTASI" in (span.get("text") or "").upper():
                    bbox = span.get("bbox")
                    if bbox:
                        rects.append(fitz.Rect(bbox))
    if not rects:
        return None
    out = fitz.Rect(rects[0])
    for r in rects[1:]:
        out |= r
    return out


def find_photo_slots(doc):
    """Kumpulkan slot foto halaman FOTO DOKUMENTASI berdasarkan posisi.

    Return (slots, error_reason). Slot = dict(page, xref, bbox, smask).
    """
    doc_pages = []
    for pno in range(len(doc)):
        page = doc[pno]
        txt = _page_text(page).upper()
        if "FOTO DOKUMENTASI" in txt:
            heading = _heading_rect(page)
            if heading is None:
                return None, f"heading FOTO DOKUMENTASI tidak terbaca di halaman {pno + 1}"
            doc_pages.append((pno, page, heading))
    if not doc_pages:
        return None, "halaman FOTO DOKUMENTASI tidak ditemukan"

    # Kumpulkan indeks gambar semua halaman SEKALI; dipakai untuk slot dan
    # hitungan pemakaian xref lintas halaman.
    all_infos = {}
    rendered_counts = {}
    for pno in range(len(doc)):
        try:
            infos = doc[pno].get_image_info(xrefs=True)
        except Exception as e:
            return None, f"gagal memindai gambar halaman {pno + 1}: {e}"
        all_infos[pno] = infos
        for info in infos:
            xref = int(info.get("xref") or 0)
            if xref > 0:
                rendered_counts[xref] = rendered_counts.get(xref, 0) + 1

    slots = []
    for pno, page, heading in doc_pages:
        infos = all_infos.get(pno) or []
        page_slots = []
        for info in infos:
            bbox_raw = info.get("bbox")
            if not bbox_raw:
                continue
            bbox = fitz.Rect(bbox_raw)
            # Logo/kop di atas heading (atau yang tidak di bawah heading) tidak disentuh.
            if bbox.y0 < heading.y1 - 0.5:
                continue
            xref = int(info.get("xref") or 0)
            if xref <= 0:
                return None, f"gambar inline tanpa xref di halaman {pno + 1} (slot ambigu)"
            page_slots.append({
                "page": pno,
                "xref": xref,
                "bbox": tuple(round(float(v), 2) for v in bbox),
            })
        if not page_slots:
            return None, f"tidak ada foto di bawah FOTO DOKUMENTASI pada halaman {pno + 1}"
        # urutkan stabil: atas->bawah, kiri->kanan
        page_slots.sort(key=lambda s: (s["bbox"][1], s["bbox"][0], s["xref"]))
        slots.extend(page_slots)

    if not slots:
        return None, "tidak ada foto dokumentasi"

    seen = set()
    for slot in slots:
        xref = slot["xref"]
        try:
            meta = doc.extract_image(xref) or {}
        except Exception as e:
            return None, f"gagal membaca gambar xref {xref}: {e}"
        smask = int(meta.get("smask") or 0)
        if smask:
            return None, f"gambar xref {xref} memakai mask/alpha (tidak didukung)"
        if xref in seen:
            return None, f"referensi gambar xref {xref} dipakai di beberapa slot (ambigu)"
        seen.add(xref)
        if rendered_counts.get(xref, 0) != 1:
            return None, (
                f"referensi gambar xref {xref} dipakai di luar slot target "
                f"({rendered_counts.get(xref, 0)} pemakaian; gagal aman)"
            )
        slot["ext"] = (meta.get("ext") or "jpg").lower()
        # Simpan byte hasil ekstraksi yang sama; jangan ekstrak ulang saat menulis foto kerja.
        slot["image"] = meta.get("image")
    return slots, ""


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except Exception:
        return False


def _is_strict_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return path.resolve() != root.resolve()
    except Exception:
        return False


def _is_generated_side_copy(p: Path) -> bool:
    stem = p.stem
    if not stem.lower().endswith("_merged"):
        return False
    base = stem[:-len("_merged")]
    if not base:
        return False
    return p.with_name(base + p.suffix).is_file()


def list_source_pdfs(source_root: Path, work_dir: Path, out_dir: Path, overwrite: bool):
    found = []
    work_nested = _is_strict_within(work_dir, source_root)
    out_nested = out_dir is not None and not overwrite and _is_strict_within(out_dir, source_root)
    for p in sorted(source_root.rglob("*.pdf")):
        if not p.is_file():
            continue
        rel = p.relative_to(source_root)
        if any(part.lower() in EXCLUDE_DIRS for part in rel.parts[:-1]):
            continue
        if work_nested and _is_within(p, work_dir):
            continue
        if out_nested and _is_within(p, out_dir):
            continue
        if _is_generated_side_copy(p):
            continue
        if p.name.startswith(".") and p.name.endswith(".tmp.pdf"):
            continue
        found.append(p)
    return found


def destination_for(src: Path, source_root: Path, out_dir, overwrite: bool) -> Path:
    if overwrite:
        return src
    rel = src.relative_to(source_root)
    if out_dir is None:
        return src.with_name(src.stem + "_merged.pdf")
    dest = out_dir / rel
    try:
        same = dest.resolve() == src.resolve()
    except Exception:
        same = False
    if same:
        dest = dest.with_name(dest.stem + "_merged.pdf")
    return dest


def _read_meta_entry(meta_path: Path, name: str):
    try:
        if meta_path.is_file():
            with open(meta_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data.get(name) or {}
    except Exception:
        pass
    return {}


def _resident_port() -> int:
    """Port Resident dari env; 0 = nonaktif, tanpa env = default CLI 58253."""
    raw = os.environ.get("SINTELIS_RESIDENT_PORT")
    if raw is None or raw == "":
        return 58253
    try:
        value = int(raw)
    except ValueError:
        return 0
    return value if 0 <= value < 65536 else 0


def _resident_ready(port: int) -> bool:
    """Health check loopback: hanya pakai Resident yang benar-benar siap."""
    if port <= 0:
        return False
    conn = None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2.0)
        conn.request("GET", "/health")
        resp = conn.getresponse()
        raw = resp.read()
        if resp.status != 200 or not raw:
            return False
        data = json.loads(raw.decode("utf-8"))
        return bool(data.get("usable") and data.get("ready") and data.get("status") == "ready")
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _resident_edit(src_photo: Path, edited: Path, timemark_text: str, detector: str, port: int):
    """Proses satu foto via Resident loopback. Return (ok, err_or_stage)."""
    if port <= 0 or detector not in ("paddle_ocr", "lama_ai") or not _resident_ready(port):
        return False, ""
    payload = {
        "image_path": str(src_photo),
        "output_path": str(edited),
        "timemark_text": timemark_text,
        "detector": detector,
        "bake_stamp": True,
        "archive": True,
    }
    conn = None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=180.0)
        conn.request(
            "POST",
            "/process_archive_image",
            body=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        raw = resp.read()
        data = json.loads(raw.decode("utf-8")) if raw else {}
        if resp.status != 200 or not data.get("ok"):
            return False, str(data.get("error") or f"HTTP {resp.status}")
        if not edited.is_file():
            return False, f"hasil edit tidak terbentuk: {edited.name}"
        return True, str(data.get("stage") or "")
    except Exception as e:
        return False, str(e)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _validate_edit_result(edited: Path, stage) -> tuple[bool, str]:
    try:
        with Image.open(edited) as im:
            im.verify()
    except Exception as e:
        return False, f"hasil edit tidak bisa dibaca: {edited.name}: {e}"
    if str(stage).startswith("stage_fallback") or stage == "stage_paddle_not_found":
        return False, f"foto butuh koreksi (deteksi gagal: {stage})"
    meta = _read_meta_entry(edited.parent / "meta.json", edited.name)
    if meta.get("ocrFailed") or meta.get("needCorrection"):
        return False, f"foto butuh koreksi (meta: {stage})"
    return True, ""


def _edit_photo(src_photo: Path, edited: Path, timemark_text: str, detector: str):
    """Edit satu foto lokal. Return (ok, reason)."""
    try:
        stage = process_image(
            src_photo,
            edited,
            timemark_text,
            detector=detector,
            bake_stamp=True,
            archive=True,
        )
    except Exception as e:
        return False, f"gagal edit foto {src_photo.name}: {e}"
    if not edited.is_file():
        return False, f"hasil edit tidak terbentuk: {edited.name}"
    return _validate_edit_result(edited, stage)


def _publish_pdf(src: Path, dest: Path, replacements, overwrite: bool = False, source_claimed: bool = False):
    """Tulis PDF baru ke temp di folder tujuan, validasi, lalu publikasi atomik.

    Tanpa ``overwrite`` tujuan yang muncul di batas final tidak boleh tertimpa;
    dengan ``--overwrite-original`` penggantian PDF sumber memang diizinkan.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / f".{dest.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp.pdf"
    try:
        with fitz.open(str(src)) as doc:
            if doc.needs_pass:
                return False, "PDF terenkripsi"
            orig_pages = len(doc)
            orig_boxes = {}
            for slot in replacements:
                pno = slot["page"]
                if pno not in orig_boxes:
                    orig_boxes[pno] = sorted(
                        tuple(round(float(v), 2) for v in info.get("bbox", ()))
                        for info in doc[pno].get_image_info(xrefs=True)
                        if info.get("bbox")
                    )
                doc[pno].replace_image(slot["xref"], filename=str(slot["edited"]))
            doc.save(str(tmp))
        # Validasi hasil dapat dibuka dan geometri halaman tetap.
        with fitz.open(str(tmp)) as out:
            if out.needs_pass:
                return False, "hasil PDF terenkripsi"
            if len(out) != orig_pages:
                return False, f"jumlah halaman berubah ({len(out)} != {orig_pages})"
            for pno, boxes in orig_boxes.items():
                new_boxes = sorted(
                    tuple(round(float(v), 2) for v in info.get("bbox", ()))
                    for info in out[pno].get_image_info(xrefs=True)
                    if info.get("bbox")
                )
                if new_boxes != boxes:
                    return False, f"posisi gambar halaman {pno + 1} berubah"
        # Lindungi tujuan lintas proses: pekerjaan lain yang memegang path ini
        # dilewati dengan alasan jelas, dan tujuan yang muncul tidak ditimpa.
        # Klaim sumber sudah dipegang process_one_pdf; untuk timpa sumber
        # eksplisit (dest == src) hindari pengambilan klaim ganda.
        with ExitStack() as stack:
            reuse_src_claim = (
                source_claimed
                and file_guard.path_key(str(dest)) == file_guard.path_key(str(src))
            )
            if not reuse_src_claim and not stack.enter_context(file_guard.claim(dest)):
                return False, f"berkas sedang dipakai pekerjaan lain: {dest.name}"
            if overwrite:
                os.replace(tmp, dest)
            else:
                if dest.exists():
                    return False, f"tujuan muncul saat proses berjalan: {dest.name}"
                file_guard.publish_no_clobber(str(tmp), str(dest))
        return True, ""
    except Exception as e:
        return False, f"gagal menulis PDF {dest.name}: {e}"
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass


def process_one_pdf(src: Path, source_root: Path, dest: Path, work_root: Path, detector: str, overwrite: bool = False):
    """Return (status, reason). status: 'ok' | 'skip' | 'fail'."""
    try:
        with file_guard.claim(src) as source_claimed:
            if not source_claimed:
                return "skip", f"berkas sedang dipakai pekerjaan lain: {src.name}"
            with fitz.open(str(src)) as doc:
                if doc.needs_pass:
                    return "skip", "PDF terenkripsi"
                kind, reason = detect_activity(doc, src)
                if kind != "pemeriksaan":
                    return "skip", reason

                date_obj, date_err = parse_filename_date(src.name)
                if date_obj is None:
                    return "skip", date_err

                slots, slot_err = find_photo_slots(doc)
                if slots is None:
                    return "skip", slot_err

                rel = src.relative_to(source_root)
                # Isolasi file kerja per run agar run berikutnya/timeout/batal tidak
                # berbagi path keluaran yang sama dengan Resident atau proses lokal.
                doc_work_dir = work_root / rel.parent / rel.stem / f"run_{os.getpid()}_{uuid.uuid4().hex}"
                doc_work_dir.mkdir(parents=True, exist_ok=True)
                timemark_text = format_timemark(
                    datetime(date_obj.year, date_obj.month, date_obj.day),
                    include_time=False,
                )
                resident_port = _resident_port()

                # Ekstrak + edit semua foto dulu; jangan sentuh PDF sebelum semua sukses.
                for idx, slot in enumerate(slots, start=1):
                    ext = slot["ext"] if slot["ext"] in ("jpg", "jpeg", "png") else "jpg"
                    if ext == "jpeg":
                        ext = "jpg"
                    photo_src = doc_work_dir / f"p{slot['page'] + 1}_{idx:02d}_x{slot['xref']}.{ext}"
                    try:
                        raw = slot.get("image")
                        if not raw:
                            return "fail", f"gambar xref {slot['xref']} kosong"
                        photo_src.write_bytes(raw)
                    except Exception as e:
                        return "fail", f"gagal ekstrak gambar xref {slot['xref']}: {e}"

                    edited = doc_work_dir / f"p{slot['page'] + 1}_{idx:02d}_x{slot['xref']}_edited.jpg"
                    resident_out = doc_work_dir / f"p{slot['page'] + 1}_{idx:02d}_x{slot['xref']}_edited_resident.jpg"
                    ok, res_info = _resident_edit(photo_src, resident_out, timemark_text, detector, resident_port)
                    if ok:
                        ok, err = _validate_edit_result(resident_out, res_info)
                        edited = resident_out
                    else:
                        edited = doc_work_dir / f"p{slot['page'] + 1}_{idx:02d}_x{slot['xref']}_edited_local.jpg"
                        ok, err = _edit_photo(photo_src, edited, timemark_text, detector)
                    if not ok:
                        return "fail", f"{rel}: {err}"
                    slot["edited"] = edited

            ok, err = _publish_pdf(
                src, dest, slots, overwrite=overwrite, source_claimed=source_claimed
            )
            if not ok:
                return "fail", f"{rel}: {err}"
            return "ok", str(dest)
    except Exception as e:
        return "fail", f"{src.name}: {e}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Pipeline Pemeriksaan PDF (foto dokumentasi).")
    parser.add_argument("--input", "--source-dir", dest="input", required=True, help="Folder sumber PDF.")
    parser.add_argument("--output-dir", default="", help="Folder simpan pilihan user (kosong = samping sumber).")
    parser.add_argument("--work-dir", required=True, help="Folder foto kerja Pemeriksaan.")
    parser.add_argument("--overwrite-original", action="store_true", help="Ganti PDF sumber secara atomik.")
    parser.add_argument("--detector", default="paddle_ocr", choices=DETECTORS, help="Detektor timemark.")
    args = parser.parse_args(argv)

    source_root = Path(args.input).expanduser().resolve()
    if not source_root.is_dir():
        print(f"[FAIL] Folder sumber tidak valid: {args.input}", flush=True)
        return 1

    work_root = Path(args.work_dir).expanduser().resolve()
    work_root.mkdir(parents=True, exist_ok=True)

    overwrite = bool(args.overwrite_original)
    out_dir = None
    if args.output_dir and args.output_dir.strip():
        out_dir = Path(args.output_dir.strip()).expanduser().resolve()
        if overwrite and out_dir != source_root:
            print(
                f"[FAIL] Timpa Langsung hanya boleh menimpa folder sumber yang sama: {out_dir}",
                flush=True,
            )
            return 1

    pdfs = list_source_pdfs(source_root, work_root, out_dir, overwrite)
    print(f"[Pemeriksaan] Folder sumber: {source_root}", flush=True)
    print(f"[Pemeriksaan] Folder foto kerja: {work_root}", flush=True)
    if overwrite:
        print("[Pemeriksaan] Tujuan Step 5: Timpa Langsung PDF sumber (atomik setelah validasi).", flush=True)
    elif out_dir is not None:
        print(f"[Pemeriksaan] Tujuan Step 5: {out_dir} (path relatif sumber).", flush=True)
    else:
        print("[Pemeriksaan] Tujuan Step 5: salinan di samping PDF sumber (<nama>_merged.pdf).", flush=True)

    if not pdfs:
        print("[Pemeriksaan] Tidak ada PDF ditemukan.", flush=True)
        return 0

    # Lindungi duplikat tujuan dalam satu batch (mis. nama sama di subfolder
    # berbeda tetap aman karena path relatif; tabrakan nama-case tetap dicegah).
    source_keys = {file_guard.path_key(str(p.resolve())) for p in pdfs}
    out_nested = out_dir is not None and not overwrite and _is_strict_within(out_dir, source_root)
    destinations = {}
    plan = []
    for src in pdfs:
        dest = destination_for(src, source_root, out_dir, overwrite)
        key = file_guard.path_key(str(dest))
        err = ""
        if key in destinations:
            err = f"tujuan duplikat dengan {destinations[key]}"
        else:
            destinations[key] = src.relative_to(source_root).as_posix()
            if not overwrite:
                in_source_area = _is_within(dest, source_root)
                own_side = _is_within(dest, src.parent) and dest.resolve() == src.with_name(src.stem + "_merged.pdf").resolve()
                in_out_subtree = out_nested and _is_within(dest, out_dir)
                if in_source_area and not own_side and not in_out_subtree:
                    if dest.exists() or file_guard.path_key(str(dest.resolve())) in source_keys:
                        err = "tujuan bertabrakan dengan berkas sumber lain"
                    else:
                        err = "tujuan berada di area sumber dan akan terbaca sebagai PDF sumber pada proses ulang"
        plan.append((src, dest, err))

    ok_count = skip_count = fail_count = 0
    total = len(plan)
    for idx, (src, dest, dup_err) in enumerate(plan, start=1):
        rel = src.relative_to(source_root).as_posix()
        if dup_err:
            status, detail = "skip", dup_err
        else:
            status, detail = process_one_pdf(src, source_root, dest, work_root, args.detector, overwrite=overwrite)
        if status == "ok":
            ok_count += 1
            print(f"[OK] {rel} -> {detail}", flush=True)
        elif status == "skip":
            skip_count += 1
            print(f"[SKIP] {rel}: {detail}", flush=True)
        else:
            fail_count += 1
            print(f"[FAIL] {rel}: {detail}", flush=True)
        print(f"[PROGRESS] {idx}/{total}", flush=True)

    print(
        f"[Pemeriksaan] Selesai: {ok_count} berhasil, {skip_count} dilewati, {fail_count} gagal.",
        flush=True,
    )
    return 1 if fail_count else 0


if __name__ == "__main__":
    sys.exit(main())
