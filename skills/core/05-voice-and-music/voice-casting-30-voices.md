---
name: narrator-voice-casting
kind: core
stage: "Step 1, Step 2 & Step 3 — Story-Matched Narrator & Character Voice Casting"
models:
  - gemini-4-hydrogen
  - gemini-3.8-flash-tts
description: "Use whenever planning a story blueprint, suggesting Step 2 Audio Style, or casting Step 3 Character Persona voices so StoryCraft selects the ideal voice from all 30 official Gemini 3.8 Flash TTS studio voices and writes clean SpeechMetadata performance direction separate from non-vocal soundscape cues."
source: "StoryCraft Director Craft — Full 30-Voice Gemini 3.8 Flash TTS Casting Guide"
---

# Story-Matched Narrator & Character Voice Casting

## When to Use
Use this skill automatically during Step 1 Blueprint planning, Step 2 `Suggest from Story` / `Refine` Audio setup, and Step 3 Character Persona voice casting to choose the ideal voice from all **30 official `gemini-3.8-flash-tts` studio voices** and write story-informed vocal delivery direction.

## Complete 30-Voice Studio Casting Roster (Select Exactly One Exact Name)
- **Warm, Gentle & Storybook Voices**:
  - `Sulafat` (Female, warm, mid pitch) — Cozy storybook narrators, nurturing mentors, heartfelt tales.
  - `Vindemiatrix` (Female, gentle, mid pitch) — Bedtime stories, soothing emotional arcs, lullaby cadence.
  - `Achernar` (Female, soft, high pitch) — Gentle fairytales, delicate characters, tender narration.
  - `Aoede` (Female, breezy, mid pitch) — Lyrical fables, painted oil films, Ghibli-like pastoral wonder.
  - `Kore` (Female, firm, mid pitch) — Confident expressive storytellers, family adventures, clear heroines.
  - `Achird` (Male, friendly, mid pitch) — Warm youthful/noble leads, earnest protagonists, approachable narrators.
  - `Algieba` (Male, smooth, mid-low pitch) — Relaxed smooth storytelling, calm documentary guides.
- **Authoritative, Epic & Documentary Voices**:
  - `Orus` (Male, firm, mid-low pitch) — Classic wizarding fantasy, timeless epics, grounded heroes.
  - `Charon` (Male, informative, lower pitch) — Historical mini-docs, ancient mysteries, solemn lore.
  - `Gacrux` (Female, mature, mid-low pitch) — Wise elders, prestige documentaries, weighty drama.
  - `Algenib` (Male, gravelly, low pitch) — Weathered mentors, noir detectives, rugged legends.
  - `Alnilam` (Male, firm, mid-low pitch) — Commanding leaders, architectural narratives, sci-fi authority.
  - `Sadaltager` (Male, knowledgeable, mid-low pitch) — Scholars, museum documentaries, technical deep dives.
  - `Rasalgethi` (Male, informative, mid pitch) — Structured journalism, science breakdowns, essays.
- **Crisp, Modern & Tech/Explainer Voices**:
  - `Leda` (Female, youthful, mid-high pitch) — Modern cloud/tech explainers, Vox visual essays, sleek product demos.
  - `Erinome` (Female, clear, mid pitch) — Educational science explainers, crisp articulate guides.
  - `Iapetus` (Male, clear, mid-low pitch) — Developer tutorials, software architecture demos, clean modern narration.
  - `Despina` (Female, smooth, mid pitch) — Polished brand films, refined modern storytelling.
  - `Schedar` (Male, even, mid pitch) — Steady neutral walkthroughs, calm step-by-step explainers.
- **Energetic, Playful & Dramatic Character Voices**:
  - `Puck` (Male, upbeat, mid pitch) — Whimsical comedies, playful claymation, witty sidekicks.
  - `Fenrir` (Male, excitable, mid-low pitch) — High-stakes anime action, intense thrillers, dramatic trailers.
  - `Enceladus` (Male, breathy, mid-low pitch) — Intimate suspense, whispered tension, moody noir cinema.
  - `Autonoe` (Female, bright, high pitch) — Curious explorers, spirited youth, bright animated protagonists.
  - `Zephyr` (Female, bright, mid-high pitch) — Airy nature wonders, cheerful travel, crisp lifestyle spots.
  - `Laomedeia` (Female, upbeat, mid-high pitch) — Energetic promos, lively social spots.
  - `Pulcherrima` (Male, forward, mid pitch) — Bold trailers, assertive protagonists, punchy ads.
  - `Sadachbia` (Male, lively, mid pitch) — Dynamic adventures, animated banter, upbeat guides.
  - `Callirrhoe` (Female, easy-going, mid pitch) — Natural conversational narration, slice-of-life.
  - `Umbriel` (Male, easy-going, mid-low pitch) — Laid-back characters, warm travel stories, understated humor.
  - `Zubenelgenubi` (Male, casual, mid-low pitch) — Relatable everyday characters, conversational indie films.

## Rules for Step 2 Narrator & Step 3 Character Voices
- **Story-Specific Vocal Delivery Direction (`narrator_tone` / `voice_performance`)**:
  - Write a vivid, concise 1-sentence vocal performance direction tailored to the story or character (age, warmth, cadence, emotion — e.g., `"Youthful noble lead; earnest, warm, slightly breathless tenor"`).
  - Always pass delivery direction strictly via `SpeechMetadata(style=...)` — NEVER prepend it to spoken dialogue text so it is never read aloud.
- **Character Persona Voice Casting (Step 3)**:
  - For every named character in a blueprint, cast a distinct `suggested_voice` from the 30-voice roster matching their age, gender, and personality, plus a concise `voice_performance` and a short `sample_dialogue` audition line (`<= 120` chars).
- **Separate Non-Vocal Soundscape (`audio_style`) & Off-Screen Narrator Rule**:
  - Write `audio_style` strictly as non-vocal musical instrumentation and environmental soundscape cues (zero narrator/voiceover words).
  - The narrator is strictly an **off-screen voiceover overlay** (default Bus 2 Separate Studio TTS, or optional plain-English off-screen voiceover in Native Omni mode) and NEVER appears visually as a character on screen (do not invent a `"Storyteller Host"` or `"Narrator"` character unless explicitly requested).
- **Respect Explicit Overrides**:
  - Always suggest a tailored voice, while preserving any voice explicitly selected by the creator.
