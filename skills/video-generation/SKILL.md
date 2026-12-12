---
name: video-generation
description: >
  Foundational skill for AI video generation with Gemini Omni Flash: short clips (3-15 s) with
  native audio from a prompt, an image (animate a poster, product shot or thumbnail), first and
  last frames, or subject references; extending and editing clips; social reels, product spins,
  animated ads, motion posters and cinemagraph-style loops. Use for generated video; for CSS/JS
  interface animation use motion-design instead. Trigger phrases: "generate a video", "make a
  video", "AI video", "animate this image", "image to video", "product video", "video ad",
  "reel", "motion poster", "Veo", "Sora".
license: MIT
---

# Video Generation

Turn a prompt or a finished design into a short video clip. The bundled `videogen.py` calls Gemini Omni Flash (`gemini-omni-1.2-flash`): 3-15 s, 24 fps, 16:9 or 9:16, 360p to 4K, with generated audio. Below, `<video-generation>` means this skill's directory.

**Model landscape (December 2026):** Gemini Omni is the video model in the Gemini API and replaced the Veo previews (shut down October 2026). OpenAI's Sora API shut down in September 2026. If a user asks for Veo or Sora, explain this and use Omni. Check `--help` and provider docs if this changes.

---

## Prerequisites

```bash
export GEMINI_API_KEY="your-api-key"   # no SDK needed; ffmpeg is optional (filmstrips, trims)
```

Read `.agents/design-context.md` (see `design-context`) for palette, style archetype and voice. Motion character follows the archetype: Minimal and Corporate move slowly and settle; Playful can bounce; Luxurious glides.

---

## Step 1: Pick the Starting Point

| You have | Use | Why |
|----------|-----|-----|
| Only an idea | Text-to-video | Fastest; least control over the look |
| A finished design (poster, product shot, thumbnail) | `--first-frame design.png` | The video opens on your exact, on-brand frame. **Best default for brand work** |
| A start and an end state | `--first-frame a.png --last-frame b.png` | Controlled transitions, before/after, logo reveals (3-10 s) |
| A product or character that must stay consistent | `--ref product.png` (up to 6) | Keeps the subject's look across shots |
| A clip that should keep going | `--then "Extend: ..."` | Adds 3-10 s per turn, up to 30 s total |

For brand work, make the key frame first with `image-generation` (or render it from HTML with `graphic-design`), check it, then animate it. A still is cheap to fix and a video is not.

**Match the frame to the video.** Generate the first frame at the video's aspect ratio (`--aspect-ratio 9:16` for reels, `16:9` for landscape). A 4:5 poster animated as 9:16 gets its edges cropped, headline included.

---

## Step 2: Write the Shot

Write it like a director's note, one shot per clip:

```
[SUBJECT + ACTION] + [CAMERA] + [LIGHT/STYLE] + [WHAT MUST NOT CHANGE] + [SOUND]
```

> The sneaker rotates slowly on a matte navy (#0d1b2a) pedestal. Camera: slow 90° orbit at product height.
> Soft studio key light from the left, gentle rim light. The logo and colorway stay exactly as in the
> reference. Sound: low ambient hum, one soft whoosh at the end. No text, no people, no dialogue.

- **One camera move per shot**: push-in, pull-back, orbit, pan, tilt, crane, locked-off. Name it.
- **Say what stays still.** "The text stays perfectly still and legible" or "the logo does not change" keeps a design intact while the background moves.
- **Sound is generated, so direct it**: ambience, music mood, a single effect. Write "no dialogue" or "no music" when you don't want them. There is no negative-prompt field; exclusions go in the prompt.
- **Physics and timing words help**: "slowly", "settles", "in one smooth motion", "loops seamlessly".

### Recipes

| Deliverable | Settings | Prompt pattern |
|-------------|----------|----------------|
| Instagram/TikTok reel | 9:16, 6-10 s, 1080p | Design as first frame; elements animate in; final 2 s hold still for the CTA |
| Motion poster / cinemagraph | Poster's ratio → 9:16 or 16:9, 5-6 s | "Only the [steam/water/hair] moves; everything else is perfectly still; loops seamlessly" |
| Product spin | 16:9 or 9:16, 6-8 s, `--ref product.png` | Orbit camera, seamless studio background, consistent product |
| Logo reveal | `--first-frame blank.png --last-frame logo.png`, 4-5 s | "Shapes assemble into the logo; ends exactly on the last frame" |
| Video ad (6 s bumper) | 16:9 or 9:16, 6 s | Hook in the first second; product by second 3; final frame holds the offer |
| YouTube intro/outro | 16:9, 5 s | Thumbnail as first frame; camera push; end on the channel mark |

---

## Step 3: Draft Cheap, Then Finalize

```bash
# 1. Cheap draft to check motion and timing (~$0.07): 360p, 3 s, with a filmstrip to review
python <video-generation>/scripts/videogen.py --first-frame key.png --aspect-ratio 9:16 \
    --resolution 360p --duration 3 --prompt-file shot.txt --output drafts/v1.mp4 --frames 6

# 2. Final at full length and resolution (~$0.70 for 10 s 720p; 1080p and 4k are upscaled)
python <video-generation>/scripts/videogen.py --first-frame key.png --aspect-ratio 9:16 \
    --resolution 1080p --duration 8 --prompt-file shot.txt --output reel.mp4 --frames 6

# 3. Extend if needed; each output is the whole clip so far (reel_2.mp4 = original + extension)
python <video-generation>/scripts/videogen.py --prompt-file shot.txt --duration 6 --output reel.mp4 \
    --then "Extend: camera pulls back to reveal the storefront at dusk"

# Show the request and estimated cost without sending anything
python <video-generation>/scripts/videogen.py --prompt "..." --duration 8 --resolution 1080p --dry-run
```

The script prints the list-price estimate before each call. Tell the user the cost before running anything above 720p or longer than 10 s, and before batches.

---

## Step 4: Review the Clip

You can't watch video directly, so review frames. `--frames N` writes `<name>_frames.png`, a grid of N evenly spaced frames. Open it with the Read tool and check:

- [ ] First frame matches the design (when using `--first-frame`) and nothing important was cropped
- [ ] Subject stays consistent: same product shape, logo, colors, face
- [ ] Headline text is still legible in every frame. **Small text garbles in generated video**, so keep body copy, prices and legal text out of the frames and add them afterwards (see below)
- [ ] One clear motion; no warping, melting hands or flicker between frames
- [ ] The final frame is a usable hold (CTA, logo), not mid-motion
- [ ] Duration and ratio match the platform (reels 9:16; feed 4:5 needs a crop, see below)

For a closer look at one moment: `ffmpeg -ss 2.5 -i reel.mp4 -frames:v 1 frame.png`, then read the PNG.

If something fails, change one thing in the prompt and redraft at 360p. Two failed attempts at a detail (a hand, a logo) means design it out of the shot.

---

## Step 5: Finish

- **Text and captions:** add exact copy as an overlay after generation, rendered in HTML/CSS with `graphic-design` (transparent PNG) and composited with ffmpeg:
  `ffmpeg -i reel.mp4 -i overlay.png -filter_complex "overlay=0:0" -c:a copy final.mp4`
- **Other ratios:** generation is 16:9 or 9:16 only. For 4:5 or 1:1 feeds, crop the 9:16 master with `ffmpeg -vf "crop=iw:iw*5/4"` and check that the subject stays in frame.
- **Trim or loop:** `ffmpeg -ss 0.5 -t 6 -i in.mp4 -c copy out.mp4`. For loops, ask for "loops seamlessly" and match the first and last frames.
- **Captions for accessibility:** if there is speech, provide captions; if sound carries meaning, say so in the post copy.
- Generated video carries an invisible SynthID watermark. Mention that it is AI-generated where the platform requires disclosure.

Deliver the MP4 path, the filmstrip, the settings used, the estimated cost, and anything you couldn't get right (and what you did instead).

---

## Reference

| Setting | Values |
|---------|--------|
| Model | `gemini-omni-1.2-flash` (stable, Nov 2026); 1.1 requests route to 1.2 |
| Duration | 3-15 s whole seconds (default 10); first+last frame 3-10 s; extensions 3-10 s, 30 s total |
| Aspect ratio | 16:9 (default), 9:16 |
| Resolution | 360p, 720p (default), 1080p and 4k (upscaled) |
| Inputs | Up to 6 reference images (3 per character, 2 characters); 1 reference video ≤3 s for 11-15 s clips |
| Audio | Always generated; direct it in the prompt |
| Not supported | Negative prompt, seed, system instructions, temperature |
| Price (list) | ~$0.023/s 360p, ~$0.07/s 720p, ~$0.10/s 1080p, ~$0.21/s 4K |

## Related Skills

- `image-generation`: make the key frame first
- `social-media-graphic`, `ad-creative-design`, `thumbnail-design`: platform specs and copy for the frame
- `product-mockup`: hero product shots to animate
- `motion-design`: interface animation in CSS/JS (not generated video)
