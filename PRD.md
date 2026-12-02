# StoryCraft — Product Requirements Document (PRD)

| Field | Detail |
|---|---|
| **Product Name** | **StoryCraft** |
| **Document Version** | v2.3 — Continuity-First AI Film Studio with 26-Skill Gemini Director Engine |
| **Deployment Target** | Local Studio + Private Google Cloud Run (Vertex AI ADC + Private GCS Media Vault) |
| **Core AI Stack** | `gemini-4-hydrogen` (Planner, Reference Analyzer, Vision & Clip QA), `gemini-3-pro-image` / Nano Banana Pro (Style & Asset Images), `gemini-omni-1.2-flash` (3s–15s Reference-to-Video), `gemini-3.8-flash-tts` (Locked Narrator Audio) |
| **Skills Library** | **26 Uniform Gemini Skills**: 16 Core Craft Skills (`skills/core/`) + 10 Genre/Format Playbooks (`skills/playbooks/`) |

---

## 1. Product Overview

### 1.1 Vision & Mission
**StoryCraft** is a continuity-first, 5-stage AI film studio that turns a single-sentence story premise into a cohesive, narrated, publication-ready short film (30s–180s) — complete with locked visual, temporal, and audio direction, visually verified single-perspective cast/props/sets, structured video direction, stitched MP4 + SRT export, and portable film backup/recovery.

### 1.2 Strategic Context: The Continuity & Director's Intent Gap
Modern generative video and image models (`gemini-omni-1.2-flash` and `gemini-3-pro-image` / Nano Banana Pro) have crossed the quality bar for stylized animation, historical mini-docs, claymation explainers, Vox-style motion essays, anime action sagas, and brand/app promos. Yet producing a **cohesive, emotionally engaging multi-scene film** remains painfully broken:
- Generating one standalone 10-second clip is easy; directing an 8-scene, 60–90 second story with one consistent visual medium, recognizable recurring characters, subtle human acting, grounded motion physics, clean props, deliberate camera motion, and a single narrator voice currently requires duct-taping LLM chat windows, raw prompt libraries, image generators, video generators, and external video editors.
- Workflow wrappers alone only reduce clicks — they still produce generic, melodramatic, clone-prone clips when prompts lack real film craft. Creators burn expensive video credits discovering defects that a real film crew would prevent before rolling camera.

### 1.3 Core Product Thesis & Differentiation
Raw single-clip generation is rapidly commoditizing; **encoded Director's Intent, pre-production continuity, left-shifted QA, and credit efficiency** are where durable value lives. StoryCraft differentiates on four pillars:
1. **Three-Pillar Style Lock (Step 2)**: Separates film direction into **Visual** (look, medium, palette), **Temporal** (camera movement, motion cadence, pacing), and **Audio** (narrator voice, delivery style via native `SpeechMetadata`, score, soundscape) — each definable via prompt, reference image, reference video, or shared video, with multimodal Style DNA auto-extraction.
2. **Embedded 23-Skill Gemini Director Engine (`skills/core/` + `skills/playbooks/`)**: Operationalizes **13 Core Craft Skills** (mirroring real film crew departments — acting, two-character blocking, camera direction, virtual multicam, complex motion physics, causal physics & rigid world-lock, video edit/swap, single-perspective asset craft, storyboard planning, reference DNA extraction, music/lip-sync timing, Omni direction, and axis QA) plus **10 Selectable Genre/Format Playbooks** directly into software prompts instead of fragile copy-paste templates.
3. **Deterministic 4-Part Video Prompt Compiler (`REFERENCES` → `SEQUENCE` → `EACH SHOT` → `SOUND`)**: Compiles every video prompt with ordinal natural-language reference binding, shot organization, per-shot start/action/end cues, chronological diegetic sound design, and persistent failure-prevention guardrails.
4. **Left-Shifted Axis QA, Single-Perspective Enforcement & Cross-Scene Continuity**: Catches multi-view cutaways, stray figures, style drift, and archetype collapse at the cheap image stage (Step 3), audits rendered clips frame-by-frame (Step 4), hands observed end-frame truth from Scene N to Scene N+1, verifies scene junctions before final stitching (Step 5), and preserves complete project snapshots via **Save & Recover Film**.

### 1.4 North Star & Success Metrics

| Metric | Manual Multi-Tool Baseline | StoryCraft Target |
|---|---|---|
| **First-Try Scene Acceptance Rate** | ~30–45% (frequent prompt/action retries) | **75%+** via 23 Gemini Skills + 4-Part Compiler + Rulebook |
| **Pre-Video Asset Defect Catch Rate** | Manual (often missed until video renders) | **90%+** caught inline at Step 3 Axis Vision QA |
| **End-to-End Time for a 60–90s Film** | 3–5 hours across 3–4 tools | **Under 25 minutes** inside one unified studio |
| **Narrator Voice Consistency** | Fragile (timbre drift across independent clips) | **100%** identical voice via locked `gemini-3.8-flash-tts` + `SpeechMetadata` |
| **Manual Context Switches** | 30+ switches across Chat, Flow, and NLE | **0** (single continuous 5-stage workspace with Save/Recover) |

---

## 2. User Personas

### 2.1 Primary Persona: Solo AI Storyteller & Visual Creator ("Nova")
- **Profile**: Independent YouTube, Reels, and Shorts creator making 45s–3m stylized short films (fables, craft storybooks, anime sagas, comic sequences, historical micro-docs, visual essays, serialized microdramas). Fluent in creative direction and AI tools, not a traditional 3D/VFX studio.
- **Goals**: Ship memorable, cohesive multi-scene films weekly; maintain a signature look across every character and set; protect API/generation budgets by getting usable clips on Take 1; iterate surgically when one beat misses.
- **Frustrations**: Burning credits on bizarre prompt failures; style drifting between characters and props; moonwalking motion or identity swaps in two-character scenes; losing emotional subtlety to robotic AI acting; jarring cuts between scenes.
- **Why Primary Beachhead**: Highest weekly production volume, acute credit sensitivity, exact workflow fit, and organic distribution through published films.

### 2.2 Secondary Persona: Indie Brand & Growth Marketer ("Maya")
- **Profile**: Startup founder or lean creative marketer producing 15s–60s founder stories, tactile product showcases, app/UI launch trailers, and beat-synced social ads without a $25k animation agency budget.
- **Goals**: Strict visual brand consistency; sharp flat-screen UI legibility and clean hero product renders without hallucinated people or duplicated props; fast narration copy edits without re-rendering video clips.
- **Frustrations**: Brand palette drift; distorted product proportions or gibberish UI text; needing an external editor just to align voiceover and music ducking.

### 2.3 Secondary Persona: Educator & Interactive Author ("David")
- **Profile**: Science/history educator, curriculum designer, or children's author turning lessons and stories into claymation explainers, Vox-style paper-collage essays, faceless 2D infographic card explainers, or illustrated fables.
- **Goals**: Factually accurate visual analogies; crisp, readable, correctly spelled short on-screen labels; calm, trustworthy voice continuity; zero unintended artifacts in kid-safe content.
- **Frustrations**: Boring slideshow pacing; misspelled AI text; complex editing software; historical figures collapsing into cartoonish tropes (e.g., kings turning into Santa Claus).

### 2.4 Secondary Persona: Agency Creative Director / Pitch Producer ("Elena")
- **Profile**: Builds animated mood reels, pitch animatics, and multi-variant concept proofs for clients under 24-hour deadlines.
- **Goals**: Upload a client's reference image or mood video to lock visual and temporal direction immediately; inspect and tweak exact prompts; swap one scene beat or save/restore project snapshots on client feedback without rebuilding the whole reel.
- **Frustrations**: Opaque black-box generation where prompts can't be inspected; redoing an entire pitch deck's visuals when art direction shifts.

---

## 3. User Needs & Pain Points

| ID | User Need | Core Pain Point | StoryCraft Product Solution |
|---|---|---|---|
| **UN-01** | **Plan before spending credits** | Jumping straight from a 1-line idea to video generation wastes credits on incoherent pacing and missing assets. | **Step 1 Story & Playbook Intake** (14 selectable pacing templates, including 10 Gemini skill playbooks) generates a full editable Storyboard, Style Guide, and Cast/Prop/Set list before generating any media. |
| **UN-02** | **Control look, motion, and sound independently** | Creators know what a film should look like, move like, and sound like — sometimes via text, sometimes via a reference image or video — and want to iterate until satisfied. | **Step 2 Minimal 3-Card Style Setup** (Visual, Temporal, Audio) supports prompts, image uploads, video uploads, 1-click shared Visual+Temporal video, audio uploads, and unlimited regeneration. |
| **UN-03** | **Keep every character, prop, and set in one visual world** | Characters and sets drift into mismatched rendering mediums or combine incompatible views (e.g., exterior + cutaway interior) in a single reference image. | **Step 2 → Step 3 Strict Visual Conditioning + 1-Image = 1-Perspective Auto-Split** anchors every asset on Step 2 Visual Style, auto-splits dual-view needs into separate single-view assets, and flags stale assets for 1-click **Regenerate All**. |
| **UN-04** | **Organize and inspect production assets effortlessly** | Flat unsorted grids of 10+ characters, props, and locations are hard to scan, and hidden prompts or opaque models make debugging impossible. | **Categorized Step 3 Gallery** grouped into **Cast**, **Props**, and **Sets & Locations** with filter pills, scene usage badges, `Split into 2 Views`, clean non-duplicate prompt editing, and per-stage Gemini model badges across all 5 stages. |
| **UN-05** | **Catch defects before expensive video generation** | Tiny stray people inside prop references, cutaway composites, or warped hands silently contaminate every downstream video scene. | **Inline Axis Vision QA (`gemini-4-hydrogen`)** automatically audits every asset across Identity, Style, Single-Perspective Framing, and Stray Figures with 1-click **Fix & Regenerate** or **Split into 2 Views**. |
| **UN-06** | **Consistent voice and exact clip pacing** | Re-selecting voices per clip causes timbre drift; raw style prefixes get spoken aloud; re-voicing rendered clips can break video timing. | **Audio-First Locked Narrator (`gemini-3.8-flash-tts`)** passes style direction cleanly via native `SpeechMetadata`, auto-sizes new clips (`3s`–`15s`), and supports duration-safe batch re-voicing of already-rendered scenes. |
| **UN-07** | **Compound creative learning over time** | Creators repeatedly hit the same AI failure modes across projects because fixes live only in fleeting chat history. | **Reject-and-Learn Failure Rulebook** turns every rejected clip diagnosis into a persistent guardrail automatically compiled into future scenes. |
| **UN-08** | **Finish, save, and recover inside one studio** | Exporting loose clips to external editors adds hours of friction, and losing an in-progress film or snapshot risks costly re-renders. | **Step 5 Continuity Audit, PyAV Film Assembler & Save/Recover Film** audits junctions, mixes ducked audio + `.srt` subtitles, and archives/restores complete project bundles in GCS or portable `.zip` files. |

---

## 4. Prompting Pain Points Solved by StoryCraft's 23 Skills

Raw prompting of generative image and video models fails in predictable, recurring ways discovered across real production runs. StoryCraft solves **15 major prompting and filmmaking pain points** systematically through its **13 Core Craft Skills** (`skills/core/`), **10 Genre Playbooks** (`skills/playbooks/`), and deterministic prompt compilers — embedding real director's intent directly into every generation.

| # | Prompting Pain Point | What Goes Wrong Without Skills | Gemini Skill(s) That Solve It | How StoryCraft Enforces the Fix |
|---|---|---|---|---|
| **1** | **Archetype Collapse & Generic Characters** | Vague labels (*"wise old king"*) turn into Santa Claus; generic nouns erase memorable character silhouettes. | `nano-banana-assets.md`, `storyboard-and-shot-planning.md` | Enforces concrete period silhouettes, garment fabrics/colors, and 5 immutable character DNA anchors carried verbatim across scenes. |
| **2** | **Multi-Character Identity Swap & Blending** | Two characters sharing a scene swap hats, hairstyles, outfits, or merge into one ambiguous figure during interaction. | `two-character-blocking.md`, `ai-actor-performance.md` | Assigns exclusive visual markers, uses unique proper names instead of `he/she`, locks left/right spatial positions, and explicitly names who touches key props. |
| **3** | **Turnaround Lineups & Dual-View Cutaway Bleed** | Asking for 4-view turnaround sheets or exterior+interior cutaways in one reference spawns duplicate actor clones or sliced-open vehicles in Omni video. | `nano-banana-assets.md`, `video-qa-continuity.md` | Enforces strict **1-Image = 1-Perspective**: single full-body character views, automatic planner splitting of exterior/interior needs into two separate assets, Vision QA `multi_perspective_detected` check, and 1-click `Split into 2 Views`. |
| **4** | **Tabletop Box Edges & "Ghost Passengers"** | Words like *"miniature diorama"* produce desk edges and cardboard walls; hanging garments or empty vehicles spawn phantom wearers or tiny stray people. | `nano-banana-assets.md`, `video-qa-continuity.md` | Locations enforce **full-frame eye-level edge-to-edge** composition; props enforce **anti-ghosting** (*"completely empty and unoccupied, zero people, zero hands, gravity pulls empty fabric straight down"*), verified by Step 3 Axis Vision QA. |
| **5** | **Uploaded Reference Images/Videos Fighting Text Prompts** | Uploaded visual images or motion videos collide with stale Step 1 text, diluting look or motion transfer — or copying the reference's original characters. | `reference-analyzer.md`, `video-edit-and-swap.md` | On Step 2 upload, `gemini-4-hydrogen` extracts transferable **Visual Style DNA** and **Temporal Motion DNA** while stripping original subjects; Step 3 switches to `STRICT VISUAL STYLE TRANSFER`. |
| **6** | **Static Posed Video Clips & Overloaded Beats** | Describing outcomes (*"Arthur pulls the sword"*) creates a character statically posing; cramming 5 actions into 10s warps limbs and drops story beats. | `omni-cinematic-direction.md`, `storyboard-and-shot-planning.md` | Enforces **"one shot = one job"**, 5-second hook cadence, concrete physical verbs (`grips`, `lowers`, `lifts`), and explicit `Start frame:` → `Action:` → `Ends on:` beats inside `EACH SHOT`. |
| **7** | **Robotic or Melodramatic Emotional Acting** | Writing emotion labels (*"she looks heartbroken"*) yields stiff, wooden, or cartoonish theatrical crying that breaks viewer empathy. | `ai-actor-performance.md` | Applies the **Ten Laws** and **Three-Phase Emotional Arc** (*Suppression → Crack → Recovery*) shifting **one facial area at a time** via quantified involuntary physiology (iris focus, eyelid droop, swallow, breath catch, single unwiped tear) with silence holding the landing. |
| **8** | **Moonwalking Feet, Weightless Action & Crowd Drift** | Action shots glide like ice-skating, limbs morph mid-swing, and vague plurals (*"the guards"*) multiply from 3 people to 6. | `complex-motion-choreography.md` | Names explicit ground contact (`heel-to-toe strike pushing off wet stone`), matches side-profile tracking speed to subject speed, locks exact subject counts (`exactly three`), and applies **one focused physics clause per beat** so motion stays fluid, never stiff. |
| **9** | **Hand Physics Failure & Prop Multiplication** | Fine multi-finger actions melt hands; describing a hero prop twice spawns duplicate objects or resets object states mid-shot. | `omni-cinematic-direction.md`, `camera-direction.md` | Limits shots to one active hero prop with explicit **prop-state locks**, cheats delicate hand physics cleanly, and applies the **Camera Safety Rule** (simpler/locked-off camera whenever hand or rapid limb motion is complex). |
| **10** | **Aimless Camera Drift & Broken Multi-Cam Eyelines** | Unspecified camera moves wander aimlessly, cross the 180-degree line between dialogue angles, or never settle on emotional peaks. | `camera-direction.md`, `virtual-multicam-directing.md` | Separates **what moves vs. what stays still**, declares explicit **camera stopping cues**, and orchestrates virtual multi-camera coverage (Master, OTS, Close-Up, Insert) with matched eyelines and axis lock. |
| **11** | **Uncontrolled Subject Swaps & Flat Plate Transitions** | Swapping a wardrobe/subject or animating a static plate warps background geometry or drifts lighting mid-clip. | `video-edit-and-swap.md` | Locks unchanged lighting, environment geometry, and shadows explicitly while isolating only the target subject/wardrobe swap or deliberate plate-to-video motion reveal. |
| **12** | **Flat Slideshow Pacing & Off-Beat Cuts** | Arbitrary 10-second holds feel sluggish; visual cuts miss musical accents and narration rhythm. | `music-lipsync-timing.md` | Aligns cut cadence to musical beat grids (bar starts, drops, calm breaks) and matches visual beat durations to natural spoken rhythm without speeding up or pitch-shifting narration. |
| **13** | **Garbled On-Screen Text, Leaked Filenames & Voice Drift** | Asking video models for long text or spoken lines produces gibberish labels, leaked filenames, and shifting voices across clips. | `omni-cinematic-direction.md`, Playbooks | Limits AI-rendered on-screen text to **1–4 short punctuation-free verbatim words**, bans filename leaks, and forces diegetic-only `SOUND` (`No spoken dialogue. No voiceover narration.`) so locked `gemini-3.8-flash-tts` carries narration cleanly. |
| **14** | **Blind Re-Rolling & Jarring Cross-Scene Discontinuity** | Creators blindly re-roll failing clips without knowing which prompt block broke, and Scene N+1 forgets where characters ended in Scene N. | `video-qa-continuity.md` | Step 4 **Audit Clip** samples frames via PyAV across **Identity, Style, Physics, Staging**, pinpoints the failing block (`references / sequence / each_shot / sound`), hands Scene N's rendered final frame (`observed_end_state`) into Scene N+1, and runs Step 5 **Check Continuity** across all junctions. |
| **15** | **Phantom Prop Drift & Uncaused Object Movement** | Resting props (e.g., a bag by a window) slide away on their own as a character approaches or the camera dollies, breaking physical realism. | `causal-physics-world-lock.md`, `video-qa-continuity.md`, 4-Part Compiler | Pins every resting prop to its contact surface rigidly in world space during camera movement, choreographs spatial clearance (character leans over or visibly grasps/moves the prop), requires an explicit physical cause (`Cause -> Contact -> Effect`) for every motion (wind rustling a leaf, foot kicking a ball), and flags uncaused drift in Step 4 Clip QA. |

### Complete Core Craft Library (`skills/core/` — 13 Skills)
1. **`omni-cinematic-direction.md`** — 4-part (`REFERENCES / SEQUENCE / EACH SHOT / SOUND`) Gemini Omni video planning & compilation.
2. **`ai-actor-performance.md`** — Physical micro-expression acting (*Suppression → Crack → Recovery*, proper names, single-area facial shifts).
3. **`camera-direction.md`** — Shot size progression, Camera Safety Rule, 180-degree geography, and camera stopping cues.
4. **`nano-banana-assets.md`** — Strict single-perspective cast, anti-ghosting prop/garment physics, and edge-to-edge full-frame set craft.
5. **`reference-analyzer.md`** — Multimodal extraction of Visual Style DNA and Temporal Motion DNA on Step 2 reference uploads.
6. **`video-qa-continuity.md`** — Axis-by-axis Vision QA, frame-sampled Clip QA (including uncaused prop drift checks), observed end-frame handoff, and cross-scene continuity audits.
7. **`two-character-blocking.md`** — Multi-character spatial blocking, exclusive visual markers, and identity isolation across shared shots.
8. **`complex-motion-choreography.md`** — Dance/combat/sports/stunt/creature choreography, ground contact, matched tracking speed, count locks, and balanced single-clause physics.
9. **`storyboard-and-shot-planning.md`** — Beat breakdown, 5-second hook cadence, multi-day wardrobe/time-of-day asset planning, and shot progression.
10. **`video-edit-and-swap.md`** — Generative video editing, subject/wardrobe swap, motion transfer, and plate-to-video direction.
11. **`virtual-multicam-directing.md`** — Virtual multi-camera coverage (Master, OTS, Close-Up, Insert) with matched eyelines and axis lock.
12. **`music-lipsync-timing.md`** — Beat-grid act pacing, bar-aligned cuts, and timing alignment with locked narrator voiceover.
13. **`causal-physics-world-lock.md`** — Rigid world-lock for resting props/architecture during camera movement and strict `Cause -> Contact -> Effect` motion choreography across every genre.

### Genre & Format Prompting Solved by the 10 Playbooks (`skills/playbooks/`)
1. **Craft Storybook (`craft-storybook.md`)**: Solves static craft clips via constant 1.5s tactile motion, build-in openers, and handmade craft transitions (patch slap, page turn, stitch wipe).
2. **Claymation Explainer (`claymation-explainer.md`)**: Solves dry explainers via misconception-first arcs, everyday-object analogies, unobstructed clay headroom, and crisp clay labels.
3. **Vox Paper-Collage Doc (`vox-collage-doc.md`)**: Solves cheap Ken-Burns slideshows via self-assembling 12fps halftone cut-outs, hand-drawn ink arrows, and physical visual metaphors.
4. **Painted Moving-Oil Film (`painted-oil-film.md`)**: Solves plastic CGI drift via explicit dry-brush oil/gouache anchors, living atmospheric layers, and designed visual bridge beats.
5. **Serialized Microdrama (`microdrama-series.md`)**: Solves low-retention shorts via 3-second tension hooks, AI Actor micro-expressions, motivated eye-line cuts, and vertical 9:16 continuity.
6. **Beat-Synced Brand Ad (`beat-synced-brand-ad.md`)**: Solves inconsistent product ads via sensory macro-to-wide contrast, locked hero product proportions, and negative space for short copy.
7. **Faceless 2D & Card Explainer (`faceless-2d-explainer.md`)**: Solves cluttered or dull educational shorts via fact-first scripts, 10s modular blocks, persistent anchor/through-line visuals, brisk 2–2.5s shot variety, opaque limbs, and restrained launch-film sound design.
8. **Comic & Graphic-Novel Motion (`comic-panel-storyboard.md`)**: Solves inconsistent illustrated panels via rolling artist continuity (locked ink weight, halftones, and color grade), bold dramatic angle shifts, and clean single-view reference discipline.
9. **Anime Character Action & Saga (`anime-character-action.md`)**: Solves drifting anime episodes via 5-trait character DNA, mid-action 1–2s hooks, weighted anticipation-strike-settle sakuga motion, and seamless bridge-frame chaining.
10. **App, UI & Kinetic Promo Remix (`app-promo-remix.md`)**: Solves blurry software demos and unfocused launch trailers via crisp flat-screen UI clarity, state-to-state visual proof, beat-grid act arcs (Intro → Drop → Feature Crops → Break → Comeback → End Card), and punchy 1–3 word typographic slams.

---

## 5. Critical User Journeys (CUJs)

### CUJ 1: Premise & Playbook to Approved Storyboard (Step 1)
1. Creator opens StoryCraft, clicks **+ New Film**, enters a 1-sentence premise, chooses target duration (`15s`–`300s`), aspect ratio (`16:9` or `9:16`), and selects one of **14 pacing/genre playbooks** (4 classic templates + 10 Gemini skill-backed playbooks).
2. `gemini-4-hydrogen` (guided by `skills/core/` + selected playbook) generates a complete **Director Blueprint**: Style Guide, Cast/Props/Sets Asset Guide (clean single-perspective subject descriptions, auto-splitting dual exterior+interior needs, locations ordered first), and Scene Storyboard (`SEQUENCE` + `EACH SHOT` + chronological `SOUND` timeline).
3. Creator reviews and edits any title, narration line, or beat directly before spending any image or video credits.

### CUJ 2: Three-Pillar Style Setup & Reference Analysis (Step 2)
1. Creator opens the minimal 3-card **Style** screen (**Visual**, **Temporal**, **Audio**).
2. Creator either iterates prompts with **Generate / Regenerate** (`gemini-3-pro-image` / Nano Banana Pro for Visual, 4s `gemini-omni-1.2-flash` preview for Temporal, `gemini-3.8-flash-tts` audition for Audio using native `SpeechMetadata`) OR uploads a reference image, reference video, 1 shared video for both Visual & Temporal, or reference audio clip.
3. On image or video upload (and generated Step 2 Visual keys), `reference-analyzer.md` + `gemini-4-hydrogen` automatically extracts structured subject-free **Visual Style DNA** / **Temporal Motion DNA** and displays a compact summary on the card.
4. Creator clicks **Continue →** to lock styles and advance to Cast, Props & Sets.

### CUJ 3: Categorized Cast, Props & Sets + Axis Vision QA (Step 3)
1. Step 3 displays the active **Step 2 Visual Style** anchor bar at the top, followed by category filter pills (**All**, **Cast**, **Props**, **Sets**, **Needs Attention**) and three organized sections (**Cast**, **Props**, **Sets & Locations**).
2. Creator clicks **Generate All Cast & Sets** (or **Regenerate All** after tweaking Step 2 Visual Style). Every image is generated via `gemini-3-pro-image` (Nano Banana Pro) conditioned strictly on Step 2 Visual Style DNA (anti-scene-bleed) and `nano-banana-assets.md`, with Portrait → Portrait-locked Full Body characters and automatic 1-retry QA self-healing.
3. Automated **Axis Vision QA** (`gemini-4-hydrogen`) audits every card on Identity, Style, Single-Perspective Framing (`multi_perspective_detected`), and Stray Figures; flagged defects show 1-click **Fix & Regenerate** or **Split into 2 Views**.
4. Creator can edit descriptions, recategorize assets, split dual-view assets into two single-view images, or upload custom replacements.

### CUJ 4: Audio-First 4-Part Scene Production (Step 4)
1. Creator clicks **Voice All** (or per-scene **Voice**) to generate locked narrator WAVs via `gemini-3.8-flash-tts` (passing voice direction cleanly via `SpeechMetadata` so style notes are never spoken aloud), automatically sizing new clips (`3s`–`15s`) and preserving video duration safely when re-voicing already-rendered scenes.
2. Creator opens **Compiled Video Prompt (`REFERENCES • SEQUENCE • EACH SHOT • SOUND`)** or edits **Sequence & Each Shot** and **Sound Timeline** inline.
3. Creator clicks **Render Scene** (or **Render All Scenes**, max 2 concurrent) powered by `gemini-omni-1.2-flash` with ordered image + video references.
4. Upon render completion, StoryCraft automatically captures the clip's final frame (`continuity_frame_media_id`) via PyAV.

### CUJ 5: Post-Render Clip QA, Continuity Handoff & Reject-to-Learn (Step 4 Loop)
1. Creator clicks **Audit Clip** on a rendered scene. PyAV extracts 4 evenly spaced frames and `gemini-4-hydrogen` evaluates **Identity, Style, Physics, and Staging**, identifies the failing block (`references`, `sequence`, `each_shot`, or `sound`), and records the clip's `observed_end_state`.
2. StoryCraft automatically recompiles Scene N+1 so its `SEQUENCE` block inherits Scene N's observed end state.
3. If an issue requires fixing, creator clicks **Something Looks Wrong?**, describes the defect, and clicks **Fix & Learn** — rewriting that scene's shot plan, optionally saving a permanent rule to the global **Guardrail Rulebook**, and re-rendering only that scene.

### CUJ 6: Cross-Scene Continuity Audit, Final Cut Assembly & Save/Recover Film (Step 5)
1. Creator clicks **Check Continuity** to audit every adjacent scene junction (`Scene N → Scene N+1`) for wardrobe, prop, lighting, and spatial consistency, receiving concise bridge tips for any flagged jump.
2. Creator sets ambient audio ducking (`-14 dB`), crossfade transition (`0s`, `0.25s`, `0.5s`), and `.srt` subtitles toggle, then clicks **Assemble Final Film**.
3. Embedded PyAV concatenates clips, mixes the locked TTS voiceover over ducked ambient audio, generates `.srt` captions, and provides inline screening + **Download MP4 / .SRT**.
4. Creator clicks **Save Film** from the topbar or Step 5 to persist a versioned full-project backup snapshot to the Private GCS Vault (or download a portable `.zip` archive), and can recover any saved film at any time via **Recover Film** in the sidebar.

---

## 6. Product Features & Roadmap

### 6.1 P0 — Built & Live in StoryCraft Today

| Stage / Area | Feature | Models & Skills |
|---|---|---|
| **Step 1: Story** | Fast 1-line intake + script upload + **14 Pacing/Genre Playbooks** (4 classic + **10 Gemini skill playbooks**) + editable Storyboard + automatic dual-perspective asset splitting + per-stage model badges | `gemini-4-hydrogen` + all 16 `skills/core/` + 10 `skills/playbooks/` |
| **Step 2: Style** | Minimal 3-card Visual, Temporal, and Audio Style Studio (prompt regen, image/video/audio uploads, shared 1-video Visual+Temporal, 30 voices with native `SpeechMetadata` style control) | `gemini-3-pro-image`, `gemini-omni-1.2-flash`, `gemini-3.8-flash-tts` |
| **Step 2: Intelligence** | Automatic Multimodal Reference Style Analyzer extracting subject-free Visual Style DNA & Temporal Motion DNA | `gemini-4-hydrogen` + PyAV + `reference-analyzer.md` |
| **Step 3: Cast & Sets** | Categorized gallery (**Cast**, **Props**, **Sets & Locations**), filter pills, scene usage tags, Flow-style 2-image Characters (Portrait → Portrait-locked Full Body + Acting Style + 30-Voice Studio), **1-Image = 1-Perspective** enforcement + **Split into 2 Views**, Step 2 style anchor bar, **Regenerate All** (`force=true`), selective invalidation on Visual changes | `gemini-3-pro-image` (Nano Banana Pro) + `nano-banana-assets.md` + `character-acting-physicality.md` |
| **Step 3: QA** | Inline Automated View-Aware Axis Vision QA (`Identity`, `Style`, `Single-Perspective Framing`, `Stray Figures`) + Automatic 1-Retry Self-Healing + 1-click **Fix & Regenerate** | `gemini-4-hydrogen` + `video-qa-continuity.md` |
| **Step 4: Compiler** | Deterministic **4-Part Video Prompt Compiler** (`REFERENCES` → `SEQUENCE` → `EACH SHOT` with Character Acting & Physicality → `SOUND`), rigid world-lock & causal physics enforcement, max-6 image & max-1/3 video cap validation, playbook directives, continuity handoff | `prompt_compiler.py` + 16 `skills/core/` + 10 `skills/playbooks/` |
| **Step 4: Production** | Audio-first locked TTS duration sizing + duration-safe batch re-voicing, Omni 1.2 Flash R2V rendering, live SSE progress banner with auto-reauth, **Audit Clip** offline frame QA, **Reject-and-Learn** Rulebook | `gemini-3.8-flash-tts`, `gemini-omni-1.2-flash`, `gemini-4-hydrogen`, PyAV |
| **Step 5: Screening & Backup** | **Check Continuity** cross-scene junction auditor, embedded PyAV MP4 stitcher with ducked audio mix, crossfades, `.srt` subtitle export, plus **Save Film & Recover Film** (GCS cloud snapshots + portable `.zip` backup/restore with zip-slip protection) | `gemini-4-hydrogen` + PyAV + `video-qa-continuity.md` + `backup_service.py` |
| **Platform & Security** | Turnkey GCP Vertex AI ADC + private uniform-access GCS Media Vault (`delta-storycraft`), strict CSP (zero `innerHTML`, zero inline styles), CSRF + HttpOnly session cookies, magic-byte + re-encode upload validation, parameterized SQLite, Cloud Run scripts | FastAPI, Vanilla ESM JS, SQLite, PyAV, GCP Vertex AI & GCS |

### 6.2 P1 — Fast Follow
- **Interactive Storyboard Keyframe Mode**: Generate approved opening keyframes per scene (`--first-frame` / `--last-frame` transitions) and chain 20–30s extended camera moves using Omni `previous_interaction_id`.
- **Bespoke Instrumental Score Generation**: Continuous musical score aligned to scene mood markers so music flows seamlessly across cuts.
- **Custom Narrator Voice Cloning / Design**: Save branded storyteller voice profiles alongside project styles.
- **Per-Scene Cost & Credit Estimator**: Display estimated image/video generation spend before launching batch jobs.

### 6.3 P2 — Multi-User Cloud SaaS Scale
- Multi-tenant OAuth 2.0 / OIDC + Cloud IAP authentication, team workspaces, and RBAC.
- Cloud SQL (PostgreSQL) persistence + Cloud Tasks distributed async render queue.
- Shareable client screening links with timestamped review comments and community-published Gemini Skill Playbook packs.
