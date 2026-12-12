#!/usr/bin/env python3
"""
imagegen.py -- one CLI for every image model the design skills use.

Providers (pick with --provider, or let `auto` choose from the job and the keys you have):
  gemini   Nano Banana 3 / 2.1 / 2 Lite / Pro       GEMINI_API_KEY (or GOOGLE_API_KEY)
  openai   GPT Image 2.6 Sunburst / Flare, 2.5      OPENAI_API_KEY
  flux     FLUX 3.1 Image, FLUX 3 Image             BFL_API_KEY
  recraft  Recraft V4.1 raster and true vector SVG  RECRAFT_API_TOKEN

No SDKs: plain HTTPS from the standard library. Pillow is only needed for --resize, contact
sheets and format conversion (pip install Pillow).

Examples:
  imagegen.py --prompt "..." --output hero.png                          # best available model
  imagegen.py --prompt "..." --tier draft --variants 4 --output idea.png  # cheap exploration + contact sheet
  imagegen.py --image product.png --prompt "..." --aspect-ratio 4:5 --size 2K --output feed.png
  imagegen.py --prompt "..." --aspect-ratio 8:1 --resize 728x90 --output leaderboard.png
  imagegen.py --prompt "..." --svg --output poster.svg       # layered SVG, editable <text> (Nano Banana 3)
  imagegen.py --prompt "..." --vector --output logo.svg      # true vector paths (Recraft)
  imagegen.py --prompt "..." --transparent --output icon.png # real alpha channel
  imagegen.py --image draft.png --upscale --size 4K --output final.png
  imagegen.py --prompt "..." --output v1.png --then "Make the headline larger" --then "Warmer background"
  imagegen.py --prompt "..." --dry-run                        # show the request, send nothing
  imagegen.py --list-models

Exit code is non-zero when any requested image was not produced; the model's text (often a
refusal or a question) is printed so you can adjust the prompt.
"""

import argparse
import base64
import concurrent.futures
import json
import math
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request

# --------------------------------------------------------------------------------------------
# Model catalogue (checked against provider docs and, for Gemini, the live API on 2026-12-12)
# --------------------------------------------------------------------------------------------

ASPECT_RATIOS = [
    "1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9",
    "1:4", "4:1", "1:8", "8:1",
]
SIZES = ["512", "1K", "2K", "4K", "8K"]
MAX_INPUT_IMAGES = 16
TIERS = ["draft", "standard", "best"]
PROVIDERS = ["gemini", "openai", "flux", "recraft"]

KEY_ENV = {
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "openai": ("OPENAI_API_KEY",),
    "flux": ("BFL_API_KEY",),
    "recraft": ("RECRAFT_API_TOKEN", "RECRAFT_API_KEY"),
}

DEFAULT_MODELS = {
    "gemini": {"draft": "gemini-3.1-flash-lite-image", "standard": "gemini-nano-banana-2.1",
               "best": "gemini-nano-banana-3"},
    "openai": {"draft": "gpt-image-2.6-flare", "standard": "gpt-image-2.6-flare",
               "best": "gpt-image-2.6-sunburst"},
    "flux": {"draft": "flux-3.1-image", "standard": "flux-3.1-image", "best": "flux-3.1-image"},
    "recraft": {"draft": "recraftv4_1_flash_v2", "standard": "recraftv4_1", "best": "recraftv4_1_pro"},
}

GEMINI_ALL = ASPECT_RATIOS
GEMINI_NO_EXTREME = [r for r in ASPECT_RATIOS if r not in ("1:4", "4:1", "1:8", "8:1")]
GEMINI_MODELS = {
    # id: (label, sizes, aspect ratios, thinking levels)
    "gemini-nano-banana-3": ("Nano Banana 3", ["1K", "2K", "4K", "8K"], GEMINI_ALL, ["minimal", "medium", "high"]),
    "gemini-nano-banana-2.1": ("Nano Banana 2.1", ["1K", "2K", "4K"], GEMINI_ALL, ["minimal", "medium", "high"]),
    "gemini-3.1-flash-image": ("Nano Banana 2", ["512", "1K", "2K", "4K"], GEMINI_ALL, ["minimal", "high"]),
    "gemini-3.1-flash-lite-image": ("Nano Banana 2 Lite", ["512", "1K", "2K", "4K"], GEMINI_ALL, ["minimal", "high"]),
    "gemini-3-pro-image": ("Nano Banana Pro", ["1K", "2K", "4K"], GEMINI_NO_EXTREME, None),
    "gemini-3.1-flash-image-preview": ("Nano Banana 2 (preview id)", ["512", "1K", "2K", "4K"], GEMINI_ALL, None),
}
# Features only Nano Banana 3 has, served by the Interactions API
GEMINI_NB3 = "gemini-nano-banana-3"
OPENAI_MODELS = ["gpt-image-2.6-sunburst", "gpt-image-2.6-flare", "gpt-image-2.5-sunburst",
                 "gpt-image-2.5-flare", "gpt-image-2", "gpt-image-1.5", "gpt-image-1-mini"]
FLUX_MODELS = ["flux-3.1-image", "flux-3-image"]
RECRAFT_MODELS = ["recraftv4_1", "recraftv4_1_pro", "recraftv4_1_flash_v2", "recraftv4_1_utility",
                  "recraftv4_1_vector", "recraftv4", "recraftv4_pro"]
KNOWN_MODELS = list(GEMINI_MODELS) + OPENAI_MODELS + FLUX_MODELS + RECRAFT_MODELS

FLUX_RATIOS = ["21:9", "2:1", "16:9", "3:2", "7:5", "4:3", "5:4", "1:1", "4:5", "3:4", "5:7",
               "2:3", "9:16", "1:2", "9:21"]
RECRAFT_RATIOS = ["1:1", "2:1", "1:2", "3:2", "2:3", "4:3", "3:4", "5:4", "4:5", "6:10", "14:10",
                  "10:14", "16:9", "9:16"]
OPENAI_FIXED = ["1024x1024", "1536x1024", "1024x1536"]

# Approximate list prices per image in USD, for budgeting only. None = not published.
PRICES = {
    ("gemini-nano-banana-2.1", "1K"): 0.0336, ("gemini-nano-banana-2.1", "2K"): 0.0504,
    ("gemini-nano-banana-2.1", "4K"): 0.113,
    ("gpt-image-2", "low"): 0.006, ("gpt-image-2", "medium"): 0.053, ("gpt-image-2", "high"): 0.211,
    ("flux-3.1-image", "quality"): 0.03, ("flux-3.1-image", "fast"): 0.015,
    ("flux-3-image", "1k"): 0.048,
    ("recraftv4_1", None): 0.035, ("recraftv4_1_vector", None): 0.08,
    ("recraftv4_1_flash_v2", None): 0.007, ("recraftv4_1_pro", None): 0.21,
}

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_API_REVISION = "2026-05-20"
OPENAI_BASE = "https://api.openai.com/v1"
FLUX_BASE = "https://api.bfl.ai/v1"
RECRAFT_BASE = "https://external.api.recraft.ai/v1"
TIMEOUT = 300


class GenError(Exception):
    pass


# --------------------------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------------------------

def api_key(provider, env=None):
    env = os.environ if env is None else env
    for name in KEY_ENV[provider]:
        if env.get(name):
            return env[name]
    return None


def ratio_value(ratio):
    w, h = ratio.split(":")
    return int(w) / int(h)


def nearest_ratio(ratio, allowed):
    target = math.log(ratio_value(ratio))
    return min(allowed, key=lambda r: abs(math.log(ratio_value(r)) - target))


def guess_mime(path):
    mime = mimetypes.guess_type(path)[0]
    return mime if mime and mime.startswith("image/") else "image/png"


def read_b64(path):
    if not os.path.isfile(path):
        raise GenError(f"input image not found: {path}")
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def data_url(path):
    return f"data:{guess_mime(path)};base64,{read_b64(path)}"


def ext_for(mime):
    return {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
            "image/svg+xml": ".svg", "image/gif": ".gif"}.get((mime or "").split(";")[0], ".png")


def sniff_mime(data):
    head = data[:512].lstrip()
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"<svg") or head.startswith(b"<?xml"):
        return "image/svg+xml"
    return None


def redact(obj):
    """Copy of a request body with base64 payloads shortened, for --dry-run and logs."""
    if isinstance(obj, dict):
        return {k: redact(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str) and len(obj) > 300:
        return f"<{len(obj)} chars>"
    return obj


def http(method, url, headers=None, body=None, timeout=TIMEOUT, raw=False, retries=2):
    data = json.dumps(body).encode() if body is not None else None
    hdrs = {"Content-Type": "application/json"} if body is not None else {}
    hdrs.update(headers or {})
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = resp.read()
                return payload if raw else json.loads(payload or b"{}")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:2000]
            # Rate limits and overloads are not billed: back off and retry
            if e.code in (429, 503) and attempt < retries:
                time.sleep(2 ** attempt * 3)
                continue
            raise GenError(f"HTTP {e.code} from {url.split('?')[0]}: {detail}")
        except urllib.error.URLError as e:
            if attempt < retries and method == "GET":
                time.sleep(2)
                continue
            raise GenError(f"network error calling {url.split('?')[0]}: {e.reason}")


# --------------------------------------------------------------------------------------------
# The job
# --------------------------------------------------------------------------------------------

class Job:
    def __init__(self, prompt="", images=(), provider="auto", model=None, tier="best",
                 aspect_ratio=None, size=None, mask=None, transparent=False, svg=False,
                 vector=False, upscale=False, search=False, thinking=None, colors=(),
                 quality=None):
        self.prompt = prompt or ""
        self.images = list(images)
        self.provider = provider
        self.model = model
        self.tier = tier
        self.aspect_ratio = aspect_ratio
        self.size = size
        self.mask = mask
        self.transparent = transparent
        self.svg = svg
        self.vector = vector
        self.upscale = upscale
        self.search = search
        self.thinking = thinking
        self.colors = list(colors)
        self.quality = quality

    def copy(self, **changes):
        clone = Job.__new__(Job)
        clone.__dict__.update(self.__dict__)
        clone.images = list(self.images)
        clone.__dict__.update(changes)
        return clone


class Output:
    def __init__(self, data, mime=None, role="image"):
        self.data = data
        self.mime = mime or sniff_mime(data) or "image/png"
        self.role = role  # image | svg | preview


class Result:
    def __init__(self, outputs=(), text="", state=None, request=None):
        self.outputs = list(outputs)
        self.text = text
        self.state = state  # provider-specific, used for --then
        self.request = request


def choose_provider(job, env=None):
    if job.provider != "auto":
        if not api_key(job.provider, env):
            raise GenError(f"{job.provider} needs {' or '.join(KEY_ENV[job.provider])} to be set")
        return job.provider
    have = [p for p in PROVIDERS if api_key(p, env)]
    if not have:
        names = ", ".join(KEY_ENV[p][0] for p in PROVIDERS)
        raise GenError(f"no image API key found; set one of {names}")
    if job.vector:
        if "recraft" in have:
            return "recraft"
        raise GenError("--vector (true vector paths) needs RECRAFT_API_TOKEN; with only a Gemini key, "
                       "use --svg for a layered SVG with editable text")
    if job.svg or job.upscale:
        if "gemini" in have:
            return "gemini"
        raise GenError("--svg and --upscale use Nano Banana 3 and need GEMINI_API_KEY")
    if job.mask:
        for p in ("openai", "flux"):
            if p in have:
                return p
        raise GenError("--mask needs OPENAI_API_KEY or BFL_API_KEY (Gemini edits are prompt-only)")
    if job.transparent:
        for p in ("gemini", "openai"):
            if p in have:
                return p
        raise GenError("--transparent needs GEMINI_API_KEY or OPENAI_API_KEY")
    if job.images:
        have = [p for p in have if p != "recraft"] or have
    return have[0]


def resolve_model(job, provider):
    if job.model:
        return job.model
    if provider == "gemini" and (job.svg or job.transparent or job.upscale):
        return GEMINI_NB3
    if provider == "recraft" and job.vector:
        return "recraftv4_1_vector"
    if provider == "openai" and job.transparent:
        return "gpt-image-2.5-sunburst"  # documented transparent support
    return DEFAULT_MODELS[provider][job.tier]


# --------------------------------------------------------------------------------------------
# Gemini
# --------------------------------------------------------------------------------------------

def gemini_validate(job, model):
    spec = GEMINI_MODELS.get(model)
    if not spec:
        return
    label, sizes, ratios, thinking = spec
    if job.size and job.size not in sizes:
        raise GenError(f"{model} ({label}) supports sizes {', '.join(sizes)}, not {job.size}")
    if job.aspect_ratio and job.aspect_ratio not in ratios:
        raise GenError(f"{model} ({label}) does not support {job.aspect_ratio}; "
                       f"use {nearest_ratio(job.aspect_ratio, ratios)} with --resize, or another model")
    if job.thinking and thinking and job.thinking not in thinking:
        raise GenError(f"{model} thinking levels: {', '.join(thinking)}")
    if (job.svg or job.transparent or job.upscale) and model != GEMINI_NB3:
        raise GenError("--svg, --transparent and --upscale on Gemini need gemini-nano-banana-3")
    if job.mask:
        raise GenError("Gemini has no mask input; describe the region in the prompt, or use --provider openai/flux")


def gemini_user_parts(job):
    parts = [{"inlineData": {"mimeType": guess_mime(p), "data": read_b64(p)}} for p in job.images]
    prompt = with_colors(job.prompt, job.colors)
    if prompt:
        parts.append({"text": prompt})
    return parts


def gemini_content_request(job, model, history=None):
    image_config = {}
    if job.aspect_ratio:
        image_config["aspectRatio"] = job.aspect_ratio
    if job.size:
        image_config["imageSize"] = job.size
    config = {"responseModalities": ["TEXT", "IMAGE"]}
    if image_config:
        config["imageConfig"] = image_config
    if job.thinking:
        config["thinkingConfig"] = {"thinkingLevel": job.thinking}
    contents = list(history or [])
    contents.append({"role": "user", "parts": gemini_user_parts(job)})
    body = {"contents": contents, "generationConfig": config}
    if job.search:
        body["tools"] = [{"google_search": {}}]
    return f"{GEMINI_BASE}/models/{model}:generateContent", body


def gemini_interaction_request(job, model, previous_id=None):
    parts = [{"type": "image", "mime_type": guess_mime(p), "data": read_b64(p)} for p in job.images]
    prompt = with_colors(job.prompt, job.colors)
    if prompt:
        parts.append({"type": "text", "text": prompt})
    fmt = {"type": "image"}
    if job.aspect_ratio:
        fmt["aspect_ratio"] = job.aspect_ratio
    if job.size:
        fmt["image_size"] = job.size
    body = {"model": model, "input": parts if job.images else prompt}
    gen = {}
    if job.thinking:
        gen["thinking_level"] = job.thinking
    if job.svg:
        gen["image_config"] = {"task": "svg_layering"}
        body["response_modalities"] = ["text", "image"]
    elif job.upscale:
        if not job.images:
            raise GenError("--upscale needs --image")
        gen["image_config"] = {"task": "upscale"}
    if job.transparent:
        fmt.update(background="transparent", mime_type="image/png")
    if gen:
        body["generation_config"] = gen
    body["response_format"] = fmt
    if job.search and not job.svg:
        body["tools"] = [{"type": "google_search"}]
    if previous_id:
        body["previous_interaction_id"] = previous_id
    return f"{GEMINI_BASE}/interactions", body


def gemini_parse_content(resp):
    outputs, texts = [], []
    candidates = resp.get("candidates") or []
    model_content = None
    if candidates:
        model_content = candidates[0].get("content") or {}
        for part in model_content.get("parts") or []:
            if part.get("thought"):
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                outputs.append(Output(base64.b64decode(inline["data"]),
                                      inline.get("mimeType") or inline.get("mime_type")))
            elif part.get("text"):
                texts.append(part["text"])
        reason = candidates[0].get("finishReason")
        if not outputs and reason and reason != "STOP":
            texts.append(f"finishReason: {reason}")
    feedback = resp.get("promptFeedback")
    if feedback and not outputs:
        texts.append(f"promptFeedback: {json.dumps(feedback)}")
    return outputs, "\n".join(texts), model_content


def gemini_parse_interaction(resp):
    outputs, texts = [], []
    for step in resp.get("steps") or []:
        if step.get("type") != "model_output":
            continue
        for block in step.get("content") or []:
            if block.get("type") == "image" and block.get("data"):
                mime = block.get("mime_type")
                data = base64.b64decode(block["data"])
                role = "svg" if "svg" in (mime or "") else "image"
                outputs.append(Output(data, mime, role))
            elif block.get("type") == "text" and block.get("text"):
                texts.append(block["text"])
    if any(o.role == "svg" for o in outputs):
        for o in outputs:
            if o.role == "image":
                o.role = "preview"
    if not outputs and resp.get("status") not in (None, "completed"):
        texts.append(f"status: {resp.get('status')}")
    return outputs, "\n".join(texts)


def gemini_generate(job, model, key, state=None, followup=None, dry_run=False):
    gemini_validate(job, model)
    headers = {"x-goog-api-key": key or ""}
    use_interactions = job.svg or job.transparent or job.upscale
    if use_interactions:
        if followup and job.svg:
            raise GenError("--svg is single-turn; refine with a new prompt instead of --then")
        url, body = gemini_interaction_request(job, model, previous_id=state)
        headers["Api-Revision"] = GEMINI_API_REVISION
        if dry_run:
            return Result(request={"url": url, "body": redact(body)})
        resp = http("POST", url, headers, body)
        outputs, text = gemini_parse_interaction(resp)
        return Result(outputs, text, state=resp.get("id"))
    url, body = gemini_content_request(job, model, history=state)
    if dry_run:
        return Result(request={"url": url, "body": redact(body)})
    resp = http("POST", url, headers, body)
    outputs, text, model_content = gemini_parse_content(resp)
    history = body["contents"] + ([model_content] if model_content else [])
    return Result(outputs, text, state=history)


# --------------------------------------------------------------------------------------------
# OpenAI GPT Image
# --------------------------------------------------------------------------------------------

def openai_size(model, ratio, size):
    """Pixel size string for gpt-image. gpt-image-2+ takes any WxH: multiples of 16, ratio 1:3-3:1,
    max 3840x2160. Older models take three fixed sizes."""
    if not ratio and not size:
        return "auto"
    ratio = ratio or "1:1"
    r = ratio_value(ratio)
    if not model.startswith("gpt-image-2"):
        return min(OPENAI_FIXED, key=lambda s: abs(math.log((int(s.split("x")[0]) / int(s.split("x")[1])) / r)))
    r = min(max(r, 1 / 3), 3.0)
    pixels = {"512": 655_360, "1K": 1_048_576, "2K": 3_686_400, "4K": 8_294_400, "8K": 8_294_400}[size or "1K"]
    w = math.sqrt(pixels * r)
    h = w / r
    if w > 3840:
        w, h = 3840, 3840 / r
    if h > 3840:
        h, w = 3840, 3840 * r
    w, h = int(w // 16) * 16, int(h // 16) * 16
    while w / h > 3:  # rounding can nudge an extreme ratio past the 3:1 limit
        w -= 16
    while h / w > 3:
        h -= 16
    return f"{w}x{h}"


def openai_mask(path):
    """Masks use one convention here: white = change, black = keep (FLUX's). OpenAI edits where
    the mask is transparent, so a mask without transparency is converted: alpha = 255 - luminance."""
    try:
        import io
        from PIL import Image
    except ImportError:
        return data_url(path)
    if not os.path.isfile(path):
        raise GenError(f"mask not found: {path}")
    mask = Image.open(path)
    if mask.mode in ("RGBA", "LA") and mask.getchannel("A").getextrema()[0] < 255:
        return data_url(path)  # already an OpenAI-style alpha mask
    lum = mask.convert("L")
    rgba = Image.new("RGBA", mask.size, (0, 0, 0, 255))
    rgba.putalpha(lum.point(lambda v: 255 - v))
    buf = io.BytesIO()
    rgba.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def openai_request(job, model, n=1):
    quality = job.quality or {"draft": "low", "standard": "medium", "best": "high"}[job.tier]
    body = {"model": model, "prompt": with_colors(job.prompt, job.colors), "n": n,
            "size": openai_size(model, job.aspect_ratio, job.size), "quality": quality}
    if job.transparent:
        body["background"] = "transparent"
        body["output_format"] = "png"
    if job.images:
        body["images"] = [{"image_url": data_url(p)} for p in job.images]
        if job.mask:
            body["mask"] = {"image_url": openai_mask(job.mask)}
        return f"{OPENAI_BASE}/images/edits", body
    if job.mask:
        raise GenError("--mask needs --image (the image to edit)")
    return f"{OPENAI_BASE}/images/generations", body


def openai_generate(job, model, key, n=1, dry_run=False):
    if job.svg or job.vector or job.upscale:
        raise GenError("use --provider gemini for --svg/--upscale, or recraft for --vector")
    url, body = openai_request(job, model, n)
    if dry_run:
        return Result(request={"url": url, "body": redact(body)})
    resp = http("POST", url, {"Authorization": f"Bearer {key}"}, body)
    fmt = resp.get("output_format") or body.get("output_format") or "png"
    outputs = [Output(base64.b64decode(d["b64_json"]), f"image/{fmt}")
               for d in resp.get("data") or [] if d.get("b64_json")]
    return Result(outputs, "" if outputs else json.dumps(resp)[:1000])


# --------------------------------------------------------------------------------------------
# Black Forest Labs FLUX
# --------------------------------------------------------------------------------------------

def flux_request(job, model):
    is31 = model.startswith("flux-3.1")
    body = {"prompt": with_colors(job.prompt, job.colors)}
    if job.images:
        body["images"] = [read_b64(p) for p in job.images]
    if job.mask:
        if not is31:
            raise GenError("--mask needs flux-3.1-image")
        body["mask"] = read_b64(job.mask)
    size = job.size or "1K"
    if is31:
        body["resolution"] = {"512": "1MP", "1K": "1k", "2K": "2k", "4K": "4k", "8K": "16MP"}[size]
    else:
        body["resolution"] = {"512": "768sq", "1K": "1k", "2K": "2k", "4K": "4k", "8K": "4k"}[size]
    if job.aspect_ratio:
        if job.aspect_ratio in FLUX_RATIOS:
            body["aspect_ratio"] = job.aspect_ratio
        else:  # extreme ratios: explicit width/height (FLUX 3.1 allows up to 8:1)
            r = ratio_value(job.aspect_ratio)
            pixels = {"512": 0.5e6, "1K": 1.05e6, "2K": 4.2e6, "4K": 8.3e6, "8K": 16e6}[size]
            body["width"] = int(math.sqrt(pixels * r) // 16 * 16)
            body["height"] = int(body["width"] / r // 16 * 16)
            body.pop("resolution", None)
    if is31:
        body["mode"] = "fast" if job.tier == "draft" else "quality"
        body["output_format"] = "png"
        if job.search:
            body["grounding"] = "auto"
    return f"{FLUX_BASE}/{model}", body


def flux_generate(job, model, key, dry_run=False, poll_every=1.0):
    if job.svg or job.vector or job.transparent or job.upscale:
        raise GenError("FLUX has no --svg/--vector/--transparent/--upscale; use gemini, openai or recraft")
    url, body = flux_request(job, model)
    if dry_run:
        return Result(request={"url": url, "body": redact(body)})
    headers = {"x-key": key}
    submitted = http("POST", url, headers, body, retries=0)  # billable: submit exactly once
    polling_url = submitted.get("polling_url")
    if not polling_url:
        raise GenError(f"FLUX did not return a polling_url: {json.dumps(submitted)[:500]}")
    deadline = time.time() + TIMEOUT
    while time.time() < deadline:
        time.sleep(poll_every)
        status = http("GET", polling_url, headers)
        state = status.get("status")
        if state == "Ready":
            sample = (status.get("result") or {}).get("sample")
            data = http("GET", sample, raw=True)  # signed URL, expires in 10 minutes
            return Result([Output(data)])
        if state in ("Error", "Failed", "Request Moderated", "Content Moderated"):
            return Result([], f"FLUX status {state}: {json.dumps(status.get('details') or status)[:800]}")
    raise GenError("FLUX request timed out")


# --------------------------------------------------------------------------------------------
# Recraft
# --------------------------------------------------------------------------------------------

def hex_to_rgb(value):
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    return [int(value[i:i + 2], 16) for i in (0, 2, 4)]


def recraft_request(job, model):
    body = {"prompt": job.prompt, "model": model}
    if job.aspect_ratio:
        body["size"] = nearest_ratio(job.aspect_ratio, RECRAFT_RATIOS)
    if job.colors:
        body["controls"] = {"colors": [{"rgb": hex_to_rgb(c)} for c in job.colors]}
    return f"{RECRAFT_BASE}/images/generations", body


def recraft_generate(job, model, key, dry_run=False):
    if job.images or job.mask:
        raise GenError("Recraft generation takes no input images here; use gemini, openai or flux for edits")
    if job.transparent or job.upscale or job.svg:
        raise GenError("with Recraft use --vector for SVG; --transparent/--upscale/--svg need gemini")
    url, body = recraft_request(job, model)
    if dry_run:
        return Result(request={"url": url, "body": redact(body)})
    resp = http("POST", url, {"Authorization": f"Bearer {key}"}, body)
    outputs = []
    for item in resp.get("data") or []:
        if item.get("b64_json"):
            data = base64.b64decode(item["b64_json"])
        elif item.get("url"):
            data = http("GET", item["url"], raw=True)
        else:
            continue
        out = Output(data)
        if out.mime == "image/svg+xml":
            out.role = "svg"
        outputs.append(out)
    return Result(outputs, "" if outputs else json.dumps(resp)[:1000])


# --------------------------------------------------------------------------------------------
# Running jobs and saving files
# --------------------------------------------------------------------------------------------

def with_colors(prompt, colors):
    if not colors:
        return prompt
    return f"{prompt}\nUse this exact color palette: {', '.join(colors)}."


def generate(job, provider, model, key, state=None, followup=False, n=1, dry_run=False):
    if provider == "gemini":
        return gemini_generate(job, model, key, state=state, followup=followup, dry_run=dry_run)
    if provider == "openai":
        return openai_generate(job, model, key, n=n, dry_run=dry_run)
    if provider == "flux":
        return flux_generate(job, model, key, dry_run=dry_run)
    if provider == "recraft":
        return recraft_generate(job, model, key, dry_run=dry_run)
    raise GenError(f"unknown provider {provider}")


def estimate_cost(provider, model, job):
    if provider == "gemini":
        return PRICES.get((model, job.size or "1K"))
    if provider == "openai":
        base = "gpt-image-2" if model.startswith("gpt-image-2") and "." not in model else model
        quality = job.quality or {"draft": "low", "standard": "medium", "best": "high"}[job.tier]
        return PRICES.get((base, quality))
    if provider == "flux":
        return PRICES.get((model, "fast" if job.tier == "draft" else "quality")) or PRICES.get((model, "1k"))
    return PRICES.get((model, None))


def fit_to_size(image, width, height):
    """Center-crop to the target aspect ratio, then resize to exact pixel dimensions."""
    from PIL import Image
    src_w, src_h = image.size
    target = width / height
    if src_w / src_h > target:
        new_w = round(src_h * target)
        left = (src_w - new_w) // 2
        image = image.crop((left, 0, left + new_w, src_h))
    else:
        new_h = round(src_w / target)
        top = (src_h - new_h) // 2
        image = image.crop((0, top, src_w, top + new_h))
    return image.resize((width, height), Image.LANCZOS)


def save_output(out, path, resize=None):
    """Write one output. Converts raster formats to match the path's extension and applies
    --resize. Returns the path actually written."""
    ensure_parent_dir(path)
    root, ext = os.path.splitext(path)
    ext = ext.lower()
    if out.mime == "image/svg+xml":
        path = path if ext == ".svg" else root + ".svg"
        with open(path, "wb") as f:
            f.write(out.data)
        return path
    want = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}.get(ext)
    native = ext_for(out.mime)
    if not want:
        path = root + native
    if resize or (want and native not in ((".jpg", ".jpeg") if want == "JPEG" else (ext,))):
        try:
            import io
            from PIL import Image
        except ImportError:
            if resize:
                raise GenError("--resize needs Pillow: pip install Pillow")
            path = root + native  # keep the native format rather than mislabel it
            with open(path, "wb") as f:
                f.write(out.data)
            return path
        image = Image.open(io.BytesIO(out.data))
        if resize:
            image = fit_to_size(image, *resize)
        if want == "JPEG" and image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGB")
        image.save(path, want or None)
        return path
    with open(path, "wb") as f:
        f.write(out.data)
    return path


def contact_sheet(paths, out_path):
    """Grid of variants with big index labels, so one look compares them all."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    images = []
    for p in paths:
        try:
            images.append(Image.open(p).convert("RGB"))
        except Exception:
            continue
    if len(images) < 2:
        return None
    cell = 512
    cols = 2 if len(images) <= 4 else 3
    rows = math.ceil(len(images) / cols)
    thumbs = []
    for im in images:
        im = im.copy()
        im.thumbnail((cell, cell))
        thumbs.append(im)
    th = max(t.height for t in thumbs)
    pad = 16
    sheet = Image.new("RGB", (cols * (cell + pad) + pad, rows * (th + pad) + pad), (245, 245, 245))
    draw = ImageDraw.Draw(sheet)
    try:
        from PIL import ImageFont
        font = ImageFont.load_default(size=32)
    except (ImportError, TypeError):  # Pillow < 10.1 has no sized default font
        font = None
    for i, t in enumerate(thumbs):
        x = pad + (i % cols) * (cell + pad) + (cell - t.width) // 2
        y = pad + (i // cols) * (th + pad)
        sheet.paste(t, (x, y))
        draw.rectangle((x, y, x + 52, y + 52), fill=(0, 0, 0))
        draw.text((x + 26, y + 26), str(i + 1), fill=(255, 255, 255), font=font, anchor="mm")
    ensure_parent_dir(out_path)
    sheet.save(out_path)
    return out_path


def ensure_parent_dir(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def numbered(path, index, sep="_"):
    root, ext = os.path.splitext(path)
    return f"{root}{sep}{index}{ext or '.png'}"


def write_result(result, path, resize):
    """Save a result's files. SVG results also get a PNG preview next to them."""
    written = []
    if not result.outputs:
        return written
    svgs = [o for o in result.outputs if o.role == "svg"]
    if svgs:
        root = os.path.splitext(path)[0]
        written.append(save_output(svgs[0], root + ".svg"))
        previews = [o for o in result.outputs if o.role in ("preview", "image")]
        if previews:
            written.append(save_output(previews[0], root + ".png", resize))
        return written
    written.append(save_output(result.outputs[0], path, resize))
    for i, extra in enumerate(result.outputs[1:], start=2):  # e.g. layer decompositions
        written.append(save_output(extra, numbered(path, f"part{i}"), resize))
    return written


def report_failure(path, result):
    print(f"No image returned for {path}.", file=sys.stderr)
    if result.text:
        print(f"Model said: {result.text}", file=sys.stderr)


def run(job, output, variants=1, followups=(), followup_outputs=(), resize=None, dry_run=False,
        meta=False, env=None, quiet=False):
    has_key = api_key(job.provider, env) if job.provider != "auto" else api_key_any(env)
    if dry_run and not has_key:  # show the request routing would make if every key were set
        provider = choose_provider(job, {KEY_ENV[p][0]: "dry-run" for p in PROVIDERS})
    else:
        provider = choose_provider(job, env)
    model = resolve_model(job, provider)
    key = api_key(provider, env)
    cost = estimate_cost(provider, model, job)
    if not quiet:
        price = f", ~${cost:.3f}/image list price" if cost else ""
        print(f"[imagegen] {provider} / {model}{price}", file=sys.stderr)

    if dry_run:
        result = generate(job, provider, model, key, n=variants, dry_run=True)
        print(json.dumps({"provider": provider, "model": model, "variants": variants,
                          "estimated_usd_per_image": cost, **result.request}, indent=2))
        return True

    ok = True
    written = []
    if variants > 1:
        paths = [numbered(output, i) for i in range(1, variants + 1)]
        if provider == "openai":
            result = generate(job, provider, model, key, n=variants)
            results = [Result([o], result.text) for o in result.outputs]
            results += [Result([], result.text)] * (variants - len(results))
        else:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(variants, 4)) as pool:
                futures = [pool.submit(generate, job, provider, model, key) for _ in paths]
                results = []
                for f in futures:
                    try:
                        results.append(f.result())
                    except GenError as e:
                        results.append(Result([], str(e)))
        for path, result in zip(paths, results):
            files = write_result(result, path, resize)
            if not files:
                report_failure(path, result)
                ok = False
            written += files
        sheet = contact_sheet([w for w in written if not w.endswith(".svg")],
                              os.path.splitext(output)[0] + "_sheet.png")
        if sheet:
            written.append(sheet)
    else:
        result = generate(job, provider, model, key)
        files = write_result(result, output, resize)
        if not files:
            report_failure(output, result)
            return False
        written += files
        state, last = result.state, files[0]
        for i, text in enumerate(followups, start=2):
            path = followup_outputs[i - 2] if i - 2 < len(followup_outputs) else numbered(output, i)
            if provider == "gemini":
                step = job.copy(prompt=text, images=[])
                result = generate(step, provider, model, key, state=state, followup=True)
            elif provider in ("openai", "flux"):
                step = job.copy(prompt=text, images=[last], mask=None)  # edit the previous output
                result = generate(step, provider, model, key)
            else:
                raise GenError(f"--then is not supported for {provider}")
            files = write_result(result, path, resize)
            if not files:
                report_failure(path, result)
                ok = False
                break
            written += files
            state, last = result.state, files[0]
        if result.text and not quiet:
            print(f"Model said: {result.text}", file=sys.stderr)

    for path in written:
        print(f"Saved: {path}")
    if meta:
        meta_path = os.path.splitext(output)[0] + ".json"
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump({"provider": provider, "model": model, "prompt": job.prompt, "images": job.images,
                       "aspect_ratio": job.aspect_ratio, "size": job.size, "tier": job.tier,
                       "followups": list(followups), "files": written,
                       "estimated_usd_per_image": cost, "created": time.strftime("%Y-%m-%dT%H:%M:%S")},
                      f, indent=2)
        print(f"Saved: {meta_path}")
    return ok


def api_key_any(env=None):
    return any(api_key(p, env) for p in PROVIDERS)


def list_models():
    print("Default models by provider and --tier (override with --model):\n")
    for provider in PROVIDERS:
        tiers = DEFAULT_MODELS[provider]
        keys = " or ".join(KEY_ENV[provider])
        print(f"  {provider:8} draft={tiers['draft']}  standard={tiers['standard']}  best={tiers['best']}  [{keys}]")
    print("\nGemini models (sizes / aspect ratios):")
    for model, (label, sizes, ratios, _) in GEMINI_MODELS.items():
        extreme = "all 14 ratios" if ratios == GEMINI_ALL else "no 1:4/4:1/1:8/8:1"
        print(f"  {model:32} {label:28} {'/'.join(sizes):18} {extreme}")
    print("\nSpecial modes: --svg, --transparent, --upscale -> gemini-nano-banana-3; "
          "--vector -> recraftv4_1_vector; --mask -> openai or flux")


def parse_resize(value):
    try:
        w, h = value.lower().split("x")
        return int(w), int(h)
    except ValueError:
        raise argparse.ArgumentTypeError("--resize must look like WIDTHxHEIGHT, e.g. 1080x1350")


def parse_colors(value):
    colors = [c.strip() for c in value.split(",") if c.strip()]
    for c in colors:
        try:
            hex_to_rgb(c)
        except ValueError:
            raise argparse.ArgumentTypeError(f"not a hex color: {c}")
    return colors


def build_parser():
    p = argparse.ArgumentParser(description="Generate and edit images with Gemini, OpenAI, FLUX or Recraft.",
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group()
    src.add_argument("--prompt", help="Text prompt")
    src.add_argument("--prompt-file", help="Read the prompt from a text file")
    p.add_argument("--image", action="append", default=[],
                   help=f"Input/reference image (repeatable, up to {MAX_INPUT_IMAGES})")
    p.add_argument("--output", default="output.png", help="Output path (.png, .jpg, .webp, .svg)")
    p.add_argument("--provider", choices=["auto"] + PROVIDERS, default="auto")
    p.add_argument("--model", help="Exact model id (see --list-models)")
    p.add_argument("--tier", choices=TIERS, default="best",
                   help="draft = fast and cheap for exploring; best = final quality (default)")
    p.add_argument("--aspect-ratio", choices=ASPECT_RATIOS, help="Output aspect ratio")
    p.add_argument("--size", choices=SIZES, help="Output resolution tier")
    p.add_argument("--resize", type=parse_resize, help="Center-crop and resize to exact WIDTHxHEIGHT")
    p.add_argument("--variants", type=int, default=1, help="Generate N options plus a numbered contact sheet")
    p.add_argument("--then", dest="followups", action="append", default=[],
                   help="Follow-up edit applied to the previous result (repeatable)")
    p.add_argument("--output-then", dest="followup_outputs", action="append", default=[],
                   help="Output path for each --then, in order (default: <output>_2.png, _3 ...)")
    p.add_argument("--transparent", action="store_true", help="Real transparent background (PNG with alpha)")
    p.add_argument("--svg", action="store_true",
                   help="Layered SVG with editable <text> plus a PNG preview (Nano Banana 3)")
    p.add_argument("--vector", action="store_true", help="True vector SVG paths (Recraft)")
    p.add_argument("--upscale", action="store_true", help="Upscale --image to --size (Nano Banana 3)")
    p.add_argument("--mask", help="Mask PNG for a local edit of the first --image: white = change, black = keep (OpenAI, FLUX 3.1)")
    p.add_argument("--colors", type=parse_colors, default=[],
                   help="Brand hex colors, comma-separated (Recraft color controls; added to the prompt elsewhere)")
    p.add_argument("--search", action="store_true", help="Ground the image in live web search (Gemini, FLUX 3.1)")
    p.add_argument("--thinking", choices=["minimal", "medium", "high"], help="Gemini thinking level")
    p.add_argument("--quality", help="OpenAI quality override: low, medium, high, xhigh, max")
    p.add_argument("--meta", action="store_true", help="Write <output>.json with the prompt, model and settings")
    p.add_argument("--dry-run", action="store_true", help="Print the request that would be sent and exit")
    p.add_argument("--list-models", action="store_true", help="Show default models and capabilities")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.list_models:
        list_models()
        return 0
    if args.prompt_file:
        with open(args.prompt_file, encoding="utf-8") as f:
            prompt = f.read().strip()
    else:
        prompt = args.prompt or ""
    if not prompt and not args.upscale:
        print("Error: --prompt or --prompt-file is required", file=sys.stderr)
        return 2
    if len(args.image) > MAX_INPUT_IMAGES:
        print(f"Error: at most {MAX_INPUT_IMAGES} input images", file=sys.stderr)
        return 2
    if args.variants < 1 or args.variants > 8:
        print("Error: --variants must be 1-8", file=sys.stderr)
        return 2
    if args.variants > 1 and args.followups:
        print("Error: pick a variant first, then refine it with --image <pick> --then ...", file=sys.stderr)
        return 2
    job = Job(prompt, args.image, args.provider, args.model, args.tier, args.aspect_ratio, args.size,
              args.mask, args.transparent, args.svg, args.vector, args.upscale, args.search,
              args.thinking, args.colors, args.quality)
    try:
        ok = run(job, args.output, args.variants, args.followups, args.followup_outputs,
                 args.resize, args.dry_run, args.meta)
    except GenError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
