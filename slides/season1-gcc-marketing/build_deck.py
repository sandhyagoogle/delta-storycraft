"""Build the 18-slide Season 1 GCC Creative Filmmaker Pitch Deck in the canonical
StoryCraft Cinema Dark style modeled on 16M0vrCK6HqPLQ0ifGb3RWvAB2LRAv5kL0OnpIFZL-FE.

Audience: Creative leaders, marketing storytellers, and movie makers.
Voice on canvas: Pure cinema & storytelling craft (zero tech jargon, zero code walls).
Episode lookbook (Slides 6–15): 100% uniform Split Lookbook layout across all 10 episodes
(01–10 watermark & 16:9 cinema still on left; pill, headline, The Story & Director's Craft on right).
Full Google Cloud stack & GCT publishing governance live in Speaker Notes."""

from __future__ import annotations

import json
from pathlib import Path

# Canonical StoryCraft Cinema Dark Palette
BG = "#0B0F19"
CARD = "#131A2A"
CARD_ALT = "#162033"
PILL_TEAL_BG = "#11282A"
PILL_CORAL_BG = "#2A161C"
WATERMARK = "#1E2940"

GOLD = "#F2B84B"
TEAL = "#3EC6B2"
CORAL = "#F06A6A"

TEXT_PRI = "#F5F7FA"
TEXT_BODY = "#D4DCE8"
TEXT_SUB = "#B8C2D4"
TEXT_MUTED = "#9BA6B8"
TEXT_DIM = "#7D8AA3"

FONT_HEAD = "Montserrat"
FONT_BODY = "Roboto"

EPISODES = [
    {
        "slide_id": "SLIDE_6",
        "num": "01",
        "kicker": "EPISODE 01 • THE SPARK",
        "headline": "From one spark\nto a five-minute\nmovie.",
        "card1_title": "THE STORY",
        "card1_body": "Take a single premise all\nthe way to a 30-scene film",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "STORY, LOOK & SCORE AS ONE",
        "caption": "Turning a quiet creative spark into living cinema",
        "image": "cinema_06_ep01_spark.jpg",
        "notes": (
            "EPISODE 1 (S1 E 01 • Week 1 • Tue, Jan 12 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e01_idea_to_video_pipeline.txt\n\n"
            "• THE STORY WE TELL: Most AI video stops at a pretty 6-second clip. In Episode 1 we open with a finished 5-minute film, "
            "then pull back the curtain on how a creator directs story, look, cast, voice, and music as one cohesive movie.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Vertex AI, Gemini, Imagen, Veo, Lyria, Cloud Run.\n"
            "• GCT PACKAGING (go/gct-youtube-publishing-guidelines): 10s hook + finished film in the first 40 seconds; "
            "minimal thumbnail via go/cloud-video-template; verified .srt captions."
        ),
    },
    {
        "slide_id": "SLIDE_7",
        "num": "02",
        "kicker": "EPISODE 02 • THE SCREENPLAY",
        "headline": "Every great film\nbegins on the\nstoryboard wall.",
        "card1_title": "THE STORY",
        "card1_body": "Shape one premise into\nthirty clear movie beats",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "ONE SHOT, ONE EMOTION",
        "caption": "Pacing emotion and visual rhythm beat by beat",
        "image": "cinema_07_ep02_storyboard.jpg",
        "notes": (
            "EPISODE 2 (S1 E 02 • Week 2 • Tue, Jan 19 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e02_story_blueprints_and_playbooks.txt\n\n"
            "• THE STORY WE TELL: Why vague prompts drift off-story — and how breaking an idea into a disciplined 30-scene storyboard "
            "(one clear job per shot) gives every frame emotional purpose and theatrical rhythm.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Vertex AI, Gemini structured story blueprints.\n"
            "• GCT PACKAGING: Lightboard + live studio walkthrough; verified .srt captions."
        ),
    },
    {
        "slide_id": "SLIDE_8",
        "num": "03",
        "kicker": "EPISODE 03 • CINEMATOGRAPHY",
        "headline": "One visual soul\nfrom first frame\nto final credits.",
        "card1_title": "THE STORY",
        "card1_body": "Hold lighting, lens & mood\nsteady across thirty scenes",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "LOCKED VISUAL SIGNATURE",
        "caption": "Three worlds united by one unmistakable color grade",
        "image": "cinema_08_ep03_palette.jpg",
        "notes": (
            "EPISODE 3 (S1 E 03 • Week 3 • Tue, Jan 26 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e03_visual_style_dna.txt\n\n"
            "• THE STORY WE TELL: How a cinematographer locks one unmistakable palette, film grain, and lighting mood across forests, city streets, "
            "and coastlines so thirty completely different shots feel born from the exact same camera.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Vertex AI, Imagen Master Style Key, Gemini Visual DNA extraction, Veo, Cloud Storage.\n"
            "• GCT PACKAGING: Before/after visual showcase; minimal thumbnail via go/cloud-video-template."
        ),
    },
    {
        "slide_id": "SLIDE_9",
        "num": "04",
        "kicker": "EPISODE 04 • CASTING THE HERO",
        "headline": "A face your\naudience knows\nin every cut.",
        "card1_title": "THE STORY",
        "card1_body": "Carry one memorable hero\nfrom close-up to wide shot",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "SAME SOUL, EVERY FRAME",
        "caption": "From intimate screen test straight onto location",
        "image": "cinema_09_ep04_casting.jpg",
        "notes": (
            "EPISODE 4 (S1 E 04 • Week 4 • Tue, Feb 2 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e04_consistent_cast_lock.txt\n\n"
            "• THE STORY WE TELL: Audiences bond with characters, not shifting faces. We show how to cast a hero with an intimate screen-test portrait "
            "first, then carry that exact face and wardrobe naturally into every scene of the movie.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Vertex AI, Imagen 2-image cast lock, Veo identity references, Cloud Storage."
        ),
    },
    {
        "slide_id": "SLIDE_10",
        "num": "05",
        "kicker": "EPISODE 05 • PRODUCTION DESIGN",
        "headline": "Build worlds\nthat feel real\nand lived-in.",
        "card1_title": "THE STORY",
        "card1_body": "Craft solid exterior streets\nand matching interior sets",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "GROUNDED MOVIE WORLDS",
        "caption": "Stepping seamlessly from twilight streets indoors",
        "image": "cinema_10_ep05_sets.jpg",
        "notes": (
            "EPISODE 5 (S1 E 05 • Week 5 • Tue, Feb 9 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e05_single_perspective_sets.txt\n\n"
            "• THE STORY WE TELL: Great production design anchors belief. We show how treating every exterior street and interior room as its own "
            "dedicated, unoccupied film set stops warping walls and keeps worlds solid as the camera moves.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Vertex AI, Imagen single-perspective set plates, Gemini QA, Veo world lock."
        ),
    },
    {
        "slide_id": "SLIDE_11",
        "num": "06",
        "kicker": "EPISODE 06 • VOICE & RHYTHM",
        "headline": "Let the voice\nset the tempo\nof the edit.",
        "card1_title": "THE STORY",
        "card1_body": "Cut every scene to the\nnatural breath of the narrator",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "VOICE LEADS THE CUT",
        "caption": "Picture breathing naturally with human narration",
        "image": "cinema_11_ep06_voice.jpg",
        "notes": (
            "EPISODE 6 (S1 E 06 • Week 6 • Tue, Feb 16 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e06_audio_first_narration.txt\n\n"
            "• THE STORY WE TELL: Nothing breaks movie immersion faster than a line cut off mid-breath. We flip the workflow — recording and timing "
            "the voice first so every picture cut breathes naturally with the storyteller.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Cloud Text-to-Speech draft rehearsal, studio human VO swap, Veo clip timing, auto-.srt captions."
        ),
    },
    {
        "slide_id": "SLIDE_12",
        "num": "07",
        "kicker": "EPISODE 07 • ORIGINAL SCORE",
        "headline": "Weave voice,\nfoley & score\ninto emotion.",
        "card1_title": "THE STORY",
        "card1_body": "Score unbroken cinema\nmusic layered with live foley",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "CINEMA SOUNDSCAPES",
        "caption": "An original film score that swells and bows to speech",
        "image": "cinema_12_ep07_score.jpg",
        "notes": (
            "EPISODE 7 (S1 E 07 • Week 7 • Tue, Feb 23 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e07_three_bus_sound_and_music.txt\n\n"
            "• THE STORY WE TELL: Half of cinema is what you hear. We compose a continuous original film score that never awkwardly restarts at scene cuts, "
            "layer living room-tone and foley beneath it, and gently duck the orchestra whenever the narrator speaks.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Vertex AI Lyria instrumental score, Veo ambient foley, 3-bus audio mix."
        ),
    },
    {
        "slide_id": "SLIDE_13",
        "num": "08",
        "kicker": "EPISODE 08 • CAMERA MOVEMENT",
        "headline": "Invisible cuts\nthat keep viewers\nin the dream.",
        "card1_title": "THE STORY",
        "card1_body": "Flow effortlessly from one\nshot into the next beat",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "FLUID MOTION CONTINUITY",
        "caption": "Carrying fluid camera movement across every cut",
        "image": "cinema_13_ep08_dolly.jpg",
        "notes": (
            "EPISODE 8 (S1 E 08 • Week 8 • Tue, Mar 2 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e08_start_frames_continuity.txt\n\n"
            "• THE STORY WE TELL: Great editing disappears. We show how bridging the sharpest final frame of Shot 1 straight into the opening frame of Shot 2 "
            "turns individual clips into unbroken, breathless cinematic sequences.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Vertex AI Veo start-frame chaining, Imagen master blocking plates, Gemini seam review."
        ),
    },
    {
        "slide_id": "SLIDE_14",
        "num": "09",
        "kicker": "EPISODE 09 • DIRECTOR'S EYE",
        "headline": "Catch every flaw\nbefore the lights\ngo down.",
        "card1_title": "THE STORY",
        "card1_body": "Spot continuity slips early\nand polish every frame",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "TASTE & CINEMA FINISH",
        "caption": "Inspecting continuity frame by frame before release",
        "image": "cinema_14_ep09_loupe.jpg",
        "notes": (
            "EPISODE 9 (S1 E 09 • Week 9 • Tue, Mar 9 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e09_vision_qa_guardrail_rulebooks.txt\n\n"
            "• THE STORY WE TELL: Every great studio relies on an eagle-eyed script supervisor. We show how an automated director's eye inspects every shot "
            "for continuity slips and heals glitches before final export.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Vertex AI Gemini vision review, bounded 1-retry auto-heal, compiled creative guardrail rulebook."
        ),
    },
    {
        "slide_id": "SLIDE_15",
        "num": "10",
        "kicker": "EPISODE 10 • PREMIERE NIGHT",
        "headline": "Bring the whole\nstudio to makers\neverywhere.",
        "card1_title": "THE STORY",
        "card1_body": "Share the finished studio\nwith creators across teams",
        "card2_title": "DIRECTOR'S CRAFT",
        "card2_body": "FROM SPARK TO PREMIERE",
        "caption": "Turning a solo vision into a shared creative studio",
        "image": "cinema_15_ep10_premiere.jpg",
        "notes": (
            "EPISODE 10 (S1 E 10 • Week 10 • Tue, Mar 16 • 5:00 Widescreen YouTube)\n"
            "Script: examples/scripts/season1/s1_e10_shipping_genmedia_cloud_run.txt\n\n"
            "• THE STORY WE TELL: Our season finale brings all ten chapters together — showing how a creative team takes this entire generative studio "
            "from one laptop to a fast, private, always-on creative workspace ready for collaborators everywhere.\n"
            "• UNDER THE HOOD (Google Cloud Stack): Cloud Run, Vertex AI, Cloud Storage, Secret Manager, Identity-Aware Proxy."
        ),
    },
]


def add_left_stripe_card(
    ops: list[dict],
    slide: str,
    x: float,
    y: float,
    w: float,
    h: float,
    stripe_color: str,
    fill: str,
    text: str,
    text_color: str = TEXT_PRI,
    font_size: float = 11.0,
    bold: bool = False,
):
    ops.extend([
        {"op": "add-shape", "slide": slide, "shape_type": "ROUND_RECTANGLE", "x": x, "y": y, "width": w, "height": h, "background_color": fill},
        {"op": "add-shape", "slide": slide, "shape_type": "RECTANGLE", "x": x, "y": y, "width": 4, "height": h, "background_color": stripe_color},
        {
            "op": "add-textbox", "slide": slide, "text": text,
            "x": x + 12, "y": y, "width": w - 18, "height": h,
            "font_size": font_size, "bold": bold, "color": text_color,
            "font_family": FONT_BODY, "content_alignment": "MIDDLE", "line_spacing": 130,
        },
    ])


def add_two_tier_stripe_card(
    ops: list[dict],
    slide: str,
    x: float,
    y: float,
    w: float,
    h: float,
    stripe_color: str,
    fill: str,
    title: str,
    body: str,
    title_color: str = TEXT_PRI,
    body_color: str = TEXT_BODY,
    title_size: float = 11.5,
    body_size: float = 10.5,
    title_height: float = 20,
):
    """Two clean stacked textboxes inside a left-striped card so typography hierarchy stays sharp."""
    ops.extend([
        {"op": "add-shape", "slide": slide, "shape_type": "ROUND_RECTANGLE", "x": x, "y": y, "width": w, "height": h, "background_color": fill},
        {"op": "add-shape", "slide": slide, "shape_type": "RECTANGLE", "x": x, "y": y, "width": 4, "height": h, "background_color": stripe_color},
        {
            "op": "add-textbox", "slide": slide, "text": title,
            "x": x + 12, "y": y + 8, "width": w - 18, "height": title_height,
            "font_size": title_size, "bold": True, "color": title_color,
            "font_family": FONT_HEAD,
        },
        {
            "op": "add-textbox", "slide": slide, "text": body,
            "x": x + 12, "y": y + 8 + title_height, "width": w - 18, "height": h - title_height - 12,
            "font_size": body_size, "bold": False, "color": body_color,
            "font_family": FONT_BODY, "line_spacing": 125,
        },
    ])


def build_uniform_episode_ops(sid: str, ep: dict) -> list[dict]:
    """Uniform Split Lookbook layout (Episode 08 style) for every episode slide:
    01–10 watermark & 16:9 cinema still on left (x=48); pill, 3-line headline, Gold bar,
    THE STORY & DIRECTOR'S CRAFT cards on right (x=448)."""
    ops: list[dict] = [
        {"op": "add-textbox", "slide": sid, "text": ep["num"], "x": 48, "y": 16, "width": 84, "height": 58, "font_size": 44, "bold": True, "color": WATERMARK, "font_family": FONT_HEAD, "alignment": "left"},
        {"op": "add-shape", "slide": sid, "shape_type": "ROUND_RECTANGLE", "x": 448, "y": 44, "width": 224, "height": 24, "background_color": PILL_TEAL_BG},
        {"op": "add-textbox", "slide": sid, "text": ep["kicker"], "x": 448, "y": 44, "width": 224, "height": 24, "font_size": 9.5, "bold": True, "color": TEAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
        {"op": "add-textbox", "slide": sid, "text": ep["headline"], "x": 448, "y": 80, "width": 224, "height": 96, "font_size": 20, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "line_spacing": 116},
        {"op": "add-shape", "slide": sid, "shape_type": "RECTANGLE", "x": 448, "y": 186, "width": 52, "height": 3.5, "background_color": GOLD},
        # Cinema still placed at x=48, y=96, w=384, h=216 (exact 16:9)
        {"op": "add-textbox", "slide": sid, "text": ep["caption"], "x": 48, "y": 322, "width": 384, "height": 22, "font_size": 10.5, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
    ]
    add_two_tier_stripe_card(ops, sid, 448, 204, 224, 64, TEAL, CARD, ep["card1_title"], ep["card1_body"], TEAL, TEXT_BODY, 9.5, 10.5, 16)
    add_two_tier_stripe_card(ops, sid, 448, 278, 224, 48, GOLD, CARD_ALT, ep["card2_title"], ep["card2_body"], GOLD, TEXT_PRI, 9.0, 10.5, 15)
    return ops


def build_operations() -> list[dict]:
    ops: list[dict] = []

    # ------------------------------------------------------------------
    # SLIDE 1 (p): COVER — Pure Cinema Director Soundstage
    # Full-bleed cover image inserted BEFORE this batch!
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "set-background", "slide": "p", "color": BG},
        {"op": "add-shape", "slide": "p", "shape_type": "RECTANGLE", "x": 50, "y": 82, "width": 48, "height": 4, "background_color": GOLD},
        {
            "op": "add-textbox", "slide": "p", "text": "GOOGLE CLOUD CONSULTING",
            "x": 50, "y": 96, "width": 250, "height": 20,
            "font_size": 10.5, "bold": True, "color": GOLD, "font_family": FONT_HEAD,
        },
        {
            "op": "add-textbox", "slide": "p", "text": "The Art of\nGenerative\nFilmmaking",
            "x": 46, "y": 122, "width": 254, "height": 134,
            "font_size": 31, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "line_spacing": 114,
        },
        {
            "op": "add-textbox", "slide": "p", "text": "10 Five-Minute Short Films\nWidescreen YouTube  •  Season 1",
            "x": 50, "y": 266, "width": 250, "height": 48,
            "font_size": 13, "color": TEXT_SUB, "font_family": FONT_BODY, "line_spacing": 140,
        },
        {
            "op": "add-textbox", "slide": "p", "text": "From one spark to premiere night",
            "x": 50, "y": 348, "width": 250, "height": 22,
            "font_size": 10.5, "italic": True, "color": TEXT_DIM, "font_family": FONT_BODY,
        },
        {
            "op": "set-notes", "slide": "p",
            "text": (
                "OPENING — Season 1: The Art of Generative Filmmaking (GCC Marketing Pitch)\n\n"
                "We have been building generative cinema tools that take a creator from a single spark of an idea to a complete, "
                "emotionally cohesive five-minute film in a few clicks. Today we're pitching Season 1: a 10-episode YouTube series "
                "for Google Cloud Tech showing filmmakers and creative builders how real storytelling craft — script, cinematography, "
                "casting, sets, voice, score, and editing — comes alive with Google Cloud's generative media models (Gemini, Imagen, Veo, Lyria)."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 2: THE UNTOLD STORY — GCC Publishes Zero Filmmaking Series Today
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_2"},
        {"op": "set-background", "slide": "SLIDE_2", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_2", "text": "THE UNTOLD STORY", "x": 48, "y": 34, "width": 280, "height": 20, "font_size": 11, "bold": True, "color": CORAL, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_2", "text": "Everyone shows tricks. Nobody teaches cinema.", "x": 48, "y": 58, "width": 624, "height": 46, "font_size": 21.5, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
    ])
    gap_cards = [
        ("0", "GCC Film Series", "No film series published yet", CORAL, 52),
        ("6 sec", "Typical AI Clip", "Fleeting stunts, never a story", GOLD, 44),
        ("5 min", "A Real Short Film", "Time to make audiences feel", TEAL, 44),
    ]
    for i, (stat, title, sub, col, fsz) in enumerate(gap_cards):
        cx = 48 + i * 215
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_2", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": 134, "width": 194, "height": 182, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_2", "shape_type": "RECTANGLE", "x": cx, "y": 134, "width": 194, "height": 4, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_2", "text": stat, "x": cx + 10, "y": 160, "width": 174, "height": 68, "font_size": fsz, "bold": True, "color": col, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
            {"op": "add-textbox", "slide": "SLIDE_2", "text": title, "x": cx + 10, "y": 236, "width": 174, "height": 28, "font_size": 14.5, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "alignment": "center"},
            {"op": "add-textbox", "slide": "SLIDE_2", "text": sub, "x": cx + 10, "y": 268, "width": 174, "height": 34, "font_size": 11.5, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        ])
    ops.extend([
        {"op": "add-textbox", "slide": "SLIDE_2", "text": "Creators don't want another party trick — they want to direct a movie", "x": 48, "y": 344, "width": 624, "height": 28, "font_size": 14, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        {
            "op": "set-notes", "slide": "SLIDE_2",
            "text": (
                "THE GAP TODAY — GCC DOES NOT PUBLISH THIS CONTENT YET\n\n"
                "Today, Google Cloud Consulting publishes ZERO recurring educational filmmaking series on YouTube. "
                "Meanwhile, feeds everywhere are flooded with 6-second visual stunts that fall apart the moment you try to tell a real story. "
                "There is a wide-open creative lane waiting for GCC to claim: teaching how to direct real, cohesive 5-minute films from first spark to final cut."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 3: WHY THIS STORY MATTERS FOR GCC
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_3"},
        {"op": "set-background", "slide": "SLIDE_3", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "ACT I", "x": 496, "y": 24, "width": 176, "height": 68, "font_size": 46, "bold": True, "color": WATERMARK, "font_family": FONT_HEAD, "alignment": "right"},
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "WHY GOOGLE CLOUD CONSULTING", "x": 48, "y": 34, "width": 420, "height": 20, "font_size": 10.5, "bold": True, "color": GOLD, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "Great stories win hearts.", "x": 48, "y": 60, "width": 480, "height": 46, "font_size": 31, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "Why GCC should champion the new craft of generative cinema.", "x": 48, "y": 110, "width": 540, "height": 28, "font_size": 14.5, "color": TEXT_MUTED, "font_family": FONT_BODY},
        {"op": "add-shape", "slide": "SLIDE_3", "shape_type": "RECTANGLE", "x": 48, "y": 154, "width": 110, "height": 3.5, "background_color": GOLD},
    ])
    why_cards = [
        ("PILLAR 01", "Creative Credibility", "Prove we don't just talk AI — we make films people feel.", GOLD),
        ("PILLAR 02", "Magnetic Audience", "Attract visionary brands & makers on YouTube.", TEAL),
        ("PILLAR 03", "Living Portfolio", "Every episode doubles as a timeless showcase of craft.", GOLD),
    ]
    for i, (tag, title, desc, col) in enumerate(why_cards):
        cx = 48 + i * 214
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_3", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": 190, "width": 196, "height": 122, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_3", "shape_type": "RECTANGLE", "x": cx, "y": 190, "width": 196, "height": 3.5, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_3", "text": tag, "x": cx + 14, "y": 204, "width": 168, "height": 16, "font_size": 9.5, "bold": True, "color": col, "font_family": FONT_HEAD},
            {"op": "add-textbox", "slide": "SLIDE_3", "text": title, "x": cx + 14, "y": 224, "width": 168, "height": 24, "font_size": 13.5, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
            {"op": "add-textbox", "slide": "SLIDE_3", "text": desc, "x": cx + 14, "y": 252, "width": 168, "height": 48, "font_size": 11, "color": TEXT_MUTED, "font_family": FONT_BODY, "line_spacing": 135},
        ])
    ops.extend([
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "When audiences fall in love with the film, they ask how it was made", "x": 48, "y": 344, "width": 624, "height": 26, "font_size": 13.5, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        {
            "op": "set-notes", "slide": "SLIDE_3",
            "text": (
                "STRATEGIC IMPERATIVE — WHY GCC MUST TELL THIS STORY\n\n"
                "1. Creative Credibility: Media executives, brands, and studios trust partners who actually make memorable work, not slide decks.\n"
                "2. Magnetic Audience: High-craft 5-minute YouTube films build organic love and bring enterprise creative leaders directly to GCC.\n"
                "3. Living Portfolio: Every episode pairs a captivating short film with our live interactive studio, creating evergreen brand & customer assets."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 4: THE 10-EPISODE STORY ARC — FOUR ACTS OF FILMMAKING
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_4"},
        {"op": "set-background", "slide": "SLIDE_4", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_4", "text": "SEASON 1  •  THE 10-EPISODE ARC", "x": 48, "y": 34, "width": 360, "height": 20, "font_size": 11, "bold": True, "color": TEAL, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_4", "text": "Ten films. Four acts of filmmaking.", "x": 48, "y": 58, "width": 624, "height": 46, "font_size": 28, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
    ])
    acts = [
        ("ACT 01", "The Script", "Sparking an idea &\nwriting for screen", "Weeks 1–2  •  E01–E02", GOLD),
        ("ACT 02", "The Look", "Signature palette,\ncasting & real sets", "Weeks 3–5  •  E03–E05", TEAL),
        ("ACT 03", "Sound & Cut", "Voice rhythm, film\nscore & fluid cuts", "Weeks 6–8  •  E06–E08", GOLD),
        ("ACT 04", "Premiere", "Director's eye &\nsharing the studio", "Weeks 9–10  •  E09–E10", TEAL),
    ]
    for i, (num, title, desc, wks, col) in enumerate(acts):
        cx = 48 + i * 162
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_4", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": 140, "width": 138, "height": 148, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_4", "shape_type": "RECTANGLE", "x": cx, "y": 140, "width": 138, "height": 4, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_4", "text": num, "x": cx + 8, "y": 156, "width": 122, "height": 24, "font_size": 13, "bold": True, "color": col, "font_family": FONT_HEAD, "alignment": "center"},
            {"op": "add-textbox", "slide": "SLIDE_4", "text": title, "x": cx + 6, "y": 186, "width": 126, "height": 26, "font_size": 14, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "alignment": "center"},
            {"op": "add-textbox", "slide": "SLIDE_4", "text": desc, "x": cx + 8, "y": 218, "width": 122, "height": 48, "font_size": 11, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center", "line_spacing": 135},
            {"op": "add-textbox", "slide": "SLIDE_4", "text": wks, "x": cx, "y": 294, "width": 138, "height": 22, "font_size": 9.5, "bold": True, "color": col, "font_family": FONT_HEAD, "alignment": "center"},
        ])
        if i < 3:
            ops.append({
                "op": "add-textbox", "slide": "SLIDE_4", "text": "→",
                "x": cx + 138, "y": 198, "width": 24, "height": 28,
                "font_size": 18, "bold": True, "color": col, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE",
            })
    ops.extend([
        {"op": "add-shape", "slide": "SLIDE_4", "shape_type": "ROUND_RECTANGLE", "x": 48, "y": 332, "width": 624, "height": 40, "background_color": CARD},
        {"op": "add-textbox", "slide": "SLIDE_4", "text": "Every Tuesday  •  5-Minute Widescreen Films  •  16:9 YouTube Only  •  Zero Shorts", "x": 48, "y": 332, "width": 624, "height": 40, "font_size": 12, "bold": True, "color": TEAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
        {
            "op": "set-notes", "slide": "SLIDE_4",
            "text": (
                "THE SEASON 1 PUBLISHING PLAN — FOUR FILMMAKING ACTS OVER 10 WEEKS\n\n"
                "• Cadence: Every Tuesday for 10 weeks (Jan 12 – Mar 16).\n"
                "• Format: 16:9 widescreen YouTube films ONLY, 5 minutes each (30 scenes) — zero Shorts. "
                "Five minutes gives every episode the room to tell a real visual story while sitting right in Google Cloud Tech's 5–7 min sweet spot."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 5: ALREADY ON SCREEN — FOUR LIVING STORIES
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_5"},
        {"op": "set-background", "slide": "SLIDE_5", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_5", "text": "ALREADY ON SCREEN  •  PROVEN TODAY", "x": 48, "y": 26, "width": 440, "height": 20, "font_size": 10.5, "bold": True, "color": TEAL, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_5", "text": "Four genres. Four living stories.", "x": 48, "y": 48, "width": 624, "height": 42, "font_size": 30, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
        # Left 4-film gallery inserted at x=48, y=106, w=368, h=207
        {"op": "add-textbox", "slide": "SLIDE_5", "text": "Habits  •  The Starlight Courier  •  Puerto Rico  •  Romeo & Juliet", "x": 48, "y": 324, "width": 368, "height": 24, "font_size": 10.5, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
    ])
    add_two_tier_stripe_card(ops, "SLIDE_5", 436, 106, 236, 62, TEAL, CARD, "Live Creative Studio", "Idea to finished movie in clicks", TEXT_PRI, TEXT_BODY, 12.0, 11.0, 22)
    add_two_tier_stripe_card(ops, "SLIDE_5", 436, 179, 236, 62, GOLD, CARD, "Four Complete Shorts", "Fable, fantasy, travel & drama", TEXT_PRI, TEXT_BODY, 12.0, 11.0, 22)
    add_two_tier_stripe_card(ops, "SLIDE_5", 436, 252, 236, 62, TEAL, CARD, "Ten Episodes Scripted", "Every beat paced for the screen", TEXT_PRI, TEXT_BODY, 12.0, 11.0, 22)
    ops.append({
        "op": "set-notes", "slide": "SLIDE_5",
        "text": (
            "ALREADY FILMED & PROVEN ACROSS FOUR GENRES\n\n"
            "• Try the live studio app: https://storycraft-rfgeza4v5q-uc.a.run.app/\n"
            "• Four finished films you can watch right now:\n"
            "  1. Habits (Modern visual fable): https://www.youtube.com/watch?v=snMX_FnV7wE\n"
            "  2. The Starlight Courier (Moonlit fantasy adventure): https://www.youtube.com/watch?v=K_lw3xGDx4c\n"
            "  3. Trip to Puerto Rico (Sun-drenched travelogue): https://www.youtube.com/watch?v=0oefBwW82hM\n"
            "  4. Romeo & Juliet (Candlelit period drama): https://youtu.be/APL4Kh9tj8I\n"
            "• All 10 Season 1 scripts are written and pre-loaded inside the studio calendar."
        ),
    })

    # ------------------------------------------------------------------
    # SLIDES 6–15: UNIFORM FILMMAKER'S LOOKBOOK (SPLIT LOOKBOOK TEMPLATE)
    # ------------------------------------------------------------------
    for ep in EPISODES:
        sid = ep["slide_id"]
        ops.append({"op": "add-slide", "layout": "BLANK", "id": sid})
        ops.append({"op": "set-background", "slide": sid, "color": BG})
        ops.extend(build_uniform_episode_ops(sid, ep))
        ops.append({"op": "set-notes", "slide": sid, "text": ep["notes"]})

    # ------------------------------------------------------------------
    # SLIDE 16: CRAFTED FOR YOUTUBE AUDIENCES — PUBLISHING BEST PRACTICES
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_16"},
        {"op": "set-background", "slide": "SLIDE_16", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_16", "text": "CRAFTED FOR YOUTUBE  •  PUBLISHING STANDARDS", "x": 48, "y": 24, "width": 624, "height": 18, "font_size": 10.5, "bold": True, "color": TEAL, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_16", "text": "Built for watch time, never ad copy.", "x": 48, "y": 46, "width": 624, "height": 42, "font_size": 29, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
    ])
    craft_cards = [
        ("01", "Pure Storytelling", "Real filmmaking craft — zero sales pitch", TEAL),
        ("02", "10-Second Hook", "Open with the finished film before the breakdown", GOLD),
        ("03", "Alive Every 3–5s", "Constant visual motion — never static slides", TEAL),
        ("04", "5-Minute Arc", "Tight theatrical pacing with zero filler", GOLD),
        ("05", "Clean Framing", "Pure widescreen cinema & accessible captions", TEAL),
        ("06", "Iconic Packaging", "Bold thumbnails & unified channel identity", GOLD),
    ]
    for idx, (tag, title, sub, col) in enumerate(craft_cards):
        col_i = idx % 3
        row_i = idx // 3
        cx = 48 + col_i * 214
        cy = 104 + row_i * 118
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_16", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": cy, "width": 196, "height": 102, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_16", "shape_type": "RECTANGLE", "x": cx, "y": cy, "width": 196, "height": 3.5, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_16", "text": tag, "x": cx + 14, "y": cy + 12, "width": 168, "height": 16, "font_size": 9.5, "bold": True, "color": col, "font_family": FONT_HEAD},
            {"op": "add-textbox", "slide": "SLIDE_16", "text": title, "x": cx + 14, "y": cy + 31, "width": 168, "height": 22, "font_size": 14, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
            {"op": "add-textbox", "slide": "SLIDE_16", "text": sub, "x": cx + 14, "y": cy + 56, "width": 168, "height": 36, "font_size": 11, "color": TEXT_MUTED, "font_family": FONT_BODY, "line_spacing": 130},
        ])
    ops.extend([
        {"op": "add-textbox", "slide": "SLIDE_16", "text": "Aligned with Google Cloud Tech publishing standards for Season 1", "x": 48, "y": 352, "width": 624, "height": 24, "font_size": 12.5, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        {
            "op": "set-notes", "slide": "SLIDE_16",
            "text": (
                "PUBLISHING BEST PRACTICES — FULL GCT COMPLIANCE (SCOPED TO SEASON 1)\n\n"
                "Every Season 1 episode follows go/gct-youtube-publishing-guidelines "
                "(https://docs.google.com/document/d/1BHuxqfmPfEMc3MnKD7yAB9G5OFVTc1obezkUkDDn8ew/edit?tab=t.0):\n"
                "1. Pure Educational Storytelling (DevByte / Demo / Lightboard) — zero advertorial or promo fluff.\n"
                "2. Strong 10s Hook + Finished Result First — viewers see the finished movie in seconds 0–40.\n"
                "3. Visual Motion Every 3–5s — clean widescreen visuals, browser URLs cropped out, zero bullet walls.\n"
                "4. 5:00 Tight Runtime — squarely inside GCT's 5–7 minute sweet spot.\n"
                "5. Official Naming & Accessibility — strict go/cloud-branding-list naming + verified .srt subtitles.\n"
                "6. Iconic Thumbnails — minimal-text thumbnails crafted with go/cloud-video-template."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 17: HUMAN-FIRST SOUND & VOICE — ADR STUDIO
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_17"},
        {"op": "set-background", "slide": "SLIDE_17", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_17", "text": "SOUND & VOICE  •  HUMAN-FIRST CRAFT", "x": 48, "y": 20, "width": 624, "height": 18, "font_size": 10.5, "bold": True, "color": GOLD, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_17", "text": "Rehearse fast with AI. Premiere with a human voice.", "x": 48, "y": 40, "width": 624, "height": 34, "font_size": 21.5, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
        {"op": "add-shape", "slide": "SLIDE_17", "shape_type": "ROUND_RECTANGLE", "x": 154, "y": 82, "width": 200, "height": 20, "background_color": PILL_CORAL_BG},
        {"op": "add-textbox", "slide": "SLIDE_17", "text": "TABLE READ  •  UNLISTED DRAFT", "x": 154, "y": 82, "width": 200, "height": 20, "font_size": 9.0, "bold": True, "color": CORAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
        {"op": "add-shape", "slide": "SLIDE_17", "shape_type": "ROUND_RECTANGLE", "x": 366, "y": 82, "width": 200, "height": 20, "background_color": PILL_TEAL_BG},
        {"op": "add-textbox", "slide": "SLIDE_17", "text": "FINAL MIX  •  PUBLIC PREMIERE", "x": 366, "y": 82, "width": 200, "height": 20, "font_size": 9.0, "bold": True, "color": TEAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
        # Centered ADR studio visual inserted at x=154, y=106, w=412, h=232
    ])
    add_left_stripe_card(ops, "SLIDE_17", 48, 348, 304, 40, CORAL, CARD, "Draft Track: Fast pacing checks for unlisted cuts", TEXT_BODY, 11.0, False)
    add_left_stripe_card(ops, "SLIDE_17", 368, 348, 304, 40, TEAL, CARD_ALT, "Premiere Cut: Warm studio human voiceover", TEXT_PRI, 11.0, True)
    ops.append({
        "op": "set-notes", "slide": "SLIDE_17",
        "text": (
            "AUDIO QUALITY & VOICE GOVERNANCE (GCT GUIDELINE #6)\n\n"
            "Just like Hollywood animation uses scratch tracks for early animatics and records human voice actors for release:\n"
            "• Table Read (Unlisted Rehearsal): Use fast AI voice drafts inside our studio to lock 5-minute rhythm and share private review cuts.\n"
            "• Final Mix (Public GCT Premiere): Swap in warm, studio-recorded human voiceover (quality mic, noise gate, light compression, -14 LUFS) "
            "— or obtain advance GCT channel-manager LGTM before any public release."
        ),
    })

    # ------------------------------------------------------------------
    # SLIDE 18: PARTNERSHIP ASK — ROLL CAMERA ON EPISODE 1
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_18"},
        {"op": "set-background", "slide": "SLIDE_18", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_18", "text": "NEXT STEPS  •  LET'S MAKE THIS TOGETHER", "x": 48, "y": 34, "width": 380, "height": 20, "font_size": 11, "bold": True, "color": GOLD, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_18", "text": "Let's roll camera on Episode 1.", "x": 48, "y": 58, "width": 624, "height": 46, "font_size": 33, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
    ])
    ask_cards = [
        ("01", "Greenlight Season 1", "Align on our 10-week YouTube slot", GOLD),
        ("02", "Cast the Voice", "Confirm studio narrator & channel flow", TEAL),
        ("03", "Roll Episode 1", "Story, lookbook & studio ready today", GOLD),
    ]
    for i, (num, title, sub, col) in enumerate(ask_cards):
        cx = 48 + i * 215
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_18", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": 134, "width": 194, "height": 162, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_18", "shape_type": "RECTANGLE", "x": cx, "y": 134, "width": 194, "height": 4, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_18", "text": num, "x": cx + 10, "y": 156, "width": 174, "height": 62, "font_size": 48, "bold": True, "color": col, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
            {"op": "add-textbox", "slide": "SLIDE_18", "text": title, "x": cx + 10, "y": 224, "width": 174, "height": 26, "font_size": 14, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "alignment": "center"},
            {"op": "add-textbox", "slide": "SLIDE_18", "text": sub, "x": cx + 10, "y": 254, "width": 174, "height": 30, "font_size": 11, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        ])
    ops.extend([
        {"op": "add-shape", "slide": "SLIDE_18", "shape_type": "RECTANGLE", "x": 290, "y": 324, "width": 140, "height": 3, "background_color": GOLD},
        {"op": "add-textbox", "slide": "SLIDE_18", "text": "Google Cloud Consulting  •  Season 1: The Art of Generative Filmmaking", "x": 48, "y": 342, "width": 624, "height": 28, "font_size": 13.5, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        {
            "op": "set-notes", "slide": "SLIDE_18",
            "text": (
                "THE PARTNERSHIP ASK FOR GCC MARKETING\n\n"
                "We are ready to roll immediately and would love your partnership on three simple next steps:\n"
                "1. Greenlight Season 1 & align on our 10-week widescreen YouTube release calendar.\n"
                "2. Confirm our studio narrator / voice recording workflow with the channel team.\n"
                "3. Roll camera on Episode 1 ('From One Spark to a Five-Minute Movie').\n\n"
                "Reference links:\n"
                "• Live Studio App: https://storycraft-rfgeza4v5q-uc.a.run.app/\n"
                "• Finished Films: Habits (snMX_FnV7wE), The Starlight Courier (K_lw3xGDx4c), Trip to Puerto Rico (0oefBwW82hM), Romeo & Juliet (APL4Kh9tj8I)\n"
                "• GCT Publishing Guidelines: https://docs.google.com/document/d/1BHuxqfmPfEMc3MnKD7yAB9G5OFVTc1obezkUkDDn8ew/edit?tab=t.0\n"
                "• Full Calendar & Scripts: examples/season1_publishing_calendar.md"
            ),
        },
    ])

    return ops


if __name__ == "__main__":
    out_path = Path("/Users/sandhyapatil/Documents/storycraft/slides/season1-gcc-marketing/batch_deck_cinema.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ops = build_operations()
    out_path.write_text(json.dumps(ops, indent=2), "utf-8")
    print(f"Wrote {len(ops)} uniform Filmmaker Cinema Dark batch operations to {out_path}")
