# StoryCraft Skills Library

All active StoryCraft skills live in a single uniform Markdown format with YAML frontmatter (`name`, `stage`, `models`, `description`, `source`), organized into **6 filmmaking departments** (Core Craft Skills) and **4 genre format groups** (Genre Playbooks).

Loaded at runtime by [skill_registry.py](../app/services/skill_registry.py) and browsable inside the Studio UI via **Craft Skills** in the sidebar.

---

## Core Craft Skills (`skills/core/` — 23 Skills in 6 Departments)

### 1. Story & Scriptwriting (`core/01-story-and-script/`)
*Writing and formatting scripts, breaking stories into visual shots, and shaping natural spoken lines.*

1. **[Film Script Writing & Formatting](core/01-story-and-script/film-script-format.md)** (`Pre-Prod, Step 1`) — Structures new or uploaded scripts with clean metadata, single-view rosters, and 1-to-1 scene pacing.
2. **[Storyboard & Shot Progression](core/01-story-and-script/storyboard-shot-planning.md)** (`Step 1`) — Plans visual hooks, wardrobe and time-of-day states, and smooth Wide → Medium → Close-Up shot progression.
3. **[Natural Dialogue, Pauses & Emotion](core/01-story-and-script/spoken-dialogue-and-pauses.md)** (`Step 1, Step 2, Step 4`) — Writes spoken-for-the-ear dialogue and narration with natural breath units, emotional subtext, and timed pauses.

### 2. Visual Style & Assets (`core/02-visual-style-and-assets/`)
*Matching the look to the story, extracting style from reference uploads, and designing Cast, Props & Sets.*

4. **[Story-Matched Look & Motion Style](core/02-visual-style-and-assets/story-matched-style-direction.md)** (`Step 1, Step 2`) — Matches the visual medium, lighting, color palette, and motion cadence to the story's era and genre.
5. **[Style Extraction from Reference Uploads](core/02-visual-style-and-assets/reference-style-extraction.md)** (`Step 2`) — Extracts brushwork, lighting, and color palette from uploaded Visual reference photos or videos without copying subjects.
6. **[Cast, Prop & Set Reference Design](core/02-visual-style-and-assets/single-view-asset-design.md)** (`Step 3`) — Creates clean single-angle Cast portraits, Full Body views, isolated dark-studio Props, and full-frame Sets.

### 3. Acting & Character Continuity (`core/03-acting-and-blocking/`)
*Natural facial acting, character physical habits, multi-character blocking, and start-frame identity locks.*

7. **[Subtle Facial Acting & Reactions](core/03-acting-and-blocking/micro-expression-acting.md)** (`Step 1, Step 4`) — Directs realistic micro-expressions (suppression, subtle reaction, recovery) instead of exaggerated expressions.
8. **[Character Posture, Walk & Habits](core/03-acting-and-blocking/character-posture-and-habits.md)** (`Step 1, Step 3, Step 4`) — Keeps each character's unique posture, gait rhythm, and signature hand or eye habits consistent across clips.
9. **[Multi-Character Blocking & Screen Sides](core/03-acting-and-blocking/two-character-blocking.md)** (`Step 1, Step 4`) — Locks screen-left/right placement and distinct wardrobe markers so co-stars sharing a scene never swap or merge.
10. **[Start-Frame Cast Lock (No Clones)](core/03-acting-and-blocking/start-frame-and-cast-binding.md)** (`Step 1, Step 4`) — Pairs a Starting Frame with 1 portrait per already-visible actor so faces stay consistent without duplicating cast.

### 4. Camera, Directing & Physics (`core/04-camera-and-motion/`)
*Structured video directing, camera motion, multi-angle coverage, grounded physics, stunts, and clean swaps.*

11. **[Structured 4-Part Video Directing](core/04-camera-and-motion/four-part-video-directing.md)** (`Step 1, Step 4`) — Compiles every clip into References, Sequence, Shot Action, and Sound with one clear visual goal per shot.
12. **[Camera Motion & Lens Direction](core/04-camera-and-motion/camera-movement-and-safety.md)** (`Step 1, Step 2, Step 4`) — Uses reliable lens framing, smooth camera paths, and clear stopping cues to avoid jitter or disorienting spins.
13. **[Multi-Camera Coverage & Eyelines](core/04-camera-and-motion/virtual-multicam-coverage.md)** (`Step 1, Step 4`) — Cuts smoothly across Master, Over-the-Shoulder, and Close-Up angles while preserving unbroken 180° eyelines.
14. **[Grounded Physics & Anchored Props](core/04-camera-and-motion/grounded-physics-world-lock.md)** (`Step 1, Step 4`) — Keeps furniture and props anchored in place during camera moves and enforces realistic cause-and-effect motion.
15. **[Action, Stunt & Dance Choreography](core/04-camera-and-motion/action-and-stunt-choreography.md)** (`Step 1, Step 2, Step 4`) — Choreographs dynamic movement with anticipation, planted foot contact, and natural cloth or hair follow-through.
16. **[Video Editing & Subject Replacement](core/04-camera-and-motion/video-editing-and-subject-swap.md)** (`Step 2, Step 4`) — Swaps a subject or transfers motion from a source video while keeping untouched lighting and background geometry.

### 5. Voice, Dialogue & Music (`core/05-voice-and-music/`)
*Studio narrator casting, clean dialogue vs. narration separation, continuous film scoring, and beat sync.*

17. **[Studio Narrator & Voice Casting](core/05-voice-and-music/voice-casting-30-voices.md)** (`Step 1, Step 2, Step 3`) — Casts story-matched voices across 30 studio narrator profiles with clean vocal pacing and tone direction.
18. **[On-Screen Dialogue vs. Narration](core/05-voice-and-music/character-voices-and-narration.md)** (`Step 1, Step 3, Step 4`) — Locks each actor's acoustic voice profile and keeps on-screen dialogue cleanly separated from off-screen narration.
19. **[Continuous Film Score & Stereo Mix](core/05-voice-and-music/continuous-film-score-and-mix.md)** (`Step 1, Step 2, Step 4, Step 5`) — Composes one continuous film score and balances dialogue, narration, SFX, and music cleanly in Final Film.
20. **[Music Beat Sync & Lip-Sync Timing](core/05-voice-and-music/music-beat-and-lipsync-timing.md)** (`Step 1, Step 4, Step 5`) — Aligns visual cuts to musical bars and keeps singing or rhythmic performance locked to the beat.

### 6. Quality, Continuity & Safety (`core/06-quality-and-safety/`)
*Automated visual QA, cross-scene continuity handoffs, safety-compliant prompting, and original IP adaptation.*

21. **[Visual Quality Audit & Scene Continuity](core/06-quality-and-safety/visual-qa-and-continuity.md)** (`Step 3, Step 4, Step 5`) — Audits Cast/Set images and rendered clips across 6 quality axes and carries end-frame continuity to the next shot.
22. **[Safety & Policy-Safe Prompting](core/06-quality-and-safety/safety-and-policy-craft.md)** (`Step 1, Step 2, Step 3, Step 4`) — Uses original everyday faces and positive cinematic phrasing to prevent false safety blocks and API rejections.
23. **[Original Character Adaptation (IP-Safe)](core/06-quality-and-safety/original-ip-adaptation.md)** (`Step 1, Step 3, Step 4`) — Transforms recognizable trademarked characters into inspired, 100% original character designs, costumes, and emblems.

---

## Genre Playbooks (`skills/playbooks/` — 11 Playbooks in 4 Format Groups)

Selectable in Step 1 (`Create Project` → Playbook selector) via [seed_rules.py](../app/seed_rules.py):

### 1. Cinema & Drama (`playbooks/01-cinema-and-drama/`)
*Live-action and narrative cinema built for tension, scale, and emotional beats.*

1. **[Science Fiction Cinema](playbooks/01-cinema-and-drama/science-fiction-cinema.md)** (`science_fiction`) — Tactile futuristic engineering, monumental orbital or planetary scale reveals, practical console light, and atmospheric sci-fi pacing.
2. **[Serialized Microdrama & Thrillers](playbooks/01-cinema-and-drama/serialized-microdrama.md)** (`microdrama_series`) — High-tension short drama with 3-second hooks, restrained facial acting, tight eye-line cuts, and sharp cliffhangers.

### 2. Animation & Illustrated Films (`playbooks/02-animation-and-illustration/`)
*Handmade felt and paper worlds, moving oil paintings, anime action sagas, and graphic-novel motion.*

3. **[Handmade Felt & Paper Storybook](playbooks/02-animation-and-illustration/handmade-craft-storybook.md)** (`craft_storybook`) — Full-frame stitched felt, cut-paper, or knit storybook worlds with gentle continuous collage motion.
4. **[Hand-Painted Moving Oil Film](playbooks/02-animation-and-illustration/painted-oil-film.md)** (`painted_oil_film`) — Thick gestural oil-and-gouache 2D brushwork with living weather, muted palettes, and poetic restraint.
5. **[Anime Character Action Saga](playbooks/02-animation-and-illustration/anime-action-saga.md)** (`anime_character_action`) — Bold cel-shaded silhouettes, 5-trait character design locks, weighted sakuga action physics, and kinetic scene chains.
6. **[Comic & Graphic-Novel Motion](playbooks/02-animation-and-illustration/comic-graphic-novel.md)** (`comic_panel_storyboard`) — Locked ink line weight, halftone shading, dramatic graphic-novel angles, and crisp space for short SFX.

### 3. Explainers & Documentaries (`playbooks/03-explainers-and-docs/`)
*Clear visual storytelling for science, history, journalism, claymation, and infographic explainers.*

7. **[Stop-Motion Claymation Explainer](playbooks/03-explainers-and-docs/claymation-explainer.md)** (`claymation_explainer`) — Misconception-first teaching arc using everyday-object analogies and hand-sculpted clay transformations.
8. **[Vox Paper-Collage Documentary](playbooks/03-explainers-and-docs/vox-paper-collage-doc.md)** (`vox_collage_doc`) — Aged newsprint, torn halftone cut-outs, hand-drawn ink arrows, and crisp 12fps self-assembling frames.
9. **[2D Illustrated & Infographic Explainer](playbooks/03-explainers-and-docs/faceless-2d-card-explainer.md)** (`faceless_2d_explainer`) — Fact-checked modular visual blocks in clean flat vector or ink-and-paper graphics with a persistent anchor visual.

### 4. Brand & Product Promos (`playbooks/04-brand-and-product/`)
*High-energy commercial spots, sensory brand stories, and crisp app or UI launch promos.*

10. **[Beat-Synced Product & Brand Ad](playbooks/04-brand-and-product/beat-synced-brand-ad.md)** (`beat_synced_brand_ad`) — Sensory macro hooks, rhythmic shot contrasts, locked hero product proportions, and crisp short copy.
11. **[App, UI & Product Launch Promo](playbooks/04-brand-and-product/app-and-ui-promo.md)** (`app_promo_remix`) — Razor-sharp flat-screen UI legibility, beat-synced zoom crops, and before-to-after product transformation proof.
