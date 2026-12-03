---
name: start-frame-cast-binding
description: Use whenever animating a shot that combines a Starting Frame, Master Blocking Plate, or Cut-Anchor frame already containing characters together with separate Cast character reference images — prevents both facial/wardrobe identity drift (when cast refs are omitted) and duplicate/cloned cast members spawning into frame (when cast refs are bound naively).
stage: Step 1 & Step 4 — Start-Frame Animation, Multi-Cast Identity Preservation & Anti-Duplication
models:
  - gemini-omni-1.2-flash
  - gemini-4-hydrogen
source: StoryCraft Production R2V Failure Logs (Gemini Omni 1.2 Flash Start-Frame + Cast Reference Conditioning)
---

# Start-Frame & Cast Identity Anti-Duplication Craft

## When to Use
- Any Step 4 shot using **`Continuous Start Frame`** (`continuous_start_frame`) where 1 or more cast characters are already visible in Slot 1's opening frame.
- Any Step 4 shot using a **`Master Blocking Plate`** or **`Cut Anchor (New Angle)`** frame that already depicts the characters staged inside the constant set.
- Any multi-character (2+ cast) animation where characters turn their heads, walk, change facial expression, or move closer to the camera over a 6s–15s clip.

## The Core Multi-Reference Dilemma (Why This Happens)
Multi-image Reference-to-Video (R2V) models face two opposing failure modes when animating populated frames:
1. **If you send ONLY the Starting Frame (without Cast reference images)**: The opening frame captures characters at one fixed pose, lighting angle, and distance. As soon as a character turns their head, speaks, or walks toward camera, the model lacks a clean facial lookup sheet — so their face, hair, and costume **drift and morph mid-clip**.
2. **If you send the Starting Frame PLUS standalone Cast portraits/full-body images naively**: Saying *"Use the first image as the starting frame; use the fourth image for Romeo; use the fifth image for Juliet"* fails to tell the model that Images 4 and 5 are the **same two people already standing in Image 1**. The model treats the extra cast images as additional subjects to place in the scene — spawning **duplicate/cloned cast members** entering from off-screen or standing in the background.

## The Five Laws of Start-Frame + Multi-Cast Identity Binding

### 1. Keep Cast References Attached — Strictly ONE Identity Image Per Character
- **NEVER drop cast references** on a populated starting frame or Master Blocking Plate if characters turn, speak, or move — identity drift will follow within 2–3 seconds.
- **Strictly 1 image per character** when a populated starting frame, Master Blocking Plate, or cut-anchor frame is active: bind the character's **Portrait (close-up face/hair)** first (or Full Body only if no Portrait exists). NEVER spend 2 slots on BOTH Portrait AND Full Body for the same actor alongside a starting frame that already shows them — triple-representing the same person dramatically increases clone spawning.

### 2. Bind Every Cast Reference Explicitly as an `IDENTITY-ONLY` Lookup for the Already-Present Person
- In `REFERENCES`, NEVER describe a cast slot generically as *"for character Romeo"*.
- Explicitly map each cast reference onto the **exact person already visible inside the starting frame / blocking plate**:
  - **Good**: *"the third image is strictly a facial & costume IDENTITY-ONLY reference for the SAME character Romeo ALREADY visible in the first image (starting frame) — keep Romeo's exact face, hair, and crimson velvet doublet locked as he moves and turns; DO NOT spawn, add, or duplicate a second Romeo."*
  - **Good (Cut Anchor / Master Plate)**: *"the fourth image is strictly a facial & costume IDENTITY-ONLY reference for the SAME character Juliet already staged in the second image — preserve Juliet's exact face, hair, and ivory gown across this new camera angle; DO NOT duplicate or spawn a second Juliet."*

### 3. Enforce an Explicit Cast Headcount & Single-Instance Lock
- Right inside `REFERENCES`, declare the exact single-instance population rule for all named characters in the shot:
  - *"Anti-duplication & cast headcount lock (CRITICAL): Romeo and Juliet are ALREADY present inside the starting frame — their separate character reference images are strictly identity-preservation lookup sheets for those EXACT same 2 on-screen people as they animate and turn, NEVER additional people to insert. Depict ONLY ONE Romeo and ONLY ONE Juliet (2 named characters total in frame — ZERO cloned/twin cast members, ZERO duplicate lookalikes entering from off-screen, and ZERO extra copies in the background)."*

### 4. Anchor Each Character by Wardrobe & Screen Side (Zero Face-Swap)
- Whenever 2+ cast members appear in a starting frame or Master Blocking Plate, distinguish them by their **visible wardrobe marker + screen position** already in frame 1 (e.g., *"Romeo in the dark crimson doublet on screen-left"* and *"Juliet in the ivory embroidered gown on screen-right"*).
- This gives the video model a 1-to-1 bijection between each starting-frame figure and their corresponding identity reference image.

### 5. Never Use Entrance Verbs for Already-Present Cast in `EACH SHOT`
- If Romeo and Juliet are ALREADY visible in the starting frame, **NEVER write** `"Romeo enters the room"`, `"Juliet walks into frame"`, or `"Romeo appears beside her"`. Entrance verbs instruct the model to spawn a second copy walking in from the edge of frame!
- Instead, explicitly animate the **already-present figures**:
  - **Broken**: `"Shot 1 [0-8s]: Start frame: Ballroom. Action: Romeo walks into frame and approaches Juliet..."` *(spawns a 2nd Romeo!)*
  - **Fixed**: `"Shot 1 [0-8s]: Start frame: Continuing directly from the exact starting frame where Romeo (crimson doublet, screen-left) and Juliet (ivory gown, screen-right) already face each other. Action: Without any new characters entering, the already-present Romeo takes one slow step closer and lifts his gaze while Juliet turns slightly toward him. Ends on: Tight two-shot hold on the exact same two characters."`

## Quick Prompt Compilation Checklist
- [ ] Populated start frame / Master Plate / cut-anchor active? → Keep **1 crisp identity reference per character** (Portrait preferred).
- [ ] Every character reference explicitly labeled **`IDENTITY-ONLY reference for the SAME character ALREADY visible in the [first/plate] image`**?
- [ ] Explicit **Anti-duplication & cast headcount lock** stating `ONLY ONE [Name A]` and `ONLY ONE [Name B]` with zero clones/lookalikes?
- [ ] `EACH SHOT` animates **existing on-screen cast** with zero accidental entrance verbs?
