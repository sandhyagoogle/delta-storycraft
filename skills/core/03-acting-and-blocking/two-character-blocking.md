---
name: two-character-blocking
kind: core
stage: "Step 1 & Step 4 — Multi-Character Blocking & Interaction"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
description: "Use whenever two or more characters share a scene (conversation, confrontation, teamwork, handoff, or duet) so Gemini Omni 1.2 Flash preserves each actor's distinct identity, screen-side geography, eye-line, and prop ownership without swapping markers."
source: "two-character-storyboard-seedance.docx, gem-trio-cinematic-look.docx"
---

# Two-Character Blocking & Multi-Actor Interaction

## When to Use
Use this skill whenever planning or directing a scene with two or more characters interacting in frame or across shot/reverse-shot cuts.

## Rules
- **Visual Distinctness First**: Give every character in the cast a distinct silhouette, height/build, hair shape, color family, and one exclusive visual marker before generating Step 3 assets so `gemini-omni-1.2-flash` never merges or swaps actors.
- **Lock Screen-Side Geography (180-Degree Line)**: Declare explicitly who occupies screen-left and who occupies screen-right (`Character A stands left facing right; Character B stands right facing left`) and keep facing directions consistent across cuts.
- **Separate What References Lock vs. What Prompts Move**: Let the attached Step 3 character and set references carry exact faces, wardrobes, and environment styling; focus `EACH SHOT` on physical movement, eye-line shifts, reaction beats, and camera motion rather than re-describing full outfits.
- **Explicit Prop & Contact Ownership**: Name exactly who holds, passes, or touches any shared object at each second (`Character A slides the brass key across the wooden table; Character B's right hand stops it — key remains single and unduplicated`).
- **Asymmetric Cue → Reaction Timing**: Never have both characters perform identical synchronized gestures. Lead with one character's physical cue (gesture, step, look away), hold a brief beat, then direct the second character's physical reaction (jaw tension, gaze shift, posture lean).
- **One Clear Panel = One Shot**: In multi-beat two-character sequences, give each beat its own clear framing job (two-shot establishing geography → over-the-shoulder cue → tight reaction close-up) rather than cramming five overlapping interactions into one moving shot.
