---
name: voice-dialogue-and-narration
kind: core
stage: "Step 1, Step 3 & Step 4 — Character Dialogue Voice Profiles & Off-Screen Narrator Overlay"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use whenever writing Step 1 scene plans, patching rejected scenes, or compiling Step 4 Gemini Omni 1.2 Flash video prompts so speaking characters lock to their Step 3 acoustic voice profiles in plain natural language with lip-sync and turn-taking, while narration is directed strictly as an off-screen voiceover overlay (never appearing visually on screen)."
source: "StoryCraft Director Craft — Vertex AI Omni Native Dialogue & Off-Screen Narration Direction"
---

# Character Dialogue Voice Profiles & Off-Screen Narration Overlay

## When to Use
Use this skill whenever authoring Step 1 storyboards (`action_prompt` / `narration_text`), editing Step 4 shot plans, rewriting failed scenes, or compiling Gemini Omni 1.2 Flash video prompts for scenes containing on-screen character dialogue and/or off-screen narrator voiceover.

## Rules

### 1. On-Screen Character Dialogue (Natural-Language Acting + Acoustic Voice Lock)
- **Direct Every Speaking Character in Plain Natural Language (Never `@` Tags)**: Gemini Omni 1.2 Flash binds character voices through clear natural-language acoustic descriptions in `REFERENCES` paired with observable physical acting and quoted speech inside `EACH SHOT` — never emit `@<Voice Name>` mention tokens or raw TTS catalog codenames in video prompts. Use this clean pattern:
  > `<Character> <observable physical action & acting cue> and speaks <delivery adverb>: "<exact quoted dialogue>"`
- **Canonical Reference Example**:
  > `Animate the scene in a warm candlelit medium two-shot across the oak table. Juliet lifts the glowing cobalt phial steadily while the elderly monk presses his hand firmly over the wax-sealed parchment scroll beside them; subtle candle flicker and parchment rustle. Juliet speaks steadily: "Give it to me, Father. Fear shall not keep us apart." The monk nods solemnly and replies in a low, gravelly tone: "My courier rides to Romeo at once with every word of this plan."`
- **Acoustic Voice Lock in `REFERENCES`**: Always declare each speaking character's plain-English acoustic profile (`<Character> speaks with a <gender, trait, pitch; performance_style> voice`) in `REFERENCES` — derived from their Step 3 Voice Profile — so `gemini-omni-1.2-flash` maintains consistent vocal timbre across every shot.
- **Clean Multi-Speaker Turn-Taking & Lip-Sync**:
  - Give each speaker a clean, unhurried turn with a brief (~0.3s) beat between lines — never overlap two voices simultaneously.
  - Only the active speaker's mouth moves in crisp lip-sync while the listening character reacts silently through eye-line shifts, posture, breath, or a subtle nod.
  - Keep total spoken words across a clip comfortably sized for the clip's `3s–15s` duration (~2.0–2.2 words/sec + breathing room).

### 2. Hybrid Split — Off-Screen Narrator Voiceover (Default: Separate Studio TTS; Optional: Native Omni VO)
- **Best-Practice Hybrid Split**:
  - **On-screen character dialogue + diegetic SFX** ALWAYS stay inside the `gemini-omni-1.2-flash` video prompt (pixel-accurate lip-sync, jaw/breath physics, and foley contact).
  - **Off-screen narrator voiceover (`narration_text`)** defaults to **Separate Studio TTS (`gemini-3.8-flash-tts`)** mixed over dynamically ducked video audio in Step 5 — guaranteeing **100% locked narrator vocal identity** across every scene, **per-scene emotional & pacing control** via `SpeechMetadata(style=...)`, **instant 1-second re-takes** without re-rendering video, and **zero risk** of Omni hallucinating a narrator on screen.
  - Creators can also opt into **Native Omni Video Audio (`native_omni`)** in Step 2 Audio when they explicitly want off-screen narration baked into Omni's video prompt as a disembodied voiceover overlay described in plain natural language:
    > `Off-screen narrator voiceover overlay (VOICE ONLY — narrator NEVER appears on screen) in a <acoustic profile> voice: "<exact narration_text>"`
- **Strict Word-to-Clip Budget (Voiceover MUST NEVER Exceed Video Length)**:
  - Expressive storytelling cadence averages **~1.9–2.0 words/sec**, plus ~0.8s lead-in and closing breath. Because Gemini Omni clips cap at **15 seconds**, keep every scene's `narration_text` to **12–22 words (strict maximum 24 words)** so spoken audio always lands cleanly in `7s–13s`.
  - If a measured TTS track exceeds the clip's duration (or 14.4s max safe spoken window), tighten the narration or split the beat across two scenes rather than truncating mid-sentence.
- **NEVER Show the Narrator Visually**:
  - Do **NOT** generate a visible narrator, storyteller host, talking head, microphone, or extra bystander in the video frame.
  - During Step 1 Blueprint planning, do **NOT** create a `"Narrator"` or `"Storyteller Host"` asset in `characters` unless the creator explicitly asks for an on-camera host or presenter.
  - Keep on-screen characters' mouths closed during off-screen narration unless they are explicitly speaking their own character dialogue line.

### 3. Clean Sound Mix & Speech-Free Scenes
- **Hybrid Separate TTS Scenes (Default)**: Keep purely narrated scenes speech-free inside the Omni prompt (`No spoken dialogue. No voiceover narration.`) so Step 5 mixes the locked TTS narrator cleanly over dynamically ducked diegetic SFX and ambience. On scenes with BOTH on-screen character dialogue and separate off-screen narration, keep Omni focused on on-screen character dialogue + SFX while prohibiting off-screen narrator speech in the video track so Step 5 ducks dynamically only when the studio narrator speaks.
- **Native Omni Spoken Scenes**: Duck subtle diegetic foley and non-vocal musical score gently beneath spoken dialogue and off-screen narration; prohibit unintended background chatter, mumbled extra lines, or voice swaps.
- **Speech-Free Scenes & Previews**: For purely visual beats with no dialogue and no narration (plus Step 2 Temporal Style previews and 3s Character Reels), explicitly specify `No spoken dialogue. No voiceover narration.` so the audio track stays purely diegetic SFX and ambience.
