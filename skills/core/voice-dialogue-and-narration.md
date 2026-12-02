---
name: voice-dialogue-and-narration
kind: core
stage: "Step 1, Step 3 & Step 4 — Character Dialogue Voice References & Off-Screen Narrator Overlay"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use whenever writing Step 1 scene plans, patching rejected scenes, or compiling Step 4 Gemini Omni 1.2 Flash video prompts so speaking characters use their Step 3 @Voice references with lip-sync and turn-taking, while narration is directed strictly as an off-screen voiceover overlay (never appearing visually on screen)."
source: "StoryCraft Director Craft — Flow-Style @Voice Dialogue & Off-Screen Narration Direction"
---

# Character Dialogue Voice References & Off-Screen Narration Overlay

## When to Use
Use this skill whenever authoring Step 1 storyboards (`action_prompt` / `narration_text`), editing Step 4 shot plans, rewriting failed scenes, or compiling Gemini Omni 1.2 Flash video prompts for scenes containing on-screen character dialogue and/or off-screen narrator voiceover.

## Rules

### 1. On-Screen Character Dialogue (`using @<Voice Name>: "..."`)
- **Reference Every Speaking Character's Cast Voice Directly**: When a character speaks in a shot, bind their exact Step 3 Voice Profile (`@<Voice Name>`, expanded with its acoustic profile — gender, trait, pitch, and custom performance style — in `REFERENCES`) and attach their spoken line directly to their physical action inside `EACH SHOT` using this exact pattern:
  > `<Character> <observable physical action & acting cue> and speaks <delivery adverb> using @<Voice Name>: "<exact quoted dialogue>"`
- **Canonical Reference Example**:
  > `Animate the scene in a warm candlelit medium two-shot across the oak table. Juliet lifts the glowing cobalt phial steadily while the elderly monk presses his hand firmly over the wax-sealed parchment scroll beside them; subtle candle flicker and parchment rustle. Juliet speaks steadily using @Juliet Achernar Custom: "Give it to me, Father. Fear shall not keep us apart." The monk nods solemnly and replies using @Friar Algenib Custom: "My courier rides to Romeo at once with every word of this plan."`
- **Acoustic Voice Lock in `REFERENCES`**: Always declare each speaking character's `@<Voice Name>` alongside their acoustic lock (`gender, trait, pitch; performance_style`) in `REFERENCES` so `gemini-omni-1.2-flash` maintains identical vocal timbre across shots and remains directly compatible with Flow `@Voice` references.
- **Clean Multi-Speaker Turn-Taking & Lip-Sync**:
  - Give each speaker a clean, unhurried turn with a brief (~0.3s) beat between lines — never overlap two voices simultaneously.
  - Only the active speaker's mouth moves in crisp lip-sync while the listening character reacts silently through eye-line shifts, posture, breath, or a subtle nod.
  - Keep total spoken words across a clip comfortably sized for the clip's `3s–15s` duration (~2.0–2.2 words/sec + breathing room).

### 2. Off-Screen Narrator Voiceover Overlay (NEVER Visible On Screen)
- **Voiceover Overlay Only**: Treat `narration_text` as an **off-screen narrator voiceover overlay** layered cleanly over the visual scene using the project's locked Narrator Voice (`@Narrator <Voice Name>`, expanded with gender, trait, pitch, and Step 2 vocal delivery direction):
  > `Off-screen narrator voiceover overlay (VOICE ONLY — narrator NEVER appears on screen) using @Narrator <Voice Name> (<acoustic profile>): "<exact narration_text>"`
- **NEVER Show the Narrator Visually**:
  - Do **NOT** generate a visible narrator, storyteller host, talking head, microphone, or extra bystander in the video frame.
  - During Step 1 Blueprint planning, do **NOT** create a `"Narrator"` or `"Storyteller Host"` asset in `characters` unless the creator explicitly asks for an on-camera host or presenter.
  - Keep on-screen characters' mouths closed during off-screen narration unless they are explicitly speaking their own character dialogue line.

### 3. Clean Sound Mix & Speech-Free Scenes
- **Spoken Scenes**: Duck subtle diegetic foley and non-vocal musical score gently beneath spoken dialogue and off-screen narration; prohibit unintended background chatter, mumbled extra lines, or voice swaps.
- **Speech-Free Scenes & Previews**: For purely visual beats with no dialogue and no narration (plus Step 2 Temporal Style previews and 3s Character Reels), explicitly specify `No spoken dialogue. No voiceover narration.` so the audio track stays purely diegetic SFX and ambience.
