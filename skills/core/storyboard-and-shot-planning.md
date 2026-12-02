---
name: storyboard-and-shot-planning
kind: core
stage: "Step 1 & Step 4 — Storyboarding, Shot Lists & Continuity Transitions"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
description: "Use whenever turning a premise into a shot-by-shot visual breakdown, deciding shot sizes and lens progression, tracking multi-day wardrobe/lighting states, or choosing between end-frame continuation and a fresh hero-frame setup across scenes."
source: "storyboard-prompt-builder-skill.zip, cinema-studio-2-shot-planner.docx, cinema-studio-4-director-v3.zip, madmae-starting-pack.zip"
---

# Storyboard & Shot-List Planning

## When to Use
Use this skill during Step 1 Story Blueprint generation and Step 4 scene revision to structure shot progression, visual rhythm, state changes, and scene-to-scene transitions.

## Rules
- **Shot-Size Contrast Progression**: Vary framing deliberately across adjacent scenes (`Wide Establishing` → `Medium Action` → `Close-Up / Insert Detail` → `Reaction` → `Wide Resolution`) instead of repeating flat medium shots.
- **Separate Technical Choices from Action Prose**: Decide aspect ratio, shot duration (`3s–15s`), lens feel (`24mm wide`, `50mm natural`, `85mm portrait`, `macro insert`), lighting time-of-day, and camera stability up front so the `EACH SHOT` description stays focused on clean physical action.
- **Track Wardrobe & Time-of-Day States as Separate Assets**: Whenever a story spans multiple days, weather shifts, or distinct outfits/damage states, create separate clean single-view Step 3 assets (e.g., `Explorer — Morning Outfit` vs. `Explorer — Raincoat`) instead of asking the video model to invent unreferenced wardrobe changes mid-clip.
- **Continuation vs. Fresh Setup Decision**: Between Scene N and Scene N+1, explicitly decide whether the transition is:
  - **Continuous Real-Time Handoff** (same location/moment → carry Scene N's rendered end frame and `observed_end_state` into Scene N+1's `SEQUENCE`), or
  - **Time / Location Jump** (new set or time of day → establish cleanly from the new Set reference with an intentional visual bridge beat rather than forcing an unnatural frame match).
- **One Beat Per Scene Slot**: Match spoken narration length (~15–24 words per 8–10s slot) to the visual beat so every scene has one unmistakable dramatic turn and a clear closing frame.
