# StoryCraft — Product Requirements Document (PRD)

| Field | Detail |
|---|---|
| **Product Name** | **StoryCraft** |
| **Document Status** | v1.0 — Approved for MVP Build |
| **Target Release** | Local-First Interactive Studio MVP (Designed for Cloud SaaS Scale) |
| **Core AI Platform** | Google Gemini Interactions API (`gemini-4-hydrogen`, `gemini-nano-banana-2.1`, `gemini-omni-1.2-flash`, `gemini-3.8-flash-tts`) |

---

## 1. Strategic Context

### 1.1 Market Inflection Point
Modern generative video models (`gemini-omni-1.2-flash`) and reference-conditioned image models (`gemini-nano-banana-2.1`) have crossed the visual quality threshold required to produce broadcast-grade stylized short films—felt stop-motion fables, illustrated historical mini-docs, animated explainers, and brand stories—without a traditional animation studio.

Yet **cohesive multi-scene storytelling remains painfully broken**. Generating one impressive 10-second clip is easy; generating an 8-scene, 75-second story with one consistent art style, recognizable recurring characters, clean props, accurate physical actions, and a unified narrator voice requires an exhausting, brittle manual workflow.

### 1.2 The Orchestration & Continuity Gap
As demonstrated in *AI Madame's* King Arthur and Montgolfier Brothers films, creators today must manually duct-tape an LLM chat window (Claude) to a generative studio (Google Flow):
- They maintain fragile prompt instructions in `.skill`/`.zip` files pasted into fresh chats.
- They copy-paste 20–40 prompts by hand across two browser tabs.
- They manually attach a master Style Key image to every character, prop, and location generation.
- They manually download every generated asset and re-upload them back into an LLM to catch subtle defects before video generation.
- They manually `@`-tag assets and re-select the narrator voice on every single scene.
- They export isolated 10-second clips and stitch/mix the movie elsewhere.

### 1.3 Strategic Thesis & Competitive Moat
**Text-to-video generation is rapidly commoditizing; visual continuity, credit efficiency, and production orchestration are where durable product value lives.**

StoryCraft does not compete with raw single-clip generators or heavy NLE timeline editors (Premiere/DaVinci). It owns the **AI Pre-Production & Continuity-First Production Studio** layer:
1. **Left-Shifting Quality Assurance**: Catching story flaws, archetype drift, and asset defects *before* video generation reduces wasted video credits by an order of magnitude.
2. **Compounding Failure Rulebook (Data Moat)**: Every generation failure caught by the creator or Vision QA is distilled into a structured, reusable guardrail rule that compiles automatically into future prompts—turning personal trial-and-error into institutional creative memory.
3. **Asset Continuity Graph**: Treating the Style Key, Characters, Props, Locations, and Scenes as first-class linked objects (rather than ephemeral chat messages) enables deterministic asset-to-scene binding, automatic 6-reference budget validation, and 1-click surgical regeneration.

### 1.4 North Star & Success Metrics

| Metric | Baseline (Manual LLM + Flow) | StoryCraft MVP Target |
|---|---|---|
| **First-Try Scene Acceptance Rate** | ~30–45% (frequent prompt/action retries) | **≥ 75%** via baked-in Failure Rulebook + Asset QA |
| **Pre-Video Defect Catch Rate** | Manual (frequently missed until video renders) | **≥ 85%** of stray-subject / drift defects caught at Stage 3 Vision QA |
| **Time to Produce a 60–90s Story Film** | 3–5 hours (30–50 copy-pastes + external stitch) | **< 25 minutes** end-to-end inside one studio |
| **Narrator Voice Consistency** | Fragile (manual voice pick per clip; acoustic drift) | **100%** identical voice via locked `gemini-3.8-flash-tts` track |
| **Manual Context Switches** | 30+ switches across Chat, Flow, and NLE | **0** (single unified studio) |

---

## 2. User Personas

### Persona A: Solo AI Storyteller & Visual Creator ("Nova") — **SELECTED PRIMARY PERSONA**
- **Profile**: Independent YouTube, Instagram Reels, and TikTok creator producing 45s–3m stylized short films (fables, historical micro-docs, mythology, cozy felt/claymation/watercolor stories). Technically comfortable with AI prompts, not a traditional 3D/VFX animator.
- **Goals**: Ship visually unforgettable, cohesive story films weekly; establish a signature aesthetic; minimize wasted API/generation credits; stay in creative director flow instead of fighting tooling.
- **Frustrations**: Burning credits on bizarre prompt failures; tedious copy-pasting between chat and video UIs; noticing a ruined asset only after generating 3 scenes; choppy voice shifts between clips.
- **Willingness to Adopt**: Very high; already hacks together multi-tool workflows and shares finished films publicly (built-in word-of-mouth loop).

### Persona B: Indie Brand & Growth Marketer ("Maya")
- **Profile**: Founder or lean marketing producer creating stylized 60s founder stories, product origin narratives, and social ad campaigns without a \$25k animation agency budget.
- **Goals**: Strict brand-palette adherence, clean product/prop depiction without hallucinated people, fast iteration on voiceover copy without re-rendering video.
- **Frustrations**: Brand style inconsistency across shots; inability to tweak one narrator sentence without redoing the entire video clip.

### Persona C: Educator & Interactive Story Author ("David")
- **Profile**: History/science educator, curriculum designer, or children's author turning lessons and illustrated tales into engaging short films.
- **Goals**: Historical/factual costume accuracy (no "Santa Claus" kings), clear on-screen date/term cards (`"France, 1782"`), calm and consistent storytelling voice, kid-safe clean visuals.
- **Frustrations**: Complex video software; unpredictable visual hallucinations that break educational credibility.

### Persona D: Agency Creative Director / Pitch Producer ("Elena")
- **Profile**: Builds animated mood reels and concept storyboards for client pitches under 24-hour turnarounds.
- **Goals**: Lock one art direction quickly, show consistent characters across 6–10 beats, swap a single beat on client feedback.
- **Frustrations**: Reprompting from scratch when one scene changes; no structured storyboard-to-asset traceability.

### Why Persona A ("Nova" — Solo AI Storyteller) Is the Beachhead
1. **Highest Pain Intensity & Frequency**: Produces full multi-scene films every week and feels every wasted credit directly out of pocket.
2. **Exact Workflow Match**: The transcript documents Nova's exact mental model (1-liner intake → roadmap → Style Key → character/prop/location assets → QA → scene generation → consistent narration → finished cut).
3. **Natural Expansion Path**: Solving continuity, Vision QA, audio-first pacing, and failure guardrails for Persona A solves 90% of Personas B, C, and D simultaneously—while Persona A's public films create organic demand.

---

## 3. Pain Points Analysis (Grounded Directly in the Transcript)

Every pain point below maps directly to concrete friction observed in the *AI Madame* transcript:

| ID | Pain Point | Evidence from Transcript | Root Cause | Product Solution |
|---|---|---|---|---|
| **PP-01** | **Archetype Collapse & Visual Clichés** | *"My wise old king came out looking straight up like Santa Claus."* (1:31) | Vague semantic labels ("wise old king") bias image/video models toward dominant visual stereotypes. | **Anti-Archetype Specificity Rules** in Stage 1 Asset Bible & Prompt Compiler force concrete period garment, crown, silhouette, and palette details. |
| **PP-02** | **Static End-States Instead of Physical Action** | *"Arthur was supposed to actually pull the sword from the stone, but instead, he's just casually standing there holding it in front of everyone."* (1:42) | Describing the narrative outcome instead of time-phased physical motion yields posed, static video clips. | **Action-Progression Compiler Rule** rewrites scene prompts into time-coded kinetic beats (`[0-3s]`, `[3-7s]`, `[7-10s]`) describing muscles, grip, tension, and movement. |
| **PP-03** | **High Credit & Time Burn on Late Failures** | *"Every failure burns credits and time."* (1:51) | Failures are discovered only after paying for expensive video generation instead of at cheap planning/image stages. | **Left-Shifted Stage Gates**: Editable blueprint approval + locked Style Key + automated Image Vision QA *before* Stage 4 video generation, plus 720p preview vs 1080p/4K final render. |
| **PP-04** | **Silent Asset Contamination ("Ghost Characters")** | *"The royal balloon had tiny passengers in the basket. If I kept them, they could show up in scenes where they don't belong."* (4:33) | Prop and location reference images occasionally hallucinate unwanted tiny people or background artifacts that bleed into every downstream scene referencing that asset. | **Automated Vision QA Inspector (`gemini-4-hydrogen`)** checks every generated prop/location/character image for unintended subjects, flags the exact defect, and provides a 1-click auto-patched regeneration prompt. |
| **PP-05** | **Tedious Manual Asset QA Round-Trips** | *"Now I go back to Claude and upload all my assets so it can check them."* (4:33) | No integrated visual inspection inside the generation workspace; creator must export, switch apps, upload 10–15 files, and read text feedback manually. | Vision QA runs automatically inline on every Asset Card the moment `gemini-nano-banana-2.1` returns an image, showing `PASS` / `WARN` / `FAIL` badges directly in the UI. |
| **PP-06** | **Style Drift Across Cast & Sets** | *"One key image locks in the look and colors for the whole film... Every character is generated the same way. The style image attached, one prompt per character."* (2:58, 3:41) | Forgetting to attach the Style Key or varying style phrasing causes characters and locations to clash visually. | **Locked Master Style Key** is automatically bound as Reference #1 in every Stage 3 `gemini-nano-banana-2.1` asset call and every Stage 4 `gemini-omni-1.2-flash` scene call. |
| **PP-07** | **Manual Copy-Paste & `@`-Tagging Fatigue** | *"Paste it right in... tag the assets by typing `@` and picking each one from the list... I made every scene the exact same way."* (3:10, 5:03, 5:46) | Workflow is split across an LLM chat window and a separate video UI with no shared project state. | **Unified Project Graph**: Each scene stores its linked asset IDs (`max 5 + Style Key = 6`) and auto-uploads/binds them via Gemini Files API (cached for 48h) with natural-language order bindings. |
| **PP-08** | **Fragile Narrator Voice Consistency** | *"Open the voice and pick one narrator voice from the list. Use the same voice for every scene so the narration sounds like one storyteller."* (5:16) | Remembering to re-pick voice settings per clip is error-prone, and independent video clips still drift in acoustic timbre/cadence; editing one word forces regenerating the whole video clip. | **Project-Locked `gemini-3.8-flash-tts` Narrator**: One locked voice + style metadata generates all narration WAVs; Omni Flash renders ambient SFX/music only (`No dialogue/narration`), mixed cleanly with ducking. |
| **PP-09** | **Pacing & Spoken-Duration Mismatches** | *"Custom pacing templates... set the duration to 10 seconds... Every scene, the exact voiceover lines and the text on screen."* (2:05, 2:44, 4:55) | Hardcoding 10s clips without measuring actual voiceover duration causes rushed narration, awkward dead air, or clipped sentences. | **Audio-First Pacing Engine**: Generates TTS narration *first*, measures exact WAV duration `T_audio`, and auto-sets scene video length to `clamp(ceil(T_audio + 1.0), 3, 15)` seconds (editable by creator). |
| **PP-10** | **Brittle Prompt-Skill Packaging & Setup** | *"Just rename `.skill` to `.zip`, unpack it, and paste those contents right into your prompt."* (2:19) | Creative workflow logic, pacing templates, and failure logs are trapped in static markdown files instead of structured software state. | **First-Class Failure Rulebook & Pacing Templates** stored in SQLite, editable in the UI, versioned per workspace, and automatically injected by the Prompt Compiler. |
| **PP-11** | **No Compounding Learning Loop** | *"I documented each mistake, built the fixes into one skill, and now they work first try."* (1:51) | Most creators never systematically log failures back into reusable rules, repeating mistakes across projects. | **Reject-and-Learn Loop**: Rejecting any clip lets the user describe *"What went wrong?"*; Gemini patches that scene AND proposes a generalized rule to save into the global Failure Rulebook. |
| **PP-12** | **Disconnected Final Film Assembly** | *"I made every scene the exact same way, checking each one before moving on. Now, let's sit back and watch the result together."* (5:46) | Generated clips are isolated files; creators still need an external editor to concatenate clips, level audio, add crossfades, and export subtitles. | **Built-In Stage 5 Film Assembler** concatenates approved clips, mixes locked narrator audio over ducked ambient SFX, generates `.srt` subtitles, and exports one finished MP4. |

---

## 4. Critical User Journeys (CUJs)

### CUJ 1: Idea to Approved Production Blueprint (Stage 1)
- **Trigger**: Creator opens StoryCraft and clicks **New Film**.
- **Flow**:
  1. Creator enters a 1-line story premise (e.g., *"The Montgolfier brothers invent the hot air balloon in 1782 France"*), picks target length (`60s`), audience (`All ages`), aspect ratio (`16:9`), and pacing template (`Historical Mini-Doc`).
  2. Studio runs an **Adaptive Clarifier** (`gemini-4-hydrogen`) that asks only 3–4 focused questions (visual medium/texture, color mood, narrator persona/tone) rather than an overwhelming form.
  3. Creator answers (or selects quick chips like *"Handcrafted wool felt stop-motion"*, *"Warm candlelit parchment & royal blue"*, *"Warm storybook narrator"`).
  4. Studio generates a complete **Director Blueprint**: Style Bible, Cast & Set Asset Bible (Characters, Props, Locations), and Scene-by-Scene Storyboard (narration, on-screen text, active assets ≤ 5, action beats, ambient audio).
  5. Creator skims the roadmap, tweaks two narration lines and removes one redundant location, and clicks **Approve Blueprint**.
- **Outcome**: Complete, coherent production plan locked before spending a single image or video credit.

### CUJ 2: Locking World Aesthetic via Master Style Key (Stage 2)
- **Trigger**: Creator enters Stage 2 with an approved Style Bible.
- **Flow**:
  1. Studio pre-populates the Master Style Key prompt incorporating texture, lighting, lens depth, and color palette.
  2. Creator clicks **Generate Style Key** (`gemini-nano-banana-2.1`, `16:9`).
  3. Creator inspects the generated hero image. If lighting feels too cold, creator tweaks one phrase (or uploads a personal reference image) and regenerates.
  4. Creator clicks **Lock Style Key**.
- **Outcome**: A canonical Style Key image is pinned as the visual anchor for all downstream characters, props, locations, and scenes.

### CUJ 3: Consistent Cast & Set Foundry with Automated Vision QA (Stage 3)
- **Trigger**: Style Key is locked; Stage 3 displays asset cards grouped by **Characters**, **Props**, and **Locations**.
- **Flow**:
  1. Creator clicks **Generate All Assets** (or generates cards individually). Each asset is created via `gemini-nano-banana-2.1` using the locked Style Key as reference.
  2. Immediately upon image completion, **Automated Vision QA** (`gemini-4-hydrogen`) inspects each asset side-by-side with the Style Key.
  3. **Exception Recovery (The "Balloon Basket" Catch)**: The *Royal Blue Balloon* prop card comes back flagged **`FAIL` — Stray People Detected**: *"Two tiny human figures appear inside the wicker basket; they may bleed into animal-only scenes."*
  4. The card automatically displays a **Suggested Prompt Patch** (`"completely empty wicker basket with no people, no passengers, no silhouettes"`).
  5. Creator clicks **Auto-Patch & Regenerate**. The regenerated balloon passes Vision QA (`PASS`).
  6. Creator reviews all green cards and clicks **Approve Asset Library**.
- **Outcome**: Every character, prop, and location shares one world aesthetic and is verified clean before video generation begins.

### CUJ 4: Audio-First Scene Production & Review (Stage 4)
- **Trigger**: Asset Library is approved; creator opens Stage 4 Scene Studio.
- **Flow**:
  1. Creator locks the project's single **Narrator Voice** (e.g., `Charon` / `Kore`, tone: *"warm, measured storybook narrator"*) and clicks **Generate All Voiceovers** (`gemini-3.8-flash-tts`).
  2. Studio plays back each WAV and automatically computes optimal clip duration (`3s`–`15s`, e.g., `8s` for a short beat, `11s` for a longer beat) so narration never clips.
  3. For each scene, the **Prompt Compiler** automatically binds `[Style Key, active Characters, active Props, Location]` (enforcing `≤ 6` images) in natural-language order and applies all active Failure Rules (time-coded physical motion, anti-archetype descriptors, `"No dialogue/narration"`, exact on-screen text).
  4. Creator previews the compiled prompt (editable if desired) and clicks **Generate Scene** (or **Generate Batch**, `720p` draft or `1080p` final) powered by `gemini-omni-1.2-flash`.
  5. Creator watches each scene synced with its narrator track and marks passed scenes **Approved**.
- **Outcome**: Scenes render cleanly on the first attempt with synced pacing and guaranteed asset continuity.

### CUJ 5: Failure Recovery & Compounding Rulebook Learning (Stage 4 Loop)
- **Trigger**: A generated scene exhibits an unwanted artifact (e.g., a character holds a sword statically instead of pulling it upward).
- **Flow**:
  1. Creator clicks **Report Issue & Regenerate** on that scene card and types: *"Arthur is just standing holding the sword instead of pulling it out of the stone."*
  2. `gemini-4-hydrogen` analyzes the issue, rewrites that scene's action beats with explicit kinetic progression (`[0-3s] grips hilt with both hands, knees braced... [3-7s] leans back, blade slides smoothly upward out of stone...`), and drafts a generalized **Failure Rule** (*Category: Action*).
  3. Creator toggles **"Save rule to global Failure Rulebook"** and clicks **Regenerate Scene**.
- **Outcome**: Only that one scene is re-rendered (other scenes untouched), and the Failure Rulebook permanently protects future scenes and projects from the same mistake.

### CUJ 6: Final Cut Assembly & Export (Stage 5)
- **Trigger**: All scenes are approved.
- **Flow**:
  1. Creator opens Stage 5 **Filmstrip Timeline**, previews the full sequence end-to-end, adjusts ambient audio ducking (`-14 dB` under narrator voice), chooses transition style (hard cut or `0.3s` crossfade), and toggles optional `.srt` captions.
  2. Creator clicks **Assemble Final Film**.
  3. Backend stitcher concatenates approved clips, aligns and mixes the unified TTS voiceover track over ducked ambient audio, and outputs a finished MP4 + `.srt`.
  4. Creator watches the final film inline and clicks **Download MP4**.
- **Outcome**: Publication-ready film produced end-to-end inside one studio.

---

## 5. Prioritized Features & Scope

### P0 — MVP (Built in This Workspace)
| Feature | Solves Pain Points | Description |
|---|---|---|
| **F1. Story Intake & Adaptive Clarifier** | PP-03, PP-09 | 1-liner premise + pacing templates + targeted follow-up questions → editable JSON StoryBlueprint. |
| **F2. Master Style Key Studio** | PP-06 | Generate, iterate, upload, and lock 1 master Style Key image via `gemini-nano-banana-2.1`. |
| **F3. Asset Foundry (Characters / Props / Locations)** | PP-01, PP-06 | Style-Key-conditioned asset generation (`gemini-nano-banana-2.1`) with custom upload override and versioning. |
| **F4. Automated Multimodal Vision QA Gate** | PP-04, PP-05, PP-01 | `gemini-4-hydrogen` inspects every asset against the Style Key for stray people, archetype drift, style mismatch, and framing—returning `PASS`/`WARN`/`FAIL` + 1-click auto-patched prompt. |
| **F5. Living Failure Rulebook & Prompt Compiler** | PP-01, PP-02, PP-07, PP-10, PP-11 | Persistent editable Failure Rulebook + deterministic Omni 1.2 Flash prompt compiler (6-ref cap enforcement, natural-language image binding, time-coded action rules, clean sonic bed directive). |
| **F6. Audio-First Locked Narrator (`gemini-3.8-flash-tts`)** | PP-08, PP-09 | Single locked project narrator voice, per-scene WAV generation, exact duration measurement, automatic video duration recommendation (`3s`–`15s`). |
| **F7. Scene Video Production & Reject-to-Learn Loop** | PP-02, PP-03, PP-07, PP-11 | `gemini-omni-1.2-flash` R2V generation via Interactions API + 48h Files API URI caching, live SSE job progress, per-scene review, and issue-to-rulebook regeneration. |
| **F8. Timeline & Final Film Assembler** | PP-12 | Visual filmstrip timeline, narrator + ducked ambient SFX mixing, `.srt` subtitle export, and 1-click MP4 stitch via embedded PyAV (zero shell calls). |
| **F9. Zero-Spend Mock / Dry-Run Mode** | PP-03 | Full interactive simulation of all 5 stages (including a simulated Vision QA catch & auto-patch loop!) without burning API credits until a live GCP project or `GEMINI_API_KEY` is configured. |
| **F10. Turnkey GCP Cloud Stack** | PP-03, PP-07 | Supports GCP Vertex/Enterprise ADC (zero API keys needed) or GCP Secret Manager, private uniform-access GCS Media Vault (`gs://<project>-storycraft-media`), least-privilege Service Account bootstrap (`setup_gcp.sh`), and private Cloud Run deployment (`deploy_cloudrun.sh`). |

### P1 — Fast Follow (Post-MVP)
- **Scene-Level Video QA**: Automated multimodal inspection of generated MP4 clips (checking action completion, text spelling accuracy, and visual continuity).
- **Bespoke Full-Film Score (`lyria-3.5`)**: Generate a continuous instrumental soundtrack matching scene mood markers so music flows seamlessly across cuts.
- **Custom Narrator Voice Design (`client.voices.create`)**: Design and save custom brand/storyteller voice personas in `gemini-3.8-flash-tts`.
- **Two-Frame Keyframe Transitions & Video Extensions**: Leverage Omni 1.2 Flash `--first-frame`/`--last-frame` and `previous_interaction_id` for seamless 20–30s continuous camera sequences.
- **Calibrated Fast QA Gate (`gemini-decision-1`)**: Ultra-fast zero-output-token pass/fail triage for high-volume batch runs before invoking full descriptive diagnosis.

### P2 — Cloud SaaS Scale
- Multi-user OAuth 2.0 / OIDC + Cloud IAP + workspace teams + RBAC + credit/cost estimator ledger per scene before generation.
- Cloud SQL (PostgreSQL) + Cloud Tasks async render farm for multi-tenant concurrency.
- Shareable client review links with timestamped comments and community Failure Rulebook packs.

---

## 6. Functional & Technical Architecture

### 6.1 Functional Module & Data Flow Diagram

```mermaid
flowchart TB
    subgraph UI["StoryCraft Web Frontend (Zero-Build SPA, Strict CSP, Zero innerHTML)"]
        V1["Stage 1 View\nIntake Chat & Storyboard Editor"]
        V2["Stage 2 View\nMaster Style Key Lock"]
        V3["Stage 3 View\nAsset Foundry & Vision QA Cards"]
        V4["Stage 4 View\nScene Studio, TTS & Rulebook"]
        V5["Stage 5 View\nTimeline Mixer & MP4 Export"]
    end

    subgraph CORE["FastAPI BFF & Orchestration Layer (Local 127.0.0.1 or Private Cloud Run)"]
        SEC["Security Middleware\nSession Cookie, CSRF, Rate Limit, Headers"]
        PLAN["Planner Service\nClarifier + Pacing Templates + Blueprint"]
        FOUNDRY["Asset Foundry\nStyle-Key Conditioning + Version Control"]
        VQA["Vision QA Engine\nDefect Checklist + Auto-Patcher"]
        COMP["Prompt Compiler\nFailure Rulebook + 6-Ref Enforcer + NL Binding"]
        SCENE["Scene Studio\nAudio-First TTS Sizing + R2V Dispatch"]
        ASM["Film Assembler\nPyAV H.264/AAC Stitch + Audio Ducking + SRT"]
        JOBS["Async Job Runner + SSE Pub/Sub"]
    end

    subgraph GCP["Storage, Secrets & Persistence (Local Dev <-> GCP Cloud)"]
        DB[("SQLite Repository\nProjects, Assets, Scenes,\nFailure Rules, Jobs, File Cache")]
        VAULT[("Private Media Vault\nLocal Vault OR Private GCS Bucket")]
        SM["GCP Secret Manager\nSession Signing & Optional API Key"]
    end

    subgraph MODELS["Google Gemini Interactions API (Vertex/Enterprise ADC or API Key)"]
        M_G4["gemini-4-hydrogen\nPlanning + Vision QA + Rule Synthesis"]
        M_NB["gemini-nano-banana-2.1\nStyle Key + Reference-Fused Assets"]
        M_TTS["gemini-3.8-flash-tts\nSingle Locked Narrator WAV"]
        M_OMNI["gemini-omni-1.2-flash\n3s-15s R2V Clips (<=6 Ref Images)"]
        M_FILES["Gemini Files API\n48h Cached Reference URIs"]
    end

    V1 & V2 & V3 & V4 & V5 <-->|"JSON + SSE (CSRF Protected)"| SEC
    SEC --> PLAN & FOUNDRY & SCENE & ASM & JOBS
    SEC -.->|"Signing Secret"| SM
    PLAN --> M_G4
    FOUNDRY --> M_NB
    FOUNDRY --> VQA
    VQA --> M_G4
    SCENE --> M_TTS
    SCENE --> COMP
    COMP --> M_OMNI
    SCENE --> M_FILES
    ASM --> VAULT
    PLAN & FOUNDRY & VQA & COMP & SCENE & JOBS <--> DB
    FOUNDRY & SCENE & ASM <--> VAULT
```

### 6.2 Model-to-Business-Problem Technical Decisions

| Business Problem | Chosen Model / Engine | Why This Model Solves It Best | Alternatives Considered & Tradeoffs |
|---|---|---|---|
| **Interactive Story Intake, Structured Blueprints & Rule Synthesis** | **`gemini-4-hydrogen`** (Interactions API, `response_format` JSON schema) | 1M context window + fast balanced latency + strong structured JSON adherence for interactive planning loops; supports `previous_interaction_id` for stateful intake clarification. | `gemini-4-carbon` is deeper but slower/costlier for interactive chat; `gemini-3.5-flash-lite` is cheaper but weaker at complex narrative pacing and subtle visual continuity rules. |
| **Automated Asset Vision QA & Prompt Patching** | **`gemini-4-hydrogen`** (multimodal: Style Key + Candidate Asset) | Needs *both* visual defect detection (catching tiny stray figures in a basket) *and* concrete natural-language reasoning to produce a targeted prompt patch. Comparing two images side-by-side catches style drift immediately. | `gemini-decision-1` gives calibrated yes/no probabilities at 0 output tokens (great P1 pre-filter at scale), but cannot generate an actionable prompt patch by itself. |
| **Master Style Key & World-Consistent Cast/Set Assets** | **`gemini-nano-banana-2.1`** | Native multi-image reference fusion (up to 14 reference images) directly solves world cohesion: passing the locked Master Style Key produces characters, props, and locations sharing the exact felt/lighting/color DNA at `1K`/`2K` and `16:9`/`9:16`. | Legacy `imagen-*` / `gemini-3.1-flash-image` are shut down or lack Nano Banana 2.1's expanded 131k context and multi-image fidelity; `gemini-3-pro-image` can be offered as an optional high-detail toggle. |
| **100% Consistent Narrator Voice & Pacing Accuracy** | **`gemini-3.8-flash-tts`** | Guarantees identical narrator voice identity across every scene, emits native `audio/wav` with expressive `speech_metadata` style control, and decouples script tweaks from expensive video re-generation. Measuring WAV length first solves clip-duration guesswork. | Relying solely on `gemini-omni-1.2-flash` native narration causes subtle voice timbre/cadence drift across independent clips and requires regenerating entire video clips if one word changes. |
| **Multi-Asset Coherent Scene Video Generation** | **`gemini-omni-1.2-flash`** (Interactions API + Files API) | Supports Reference-to-Video with up to **6 reference images** (1 Style Key + up to 5 scene assets), variable **3s–15s** duration matching real TTS audio, crisp diegetic/on-screen text (`"France, 1782"`), `720p`/`1080p`/`4k`, natural-language image binding, and turn-by-turn edits via `previous_interaction_id`. | Older `veo-*` and `gemini-omni-1.1-flash` are deprecated/shut down or lack 3s–15s flexibility and 6-image R2V across 15s clips. |
| **Final Multi-Scene Movie Assembly & Audio Ducking** | **PyAV (`av`, embedded libav/FFmpeg)** | Deterministic H.264/AAC concatenation, smooth visual/audio crossfades, precise narrator-over-ambient ducking (`-14 dB`), and `.srt` export running completely in-process with zero shell subprocesses and zero external FFmpeg install requirements. | External FFmpeg CLI adds OS binary and command-injection surface; browser-only WebCodecs/MediaRecorder is fragile for reliable multi-track MP4 muxing. |
| **Private Media Vault, Auth & Cloud Deployment** | **GCP Vertex/Enterprise ADC + Secret Manager + Private GCS + Cloud Run** | Eliminates static API keys via Application Default Credentials (`storycraft-runner` least-privilege Service Account), enforces private uniform-access GCS media storage, and runs privately behind Cloud Run TLS (`__Host-storycraft_sid` cookies). | Hardcoded local API keys and local-only disk storage break team sharing and leak credentials on deployment. |

### 6.3 Key Architectural Decisions (ADRs)

1. **ADR-01 — Audio-First Duration Sizing**: Instead of forcing every scene into an arbitrary 10-second box, Stage 4 generates `gemini-3.8-flash-tts` narration *before* dispatching `gemini-omni-1.2-flash`. The measured audio length + breathing room (`+1.0s` buffer, clamped to `[3, 15]`) sets the video duration automatically—eliminating cut-off sentences and awkward silences.
2. **ADR-02 — Compiled Guardrails vs. Monolithic System Prompt**: Failure rules are stored as structured rows (`category`, `symptom`, `rule_instruction`, `enabled`) rather than a giant opaque text blob. The `PromptCompiler` deterministically injects relevant rules, enforces the 6-image Omni Flash limit, and emits exact ordered natural-language reference bindings (`"the first image..."`, `"the second image..."`) while stripping deprecated `<IMAGE_REF_N>` tags.
3. **ADR-03 — Gemini Files API 48-Hour URI Cache**: Because the Style Key and lead characters appear in almost every scene, uploading them per scene wastes time and bandwidth. The `media_files` table caches each asset's `files/<id>` URI and expiry timestamp (refreshing proactively at 46 hours) so scene dispatch is near-instant.
4. **ADR-04 — Local-First BFF with Clean SaaS Migration Seams**: Runs locally on Python `3.14` + FastAPI + SQLite + Zero-Build Modular SPA (`127.0.0.1:8000`) with zero Node/npm prerequisite. Every storage, database, and job boundary is abstracted behind narrow interfaces (`db.py`, `media_store`, `jobs.py`, `gemini_client.py`) so scaling to multi-tenant Cloud Run + Cloud SQL + GCS + React/Next.js requires zero rewrite of pipeline logic.
5. **ADR-05 — Security-by-Design from Day One**: Strict BFF isolation of `GEMINI_API_KEY`, localhost-only binding, server-side local session cookie + synchronizer CSRF token, strict CSP without `unsafe-inline`, zero `innerHTML` DOM construction, parameterized SQLite queries, magic-byte-verified UUID file uploads stored outside web root, and allow-listed `shell=False` media assembly.
