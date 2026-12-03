# StoryCraft Skills Library (Gemini-Native)

All active StoryCraft skills live in a single uniform Markdown format with YAML frontmatter (`name`, `stage`, `models`, `description`, `source`) tailored to StoryCraft's Google Gemini & Lyria stack (`gemini-4-hydrogen`, `gemini-3-pro-image`, `gemini-omni-1.2-flash`, `gemini-3.8-flash-tts`, `lyria-3-pro-preview`), organized logically by **film production department** and **genre format**.

Loaded at runtime by [skill_registry.py](../app/services/skill_registry.py).

---

## Core Craft Skills (`skills/core/` — 23 Active in 6 Departments)

### 1. Story & Scripting (`core/01-story-and-script/`)
1. **[Film Script Formatting & Import](core/01-story-and-script/film-script-format.md)** (`script-authoring`) — Standard header metadata, single-perspective rosters, 6s–12s scene pacing (1-to-1 up to 30 scenes), and 3-bus audio modes.
2. **[Storyboard & Shot Progression](core/01-story-and-script/storyboard-shot-planning.md)** (`storyboard-and-shot-planning`) — Blueprint beat breakdown, 5-second hook cadence, wardrobe/time-of-day states, and Wide → Medium → Macro shot progression.
3. **[Spoken Dialogue, Pauses & Emotion](core/01-story-and-script/spoken-dialogue-and-pauses.md)** (`spoken-dialogue-performance`) — Breath-unit writing, subtext, vocal micro-expressions, and Vertex-verified Gemini TTS angle-bracket tags (`<short pause>`, `<long pause>`, `<breath>`, `<sigh>`, `<gasp>`, `<chuckle>`, `<whispering>`).

### 2. Look, Style & Assets (`core/02-visual-style-and-assets/`)
4. **[Story-Matched Visual & Motion Style](core/02-visual-style-and-assets/story-matched-style-direction.md)** (`story-style-inspiration`) — Tailors Visual, Temporal, Audio, and Music direction to the story's era, genre, and cultural lineage.
5. **[Reference Photo & Video Style DNA](core/02-visual-style-and-assets/reference-style-extraction.md)** (`reference-analyzer`) — Extracts transferable brushwork, palette, lighting, and camera cadence from uploads without copying source objects.
6. **[Single-View Cast, Props & Sets](core/02-visual-style-and-assets/single-view-asset-design.md)** (`nano-banana-assets`) — Portrait → Portrait-locked Full Body characters, isolated dark-studio props, edge-to-edge sets, and proactive multi-view splitting.

### 3. Acting & Character Blocking (`core/03-acting-and-blocking/`)
7. **[Subtle Micro-Expression Acting](core/03-acting-and-blocking/micro-expression-acting.md)** (`ai-actor-performance`) — *Suppression → Crack → Recovery* physical acting shifting one facial area at a time instead of plastic emotion labels.
8. **[Character Posture, Gait & Habits](core/03-acting-and-blocking/character-posture-and-habits.md)** (`character-acting-physicality`) — Persistent per-character posture, walk rhythm, and signature hand/eye mannerisms woven into every Step 4 clip.
9. **[Two-Character Blocking & Identity Lock](core/03-acting-and-blocking/two-character-blocking.md)** (`two-character-blocking`) — Exclusive visual markers, proper names, and locked 180° screen-side geography so co-stars never swap outfits or merge.
10. **[Start-Frame & Cast Anti-Duplication](core/03-acting-and-blocking/start-frame-and-cast-binding.md)** (`start-frame-cast-binding`) — Binds 1 identity-only cast sheet per already-present character alongside Starting Frames / Master Plates with strict headcount locks so cast neither drift nor clone.

### 4. Directing, Camera & Physics (`core/04-camera-and-motion/`)
10. **[4-Part Video Scene Directing](core/04-camera-and-motion/four-part-video-directing.md)** (`omni-cinematic-direction`) — Deterministic `REFERENCES / SEQUENCE / EACH SHOT / SOUND` compilation enforcing *One Shot = One Job* and physical verbs.
11. **[Camera Movement & Lens Safety](core/04-camera-and-motion/camera-movement-and-safety.md)** (`camera-direction`) — Camera Safety Rule, reliable lens vocabulary, moving vs. stationary separation, and explicit camera stopping cues.
12. **[Multi-Camera Angles & Eyelines](core/04-camera-and-motion/virtual-multicam-coverage.md)** (`virtual-multicam-directing`) — Matched Master → Over-the-Shoulder → Close-Up coverage with unbroken 180° eyelines.
13. **[Grounded Physics & Stationary Props](core/04-camera-and-motion/grounded-physics-world-lock.md)** (`causal-physics-world-lock`) — Rigid world-lock keeping stationary props pinned during camera moves and enforcing strict `Cause → Contact → Effect`.
14. **[Action, Stunt & Dance Choreography](core/04-camera-and-motion/action-and-stunt-choreography.md)** (`complex-motion-choreography`) — Anticipation → Execution → Follow-Through, explicit ground contact (zero moonwalking), and cloth/hair trails.
15. **[Video Editing & Subject Swap](core/04-camera-and-motion/video-editing-and-subject-swap.md)** (`video-edit-and-swap`) — Clean 4-part subject replacement and plate-to-video motion transfer preserving untouched lighting and set geometry.

### 5. Voice, Dialogue & Score (`core/05-voice-and-music/`)
16. **[30-Voice Narrator & Cast Casting](core/05-voice-and-music/voice-casting-30-voices.md)** (`narrator-voice-casting`) — Story-matched casting across all 30 official Gemini 3.8 Flash TTS studio voices with clean `SpeechMetadata` direction.
17. **[Character Dialogue & Off-Screen Narration](core/05-voice-and-music/character-voices-and-narration.md)** (`voice-dialogue-and-narration`) — Plain-English acoustic voice locks and clean turn-taking on Bus 1, cleanly separated from off-screen narrator Bus 2.
18. **[Continuous Film Score & 3-Bus Mix](core/05-voice-and-music/continuous-film-score-and-mix.md)** (`lyria-music-scoring`) — One continuous Lyria 3 Pro film score mixed in Step 5 stereo 3-bus mastering across `dialogue`, `narration`, `music_action`, and `ambient_only` modes.
19. **[Music Beat Sync & Lip-Sync Timing](core/05-voice-and-music/music-beat-and-lipsync-timing.md)** (`music-lipsync-timing`) — Bar-aligned visual cut cadence and 0.0s vocal lip-sync alignment.

### 6. Continuity, Safety & IP (`core/06-quality-and-safety/`)
20. **[6-Axis Visual QA & End-Frame Continuity](core/06-quality-and-safety/visual-qa-and-continuity.md)** (`video-qa-continuity`) — Step 3 Vision QA, Step 4 frame-sampled Clip QA, observed end-frame truth handoffs, and Step 5 cross-scene audits.
21. **[Rejection-Free Safety Prompt Craft](core/06-quality-and-safety/safety-and-policy-craft.md)** (`rai-safe-prompt-craft`) — Original everyday non-celebrity faces, positive cinematic phrasing, and zero pink-elephant filter triggers.
22. **[Trademark-to-Original Character Adaptation](core/06-quality-and-safety/original-ip-adaptation.md)** (`trademark-original-adaptation`) — Replaces trademarked franchise heroes/mascots with inspired, 100% original designs, palettes, and emblems.

---

## Genre Playbooks (`skills/playbooks/` — 11 Selectable in 4 Format Groups)

Selectable in Step 1 (`Create Project` → Playbook selector) via [seed_rules.py](../app/seed_rules.py):

### 1. Cinema & Drama (`playbooks/01-cinema-and-drama/`)
1. **[Science Fiction Cinema](playbooks/01-cinema-and-drama/science-fiction-cinema.md)** (`science_fiction`) — Tactile futuristic engineering, monumental orbital/planetary scale, practical console light, and atmospheric sci-fi pacing.
2. **[Serialized Microdrama & Thrillers](playbooks/01-cinema-and-drama/serialized-microdrama.md)** (`microdrama_series`) — 3-second hooks, suppressed micro-expression acting, tight eye-lines, and sharp cliffhangers.

### 2. Animation & Illustrated Films (`playbooks/02-animation-and-illustration/`)
3. **[Handmade Felt & Paper Storybook](playbooks/02-animation-and-illustration/handmade-craft-storybook.md)** (`craft_storybook`) — Edge-to-edge full-frame stitched felt & cut-paper worlds with continuous 1.5s craft motion.
4. **[Hand-Painted Moving Oil Film](playbooks/02-animation-and-illustration/painted-oil-film.md)** (`painted_oil_film`) — Thick gestural oil-and-gouache brushwork with living mist/light and quiet restraint.
5. **[Anime Character Action Saga](playbooks/02-animation-and-illustration/anime-action-saga.md)** (`anime_character_action`) — Cel-shaded silhouettes, 5-trait character DNA locks, weighted sakuga physics, and bridge-frame chaining.
6. **[Comic & Graphic-Novel Motion](playbooks/02-animation-and-illustration/comic-graphic-novel.md)** (`comic_panel_storyboard`) — Locked ink line weight, halftone shading, rolling artist continuity, and bold comic angles.

### 3. Explainers & Documentaries (`playbooks/03-explainers-and-docs/`)
7. **[Stop-Motion Claymation Explainer](playbooks/03-explainers-and-docs/claymation-explainer.md)** (`claymation_explainer`) — Misconception-first teaching arc, everyday-object analogies, and hand-sculpted clay transformations.
8. **[Vox Paper-Collage Documentary](playbooks/03-explainers-and-docs/vox-paper-collage-doc.md)** (`vox_collage_doc`) — Aged newsprint, torn halftone cut-outs, hand-drawn ink arrows, and snappy 12fps self-assembling frames.
9. **[Faceless 2D & Infographic Explainer](playbooks/03-explainers-and-docs/faceless-2d-card-explainer.md)** (`faceless_2d_explainer`) — Fact-checked 10s modular blocks, clean flat vector/ink craft with one accent color, and persistent anchor visuals.

### 4. Brand & Product Promos (`playbooks/04-brand-and-product/`)
10. **[Beat-Synced Product & Brand Ad](playbooks/04-brand-and-product/beat-synced-brand-ad.md)** (`beat_synced_brand_ad`) — Sensory macro hooks, rhythmic shot contrasts, and locked hero product proportions.
11. **[App, UI & Kinetic Product Promo](playbooks/04-brand-and-product/app-and-ui-promo.md)** (`app_promo_remix`) — Razor-sharp flat-screen UI legibility, beat-grid drops, and before-to-after state proof.
