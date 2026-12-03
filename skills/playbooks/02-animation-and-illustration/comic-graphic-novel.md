---
name: comic-panel-storyboard
kind: playbook
playbook_id: comic_panel_storyboard
stage: "Step 1 & Step 4 — Comic, Graphic Novel & Motion-Panel Playbook"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
  - gemini-3.8-flash-tts
description: "Use when producing comic-book, manga, or graphic-novel style animated story sequences with locked ink line weight, halftone shading, dramatic panel-composition framing, rolling visual continuity, and crisp graphic SFX."
source: "ai-comic-director-gem.docx, storyboard-prompt-builder-skill.zip"
---

# Playbook: Comic & Graphic-Novel Motion Sequence

## When to Use
Use this playbook for illustrated comic-book, manga, noir graphic-novel, or stylized storyboard-to-motion films that rely on crisp ink outlines, dramatic panel framing, expressive silhouettes, and punchy graphic SFX.

## Rules
- **Graphic-Novel Pacing & Shot Rhythm**: Plan each scene like a deliberate comic page beat — wide establishing shot → angled medium action → tight dramatic reaction close-up → bold splash-frame reveal — varying camera angle and framing size on every cut for unmistakable visual reading flow.
- **Rolling Artist Continuity**: Lock line weight, ink cross-hatching, halftone screen density, shading hardness, and color palette identically across every Step 3 asset and Step 4 scene so the entire film looks drawn and colored by one single artist from opening frame to final reveal.
- **Single-View Asset Discipline**: Even when the final film evokes graphic-novel drama, generate each Step 3 Cast, Prop, and Set asset in Nano Banana Pro as **one single coherent perspective** (never a multi-panel sheet or 4-angle turnaround grid inside one reference image) so Gemini Omni 1.2 Flash animates each beat cleanly without panel-gutter bleed or duplicate figures.
- **Lettering & Graphic SFX Restraint**: Keep any on-screen comic SFX (`CRACK`, `WHOOSH`, `THOOM`) or bold graphic caption cards to 1–4 uppercase punctuation-free words quoted verbatim in clear negative space — never overlapping a character's eyes or face.
- **Audio**: Stylized crisp comic foley (ink-brush swish, snappy page-turn accents, punchy grounded impacts, moody underscore) synced to visual beats (`No spoken dialogue. No voiceover narration.` for StoryCraft's locked `gemini-3.8-flash-tts` voiceover).
