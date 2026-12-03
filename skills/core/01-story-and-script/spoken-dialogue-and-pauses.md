---
name: spoken-dialogue-performance
kind: core
stage: "Step 1, Step 2 & Step 4 — Spoken Dialogue, Expressive Voiceover & Vocal Micro-Expression Craft"
models:
  - gemini-4-hydrogen
  - gemini-3.8-flash-tts
  - gemini-2.5-pro-tts
  - gemini-omni-1.2-flash
description: "Use whenever writing or refining Step 1/Step 4 off-screen narration, per-scene vocal delivery directions, or on-screen @Voice character dialogue so every spoken line sounds emotionally human—using breath units, subtext, strategic silence, vocal quiver/breaks, and empirically verified Gemini TTS angle-bracket vocal tags (<short pause>, <breath>, <sigh>, <gasp>, <whispering>) instead of flat literary prose."
source: "Deep Screenwriting & Audio Drama Research (Mamet, McKee, Documentary Breath-Unit Craft, Audio Drama Micro-Expressions) + Live Vertex AI Empirical Verification (gemini-3.8-flash-tts & gemini-2.5-pro-tts)"
---

# Spoken Dialogue, Expressive Voiceover & Vocal Micro-Expression Craft

## When to Use
Use this skill whenever authoring or rewriting:
- Step 1 Blueprint `narration_text`, `narration_delivery`, and on-screen `@Voice` character dialogue inside `action_prompt`.
- Step 2 Audio Style delivery direction and voice audition copy.
- Step 4 scene narration edits, narration tightening (`tighten_scene_narration`), and dialogue shot revisions.

## Core Philosophy: Write for the Ear & Lungs, Never for the Eye
Audio carries more emotional weight than visuals alone—audiences forgive minor visual imperfections when the voice feels alive, vulnerable, and human, yet reject photorealistic visuals immediately when the voice sounds like flat textbook prose.

### 1. Kill Literary "Eye-Writing" — Use Breath Units & Cadence Contrast
- **Never stack long periodic literary clauses**: A reader's eye can scan a 22-word sentence with three prepositional phrases; a listener's ear hears robotic exposition.
  - **Bad (Flat Literary Prose)**:
    > `"Deep in the Kepler system, Listening Station Helios-9 drifts in silent vigil above a pale, forgotten world."`
  - **Good (Spoken Cinematic Voiceover)**:
    > `"Out past Kepler... <short pause> Helios-Nine drifts alone. <sigh> Silent. Forgotten. Watching a pale world below."`
    > *Delivery (`narration_delivery`)*: `"Hushed, awe-struck close-mic documentary narrator with a faint weary tremor, slow unhurried breath"`
- **Write in Breath Units (3–9 Spoken Words per Phrase)**: Break thoughts into natural lung-sized phrases separated by periods, ellipses (`...`), em-dashes (`—`), and intentional pauses.
- **Contrast Staccato vs. Legato Rhythm**:
  - Use **staccato fragments** (1–4 words) for dread, grief, urgency, or gravity: `"No ships in. <short pause> No signal out."`
  - Use **legato phrasing** for wonder, nostalgia, seduction, or calm reflection.
- **Never Narrate What the Eyes Already See**: If the video already shows a station drifting above a planet or a man opening a door, narration MUST add **time, memory, stakes, inner weight, or ironic counterpoint**—never an inventory of pixels.
- **Speak Like Humans (Contractions, Natural Phrasing, Idiolects)**: Use natural contractions (`it's`, `don't`, `we're`, `couldn't`) and give each character a distinct verbal rhythm (clipped technical fragments vs. hesitant questions vs. quiet understatement) so a listener knows who is speaking with their eyes closed.

### 2. Verbal Action & Subtext (Every Line Does Something)
- **Dialogue Is Action, Not Information**: Characters do not speak to explain plot facts to the audience—they speak to *plead, warn, deflect, hide fear, test loyalty, or steady themselves*.
- **Subtext Beats On-the-Nose Emotion**: Never have a character announce *"I am terrified"* or *"I am angry at you."* Let the emotion leak through broken rhythm, mid-sentence self-interruptions (`—`), trailing uncertainty (`...`), and vocal tension while the literal words stay restrained.
  - **Bad (On-the-Nose Exposition)**: `"I cannot believe the signal is real; it must be an interference anomaly in our receiver."`
  - **Good (Subtext + Physical Micro-Break)**: `"Wait... that's not static."` (beat, breath catch) `"Tell me you hear it too."`

### 3. Two-Channel Expressive Direction for Studio TTS (`gemini-3.8-flash-tts` & `gemini-2.5-pro-tts`)
Combine **sustained vocal texture** (`narration_delivery` → `SpeechMetadata(style=...)`) with **point-in-time inline vocal events** (`narration_text` angle-bracket tags).

#### Channel A — Sustained Vocal Texture (`narration_delivery` via `SpeechMetadata`)
Always describe **concrete acoustic & physical vocal qualities** rather than vague words like `"emotional"` or `"dramatic"`:
- **Tremor / Vulnerability**: `"Raw close-mic voice trembling slightly on the verge of tears, tight throat, fragile unhurried cadence"`
- **Awe / Isolation**: `"Hushed, intimate close-mic whisper with a subtle weary quiver and soft breathy trailing vowels"`
- **Suppressed Dread / Tension**: `"Low, restrained, pressurized breath, taut clipped cadence, quiet warning undertone"`
- **Warm Nostalgia / Wonder**: `"Warm intimate storytelling voice, gentle smile in the tone, unhurried musical pauses"`
- **Urgency / Adrenaline**: `"Breathless, slightly ragged close-mic urgency, quickened clipped phrasing with sharp inhales"`

#### Channel B — Point-in-Time Inline Vocal Tags (STRICTLY Angle Brackets `<...>`)
Empirically verified live on Vertex AI `gemini-3.8-flash-tts` and `gemini-2.5-pro-tts` with **zero spoken meta-words**:
- **Strategic Silence / Beats**:
  - `<short pause>` — crisp ~0.3–0.5s beat for realization, dramatic landing, or breath reset
  - `<long pause>` — ~0.9–1.5s weighty silence letting an image or revelation sink in
- **Organic Vocal Micro-Expressions**:
  - `<breath>` — audible shallow intake before a hard truth or heavy phrase
  - `<sigh>` — weary, wistful, or relieved audible exhale
  - `<gasp>` — sharp shock intake or choked-up catch mid-line
  - `<chuckle>` / `<laugh>` — understated warmth, relief, or bitter irony
  - `<whispering>` — sudden point-in-time drop to an intimate close-mic whisper

#### Mandatory TTS Markup Guardrails
1. **ALWAYS use angle brackets (`<short pause>`, `<sigh>`, `<whispering>`), NEVER square brackets (`[whispering]`) or parentheses (`(sigh)`)**: Live Vertex AI verification proved `gemini-3.8-flash-tts` can accidentally speak square-bracketed style words like `[whispering]` aloud, whereas angle-bracket tags perform cleanly across both `gemini-3.8-flash-tts` and `gemini-2.5-pro-tts`.
2. **Restraint Rule (1–3 Inline Tags Max per Scene)**: Over-tagging sounds melodramatic and bloats clip duration. Place tags ONLY at real emotional pivots, separated by spoken text or punctuation—never stack two tags directly back-to-back.
3. **Punctuation Is Sheet Music**:
   - `...` creates a gentle lingering trail-off or cognitive hesitation.
   - `—` (em-dash) creates an abrupt cutoff, glottal catch, or emotional break (`"I promised I'd— <gasp> I didn't know how long it'd take."`).
   - Standalone short sentences (`"Silent. Forgotten."`) create decisive rhythmic weight.
4. **Pause-Aware Clip Budget (15s Omni Ceiling)**: Because `<short pause>` / `<breath>` / `<sigh>` / `<gasp>` add ~0.45s each and `<long pause>` adds ~1.0s, keep heavily paused emotional scenes to **10–18 spoken words** (excluding `<...>` tags; strict maximum 20 spoken words) so the voice breathes naturally without ever colliding with the 15-second clip cap.
5. **Ear-Friendly Pronunciation**: Write awkward alphanumeric codes naturally for speech (`Helios-Nine`, `Sector Four`) instead of dense symbol clusters.

### 4. On-Screen Character Dialogue Direction (`gemini-omni-1.2-flash`)
On-screen characters speak natively inside the Omni video-audio prompt (`action_prompt`) for pixel-accurate lip-sync, throat motion, and breath physics:
- **NEVER place `<short pause>` or `<sigh>` angle-bracket tags inside quoted `@Voice` speech in `action_prompt`**: Video models may treat angle-bracket tags unpredictably.
- **Direct Vocal Micro-Expressions in the Physical Acting Wrapper Around the Quote**:
  - Pair every spoken line with **observable physical-vocal coupling** (swallowing hard, catching a breath, jaw tightening, voice quivering/cracking, dropping to a whisper, exhaling slowly) AND encode the rhythmic breaks inside the quote via `...`, `—`, contractions, and short fragments:
  - **Example (Tremor + Breath Catch)**:
    > `Maya freezes over the glowing receiver, swallows hard, and whispers with a fragile quiver in her voice using @Maya Achernar: "Wait... that's not static." She catches a sharp, shallow breath, eyes glistening, and murmurs barely above a whisper: "Tell me you hear it too."`
  - **Example (Voice Break + Em-Dash Pivot)**:
    > `Arthur looks down at the worn compass, throat tightening as his voice cracks softly using @Arthur Algenib: "I promised I'd come back. I didn't— I didn't know it'd take twenty years."`
  - **Example (Weighted Silence Between Speakers)**:
    > `After a tense one-second beat of silence, Elena exhales slowly through parted lips and replies in a low, steady voice using @Elena Kore: "Then we don't tell them."`

### 5. Pre-Flight Spoken Script Checklist
Before finalizing any scene's `narration_text` or character dialogue:
1. Read it aloud in one breath—if it feels like a paragraph from a novel, break it into breath units.
2. Check that `narration_delivery` names concrete vocal physics (quiver, close-mic hush, tight throat, breathy calm, clipped tension)—never generic adjectives.
3. Verify at least one rhythmic tool is working (strategic `<short pause>` / `<breath>` / `<sigh>`, `...` hesitation, `—` break, or staccato fragment contrast) without over-cluttering (`<= 3` inline tags).
4. Confirm spoken word count + pause time fits comfortably inside the scene's `8s–14s` window.
