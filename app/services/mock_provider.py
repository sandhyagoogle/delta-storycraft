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


def mock_blueprint(project: dict[str, Any], answers: dict[str, str]) -> dict[str, Any]:
    premise = project["premise"].strip()
    visual_style = answers.get(
        "visual_style",
        "Handcrafted wool felt stop-motion miniature diorama with soft macro depth of field",
    )
    color_palette = answers.get(
        "color_palette",
        "Warm candlelit parchment, deep royal blue, ochre gold, and mossy sage",
    )
    temporal_style = answers.get(
        "temporal_style",
        "Slow, smooth 35mm macro dolly push-ins with calm documentary pacing and unbroken shots",
    )
    narrator_tone = answers.get("narrator_tone", project.get("narrator_style") or "Warm documentary storyteller")

    lower_p = premise.lower()
    if "balloon" in lower_p or "montgolfier" in lower_p or "france" in lower_p:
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
                "action_prompt": "[0-3s] Slow macro push-in as Joseph sits beside the glowing hearth looking up in quiet wonder. [3-7s] Warm embers rise and linen shirts hanging above the fire visibly inflate and lift upward. [7-10s] Joseph leans forward with a spark of realization, sketching a rising dome in his notebook.",
                "audio_prompt": "Gentle crackling fireplace embers, soft rustling cloth, warm chamber strings.",
                "asset_names": ["Joseph Montgolfier", "Papermaker Workshop & Hearth"],
            },
            {
                "title": "Stitching the Sky Vessel",
                "beat_summary": "Joseph and Etienne stitch paper and cloth into a giant envelope and test it over burning straw.",
                "narration_text": "With his brother Etienne, he stitched paper and cloth into a huge bag. Over burning straw, it swelled toward the sky.",
                "on_screen_text": "June, 1783",
                "action_prompt": "[0-3s] Joseph and Etienne actively pull waxed thread through seams of the royal blue balloon fabric on a timber table. [3-7s] They hoist the folded envelope over a smoky straw brazier as warm air inflates the sides outward. [7-10s] The balloon swells taut and lifts gently against its anchor ropes.",
                "audio_prompt": "Snipping shears, rustling heavy paper, crackle of burning straw, hopeful plucked harp.",
                "asset_names": ["Joseph Montgolfier", "Etienne Montgolfier", "Royal Blue Montgolfier Balloon", "Papermaker Workshop & Hearth"],
            },
            {
                "title": "The First Living Flight",
                "beat_summary": "At Versailles, a sheep, duck, and rooster ascend safely in the royal balloon basket.",
                "narration_text": "September 1783, Versailles. The first passengers—a sheep, a duck, and a rooster—lifted smoothly above the palace trees.",
                "on_screen_text": "Versailles, 1783",
                "action_prompt": "[0-3s] The felt sheep, duck, and rooster peek curiously over the rim of the wicker basket in the Versailles courtyard. [3-7s] Anchor ropes slacken and the royal blue balloon smoothly lifts off the courtyard stones. [7-10s] The camera tilts upward as the balloon clears the palace treetops against golden clouds.",
                "audio_prompt": "Soft wind gusts, gentle duck quack and rooster crow, triumphant warm woodwind swell.",
                "asset_names": ["First Animal Passengers", "Royal Blue Montgolfier Balloon", "Versailles Palace Courtyard"],
            },
            {
                "title": "The Sky Was Open",
                "beat_summary": "The royal balloon drifts triumphantly across the horizon as humanity enters the age of flight.",
                "narration_text": "Every passenger returned safely. Within months, people flew over Paris—and the sky was open forever.",
                "on_screen_text": "The Sky Was Open",
                "action_prompt": "[0-4s] Sweeping slow aerial tracking shot alongside the glowing royal blue balloon drifting peacefully above golden rooftops and trees. [4-10s] Camera gently pulls back into a majestic wide panorama as warm sunset light bathes the miniature felt horizon.",
                "audio_prompt": "Breezy high-altitude wind, soaring uplifting orchestral finale resolving softly.",
                "asset_names": ["Royal Blue Montgolfier Balloon", "Versailles Palace Courtyard"],
            },
        ]
    else:
        short_title = project["title"] if project["title"] != "Untitled Film" else premise[:48].strip().rstrip(".")
        title = short_title or "StoryCraft Short Film"
        characters = [
            {
                "name": "Protagonist",
                "description": "Young determined lead character wearing an ochre wool tunic, slate cloak, leather satchel, expressive dark stitched eyes, distinct silhouette (avoid generic archetypes).",
                "visual_prompt": f"Clean standalone character reference of the young protagonist in ochre wool tunic and slate cloak, {visual_style}, neutral studio backdrop, zero extra people.",
            },
            {
                "name": "Mentor Figure",
                "description": "Slender elderly scholar in deep forest-green brocade robes with brass astrolabe pendant and neatly trimmed silver beard (strictly no red robes or white fur trim).",
                "visual_prompt": f"Clean standalone character reference of a slender elderly scholar in forest-green brocade robes with brass pendant, {visual_style}, neutral backdrop, strictly no red clothing or Santa-like fur trim.",
            },
        ]
        props = [
            {
                "name": "Key Story Artifact",
                "description": "Intricately crafted signature object central to the story's turning point, brass and carved wood details, isolated and unoccupied.",
                "visual_prompt": f"Isolated hero prop reference of the central story artifact with brass and carved wood craft details, {visual_style}, clean neutral background, completely empty with zero people or hands.",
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
                "action_prompt": "[0-4s] Slow dolly-in across the miniature opening setting as lantern light flickers softly. [4-10s] The Protagonist steps into the foreground, pauses to examine the Key Story Artifact, and looks up with resolve.",
                "audio_prompt": "Gentle wind ambience, distant wooden chimes, soft storytelling cello.",
                "asset_names": ["Protagonist", "Key Story Artifact", "Opening Setting"],
            },
            {
                "title": "The Counsel & Turning Point",
                "beat_summary": "The Mentor reveals what is truly at stake and sends the Protagonist forward.",
                "narration_text": "Many believed the task impossible. Yet an attentive mentor saw something everyone else had overlooked.",
                "on_screen_text": "",
                "action_prompt": "[0-3s] The Mentor leans forward gesturing toward the Key Story Artifact resting on a wooden bench. [3-7s] The Protagonist reaches out, lifts the artifact deliberately, and tests its weight. [7-10s] The Mentor nods with a subtle knowing smile.",
                "audio_prompt": "Quiet room tone, subtle creak of wood, inquisitive pizzicato strings.",
                "asset_names": ["Protagonist", "Mentor Figure", "Key Story Artifact", "Opening Setting"],
            },
            {
                "title": "The Moment of Action",
                "beat_summary": "The Protagonist performs the decisive physical action in the Climactic Courtyard.",
                "narration_text": "Before every watching eye, the unlikely hero stepped forward—and accomplished what none could before.",
                "on_screen_text": "The Turning Point",
                "action_prompt": "[0-3s] The Protagonist plants both feet firmly in the Climactic Courtyard and grips the Key Story Artifact with both hands. [3-7s] With visible physical leverage and steady upward motion, the Protagonist completes the decisive action smoothly. [7-10s] Golden sunlight breaks across the courtyard as the Mentor watches warmly.",
                "audio_prompt": "Dramatic resonant percussion pulse, subtle gasp of wind, rising brass-and-string swell.",
                "asset_names": ["Protagonist", "Mentor Figure", "Key Story Artifact", "Climactic Courtyard"],
            },
            {
                "title": "A New Legend Begins",
                "beat_summary": "Closing panoramic beat celebrating the transformation.",
                "narration_text": "And in that single breathless instant, an ordinary day became a story remembered for generations.",
                "on_screen_text": "Fin",
                "action_prompt": "[0-5s] Slow upward crane shot pulling back from the Protagonist standing proudly in the golden Climactic Courtyard. [5-10s] Warm twilight mist drifts across the handcrafted miniature horizon.",
                "audio_prompt": "Warm triumphant orchestral theme resolving gently to a solo harp chord.",
                "asset_names": ["Protagonist", "Climactic Courtyard"],
            },
        ]

    return {
        "title": title,
        "style_bible": {
            "visual_style": visual_style,
            "color_palette": color_palette,
            "lighting": "Soft diffused studio key light with warm golden rim highlights and gentle miniature shadows",
            "camera_language": temporal_style,
            "temporal_style": temporal_style,
            "narrator_tone": narrator_tone,
            "style_key_prompt": (
                f"Visual style diorama establishing the look for '{title}': {visual_style}. "
                f"Color palette: {color_palette}. Soft golden studio lighting, rich surface texture, "
                "balanced 16:9 cinema composition, zero text or watermarks."
            ),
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
    """Generate a gentle playable WAV audio preview sized to realistic spoken duration."""
    words = len((narration_text or "").split())
    duration_sec = max(2.2, min(13.5, round(words / 2.2, 2) if words else 3.0))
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
