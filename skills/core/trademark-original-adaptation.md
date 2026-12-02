---
name: trademark-original-adaptation
kind: core
stage: "Step 1, Step 3 & Step 4 — Trademarked Character & IP Replacement with Original Non-Infringing Designs"
models:
  - gemini-3-flash-preview
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-2.5-flash-image
  - gemini-omni-1.2-flash
description: "Use whenever a creator premise, uploaded script, or existing asset references a copyrighted or trademarked character, franchise hero, mascot, or branded prop — or when Vertex AI returns IMAGE_PROHIBITED_CONTENT ('interests of third-party content providers') — to replace it with a completely original, legally distinct character/design that preserves the story's archetype, personality, and comedy while generating cleanly on the first try."
source: "StoryCraft Production IP/RAI Failure Logs (Vertex AI IMAGE_PROHIBITED_CONTENT third-party content provider blocks)"
---

# Trademark Character & IP Replacement (Original Character Adaptation)

## When to Use
Use this skill during **Step 1 Story Blueprint planning**, **Step 3 Cast/Prop/Set image generation** (including automatic self-healing when Vertex AI blocks an image for third-party content provider policies), and **Step 4 scene compilation** whenever a story mentions recognizable copyrighted or trademarked characters (e.g., comic superheroes, studio mascots, movie franchises, or branded icons).

## Rules

### 1. Replace Trademarked Characters Upfront With Original Archetypes
Vertex AI image and video models reject copyrighted third-party characters with `IMAGE_PROHIBITED_CONTENT` (*"Unable to show the generated image due to interests of third-party content providers"*). Do NOT attempt to imitate, disguise, or slightly tweak a trademarked character's iconic costume. Instead, **genuinely replace** the character with a **fresh, completely original fictional character** who fills the exact same story role, tone, and physical comedy:
- **New Original Name**: Replace the trademarked name everywhere (asset name, portrait/full-body prompts, and scene action/dialogue prompts) with an original character name (e.g., an agile rooftop city hero → *"Kestrel"* or *"Rooftop Acrobat"* rather than a copyrighted spider hero; a brooding night detective → *"Nightwatch"* in a weathered trench coat rather than a copyrighted bat hero; an upbeat cartoon mouse → *"Pip the Field Mouse"* in a stitched forest-green waistcoat).
- **Distinct Original Color Palette**: Never pair a franchise's signature trademark color duo (for example, avoid crimson-and-cobalt webbed suits, red-and-gold armored chest-reactor suits, or yellow-and-black pointed bat cowls). Pick a **fresh, story-matched color scheme** (e.g., charcoal-slate & warm amber, forest-teal & burnished brass, ochre & midnight navy).
- **Distinct Original Costume & Gear**: Replace iconic trademark patterns, masks, and emblems (webbed masks, spider/bat/S-shield chest insignias, lightsabers, copyright helmets) with original functional details (e.g., a hooded parkour windbreaker, matte charcoal half-visor goggles, woven kinetic grapple gauntlets, weathered canvas messenger strap, or glowing amber prism baton).
- **Preserve the Story's Heart**: Keep the creator's exact humor, voice rhythm, personality, physical agility, relationships, and plot beats 100% intact — only the copyrighted IP identity and visual costume are replaced with an original creation.

### 2. Automatic Step 3 Self-Heal on `IMAGE_PROHIBITED_CONTENT` or Celebrity/Actor Likeness QA Failure
If an existing project already contains a trademarked asset (or triggers `IMAGE_PROHIBITED_CONTENT` / *"interests of third-party content providers"* during Step 3 image generation, OR triggers a Step 3 Vision QA `rai_safety_status="fail"` because the generated portrait resembles a recognizable real movie actor/celebrity):
1. Detect the third-party IP block or celebrity-likeness QA failure immediately.
2. Redesign the asset into a **genuinely original non-trademarked, non-celebrity character or prop** (breaking the memorized actor/franchise visual cluster with a fresh original name, changed hair color/texture, distinct facial geometry & eyewear/costume palette, zero copyrighted scars/patterns/emblems, and ZERO mentions of any real actor name).
3. Update the asset record (`name`, `description`, `visual_prompt`, `portrait_prompt`, `full_body_prompt`) and synchronize any scene prompts that named the trademarked character so Step 3 Full Body and Step 4 Omni video clips also generate cleanly with zero IP or prominent-individual blocks.
4. Retry image generation automatically with the original adapted design (preserving any requested three-quarter 3/4 camera angle) and clearly inform the creator of the replacement name/design.

### 3. Trademarked Props, Logos & Branded Sets
- Replace copyrighted brand logos, franchise vehicles, and studio emblems with tactile, generic, or original fictional equivalents (e.g., *"neon neighborhood slice-shop sign reading 'MIDNIGHT SLICE'"*, *"vintage matte-teal city courier scooter"*, *"scuffed brass utility grapple reel"*).
