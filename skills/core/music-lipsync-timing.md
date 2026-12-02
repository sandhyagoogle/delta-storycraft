---
name: music-lipsync-timing
kind: core
stage: "Step 1, Step 2 & Step 4 — Beat-Locked Music Video & Lip-Sync Timing"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use whenever directing music videos, singing/lip-sync performances, or beat-synced rhythmic montages so shot cuts, visual accents, and vocal/mouth timing stay tightly aligned to the music track and scene duration."
source: "seedance-lipsync-music-section-instructions.md, katana-madame-ai-improved.zip"
---

# Music Video Rhythm & Lip-Sync Timing

## When to Use
Use this skill whenever creating music videos, singing scenes, rhythmic performance clips, or audio-track-driven promos where visual cuts and performance beats must lock tightly to musical timing.

## Rules
- **Beat-Grid Cut Alignment**: Map scene lengths (`4s–15s`) and internal `EACH SHOT` cut triggers directly to musical bars, drum hits, or vocal phrase boundaries so visual energy peaks on downbeats.
- **Timestamped Singing & Lip-Sync Blocks** *(when a scene explicitly includes on-camera singing rather than voiceover narration)*:
  - Start sung audio cleanly at `0.0s` (avoid dead silent lead-ins that cause early mouth drift).
  - Declare one explicit singer block per vocal phrase (`<Character> sings [0.0s–3.2s]: "..."`) with exact start/end timestamps for key words and phrase endings.
  - Explicitly mark non-singing instrumental stretches (`3.2s–6.0s: instrumental only, nobody sings, performer moves to the beat`) so mouths stay cleanly closed during music breaks.
  - Distinguish **on-camera lead singing**, **group/chorus singing**, and **off-screen vocals** (heard while showing wide choreography, crowd, or atmospheric B-roll with no mouth visible).
- **Clean Audio Boundary for Non-Singing Promos**: When mixing an external music track or StoryCraft's locked `gemini-3.8-flash-tts` narration in Step 5, keep Omni's `SOUND` block strictly to rhythm-matched diegetic accents/room tone (`No spoken dialogue. No voiceover narration.`) so final mixing stays crisp without clashing tracks.
- **Performance Energy Matches Tempo**: Match camera motion (steady slow dolly on ballads vs. crisp whip-cuts and rhythmic tracking on uptempo drops) to the song's dynamic arc.
