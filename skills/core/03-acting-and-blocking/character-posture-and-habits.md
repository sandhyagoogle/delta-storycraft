---
name: character-acting-physicality
kind: core
stage: "Step 1, Step 3 & Step 4 — Character Acting, Physical Mannerisms & Movement Shaping"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use whenever defining how a character behaves in Step 1/Step 3 or compiling Step 4 Gemini Omni 1.2 Flash video prompts so each character's unique posture, gait, signature hand/eye mannerisms, and reaction tempo actively shape their physical movements in every scene."
source: "StoryCraft Director Craft — Flow-Style Character Acting & Physicality Direction"
---

# Character Acting & Physicality Direction

## When to Use
Use this skill whenever authoring a character's `acting_style` profile in Step 1 or Step 3, writing Step 1/Step 4 `EACH SHOT` movement beats, patching rejected scenes, or compiling Gemini Omni 1.2 Flash video prompts for any scene containing one or more characters.

## Rules
- **Observable Physicality Only (Zero Abstract Personality Labels)**: Never write vague adjectives like `"brave"`, `"arrogant"`, `"shy"`, or `"mysterious"` alone. Always translate character psychology into concrete, camera-readable body mechanics across four dimensions:
  1. **Posture & Weight**: How the spine, shoulders, chin, and hips hold weight (e.g., *slightly hunched guarded shoulders*, *chin tilted upward with crisp upright spine*, *relaxed grounded weight on both heels*).
  2. **Gait & Movement Tempo**: How fast and smoothly they enter, turn, or cross a space (e.g., *hesitates half a beat before stepping forward*, *unhurried measured strides*, *bouncy eager forward lean*).
  3. **Signature Hand & Eye Mannerisms**: One or two repeatable, character-specific physical tells (e.g., *pushes round spectacles up with two fingers when puzzled*, *clasps hands neatly behind back*, *grips cloak lapel before speaking*, *glances sideways before turning head*).
  4. **Emotional Reaction Rhythm**: How emotions land physically (e.g., *freezes still for one beat before eyes widen*, *slow knowing nod*, *quick dismissive eye-roll and turn away*).
- **Modify Scene Verbs With Character Acting**: When a character with an `acting_style` appears in a Step 4 scene, actively infuse their physical habits into `EACH SHOT` rather than writing generic motion:
  - *Generic (weak)*: `"Harry walks to the window and looks out."`
  - *Character-shaped (strong)*: `"Harry pauses a beat with slightly guarded shoulders, steps quietly up to the window, nudges his round spectacles higher with two fingers, and leans closer with wide-eyed wonder."`
- **Contrast Multiple Characters in Shared Shots**: When two or more characters appear in the same shot, contrast their movement tempo, posture, and gesture amplitude explicitly so Gemini Omni never animates them as synchronized clones.
- **Obey Rigid World-Lock & Causal Motion Physics**: Character mannerisms and gestures must strictly follow `Cause -> Contact -> Effect`—hands only move props they visibly touch/grasp, while untouched objects remain rigidly anchored in world space. Keep the camera simpler (static or slow push-in) whenever subtle facial or finger mannerisms carry the beat.
- **Keep Character Acting Profiles Concise & Actionable**: Write each character's `acting_style` in 1–3 crisp physical sentences (`<= 450` chars) so it compiles cleanly into `EACH SHOT` without bloating Gemini Omni's prompt budget.
