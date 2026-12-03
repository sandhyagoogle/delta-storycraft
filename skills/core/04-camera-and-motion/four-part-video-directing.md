---
name: omni-cinematic-direction
kind: core
stage: "Step 1 & Step 4 — Scene Planning & Video Prompt Compilation"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use whenever planning scenes, rewriting rejected clips, or compiling Gemini Omni 1.2 Flash video prompts (REFERENCES / SEQUENCE / EACH SHOT / SOUND) to prevent character drift, prop duplication, hand warping, and prompt bloat."
source: "gemini-omni-cinematic-guide.md, omni-storybook-director failure-log, claymation-explainer-director failure-log"
---

# Gemini Omni 1.2 Flash — Cinematic Direction

## When to Use
Use this skill for every StoryCraft scene plan, scene failure patch, and compiled Gemini Omni 1.2 Flash video prompt.

## Rules
- **4-Part Video Structure**: Always emit prompts in strict order: `REFERENCES` → `SEQUENCE` → `EACH SHOT` → `SOUND`.
- **One Shot = One Job**: Give each shot a single dominant physical action or visual reveal. Split overloaded sequences into separate shots instead of crowding five simultaneous events into one clip.
- **Physical Verbs Only**: Direct observable physical motion (`turns`, `lowers`, `grips`, `steps`, `flinches`, `lifts`, `lands`). Never use vague hype (`epic cinematic energy`, `emotional masterpiece`, `realizes destiny`).
- **Natural-Language Reference Binding**: Bind input images and videos in ordinal English (`the first image`, `the second image`, `the reference video`) — never `@image1` or `<IMAGE_REF_1>` tags. Avoid re-describing full outfits when reference images already carry identity.
- **Prop-State Lock & Anti-Duplication**: Focus on one active hero prop per shot and state its persistent physical state (e.g., `"the sword stays embedded in the stone until pulled; never duplicate the prop"`).
- **Exclusive Character Markers**: When two or more characters share a scene, state each character's exclusive visual marker and explicitly name who touches the key object so identities never swap.
- **Cheat Hard Hand Physics**: Avoid complex multi-finger threading or simultaneous overlapping collisions; show approach → clean result, or isolate hands in close-up with a locked camera.
- **Framing Beats Negative Lists**: Solve background bleed with tighter framing, angle, or shallow depth of field before relying on long negative constraints.
- **On-Screen Text Discipline**: Restrict AI-rendered text to 1–4 short, punctuation-free words quoted verbatim. Never let asset filenames or reference tags appear on screen.
- **Compact Prompt Budget**: Keep compiled prompts crisp and high-signal (avoid bloated walls of text over ~3,500 chars that dilute attention).
- **Character Dialogue & Off-Screen Narration Boundary**: Follow `voice-dialogue-and-narration`: when characters speak on screen, direct them in natural language (`<Character> <physical acting cue> and speaks <adverb>: "<line>"`) with their Step 3 acoustic voice lock declared in `REFERENCES`, crisp lip-sync, and turn-taking (never `@` mention tags); when a scene has narration, direct it strictly as an **off-screen narrator voiceover overlay** and NEVER show the narrator visually on screen. For speech-free beats, Temporal previews, and 3s Character Reels, keep `No spoken dialogue. No voiceover narration.` so Omni produces pure diegetic SFX and ambience.
