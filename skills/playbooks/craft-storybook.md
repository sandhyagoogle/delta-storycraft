---
name: craft-storybook
kind: playbook
playbook_id: craft_storybook
stage: "Step 1 & Step 4 — Craft Storybook Playbook"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use when producing narrated handmade felt, paper-cutout, knit, or cardboard storybook fables, legends, or bedtime stories with constant tactile collage motion and craft transitions."
source: "omni-storybook-director"
---

# Playbook: Craft Storybook (Felt / Paper)

## When to Use
Use this playbook for fables, legends, historical stories, or kids' tales rendered in a tactile handmade craft world (felt, layered paper cutout, knit wool, or cardboard).

## Rules
- **Story & Pacing**: 10s scenes, ~20–24 spoken words per scene (never >2.5 words/sec). Give each scene one clear story job (setup, problem, attempt, turn, climax, resolution) across 3 crisp beats.
- **Visual Craft**: Full-frame, eye-level edge-to-edge tactile handmade world. NEVER use `"diorama on a tabletop"`, cardboard box edges, scissors, or craft workspace props.
- **Constant Craft Motion**: Nothing stays frozen longer than 1.5s — felt/paper layers slide, pop, bounce, and settle; clouds drift, banners flutter, sparkles float; use tactile craft transitions (patch slap, page turn, stitch wipe) instead of static cuts.
- **Continuity Locks**: Define exclusive character markers when 2+ characters share a scene; state explicit object-state locks (`object stays in place until action Y`); restrict on-screen text to 2–4 punctuation-free words and never leak filenames.
- **Audio**: Diegetic soft craft foley, rustling felt/paper, gentle acoustic music (`No spoken dialogue. No voiceover narration.` so StoryCraft's locked `gemini-3.8-flash-tts` narrator tracks voiceover cleanly).
