---
name: story-style-inspiration
kind: core
stage: "Step 1 & Step 2 — Story-Matched Visual & Temporal Style Direction"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
description: "Use whenever planning a film blueprint or suggesting Step 2 Visual and Temporal styles so the look, lighting, palette, camera language, and pacing are deeply tailored to the specific story world — including authentic visual & motion inspiration when a story evokes popular franchises or iconic cinema genres."
source: "StoryCraft Director Craft — Story-to-Style Visual & Temporal Mapping"
---

# Story-Matched Visual & Temporal Style Direction

## When to Use
Use this skill automatically during Step 1 Blueprint planning and Step 2 `Suggest from Story` style generation to study the creator's premise, uploaded script, audience, and genre — then propose a tailored **Visual Style** and **Temporal Motion Style** that genuinely fits that exact story world instead of generic defaults.

## Rules
- **Study the Story World First**: Before writing `visual_style`, `style_key_prompt`, or `temporal_style`, identify five anchors from the story/script:
  1. **World & Cultural Lineage** (e.g., British Gothic wizarding academy, lush pastoral anime village, modern Google Cloud developer explainer, Victorian London mystery, Latin American tropical folklore, gritty neon cyberpunk).
  2. **Era & Material Reality** (honey stone, parchment, brass, wool felt, matte clay, crisp flat vector cards, rain-slick asphalt, 35mm celluloid).
  3. **Emotional Temperature & Audience** (cozy wonder for kids, crisp clarity for engineers, breathless dread for thriller viewers, nostalgic warmth for drama).
  4. **Iconic Inspiration Fidelity**: When a story references or evokes a beloved popular universe or signature cinematic style (such as *Harry Potter*, *Studio Ghibli*, *Pixar*, *Spider-Verse*, *Wes Anderson*, *Vox*, or *Film Noir*), **study and evoke that world's authentic visual and cinematic grammar** directly through concrete production design, lighting, lens physics, atmosphere, and motion rhythm — never flatten it into a generic stock template.
- **Concrete Visual Style Prompt Craft (`style_key_prompt`)**:
  - Specify medium & texture, architectural/environmental materials, 3–5 concrete palette colors, motivated lighting direction & color temperature, and lens depth of field.
  - *Example — Wizarding Fantasy (inspired by Harry Potter)*: `"Candlelit Gothic British wizarding cinema on 35mm anamorphic film: warm honey-stone archways, soaring dark timber beams, flickering floating amber candles against twilight midnight-blue shadows, rich mahogany, weathered parchment, and tarnished brass textures, soft floating dust motes, shallow depth of field."`
  - *Example — Cloud / Tech Architecture Explainer (e.g., Google Cloud Workflows)*: `"Crisp modern editorial 2D motion-graphics aesthetic on a clean dark-slate studio canvas: sharp geometric vector service nodes, luminous Google blue, emerald green, and amber status accents, thin luminous connector paths, generous negative space, subtle drop shadows, zero visual clutter."`
  - *Example — Tropical Fairytale Storybook*: `"Tactile hand-painted gouache and layered paper-cutout storybook world with lush emerald rainforest foliage, sunlit cobalt cobblestones, warm golden-hour rim light, soft painterly brushwork, and cozy depth."`
- **Story-Matched Temporal Motion Style (`temporal_style`) — STRICT CONTINUOUS SINGLE-TAKE DISCIPLINE (ZERO JUMP CUTS)**:
  - `temporal_style` governs **in-shot continuous camera movement, motion cadence, rhythm, rigid world-lock, and deliberate stopping cues** — it is rendered directly as a 4-second **single continuous take** reference video in Step 2 and compiled into every Step 4 scene.
  - **NEVER include edit-cut or transition words** inside `temporal_style` (strictly forbidden: `"cut transitions"`, `"clean cuts"`, `"hard cuts"`, `"eyeline cuts"`, `"rhythmic cuts"`, `"quick cuts"`, `"snap cuts"`, `"montage"`, `"transitions"`, `"dissolves"`). Mentioning cuts inside a continuous motion study causes Gemini Omni 1.2 Flash to hallucinate jarring mid-clip **jump cuts**.
  - Always keep untouched scenery/props rigidly world-locked during camera moves and finish on a clean camera stopping cue:
    - *Wizarding / Epic Fantasy*: `"Sweeping orchestral crane glides through soaring vaulted spaces, wonder-filled gentle eye-level tracking shots with rigid world-lock on stonework and props, easing smoothly into lingering atmospheric holds."`
    - *Tech / Cloud Architecture Explainer*: `"Brisk, crisp modular vector animations sliding smoothly into place along glowing flowchart connectors, smooth steady camera glides across clean diagram layers, settling on crisp visual highlights."`
    - *Noir / Thriller / Microdrama*: `"Restrained slow 85mm telephoto push-ins holding steadily on expressive faces, locked-off tension frames with drifting rain on glass, and deliberate silent camera stops in one unbroken continuous take."`
    - *Cozy Storybook / Fable*: `"Unhurried eye-level storybook camera drift with rigid world-lock on miniature sets, gentle breathing pauses on small discoveries, and smooth continuous settling holds."`
- **Keep Rationale Transparent**: Always provide a concise 1-sentence `visual_rationale` and `temporal_rationale` linking the suggested look and camera rhythm back to the creator's specific story so Step 2 guides the creator clearly.
