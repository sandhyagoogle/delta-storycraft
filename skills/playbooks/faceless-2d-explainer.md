---
name: faceless-2d-explainer
kind: playbook
playbook_id: faceless_2d_explainer
stage: "Step 1 & Step 4 — Faceless 2D & Infographic Card Explainer Playbook"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use when producing fact-checked faceless 2D vector, hand-drawn, or animated infographic card explainers built around 10-second modular blocks, a persistent anchor or through-line object, big readable numbers, and restrained launch-film sound design."
source: "minimax-h3-explainer-skill.zip, explainer-card-director-5.zip"
---

# Playbook: Faceless 2D & Card Explainer

## When to Use
Use this playbook for science, tech, history, or everyday "why / how does X work" faceless explainer videos rendered in clean flat 2D vector graphics, hand-drawn ink-and-paper illustration, or structured anchor-plus-infographic card layouts.

## Rules
- **Fact-First Script Discipline**: Verify core mechanisms and concrete numbers before scripting; simplify wording without distorting facts, write spoken numbers naturally for narration (`two hundred forty-three`), and never invent unsourced statistics.
- **Modular 10-Second Narrative Blocks**: Structure the film as `Hook (≤ 8-word punchy opening, zero greetings) → Escalating Build Blocks (each adds one concrete idea) → Counterintuitive Turn → Payoff & "Now You'll Notice It" Takeaway`. Target ~20–23 narration words per 10s block (7.8–9.5s natural speech; never speed up or pitch-shift the locked narrator).
- **Persistent Through-Line or Anchor Visual**: Keep either one physical **through-line prop** evolving visibly across every block OR one fixed **anchor illustration** on frame-left that transforms (scale, fill, orbits, color) while big short numbers and step milestones advance on frame-right — never cut away to unrelated visual noise.
- **High-Velocity Shot Variety & Clean 2D Craft**: Alternate shot sizes and angles every 2–2.5s (wide / medium / close-up / overhead) so no frame freezes like a slideshow. Enforce one cohesive color palette (paper ground, crisp ink lines, one signature accent), fully opaque limbs (no ghost limbs), simple stylized hands (no extreme finger close-ups), and top-layer on-screen text capped at 1–5 short words never crossed by moving objects. Ban cheap AI-template clutter (no crossfade smears, neon glow-on-everything, lens flares, or corner text clutter).
- **Restrained Launch-Film Sound Design**: Every sound effect must match a visible visual cause — a single clean pop/snap on card landings, a subtle whoosh only on major transitions (never on every cut), at most one tension riser before the payoff hit, and calm breathing room (`No spoken dialogue. No voiceover narration.` for StoryCraft's locked `gemini-3.8-flash-tts` voiceover).
