# StoryCraft — Continuity-First AI Film Studio

**StoryCraft** is an interactive AI Story Film Studio powered by the **Google Gemini Interactions API** (`gemini-4-hydrogen`, `gemini-3-pro-image` / Nano Banana Pro, `gemini-omni-1.2-flash`, and `gemini-3.8-flash-tts`) with native MP4 film assembly via PyAV and full **Google Cloud Platform (GCP)** integration (Vertex/Enterprise ADC, Secret Manager, private GCS Media Vault, and Cloud Run deployment).

## The 5-Stage Continuity Pipeline
1. **Stage 1 — Story Intake & Director Blueprint**: 1-liner premise + 3 adaptive creative questions → editable Style Guide, Cast & World Guide, and Scene Storyboard.
2. **Stage 2 — Master Style Key**: Generate (or upload) and lock 1 anchor image (`gemini-3-pro-image` — Nano Banana Pro) defining texture, palette, and lighting.
3. **Stage 3 — Asset Foundry + Automated Vision QA**: Generate style-conditioned characters, hero props, and locations, then automatically audit every asset with `gemini-4-hydrogen` Vision QA (catching stray people/ghost characters and style drift with 1-click Auto-Patch regeneration).
4. **Stage 4 — Audio-First Scene Studio**: Lock one narrator voice (`gemini-3.8-flash-tts`), measure exact speech timing to auto-size `gemini-omni-1.2-flash` clips (`3s`–`15s`), compile prompts with the persistent **Failure-Prevention Rulebook** (enforcing Omni's max-6 reference cap and natural-language image binding), and log new rules whenever a clip is rejected.
5. **Stage 5 — Filmstrip Timeline & Auto-Assembly**: Concatenate rendered scene clips, mix locked narrator audio over ducked ambient soundscapes (`-14 dB`), add smooth crossfades, and export final `.mp4` + `.srt` subtitles.

---

## Quick Start

### 1. Local Zero-Spend Mock Dry-Run Mode (Works Immediately)
Test all 5 stages (including the simulated Vision QA stray-figure catch & 1-click Auto-Patch loop, playable WAV voiceovers, and real stitched H.264/AAC MP4 output) without spending API credits:

```bash
source .venv/bin/activate
python -m app.main
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

---

## Connect to Your Google Cloud (GCP) Project

Once you create your GCP project in the Cloud Console (with billing enabled):

### Step 1: Run the One-Time GCP Bootstrap Script
```bash
chmod +x scripts/setup_gcp.sh scripts/deploy_cloudrun.sh
./scripts/setup_gcp.sh <YOUR_GCP_PROJECT_ID> us-central1 vertex
```
*(Pass `api_key` instead of `vertex` if you prefer storing a Google AI Studio `GEMINI_API_KEY` in GCP Secret Manager.)*

This script automatically:
- Enables Vertex AI, Gemini API, Cloud Storage, Secret Manager, Cloud Run, and Cloud Build APIs
- Creates a **private, uniform-access GCS bucket** (`gs://<PROJECT_ID>-storycraft-media`) with public access prevention
- Creates a **least-privilege Service Account** (`storycraft-runner`) scoped only to Vertex AI, your StoryCraft bucket, and Secret Manager
- Generates `storycraft-session-secret` in GCP Secret Manager
- Writes a local `.env` (gitignored) wired to your new project & GCS bucket

### Step 2: Authenticate Local ADC & Run Connected to GCP
```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project <YOUR_GCP_PROJECT_ID>
source .venv/bin/activate
python -m app.main
```

### Step 3 (Optional): Deploy Privately to Google Cloud Run
```bash
./scripts/deploy_cloudrun.sh <YOUR_GCP_PROJECT_ID> us-central1 vertex
```
Then open StoryCraft securely over an authenticated local tunnel:
```bash
gcloud run services proxy storycraft --project=<YOUR_GCP_PROJECT_ID> --region=us-central1 --port=8000
```

---

## Running Automated Tests
```bash
source .venv/bin/activate
pytest -v
```

## Documentation
- Product Requirements Document: [PRD.md](PRD.md)
- Environment Template: [.env.example](.env.example)
