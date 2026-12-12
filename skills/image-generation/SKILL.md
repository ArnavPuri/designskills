---
name: image-generation
description: >
  Foundational skill for AI image generation and editing across the current frontier models:
  Gemini Nano Banana 3, GPT Image 2.6, FLUX 3.1 and Recraft V4.1. Covers model choice,
  text-to-image, editing with reference images, multi-turn refinement, explore-then-finalize
  with variants, transparent PNGs, layered SVG with editable text, true vector output and
  upscaling. Use directly for one-off images; for posters, ads, thumbnails, social posts and
  so on prefer the matching graphic design skill, which layers format rules on top of this
  pipeline. Trigger phrases: "generate an image", "create an image", "AI image",
  "Gemini image", "Nano Banana", "GPT Image", "FLUX", "image generation",
  "product image to graphic", "transparent PNG", "upscale this image".
license: MIT
---

# Image Generation

The generation pipeline every graphic design skill uses. One script, `imagegen.py`, talks to four providers; your job is to pick the right model for the job, write a precise prompt, explore cheaply, finalize carefully, and **look at every result before delivering it**.

Below, `<image-generation>` means this skill's directory (the base directory shown when the skill loads; `skills/image-generation` in a clone). Run the scripts from the user's project so outputs land there.

---

## Prerequisites

Set the key for at least one provider. No SDKs needed; Pillow enables resizing and contact sheets.

```bash
pip install Pillow
export GEMINI_API_KEY="..."      # Nano Banana 3 / 2.1 / 2 Lite: the default, and the only one with --svg/--upscale
export OPENAI_API_KEY="..."      # GPT Image 2.6 Sunburst / Flare (optional)
export BFL_API_KEY="..."         # FLUX 3.1 (optional)
export RECRAFT_API_TOKEN="..."   # Recraft V4.1, true vector SVG (optional)
```

`--provider auto` (the default) picks a provider from the job and the keys that are set. Check what's available with `python <image-generation>/scripts/imagegen.py --list-models`.

---

## Step 0: Load Brand Context

Read `.agents/design-context.md` if it exists and pull the hex colors, style archetype and typography into the prompt. If it doesn't exist, use the `design-context` defaults and tell the user the output isn't brand-matched yet. Pass logos and product photos as `--image` references rather than describing them; every current model reproduces references far more faithfully than descriptions. Pass brand colors with `--colors "#0d1b2a,#00b4d8"` (Recraft applies them as hard color controls; other providers get them in the prompt).

---

## Step 1: Pick the Model for the Job

| Job | Best choice | Flag(s) |
|-----|-------------|---------|
| Most graphics: posters, social, ads, thumbnails with short text | Nano Banana 3 (default) | none |
| Editing a photo or product shot precisely; following a long, literal brief | GPT Image 2.6 Sunburst | `--provider openai` |
| Local edit inside a region (swap one object, fix one area) | GPT Image or FLUX 3.1 with a mask | `--image src.png --mask mask.png` |
| Photoreal product and lifestyle scenes, fast iteration | FLUX 3.1 | `--provider flux` |
| Logos, icons, illustrations as **real vector paths** | Recraft V4.1 Vector | `--vector --output logo.svg` |
| Poster or layout the user will **edit afterwards** | Nano Banana 3 layered SVG | `--svg --output poster.svg` |
| Sticker, icon, cut-out product, anything over other content | Nano Banana 3 or GPT Image 2.5 | `--transparent` |
| Print or hero resolution from a picked draft | Nano Banana 3 upscale | `--upscale --image pick.png --size 4K` |
| Real-world subjects (a landmark, today's weather, a current product) | Nano Banana 3 with web search | `--search` |
| Exploring 4-8 directions cheaply | Draft tier (Nano Banana 2 Lite, FLUX fast, Recraft Flash) | `--tier draft --variants 4` |

Rules that override the table:
- **Exact numbers, long copy, data, legal text, prices:** don't put them in a generated image at all. Build in HTML/CSS (`graphic-design`, `infographic`) or generate the art without text and overlay the copy.
- **Pixel-perfect UI:** never generate UI screenshots; write the code (`ui-design`).
- **One provider per project** where possible, so a set of assets shares one look. Mix only for a reason (for example, Recraft for the logo and Nano Banana for the posters).

---

## Step 2: Write the Prompt

Every prompt follows this order:

```
[FORMAT] + [SUBJECT] + [STYLE] + [COMPOSITION] + [COLOR] + [TYPOGRAPHY] + [MOOD] + [EXCLUSIONS]
```

> A 4:5 portrait graphic for a premium headphone launch. The headphones float centered over a
> deep navy (#0d1b2a) to electric blue (#00b4d8) diagonal gradient. Bold white geometric
> sans-serif headline "HEAR EVERYTHING" across the top third; small coral (#ff6b6b) line
> "Available March 20" beneath it. Subtle geometric triangles at 10% opacity. Clean, modern,
> premium. No other text, no logos, no borders, no device frames or app interface.

1. **Describe the scene, not keywords:** "a sneaker floating above a reflective surface with dramatic side light" beats "sneaker, cool, modern".
2. **Hex codes for every brand color**, from the design context.
3. **Spatial layout:** "headline in the upper third, product centered, CTA lower right".
4. **Name the style:** flat vector, 3D render, risograph, editorial photo, Swiss modernist.
5. **Exact copy in double quotes**, and say "no other text". Models add slogans, URLs and fake brand names when you leave room.
6. **Name the format, not the app.** Ask for "a 4:5 portrait graphic", not "an Instagram post"; naming the platform often makes the model draw the app's interface (likes, handles, status bar) around your design.
7. **State exclusions:** watermarks, clip art, bevels, extra text, borders.

| Style | Prompt additions |
|-------|------------------|
| Minimalist | generous whitespace, single accent color, clean sans-serif, no decoration |
| Bold/Vibrant | saturated colors, oversized type, geometric shapes, high contrast |
| Luxurious | dark ground, gold or champagne accents, serif type, subtle texture |
| Playful | bright palette, rounded shapes, hand-drawn feel, casual lettering |
| Corporate | structured grid, restrained blues, clear hierarchy, balanced |
| Retro | halftone dots, muted vintage palette, serif headlines, film grain |
| Brutalist | raw black and white, unconventional layout, oversized type |

Keep long prompts in a file and pass `--prompt-file prompt.txt`.

---

## Step 3: Explore, Pick, Finalize

Professional designers explore wide, then commit. Do the same, and spend money only on the direction that wins.

```bash
# 1. Explore: 4 cheap drafts + a numbered contact sheet (explore/idea_sheet.png)
python <image-generation>/scripts/imagegen.py --tier draft --variants 4 --aspect-ratio 4:5 --prompt-file prompt.txt --output explore/idea.png

# 2. Look at explore/idea_sheet.png with the Read tool. Pick on composition and color only:
#    draft models misspell words and invent copy; that's fixed in step 3, not a reason to reject.

# 3. Finalize on the best model, using the picked draft as a layout reference
python <image-generation>/scripts/imagegen.py --image explore/idea_3.png --aspect-ratio 4:5 --size 2K --prompt-file final-prompt.txt \
    --output final/post.png --meta

# 4. Refine one thing per turn, saying what must stay the same
python <image-generation>/scripts/imagegen.py --image final/post.png --prompt "Keep everything exactly as is. Make the headline 20% larger." \
    --output final/post_v2.png

# 5. Upscale the approved image for print or hero use
python <image-generation>/scripts/imagegen.py --upscale --image final/post_v2.png --size 4K --output final/post_4k.png
```

Skip exploration for small, well-specified jobs (one product shot on a known background). Use it whenever the user asked for "options", the brief is open, or a first attempt missed.

`--meta` writes `<output>.json` with the prompt, model and settings so the asset can be reproduced or varied later.

---

## Step 4: Generation Reference

```bash
# Text-to-image (best model available)
python <image-generation>/scripts/imagegen.py --prompt "..." --output graphic.png

# Edit / compose with references: product + logo + style reference (up to 14 on Gemini, 16 on OpenAI, 10 on FLUX)
python <image-generation>/scripts/imagegen.py --image product.png --image logo.png --image style.jpg --prompt "..." --output graphic.png

# Aspect ratio and resolution tier (512, 1K, 2K, 4K; 8K on Nano Banana 3)
python <image-generation>/scripts/imagegen.py --prompt "..." --aspect-ratio 16:9 --size 2K --output hero.png

# Exact pixels: generate at the nearest ratio, then center-crop + resize
python <image-generation>/scripts/imagegen.py --prompt "..." --aspect-ratio 8:1 --resize 728x90 --output leaderboard.png

# Multi-turn in one session (Gemini keeps context; OpenAI/FLUX edit the previous output)
python <image-generation>/scripts/imagegen.py --prompt "Create a poster..." --output v1.png --then "Change to dark mode" --then "Make the date larger"

# Transparent background (real alpha channel; output must be .png)
python <image-generation>/scripts/imagegen.py --transparent --prompt "A glossy 3D coffee cup sticker, centered" --output cup.png

# Layered, editable SVG: vector <text> elements + artwork layer, plus a PNG preview (Nano Banana 3)
python <image-generation>/scripts/imagegen.py --svg --aspect-ratio 3:4 --prompt "..." --output poster.svg

# True vector paths for logos and icons (Recraft), with brand colors locked
python <image-generation>/scripts/imagegen.py --vector --colors "#0d1b2a,#ff6b6b" --prompt "Minimal fox head logo mark, geometric" --output fox.svg

# Masked local edit: mask is white where things change, black where they stay (converted for OpenAI)
python <image-generation>/scripts/imagegen.py --provider openai --image room.png --mask sofa-mask.png --prompt "Replace the sofa with a green velvet one" --output room2.png

# Ground in live web search, choose provider/model/thinking explicitly, or preview the request
python <image-generation>/scripts/imagegen.py --search --prompt "The Eiffel Tower under tonight's weather, poster style" --output paris.png
python <image-generation>/scripts/imagegen.py --provider gemini --model gemini-nano-banana-2.1 --thinking high --prompt "..." --output x.png
python <image-generation>/scripts/imagegen.py --prompt "..." --dry-run
```

The script exits non-zero when no image comes back (refusal, safety block, or a text-only answer) and prints what the model said. Read it, adjust the prompt, retry.

### Editable output

When the user will keep working on the design, give them something editable:
- `--svg` returns a layered SVG whose headline and body text are real `<text>` elements (font family, size, color, position) over the artwork. Open it in Figma, Illustrator or a browser; fix copy without regenerating. Check the `<text>` contents match the brief exactly, and that the named fonts are available or swap them for the brand fonts.
- `--vector` returns paths only, ideal for logos and icons. Inspect the SVG (path count, colors used) and clean it with SVGO before shipping.
- If a Figma MCP server is connected, offer to place the result in a Figma file so the user can edit it there.

### Many sizes from one master

```bash
python <image-generation>/scripts/export-sizes.py master.png --group social --out exports/
python <image-generation>/scripts/export-sizes.py master.png --presets og,youtube-thumbnail --focus 0.5,0.4 --out exports/
python <image-generation>/scripts/export-sizes.py master.png --size 300x250 --size 728x90 --out ads/
python <image-generation>/scripts/export-sizes.py --list
```

It warns when a crop keeps under half of the master or has to upscale. Generate extreme ratios (8:1, 1:4) separately with the matching `--aspect-ratio`. Read a few exports to confirm nothing important was cropped.

---

## Step 5: Aspect Ratios

`--aspect-ratio` accepts `1:1, 2:3, 3:2, 3:4, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9, 1:4, 4:1, 1:8, 8:1`. Gemini supports all of them natively (Nano Banana Pro lacks the four extreme ones). OpenAI gets an exact pixel size computed from the ratio (clamped to 1:3-3:1), FLUX gets native ratios or explicit width/height, and Recraft gets its nearest ratio. Anything else (300x250, 1200x628) needs `--resize`.

| Use case | Ratio | Final size | Notes |
|----------|-------|-----------|-------|
| Instagram feed (portrait) | 4:5 | 1080x1350 | Best feed real estate; grid preview crops to 3:4 center |
| Instagram feed (square) | 1:1 | 1080x1080 | Keep text ~100px from edges |
| Stories, Reels, TikTok | 9:16 | 1080x1920 | Keep text out of top ~250px and bottom ~340px |
| X / Twitter post | 16:9 | 1600x900 | Readable at small preview size |
| LinkedIn post | 1:1 or 4:5 | 1200x1200 / 1080x1350 | Link previews ~1.91:1: generate 16:9 + `--resize 1200x627` |
| Open Graph / Facebook link | 16:9 | 1200x630 | `--resize 1200x630` |
| Pinterest pin | 2:3 | 1000x1500 | Vertical, scroll-stopping |
| YouTube thumbnail | 16:9 | 1280x720 | Readable at 168x94px; avoid bottom-right (timestamp) |
| Leaderboard banner | 8:1 | 728x90 | Minimal text, strong CTA |
| Medium rectangle ad | 5:4 | 300x250 | `--resize 300x250` |
| Poster / flyer | 2:3 or 3:4 | print size | See `poster-design`; finish with `--upscale --size 4K` |

---

## Step 6: Look at the Output, Then Check It

Never deliver an image you haven't viewed. Open every generated file with the Read tool, at full size and at the size it will be seen (a feed card, a thumbnail).

### Getting text right
- Final text belongs on the best tier. Draft models misspell and invent words.
- Exact copy in double quotes; unusual words spelled out ("spelled exactly as written").
- Fix a misspelling with a targeted turn: `Change "EVERYTHNG" to "EVERYTHING". Change nothing else.`
- After two failed fixes: generate without text and add the copy as an HTML/CSS overlay (see `graphic-design`), or use `--svg` and correct the `<text>` element directly.

### Checklist
- [ ] Every word is spelled correctly and nothing was added that wasn't in the brief (slogans, URLs, fake brands)
- [ ] No unrequested interface chrome (app frames, like buttons, browser bars)
- [ ] Colors match the brand hexes
- [ ] One clear focal point and hierarchy
- [ ] Text contrast is sufficient (`design-context/scripts/contrast.py` on sampled colors)
- [ ] No artifacts: warped hands, melted logos, duplicated objects
- [ ] Correct aspect ratio and pixel size for the destination
- [ ] Reference product or logo is faithful, not redrawn
- [ ] Transparent assets actually have alpha (check the PNG edges on a dark and a light background)

If a check fails, refine: one change per turn, saying what must stay the same. Report which checks you verified, the model used, and any compromises ("text added as an overlay because the model kept misspelling it"). Generated images from Google and OpenAI carry invisible provenance marks (SynthID, C2PA); say the image is AI-generated where the platform requires disclosure.

---

## Reference: Models (verified December 2026)

| Model | ID | Strengths | Limits |
|-------|----|-----------|--------|
| Nano Banana 3 | `gemini-nano-banana-3` | Best all-rounder; text; 14 refs; 8K; `--svg`, `--transparent`, `--upscale`, search | Newest; list price not published at time of writing |
| Nano Banana 2.1 | `gemini-nano-banana-2.1` | Stable, efficient; `--tier standard` | 1K-4K; ~$0.034 (1K) to $0.11 (4K) |
| Nano Banana 2 Lite | `gemini-3.1-flash-lite-image` | Fastest, cheapest; `--tier draft` | Weak text; not for multi-reference work |
| Nano Banana Pro | `gemini-3-pro-image` | Strong high-fidelity references | No 1:4/4:1/1:8/8:1 |
| GPT Image 2.6 Sunburst | `gpt-image-2.6-sunburst` | Precise edits, literal instruction following | Org verification may be needed |
| GPT Image 2.6 Flare | `gpt-image-2.6-flare` | Fast everyday generation | |
| GPT Image 2.5 Sunburst | `gpt-image-2.5-sunburst` | Documented transparent backgrounds | |
| FLUX 3.1 Image | `flux-3.1-image` | Photoreal, fast (≈3 s), masks, up to 10 refs | ~$0.015-0.03/MP; no alpha or SVG |
| Recraft V4.1 Vector | `recraftv4_1_vector` | True SVG paths, brand color controls | No input images; ~$0.08 |

Models change monthly. If an ID is rejected, run `--list-models`, check the provider's model list, and pass `--model`. The script prints an approximate list price before each call when one is known; tell the user before large batches.

---

## Integration with Other Skills

Every graphic design skill builds on this one: `graphic-design`, `social-media-graphic`, `poster-design`, `thumbnail-design`, `ad-creative-design`, `product-mockup`, `banner-design`, `infographic`. `brand-identity` and `icon-design` use `--vector` and `--svg`. `video-generation` animates the images made here.
