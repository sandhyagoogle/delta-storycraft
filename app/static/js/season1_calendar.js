/**
 * Season 1: The Art of Generative Filmmaking — 10-Episode YouTube Filmmaker Publishing
 * Calendar, Pre-Publish Craft Checklist, Script Previewer, and One-Click Launcher
 * (S1 E 01 – S1 E 10). Scoped strictly to Season 1 — does not affect other StoryCraft films.
 * Strictly DOM-constructed via createElement/textContent (no raw HTML injection or inline styles).
 */

import { apiGet } from "./api.js?v=20261202h";
import { clear, el } from "./dom.js?v=20261201b";
import { closeModal, openModal, showToast } from "./modals.js?v=20261202d";

export const SEASON1_SERIES = {
  title: "Season 1: The Art of Generative Filmmaking (S1 E 01 – S1 E 10)",
  subtitle:
    "A 10-episode widescreen filmmaking masterclass on YouTube (5:00 each, 16:9 long-form only) crafted for movie makers and creative storytellers — pure visual craft from first spark to premiere night, aligned to Google Cloud Tech publishing standards.",
  liveAppUrl: "https://storycraft-rfgeza4v5q-uc.a.run.app/",
  pitchDeckUrl:
    "https://docs.google.com/presentation/d/1nyohoqflBW-H1vHR6XDrj3f2iOSMGeKI-5CeWYNEe5g/edit",
  gctGuidelinesUrl:
    "https://docs.google.com/document/d/1BHuxqfmPfEMc3MnKD7yAB9G5OFVTc1obezkUkDDn8ew/edit?tab=t.0",
  cadence: "10 Weeks • 1 Widescreen Film / Week (Tuesdays)",
  runtime: "5:00 (30 scenes • tight 5–7 min arc)",
  platform: "YouTube Widescreen (16:9 Long-Form Only)",
  audience: "Filmmakers, Creative Directors & Visual Storytellers",
  voicePolicy:
    "Human-First Voice Policy (Season 1): Preview voices are included for rapid table-read pacing and unlisted review cuts only. Public premiere requires warm studio human voiceover (quality mic, clean room tone, gentle compression uploaded per scene in Stage 4) OR advance channel-manager LGTM.",
};

export const GCT_PREPUBLISH_RULES = [
  {
    id: "pure_storytelling",
    title: "Pure Craft (Never Ad Copy)",
    detail:
      "Educational filmmaking walkthroughs and visual showcases only — zero sales pitches or promotional fluff.",
  },
  {
    id: "hook_10s",
    title: "10-Second Opening Hook",
    detail:
      "Open immediately on the creative promise in the first ten seconds — no self-intro and no lengthy bumper.",
  },
  {
    id: "movement_3_5s",
    title: "Alive Every 3–5 Seconds",
    detail:
      "Every ten-second scene moves deliberately with camera glides, lighting shifts, lens pulls, and visual reveals.",
  },
  {
    id: "cinema_framing",
    title: "Pure Cinema Framing • Zero Clutter",
    detail:
      "Lush widescreen 35mm imagery and tactile craft visuals — crop browser bars completely and never show bullet walls.",
  },
  {
    id: "five_part_arc",
    title: "Five-Part Theatrical Arc",
    detail:
      "Hook -> Finished Film Clip First -> Creative Overview -> Step-by-Step Craft -> Pitfalls, Mini-Challenge & Wrap.",
  },
  {
    id: "voice_and_srt",
    title: "Human Voiceover (or LGTM) + .SRT",
    detail:
      "Record warm studio human narration (clean room tone + gentle compression) or get advance channel LGTM, and upload verified .srt captions.",
  },
  {
    id: "naming_and_posters",
    title: "Official Credits & Poster Thumbnails",
    detail:
      "Credit official Google Cloud creative tools cleanly (go/cloud-branding-list) and craft bold minimal thumbnails (go/cloud-video-template).",
  },
  {
    id: "tight_pacing",
    title: "5-Minute Arc • Pure Story Language",
    detail:
      "Zero filler or dead air; speak like a film director to creative peers with zero technical jargon.",
  },
];

export const SHOWCASE_VIDEOS = [
  {
    id: "habits",
    title: "Habits",
    url: "https://www.youtube.com/watch?v=snMX_FnV7wE",
    angle: "Modern visual fable with unhurried narration cadence",
  },
  {
    id: "starlight_courier",
    title: "The Starlight Courier",
    url: "https://www.youtube.com/watch?v=K_lw3xGDx4c",
    angle: "Moonlit fantasy adventure with unwavering hero & prop continuity",
  },
  {
    id: "puerto_rico",
    title: "Trip to Puerto Rico",
    url: "https://www.youtube.com/watch?v=0oefBwW82hM",
    angle: "Sun-drenched travel cinema with locked golden atmosphere",
  },
  {
    id: "romeo_juliet",
    title: "Romeo & Juliet",
    url: "https://youtu.be/APL4Kh9tj8I",
    angle: "Candlelit period drama with ensemble emotion & original score",
  },
];

export const SEASON1_EPISODES = [
  {
    id: "s1-e01",
    code: "S1 E 01",
    episodeNum: 1,
    weekLabel: "Week 1",
    publishDate: "Tue, Jan 12",
    track: "the_script",
    trackLabel: "Act I • The Script",
    gctFormat: "Craft Walkthrough",
    title: "From One Spark to a Five-Minute Movie",
    vision: "One Spark → Full Film",
    thumb: "/static/images/season1/ep01.jpg",
    hook: "Most AI video stops at a flashy six-second moment. Watch how a filmmaker directs a single quiet sentence into a complete, emotionally cohesive five-minute film.",
    whatBuildersLearn:
      "Open on the finished movie first, then walk through directing five creative departments as one unified vision — Story, Visual Look, Cast & Sets, Voice & Score, and Final Cut.",
    modelsAndStack: ["Story & Pacing", "Gemini", "Imagen", "Veo", "Lyria"],
    thumbnailConcept: "ONE SPARK. ONE FILM. (Director's rainy desk & golden projector light — go/cloud-video-template)",
    miniChallenge: "Write one vivid three-sentence film spark tonight and name its light, hero, and musical mood.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["habits", "starlight_courier"],
    playbookLabel: "Visual Explainer",
    scriptPath: "examples/scripts/season1/s1_e01_idea_to_video_pipeline.txt",
    starter: {
      title: "S1 E 01: FROM ONE SPARK TO A FIVE-MINUTE MOVIE",
      premise:
        "Take a single quiet creative sentence and direct a complete, emotionally cohesive five-minute film — weaving story, cinematography, casting, voice, and original score into one unified world.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Iapetus",
    },
  },
  {
    id: "s1-e02",
    code: "S1 E 02",
    episodeNum: 2,
    weekLabel: "Week 2",
    publishDate: "Tue, Jan 19",
    track: "the_script",
    trackLabel: "Act I • The Script",
    gctFormat: "Storyboard Craft",
    title: "Every Great Film Begins on the Storyboard Wall",
    vision: "30-Beat Storyboard",
    thumb: "/static/images/season1/ep02.jpg",
    hook: "Great movies aren't improvised shot by shot — sculpt one creative premise into thirty ten-second visual beats where every frame carries one clear emotion.",
    whatBuildersLearn:
      "Master the One Shot, One Emotion rule, shape a five-minute rhythm across thirty visual breaths, name cast and worlds upfront, and pace dialogue against silence.",
    modelsAndStack: ["Visual Storyboards", "Pacing & Beats", "Gemini"],
    thumbnailConcept: "ONE SHOT. ONE EMOTION. (Warmly lit charcoal storyboard wall — go/cloud-video-template)",
    miniChallenge: "Sketch or write six ten-second visual beat cards for a one-minute silent film.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["habits", "romeo_juliet"],
    playbookLabel: "2D Visual Storyboard",
    scriptPath: "examples/scripts/season1/s1_e02_story_blueprints_and_playbooks.txt",
    starter: {
      title: "S1 E 02: EVERY GREAT FILM BEGINS ON THE STORYBOARD WALL",
      premise:
        "Turn a raw creative spark into a disciplined thirty-beat visual storyboard where every ten-second scene carries one clear emotion, visual purpose, and theatrical rhythm.",
      template: "faceless_2d_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Kore",
    },
  },
  {
    id: "s1-e03",
    code: "S1 E 03",
    episodeNum: 3,
    weekLabel: "Week 3",
    publishDate: "Tue, Jan 26",
    track: "the_look",
    trackLabel: "Act II • The Look",
    gctFormat: "Cinematography Lookbook",
    title: "One Visual Soul from First Frame to Final Credits",
    vision: "One Visual Look",
    thumb: "/static/images/season1/ep03.jpg",
    hook: "Anchor one unforgettable film look — lighting, grain, lens warmth, and shadow harmony — and carry that unmistakable signature across thirty completely different locations.",
    whatBuildersLearn:
      "Craft one North Star Master Look Frame, separate lighting mood from literal objects, balance warm practical highlights against deep shadows, and hold one color grade across day and night.",
    modelsAndStack: ["Cinematography", "Color Grade", "Imagen", "Veo"],
    thumbnailConcept: "ONE LOOK. THIRTY SHOTS. (Forest, street & lighthouse in one film grade — go/cloud-video-template)",
    miniChallenge: "Pick one favorite movie frame and describe its light, lens, palette, and texture in five sensory lines without naming a single object.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["puerto_rico", "habits"],
    playbookLabel: "Editorial Lookbook",
    scriptPath: "examples/scripts/season1/s1_e03_visual_style_dna.txt",
    starter: {
      title: "S1 E 03: ONE VISUAL SOUL FROM FIRST FRAME TO FINAL CREDITS",
      premise:
        "Anchor one unforgettable cinematic look — lighting, film grain, lens warmth, and shadow palette — and carry that unmistakable visual signature across thirty completely different movie locations.",
      template: "vox_collage_doc",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Leda",
    },
  },
  {
    id: "s1-e04",
    code: "S1 E 04",
    episodeNum: 4,
    weekLabel: "Week 4",
    publishDate: "Tue, Feb 2",
    track: "the_look",
    trackLabel: "Act II • The Look",
    gctFormat: "Casting Walkthrough",
    title: "Casting a Hero Your Audience Knows in Every Cut",
    vision: "Same Hero, Every Cut",
    thumb: "/static/images/season1/ep04.jpg",
    hook: "Audiences fall in love with people, not shifting faces — use the two-portrait screen-test method so your protagonist stays unmistakable from intimate close-up to wide shot.",
    whatBuildersLearn:
      "Capture an intimate Rembrandt screen-test portrait first, derive a full-wardrobe standing reference directly from that face, assign one iconic costume signature, and direct expressive emotion on camera.",
    modelsAndStack: ["Casting & Wardrobe", "Screen Test", "Imagen", "Veo"],
    thumbnailConcept: "SAME SOUL. EVERY FRAME. (Screen-test portrait paired with on-location still — go/cloud-video-template)",
    miniChallenge: "Cast one original protagonist tonight with a vivid expression, one signature coat or color, and one worn personal prop.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["starlight_courier", "romeo_juliet"],
    playbookLabel: "Visual Explainer",
    scriptPath: "examples/scripts/season1/s1_e04_consistent_cast_lock.txt",
    starter: {
      title: "S1 E 04: CASTING A HERO YOUR AUDIENCE KNOWS IN EVERY CUT",
      premise:
        "Use the filmmaker's two-portrait screen-test method to lock your protagonist's face, presence, and signature wardrobe so audiences recognize them instantly from intimate close-up to sweeping wide shot.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Erinome",
    },
  },
  {
    id: "s1-e05",
    code: "S1 E 05",
    episodeNum: 5,
    weekLabel: "Week 5",
    publishDate: "Tue, Feb 9",
    track: "the_look",
    trackLabel: "Act II • The Look",
    gctFormat: "Production Design",
    title: "Production Design: Building Movie Worlds That Feel Real",
    vision: "Grounded Film Sets",
    thumb: "/static/images/season1/ep05.jpg",
    hook: "Keep movie locations physically grounded as cameras move by scouting clean exterior streets and matching interior rooms separately — completely empty before actors enter.",
    whatBuildersLearn:
      "Apply the One Frame, One Point of View rule, match exterior architecture to lived-in interiors seamlessly, keep master sets unoccupied, and anchor props and horizons for solid movement.",
    modelsAndStack: ["Production Design", "Set Scouting", "Imagen", "Veo"],
    thumbnailConcept: "WORLDS THAT HOLD. (Twilight bookshop exterior beside candlelit interior — go/cloud-video-template)",
    miniChallenge: "Envision one favorite story place as two clean empty location photographs: the street approach outside and the room inside.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["starlight_courier", "puerto_rico"],
    playbookLabel: "Production Design Walk",
    scriptPath: "examples/scripts/season1/s1_e05_single_perspective_sets.txt",
    starter: {
      title: "S1 E 05: PRODUCTION DESIGN — BUILDING MOVIE WORLDS THAT FEEL REAL",
      premise:
        "Build movie locations that hold together as cameras move by scouting clean exterior and interior sets separately, dressing every room empty before actors enter, and anchoring spatial truth.",
      template: "faceless_2d_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Puck",
    },
  },
  {
    id: "s1-e06",
    code: "S1 E 06",
    episodeNum: 6,
    weekLabel: "Week 6",
    publishDate: "Tue, Feb 16",
    track: "sound_cut",
    trackLabel: "Act III • Sound & Cut",
    gctFormat: "Voice & Pacing",
    title: "Voice and Rhythm: Letting the Storyteller Lead the Edit",
    vision: "Voice Leads the Cut",
    thumb: "/static/images/season1/ep06.jpg",
    hook: "Never clip a breath or rush a line — discover the documentary editor's voice-first craft, where natural spoken cadence and warm human delivery dictate every visual cut.",
    whatBuildersLearn:
      "Write for the human ear instead of the page, time narration before locking picture length, rehearse privately with a table-read voice then record warm human voiceover for premiere, and align clean captions.",
    modelsAndStack: ["Voice Direction", "Editorial Rhythm", "Human VO", "Veo"],
    thumbnailConcept: "VOICE LEADS THE CUT. (Vintage brass studio microphone in golden spotlight — go/cloud-video-template)",
    miniChallenge: "Read a three-sentence movie opening aloud slowly with a stopwatch and time three visual beats to your natural breath.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["habits", "puerto_rico"],
    playbookLabel: "Sound & Rhythm Walk",
    scriptPath: "examples/scripts/season1/s1_e06_audio_first_narration.txt",
    starter: {
      title: "S1 E 06: VOICE AND RHYTHM — LETTING THE STORYTELLER LEAD THE EDIT",
      premise:
        "Discover the voice-first rhythm method used by master documentary editors — letting natural spoken cadence, gentle pauses, and warm human delivery dictate the exact breath of every picture cut.",
      template: "faceless_2d_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Rasalgethi",
    },
  },
  {
    id: "s1-e07",
    code: "S1 E 07",
    episodeNum: 7,
    weekLabel: "Week 7",
    publishDate: "Tue, Feb 23",
    track: "sound_cut",
    trackLabel: "Act III • Sound & Cut",
    gctFormat: "Film Scoring",
    title: "Original Score: Weaving Voice, Foley and Music into Emotion",
    vision: "Voice, Foley & Score",
    thumb: "/static/images/season1/ep07.jpg",
    hook: "Close your eyes in a movie theater and half the emotion is still alive — layer intimate voice, living-world foley, and an unbroken original score that swells in silence and bows to speech.",
    whatBuildersLearn:
      "Keep on-camera sound purely tactile and foley-rich, compose one continuous instrumental theme with Lyria that bridges cuts smoothly, and sculpt the dance between warm music and clear narration.",
    modelsAndStack: ["Original Score", "Foley & Sound", "Lyria", "Veo"],
    thumbnailConcept: "CINEMA SOUNDSCAPES. (Solo cellist bathed in warm golden rim light — go/cloud-video-template)",
    miniChallenge: "Score a thirty-second silent morning scene by listing three subtle real-world sounds and the single instrument that carries its mood.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["romeo_juliet", "habits"],
    playbookLabel: "Scoring Walkthrough",
    scriptPath: "examples/scripts/season1/s1_e07_three_bus_sound_and_music.txt",
    starter: {
      title: "S1 E 07: ORIGINAL SCORE — WEAVING VOICE, FOLEY AND MUSIC INTO EMOTION",
      premise:
        "Layer three harmonious cinematic worlds — intimate human narration, tactile room-tone and foley, and an unbroken original film score that swells in silence and bows gently beneath speech.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Despina",
    },
  },
  {
    id: "s1-e08",
    code: "S1 E 08",
    episodeNum: 8,
    weekLabel: "Week 8",
    publishDate: "Tue, Mar 2",
    track: "sound_cut",
    trackLabel: "Act III • Sound & Cut",
    gctFormat: "Camera Continuity",
    title: "Invisible Cuts: Carrying Fluid Camera Movement Across Shots",
    vision: "Seamless Camera Cuts",
    thumb: "/static/images/season1/ep08.jpg",
    hook: "The greatest compliment an editor can hear is that nobody noticed the cut — bridge the crispest closing frame of Shot 1 straight into Shot 2 so clips flow like one unbroken move.",
    whatBuildersLearn:
      "Choose between establishing, fresh-angle, and continuous cuts, anchor rooms with a master blocking frame, bridge cleanly off a sharp tail frame, and match motion direction and eyelines across seams.",
    modelsAndStack: ["Camera Movement", "Invisible Cuts", "Veo", "Imagen"],
    thumbnailConcept: "INVISIBLE CUTS. (35mm camera gliding along curved dolly tracks in candlelight — go/cloud-video-template)",
    miniChallenge: "Choreograph a three-shot continuous arrival: gliding toward a wooden door, touching the brass latch, and stepping into a sunlit room.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["puerto_rico", "starlight_courier"],
    playbookLabel: "Camera Continuity Walk",
    scriptPath: "examples/scripts/season1/s1_e08_start_frames_continuity.txt",
    starter: {
      title: "S1 E 08: INVISIBLE CUTS — CARRYING FLUID CAMERA MOVEMENT ACROSS SHOTS",
      premise:
        "Bridge the crisp closing frame of one shot straight into the opening breath of the next — turning individual clips into sweeping, unbroken cinematic sequences that keep viewers inside the dream.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Alnilam",
    },
  },
  {
    id: "s1-e09",
    code: "S1 E 09",
    episodeNum: 9,
    weekLabel: "Week 9",
    publishDate: "Tue, Mar 9",
    track: "premiere",
    trackLabel: "Act IV • Premiere",
    gctFormat: "Director's Craft Essay",
    title: "The Director's Eye: Catching Every Tiny Flaw Before Release",
    vision: "Director's Continuity Eye",
    thumb: "/static/images/season1/ep09.jpg",
    hook: "Taste is what turns an experiment into cinema — develop a script supervisor's five-point eye to spot continuity slips early, refine cleanly once, and build your studio taste book.",
    whatBuildersLearn:
      "Inspect faces, light, grounded sets, frame cleanliness, and motion across beginning, middle, and closing beats; reshoot thoughtfully once; and turn discoveries into positive creative habits.",
    modelsAndStack: ["Continuity Eye", "Taste & Polish", "Gemini", "Veo"],
    thumbnailConcept: "THE DIRECTOR'S EYE. (Glowing 35mm film strips beneath a brass optical loupe — go/cloud-video-template)",
    miniChallenge: "Pause any favorite short film at three frames and write a crisp three-line script supervisor's note on light, wardrobe, and background truth.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["starlight_courier", "romeo_juliet"],
    playbookLabel: "Editorial Craft Essay",
    scriptPath: "examples/scripts/season1/s1_e09_vision_qa_guardrail_rulebooks.txt",
    starter: {
      title: "S1 E 09: THE DIRECTOR'S EYE — CATCHING EVERY TINY FLAW BEFORE RELEASE",
      premise:
        "Build an eagle-eyed script supervisor's habit — spotting tiny continuity slips in faces, light, sets, and motion early, refining cleanly once, and turning hard-won lessons into your studio's taste book.",
      template: "vox_collage_doc",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Sadaltager",
    },
  },
  {
    id: "s1-e10",
    code: "S1 E 10",
    episodeNum: 10,
    weekLabel: "Week 10",
    publishDate: "Tue, Mar 16",
    track: "premiere",
    trackLabel: "Act IV • Premiere",
    gctFormat: "Season Finale Showcase",
    title: "Premiere Night: Bringing Your Creative Studio to Makers Everywhere",
    vision: "Premiere Night Studio",
    thumb: "/static/images/season1/ep10.jpg",
    hook: "A movie isn't finished until the house lights dim — bring all ten chapters of filmmaking craft into one shared creative studio, protect every draft, and step into premiere night.",
    whatBuildersLearn:
      "Archive every storyboard, lookbook, and cut safely on Google Cloud, host private team screenings without stepping on a collaborator's film, and complete the premiere-night checklist for YouTube.",
    modelsAndStack: ["Shared Studio", "Premiere Craft", "Google Cloud"],
    thumbnailConcept: "PREMIERE NIGHT. (Darkened movie theater beneath a golden 35mm projector beam — go/cloud-video-template)",
    miniChallenge: "Direct a sixty-second short film applying three lessons from Season 1 and host a quiet screening for friends or teammates.",
    channels: ["YouTube (16:9)"],
    showcaseIds: ["habits", "starlight_courier", "puerto_rico", "romeo_juliet"],
    playbookLabel: "Season Finale Showcase",
    scriptPath: "examples/scripts/season1/s1_e10_shipping_genmedia_cloud_run.txt",
    starter: {
      title: "S1 E 10: PREMIERE NIGHT — BRINGING YOUR CREATIVE STUDIO TO MAKERS EVERYWHERE",
      premise:
        "Bring all ten chapters of generative filmmaking together into one shared creative studio — preserving every draft safely, hosting private screenings, and stepping into premiere night on YouTube.",
      template: "educational_explainer",
      duration: 300,
      aspectRatio: "16:9",
      audience: "Filmmakers, Creative Directors & Visual Storytellers (YouTube 16:9)",
      voice: "Iapetus",
    },
  },
];

const SHOWCASE_BY_ID = new Map(SHOWCASE_VIDEOS.map((v) => [v.id, v]));
const scriptCache = new Map();

const ACT_META = {
  the_script: { label: "Script", dotClass: "is-act1" },
  the_look: { label: "Look", dotClass: "is-act2" },
  sound_cut: { label: "Sound & Cut", dotClass: "is-act3" },
  premiere: { label: "Premiere", dotClass: "is-act4" },
};

const CALENDAR_BANDS = [
  {
    range: "WEEKS 1 – 5  ·  JAN 12 – FEB 9",
    acts: ["the_script", "the_look"],
    start: 0,
    end: 5,
  },
  {
    range: "WEEKS 6 – 10  ·  FEB 16 – MAR 16",
    acts: ["sound_cut", "premiere"],
    start: 5,
    end: 10,
  },
];

async function fetchEpisodeScript(ep) {
  if (scriptCache.has(ep.id)) return scriptCache.get(ep.id);
  const res = await apiGet(`/api/projects/season1-scripts/${encodeURIComponent(ep.id)}`);
  scriptCache.set(ep.id, res);
  return res;
}

function parseCalendarDate(publishDate) {
  // e.g. "Tue, Jan 12" -> { month: "Jan", weekday: "Tue", day: "12", dateLabel: "Jan 12" }
  const m = String(publishDate || "").match(/^([A-Za-z]+),\s*([A-Za-z]+)\s+(\d+)$/);
  if (!m) return { month: "", weekday: "", day: "", dateLabel: publishDate || "" };
  return { month: m[2], weekday: m[1], day: m[3], dateLabel: `${m[2]} ${m[3]}` };
}

export function formatSeason1CalendarMarkdown() {
  const rowMd = (slice) => {
    const hdr = `| ${slice.map((ep) => `W${ep.episodeNum} · ${parseCalendarDate(ep.publishDate).dateLabel}`).join(" | ")} |`;
    const sep = `| ${slice.map(() => ":---:").join(" | ")} |`;
    const cells = `| ${slice
      .map((ep) => `**${ep.vision}**<br>\`▶ 5:00\` · [${ep.code}](${ep.scriptPath})`)
      .join(" | ")} |`;
    return [hdr, sep, cells];
  };
  return [
    "# Season 1 Calendar",
    "",
    "10 Tuesdays · Jan 12 – Mar 16 · 5:00 YouTube (16:9)",
    "",
    ...rowMd(SEASON1_EPISODES.slice(0, 5)),
    "",
    ...rowMd(SEASON1_EPISODES.slice(5, 10)),
  ].join("\n");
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
 * Open a 10-second visual Season 1 calendar table (5x2 weekly grid with 16:9 video-vision placeholders).
 * Hover or select any week to preview or load its full 5-minute script with one click.
 */
export function openSeason1CalendarModal({ onLaunchEpisode } = {}) {
  let selectedId = null;
  const boardHost = el("div", {
    className: "cal-board",
    role: "grid",
    "aria-label": "Season 1 Weekly Video Calendar",
  });
  const focusHost = el("div", { className: "cal-focus-bar" });

  async function launchWithFullScript(ep, triggerBtn) {
    const origText = triggerBtn ? triggerBtn.textContent : "";
    if (triggerBtn) {
      triggerBtn.disabled = true;
      triggerBtn.textContent = "Loading…";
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
      triggerBtn.textContent = "…";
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
      { className: "cal-script-meta" },
      el("span", {
        text: `${ep.code} · ${ep.publishDate} · 5:00 (${scriptData.explicit_scene_count || 30} scenes · ${scriptData.word_count || 0} words) · Voice: ${ep.starter.voice}`,
      })
    );

    const preEl = el("pre", {
      className: "calendar-script-pre",
      text: scriptData.text || "",
    });

    openModal(
      `${ep.code} — ${ep.title}`,
      [metaRow, preEl],
      [
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: "Load Script →",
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
                showToast(`Copied ${ep.code} script to clipboard.`);
              }
            } catch {
              showToast(`Could not copy ${ep.code} script.`, true);
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-ghost",
          text: "← Calendar",
          onClick: () => openSeason1CalendarModal({ onLaunchEpisode }),
        }),
      ],
      { panelClass: "modal-panel-wide calendar-modal-panel" }
    );
  }

  function renderFocusBar() {
    clear(focusHost);
    const ep = SEASON1_EPISODES.find((item) => item.id === selectedId);
    if (!ep) {
      focusHost.appendChild(
        el("span", {
          className: "cal-focus-hint",
          text: "Click a week to inspect · hover any video slot for Script or Load →",
        })
      );
      return;
    }

    const dt = parseCalendarDate(ep.publishDate);
    const act = ACT_META[ep.track] || { label: ep.trackLabel, dotClass: "is-act1" };
    focusHost.append(
      el(
        "div",
        { className: "cal-focus-info" },
        el("span", { className: `cal-act-dot ${act.dotClass}` }),
        el("span", { className: "cal-focus-code", text: `W${ep.episodeNum} · ${dt.dateLabel}` }),
        el("span", { className: "cal-focus-title", text: ep.title, title: ep.title })
      ),
      el(
        "div",
        { className: "cal-focus-actions" },
        el("button", {
          type: "button",
          className: "cal-slot-btn",
          text: "Script",
          onClick: (e) => openScriptPreview(ep, e.currentTarget),
        }),
        el("button", {
          type: "button",
          className: "cal-slot-btn is-primary",
          text: "Load Script →",
          onClick: (e) => launchWithFullScript(ep, e.currentTarget),
        })
      )
    );
  }

  function renderBoard() {
    clear(boardHost);

    for (const band of CALENDAR_BANDS) {
      const bandLegend = el(
        "div",
        { className: "cal-band-legend" },
        ...band.acts.map((actKey) => {
          const act = ACT_META[actKey];
          return el(
            "span",
            { className: "cal-legend-item" },
            el("span", { className: `cal-act-dot ${act.dotClass}` }),
            el("span", { text: act.label })
          );
        })
      );

      boardHost.appendChild(
        el(
          "div",
          { className: "cal-band-head" },
          el("span", { className: "cal-band-range", text: band.range }),
          bandLegend
        )
      );

      const weekRow = el("div", { className: "cal-week-row", role: "row" });

      for (const ep of SEASON1_EPISODES.slice(band.start, band.end)) {
        const dt = parseCalendarDate(ep.publishDate);
        const act = ACT_META[ep.track] || { label: ep.trackLabel, dotClass: "is-act1" };
        const isSelected = selectedId === ep.id;
        const epTag = `E${String(ep.episodeNum).padStart(2, "0")}`;

        const scriptBtn = el("button", {
          type: "button",
          className: "cal-slot-btn",
          text: "Script",
          title: `Read 5:00 script for ${ep.code}`,
          onClick: (e) => {
            e.stopPropagation();
            openScriptPreview(ep, e.currentTarget);
          },
        });

        const loadBtn = el("button", {
          type: "button",
          className: "cal-slot-btn is-primary",
          text: "Load →",
          title: `Load ${ep.code} into New Film`,
          onClick: (e) => {
            e.stopPropagation();
            launchWithFullScript(ep, e.currentTarget);
          },
        });

        const cell = el(
          "div",
          {
            className: `cal-cell ${act.dotClass}${isSelected ? " is-selected" : ""}`,
            role: "gridcell",
            tabIndex: "0",
            title: `${ep.code} (${ep.publishDate}) — ${ep.title}`,
            onClick: () => {
              selectedId = isSelected ? null : ep.id;
              renderBoard();
              renderFocusBar();
            },
            onKeyDown: (e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                selectedId = isSelected ? null : ep.id;
                renderBoard();
                renderFocusBar();
              }
            },
          },
          el(
            "div",
            { className: "cal-cell-head" },
            el(
              "span",
              { className: "cal-cell-date" },
              el("span", { className: "cal-cell-week", text: `W${ep.episodeNum}` }),
              el("span", { className: "cal-cell-day", text: dt.dateLabel })
            ),
            el("span", { className: `cal-cell-ep ${act.dotClass}`, text: epTag })
          ),
          el(
            "div",
            { className: "cal-video-slot" },
            el("img", {
              className: "cal-slot-img",
              src: ep.thumb,
              alt: `Week ${ep.episodeNum} video vision: ${ep.vision}`,
              loading: "eager",
              decoding: "async",
            }),
            el("span", { className: "cal-slot-play", "aria-hidden": "true" }),
            el("span", { className: "cal-slot-dur", text: "5:00" }),
            el("div", { className: "cal-slot-actions" }, scriptBtn, loadBtn)
          ),
          el("div", { className: "cal-cell-vision", text: ep.vision })
        );

        weekRow.appendChild(cell);
      }

      boardHost.appendChild(weekRow);
    }
  }

  renderBoard();
  renderFocusBar();

  const copyLink = el("button", {
    type: "button",
    className: "cal-top-link",
    text: "Copy",
    title: "Copy 10-week calendar table as Markdown",
    onClick: async () => {
      const md = formatSeason1CalendarMarkdown();
      try {
        if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
          await navigator.clipboard.writeText(md);
          showToast("Copied Season 1 calendar table (Markdown).");
        }
      } catch {
        showToast("Could not copy calendar.", true);
      }
    },
  });

  const topStrip = el(
    "div",
    { className: "cal-top-strip" },
    el("span", { className: "cal-top-meta", text: "10 Tuesdays · Jan 12 – Mar 16 · 5:00 YouTube (16:9)" }),
    el(
      "div",
      { className: "cal-top-links" },
      buildExternalLink(SEASON1_SERIES.pitchDeckUrl, "Deck ↗", "cal-top-link", "Open Pitch Deck"),
      copyLink
    )
  );

  const notesFooter = el(
    "details",
    { className: "cal-notes-footer" },
    el("summary", { className: "cal-notes-summary", text: "Notes & reference links" }),
    el(
      "div",
      { className: "cal-notes-body" },
      el(
        "div",
        { className: "cal-notes-films" },
        buildExternalLink(SEASON1_SERIES.gctGuidelinesUrl, "Publishing Guidelines ↗", "cal-top-link", "Open Publishing Guidelines"),
        buildExternalLink(SEASON1_SERIES.liveAppUrl, "Live Studio ↗", "cal-top-link", "Open Live Studio"),
        ...SHOWCASE_VIDEOS.map((v) =>
          buildExternalLink(v.url, `▶ ${v.title}`, "cal-drawer-link", `${v.title} — ${v.angle}`)
        )
      ),
      el("p", { className: "cal-notes-policy", text: SEASON1_SERIES.voicePolicy }),
      el(
        "ul",
        { className: "cal-notes-rules" },
        ...GCT_PREPUBLISH_RULES.map((r) =>
          el("li", {}, el("strong", { text: `${r.title}: ` }), el("span", { text: r.detail }))
        )
      )
    )
  );

  openModal("Season 1 Calendar", [topStrip, boardHost, focusHost, notesFooter], [], {
    panelClass: "modal-panel-wide calendar-modal-panel",
  });
}
