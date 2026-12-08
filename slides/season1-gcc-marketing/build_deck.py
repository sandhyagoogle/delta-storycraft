"""Build the 18-slide Season 1 GCC Marketing Pitch Deck in the canonical StoryCraft Cinema Dark style
modeled on 16M0vrCK6HqPLQ0ifGb3RWvAB2LRAv5kL0OnpIFZL-FE (StoryCraft — Product Overview)."""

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
        "mode": "showcase",
        "kicker": "S1 E 01  •  WEEK 1  •  DEVBYTE  •  5:00 YOUTUBE 16:9",
        "headline": "Build a 5-stage video pipeline with Gemini & Veo.",
        "stack": "Vertex AI  •  Gemini  •  Imagen  •  Veo  •  Lyria  •  Cloud Run",
        "thumb": "Thumb: 5 STAGES. ZERO DRIFT.",
        "caption": "5-stage architectural lightboard • 5:00 YouTube 16:9",
        "notes": (
            "EPISODE 1 (Week 1 • Tue, Jan 12 • DevByte • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e01_idea_to_video_pipeline.txt\n\n"
            "• 10s Hook: Why one-shot AI video breaks after 6 seconds — and how to build a 5-stage pipeline on Vertex AI.\n"
            "• Finished Demo First (0:20–0:40): Show a finished 5-minute consistent film before explaining code.\n"
            "• Official Stack: Gemini, Imagen, Veo, Cloud Text-to-Speech, Lyria, PyAV, Cloud Run.\n"
            "• Try-It-Yourself Challenge: Change one premise in the starter repo and generate a 3-scene Gemini JSON blueprint.\n"
            "• Thumbnail (go/cloud-video-template): '5 STAGES. ZERO DRIFT.'"
        ),
    },
    {
        "slide_id": "SLIDE_7",
        "num": "02",
        "mode": "split_right",
        "kicker": "S1 E 02 • WEEK 2 • LIGHTBOARD",
        "headline": "Stop drift with\nGemini JSON\nstoryboards.",
        "stack": "Vertex AI • Gemini\nStructured Outputs • Pydantic",
        "thumb": "JSON > RAW PROMPTS",
        "caption": "18pt dark-mode schema snapping into 10s beats",
        "notes": (
            "EPISODE 2 (Week 2 • Tue, Jan 19 • Lightboard + Demo • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e02_story_blueprints_and_playbooks.txt\n\n"
            "• 10s Hook: Replace essay prose prompts with strict Pydantic JSON storyboards in Gemini.\n"
            "• Core Craft: One Shot = One Job, explicit 5-asset scene budgets, server-side word caps, automatic .srt export.\n"
            "• Try-It-Yourself Challenge: Convert a 300-word blog section into a validated 6-scene Gemini JSON storyboard.\n"
            "• Thumbnail (go/cloud-video-template): 'JSON > RAW PROMPTS'"
        ),
    },
    {
        "slide_id": "SLIDE_8",
        "num": "03",
        "mode": "showcase",
        "kicker": "S1 E 03  •  WEEK 3  •  LIGHTBOARD + DEMO  •  5:00 YOUTUBE 16:9",
        "headline": "Lock visual style across 30 shots without fine-tuning.",
        "stack": "Vertex AI  •  Imagen  •  Gemini  •  Veo  •  Cloud Storage",
        "thumb": "Thumb: 1 KEY. 30 SHOTS.",
        "caption": "",
        "notes": (
            "EPISODE 3 (Week 3 • Tue, Jan 26 • Lightboard + Demo • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e03_visual_style_dna.txt\n\n"
            "• 10s Hook: Keep identical lighting, grain, and color across 30 shots with zero custom training.\n"
            "• Core Craft: Anchor 1 Master Style Key in Imagen, extract subject-free Visual DNA in Gemini, add anti-bleed guards, hash bundles in Cloud Storage.\n"
            "• Try-It-Yourself Challenge: Extract Visual DNA from 1 frame and render 3 distinct matching locations.\n"
            "• Thumbnail (go/cloud-video-template): '1 KEY. 30 SHOTS.'"
        ),
    },
    {
        "slide_id": "SLIDE_9",
        "num": "04",
        "mode": "split_left",
        "kicker": "S1 E 04 • WEEK 4 • DEMO",
        "headline": "Keep AI characters\nconsistent with\n2-image lock.",
        "stack": "Vertex AI • Imagen\nVeo • Gemini • Cloud Storage",
        "thumb": "SAME FACE. EVERY CUT.",
        "caption": "Neutral Portrait chained to Full-Body & scene shots",
        "notes": (
            "EPISODE 4 (Week 4 • Tue, Feb 2 • Demo + DevByte • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e04_consistent_cast_lock.txt\n\n"
            "• 10s Hook: Stop character faces and wardrobes from morphing between cuts with a 2-image lock.\n"
            "• Core Craft: Lock high-res face on a neutral Portrait first, derive chained Full-Body plate, ban 4-panel turnaround sheets, enforce identity-only Veo guards.\n"
            "• Try-It-Yourself Challenge: Define 1 original character spec, generate portrait in Imagen, chain full-body.\n"
            "• Thumbnail (go/cloud-video-template): 'SAME FACE. EVERY CUT.'"
        ),
    },
    {
        "slide_id": "SLIDE_10",
        "num": "05",
        "mode": "showcase",
        "kicker": "S1 E 05  •  WEEK 5  •  DEMO + LIGHTBOARD  •  5:00 YOUTUBE 16:9",
        "headline": "Fix background glitches with single-view set locking.",
        "stack": "Vertex AI  •  Imagen  •  Gemini  •  Veo  •  Cloud Storage",
        "thumb": "Thumb: 1 IMAGE = 1 VIEW",
        "caption": "",
        "notes": (
            "EPISODE 5 (Week 5 • Tue, Feb 9 • Demo + Lightboard • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e05_single_perspective_sets.txt\n\n"
            "• 10s Hook: Eliminate warping walls, cutaways, and ghost passengers with the 1-Image = 1-Perspective rule.\n"
            "• Core Craft: Pre-split exterior/interior set IDs, unoccupied set/prop discipline, view-aware Gemini QA (1-retry cap), Veo Rigid World-Lock.\n"
            "• Try-It-Yourself Challenge: Split 1 building prompt into exterior + interior plates and audit with Gemini.\n"
            "• Thumbnail (go/cloud-video-template): '1 IMAGE = 1 VIEW'"
        ),
    },
    {
        "slide_id": "SLIDE_11",
        "num": "06",
        "mode": "split_right",
        "kicker": "S1 E 06 • WEEK 6 • DEVBYTE",
        "headline": "Sync narration\nwithout drift\n(audio-first).",
        "stack": "Cloud Text-to-Speech • Gemini\nVeo • Cloud Storage",
        "thumb": "AUDIO FIRST. ZERO CUTOFF.",
        "caption": "Measured WAV duration sizing every Veo clip & .srt",
        "notes": (
            "EPISODE 6 (Week 6 • Tue, Feb 16 • DevByte + Demo • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e06_audio_first_narration.txt\n\n"
            "• 10s Hook: Flip the pipeline — measure narration WAV milliseconds first before sizing every Veo clip.\n"
            "• Core Craft: Exact Python WAV framing, Cloud Text-to-Speech rapid drafts, studio human voiceover swap (noise gate + compression), -14 LUFS, auto-.srt captions.\n"
            "• Try-It-Yourself Challenge: Measure a 15-word WAV in Python and output Veo clip length + .srt block.\n"
            "• Thumbnail (go/cloud-video-template): 'AUDIO FIRST. ZERO CUTOFF.'"
        ),
    },
    {
        "slide_id": "SLIDE_12",
        "num": "07",
        "mode": "showcase",
        "kicker": "S1 E 07  •  WEEK 7  •  DEMO + DEVBYTE  •  5:00 YOUTUBE 16:9",
        "headline": "Mix voice, foley & Lyria music cleanly in Python.",
        "stack": "Vertex AI  •  Lyria  •  Veo  •  PyAV  •  Cloud Storage",
        "thumb": "Thumb: 3 AUDIO BUSES",
        "caption": "",
        "notes": (
            "EPISODE 7 (Week 7 • Tue, Feb 23 • Demo + DevByte • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e07_three_bus_sound_and_music.txt\n\n"
            "• 10s Hook: Stop background music from restarting on every cut with 3 independent float32 audio buses.\n"
            "• Core Craft: Continuous instrumental Lyria bed with equal-power crossfades, music-free Veo Bus 1 foley, 80ms/400ms NumPy sidechain ducking, streaming PyAV AAC.\n"
            "• Try-It-Yourself Challenge: Run our 30-line NumPy ducker on a voice WAV + Lyria stem.\n"
            "• Thumbnail (go/cloud-video-template): '3 AUDIO BUSES'"
        ),
    },
    {
        "slide_id": "SLIDE_13",
        "num": "08",
        "mode": "split_left",
        "kicker": "S1 E 08 • WEEK 8 • LIGHTBOARD",
        "headline": "Multi-shot cuts\nwith start\nframes.",
        "stack": "Vertex AI • Veo\nImagen • Gemini • PyAV",
        "thumb": "SEAMLESS AI CUTS",
        "caption": "Sharp Shot 1 tail frame bridging cleanly into Shot 2",
        "notes": (
            "EPISODE 8 (Week 8 • Tue, Mar 2 • Lightboard + Demo • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e08_start_frames_continuity.txt\n\n"
            "• 10s Hook: Turn disconnected clips into seamless 30-second sequences using start-frame chaining in Veo.\n"
            "• Core Craft: Separate Scenes vs Shots, Master Blocking Plates, Laplacian tail-frame sharpness in PyAV, Veo start frames, drop duplicate frame 0, Gemini seam QA.\n"
            "• Try-It-Yourself Challenge: Extract sharpest tail frame from Clip 1 and seed Clip 2 in Veo.\n"
            "• Thumbnail (go/cloud-video-template): 'SEAMLESS AI CUTS'"
        ),
    },
    {
        "slide_id": "SLIDE_14",
        "num": "09",
        "mode": "showcase",
        "kicker": "S1 E 09  •  WEEK 9  •  DEVBYTE + DEMO  •  5:00 YOUTUBE 16:9",
        "headline": "Auto-heal AI video glitches with Gemini Vision QA.",
        "stack": "Vertex AI  •  Gemini  •  Imagen  •  Veo  •  Cloud Logging",
        "thumb": "Thumb: AUTO-HEAL AI VIDEO",
        "caption": "",
        "notes": (
            "EPISODE 9 (Week 9 • Tue, Mar 9 • DevByte + Demo • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e09_vision_qa_guardrail_rulebooks.txt\n\n"
            "• 10s Hook: Stop fixing the same AI glitch twice with Gemini Flash QA and a compiled Guardrail Rulebook.\n"
            "• Core Craft: Strict boolean Vision QA schemas, 4-keyframe Veo audit, 1-retry auto-heal circuit breaker, distilling bugs into positive rules.\n"
            "• Try-It-Yourself Challenge: Write a 20-line Gemini Flash QA checker with 3 booleans and test 2 images.\n"
            "• Thumbnail (go/cloud-video-template): 'AUTO-HEAL AI VIDEO'"
        ),
    },
    {
        "slide_id": "SLIDE_15",
        "num": "10",
        "mode": "split_right",
        "kicker": "S1 E 10 • WEEK 10 • DEVBYTE",
        "headline": "Deploy secure\nGenVideo on\nCloud Run.",
        "stack": "Cloud Run • Vertex AI • Cloud Storage\nSecret Manager • Identity-Aware Proxy",
        "thumb": "DEPLOY GENVIDEO",
        "caption": "Keyless IAM, Cloud Storage & flat-RAM streaming",
        "notes": (
            "EPISODE 10 (Week 10 • Tue, Mar 16 • DevByte + Demo • 5:00 / 30 scenes)\n"
            "Script: examples/scripts/season1/s1_e10_shipping_genmedia_cloud_run.txt\n\n"
            "• 10s Hook: Ship a secure multi-user generative video pipeline on Cloud Run backed by Vertex AI & Cloud Storage.\n"
            "• Core Craft: Slim non-root PyAV container, flat-RAM muxing, --no-cpu-throttling + SSE, keyless IAM, Secret Manager, Identity-Aware Proxy tenant isolation, Cloud Run Jobs.\n"
            "• Try-It-Yourself Challenge: Containerize our FastAPI + PyAV starter and deploy to Cloud Run with keyless IAM.\n"
            "• Thumbnail (go/cloud-video-template): 'DEPLOY GENVIDEO'"
        ),
    },
]


def add_left_stripe_card(ops: list[dict], slide: str, x: float, y: float, w: float, h: float, stripe_color: str, fill: str, text: str, text_color: str = TEXT_PRI, font_size: float = 11.0, bold: bool = False):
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


def build_operations() -> list[dict]:
    ops: list[dict] = []

    # ------------------------------------------------------------------
    # SLIDE 1 (p): COVER — Exact StoryCraft Cover DNA (ref_01_cover)
    # Full-bleed cover image inserted BEFORE this batch!
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "set-background", "slide": "p", "color": BG},
        {"op": "add-shape", "slide": "p", "shape_type": "RECTANGLE", "x": 50, "y": 84, "width": 48, "height": 4, "background_color": GOLD},
        {
            "op": "add-textbox", "slide": "p", "text": "GOOGLE CLOUD CONSULTING",
            "x": 50, "y": 98, "width": 235, "height": 22,
            "font_size": 10.5, "bold": True, "color": GOLD, "font_family": FONT_HEAD,
        },
        {
            "op": "add-textbox", "slide": "p", "text": "Building with\nGenerative\nMedia",
            "x": 46, "y": 124, "width": 236, "height": 132,
            "font_size": 31, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "line_spacing": 114,
        },
        {
            "op": "add-textbox", "slide": "p", "text": "10 Developer Deep Dives\nYouTube Long-Form  •  5 Min",
            "x": 50, "y": 264, "width": 235, "height": 48,
            "font_size": 13.5, "color": TEXT_SUB, "font_family": FONT_BODY, "line_spacing": 140,
        },
        {
            "op": "add-textbox", "slide": "p", "text": "Season 1 Plan  •  Google Vertex AI",
            "x": 50, "y": 346, "width": 235, "height": 24,
            "font_size": 10.5, "color": TEXT_DIM, "font_family": FONT_BODY,
        },
        {
            "op": "set-notes", "slide": "p",
            "text": (
                "WELCOME & VISION — Season 1: Building with Generative Media (GCC Marketing Pitch)\n\n"
                "We have been building real generative video products on Google Cloud — turning an idea into a complete multi-scene film in a few clicks. "
                "Today we're pitching Season 1: a 10-episode, 5-minute developer education series for Google Cloud Tech YouTube teaching builders "
                "how to architect production generative video pipelines with Gemini, Imagen, Veo, Lyria, and Cloud Run."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 2: THE CONTENT GAP TODAY — Exact ref_02_problem 3-Card Stat DNA
    # Shows clearly that GCC does NOT publish such content today
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_2"},
        {"op": "set-background", "slide": "SLIDE_2", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_2", "text": "THE GAP TODAY", "x": 48, "y": 34, "width": 260, "height": 20, "font_size": 11, "bold": True, "color": CORAL, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_2", "text": "GCC publishes zero GenMedia series.", "x": 48, "y": 58, "width": 624, "height": 46, "font_size": 31, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
    ])
    gap_cards = [
        ("0", "GCC Video Series", "Zero practitioner builds today", CORAL, 52),
        ("6 sec", "Typical Demo Clip", "Market sees hype, not pipelines", GOLD, 44),
        ("Open", "GCT YouTube Lane", "Unclaimed authority for GCC", TEAL, 44),
    ]
    for i, (stat, title, sub, col, fsz) in enumerate(gap_cards):
        cx = 48 + i * 215
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_2", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": 134, "width": 194, "height": 182, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_2", "shape_type": "RECTANGLE", "x": cx, "y": 134, "width": 194, "height": 4, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_2", "text": stat, "x": cx + 10, "y": 160, "width": 174, "height": 68, "font_size": fsz, "bold": True, "color": col, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
            {"op": "add-textbox", "slide": "SLIDE_2", "text": title, "x": cx + 10, "y": 236, "width": 174, "height": 28, "font_size": 15, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "alignment": "center"},
            {"op": "add-textbox", "slide": "SLIDE_2", "text": sub, "x": cx + 10, "y": 268, "width": 174, "height": 34, "font_size": 12, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        ])
    ops.extend([
        {"op": "add-textbox", "slide": "SLIDE_2", "text": "Developers want real architecture — not another glossy prompt clip", "x": 48, "y": 344, "width": 624, "height": 28, "font_size": 14, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        {
            "op": "set-notes", "slide": "SLIDE_2",
            "text": (
                "THE GAP TODAY: GCC DOES NOT PUBLISH THIS CONTENT\n\n"
                "Today, Google Cloud Consulting publishes ZERO recurring, practitioner-led educational video series showing developers how to build "
                "production generative video pipelines end-to-end. Customers and engineers searching YouTube find 6-second one-shot demos or high-level announcements — "
                "not real architectural walkthroughs of multi-scene continuity, style locking, audio-first timing, Vision QA, and Cloud Run deployment. "
                "This is a completely open category lane for GCC to claim on Google Cloud Tech YouTube."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 3: WHY GOOGLE CLOUD CONSULTING MUST DO THIS — Exact ref_10_divider DNA
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_3"},
        {"op": "set-background", "slide": "SLIDE_3", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "GCC", "x": 516, "y": 24, "width": 156, "height": 68, "font_size": 48, "bold": True, "color": WATERMARK, "font_family": FONT_HEAD, "alignment": "right"},
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "STRATEGIC IMPERATIVE  •  WHY GOOGLE CLOUD CONSULTING", "x": 48, "y": 34, "width": 460, "height": 20, "font_size": 10.5, "bold": True, "color": GOLD, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "Builders trust builders.", "x": 48, "y": 60, "width": 480, "height": 46, "font_size": 34, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "Why GCC should own hands-on GenMedia developer education on YouTube.", "x": 48, "y": 110, "width": 540, "height": 28, "font_size": 14.5, "color": TEXT_MUTED, "font_family": FONT_BODY},
        {"op": "add-shape", "slide": "SLIDE_3", "shape_type": "RECTANGLE", "x": 48, "y": 154, "width": 110, "height": 3.5, "background_color": GOLD},
    ])
    why_cards = [
        ("PILLAR 01", "Technical Authority", "Prove GCC ships production GenMedia — not just slideware.", GOLD),
        ("PILLAR 02", "Organic Demand", "Pull enterprise CTOs & Vertex AI buyers directly from YouTube.", TEAL),
        ("PILLAR 03", "Reusable IP", "Runnable code + live studio demo every episode for field reuse.", GOLD),
    ]
    for i, (tag, title, desc, col) in enumerate(why_cards):
        cx = 48 + i * 214
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_3", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": 190, "width": 196, "height": 122, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_3", "shape_type": "RECTANGLE", "x": cx, "y": 190, "width": 196, "height": 3.5, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_3", "text": tag, "x": cx + 14, "y": 204, "width": 168, "height": 16, "font_size": 9.5, "bold": True, "color": col, "font_family": FONT_HEAD},
            {"op": "add-textbox", "slide": "SLIDE_3", "text": title, "x": cx + 14, "y": 224, "width": 168, "height": 24, "font_size": 14, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
            {"op": "add-textbox", "slide": "SLIDE_3", "text": desc, "x": cx + 14, "y": 252, "width": 168, "height": 48, "font_size": 11, "color": TEXT_MUTED, "font_family": FONT_BODY, "line_spacing": 135},
        ])
    ops.extend([
        {"op": "add-textbox", "slide": "SLIDE_3", "text": "Showing real systems in public builds trust before the first customer meeting", "x": 48, "y": 344, "width": 624, "height": 26, "font_size": 13.5, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        {
            "op": "set-notes", "slide": "SLIDE_3",
            "text": (
                "WHY THIS IS STRATEGICALLY IMPORTANT FOR GOOGLE CLOUD CONSULTING\n\n"
                "1. Technical Authority: Enterprise CTOs and media executives choose consulting partners who prove hands-on engineering mastery in public, "
                "not just in RFP decks. Showing how GCC solves hard problems like style locking, 2-image character consistency, and Cloud Run scaling builds instant credibility.\n"
                "2. Organic Demand: High-value 5-minute developer tutorials compound organically on YouTube and drive warm, qualified Vertex AI consulting conversations.\n"
                "3. Reusable IP: Every episode ships runnable Python patterns and points to our live reference studio, doubling as evergreen customer workshops and field enablement."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 4: OVERARCHING SEASON 1 PLAN — Exact ref_04_solution 4-Track DNA
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_4"},
        {"op": "set-background", "slide": "SLIDE_4", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_4", "text": "OVERARCHING SEASON 1 PLAN", "x": 48, "y": 34, "width": 320, "height": 20, "font_size": 11, "bold": True, "color": TEAL, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_4", "text": "Ten episodes. Four tracks. YouTube only.", "x": 48, "y": 58, "width": 624, "height": 46, "font_size": 26, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
    ])
    tracks = [
        ("01", "Foundations", "5-stage pipeline &\nJSON blueprints", "Weeks 1–2  •  E01–E02", GOLD),
        ("02", "Visuals & Cast", "Style DNA, 2-image\nlock & clean sets", "Weeks 3–5  •  E03–E05", TEAL),
        ("03", "Audio & Motion", "Audio-first, Lyria\nmix & seamless cuts", "Weeks 6–8  •  E06–E08", GOLD),
        ("04", "Cloud Scale", "Vision QA & secure\nCloud Run deploy", "Weeks 9–10  •  E09–E10", TEAL),
    ]
    for i, (num, title, desc, wks, col) in enumerate(tracks):
        cx = 48 + i * 162
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_4", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": 140, "width": 138, "height": 148, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_4", "shape_type": "RECTANGLE", "x": cx, "y": 140, "width": 138, "height": 4, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_4", "text": num, "x": cx + 8, "y": 156, "width": 122, "height": 26, "font_size": 18, "bold": True, "color": col, "font_family": FONT_HEAD, "alignment": "center"},
            {"op": "add-textbox", "slide": "SLIDE_4", "text": title, "x": cx + 6, "y": 188, "width": 126, "height": 26, "font_size": 13, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "alignment": "center"},
            {"op": "add-textbox", "slide": "SLIDE_4", "text": desc, "x": cx + 8, "y": 220, "width": 122, "height": 48, "font_size": 11, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center", "line_spacing": 135},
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
        {"op": "add-textbox", "slide": "SLIDE_4", "text": "Weekly Tuesday Cadence  •  5:00 Runtime Each  •  16:9 YouTube Only  •  Zero Shorts", "x": 48, "y": 332, "width": 624, "height": 40, "font_size": 12.5, "bold": True, "color": TEAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
        {
            "op": "set-notes", "slide": "SLIDE_4",
            "text": (
                "OVERARCHING SEASON 1 PUBLISHING PLAN & CADENCE\n\n"
                "• Cadence: 10 consecutive weeks, 1 flagship YouTube video every Tuesday (Jan 12 – Mar 16).\n"
                "• Deliberate Format Focus: 16:9 YouTube long-form ONLY — 5:00 runtime (30 structured 10s scenes), zero Shorts.\n"
                "• 5 minutes hits Google Cloud Tech's 5–7 minute sweet spot where developers genuinely learn real engineering."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 5: ALREADY BUILT — LIVE PROOF (Dark Cinema Split + Left-Striped Cards)
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_5"},
        {"op": "set-background", "slide": "SLIDE_5", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_5", "text": "EXECUTION DE-RISKED  •  PROVEN TODAY", "x": 48, "y": 26, "width": 440, "height": 20, "font_size": 10.5, "bold": True, "color": TEAL, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_5", "text": "Already built. Already running.", "x": 48, "y": 48, "width": 624, "height": 42, "font_size": 30, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
        # Left dark proof collage inserted at x=48, y=106, w=368, h=207
        {"op": "add-textbox", "slide": "SLIDE_5", "text": "Prototype styles: Habits • Starlight Courier • Puerto Rico • Romeo & Juliet", "x": 48, "y": 324, "width": 368, "height": 24, "font_size": 10, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
    ])
    add_left_stripe_card(ops, "SLIDE_5", 436, 106, 236, 62, TEAL, CARD, "Live Cloud Run Studio\nWorking reference app live", TEXT_PRI, 11.5, True)
    add_left_stripe_card(ops, "SLIDE_5", 436, 179, 236, 62, GOLD, CARD, "4 Shipped Prototypes\nStyle, cast & score proven", TEXT_PRI, 11.5, True)
    add_left_stripe_card(ops, "SLIDE_5", 436, 252, 236, 62, TEAL, CARD, "10 Scripts Written\n300 scenes to GCT standards", TEXT_PRI, 11.5, True)
    ops.append({
        "op": "set-notes", "slide": "SLIDE_5",
        "text": (
            "EXECUTION IS ALREADY DE-RISKED\n\n"
            "• Live Cloud Run Reference App: https://storycraft-rfgeza4v5q-uc.a.run.app/\n"
            "• 4 Reference Prototype Videos already published:\n"
            "  1. Habits: https://www.youtube.com/watch?v=snMX_FnV7wE\n"
            "  2. The Starlight Courier: https://www.youtube.com/watch?v=K_lw3xGDx4c\n"
            "  3. Trip to Puerto Rico: https://www.youtube.com/watch?v=0oefBwW82hM\n"
            "  4. Romeo & Juliet: https://youtu.be/APL4Kh9tj8I\n"
            "• All 10 Season 1 scripts (30 scenes / 5:00 each) are written, audited, and pre-loaded inside the app's Season 1 Calendar."
        ),
    })

    # ------------------------------------------------------------------
    # SLIDES 6–15: ONE VISUAL SLIDE PER EPISODE (S1 E 01 – S1 E 10)
    # 100% #0B0F19 Cinema Dark rotating Showcase (ref_11) & Split-Watermark
    # ------------------------------------------------------------------
    for ep in EPISODES:
        sid = ep["slide_id"]
        ops.append({"op": "add-slide", "layout": "BLANK", "id": sid})
        ops.append({"op": "set-background", "slide": sid, "color": BG})

        if ep["mode"] == "showcase":
            # Exact ref_11_visual DNA: Gold kicker, 22pt headline, tinted teal top pill, centered 16:9 image, twin left-striped bars
            ops.extend([
                {"op": "add-textbox", "slide": sid, "text": ep["kicker"], "x": 48, "y": 20, "width": 624, "height": 18, "font_size": 10.5, "bold": True, "color": GOLD, "font_family": FONT_HEAD},
                {"op": "add-textbox", "slide": sid, "text": ep["headline"], "x": 48, "y": 40, "width": 624, "height": 34, "font_size": 21.5, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
                {"op": "add-shape", "slide": sid, "shape_type": "ROUND_RECTANGLE", "x": 154, "y": 82, "width": 412, "height": 20, "background_color": PILL_TEAL_BG},
                {"op": "add-textbox", "slide": sid, "text": "✓  VISUAL PREVIEW  •  WHAT THE VIDEO LOOKS LIKE", "x": 154, "y": 82, "width": 412, "height": 20, "font_size": 9.5, "bold": True, "color": TEAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
                # Image inserted centered at x=154, y=106, w=412, h=232 (exact 16:9)
            ])
            add_left_stripe_card(ops, sid, 48, 348, 362, 40, GOLD, CARD, ep["stack"], TEXT_BODY, 11.0, False)
            add_left_stripe_card(ops, sid, 422, 348, 250, 40, TEAL, CARD_ALT, ep["thumb"], TEXT_PRI, 11.0, True)
            ops.append({"op": "set-notes", "slide": sid, "text": ep["notes"]})

        else:
            # Split-Watermark Cinema Layout (split_right: image right x=288; split_left: image left x=48)
            img_right = ep["mode"] == "split_right"
            tx = 48 if img_right else 448
            ix = 288 if img_right else 48
            wx = 602 if img_right else 48  # subtle watermark in outer corner opposite text or top corner
            # Actually put subtle watermark above the image side for clean balance!
            wm_x = 588 if img_right else 48
            ops.extend([
                {"op": "add-textbox", "slide": sid, "text": ep["num"], "x": wm_x, "y": 16, "width": 84, "height": 58, "font_size": 44, "bold": True, "color": WATERMARK, "font_family": FONT_HEAD, "alignment": "right" if img_right else "left"},
                {"op": "add-shape", "slide": sid, "shape_type": "ROUND_RECTANGLE", "x": tx, "y": 44, "width": 224, "height": 24, "background_color": PILL_TEAL_BG},
                {"op": "add-textbox", "slide": sid, "text": ep["kicker"], "x": tx, "y": 44, "width": 224, "height": 24, "font_size": 9.5, "bold": True, "color": TEAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
                {"op": "add-textbox", "slide": sid, "text": ep["headline"], "x": tx, "y": 80, "width": 224, "height": 98, "font_size": 21, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "line_spacing": 116},
                {"op": "add-shape", "slide": sid, "shape_type": "RECTANGLE", "x": tx, "y": 186, "width": 52, "height": 3.5, "background_color": GOLD},
                # Image inserted at x=ix, y=96, w=384, h=216 (exact 16:9)
                {"op": "add-textbox", "slide": sid, "text": ep["caption"], "x": ix, "y": 322, "width": 384, "height": 22, "font_size": 10.5, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
            ])
            add_left_stripe_card(ops, sid, tx, 204, 224, 62, TEAL, CARD, ep["stack"], TEXT_BODY, 11.0, False)
            add_left_stripe_card(ops, sid, tx, 276, 224, 48, GOLD, CARD_ALT, f"THUMBNAIL\n{ep['thumb']}", GOLD, 10.0, True)
            ops.append({"op": "set-notes", "slide": sid, "text": ep["notes"]})

    # ------------------------------------------------------------------
    # SLIDE 16: BUILT TO GCT PUBLISHING BEST PRACTICES — Dark 3x2 Rounded Card Grid
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_16"},
        {"op": "set-background", "slide": "SLIDE_16", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_16", "text": "PUBLISHING GOVERNANCE  •  GO/GCT-YOUTUBE-PUBLISHING-GUIDELINES", "x": 48, "y": 24, "width": 624, "height": 18, "font_size": 10, "bold": True, "color": TEAL, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_16", "text": "Engineered for GCT YouTube standards.", "x": 48, "y": 46, "width": 624, "height": 42, "font_size": 29, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
    ])
    gct_cards = [
        ("RULE 01", "Zero Advertorial", "DevByte, Demo & Lightboard only", TEAL),
        ("RULE 02", "10s Hook & Demo", "Outcome in 10s • finished result first", GOLD),
        ("RULE 03", "3–5s Visual Motion", "18pt dark code • cropped browser URLs", TEAL),
        ("RULE 04", "5:00 Tight Pacing", "Inside GCT 5–7 min sweet spot", GOLD),
        ("RULE 05", "Official Naming", "Strict go/cloud-branding-list compliance", TEAL),
        ("RULE 06", ".SRT + Templates", "Verified captions • go/cloud-video-template", GOLD),
    ]
    for idx, (tag, title, sub, col) in enumerate(gct_cards):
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
        {"op": "add-textbox", "slide": "SLIDE_16", "text": "Scoped strictly to Season 1 GCC YouTube episodes  •  Verified via automated CI checks", "x": 48, "y": 352, "width": 624, "height": 24, "font_size": 12, "italic": True, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        {
            "op": "set-notes", "slide": "SLIDE_16",
            "text": (
                "ADHERING TO GOOGLE CLOUD TECH (GCT) PUBLISHING BEST PRACTICES\n\n"
                "Every single Season 1 script adheres strictly to go/gct-youtube-publishing-guidelines "
                "(https://docs.google.com/document/d/1BHuxqfmPfEMc3MnKD7yAB9G5OFVTc1obezkUkDDn8ew/edit?tab=t.0) — scoped strictly to Season 1:\n"
                "1. Educational Only: DevByte, Demo, and Lightboard formats — zero marketing, advertorial, or animation-story rejection risk.\n"
                "2. Strong 10s Hook + Finished Demo First: Immediate developer outcome in seconds 0–10, finished output shown by second 40.\n"
                "3. Movement Every 3–5s + Clean Visuals: 18pt dark-mode modular code, browser URLs cropped out, zero bullet walls.\n"
                "4. Tight 5:00 Pacing: Dead center in GCT's 5–7 minute sweet spot with zero filler or dead air.\n"
                "5. Official Public Product Names (go/cloud-branding-list): Zero internal codenames or unapproved abbreviations.\n"
                "6. Accessibility & Packaging: Verified script-derived .srt subtitles + minimal-text thumbnails via go/cloud-video-template."
            ),
        },
    ])

    # ------------------------------------------------------------------
    # SLIDE 17: AUDIO QUALITY & AI VOICE GOVERNANCE — Exact ref_11_visual Contrast DNA
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_17"},
        {"op": "set-background", "slide": "SLIDE_17", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_17", "text": "GCT GUIDELINE #6  •  AUDIO QUALITY & VOICE GOVERNANCE", "x": 48, "y": 20, "width": 624, "height": 18, "font_size": 10.5, "bold": True, "color": GOLD, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_17", "text": "AI drafts fast. Human voice ships public.", "x": 48, "y": 40, "width": 624, "height": 34, "font_size": 23, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
        {"op": "add-shape", "slide": "SLIDE_17", "shape_type": "ROUND_RECTANGLE", "x": 154, "y": 82, "width": 200, "height": 20, "background_color": PILL_CORAL_BG},
        {"op": "add-textbox", "slide": "SLIDE_17", "text": "⚡ STAGE A  •  UNLISTED DRAFT", "x": 154, "y": 82, "width": 200, "height": 20, "font_size": 9.5, "bold": True, "color": CORAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
        {"op": "add-shape", "slide": "SLIDE_17", "shape_type": "ROUND_RECTANGLE", "x": 366, "y": 82, "width": 200, "height": 20, "background_color": PILL_TEAL_BG},
        {"op": "add-textbox", "slide": "SLIDE_17", "text": "✓ STAGE B  •  PUBLIC GCT", "x": 366, "y": 82, "width": 200, "height": 20, "font_size": 9.5, "bold": True, "color": TEAL, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
        # Centered audio gate visual inserted at x=154, y=106, w=412, h=232
    ])
    add_left_stripe_card(ops, "SLIDE_17", 48, 348, 304, 40, CORAL, CARD, "Fast TTS timing & review  •  Unlisted only", TEXT_BODY, 11.0, False)
    add_left_stripe_card(ops, "SLIDE_17", 368, 348, 304, 40, TEAL, CARD_ALT, "Studio human VO (or advance GCT LGTM)", TEXT_PRI, 11.0, True)
    ops.append({
        "op": "set-notes", "slide": "SLIDE_17",
        "text": (
            "AUDIO QUALITY & AI VOICE GOVERNANCE (GCT GUIDELINE #6)\n\n"
            "Per GCT YouTube Publishing Guidelines, audio quality is non-negotiable and AI voices are NOT approved for public GCT publishing "
            "without explicit advance LGTM from the channel manager (unlisted content is OK).\n\n"
            "• Stage A (Unlisted Prototype): Use fast text-to-speech inside our reference studio to lock exact 5-minute pacing and share unlisted review drafts.\n"
            "• Stage B (Public GCT Release): Replace draft audio in Stage 4 with clean studio-recorded human voiceover (good mic, noise gate, light compression, -14 LUFS) — "
            "or obtain explicit advance GCT channel-manager LGTM before publishing."
        ),
    })

    # ------------------------------------------------------------------
    # SLIDE 18: PARTNERSHIP ASK & NEXT STEPS — Exact ref_60_impact Closer DNA
    # ------------------------------------------------------------------
    ops.extend([
        {"op": "add-slide", "layout": "BLANK", "id": "SLIDE_18"},
        {"op": "set-background", "slide": "SLIDE_18", "color": BG},
        {"op": "add-textbox", "slide": "SLIDE_18", "text": "NEXT STEPS  •  PARTNERSHIP ASK", "x": 48, "y": 34, "width": 320, "height": 20, "font_size": 11, "bold": True, "color": GOLD, "font_family": FONT_HEAD},
        {"op": "add-textbox", "slide": "SLIDE_18", "text": "Let's launch Episode 1 together.", "x": 48, "y": 58, "width": 624, "height": 46, "font_size": 34, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD},
    ])
    ask_cards = [
        ("01", "Approve Calendar", "10-week GCT YouTube slot", GOLD),
        ("02", "Confirm Voice", "Human VO or channel LGTM", TEAL),
        ("03", "Pilot S1 E 01", "Script & demo ready today", GOLD),
    ]
    for i, (num, title, sub, col) in enumerate(ask_cards):
        cx = 48 + i * 215
        ops.extend([
            {"op": "add-shape", "slide": "SLIDE_18", "shape_type": "ROUND_RECTANGLE", "x": cx, "y": 134, "width": 194, "height": 162, "background_color": CARD},
            {"op": "add-shape", "slide": "SLIDE_18", "shape_type": "RECTANGLE", "x": cx, "y": 134, "width": 194, "height": 4, "background_color": col},
            {"op": "add-textbox", "slide": "SLIDE_18", "text": num, "x": cx + 10, "y": 156, "width": 174, "height": 62, "font_size": 48, "bold": True, "color": col, "font_family": FONT_HEAD, "alignment": "center", "content_alignment": "MIDDLE"},
            {"op": "add-textbox", "slide": "SLIDE_18", "text": title, "x": cx + 10, "y": 224, "width": 174, "height": 26, "font_size": 15, "bold": True, "color": TEXT_PRI, "font_family": FONT_HEAD, "alignment": "center"},
            {"op": "add-textbox", "slide": "SLIDE_18", "text": sub, "x": cx + 10, "y": 254, "width": 174, "height": 28, "font_size": 11.5, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        ])
    ops.extend([
        {"op": "add-shape", "slide": "SLIDE_18", "shape_type": "RECTANGLE", "x": 290, "y": 324, "width": 140, "height": 3, "background_color": GOLD},
        {"op": "add-textbox", "slide": "SLIDE_18", "text": "Google Cloud Consulting  •  Season 1: Building with Generative Media", "x": 48, "y": 342, "width": 624, "height": 28, "font_size": 14, "color": TEXT_MUTED, "font_family": FONT_BODY, "alignment": "center"},
        {
            "op": "set-notes", "slide": "SLIDE_18",
            "text": (
                "THE ASK FOR GOOGLE CLOUD CONSULTING MARKETING\n\n"
                "We're ready to kick off Season 1 immediately and need three crisp decisions:\n"
                "1. Align on the 10-week YouTube publishing calendar & target Google Cloud Tech channel slot.\n"
                "2. Confirm voice path (studio human voiceover recording vs. advance channel-manager LGTM).\n"
                "3. Greenlight S1 E 01 ('Build a 5-Stage Generative Video Pipeline with Gemini & Veo') as our pilot episode.\n\n"
                "Links for follow-up:\n"
                "• Live Reference Studio: https://storycraft-rfgeza4v5q-uc.a.run.app/\n"
                "• Prototype Videos: Habits (snMX_FnV7wE), The Starlight Courier (K_lw3xGDx4c), Trip to Puerto Rico (0oefBwW82hM), Romeo & Juliet (APL4Kh9tj8I)\n"
                "• GCT Guidelines: https://docs.google.com/document/d/1BHuxqfmPfEMc3MnKD7yAB9G5OFVTc1obezkUkDDn8ew/edit?tab=t.0\n"
                "• Full Calendar & 10 Scripts: examples/season1_publishing_calendar.md"
            ),
        },
    ])

    return ops


if __name__ == "__main__":
    out_path = Path("/Users/sandhyapatil/Documents/storycraft/slides/season1-gcc-marketing/batch_deck.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ops = build_operations()
    out_path.write_text(json.dumps(ops, indent=2), "utf-8")
    print(f"Wrote {len(ops)} StoryCraft Cinema Dark batch operations to {out_path}")
