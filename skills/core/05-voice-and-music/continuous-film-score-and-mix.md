---
name: lyria-music-scoring
kind: core
stage: "Step 1, Step 2, Step 4 & Step 5 — Google Flow Lyria Music Scoring & 3-Bus Stem Mixing"
models:
  - lyria-3-pro-preview
  - lyria-3-clip-preview
  - lyria-002
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use when scoring films with Google Flow's Lyria 3 music models (lyria-3-pro-preview, lyria-3-clip-preview, lyria-002), pacing scenes between spoken dialogue/narration and pure music-plus-action visual beats, and keeping Omni diegetic audio cleanly separated from external music stems."
source: "StoryCraft 3-Bus Multi-Stem Audio Architecture + Google Flow Lyria 3 Scoring Standards"
---

# Lyria Music Scoring & Multi-Track Film Pacing

## When to Use
Use this skill across **Step 1 Story Blueprint**, **Step 2 Music Style**, **Step 4 Scene Audio Modes & Prompt Compilation**, and **Step 5 Final Film Mastering** so films blend talking scenes and pure music-driven action clips with clean multi-track separation.

## Rules

### 1. Not Every Clip Needs Someone Talking (Balanced Film Pacing)
Great short films alternate between spoken beats and breathing room driven by picture, physical action, and music:
- Assign every scene an intentional `audio_mode`:
  - **`dialogue`**: Characters speak on-screen with lip-sync (`narration_text` empty); Lyria score ducks gently underneath (`-17` to `-20 dB`) during speech.
  - **`narration`**: Off-screen narrator voiceover (`<= 21 words`) over visuals; both diegetic foley and Lyria score duck cleanly beneath the narrator.
  - **`music_action`**: **Zero dialogue and zero narration** — pure visual storytelling, establishing reveals, physical action, chases, montages, or emotional landings where Lyria music carries the foreground (`0 dB`) over crisp diegetic foley (`-5 dB`).
  - **`ambient_only`**: Quiet dramatic stillness or intimate tension carried purely by natural room tone and foley with music faded out cleanly.
- In any multi-scene film (4+ scenes), deliberately include **at least 1–2 `music_action` scenes** (such as an atmospheric opening reveal, kinetic midpoint montage/action beat, or soaring emotional finale) unless the creator's uploaded script explicitly scripts dialogue/narration on every single beat.

### 2. 3-Bus Stem Separation (Never Clash Two Music Tracks)
StoryCraft stores three independent audio stems and mixes them dynamically in Step 5:
1. **Bus 1 (Video Native Audio — Gemini Omni)**: On-screen lip-synced character dialogue + physical diegetic foley (footsteps, rain, impacts, props).
2. **Bus 2 (Narrator Voiceover — Gemini 3.8 TTS)**: Separate locked-voice WAV track.
3. **Bus 3 (Music Score — Google Flow Lyria)**: Separate continuous Film Score (`lyria-3-pro-preview`) and/or per-scene override cue (`lyria-3-clip-preview` / `lyria-3-pro-preview`).
- **Anti-Clash Rule**: Whenever Bus 3 Lyria music is active for a scene, instruct Gemini Omni's `SOUND` block to render **diegetic foley and scripted on-screen dialogue ONLY — ZERO background musical score**, so the video audio never fights the studio Lyria track.

### 3. Lyria Prompt Craft (Story-Matched Musical Direction)
Write concise, concrete musical prompts specifying:
- **Genre & Instrumentation**: e.g., *"warm chamber strings, plucked acoustic guitar, soft celesta chimes, subtle brushed snare"* or *"pulsing analog synth bass, crisp punchy electronic drums, soaring lead pad"*.
- **Tempo & Energy Arc**: state BPM range and dynamic shape (e.g., *"96 BPM, starts intimate and sparse, builds gently into a warm uplifting swell, resolves cleanly"*).
- **Instrumental vs. Vocals**: Default to **strictly instrumental** for story underscore so music never competes with dialogue or narration; opt into **vocals** deliberately for music videos, trailers, or lyric-led montages.
- **Visual Conditioning**: When Step 2's Master Style Key exists, pass it into `lyria-3-pro-preview` alongside the music prompt so tonal color and mood align directly with the film's visuals.
