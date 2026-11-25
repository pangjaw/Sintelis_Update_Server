"""Seleksi aset Galeri: simpan daftar aset yang DIKECUALIKAN di logs/photo_selection.json.

Default kosong = semua aset diproses. Berkas hilang/korup = fail-open (semua diproses).
Kunci aset: "BTP/KATEGORI/IDENTIFIER" (unit per folder aset, bukan per foto).
"""
import json
import re
from datetime import datetime
from pathlib import Path


def asset_key(btp: str, category: str, identifier: str) -> str:
    # Buang sufiks tanggal `_DD-MM[-YYYY][_partN]` dan indeks multi-aset `#N`
    # agar folder galeri & entri jadwal cocok (B2).
    ident = re.sub(r'#\d+$', '', identifier.strip())
    ident = re.sub(r'_\d{2}-\d{2}(?:-\d{4})?(?:_part\d+)?$', '', ident)
    return f"{btp.strip()}/{category.strip()}/{ident}".upper()


def load_excluded(path) -> set[str]:
    if not path:
        return set()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {asset_key(*parts) for k in data.get("excluded", [])
                if len(parts := str(k).strip().split("/", 2)) == 3}
    except Exception:
        return set()


def save_excluded(path, excluded) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"excluded": sorted(set(excluded)), "updated_at": datetime.now().isoformat()}
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def is_selected(excluded: set[str], btp: str, category: str, identifier: str) -> bool:
    return asset_key(btp, category, identifier) not in excluded


if __name__ == "__main__":
    import tempfile
    f = Path(tempfile.gettempdir()) / "sel_selftest.json"
    assert load_excluded(f.with_name("tidak_ada.json")) == set()
    save_excluded(f, ["BTP BD/SERAT OPTIK/OTB 1 ER MASENG"])
    ex = load_excluded(f)
    assert not is_selected(ex, "btp bd", "SERAT OPTIK", "OTB 1 ER MASENG")
    assert is_selected(ex, "BTP BD", "SERAT OPTIK", "OTB 2 ER MASENG")
    assert not is_selected(ex, "BTP BD", "SERAT OPTIK", "OTB 1 ER MASENG_22-05")
    f.write_text("{korup", encoding="utf-8")
    assert load_excluded(f) == set()
    print("selection_filter OK")
