# Versions

## v2.0.0

**Release date:** 2026-12-12

Rebuilt around the image and video models released since v1.1.

- **Multi-provider image engine** `image-generation/scripts/imagegen.py`, standard library only: Gemini (Nano Banana 3 default, 2.1, 2 Lite, Pro), OpenAI (GPT Image 2.6 Sunburst/Flare, 2.5), Black Forest Labs (FLUX 3.1 / 3), Recraft (V4.1 raster and vector). `--provider auto` routes by job and available keys
- **Explore → pick → finalize:** `--tier draft|standard|best`, `--variants N` with a numbered contact sheet for visual review, `--upscale` to 4K/8K, `--meta` sidecar for reproducibility, `--dry-run` with list-price estimates
- **Editable and production output:** `--svg` (layered SVG with editable `<text>`, Nano Banana 3), `--vector` (true SVG paths, Recraft), `--transparent` (real alpha), `--mask` (local edits on OpenAI/FLUX, one white = change convention), `--search` (web-grounded images), `--colors` (brand palette controls)
- **New skill `video-generation`** with `videogen.py` (Gemini Omni 1.2 Flash): text/image-to-video, first and last frames, subject references, extensions, `--frames` filmstrips so the agent can review motion
- `image-generation` rewritten: model-choice table, prompt rules learned from live testing (name the format, not the platform; "no other text"; drafts misspell), editable handoff
- Graphic skills are model-agnostic and use the new capabilities: upscale and editable SVG for print posters, transparent cut-outs and masked background swaps for product shots, `--variants` for ad A/B tests, vector logo exploration in `brand-identity`, illustrated icons in `icon-design`, video handoff from social, ad and product skills, Figma MCP handoff from `ui-design` and `design-system`
- `gemini-generate.py` is now a wrapper around `imagegen.py` (all old flags work; default model is Nano Banana 3). The `google-genai` dependency is gone
- Evals: static checks validate every model id against `imagegen.py`; new routing cases; offline tests for all four providers and video


## v1.1.0

**Release date:** 2026-09-28

- Reviewed all 28 skills: corrected platform specs, Gemini aspect ratios, WCAG thresholds, and broken code; every skill reads `.agents/design-context.md`; generated output is rendered and checked before delivery
- Bundled helper scripts in `skills/<name>/scripts/`: `gemini-generate.py` (now honors aspect ratio/size, supports multiple reference images, exact-pixel resize), `export-sizes.py`, `render.mjs`, `audit.mjs`, `contrast.py`, `palette.py`
- Evals: static consistency checks, skill-routing eval, end-to-end task evals with a rubric judge
- Unit tests for the scripts and a CI workflow

## v1.0.0

**Release date:** 2026-03-16

Initial release of designskills.

- 26 design skills across 5 categories: Foundational, Graphic Design, UI Design, Design Systems, and Process
- Validation script for skill format checking
- Contributing guidelines and issue templates
- MIT license
