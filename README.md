# designskills

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Design skills for Claude Code and AI agents, built on the current frontier image and video models: Nano Banana 3, GPT Image 2.6, FLUX 3.1, Recraft V4.1 and Gemini Omni.**

29 skills that turn an agent into a working designer: brand context, composition, typography, color, platform specs and prompt craft, plus the tooling to generate, check and ship the result. Give it a product photo and a one-line brief and get a finished, on-brand graphic, an editable layered SVG, or an animated reel back.

**Three output modes:**
- **AI image generation**: one CLI (`imagegen.py`) that routes each job to the best model you have a key for. It covers text-to-image, editing with up to 14-16 references, masked edits, transparent PNGs, layered SVG with editable text, true vector logos, and 4K/8K upscaling
- **AI video generation**: `videogen.py` animates a finished design into a 3-15 s clip with sound
- **Code generation**: production HTML/CSS/SVG/React for interfaces and anything with exact numbers or long copy, rendered and checked before delivery

## What's new in v2

| | v1 | v2 |
|-|----|----|
| Image models | Gemini 3.1 Flash Image Preview only | Nano Banana 3 / 2.1 / 2 Lite, GPT Image 2.6, FLUX 3.1, Recraft V4.1. Auto-routed by job and available keys |
| Workflow | One-shot generation | **Explore → pick → finalize**: cheap draft variants with a numbered contact sheet the agent reviews, then a final on the best model, then upscale |
| Editable output | Raster only | **Layered SVG** with real `<text>` elements; **true vector** logos and icons; **transparent** PNGs |
| Video | None | New `video-generation` skill (Gemini Omni): animate posters, product spins, reels, logo reveals, with filmstrip review |
| Dependencies | `google-genai` SDK | None beyond the Python standard library (Pillow optional) |
| Handoff | | Pushes to Figma when a Figma MCP server is connected |

Model IDs and capabilities were checked against provider docs and the live Gemini API in December 2026. See [VERSIONS.md](VERSIONS.md).

![v2 capabilities: editable SVG poster, multi-turn edit, image-to-video](docs/showcase/v2/capabilities.jpg)

<sub>Unedited outputs from the v2 test run, one attempt each, Nano Banana 3 / 2.1 and Gemini Omni. Left: a layered SVG whose 18 text elements are editable. Middle: one `--then` turn changed only the background. Right: frames from the poster animated and then extended.</sub>

## Skills

### Foundational

| Skill | Description |
|-------|-------------|
| `design-context` | Establish brand identity, style, and audience context for all other skills |
| `image-generation` | Multi-model pipeline: model routing, explore-then-finalize, editing, transparent/SVG/vector output, upscaling |
| `video-generation` | Short AI video clips with sound: animate a design, product spins, reels, logo reveals |

### Graphic Design

| Skill | Description |
|-------|-------------|
| `graphic-design` | Core graphic design principles and generation framework |
| `social-media-graphic` | Platform-specific social media graphics (Instagram, Twitter, LinkedIn, etc.) |
| `poster-design` | Event posters, promotional flyers, announcements |
| `thumbnail-design` | YouTube thumbnails, video covers, article headers |
| `ad-creative-design` | Ad banners, display ads, retargeting creatives |
| `product-mockup` | Product shots, device mockups, packaging visualization |
| `infographic` | Data visualization, process diagrams, comparison graphics |
| `banner-design` | Website banners, email headers, event banners |

### UI Design

| Skill | Description |
|-------|-------------|
| `ui-design` | Core UI design patterns and component design |
| `landing-page-design` | High-converting landing pages with strong visual hierarchy |
| `dashboard-design` | Data dashboards, admin panels, analytics views |
| `mobile-ui-design` | Mobile-first interface design for iOS and Android |
| `hero-section` | Above-the-fold hero sections that convert |
| `card-design` | Card-based layouts, product cards, feature cards |
| `dark-mode` | Dark theme design with proper contrast and color adaptation |
| `email-design` | HTML email templates that render across clients |

### Design Systems

| Skill | Description |
|-------|-------------|
| `color-palette` | Color theory, palette generation, accessibility-compliant colors |
| `typography` | Font pairing, type hierarchy, responsive type scales |
| `layout-composition` | Grid systems, visual hierarchy, whitespace management |
| `brand-identity` | Logo systems, brand guidelines, visual identity |
| `icon-design` | Icon sets, icon systems, consistent iconography |
| `design-system` | Component libraries, design tokens, systematic design |

### Process

| Skill | Description |
|-------|-------------|
| `design-critique` | Evaluate and improve existing designs |
| `motion-design` | Animation principles, micro-interactions, transitions |
| `presentation-design` | Slide decks, pitch decks, keynote presentations |
| `image-treatment` | Photo effects, overlays, filters, image composition |

<!-- showcase:start -->
## With vs. without skills

Same prompt, same brand context, same tools. The only difference is whether the skills are installed. Each side was generated by headless Claude Code via `evals/showcase.py`; checks are the automated ones in `evals/tasks/` (brand colors, contrast, exact export size, and so on). One run per side, so treat these as examples, not benchmarks.

**Welcome email (code)**: checks 6/8 without skills, 7/8 with skills

![email-design: without vs with skills](docs/showcase/email-design.jpg)

**Homepage hero section (code)**: checks 2/5 without skills, 4/5 with skills

![hero-section: without vs with skills](docs/showcase/hero-section.jpg)

<sub>Generated 2026-09-28 with claude-sonnet-5. Raw outputs and per-check results: [docs/showcase](docs/showcase/results.json).</sub>

<!-- showcase:end -->

## Installation

### Prerequisites

```bash
# AI image and video generation: set one or more (Gemini is the default and covers video)
pip install Pillow                      # optional: exact resizing, contact sheets
export GEMINI_API_KEY="..."             # Nano Banana 3 / 2.1 / 2 Lite, Gemini Omni video
export OPENAI_API_KEY="..."             # GPT Image 2.6 (optional)
export BFL_API_KEY="..."                # FLUX 3.1 (optional)
export RECRAFT_API_TOKEN="..."          # Recraft V4.1 vector (optional)

# Rendering, screenshots, and design audits (HTML -> PNG, critique capture)
npm i -D playwright && npx playwright install chromium
```

### Using npx (recommended)

```bash
# Install all 29 skills
npx skills add ArnavPuri/designskills

# Install specific skills only
npx skills add ArnavPuri/designskills --skill graphic-design image-generation

# List available skills
npx skills add ArnavPuri/designskills --list
```

### Manual clone

```bash
git clone https://github.com/ArnavPuri/designskills.git ~/.claude/skills/designskills
```

### Git submodule

```bash
git submodule add https://github.com/ArnavPuri/designskills.git .claude/skills/designskills
```

## Quick Start

Start by establishing design context, then invoke a specific skill:

```
1. Use the design-context skill to define your brand, audience, and style guidelines.
2. Then use a specific skill like graphic-design or landing-page-design for the task at hand.
```

**Example — product image to social graphic:**

```
> /design-context Set up brand context for a fintech startup targeting millennials.
  Uses navy/teal palette, modern sans-serif type, clean minimal aesthetic.

> /graphic-design Here's our product image [product.png]. Create an Instagram
  post announcing the launch with headline "Now Available".
```

The agent will:
1. Load brand context (colors, fonts, style)
2. Pick the model for the job and write a structured prompt with your brand hexes and exact copy
3. Explore a few cheap drafts if the brief is open, review the contact sheet, and pick a direction
4. Generate the final with your product image as a reference, at the right ratio and exact pixel size
5. Look at the result, check spelling, colors, contrast and crop, fix what's wrong, and deliver

**More examples:**

```
> /poster-design Poster for our March 4-8 design week. Keep it editable, the venue may change.
  (generates a layered SVG: the dates and venue are real text you can edit)

> /brand-identity Explore six logo mark directions for "Fox & Fern", a plant shop.
  (true vector SVGs with your palette locked, then cleans up the pick)

> /video-generation Turn poster.png into a 6 second vertical reel for Instagram.
  (animates your approved design and reviews the clip frame by frame)
```

The `design-context` skill stores brand parameters that all other skills reference, ensuring consistency across every asset you generate.

## Helper Scripts

Skills bundle the scripts they use in `skills/<name>/scripts/`, so they come along with `npx skills add`:

| Script | What it does |
|--------|-------------|
| `image-generation/scripts/imagegen.py` | Multi-provider image generation and editing: model tiers, `--variants` + contact sheet, references, masks, `--transparent`, `--svg`, `--vector`, `--upscale`, `--search`, exact `--resize`, multi-turn `--then`, `--dry-run` with cost estimate |
| `video-generation/scripts/videogen.py` | Gemini Omni video: text/image-to-video, first and last frames, references, `--then` extensions, `--frames` filmstrip for review |
| `image-generation/scripts/export-sizes.py` | One master image to every platform size (social, ads, video presets) with focal-point cropping |
| `graphic-design/scripts/render.mjs` | HTML to exact-size PNG/PDF; waits for fonts, warns on clipped content |
| `design-critique/scripts/audit.mjs` | Screenshots at 3 widths plus dark mode, and measurements: contrast, overflow, tap targets, alt text, headings, axe-core |
| `design-context/scripts/contrast.py` | WCAG contrast for any pair or a whole design context, with the nearest passing shade |
| `color-palette/scripts/palette.py` | 11-step OKLCH scales from a hue or a brand hex, as a table, CSS variables, or JSON |

## Evals

`evals/` measures whether the skills work: static consistency checks, a skill-routing eval (does each request load the right skill?), and end-to-end task evals that run headless Claude Code and grade the output with rendered audits and an optional rubric judge. See [evals/README.md](evals/README.md).

## Editable Output and Glittr

Editable output is here: `--svg` returns layered SVGs with real text, `--vector` returns clean vector paths, and UI and design-system skills hand off to Figma when its MCP server is connected. Future releases will add [Glittr](https://useglittr.com) for refining AI-generated designs in a visual editor.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on creating and submitting new skills.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
