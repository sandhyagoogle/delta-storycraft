---
name: ai-actor-performance
kind: core
stage: "Step 1 & Step 4 — Character Acting & Emotional Beats"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use whenever directing character reactions, quiet emotional turns, or close-up performances in Gemini Omni 1.2 Flash so emotions are rendered through physical micro-expressions instead of vague emotion labels."
source: "ai-actor-emotion.md, can-ai-act-the-prompt-pack-9-models-7-scenes.zip"
---

# AI Actor — Physical Micro-Expression Direction

## When to Use
Use this skill whenever a scene includes character acting, quiet reactions, emotional conflict, or facial close-ups.

## Rules (The Ten Laws — Gemini Adapted)
1. **Never Name an Emotion as an Action**: Replace `"looks sad"` or `"feels angry"` with measurable physical muscle, eye, and breath behavior.
2. **Quantify Micro-Details**: Specify concrete cues (`eyelids lower ~35%`, `1mm residual curve at lip corner`, `one slow swallow`, `a half-beat pause`).
3. **Three-Phase Emotional Arc**:
   - **Phase 1 — Suppression**: Baseline mask of control, then one involuntary leak (`eye event → brow micro-shift → lip tension → swallow/breath`) quickly restrained.
   - **Phase 2 — The Crack**: Brief physiological betrayal (`short unsteady breath`, `gaze drifts and forces back`, `moisture glistening at lower lid rim — never melodramatic tears`, `minute tremor transmitted into a held prop`).
   - **Phase 3 — Recovery**: Controlled deep breath, eyes steady, upper lid lowers defensively, one small chosen gesture; frame holds on carried emotion.
   - *(For 3–5s beats: use Phase 1 + Phase 2 only.)*
4. **Physiology First, Gesture Second**: Involuntary signals (pupils, breath, tear-line, jaw tension) happen before chosen hand or head movements.
5. **Restraint Over Melodrama**: A smile withdrawn after a split second or lips parting then closing silently reads truer than exaggerated acting.
6. **Camera Waits on Acting Beats**: Prefer locked-off or gently breathing telephoto shallow-DOF framing so the face stays sharp while the background softens.
7. **Silence Amplifies Emotional Landings**: Drop score and foley to quiet room tone and subtle breath at the turning point while keeping `No spoken dialogue. No voiceover narration.` for StoryCraft's external TTS mix.
8. **Proper Names & One Facial Area at a Time**: Refer to every character by their unique proper name instead of vague pronouns (`he/she`) so multi-character prompts never bleed identities, and shift only one facial area at a time (`eyes → brow → mouth → breath`) so expressions stay natural rather than snapping all at once.
