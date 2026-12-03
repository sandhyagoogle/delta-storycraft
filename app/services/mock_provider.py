"""Zero-spend Mock Studio Provider so the full 5-stage workflow can be tested & demoed without API credits."""

from __future__ import annotations

import io
import math
import struct
import textwrap
import wave
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.seed_rules import PACING_TEMPLATES

# Warm tactile storybook palette per asset type
PALETTES = {
    "style_key": ((32, 42, 68), (229, 178, 93), (247, 236, 214)),
    "character": ((58, 45, 74), (218, 126, 98), (249, 240, 224)),
    "prop": ((29, 64, 96), (235, 193, 98), (242, 245, 250)),
    "location": ((34, 62, 54), (199, 152, 86), (239, 243, 232)),
}


def mock_intake_questions(premise: str, pacing_template: str) -> list[dict[str, Any]]:
    template = PACING_TEMPLATES.get(pacing_template, PACING_TEMPLATES["historical_mini_doc"])
    return [
        {
            "id": "visual_style",
            "question": "What visual style should anchor the film?",
            "suggestions": [
                "Handcrafted wool felt stop-motion miniature diorama, warm candlelit parchment & royal blue",
                "Warm gouache storybook illustration with visible paper grain and ink outlines",
                "Sculpted matte claymation with cozy studio key lighting and ochre gold tones",
                "Cut-paper layered shadowbox animation with dramatic twilight rim light",
            ],
            "default": "Handcrafted wool felt stop-motion miniature diorama, warm candlelit parchment & royal blue",
        },
        {
            "id": "temporal_style",
            "question": "What motion & pacing (temporal style) fits best?",
            "suggestions": [
                "Slow, smooth 35mm macro dolly push-ins with calm documentary pacing",
                "Tactile 12fps handcrafted stop-motion cadence with gentle camera drift",
                "Energetic handheld tracking shots with brisk rhythmic cuts",
                "Dreamy sweeping crane glides and lingering atmospheric beats",
            ],
            "default": "Slow, smooth 35mm macro dolly push-ins with calm documentary pacing",
        },
        {
            "id": "narrator_tone",
            "question": f"How should the narrator deliver this {template['name'].lower()}?",
            "suggestions": [
                "Warm, unhurried documentary storyteller with quiet wonder",
                "Playful mythic fable narrator with dramatic pauses",
                "Crisp, enthusiastic science explainer",
            ],
            "default": "Warm, unhurried documentary storyteller with quiet wonder",
        },
    ]


def infer_story_style_suggestions(project: dict[str, Any]) -> dict[str, Any]:
    """Derive story-matched Visual, Temporal, Narrator Voice, and Audio suggestions in offline/mock mode."""
    text = " ".join(
        [
            str(project.get("title") or ""),
            str(project.get("premise") or ""),
            str(project.get("source_script") or "")[:3000],
            str(project.get("pacing_template") or ""),
        ]
    ).lower()

    if (
        project.get("pacing_template") == "science_fiction"
        or any(
            k in text
            for k in (
                "sci-fi",
                "science fiction",
                "starship",
                "spaceship",
                "space station",
                "orbital",
                "exoplanet",
                "astronaut",
                "mars colony",
                "android",
                "cyberpunk",
                "interstellar",
                "galaxy",
            )
        )
    ):
        return {
            "visual_style": "Tactile anamorphic science-fiction cinema on 65mm film with weathered titanium engineering, deep space contrast, and practical console glow.",
            "color_palette": "Deep obsidian space black, brushed titanium slate, crisp ice-cyan telemetry, warm tungsten amber, and lunar dust silver",
            "lighting": "Motivated volumetric viewport rim light and warm amber/cyan instrument console glow slicing through subtle cabin haze",
            "camera_language": "Stately sweeping anamorphic scale reveals alternating with restrained steady push-ins onto faces and instrument displays",
            "style_key_prompt": (
                "Tactile anamorphic science-fiction cinema still on 65mm film: weathered brushed titanium bulkhead and panoramic "
                "observation viewport overlooking a luminous planetary horizon, crisp ice-cyan telemetry reflections balanced "
                "against warm tungsten amber console light, subtle volumetric haze, shallow cinematic depth of field, zero text."
            ),
            "temporal_style": (
                "Stately, unhurried anamorphic dolly glides conveying monumental architectural scale, slow parallax drift "
                "across foreground instrumentation, and steady locked-off holds on decisive human reactions in one continuous take."
            ),
            "suggested_narrator_voice": "Alnilam",
            "narrator_tone": "Calm, commanding, grounded mission-log poise with measured gravity and quiet wonder at cosmic scale.",
            "audio_style": "Deep analog synth sub-bass hum, warm soaring legato cello, crisp console switch clicks, and distant airlock hiss",
            "music_score_prompt": (
                "Atmospheric science-fiction film score, 86 BPM, deep warm analog synth pulse, soaring solo cello and airy "
                "orchestral brass swells, subtle metallic crystalline arpeggios; restrained under dialogue and sweeping on orbital action reveals."
            ),
            "music_rationale": "Blends warm analog synths with orchestral strings so sci-fi dialogue stays razor-clear while action reveals feel monumental.",
            "visual_rationale": "Tactile lived-in engineering and motivated volumetric console light give science fiction genuine cinematic weight.",
            "temporal_rationale": "Unhurried scale-conveying camera glides make spacecraft, colonies, and planetary vistas feel awe-inspiring and real.",
            "audio_rationale": "Cast Alnilam for calm, authoritative command presence suited to speculative sci-fi storytelling.",
        }

    if any(k in text for k in ("harry potter", "hogwarts", "diagon alley", "wizard", "wizarding", "wand", "spellbook")):
        return {
            "visual_style": "Candlelit Gothic British wizarding cinema on warm 35mm anamorphic film with enchanted atmospheric depth.",
            "color_palette": "Warm amber candlelight, honey limestone, deep midnight slate blue, mahogany brown, and tarnished brass",
            "lighting": "Flickering floating candlelight key light contrasting against misty twilight blue shadows",
            "camera_language": "Sweeping orchestral crane glides through vaulted halls and wonder-filled eye-level tracking shots",
            "style_key_prompt": (
                "Candlelit Gothic British wizarding cinema on 35mm anamorphic film: warm honey-stone archways, "
                "soaring dark timber beams, flickering floating amber candles against twilight midnight-blue shadows, "
                "rich mahogany, parchment, and brass textures with soft floating dust motes and shallow depth of field."
            ),
            "temporal_style": (
                "Sweeping orchestral crane glides down vaulted stone halls, gentle wonder-filled eye-level tracking shots, "
                "and brief magical slow-motion reveals settling into lingering atmospheric holds."
            ),
            "suggested_narrator_voice": "Orus",
            "narrator_tone": "Warm, hushed classic British-inspired storybook wonder with gentle conspiratorial pauses and rising awe on magical reveals.",
            "audio_style": "Shimmering celesta chimes, warm legato strings, soft crackling hearth fire, and subtle vaulted stone reverb",
            "visual_rationale": "Inspired by classic British wizarding cinema — warm candlelit Gothic stone, mahogany, and twilight magic.",
            "temporal_rationale": "Sweeping crane reveals and unhurried wonder tracking match the grand magical discovery cadence.",
            "audio_rationale": "Cast Orus for grounded, timeless fantasy storytelling poise paired with hushed magical wonder.",
        }

    if any(k in text for k in ("cloud", "workflow", "microservice", "api", "yaml", "json", "kubernetes", "serverless", "pipeline", "software", "saas", "app")):
        return {
            "visual_style": "Crisp modern editorial 2D motion-graphics architecture on a clean dark-slate studio canvas.",
            "color_palette": "Deep obsidian slate, luminous Google blue, emerald status green, amber alert gold, and crisp cloud white",
            "lighting": "Clean flat architectural studio illumination with subtle luminous glow along active data paths",
            "camera_language": "Brisk modular vector animations gliding smoothly into frame along clean flowchart paths",
            "style_key_prompt": (
                "Crisp modern editorial 2D tech-explainer motion graphics on a sleek dark-slate canvas: sharp geometric "
                "vector service nodes, glowing blue and emerald signal connectors, clean flowchart hierarchy, generous "
                "negative space, crisp flat lighting, zero visual clutter."
            ),
            "temporal_style": (
                "Brisk 2-second snap-in modular vector motion, luminous data packets gliding smoothly along clean flowchart paths, "
                "synchronized diagram highlights, and crisp steady camera locks in one unbroken continuous take."
            ),
            "suggested_narrator_voice": "Leda",
            "narrator_tone": "Crisp, confident, articulate modern tech explainer with clear pacing and natural emphasis on key architecture takeaways.",
            "audio_style": "Clean minimalist synth pulse, subtle tactile UI clicks, soft amber alert chime, and gentle electronic shimmer",
            "visual_rationale": "Modern geometric cloud-architecture motion graphics keep complex multi-step API flows crystal clear.",
            "temporal_rationale": "Brisk 2-second snap-ins and traveling signal pulses turn technical orchestration into kinetic visual proof.",
            "audio_rationale": "Cast Leda for crisp, modern, authoritative technical clarity suited to cloud developer explainers.",
        }

    if any(k in text for k in ("noir", "detective", "rainy alley", "murder", "mystery", "thriller", "betrayal", "microdrama")):
        return {
            "visual_style": "Rain-drenched neo-noir cinema on grainy 35mm film with moody sodium-amber and steel-blue contrast.",
            "color_palette": "Midnight ink black, sodium-vapor amber, wet asphalt charcoal, and cool steel blue",
            "lighting": "Hard motivated streetlamp key light slicing across rain-streaked glass with deep chiaroscuro shadows",
            "camera_language": "Restrained slow 85mm telephoto push-ins holding steadily on faces in one unbroken continuous take",
            "style_key_prompt": (
                "Rain-drenched neo-noir 35mm cinema still: wet city cobblestones reflecting warm amber streetlamps "
                "against cool steel-blue shadows, fine organic film grain, moody chiaroscuro lighting, shallow 85mm bokeh."
            ),
            "temporal_style": (
                "Restrained, unhurried slow 85mm telephoto push-ins holding steadily on micro-expressions, locked-off tension holds "
                "with drifting rain on glass, and deliberate silent camera stops in one unbroken continuous take."
            ),
            "suggested_narrator_voice": "Fenrir",
            "narrator_tone": "Low, understated, unhurried dramatic tension with measured pauses and quiet emotional gravity.",
            "audio_style": "Steady rain on glass, distant low cello drone, muffled city hum, and sparse tense room tone",
            "visual_rationale": "High-contrast amber-and-steel chiaroscuro heightens suspense and keeps viewer focus on character eyes.",
            "temporal_rationale": "Slow telephoto push-ins and stillness let restrained tension build without flashy camera distraction.",
            "audio_rationale": "Cast Fenrir for intense, grounded dramatic presence that anchors high-stakes storytelling.",
        }

    if any(k in text for k in ("anime", "sakuga", "samurai", "shonen", "ghibli", "tokyo", "katana", "spirit")):
        return {
            "visual_style": "Hand-painted luminous theatrical anime cinema with rich cel-shaded silhouettes and painterly skies.",
            "color_palette": "Cerulean sky blue, sunset vermilion, lush forest emerald, warm cream clouds, and crisp ink charcoal",
            "lighting": "Radiant golden-hour rim lighting with soft atmospheric bloom and crisp anime shadow shapes",
            "camera_language": "Sweeping side-profile tracking shots paired with quiet poetic wide holds and dramatic low angles",
            "style_key_prompt": (
                "Hand-painted theatrical anime film still: lush painterly watercolor sky and foliage background paired with "
                "crisp cel-shaded foreground craft, warm golden-hour rim light, clean ink linework, rich atmospheric depth."
            ),
            "temporal_style": (
                "Expressive anime motion rhythm: dynamic matched-speed side-profile tracking on action beats alternating "
                "with quiet poetic wide holds where wind moves hair and grass."
            ),
            "suggested_narrator_voice": "Aoede",
            "narrator_tone": "Lyrical, heartfelt, evocative storytelling with gentle wonder and poised dramatic emphasis.",
            "audio_style": "Warm solo piano and strings, soft rushing breeze through leaves, and crisp grounded foley accents",
            "visual_rationale": "Painterly backgrounds with crisp cel-shaded silhouettes honor classic theatrical anime craft.",
            "temporal_rationale": "Alternating kinetic tracking with serene wind-swept holds creates true theatrical anime rhythm.",
            "audio_rationale": "Cast Aoede for lyrical, poetic warmth that elevates animated character journeys.",
        }

    if any(k in text for k in ("coqui", "fairy", "fairytale", "storybook", "explorer", "kids", "boy", "girl", "magic", "forest", "fable")):
        return {
            "visual_style": "Warm tactile hand-painted gouache and layered craft storybook world with golden-hour glow.",
            "color_palette": "Warm parchment cream, sunlit ochre gold, lush emerald green, cobalt blue, and terracotta coral",
            "lighting": "Soft warm golden-hour key light with gentle dappled foliage highlights and cozy depth",
            "camera_language": "Unhurried eye-level storybook camera drift with tender pauses on wonder and discovery",
            "style_key_prompt": (
                "Warm tactile hand-painted gouache storybook illustration with subtle paper grain and delicate brush texture: "
                "golden-hour sunlight filtering through lush foliage, rich cobalt and ochre palette, cozy cinematic depth."
            ),
            "temporal_style": (
                "Unhurried eye-level storybook camera drift with rigid world-lock on miniature sets, gentle breathing pauses "
                "on small discoveries, and smooth continuous settling holds."
            ),
            "suggested_narrator_voice": "Kore",
            "narrator_tone": "Warm, whimsical classic storybook narrator with gentle wonder, clear phrasing, and cozy rhythmic cadence.",
            "audio_style": "Gentle acoustic guitar and celesta lullaby, soft tropical breeze, rustling leaves, and warm footsteps",
            "visual_rationale": "Warm gouache brushwork and sunlit colors create an inviting, timeless children's storybook world.",
            "temporal_rationale": "Gentle eye-level drift matches a child's sense of wonder and keeps every discovery easy to follow.",
            "audio_rationale": "Cast Kore for warm, expressive, welcoming fairytale clarity suited to family storytelling.",
        }

    if project.get("pacing_template") in ("claymation_explainer", "beat_synced_brand_ad", "app_promo_remix"):
        return {
            "visual_style": "Tactile handcrafted studio miniature look with bold accent contrast and crisp focal clarity.",
            "color_palette": "Warm cream studio ground, terracotta orange, teal accent, charcoal ink, and sunlit amber",
            "lighting": "Clean softbox studio key light with crisp micro-texture shadows and generous headroom",
            "camera_language": "Energetic deliberate shot contrast alternating macro texture close-ups with crisp wide reveals",
            "style_key_prompt": (
                "Tactile handcrafted studio visual with subtle physical texture, warm cream backdrop, bold terracotta "
                "and teal accents, clean soft studio lighting, crisp silhouette readability."
            ),
            "temporal_style": (
                "Punchy tactile stop-motion rhythm gliding smoothly from macro detail into crisp wide framing "
                "with rigid world-lock and decisive camera stopping cues in one unbroken take."
            ),
            "suggested_narrator_voice": "Puck",
            "narrator_tone": "Bright, playful, energetic storyteller with witty timing and crisp clarity on every punchline.",
            "audio_style": "Playful tactile pops and clicks, light upbeat marimba pulse, and crisp physical foley",
            "visual_rationale": "Tactile studio textures with bold color contrast make visual analogies pop immediately.",
            "temporal_rationale": "Punchy macro-to-wide rhythmic cuts keep energy high and hold viewer attention.",
            "audio_rationale": "Cast Puck for bright, witty, agile delivery that brings playful explainers and promos to life.",
        }

    return {
        "visual_style": "Handcrafted tactile documentary cinema with warm candlelit parchment, royal blue, and ochre gold.",
        "color_palette": "Warm candlelit parchment, deep royal blue, ochre gold, and mossy sage",
        "lighting": "Warm practical golden key light balanced with cool atmospheric depth and subtle texture",
        "camera_language": "Slow, smooth 35mm macro dolly push-ins with measured documentary cadence",
        "style_key_prompt": (
            "Handcrafted tactile miniature cinema world with rich woven felt and aged paper textures, warm candlelit "
            "parchment and deep royal blue palette, ochre gold accents, soft 35mm shallow depth of field."
        ),
        "temporal_style": (
            "Slow, smooth 35mm macro dolly push-ins with calm measured documentary pacing and unbroken shots."
        ),
        "suggested_narrator_voice": "Charon",
        "narrator_tone": "Warm, resonant, unhurried documentary storyteller with quiet wonder and clear historical gravitas.",
        "audio_style": "Warm chamber strings, subtle workshop ambience, soft parchment rustle, and gentle natural room tone",
        "visual_rationale": "Tactile handcrafted textures and warm archival tones ground historical storytelling with unmistakable charm.",
        "temporal_rationale": "Unhurried 35mm dolly push-ins give historical details room to breathe without visual fatigue.",
        "audio_rationale": "Cast Charon for resonant, measured gravitas ideally suited to mini-documentary storytelling.",
    }


def infer_story_style_variation(
    project: dict[str, Any],
    *,
    target: str = "all",
    current_cfg: dict[str, Any] | None = None,
    feedback: str = "",
    different_angle: bool = False,
) -> dict[str, Any]:
    """Produce initial or regenerated/steered Visual, Temporal, Audio, or Music style prompts in mock mode."""
    base = dict(infer_story_style_suggestions(project))
    if not base.get("music_score_prompt"):
        base["music_score_prompt"] = (
            f"Cinematic instrumental film score, 92 BPM, dynamic storytelling arc built around "
            f"{base.get('audio_style') or 'warm chamber strings, soft piano motifs, and subtle percussion'}; "
            "opens understated for dialogue, swells confidently during action beats, resolves gently."
        )
    if not base.get("music_rationale"):
        base["music_rationale"] = (
            "Designed as a continuous instrumental bed that ducks smoothly under speech and swells on visual action."
        )

    clean_feedback = (feedback or "").strip()
    if not different_angle and not clean_feedback:
        return base

    cfg = current_cfg or {}
    cur_vis = str((cfg.get("visual") or {}).get("prompt") or "").strip().lower()
    cur_tmp = str((cfg.get("temporal") or {}).get("prompt") or "").strip().lower()
    cur_aud = str((cfg.get("audio") or {}).get("prompt") or "").strip().lower()
    cur_voice = str((cfg.get("audio") or {}).get("voice") or "").strip()
    cur_music = str((cfg.get("music") or {}).get("prompt") or "").strip().lower()

    title = project.get("title") or "this story"
    out = dict(base)

    visual_alts = [
        {
            "visual_style": "Atmospheric painterly concept art with luminous chiaroscuro brushwork and textured linen grain.",
            "color_palette": "Deep indigo twilight, burnished gold, warm ivory mist, and muted bronze",
            "lighting": "Dramatic directional rim light cutting through soft atmospheric haze with rich shadow depth",
            "style_key_prompt": (
                f"Atmospheric painterly concept-art cinema keyframe for '{title}': expressive gouache and oil brushwork "
                "on textured canvas, deep indigo twilight balanced against burnished gold key light, soft misty depth, "
                "balanced 16:9 composition, zero text or watermarks."
            ),
            "visual_rationale": "Fresh painterly concept-art angle trading photoreal detail for luminous color depth and mood.",
        },
        {
            "visual_style": "Tactile handcrafted stop-motion miniature diorama with matte sculptural craft textures and warm practicals.",
            "color_palette": "Warm terracotta ochre, slate blue, aged parchment cream, and mossy olive",
            "lighting": "Cozy miniature studio softbox key light with crisp shallow macro bokeh and warm lantern accents",
            "style_key_prompt": (
                f"Tactile handcrafted stop-motion miniature diorama keyframe for '{title}': sculpted matte textures, "
                "warm terracotta and slate-blue palette, glowing tiny practical lanterns, crisp macro 50mm bokeh, "
                "balanced 16:9 framing, zero text or watermarks."
            ),
            "visual_rationale": "Tactile miniature diorama angle brings physical charm and unmistakable handmade craft.",
        },
        {
            "visual_style": "Crisp graphic editorial illustration with bold inked silhouettes, screenprint texture, and sculptural shadows.",
            "color_palette": "Midnight charcoal, sunlit saffron, crisp bone white, and deep cerulean",
            "lighting": "Bold graphic side-lighting casting sculptural geometric shadows with clean atmospheric separation",
            "style_key_prompt": (
                f"Bold graphic editorial illustration keyframe for '{title}': crisp inked silhouettes, subtle risograph "
                "paper grain, midnight charcoal and sunlit saffron palette, sculptural lighting contrast, zero text."
            ),
            "visual_rationale": "Bold graphic editorial angle maximizes silhouette clarity and instant visual impact.",
        },
    ]

    temporal_alts = [
        (
            "Intimate handheld-inspired gentle floating camera drifting close to character hands and faces, "
            "alternating quiet micro-pauses with smooth motivated push-ins.",
            "Closer intimate floating camera angle emphasizes character emotion over sweeping wide moves.",
        ),
        (
            "Crisp rhythmic editorial pacing with locked-off sculptural wide frames, deliberate 2-second visual reveals, "
            "and steady world-locked camera pauses on physical action peaks in one continuous take.",
            "Crisp locked-off editorial cadence sharpens visual clarity and punchy rhythm without abrupt cuts.",
        ),
        (
            "Dreamy gliding Steadicam tracking shots with unhurried parallax drift across foreground layers, "
            "slowing into calm lingering holds at the end of each beat.",
            "Gliding Steadicam parallax adds cinematic depth while keeping motion smooth and grounded.",
        ),
    ]

    audio_alts = [
        (
            "Aoede",
            "Lyrical, poetic storyteller delivery with airy wonder, gentle expressive phrasing, and soft emotional pauses.",
            "Delicate harp arpeggios, warm airy strings, soft natural breeze, and hushed ambient room tone",
            "Fresh casting with Aoede brings a lyrical, poetic storybook warmth and lighter emotional touch.",
        ),
        (
            "Charon",
            "Deep, resonant, measured narrator delivery with calm cinematic gravity and deliberate dramatic pauses.",
            "Rich low cello swells, warm subtle brass undertones, grounded tactile foley, and quiet room tone",
            "Fresh casting with Charon adds deep documentary resonance and steady cinematic authority.",
        ),
        (
            "Kore",
            "Warm, inviting, clear narrator delivery with approachable energy, natural phrasing, and steady rhythmic cadence.",
            "Warm acoustic guitar fingerpicking, gentle marimba accents, soft crisp footsteps, and airy ambience",
            "Fresh casting with Kore gives clear, heartfelt, welcoming clarity that feels immediately engaging.",
        ),
        (
            "Puck",
            "Bright, agile, witty narrator delivery with playful spark, crisp articulation, and lively storytelling cadence.",
            "Playful pizzicato strings, crisp tactile foley pops, light woodwind flourishes, and upbeat pulse",
            "Fresh casting with Puck injects bright playful momentum and crisp witty energy.",
        ),
    ]

    if target in ("all", "visual"):
        picked = next((a for a in visual_alts if a["style_key_prompt"].lower() != cur_vis), visual_alts[0])
        if clean_feedback:
            out["visual_style"] = f"{clean_feedback} — tailored for '{title}'."
            out["style_key_prompt"] = (
                f"Tailored visual style keyframe for '{title}' guided by creator direction ({clean_feedback}): "
                f"{picked['color_palette']}; {picked['lighting']}; cohesive 16:9 cinema composition, zero text or watermarks."
            )
            out["color_palette"] = picked["color_palette"]
            out["lighting"] = picked["lighting"]
            out["visual_rationale"] = f"Refined Visual prompt directly incorporating your direction: \"{clean_feedback}\"."
        else:
            out.update(picked)

    if target in ("all", "temporal"):
        picked_tmp, picked_rat = next(((t, r) for t, r in temporal_alts if t.lower() != cur_tmp), temporal_alts[0])
        if clean_feedback:
            out["temporal_style"] = (
                f"{clean_feedback.rstrip('.')} — executed with grounded world-locked motion, deliberate stopping cues, "
                "and clean real-time pacing."
            )
            out["temporal_rationale"] = f"Refined Temporal motion prompt based on your direction: \"{clean_feedback}\"."
        else:
            out["temporal_style"] = picked_tmp
            out["temporal_rationale"] = picked_rat

    if target in ("all", "audio"):
        picked_aud = next(
            (a for a in audio_alts if a[0] != cur_voice and a[1].lower() != cur_aud),
            audio_alts[0],
        )
        v_name, v_tone, v_score, v_rat = picked_aud
        if clean_feedback:
            fb_low = clean_feedback.lower()
            if any(k in fb_low for k in ("deep", "dramatic", "epic", "dark", "intense")):
                v_name = "Fenrir" if cur_voice != "Fenrir" else "Charon"
            elif any(k in fb_low for k in ("playful", "funny", "energetic", "upbeat", "fast")):
                v_name = "Puck" if cur_voice != "Puck" else "Zephyr"
            elif any(k in fb_low for k in ("soft", "gentle", "soothing", "bedtime", "dreamy", "poetic")):
                v_name = "Aoede" if cur_voice != "Aoede" else "Kore"
            elif any(k in fb_low for k in ("crisp", "tech", "modern", "clear", "explainer")):
                v_name = "Leda" if cur_voice != "Leda" else "Kore"
            out["suggested_narrator_voice"] = v_name
            out["narrator_tone"] = f"Storyteller vocal delivery steered toward: {clean_feedback.rstrip('.')} — clear pacing and expressive cadence."
            out["audio_style"] = v_score
            out["audio_rationale"] = f"Refined Audio direction & cast {v_name} based on your feedback: \"{clean_feedback}\"."
        else:
            out["suggested_narrator_voice"] = v_name
            out["narrator_tone"] = v_tone
            out["audio_style"] = v_score
            out["audio_rationale"] = v_rat

    music_alts = [
        (
            f"Sweeping orchestral chamber score for '{title}', 96 BPM, warm cello ostinato, solo felt piano melody, "
            "lifted by airy legato strings and crisp brushed snare during motion beats; clear dynamic space for dialogue.",
            "Fresh chamber-orchestral score balances intimate warmth under dialogue with uplifting motion swells.",
        ),
        (
            f"Atmospheric analog synth & acoustic hybrid score for '{title}', 108 BPM, pulsing warm Juno arpeggio, "
            "muted plucked guitar harmonics, soft sub-bass heartbeat, and clean rhythmic build for action sequences.",
            "Modern analog-acoustic hybrid groove energizes visual action sequences while staying uncluttered under speech.",
        ),
        (
            f"Intimate acoustic folk-cinema score for '{title}', 84 BPM, nylon-string fingerpicking, celesta shimmer, "
            "warm upright bass, and swelling solo violin theme peaking on emotional reveals.",
            "Delicate acoustic textures preserve crystal-clear vocal intelligibility while adding handcrafted emotional depth.",
        ),
    ]
    if target in ("all", "music"):
        picked_m_prompt, picked_m_rat = next(
            ((p, r) for p, r in music_alts if p.lower() != cur_music),
            music_alts[0],
        )
        if clean_feedback:
            out["music_score_prompt"] = (
                f"Cinematic Lyria film score for '{title}' guided by creator direction ({clean_feedback.rstrip('.')}): "
                "clear instrumentation, balanced midrange headroom for speech, dynamic swell on action beats."
            )
            out["music_rationale"] = f"Refined Lyria music score prompt directly honoring your direction: \"{clean_feedback}\"."
        else:
            out["music_score_prompt"] = picked_m_prompt
            out["music_rationale"] = picked_m_rat

    return out


def mock_blueprint(project: dict[str, Any], answers: dict[str, str]) -> dict[str, Any]:
    import re as _re

    premise = project["premise"].strip()
    source_script = (project.get("source_script") or "").strip()
    story_styles = infer_story_style_suggestions(project)
    visual_style = answers.get("visual_style") or story_styles["visual_style"]
    color_palette = answers.get("color_palette") or story_styles["color_palette"]
    temporal_style = answers.get("temporal_style") or story_styles["temporal_style"]
    narrator_tone = answers.get("narrator_tone") or story_styles["narrator_tone"]

    lower_p = premise.lower()
    if source_script:
        from app.services.script_parser import MAX_SCRIPT_SCENES, extract_script_scene_blocks

        short_title = project["title"] if project["title"] != "Untitled Film" else "Uploaded Script Adaptation"
        title = short_title or "Uploaded Script Adaptation"
        explicit_blocks = extract_script_scene_blocks(source_script)
        if len(explicit_blocks) >= 2:
            scene_inputs = [
                (blk["heading"] or f"Script Beat {i + 1}", _re.sub(r"\s+", " ", blk["body"] or blk["heading"]).strip())
                for i, blk in enumerate(explicit_blocks[:MAX_SCRIPT_SCENES])
            ]
        else:
            chunks = [
                _re.sub(r"\s+", " ", p).strip()
                for p in _re.split(r"\n\s*\n", source_script)
                if len(p.strip()) >= 12
            ]
            # Filter out metadata header lines like "Title: ..." or "# Heading" when choosing story beats
            beat_chunks = [
                c for c in chunks if not _re.match(r"^(?:title|author|draft|date)\s*:", c, _re.IGNORECASE)
            ] or chunks
            beat_chunks = (
                beat_chunks[:MAX_SCRIPT_SCENES]
                if len(beat_chunks) >= 2
                else [source_script[:240], source_script[240:480] or source_script[:180], source_script[-200:]]
            )
            scene_inputs = [(f"Script Beat {i + 1}", c) for i, c in enumerate(beat_chunks)]
        characters = [
            {
                "name": "Lead Character",
                "description": "Primary protagonist adapted directly from the uploaded script with distinctive wardrobe and clear silhouette.",
                "visual_prompt": f"Clean standalone single-view character reference of the lead character from the script, {visual_style}, neutral studio backdrop, zero extra people.",
            },
        ]
        props = [
            {
                "name": "Story Prop",
                "description": "Signature prop mentioned in the uploaded script, completely isolated and unoccupied.",
                "visual_prompt": f"Isolated single-view hero prop reference from the script, {visual_style}, clean neutral backdrop, completely empty with zero people or hands.",
            },
        ]
        locations = [
            {
                "name": "Primary Script Location",
                "description": "Unoccupied eye-level architectural setting matching the uploaded script with clear spatial sightlines.",
                "visual_prompt": f"Wide single-perspective eye-level set reference matching the uploaded script, {visual_style}, unoccupied set with zero people.",
            },
        ]
        scenes = []
        for idx, (sc_heading, chunk) in enumerate(scene_inputs, start=1):
            clean_narration = _re.sub(r"^(?:#{1,3}\s*|(?:INT\.|EXT\.|SCENE\s+\d+[:.\s-]*))", "", chunk, flags=_re.IGNORECASE).strip() or chunk
            clean_narration = clean_narration[:220]
            scenes.append(
                {
                    "title": sc_heading[:80] if sc_heading else f"Script Beat {idx}",
                    "beat_summary": clean_narration[:140],
                    "narration_text": clean_narration,
                    "on_screen_text": title[:28] if idx == 1 else "",
                    "action_prompt": (
                        f"SEQUENCE: 8s single continuous take adapting beat {idx} of the uploaded script; all untouched props remain rigidly anchored in world space.\n"
                        f"Shot 1 [0-8s]: Start frame: Eye-level establishing frame inside Primary Script Location with Story Prop resting stationary on its surface. "
                        f"Action: Lead Character performs the beat cleanly ({clean_narration[:120]}) with visible physical cause for every motion while resting props stay still unless grasped. "
                        "Ends on: A calm held closing frame on the completed beat."
                    ),
                    "audio_prompt": "First natural room ambience, then subtle grounded foley synced to the character's movement, settling into quiet room tone.",
                    "asset_names": ["Primary Script Location", "Lead Character", "Story Prop"],
                }
            )
    elif "balloon" in lower_p or "montgolfier" in lower_p or "france" in lower_p:
        title = project["title"] if project["title"] != "Untitled Film" else "Skyward: The First Hot Air Balloon"
        characters = [
            {
                "name": "Joseph Montgolfier",
                "description": "18th-century French papermaker in a cream linen shirt, rolled sleeves, chestnut wool waistcoat, dark breeches, tousled brown hair, earnest curious expression.",
                "visual_prompt": f"Clean standalone character turnaround sheet of Joseph Montgolfier, 18th-century French papermaker in cream linen shirt and chestnut wool waistcoat, {visual_style}, neutral studio backdrop, zero extra people.",
            },
            {
                "name": "Etienne Montgolfier",
                "description": "Younger Montgolfier brother in a slate-blue buttoned coat, white cravat, spectacles perched on nose, holding tailor shears.",
                "visual_prompt": f"Clean standalone character sheet of Etienne Montgolfier in slate-blue coat and spectacles holding brass shears, {visual_style}, neutral studio backdrop, zero extra people.",
            },
            {
                "name": "First Animal Passengers",
                "description": "A woolly cream sheep, a mallard duck with emerald neck, and a proud russet rooster crafted from stitched wool felt.",
                "visual_prompt": f"Clean trio reference shot of a stitched felt sheep, duck, and rooster standing side by side, {visual_style}, clean uncluttered backdrop, zero humans.",
            },
        ]
        props = [
            {
                "name": "Royal Blue Montgolfier Balloon",
                "description": "Ornate royal blue and gold-fleur-de-lis paper-and-silk hot air balloon with a woven wicker basket hanging below—strictly empty basket with zero passengers.",
                "visual_prompt": f"Hero prop reference sheet of an ornate royal blue and gold hot air balloon with an empty wicker basket suspended beneath, {visual_style}, isolated clean backdrop, completely empty basket with zero people.",
            },
        ]
        locations = [
            {
                "name": "Papermaker Workshop & Hearth",
                "description": "Cozy 1782 French stone workshop with a warm crackling fireplace, hanging linen shirts drying above the hearth, wooden worktable stacked with handmade paper.",
                "visual_prompt": f"Wide establishing set reference of a cozy 1782 French stone papermaker workshop with glowing hearth and hanging linen shirts, {visual_style}, empty set with zero people.",
            },
            {
                "name": "Versailles Palace Courtyard",
                "description": "Grand golden limestone courtyard at Versailles with manicured garden hedges, stone balustrades, and soft autumn sky.",
                "visual_prompt": f"Wide establishing set reference of Versailles palace courtyard with manicured gardens and warm limestone arches, {visual_style}, empty architectural set with zero crowd.",
            },
        ]
        scenes = [
            {
                "title": "The Spark by the Hearth",
                "beat_summary": "Joseph notices drying shirts billow upward above the fireplace and discovers hot air rises.",
                "narration_text": "France, 1782. Joseph Montgolfier, a papermaker, sat by his fire and watched drying shirts puff up and float.",
                "on_screen_text": "France, 1782",
                "action_prompt": (
                    "SEQUENCE: 10s single continuous take in real time; the camera pushes slowly inward while the workshop hearth stays grounded and the drying linen shirts rise.\n"
                    "Shot 1 [0-4s]: Start frame: Medium wide inside the warm workshop from beside the hearth with Joseph seated and linen shirts hanging still above glowing coals. "
                    "Action: Embers curl upward and the drying linen shirts visibly puff out and float gently toward the ceiling; Joseph's eyes lift from his paper to follow the rising hem. "
                    "Ends on: His eyes widen as the shirt billows to its highest peak.\n"
                    "Shot 2 [4-10s]: Start frame: Camera continues pushing smoothly closer to Joseph's worktable as the shirts hover softly in warm air. "
                    "Action: Joseph leans forward, rests his left hand flat on the parchment, and sketches a rising dome with his right hand as the camera slows to a stop on his focused expression. "
                    "Ends on: His quill finishes the curved top of the dome."
                ),
                "audio_prompt": "First gentle crackling fireplace embers, then soft rustling linen billowing upward, followed by a quiet scratch of quill on paper and warm chamber strings.",
                "asset_names": ["Papermaker Workshop & Hearth", "Joseph Montgolfier"],
            },
            {
                "title": "Stitching the Sky Vessel",
                "beat_summary": "Joseph and Etienne stitch paper and cloth into a giant envelope and test it over burning straw.",
                "narration_text": "With his brother Etienne, he stitched paper and cloth into a huge bag. Over burning straw, it swelled toward the sky.",
                "on_screen_text": "June, 1783",
                "action_prompt": (
                    "SEQUENCE: 10s single continuous take in real time following the hands first, then tilting up as the balloon envelope inflates.\n"
                    "Shot 1 [0-4s]: Start frame: Close medium shot across the timber worktable where royal blue fabric and waxed thread are already laid out. "
                    "Action: Joseph holds the seam taut with his left thumb while Etienne pulls the waxed thread cleanly through the stitching with his right hand. "
                    "Ends on: Etienne pulls the final stitch tight.\n"
                    "Shot 2 [4-10s]: Start frame: Camera glides back as both brothers hoist the folded envelope over the glowing straw brazier. "
                    "Action: Warm air visibly swells the royal blue panels outward until the balloon pulls gently upward against its anchor ropes while the camera tilts up and stops at the crown. "
                    "Ends on: The inflated balloon hovers taut above the brazier."
                ),
                "audio_prompt": "First sharp snipping shears and rustling heavy paper, then the brisk crackle of burning straw and taut canvas creaking, lifting into a hopeful plucked harp.",
                "asset_names": ["Papermaker Workshop & Hearth", "Joseph Montgolfier", "Etienne Montgolfier", "Royal Blue Montgolfier Balloon"],
            },
            {
                "title": "The First Living Flight",
                "beat_summary": "At Versailles, a sheep, duck, and rooster ascend safely in the royal balloon basket.",
                "narration_text": "September 1783, Versailles. The first passengers—a sheep, a duck, and a rooster—lifted smoothly above the palace trees.",
                "on_screen_text": "Versailles, 1783",
                "action_prompt": (
                    "SEQUENCE: 10s single continuous take in real time; courtyard stones stay anchored while the balloon rises smoothly and the camera tilts up until the stopping cue above the trees.\n"
                    "Shot 1 [0-4s]: Start frame: Eye-level shot of the wicker basket resting on Versailles limestone with the felt sheep, duck, and rooster already peeking over the rim. "
                    "Action: Anchor ropes slacken and drop to the courtyard stones as the wicker basket lifts smoothly off the ground. "
                    "Ends on: The base of the basket clears the stone balustrade.\n"
                    "Shot 2 [4-10s]: Start frame: Camera tilts steadily upward tracking the ascending royal blue balloon against autumn treetops. "
                    "Action: The balloon glides cleanly past the upper branches into open golden clouds where the camera stops tilting and holds the rising silhouette. "
                    "Ends on: The balloon floats serenely clear of the palace roofline."
                ),
                "audio_prompt": "First soft courtyard breeze and slackening hemp ropes, then a gentle duck quack and crisp rooster crow as it lifts, resolving into a warm woodwind swell.",
                "asset_names": ["Versailles Palace Courtyard", "First Animal Passengers", "Royal Blue Montgolfier Balloon"],
            },
            {
                "title": "The Sky Was Open",
                "beat_summary": "The royal balloon drifts triumphantly across the horizon as humanity enters the age of flight.",
                "narration_text": "Every passenger returned safely. Within months, people flew over Paris—and the sky was open forever.",
                "on_screen_text": "The Sky Was Open",
                "action_prompt": (
                    "SEQUENCE: 10s single continuous aerial take in real time; the camera drifts alongside the balloon, then pulls back to a calm wide horizon stopping cue.\n"
                    "Shot 1 [0-5s]: Start frame: Medium aerial tracking shot beside the glowing royal blue balloon drifting smoothly above golden rooftops and palace trees. "
                    "Action: Warm sunset light glides across the gold sun emblems while gentle wind nudges the hanging wicker basket forward. "
                    "Ends on: The balloon crosses into open amber sky.\n"
                    "Shot 2 [5-10s]: Start frame: Camera pulls gently backward revealing the miniature felt horizon stretching beneath the drifting vessel. "
                    "Action: The camera slows to a deliberate stop while the balloon continues drifting peacefully across the golden sky. "
                    "Ends on: A wide serene sunset vista holding the glowing balloon."
                ),
                "audio_prompt": "First breezy high-altitude wind, then a soaring uplifting orchestral theme resolving softly into a quiet warm sunset hush.",
                "asset_names": ["Versailles Palace Courtyard", "Royal Blue Montgolfier Balloon"],
            },
        ]
    else:
        short_title = project["title"] if project["title"] != "Untitled Film" else premise[:48].strip().rstrip(".")
        title = short_title or "StoryCraft Short Film"
        characters = [
            {
                "name": "Protagonist",
                "description": "Young determined lead character wearing an ochre wool tunic, slate cloak, leather satchel, expressive dark eyes, distinct silhouette (avoid generic archetypes).",
                "visual_prompt": "Close-up head-and-shoulders portrait of the young protagonist with expressive dark eyes, wind-tousled hair, and ochre wool collar, neutral studio backdrop, zero extra people.",
                "portrait_prompt": "Close-up head-and-shoulders portrait of the young protagonist with expressive dark eyes, wind-tousled dark hair, warm determined gaze, ochre wool tunic collar and slate cloak clasp, clean uncluttered backdrop.",
                "full_body_prompt": "Full-body head-to-toe standing view of the young protagonist matching the exact face and hair of the portrait reference: ochre wool tunic, draped slate cloak, cross-body leather satchel, dark trousers, and worn leather boots on a clean neutral studio backdrop.",
                "acting_style": "Leans forward with alert, curious posture; hesitates half a beat before stepping forward, grips the leather satchel strap with one hand when assessing a challenge, and reacts with wide-eyed quiet focus.",
            },
            {
                "name": "Mentor Figure",
                "description": "Slender elderly scholar in deep forest-green brocade robes with brass astrolabe pendant and neatly trimmed silver beard (strictly no red robes or white fur trim).",
                "visual_prompt": "Close-up head-and-shoulders portrait of a slender elderly scholar with keen eyes, neatly trimmed silver beard, and forest-green brocade collar with brass clasp, neutral backdrop.",
                "portrait_prompt": "Close-up head-and-shoulders portrait of a slender elderly scholar with keen thoughtful eyes, neatly trimmed silver beard, high forest-green brocade collar, and tarnished brass pendant, clean studio backdrop (strictly no red clothing or white fur).",
                "full_body_prompt": "Full-body head-to-toe standing view of the slender elderly scholar matching the exact face and silver beard of the portrait reference: long deep forest-green brocade robes, brass astrolabe pendant, woven belt, and dark leather boots on a clean neutral backdrop (strictly no red robes or white fur trim).",
                "acting_style": "Unhurried grounded upright stance with calm weight; clasps hands lightly at waist or rests fingertips on brass pendant while listening, turns head smoothly, and offers a slow measured nod.",
            },
        ]
        props = [
            {
                "name": "Key Story Artifact",
                "description": "Intricately crafted signature object central to the story's turning point, brass and carved wood details, isolated and unoccupied.",
                "visual_prompt": "Isolated single-view hero prop reference of the central story artifact with brass and carved wood craft details on a clean neutral studio backdrop, completely empty with zero people or hands.",
            },
        ]
        locations = [
            {
                "name": "Opening Setting",
                "description": "Atmospheric establishing location rich with tactile miniature details, warm practical lighting, clear open foreground for character staging.",
                "visual_prompt": f"Wide establishing set reference of the opening story world with warm atmospheric depth, {visual_style}, clean unoccupied location with zero people.",
            },
            {
                "name": "Climactic Courtyard",
                "description": "Dramatic central gathering square framed by weathered arches and golden-hour sky lighting.",
                "visual_prompt": f"Wide establishing set reference of the climactic gathering courtyard bathed in golden light, {visual_style}, unoccupied set with zero crowd.",
            },
        ]
        scenes = [
            {
                "title": "Opening World & Dilemma",
                "beat_summary": f"Introduce the world of '{premise[:80]}' and the central question.",
                "narration_text": f"Long ago, a quiet challenge lingered over the land. {premise[:95].rstrip('.')}.",
                "on_screen_text": title[:28],
                "action_prompt": (
                    "SEQUENCE: 10s single continuous take in real time; the camera dollies gently inward while the opening setting stays still until the Protagonist enters frame.\n"
                    "Shot 1 [0-4s]: Start frame: Wide establishing frame of the Opening Setting with warm lantern light already flickering and the Key Story Artifact resting untouched in the foreground. "
                    "Action: Camera dollies smoothly inward toward the resting artifact while lantern light shifts across the floor. "
                    "Ends on: The Protagonist's boots step cleanly into the lower foreground.\n"
                    "Shot 2 [4-10s]: Start frame: Camera eases to a stopping cue at medium distance as the Protagonist pauses beside the Key Story Artifact. "
                    "Action: The Protagonist bends slightly to study the artifact, then lifts their eyes forward with quiet resolve. "
                    "Ends on: A steady held gaze as the lantern flickers softly."
                ),
                "audio_prompt": "First gentle wind ambience and distant wooden chimes, then soft footsteps pausing on stone, followed by quiet room tone and a warm solo cello note.",
                "asset_names": ["Opening Setting", "Protagonist", "Key Story Artifact"],
            },
            {
                "title": "The Counsel & Turning Point",
                "beat_summary": "The Mentor reveals what is truly at stake and sends the Protagonist forward.",
                "narration_text": "Many believed the task impossible. Yet an attentive mentor saw something everyone else had overlooked.",
                "on_screen_text": "",
                "action_prompt": (
                    "SEQUENCE: 10s single continuous take in real time with quiet emotional timing; the bench and background stay still while the hands and gaze carry the beat.\n"
                    "Shot 1 [0-4s]: Start frame: Over-the-shoulder medium two-shot in the Opening Setting with the Key Story Artifact already resting on the wooden bench between the Mentor and Protagonist. "
                    "Action: The Mentor leans forward and gestures calmly toward the artifact; the Protagonist's eyes drop from the Mentor's face to the brass surface. "
                    "Ends on: The Protagonist reaches both hands toward the bench.\n"
                    "Shot 2 [4-10s]: Start frame: Camera drifts gently to frame both faces as the Protagonist's fingers close around the artifact. "
                    "Action: The Protagonist lifts the artifact deliberately to test its weight, then pauses in quiet concentration; only then does the Mentor give a slow knowing nod. "
                    "Ends on: The Mentor's steady nod holding in gentle light."
                ),
                "audio_prompt": "First quiet room tone and subtle wooden bench creak, then soft brass handling sound, followed by a brief hush and inquisitive pizzicato strings.",
                "asset_names": ["Opening Setting", "Protagonist", "Mentor Figure", "Key Story Artifact"],
            },
            {
                "title": "The Moment of Action",
                "beat_summary": "The Protagonist performs the decisive physical action in the Climactic Courtyard.",
                "narration_text": "Before every watching eye, the unlikely hero stepped forward—and accomplished what none could before.",
                "on_screen_text": "The Turning Point",
                "action_prompt": (
                    "SEQUENCE: 10s single continuous take in real time; the courtyard arches stay still while the camera tracks the upward physical action to a clean stopping cue.\n"
                    "Shot 1 [0-4s]: Start frame: Medium shot in the Climactic Courtyard with the Protagonist already planted squarely in front of the Key Story Artifact and the Mentor visible behind to one side. "
                    "Action: The Protagonist shifts weight onto both heels, grips the artifact firmly with both hands, and draws a steady breath. "
                    "Ends on: Shoulders tighten as upward tension begins.\n"
                    "Shot 2 [4-10s]: Start frame: Camera tracks smoothly upward following the artifact as leverage takes hold. "
                    "Action: With smooth continuous motion, the Protagonist lifts the artifact free while golden sunlight breaks across the weathered stone arches; the camera stops on the triumphant silhouette as the Mentor watches warmly. "
                    "Ends on: The artifact catches a bright golden beam at full height."
                ),
                "audio_prompt": "First tense low breeze across stone, then a tactile resonant clink and rhythmic percussion pulse as the lift completes, blooming into a warm brass-and-string swell.",
                "asset_names": ["Climactic Courtyard", "Protagonist", "Mentor Figure", "Key Story Artifact"],
            },
            {
                "title": "A New Legend Begins",
                "beat_summary": "Closing panoramic beat celebrating the transformation.",
                "narration_text": "And in that single breathless instant, an ordinary day became a story remembered for generations.",
                "on_screen_text": "Fin",
                "action_prompt": (
                    "SEQUENCE: 10s single continuous crane take in real time pulling smoothly back to a settled wide horizon.\n"
                    "Shot 1 [0-5s]: Start frame: Medium wide of the Protagonist standing calm and upright in the golden Climactic Courtyard. "
                    "Action: Camera cranes slowly upward and backward revealing the full sunlit arches while the Protagonist remains grounded at center frame. "
                    "Ends on: The full courtyard enters frame.\n"
                    "Shot 2 [5-10s]: Start frame: High wide panorama looking across the courtyard toward the twilight horizon. "
                    "Action: Warm mist drifts softly across the background while the camera eases to a complete stop. "
                    "Ends on: A tranquil twilight panorama holding smoothly."
                ),
                "audio_prompt": "First warm triumphant orchestral swell, gradually tapering into gentle evening breeze and resolving on a single soft harp chord.",
                "asset_names": ["Climactic Courtyard", "Protagonist"],
            },
        ]

    style_key_prompt = (
        f"Visual style keyframe establishing the look for '{title}': {visual_style}. "
        f"Color palette: {color_palette}. {story_styles['lighting']}, "
        "balanced 16:9 cinema composition, zero text or watermarks."
        if (answers.get("visual_style") or answers.get("color_palette"))
        else story_styles["style_key_prompt"]
    )
    return {
        "title": title,
        "style_guide": {
            "visual_style": visual_style,
            "color_palette": color_palette,
            "lighting": story_styles["lighting"],
            "camera_language": temporal_style,
            "temporal_style": temporal_style,
            "suggested_narrator_voice": story_styles["suggested_narrator_voice"],
            "narrator_tone": narrator_tone,
            "audio_style": story_styles["audio_style"],
            "music_score_prompt": (
                f"Cinematic instrumental film score for '{title}', 92 BPM, built around {story_styles['audio_style']}; "
                "warm understated bed under dialogue and narrator beats, sweeping swell for visual action sequences."
            ),
            "music_rationale": "Continuous instrumental Lyria film score that ducks under speech and swells on visual action scenes.",
            "style_key_prompt": style_key_prompt,
            "visual_rationale": story_styles["visual_rationale"],
            "temporal_rationale": story_styles["temporal_rationale"],
            "audio_rationale": story_styles["audio_rationale"],
        },
        "characters": characters,
        "props": props,
        "locations": locations,
        "scenes": scenes,
    }


def render_mock_image(
    kind: str,
    title: str,
    subtitle: str,
    aspect_ratio: str = "16:9",
    version: int = 1,
    has_defect_badge: bool = False,
) -> bytes:
    """Render a crisp, high-craft studio preview PNG card via Pillow for zero-spend mock mode."""
    width, height = (1280, 720) if aspect_ratio == "16:9" else (720, 1280)
    bg, accent, cream = PALETTES.get(kind, PALETTES["style_key"])
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    # Subtle vertical gradient bands + tactile felt stitch border
    for y in range(0, height, 6):
        factor = y / max(1, height)
        r = int(bg[0] * (1 - 0.25 * factor) + accent[0] * 0.14 * factor)
        g = int(bg[1] * (1 - 0.25 * factor) + accent[1] * 0.14 * factor)
        b = int(bg[2] * (1 - 0.25 * factor) + accent[2] * 0.14 * factor)
        draw.rectangle([0, y, width, y + 6], fill=(r, g, b))

    # Decorative focal diorama circle / emblem
    cx, cy = width // 2, int(height * 0.44)
    rad = min(width, height) // 4
    draw.ellipse([cx - rad - 18, cy - rad - 18, cx + rad + 18, cy + rad + 18], outline=accent, width=4)
    draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(bg[0] + 18, bg[1] + 18, bg[2] + 18), outline=cream, width=2)

    # Simple stylized icon silhouette inside medallion
    if kind == "prop":
        # Hot-air balloon / artifact emblem
        draw.ellipse([cx - 58, cy - 82, cx + 58, cy + 28], fill=accent, outline=cream, width=3)
        draw.line([cx - 26, cy + 26, cx - 18, cy + 56], fill=cream, width=3)
        draw.line([cx + 26, cy + 26, cx + 18, cy + 56], fill=cream, width=3)
        draw.rectangle([cx - 22, cy + 56, cx + 22, cy + 84], fill=(162, 118, 72), outline=cream, width=2)
        if has_defect_badge:
            # Draw two tiny red dots inside basket to visually illustrate the QA catch!
            draw.ellipse([cx - 12, cy + 44, cx - 2, cy + 55], fill=(235, 87, 87))
            draw.ellipse([cx + 2, cy + 44, cx + 12, cy + 55], fill=(235, 87, 87))
    elif kind == "character":
        draw.ellipse([cx - 34, cy - 72, cx + 34, cy - 4], fill=cream)
        draw.rounded_rectangle([cx - 56, cy + 6, cx + 56, cy + 92], radius=24, fill=accent)
    elif kind == "location":
        draw.polygon([(cx - 120, cy + 72), (cx - 40, cy - 42), (cx + 35, cy + 72)], fill=accent)
        draw.polygon([(cx - 20, cy + 72), (cx + 55, cy - 64), (cx + 125, cy + 72)], fill=cream)
    else:
        # Style key palette swatches
        swatches = [accent, cream, (124, 169, 150), (206, 116, 94)]
        for i, sw in enumerate(swatches):
            sx = cx - 96 + i * 52
            draw.rounded_rectangle([sx, cy - 30, sx + 40, cy + 30], radius=10, fill=sw, outline=cream, width=2)

    # Outer stitched frame
    margin = 28
    draw.rounded_rectangle([margin, margin, width - margin, height - margin], radius=18, outline=accent, width=3)

    font_lg = ImageFont.load_default(size=34)
    font_md = ImageFont.load_default(size=20)
    font_sm = ImageFont.load_default(size=16)

    label = f"{kind.replace('_', ' ').upper()}  •  MOCK PREVIEW v{version}"
    draw.text((54, 48), label, fill=accent, font=font_sm)
    draw.text((54, height - 154), title[:54], fill=cream, font=font_lg)
    wrapped = textwrap.wrap(subtitle, width=74)[:2]
    for idx, line in enumerate(wrapped):
        draw.text((54, height - 104 + idx * 28), line, fill=(215, 222, 232), font=font_md)

    if has_defect_badge:
        draw.rounded_rectangle([width - 340, 42, width - 48, 86], radius=10, fill=(185, 45, 45))
        draw.text((width - 322, 54), "SIMULATED DEFECT: STRAY FIGURES", fill=(255, 245, 245), font=font_sm)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def mock_vision_qa(asset: dict[str, Any]) -> dict[str, Any]:
    """Simulate automated Vision QA — including the transcript's stray-passengers-in-prop catch on prop v1."""
    kind = asset.get("kind", "asset")
    version = int(asset.get("version") or 1)
    prompt_lower = (asset.get("visual_prompt") or "").lower()

    if kind == "prop" and version == 1 and "verified empty" not in prompt_lower:
        return {
            "status": "fail",
            "style_consistency_score": 92,
            "summary": "Detected stray tiny silhouettes inside the prop interior/basket. Keeping this asset risks ghost characters bleeding into unrelated scenes.",
            "issues": [
                "Unintended tiny human figures detected inside the prop basket/interior.",
                "Prop reference must be strictly unoccupied before Stage 4 video generation.",
            ],
            "suggested_prompt_patch": (
                f"{asset['visual_prompt'].rstrip('.')} — VERIFIED EMPTY: strictly unoccupied interior/basket, "
                "zero people, zero silhouettes, clean isolated product framing."
            ),
        }

    return {
        "status": "pass",
        "style_consistency_score": 96,
        "summary": "Clean visual match with the Master Style Key. Framing is isolated with zero stray subjects or archetype drift.",
        "issues": [],
        "suggested_prompt_patch": "",
    }


def render_mock_tts_wav(narration_text: str) -> tuple[bytes, float]:
    """Generate a gentle playable WAV audio preview sized to realistic spoken duration (~1.95 words/sec)."""
    words = len((narration_text or "").split())
    duration_sec = max(2.2, min(24.0, round(words / 1.95, 2) if words else 3.0))
    sample_rate = 24000
    n_frames = int(sample_rate * duration_sec)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        # Soft warm ambient chime envelope so audio playback is pleasant and valid
        frames = bytearray()
        for i in range(n_frames):
            t = i / sample_rate
            env = min(1.0, t / 0.15) * min(1.0, (duration_sec - t) / 0.25)
            # Gentle syllabic pulse modulation simulating narration cadence
            pulse = 0.5 + 0.5 * math.sin(2 * math.pi * 2.8 * t)
            sample = 0.08 * env * pulse * (
                0.7 * math.sin(2 * math.pi * 220.0 * t)
                + 0.3 * math.sin(2 * math.pi * 330.0 * t)
            )
            frames.extend(struct.pack("<h", int(max(-1.0, min(1.0, sample)) * 32767)))
        wf.writeframes(bytes(frames))
    return buf.getvalue(), duration_sec


def render_mock_music_wav(music_prompt: str = "", duration_sec: float = 20.0) -> tuple[bytes, float, str]:
    """Synthesize a pleasant playable stereo-compatible WAV instrumental loop for mock/offline testing."""
    dur = max(6.0, min(90.0, float(duration_sec or 20.0)))
    sample_rate = 24000
    n_frames = int(sample_rate * dur)
    low = (music_prompt or "").lower()
    # Pick musical progression matching mood keywords
    if any(k in low for k in ("action", "chase", "energetic", "synth", "upbeat", "drum", "drop")):
        chords = [(146.83, 220.0, 293.66), (164.81, 246.94, 329.63), (174.61, 261.63, 349.23), (196.0, 293.66, 392.0)]
        pulse_hz = 2.0
    elif any(k in low for k in ("noir", "tense", "suspense", "dark", "mystery", "thriller")):
        chords = [(110.0, 164.81, 220.0), (103.83, 155.56, 207.65), (98.0, 146.83, 196.0), (110.0, 164.81, 220.0)]
        pulse_hz = 1.0
    else:
        chords = [(130.81, 196.0, 261.63), (146.83, 220.0, 293.66), (164.81, 246.94, 329.63), (196.0, 246.94, 293.66)]
        pulse_hz = 1.35

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        chord_len = max(1.5, dur / float(len(chords)))
        for i in range(n_frames):
            t = i / sample_rate
            c_idx = min(len(chords) - 1, int(t / chord_len) % len(chords))
            f1, f2, f3 = chords[c_idx]
            env = min(1.0, t / 0.4) * min(1.0, (dur - t) / 0.8)
            rhythm = 0.65 + 0.35 * math.sin(2.0 * math.pi * pulse_hz * t)
            sample = 0.16 * env * rhythm * (
                0.45 * math.sin(2.0 * math.pi * f1 * t)
                + 0.35 * math.sin(2.0 * math.pi * f2 * t)
                + 0.20 * math.sin(2.0 * math.pi * f3 * t)
            )
            frames.extend(struct.pack("<h", int(max(-0.95, min(0.95, sample)) * 32767)))
        wf.writeframes(bytes(frames))
    structure = f"Mock instrumental score ({dur:.0f}s) tailored to: {(music_prompt or 'cinematic film score')[:140]}"
    return buf.getvalue(), round(dur, 2), structure
