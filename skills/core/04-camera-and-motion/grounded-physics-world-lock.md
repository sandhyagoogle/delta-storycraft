---
name: causal-physics-world-lock
kind: core
stage: "Step 1 & Step 4 — Causal Motion Physics & Rigid World-Lock"
models:
  - gemini-4-hydrogen
  - gemini-omni-1.2-flash
description: "Use on every video scene to anchor stationary props and set architecture rigidly in world space during camera moves and enforce strict Cause -> Physical Contact -> Effect for every object motion — preventing phantom prop sliding, unmotivated object drift, or camera-coupled furniture movement."
source: "StoryCraft Omni 1.2 Flash production failure logs + physics-and-motion craft"
---

# Causal Motion Physics & Rigid World-Lock

## When to Use
Use this skill automatically on **every** scene blueprint and compiled `gemini-omni-1.2-flash` video prompt — especially quiet everyday scenes with resting props and moving cameras — so background objects and resting props never slide, teleport, or drift without a physical cause.

## Rules
- **Rigid World-Lock During Camera Movement**: Whenever the camera dollies, trucks, pans, orbits, or pushes in, explicitly separate **camera movement** from **world stability** (`only the camera and named active subjects move; all architecture, furniture, walls, and untouched resting props stay rigidly anchored in world space with natural parallax — zero sliding, floating, or camera-coupled drift`).
- **Every Object Movement Must Have a Visible Physical Cause (`Cause -> Contact -> Effect`)**:
  - **Character manipulation**: An object moves ONLY when a named character physically grasps, lifts, pushes, kicks, or drops it (`Leo bends down, grips the tan canvas bag's strap with both hands, sets it one foot left on the floor, and releases it — the bag moves only while held and stays still once set down`).
  - **Environmental force**: Natural ambient motion must state its physical driver (`a steady sea breeze blows through the open window, rustling only the fern fronds and curtain hem`; `a falling raindrop ripples the puddle`). Never write uncaused passive drift (`the bag shifts`, `leaves float around`).
- **Pin Stationary Props to Their Contact Surface**: For every resting prop visible in frame, state the exact physical surface it rests on and declare its immobility (`the tan canvas bag rests solidly on the wooden floor beneath the window and stays completely stationary in that exact spot throughout the shot`).
- **Choreograph Spatial Clearance Around Anchored Props**: When a character walks near a resting object (e.g., stepping up to a window where a bag sits), explicitly describe how the character's body clears it (`Leo steps beside the stationary bag and leans his torso forward over it with hands on the sill, never displacing the bag`) — otherwise diffusion models silently slide the prop out of the character's path.
- **Declare Moves vs. Stays Still**: On every shot beat, state concisely what moves (with its physical cause) and what remains completely motionless so Omni never hallucinates phantom motion on untouched foreground or background props.
