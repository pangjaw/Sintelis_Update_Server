import os
import fitz

DIR_2025 = r"D:\02. Sintelis\UPT Resor Sintelis 1.21 Bogor\Server\IMO\2025\DONE NEW\WS\WS 1 TAHUNAN BOP BTT MSG 2025"
DIR_2026 = r"D:\02. Sintelis\UPT Resor Sintelis 1.21 Bogor\Server\IMO\2025\DONE NEW\WS\WS 1 TAHUNAN BOP BTT MSG 2026"

FILES = [
    {
        "name": "Batutulis",
        "file_2025": os.path.join(DIR_2025, "12-03-2025_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Batutulis.pdf"),
        "file_2026": os.path.join(DIR_2026, "27-01-2026_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Batutulis.pdf"),
        "x_left": 260.1646,
        "x_right": 383.1989,
        "y_top_name": 118.525,
        "y_bot_name": 148.533,
        "y_top_sc": 148.533,
        "y_bot_sc": 178.542,
        "y_base_name": 136.530,
        "y_base_sc": 166.538,
        "qr_rect": fitz.Rect(500.83, 673.68, 536.85, 709.70),
    },
    {
        "name": "Bogorpaledang",
        "file_2025": os.path.join(DIR_2025, "12-03-2025_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Bogorpaledang.pdf"),
        "file_2026": os.path.join(DIR_2026, "21-01-2026_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Bogorpaledang.pdf"),
        "x_left": 269.17,
        "x_right": 392.20,
        "y_top_name": 118.525,
        "y_bot_name": 148.533,
        "y_top_sc": 148.533,
        "y_bot_sc": 178.542,
        "y_base_name": 136.530,
        "y_base_sc": 166.538,
        "qr_rect": fitz.Rect(500.83, 695.29, 536.85, 731.30),
    },
    {
        "name": "Maseng",
        "file_2025": os.path.join(DIR_2025, "12-03-2025_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Maseng.pdf"),
        "file_2026": os.path.join(DIR_2026, "27-01-2026_PERAWATAN PERALATAN SISTEM WAYSTATION 1 TAHUNAN_Maseng.pdf"),
        "x_left": 251.16,
        "x_right": 374.20,
        "y_top_name": 118.525,
        "y_bot_name": 148.533,
        "y_top_sc": 148.533,
        "y_bot_sc": 178.542,
        "y_base_name": 136.530,
        "y_base_sc": 166.538,
        "qr_rect": fitz.Rect(500.83, 682.68, 536.85, 718.70),
    }
]

TEXT_NAME = "S. SLAMET RIYADI"
TEXT_PRP = "PRP.070474.126088"
FONT_SIZE = 7.2020087
FONT_NAME = "helv"

def process_file(cfg):
    print(f"\n==================== Memproses {cfg['name']} ====================")
    path_2025 = cfg["file_2025"]
    path_2026 = cfg["file_2026"]

    doc_25 = fitz.open(path_2025)
    doc_26 = fitz.open(path_2026)
    p25 = doc_25[0]
    p26 = doc_26[0]

    # 1. Bersihkan sel nama dan SC lama di 2025
    r_clean_name = fitz.Rect(cfg["x_left"] + 1.2, cfg["y_top_name"] + 1.2, cfg["x_right"] - 1.2, cfg["y_bot_name"] - 1.2)
    r_clean_sc = fitz.Rect(cfg["x_left"] + 1.2, cfg["y_top_sc"] + 1.2, cfg["x_right"] - 1.2, cfg["y_bot_sc"] - 1.2)
    p25.add_redact_annot(r_clean_name, fill=(1, 1, 1))
    p25.add_redact_annot(r_clean_sc, fill=(1, 1, 1))
    p25.apply_redactions()

    # 2. Gambar ulang semua garis tabel asli dari acuan 2026 di area Header & Footer
    lines_26 = [d["rect"] for d in p26.get_drawings() if d.get("fill") == (0.0, 0.0, 0.0)]
    
    redrawn_hdr = 0
    redrawn_ftr = 0
    for l in lines_26:
        # Header lines: y0 between 115 and 230
        if 115 <= l.y0 <= 230 and (l.width < 2.0 or l.height < 2.0):
            p25.draw_rect(l, color=(0, 0, 0), fill=(0, 0, 0))
            redrawn_hdr += 1
        # Footer lines: y0 between 650 and 760
        elif 650 <= l.y0 <= 760 and (l.width < 2.0 or l.height < 2.0):
            p25.draw_rect(l, color=(0, 0, 0), fill=(0, 0, 0))
            redrawn_ftr += 1

    print(f"[{cfg['name']}] Berhasil menggambar ulang {redrawn_hdr} garis header dan {redrawn_ftr} garis footer.")

    # 3. Pulihkan QR Code dari 2026 (resolusi tinggi 600 DPI) agar utuh 100%
    pix_qr = p26.get_pixmap(clip=cfg["qr_rect"], dpi=600)
    p25.insert_image(cfg["qr_rect"], pixmap=pix_qr)
    print(f"[{cfg['name']}] Berhasil memulihkan QR Code P3STE Mobile dari berkas referensi.")

    # 4. Tulis ulang Nama Pejabat dan No PRP di Header dalam posisi RATA TENGAH (Center-Aligned)
    w_name = fitz.get_text_length(TEXT_NAME, fontname=FONT_NAME, fontsize=FONT_SIZE)
    w_prp = fitz.get_text_length(TEXT_PRP, fontname=FONT_NAME, fontsize=FONT_SIZE)

    col_center = (cfg["x_left"] + cfg["x_right"]) / 2.0
    x_name = col_center - (w_name / 2.0)
    x_prp = col_center - (w_prp / 2.0)

    p25.insert_text(fitz.Point(x_name, cfg["y_base_name"]), TEXT_NAME, fontname=FONT_NAME, fontsize=FONT_SIZE, color=(0, 0, 0))
    p25.insert_text(fitz.Point(x_prp, cfg["y_base_sc"]), TEXT_PRP, fontname=FONT_NAME, fontsize=FONT_SIZE, color=(0, 0, 0))
    print(f"[{cfg['name']}] Nama '{TEXT_NAME}' dimasukkan rata tengah di x={x_name:.2f}, y={cfg['y_base_name']:.2f}")
    print(f"[{cfg['name']}] PRP '{TEXT_PRP}' dimasukkan rata tengah di x={x_prp:.2f}, y={cfg['y_base_sc']:.2f}")

    # Simpan kembali dokumen in-place
    temp_out = path_2025 + ".tmp.pdf"
    doc_25.save(temp_out, garbage=4, deflate=True)
    doc_25.close()
    doc_26.close()

    os.replace(temp_out, path_2025)
    print(f"[{cfg['name']}] Berhasil menyimpan pembaruan ke {path_2025}")

    # Render snapshot verifikasi
    doc_check = fitz.open(path_2025)
    snap_hdr = doc_check[0].get_pixmap(clip=fitz.Rect(180, 110, 570, 230), dpi=200)
    snap_hdr_path = f"scratch_fixed_{cfg['name']}_header.png"
    snap_hdr.save(snap_hdr_path)

    snap_ftr = doc_check[0].get_pixmap(clip=fitz.Rect(170, 650, 570, 755), dpi=200)
    snap_ftr_path = f"scratch_fixed_{cfg['name']}_footer.png"
    snap_ftr.save(snap_ftr_path)
    doc_check.close()
    print(f"[{cfg['name']}] Verifikasi snapshot tersimpan di {snap_hdr_path} dan {snap_ftr_path}")

if __name__ == "__main__":
    for c in FILES:
        process_file(c)
    print("\nSeluruh 3 berkas berhasil dipulihkan dengan sempurna!")
