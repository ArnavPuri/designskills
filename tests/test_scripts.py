"""
Unit tests for the scripts bundled with the skills. Offline: no API keys needed.

    python -m unittest discover tests -v

Browser tests (render.mjs, audit.mjs) run only when Node and Playwright are available.
"""

import base64
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")


def load(name, relpath):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SKILLS, relpath))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(*cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, text=True)


def playwright_available():
    if not shutil.which("node"):
        return False
    probe = ("import('playwright').then(()=>process.exit(0)).catch(()=>{"
             "try{const r=require('child_process').execSync('npm root -g').toString().trim();"
             "require(require('path').join(r,'playwright'));process.exit(0)}catch(e){process.exit(1)}})")
    return subprocess.run(["node", "-e", probe], capture_output=True).returncode == 0


class ContrastTests(unittest.TestCase):
    def setUp(self):
        self.c = load("contrast", "design-context/scripts/contrast.py")

    def test_known_ratios(self):
        self.assertAlmostEqual(self.c.check_pair("#000", "#fff")["ratio"], 21.0)
        self.assertAlmostEqual(self.c.check_pair("#737373", "#ffffff")["ratio"], 4.74, places=2)
        self.assertAlmostEqual(self.c.check_pair("#2563EB", "#FFFFFF")["ratio"], 5.17, places=2)

    def test_color_formats(self):
        for value in ("#fff", "#ffffff", "#ffffffcc", "rgb(255 255 255)", "rgb(255, 255, 255)", "oklch(1 0 0)"):
            self.assertEqual(self.c.to_hex(self.c.parse_color(value)), "#ffffff", value)
        with self.assertRaises(ValueError):
            self.c.parse_color("blue-ish")

    def test_suggestion_passes(self):
        for fg, bg in (("#F59E0B", "#ffffff"), ("#10B981", "#ffffff"), ("#555555", "#000000")):
            result = self.c.check_pair(fg, bg)
            self.assertFalse(result["pass"])
            self.assertTrue(self.c.check_pair(result["suggestion"], bg)["pass"], result)

    def test_context_file(self):
        results, skipped = self.c.check_context(os.path.join(ROOT, "evals", "fixtures", "design-context.md"))
        self.assertEqual(skipped, [])
        self.assertTrue(all(r["pass"] for r in results), [r for r in results if not r["pass"]])

    def test_cli_exit_codes(self):
        script = os.path.join(SKILLS, "design-context", "scripts", "contrast.py")
        self.assertEqual(run(sys.executable, script, "#000", "#fff").returncode, 0)
        self.assertEqual(run(sys.executable, script, "#bbb", "#fff").returncode, 1)
        out = run(sys.executable, script, "--json", "#bbb", "#fff")
        self.assertIn("suggestion", json.loads(out.stdout)["results"][0])


class PaletteTests(unittest.TestCase):
    def setUp(self):
        self.p = load("palette", "color-palette/scripts/palette.py")

    def test_scale_is_monotonic_and_round_trips(self):
        L, C, H = self.p.hex_to_oklch("#2563eb")
        scale = self.p.build_scale(H, C)
        self.assertEqual([s["step"] for s in scale], [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950])
        whites = [s["on_white"] for s in scale]
        self.assertEqual(whites, sorted(whites), "contrast on white should rise with each step")
        step500 = scale[5]["hex"]
        self.assertLess(sum(abs(int(step500[i:i + 2], 16) - int("2563eb"[i - 1:i + 1], 16)) for i in (1, 3, 5)), 12)

    def test_css_output(self):
        out = run(sys.executable, os.path.join(SKILLS, "color-palette", "scripts", "palette.py"),
                  "250", "0.02", "--name", "gray", "--css")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("--gray-500:", out.stdout)


def png_bytes(size=(1600, 200), color="red", mode="RGB"):
    from PIL import Image
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()


class ImagegenRequestTests(unittest.TestCase):
    """imagegen.py request building and model routing. Pure functions: no network, no keys."""

    def setUp(self):
        self.g = load("imagegen", "image-generation/scripts/imagegen.py")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.img = os.path.join(self.tmp, "in.png")
        with open(self.img, "wb") as f:
            f.write(b"\x89PNG fake")

    def provider(self, env, **job):
        return self.g.choose_provider(self.g.Job("p", **job), env)

    def test_auto_provider_routing(self):
        everything = {"GEMINI_API_KEY": "g", "OPENAI_API_KEY": "o", "BFL_API_KEY": "b", "RECRAFT_API_TOKEN": "r"}
        self.assertEqual(self.provider(everything), "gemini")
        self.assertEqual(self.provider(everything, vector=True), "recraft")
        self.assertEqual(self.provider(everything, mask="m.png", images=[self.img]), "openai")
        self.assertEqual(self.provider({"BFL_API_KEY": "b"}, mask="m.png"), "flux")
        self.assertEqual(self.provider({"OPENAI_API_KEY": "o"}, transparent=True), "openai")
        self.assertEqual(self.provider({"RECRAFT_API_TOKEN": "r", "BFL_API_KEY": "b"}, images=[self.img]), "flux")
        with self.assertRaisesRegex(self.g.GenError, "RECRAFT"):
            self.provider({"GEMINI_API_KEY": "g"}, vector=True)
        with self.assertRaisesRegex(self.g.GenError, "no image API key"):
            self.provider({})
        with self.assertRaisesRegex(self.g.GenError, "OPENAI_API_KEY"):
            self.provider({}, provider="openai")

    def test_model_tiers_and_special_modes(self):
        Job, rm = self.g.Job, self.g.resolve_model
        self.assertEqual(rm(Job("p"), "gemini"), "gemini-nano-banana-3")
        self.assertEqual(rm(Job("p", tier="draft"), "gemini"), "gemini-3.1-flash-lite-image")
        self.assertEqual(rm(Job("p", tier="draft", svg=True), "gemini"), "gemini-nano-banana-3")
        self.assertEqual(rm(Job("p", vector=True), "recraft"), "recraftv4_1_vector")
        self.assertEqual(rm(Job("p", transparent=True), "openai"), "gpt-image-2.5-sunburst")
        self.assertEqual(rm(Job("p", model="x"), "gemini"), "x")
        for provider, tiers in self.g.DEFAULT_MODELS.items():
            for model in tiers.values():
                self.assertIn(model, self.g.KNOWN_MODELS, provider)

    def test_gemini_generate_content_body(self):
        job = self.g.Job("poster", images=[self.img], aspect_ratio="4:5", size="2K", thinking="high", search=True,
                         colors=["#112233"])
        url, body = self.g.gemini_content_request(job, "gemini-nano-banana-3")
        self.assertTrue(url.endswith("/models/gemini-nano-banana-3:generateContent"))
        parts = body["contents"][0]["parts"]
        self.assertEqual(parts[0]["inlineData"]["mimeType"], "image/png")
        self.assertIn("#112233", parts[-1]["text"])
        cfg = body["generationConfig"]
        self.assertEqual(cfg["imageConfig"], {"aspectRatio": "4:5", "imageSize": "2K"})
        self.assertEqual(cfg["thinkingConfig"], {"thinkingLevel": "high"})
        self.assertEqual(body["tools"], [{"google_search": {}}])

    def test_gemini_interactions_body(self):
        url, body = self.g.gemini_interaction_request(self.g.Job("p", svg=True, aspect_ratio="3:4"), "gemini-nano-banana-3")
        self.assertTrue(url.endswith("/interactions"))
        self.assertEqual(body["generation_config"]["image_config"], {"task": "svg_layering"})
        self.assertEqual(body["response_format"], {"type": "image", "aspect_ratio": "3:4"})
        _, body = self.g.gemini_interaction_request(self.g.Job("p", transparent=True), "gemini-nano-banana-3")
        self.assertEqual(body["response_format"]["background"], "transparent")
        self.assertEqual(body["response_format"]["mime_type"], "image/png")
        _, body = self.g.gemini_interaction_request(self.g.Job("", images=[self.img], upscale=True, size="4K"),
                                                    "gemini-nano-banana-3", previous_id="abc")
        self.assertEqual(body["input"][0]["type"], "image")
        self.assertEqual(body["generation_config"]["image_config"], {"task": "upscale"})
        self.assertEqual(body["previous_interaction_id"], "abc")

    def test_gemini_capability_errors(self):
        v = self.g.gemini_validate
        with self.assertRaisesRegex(self.g.GenError, "16:9|21:9"):
            v(self.g.Job("p", aspect_ratio="8:1"), "gemini-3-pro-image")
        with self.assertRaisesRegex(self.g.GenError, "sizes"):
            v(self.g.Job("p", size="512"), "gemini-nano-banana-3")
        with self.assertRaisesRegex(self.g.GenError, "nano-banana-3"):
            v(self.g.Job("p", svg=True), "gemini-nano-banana-2.1")
        with self.assertRaisesRegex(self.g.GenError, "mask"):
            v(self.g.Job("p", mask="m.png"), "gemini-nano-banana-3")
        v(self.g.Job("p", aspect_ratio="8:1", size="8K"), "gemini-nano-banana-3")  # fine

    def test_openai_sizes(self):
        for ratio in ("1:1", "16:9", "9:16", "8:1", "4:5", "21:9"):
            for size in ("1K", "2K", "4K"):
                w, h = map(int, self.g.openai_size("gpt-image-2.6-flare", ratio, size).split("x"))
                self.assertEqual((w % 16, h % 16), (0, 0), (ratio, size))
                self.assertLessEqual(max(w, h), 3840)
                self.assertLessEqual(max(w / h, h / w), 3.0 + 1e-6)
                self.assertGreaterEqual(w * h, 655_360 * 0.95)
        self.assertEqual(self.g.openai_size("gpt-image-2.6-flare", None, None), "auto")
        self.assertEqual(self.g.openai_size("gpt-image-1.5", "16:9", "1K"), "1536x1024")

    def test_openai_edit_with_converted_mask(self):
        from PIL import Image
        mask = os.path.join(self.tmp, "mask.png")
        Image.new("L", (8, 8), 0).save(mask)  # all black = keep everything
        Image.new("L", (4, 8), 255).save(os.path.join(self.tmp, "white.png"))
        job = self.g.Job("swap", images=[self.img], mask=mask, tier="draft")
        url, body = self.g.openai_request(job, "gpt-image-2.6-sunburst", n=2)
        self.assertTrue(url.endswith("/images/edits"))
        self.assertEqual((body["quality"], body["n"]), ("low", 2))
        self.assertTrue(body["images"][0]["image_url"].startswith("data:image/png;base64,"))
        converted = Image.open(io.BytesIO(base64.b64decode(body["mask"]["image_url"].split(",", 1)[1])))
        self.assertEqual(converted.getchannel("A").getextrema(), (255, 255))  # black -> opaque -> keep
        url, body = self.g.openai_request(self.g.Job("p", transparent=True), "gpt-image-2.5-sunburst")
        self.assertTrue(url.endswith("/images/generations"))
        self.assertEqual((body["background"], body["output_format"]), ("transparent", "png"))

    def test_flux_and_recraft_bodies(self):
        url, body = self.g.flux_request(self.g.Job("p", aspect_ratio="4:5", size="2K", tier="draft"), "flux-3.1-image")
        self.assertTrue(url.endswith("/flux-3.1-image"))
        self.assertEqual((body["aspect_ratio"], body["resolution"], body["mode"]), ("4:5", "2k", "fast"))
        _, body = self.g.flux_request(self.g.Job("p", aspect_ratio="8:1"), "flux-3.1-image")
        self.assertNotIn("aspect_ratio", body)
        self.assertAlmostEqual(body["width"] / body["height"], 8, delta=0.3)
        url, body = self.g.recraft_request(self.g.Job("logo", aspect_ratio="21:9", colors=["#ff0000", "0f0"]),
                                           "recraftv4_1_vector")
        self.assertTrue(url.endswith("/images/generations"))
        self.assertEqual(body["size"], "2:1")  # nearest Recraft ratio to 21:9
        self.assertEqual(body["controls"]["colors"], [{"rgb": [255, 0, 0]}, {"rgb": [0, 255, 0]}])
        with self.assertRaises(self.g.GenError):
            self.g.recraft_generate(self.g.Job("p", images=[self.img]), "recraftv4_1", "k")

    def test_parse_gemini_responses(self):
        data = base64.b64encode(png_bytes()).decode()
        resp = {"candidates": [{"content": {"role": "model", "parts": [
            {"text": "thinking...", "thought": True},
            {"inlineData": {"mimeType": "image/png", "data": data}},
            {"text": "Here you go"}]}}]}
        outputs, text, content = self.g.gemini_parse_content(resp)
        self.assertEqual((len(outputs), text, content["role"]), (1, "Here you go", "model"))
        outputs, text, _ = self.g.gemini_parse_content({"promptFeedback": {"blockReason": "SAFETY"}})
        self.assertEqual(outputs, [])
        self.assertIn("SAFETY", text)
        svg = base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'><text>Hi</text></svg>").decode()
        resp = {"id": "i1", "steps": [{"type": "thought"},
                                      {"type": "model_output", "content": [{"type": "image", "mime_type": "image/svg+xml", "data": svg}]},
                                      {"type": "model_output", "content": [{"type": "image", "mime_type": "image/png", "data": data}]}]}
        outputs, _ = self.g.gemini_parse_interaction(resp)
        self.assertEqual([o.role for o in outputs], ["svg", "preview"])


class ImagegenRunTests(unittest.TestCase):
    """imagegen.run() end to end with the HTTP layer stubbed."""

    def setUp(self):
        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed")
        self.g = load("imagegen_run", "image-generation/scripts/imagegen.py")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.calls = []
        self.env = {"GEMINI_API_KEY": "test"}

    def gemini_reply(self, with_image=True):
        parts = [{"text": "note"}]
        if with_image:
            parts.append({"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png_bytes()).decode()},
                          "thoughtSignature": "sig"})
        return {"candidates": [{"content": {"role": "model", "parts": parts}, "finishReason": "STOP"}]}

    def stub(self, reply):
        def fake_http(method, url, headers=None, body=None, **kw):
            self.calls.append((method, url, body))
            return reply(method, url, body) if callable(reply) else reply
        self.g.http = fake_http

    def run_job(self, out, **kw):
        job_kw = {k: kw.pop(k) for k in list(kw) if k in self.g.Job("").__dict__}
        return self.g.run(self.g.Job(job_kw.pop("prompt", "p"), **job_kw), out, env=self.env, quiet=True, **kw)

    def test_exact_resize_and_format_conversion(self):
        from PIL import Image
        self.stub(self.gemini_reply())
        out = os.path.join(self.tmp, "nested", "ad.jpg")
        self.assertTrue(self.run_job(out, aspect_ratio="8:1", resize=(728, 90)))
        self.assertEqual(Image.open(out).size, (728, 90))
        self.assertEqual(Image.open(out).format, "JPEG")
        self.assertEqual(self.calls[0][2]["generationConfig"]["imageConfig"]["aspectRatio"], "8:1")

    def test_multi_turn_sends_history_with_signatures(self):
        self.stub(self.gemini_reply())
        base = os.path.join(self.tmp, "v1.png")
        custom = os.path.join(self.tmp, "custom.png")
        self.assertTrue(self.run_job(base, followups=["a", "b"], followup_outputs=[custom], meta=True))
        self.assertTrue(os.path.exists(custom))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "v1_3.png")))
        last = self.calls[-1][2]["contents"]
        self.assertEqual([c["role"] for c in last], ["user", "model", "user", "model", "user"])
        self.assertEqual(last[1]["parts"][1]["thoughtSignature"], "sig")
        with open(os.path.join(self.tmp, "v1.json")) as f:
            self.assertEqual(json.load(f)["model"], "gemini-nano-banana-3")

    def test_variants_and_contact_sheet(self):
        self.stub(self.gemini_reply())
        out = os.path.join(self.tmp, "idea.png")
        self.assertTrue(self.run_job(out, tier="draft", variants=3))
        for name in ("idea_1.png", "idea_2.png", "idea_3.png", "idea_sheet.png"):
            self.assertTrue(os.path.exists(os.path.join(self.tmp, name)), name)
        self.assertEqual(len(self.calls), 3)
        self.assertIn("flash-lite", self.calls[0][1])

    def test_no_image_is_a_failure(self):
        self.stub(self.gemini_reply(with_image=False))
        self.assertFalse(self.run_job(os.path.join(self.tmp, "x.png")))

    def test_svg_writes_svg_and_preview(self):
        svg = base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'><text>A</text></svg>").decode()
        png = base64.b64encode(png_bytes()).decode()
        self.stub({"id": "i", "steps": [
            {"type": "model_output", "content": [{"type": "image", "mime_type": "image/svg+xml", "data": svg}]},
            {"type": "model_output", "content": [{"type": "image", "mime_type": "image/png", "data": png}]}]})
        self.assertTrue(self.run_job(os.path.join(self.tmp, "poster.svg"), svg=True))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "poster.svg")))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "poster.png")))
        self.assertIn("/interactions", self.calls[0][1])

    def test_flux_polling(self):
        self.env = {"BFL_API_KEY": "k"}
        image = png_bytes((64, 64))
        state = {"polls": 0}

        def reply(method, url, body):
            if method == "POST":
                return {"id": "1", "polling_url": "https://api.bfl.ai/v1/get_result?id=1"}
            if "get_result" in url:
                state["polls"] += 1
                return {"status": "Pending"} if state["polls"] < 2 else {"status": "Ready", "result": {"sample": "https://cdn/x.png"}}
            return image
        self.stub(reply)
        self.g.time.sleep = lambda s: None
        out = os.path.join(self.tmp, "f.png")
        self.assertTrue(self.run_job(out, provider="flux"))
        self.assertEqual(len([c for c in self.calls if c[0] == "POST"]), 1)  # billable submit happens once

    def test_cli_dry_run_and_wrapper(self):
        script = os.path.join(SKILLS, "image-generation", "scripts", "imagegen.py")
        proc = run(sys.executable, script, "--prompt", "x", "--provider", "openai", "--aspect-ratio", "16:9", "--dry-run")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["body"]["size"], "1360x768")
        wrapper = os.path.join(ROOT, "tools", "gemini-generate.py")
        proc = run(sys.executable, wrapper, "--prompt", "x", "--size", "2K", "--dry-run")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["provider"], "gemini")
        self.assertEqual(run(sys.executable, script, "--list-models").returncode, 0)


class VideogenTests(unittest.TestCase):
    def setUp(self):
        self.v = load("videogen", "video-generation/scripts/videogen.py")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.frame = os.path.join(self.tmp, "a.png")
        with open(self.frame, "wb") as f:
            f.write(b"\x89PNG fake")

    def test_request_shapes(self):
        url, body = self.v.build_request("spin", duration=6, aspect_ratio="9:16", resolution="1080p")
        self.assertTrue(url.endswith("/interactions"))
        self.assertEqual(body["input"], "spin")
        self.assertEqual(body["response_format"], {"type": "video", "duration": "6s", "aspect_ratio": "9:16",
                                                   "resolution": "1080p"})
        _, body = self.v.build_request("morph", first_frame=self.frame, last_frame=self.frame, refs=[self.frame],
                                       previous_id="prev")
        kinds = [p["type"] for p in body["input"]]
        self.assertEqual(kinds, ["text", "image", "text", "image", "text", "image", "text"])
        self.assertIn("First frame", body["input"][0]["text"])
        self.assertEqual(body["input"][-1]["text"], "morph")
        self.assertEqual(body["previous_interaction_id"], "prev")

    def test_extract_inline_video(self):
        resp = {"steps": [{"type": "model_output", "content": [
            {"type": "video", "mime_type": "video/mp4", "data": base64.b64encode(b"mp4bytes").decode()}]}]}
        self.assertEqual(self.v.extract_video(resp, "k"), (b"mp4bytes", ""))
        self.assertIsNone(self.v.extract_video({"status": "failed", "steps": []}, "k")[0])

    def test_cli_validation_and_dry_run(self):
        script = os.path.join(SKILLS, "video-generation", "scripts", "videogen.py")
        self.assertNotEqual(run(sys.executable, script, "--prompt", "x", "--last-frame", self.frame).returncode, 0)
        self.assertNotEqual(run(sys.executable, script, "--prompt", "x", "--duration", "20").returncode, 0)
        self.assertNotEqual(run(sys.executable, script, "--prompt", "x", "--first-frame", self.frame,
                                "--last-frame", self.frame, "--duration", "12").returncode, 0)
        proc = run(sys.executable, script, "--prompt", "x", "--duration", "10", "--resolution", "720p", "--dry-run")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertAlmostEqual(json.loads(proc.stdout)["estimated_usd"], 0.7)


class ExportSizesTests(unittest.TestCase):
    def setUp(self):
        try:
            from PIL import Image  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed")
        self.e = load("export_sizes", "image-generation/scripts/export-sizes.py")

    def test_crop_box_respects_focus_and_bounds(self):
        self.assertEqual(self.e.crop_box(1000, 1000, 1600, 900), (0, 219, 1000, 781))
        top = self.e.crop_box(1000, 1000, 1600, 900, focus=(0.5, 0.0))
        self.assertEqual(top[1], 0)
        bottom = self.e.crop_box(1000, 1000, 1600, 900, focus=(0.5, 1.0))
        self.assertEqual(bottom[3], 1000)

    def test_cli_exports_presets(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            master = os.path.join(tmp, "master.png")
            Image.new("RGB", (2048, 2048), "navy").save(master)
            script = os.path.join(SKILLS, "image-generation", "scripts", "export-sizes.py")
            out = run(sys.executable, script, master, "--presets", "og,instagram-story,leaderboard",
                      "--size", "300x250", "--out", os.path.join(tmp, "out"))
            self.assertEqual(out.returncode, 0, out.stderr)
            sizes = sorted(Image.open(os.path.join(tmp, "out", f)).size for f in os.listdir(os.path.join(tmp, "out")))
            self.assertEqual(sizes, [(300, 250), (728, 90), (1080, 1920), (1200, 630)])
            self.assertIn("keeps only", out.stderr)  # 8:1 crop from a square master warns
            self.assertEqual(out.stderr.count("keeps only"), 1)  # 9:16 keeps 56%, no warning


@unittest.skipUnless(playwright_available(), "Node + Playwright not available")
class BrowserScriptTests(unittest.TestCase):
    def test_render_exact_size(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "ad.png")
            proc = run("node", os.path.join(SKILLS, "graphic-design", "scripts", "render.mjs"),
                       os.path.join(FIXTURES, "overlay.html"), "--size", "300x250", "--scale", "2", "--out", out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(Image.open(out).size, (600, 500))

    def test_render_warns_on_overflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run("node", os.path.join(SKILLS, "graphic-design", "scripts", "render.mjs"),
                       os.path.join(FIXTURES, "flawed-page.html"), "--widths", "390", "--out",
                       os.path.join(tmp, "page.png"))
            self.assertEqual(proc.returncode, 3)
            self.assertIn("wider than", proc.stderr)

    def test_audit_finds_planted_flaws(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = run("node", os.path.join(SKILLS, "design-critique", "scripts", "audit.mjs"),
                       os.path.join(FIXTURES, "flawed-page.html"), tmp, "--widths", "390,1440", "--no-axe")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            mobile, structure = report["widths"]["mobile"], report["structure"]
            self.assertTrue(mobile["horizontalOverflow"])
            self.assertTrue(any(f["text"] == "Low contrast text" for f in mobile["contrastFailures"]))
            self.assertTrue(mobile["smallTargets"])
            self.assertIsNone(structure["lang"])
            self.assertEqual(structure["skippedHeadingLevels"], 1)
            self.assertTrue(structure["imagesMissingAlt"])
            self.assertTrue(structure["unlabeledControls"])
            self.assertTrue(structure["lazyImagesAboveFold"])
            self.assertTrue(structure["animationWithoutReducedMotion"])
            for name in ("mobile-fold.png", "desktop-full.png", "desktop-dark-fold.png", "report.json"):
                self.assertTrue(os.path.exists(os.path.join(tmp, name)), name)


class StaticChecksTests(unittest.TestCase):
    def test_repo_is_clean(self):
        proc = run(sys.executable, os.path.join(ROOT, "evals", "static_checks.py"))
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_trigger_cases_reference_real_skills(self):
        names = set(os.listdir(SKILLS))
        with open(os.path.join(ROOT, "evals", "triggers.jsonl"), encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if line.strip():
                    case = json.loads(line)
                    self.assertTrue(set(case["expected"]) <= names, f"line {n}: {case['expected']}")

    def test_task_files_are_valid(self):
        tasks_dir = os.path.join(ROOT, "evals", "tasks")
        known = {"skill_loaded", "file_exists", "file_contains", "file_not_contains", "file_unchanged",
                 "max_file_kb", "brand_colors", "image_size", "image_aspect", "audit", "command", "response_contains"}
        for name in os.listdir(tasks_dir):
            with open(os.path.join(tasks_dir, name), encoding="utf-8") as f:
                task = json.load(f)
            self.assertEqual(task["id"] + ".json", name)
            self.assertTrue(os.path.isdir(os.path.join(SKILLS, task["skill"])), name)
            for src in task.get("seed", {}).values():
                self.assertTrue(os.path.exists(os.path.join(ROOT, src)), f"{name}: {src}")
            for check in task["checks"]:
                self.assertIn(check["type"], known, name)


if __name__ == "__main__":
    unittest.main()
