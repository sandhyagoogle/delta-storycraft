"""Default Pacing Templates and Failure-Prevention Rulebook derived from production failure logs."""

from __future__ import annotations

PACING_TEMPLATES = {
    "historical_mini_doc": {
        "id": "historical_mini_doc",
        "group": "Classic Formats",
        "name": "Historical Mini-Doc",
        "description": "Crisp documentary beats with dated on-screen title cards, tactile dioramas, and measured storytelling.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 22,
        "opening_style": "Date & location title card establishing the protagonist in their everyday workshop or world.",
        "rhythm": "Setup -> Spark of Idea -> Prototype/Test -> Climactic Milestone -> Legacy Closing Shot",
    },
    "fable_legend": {
        "id": "fable_legend",
        "group": "Classic Formats",
        "name": "Legend / Fable",
        "description": "Mythic storybook cadence with rich atmospheric transitions, dramatic reveals, and classic narration.",
        "scene_duration_target_sec": 9,
        "words_per_10s": 20,
        "opening_style": "Wide mythic establishing shot introducing the kingdom, dilemma, or ancient mystery.",
        "rhythm": "Once Upon a Time -> Inciting Mystery -> Failed Attempts -> Unlikely Hero Action -> Coronation/Legend",
    },
    "educational_explainer": {
        "id": "educational_explainer",
        "group": "Classic Formats",
        "name": "Visual Explainer",
        "description": "Clear visual metaphors, clean callout labels, and friendly step-by-step momentum.",
        "scene_duration_target_sec": 8,
        "words_per_10s": 24,
        "opening_style": "Intriguing visual hook question paired with a clear focal object.",
        "rhythm": "Hook Question -> Core Mechanism -> Concrete Example -> Counterintuitive Twist -> Takeaway",
    },
    "brand_story": {
        "id": "brand_story",
        "group": "Classic Formats",
        "name": "Craft & Brand Origin Story",
        "description": "Tactile handcrafted aesthetic showcasing craft, problem solved, and human emotional payoff.",
        "scene_duration_target_sec": 8,
        "words_per_10s": 20,
        "opening_style": "Close-up tactile texture of the craft before pulling out to the maker.",
        "rhythm": "Tactile Hook -> Everyday Friction -> Breakthrough Craft -> Customer Delight -> Signature End Card",
    },
    "science_fiction": {
        "id": "science_fiction",
        "group": "Cinema & Drama",
        "name": "Science Fiction Cinema",
        "description": "Cinematic speculative sci-fi with tactile futuristic engineering, orbital or planetary scale reveals, practical console lighting, and atmospheric synth-orchestral pacing.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 19,
        "opening_style": "Monumental wide scale reveal establishing the vessel, colony, or anomaly with motivated volumetric lighting.",
        "rhythm": "Scale Reveal -> Signal / Anomaly -> Tense Crew Decision -> High-Stakes Action Beat -> Horizon Discovery",
    },
    "microdrama_series": {
        "id": "microdrama_series",
        "group": "Cinema & Drama",
        "name": "Serialized Microdrama & Thrillers",
        "description": "High-tension dramatic short with physical micro-expression acting, motivated eye-line cuts, and sharp episode hooks.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 20,
        "opening_style": "Immediate 3-second dramatic tension hook grounded in tight eye-line framing.",
        "rhythm": "3s Tension Hook -> Suppressed Reaction -> First Reversal -> Emotional Crack -> Cliffhanger Reveal",
    },
    "craft_storybook": {
        "id": "craft_storybook",
        "group": "Animation & Illustrated Films",
        "name": "Handmade Felt & Paper Storybook",
        "description": "Full-frame handmade felt, paper cutout, or knit storybook world with constant collage motion and craft transitions.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 22,
        "opening_style": "Full-frame eye-level craft world assembling piece by piece with zero table/box borders.",
        "rhythm": "Craft Build-In -> Dilemma -> Attempt -> Turning Point -> Warm Storybook Resolution",
    },
    "painted_oil_film": {
        "id": "painted_oil_film",
        "group": "Animation & Illustrated Films",
        "name": "Hand-Painted Moving Oil Film",
        "description": "Loose gestural oil-and-gouache 2D brushwork with muted filmic palettes, atmospheric life, and restrained emotional beats.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 18,
        "opening_style": "Atmospheric painted establishing frame with living weather and unhurried camera drift.",
        "rhythm": "Painted Mood -> Quiet Inciting Moment -> Emotional Turn -> Visual Bridge -> Poetic Hold",
    },
    "anime_character_action": {
        "id": "anime_character_action",
        "group": "Animation & Illustrated Films",
        "name": "Anime Character Action Saga",
        "description": "Stylized cel-shaded anime action saga with 5-trait character DNA, mid-action hooks, weighted sakuga motion, and bridge-frame chaining.",
        "scene_duration_target_sec": 8,
        "words_per_10s": 19,
        "opening_style": "Mid-action 1-2 second physical hook launching straight into cel-shaded character movement.",
        "rhythm": "Mid-Action Hook -> Escalation & Motion Exchange -> Quiet Emotional Beat -> Climax & Meaning-Shift",
    },
    "comic_panel_storyboard": {
        "id": "comic_panel_storyboard",
        "group": "Animation & Illustrated Films",
        "name": "Comic & Graphic-Novel Motion",
        "description": "Ink-and-halftone graphic-novel motion sequence with rolling artist continuity, dramatic angle changes, and bold graphic SFX.",
        "scene_duration_target_sec": 8,
        "words_per_10s": 20,
        "opening_style": "Wide graphic-novel establishing frame cutting sharply into angled foreground action.",
        "rhythm": "Establishing Panel -> Dynamic Action Beat -> Tight Reaction Close-Up -> Splash Reveal",
    },
    "claymation_explainer": {
        "id": "claymation_explainer",
        "group": "Explainers & Documentaries",
        "name": "Stop-Motion Claymation Explainer",
        "description": "Misconception-first science or how-it-works explainer with tactile clay sets, everyday analogies, and crisp labels.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 24,
        "opening_style": "Common misconception challenged immediately with a bold tactile clay transformation.",
        "rhythm": "Misconception Hook -> Core Mechanism -> Everyday Analogy -> Payoff -> Bookend Echo",
    },
    "vox_collage_doc": {
        "id": "vox_collage_doc",
        "group": "Explainers & Documentaries",
        "name": "Vox Paper-Collage Documentary",
        "description": "Aged newsprint, halftone cut-outs, hand-drawn ink arrows, self-assembling 12fps frames, and bold keyword highlights.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 24,
        "opening_style": "Blank newsprint paper that rapidly constructs itself with sliding halftone cut-outs and ink arrows.",
        "rhythm": "Self-Assembling Question -> Visual Evidence -> Cause & Effect -> Crisp Data Twist -> Takeaway",
    },
    "faceless_2d_explainer": {
        "id": "faceless_2d_explainer",
        "group": "Explainers & Documentaries",
        "name": "2D Illustrated & Infographic Explainer",
        "description": "Fact-checked flat 2D vector or hand-drawn infographic card explainer with 10s modular blocks and a persistent anchor visual.",
        "scene_duration_target_sec": 10,
        "words_per_10s": 22,
        "opening_style": "Punchy <=8-word hook paired with a clean anchor illustration and bold counter/label.",
        "rhythm": "Punchy Hook -> Escalating Mechanism Blocks -> Counterintuitive Turn -> Payoff & Takeaway",
    },
    "beat_synced_brand_ad": {
        "id": "beat_synced_brand_ad",
        "group": "Brand & Product Promos",
        "name": "Beat-Synced Product & Brand Ad",
        "description": "Rhythmic sensory showcase with macro-to-wide shot contrast, locked hero product proportions, and crisp short copy.",
        "scene_duration_target_sec": 6,
        "words_per_10s": 18,
        "opening_style": "Tactile extreme macro texture hook snapping into kinetic craft reveal.",
        "rhythm": "Sensory Hook -> Craft Texture -> Human Experience -> Rhythmic Payoff -> Hero Product Lock",
    },
    "app_promo_remix": {
        "id": "app_promo_remix",
        "group": "Brand & Product Promos",
        "name": "App, UI & Product Launch Promo",
        "description": "Beat-synced software/UI showcase or product launch remix with crisp flat-screen transitions, zoom crops, and punchy typographic slams.",
        "scene_duration_target_sec": 6,
        "words_per_10s": 18,
        "opening_style": "Rapid teaser cut snapping on the drop into a crystal-clear hero UI or product reveal.",
        "rhythm": "Teaser Intro -> Hero Drop -> Focused Feature Crops -> Calm Break -> Comeback -> Brand End Card",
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
        "category": "character",
        "symptom": "Characters sharing a scene swap markers or display generic melodramatic emotion",
        "rule_instruction": (
            "When 2+ characters appear, give each an exclusive visual marker and state who touches key props. "
            "Direct emotions through physical micro-expressions (eyes, breath, jaw, posture) instead of abstract labels."
        ),
    },
    {
        "category": "action",
        "symptom": "Character casually poses holding an object instead of performing the physical action",
        "rule_instruction": (
            "Choreograph key physical actions as concrete ordered beats (Start frame -> step-by-step physical motion -> "
            "exact ending cue). One dominant physical action per shot; never describe only the end state."
        ),
    },
    {
        "category": "prop",
        "symptom": "Hero prop reference includes stray tiny people, or props duplicate / reset mid-shot",
        "rule_instruction": (
            "Generate standalone prop and garment references strictly unoccupied ('completely empty, zero people, "
            "zero silhouettes'). In video prompts, focus on one active hero prop and state its persistent object state."
        ),
    },
    {
        "category": "prop",
        "symptom": "Prop reference background bleeds into or confuses Step 4 video scenes",
        "rule_instruction": (
            "Render every standalone Step 3 prop reference isolated on a clean, seamless dark matte charcoal/black "
            "studio backdrop (with subtle soft rim light for dark objects and zero scenery, rooms, or bright white halos) "
            "so video generation extracts only the prop cleanly without background confusion."
        ),
    },
    {
        "category": "action",
        "symptom": "Resting props or set objects slide away on their own as a character approaches or the camera moves",
        "rule_instruction": (
            "Enforce rigid world-lock and causal physics: pin every untouched resting prop firmly to its contact surface "
            "so it stays completely stationary in world space during camera moves; characters either clear/lean over "
            "stationary props or visibly grasp and move them. Every object motion requires an explicit physical cause "
            "(direct character contact or environmental force such as wind)."
        ),
    },
    {
        "category": "composition",
        "symptom": "Sets look like miniature tabletop boxes, or complex camera moves warp hands/bodies",
        "rule_instruction": (
            "Frame sets eye-level edge-to-edge (never 'tabletop diorama' with box edges). Bind reference images in "
            "natural-language ordinal order and keep the camera simpler/locked-off whenever hand or body motion is complex."
        ),
    },
    {
        "category": "composition",
        "symptom": "Reference image combines two perspectives (e.g., exterior + cutaway interior, split-screen, or multi-angle turnaround)",
        "rule_instruction": (
            "Strict 1-image = 1-perspective rule: never draw cutaways, exterior+interior composites, split-screens, "
            "picture-in-picture insets, or multi-angle turnarounds in one reference image. When a story needs two "
            "views (such as a vehicle exterior AND its cabin interior), split them into two separate single-view assets."
        ),
    },
    {
        "category": "audio",
        "symptom": "Spoken dialogue swaps voices or a visible narrator appears unrequested in the video",
        "rule_instruction": (
            "Direct every speaking character in natural language matching their Step 3 acoustic voice profile with crisp turn-taking and lip-sync, "
            "keep narration strictly as an off-screen voiceover overlay (never render a visible narrator/host on screen), "
            "and keep speech-free visual beats strictly to chronological diegetic sound design."
        ),
    },
    {
        "category": "character",
        "symptom": "Vertex AI rejects a scene with 'prominent individuals' or 'prohibited_content' safety error",
        "rule_instruction": (
            "Design every character with ordinary, original, non-celebrity facial proportions (never resembling real "
            "actors, politicians, or public figures); replace blood, bruises, or graphic wounds with PG-13 scuffs, "
            "soot smudges, or rainwater; render children/minors and shadowy villains in clearly stylized illustration "
            "or atmospheric silhouettes rather than photorealistic close-up faces."
        ),
    },
    {
        "category": "character",
        "symptom": "Cast faces drift when animating a starting frame alone, or duplicate/cloned cast appear when cast references are sent with a starting frame",
        "rule_instruction": (
            "When animating a Starting Frame, Master Blocking Plate, or Cut-Anchor frame that already contains cast "
            "characters, keep strictly ONE identity reference per character and bind each explicitly as an "
            "IDENTITY-ONLY lookup sheet for the SAME already-present character in the frame (NEVER a new entrant); "
            "state an explicit single-instance headcount lock (ONLY ONE copy of each named character, zero clones "
            "or background lookalikes) and avoid entrance verbs for characters already on screen."
        ),
    },
    {
        "category": "text",
        "symptom": "On-screen labels drop words, misspell punctuation, or leak reference filenames",
        "rule_instruction": (
            "Limit AI-rendered on-screen text to 1-4 short punctuation-free words quoted verbatim matching the Style Key; "
            "never allow asset filenames or reference tags to appear on screen."
        ),
    },
]
