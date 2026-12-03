---
name: script-authoring
description: Use whenever writing a new film script from scratch for StoryCraft or reformatting an existing screenplay, tutorial, or video script so it uploads cleanly into Step 1 with exact 1-to-1 scene fidelity, automatic Playbook/metadata detection, single-perspective assets, <=15s clip pacing, spoken-for-the-ear dialogue/narration, and clean 3-bus audio separation.
stage: Pre-Production & Step 1 — Script Authoring, Reformatting & Upload Preparation
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
  - lyria-3-pro-preview
  - gemini-3-pro-image
source: StoryCraft 5-Stage Architecture + Live Script Parser & Spoken Dialogue Craft Standards
---

# StoryCraft Film Script Authoring & Formatting Craft

## When to Use
- Writing a brand-new uploadable `.txt` / `.md` / `.fountain` film script tailored specifically for StoryCraft.
- Reformatting a traditional screenplay, YouTube essay, screencast outline, or 24-second voiceover script so StoryCraft imports every scene cleanly without compression, narration overflow, cutaway failures, or audio bus clashes.

## Why Traditional Video Scripts Break AI Film Pipelines
Conventional scripts routinely fail on first import for five predictable reasons:
1. **Oversized 18s–30s Segments**: Gemini Omni 1.2 Flash renders clips strictly inside **`3s–15s`** (`7s–12s` sweet spot). A 24-second, 55-word voiceover block either overflows the 15s clip ceiling or forces the planner to merge and drop beats.
2. **Missing Machine-Readable Metadata**: Scripts without explicit `PLAYBOOK`, `AUDIENCE`, `ASPECT RATIO`, `RUNTIME`, and `MUSIC SCORE` headers leave setup choices ambiguous.
3. **Per-Clip Music Micro-Cues Instead of Continuous 3-Bus Pacing**: StoryCraft composes **ONE continuous film-wide Lyria 3 Pro score in Step 2** and masters all three audio buses in Step 5 (`Bus 1`: Omni dialogue/foley, `Bus 2`: Gemini 3.8 Flash TTS narrator, `Bus 3`: Lyria 3 Pro continuous score). Writing `[MUSIC SOLO]` / `[MUSIC DUCKS]` micro-cues inside raw clips causes Omni to fight the score instead of using clean per-scene `AUDIO MODE` tags.
4. **Dual-View Traps & Split-Screens**: Asking for `"split-screen vector animation"`, `"cross-section cutaway"`, or combining a building's exterior and interior in one asset triggers Step 3 Vision QA failures and broken video framing.
5. **Flat Literary Prose Instead of Spoken Breath Units**: Essay-style prose read aloud sounds robotic; mixing on-screen character dialogue and off-screen narrator voiceover inside the same 10s scene causes voice collisions.

## Rules (The Eight Laws of StoryCraft Scriptwriting)

### 1. Start Every Script With the Standard Metadata Header Block
Include a clean top header block so StoryCraft's parser (`app/services/script_parser.py`) auto-detects every setting immediately on upload or paste:
- `TITLE:` — Clean evocative film title (`<= 80` chars).
- `PLAYBOOK:` — Exact StoryCraft Playbook ID from the 15 supported IDs (`science_fiction`, `microdrama_series`, `faceless_2d_explainer`, `app_promo_remix`, `craft_storybook`, `claymation_explainer`, `vox_collage_doc`, `painted_oil_film`, `beat_synced_brand_ad`, `comic_panel_storyboard`, `anime_character_action`, `historical_mini_doc`, `fable_legend`, `educational_explainer`, `brand_story`).
- `LOGLINE:` — Crisp 1–2 sentence premise capturing protagonist, conflict, and stakes (`<= 300` chars).
- `AUDIENCE:` — Specific viewer profile (e.g., `Sci-fi thriller audiences (Teens & Adults)`).
- `ASPECT RATIO:` — `16:9` (cinema/docs/tutorials) or `9:16` (vertical Reels/Shorts/mobile microdrama).
- `RUNTIME:` — Total duration plus exact scene count (e.g., `2:00 (120 seconds — 13 Scenes, 8s–10s each)`).
- `NARRATOR VOICE:` — Recommended base voice from the 30 official Gemini 3.8 Flash TTS voices (`Alnilam`, `Charon`, `Leda`, `Kore`, `Puck`, `Aoede`, `Sulafat`, `Algenib`, `Achernar`, `Achird`, `Despina`, `Erinome`, `Orus`, `Fenrir`, `Vindemiatrix`, etc.).
- `VISUAL STYLE:` — Concrete rendering medium, palette, lighting, and lens texture (zero text/watermarks).
- `TEMPORAL STYLE:` — Continuous in-shot camera motion and cadence (strict zero jump-cut / montage wording).
- `MUSIC SCORE:` — One cohesive film-wide Lyria 3 Pro score prompt (genre, instruments, BPM, dynamic arc).

### 2. Declare a Clean Single-Perspective Asset Roster Before Scene 1
Group recurring elements cleanly under `ASSET ROSTER (Single-Perspective Assets)`:
- **CHARACTERS**: Ordinary, non-celebrity original appearance + distinct silhouette/wardrobe + observable physical acting habits (posture, gait, hand/eye mannerisms) + `Voice:` casting from the 30 Gemini voices. Mark voice-only off-screen AI/phone/intercom speakers explicitly as `(Voice Only)` so Step 3 never invents an unwanted body.
- **PROPS**: Isolated hero objects on a dark matte studio backdrop, completely unoccupied (`zero people`, `zero hands`).
- **SETS**: Single coherent eye-level architectural perspectives. Whenever the story visits BOTH outside and inside a vessel or building, declare TWO separate single-view sets upfront (e.g., `Helios-9 Listening Station (Exterior)` AND `Observation Deck (Interior)`) — NEVER cutaways, cross-sections, or split-screens.

### 3. Distinguish Scenes (Shared Set) From Shots (6s–12s Render Clips, Hard 15s Ceiling)
- **Scene vs. Shot Hierarchy (Preferred for Multi-Angle Continuity)**:
  - A **Scene** (`SCENE 1: VERONA PALAZZO BALLROOM`) represents one continuous location/set and lighting state where the camera films from multiple angles or moves through the space (`SET:` + `BLOCKING:` lines declare the constant set and spatial geography).
  - Each **Shot** inside that Scene (`SHOT 1.1:`, `SHOT 1.2:`, `SHOT 1.3:`) is one `6s–12s` renderable video clip (`<= 15s` hard ceiling) with **ONE dominant visual or emotional job** (`One Shot = One Job`) and an explicit `CONTINUITY:` mode:
    - `CONTINUITY: establish` — First shot in a Scene (starts fresh on the Scene's Set / Master Blocking Plate; clean break from prior Scene).
    - `CONTINUITY: cut_anchor` — New angle, close-up, or reverse shot inside the **same Scene** (pulls a sharp anchor frame from the previous shot to lock character positions relative to the set, lighting, and props while moving the camera).
    - `CONTINUITY: continuous_start_frame` — Unbroken camera continuation from the previous shot's exact closing frame.
- StoryCraft preserves up to **30 shots 1-to-1** without compressing (flat `SCENE 1:`..`SCENE N:` scripts remain supported and automatically group consecutive shots sharing the same set into Scenes).
- Never write `18s–24s` blocks. Split long explanations or conversations into clean `8s–12s` shots.
- Do **NOT** append pipe-delimited summary tables (`Scene 1 | 00:00 - 00:02 | ...`) at the bottom of the script — keep the file clean production copy.

### 4. Assign Exactly ONE `AUDIO MODE` Per Scene (3-Bus Discipline)
Never mix on-screen character dialogue and off-screen narrator voiceover inside the same 10s scene. Assign each scene one clean role:
- `AUDIO MODE: narration` — Off-screen studio narrator (`Bus 2`, Gemini 3.8 Flash TTS). Include `DELIVERY:` (physical vocal tone for `SpeechMetadata`) and `NARRATION:` (strictly **10–19 spoken words** excluding inline tags). Characters on screen do NOT speak.
- `AUDIO MODE: dialogue` — On-screen lip-synced character or Host speech (`Bus 1`, Gemini Omni 1.2 Flash). Embed exact quoted lines inside `VISUAL:` beside physical-vocal acting cues; omit `NARRATION:`. Keep total spoken words `<= 22` per clip with clean single-speaker turn-taking.
- `AUDIO MODE: music_action` — **Zero talking** (`narration` and `dialogue` empty). Pure visual choreography, scale reveals, UI transitions, or emotional payoffs where Step 5's continuous Lyria 3 Pro score (`Bus 3`) swells in the foreground over crisp diegetic foley. Include at least 2–4 `music_action` breathers in every 2-minute script.
- `AUDIO MODE: ambient_only` — **Zero talking, zero score**. Pure room tone, breath, or tense stillness right before a dramatic turn.

### 5. Write Spoken-for-the-Ear Craft (Separate TTS Tags vs. Omni Dialogue Cues)
- **For `AUDIO MODE: narration` (Gemini 3.8 Flash TTS)**:
  - Write in 3–9 word breath units with contractions, fragments, ellipses (`...`), and em-dashes (`—`).
  - Use **1–3 empirically verified angle-bracket vocal cues**: `<short pause>`, `<long pause>`, `<breath>`, `<sigh>`, `<gasp>`, `<chuckle>`, `<laugh>`, `<whispering>`. NEVER use square brackets `[whispering]` or stage parentheses `(sigh)` inside spoken text.
  - Pair every narrated scene with a physical `DELIVERY:` line (e.g., `Hushed close-mic awe with a faint weary quiver, unhurried pace`).
- **For `AUDIO MODE: dialogue` (Gemini Omni 1.2 Flash)**:
  - NEVER insert `<short pause>` angle-bracket tags inside Omni quoted dialogue. Instead encode pauses and vocal breaks via punctuation (`...`, `—`) and physical acting prose right beside the quote (`she exhales shakily and whispers: "Wait... that's not static."`).

### 6. Keep Visuals Grounded, Single-Shot Clear, and Asset-Budgeted (`<= 5` Assets)
- List `ASSETS:` in strict priority order: **Locations first → Characters → Hero Props**, **at most 5 asset names per scene** (because Step 2's Master Style Key occupies slot 1 of Omni's 6-image limit).
- Write `VISUAL:` as **`Start frame: ... Action: ... Ends on: ...`** with concrete observable physical verbs, Rigid World-Lock for untouched props, and explicit Cause → Contact → Effect.
- Write `ON-SCREEN:` only when a crisp 1–5 word title card or metric overlay belongs on screen.
- Write `SOUND:` strictly as **diegetic physical foley and room tone** in chronological order — NEVER ask for background music inside individual scene `SOUND:` blocks (Step 2 + Step 5 handle the continuous musical score cleanly).

### 7. Bake Responsible AI & Original IP Craft Into the Script Upfront
- Give every human character ordinary, original, non-celebrity descriptions (never `"looks like [actor]"`).
- Replace any copyrighted franchise hero, mascot, or branded logo with a completely original archetype, palette, and emblem.
- Keep tense thrillers and classical tragedies tasteful PG-13 (convey dread, grief, and suspense through lighting, breath, silence, and stillness rather than graphic injury or explicit self-harm).

## Gold-Standard Script Template

```text
================================================================================
TITLE:          [Evocative Film Title]
PLAYBOOK:       [exact_playbook_id] ([Playbook Display Name])
LOGLINE:        [1-2 sentence premise with protagonist, conflict, and stakes.]
AUDIENCE:       [Target audience]
ASPECT RATIO:   16:9
RUNTIME:        2:00 (120 seconds — 12 Scenes, 8s–10s each)
NARRATOR VOICE: [Official 30-Voice Name] ([Brief timbre note])
VISUAL STYLE:   [Medium, palette, lighting, lens texture — zero text/watermarks.]
TEMPORAL STYLE: [Continuous in-shot camera motion and cadence — zero cut words.]
MUSIC SCORE:    [Continuous Lyria 3 Pro score: genre, instruments, BPM, arc.]
================================================================================

ASSET ROSTER (Single-Perspective Assets)
- CHARACTERS:
  * [Name] — [Ordinary age/features, wardrobe, physical acting habits.] Voice: [VoiceName] ([tone]).
- PROPS:
  * [Prop Name] — [Isolated object on dark matte studio backdrop, unoccupied.]
- SETS:
  * [Location Name (Exterior)] — [Single eye-level exterior view, unoccupied.]
  * [Location Name (Interior)] — [Single eye-level interior view, unoccupied.]

================================================================================
SCENE 1: [SHORT BEAT TITLE]  [00:00 - 00:10]  (10 sec)
================================================================================
AUDIO MODE: music_action
ASSETS:     [Location Name (Exterior)]
ON-SCREEN:  [Optional 1-5 word title]
VISUAL:     Start frame: [...]. Action: [...]. Ends on: [...].
SOUND:      [Chronological diegetic foley & room ambience — zero music.]

================================================================================
SCENE 2: [SHORT BEAT TITLE]  [00:10 - 00:20]  (10 sec)
================================================================================
AUDIO MODE: narration
ASSETS:     [Location Name (Interior)], [Character Name], [Prop Name]
DELIVERY:   [Physical vocal delivery & emotion cue for SpeechMetadata.]
NARRATION:  [10-19 spoken words in breath units with optional <short pause> / <breath>.]
VISUAL:     Start frame: [...]. Action: [...]. Ends on: [...].
SOUND:      [Chronological diegetic foley & ambience — zero music.]
```
