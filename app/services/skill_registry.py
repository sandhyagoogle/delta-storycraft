"""Runtime loader and frontmatter parser for StoryCraft's standardized Gemini-compatible skills."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.config import BASE_DIR

SKILLS_ROOT_DIR = BASE_DIR / "skills"
CORE_SKILLS_DIR = SKILLS_ROOT_DIR / "core"
PLAYBOOKS_DIR = SKILLS_ROOT_DIR / "playbooks"

# Logical filmmaking department groups for Core Craft Skills (ordered along the production pipeline)
CORE_SKILL_GROUPS: list[dict[str, str]] = [
    {
        "id": "story_and_script",
        "folder": "01-story-and-script",
        "title": "Story & Scriptwriting",
        "description": "Writing and formatting scripts, breaking stories into visual shots, and shaping natural spoken lines.",
    },
    {
        "id": "visual_style_and_assets",
        "folder": "02-visual-style-and-assets",
        "title": "Visual Style & Assets",
        "description": "Matching the look to the story, extracting style from reference uploads, and designing Cast, Props & Sets.",
    },
    {
        "id": "acting_and_blocking",
        "folder": "03-acting-and-blocking",
        "title": "Acting & Character Continuity",
        "description": "Natural facial acting, character physical habits, multi-character blocking, and start-frame identity locks.",
    },
    {
        "id": "camera_and_motion",
        "folder": "04-camera-and-motion",
        "title": "Camera, Directing & Physics",
        "description": "Structured video directing, camera motion, multi-angle coverage, grounded physics, stunts, and clean swaps.",
    },
    {
        "id": "voice_and_music",
        "folder": "05-voice-and-music",
        "title": "Voice, Dialogue & Music",
        "description": "Studio narrator casting, clean dialogue vs. narration separation, continuous film scoring, and beat sync.",
    },
    {
        "id": "quality_and_safety",
        "folder": "06-quality-and-safety",
        "title": "Quality, Continuity & Safety",
        "description": "Automated visual QA, cross-scene continuity handoffs, safety-compliant prompting, and original IP adaptation.",
    },
]

# Logical format groups for Genre Playbooks
PLAYBOOK_GROUPS: list[dict[str, str]] = [
    {
        "id": "cinema_and_drama",
        "folder": "01-cinema-and-drama",
        "title": "Cinema & Drama",
        "description": "Live-action and narrative cinema built for tension, scale, and emotional beats.",
    },
    {
        "id": "animation_and_illustration",
        "folder": "02-animation-and-illustration",
        "title": "Animation & Illustrated Films",
        "description": "Handmade felt and paper worlds, moving oil paintings, anime action sagas, and graphic-novel motion.",
    },
    {
        "id": "explainers_and_docs",
        "folder": "03-explainers-and-docs",
        "title": "Explainers & Documentaries",
        "description": "Clear visual storytelling for science, history, journalism, claymation, and infographic explainers.",
    },
    {
        "id": "brand_and_product",
        "folder": "04-brand-and-product",
        "title": "Brand & Product Promos",
        "description": "High-energy commercial spots, sensory brand stories, and crisp app or UI launch promos.",
    },
]

# Explicit allow-list of runtime core skill files (ordered logically by department; internal IDs preserved for compatibility)
CORE_SKILLS: dict[str, dict[str, Any]] = {
    # --- 1. Story & Scriptwriting ---
    "script-authoring": {
        "file": "01-story-and-script/film-script-format.md",
        "group_id": "story_and_script",
        "group": "Story & Scriptwriting",
        "title": "Film Script Writing & Formatting",
        "summary": "Structures new or uploaded scripts with clean metadata, single-view rosters, and 1-to-1 scene pacing.",
        "stages": ["Pre-Prod", "Step 1"],
        "stage": "Pre-Production & Step 1 — Script Authoring, Reformatting & Upload Preparation",
        "source": "StoryCraft 5-Stage Architecture + Live Script Parser & Spoken Dialogue Craft Standards",
    },
    "storyboard-and-shot-planning": {
        "file": "01-story-and-script/storyboard-shot-planning.md",
        "group_id": "story_and_script",
        "group": "Story & Scriptwriting",
        "title": "Storyboard & Shot Progression",
        "summary": "Plans visual hooks, wardrobe and time-of-day states, and smooth Wide → Medium → Close-Up shot progression.",
        "stages": ["Step 1"],
        "stage": "Step 1 — Blueprint Shot Planning & Continuity Sheet Design",
        "source": "storyboard-prompt-builder + cinema-studio-2/4 + madmae-starting-pack + story-prompt-generator",
    },
    "spoken-dialogue-performance": {
        "file": "01-story-and-script/spoken-dialogue-and-pauses.md",
        "group_id": "story_and_script",
        "group": "Story & Scriptwriting",
        "title": "Natural Dialogue, Pauses & Emotion",
        "summary": "Writes spoken-for-the-ear dialogue and narration with natural breath units, emotional subtext, and timed pauses.",
        "stages": ["Step 1", "Step 2", "Step 4"],
        "stage": "Step 1, Step 2 & Step 4 — Spoken Dialogue, Breath Units, Pauses & Vocal Micro-Expressions",
        "source": "Screenwriting & Audio Drama Craft (Mamet, McKee, Documentary Breath Units) + Live Vertex AI Gemini 3.8 TTS Verification",
    },
    # --- 2. Visual Style & Assets ---
    "story-style-inspiration": {
        "file": "02-visual-style-and-assets/story-matched-style-direction.md",
        "group_id": "visual_style_and_assets",
        "group": "Visual Style & Assets",
        "title": "Story-Matched Look & Motion Style",
        "summary": "Matches the visual medium, lighting, color palette, and motion cadence to the story's era and genre.",
        "stages": ["Step 1", "Step 2"],
        "stage": "Step 1 & Step 2 — Story-Matched Visual & Temporal Style Direction",
        "source": "StoryCraft Director Craft — Story-to-Style Visual & Temporal Mapping",
    },
    "reference-analyzer": {
        "file": "02-visual-style-and-assets/reference-style-extraction.md",
        "group_id": "visual_style_and_assets",
        "group": "Visual Style & Assets",
        "title": "Style Extraction from Reference Uploads",
        "summary": "Extracts brushwork, lighting, palette, and camera rhythm from uploaded photos or videos without copying subjects.",
        "stages": ["Step 2"],
        "stage": "Step 2 — Visual & Temporal Reference Uploads",
        "source": "image-to-json-gem.docx + video-analyzer-gemini.docx",
    },
    "nano-banana-assets": {
        "file": "02-visual-style-and-assets/single-view-asset-design.md",
        "group_id": "visual_style_and_assets",
        "group": "Visual Style & Assets",
        "title": "Cast, Prop & Set Reference Design",
        "summary": "Creates clean single-angle Cast portraits, Full Body views, isolated dark-studio Props, and full-frame Sets.",
        "stages": ["Step 3"],
        "stage": "Step 3 — Cast, Props & Sets Image Generation",
        "source": "nano-banana-pro.md + omni-storybook-director + madame-storyboard-fashion.md",
    },
    # --- 3. Acting & Character Continuity ---
    "ai-actor-performance": {
        "file": "03-acting-and-blocking/micro-expression-acting.md",
        "group_id": "acting_and_blocking",
        "group": "Acting & Character Continuity",
        "title": "Subtle Facial Acting & Reactions",
        "summary": "Directs realistic micro-expressions (suppression, subtle reaction, recovery) instead of exaggerated expressions.",
        "stages": ["Step 1", "Step 4"],
        "stage": "Step 1 & Step 4 — Character Acting & Emotional Beats",
        "source": "ai-actor-emotion.md + can-ai-act-the-prompt-pack",
    },
    "character-acting-physicality": {
        "file": "03-acting-and-blocking/character-posture-and-habits.md",
        "group_id": "acting_and_blocking",
        "group": "Acting & Character Continuity",
        "title": "Character Posture, Walk & Habits",
        "summary": "Keeps each character's unique posture, gait rhythm, and signature hand or eye habits consistent across clips.",
        "stages": ["Step 1", "Step 3", "Step 4"],
        "stage": "Step 1, Step 3 & Step 4 — Character Acting, Physical Mannerisms & Movement Shaping",
        "source": "StoryCraft Director Craft — Character Acting & Physicality Direction",
    },
    "two-character-blocking": {
        "file": "03-acting-and-blocking/two-character-blocking.md",
        "group_id": "acting_and_blocking",
        "group": "Acting & Character Continuity",
        "title": "Multi-Character Blocking & Screen Sides",
        "summary": "Locks screen-left/right placement and distinct wardrobe markers so co-stars sharing a scene never swap or merge.",
        "stages": ["Step 1", "Step 4"],
        "stage": "Step 1 & Step 4 — Multi-Character Blocking & Spatial Clarity",
        "source": "two-character-storyboard-seedance.docx + gem-trio-cinematic-look.docx",
    },
    "start-frame-cast-binding": {
        "file": "03-acting-and-blocking/start-frame-and-cast-binding.md",
        "group_id": "acting_and_blocking",
        "group": "Acting & Character Continuity",
        "title": "Start-Frame Cast Lock (No Clones)",
        "summary": "Pairs a Starting Frame with 1 portrait per already-visible actor so faces stay consistent without duplicating cast.",
        "stages": ["Step 1", "Step 4"],
        "stage": "Step 1 & Step 4 — Start-Frame Animation, Multi-Cast Identity Preservation & Anti-Duplication",
        "source": "StoryCraft Production R2V Failure Logs (Gemini Omni 1.2 Flash Start-Frame + Cast Reference Conditioning)",
    },
    # --- 4. Camera, Directing & Physics ---
    "omni-cinematic-direction": {
        "file": "04-camera-and-motion/four-part-video-directing.md",
        "group_id": "camera_and_motion",
        "group": "Camera, Directing & Physics",
        "title": "Structured 4-Part Video Directing",
        "summary": "Compiles every clip into References, Sequence, Shot Action, and Sound with one clear visual goal per shot.",
        "stages": ["Step 1", "Step 4"],
        "stage": "Step 1 & Step 4 — Scene Planning & Video Prompt Compilation",
        "source": "gemini-omni-cinematic-guide.md + Omni failure logs",
    },
    "camera-direction": {
        "file": "04-camera-and-motion/camera-movement-and-safety.md",
        "group_id": "camera_and_motion",
        "group": "Camera, Directing & Physics",
        "title": "Camera Motion & Lens Direction",
        "summary": "Uses reliable lens framing, smooth camera paths, and clear stopping cues to avoid jitter or disorienting spins.",
        "stages": ["Step 1", "Step 2", "Step 4"],
        "stage": "Step 1, Step 2 & Step 4 — Shot Planning & Camera Motion",
        "source": "camera-direction + path-control-camera.md",
    },
    "virtual-multicam-directing": {
        "file": "04-camera-and-motion/virtual-multicam-coverage.md",
        "group_id": "camera_and_motion",
        "group": "Camera, Directing & Physics",
        "title": "Multi-Camera Coverage & Eyelines",
        "summary": "Cuts smoothly across Master, Over-the-Shoulder, and Close-Up angles while preserving unbroken 180° eyelines.",
        "stages": ["Step 1", "Step 4"],
        "stage": "Step 1 & Step 4 — Virtual Multi-Camera Coverage & Matching Cuts",
        "source": "universal-multicam-skill.zip",
    },
    "causal-physics-world-lock": {
        "file": "04-camera-and-motion/grounded-physics-world-lock.md",
        "group_id": "camera_and_motion",
        "group": "Camera, Directing & Physics",
        "title": "Grounded Physics & Anchored Props",
        "summary": "Keeps furniture and props anchored in place during camera moves and enforces realistic cause-and-effect motion.",
        "stages": ["Step 1", "Step 4"],
        "stage": "Step 1 & Step 4 — Causal Physics & Stationary Prop World-Lock",
        "source": "StoryCraft Omni 1.2 Flash production failure logs + physics-and-motion craft",
    },
    "complex-motion-choreography": {
        "file": "04-camera-and-motion/action-and-stunt-choreography.md",
        "group_id": "camera_and_motion",
        "group": "Camera, Directing & Physics",
        "title": "Action, Stunt & Dance Choreography",
        "summary": "Choreographs dynamic movement with anticipation, planted foot contact, and natural cloth or hair follow-through.",
        "stages": ["Step 1", "Step 2", "Step 4"],
        "stage": "Step 1, Step 2 & Step 4 — Dynamic Physical & Kinetic Choreography",
        "source": "seedance-complex-motion-control.docx + path-control-camera.md + physics-and-motion",
    },
    "video-edit-and-swap": {
        "file": "04-camera-and-motion/video-editing-and-subject-swap.md",
        "group_id": "camera_and_motion",
        "group": "Camera, Directing & Physics",
        "title": "Video Editing & Subject Replacement",
        "summary": "Swaps a subject or transfers motion from a source video while keeping untouched lighting and background geometry.",
        "stages": ["Step 2", "Step 4"],
        "stage": "Step 2 & Step 4 — Generative Video Editing & Motion Transfer",
        "source": "genjutsu-video-prompts + viral-genjutsu + madmae-plate-to-video",
    },
    # --- 5. Voice, Dialogue & Music ---
    "narrator-voice-casting": {
        "file": "05-voice-and-music/voice-casting-30-voices.md",
        "group_id": "voice_and_music",
        "group": "Voice, Dialogue & Music",
        "title": "Studio Narrator & Voice Casting",
        "summary": "Casts story-matched voices across 30 studio narrator profiles with clean vocal pacing and tone direction.",
        "stages": ["Step 1", "Step 2", "Step 3"],
        "stage": "Step 1, Step 2 & Step 3 — Story-Matched Narrator & Character Voice Casting",
        "source": "StoryCraft Director Craft — Full 30-Voice Gemini 3.8 Flash TTS Casting Guide",
    },
    "voice-dialogue-and-narration": {
        "file": "05-voice-and-music/character-voices-and-narration.md",
        "group_id": "voice_and_music",
        "group": "Voice, Dialogue & Music",
        "title": "On-Screen Dialogue vs. Narration",
        "summary": "Locks each actor's acoustic voice profile and keeps on-screen dialogue cleanly separated from off-screen narration.",
        "stages": ["Step 1", "Step 3", "Step 4"],
        "stage": "Step 1, Step 3 & Step 4 — Character Dialogue Voice Profiles & Off-Screen Narrator Overlay",
        "source": "StoryCraft Director Craft — Vertex AI Omni Native Dialogue & Off-Screen Narration Direction",
    },
    "lyria-music-scoring": {
        "file": "05-voice-and-music/continuous-film-score-and-mix.md",
        "group_id": "voice_and_music",
        "group": "Voice, Dialogue & Music",
        "title": "Continuous Film Score & Stereo Mix",
        "summary": "Composes one continuous film score and balances dialogue, narration, SFX, and music cleanly in Final Film.",
        "stages": ["Step 1", "Step 2", "Step 4", "Step 5"],
        "stage": "Step 1, Step 2, Step 4 & Step 5 — Lyria 3 Music Scoring & Action/Dialogue Pacing",
        "source": "StoryCraft 3-Bus Multi-Stem Audio Architecture + Vertex AI Lyria 3 Standards",
    },
    "music-lipsync-timing": {
        "file": "05-voice-and-music/music-beat-and-lipsync-timing.md",
        "group_id": "voice_and_music",
        "group": "Voice, Dialogue & Music",
        "title": "Music Beat Sync & Lip-Sync Timing",
        "summary": "Aligns visual cuts to musical bars and keeps singing or rhythmic performance locked to the beat.",
        "stages": ["Step 1", "Step 4", "Step 5"],
        "stage": "Step 1, Step 4 & Step 5 — Rhythm, Tempo & Performance Timing",
        "source": "seedance-lipsync-music-section-instructions.md + katana-madame-ai-improved.zip",
    },
    # --- 6. Quality, Continuity & Safety ---
    "video-qa-continuity": {
        "file": "06-quality-and-safety/visual-qa-and-continuity.md",
        "group_id": "quality_and_safety",
        "group": "Quality, Continuity & Safety",
        "title": "Visual Quality Audit & Scene Continuity",
        "summary": "Audits Cast/Set images and rendered clips across 6 quality axes and carries end-frame continuity to the next shot.",
        "stages": ["Step 3", "Step 4", "Step 5"],
        "stage": "Step 3, Step 4 & Step 5 — Axis QA & Cross-Scene Continuity",
        "source": "painted-story-films qa-loop + microdrama continuity",
    },
    "rai-safe-prompt-craft": {
        "file": "06-quality-and-safety/safety-and-policy-craft.md",
        "group_id": "quality_and_safety",
        "group": "Quality, Continuity & Safety",
        "title": "Safety & Policy-Safe Prompting",
        "summary": "Uses original everyday faces and positive cinematic phrasing to prevent false safety blocks and API rejections.",
        "stages": ["Step 1", "Step 2", "Step 3", "Step 4"],
        "stage": "Step 1, Step 2, Step 3 & Step 4 — Prominent-Individual, Safety & API Error Prevention",
        "source": "StoryCraft Production RAI Failure Logs (Vertex AI gemini-omni-1.2-flash & gemini-3-pro-image)",
    },
    "trademark-original-adaptation": {
        "file": "06-quality-and-safety/original-ip-adaptation.md",
        "group_id": "quality_and_safety",
        "group": "Quality, Continuity & Safety",
        "title": "Original Character Adaptation (IP-Safe)",
        "summary": "Transforms recognizable trademarked characters into inspired, 100% original character designs, costumes, and emblems.",
        "stages": ["Step 1", "Step 3", "Step 4"],
        "stage": "Step 1, Step 3 & Step 4 — Automatic Replacement of Trademarked Characters with Original Designs",
        "source": "StoryCraft Production IP/RAI Failure Logs (Vertex AI IMAGE_PROHIBITED_CONTENT third-party content provider blocks)",
    },
}

PLAYBOOK_SKILLS: dict[str, dict[str, Any]] = {
    # --- 1. Cinema & Drama ---
    "science_fiction": {
        "file": "01-cinema-and-drama/science-fiction-cinema.md",
        "group_id": "cinema_and_drama",
        "group": "Cinema & Drama",
        "title": "Science Fiction Cinema",
        "summary": "Tactile futuristic engineering, monumental orbital or planetary scale reveals, practical console light, and atmospheric sci-fi pacing.",
        "stages": ["Step 1", "Step 4"],
        "source": "StoryCraft Science Fiction Cinema Standards",
    },
    "microdrama_series": {
        "file": "01-cinema-and-drama/serialized-microdrama.md",
        "group_id": "cinema_and_drama",
        "group": "Cinema & Drama",
        "title": "Serialized Microdrama & Thrillers",
        "summary": "High-tension short drama with 3-second hooks, restrained facial acting, tight eye-line cuts, and sharp cliffhangers.",
        "stages": ["Step 1", "Step 4"],
        "source": "microdrama-series + ai-actor + saga-director",
    },
    # --- 2. Animation & Illustrated Films ---
    "craft_storybook": {
        "file": "02-animation-and-illustration/handmade-craft-storybook.md",
        "group_id": "animation_and_illustration",
        "group": "Animation & Illustrated Films",
        "title": "Handmade Felt & Paper Storybook",
        "summary": "Full-frame stitched felt, cut-paper, or knit storybook worlds with gentle continuous collage motion.",
        "stages": ["Step 1", "Step 4"],
        "source": "omni-storybook-director",
    },
    "painted_oil_film": {
        "file": "02-animation-and-illustration/painted-oil-film.md",
        "group_id": "animation_and_illustration",
        "group": "Animation & Illustrated Films",
        "title": "Hand-Painted Moving Oil Film",
        "summary": "Thick gestural oil-and-gouache 2D brushwork with living weather, muted palettes, and poetic restraint.",
        "stages": ["Step 1", "Step 4"],
        "source": "painted-story-films-v2",
    },
    "anime_character_action": {
        "file": "02-animation-and-illustration/anime-action-saga.md",
        "group_id": "animation_and_illustration",
        "group": "Animation & Illustrated Films",
        "title": "Anime Character Action Saga",
        "summary": "Bold cel-shaded silhouettes, 5-trait character design locks, weighted sakuga action physics, and kinetic scene chains.",
        "stages": ["Step 1", "Step 4"],
        "source": "vidu-anime-actor + seedance-saga-director + complex-motion",
    },
    "comic_panel_storyboard": {
        "file": "02-animation-and-illustration/comic-graphic-novel.md",
        "group_id": "animation_and_illustration",
        "group": "Animation & Illustrated Films",
        "title": "Comic & Graphic-Novel Motion",
        "summary": "Locked ink line weight, halftone shading, dramatic graphic-novel angles, and crisp space for short SFX.",
        "stages": ["Step 1", "Step 4"],
        "source": "ai-comic-director-gem + storyboard-prompt-builder",
    },
    # --- 3. Explainers & Documentaries ---
    "claymation_explainer": {
        "file": "03-explainers-and-docs/claymation-explainer.md",
        "group_id": "explainers_and_docs",
        "group": "Explainers & Documentaries",
        "title": "Stop-Motion Claymation Explainer",
        "summary": "Misconception-first teaching arc using everyday-object analogies and hand-sculpted clay transformations.",
        "stages": ["Step 1", "Step 4"],
        "source": "claymation-explainer-director",
    },
    "vox_collage_doc": {
        "file": "03-explainers-and-docs/vox-paper-collage-doc.md",
        "group_id": "explainers_and_docs",
        "group": "Explainers & Documentaries",
        "title": "Vox Paper-Collage Documentary",
        "summary": "Aged newsprint, torn halftone cut-outs, hand-drawn ink arrows, and crisp 12fps self-assembling frames.",
        "stages": ["Step 1", "Step 4"],
        "source": "vox-documentary-dual-engine (Part A)",
    },
    "faceless_2d_explainer": {
        "file": "03-explainers-and-docs/faceless-2d-card-explainer.md",
        "group_id": "explainers_and_docs",
        "group": "Explainers & Documentaries",
        "title": "2D Illustrated & Infographic Explainer",
        "summary": "Fact-checked modular visual blocks in clean flat vector or ink-and-paper graphics with a persistent anchor visual.",
        "stages": ["Step 1", "Step 4"],
        "source": "minimax-h3-explainer + explainer-card-director-5",
    },
    # --- 4. Brand & Product Promos ---
    "beat_synced_brand_ad": {
        "file": "04-brand-and-product/beat-synced-brand-ad.md",
        "group_id": "brand_and_product",
        "group": "Brand & Product Promos",
        "title": "Beat-Synced Product & Brand Ad",
        "summary": "Sensory macro hooks, rhythmic shot contrasts, locked hero product proportions, and crisp short copy.",
        "stages": ["Step 1", "Step 4"],
        "source": "beat-synced-brand-ad",
    },
    "app_promo_remix": {
        "file": "04-brand-and-product/app-and-ui-promo.md",
        "group_id": "brand_and_product",
        "group": "Brand & Product Promos",
        "title": "App, UI & Product Launch Promo",
        "summary": "Razor-sharp flat-screen UI legibility, beat-synced zoom crops, and before-to-after product transformation proof.",
        "stages": ["Step 1", "Step 4"],
        "source": "katana-madame-ai-improved + madmae-starting-pack (Ads Studio)",
    },
}

# Compact, high-signal compiler lines per playbook (keeps Omni prompts well under ~3,500 chars)
PLAYBOOK_COMPILER_DIRECTIVES: dict[str, str] = {
    "craft_storybook": (
        "Craft storybook motion: full-frame eye-level tactile craft world (no tabletop/box edges), "
        "continuous gentle collage motion every 1.5s, and tactile craft transitions."
    ),
    "claymation_explainer": (
        "Claymation explainer motion: tactile hand-sculpted stop-motion sets with clear headroom, "
        "one bold visual transformation per shot, and crisp punctuation-free labels."
    ),
    "vox_collage_doc": (
        "Vox paper-collage motion: crisp 12fps self-assembling halftone cut-outs with drop shadows, "
        "hand-drawn ink arrows/highlights building onto aged paper, zero motion blur."
    ),
    "painted_oil_film": (
        "Moving oil-painting motion: retain thick painterly gouache/oil brushwork in wide shots and close-ups, "
        "grounded environmental life, never smooth plastic CGI."
    ),
    "microdrama_series": (
        "Microdrama acting discipline: physical micro-expressions (eyes, breath, posture — never generic melodrama), "
        "locked 180-degree geography, and camera waiting on quiet emotional beats."
    ),
    "beat_synced_brand_ad": (
        "Brand showcase motion: crisp rhythmic shot contrasts, locked hero product proportions with zero duplication, "
        "and clean negative space for short verbatim copy."
    ),
    "faceless_2d_explainer": (
        "Faceless 2D explainer motion: clean flat vector or hand-drawn ink-and-paper graphics with one accent color, "
        "persistent anchor/through-line visual, brisk 2-2.5s shot variety, opaque limbs, and crisp <=5-word top-layer labels."
    ),
    "comic_panel_storyboard": (
        "Comic graphic-novel motion: locked ink line weight, halftone shading, and unified artist palette across every frame, "
        "bold dramatic angle changes per beat, and clean negative space for short graphic SFX."
    ),
    "anime_character_action": (
        "Anime action motion: crisp cel-shaded silhouettes with locked character DNA, anticipation-strike-settle sakuga physics "
        "with explicit ground contact and secondary cloth/hair follow-through, and steady tracking during rapid combos."
    ),
    "app_promo_remix": (
        "App & kinetic promo motion: sharp flat-screen UI legibility with clean state-to-state transitions, "
        "beat-synced zoom crops, locked hero product/brand colors, and bold 1-3 word typographic contrast."
    ),
    "science_fiction": (
        "Science fiction cinema motion: tactile lived-in futuristic materials and motivated volumetric console/rim "
        "lighting (never muddy plastic neon), deliberate scale-conveying camera moves, grounded physical weight, "
        "and crisp diegetic sci-fi foley."
    ),
}

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.DOTALL)


def _parse_skill_markdown(raw: str) -> tuple[dict[str, Any], str]:
    """Parse lightweight YAML frontmatter and return (metadata_dict, markdown_body)."""
    match = _FRONTMATTER_RE.match(raw.strip())
    if not match:
        return {}, raw.strip()
    fm_block, body = match.group(1), match.group(2).strip()
    meta: dict[str, Any] = {}
    current_list_key: str | None = None
    for line in fm_block.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key:
            meta.setdefault(current_list_key, []).append(stripped[2:].strip().strip('"').strip("'"))
            continue
        if ":" in stripped:
            key, val = stripped.split(":", 1)
            key = key.strip()
            val = val.strip()
            if not val:
                meta[key] = []
                current_list_key = key
            else:
                meta[key] = val.strip('"').strip("'")
                current_list_key = None
    return meta, body


@lru_cache(maxsize=64)
def _load_parsed_skill(base_dir: Path, filename: str) -> tuple[dict[str, Any], str]:
    resolved_base = base_dir.resolve()
    path = (resolved_base / filename).resolve()
    if not path.is_file() or not path.is_relative_to(resolved_base):
        return {}, ""
    return _parse_skill_markdown(path.read_text(encoding="utf-8"))


def get_core_skill_meta(skill_id: str) -> dict[str, Any]:
    meta = CORE_SKILLS.get(skill_id)
    if not meta:
        return {}
    fm, _ = _load_parsed_skill(CORE_SKILLS_DIR, meta["file"])
    return fm


def get_core_skill_text(skill_id: str) -> str:
    meta = CORE_SKILLS.get(skill_id)
    if not meta:
        return ""
    _, body = _load_parsed_skill(CORE_SKILLS_DIR, meta["file"])
    return body


def get_playbook_skill_meta(template_id: str) -> dict[str, Any]:
    meta = PLAYBOOK_SKILLS.get(template_id)
    if not meta:
        return {}
    fm, _ = _load_parsed_skill(PLAYBOOKS_DIR, meta["file"])
    return fm


def get_playbook_skill_text(template_id: str) -> str:
    meta = PLAYBOOK_SKILLS.get(template_id)
    if not meta:
        return ""
    _, body = _load_parsed_skill(PLAYBOOKS_DIR, meta["file"])
    return body


def get_planner_skill_context(template_id: str) -> str:
    """Return full Gemini-adapted direction rules for Stage 1 blueprint planning & scene patching."""
    blocks = [
        get_core_skill_text("omni-cinematic-direction"),
        get_core_skill_text("ai-actor-performance"),
        get_core_skill_text("camera-direction"),
        get_core_skill_text("nano-banana-assets"),
        get_core_skill_text("storyboard-and-shot-planning"),
        get_core_skill_text("two-character-blocking"),
        get_core_skill_text("start-frame-cast-binding"),
        get_core_skill_text("causal-physics-world-lock"),
        get_core_skill_text("story-style-inspiration"),
        get_core_skill_text("narrator-voice-casting"),
        get_core_skill_text("character-acting-physicality"),
        get_core_skill_text("voice-dialogue-and-narration"),
        get_core_skill_text("spoken-dialogue-performance"),
        get_core_skill_text("rai-safe-prompt-craft"),
        get_core_skill_text("trademark-original-adaptation"),
    ]
    # Attach specialized craft skills selectively by playbook to keep planner prompts focused and crisp
    if template_id in {"anime_character_action"}:
        blocks.append(get_core_skill_text("complex-motion-choreography"))
    if template_id in {"beat_synced_brand_ad", "app_promo_remix"}:
        blocks.append(get_core_skill_text("music-lipsync-timing"))
    if template_id in {"microdrama_series", "comic_panel_storyboard"}:
        blocks.append(get_core_skill_text("virtual-multicam-directing"))
    pb = get_playbook_skill_text(template_id)
    if pb:
        blocks.append(pb)
    return "\n\n".join(b for b in blocks if b)


def _compact_skill_block(raw: str, max_chars: int = 850) -> str:
    """Condense a skill markdown body into its title + crisp bullet rules for low-latency LLM prompts."""
    if not raw or len(raw) <= max_chars:
        return raw.strip()
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    kept: list[str] = []
    total = 0
    for ln in lines:
        if ln.startswith("## When to Use"):
            continue
        if ln.startswith("#") or ln.startswith("-") or ln.startswith("*") or re.match(r"^\d+\.", ln):
            short = ln[:260]
            if total + len(short) + 1 > max_chars:
                break
            kept.append(short)
            total += len(short) + 1
    return "\n".join(kept) if kept else raw[:max_chars].strip()


@lru_cache(maxsize=32)
def get_planner_skill_digest(template_id: str) -> str:
    """Return a compact (~10KB) high-signal digest of all active planner skills + playbook for fast Step 1 planning."""
    skill_ids = [
        "omni-cinematic-direction",
        "ai-actor-performance",
        "camera-direction",
        "nano-banana-assets",
        "storyboard-and-shot-planning",
        "two-character-blocking",
        "start-frame-cast-binding",
        "causal-physics-world-lock",
        "story-style-inspiration",
        "narrator-voice-casting",
        "character-acting-physicality",
        "voice-dialogue-and-narration",
        "spoken-dialogue-performance",
        "rai-safe-prompt-craft",
        "trademark-original-adaptation",
        "lyria-music-scoring",
    ]
    if template_id in {"anime_character_action"}:
        skill_ids.append("complex-motion-choreography")
    if template_id in {"beat_synced_brand_ad", "app_promo_remix"}:
        skill_ids.append("music-lipsync-timing")
    if template_id in {"microdrama_series", "comic_panel_storyboard"}:
        skill_ids.append("virtual-multicam-directing")

    blocks = [_compact_skill_block(get_core_skill_text(sid), max_chars=700) for sid in skill_ids]
    pb = get_playbook_skill_text(template_id)
    if pb:
        blocks.append(_compact_skill_block(pb, max_chars=1400))
    return "\n\n".join(b for b in blocks if b)


def get_asset_kind_directive(kind: str) -> str:
    """Return compact Nano Banana Pro subject-craft directive tailored to character, prop, or location."""
    if kind == "location":
        return (
            "Render ONE single coherent eye-level camera perspective physically INSIDE the enclosed room (for interiors) "
            "or inside the environment (for exteriors) filling the frame edge-to-edge and continuing beyond it — NEVER "
            "render a tabletop diorama, architectural cutaway, exposed exterior staircase/hallway beside an enclosed room, "
            "exterior+interior composite, split-screen, inset box, cardboard box border, or open miniature sides. "
            "Keep the set completely unoccupied with zero people and clear spatial sightlines."
        )
    if kind == "prop":
        return (
            "Render ONE single coherent intact exterior perspective of the isolated hero prop centered on a clean, "
            "seamless dark matte charcoal/black studio backdrop matching the Style Key medium (add subtle soft rim "
            "lighting if the prop itself is dark so silhouette edges stay crisp) — NEVER use a bright white backdrop "
            "or place the prop inside a full room/hallway/archway or draw an exterior+interior cutaway, cross-section "
            "slice, split-screen, dual floating views, or inset panel. Dark backdrops reduce background confusion when "
            "the prop is referenced in Step 4 video generation. Keep it completely empty and unoccupied — zero people, "
            "zero passengers, zero stray hands or invisible wearers; objects rest naturally with gravity."
        )
    if kind == "character":
        return (
            "Render ONE single original non-trademarked fictional character from ONE single coherent perspective "
            "(front or slight 3/4 view) centered on a clean plain neutral studio background with generous headroom above "
            "hair or hat showing distinctive, ordinary everyday non-celebrity facial proportions, hair, original costume "
            "design, clean uninjured PG-13 appearance, and exclusive markers — NEVER resemble any real celebrity, actor, "
            "public figure, or copyrighted franchise character, and never draw a multi-angle turnaround lineup, "
            "split-screen, room/archway/candle background copied from a style key, duplicate figures, or extra people."
        )
    return ""


def get_playbook_compiler_directive(template_id: str) -> str:
    return PLAYBOOK_COMPILER_DIRECTIVES.get(template_id, "")


def get_reference_analyzer_skill_text() -> str:
    return get_core_skill_text("reference-analyzer")


def get_video_qa_skill_text() -> str:
    return get_core_skill_text("video-qa-continuity")


def get_video_edit_skill_text() -> str:
    return get_core_skill_text("video-edit-and-swap")


def get_complex_motion_skill_text() -> str:
    return get_core_skill_text("complex-motion-choreography")


def get_multicam_skill_text() -> str:
    return get_core_skill_text("virtual-multicam-directing")


def get_music_timing_skill_text() -> str:
    return get_core_skill_text("music-lipsync-timing")


def get_causal_physics_skill_text() -> str:
    return get_core_skill_text("causal-physics-world-lock")


def get_character_acting_skill_text() -> str:
    return get_core_skill_text("character-acting-physicality")


def get_voice_dialogue_skill_text() -> str:
    return get_core_skill_text("voice-dialogue-and-narration")


def get_rai_safety_skill_text() -> str:
    return get_core_skill_text("rai-safe-prompt-craft")


def get_trademark_adaptation_skill_text() -> str:
    return get_core_skill_text("trademark-original-adaptation")


def get_lyria_music_skill_text() -> str:
    return get_core_skill_text("lyria-music-scoring")


def get_spoken_dialogue_skill_text() -> str:
    return get_core_skill_text("spoken-dialogue-performance")


def get_script_authoring_skill_text() -> str:
    return get_core_skill_text("script-authoring")


def get_start_frame_cast_binding_skill_text() -> str:
    return get_core_skill_text("start-frame-cast-binding")


STYLE_PROMPT_SKILLS_BY_TARGET: dict[str, list[str]] = {
    "visual": [
        "story-style-inspiration",
        "nano-banana-assets",
        "reference-analyzer",
        "rai-safe-prompt-craft",
    ],
    "temporal": [
        "story-style-inspiration",
        "omni-cinematic-direction",
        "camera-direction",
        "causal-physics-world-lock",
        "rai-safe-prompt-craft",
    ],
    "audio": [
        "narrator-voice-casting",
        "spoken-dialogue-performance",
        "music-lipsync-timing",
    ],
    "music": [
        "lyria-music-scoring",
        "music-lipsync-timing",
        "story-style-inspiration",
    ],
    "all": [
        "story-style-inspiration",
        "nano-banana-assets",
        "omni-cinematic-direction",
        "camera-direction",
        "causal-physics-world-lock",
        "narrator-voice-casting",
        "spoken-dialogue-performance",
        "music-lipsync-timing",
        "lyria-music-scoring",
        "rai-safe-prompt-craft",
    ],
}


def get_style_suggestion_skill_ids(target: str = "all") -> list[str]:
    """Return the ordered list of Core Craft Skill IDs applied when generating a Step 2 style prompt."""
    return list(STYLE_PROMPT_SKILLS_BY_TARGET.get(target, STYLE_PROMPT_SKILLS_BY_TARGET["all"]))


def get_style_suggestion_skill_context(template_id: str = "", target: str = "all") -> str:
    """Return all relevant Core Craft Skills + Story Playbook applied when generating Step 2 style prompts."""
    blocks = [get_core_skill_text(sid) for sid in get_style_suggestion_skill_ids(target)]
    pb = get_playbook_skill_text(template_id)
    if pb:
        blocks.append(pb)
    return "\n\n".join(b for b in blocks if b)


def list_active_skills() -> dict[str, Any]:
    """Return flat and logically grouped metadata for all active StoryCraft skills."""
    core_group_order = {grp["id"]: idx + 1 for idx, grp in enumerate(CORE_SKILL_GROUPS)}
    playbook_group_order = {grp["id"]: idx + 1 for idx, grp in enumerate(PLAYBOOK_GROUPS)}

    core = []
    for sid, meta in CORE_SKILLS.items():
        fm, body = _load_parsed_skill(CORE_SKILLS_DIR, meta["file"])
        core.append(
            {
                "id": sid,
                "group_id": meta["group_id"],
                "group": meta["group"],
                "group_order": core_group_order.get(meta["group_id"], 99),
                "file": f"skills/core/{meta['file']}",
                "title": meta["title"],
                "summary": meta.get("summary") or fm.get("description") or "",
                "stages": list(meta.get("stages") or []),
                "stage": fm.get("stage") or meta["stage"],
                "description": fm.get("description") or meta.get("summary") or "",
                "models": fm.get("models") or [],
                "source": fm.get("source") or meta["source"],
                "loaded": bool(body),
            }
        )
    playbooks = []
    for pid, meta in PLAYBOOK_SKILLS.items():
        fm, body = _load_parsed_skill(PLAYBOOKS_DIR, meta["file"])
        playbooks.append(
            {
                "id": pid,
                "group_id": meta["group_id"],
                "group": meta["group"],
                "group_order": playbook_group_order.get(meta["group_id"], 99),
                "file": f"skills/playbooks/{meta['file']}",
                "title": meta["title"],
                "summary": meta.get("summary") or fm.get("description") or "",
                "stages": list(meta.get("stages") or ["Step 1", "Step 4"]),
                "stage": fm.get("stage") or "Step 1 & Step 4",
                "description": fm.get("description") or meta.get("summary") or "",
                "models": fm.get("models") or [],
                "source": fm.get("source") or meta["source"],
                "loaded": bool(body),
            }
        )
    core_groups = [
        {
            **grp,
            "order": idx + 1,
            "skills": [s for s in core if s["group_id"] == grp["id"]],
        }
        for idx, grp in enumerate(CORE_SKILL_GROUPS)
    ]
    playbook_groups = [
        {
            **grp,
            "order": idx + 1,
            "skills": [p for p in playbooks if p["group_id"] == grp["id"]],
        }
        for idx, grp in enumerate(PLAYBOOK_GROUPS)
    ]
    return {
        "core": core,
        "playbooks": playbooks,
        "core_groups": core_groups,
        "playbook_groups": playbook_groups,
    }
