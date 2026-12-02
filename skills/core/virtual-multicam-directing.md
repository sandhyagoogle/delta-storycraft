---
name: virtual-multicam-directing
kind: core
stage: "Step 2 & Step 4 — Virtual Multi-Camera Coverage for Presenters & Interviews"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use whenever converting a single talking-head, presenter, podcast, interview, or vlog clip into a multi-camera edit in Gemini Omni 1.2 Flash using either Studio Cuts or Orbit Swings while keeping lighting, set geography, and speaker continuity locked."
source: "universal-multicam-skill.zip"
---

# Virtual Multi-Camera Directing

## When to Use
Use this skill whenever directing talking-head explainers, presenter intros, interviews, podcasts, or creator UGC clips where one continuous moment should play like a multi-camera shoot in `gemini-omni-1.2-flash`.

## Rules
- **Core Principle**: The source performance and set carry the scene — the prompt ONLY moves or switches the camera without altering the speaker's identity, wardrobe, lighting direction, or room geography.
- **Choose One Clear Camera Mode**:
  - **Studio Cuts (Podcast / Interview / Explainer)**: Hard, instant, motivated camera switches between locked virtual angles (e.g., straight-on medium wide → 35° off-axis medium close-up → subtle 45° profile angle) with zero mid-cut blur.
  - **Orbit Swings (Energetic Vlog / UGC Hook)**: Crisp, controlled ~0.3s kinetic camera arcs gliding between angles to punctuate emphasis beats and visual energy.
- **Editorial Cut-Timing Laws**:
  1. **Opening Hold ≥ 0.8s**: Establish the baseline camera cleanly before the first angle change.
  2. **Cut on Phrase Boundaries, Never Mid-Word**: Place angle switches on natural breath pauses, phrase starts, or emotional turns.
  3. **Longest Hold on the Key Message**: Keep the most important line on a steady close or front-on angle for `1.5–2.5s` so the takeaway lands.
  4. **Distribute Angle Changes Evenly**: Spread camera switches across the full clip duration rather than bunching cuts in one half.
- **Lock Background Continuity**: Explicitly require consistent background furniture, practical lights, and microphone/desk positions across every virtual angle so switching cameras never hallucinates a different room.
