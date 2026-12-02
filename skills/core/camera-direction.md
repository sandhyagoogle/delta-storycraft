---
name: camera-direction
kind: core
stage: "Step 1, Step 2 & Step 4 — Shot Planning, Camera Motion & Path Control"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use whenever choosing shot sizes, camera angles, blocking, moving-camera paths, or cut triggers so Gemini Omni 1.2 Flash executes clean camera choreography without warping hands or breaking 180-degree geography."
source: "camera-direction + path-control-camera, cinema-studio-4-director"
---

# Camera Direction & Path Control

## When to Use
Use this skill whenever planning scene camera motion (`SEQUENCE` and `EACH SHOT`), Step 2 Temporal Style previews, or fixing camera-related defects in rejected clips.

## Rules
- **Camera Safety Rule**: The more complex the body motion, hand action, or prop physics, the simpler the camera must be. Use a `static camera` or `locked-off framing` for fine hand work, multi-character choreography, or impact beats.
- **Reliable Cinema Vocabulary**: Prefer concrete terms Gemini Omni executes cleanly: `wide establishing shot`, `medium wide`, `medium close-up`, `extreme macro close-up`, `low angle`, `over-the-shoulder`, `static locked-off camera`, `slow dolly push-in`, `lateral tracking`, `tilt up/down`, `rack focus`.
- **Separate What Moves vs. What Stays Still**: In every `SEQUENCE`, explicitly name which foreground/background elements stay grounded while the camera or subject moves.
- **Zero Jump-Cut Rule for Continuous Shots & Step 2 Temporal Reference Videos**: Inside any Step 2 Temporal Style prompt or single-take shot, describe **one unbroken continuous camera path** (e.g., `slow dolly push-in`, `gentle lateral tracking`, `sweeping crane glide`, `static locked-off camera`) ending on an explicit stopping cue — **never** mention `"cut transitions"`, `"clean cuts"`, `"hard cuts"`, `"eyeline cuts"`, `"rhythmic cuts"`, or `"transitions"` inside a continuous motion description, because Gemini Omni interprets edit terminology as a command to insert an abrupt mid-clip jump cut.
- **Follow One Subject + Give a Stopping Cue**: For tracking or moving-camera shots, follow one focal subject, state the exact visual stopping cue (`camera stops when the leaf lands / subject reaches the doorway`), and specify what stays in frame afterward.
- **180-Degree & Sightline Continuity**: Preserve screen direction (left-to-right facing) and spatial geography across cuts and connected rooms.
- **Shot Contrast Builds Cinema**: Vary shot sizes across adjacent scenes (wide establishing → detail insert → reaction close-up → wide aftermath) rather than repeating identical medium shots.
