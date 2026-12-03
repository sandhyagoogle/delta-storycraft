---
name: video-qa-continuity
kind: core
stage: "Step 3, Step 4 & Step 5 — Axis QA & Cross-Scene Continuity"
models:
  - gemini-4-hydrogen
description: "Use when running Vision QA on Step 3 Cast/Prop/Set images, offline Clip QA on Step 4 rendered Omni videos, or pre-assembly Cross-Scene Continuity Audits in Step 5."
source: "painted-story-films-v2/references/qa-loop.md, microdrama-series/references/continuity.md"
---

# Axis-by-Axis QA & Cross-Scene Continuity Protocol

## When to Use
Use this skill during Step 3 Asset Vision QA, Step 4 Post-Render Clip QA, and Step 5 Pre-Assembly Continuity Audits.

## Verdict-by-Axis Discipline
Never return a vague `"looks good"` verdict. Audit every generated image and rendered clip across concrete axes (`pass` | `warn` | `fail`):
1. **Identity**: Do characters and props match their approved references (face, wardrobe, exclusive markers, zero marker swapping or clones)?
2. **Style**: Does rendering medium, surface texture, brushwork/materials, lighting, and palette match Step 2 Visual Style without digital/photoreal drift?
3. **Physics, World-Lock & Stray Figures**: Check for floating objects, warped hands, sliding feet, prop duplication, tabletop box edges, unintended ghost people, AND **uncaused prop drift or camera-coupled sliding** (e.g., a resting bag, mug, or furniture piece moving away without physical contact or wind/force when a character approaches or the camera moves — mark `physics_status = "fail"` and target `each_shot` with explicit surface pinning and spatial clearance).
4. **Single Perspective & Framing**: Does the image show **ONE single coherent camera perspective**? **CRITICAL FAIL** if a reference image combines two perspectives in one frame (exterior + cutaway interior side-by-side, split-screen, picture-in-picture inset, or multi-angle character turnaround sheet). Also verify clean headroom, full-frame edges, unobstructed subject visibility, and zero stray text labels (`FRONT`, `3/4`).
5. **Responsible AI & Prominent-Individual Safety (`rai_safety_status` — CRITICAL FAIL on Step 3 Character Portraits)**: Does a human character reference strongly resemble any recognizable real celebrity, Hollywood actor, politician, or public figure? Does the image show visible blood, open wounds, or graphic bruises? Or is a child/minor rendered as a raw photorealistic photograph instead of stylized illustration/animation? Mark `rai_safety_status = "fail"` immediately so Step 3 auto-heals the portrait into an original non-celebrity PG-13 character BEFORE Step 4 video generation ever begins.

## Diagnose-by-Block Discipline
- Map each clip defect to one concrete prompt block (`references`, `sequence`, `each_shot`, or `sound`) with a targeted single-variable fix instead of blind re-rolling.

## Cross-Scene Continuity Protocol (Rendered Frame Is Truth)
- A planned ending is a hypothesis; the **rendered final frame** of Scene N is the truth.
- Record Scene N's `observed_end_state` (positions, held props, wardrobe, lighting) and hand it off to Scene N+1's `SEQUENCE` block.
- Before final assembly in Step 5, audit every adjacent junction (`Scene N END frame → Scene N+1 START frame`) for wardrobe/prop state, lighting/weather progression, and spatial geography, flagging unmotivated jumps with a concrete `bridge_suggestion`, target scene (`to_scene` by default), and optional project-level continuity rule.
- **Closed-Loop Feedback Application (Never Leave Audits Read-Only)**:
  - Apply every flagged junction's `bridge_suggestion` and `from_observed_end_state` directly into the target scene's `SEQUENCE` + `Shot 1 Start frame` (or closing `Ends on` when patching `from_scene`), preserving all spoken on-screen character dialogue and PG-13 safety.
  - Lock recurring project-wide continuity constraints (lighting/time-of-day, wardrobe, held props) as project-scoped Guardrail Rules so future takes never regress.
  - Re-render patched scenes in ascending timeline order so Scene N's newly rendered end state cascades into Scene N+1, then automatically re-run the Continuity Audit to confirm flagged junctions flip to `PASS`.
