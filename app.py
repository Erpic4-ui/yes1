"""
app.py — deploy-ready Gorilla Tag thumbnail generator for Render.

Differences from the local version (all for safe public-ish hosting):
  - Gemini key comes from the GEMINI_API_KEY environment variable (a Render
    secret). It is never in the code, never sent to the browser.
  - A shared password (SITE_PASSWORD env var) gates the whole site so only
    people you give it to can generate images on your key.
  - A daily total cap (DAILY_IMAGE_CAP env var) bounds the most that can be
    spent per day, protecting your card.
  - Per-visitor rate limiting stops one person spamming.

Environment variables (set these in the Render dashboard, never in code):
  GEMINI_API_KEY   your Gemini key (starts with AIza)   [required]
  SITE_PASSWORD    the password you share with friends   [required]
  DAILY_IMAGE_CAP  max images/day across everyone         [optional, default 50]
  SECRET_KEY       any random string for session cookies  [optional but recommended]
"""

import io, os, base64, time, secrets, threading, random, math
from datetime import date
from functools import wraps
from flask import (Flask, request, jsonify, send_file, Response,
                   send_from_directory, session, redirect)
from PIL import Image, ImageDraw

import gemini_client as gc
import prompt_builder as pb
import store
import heavy_prompt as hpb
import heavy_store
import mc_horror_prompt as mch
import mc_horror_store

BASE = os.path.dirname(os.path.abspath(__file__))
REF_DIR = os.path.join(BASE, "references")
os.makedirs(REF_DIR, exist_ok=True)
HEAVY_DIR = os.path.join(BASE, "references_heavy")
os.makedirs(HEAVY_DIR, exist_ok=True)
MC_DIR = os.path.join(BASE, "references_mc")
os.makedirs(MC_DIR, exist_ok=True)

# Initialize the persistent library/registry (Postgres in prod, SQLite locally).
try:
    store.init()
    _STORE_OK = True
except Exception as _e:
    print("WARNING: store init failed, library disabled:", _e)
    _STORE_OK = False

# Heavy-section style refs live in the DB too (folder is ephemeral on Render);
# restore them to disk at boot. A failure here must never break the main app.
try:
    heavy_store.init()
    heavy_store.restore_to_dir(HEAVY_DIR)
    _HEAVY_OK = True
except Exception as _e:
    print("WARNING: heavy store init failed, heavy refs won't persist:", _e)
    _HEAVY_OK = False

# Minecraft-horror style refs: same DB-backed, restore-at-boot pattern as heavy.
try:
    mc_horror_store.init()
    mc_horror_store.restore_to_dir(MC_DIR)
    _MC_OK = True
except Exception as _e:
    print("WARNING: mc store init failed, mc refs won't persist:", _e)
    _MC_OK = False

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(16)

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
SITE_PASSWORD = os.environ.get("SITE_PASSWORD", "")
DAILY_CAP = int(os.environ.get("DAILY_IMAGE_CAP", "50"))

_lock = threading.Lock()
_usage = {"day": str(date.today()), "count": 0}
_visitor_hits = {}
RATE_WINDOW = 60
RATE_MAX = 5


def _roll_day():
    today = str(date.today())
    if _usage["day"] != today:
        _usage["day"] = today
        _usage["count"] = 0


def _cap_remaining():
    with _lock:
        _roll_day()
        return max(0, DAILY_CAP - _usage["count"])


def _rate_ok(ip):
    now = time.time()
    with _lock:
        hits = [t for t in _visitor_hits.get(ip, []) if now - t < RATE_WINDOW]
        if len(hits) >= RATE_MAX:
            _visitor_hits[ip] = hits
            return False
        hits.append(now)
        _visitor_hits[ip] = hits
        return True


def require_login(f):
    @wraps(f)
    def inner(*a, **k):
        if not SITE_PASSWORD:
            return jsonify({"error": "Server misconfigured: SITE_PASSWORD not set."}), 500
        if not session.get("authed"):
            return jsonify({"error": "Not logged in."}), 401
        return f(*a, **k)
    return inner


@app.route("/api/login", methods=["POST"])
def login():
    if not SITE_PASSWORD:
        return jsonify({"error": "Server has no password configured."}), 500
    given = request.get_json(force=True).get("password", "")
    if secrets.compare_digest(given, SITE_PASSWORD):
        session["authed"] = True
        session.permanent = True
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "Wrong password."}), 401


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/status")
def status():
    return jsonify({
        "authed": bool(session.get("authed")),
        "has_password": bool(SITE_PASSWORD),
        "has_key": bool(GEMINI_KEY),
        "cap_total": DAILY_CAP,
        "cap_remaining": _cap_remaining(),
    })


@app.route("/references/<path:name>")
def serve_ref(name):
    return send_from_directory(REF_DIR, name)


@app.route("/api/references")
@require_login
def list_refs():
    items = [f for f in sorted(os.listdir(REF_DIR))
             if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
    return jsonify({"references": items})


@app.route("/api/references/upload", methods=["POST"])
@require_login
def upload_refs():
    saved = []
    for f in request.files.getlist("files"):
        if f.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            safe = os.path.basename(f.filename)
            f.save(os.path.join(REF_DIR, safe))
            saved.append(safe)
    return jsonify({"saved": saved})


@app.route("/api/references/delete", methods=["POST"])
@require_login
def delete_ref():
    name = os.path.basename(request.get_json(force=True).get("name", ""))
    p = os.path.join(REF_DIR, name)
    if os.path.exists(p):
        os.remove(p)
    return jsonify({"deleted": True})


@app.route("/api/generate", methods=["POST"])
@require_login
def generate():
    if not GEMINI_KEY:
        return jsonify({"error": "Server has no Gemini key configured."}), 500

    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
    if not _rate_ok(ip):
        return jsonify({"error": "Slow down — too many generations in a short time. "
                                 "Try again in a minute."}), 429

    if _cap_remaining() <= 0:
        return jsonify({"error": f"Daily limit of {DAILY_CAP} images reached. "
                                 "Resets tomorrow."}), 429

    body = request.get_json(force=True)
    use_refs = body.get("use_references", [])
    ref_paths = [os.path.join(REF_DIR, os.path.basename(r)) for r in use_refs]
    ref_paths = [p for p in ref_paths if os.path.exists(p)]

    prompt = pb.build_prompt(
        subject=body.get("subject", ""),
        mood=body.get("mood", "horror"),
        shot=body.get("shot", "medium"),
        caption=body.get("caption", ""),
        extra=body.get("extra", ""),
        has_reference=bool(ref_paths),
    ) + " " + pb.negative_hint()

    try:
        img_bytes = gc.generate_image(
            api_key=GEMINI_KEY, prompt=prompt, image_paths=ref_paths,
            model=body.get("model") or None,
            aspect_ratio="16:9", image_size=body.get("size", "2K"),
        )
    except gc.GeminiError as e:
        return jsonify({"error": str(e)}), 502

    with _lock:
        _roll_day()
        _usage["count"] += 1
        remaining = max(0, DAILY_CAP - _usage["count"])

    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    if im.size != (1280, 720):
        im = _fit_720p(im)
    buf = io.BytesIO(); im.save(buf, "PNG"); buf.seek(0)
    png = buf.getvalue()

    # Persist to the library + grow the concept registry.
    thumb_id = None
    if _STORE_OK:
        try:
            thumb_id = store.save_thumbnail(
                prompt, body.get("subject", ""), body.get("mood", ""),
                body.get("shot", ""), body.get("caption", ""), png)
            store.register_concepts(body.get("subject", "") + " " + body.get("caption", ""))
        except Exception as e:
            print("library save failed:", e)

    b64 = base64.b64encode(png).decode()
    return jsonify({"image": f"data:image/png;base64,{b64}",
                    "cap_remaining": remaining, "id": thumb_id})


def _fit_720p(im):
    W, H = 1280, 720
    r = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x = (im.width - W) // 2; y = (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


@app.route("/api/refine", methods=["POST"])
@require_login
def refine():
    """Make a small edit to an existing thumbnail instead of regenerating."""
    if not GEMINI_KEY:
        return jsonify({"error": "Server has no Gemini key configured."}), 500
    if not _STORE_OK:
        return jsonify({"error": "Library is disabled, cannot refine."}), 500

    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
    if not _rate_ok(ip):
        return jsonify({"error": "Slow down — try again in a minute."}), 429
    if _cap_remaining() <= 0:
        return jsonify({"error": f"Daily limit of {DAILY_CAP} images reached."}), 429

    body = request.get_json(force=True)
    base_id = body.get("id")
    instruction = (body.get("instruction") or "").strip()
    if not base_id or not instruction:
        return jsonify({"error": "Need a thumbnail id and an edit instruction."}), 400

    base_png = store.get_png(base_id)
    if not base_png:
        return jsonify({"error": "Original thumbnail not found."}), 404

    edit_prompt = pb.build_edit_prompt(instruction, keep_style=True)
    try:
        img_bytes = gc.edit_image(
            api_key=GEMINI_KEY, instruction_prompt=edit_prompt,
            base_png_bytes=base_png, model=body.get("model") or None,
            aspect_ratio="16:9", image_size=body.get("size", "2K"))
    except gc.GeminiError as e:
        return jsonify({"error": str(e)}), 502

    with _lock:
        _roll_day(); _usage["count"] += 1
        remaining = max(0, DAILY_CAP - _usage["count"])

    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    if im.size != (1280, 720):
        im = _fit_720p(im)
    buf = io.BytesIO(); im.save(buf, "PNG"); buf.seek(0)
    png = buf.getvalue()

    meta = store.get_meta(base_id) or {}
    new_id = store.save_thumbnail(
        (meta.get("prompt", "") + " | EDIT: " + instruction),
        meta.get("subject", ""), meta.get("mood", ""), meta.get("shot", ""),
        meta.get("caption", ""), png, parent_id=base_id)
    store.register_concepts(instruction)

    b64 = base64.b64encode(png).decode()
    return jsonify({"image": f"data:image/png;base64,{b64}",
                    "cap_remaining": remaining, "id": new_id})


@app.route("/api/library")
@require_login
def library():
    if not _STORE_OK:
        return jsonify({"thumbnails": []})
    return jsonify({"thumbnails": store.list_thumbnails(60)})


@app.route("/api/thumbnail/<int:thumb_id>")
@require_login
def thumbnail(thumb_id):
    png = store.get_png(thumb_id) if _STORE_OK else None
    if not png:
        return "not found", 404
    return send_file(io.BytesIO(png), mimetype="image/png")


@app.route("/api/registry")
@require_login
def registry():
    if not _STORE_OK:
        return jsonify({"concepts": []})
    return jsonify({"concepts": store.top_concepts(25)})


# --------------------------------------------------------------------------
# HEAVY CONTENT section — a fully separate pipeline (own refs, own prompts).
# Nothing here touches the classic/horror flow above.
# --------------------------------------------------------------------------

@app.route("/references_heavy/<path:name>")
def serve_heavy_ref(name):
    p = os.path.join(HEAVY_DIR, os.path.basename(name))
    if not os.path.exists(p) and _HEAVY_OK:
        data = heavy_store.get_ref(os.path.basename(name))
        if data:
            with open(p, "wb") as f:
                f.write(data)
    return send_from_directory(HEAVY_DIR, os.path.basename(name))


@app.route("/api/heavy/references")
@require_login
def heavy_list_refs():
    items = [f for f in sorted(os.listdir(HEAVY_DIR))
             if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
    return jsonify({"references": items})


@app.route("/api/heavy/references/upload", methods=["POST"])
@require_login
def heavy_upload_refs():
    saved = []
    for f in request.files.getlist("files"):
        if f.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            safe = os.path.basename(f.filename)
            data = f.read()
            with open(os.path.join(HEAVY_DIR, safe), "wb") as out:
                out.write(data)
            if _HEAVY_OK:
                try:
                    heavy_store.save_ref(safe, data)
                except Exception as e:
                    print("heavy ref persist failed:", e)
            saved.append(safe)
    return jsonify({"saved": saved})


@app.route("/api/heavy/references/delete", methods=["POST"])
@require_login
def heavy_delete_ref():
    name = os.path.basename(request.get_json(force=True).get("name", ""))
    p = os.path.join(HEAVY_DIR, name)
    if os.path.exists(p):
        os.remove(p)
    if _HEAVY_OK:
        try:
            heavy_store.delete_ref(name)
        except Exception as e:
            print("heavy ref delete failed:", e)
    return jsonify({"deleted": True})


@app.route("/api/heavy/presets")
def heavy_presets():
    return jsonify({"layouts": [{"key": k, "label": hpb.LAYOUT_LABELS.get(k, k)}
                                for k in hpb.LAYOUTS]})


@app.route("/api/heavy/generate", methods=["POST"])
@require_login
def heavy_generate():
    if not GEMINI_KEY:
        return jsonify({"error": "Server has no Gemini key configured."}), 500

    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
    if not _rate_ok(ip):
        return jsonify({"error": "Slow down — too many generations in a short time. "
                                 "Try again in a minute."}), 429
    if _cap_remaining() <= 0:
        return jsonify({"error": f"Daily limit of {DAILY_CAP} images reached. "
                                 "Resets tomorrow."}), 429

    body = request.get_json(force=True)
    subject = (body.get("subject") or "").strip()
    if not subject:
        return jsonify({"error": "Describe the scene first."}), 400
    layout = body.get("layout", "hero")

    # Character refs come from the classic shared pool (max 3).
    char_paths = [os.path.join(REF_DIR, os.path.basename(r))
                  for r in body.get("char_refs", [])]
    char_paths = [p for p in char_paths if os.path.exists(p)][:3]

    # Style refs come from the heavy pool. If the user picked none and auto
    # mode is on, sample 3 so every generation is anchored to the channel look.
    style_names = [os.path.basename(r) for r in body.get("style_refs", [])]
    style_paths = [os.path.join(HEAVY_DIR, n) for n in style_names]
    style_paths = [p for p in style_paths if os.path.exists(p)][:4]
    if not style_paths and body.get("auto_style", True):
        pool = [f for f in os.listdir(HEAVY_DIR)
                if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
        style_paths = [os.path.join(HEAVY_DIR, n)
                       for n in random.sample(pool, min(3, len(pool)))]

    # Keep the total attachment count sane for latency and cost.
    while len(char_paths) + len(style_paths) > 6:
        style_paths.pop()

    prompt = hpb.build_prompt(
        subject=subject, layout=layout,
        caption=body.get("caption", "").strip(),
        extra=body.get("extra", "").strip(),
        n_char=len(char_paths), n_style=len(style_paths))

    try:
        img_bytes = gc.generate_image(
            api_key=GEMINI_KEY, prompt=prompt,
            image_paths=char_paths + style_paths,
            model=body.get("model") or None,
            aspect_ratio="16:9", image_size=body.get("size", "1K"),
        )
    except gc.GeminiError as e:
        return jsonify({"error": str(e)}), 502

    with _lock:
        _roll_day()
        _usage["count"] += 1
        remaining = max(0, DAILY_CAP - _usage["count"])

    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    if im.size != (1280, 720):
        im = _fit_720p(im)
    buf = io.BytesIO(); im.save(buf, "PNG"); buf.seek(0)
    png = buf.getvalue()

    thumb_id = None
    if _STORE_OK:
        try:
            thumb_id = store.save_thumbnail(
                prompt, subject, "heavy:" + layout,
                "", body.get("caption", ""), png)
            store.register_concepts(subject + " " + body.get("caption", ""))
        except Exception as e:
            print("library save failed:", e)

    b64 = base64.b64encode(png).decode()
    return jsonify({"image": f"data:image/png;base64,{b64}",
                    "cap_remaining": remaining, "id": thumb_id})


# --------------------------------------------------------------------------
# MINECRAFT HORROR section — another fully separate pipeline (own refs, own
# prompts). Nothing here touches the classic or heavy flows above.
# --------------------------------------------------------------------------

@app.route("/references_mc/<path:name>")
def serve_mc_ref(name):
    p = os.path.join(MC_DIR, os.path.basename(name))
    if not os.path.exists(p) and _MC_OK:
        data = mc_horror_store.get_ref(os.path.basename(name))
        if data:
            with open(p, "wb") as f:
                f.write(data)
    return send_from_directory(MC_DIR, os.path.basename(name))


@app.route("/api/mc/references")
@require_login
def mc_list_refs():
    items = [f for f in sorted(os.listdir(MC_DIR))
             if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
    return jsonify({"references": items})


@app.route("/api/mc/references/upload", methods=["POST"])
@require_login
def mc_upload_refs():
    saved = []
    for f in request.files.getlist("files"):
        if f.filename.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            safe = os.path.basename(f.filename)
            data = f.read()
            with open(os.path.join(MC_DIR, safe), "wb") as out:
                out.write(data)
            if _MC_OK:
                try:
                    mc_horror_store.save_ref(safe, data)
                except Exception as e:
                    print("mc ref persist failed:", e)
            saved.append(safe)
    return jsonify({"saved": saved})


@app.route("/api/mc/references/delete", methods=["POST"])
@require_login
def mc_delete_ref():
    name = os.path.basename(request.get_json(force=True).get("name", ""))
    p = os.path.join(MC_DIR, name)
    if os.path.exists(p):
        os.remove(p)
    if _MC_OK:
        try:
            mc_horror_store.delete_ref(name)
        except Exception as e:
            print("mc ref delete failed:", e)
    return jsonify({"deleted": True})


@app.route("/api/mc/presets")
def mc_presets():
    return jsonify({"layouts": [{"key": k, "label": mch.LAYOUT_LABELS.get(k, k)}
                                for k in mch.LAYOUTS]})


@app.route("/api/mc/generate", methods=["POST"])
@require_login
def mc_generate():
    if not GEMINI_KEY:
        return jsonify({"error": "Server has no Gemini key configured."}), 500

    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "?").split(",")[0].strip()
    if not _rate_ok(ip):
        return jsonify({"error": "Slow down — too many generations in a short time. "
                                 "Try again in a minute."}), 429
    if _cap_remaining() <= 0:
        return jsonify({"error": f"Daily limit of {DAILY_CAP} images reached. "
                                 "Resets tomorrow."}), 429

    body = request.get_json(force=True)
    subject = (body.get("subject") or "").strip()
    if not subject:
        return jsonify({"error": "Describe the scene first."}), 400
    layout = body.get("layout", "entity_reveal")

    # Optional character/skin refs from the classic shared pool (max 2).
    char_paths = [os.path.join(REF_DIR, os.path.basename(r))
                  for r in body.get("char_refs", [])]
    char_paths = [p for p in char_paths if os.path.exists(p)][:2]

    # Style refs come from the mc pool; auto-sample 3 when none are picked.
    style_names = [os.path.basename(r) for r in body.get("style_refs", [])]
    style_paths = [os.path.join(MC_DIR, n) for n in style_names]
    style_paths = [p for p in style_paths if os.path.exists(p)][:4]
    if not style_paths and body.get("auto_style", True):
        pool = [f for f in os.listdir(MC_DIR)
                if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
        style_paths = [os.path.join(MC_DIR, n)
                       for n in random.sample(pool, min(3, len(pool)))]

    while len(char_paths) + len(style_paths) > 6:
        style_paths.pop()

    prompt = mch.build_prompt(
        subject=subject, layout=layout,
        caption=body.get("caption", "").strip(),
        extra=body.get("extra", "").strip(),
        hud=bool(body.get("hud", True)),
        n_char=len(char_paths), n_style=len(style_paths))

    try:
        img_bytes = gc.generate_image(
            api_key=GEMINI_KEY, prompt=prompt,
            image_paths=char_paths + style_paths,
            model=body.get("model") or None,
            aspect_ratio="16:9", image_size=body.get("size", "1K"),
        )
    except gc.GeminiError as e:
        return jsonify({"error": str(e)}), 502

    with _lock:
        _roll_day()
        _usage["count"] += 1
        remaining = max(0, DAILY_CAP - _usage["count"])

    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    if im.size != (1280, 720):
        im = _fit_720p(im)
    buf = io.BytesIO(); im.save(buf, "PNG"); buf.seek(0)
    png = buf.getvalue()

    thumb_id = None
    if _STORE_OK:
        try:
            thumb_id = store.save_thumbnail(
                prompt, subject, "mc:" + layout,
                "", body.get("caption", ""), png)
            store.register_concepts(subject + " " + body.get("caption", ""))
        except Exception as e:
            print("library save failed:", e)

    b64 = base64.b64encode(png).decode()
    return jsonify({"image": f"data:image/png;base64,{b64}",
                    "cap_remaining": remaining, "id": thumb_id})


@app.route("/api/presets")
def presets():
    """Expose the available moods/shots so the UI stays in sync with the builder."""
    labels = {
        "horror": "Horror", "bright": "Bright", "space": "Space", "cave": "Cave",
        "cursed": "Cursed", "reveal": "Reveal / face-off", "split": "Split-screen",
        "clean_cartoon": "Clean cartoon", "cinematic": "Cinematic", "meme": "Meme",
        "adventure": "Adventure", "neon": "Neon night",
    }
    shot_labels = {
        "close_up": "Close-up", "medium": "Medium", "two_shot": "Two-shot",
        "wide": "Wide", "over_shoulder": "Over-shoulder", "low_angle": "Low angle",
    }
    return jsonify({
        "moods": [{"key": k, "label": labels.get(k, k)} for k in pb.MOODS],
        "shots": [{"key": k, "label": shot_labels.get(k, k)} for k in pb.SHOTS],
    })


@app.route("/")
def index():
    # Phones get the mobile app; ?desktop=1 forces the full studio anywhere.
    ua = request.headers.get("User-Agent", "")
    if "Mobi" in ua and request.args.get("desktop") != "1":
        return redirect("/m")
    return Response(open(os.path.join(BASE, "ui.html"), encoding="utf-8").read(),
                    mimetype="text/html")


# --------------------------------------------------------------------------
# Mobile app (PWA) — a phone-first UI over the exact same API. Nothing in the
# generation pipeline changes; these routes only serve static shell files.
# --------------------------------------------------------------------------

@app.route("/m")
def mobile():
    return Response(open(os.path.join(BASE, "mobile.html"), encoding="utf-8").read(),
                    mimetype="text/html")


@app.route("/manifest.webmanifest")
def manifest():
    return send_file(os.path.join(BASE, "manifest.webmanifest"),
                     mimetype="application/manifest+json")


@app.route("/sw.js")
def service_worker():
    return send_file(os.path.join(BASE, "sw.js"), mimetype="text/javascript")


_ICON_CACHE = {}

@app.route("/app-icon-<int:size>.png")
def app_icon(size):
    """Brand icon drawn with Pillow at request time (no binary files in git).
    Full-bleed lime gradient + the dark 4-point spark from the site logo —
    full-bleed so Android maskable icons and iOS rounding both look right."""
    size = max(48, min(size, 1024))
    png = _ICON_CACHE.get(size)
    if png is None:
        top, bot = (181, 240, 77), (111, 191, 23)
        col = Image.new("RGB", (1, size))
        for y in range(size):
            t = y / max(1, size - 1)
            col.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bot)))
        im = col.resize((size, size))
        d = ImageDraw.Draw(im)
        c, R = size / 2, size * 0.30
        r = R * 0.31
        pts = []
        for k in range(8):
            rad = R if k % 2 == 0 else r
            th = k * math.pi / 4
            pts.append((c + rad * math.sin(th), c - rad * math.cos(th)))
        d.polygon(pts, fill=(12, 18, 1))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        png = buf.getvalue()
        _ICON_CACHE[size] = png
    return Response(png, mimetype="image/png")


@app.route("/healthz")
def healthz():
    return "ok"


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
