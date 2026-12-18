"""Deteksi foto yang memuat inset peta Google di sudut kanan bawah.

Dipakai Step 5 (Gabung PDF A4): foto dengan inset peta dikecualikan dari merge.
Output JSON berisi path relatif POSIX terhadap --photos, siap dipakai
`merge_pdf_foto.py --exclude-photos`.

CLI:
    python -m timemark_engine.detect_map_photos --photos <dir> \
        --out-json logs/map_photos.json --out-csv logs/map_photos.csv

Ambang dikalibrasi pada foto Oktober 2026 (300x300, inset peta ~80x80).
Foto rusak/di luar format dianggap error fatal: hasil scan tidak boleh dipakai
setengah jadi. ponytail: ambang tetap, naikkan/--tune bila sumber berbeda.
"""
import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

SLOTS = ("0.jpg", "50.jpg", "100.jpg")
REGION_FRACTION = 0.72

# Ambang fitur, diskalakan ke area 300x300.
MIN_RED_PIXELS = 150
MIN_CYAN_FRACTION = 0.008
MIN_GREEN_FRACTION = 0.0012
MIN_MEAN = 185.0
MAX_STD = 45.0


def _features(img: Image.Image) -> dict:
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    h, w = a.shape[:2]
    y0, x0 = int(h * REGION_FRACTION), int(w * REGION_FRACTION)
    r = a[y0:h, x0:w, 0]
    g = a[y0:h, x0:w, 1]
    b = a[y0:h, x0:w, 2]
    mx = a[y0:h, x0:w].max(2)
    mn = a[y0:h, x0:w].min(2)
    mean = a[y0:h, x0:w].mean(2)

    flat = ((mx - mn) < 28) & (mean > 150)
    cyan = (b > r + 12) & (b > g - 2) & (b > 120) & (g > r)
    green = (g > r + 10) & (g > b + 2) & (g > 90) & (r < 180)
    red = (r > 120) & (r > g + 35) & (r > b + 25)
    scale = (300.0 * 300.0) / float(w * h)
    return {
        "flat": round(float(flat.mean()), 4),
        "cyan": round(float(cyan.mean()), 5),
        "green": round(float(green.mean()), 5),
        "red": int(red.sum() * scale),
        "mean": round(float(mean.mean()), 2),
        "std": round(float(mean.std()), 2),
    }


def is_map_photo(f: dict) -> bool:
    with_pin = (
        f["red"] >= MIN_RED_PIXELS
        and f["cyan"] >= MIN_CYAN_FRACTION
        and f["green"] >= MIN_GREEN_FRACTION
        and f["mean"] >= MIN_MEAN
        and f["std"] <= MAX_STD
    )
    # Inset peta yang pinnya tertutup teks/tidak terlihat tetap terdeteksi dari
    # panel terang + garis air + bercak hijau.
    map_panel = (
        f["flat"] >= 0.65
        and f["cyan"] >= 0.025
        and f["green"] >= 0.004
        and f["mean"] >= 190.0
        and f["std"] <= 55.0
    )
    return with_pin or map_panel


def scan(photos_dir: Path) -> list[dict]:
    rows = []
    for p in sorted(photos_dir.rglob("*.jpg")):
        if p.name.lower() not in SLOTS:
            continue
        try:
            with Image.open(p) as im:
                f = _features(im)
        except Exception as exc:  # fail-closed: hentikan seluruh scan
            raise SystemExit(f"Gambar rusak/tidak terbaca: {p} ({exc})")
        f["rel"] = p.relative_to(photos_dir).as_posix()
        f["is_map"] = is_map_photo(f)
        rows.append(f)
    return rows


def selftest() -> None:
    rng = np.random.default_rng(7)
    # Peta sintetis: panel terang, garis air, bercak hijau, pin merah.
    map_img = np.full((300, 300, 3), 215, np.uint8)
    map_img[228:300, 222:236] = (60, 150, 220)
    map_img[250:270, 240:260] = (120, 200, 140)
    map_img[235:255, 270:282] = (220, 40, 30)
    map_img = np.clip(map_img + rng.integers(-8, 8, map_img.shape), 0, 255).astype(np.uint8)
    # Foto biasa: gelap, tekstur acak.
    photo = np.clip(rng.normal(90, 45, (300, 300, 3)), 0, 255).astype(np.uint8)
    assert is_map_photo(_features(Image.fromarray(map_img))), "peta sintetis harus terdeteksi"
    assert not is_map_photo(_features(Image.fromarray(photo))), "foto acak tidak boleh terdeteksi"
    print("detect_map_photos selftest OK")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Deteksi foto dengan inset peta kanan bawah.")
    ap.add_argument("--photos", default="./04_photos_edited")
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--out-csv", default=None)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        selftest()
        return 0

    photos_dir = Path(args.photos).resolve()
    if not photos_dir.is_dir():
        raise SystemExit(f"Folder foto tidak ditemukan: {photos_dir}")
    rows = scan(photos_dir)
    maps = [r for r in rows if r["is_map"]]
    partial = sum(
        1 for folder in {str(Path(r["rel"]).parent) for r in maps}
        if sum(1 for r in rows if str(Path(r["rel"]).parent) == folder and r["is_map"]) not in (0, 3)
    )
    print(f"Scan {len(rows)} slot foto, {len(maps)} foto ber-inset peta "
          f"({len({Path(r['rel']).parent for r in maps})} folder, {partial} folder parsial)")

    if args.out_json:
        out = Path(args.out_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({
            "generated_at": datetime.now().isoformat(),
            "photos_root": str(photos_dir),
            "criteria": {
                "excluded": "foto slot dengan inset peta kanan bawah",
                "region_fraction": REGION_FRACTION,
                "min_red_pixels": MIN_RED_PIXELS,
                "min_cyan_fraction": MIN_CYAN_FRACTION,
                "min_green_fraction": MIN_GREEN_FRACTION,
                "min_mean": MIN_MEAN,
                "max_std": MAX_STD,
                "map_panel_fallback": {
                    "flat": 0.65, "cyan": 0.025, "green": 0.004,
                    "mean": 190.0, "std": 55.0,
                },
            },
            "total_slots": len(rows),
            "excluded": [r["rel"] for r in maps],
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"JSON -> {out}")
    if args.out_csv:
        out = Path(args.out_csv)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as fp:
            w = csv.DictWriter(fp, fieldnames=["rel", "is_map", "flat", "cyan", "green", "red", "mean", "std"])
            w.writeheader()
            w.writerows(rows)
        print(f"CSV  -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
