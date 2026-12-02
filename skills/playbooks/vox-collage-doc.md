---
name: vox-collage-doc
kind: playbook
playbook_id: vox_collage_doc
stage: "Step 1 & Step 4 — Vox Paper-Collage Documentary Playbook"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use when producing editorial Vox-style documentary explainers with aged newsprint, halftone torn-paper cut-outs, hand-drawn ink arrows, self-assembling 12fps stop-motion frames, and bold keyword highlights."
source: "vox-documentary-dual-engine (Part A: Gemini Omni Flash)"
---

# Playbook: Vox Paper-Collage Doc

## When to Use
Use this playbook for analytical explainers, journalism shorts, or visual essays styled after Vox paper-collage motion design.

## Rules
- **Vox Visual Ingredients**: Off-white aged newsprint or subtle grid-paper backdrop with faint grain; halftone/duotone torn-paper cut-outs with crisp shifting drop shadows; hand-drawn ink arrows, circles, and squiggles drawing themselves in real time; bold red or yellow highlighter keyword blocks used sparingly.
- **Self-Assembling Motion Signature**: Never pan lazily over a finished static slide. Start from clean paper and **construct the frame**: cut-outs slide in from the edges and snap into place, ink arrows draw from the tip, highlighter blocks pop under the keyword last. Something visibly changes every 1.5–2 seconds.
- **Stop-Motion Cadence**: Specify crisp `12fps` paper-collage cadence with zero motion blur, snappy repositioning, punch-ins, and rotating collage-board transitions.
- **Emotion → Physical Visual**: Translate abstract ideas into physical imagery (stress = jagged red torn edges; calm = cool blue paper sweep; proof = printed gauge or chart sliding into frame).
- **Text Discipline**: Restrict AI-rendered text to 1–2 short uppercase high-impact keywords or numbers spelled verbatim; never ask the video model for full sentences or running captions.
- **Audio**: Crisp paper-slide foley, sharp marker scribbles, subtle documentary pulse (`No spoken dialogue. No voiceover narration.` for locked `gemini-3.8-flash-tts` voiceover).
