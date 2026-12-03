---
name: microdrama-series
kind: playbook
playbook_id: microdrama_series
stage: "Step 1 & Step 4 — Serialized Microdrama Playbook"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use when crafting high-retention dramatic shorts or serialized episodes (16:9 or vertical 9:16) driven by 3-second tension hooks, physical micro-expression acting, motivated eye-line cuts, and strict frame-to-frame continuity."
source: "microdrama-series, ai-actor-emotion, seedance-saga-director"
---

# Playbook: Serialized Microdrama

## When to Use
Use this playbook for dramatic character-driven shorts, vertical 9:16 episodes, or multi-beat tension stories requiring tight emotional acting and continuity.

## Rules
- **Dramatic Structure**: Built for punchy 45–60s episodes. Open in the first 3 seconds on an immediate visual hook or tension beat; escalate via two clear reversals or emotional turns; close on a resonant cliffhanger or sharp reveal.
- **Micro-Expression Performance**: Never name emotions as labels. Direct character beats through physical muscle, eye, and breath arcs (*Suppression → Crack → Recovery*): eye focus shifts, slight jaw clench, controlled swallow, moisture at lid rims, minute hand tremor transmitted into a held prop.
- **Camera & Geography**: Use motivated setups and clean eye-line cuts in continuous real time (`Two setups, one cut` or steady telephoto close-ups where the camera waits on the actor). Respect the 180-degree line and doorway/window sightlines across adjacent sets.
- **Strict Frame-to-Frame Continuity**: Track character positions, screen side, wardrobe state, and what each hand holds from the final frame of Scene N into the opening frame of Scene N+1.
- **Audio**: Intimate room tone, crisp diegetic foley cues (footsteps, cup set down, door latch), and deliberate silence beats so silent reactions land (`No spoken dialogue. No voiceover narration.` for locked `gemini-3.8-flash-tts` voiceover).
