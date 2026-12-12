#!/usr/bin/env python3
"""
videogen.py -- generate short videos (3-15 s, native audio) with Gemini Omni Flash.

As of December 2026 the API options are: Gemini Omni (gemini-omni-1.2-flash, the Veo successor
in the Gemini API). OpenAI's Sora API and the Veo previews were shut down in 2026.
Needs GEMINI_API_KEY. Standard library only; ffmpeg is optional (used by --frames).

Examples:
  videogen.py --prompt "Slow push-in on a ceramic mug, steam rising, warm light" --output mug.mp4
  videogen.py --first-frame poster.png --prompt "The shapes slide into place, text stays still" \
      --duration 6 --aspect-ratio 9:16 --output reel.mp4
  videogen.py --first-frame a.png --last-frame b.png --prompt "Smooth morph" --duration 5 --output morph.mp4
  videogen.py --ref product.png --prompt "The bottle spins on a pedestal" --output spin.mp4
  videogen.py --prompt "..." --output v1.mp4 --then "Extend: camera pulls back to reveal the shop"
  videogen.py --prompt "..." --resolution 360p --duration 3 --output draft.mp4 --frames 6   # cheap draft + filmstrip
  videogen.py --prompt "..." --dry-run
"""

import argparse
import base64
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

MODEL = "gemini-omni-1.2-flash"
BASE = "https://generativelanguage.googleapis.com/v1beta"
ASPECT_RATIOS = ["16:9", "9:16"]
RESOLUTIONS = ["360p", "720p", "1080p", "4k"]
MIN_SECONDS, MAX_SECONDS = 3, 15
MAX_REFS = 6
# Approximate USD per second of output (billed per output token; 2026-12 list price)
PRICE_PER_SECOND = {"360p": 0.023, "720p": 0.07, "1080p": 0.104, "4k": 0.209}
TIMEOUT = 600


class VideoError(Exception):
    pass


def http(method, url, key, body=None, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"x-goog-api-key": key}
    if body is not None:
        headers["Content-Type"] = "application/json"
    for attempt in range(3):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                payload = resp.read()
                return payload if raw else json.loads(payload or b"{}")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:2000]
            if e.code in (429, 503) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            raise VideoError(f"HTTP {e.code}: {detail}")
        except urllib.error.URLError as e:
            raise VideoError(f"network error: {e.reason}")


def image_part(path):
    if not os.path.isfile(path):
        raise VideoError(f"file not found: {path}")
    mime = mimetypes.guess_type(path)[0] or "image/png"
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    kind = "video" if mime.startswith("video/") else "image"
    return {"type": kind, "mime_type": mime, "data": data}


def build_input(prompt, first_frame=None, last_frame=None, refs=(), ref_video=None):
    """Interleave short role labels with the media so the model knows what each input is for."""
    parts = []
    if first_frame:
        parts += [{"type": "text", "text": "First frame of the video:"}, image_part(first_frame)]
    if last_frame:
        parts += [{"type": "text", "text": "Last frame of the video:"}, image_part(last_frame)]
    for i, ref in enumerate(refs, 1):
        parts += [{"type": "text", "text": f"Reference image {i} (keep this subject's look consistent):"},
                  image_part(ref)]
    if ref_video:
        parts += [{"type": "text", "text": "Reference video (match its motion):"}, image_part(ref_video)]
    if not parts:
        return prompt
    parts.append({"type": "text", "text": prompt})
    return parts


def build_request(prompt, duration=None, aspect_ratio=None, resolution=None, first_frame=None,
                  last_frame=None, refs=(), ref_video=None, previous_id=None, model=MODEL):
    fmt = {"type": "video"}
    if duration:
        fmt["duration"] = f"{int(duration)}s"
    if aspect_ratio:
        fmt["aspect_ratio"] = aspect_ratio
    if resolution:
        fmt["resolution"] = resolution
    body = {"model": model, "input": build_input(prompt, first_frame, last_frame, refs, ref_video),
            "response_format": fmt}
    if previous_id:
        body["previous_interaction_id"] = previous_id
    return f"{BASE}/interactions", body


def extract_video(resp, key):
    texts = []
    for step in resp.get("steps") or []:
        if step.get("type") != "model_output":
            continue
        for block in step.get("content") or []:
            if block.get("type") == "video":
                if block.get("data"):
                    return base64.b64decode(block["data"]), ""
                uri = block.get("uri")
                if uri:
                    return download_uri(uri, key), ""
            elif block.get("type") == "text" and block.get("text"):
                texts.append(block["text"])
    if resp.get("status") not in (None, "completed"):
        texts.append(f"status: {resp.get('status')}")
    return None, "\n".join(texts)


def download_uri(uri, key):
    """Large videos can come back as a Files API URI instead of inline bytes."""
    if "/files/" in uri and "generativelanguage" in uri:
        file_url = uri.split("?")[0].replace(":download", "")
        deadline = time.time() + TIMEOUT
        while time.time() < deadline:
            info = http("GET", file_url, key)
            if info.get("state") in (None, "ACTIVE"):
                break
            if info.get("state") == "FAILED":
                raise VideoError("video file processing failed")
            time.sleep(5)
        return http("GET", f"{file_url}:download?alt=media", key, raw=True)
    return http("GET", uri, key, raw=True)


def filmstrip(video_path, count, out_path):
    """Pull evenly spaced frames into one image so a single look reviews the whole clip."""
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("Note: install ffmpeg to get --frames filmstrips", file=sys.stderr)
        return None
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                            video_path], capture_output=True, text=True)
    try:
        duration = float(probe.stdout.strip())
    except ValueError:
        return None
    fps = count / duration
    cols = min(count, 3)
    rows = -(-count // cols)
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", video_path, "-vf",
           f"fps={fps:.4f},scale=480:-2,tile={cols}x{rows}:padding=8:color=white", "-frames:v", "1", out_path]
    return out_path if subprocess.run(cmd).returncode == 0 else None


def numbered(path, index):
    root, ext = os.path.splitext(path)
    return f"{root}_{index}{ext or '.mp4'}"


def main(argv=None):
    p = argparse.ArgumentParser(description="Generate short videos with Gemini Omni Flash")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--prompt", help="What happens: subject, action, camera, light, sound")
    src.add_argument("--prompt-file", help="Read the prompt from a file")
    p.add_argument("--output", default="video.mp4")
    p.add_argument("--duration", type=int, help=f"Seconds, {MIN_SECONDS}-{MAX_SECONDS} (default 10)")
    p.add_argument("--aspect-ratio", choices=ASPECT_RATIOS, help="16:9 (default) or 9:16")
    p.add_argument("--resolution", choices=RESOLUTIONS, help="360p for drafts; 720p default; 1080p/4k upscaled")
    p.add_argument("--first-frame", help="Image the video starts on (image-to-video)")
    p.add_argument("--last-frame", help="Image the video ends on (needs --first-frame; 3-10 s)")
    p.add_argument("--ref", action="append", default=[], help=f"Subject reference image (repeatable, max {MAX_REFS})")
    p.add_argument("--ref-video", help="Reference video for motion (<= 3 s)")
    p.add_argument("--then", dest="followups", action="append", default=[],
                   help="Extend or edit the previous clip (3-10 s per turn, 30 s total)")
    p.add_argument("--model", default=MODEL)
    p.add_argument("--frames", type=int, default=0, help="Also save a filmstrip of N frames (needs ffmpeg)")
    p.add_argument("--dry-run", action="store_true", help="Print the request and exit")
    args = p.parse_args(argv)

    prompt = open(args.prompt_file, encoding="utf-8").read().strip() if args.prompt_file else args.prompt
    if args.duration is not None and not MIN_SECONDS <= args.duration <= MAX_SECONDS:
        p.error(f"--duration must be {MIN_SECONDS}-{MAX_SECONDS}")
    if args.last_frame and not args.first_frame:
        p.error("--last-frame needs --first-frame")
    if args.last_frame and (args.duration or 10) > 10:
        p.error("first/last-frame interpolation supports 3-10 s; pass --duration 10 or less")
    if len(args.ref) > MAX_REFS:
        p.error(f"at most {MAX_REFS} --ref images")

    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    resolution = args.resolution or "720p"
    seconds = args.duration or 10
    cost = PRICE_PER_SECOND.get(resolution, 0) * seconds
    try:
        url, body = build_request(prompt, args.duration, args.aspect_ratio, args.resolution, args.first_frame,
                                  args.last_frame, args.ref, args.ref_video, model=args.model)
    except VideoError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    if args.dry_run:
        def short(o):
            if isinstance(o, dict):
                return {k: short(v) for k, v in o.items()}
            if isinstance(o, list):
                return [short(v) for v in o]
            return f"<{len(o)} chars>" if isinstance(o, str) and len(o) > 300 else o
        print(json.dumps({"url": url, "estimated_usd": round(cost, 3), "body": short(body)}, indent=2))
        return 0
    if not key:
        print("Error: GEMINI_API_KEY is not set", file=sys.stderr)
        return 1

    print(f"[videogen] {args.model}, {seconds}s {resolution}, ~${cost:.2f} list price", file=sys.stderr)
    outputs, ok = [], True
    try:
        os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
        resp = http("POST", url, key, body)
        video, text = extract_video(resp, key)
        if video is None:
            print(f"No video returned. {text}", file=sys.stderr)
            return 1
        with open(args.output, "wb") as f:
            f.write(video)
        outputs.append(args.output)
        previous = resp.get("id")
        for i, followup in enumerate(args.followups, start=2):
            extend = min(args.duration or 10, 10)  # each turn adds 3-10 s; the reply is the whole clip
            url, body = build_request(followup, extend, args.aspect_ratio, args.resolution,
                                      previous_id=previous, model=args.model)
            resp = http("POST", url, key, body)
            video, text = extract_video(resp, key)
            if video is None:
                print(f"No video for --then {i - 1}. {text}", file=sys.stderr)
                ok = False
                break
            path = numbered(args.output, i)
            with open(path, "wb") as f:
                f.write(video)
            outputs.append(path)
            previous = resp.get("id")
    except VideoError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    for path in outputs:
        print(f"Saved: {path}")
        if args.frames:
            strip = filmstrip(path, args.frames, os.path.splitext(path)[0] + "_frames.png")
            if strip:
                print(f"Saved: {strip}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
