# Season 1: Building with Generative Media — Google Cloud Tech (GCT) YouTube Publishing Calendar (`S1 E 01` – `S1 E 10`)

> **Scope Boundary:** These Google Cloud Tech (GCT) YouTube best practices apply **exclusively** to the 10 Season 1 episodes in this publishing calendar and their bundled scripts (`examples/scripts/season1/`). They are **not** applied globally to other videos or creative films created in StoryCraft.

**Reference Guidelines:** [Best Practices for Creating Developer-Focused GCT YouTube Videos](https://docs.google.com/document/d/1BHuxqfmPfEMc3MnKD7yAB9G5OFVTc1obezkUkDDn8ew/edit?tab=t.0) (`go/gct-youtube-publishing-guidelines`)  
**Format:** 10-episode **Google Cloud Tech YouTube** developer-education series (**long-form 16:9 only — no Shorts**, strictly non-advertorial)  
**Cadence:** 10 Weeks • 1 YouTube Video / Week (Tuesdays)  
**Target Runtime:** **5:00 (300 seconds • 30 scenes × 10s)** — squarely inside GCT's **5–7 minute** sweet spot  
**Primary Audience:** Developers & Cloud Builders (Google Cloud Tech YouTube)  
**Live Reference Demo App:** https://storycraft-rfgeza4v5q-uc.a.run.app/

---

## GCT Publishing Standards Baked Into Season 1 (All 10 Episodes)

| GCT Guideline | How Season 1 Implements It |
| --- | --- |
| **Educational Only (Zero Advertorial)** | Approved **DevByte**, **Demo**, and **Lightboard** formats only (`educational_explainer`, `faceless_2d_explainer`, `vox_collage_doc`). Zero Marketing, Advertorial, or Animation Story formats. |
| **1. Start Strong (10s Hook)** | Scene 1 (`0:00–0:10`) states immediately *what we build* and *why it matters* — no self-intro ("Hi, I'm...") and no branding bumper over 3 seconds. |
| **2. Movement Every 3–5 Seconds** | Every 10-second scene explicitly choreographs 3 visual beat shifts (`0-3s`, `3-7s`, `7-10s`) via animated arrows, circles, code highlights, zoom-ins, and cropped demos. |
| **3. Clean Readable Code & Visuals** | High-contrast dark-mode `18pt` modular code snippets, zero excessive scrolling, **all browser URLs cropped out**, and **zero bullet-point walls**. |
| **4. Callouts & Visual Aids** | Arrows, circles, highlight rings, and concise 2–4 word `ON-SCREEN:` keywords reinforcing spoken explanations. |
| **5. 5-Part Structure** | **0:00–0:20** Hook & Outcome → **0:20–0:40** Finished Demo First → **0:40–1:00** Official Stack Overview → **1:00–4:10** Step-by-Step Build (3 modules + checkpoints) → **4:10–5:00** Pitfalls Recap, Try-It-Yourself Challenge & CTA. |
| **6. Audio Quality & AI Voice Policy** | **CRITICAL:** AI voices are **not approved for public GCT publishing without advance channel-manager LGTM** (unlisted previews are OK). Use StoryCraft's Gemini draft voice for timing/unlisted review, then record clean human voiceover (quality mic + noise gate + light compression) and upload per-scene WAV in Stage 4 — or obtain advance GCT LGTM. |
| **7. Tight Pacing (5–7 Min)** | `5:00` exact runtime, 28 tight narrated scenes (`<= 20` words each) + 2 kinetic live-demo beats (`Scene 4`, `Scene 18`), zero dead air or filler. |
| **8. Verified `.srt` Captions** | Export and upload an accurate `.srt` subtitle file alongside YouTube auto-captions so technical terms (`Vertex AI`, `PyAV`, `Veo`, `Imagen`) render accurately for muted developers. |
| **9. Learner-Outcome Titles & Thumbnails** | Every title emphasizes concrete developer outcomes; every episode defines a minimal-text thumbnail following `go/cloud-video-template`. |
| **10. Avoid Overwhelming Jargon** | Every technical concept is defined concisely with an analogy or visual on first mention. |
| **11. Official Google Cloud Product Names** | Strictly uses official public names (`go/cloud-branding-list` / `cloud.google.com/docs`): **Google Cloud**, **Vertex AI**, **Gemini**, **Imagen**, **Veo**, **Lyria**, **Cloud Text-to-Speech**, **Cloud Run**, **Cloud Storage**, **Secret Manager**, **Identity-Aware Proxy** — zero internal codenames or unapproved acronyms (`GCS`, `GCP`, etc.). |

---

## Reference Prototype Videos (Background Context)

- **[Habits](https://www.youtube.com/watch?v=snMX_FnV7wE)** — Structured explainer pacing & clean narration cadence
- **[The Starlight Courier](https://www.youtube.com/watch?v=K_lw3xGDx4c)** — Consistent hero character, props & multi-scene visual storytelling
- **[Trip to Puerto Rico](https://www.youtube.com/watch?v=0oefBwW82hM)** — Locked visual style atmosphere & smooth location continuity
- **[Romeo & Juliet](https://youtu.be/APL4Kh9tj8I)** — Multi-character dramatic dialogue, acting style & musical score

---

## 10-Week Google Cloud Tech YouTube Schedule (`S1 E 01` – `S1 E 10`)

| ID | Week & Date | Outcome-Focused GCT Title | GCT Format | Playbook (`5:00` • 30 Scenes) | Official Google Cloud Stack | Minimal-Text Thumbnail (`go/cloud-video-template`) | Script File |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **S1 E 01** | Week 1 (Tue, Jan 12) | **Build a 5-Stage Generative Video Pipeline with Gemini & Veo** | DevByte | Visual Explainer | Vertex AI, Gemini, Imagen, Veo, Lyria, Cloud Run | `5 STAGES. ZERO DRIFT.` | [`s1_e01_idea_to_video_pipeline.txt`](scripts/season1/s1_e01_idea_to_video_pipeline.txt) |
| **S1 E 02** | Week 2 (Tue, Jan 19) | **Stop AI Video Drift with Structured Story Blueprints in Gemini** | Lightboard + Demo | 2D Infographic Explainer | Vertex AI, Gemini, Structured Outputs | `JSON > RAW PROMPTS` | [`s1_e02_story_blueprints_and_playbooks.txt`](scripts/season1/s1_e02_story_blueprints_and_playbooks.txt) |
| **S1 E 03** | Week 3 (Tue, Jan 26) | **Lock Visual Style Across 30 AI Video Shots Without Fine-Tuning** | Lightboard + Demo | Vox Paper-Collage Doc | Vertex AI, Gemini, Imagen, Veo, Cloud Storage | `1 KEY. 30 SHOTS.` | [`s1_e03_visual_style_dna.txt`](scripts/season1/s1_e03_visual_style_dna.txt) |
| **S1 E 04** | Week 4 (Tue, Feb 2) | **Keep AI Characters Consistent Across Every Scene (2-Image Lock)** | Demo + DevByte | Visual Explainer | Vertex AI, Imagen, Veo, Gemini, Cloud Storage | `SAME FACE. EVERY CUT.` | [`s1_e04_consistent_cast_lock.txt`](scripts/season1/s1_e04_consistent_cast_lock.txt) |
| **S1 E 05** | Week 5 (Tue, Feb 9) | **Fix AI Background Hallucinations with Single-View Set Locking** | Demo + Lightboard | 2D Infographic Explainer | Vertex AI, Imagen, Gemini, Veo, Cloud Storage | `1 IMAGE = 1 VIEW` | [`s1_e05_single_perspective_sets.txt`](scripts/season1/s1_e05_single_perspective_sets.txt) |
| **S1 E 06** | Week 6 (Tue, Feb 16) | **Sync Narration to AI Video Without Audio Drift (Audio-First Timing)** | DevByte + Demo | 2D Infographic Explainer | Vertex AI, Gemini, Cloud Text-to-Speech, Veo, Cloud Storage | `AUDIO FIRST. ZERO CUTOFF.` | [`s1_e06_audio_first_narration.txt`](scripts/season1/s1_e06_audio_first_narration.txt) |
| **S1 E 07** | Week 7 (Tue, Feb 23) | **Mix Voice, Sound Effects & Lyria Music Cleanly with Python** | Demo + DevByte | Visual Explainer | Vertex AI, Lyria, Veo, PyAV, Cloud Storage | `3 AUDIO BUSES` | [`s1_e07_three_bus_sound_and_music.txt`](scripts/season1/s1_e07_three_bus_sound_and_music.txt) |
| **S1 E 08** | Week 8 (Tue, Mar 2) | **Create Seamless Multi-Shot AI Video Cuts with Start-Frame Chaining** | Lightboard + Demo | Visual Explainer | Vertex AI, Veo, Imagen, Gemini, PyAV | `SEAMLESS AI CUTS` | [`s1_e08_start_frames_continuity.txt`](scripts/season1/s1_e08_start_frames_continuity.txt) |
| **S1 E 09** | Week 9 (Tue, Mar 9) | **Auto-Detect & Fix AI Video Glitches with Gemini Vision QA** | DevByte + Demo | Vox Paper-Collage Doc | Vertex AI, Gemini, Imagen, Veo, Cloud Logging | `AUTO-HEAL AI VIDEO` | [`s1_e09_vision_qa_guardrail_rulebooks.txt`](scripts/season1/s1_e09_vision_qa_guardrail_rulebooks.txt) |
| **S1 E 10** | Week 10 (Tue, Mar 16) | **Deploy a Secure Generative Video Pipeline on Cloud Run & Vertex AI** | DevByte + Demo | Visual Explainer | Cloud Run, Vertex AI, Cloud Storage, Secret Manager, Identity-Aware Proxy | `DEPLOY GENVIDEO` | [`s1_e10_shipping_genmedia_cloud_run.txt`](scripts/season1/s1_e10_shipping_genmedia_cloud_run.txt) |

---

## Episode Briefs & Try-It-Yourself Mini-Challenges

### S1 E 01 (Week 1 • Tue, Jan 12) — Build a 5-Stage Generative Video Pipeline with Gemini & Veo
- **GCT Format & Runtime:** DevByte • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** In 5 minutes, build a deterministic 5-stage generative video pipeline using Gemini, Imagen, Veo, Cloud Text-to-Speech, and Lyria on Vertex AI.
- **Try-It-Yourself Challenge:** Change one premise in the starter repo and generate a 3-scene JSON blueprint with Gemini.
- **Script:** [`examples/scripts/season1/s1_e01_idea_to_video_pipeline.txt`](scripts/season1/s1_e01_idea_to_video_pipeline.txt) (`educational_explainer` • Draft Voice: `Iapetus` — swap for human VO or obtain GCT LGTM before public release)

### S1 E 02 (Week 2 • Tue, Jan 19) — Stop AI Video Drift with Structured Story Blueprints in Gemini
- **GCT Format & Runtime:** Lightboard + Demo • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Replace raw essay prompts with strict Pydantic JSON schemas in Gemini so every 10-second Veo scene has one clear job and exact asset IDs.
- **Try-It-Yourself Challenge:** Convert a 300-word blog section into a validated 6-scene Gemini JSON storyboard.
- **Script:** [`examples/scripts/season1/s1_e02_story_blueprints_and_playbooks.txt`](scripts/season1/s1_e02_story_blueprints_and_playbooks.txt) (`faceless_2d_explainer` • Draft Voice: `Kore`)

### S1 E 03 (Week 3 • Tue, Jan 26) — Lock Visual Style Across 30 AI Video Shots Without Fine-Tuning
- **GCT Format & Runtime:** Lightboard + Demo • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Keep identical lighting, grain, and color across 30 shots using one Master Style Key in Imagen and subject-free Visual DNA in Gemini — zero custom training.
- **Try-It-Yourself Challenge:** Extract subject-free Visual DNA from one reference frame and render 3 new matching locations.
- **Script:** [`examples/scripts/season1/s1_e03_visual_style_dna.txt`](scripts/season1/s1_e03_visual_style_dna.txt) (`vox_collage_doc` • Draft Voice: `Leda`)

### S1 E 04 (Week 4 • Tue, Feb 2) — Keep AI Characters Consistent Across Every Scene (2-Image Lock)
- **GCT Format & Runtime:** Demo + DevByte • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Stop character faces and outfits from morphing between cuts using a two-image Portrait-to-Full-Body lock in Imagen and identity-only Veo conditioning.
- **Try-It-Yourself Challenge:** Define one original character spec, render a neutral portrait in Imagen, and chain full body.
- **Script:** [`examples/scripts/season1/s1_e04_consistent_cast_lock.txt`](scripts/season1/s1_e04_consistent_cast_lock.txt) (`educational_explainer` • Draft Voice: `Erinome`)

### S1 E 05 (Week 5 • Tue, Feb 9) — Fix AI Background Hallucinations with Single-View Set Locking
- **GCT Format & Runtime:** Demo + Lightboard • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Eliminate warping walls, cutaways, and ghost extras by pre-splitting exterior and interior sets under the 1-Image = 1-Perspective rule with Gemini Vision QA.
- **Try-It-Yourself Challenge:** Split one complex building prompt into exterior and interior Imagen plates and score both with Gemini.
- **Script:** [`examples/scripts/season1/s1_e05_single_perspective_sets.txt`](scripts/season1/s1_e05_single_perspective_sets.txt) (`faceless_2d_explainer` • Draft Voice: `Puck`)

### S1 E 06 (Week 6 • Tue, Feb 16) — Sync Narration to AI Video Without Audio Drift (Audio-First Timing)
- **GCT Format & Runtime:** DevByte + Demo • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Flip your video pipeline to Audio-First timing: measure WAV duration in milliseconds first, then size every Veo clip and auto-generate verified `.srt` captions.
- **Try-It-Yourself Challenge:** Measure a 15-word WAV in Python and emit exact Veo clip length plus a valid `.srt` block.
- **Script:** [`examples/scripts/season1/s1_e06_audio_first_narration.txt`](scripts/season1/s1_e06_audio_first_narration.txt) (`faceless_2d_explainer` • Draft Voice: `Rasalgethi`)

### S1 E 07 (Week 7 • Tue, Feb 23) — Mix Voice, Sound Effects & Lyria Music Cleanly with Python
- **GCT Format & Runtime:** Demo + DevByte • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Stop background music from restarting on every cut using three independent float32 audio buses, Lyria on Vertex AI, and smooth NumPy sidechain ducking.
- **Try-It-Yourself Challenge:** Run our 30-line NumPy ducker on one voice WAV and one Lyria stem and compare raw vs mixed audio.
- **Script:** [`examples/scripts/season1/s1_e07_three_bus_sound_and_music.txt`](scripts/season1/s1_e07_three_bus_sound_and_music.txt) (`educational_explainer` • Draft Voice: `Despina`)

### S1 E 08 (Week 8 • Tue, Mar 2) — Create Seamless Multi-Shot AI Video Cuts with Start-Frame Chaining
- **GCT Format & Runtime:** Lightboard + Demo • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Turn disconnected clips into seamless 30-second sequences using Master Blocking Plates, sharpest tail-frame extraction in PyAV, and start-frame chaining in Veo.
- **Try-It-Yourself Challenge:** Extract the sharpest tail frame from Clip 1 with PyAV, seed Clip 2 in Veo, and inspect the seam.
- **Script:** [`examples/scripts/season1/s1_e08_start_frames_continuity.txt`](scripts/season1/s1_e08_start_frames_continuity.txt) (`educational_explainer` • Draft Voice: `Alnilam`)

### S1 E 09 (Week 9 • Tue, Mar 9) — Auto-Detect & Fix AI Video Glitches with Gemini Vision QA
- **GCT Format & Runtime:** DevByte + Demo • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Stop fixing the same AI glitches twice: build a strict boolean Gemini Flash QA gate, cap auto-healing at one retry, and compile lessons into a Guardrail Rulebook.
- **Try-It-Yourself Challenge:** Write a 20-line Gemini Flash QA script with 3 booleans and test one clean and one flawed image.
- **Script:** [`examples/scripts/season1/s1_e09_vision_qa_guardrail_rulebooks.txt`](scripts/season1/s1_e09_vision_qa_guardrail_rulebooks.txt) (`vox_collage_doc` • Draft Voice: `Sadaltager`)

### S1 E 10 (Week 10 • Tue, Mar 16) — Deploy a Secure Generative Video Pipeline on Cloud Run & Vertex AI
- **GCT Format & Runtime:** DevByte + Demo • YouTube (16:9 Long-Form) • `5:00` (300s, 30 scenes)
- **10-Second Hook:** Turn a local video prototype into a secure multi-user Google Cloud service with streaming PyAV muxing, keyless Vertex AI IAM, Cloud Storage, Secret Manager, and Identity-Aware Proxy.
- **Try-It-Yourself Challenge:** Containerize our FastAPI + PyAV starter endpoint and deploy to Cloud Run with keyless IAM.
- **Script:** [`examples/scripts/season1/s1_e10_shipping_genmedia_cloud_run.txt`](scripts/season1/s1_e10_shipping_genmedia_cloud_run.txt) (`educational_explainer` • Draft Voice: `Iapetus`)

---

## How to Generate Any Season 1 Episode in StoryCraft

1. Open **Season 1 Calendar** in the StoryCraft sidebar (or click **Season 1: GenMedia Calendar (10 Episodes) →** on the New Film screen).
2. Review the collapsible **GCT Pre-Publish Checklist (Season 1 Only)** and click **Script** to inspect any episode (`S1 E 01`–`S1 E 10`), or click **Load Script →** to pre-fill the full 5-minute (`300s`, 30-scene, `16:9`) GCT-aligned script into **New Film**.
3. Click **Continue →** to build the storyboard, review Style & Cast/Sets, and render your draft preview.
4. **Before Public GCT YouTube Upload:** Replace draft AI voice tracks in Stage 4 with clean recorded human voiceover (good microphone + noise gate + light compression) — or obtain advance LGTM from the GCT channel manager — export your `.srt` captions, and build a minimal-text thumbnail from `go/cloud-video-template`.
