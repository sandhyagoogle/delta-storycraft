---
name: nano-banana-assets
kind: core
stage: "Step 3 — Cast, Props & Sets Image Generation"
models:
  - gemini-3-pro-image
  - gemini-4-hydrogen
description: "Use whenever drafting or compiling Step 3 Cast, Prop, and Set reference prompts for Nano Banana Pro (gemini-3-pro-image) so assets strictly match Step 2 Visual Style with zero scene-bleed, enclosed single-perspective framing, Portrait-locked Full Body characters, and automatic QA self-healing."
source: "seedance-master-director/references/nano-banana-pro.md, omni-storybook-director, madame-storyboard-fashion.md"
---

# Nano Banana Pro (`gemini-3-pro-image`) — Cast, Prop & Set Reference Craft

## When to Use
Use this skill when generating Step 1 asset prompts, Step 2 Master Style Keys, and Step 3 Cast, Prop, and Location reference images with **Nano Banana Pro (`gemini-3-pro-image`)**.

## Rules
- **One Perspective Per Reference Image (Split Multi-View Needs)**: Every reference image MUST depict **one single coherent camera view** — NEVER combine two perspectives, angles, or states in the same image (no exterior + cutaway interior side-by-side, no exposed exterior staircase/hallway beside an enclosed cupboard/room, no split-screens, no picture-in-picture insets, no 4-angle turnarounds, no before/after panels). Multimodal video models (`gemini-omni-1.2-flash`) interpret everything in a reference frame as simultaneously present in the physical shot, causing sliced-open vehicles, duplicate floating subjects, or actor clones. Whenever a story requires two distinct perspectives of the same subject (e.g., Airplane Exterior AND Airplane Cabin Interior, Castle Exterior AND Throne Room Interior), **split it into two separate single-view assets** and generate two separate images.
- **Subject-Free Visual Style DNA & Anti-Scene-Bleed**: Step 2's Master Style Key governs rendering medium, brushwork/surface texture, lighting mood, and color palette — NEVER copy its specific rooms, stone arches, candles, walls, or furniture into Step 3 Characters or Props, and never dump raw showcase-scene prose from Step 2 on top of an attached Style Key image. Always strip legacy hardcoded medium words (`"oil painting"`, `"35mm photo"`) from subject prompts and QA patches so Step 2 Visual Style stays the single source of truth.
- **Stateless Narrative Prose**: Write complete, concrete narrative sentences rather than comma-separated keyword soup; every critical physical detail must be stated explicitly.
- **Characters (Two-Image Flow Standard — Portrait → Portrait-Locked Full Body)**: Give every character **two separate single-perspective reference images** generated in strict sequence (never mixing close-up and full-body instructions in the same prompt):
  1. **Image 1 — Portrait (`portrait_prompt`)**: Head-and-shoulders front or slight 3/4 facial portrait (mid-chest up) conditioned on the **Step 2 Master Style Key**, rendered on a clean plain neutral studio backdrop with **generous headroom above hair, ears, or pointed hats**, locking exact facial geometry, eyes, age, hair, expression, skin/material texture, and collar/shoulders. Vision QA audits Portrait strictly as a close-up (never penalizing lower-body omissions).
  2. **Image 2 — Full Body (`full_body_prompt`)**: Head-to-toe standing full-body figure centered on the **same clean plain neutral studio backdrop**, written with a dedicated full-body prompt describing silhouette, posture, outfit fabrics/colors, and footwear — AND conditioned directly on **Image 1 (Portrait)** as the visual reference (plus subject-free Visual Style DNA text), locking exact face, hair, medium, lighting, AND clean studio backdrop with **zero background room/candle bleed** and zero unrequested handheld props.
- **Props & Vehicles (Isolated Neutral Studio Backdrop + Anti-Ghosting)**: Render ONE intact exterior perspective centered on a **clean, plain, softly shaded neutral studio backdrop** matching the Style Key's medium — NEVER place an isolated prop inside a Gothic room/gallery or draw sliced cutaways or floating interior cross-sections. Explicitly specify `"completely empty and unoccupied, zero people, zero hands, zero silhouettes"`.
- **Sets & Locations (Enclosed Edge-to-Edge Eye-Level View)**: Position the camera physically INSIDE enclosed rooms (or eye-level inside outdoor environments) so all four frame edges belong strictly to one continuous world — NEVER show a cutaway cross-section, adjacent exterior staircase/hallway peeking past walls, `"diorama"`, `"tabletop"`, `"miniature model box"`, or `"shadow box"`. Keep sets completely unoccupied with consistent sightlines.
- **Original Non-Celebrity Character & PG-13 Surface Craft (Prevent Step 4 `prohibited_content` at Birth)**:
  - Every human character Portrait & Full-Body render MUST depict an **ordinary, completely original fictional face with distinctive everyday asymmetric proportions** — NEVER resemble real living celebrities, Hollywood actors, politicians, or public figures.
  - NEVER include blood, dried blood, open wounds, or graphic bruises on faces or bodies — show battle fatigue or hardship through rainwater streaks, dark soot smudges, scuffed matte armor, cracked visors, or rumpled fabrics instead.
  - Whenever a character is a child or minor, enforce a clearly **stylized / illustrated / animated** rendering medium (never photorealistic photography).
- **Automatic Vision QA Self-Healing**: After rendering any Cast, Prop, or Set image, run view-aware Vision QA (`gemini-4-hydrogen`) across all 5 axes (Identity, Style, Framing/Single-Perspective, Stray Figures, and **RAI Safety** — catching celebrity lookalikes, blood/wounds, or photorealistic minors before approval); whenever QA catches a hard failure, automatically trigger 1 corrective Nano Banana Pro retry and keep the higher-scoring render.
- **Zero Text Artifacts**: Never include text labels (`FRONT`, `3/4`, `SIDE`, `EXTERIOR`, `INTERIOR`), diagram borders, or watermarks.
