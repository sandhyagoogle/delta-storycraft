---
name: reference-analyzer
kind: core
stage: "Step 2 — Visual & Temporal Reference Uploads"
models:
  - gemini-4-hydrogen
description: "Use whenever a user uploads a reference image or reference video in Step 2 Style Setup to extract transferable Visual Style DNA and Temporal Motion DNA without copying the reference's subjects."
source: "image-to-json-gem.docx, video-analyzer-gemini.docx"
---

# Multimodal Reference Style Analyzer

## When to Use
Use this skill automatically when a user uploads a Visual Style image or Visual/Temporal reference video in Step 2 so downstream Cast, Sets, and Scenes inherit structured look and motion cues.

## Visual Style Image Analysis Rules
- Inspect the uploaded image (or video keyframe) strictly for **transferable art-style DNA** — never copy specific people, logos, or unrelated foreground objects into the project's story.
- Extract:
  - **Medium & Surface Texture**: rendering medium (oil/gouache brushwork, tactile felt, claymation, photography, halftone collage, grain, linework weight).
  - **Dominant Palette**: 3–5 concrete color names and warmth/saturation register.
  - **Lighting Setup**: source type, direction (front/side/rim/backlit), softness/hardness, shadow contrast.
  - **Camera & Depth**: lens feel, framing, depth of field, atmospheric haze.
  - **Style Summary**: one crisp 1–2 sentence visual lock compatible with `gemini-3-pro-image` and `gemini-omni-1.2-flash`.

## Temporal Style Video Analysis Rules
- Inspect evenly spaced frames decoded from the uploaded reference video via PyAV strictly for **transferable motion DNA** — never copy its subjects or plot.
- Extract:
  - **Camera Movement**: static holds, dolly glides, tracking arcs, handheld drift, whip pans, crane lifts.
  - **Motion Cadence & Pacing**: smooth 24fps flow vs. snappy 12fps stop-motion, shot energy.
  - **Transition Grammar**: unbroken takes, motivated hard cuts, dissolves, tactile craft transitions.
  - **Motion Summary**: one crisp 1–2 sentence temporal lock for Step 4 `SEQUENCE` prompts.
