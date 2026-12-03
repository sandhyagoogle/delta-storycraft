# StoryCraft Skills Library (Gemini-Compatible)

All active StoryCraft skills live in a single uniform Markdown format with YAML frontmatter (`name`, `kind`, `stage`, `models`, `description`, `source`) tailored strictly to StoryCraft's Google Gemini stack (`gemini-4-hydrogen`, `gemini-3-pro-image`, `gemini-omni-1.2-flash`, `gemini-3.8-flash-tts`).

## Core Craft Skills (`skills/core/` — 22 Active)
Loaded at runtime by [skill_registry.py](../app/services/skill_registry.py):
1. `core/omni-cinematic-direction.md` — Scene planning & 4-part (`REFERENCES / SEQUENCE / EACH SHOT / SOUND`) Gemini Omni video compilation.
2. `core/ai-actor-performance.md` — Physical micro-expression acting (*Suppression → Crack → Recovery*, unique proper names, single-area facial shifts).
3. `core/camera-direction.md` — Shot size progression, camera safety rule, 180-degree geography, and camera stopping cues.
4. `core/nano-banana-assets.md` — Nano Banana Pro (`gemini-3-pro-image`) asset craft: two-image Flow characters (Portrait → Portrait-locked Full Body), subject-free Style DNA anti-scene-bleed, isolated neutral-backdrop props, enclosed edge-to-edge sets, and automatic QA self-healing.
5. `core/reference-analyzer.md` — Multimodal extraction of Visual Style DNA and Temporal Motion DNA on Step 2 uploads.
6. `core/video-qa-continuity.md` — Axis-by-axis Vision/Clip QA and cross-scene continuity audits.
7. `core/two-character-blocking.md` — Multi-character spatial blocking, exclusive visual markers, and identity isolation across shots.
8. `core/complex-motion-choreography.md` — High-energy physical choreography (dance, combat, sports, stunts, creature locomotion), ground contact, matched tracking speed, and count locks.
9. `core/storyboard-and-shot-planning.md` — Blueprint beat breakdown, 5-second hook cadence, multi-day wardrobe/time-of-day asset planning, and shot progression.
10. `core/video-edit-and-swap.md` — Generative video editing, subject/wardrobe swap, motion transfer, and static plate-to-video direction.
11. `core/virtual-multicam-directing.md` — Virtual multi-camera coverage (Master, OTS, Close-Up, Insert) with matched eyelines and axis lock.
12. `core/music-lipsync-timing.md` — Musical beat grids, bar-aligned cut cadence, and timing alignment with StoryCraft's locked narrator voiceover.
13. `core/causal-physics-world-lock.md` — Rigid world-lock for stationary props/sets during camera movement and strict `Cause -> Contact -> Effect` motion choreography.
14. `core/story-style-inspiration.md` — Story-matched Visual & Temporal style direction honoring iconic literary/cinematic worlds (e.g., wizarding fantasy, Ghibli, noir, cloud architecture explainers).
15. `core/narrator-voice-casting.md` — Story-matched Gemini 3.8 Flash TTS voice casting across all 30 official studio voices plus story-specific Step 2 audio & Step 3 character voice direction.
16. `core/character-acting-physicality.md` — Per-character physical acting profiles (posture, gait, signature hand/eye mannerisms, emotional reaction tempo) that shape character movement in every Step 4 video prompt.
17. `core/voice-dialogue-and-narration.md` — On-screen character dialogue voice references (`using @<Voice Name>: "..."`) with lip-sync & turn-taking, plus off-screen narrator voiceover overlay rules (never showing the narrator visually on screen).
18. `core/rai-safe-prompt-craft.md` — Responsible AI prompt craft preventing celebrity likenesses, graphic gore, and avoidable safety rejections across Gemini image & video models.
19. `core/trademark-original-adaptation.md` — Automatic adaptation of trademarked franchise characters into inspired original designs when image-provider IP filters trigger.
20. `core/lyria-music-scoring.md` — Google Flow Lyria 3 Pro scoring & 3-bus audio pacing (mixing dialogue, narrator, and pure visual Music + Action beats).
21. `core/spoken-dialogue-performance.md` — Spoken-for-the-ear dialogue & voiceover craft: breath units, subtext, staccato/legato contrast, physical vocal micro-expressions (quiver, breath catch, voice break), and empirically verified Gemini TTS angle-bracket tags (`<short pause>`, `<long pause>`, `<breath>`, `<sigh>`, `<gasp>`, `<chuckle>`, `<whispering>`).
22. `core/script-authoring.md` — StoryCraft-native film script authoring & reformatting: auto-detected metadata headers (`PLAYBOOK`, `LOGLINE`, `AUDIENCE`, `ASPECT RATIO`, `MUSIC SCORE`), single-perspective asset rosters, strict 6s–12s scene pacing (1-to-1 up to 30 scenes), clean `AUDIO MODE` 3-bus separation, and spoken-for-the-ear craft.

## Film Playbooks (`skills/playbooks/` — 11 Selectable)
Selectable in Step 1 (`Create Project` → Playbook selector) via [seed_rules.py](../app/seed_rules.py):
1. `playbooks/craft-storybook.md` (`craft_storybook`) — Felt / paper-cutout / knit handmade storybooks.
2. `playbooks/claymation-explainer.md` (`claymation_explainer`) — Misconception-first claymation & stop-motion explainers.
3. `playbooks/vox-collage-doc.md` (`vox_collage_doc`) — Aged newsprint, halftone cut-outs, 12fps self-assembling Vox explainers.
4. `playbooks/painted-oil-film.md` (`painted_oil_film`) — Moving oil-and-gouache 2D animated story films.
5. `playbooks/microdrama-series.md` (`microdrama_series`) — High-tension serialized microdramas with micro-expression acting & strict continuity.
6. `playbooks/beat-synced-brand-ad.md` (`beat_synced_brand_ad`) — Tactile sensory product & brand ads.
7. `playbooks/faceless-2d-explainer.md` (`faceless_2d_explainer`) — Fact-checked flat 2D vector & infographic card explainers with 10s modular blocks and persistent anchors.
8. `playbooks/comic-panel-storyboard.md` (`comic_panel_storyboard`) — Ink-and-halftone graphic-novel motion sequences with rolling artist continuity.
9. `playbooks/anime-character-action.md` (`anime_character_action`) — Cel-shaded anime action sagas with 5-trait character DNA, mid-action hooks, and bridge-frame chaining.
10. `playbooks/app-promo-remix.md` (`app_promo_remix`) — Beat-synced app/UI showcases and multi-format kinetic product promos.
11. `playbooks/science-fiction.md` (`science_fiction`) — Speculative science fiction cinema with tactile engineering, monumental scale reveals, grounded physics, and atmospheric synth-orchestral pacing.

## Source Provenance Map (`skills_original/` — All 39 Items Verified)
Every filmmaking skill from `skills_original/` has been studied, de-duplicated, and converted to Gemini-native craft rules:

| Original Source (`skills_original/`) | StoryCraft Target Skill(s) |
|---|---|
| `ai-actor-emotion.md`, `can-ai-act-the-prompt-pack-9-models-7-scenes.zip` | `core/ai-actor-performance.md` |
| `gemini-omni-cinematic-guide.md`, `seedance-master-director.zip`, `seedance2-director-fixed-1.zip`, `seedance25-director.zip` | `core/omni-cinematic-direction.md`, `core/camera-direction.md` |
| `path-control-camera.md`, `seedance25-path-director.zip` | `core/camera-direction.md`, `core/complex-motion-choreography.md` |
| `madame-storyboard-fashion.md` | `core/nano-banana-assets.md`, `core/storyboard-and-shot-planning.md` |
| `image-to-json-gem.docx`, `video-analyzer-gemini.docx` | `core/reference-analyzer.md` |
| `two-character-storyboard-seedance.docx`, `gem-trio-cinematic-look.docx` | `core/two-character-blocking.md`, `core/camera-direction.md` |
| `seedance-complex-motion-control.docx` | `core/complex-motion-choreography.md`, `playbooks/anime-character-action.md` |
| `storyboard-prompt-builder-skill.zip`, `cinema-studio-2-shot-planner.docx`, `cinema-studio-4-director-v3.zip`, `cinema-studio-4-director-gem-v3.md`, `story-prompt-generator-gem.docx` | `core/storyboard-and-shot-planning.md` |
| `genjutsu-video-prompts.zip`, `i-gave-this-ai-a-trend-it-made-the-video-viral-genjutsu.docx`, `madmae-plate-to-video.zip` | `core/video-edit-and-swap.md` |
| `universal-multicam-skill.zip` | `core/virtual-multicam-directing.md` |
| `seedance-lipsync-music-section-instructions.md` | `core/music-lipsync-timing.md` |
| `omni-storybook-director.zip` | `playbooks/craft-storybook.md`, `core/nano-banana-assets.md` |
| `claymation-explainer-director.zip` | `playbooks/claymation-explainer.md` |
| `vox-documentary-dual-engine-skill.zip` | `playbooks/vox-collage-doc.md` |
| `painted-story-films-v2-madame-ai.zip` | `playbooks/painted-oil-film.md`, `core/video-qa-continuity.md` |
| `microdrama-series.zip` | `playbooks/microdrama-series.md`, `core/video-qa-continuity.md` |
| `beat-synced-brand-ad.zip` | `playbooks/beat-synced-brand-ad.md` |
| `minimax-h3-explainer-skill.zip`, `explainer-card-director-5.zip` | `playbooks/faceless-2d-explainer.md` |
| `ai-comic-director-gem.docx` | `playbooks/comic-panel-storyboard.md` |
| `vidu-anime-actor.docx`, `seedance-saga-director.zip` | `playbooks/anime-character-action.md`, `playbooks/microdrama-series.md` |
| `katana-madame-ai-improved.zip`, `madmae-starting-pack.zip` | `playbooks/app-promo-remix.md`, `core/complex-motion-choreography.md`, `core/music-lipsync-timing.md`, `core/storyboard-and-shot-planning.md` |
| `madame-mcp-connect.zip`, `madame-ai-academy-multi-agent-orchestrator.zip` | *Non-craft platform infrastructure only (third-party MCP setup & Claude Code subagent wrapper; StoryCraft orchestrates Gemini natively in Python).* |
