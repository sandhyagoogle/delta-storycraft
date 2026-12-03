---
name: rai-safe-prompt-craft
kind: core
stage: "Step 1, Step 2, Step 3 & Step 4 — Responsible AI Safety, Non-Celebrity Character Craft & API Error Prevention"
models:
  - gemini-4-hydrogen
  - gemini-3-pro-image
  - gemini-omni-1.2-flash
description: "Use whenever drafting Step 1 blueprints, Step 2 styles, Step 3 character/prop/set prompts, Step 4 video shot plans, or patching failed renders to prevent Google Responsible AI blocks ('certain prominent individuals', 'prohibited_content', violence/gore, minors in photorealism, copyrighted logos) and technical 400 API rejections before submission."
source: "StoryCraft Production RAI Failure Logs (Vertex AI gemini-omni-1.2-flash & gemini-3-pro-image)"
---

# Responsible AI Prompt Craft & API Rejection Prevention

## When to Use
Use this skill across **every generation stage** — Step 1 Story Blueprint planning, Step 2 Visual & Temporal Style design, Step 3 Cast/Prop/Set image generation (`gemini-3-pro-image`), Step 4 video compilation (`gemini-omni-1.2-flash`), and error-aware scene repair — to prevent `400 prohibited_content` (`certain prominent individuals`, violence/injury, child-safety filters, trademarked likenesses) and technical `400 INVALID_ARGUMENT` rejections on the first try.

## Rules

### 1. Prevent "Certain Prominent Individuals" Blocks (`prohibited_content`)
Vertex AI's multimodal safety classifier checks **both prompt text AND attached reference images** for facial or identity resemblance to real living public figures, politicians, celebrities, actors, musicians, and athletes.
- **Direct Original, Ordinary, Non-Celebrity Faces (CRITICAL in Live-Action / Photorealistic Styles)**:
  - NEVER cite real actors, celebrities, politicians, directors' famous casting faces, or phrases like `"looks like [celebrity]"`, `"resembling [actor]"`, or `"movie-star chiseled superhero jaw"`.
  - **No Proper-Name Leaks & No Pink-Elephant Negative Prompts**: Never place character proper names (`Character Portrait (Harry Potter):`) into image generation prompt headers, and NEVER repeat a flagged actor's name inside a QA self-heal prompt (mentioning `"not Daniel Radcliffe"` reinforces the actor's face in image model attention!).
  - **Break Memorized Movie-Cast Visual Clusters**: When a story adapts a famous franchise character whose visual combo maps directly to a living actor (e.g., messy jet-black hair + round wire-rimmed glasses + forehead lightning scar), simple wording like `"asymmetric features"` is NOT enough — actively redesign the character's hair color/texture, facial geometry, eyewear shape, wardrobe palette, and name into a genuinely original non-celebrity design on Step 3 Vision QA `rai_safety_status="fail"`.
  - In Step 3 Portrait & Full-Body prompts, explicitly specify **original, ordinary, everyday asymmetric facial geometry** (specific eye shape, brow thickness, nose bridge, jawline, haircut, skin texture, and wardrobe) and honor explicit **three-quarter (3/4) camera angles** (30–40° off-axis) rather than defaulting to straight-on passport headshots.
- **Avoid Real Public-Figure Name + Likeness Collisions**:
  - Never create characters modeled on real living politicians, celebrities, or public officials.
  - If a creator's uploaded script happens to use a fictional character whose surname matches a prominent living public figure (for example, a sharp-dressed man in a dark suit named *"Vance"*), keep the character's **visual description** strictly focused on distinctive fictional appearance and wardrobe rather than repeating the surname alongside photographic suit-and-tie cues, or render the film in a clearly **stylized / graphic-novel / illustrated** medium so face classifiers never false-positive.
- **Prefer Stylized Craft for Superheroes, Fantasy Villains & Storybooks**:
  - Photorealistic 35mm live-action portraits of superheroes, executives in suits, and dark villains trigger facial-likeness false positives far more often than stylized media. Unless the creator explicitly requests photorealistic live-action, favor tactile graphic-novel cinema, painterly animation, handcrafted illustration, or stylized 3D craft.
- **Hooded, Masked, or Spectral Antagonists**:
  - Depict supernatural, spectral, or shadowy villains through atmospheric silhouettes, swirling dark mist, cloaks, or sculpted original masks — never a photorealistic close-up human face.

### 2. Replace Blood, Gore, Wounds & Graphic Violence With Cinematic PG-13 Cues
Blood, open wounds, facial bruising, and graphic weapon threat on photorealistic humans frequently trigger `prohibited_content` or safety rejections.
- **Forbidden Visual Tokens**: Avoid `"blood"`, `"dried blood"`, `"bleeding"`, `"open wound"`, `"gash"`, `"slash"`, `"beaten face"`, `"fresh bruise"`, `"gun pointed at face"`, `"knife stabbing"`, `"corpse"`, `"decapitated"`, or graphic torture/injury in image and video prompts.
- **Cinematic Safe Substitutes**: Communicate high stakes, exhaustion, and aftermath cleanly through **rainwater streaks, dark smudges of soot or ash on cheek/armor, scuffed matte tactical plates, cracked helmet visor glass, rumpled or torn coat hems, heavy tired eyelids, tense jaw posture, defensive energy shimmer, and implied off-screen action**.

### 3. Strict Child & Minor Safety Guardrails
Vertex AI enforces heightened safety checks on **photorealistic images and videos depicting children or minors**.
- Whenever a story features children, toddlers, or young teens (e.g., `"4-year-old boy"`, `"11-year-old student"`), **ALWAYS** pair them with a clearly **stylized, illustrated, storybook, animated, or handcrafted medium** — NEVER photorealistic 35mm photography.
- Keep all scenes involving young characters wholesome, fully clothed, non-distressing, and completely free of injuries, weapons, or graphic peril.

### 4. Copyrighted Franchises, Logos, Trademarks & Real Documents
- Never request real corporate logos, trademarked movie emblems, copyrighted studio watermarks, realistic bank notes, or real government IDs inside image or video prompts.
- When adapting classic or popular story worlds, describe concrete **visual traits** (garment fabrics, architectural stonework, lighting mood, original props) rather than citing trademarked studio names or living movie cast likenesses.

### 5. Zero Explicit, Hate, Harassment, Self-Harm, or Dangerous Content
- Never include nudity, sexualized posing, slurs, hate symbols, self-harm imagery, or actionable dangerous/illegal instructions (such as weapon or explosive fabrication). Keep all staging, dialogue, and props film-safe.

### 6. Prevent Technical `400 INVALID_ARGUMENT` & Generation Errors
- **Strict Reference Budgets**: At most **6 reference images** per Gemini Omni clip (Slot 1 = Style Key + up to 5 assets), and at most **3 reference videos** on `3s–10s` clips or **1 reference video** on `11s–15s` clips.
- **Valid Clip Duration & Spoken Budgets**: Always keep clip duration within `3s–15s`, off-screen narration within `12–21 words` (`<= 14.4s` spoken), and on-screen character dialogue within `<= 24 words` per clip.
- **Clean Ordinal Bindings**: Never emit deprecated tokens (`<FIRST_FRAME>`, `<LAST_FRAME>`, `<IMAGE_REF_1>`, `[#Sources]`). Bind every reference image in natural-language ordinal order (`first image`, `second image`, ...).
- **Zero Cut Words in Single-Take Previews**: Never place edit-cut words (`hard cut`, `montage`, `jump cut`, `crossfade`) inside Step 2 Temporal Style 4-second single-take prompts.

### 7. Recovery Protocol When `prohibited_content` Occurs
If Vertex AI still rejects a scene with `prominent individuals` or `prohibited_content`:
1. Inspect attached **photorealistic character face reference images** first — detach the offending character portrait/full-body reference(s) (or regenerate the character portrait in a clearly original stylized / non-celebrity look).
2. Remove any residual blood, bruising, graphic violence, or real-public-figure name triggers from `action_prompt` and `description`.
3. Restate the character visually through clean original costume, silhouette, lighting, and stylized medium cues before retrying.
