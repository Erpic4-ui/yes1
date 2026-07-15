"""
gemini_client.py — thin, SDK-free client for Gemini image generation.

Calls the Google Generative Language REST API directly with `requests`, so it
doesn't matter which version of the google-genai SDK you have (or whether you
have it at all). You just need an API key from https://aistudio.google.com/apikey

Supports both API surfaces Google currently exposes:
  - the newer  /v1beta/interactions   endpoint (Nano Banana 2 / Gemini 3.x)
  - the older  /v1beta/models/{model}:generateContent  endpoint (2.5 Flash Image)

It tries the interactions endpoint first and falls back to generateContent, so
it keeps working as your key's model access changes.
"""

from __future__ import annotations
import base64, json, mimetypes, os
import requests

BASE = "https://generativelanguage.googleapis.com/v1beta"

# Current image-capable models, best first. The client walks this list until one
# works with the caller's key, so a newly-deprecated model degrades gracefully.
DEFAULT_MODELS = [
    "gemini-3.1-flash-image",   # Nano Banana 2 — recommended workhorse
    "gemini-2.5-flash-image",   # Nano Banana — legacy fallback
]


class GeminiError(RuntimeError):
    pass


def _b64_file(path: str):
    with open(path, "rb") as f:
        data = f.read()
    mime = mimetypes.guess_type(path)[0] or "image/png"
    return base64.b64encode(data).decode(), mime


# ------------------------------------------------------------------ interactions
def _call_interactions(api_key, model, prompt, image_paths, aspect_ratio, image_size):
    parts = [{"type": "text", "text": prompt}]
    for p in image_paths:
        b64, mime = _b64_file(p)
        parts.append({"type": "image", "data": b64, "mime_type": mime})

    body = {
        "model": model,
        "input": parts,
        "response_format": {
            "type": "image",
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
        },
    }
    r = requests.post(
        f"{BASE}/interactions",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        data=json.dumps(body),
        timeout=180,
    )
    if r.status_code == 404:
        raise _NotAvailable("interactions endpoint not available for this key/model")
    if not r.ok:
        raise GeminiError(f"interactions {r.status_code}: {r.text[:400]}")

    data = r.json()
    # Convenience field first…
    img = data.get("output_image")
    if img and img.get("data"):
        return base64.b64decode(img["data"])
    # …otherwise walk the steps.
    for step in data.get("steps", []):
        if step.get("type") == "model_output":
            for block in step.get("content", []):
                if block.get("type") == "image" and block.get("data"):
                    return base64.b64decode(block["data"])
    raise GeminiError("interactions returned no image. Response was safety-blocked "
                      "or text-only. Raw head: " + json.dumps(data)[:300])


# ------------------------------------------------------------------ generateContent
def _call_generate_content(api_key, model, prompt, image_paths, aspect_ratio, image_size):
    parts = [{"text": prompt}]
    for p in image_paths:
        b64, mime = _b64_file(p)
        parts.append({"inline_data": {"mime_type": mime, "data": b64}})

    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": aspect_ratio},
        },
    }
    r = requests.post(
        f"{BASE}/models/{model}:generateContent",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        data=json.dumps(body),
        timeout=180,
    )
    if r.status_code == 404:
        raise _NotAvailable(f"generateContent not available for {model}")
    if not r.ok:
        raise GeminiError(f"generateContent {r.status_code}: {r.text[:400]}")

    data = r.json()
    for cand in data.get("candidates", []):
        for block in cand.get("content", {}).get("parts", []):
            inline = block.get("inlineData") or block.get("inline_data")
            if inline and inline.get("data"):
                return base64.b64decode(inline["data"])
    # Surface safety blocks clearly.
    fb = data.get("promptFeedback", {})
    if fb.get("blockReason"):
        raise GeminiError(f"Blocked by safety filter: {fb['blockReason']}")
    raise GeminiError("generateContent returned no image. Raw head: "
                      + json.dumps(data)[:300])


class _NotAvailable(Exception):
    pass


# ------------------------------------------------------------------ public
def edit_image(api_key, instruction_prompt, base_png_bytes, extra_image_paths=None,
               model=None, aspect_ratio="16:9", image_size="2K"):
    """
    Refine an existing image. Passes the base image back in plus an edit
    instruction, so the model modifies rather than regenerates from scratch.

    base_png_bytes  the current thumbnail to edit (raw bytes)
    extra_image_paths  optional additional references
    """
    if not api_key:
        raise GeminiError("No API key set.")
    import tempfile
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp.write(base_png_bytes); tmp.close()
    paths = [tmp.name] + list(extra_image_paths or [])
    try:
        return generate_image(api_key, instruction_prompt, image_paths=paths,
                              model=model, aspect_ratio=aspect_ratio,
                              image_size=image_size)
    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass


def generate_image(api_key, prompt, image_paths=None, model=None,
                   aspect_ratio="16:9", image_size="2K"):
    """
    Returns raw PNG/JPEG bytes for the generated image.

    api_key       your Gemini API key
    prompt        the full text prompt
    image_paths   list of reference image file paths (characters, style refs)
    model         force a specific model, else walks DEFAULT_MODELS
    aspect_ratio  "16:9" for YouTube thumbnails
    image_size    "1K", "2K", or "4K"
    """
    if not api_key:
        raise GeminiError("No API key set. Add your Gemini key in the app.")
    image_paths = image_paths or []
    models = [model] if model else DEFAULT_MODELS

    last_err = None
    for m in models:
        for caller in (_call_interactions, _call_generate_content):
            try:
                return caller(api_key, m, prompt, image_paths, aspect_ratio, image_size)
            except _NotAvailable as e:
                last_err = e
                continue
            except GeminiError as e:
                # A real error (safety block, bad key) — don't silently try more
                # models, report it so the user can act.
                raise
    raise GeminiError(f"No available Gemini image model for this key. Last: {last_err}")


def check_key(api_key):
    """Quick validation — lists models to confirm the key works."""
    if not api_key:
        return False, "No key provided."
    try:
        r = requests.get(f"{BASE}/models", headers={"x-goog-api-key": api_key}, timeout=30)
        if r.ok:
            names = [m.get("name", "") for m in r.json().get("models", [])]
            has_img = any("image" in n for n in names)
            return True, ("Key works. Image models available."
                          if has_img else "Key works, but no image model visible — "
                          "you may need to enable billing.")
        return False, f"Key rejected ({r.status_code}): {r.text[:200]}"
    except Exception as e:
        return False, f"Could not reach Gemini: {e}"
