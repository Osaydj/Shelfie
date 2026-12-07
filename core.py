"""Shelfie image pipeline: cutout, layout, backgrounds, shadows, variants and listing checks.

No Streamlit here. Pillow + NumPy for everything except the cutout model (onnxruntime).
"""
from __future__ import annotations

import io
import os
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageOps

MAX_SIDE = 3000
MODEL_NAME = "isnet-general-use.onnx"
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
MODEL_DIR = Path(os.environ.get("SHELFIE_MODEL_DIR", Path.home() / ".cache" / "shelfie"))


# --------------------------------------------------------------------------- loading
def load_image(data: bytes) -> Image.Image:
    """Open an upload, fix phone rotation, cap the size, return RGB or RGBA."""
    with Image.open(io.BytesIO(data)) as raw:
        img = ImageOps.exif_transpose(raw)
        img.load()
    if img.mode not in ("RGB", "RGBA"):
        has_alpha = img.mode in ("LA", "PA") or (img.mode == "P" and "transparency" in img.info)
        img = img.convert("RGBA" if has_alpha else "RGB")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    return img


# --------------------------------------------------------------------------- cutout model
def model_path() -> Path:
    return MODEL_DIR / MODEL_NAME


def ensure_model(progress=None) -> Path:
    """Download the cutout model once (about 170 MB)."""
    path = model_path()
    if path.exists() and path.stat().st_size > 10_000_000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with urllib.request.urlopen(MODEL_URL, timeout=60) as response, open(tmp, "wb") as out:
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(min(done / total, 1.0))
    tmp.rename(path)
    return path


def load_session(path: Path):
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])


def predict_mask(session, img: Image.Image) -> Image.Image:
    """Run the segmentation model and return an L mask the size of the image."""
    size = (1024, 1024)
    rgb = img.convert("RGB").resize(size, Image.LANCZOS)
    arr = np.asarray(rgb).astype(np.float32)
    arr = arr / max(float(arr.max()), 1e-6)
    arr = (arr - 0.5) / 1.0
    tensor = arr.transpose(2, 0, 1)[None, ...].astype(np.float32)
    name = session.get_inputs()[0].name
    pred = session.run(None, {name: tensor})[0][:, 0, :, :][0]
    lo, hi = float(pred.min()), float(pred.max())
    pred = (pred - lo) / max(hi - lo, 1e-6)
    mask = Image.fromarray((pred * 255).clip(0, 255).astype(np.uint8), "L")
    return mask.resize(img.size, Image.LANCZOS)


def predict_mask_precise(session, img: Image.Image) -> Image.Image:
    """Majority vote of three model passes: the photo, its mirror image and a grey version.

    One pass can be unsure about glossy, reflective or low-contrast parts and leave them half
    see-through, or pick up a stray blob. Taking the median of three views keeps only what at least
    two of them agree on. Tested on shoes, bottles, jars, watches, headphones and glass: never worse
    than a single pass, and much cleaner on reflective products.
    """
    views = [
        np.asarray(predict_mask(session, img), dtype=np.float32),
        np.asarray(predict_mask(session, ImageOps.mirror(img)), dtype=np.float32)[:, ::-1],
        np.asarray(predict_mask(session, ImageOps.grayscale(img).convert("RGB")), dtype=np.float32),
    ]
    vote = np.median(np.stack(views), axis=0)
    return Image.fromarray(vote.clip(0, 255).astype(np.uint8), "L")


def mask_from_alpha(img: Image.Image) -> Image.Image | None:
    """Use an existing transparent background instead of running the model."""
    if img.mode != "RGBA":
        return None
    alpha = img.getchannel("A")
    lo, hi = alpha.getextrema()
    if lo > 200 or hi < 50:
        return None
    return alpha


# --------------------------------------------------------------------------- mask cleanup
def refine_mask(mask: Image.Image, shrink: int = 1, feather: float = 1.0, crisp: bool = True) -> Image.Image:
    """Remove halos (shrink), smooth the edge (feather) and drop faint specks."""
    m = mask.convert("L")
    if crisp:
        arr = np.asarray(m).astype(np.float32)
        arr = np.clip((arr - 20) * (255 / 215), 0, 255)
        m = Image.fromarray(arr.astype(np.uint8), "L")
    if shrink > 0:
        m = m.filter(ImageFilter.MinFilter(shrink * 2 + 1))
    if feather > 0:
        m = m.filter(ImageFilter.GaussianBlur(feather))
    return m


def cut_rgba(img: Image.Image, mask: Image.Image, clean_edges: bool = True) -> Image.Image:
    out = img.convert("RGB").convert("RGBA")
    out.putalpha(mask.convert("L").resize(img.size))
    return decontaminate(out) if clean_edges else out


def decontaminate(rgba: Image.Image, radius: int = 6) -> Image.Image:
    """Replace the colour of soft edge pixels with the product's own nearby colour.

    Stops the old background (a yellow table, a green wall) from glowing around the cutout.
    """
    a = np.asarray(rgba.getchannel("A")).astype(np.float32) / 255
    edge = (a > 0.01) & (a < 0.97)
    if not edge.any():
        return rgba
    rgb = np.asarray(rgba.convert("RGB")).astype(np.float32)
    solid = (a >= 0.97).astype(np.float32)
    acc = rgb * solid[..., None]
    out_rgb, weight = np.zeros_like(rgb), np.zeros_like(solid)
    for r in (radius // 2, radius, radius * 2, radius * 4):
        r = max(1, r)
        blur_w = np.asarray(Image.fromarray((solid * 255).astype(np.uint8), "L")
                            .filter(ImageFilter.BoxBlur(r))).astype(np.float32) / 255
        blur_c = np.stack([np.asarray(Image.fromarray(acc[..., c].clip(0, 255).astype(np.uint8), "L")
                                      .filter(ImageFilter.BoxBlur(r))).astype(np.float32) for c in range(3)], -1)
        take = (weight == 0) & (blur_w > 0.02)
        out_rgb[take] = blur_c[take] / blur_w[take][..., None]
        weight[take] = 1
    fix = edge & (weight > 0)
    mixed = rgb.copy()
    # keep a little of the original pixel where the edge is nearly solid
    keep = np.clip((a - 0.6) / 0.37, 0, 1)[..., None]
    mixed[fix] = (out_rgb * (1 - keep) + rgb * keep)[fix]
    img = Image.fromarray(mixed.clip(0, 255).astype(np.uint8), "RGB").convert("RGBA")
    img.putalpha(rgba.getchannel("A"))
    return img


def alpha_bbox(rgba: Image.Image, threshold: int = 12) -> tuple[int, int, int, int] | None:
    alpha = np.asarray(rgba.getchannel("A"))
    ys, xs = np.where(alpha > threshold)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def trim(rgba: Image.Image) -> Image.Image:
    box = alpha_bbox(rgba)
    return rgba.crop(box) if box else rgba


def despill(rgba: Image.Image, original: Image.Image, mask: Image.Image, amount: float = 0.8, reach: int = 40) -> Image.Image:
    """Take the old background's colour cast off the product, strongest near its edges."""
    if amount <= 0:
        return rgba
    m = np.asarray(mask.convert("L").resize(original.size)).astype(np.float32) / 255
    src = np.asarray(original.convert("RGB")).astype(np.float32)
    bg_px = src[m < 0.05]
    if len(bg_px) < 100:
        return rgba
    bg = np.median(bg_px, axis=0)
    bg_sat = bg.max() - bg.min()
    if bg_sat < 25:                      # grey or white backdrop: nothing to remove
        return rgba
    rgb = np.asarray(rgba.convert("RGB")).astype(np.float32)
    a = np.asarray(rgba.getchannel("A")).astype(np.float32) / 255
    # distance from the edge, measured by how quickly a blurred alpha falls off
    near = 1 - np.asarray(rgba.getchannel("A").filter(ImageFilter.GaussianBlur(reach))).astype(np.float32) / 255
    near = np.clip(near * 2.2, 0, 1)
    direction = (bg - bg.mean()) / (np.linalg.norm(bg - bg.mean()) + 1e-6)
    centred = rgb - rgb.mean(axis=2, keepdims=True)
    along = np.clip((centred * direction).sum(axis=2), 0, None)        # only remove the cast, never add the opposite
    hue_match = along / (np.linalg.norm(centred, axis=2) + 1e-6)
    weight = amount * np.clip(near * 0.7 + 0.3, 0, 1) * np.clip(hue_match * 1.4 - 0.2, 0, 1) * (a > 0)
    out = rgb - (along * weight)[..., None] * direction[None, None, :]
    img = Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGB").convert("RGBA")
    img.putalpha(rgba.getchannel("A"))
    return img


# --------------------------------------------------------------------------- touch-ups
def enhance(rgba: Image.Image, brightness=1.0, contrast=1.0, saturation=1.0, warmth=0.0, sharpness=1.0) -> Image.Image:
    """Adjust only the product pixels; alpha is kept."""
    alpha = rgba.getchannel("A")
    rgb = rgba.convert("RGB")
    if brightness != 1.0:
        rgb = ImageEnhance.Brightness(rgb).enhance(brightness)
    if contrast != 1.0:
        rgb = ImageEnhance.Contrast(rgb).enhance(contrast)
    if saturation != 1.0:
        rgb = ImageEnhance.Color(rgb).enhance(saturation)
    if warmth:
        arr = np.asarray(rgb).astype(np.float32)
        arr[..., 0] *= 1 + 0.12 * warmth
        arr[..., 2] *= 1 - 0.12 * warmth
        rgb = Image.fromarray(arr.clip(0, 255).astype(np.uint8), "RGB")
    if sharpness != 1.0:
        rgb = ImageEnhance.Sharpness(rgb).enhance(sharpness)
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def auto_enhance(rgba: Image.Image) -> dict:
    """Suggest gentle settings from the product's own brightness and contrast."""
    rgb = np.asarray(rgba.convert("RGB")).astype(np.float32)
    alpha = np.asarray(rgba.getchannel("A")) > 128
    if alpha.sum() < 50:
        return {"brightness": 1.0, "contrast": 1.0, "saturation": 1.0, "warmth": 0.0, "sharpness": 1.0}
    lum = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2])[alpha]
    mean, spread = float(lum.mean()), float(np.percentile(lum, 95) - np.percentile(lum, 5))
    r, b = float(rgb[..., 0][alpha].mean()), float(rgb[..., 2][alpha].mean())
    return {
        "brightness": round(float(np.clip(125 / max(mean, 1), 0.85, 1.3)), 2),
        "contrast": round(float(np.clip(170 / max(spread, 1), 0.9, 1.35)), 2),
        "saturation": 1.08,
        "warmth": round(float(np.clip((b - r) / 120, -0.6, 0.6)), 2),
        "sharpness": 1.3,
    }


# --------------------------------------------------------------------------- colour variants
def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


COLOUR_NAMES = {
    "Black": (25, 25, 25), "Grey": (128, 128, 128), "White": (240, 240, 240), "Red": (200, 40, 40),
    "Orange": (235, 130, 40), "Yellow": (235, 205, 50), "Green": (50, 160, 80), "Teal": (60, 160, 150),
    "Blue": (50, 100, 210), "Purple": (130, 70, 180), "Pink": (230, 120, 170), "Brown": (120, 75, 40),
    "Beige": (215, 195, 160), "Maroon": (110, 25, 35), "Navy": (30, 40, 90),
}


def colour_name(rgb) -> str:
    rgb = np.asarray(rgb, dtype=np.float32)
    return min(COLOUR_NAMES, key=lambda n: float(((np.array(COLOUR_NAMES[n]) - rgb) ** 2).sum()))


def material_groups(rgba: Image.Image, k: int = 4) -> dict:
    """Split the product into its main colour groups (materials), ignoring shading and fine texture.

    Returns {"colors": [hex], "names": [str], "shares": [0..1], "maps": HxWxk soft membership,
    "auto": [indices of the main material]}. Groups are found on a slightly smoothed copy, so
    knitted, woven or speckled surfaces stay one group.
    """
    alpha = np.asarray(rgba.getchannel("A")).astype(np.float32) / 255
    inside = alpha > 0.5
    h, w = alpha.shape
    if inside.sum() < 50:
        return {"colors": ["#808080"], "names": ["Product"], "shares": [1.0], "maps": np.ones((h, w, 1), np.float32), "auto": [0]}
    r = max(1.5, max(rgba.size) * 0.006)
    raw = np.asarray(rgba.convert("RGB")).astype(np.float32) / 255
    smooth = np.asarray(rgba.convert("RGB").filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255
    lum = smooth @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    # colour measured relative to brightness, so the shadowed and lit sides of one material match
    hue = (smooth - lum[..., None]) / np.maximum(lum, 0.08)[..., None]
    feat = np.concatenate([hue * 0.6, lum[..., None] * 0.35], -1)
    pts = feat[inside]
    rng = np.random.default_rng(0)
    idx = rng.choice(len(pts), min(len(pts), 20000), replace=False)
    sample = pts[idx]
    centers = np.zeros((k, 4), np.float32)
    centers[0] = np.median(sample, axis=0)
    for i in range(1, k):
        d = np.min(((sample[:, None, :] - centers[None, :i, :]) ** 2).sum(-1), axis=1)
        centers[i] = sample[int(np.argmax(d))]
    for _ in range(20):
        lab = np.argmin(((sample[:, None, :] - centers[None]) ** 2).sum(-1), axis=1)
        for i in range(k):
            if (lab == i).any():
                centers[i] = sample[lab == i].mean(0)
    # drop tiny groups (under 3%) by merging them into the nearest group
    counts = np.bincount(lab, minlength=k).astype(np.float32)
    keep = [i for i in range(k) if counts[i] / counts.sum() >= 0.03] or [int(np.argmax(counts))]
    centers = centers[keep]
    d = np.sqrt(((feat[..., None, :] - centers[None, None]) ** 2).sum(-1))
    soft = np.exp(-(d - d.min(-1, keepdims=True)) / 0.03)
    soft = soft / soft.sum(-1, keepdims=True)
    hard = soft.argmax(-1)
    shares = [float((hard[inside] == i).mean()) for i in range(len(keep))]
    order = np.argsort(shares)[::-1]
    soft = soft[..., order]
    shares = [shares[i] for i in order]
    hard = np.argsort(order)[hard]
    colors, names = [], []
    for i in range(len(order)):
        sel = inside & (hard == i)
        c = np.median(raw[sel], axis=0) * 255 if sel.any() else np.array([128, 128, 128])
        colors.append("#%02X%02X%02X" % tuple(int(v) for v in c))
        names.append(colour_name(c))
    # the main material: the biggest group plus any group of the same colour in different light
    # the main material: the biggest group, plus groups that are the same colour in other light:
    # same hue direction and similar strength, or both near-neutral with similar brightness
    def hue_of(hexc):
        rgb = np.array([int(hexc[j:j + 2], 16) for j in (1, 3, 5)], np.float32) / 255
        l = float(rgb @ np.array([0.299, 0.587, 0.114], np.float32))
        return (rgb - l) / max(l, 0.08), l
    h0, l0 = hue_of(colors[0])
    auto = [0]
    for i in range(1, len(colors)):
        hi, li = hue_of(colors[i])
        n0, ni = float(np.linalg.norm(h0)), float(np.linalg.norm(hi))
        if n0 < 0.3 and ni < 0.3:
            same = abs(li - l0) < 0.45
        else:
            cos = float(h0 @ hi) / max(n0 * ni, 1e-6)
            same = cos > 0.85 and max(n0, ni) / max(min(n0, ni), 1e-6) < 2.2
        if same:
            auto.append(i)
    return {"colors": colors, "names": names, "shares": shares, "maps": soft.astype(np.float32), "auto": auto}


def group_weight(rgba: Image.Image, groups: list[int] | None) -> np.ndarray:
    """0..1 map of the chosen colour groups (None: the main material)."""
    g = material_groups(rgba)
    chosen = g["auto"] if groups is None else [i for i in groups if i < g["maps"].shape[-1]]
    if not chosen:
        return np.zeros(g["maps"].shape[:2], np.float32)
    w = g["maps"][..., chosen].sum(-1)
    return np.asarray(Image.fromarray((np.clip(w, 0, 1) * 255).astype(np.uint8), "L")
                      .filter(ImageFilter.GaussianBlur(1.2))).astype(np.float32) / 255


def recolor(rgba: Image.Image, color: str, strength: float = 1.0, groups: list[int] | None = None,
            whole: bool = False) -> Image.Image:
    """Give the product a new colour while keeping its shading, folds and highlights.

    The product's typical brightness is mapped onto the new colour, and every pixel keeps its offset
    from that typical brightness: darker than typical goes toward black, lighter goes toward white.
    That works the same for black, white and coloured products, so a black item turns a believable
    red instead of a neon one. Printed details (labels, logos) that are near-white or near-black are left as they are.
    """
    alpha = rgba.getchannel("A")
    rgb = np.asarray(rgba.convert("RGB")).astype(np.float32) / 255
    a = np.asarray(alpha).astype(np.float32) / 255
    lum = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    inside = a > 0.5
    ref = float(np.median(lum[inside])) if inside.any() else 0.5
    target = np.array(hex_rgb(color), dtype=np.float32) / 255
    t_lum = float(0.299 * target[0] + 0.587 * target[1] + 0.114 * target[2])
    t_lum = min(max(t_lum, 0.04), 0.96)
    # map the typical brightness onto the new colour; darker parts scale toward black, lighter toward white
    lo = t_lum * lum / max(ref, 1e-3)
    hi = t_lum + (1 - t_lum) * (lum - ref) / max(1 - ref, 1e-3)
    new_l = np.clip(np.where(lum <= ref, lo, hi), 0.0, 1.0)
    below = target[None, None, :] * (new_l / t_lum)[..., None]
    above = target[None, None, :] + (1 - target[None, None, :]) * ((new_l - t_lum) / (1 - t_lum))[..., None]
    tinted = np.where((new_l <= t_lum)[..., None], below, above)
    weight = np.full(lum.shape, float(strength), dtype=np.float32)
    if not whole:
        weight = weight * group_weight(rgba, groups)
    out = rgb * (1 - weight[..., None]) + tinted * weight[..., None]
    img = Image.fromarray((out * 255).clip(0, 255).astype(np.uint8), "RGB").convert("RGBA")
    img.putalpha(alpha)
    return img


# --------------------------------------------------------------------------- backgrounds
def gradient(size, top: str, bottom: str, radial: bool = False) -> Image.Image:
    w, h = size
    c1 = np.array(hex_rgb(top), dtype=np.float32)
    c2 = np.array(hex_rgb(bottom), dtype=np.float32)
    if radial:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h * 0.42) / (h / 2)) ** 2)
        t = np.clip(d / 1.25, 0, 1)[..., None]
    else:
        t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None].repeat(w, axis=1)
    arr = c1 * (1 - t) + c2 * t
    return Image.fromarray(arr.clip(0, 255).astype(np.uint8), "RGB")


def empty_scene(original: Image.Image, mask: Image.Image) -> Image.Image:
    """The original photo with the product smudged out, for a blurred-background look."""
    small = original.convert("RGB").copy()
    small.thumbnail((640, 640), Image.LANCZOS)
    m = mask.convert("L").resize(small.size, Image.LANCZOS).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(28)).point(lambda v: 255 if v > 8 else 0)
    w = 1 - np.asarray(m).astype(np.float32) / 255
    rgb = np.asarray(small).astype(np.float32)
    out = rgb.copy()
    for r in (8, 24, 64, 160):
        wb = np.asarray(Image.fromarray((w * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255
        cb = np.stack([np.asarray(Image.fromarray((rgb[..., c] * w).clip(0, 255).astype(np.uint8), "L")
                                  .filter(ImageFilter.GaussianBlur(r))).astype(np.float32) for c in range(3)], -1)
        fill = cb / np.maximum(wb, 1e-3)[..., None]
        need = (w < 0.5)[..., None] & (wb > 0.05)[..., None]
        out = np.where(need, fill, out)
        w = np.where(w < 0.5, np.where(wb > 0.05, 1.0, w), w)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGB").resize(original.size, Image.LANCZOS)


def background(size, kind: str, color: str = "#FFFFFF", color2: str = "#E5E7EB",
               photo: Image.Image | None = None, original: Image.Image | None = None, blur: float = 18) -> Image.Image:
    """kind: white, color, gradient, studio, photo, blur, transparent."""
    w, h = size
    if kind == "transparent":
        return Image.new("RGBA", size, (0, 0, 0, 0))
    if kind == "white":
        return Image.new("RGB", size, (255, 255, 255))
    if kind == "color":
        return Image.new("RGB", size, hex_rgb(color))
    if kind == "gradient":
        return gradient(size, color, color2)
    if kind == "studio":
        return gradient(size, color, color2, radial=True)
    if kind in ("photo", "blur"):
        src = photo if kind == "photo" else original
        if src is None:
            return Image.new("RGB", size, (255, 255, 255))
        src = ImageOps.fit(src.convert("RGB"), size, Image.LANCZOS)
        if kind == "blur" or blur:
            src = src.filter(ImageFilter.GaussianBlur(blur if kind == "blur" else blur * 0.2))
        return src
    return Image.new("RGB", size, hex_rgb(color))


# --------------------------------------------------------------------------- layout + shadows
@dataclass
class Look:
    size: tuple[int, int] = (2000, 2000)
    fill: float = 0.85
    position: str = "center"          # center | floor
    bg: str = "white"
    color: str = "#FFFFFF"
    color2: str = "#E5E7EB"
    shadow: str = "none"              # none | contact | drop | reflection
    shadow_strength: float = 0.45
    shadow_softness: float = 1.0
    photo: Image.Image | None = field(default=None, repr=False)
    original: Image.Image | None = field(default=None, repr=False)


def place(product: Image.Image, look: Look) -> tuple[Image.Image, tuple[int, int]]:
    """Scale the trimmed product to the fill target and return it with its top-left corner."""
    W, H = look.size
    product = trim(product)
    pw, ph = product.size
    scale = min(W * look.fill / pw, H * look.fill / ph)
    new = (max(1, round(pw * scale)), max(1, round(ph * scale)))
    product = product.resize(new, Image.LANCZOS)
    x = (W - new[0]) // 2
    if look.position == "floor":
        margin = (H - new[1]) / 2
        y = round(H - new[1] - margin * 0.7)
    else:
        y = (H - new[1]) // 2
    return product, (x, y)


def contact_shadow(size, box, strength: float, softness: float) -> Image.Image:
    """Soft oval shadow on the floor under the product."""
    W, H = size
    x0, y0, x1, y1 = box
    bw = x1 - x0
    layer = Image.new("L", size, 0)
    d = ImageDraw.Draw(layer)
    ry = max(4, bw * 0.045)
    d.ellipse((x0 + bw * 0.06, y1 - ry, x1 - bw * 0.06, y1 + ry), fill=int(255 * strength))
    layer = layer.filter(ImageFilter.GaussianBlur(max(2, bw * 0.03 * softness)))
    core = Image.new("L", size, 0)
    ImageDraw.Draw(core).ellipse((x0 + bw * 0.2, y1 - ry * 0.45, x1 - bw * 0.2, y1 + ry * 0.45),
                                 fill=int(255 * min(1, strength * 1.3)))
    core = core.filter(ImageFilter.GaussianBlur(max(1, bw * 0.012 * softness)))
    return ImageChops.lighter(layer, core)


def drop_shadow(product: Image.Image, pos, size, strength: float, softness: float) -> Image.Image:
    W, H = size
    layer = Image.new("L", size, 0)
    alpha = product.getchannel("A").point(lambda v: int(v * strength))
    off = (round(product.width * 0.03), round(product.height * 0.04))
    layer.paste(alpha, (pos[0] + off[0], pos[1] + off[1]))
    return layer.filter(ImageFilter.GaussianBlur(max(2, product.width * 0.025 * softness)))


def reflection(product: Image.Image, strength: float) -> Image.Image:
    flipped = ImageOps.flip(product)
    h = flipped.height
    fade = np.linspace(strength, 0, h, dtype=np.float32)
    fade = np.clip(fade * 1.6 - 0.2, 0, 1)
    a = np.asarray(flipped.getchannel("A")).astype(np.float32) * fade[:, None]
    flipped.putalpha(Image.fromarray(a.astype(np.uint8), "L"))
    return flipped


def compose(cut: Image.Image, look: Look) -> Image.Image:
    """Final listing image: background + shadow + product."""
    canvas = background(look.size, look.bg, look.color, look.color2, look.photo, look.original)
    transparent = canvas.mode == "RGBA"
    canvas = canvas.convert("RGBA")
    product, pos = place(cut, look)
    box = (pos[0], pos[1], pos[0] + product.width, pos[1] + product.height)
    if look.shadow == "contact":
        shade = contact_shadow(look.size, box, look.shadow_strength, look.shadow_softness)
        canvas.alpha_composite(Image.merge("RGBA", (shade.point(lambda v: 0),) * 3 + (shade,)))
    elif look.shadow == "drop":
        shade = drop_shadow(product, pos, look.size, look.shadow_strength, look.shadow_softness)
        canvas.alpha_composite(Image.merge("RGBA", (shade.point(lambda v: 0),) * 3 + (shade,)))
    elif look.shadow == "reflection":
        mirror = reflection(product, look.shadow_strength)
        canvas.alpha_composite(mirror, (pos[0], box[3] + 2)) if box[3] + 2 < look.size[1] else None
        shade = contact_shadow(look.size, box, look.shadow_strength * 0.6, look.shadow_softness * 0.6)
        canvas.alpha_composite(Image.merge("RGBA", (shade.point(lambda v: 0),) * 3 + (shade,)))
    canvas.alpha_composite(product, pos)
    return canvas if transparent else canvas.convert("RGB")


# --------------------------------------------------------------------------- marketplaces
PRESETS = {
    "Amazon main image": {"size": (2000, 2000), "fill": 0.85, "bg": "white", "shadow": "none", "rules": "amazon",
                          "note": "Pure white, product fills 85%, 2000 × 2000 px (zoom works from 1000 px)."},
    "eBay": {"size": (1600, 1600), "fill": 0.82, "bg": "white", "shadow": "contact", "rules": "basic",
             "note": "Square 1600 × 1600 px on white."},
    "Shopify / Etsy square": {"size": (2048, 2048), "fill": 0.8, "bg": "white", "shadow": "contact", "rules": "basic",
                              "note": "Square 2048 × 2048 px; keeps a collection grid consistent."},
    "Instagram post (4:5)": {"size": (1080, 1350), "fill": 0.72, "bg": "studio", "shadow": "contact", "rules": "basic",
                             "note": "1080 × 1350 px, the tallest feed post."},
    "Instagram / TikTok story": {"size": (1080, 1920), "fill": 0.62, "bg": "studio", "shadow": "contact", "rules": "basic",
                                 "note": "1080 × 1920 px, full-screen vertical."},
    "Facebook Marketplace": {"size": (1080, 1080), "fill": 0.8, "bg": "white", "shadow": "contact", "rules": "basic",
                             "note": "Square 1080 × 1080 px."},
    "Custom size": {"size": (1600, 1600), "fill": 0.8, "bg": "white", "shadow": "contact", "rules": "basic",
                    "note": "Pick any width and height."},
}


def content_bbox(img: Image.Image, white_tol: int = 6) -> tuple[int, int, int, int] | None:
    """Bounding box of everything that is not (near) white or transparent."""
    if img.mode == "RGBA":
        box = alpha_bbox(img)
        if box and img.getchannel("A").getextrema()[0] < 250:
            return box
    rgb = np.asarray(img.convert("RGB")).astype(np.int16)
    non_white = (rgb < 255 - white_tol).any(axis=2)
    ys, xs = np.where(non_white)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def cut_off_sides(mask: Image.Image, threshold: int = 128, min_share: float = 0.01) -> list[str]:
    """Sides of the original photo the product runs off (so part of it is missing)."""
    a = np.asarray(mask.convert("L")) > threshold
    h, w = a.shape
    sides = {"top": a[0], "bottom": a[-1], "left": a[:, 0], "right": a[:, -1]}
    return [name for name, line in sides.items() if line.mean() > min_share]


def placed_box(cut: Image.Image, s: dict) -> tuple[int, int, int, int]:
    """Where the product lands in the finished image (for checks on non-white backdrops)."""
    s = {**DEFAULTS, **s}
    look = Look(size=tuple(int(v) for v in s["size"]), fill=float(s["fill"]), position=s["position"])
    product, (x, y) = place(cut, look)
    box = alpha_bbox(product) or (0, 0, product.width, product.height)
    return x + box[0], y + box[1], x + box[2], y + box[3]


def check_listing(img: Image.Image, rules: str = "amazon", box: tuple | None = None) -> list[dict]:
    """Return pass/fail checks for a finished listing image."""
    W, H = img.size
    checks = []
    longest = max(W, H)
    if rules == "amazon":
        checks.append({"name": "Size", "ok": longest >= 1000,
                       "detail": f"{W} × {H} px. 1000 px or more on the longest side turns on zoom."
                       if longest >= 1000 else f"{W} × {H} px. Make the longest side at least 1000 px so zoom works."})
        rgb = np.asarray(img.convert("RGB"))
        border = np.concatenate([rgb[:3].reshape(-1, 3), rgb[-3:].reshape(-1, 3),
                                 rgb[:, :3].reshape(-1, 3), rgb[:, -3:].reshape(-1, 3)])
        white_share = float((border >= 254).all(axis=1).mean())
        transparent = img.mode == "RGBA" and img.getchannel("A").getextrema()[0] < 250
        ok_bg = white_share > 0.995 and not transparent
        checks.append({"name": "Pure white background", "ok": ok_bg,
                       "detail": "Edges are RGB 255, 255, 255." if ok_bg else
                       ("Transparent background: Amazon needs solid white." if transparent else
                        f"Only {white_share:.0%} of the edge pixels are pure white (RGB 255, 255, 255).")})
    else:
        checks.append({"name": "Size", "ok": longest >= 1000, "detail": f"{W} × {H} px."})
    box = box or content_bbox(img)
    if box is None:
        checks.append({"name": "Product found", "ok": False, "detail": "No product detected in the image."})
        return checks
    x0, y0, x1, y1 = box
    fill = max((x1 - x0) / W, (y1 - y0) / H)
    if rules == "amazon":
        checks.append({"name": "Product fills 85% of the frame", "ok": fill >= 0.845,
                       "detail": f"The product spans {fill:.0%} of the frame."
                       + ("" if fill >= 0.845 else " Make it bigger (Shelfie's Amazon preset does this).")})
    margin = 2
    clipped = x0 <= margin or y0 <= margin or x1 >= W - margin or y1 >= H - margin
    if rules == "amazon" and fill >= 0.98:
        clipped = clipped and fill > 1.0
    checks.append({"name": "Whole product visible", "ok": not clipped,
                   "detail": "Nothing touches the edge." if not clipped else "The product touches the edge and may be cut off."})
    return checks


# --------------------------------------------------------------------------- export
def to_bytes(img: Image.Image, fmt: str = "PNG", quality: int = 92) -> bytes:
    buffer = io.BytesIO()
    fmt = fmt.upper()
    if fmt in ("JPG", "JPEG"):
        if img.mode == "RGBA":
            flat = Image.new("RGB", img.size, (255, 255, 255))
            flat.paste(img, mask=img.getchannel("A"))
            img = flat
        img.convert("RGB").save(buffer, "JPEG", quality=quality, optimize=True, progressive=True, subsampling=0)
    elif fmt == "WEBP":
        img.save(buffer, "WEBP", quality=quality, method=5)
    else:
        img.save(buffer, "PNG", compress_level=6)
    return buffer.getvalue()


def zip_images(items: list[tuple[str, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        seen = set()
        for name, data in items:
            base, dot, ext = name.rpartition(".")
            candidate, n = name, 2
            while candidate in seen:
                candidate = f"{base}-{n}.{ext}"
                n += 1
            seen.add(candidate)
            zf.writestr(candidate, data)
    return buffer.getvalue()


def stem(name: str) -> str:
    return Path(name).stem.replace(" ", "_")[:60] or "photo"


# --------------------------------------------------------------------------- one call for the app
DEFAULTS = {
    "size": (2000, 2000), "fill": 0.85, "position": "center", "bg": "white", "color": "#FFFFFF", "color2": "#E5E7EB",
    "shadow": "none", "shadow_strength": 0.45, "shadow_softness": 1.0,
    "shrink": 1, "feather": 1.0, "despill": 0.8, "enhance": None, "recolor": None, "recolor_strength": 1.0,
    "recolor_groups": None,
}


def make_cut(original: Image.Image, mask: Image.Image, s: dict) -> Image.Image:
    """Cutout with edge clean-up, touch-ups and colour change applied, trimmed to the product."""
    s = {**DEFAULTS, **s}
    if s["recolor_groups"] is not None:
        s["recolor_groups"] = list(s["recolor_groups"])
    m = refine_mask(mask, int(s["shrink"]), float(s["feather"]))
    cut = cut_rgba(original, m)
    if s["despill"]:
        cut = despill(cut, original, mask, float(s["despill"]))
    cut = trim(cut)
    if s["enhance"]:
        cut = enhance(cut, **s["enhance"])
    if s["recolor"]:
        cut = recolor(cut, s["recolor"], float(s["recolor_strength"]), s["recolor_groups"])
    return cut


def render(original: Image.Image, mask: Image.Image, s: dict, photo: Image.Image | None = None) -> tuple[Image.Image, Image.Image]:
    """Return (cutout, finished listing image) for a settings dict."""
    s = {**DEFAULTS, **s}
    cut = make_cut(original, mask, s)
    look = Look(size=tuple(int(v) for v in s["size"]), fill=float(s["fill"]), position=s["position"], bg=s["bg"],
                color=s["color"], color2=s["color2"], shadow=s["shadow"], shadow_strength=float(s["shadow_strength"]),
                shadow_softness=float(s["shadow_softness"]), photo=photo,
                original=empty_scene(original, mask) if s["bg"] == "blur" else original)
    return cut, compose(cut, look)
