import os
import shutil
import sqlite3
from collections import Counter
from PIL import Image as PILImage

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLED_DB = os.path.join(CODE_DIR, "images.db")


def init_writable_db(user_data_dir):
    """Copies bundled DB to writable app storage and ensures table exists."""
    writable_path = os.path.join(user_data_dir, "images.db")
    if not os.path.exists(writable_path) and os.path.exists(BUNDLED_DB):
        shutil.copyfile(BUNDLED_DB, writable_path)

    conn = sqlite3.connect(writable_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS image_colors (
            filename TEXT PRIMARY KEY,
            hex_code TEXT,
            rgb TEXT,
            dominant_rgb TEXT
        )
    """)
    conn.commit()
    conn.close()
    return writable_path


def load_all_colors(db_path):
    """Loads saved color records from SQLite into a dictionary."""
    color_info = {}
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()

    for (table_name,) in tables:
        cursor.execute(f"SELECT * FROM {table_name}")
        for row in cursor.fetchall():
            if len(row) >= 2:
                fname = os.path.basename(str(row[0]))
                details = " | ".join(str(x) for x in row[1:] if x is not None)
                color_info[fname] = details

    conn.close()
    return color_info


def analyze_and_store_image(image_path, db_path):
    """Analyzes average + dominant RGB of an image and saves it to SQLite."""
    filename = os.path.basename(image_path)

    with PILImage.open(image_path) as im:
        rgb_im = im.convert("RGB").resize((100, 100))
        pixels = list(rgb_im.getdata())

    num_pixels = len(pixels)
    avg_r = sum(p[0] for p in pixels) // num_pixels
    avg_g = sum(p[1] for p in pixels) // num_pixels
    avg_b = sum(p[2] for p in pixels) // num_pixels
    hex_code = f"#{avg_r:02X}{avg_g:02X}{avg_b:02X}"
    rgb_str = f"Avg RGB({avg_r},{avg_g},{avg_b})"

    most_common = Counter(pixels).most_common(1)[0][0]
    dom_str = f"Dom RGB{most_common}"

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO image_colors (filename, hex_code, rgb, dominant_rgb)
        VALUES (?, ?, ?, ?)
    """, (filename, hex_code, rgb_str, dom_str))
    conn.commit()
    conn.close()

    summary = f"{hex_code} | {rgb_str} | {dom_str}"
    return filename, summary
