"""Default Pacing Templates and Failure-Prevention Rulebook derived from production failure logs."""

from __future__ import annotations

PACING_TEMPLATES = {
    "historical_mini_doc": {
        "id": "historical_mini_doc",
        "name": "Historical Mini-Doc",
        "description": "Crisp documentary beats with dated on-screen title cards, tactile dioramas, and measured storytelling.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 22,
        "opening_style": "Date & location title card establishing the protagonist in their everyday workshop or world.",
        "rhythm": "Setup -> Spark of Idea -> Prototype/Test -> Climactic Milestone -> Legacy Closing Shot",
    },
    "fable_legend": {
        "id": "fable_legend",
        "name": "Legend / Fable",
        "description": "Mythic storybook cadence with rich atmospheric transitions, dramatic reveals, and classic narration.",
        "scene_duration_target_sec": 9,
        "words_per_10s": 20,
        "opening_style": "Wide mythic establishing shot introducing the kingdom, dilemma, or ancient mystery.",
        "rhythm": "Once Upon a Time -> Inciting Mystery -> Failed Attempts -> Unlikely Hero Action -> Coronation/Legend",
    },
    "educational_explainer": {
        "id": "educational_explainer",
        "name": "Visual Explainer",
        "description": "Clear visual metaphors, clean callout labels, and friendly step-by-step momentum.",
        "scene_duration_target_sec": 8,
        "words_per_10s": 24,
        "opening_style": "Intriguing visual hook question paired with a clear focal object.",
        "rhythm": "Hook Question -> Core Mechanism -> Concrete Example -> Counterintuitive Twist -> Takeaway",
    },
    "brand_story": {
        "id": "brand_story",
        "name": "Craft & Brand Origin Story",
        "description": "Tactile handcrafted aesthetic showcasing craft, problem solved, and human emotional payoff.",
        "scene_duration_target_sec": 8,
        "words_per_10s": 20,
        "opening_style": "Close-up tactile texture of the craft before pulling out to the maker.",
        "rhythm": "Tactile Hook -> Everyday Friction -> Breakthrough Craft -> Customer Delight -> Signature End Card",
    },
}

DEFAULT_FAILURE_RULES = [
    {
        "category": "character",
        "symptom": "Wise old king / elder archetype collapses into Santa Claus",
        "rule_instruction": (
            "Never rely on vague archetypes ('wise old king', 'old wizard'). Always specify exact period silhouette, "
            "garment cut, fabric colors (avoid red-and-white fur trim), beard shape, crown or headgear material, "
            "and facial proportions."
        ),
    },
    {
        "category": "action",
        "symptom": "Character casually poses holding an object instead of performing the physical action",
        "rule_instruction": (
            "Choreograph key physical actions as explicit time-coded motion phases ([0-3s] approach & grip, "
            "[3-7s] physical effort & visible movement, [7-10s] clear completion & crowd/camera reaction). "
            "Never describe only the end state."
        ),
    },
    {
        "category": "prop",
        "symptom": "Hero prop reference (e.g., balloon basket, vehicle, throne) includes stray tiny people",
        "rule_instruction": (
            "Generate standalone prop and vehicle reference sheets strictly unoccupied ('completely empty interior/basket, "
            "zero people, zero silhouettes, clean studio framing') so ghost characters never bleed into unrelated scenes."
        ),
    },
    {
        "category": "composition",
        "symptom": "Video model ignores reference images or hallucinates unintended rapid scene cuts",
        "rule_instruction": (
            "Bind each uploaded reference image explicitly in natural language by its input order "
            "(first image = Style Key, subsequent images = named characters/props/location). "
            "State 'Single continuous unbroken shot with no unintended scene cuts' when continuity is needed."
        ),
    },
    {
        "category": "audio",
        "symptom": "In-video speech clashes with the locked studio narrator or shifts voice across clips",
        "rule_instruction": (
            "Keep video audio strictly to diegetic sound design, environmental ambience, and subtle score cues. "
            "Explicitly append 'No spoken dialogue. No voiceover narration.' so the locked Gemini TTS narrator track mixes cleanly."
        ),
    },
    {
        "category": "text",
        "symptom": "On-screen date or title text is misspelled, unreadable, or awkwardly placed",
        "rule_instruction": (
            "When a scene includes on-screen text (e.g., 'France, 1782'), quote the exact string verbatim, "
            "specify its placement and tactile typography matching the Style Key, and keep it to 1-5 short words."
        ),
    },
]
