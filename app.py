from __future__ import annotations

import base64
import html
import json
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from PIL import Image

import core

try:  # iPhone photos (HEIC)
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIC = True
except Exception:  # pragma: no cover
    HEIC = False

st.set_page_config(page_title="Shelfie · free product-photo studio", page_icon="📸", layout="wide",
                   initial_sidebar_state="collapsed")

ASSETS = Path(__file__).parent / "assets"
IMAGE_TYPES = ["jpg", "jpeg", "png", "webp"] + (["heic", "heif"] if HEIC else [])
MAX_BATCH = 20
MAX_MB = 25

TOOLS = [
    {"id": "studio", "name": "Studio", "num": "01", "desc": "Cut out one product, light it, shadow it and size it for any marketplace."},
    {"id": "batch", "name": "Batch", "num": "02", "desc": "Drop in up to 20 photos and get them back in one matching style, zipped."},
    {"id": "variants", "name": "Color variants", "num": "03", "desc": "Show one product in up to 8 colours without reshooting it."},
    {"id": "checker", "name": "Listing checker", "num": "04", "desc": "Check a finished photo against Amazon's main-image rules and fix it."},
]
TOOL_BY_ID = {t["id"]: t for t in TOOLS}

SWEEPS = {
    "Clay": ("#F6F1EB", "#D9CFC4"), "Mint": ("#EAF7F0", "#B6DEC9"), "Coral": ("#FFE3D8", "#FF9C80"),
    "Sky": ("#EEF4FF", "#BCD0F5"), "Stone": ("#F2F2F0", "#C9C9C4"), "Night": ("#2E3139", "#0E0F11"),
}
BACKDROPS = {"White": "white", "Sweep": "studio", "Colour": "color", "Gradient": "gradient",
             "Blur": "blur", "Photo": "photo", "Transparent": "transparent"}
SHADOWS = {"None": "none", "Contact": "contact", "Drop": "drop", "Reflection": "reflection"}

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=JetBrains+Mono:wght@500;700&family=Inter:wght@400;500;600;700&display=swap');
:root { --coral:#FF5B3A; --coral2:#FF7A5C; --ink:#0E0F11; --panel:#16181B; --line:#2A2D33; --text:#F4EFE9; --soft:#B8B1A8; --muted:#8E8880; --ok:#2BB673; }
html, body, [data-testid="stAppViewContainer"], [data-testid="stMarkdownContainer"] { font-family:Inter, ui-sans-serif, system-ui, sans-serif; }
[data-testid="stAppViewContainer"] { background:radial-gradient(circle at 60% 0%, #1C1E23 0%, #0E0F11 55%); }
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] { display:none !important; }
[data-testid="stHeader"] { background:transparent; height:0; }
[data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu, footer { visibility:hidden; height:0; }
[data-testid="stHeaderActionElements"] { display:none !important; }
.block-container { max-width:1300px; padding-top:0 !important; padding-bottom:3rem; }
[class*="st-key-sticky_"] { position:sticky; top:1rem; z-index:2; }

.sf-nav { display:flex; align-items:center; gap:1.4rem; padding:1.1rem 0; border-bottom:1px solid var(--line); margin-bottom:1.6rem; flex-wrap:wrap;
  font-family:'JetBrains Mono', monospace; font-size:.8rem; letter-spacing:.06em; }
.sf-logo { font-family:'Space Grotesk', sans-serif; font-size:1.4rem; font-weight:700; letter-spacing:-.02em; color:var(--text) !important;
  text-decoration:none !important; display:flex; align-items:center; gap:.6rem; }
.sf-rec { width:11px; height:11px; border-radius:50%; background:#FF4D2E; animation:sfrec 1.4s infinite; }
@keyframes sfrec { 50% { opacity:.25 } }
.sf-tag { color:var(--muted); }
.sf-links { margin-left:auto; display:flex; gap:1.3rem; flex-wrap:wrap; }
.sf-links a { color:var(--soft) !important; text-decoration:none !important; }
.sf-links a:hover, .sf-links a.on { color:var(--coral2) !important; }

.sf-kicker { font-family:'JetBrains Mono', monospace; font-size:.75rem; letter-spacing:.14em; color:var(--coral2); margin-bottom:1rem; }
h1.sf-h1, .sf-h1 { font-family:'Space Grotesk', sans-serif !important; font-size:clamp(2.6rem,5.4vw,4.3rem) !important; line-height:.98 !important;
  letter-spacing:-.035em; font-weight:700 !important; color:var(--text) !important; margin:0 0 1.1rem; padding:0 !important; }
.sf-h1 .hl { color:var(--coral) !important; }
h1.sf-tool { font-family:'Space Grotesk', sans-serif !important; font-size:2.4rem !important; letter-spacing:-.03em; font-weight:700 !important; padding:0 !important; margin:0 0 .3rem; }
.sf-lead { font-size:1.08rem; line-height:1.6; color:var(--soft); margin:0 0 1.4rem; max-width:560px; }
.sf-label { font-family:'JetBrains Mono', monospace; font-size:.72rem; letter-spacing:.12em; color:var(--muted); margin:.9rem 0 .35rem; text-transform:uppercase; }
.sf-h2 { font-family:'Space Grotesk', sans-serif; font-size:1.9rem; font-weight:700; letter-spacing:-.025em; color:var(--text); margin:2.6rem 0 .4rem; }
.sf-sub { color:var(--muted); font-size:.95rem; margin-bottom:.8rem; }

.sf-card { background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:1.2rem 1.2rem .4rem; height:100%; }
.sf-num { font-family:'JetBrains Mono', monospace; color:var(--coral2); font-size:.75rem; letter-spacing:.12em; }
.sf-card h3 { font-family:'Space Grotesk', sans-serif; font-size:1.3rem; margin:.4rem 0 .35rem; padding:0; color:var(--text); }
.sf-card p { color:var(--soft); font-size:.93rem; line-height:1.5; min-height:3em; }

.sf-steps { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:1px; background:var(--line); border-radius:12px; overflow:hidden; margin-top:.6rem; }
.sf-steps div { background:#121316; padding:1.2rem; color:#D9D3CB; font-size:.95rem; line-height:1.5; }
.sf-steps b { display:block; font-family:'JetBrains Mono', monospace; color:var(--coral2); font-size:.72rem; letter-spacing:.12em; margin-bottom:.6rem; font-weight:700; }

.sf-checks { display:flex; flex-direction:column; gap:.4rem; margin:.4rem 0 1rem; }
.sf-check { display:flex; gap:.7rem; align-items:flex-start; padding:.6rem .8rem; border-radius:10px; background:var(--panel); border:1px solid var(--line); font-size:.9rem; }
.sf-check .b { font-family:'JetBrains Mono', monospace; font-size:.7rem; font-weight:700; letter-spacing:.08em; padding:.2rem .5rem; border-radius:999px; white-space:nowrap; margin-top:.1rem; }
.sf-check.ok .b { background:#E8F6EC; color:#17663A; }
.sf-check.no .b { background:#FFE4DC; color:#A3311A; }
.sf-check .t { color:var(--text); font-weight:600; }
.sf-check .d { color:var(--soft); font-size:.85rem; }
.sf-hud { display:flex; justify-content:space-between; font-family:'JetBrains Mono', monospace; font-size:.72rem; letter-spacing:.1em; color:var(--soft); margin-bottom:.4rem; }
.sf-hud .r { color:#FF4D2E; }
.sf-ready { display:inline-block; font-family:'JetBrains Mono', monospace; font-size:.72rem; letter-spacing:.08em; background:#E8F6EC; color:#17663A; padding:.3rem .6rem; border-radius:6px; }
.sf-footer { margin-top:3rem; padding-top:1.2rem; border-top:1px solid var(--line); color:var(--muted); font-family:'JetBrains Mono', monospace; font-size:.72rem; letter-spacing:.05em; line-height:1.7; }
.sf-footer a { color:var(--soft) !important; }
[data-testid="stImage"] img { border-radius:8px; }
.stButton button, .stDownloadButton button { border-radius:999px; font-weight:600; min-height:2.8rem; }
[data-testid="stFileUploaderDropzone"] { background:var(--panel); border:1.5px dashed #3A3D44; border-radius:14px; }
</style>
""",
    unsafe_allow_html=True,
)


# --------------------------------------------------------------------------- routing
def current_tool() -> str | None:
    tool = st.query_params.get("tool")
    return tool if tool in TOOL_BY_ID else None


def open_tool(tool_id: str, sample: bool = False) -> None:
    st.query_params["tool"] = tool_id
    if sample:
        st.session_state[f"{tool_id}_sample"] = True


def header(active: str | None) -> None:
    links = "".join(f'<a href="?tool={t["id"]}" target="_self" class="{"on" if t["id"] == active else ""}">{t["name"].upper()}</a>'
                    for t in TOOLS)
    st.markdown(
        f"""
<div class="sf-nav">
  <a class="sf-logo" href="?" target="_self"><span class="sf-rec"></span>shelfie</a>
  <span class="sf-tag">FREE PRODUCT-PHOTO STUDIO</span>
  <span class="sf-links">{links}</span>
</div>""",
        unsafe_allow_html=True,
    )


def footer() -> None:
    st.markdown(
        '<div class="sf-footer">SHELFIE · DEVELOPED BY OSAYD JAHANZEB · FREE, NO SIGN-UP, NO WATERMARK<br>'
        "Photos are processed in memory and never saved. Cutouts use the open IS-Net model. "
        'Sample photo by C D-X on <a href="https://unsplash.com/photos/PDX_a_82obo" target="_blank">Unsplash</a>.</div>',
        unsafe_allow_html=True,
    )


def label(text: str) -> None:
    st.markdown(f'<div class="sf-label">{html.escape(text)}</div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- engine (cached)
@st.cache_resource(show_spinner=False)
def model_session():
    return core.load_session(core.model_path())


def ensure_model() -> bool:
    path = core.model_path()
    if path.exists() and path.stat().st_size > 10_000_000:
        return True
    bar = st.progress(0.0, text="Getting the cutout model ready (first visit only, about 170 MB)…")
    try:
        core.ensure_model(lambda p: bar.progress(p, text=f"Getting the cutout model ready (first visit only)… {p:.0%}"))
    except Exception as exc:  # network trouble on the host
        bar.empty()
        st.error(f"The cutout model could not be downloaded right now ({exc}). Please try again in a minute.")
        return False
    bar.empty()
    return True


@st.cache_data(show_spinner=False, max_entries=24)
def original_image(data: bytes) -> Image.Image:
    return core.load_image(data)


@st.cache_data(show_spinner=False, max_entries=24)
def mask_image(data: bytes) -> Image.Image:
    img = original_image(data)
    mask = core.mask_from_alpha(img)
    return mask if mask is not None else core.predict_mask_precise(model_session(), img)


def needs_model(data: bytes) -> bool:
    return core.mask_from_alpha(original_image(data)) is None


@st.cache_data(show_spinner=False, max_entries=8)
def rendered(data: bytes, settings: str, photo: bytes | None = None):
    s = json.loads(settings)
    ph = core.load_image(photo) if photo else None
    return core.render(original_image(data), mask_image(data), s, ph)


@st.cache_data(show_spinner=False, max_entries=8)
def encoded(data: bytes, settings: str, photo: bytes | None, fmt: str) -> bytes:
    return core.to_bytes(rendered(data, settings, photo)[1], fmt)


@st.cache_data(show_spinner=False, max_entries=8)
def cut_png(data: bytes, settings: str) -> bytes:
    return core.to_bytes(rendered(data, settings, None)[0], "PNG")


@st.cache_data(show_spinner=False, max_entries=8)
def colour_groups(data: bytes, settings: str) -> dict:
    s = json.loads(settings)
    s.pop("recolor", None)
    s.pop("recolor_groups", None)
    g = core.material_groups(core.make_cut(original_image(data), mask_image(data), s))
    return {k: v for k, v in g.items() if k != "maps"}


def group_picker(prefix: str, data: bytes, settings: dict) -> list[int]:
    """Swatches of the product's colour groups; the user ticks which ones change colour."""
    g = colour_groups(data, json.dumps(settings, sort_keys=True))
    def shade(hexc: str) -> str:
        r, gg, b = (int(hexc[j:j + 2], 16) for j in (1, 3, 5))
        l = (0.299 * r + 0.587 * gg + 0.114 * b) / 255
        return "deep" if l < 0.1 else "mid" if l < 0.35 else "light"
    labels = []
    for i, (n, sh, c) in enumerate(zip(g["names"], g["shares"], g["colors"])):
        name = f"{n} ({shade(c)})" if g["names"].count(n) > 1 else n
        lab = f"{name} · {sh:.0%}"
        labels.append(lab if lab not in labels else f"{lab} #{i + 1}")
    swatches = "".join(
        f'<span style="display:inline-flex;align-items:center;gap:.4rem;margin:0 .9rem .3rem 0;font-size:.85rem;color:#D9D3CB">'
        f'<span style="width:16px;height:16px;border-radius:4px;background:{c};border:1px solid #555"></span>{html.escape(l)}</span>'
        for c, l in zip(g["colors"], labels))
    st.markdown(f'<div class="sf-label">Parts to recolour</div><div>{swatches}</div>', unsafe_allow_html=True)
    picked = st.pills("Parts to recolour", labels, selection_mode="multi", default=[labels[i] for i in g["auto"]],
                      key=f"{prefix}_groups_{'_'.join(labels)}", label_visibility="collapsed") or []
    st.caption("Shelfie picks the product's main colour. Tap to add or remove parts, like a label or a strap.")
    return [labels.index(p) for p in picked]


def checker_board(rgba: Image.Image) -> Image.Image:
    """Show transparency on a light checkerboard."""
    img = rgba.copy()
    img.thumbnail((1200, 1200))
    tile = 16
    board = Image.new("RGB", img.size, (236, 236, 236))
    dark = Image.new("RGB", (tile, tile), (214, 214, 214))
    for y in range(0, img.height, tile):
        for x in range((y // tile % 2) * tile, img.width, tile * 2):
            board.paste(dark, (x, y))
    board.paste(img, mask=img.getchannel("A"))
    return board


def preview(img: Image.Image, side: int = 1300) -> Image.Image:
    if img.mode == "RGBA" and img.getchannel("A").getextrema()[0] < 250:
        return checker_board(img)
    small = img.copy()
    small.thumbnail((side, side))
    return small


def read_upload(upload) -> bytes | None:
    if upload is None:
        return None
    data = upload.getvalue()
    if len(data) > MAX_MB * 1024 * 1024:
        st.error(f"{upload.name} is larger than {MAX_MB} MB.")
        return None
    try:
        original_image(data)
    except Exception:
        st.error(f"{upload.name} isn't an image Shelfie can open. Try a JPG, PNG, WEBP or HEIC photo.")
        return None
    return data


def sample_bytes() -> bytes:
    return (ASSETS / "sample.jpg").read_bytes()


def get_cutout(data: bytes) -> bool:
    if needs_model(data):
        if not ensure_model():
            return False
        with st.spinner("Cutting out the product (three passes for clean edges)…"):
            mask_image(data)
    return True


def show_checks(checks: list[dict]) -> None:
    rows = "".join(
        f'<div class="sf-check {"ok" if c["ok"] else "no"}"><span class="b">{"PASS" if c["ok"] else "FIX"}</span>'
        f'<div><div class="t">{html.escape(c["name"])}</div><div class="d">{html.escape(c["detail"])}</div></div></div>'
        for c in checks)
    st.markdown(f'<div class="sf-checks">{rows}</div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- shared controls
def look_controls(prefix: str, full: bool = True) -> tuple[dict, str, bytes | None]:
    """Widgets for the format, backdrop and shadow. Returns (settings, rules, backdrop photo)."""
    label("Made for")
    preset_name = st.selectbox("Made for", list(core.PRESETS), key=f"{prefix}_preset", label_visibility="collapsed")
    p = core.PRESETS[preset_name]
    st.caption(p["note"])
    k = f"{prefix}_{preset_name}"          # widget keys per preset, so each preset starts from its own defaults
    size = p["size"]
    if preset_name == "Custom size":
        c1, c2 = st.columns(2)
        w = c1.number_input("Width (px)", 200, 6000, 1600, 50, key=f"{k}_w")
        h = c2.number_input("Height (px)", 200, 6000, 1600, 50, key=f"{k}_h")
        size = (int(w), int(h))

    label("Backdrop")
    default_bg = {"white": "White", "studio": "Sweep"}.get(p["bg"], "White")
    bg_name = st.pills("Backdrop", list(BACKDROPS), default=default_bg, key=f"{k}_bg", label_visibility="collapsed") or default_bg
    bg = BACKDROPS[bg_name]
    color, color2, photo = "#FFFFFF", "#E5E7EB", None
    if bg == "studio":
        sweep = st.pills("Sweep colour", list(SWEEPS), default="Clay", key=f"{k}_sweep", label_visibility="collapsed") or "Clay"
        color, color2 = SWEEPS[sweep]
    elif bg == "color":
        color = st.color_picker("Colour", "#F3EEE8", key=f"{k}_color")
    elif bg == "gradient":
        c1, c2 = st.columns(2)
        color = c1.color_picker("Top", "#FFE3D8", key=f"{k}_g1")
        color2 = c2.color_picker("Bottom", "#FF8A6B", key=f"{k}_g2")
    elif bg == "photo":
        up = st.file_uploader("Backdrop photo", type=IMAGE_TYPES, key=f"{k}_photo")
        photo = read_upload(up)
        if photo is None:
            st.caption("Upload a photo to use as the backdrop. White is used until then.")
    if p["rules"] == "amazon" and bg != "white":
        st.warning("Amazon's main image has to be pure white. Other backdrops are fine for the extra photos.")

    label("Size in frame")
    c1, c2 = st.columns([2, 1])
    fill = c1.slider("Product fills", 40, 95, int(p["fill"] * 100), format="%d%%", key=f"{k}_fill")
    position = c2.radio("Sits", ["Centre", "On the floor"], key=f"{k}_pos", horizontal=False)

    label("Shadow")
    default_shadow = {"none": "None", "contact": "Contact"}.get(p["shadow"], "None")
    if bg == "transparent":
        default_shadow = "None"
    shadow_name = st.pills("Shadow", list(SHADOWS), default=default_shadow, key=f"{k}_shadow", label_visibility="collapsed") or "None"
    strength, softness = 45, 1.0
    if shadow_name != "None":
        c1, c2 = st.columns(2)
        strength = c1.slider("Strength", 5, 100, 45, format="%d%%", key=f"{k}_ss")
        softness = c2.slider("Softness", 0.3, 3.0, 1.0, 0.1, key=f"{k}_sf")

    settings = {"size": list(size), "fill": fill / 100, "position": "floor" if position == "On the floor" else "center",
                "bg": "white" if bg == "photo" and photo is None else bg, "color": color, "color2": color2,
                "shadow": SHADOWS[shadow_name], "shadow_strength": strength / 100, "shadow_softness": softness}

    if full:
        with st.expander("Edges"):
            c1, c2, c3 = st.columns(3)
            settings["shrink"] = c1.slider("Tighten", 0, 4, 1, key=f"{prefix}_shrink", help="Pulls the edge in to remove a halo.")
            settings["feather"] = c2.slider("Soften", 0.0, 3.0, 1.0, 0.1, key=f"{prefix}_feather")
            settings["despill"] = c3.slider("Remove colour cast", 0, 100, 80, format="%d%%", key=f"{prefix}_despill",
                                            help="Takes the old background's colour off the product's edges.") / 100
    return settings, p["rules"], photo


def touchup_controls(prefix: str, data: bytes, settings: dict) -> dict:
    out: dict = {}
    with st.expander("Touch-up"):
        auto = st.toggle("Auto touch-up", key=f"{prefix}_auto", help="Balances brightness, contrast and colour on the product only.")
        base = core.auto_enhance(core.cut_rgba(original_image(data), mask_image(data), clean_edges=False)) if auto else \
            {"brightness": 1.0, "contrast": 1.0, "saturation": 1.0, "warmth": 0.0, "sharpness": 1.0}
        sig = f"{prefix}_{int(auto)}"
        c1, c2 = st.columns(2)
        e = {
            "brightness": c1.slider("Brightness", 0.6, 1.6, float(base["brightness"]), 0.01, key=f"{sig}_br"),
            "contrast": c2.slider("Contrast", 0.6, 1.6, float(base["contrast"]), 0.01, key=f"{sig}_co"),
            "saturation": c1.slider("Colour", 0.0, 2.0, float(base["saturation"]), 0.01, key=f"{sig}_sa"),
            "warmth": c2.slider("Warmth", -1.0, 1.0, float(base["warmth"]), 0.01, key=f"{sig}_wa"),
            "sharpness": c1.slider("Sharpness", 0.0, 3.0, float(base["sharpness"]), 0.05, key=f"{sig}_sh"),
        }
        if any(abs(e[n] - (0.0 if n == "warmth" else 1.0)) > 1e-3 for n in e):
            out["enhance"] = e
    with st.expander("Change the product's colour"):
        if st.toggle("Recolour", key=f"{prefix}_rc"):
            c1, c2 = st.columns(2)
            out["recolor"] = c1.color_picker("New colour", "#D93A2B", key=f"{prefix}_rcc")
            out["recolor_strength"] = c2.slider("Strength", 10, 100, 100, format="%d%%", key=f"{prefix}_rcs") / 100
            out["recolor_groups"] = group_picker(prefix, data, {**settings, **{k: v for k, v in out.items() if k == "enhance"}})
    return out


# --------------------------------------------------------------------------- home
def hero_html() -> str:
    raw = base64.b64encode((ASSETS / "hero_raw.jpg").read_bytes()).decode()
    cut = base64.b64encode((ASSETS / "hero_cut.png").read_bytes()).decode()
    return """
<!doctype html><html><head>
<link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box} body{margin:0;padding:18px 22px 26px;background:transparent;font-family:'JetBrains Mono',monospace;color:#F4EFE9}
.stage{perspective:1300px}
.vf{position:relative;aspect-ratio:1.22;border-radius:8px;transform-style:preserve-3d;transition:transform .25s ease-out;transform:rotateX(5deg) rotateY(-9deg);
  box-shadow:0 50px 90px rgba(0,0,0,.6),0 0 0 1px #2A2D33;user-select:none;-webkit-user-select:none;touch-action:none;cursor:ew-resize}
.layer{position:absolute;inset:0;border-radius:8px;overflow:hidden}
.raw img{width:100%;height:100%;object-fit:cover;display:block}
.after{background:radial-gradient(circle at 50% 38%,#F6F1EB 0%,#D9CFC4 78%);clip-path:inset(0 0 0 45%)}
.after .shadow{position:absolute;left:50%;bottom:11%;width:46%;height:6%;margin-left:-23%;border-radius:50%;background:radial-gradient(closest-side,rgba(0,0,0,.42),transparent);filter:blur(3px)}
.after img{position:absolute;left:50%;bottom:14%;height:66%;transform:translateX(-50%);animation:turn 5s ease-in-out infinite;filter:drop-shadow(-6px 20px 16px rgba(0,0,0,.25))}
@keyframes turn{0%,100%{transform:translateX(-50%) rotateY(-16deg)}50%{transform:translateX(-50%) rotateY(16deg)}}
.grid{position:absolute;inset:0;pointer-events:none;background-image:linear-gradient(rgba(255,255,255,.14) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.14) 1px,transparent 1px);background-size:33.33% 33.33%}
.br{position:absolute;inset:-14px;pointer-events:none;transform:translateZ(50px)}
.br i{position:absolute;width:30px;height:30px;border:0 solid #F4EFE9}
.br .a{left:0;top:0;border-left-width:3px;border-top-width:3px}.br .b{right:0;top:0;border-right-width:3px;border-top-width:3px}
.br .c{left:0;bottom:0;border-left-width:3px;border-bottom-width:3px}.br .d{right:0;bottom:0;border-right-width:3px;border-bottom-width:3px}
.hud{position:absolute;left:12px;right:12px;top:12px;display:flex;justify-content:space-between;font-size:11px;letter-spacing:.1em;transform:translateZ(70px);pointer-events:none}
.hud span{background:rgba(14,15,17,.75);padding:6px 9px;border-radius:4px}
.dot{color:#FF4D2E;animation:rec 1.4s infinite}@keyframes rec{50%{opacity:.25}}
.tag{position:absolute;bottom:12px;padding:7px 10px;border-radius:4px;font-size:11px;letter-spacing:.08em;transform:translateZ(70px);pointer-events:none}
.t1{left:12px;background:rgba(0,0,0,.6)}.t2{right:12px;background:#E8F6EC;color:#17663A}
.line{position:absolute;top:0;bottom:0;left:45%;width:2px;margin-left:-1px;background:#FF5B3A;transform:translateZ(30px);pointer-events:none}
.knob{position:absolute;top:50%;left:50%;width:42px;height:42px;margin:-21px 0 0 -21px;border-radius:50%;background:#FF5B3A;border:4px solid #F4EFE9;
  box-shadow:0 8px 20px rgba(255,91,58,.45)}
input{position:absolute;inset:0;width:100%;height:100%;opacity:0;margin:0;cursor:ew-resize;z-index:5}
.hint{text-align:center;margin-top:18px;font-size:11px;letter-spacing:.1em;color:#8E8880}
</style></head><body>
<div class="stage" id="stage"><div class="vf" id="vf">
 <div class="layer raw"><img src="data:image/jpeg;base64,RAW" alt="Original phone photo"></div>
 <div class="layer after" id="after"><div class="shadow"></div><img src="data:image/png;base64,CUT" alt="Shelfie result"></div>
 <div class="layer grid"></div>
 <div class="line" id="line"><div class="knob"></div></div>
 <div class="br"><i class="a"></i><i class="b"></i><i class="c"></i><i class="d"></i></div>
 <div class="hud"><span><b class="dot">●</b> RAW → STUDIO</span><span id="mode">CLAY SWEEP · FILL 76%</span></div>
 <div class="tag t1">RAW · PHONE PHOTO</div><div class="tag t2">✓ READY TO LIST</div>
 <input type="range" min="0" max="100" value="45" step="0.5" id="s" aria-label="Drag to compare the raw photo with the Shelfie result">
</div></div>
<div class="hint">DRAG TO COMPARE · MOVE THE MOUSE TO TILT</div>
<script>
const s=document.getElementById('s'),a=document.getElementById('after'),l=document.getElementById('line'),vf=document.getElementById('vf'),st=document.getElementById('stage');
function set(v){v=Math.max(0,Math.min(100,v));a.style.clipPath='inset(0 0 0 '+v+'%)';l.style.left=v+'%';}
s.addEventListener('input',()=>set(+s.value));
st.addEventListener('mousemove',e=>{const r=st.getBoundingClientRect();const x=(e.clientX-r.left)/r.width-.5,y=(e.clientY-r.top)/r.height-.5;
  vf.style.transform='rotateX('+(-y*16).toFixed(1)+'deg) rotateY('+(x*24).toFixed(1)+'deg)';});
st.addEventListener('mouseleave',()=>{vf.style.transform='rotateX(5deg) rotateY(-9deg)';});
let t0=null;function intro(ts){if(t0===null)t0=ts;const p=Math.min((ts-t0)/1100,1),e=1-Math.pow(1-p,3);const v=88+(45-88)*e;s.value=v;set(v);if(p<1)requestAnimationFrame(intro);}
set(88);setTimeout(()=>requestAnimationFrame(intro),400);
</script></body></html>""".replace("RAW", raw, 1).replace("CUT", cut, 1)


def render_home() -> None:
    left, right = st.columns([1, 1.15], gap="large")
    with left:
        st.markdown(
            """
<div style="padding-top:1.6rem">
<div class="sf-kicker">NO SIGN-UP · NO WATERMARK · FULL RESOLUTION</div>
<h1 class="sf-h1">Point. Shoot.<br><span class="hl">Shelf it.</span></h1>
<p class="sf-lead">Turn a phone photo into a listing photo. Shelfie cuts the product out, cleans the edges, adds a studio backdrop and shadow, and sizes it for Amazon, Etsy, Shopify, eBay or Instagram. Free, in your browser.</p>
</div>""",
            unsafe_allow_html=True,
        )
        b1, b2 = st.columns(2)
        b1.button("Open the studio", type="primary", use_container_width=True, on_click=open_tool, args=("studio",))
        b2.button("Try a sample photo", use_container_width=True, on_click=open_tool, args=("studio", True))
    with right:
        components.html(hero_html(), height=520)

    st.markdown('<div class="sf-h2">Four tools, one studio</div><div class="sf-sub">Everything paid photo apps charge for, free.</div>',
                unsafe_allow_html=True)
    cols = st.columns(4)
    for col, t in zip(cols, TOOLS):
        with col:
            st.markdown(f'<div class="sf-card"><div class="sf-num">{t["num"]}</div><h3>{t["name"]}</h3><p>{t["desc"]}</p></div>',
                        unsafe_allow_html=True)
            st.button(f"Open {t['name'].lower()}", key=f"open_{t['id']}", use_container_width=True, on_click=open_tool, args=(t["id"],))

    st.markdown('<div class="sf-h2">How it works</div>', unsafe_allow_html=True)
    st.markdown(
        """<div class="sf-steps">
<div><b>01 · CUT</b>An AI model finds the product and removes the background, then cleans the edges and the old colour cast.</div>
<div><b>02 · STAGE</b>Pick white, a studio sweep, a colour, a gradient, your own photo or a blurred original. Add a soft shadow or reflection.</div>
<div><b>03 · FRAME</b>One click sizes and centres it for each marketplace, or for all of them at once.</div>
<div><b>04 · CHECK</b>Every photo is checked against the listing rules before you download it.</div>
</div>""",
        unsafe_allow_html=True,
    )


def tool_header(tool: dict, lead: str) -> None:
    st.markdown(f'<div class="sf-kicker">{tool["num"]} · {tool["name"].upper()}</div><h1 class="sf-tool">{tool["name"]}</h1>'
                f'<p class="sf-lead">{lead}</p>', unsafe_allow_html=True)


def single_upload(tool_id: str) -> tuple[bytes | None, str]:
    up = st.file_uploader("Product photo", type=IMAGE_TYPES, key=f"{tool_id}_upload",
                          help="A phone photo is fine. JPG, PNG, WEBP" + (" or HEIC" if HEIC else "") + f", up to {MAX_MB} MB.")
    if up is not None:
        st.session_state[f"{tool_id}_sample"] = False
        return read_upload(up), up.name
    if st.session_state.get(f"{tool_id}_sample"):
        st.caption("Using the sample photo. Upload your own to replace it.")
        return sample_bytes(), "headphones.jpg"
    st.button("No photo handy? Use the sample", key=f"{tool_id}_use_sample",
              on_click=lambda: st.session_state.update({f"{tool_id}_sample": True}))
    return None, ""


# --------------------------------------------------------------------------- studio
def tool_studio() -> None:
    tool_header(TOOL_BY_ID["studio"], "Upload one product photo. Change anything on the left and the photo on the right updates.")
    data, name = single_upload("studio")
    if data is None or not get_cutout(data):
        return
    left, right = st.columns([1, 1.25], gap="large")
    with left:
        settings, rules, photo = look_controls("studio")
        settings.update(touchup_controls("studio", data, settings))
    key = json.dumps(settings, sort_keys=True)
    with st.spinner("Rendering…"):
        cut, final = rendered(data, key, photo)
    with right:
        with st.container(key="sticky_studio"):
            view = st.pills("View", ["Result", "Cutout", "Original"], default="Result", key="studio_view",
                            label_visibility="collapsed") or "Result"
            w, h = final.size
            st.markdown(f'<div class="sf-hud"><span><span class="r">●</span> {w} × {h} PX</span>'
                        f'<span>{html.escape(st.session_state.get("studio_preset", "Amazon main image")).upper()}</span></div>',
                        unsafe_allow_html=True)
            shown = {"Result": final, "Cutout": cut, "Original": original_image(data)}[view]
            st.image(preview(shown), use_container_width=True)
            checks = core.check_listing(final, rules, core.placed_box(cut, settings))
            sides = core.cut_off_sides(mask_image(data))
            checks.append({"name": "Whole product in your photo", "ok": not sides,
                           "detail": "The product is fully inside the photo you uploaded." if not sides else
                           f"The product runs off the {' and '.join(sides)} edge of your photo, so that part is missing. "
                           "Reshoot with a little space around it."})
            show_checks(checks)

            base = core.stem(name)
            fmt = st.pills("Format", ["PNG", "JPG", "WEBP"], default="PNG", key="studio_fmt", label_visibility="collapsed") or "PNG"
            if fmt == "JPG" and settings["bg"] == "transparent":
                st.caption("JPG can't be transparent, so the background becomes white.")
            mime = {"PNG": "image/png", "JPG": "image/jpeg", "WEBP": "image/webp"}[fmt]
            d1, d2 = st.columns(2)
            d1.download_button(f"Download {fmt}", encoded(data, key, photo, fmt), f"{base}_shelfie.{fmt.lower()}", mime,
                               type="primary", use_container_width=True, key="studio_dl")
            d2.download_button("Cutout only (PNG)", cut_png(data, key), f"{base}_cutout.png", "image/png",
                               use_container_width=True, key="studio_dl_cut")
            if st.button("Make it for every marketplace (ZIP)", use_container_width=True, key="studio_all"):
                with st.spinner("Making one photo per marketplace…"):
                    st.session_state["studio_zip"] = (key, every_marketplace(data, settings, photo, base))
            z = st.session_state.get("studio_zip")
            if z and z[0] == key:
                st.download_button("Download the ZIP", z[1], f"{base}_all_marketplaces.zip", "application/zip",
                                   type="primary", use_container_width=True, key="studio_zip_dl")


def every_marketplace(data: bytes, settings: dict, photo: bytes | None, base: str) -> bytes:
    items = []
    for name, p in core.PRESETS.items():
        if name == "Custom size":
            continue
        s = {**settings, "size": list(p["size"]), "fill": p["fill"]}
        if p["rules"] == "amazon":
            s.update(bg="white", shadow="none")
        img = rendered(data, json.dumps(s, sort_keys=True), photo)[1]
        slug = name.lower().replace(" / ", "_").replace(" ", "_").replace("(", "").replace(")", "").replace(":", "x")
        items.append((f"{base}_{slug}.jpg" if p["rules"] == "amazon" else f"{base}_{slug}.png",
                      core.to_bytes(img, "JPG" if p["rules"] == "amazon" else "PNG")))
    return core.zip_images(items)


# --------------------------------------------------------------------------- batch
def tool_batch() -> None:
    tool_header(TOOL_BY_ID["batch"], f"Up to {MAX_BATCH} photos, one look. Every photo is cut out, styled the same way and checked.")
    ups = st.file_uploader("Product photos", type=IMAGE_TYPES, accept_multiple_files=True, key="batch_upload")
    if len(ups or []) > MAX_BATCH:
        st.warning(f"Only the first {MAX_BATCH} photos will be used.")
    ups = (ups or [])[:MAX_BATCH]
    left, right = st.columns([1, 1.6], gap="large")
    with left:
        settings, rules, photo = look_controls("batch", full=False)
        auto = st.toggle("Auto touch-up each photo", key="batch_auto")
        fmt = st.pills("Format", ["JPG", "PNG", "WEBP"], default="JPG", key="batch_fmt") or "JPG"
        run = st.button(f"Process {len(ups)} photo{'s' if len(ups) != 1 else ''}", type="primary", use_container_width=True,
                        disabled=not ups, key="batch_run")
    sig = json.dumps([settings, auto, fmt, [(u.name, u.size) for u in ups]], sort_keys=True)
    if run:
        if not ensure_model():
            return
        results, items = [], []
        bar = st.progress(0.0, text="Starting…")
        for i, up in enumerate(ups):
            bar.progress(i / len(ups), text=f"{i + 1} of {len(ups)} · {up.name}")
            data = read_upload(up)
            if data is None:
                continue
            s = dict(settings)
            if auto:
                s["enhance"] = core.auto_enhance(core.cut_rgba(original_image(data), mask_image(data), clean_edges=False))
            cut, final = core.render(original_image(data), mask_image(data), s, core.load_image(photo) if photo else None)
            out = core.to_bytes(final, fmt)
            name = f"{core.stem(up.name)}_shelfie.{fmt.lower()}"
            items.append((name, out))
            thumb = preview(final, 420)
            checks = core.check_listing(final, rules, core.placed_box(cut, s))
            results.append({"name": name, "thumb": thumb, "ok": all(c["ok"] for c in checks),
                            "fails": [c["name"] for c in checks if not c["ok"]]})
        bar.empty()
        st.session_state["batch_result"] = {"sig": sig, "results": results, "zip": core.zip_images(items)}
    res = st.session_state.get("batch_result")
    with right:
        if not res:
            st.markdown('<div class="sf-card" style="min-height:260px;display:grid;place-items:center;text-align:center">'
                        '<p>Add photos, choose a look, then press Process.<br>Results show up here.</p></div>', unsafe_allow_html=True)
            return
        if res["sig"] != sig:
            st.caption("Settings changed since the last run. Press Process to update.")
        good = sum(r["ok"] for r in res["results"])
        st.markdown(f'<span class="sf-ready">✓ {good} OF {len(res["results"])} PASS THE LISTING CHECK</span>', unsafe_allow_html=True)
        st.download_button(f"Download all {len(res['results'])} (ZIP)", res["zip"], "shelfie_batch.zip", "application/zip",
                           type="primary", use_container_width=True, key="batch_zip")
        cols = st.columns(3)
        for i, r in enumerate(res["results"]):
            with cols[i % 3]:
                st.image(r["thumb"], use_container_width=True)
                st.caption(("✓ " if r["ok"] else "Needs a fix: " + ", ".join(r["fails"]) + " · ") + r["name"])


# --------------------------------------------------------------------------- colour variants
DEFAULT_COLORS = ["#D93A2B", "#2E6BE6", "#F2C230", "#2BB673", "#8E44AD", "#F28C38", "#E86AA6", "#1F2937"]


def tool_variants() -> None:
    tool_header(TOOL_BY_ID["variants"], "One photo, many colours. Good for showing every colour a product comes in.")
    data, name = single_upload("variants")
    if data is None or not get_cutout(data):
        return
    left, right = st.columns([1, 1.6], gap="large")
    with left:
        settings, rules, photo = look_controls("variants", full=False)
        label("Colours")
        n = st.slider("How many colours", 2, 8, 4, key="var_n")
        cols = st.columns(4)
        colors = [cols[i % 4].color_picker(f"Colour {i + 1}", DEFAULT_COLORS[i], key=f"var_c{i}") for i in range(n)]
        strength = st.slider("Strength", 10, 100, 100, format="%d%%", key="var_strength")
        groups = group_picker("var", data, settings)
        keep = st.toggle("Include the original colour", value=True, key="var_keep")
        fmt = st.pills("Format", ["PNG", "JPG", "WEBP"], default="PNG", key="var_fmt") or "PNG"
    jobs = ([("original", None)] if keep else []) + [(c.lstrip("#").lower(), c) for c in colors]
    with right:
        cols = st.columns(3)
        items = []
        with st.spinner("Painting the variants…"):
            for i, (tag, color) in enumerate(jobs):
                s = {**settings, "recolor": color, "recolor_strength": strength / 100, "recolor_groups": groups} if color else dict(settings)
                key = json.dumps(s, sort_keys=True)
                final = rendered(data, key, photo)[1]
                items.append((f"{core.stem(name)}_{tag}.{fmt.lower()}", encoded(data, key, photo, fmt)))
                with cols[i % 3]:
                    st.image(preview(final, 600), use_container_width=True)
                    st.caption("Original" if color is None else color.upper())
        st.download_button(f"Download all {len(items)} (ZIP)", core.zip_images(items), f"{core.stem(name)}_colours.zip",
                           "application/zip", type="primary", use_container_width=True, key="var_zip")


# --------------------------------------------------------------------------- listing checker
def tool_checker() -> None:
    tool_header(TOOL_BY_ID["checker"], "Upload finished photos to see if they pass. If one doesn't, Shelfie can fix it for you.")
    ups = st.file_uploader("Finished photos", type=IMAGE_TYPES, accept_multiple_files=True, key="checker_upload")
    rules_name = st.pills("Rules", ["Amazon main image", "Other marketplaces"], default="Amazon main image", key="checker_rules") \
        or "Amazon main image"
    rules = "amazon" if rules_name == "Amazon main image" else "basic"
    if not ups:
        st.markdown('<div class="sf-steps" style="margin-top:1rem">'
                    '<div><b>SIZE</b>At least 1000 px on the longest side, so shoppers can zoom.</div>'
                    '<div><b>PURE WHITE</b>The background must be RGB 255, 255, 255 on Amazon\'s main image.</div>'
                    '<div><b>FILL 85%</b>The product should fill at least 85% of the frame.</div>'
                    '<div><b>NOTHING CUT OFF</b>The whole product must be in the photo.</div></div>', unsafe_allow_html=True)
        return
    for i, up in enumerate(ups[:MAX_BATCH]):
        data = read_upload(up)
        if data is None:
            continue
        img = original_image(data)
        box = None
        if get_cutout(data):   # find the real product with the AI cutout, not just "anything that isn't white"
            m = mask_image(data).point(lambda v: 255 if v > 32 else 0)
            box = m.getbbox()
        checks = core.check_listing(img, rules, box)
        passed = all(c["ok"] for c in checks)
        st.markdown(f'<div class="sf-label">{html.escape(up.name)} · {"PASSES" if passed else "NEEDS A FIX"}</div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns([1, 1.4, 1], gap="large")
        c1.image(preview(img, 600), use_container_width=True)
        with c2:
            show_checks(checks)
        with c3:
            if passed:
                st.markdown('<span class="sf-ready">✓ READY TO LIST</span>', unsafe_allow_html=True)
                continue
            fix_key = f"fix_{i}_{up.name}_{up.size}"
            if st.button("Fix it with Shelfie", key=f"btn_{fix_key}", type="primary", use_container_width=True):
                if get_cutout(data):
                    p = core.PRESETS["Amazon main image"] if rules == "amazon" else core.PRESETS["Shopify / Etsy square"]
                    s = {"size": list(p["size"]), "fill": p["fill"], "bg": "white", "shadow": "none" if rules == "amazon" else "contact"}
                    key = json.dumps(s, sort_keys=True)
                    st.session_state[fix_key] = key
            if fix_key in st.session_state:
                key = st.session_state[fix_key]
                fixed = rendered(data, key, None)[1]
                st.image(preview(fixed, 600), use_container_width=True)
                after = core.check_listing(fixed, rules)
                st.markdown(f'<span class="sf-ready">✓ {sum(c["ok"] for c in after)} OF {len(after)} CHECKS PASS</span>',
                            unsafe_allow_html=True)
                st.download_button("Download the fixed photo", encoded(data, key, None, "JPG"),
                                   f"{core.stem(up.name)}_fixed.jpg", "image/jpeg", use_container_width=True, key=f"dl_{fix_key}")


# --------------------------------------------------------------------------- main
tool = current_tool()
header(tool)
if tool is None:
    render_home()
else:
    {"studio": tool_studio, "batch": tool_batch, "variants": tool_variants, "checker": tool_checker}[tool]()
footer()
