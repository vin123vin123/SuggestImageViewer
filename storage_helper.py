import io
import os
import ssl
import shutil
import urllib.request
from PIL import Image as PILImage, ImageDraw
from kivy.utils import platform

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLED_SAMPLES = os.path.join(CODE_DIR, "sample_images")
SAMPLE_SUBFOLDER = "ImageViewerSamples"
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")

# Real direct JPEG endpoints with width/height
ONLINE_SAMPLES = [
    ("picsum_1.jpg", "https://picsum.photos/seed/kivy1/600/400"),
    ("picsum_2.jpg", "https://picsum.photos/seed/kivy2/600/400"),
    ("picsum_3.jpg", "https://picsum.photos/seed/kivy3/600/400"),
    ("picsum_4.jpg", "https://picsum.photos/seed/kivy4/600/400"),
    ("picsum_5.jpg", "https://picsum.photos/seed/kivy5/600/400"),
]


def _is_valid_jpeg_or_image(data):
    """Checks magic bytes so HTML error pages are never saved as .jpg."""
    if not data or len(data) < 512:
        return False
    # JPEG (FF D8 FF), PNG (89 50 4E 47), GIF (47 49 46), WEBP (52 49 46 46)
    return (
        data[:3] == b"\xff\xd8\xff"
        or data[:4] == b"\x89PNG"
        or data[:3] == b"GIF"
        or data[:4] == b"RIFF"
    )


def save_to_public_downloads(data, fname, subfolder_name=SAMPLE_SUBFOLDER):
    """Saves a copy into /storage/emulated/0/Download/<subfolder_name> via MediaStore."""
    if platform != "android":
        pub_dir = os.path.join(os.path.expanduser("~"), "Downloads", subfolder_name)
        os.makedirs(pub_dir, exist_ok=True)
        with open(os.path.join(pub_dir, fname), "wb") as f:
            f.write(data)
        return

    pub_dir = f"/storage/emulated/0/Download/{subfolder_name}"
    dst_path = os.path.join(pub_dir, fname)
    if os.path.exists(dst_path) and os.path.getsize(dst_path) > 512:
        return

    try:
        os.makedirs(pub_dir, exist_ok=True)
        with open(dst_path, "wb") as f:
            f.write(data)
        return
    except PermissionError:
        pass

    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        ContentValues = autoclass("android.content.ContentValues")
        MediaStoreDownloads = autoclass("android.provider.MediaStore$Downloads")
        MediaColumns = autoclass("android.provider.MediaStore$MediaColumns")
        Environment = autoclass("android.os.Environment")

        resolver = PythonActivity.mActivity.getContentResolver()
        values = ContentValues()
        values.put(MediaColumns.DISPLAY_NAME, fname)
        values.put(MediaColumns.MIME_TYPE, "image/jpeg")
        values.put(
            MediaColumns.RELATIVE_PATH,
            f"{Environment.DIRECTORY_DOWNLOADS}/{subfolder_name}"
        )

        uri = resolver.insert(MediaStoreDownloads.EXTERNAL_CONTENT_URI, values)
        if uri is not None:
            out_stream = resolver.openOutputStream(uri)
            if out_stream is not None:
                out_stream.write(data)
                out_stream.close()
    except Exception:
        pass


def generate_instant_pillow_samples(cache_dir):
    """Creates 4 real JPEG sample images instantly using Pillow."""
    palettes = [
        ("sample_sunset.jpg", (235, 95, 65), (255, 200, 90)),
        ("sample_ocean.jpg", (30, 110, 180), (90, 210, 220)),
        ("sample_forest.jpg", (40, 130, 75), (160, 215, 110)),
        ("sample_berry.jpg", (145, 45, 165), (240, 110, 175)),
    ]
    for fname, c1, c2 in palettes:
        cache_path = os.path.join(cache_dir, fname)
        if os.path.exists(cache_path) and os.path.getsize(cache_path) > 512:
            continue
        img = PILImage.new("RGB", (600, 400))
        draw = ImageDraw.Draw(img)
        for y in range(400):
            r = int(c1[0] + (c2[0] - c1[0]) * (y / 400))
            g = int(c1[1] + (c2[1] - c1[1]) * (y / 400))
            b = int(c1[2] + (c2[2] - c1[2]) * (y / 400))
            draw.line([(0, y), (600, y)], fill=(r, g, b))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        raw = buf.getvalue()
        with open(cache_path, "wb") as f:
            f.write(raw)
        save_to_public_downloads(raw, fname)


def populate_system_samples(user_data_dir, max_images=5, on_progress=None, on_image_ready=None):
    """
    Populates an internal Kivy-readable cache folder AND mirrors files into
    Download/ImageViewerSamples so users can browse them in their File Manager.
    """
    cache_dir = os.path.join(user_data_dir, "sample_cache")
    os.makedirs(cache_dir, exist_ok=True)

    # Remove any corrupt files from previous failed attempts
    for f in os.listdir(cache_dir):
        fpath = os.path.join(cache_dir, f)
        try:
            with open(fpath, "rb") as fp:
                head = fp.read(16)
            if not _is_valid_jpeg_or_image(head + b"\x00" * 600):
                os.remove(fpath)
        except Exception:
            pass

    existing = [f for f in os.listdir(cache_dir) if f.lower().endswith(IMAGE_EXTS)]
    if len(existing) >= 3:
        return cache_dir

    # Generate instant local JPEGs first so the viewer displays a real picture in <0.1s
    generate_instant_pillow_samples(cache_dir)
    if on_image_ready:
        on_image_ready(cache_dir)

    # Now fetch real Picsum photos in the background and replace/add them
    ssl_ctx = ssl._create_unverified_context()
    for idx, (fname, url) in enumerate(ONLINE_SAMPLES[:max_images], start=1):
        cache_path = os.path.join(cache_dir, fname)
        if os.path.exists(cache_path):
            continue
        if on_progress:
            on_progress(f"Fetching online photo {idx}/{max_images}...")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8, context=ssl_ctx) as resp:
                img_bytes = resp.read()
            if _is_valid_jpeg_or_image(img_bytes):
                with open(cache_path, "wb") as f:
                    f.write(img_bytes)
                save_to_public_downloads(img_bytes, fname)
                if on_image_ready:
                    on_image_ready(cache_dir)
        except Exception:
            continue

    return cache_dir
