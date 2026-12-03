---
name: video-edit-and-swap
kind: core
stage: "Step 2 & Step 4 — Video-to-Video Editing, Subject Swap & Plate Rendering"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use whenever editing an existing source video clip, swapping a person, object, or environment in video-to-video workflows, or rendering a rough layout/blockout plate into a finished Gemini Omni 1.2 Flash shot."
source: "genjutsu-video-prompts.zip, i-gave-this-ai-a-trend-it-made-the-video-viral-genjutsu.docx, madmae-plate-to-video.zip"
---

# Video Editing, Subject Swap & Plate-to-Video Direction

## When to Use
Use this skill whenever modifying an existing uploaded video clip (subject replacement, object swap, environment re-skin, or motion transfer) or translating a rough 3D/layout blockout plate into a finished rendered shot in `gemini-omni-1.2-flash`.

## Rules
- **Separate EDIT Mode from GENERATION Mode**: Never mix blank-slate generation wording with video-edit instructions. Clearly declare the source video being edited and state the exact lock list (what stays unchanged vs. what is replaced).
- **Full Replacement Discipline (4-Part Swap Rule)**: When replacing a person or object in a source video with an attached Step 3 reference image:
  1. **Clear the source identity**: Explicitly state that nothing of the replaced source subject's face, clothing, or accessories carries over.
  2. **Preserve source-only physical constraints**: Name any source interaction details that must survive (e.g., hand grip, prop contact, direction of travel).
  3. **Block the reference still's frozen pose**: State that the still reference supplies appearance and identity ONLY — zero frozen expression, head angle, gaze direction, or mouth pose; all performance and motion come strictly from the source video.
  4. **Enforce Boundary & Contact Reality**: Specify realistic scale, ground contact shadows, lighting wrap, reflections, and foreground occlusion so the swapped subject sits physically inside the shot.
- **Describe What Changes, Reference What Stays**: Keep untouched camera motion, timing, lighting direction, and background elements anchored to the source video so the model focuses its capacity on the requested edit.
- **Plate-to-Video Translation**: When working from a rough blockout or layout plate, map each structural zone explicitly to its finished materials, atmosphere, and Step 2 Visual Style while preserving the plate's exact camera geometry and sightlines.
- **Natural-Language Reference Binding**: Always refer to attached inputs in clean ordinal English (`the reference video`, `the first image`, `the second image`) — never raw template tokens or placeholder braces.
