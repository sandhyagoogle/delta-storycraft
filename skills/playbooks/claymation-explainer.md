---
name: claymation-explainer
kind: playbook
playbook_id: claymation_explainer
stage: "Step 1 & Step 4 — Claymation & Stop-Motion Explainer Playbook"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use when producing misconception-first science, history, or how-it-works explainers in tactile claymation or stop-motion with everyday-object analogies, bold visual transformations, and crisp punctuation-free labels."
source: "claymation-explainer-director"
---

# Playbook: Claymation Explainer

## When to Use
Use this playbook for educational, science, nature, or how-it-works explainers built around a misconception-first narrative hook and tactile clay/stop-motion visuals.

## Rules
- **Teaching Arc**: Open with the common **misconception**, correct it with a clear **but / therefore** causal chain, introduce a concrete **everyday-object analogy** (e.g., shaken soda bottle for trapped volcanic gas), deliver the payoff, and close with a crisp bookend line echoing the hook.
- **Pacing**: ~22–25 words per 10s clip across 3 crisp visual beats (~7–8 words per beat). Focus on 1–2 core concepts per 60s explainer.
- **Visual Craft**: Hand-sculpted tactile claymation / stop-motion sets with subtle surface texture, soft studio lighting, and clean unobstructed headroom (`entire subject fully in frame with space above`). Explicitly name what sits behind the subject so backgrounds never hallucinate extras on low angles.
- **Bold Motion & Labels**: Give each shot one big visible transformation paired with a deliberate camera move. Keep on-screen clay labels to 1–3 uppercase punctuation-free words (`GAS ESCAPES`). State prop continuity explicitly (`cap stays on table once popped`).
- **Audio**: Tactile pops, squishes, foley synced to each physical transformation, playful light score (`No spoken dialogue. No voiceover narration.` for locked `gemini-3.8-flash-tts` voiceover).
