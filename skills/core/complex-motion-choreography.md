---
name: complex-motion-choreography
kind: core
stage: "Step 1, Step 2 & Step 4 — Dynamic Physical & Kinetic Choreography"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use whenever directing high-energy physical sequences — dance, martial arts, sports, parkour, stunts, acrobatics, or creature locomotion — so Gemini Omni 1.2 Flash renders grounded weight transfer, clean foot contact, and category-appropriate kinetic pacing."
source: "seedance-complex-motion-control.docx, path-control-camera.md, madmae-starting-pack.zip (physics-and-motion)"
---

# Complex Motion & Kinetic Choreography

## When to Use
Use this skill whenever a scene involves demanding full-body physical motion (dance, combat, sports, parkour, acrobatics, stunts, creature locomotion, or motion-reference transfer from a Step 2 Temporal video).

## Rules
- **Detect Motion Category First**: Identify the kinetic domain before writing `SEQUENCE` and `EACH SHOT` (dance, martial arts, sport, parkour, stunt, acrobatics, creature locomotion, or ceremonial motion) and adapt all verbs, timing rhythm, foley SFX, and camera energy to that exact domain.
- **Anticipation → Execution → Follow-Through**: Break complex moves into three physically legible phases within the shot (weight shift / wind-up → peak kinetic extension → grounded landing and momentum settle) rather than jumping straight to an isolated pose.
- **Ground Contact & Weight Transfer**: Explicitly anchor feet, hands, and impact surfaces (`heel-to-toe strike planting and pushing off wet stone`, `dust kicks up as heels land`) and match tracking camera speed to subject speed (`side-profile tracking at exact matched speed, motion blur on background only`) to eliminate moonwalking or ice-skating foot slide.
- **Exact Count Lock & Balanced Physics Restraint**: State exact subject counts on every action beat (`exactly three runners, no more, no fewer`) and pair every force with a visible consequence (`impact -> stagger/debris`). Include **one focused physics clause per beat** on the detail most likely to break — never over-specify every joint or the motion stiffens into robotic rigidity.
- **Apply the Camera Safety Rule to Fast Action**: Pair rapid multi-limb motion with a steady medium-wide tracking shot or locked-off camera so limbs stay cleanly readable; avoid combining fast 360-degree camera orbits with intricate limb choreography.
- **Motion Reference Binding**: When a Step 2 Temporal Style video supplies the motion cadence, bind it explicitly in `REFERENCES` as the motion/cadence reference only (`preserve the movement rhythm and weight transfer of the reference video without copying its original performer or location`).
- **Sync Kinetic Foley in SOUND**: Tie crisp diegetic impact cues (footstep plant, cloth whip, breath exhale, impact thud) in chronological order to each physical peak while keeping `No spoken dialogue. No voiceover narration.` for StoryCraft's locked TTS mix.
