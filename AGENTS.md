# StoryCraft Repository Rules

## Slide Decks — StoryCraft Cinema Dark & TED-Talk Google Slides Standard

All slide decks created or edited for this repository (Google Slides, keynote decks, product overviews, or pitch decks) MUST follow the **StoryCraft Cinema Dark TED-Talk visual standard** modeled on our canonical reference deck ([StoryCraft — Product Overview](https://docs.google.com/presentation/d/16M0vrCK6HqPLQ0ifGb3RWvAB2LRAv5kL0OnpIFZL-FE/edit)): **100% deep obsidian dark canvas, ultra-little text, high visual impact, full narrative in Speaker Notes**.

### 1. Canonical Design System (Exact Palette, Typography & Components)
- **100% Deep Cinema Dark Canvas (No Stark White Flashes):**
  - Background on every slide: **`#0B0F19`** (Deep Cinema Obsidian)
  - Elevated Rounded Cards (`ROUND_RECTANGLE`): **`#131A2A`** and **`#162033`**
  - Warm Studio Gold Accent: **`#F2B84B`** (kickers, top bars, primary callouts, dividers)
  - Signature Studio Teal Accent: **`#3EC6B2`** (solutions, positive states, secondary highlights)
  - Problem / Contrast Coral-Red Accent: **`#F06A6A`** (gaps, pain points, "without" contrasts)
  - Tinted Status Pills: Coral pill **`#2A161C`** (`#F06A6A` text) vs. Teal pill **`#11282A`** (`#3EC6B2` text)
  - Text Hierarchy: Primary **`#F5F7FA`** • Body **`#D4DCE8`** • Muted/Taglines **`#9BA6B8` / `#A8B3C5`** • Giant Subtle Watermark Numbers **`#1E2940`**
- **Typography (Explicit `color` and `font_family` on EVERY textbox):**
  - Headlines, kickers, stats & card titles: **`Montserrat` Bold** (`11pt` ALL-CAPS kicker → `24pt–34pt` headline → `48pt–52pt` hero stats; cover `40pt–52pt`).
  - Subtitles, captions & takeaway strips: **`Roboto` Regular** (`11pt–15pt`; subtle italicized `#9BA6B8` bottom taglines).
- **Signature Layout Components (`720 × 405 pt` 16:9 Canvas, `48pt` Safe Margins `x: 48..672`):**
  - **Rounded Stat & Pillar Cards:** `#131A2A` `ROUND_RECTANGLE` topped by a razor-thin `3.5pt–4pt` alternating Gold (`#F2B84B`), Teal (`#3EC6B2`), or Coral (`#F06A6A`) `RECTANGLE` accent bar.
  - **Visual Showcase Slides:** `11pt` Gold kicker (`y=22`) + `24pt` `#F5F7FA` headline (`y=42`) + tinted status pills (`y=84`) + large centered `16:9` bespoke dark-slate visual (`y=108`) + **twin left-striped bottom takeaway bars** (`#131A2A`/`#162033` `ROUND_RECTANGLE` at `y=348, h=40` with a `4pt` vertical Gold, Coral, or Teal bar on the left edge).
  - **Section / Split Cards:** Subtle giant `#1E2940` section/episode number watermark top-right + thin Gold divider bar (`w=48..110, h=3.5–4`).
  - **Closing Impact Slides:** 3 rounded hero cards with alternating Gold/Teal top bars + centered `140×3pt` Gold divider + muted bottom sign-off line.

### 2. Non-Negotiable TED-Talk Content Rules
1. **One Core Idea Per Slide:** Never cram multiple themes, prose paragraphs, or dense tables onto a slide.
2. **Visuals-First, Audience-Matched Storytelling (Movie-Maker Tone for Creative Decks):**
   - For creative, marketing, or filmmaking audiences, speak in **pure cinema & storytelling language** (script, lookbook, casting, sets, voice, score, camera movement, premiere) — **never** put backend/engineering jargon, code panels, neon circuit diagrams, or UI dashboards on canvas.
   - Lead with **bespoke `16:9` text-free 35mm cinematic stills on `#0B0F19` obsidian** (zero embedded letters, watermarks, screens, or browser URLs) or oversized stat cards (`48pt–52pt`).
   - Cap headlines at `<= 7 words` and pointers/strips at **ultra-short scannable phrases (`<= 6 words` each)** — zero full prose sentences on canvas.
3. **Generous Whitespace (`>= 35%`) & Layout Rhythm:** Rotate cover, 3-card hero stats, 3-card pillars, horizontal stage flow, centered cinema showcase + left-striped bars, and split visual + watermark layouts across distinct acts — while keeping **repeated catalog/episode series slides 100% uniform** on one consistent template so flipping through episodes feels cohesive.
4. **All Detail Goes in Speaker Notes (`set-notes`):** Full narrative, metrics, architecture explanations, links, and transition cues belong in comprehensive **Speaker Notes** on every slide.

### 3. Google Slides (`gslides` CLI) Execution & Visual QA Workflow
1. **Generate Dark-Mode `16:9` Visuals First:** Render cohesive text-free visuals on `#0B0F19` obsidian via `image-generator` / Imagen and archive under `slides/<deck-name>/assets/`.
2. **Create Deck & Clear Default Placeholders:** Run `gslides mutate create --title "<Title>"`, delete slide `p` placeholders `i0` and `i1`, and insert the full-bleed cover image (`x=0, y=0, width=720, height=405`) *before* adding cover textboxes.
3. **Single-Batch Build (`--json`):** Build all `BLANK` slides (`id: "SLIDE_2"`...), `#0B0F19` backgrounds, `ROUND_RECTANGLE` cards, accent bars, textboxes, and `set-notes` in one `gslides mutate batch PRES_ID -f batch.json --json` call and save `resolved_ids`.
4. **Insert Local Visuals:** Place each image via `gslides mutate insert-image-from-file PRES_ID --slide <ID> --file <PATH> --x ... --y ... --width ... --height ...`, strictly preserving `16:9` aspect ratio (`width / height ≈ 1.778`).
5. **Single Canonical Deck & Safe Polish Rule:** Keep **one** canonical Google Slides deck per pitch — do not leave duplicate decks behind when revising (trash superseded decks or update in place). Never use `resize-element` with `x/y` changes on styled textboxes (Slides affine transforms can shift/scale them off-canvas). Style in place (`update-text` / `style-text`) or cleanly replace that single textbox (`delete-element` + `add-textbox`). Never delete unrequested slides; never share decks broadly/publicly unless explicitly instructed.
6. **Mandatory Visual QA:** Export **every** slide via `gslides readonly export-thumbnail PRES_ID <out.png> --slide <OBJECT_ID>` and inspect every PNG visually before sharing the URL.

### 4. Season 1 GCC Marketing Pitch Deck (Scoped to Season 1 Only)
Do **not** apply GCT YouTube publishing rules globally to non-Season-1 StoryCraft films — keep them scoped strictly to Season 1 GCC episodes:
- **Live Creative Filmmaker Deck:** https://docs.google.com/presentation/d/1nyohoqflBW-H1vHR6XDrj3f2iOSMGeKI-5CeWYNEe5g/edit
- **Source Calendar, Scripts & Builder:** `examples/season1_publishing_calendar.md`, `examples/scripts/season1/s1_e01_*.txt`–`s1_e10_*.txt`, `slides/season1-gcc-marketing/build_deck.py`
- **18-Slide Filmmaker Narrative Arc (Pure Cinema on Canvas; Full Google Cloud Stack & GCT Governance in Speaker Notes):**
  - **Act I — The Story & Plan (Slides 1–5):** Director Soundstage Cover → **The Untold Story** (`0` GCC film series today vs 6s stunts vs 5-min short films) → **Why GCC** (Creative Credibility, Magnetic Audience, Living Portfolio) → **The 10-Episode Arc** (4 Filmmaking Acts: The Script, The Look, Sound & Cut, Premiere; `10` widescreen `5:00` YouTube films, zero Shorts) → **Four Living Stories** (4-genre film gallery: *Habits*, *The Starlight Courier*, *Puerto Rico*, *Romeo & Juliet*).
  - **Act II — Filmmaker's Lookbook (Slides 6–15):** One uniform **Split Lookbook** slide per episode (`Episode 01`–`Episode 10`: `01`–`10` watermark & 16:9 cinema still on left; Teal pill, 3-line headline, Gold bar, `THE STORY` & `DIRECTOR'S CRAFT` cards on right) showcasing the story & filmmaking craft (writer's spark, storyboard wall, signature cinematography grade, screen-test casting continuity, exterior-to-interior production design, voice-led pacing, orchestral film score, fluid camera dolly movement, 35mm film-loupe quality eye, premiere night).
  - **Act III — Crafted for YouTube & Partnership Ask (Slides 16–18):** **Built for Watch Time** (GCT publishing standards framed as storytelling craft; full `go/gct-youtube-publishing-guidelines` compliance in Speaker Notes) → **Human-First Sound & Voice** (ADR studio: table-read unlisted AI drafts → warm studio human voiceover for public premiere) → **Roll Camera Ask**.
