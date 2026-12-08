/**
 * Season 1: Building with Generative Media — 10-Episode Google Cloud Tech (GCT) YouTube
 * Publishing Calendar, GCT Pre-Publish Checklist, Script Previewer, and One-Click Launcher
 * (S1 E 01 – S1 E 10). Scoped strictly to Season 1 Google Cloud episodes — does not affect
 * other StoryCraft films.
 * Strictly DOM-constructed via createElement/textContent (no raw HTML injection or inline styles).
 */

import { apiGet } from "./api.js?v=20261202h";
import { clear, el } from "./dom.js?v=20261201b";
import { closeModal, openModal, showToast } from "./modals.js?v=20261202d";

export const SEASON1_SERIES = {
  title: "Season 1: Building with Generative Media (S1 E 01 – S1 E 10)",
  subtitle:
    "A 10-episode developer-education YouTube series (5:00 each, 16:9 long-form only) aligned to Google Cloud Tech (GCT) YouTube Publishing Guidelines — strictly non-advertorial DevByte, Demo, and Lightboard tutorials using official Google Cloud product names.",
  liveAppUrl: "https://storycraft-rfgeza4v5q-uc.a.run.app/",
  gctGuidelinesUrl:
    "https://docs.google.com/document/d/1BHuxqfmPfEMc3MnKD7yAB9G5OFVTc1obezkUkDDn8ew/edit?tab=t.0",
  cadence: "10 Weeks • 1 YouTube Video / Week (Tuesdays)",
  runtime: "5:00 (30 scenes • GCT 5–7 min sweet spot)",
  platform: "Google Cloud Tech YouTube (16:9 Long-Form Only)",
  audience: "Developers & Cloud Builders (Google Cloud Tech YouTube)",
  voicePolicy:
    "AI Voice Policy (GCT): Gemini TTS voices are included for draft timing and unlisted previews only. Public GCT publishing requires clean human voiceover (quality mic + noise gate + light compression uploaded per scene in Stage 4) OR advance LGTM from the GCT channel manager.",
};

export const GCT_PREPUBLISH_RULES = [
  {
    id: "educational_only",
    title: "Educational Only (Zero Advertorial)",
    detail:
      "Approved DevByte, Demo, or Lightboard formats only — zero marketing pitches, advertorials, or animation stories.",
  },
  {
    id: "hook_10s",
    title: "10-Second Outcome Hook",
    detail:
      "State what we build and why it matters in the first 10 seconds — no self-intro and no branding intro over 3 seconds.",
  },
  {
    id: "movement_3_5s",
    title: "Visual Movement Every 3–5s",
    detail:
      "Every 10s scene shifts visuals every 3–5s with animated callout arrows, circles, zoom-ins, or highlighted code lines.",
  },
  {
    id: "code_and_visuals",
    title: "18pt Dark-Mode Code • Crop URLs",
    detail:
      "Use legible 18pt dark-mode modular code views, crop out all browser URLs in demos, and never display bullet-point walls.",
  },
  {
    id: "five_part_arc",
    title: "GCT 5-Part Tutorial Arc",
    detail:
      "Hook -> Finished Demo First -> Official Stack Overview -> Step-by-Step Build -> Pitfalls Recap, Mini-Challenge & CTA.",
  },
  {
    id: "voice_and_srt",
    title: "Human Voiceover (or LGTM) + .SRT",
    detail:
      "Record clean mic audio with noise gate & light compression (or get advance GCT LGTM) and upload a verified .srt caption file.",
  },
  {
    id: "branding_and_thumbs",
    title: "Official Names & Minimal Thumbnails",
    detail:
      "Use official Google Cloud product names (go/cloud-branding-list) and minimal-text thumbnails (go/cloud-video-template).",
  },
  {
    id: "tight_pacing",
    title: "Tight 5–7 Min Pacing • Define Jargon",
    detail:
      "Zero dead air, filler, or pauses; define technical terms briefly on first mention using clear visuals or analogies.",
  },
];

export const SHOWCASE_VIDEOS = [
  {
    id: "habits",
    title: "Habits",
    url: "https://www.youtube.com/watch?v=snMX_FnV7wE",
    angle: "Structured explainer pacing & clean narration cadence",
  },
  {
    id: "starlight_courier",
    title: "The Starlight Courier",
    url: "https://www.youtube.com/watch?v=K_lw3xGDx4c",
    angle: "Consistent hero character, props & multi-scene visual storytelling",
  },
  {
    id: "puerto_rico",
    title: "Trip to Puerto Rico",
    url: "https://www.youtube.com/watch?v=0oefBwW82hM",
    angle: "Locked visual style atmosphere & smooth location continuity",
  },
  {
    id: "romeo_juliet",
    title: "Romeo & Juliet",
    url: "https://youtu.be/APL4Kh9tj8I",
    angle: "Multi-character dramatic dialogue, acting style & musical score",
  },
];

export const SEASON1_EPISODES = [
  {
    id: "s1-e01",
    code: "S1 E 01",
    episodeNum: 1,
    weekLabel: "Week 1",
    publishDate: "Tue, Jan 12",
    track: "foundations",
    trackLabel: "Foundations",
    gctFormat: "DevByte",
    title: "Build a 5-Stage Generative Video Pipeline with Gemini & Veo",
    hook: "In 5 minutes, build a deterministic 5-stage generative video pipeline using Gemini, Imagen, Veo, Cloud Text-to-Speech, and Lyria on Vertex AI.",
    whatBuildersLearn:
      "Show the finished 5-minute consistent output first, then walk step-by-step through Story JSON, Style Keys, Cast & Sets, Audio-First Veo rendering, and streaming PyAV assembly.",
    modelsAndStack: ["Vertex AI", "Gemini", "Imagen", "Veo", "Lyria", "Cloud Run"],
    thumbnailConcept: "5 STAGES. ZERO DRIFT. (5 illuminated pipeline nodes — go/cloud-video-template)",
    miniChallenge: "Change one premise in the starter repo and generate a 3-scene JSON blueprint with Gemini.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["habits", "starlight_courier"],
    playbookLabel: "Visual Explainer",
    scriptPath: "examples/scripts/season1/s1_e01_idea_to_video_pipeline.txt",
    starter: {
      title: "S1 E 01: BUILD A 5-STAGE GENERATIVE VIDEO PIPELINE WITH GEMINI & VEO",
      premise:
        "Build a deterministic five-stage generative video pipeline on Google Cloud using Gemini, Imagen, Veo, Cloud Text-to-Speech, and Lyria so multi-scene developer videos never drift.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Iapetus",
    },
  },
  {
    id: "s1-e02",
    code: "S1 E 02",
    episodeNum: 2,
    weekLabel: "Week 2",
    publishDate: "Tue, Jan 19",
    track: "foundations",
    trackLabel: "Foundations",
    gctFormat: "Lightboard + Demo",
    title: "Stop AI Video Drift with Structured Story Blueprints in Gemini",
    hook: "Replace raw essay prompts with strict Pydantic JSON schemas in Gemini so every 10-second Veo scene has one clear job and exact asset IDs.",
    whatBuildersLearn:
      "Define typed Gemini structured outputs, enforce One Shot = One Job, cap assets per scene, validate word counts in Python, and export verified .srt captions from blueprint timestamps.",
    modelsAndStack: ["Vertex AI", "Gemini", "Structured Outputs", "Pydantic"],
    thumbnailConcept: "JSON > RAW PROMPTS (JSON card snapping into timeline — go/cloud-video-template)",
    miniChallenge: "Convert a 300-word blog section into a validated 6-scene Gemini JSON storyboard.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["habits", "romeo_juliet"],
    playbookLabel: "2D Infographic Explainer",
    scriptPath: "examples/scripts/season1/s1_e02_story_blueprints_and_playbooks.txt",
    starter: {
      title: "S1 E 02: STOP AI VIDEO DRIFT WITH STRUCTURED STORY BLUEPRINTS IN GEMINI",
      premise:
        "Eliminate multi-scene AI video drift by replacing long essay prompts with strict Gemini JSON story blueprints, ten-second visual beats, and explicit asset rosters.",
      template: "faceless_2d_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Kore",
    },
  },
  {
    id: "s1-e03",
    code: "S1 E 03",
    episodeNum: 3,
    weekLabel: "Week 3",
    publishDate: "Tue, Jan 26",
    track: "visuals",
    trackLabel: "Visuals & Cast",
    gctFormat: "Lightboard + Demo",
    title: "Lock Visual Style Across 30 AI Video Shots Without Fine-Tuning",
    hook: "Keep identical lighting, grain, and color across 30 shots using one Master Style Key in Imagen and subject-free Visual DNA in Gemini — zero custom training.",
    whatBuildersLearn:
      "Generate or upload a clean Master Style Key, strip concrete objects into subject-free Visual DNA JSON, apply anti-scene-bleed guards, and version style hashes in Cloud Storage.",
    modelsAndStack: ["Vertex AI", "Gemini", "Imagen", "Veo", "Cloud Storage"],
    thumbnailConcept: "1 KEY. 30 SHOTS. (Master Style Key framing 3 matched shots — go/cloud-video-template)",
    miniChallenge: "Extract subject-free Visual DNA from one reference frame and render 3 new matching locations.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["puerto_rico", "habits"],
    playbookLabel: "Vox Paper-Collage Doc",
    scriptPath: "examples/scripts/season1/s1_e03_visual_style_dna.txt",
    starter: {
      title: "S1 E 03: LOCK VISUAL STYLE ACROSS 30 AI VIDEO SHOTS WITHOUT FINE-TUNING",
      premise:
        "Stop visual style drift across multi-scene AI videos without training custom weights by anchoring one Master Style Key and extracting subject-free Visual DNA in Gemini.",
      template: "vox_collage_doc",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Leda",
    },
  },
  {
    id: "s1-e04",
    code: "S1 E 04",
    episodeNum: 4,
    weekLabel: "Week 4",
    publishDate: "Tue, Feb 2",
    track: "visuals",
    trackLabel: "Visuals & Cast",
    gctFormat: "Demo + DevByte",
    title: "Keep AI Characters Consistent Across Every Scene (2-Image Lock)",
    hook: "Stop character faces and outfits from morphing between cuts using a two-image Portrait-to-Full-Body lock in Imagen and identity-only Veo conditioning.",
    whatBuildersLearn:
      "Lock high-res facial geometry on a neutral Portrait first, derive a chained Full-Body plate, avoid multi-panel turnaround sheets, assign exclusive markers, and audit pairs with Gemini.",
    modelsAndStack: ["Vertex AI", "Imagen", "Veo", "Gemini", "Cloud Storage"],
    thumbnailConcept: "SAME FACE. EVERY CUT. (Portrait chained to full-body lock — go/cloud-video-template)",
    miniChallenge: "Define one original character spec, render a neutral portrait in Imagen, and chain full body.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["starlight_courier", "romeo_juliet"],
    playbookLabel: "Visual Explainer",
    scriptPath: "examples/scripts/season1/s1_e04_consistent_cast_lock.txt",
    starter: {
      title: "S1 E 04: KEEP AI CHARACTERS CONSISTENT ACROSS EVERY SCENE (2-IMAGE LOCK)",
      premise:
        "Eliminate character face and wardrobe drift across multi-scene AI videos using a two-image Portrait-to-Full-Body lock in Imagen, exclusive visual markers, and Veo conditioning.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Erinome",
    },
  },
  {
    id: "s1-e05",
    code: "S1 E 05",
    episodeNum: 5,
    weekLabel: "Week 5",
    publishDate: "Tue, Feb 9",
    track: "visuals",
    trackLabel: "Visuals & Cast",
    gctFormat: "Demo + Lightboard",
    title: "Fix AI Background Hallucinations with Single-View Set Locking",
    hook: "Eliminate warping walls, cutaways, and ghost extras by pre-splitting exterior and interior sets under the 1-Image = 1-Perspective rule with Gemini Vision QA.",
    whatBuildersLearn:
      "Pre-split dual-view sets at planning time, filter collage tokens, enforce empty unoccupied plates, run view-aware Gemini QA with a 1-retry cap, and pair with Veo Rigid World-Lock.",
    modelsAndStack: ["Vertex AI", "Imagen", "Gemini", "Veo", "Cloud Storage"],
    thumbnailConcept: "1 IMAGE = 1 VIEW (Exterior & interior plates cleanly split — go/cloud-video-template)",
    miniChallenge: "Split one complex building prompt into exterior and interior Imagen plates and score both with Gemini.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["starlight_courier", "puerto_rico"],
    playbookLabel: "2D Infographic Explainer",
    scriptPath: "examples/scripts/season1/s1_e05_single_perspective_sets.txt",
    starter: {
      title: "S1 E 05: FIX AI BACKGROUND HALLUCINATIONS WITH SINGLE-VIEW SET LOCKING",
      premise:
        "Eliminate teleporting backgrounds, ghost passengers, and cutaway glitches in AI video by enforcing the 1-Image = 1-Perspective rule, pre-splitting sets, and auditing assets with Gemini Vision.",
      template: "faceless_2d_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Puck",
    },
  },
  {
    id: "s1-e06",
    code: "S1 E 06",
    episodeNum: 6,
    weekLabel: "Week 6",
    publishDate: "Tue, Feb 16",
    track: "audio_motion",
    trackLabel: "Audio & Motion",
    gctFormat: "DevByte + Demo",
    title: "Sync Narration to AI Video Without Audio Drift (Audio-First Timing)",
    hook: "Flip your video pipeline to Audio-First timing: measure WAV duration in milliseconds first, then size every Veo clip and auto-generate verified .srt captions.",
    whatBuildersLearn:
      "Measure exact WAV samples in Python, prototype rapidly with Cloud Text-to-Speech, swap clean human studio voiceover (noise gate + compression) for public release, normalize to -14 LUFS, and emit .srt.",
    modelsAndStack: ["Vertex AI", "Gemini", "Cloud Text-to-Speech", "Veo", "Cloud Storage"],
    thumbnailConcept: "AUDIO FIRST. ZERO CUTOFF. (Measured WAV sizing video bar — go/cloud-video-template)",
    miniChallenge: "Measure a 15-word WAV in Python and emit exact Veo clip length plus a valid .srt block.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["habits", "puerto_rico"],
    playbookLabel: "2D Infographic Explainer",
    scriptPath: "examples/scripts/season1/s1_e06_audio_first_narration.txt",
    starter: {
      title: "S1 E 06: SYNC NARRATION TO AI VIDEO WITHOUT AUDIO DRIFT (AUDIO-FIRST TIMING)",
      premise:
        "Eliminate clipped sentences and awkward video pauses by flipping generative video pipelines to Audio-First timing — measuring narration WAV duration first, then sizing Veo clips and SRT captions cleanly.",
      template: "faceless_2d_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Rasalgethi",
    },
  },
  {
    id: "s1-e07",
    code: "S1 E 07",
    episodeNum: 7,
    weekLabel: "Week 7",
    publishDate: "Tue, Feb 23",
    track: "audio_motion",
    trackLabel: "Audio & Motion",
    gctFormat: "Demo + DevByte",
    title: "Mix Voice, Sound Effects & Lyria Music Cleanly with Python",
    hook: "Stop background music from restarting on every cut using three independent float32 audio buses, Lyria on Vertex AI, and smooth NumPy sidechain ducking.",
    whatBuildersLearn:
      "Generate one continuous instrumental Lyria bed with equal-power crossfades, keep Veo Bus 1 strictly foley-only, build 80ms/400ms RMS sidechain ducking in float32, and stream AAC via PyAV.",
    modelsAndStack: ["Vertex AI", "Lyria", "Veo", "PyAV", "Cloud Storage"],
    thumbnailConcept: "3 AUDIO BUSES (3 illuminated stereo stems into clean master — go/cloud-video-template)",
    miniChallenge: "Run our 30-line NumPy ducker on one voice WAV and one Lyria stem and compare raw vs mixed audio.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["romeo_juliet", "habits"],
    playbookLabel: "Visual Explainer",
    scriptPath: "examples/scripts/season1/s1_e07_three_bus_sound_and_music.txt",
    starter: {
      title: "S1 E 07: MIX VOICE, SOUND EFFECTS & LYRIA MUSIC CLEANLY WITH PYTHON",
      premise:
        "Stop generative background music from restarting on every cut by architecting a three-bus float32 audio mixer in Python using PyAV, Lyria on Vertex AI, and automatic sidechain ducking.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Despina",
    },
  },
  {
    id: "s1-e08",
    code: "S1 E 08",
    episodeNum: 8,
    weekLabel: "Week 8",
    publishDate: "Tue, Mar 2",
    track: "audio_motion",
    trackLabel: "Audio & Motion",
    gctFormat: "Lightboard + Demo",
    title: "Create Seamless Multi-Shot AI Video Cuts with Start-Frame Chaining",
    hook: "Turn disconnected clips into seamless 30-second sequences using Master Blocking Plates, sharpest tail-frame extraction in PyAV, and start-frame chaining in Veo.",
    whatBuildersLearn:
      "Separate Scenes from Shots, choose establish vs cut_anchor vs continuous modes, score tail-frame sharpness via Laplacian variance, drop duplicate frame 0, and audit seams with Gemini Vision.",
    modelsAndStack: ["Vertex AI", "Veo", "Imagen", "Gemini", "PyAV"],
    thumbnailConcept: "SEAMLESS AI CUTS (Shot 1 end frame bridging into Shot 2 — go/cloud-video-template)",
    miniChallenge: "Extract the sharpest tail frame from Clip 1 with PyAV, seed Clip 2 in Veo, and inspect the seam.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["puerto_rico", "starlight_courier"],
    playbookLabel: "Visual Explainer",
    scriptPath: "examples/scripts/season1/s1_e08_start_frames_continuity.txt",
    starter: {
      title: "S1 E 08: CREATE SEAMLESS MULTI-SHOT AI VIDEO CUTS WITH START-FRAME CHAINING",
      premise:
        "Eliminate teleporting props and jarring scene cuts in Veo by separating Scenes from Shots, anchoring rooms with Master Blocking Plates, and chaining upscaled start frames with Gemini continuity QA.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Alnilam",
    },
  },
  {
    id: "s1-e09",
    code: "S1 E 09",
    episodeNum: 9,
    weekLabel: "Week 9",
    publishDate: "Tue, Mar 9",
    track: "production",
    trackLabel: "Production & Cloud",
    gctFormat: "DevByte + Demo",
    title: "Auto-Detect & Fix AI Video Glitches with Gemini Vision QA",
    hook: "Stop fixing the same AI glitches twice: build a strict boolean Gemini Flash QA gate, cap auto-healing at one retry, and compile lessons into a Guardrail Rulebook.",
    whatBuildersLearn:
      "Score 5 hard defects with typed Gemini schemas, sample 4 Veo keyframes cleanly, prevent runaway retry costs with a 1-retry breaker, distill bug reports into positive rules, and keep a golden pytest suite.",
    modelsAndStack: ["Vertex AI", "Gemini", "Imagen", "Veo", "Cloud Logging"],
    thumbnailConcept: "AUTO-HEAL AI VIDEO (Green Gemini QA shield scanning frame — go/cloud-video-template)",
    miniChallenge: "Write a 20-line Gemini Flash QA script with 3 booleans and test one clean and one flawed image.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["starlight_courier", "romeo_juliet"],
    playbookLabel: "Vox Paper-Collage Doc",
    scriptPath: "examples/scripts/season1/s1_e09_vision_qa_guardrail_rulebooks.txt",
    starter: {
      title: "S1 E 09: AUTO-DETECT & FIX AI VIDEO GLITCHES WITH GEMINI VISION QA",
      premise:
        "Stop fixing the same AI visual defects twice by building a structured Gemini Vision QA gate, bounded one-retry auto-healing, and a deterministic Guardrail Rulebook that compiles lessons into future runs.",
      template: "vox_collage_doc",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Sadaltager",
    },
  },
  {
    id: "s1-e10",
    code: "S1 E 10",
    episodeNum: 10,
    weekLabel: "Week 10",
    publishDate: "Tue, Mar 16",
    track: "production",
    trackLabel: "Production & Cloud",
    gctFormat: "DevByte + Demo",
    title: "Deploy a Secure Generative Video Pipeline on Cloud Run & Vertex AI",
    hook: "Turn a local video prototype into a secure multi-user Google Cloud service with streaming PyAV muxing, keyless Vertex AI IAM, Cloud Storage, Secret Manager, and Identity-Aware Proxy.",
    whatBuildersLearn:
      "Package non-root slim containers, stream MP4 in flat RAM, enable --no-cpu-throttling and Server-Sent Events, enforce owner scoping + CSP/CSRF, and scale batch renders with Cloud Run Jobs.",
    modelsAndStack: [
      "Cloud Run",
      "Vertex AI",
      "Cloud Storage",
      "Secret Manager",
      "Identity-Aware Proxy",
    ],
    thumbnailConcept: "DEPLOY GENVIDEO (Cloud Run container streaming Vertex AI — go/cloud-video-template)",
    miniChallenge: "Containerize our FastAPI + PyAV starter endpoint and deploy to Cloud Run with keyless IAM.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["habits", "starlight_courier", "puerto_rico", "romeo_juliet"],
    playbookLabel: "Visual Explainer",
    scriptPath: "examples/scripts/season1/s1_e10_shipping_genmedia_cloud_run.txt",
    starter: {
      title: "S1 E 10: DEPLOY A SECURE GENERATIVE VIDEO PIPELINE ON CLOUD RUN & VERTEX AI",
      premise:
        "Turn a local Python generative video prototype into a secure, multi-user Google Cloud production service using Cloud Run, Vertex AI IAM, streaming PyAV assembly, Cloud Storage, Secret Manager, and Identity-Aware Proxy.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Developers and Cloud Builders (Google Cloud Tech YouTube)",
      voice: "Iapetus",
    },
  },
];

const SHOWCASE_BY_ID = new Map(SHOWCASE_VIDEOS.map((v) => [v.id, v]));
const scriptCache = new Map();

const TRACK_FILTERS = [
  { id: "all", label: "All Episodes" },
  { id: "foundations", label: "Foundations" },
  { id: "visuals", label: "Visuals & Cast" },
  { id: "audio_motion", label: "Audio & Motion" },
  { id: "production", label: "Production & Cloud" },
];

async function fetchEpisodeScript(ep) {
  if (scriptCache.has(ep.id)) return scriptCache.get(ep.id);
  const res = await apiGet(`/api/projects/season1-scripts/${encodeURIComponent(ep.id)}`);
  scriptCache.set(ep.id, res);
  return res;
}

export function formatSeason1CalendarMarkdown() {
  const lines = [
    `# ${SEASON1_SERIES.title}`,
    "",
    SEASON1_SERIES.subtitle,
    "",
    `- **GCT Reference Guidelines:** [Best Practices for Creating Developer-Focused GCT YouTube Videos](${SEASON1_SERIES.gctGuidelinesUrl}) (\`go/gct-youtube-publishing-guidelines\`)`,
    `- **Scope:** Season 1 Google Cloud Tech YouTube episodes only (not applied to general StoryCraft projects)`,
    `- **Live Reference Demo App:** ${SEASON1_SERIES.liveAppUrl}`,
    `- **Platform:** ${SEASON1_SERIES.platform}`,
    `- **Cadence:** ${SEASON1_SERIES.cadence}`,
    `- **Runtime:** ${SEASON1_SERIES.runtime}`,
    `- **Audience:** ${SEASON1_SERIES.audience}`,
    `- **Voice Policy:** ${SEASON1_SERIES.voicePolicy}`,
    "",
    "## GCT Pre-Publish Quality Gate (Season 1 Only)",
    ...GCT_PREPUBLISH_RULES.map((r) => `- **${r.title}:** ${r.detail}`),
    "",
    "## Reference Prototype Videos",
    ...SHOWCASE_VIDEOS.map((v) => `- [${v.title}](${v.url}) — ${v.angle}`),
    "",
    "## Season 1 Google Cloud Tech YouTube Schedule (10 Weeks • S1 E 01 – S1 E 10)",
    "",
    "| ID | Week & Date | Outcome-Focused Title | GCT Format | Playbook & Runtime | Official Google Cloud Stack | Script File |",
    "| --- | --- | --- | --- | --- | --- | --- |",
    ...SEASON1_EPISODES.map(
      (ep) =>
        `| **${ep.code}** | ${ep.weekLabel} (${ep.publishDate}) | **${ep.title}** | ${ep.gctFormat} | ${ep.playbookLabel} • 5:00 (30 scenes) | ${ep.modelsAndStack.join(", ")} | \`${ep.scriptPath}\` |`
    ),
    "",
    "## Episode Briefs",
  ];

  for (const ep of SEASON1_EPISODES) {
    const refs = ep.showcaseIds
      .map((id) => SHOWCASE_BY_ID.get(id))
      .filter(Boolean)
      .map((v) => `[${v.title}](${v.url})`)
      .join(", ");
    lines.push(
      "",
      `### ${ep.code} (${ep.weekLabel} • ${ep.publishDate}) — ${ep.title}`,
      `- **GCT Format & Runtime:** ${ep.gctFormat} • YouTube (16:9 Long-Form) • 5:00 (300s, 30 scenes)`,
      `- **10-Second Hook:** ${ep.hook}`,
      `- **What Developers Learn:** ${ep.whatBuildersLearn}`,
      `- **Official Google Cloud Stack:** ${ep.modelsAndStack.join(" • ")}`,
      `- **Minimal-Text Thumbnail:** ${ep.thumbnailConcept}`,
      `- **Try-It-Yourself Mini-Challenge:** ${ep.miniChallenge}`,
      `- **Prototype Tie-In:** ${refs}`,
      `- **Example Script:** \`${ep.scriptPath}\` (\`${ep.starter.template}\` • 5:00 • Draft Voice: ${ep.starter.voice} — swap for human VO or obtain GCT LGTM before public release)`
    );
  }
  return lines.join("\n");
}

function buildExternalLink(href, text, className, title = "") {
  return el("a", {
    href,
    target: "_blank",
    rel: "noopener noreferrer",
    className,
    text,
    title: title || text,
  });
}

/**
 * Open the Season 1: Building with Generative Media 10-episode GCT YouTube publishing calendar modal.
 * Every episode can preview its full 5-minute (30-scene) GCT-aligned script or load it straight into New Film.
 */
export function openSeason1CalendarModal({ onLaunchEpisode } = {}) {
  let activeTrack = "all";
  const filterWrap = el("div", { className: "calendar-filter-bar" });
  const listHost = el("div", { className: "calendar-episode-grid" });

  async function launchWithFullScript(ep, triggerBtn) {
    const origText = triggerBtn ? triggerBtn.textContent : "";
    if (triggerBtn) {
      triggerBtn.disabled = true;
      triggerBtn.textContent = "Loading script…";
    }
    let scriptData = null;
    try {
      scriptData = await fetchEpisodeScript(ep);
    } catch (err) {
      showToast(err.message || `Loaded ${ep.code} starter premise (script file unavailable).`, true);
    } finally {
      if (triggerBtn) {
        triggerBtn.disabled = false;
        triggerBtn.textContent = origText;
      }
    }
    closeModal();
    if (typeof onLaunchEpisode === "function") {
      onLaunchEpisode(ep, scriptData);
    }
  }

  async function openScriptPreview(ep, triggerBtn) {
    const origText = triggerBtn ? triggerBtn.textContent : "";
    if (triggerBtn) {
      triggerBtn.disabled = true;
      triggerBtn.textContent = "Loading…";
    }
    let scriptData;
    try {
      scriptData = await fetchEpisodeScript(ep);
    } catch (err) {
      showToast(err.message || `Could not load script for ${ep.code}.`, true);
      return;
    } finally {
      if (triggerBtn) {
        triggerBtn.disabled = false;
        triggerBtn.textContent = origText;
      }
    }

    const metaRow = el(
      "div",
      { className: "calendar-hero-facts" },
      el("span", { className: "badge badge-accent", text: ep.code }),
      el("span", { className: "badge badge-teal", text: ep.gctFormat }),
      el("span", { className: "badge badge-muted", text: ep.playbookLabel }),
      el("span", {
        className: "badge badge-muted",
        text: `5:00 • ${scriptData.explicit_scene_count || 30} scenes • ${scriptData.word_count || 0} words • YouTube 16:9`,
      }),
      el("span", { className: "badge badge-muted", text: `Draft Voice: ${ep.starter.voice}` })
    );

    const policyNote = el(
      "div",
      { className: "calendar-gct-policy" },
      el("strong", { text: "GCT Publishing Note (Season 1 Only): " }),
      el("span", {
        text: `${SEASON1_SERIES.voicePolicy} Thumbnail: ${ep.thumbnailConcept}.`,
      })
    );

    const preEl = el("pre", {
      className: "calendar-script-pre",
      text: scriptData.text || "",
    });

    openModal(
      `${ep.code} — ${ep.title}`,
      [metaRow, policyNote, preEl],
      [
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: "Load Script in StoryCraft →",
          onClick: () => {
            closeModal();
            if (typeof onLaunchEpisode === "function") {
              onLaunchEpisode(ep, scriptData);
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-secondary",
          text: "Copy Script",
          onClick: async () => {
            try {
              if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
                await navigator.clipboard.writeText(scriptData.text || "");
                showToast(`Copied ${ep.code} 5-minute GCT script to clipboard.`);
              }
            } catch {
              showToast(`Could not copy ${ep.code} script.`, true);
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-ghost",
          text: "← Back to Calendar",
          onClick: () => openSeason1CalendarModal({ onLaunchEpisode }),
        }),
      ],
      { panelClass: "modal-panel-wide calendar-modal-panel" }
    );
  }

  const copyMdBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-sm",
    text: "Copy Markdown Plan",
    title: "Copy the full 10-episode GCT YouTube publishing calendar as Markdown",
    onClick: async () => {
      const md = formatSeason1CalendarMarkdown();
      try {
        if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
          await navigator.clipboard.writeText(md);
          showToast("Copied 10-episode GCT Season 1 Calendar (Markdown) to clipboard.");
        } else {
          showToast("Clipboard unavailable — see examples/season1_publishing_calendar.md in the repo.", true);
        }
      } catch {
        showToast("Could not access clipboard — see examples/season1_publishing_calendar.md.", true);
      }
    },
  });

  function renderFilters() {
    clear(filterWrap);
    for (const f of TRACK_FILTERS) {
      const count =
        f.id === "all"
          ? SEASON1_EPISODES.length
          : SEASON1_EPISODES.filter((ep) => ep.track === f.id).length;
      filterWrap.appendChild(
        el(
          "button",
          {
            type: "button",
            className: activeTrack === f.id ? "asset-filter-pill active" : "asset-filter-pill",
            onClick: () => {
              activeTrack = f.id;
              renderFilters();
              renderEpisodes();
            },
          },
          el("span", { text: f.label }),
          el("span", { className: "asset-filter-count", text: String(count) })
        )
      );
    }
  }

  function renderEpisodes() {
    clear(listHost);
    const visible =
      activeTrack === "all"
        ? SEASON1_EPISODES
        : SEASON1_EPISODES.filter((ep) => ep.track === activeTrack);

    for (const ep of visible) {
      const showcaseLinks = ep.showcaseIds
        .map((id) => SHOWCASE_BY_ID.get(id))
        .filter(Boolean)
        .map((v) => buildExternalLink(v.url, `▶ ${v.title}`, "calendar-showcase-link", `${v.title} — ${v.angle}`));

      const previewBtn = el("button", {
        type: "button",
        className: "btn btn-ghost btn-sm",
        text: "Script",
        title: `Preview full 5-minute (30-scene) GCT YouTube script for ${ep.code}`,
        onClick: (e) => openScriptPreview(ep, e.currentTarget),
      });

      const launchBtn = el("button", {
        type: "button",
        className: "btn btn-primary btn-sm",
        text: "Load Script →",
        title: `Attach ${ep.code}'s full 5-minute GCT script into New Film ready to generate`,
        onClick: (e) => launchWithFullScript(ep, e.currentTarget),
      });

      const card = el(
        "article",
        { className: "calendar-episode-card" },
        el(
          "div",
          { className: "calendar-ep-header" },
          el(
            "div",
            { className: "calendar-ep-schedule" },
            el("span", { className: "badge badge-accent", text: ep.code }),
            el("span", { className: "calendar-ep-date", text: `${ep.weekLabel} • ${ep.publishDate}` })
          ),
          el(
            "div",
            { className: "calendar-ep-badges" },
            el("span", { className: "badge badge-teal", text: ep.gctFormat }),
            el("span", {
              className: "badge badge-muted",
              text: "5:00 • 30 scenes",
            })
          )
        ),
        el("h3", { className: "calendar-ep-title", text: ep.title }),
        el("p", { className: "calendar-ep-hook", text: ep.hook }),
        el(
          "div",
          { className: "calendar-ep-detail" },
          el("span", { className: "calendar-ep-label", text: "What developers learn" }),
          el("p", { className: "calendar-ep-copy", text: ep.whatBuildersLearn })
        ),
        el(
          "div",
          { className: "calendar-ep-meta-grid" },
          el(
            "div",
            { className: "calendar-ep-meta-block" },
            el("span", { className: "calendar-ep-label", text: "Official Google Cloud Stack" }),
            el(
              "div",
              { className: "calendar-pill-row" },
              el("span", { className: "calendar-tech-pill is-playbook", text: ep.playbookLabel }),
              ...ep.modelsAndStack.map((m) => el("span", { className: "calendar-tech-pill", text: m }))
            )
          ),
          el(
            "div",
            { className: "calendar-ep-meta-block" },
            el("span", { className: "calendar-ep-label", text: "Thumbnail & Try-It-Yourself" }),
            el("span", {
              className: "calendar-ep-subtext",
              text: `Thumb: ${ep.thumbnailConcept}`,
            }),
            el("span", {
              className: "calendar-ep-subtext",
              text: `Challenge: ${ep.miniChallenge}`,
            })
          )
        ),
        el(
          "div",
          { className: "calendar-ep-footer" },
          el(
            "div",
            { className: "calendar-showcase-row" },
            el("span", { className: "calendar-ep-label", text: "Reference:" }),
            ...showcaseLinks
          ),
          el("div", { className: "calendar-ep-actions" }, previewBtn, launchBtn)
        )
      );
      listHost.appendChild(card);
    }
  }

  renderFilters();
  renderEpisodes();

  const gctChecklist = el(
    "details",
    { className: "calendar-gct-details" },
    el("summary", {
      className: "calendar-gct-summary",
      text: "Google Cloud Tech (GCT) YouTube Pre-Publish Checklist — Season 1 Only (8 Rules)",
    }),
    el(
      "div",
      { className: "calendar-gct-grid" },
      ...GCT_PREPUBLISH_RULES.map((rule) =>
        el(
          "div",
          { className: "calendar-gct-rule" },
          el("strong", { text: rule.title }),
          el("p", { text: rule.detail })
        )
      )
    )
  );

  const heroBanner = el(
    "div",
    { className: "calendar-hero-banner" },
    el(
      "div",
      { className: "calendar-hero-top" },
      el(
        "div",
        { className: "calendar-hero-copy" },
        el("p", { className: "calendar-hero-summary", text: SEASON1_SERIES.subtitle }),
        el(
          "div",
          { className: "calendar-hero-facts" },
          el("span", { className: "badge badge-teal", text: SEASON1_SERIES.platform }),
          el("span", { className: "badge badge-muted", text: SEASON1_SERIES.cadence }),
          el("span", { className: "badge badge-muted", text: `Runtime: ${SEASON1_SERIES.runtime}` }),
          el("span", { className: "badge badge-accent", text: "Season 1 GCT Scoped Only" })
        )
      ),
      el(
        "div",
        { className: "calendar-hero-actions" },
        buildExternalLink(
          SEASON1_SERIES.gctGuidelinesUrl,
          "GCT Guidelines Doc ↗",
          "btn btn-ghost btn-sm",
          "Open Best Practices for Creating Developer-Focused GCT YouTube Videos"
        ),
        buildExternalLink(SEASON1_SERIES.liveAppUrl, "Open Live App ↗", "btn btn-ghost btn-sm", "Open deployed reference demo"),
        copyMdBtn
      )
    ),
    el(
      "div",
      { className: "calendar-gct-policy" },
      el("strong", { text: "GCT Audio & Voice Gate (Season 1 Only): " }),
      el("span", { text: SEASON1_SERIES.voicePolicy })
    ),
    gctChecklist,
    el(
      "div",
      { className: "calendar-showcase-strip" },
      el("span", { className: "calendar-ep-label", text: "Reference Prototype Videos:" }),
      ...SHOWCASE_VIDEOS.map((v) =>
        buildExternalLink(v.url, `▶ ${v.title}`, "calendar-showcase-pill", `${v.title} — ${v.angle}`)
      )
    )
  );

  const toolbar = el(
    "div",
    { className: "calendar-toolbar" },
    filterWrap,
    el("span", {
      className: "calendar-toolbar-hint",
      text: "Preview any 5-minute GCT script or click Load Script → to attach it straight into New Film.",
    })
  );

  openModal(SEASON1_SERIES.title, [heroBanner, toolbar, listHost], [], {
    panelClass: "modal-panel-wide calendar-modal-panel",
  });
}
