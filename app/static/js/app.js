/**
 * StoryCraft — Calm, Guided 5-Stage AI Film Studio Frontend
 * Strict DOM construction (zero innerHTML, zero inline styles), progressive disclosure,
 * Master-Detail Stage 4 Scene Director, SSE live progress, and Guardrail Rulebook.
 */

import { apiGet, apiPost, apiUpload, clearClientAuth, setCsrfToken, setSessionRefreshHandler } from "./api.js?v=20261202h";
import { createInfoTrigger, openSkillsLibraryModal } from "./craft_info.js?v=20261203c";
import { clear, el } from "./dom.js?v=20261201b";
import { closeModal, confirmDialog, openImageLightbox, openModal, showToast } from "./modals.js?v=20261202d";
import { openSeason1CalendarModal } from "./season1_calendar.js?v=20261208e";
import { openVoiceStudioModal } from "./voice_studio.js?v=20261202b";

const STAGES = [
  { id: "stage1", num: 1, label: "Story" },
  { id: "stage2", num: 2, label: "Style" },
  { id: "stage3", num: 3, label: "Cast & Sets" },
  { id: "stage4", num: 4, label: "Scenes" },
  { id: "stage5", num: 5, label: "Final Film" },
];

const EXAMPLE_PREMISES = [
  {
    label: "Montgolfier Hot Air Balloon (1782)",
    premise:
      "How the Montgolfier papermaker brothers in 1782 France invented the first hot air balloon, flew a sheep, duck, and rooster at Versailles, and opened the sky to human flight.",
    template: "historical_mini_doc",
    duration: 60,
  },
  {
    label: "King Arthur & The Sword in the Stone",
    premise:
      "Long ago the old king died without an heir. A mysterious sword appeared in a stone; mighty knights failed until a young squire named Arthur pulled it free and began his legend.",
    template: "fable_legend",
    duration: 60,
  },
  {
    label: "Why Ocean Bays Glow Electric Blue",
    premise:
      "Explain why certain ocean bays glow electric blue at night through tiny bioluminescent plankton triggering a chemical flash whenever waves disturb them.",
    template: "educational_explainer",
    duration: 45,
  },
];

const ASSET_CATEGORIES = [
  { kind: "character", title: "Cast", shortLabel: "Cast", addLabel: "+ Add Character", emptyText: "No characters yet." },
  { kind: "prop", title: "Props", shortLabel: "Props", addLabel: "+ Add Prop", emptyText: "No props yet." },
  { kind: "location", title: "Sets & Locations", shortLabel: "Sets", addLabel: "+ Add Set", emptyText: "No sets or locations yet." },
];

const state = {
  session: null,
  projects: [],
  activeProjectId: null,
  workspace: null,
  activeStage: "stage1",
  activeSceneId: null,
  activeAssetCategory: "all",
  generatingAssetIds: new Set(),
  generatingAssetModes: new Map(),
  generatingAssetBatch: false,
  generatingStyleTargets: new Set(),
  renderingSceneIds: new Set(),
  renderingSceneBatch: false,
  voicingSceneIds: new Set(),
  voicingSceneBatch: false,
  generatingSceneMusicIds: new Set(),
  tighteningSceneBatch: false,
  assemblingFilm: false,
  applyingContinuity: false,
  savingFilm: false,
  autosavingProjectIds: new Set(),
  imageQuality: "fast",
  editingDirection: false,
  creatingNew: false,
  pendingNewFilmDraft: null,
  eventSource: null,
  sseReconnectTimer: null,
  sseReconnectAttempt: 0,
  lastSseActivityAt: 0,
  activeJobWatchdogTimer: null,
  activeJob: null,
  lastJobSignature: "",
  scrubbingVideo: false,
  pendingWorkspaceRefresh: false,
};

function openPublishingCalendar() {
  openSeason1CalendarModal({
    onLaunchEpisode: (ep, scriptData = null) => {
      const st = (ep && ep.starter) || {};
      const code = (ep && ep.code) || `S1 E ${String((ep && ep.episodeNum) || 1).padStart(2, "0")}`;
      state.pendingNewFilmDraft = {
        code,
        episodeNum: ep.episodeNum,
        title: st.title || `${code}: ${ep.title || ""}`,
        premise: st.premise || ep.hook || "",
        template: st.template || "educational_explainer",
        duration: Number(st.duration) || 300,
        aspectRatio: st.aspectRatio || "16:9",
        audience: st.audience || "Developers, Cloud Builders & Creative Technologists",
        voice: st.voice || "",
        scriptData: scriptData || null,
      };
      state.creatingNew = true;
      state.activeProjectId = null;
      state.workspace = null;
      state.activeSceneId = null;
      state.editingDirection = false;
      disconnectEvents();
      renderAll();
      const loadedKind = scriptData && scriptData.text ? "full 5-minute (30-scene) script" : "episode brief";
      showToast(`Loaded ${code} ${loadedKind} — click Continue → to generate storyboard.`);
    },
  });
}

async function init() {
  document.getElementById("btn-new-film").addEventListener("click", () => {
    state.pendingNewFilmDraft = null;
    state.creatingNew = true;
    state.activeProjectId = null;
    state.workspace = null;
    state.activeSceneId = null;
    state.editingDirection = false;
    disconnectEvents();
    renderAll();
  });

  document.getElementById("btn-recover-film").addEventListener("click", openRecoverFilmModal);
  const rulesNavBtn = document.getElementById("btn-open-rules");
  rulesNavBtn.addEventListener("click", openRulebookModal);
  const rulesInfoSlot = document.getElementById("rules-info-slot");
  if (rulesInfoSlot) {
    rulesInfoSlot.appendChild(
      infoIcon(() => {
        const m = activeModels();
        return {
          title: "Self-Improving Guardrail Rulebook",
          stageLabel: "Cross-Stage Quality Loop",
          summary:
            "Every time you flag a visual or motion defect with 'Something Looks Wrong?', StoryCraft diagnoses the root cause, patches the scene prompt, and optionally saves a reusable guardrail that compiles into future prompts automatically.",
          models: [
            { role: "Issue Diagnosis & Prompt Patch", model: m.planner, detail: "Rewrites failing motion/staging beats and generalizes a reusable rule." },
            { role: "Deterministic Prompt Compiler", model: "StoryCraft Compiler", detail: "Injects up to 14 active rules directly into every compiled scene prompt." },
          ],
          skillIds: ["omni-cinematic-direction", "causal-physics-world-lock", "rai-safe-prompt-craft", "video-qa-continuity"],
          steps: [
            "Seeds 12 production-tested failure rules (e.g., 1-image = 1-perspective, empty props, rigid world-lock physics, clean voice bed).",
            "When you report an issue in Step 4, the planner rewrites the failing beat and extracts a compact reusable rule.",
            "Enabled global and project rules are appended deterministically during Step 4 prompt compilation.",
          ],
        };
      })
    );
  }
  const skillsNavBtn = document.getElementById("btn-open-skills");
  if (skillsNavBtn) {
    skillsNavBtn.addEventListener("click", () => openSkillsLibraryModal(state.session));
  }
  const calendarNavBtn = document.getElementById("btn-open-calendar");
  if (calendarNavBtn) {
    calendarNavBtn.addEventListener("click", openPublishingCalendar);
  }
  document.getElementById("btn-open-settings").addEventListener("click", openStudioStatusModal);
  const lockStudioBtn = document.getElementById("btn-lock-studio");
  if (lockStudioBtn) {
    lockStudioBtn.addEventListener("click", handleLockStudioLogout);
  }

  setSessionRefreshHandler(async () => {
    try {
      const fresh = await apiGet("/api/auth/session");
      state.session = fresh;
      setCsrfToken(fresh.csrf_token);
      if (!fresh.authenticated) {
        showLockScreen("Your studio session expired. Enter your password to continue.");
        return false;
      }
      renderModeDot();
      if (state.activeProjectId) {
        connectEvents(state.activeProjectId);
      }
      return true;
    } catch {
      return false;
    }
  });

  try {
    state.session = await apiGet("/api/auth/session");
    setCsrfToken(state.session.csrf_token);
    if (!state.session.authenticated) {
      showLockScreen();
      return;
    }
    await bootAuthenticatedStudio();
  } catch (err) {
    showToast(err.message || "Failed to initialize StoryCraft.", true);
  }
}

async function bootAuthenticatedStudio() {
  const lockEl = document.getElementById("lock-screen");
  const shellEl = document.getElementById("app-shell");
  if (lockEl) {
    clear(lockEl);
    lockEl.classList.add("hidden");
  }
  if (shellEl) {
    shellEl.classList.remove("hidden");
  }
  const lockStudioBtn = document.getElementById("btn-lock-studio");
  if (lockStudioBtn) {
    if (state.session && state.session.password_required) {
      lockStudioBtn.classList.remove("hidden");
    } else {
      lockStudioBtn.classList.add("hidden");
    }
  }
  renderModeDot();
  await loadProjects();
  const personalFilms = state.projects.filter((p) => p.is_owner && !p.is_example);
  if (personalFilms.length > 0) {
    await selectProject(personalFilms[0].id);
  } else {
    state.creatingNew = true;
    renderAll();
  }
}

async function handleLockStudioLogout() {
  disconnectEvents();
  try {
    await apiPost("/api/auth/logout", {});
  } catch {
    // Even if session already expired, continue clearing local state and reloading
  }
  clearClientAuth();
  state.session = null;
  state.projects = [];
  state.workspace = null;
  state.activeProjectId = null;
  window.location.replace("/");
}

function showLockScreen(initialMessage = "") {
  disconnectEvents();
  closeModal();
  const shellEl = document.getElementById("app-shell");
  const lockEl = document.getElementById("lock-screen");
  if (shellEl) shellEl.classList.add("hidden");
  if (!lockEl) return;
  clear(lockEl);
  lockEl.classList.remove("hidden");

  const pwdInp = el("input", {
    id: "studio-password-input",
    type: "password",
    autocomplete: "current-password",
    placeholder: "Enter studio password",
    required: true,
  });
  const errBox = el("div", {
    className: initialMessage ? "lock-error" : "lock-error hidden",
    role: "alert",
    text: initialMessage || "",
  });
  const submitBtn = el("button", {
    type: "submit",
    className: "btn btn-primary btn-block",
    text: "Unlock Studio",
  });

  const form = el(
    "form",
    { className: "lock-form" },
    el(
      "div",
      { className: "field" },
      el("label", { for: "studio-password-input", text: "Studio Password" }),
      pwdInp
    ),
    errBox,
    submitBtn
  );

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const candidate = pwdInp.value;
    if (!candidate) {
      errBox.textContent = "Please enter the studio password.";
      errBox.classList.remove("hidden");
      pwdInp.focus();
      return;
    }
    errBox.classList.add("hidden");
    errBox.textContent = "";
    submitBtn.disabled = true;
    submitBtn.textContent = "Verifying…";

    const attemptLogin = async () => apiPost("/api/auth/login", { password: candidate });
    try {
      let sessionData;
      try {
        sessionData = await attemptLogin();
      } catch (firstErr) {
        // Recover cleanly once if pre-auth CSRF token went stale across a restart
        if (firstErr && /csrf|session expired/i.test(firstErr.message || "")) {
          const pre = await apiGet("/api/auth/session");
          setCsrfToken(pre.csrf_token);
          sessionData = await attemptLogin();
        } else {
          throw firstErr;
        }
      }
      pwdInp.value = "";
      state.session = sessionData;
      setCsrfToken(sessionData.csrf_token);
      await bootAuthenticatedStudio();
    } catch (err) {
      pwdInp.value = "";
      errBox.textContent = (err && err.message) || "Incorrect studio password.";
      errBox.classList.remove("hidden");
      submitBtn.disabled = false;
      submitBtn.textContent = "Unlock Studio";
      pwdInp.focus();
    }
  });

  const card = el(
    "div",
    { className: "lock-card" },
    el(
      "div",
      { className: "lock-brand" },
      el("div", { className: "brand-mark", text: "SC" }),
      el(
        "div",
        {},
        el("h1", { className: "lock-title", text: "StoryCraft Studio" }),
        el("p", { className: "lock-subtitle", text: "Private AI Film Studio — sign in to unlock your workspace." })
      )
    ),
    form,
    el("p", { className: "lock-footnote", text: "Protected by server-side scrypt authentication & HttpOnly sessions." })
  );
  lockEl.appendChild(card);
  window.setTimeout(() => pwdInp.focus(), 40);
}

function renderModeDot() {
  const slot = document.getElementById("mode-dot-slot");
  clear(slot);
  const isMock = Boolean(state.session && state.session.mock_mode);
  const gcp = (state.session && state.session.gcp) || {};
  const user = (state.session && state.session.user) || null;
  const label = isMock
    ? "Dry-Run Mode"
    : gcp.project_id
    ? `GCP: ${gcp.project_id}`
    : "Live Gemini API";

  if (user && user.masked_email) {
    slot.appendChild(
      el(
        "div",
        {
          className: "sidebar-user-pill",
          title:
            user.auth_provider === "iap"
              ? "Signed in via Google Cloud IAP — only you can see your private films."
              : "Active studio account — your films are isolated to your account.",
        },
        el("span", { className: "badge badge-accent", text: user.auth_provider === "iap" ? "Google" : "User" }),
        el("span", { className: "sidebar-user-email", text: user.masked_email })
      )
    );
  }
  slot.appendChild(
    el(
      "div",
      { className: "mode-dot-row" },
      el("span", { className: isMock ? "status-dot mock" : "status-dot live" }),
      el("span", { text: label })
    )
  );
}

async function loadProjects() {
  const data = await apiGet("/api/projects");
  state.projects = data.projects || [];
  renderProjectList();
}

function clearOptimisticJobState() {
  state.generatingAssetIds.clear();
  state.generatingAssetModes.clear();
  state.generatingAssetBatch = false;
  state.generatingStyleTargets.clear();
  state.renderingSceneIds.clear();
  state.renderingSceneBatch = false;
  state.voicingSceneIds.clear();
  state.voicingSceneBatch = false;
  state.generatingSceneMusicIds.clear();
  state.tighteningSceneBatch = false;
  state.assemblingFilm = false;
  state.savingFilm = false;
  state.lastJobSignature = "";
}

function ensureEventsConnected(projectId) {
  if (!projectId) return;
  if (!state.eventSource || state.eventSource.readyState === 2) {
    connectEvents(projectId);
  }
}

const JOB_STATUS_RANK = { queued: 0, running: 1, completed: 2, failed: 2 };

function upsertWorkspaceJob(job) {
  if (!job || !job.id || !state.workspace) return job;
  const list = Array.isArray(state.workspace.jobs) ? [...state.workspace.jobs] : [];
  const idx = list.findIndex((j) => j.id === job.id);
  if (idx >= 0) {
    const prev = list[idx];
    const prevRank = JOB_STATUS_RANK[prev.status] ?? 0;
    const nextRank = JOB_STATUS_RANK[job.status] ?? 0;
    // Never let a stale "queued" HTTP response overwrite a newer SSE "running"/"completed"/"failed" update
    if (nextRank < prevRank) {
      return prev;
    }
    if (nextRank === prevRank && Number(job.progress_pct || 0) < Number(prev.progress_pct || 0)) {
      return prev;
    }
    list[idx] = job;
  } else {
    list.unshift(job);
  }
  state.workspace.jobs = list;
  return job;
}

function getJobQueueSignature(job) {
  if (!job) return "";
  const m = (job.meta && typeof job.meta === "object") ? job.meta : {};
  const q = Array.isArray(m.queued_ids) ? m.queued_ids.join(",") : "";
  const r = Array.isArray(m.running_ids) ? m.running_ids.join(",") : "";
  const f = Array.isArray(m.failed_ids) ? m.failed_ids.join(",") : "";
  const c = Array.isArray(m.completed_ids) ? m.completed_ids.length : 0;
  const detail = job.job_type === "assemble_film" ? `|${job.progress_pct || 0}|${job.message || ""}` : "";
  return `${job.id}|${job.status}|${job.target_id || ""}|${q}|${r}|${f}|${c}${detail}`;
}

function getActiveJobs() {
  const seen = new Map();
  const list = (state.workspace && Array.isArray(state.workspace.jobs)) ? state.workspace.jobs : [];
  for (const j of list) {
    if (j && j.id && (j.status === "queued" || j.status === "running")) {
      seen.set(j.id, j);
    }
  }
  if (
    state.activeJob &&
    state.activeJob.id &&
    (state.activeJob.status === "queued" || state.activeJob.status === "running")
  ) {
    seen.set(state.activeJob.id, state.activeJob);
  }
  return Array.from(seen.values());
}

function findLatestJob(predicate) {
  const list = (state.workspace && Array.isArray(state.workspace.jobs)) ? state.workspace.jobs : [];
  for (const j of list) {
    if (j && predicate(j)) return j;
  }
  if (state.activeJob && predicate(state.activeJob)) return state.activeJob;
  return null;
}

function syncJobStateFromWorkspace() {
  const ws = state.workspace;
  if (!ws) return;
  const runningJobs = (ws.jobs || []).filter((j) => j.status === "queued" || j.status === "running");
  if (runningJobs.length > 0) {
    if (!state.activeJob || (state.activeJob.status !== "queued" && state.activeJob.status !== "running")) {
      state.activeJob = runningJobs[0];
    }
  } else if (state.activeJob && (state.activeJob.status === "queued" || state.activeJob.status === "running")) {
    const matched = (ws.jobs || []).find((j) => j.id === state.activeJob.id);
    if (matched) {
      state.activeJob = matched;
    } else {
      state.activeJob = null;
    }
  }

  if (!runningJobs.some((j) => j.job_type === "asset_batch")) {
    state.generatingAssetBatch = false;
  }
  if (!runningJobs.some((j) => j.job_type === "scene_batch")) {
    state.renderingSceneBatch = false;
  }
  if (!runningJobs.some((j) => j.job_type === "tts_batch")) {
    state.voicingSceneBatch = false;
  }
  if (!runningJobs.some((j) => j.job_type === "tighten_batch")) {
    state.tighteningSceneBatch = false;
  }
  if (!runningJobs.some((j) => j.job_type === "assemble_film")) {
    state.assemblingFilm = false;
  }
  if (!runningJobs.some((j) => j.job_type === "continuity_fix")) {
    state.applyingContinuity = false;
  }
  if (!runningJobs.some((j) => j.job_type === "save_backup")) {
    state.savingFilm = false;
  }
  for (const pillar of ["visual", "temporal", "audio", "music"]) {
    if (!runningJobs.some((j) => j.job_type === `style_${pillar}_generate`)) {
      state.generatingStyleTargets.delete(pillar);
    }
  }

  const activeAssetTargets = new Set();
  const activeSceneTargets = new Set();
  const activeSceneMusicTargets = new Set();
  for (const j of runningJobs) {
    const meta = (j.meta && typeof j.meta === "object") ? j.meta : {};
    if (
      j.job_type === "asset_generate" ||
      j.job_type === "character_persona_generate" ||
      j.job_type === "asset_split_generate"
    ) {
      if (j.target_id) activeAssetTargets.add(j.target_id);
      for (const rid of meta.running_ids || []) activeAssetTargets.add(rid);
    } else if (j.job_type === "scene_video") {
      if (j.target_id) activeSceneTargets.add(j.target_id);
    } else if (j.job_type === "scene_music") {
      if (j.target_id) activeSceneMusicTargets.add(j.target_id);
    }
  }
  for (const aid of Array.from(state.generatingAssetIds)) {
    if (!activeAssetTargets.has(aid)) {
      state.generatingAssetIds.delete(aid);
      state.generatingAssetModes.delete(aid);
    }
  }
  for (const sid of Array.from(state.renderingSceneIds)) {
    const sc = (ws.scenes || []).find((s) => s.id === sid);
    if (!activeSceneTargets.has(sid) && (!sc || sc.status !== "generating")) {
      state.renderingSceneIds.delete(sid);
    }
  }
  for (const sid of Array.from(state.generatingSceneMusicIds)) {
    if (!activeSceneMusicTargets.has(sid)) {
      state.generatingSceneMusicIds.delete(sid);
    }
  }
  renderJobBanner();
  ensureActiveJobWatchdog();
}

function registerStartedJob(job) {
  if (!job) return;
  const effective = upsertWorkspaceJob(job) || job;
  state.activeJob = effective;
  state.lastJobSignature = getJobQueueSignature(effective);
  renderJobBanner();
  renderWorkspace();
  ensureActiveJobWatchdog();
}

function getStyleMediaStatus(pillar, hasMedia, optionalPreview = false) {
  const jobType = `style_${pillar}_generate`;
  const active = getActiveJobs().find((j) => j.job_type === jobType);
  if (active) {
    const isQueued = active.status === "queued";
    return {
      state: isQueued ? "queued" : "running",
      isBusy: true,
      pct: Number(active.progress_pct || 0),
      badgeText: isQueued ? "Queued" : "Generating…",
      badgeClass: isQueued ? "badge badge-queued" : "badge badge-running",
      title: isQueued ? "Queued for generation" : "Generating preview…",
      subtitle: active.message || "In progress — no action needed",
      error: "",
    };
  }
  if (state.generatingStyleTargets.has(pillar)) {
    return {
      state: "running",
      isBusy: true,
      pct: 10,
      badgeText: "Generating…",
      badgeClass: "badge badge-running",
      title: "Generating preview…",
      subtitle: "In progress — no action needed",
      error: "",
    };
  }
  const latest = findLatestJob((j) => j.job_type === jobType);
  if (latest && latest.status === "failed" && !hasMedia) {
    return {
      state: "failed",
      isBusy: false,
      pct: 0,
      badgeText: "! Failed",
      badgeClass: "badge badge-fail",
      title: "Generation failed",
      subtitle: latest.error_public || "Click Generate below to retry.",
      error: latest.error_public || "",
    };
  }
  if (hasMedia) {
    return {
      state: "ready",
      isBusy: false,
      pct: 100,
      badgeText: "Ready",
      badgeClass: "badge badge-pass",
      title: "",
      subtitle: "",
      error: "",
    };
  }
  return {
    state: "action_needed",
    isBusy: false,
    pct: 0,
    badgeText: optionalPreview ? "Prompt Only" : "Action Needed",
    badgeClass: optionalPreview ? "badge badge-muted" : "badge badge-action",
    title: optionalPreview ? "Preview not generated (optional)" : "Not generated yet",
    subtitle: optionalPreview
      ? "Not queued — click Generate below or upload a reference."
      : "Not queued — click Generate below or upload a reference.",
    error: "",
  };
}

function getAssetMediaStatus(asset) {
  const isCharacter = asset.kind === "character";
  const cprof = (asset.character_profile && typeof asset.character_profile === "object") ? asset.character_profile : {};
  const hasPortrait = isCharacter ? Boolean(cprof.portrait_media_id || asset.media_id) : Boolean(asset.media_id);
  const hasFullBody = isCharacter ? Boolean(cprof.full_body_media_id) : false;
  const activeJobs = getActiveJobs();

  const directJob = activeJobs.find(
    (j) =>
      (j.job_type === "asset_generate" ||
        j.job_type === "character_persona_generate" ||
        j.job_type === "asset_split_generate") &&
      (j.target_id === asset.id || (j.meta && Array.isArray(j.meta.running_ids) && j.meta.running_ids.includes(asset.id)))
  );

  const batchJob = activeJobs.find((j) => j.job_type === "asset_batch");
  const batchMeta = (batchJob && batchJob.meta && typeof batchJob.meta === "object") ? batchJob.meta : {};
  const batchRunning = Array.isArray(batchMeta.running_ids) ? batchMeta.running_ids : [];
  const batchQueued = Array.isArray(batchMeta.queued_ids) ? batchMeta.queued_ids : [];
  const batchFailed = Array.isArray(batchMeta.failed_ids) ? batchMeta.failed_ids : [];
  const batchTotal = Number(batchMeta.total || (batchQueued.length + batchRunning.length) || 0);

  let stateName = "ready";
  let mode = "single";
  let queuePos = 0;
  let queueTotal = batchTotal;
  let errorMsg = "";

  if (directJob) {
    stateName = directJob.status === "queued" ? "queued" : "running";
    mode = (directJob.meta && directJob.meta.mode) || (isCharacter ? "both" : "single");
  } else if (batchRunning.includes(asset.id)) {
    stateName = "running";
    mode = (batchMeta.item_modes && batchMeta.item_modes[asset.id]) || (isCharacter ? "both" : "single");
  } else if (batchQueued.includes(asset.id)) {
    stateName = "queued";
    mode = (batchMeta.item_modes && batchMeta.item_modes[asset.id]) || (isCharacter ? "both" : "single");
    queuePos = batchQueued.indexOf(asset.id) + 1;
  } else if (state.generatingAssetIds.has(asset.id)) {
    stateName = "running";
    mode = state.generatingAssetModes.get(asset.id) || (isCharacter ? "both" : "single");
  } else if (state.generatingAssetBatch && (!hasPortrait || (isCharacter && !hasFullBody) || !asset.approved)) {
    stateName = "queued";
    mode = isCharacter ? (hasPortrait ? "full_body" : "both") : "single";
  } else {
    const latestDirect = findLatestJob(
      (j) =>
        (j.job_type === "asset_generate" || j.job_type === "character_persona_generate") &&
        j.target_id === asset.id
    );
    const failedInBatch = batchFailed.includes(asset.id);
    if (
      (failedInBatch && (!hasPortrait || (isCharacter && !hasFullBody))) ||
      (latestDirect && latestDirect.status === "failed" && !hasPortrait)
    ) {
      stateName = "failed";
      errorMsg = (latestDirect && latestDirect.error_public) || "Generation failed — click Generate to retry.";
    } else if (!hasPortrait || (isCharacter && !hasFullBody)) {
      stateName = "action_needed";
    } else {
      stateName = "ready";
    }
  }

  let portraitState = hasPortrait ? "ready" : "action_needed";
  let fullBodyState = hasFullBody ? "ready" : "action_needed";

  if (isCharacter) {
    if (stateName === "running") {
      if (mode === "portrait") {
        portraitState = "running";
      } else if (mode === "full_body") {
        portraitState = hasPortrait ? "ready" : "running";
        fullBodyState = "running";
      } else if (mode === "both") {
        if (!hasPortrait) {
          portraitState = "running";
          fullBodyState = "queued_after_portrait";
        } else {
          portraitState = "ready";
          fullBodyState = "running";
        }
      }
    } else if (stateName === "queued") {
      if (mode === "portrait") {
        portraitState = "queued";
      } else if (mode === "full_body") {
        fullBodyState = "queued";
      } else {
        if (!hasPortrait) portraitState = "queued";
        if (!hasFullBody) fullBodyState = "queued";
      }
    } else if (stateName === "failed") {
      if (!hasPortrait) portraitState = "failed";
      if (!hasFullBody) fullBodyState = "failed";
    }
  }

  return {
    state: stateName,
    mode,
    queuePos,
    queueTotal,
    error: errorMsg,
    isBusy: stateName === "running" || stateName === "queued",
    portraitState,
    fullBodyState,
    hasPortrait,
    hasFullBody,
  };
}

function getSceneMediaStatus(scene) {
  const activeJobs = getActiveJobs();
  const directVideo = activeJobs.find(
    (j) => j.job_type === "scene_video" && j.target_id === scene.id
  );
  const sceneBatch = activeJobs.find((j) => j.job_type === "scene_batch");
  const sbMeta = (sceneBatch && sceneBatch.meta && typeof sceneBatch.meta === "object") ? sceneBatch.meta : {};
  const sbRunning = Array.isArray(sbMeta.running_ids) ? sbMeta.running_ids : [];
  const sbQueued = Array.isArray(sbMeta.queued_ids) ? sbMeta.queued_ids : [];
  const sbFailed = Array.isArray(sbMeta.failed_ids) ? sbMeta.failed_ids : [];
  const sbTotal = Number(sbMeta.total || (sbQueued.length + sbRunning.length) || 0);

  const contFixJob = activeJobs.find((j) => j.job_type === "continuity_fix");
  const cfMeta = (contFixJob && contFixJob.meta && typeof contFixJob.meta === "object") ? contFixJob.meta : {};
  const cfRunning = Array.isArray(cfMeta.running_ids) ? cfMeta.running_ids : [];
  const cfQueued = Array.isArray(cfMeta.queued_ids) ? cfMeta.queued_ids : [];
  const cfFailed = Array.isArray(cfMeta.failed_ids) ? cfMeta.failed_ids : [];
  const cfTotal = Number(cfMeta.total || (cfQueued.length + cfRunning.length) || 0);

  let videoState = "ready";
  let queuePos = 0;
  let queueTotal = sbTotal || cfTotal;
  let message = "";
  let error = "";
  let pct = 0;

  if (directVideo) {
    videoState = directVideo.status === "queued" ? "queued" : "running";
    message = directVideo.message || "";
    pct = Number(directVideo.progress_pct || 0);
  } else if (sbRunning.includes(scene.id)) {
    videoState = "running";
    message = (sceneBatch && sceneBatch.message) || `Rendering Scene ${scene.scene_index}...`;
    pct = Number((sceneBatch && sceneBatch.progress_pct) || 25);
  } else if (cfRunning.includes(scene.id)) {
    videoState = "running";
    message = (contFixJob && contFixJob.message) || `Re-rendering Scene ${scene.scene_index} with continuity fix...`;
    pct = Number((contFixJob && contFixJob.progress_pct) || 30);
  } else if (sbQueued.includes(scene.id)) {
    videoState = "queued";
    queuePos = sbQueued.indexOf(scene.id) + 1;
    message = `Queued in Render All (#${queuePos} of ${sbTotal || sbQueued.length})`;
  } else if (cfQueued.includes(scene.id)) {
    videoState = "queued";
    queuePos = cfQueued.indexOf(scene.id) + 1;
    queueTotal = cfTotal || cfQueued.length;
    message = `Queued in Continuity Fix (#${queuePos} of ${queueTotal})`;
  } else if (scene.status === "generating" || state.renderingSceneIds.has(scene.id)) {
    videoState = "running";
    message = `Rendering Scene ${scene.scene_index} with Gemini Omni...`;
  } else if (state.renderingSceneBatch && scene.status !== "approved") {
    videoState = "queued";
    message = "Queued in Render All batch";
  } else if (scene.status === "failed" || sbFailed.includes(scene.id) || cfFailed.includes(scene.id)) {
    videoState = "failed";
    const lastFailed = findLatestJob(
      (j) => j.job_type === "scene_video" && j.target_id === scene.id && j.status === "failed"
    );
    error = (lastFailed && lastFailed.error_public) || "Scene render failed — click Retry Render.";
  } else if (!scene.video_media_id) {
    const latestVideo = findLatestJob((j) => j.job_type === "scene_video" && j.target_id === scene.id);
    if (latestVideo && latestVideo.status === "failed") {
      videoState = "failed";
      error = latestVideo.error_public || "Scene render failed — click Retry Render.";
    } else {
      videoState = "action_needed";
    }
  } else {
    videoState = "ready";
  }

  const hasNarration = Boolean((scene.narration_text || "").trim());
  const ttsBatch = activeJobs.find((j) => j.job_type === "tts_batch");
  const tbMeta = (ttsBatch && ttsBatch.meta && typeof ttsBatch.meta === "object") ? ttsBatch.meta : {};
  const tbRunning = Array.isArray(tbMeta.running_ids) ? tbMeta.running_ids : [];
  const tbQueued = Array.isArray(tbMeta.queued_ids) ? tbMeta.queued_ids : [];

  let ttsState = "none";
  if (hasNarration) {
    if (tbRunning.includes(scene.id) || state.voicingSceneIds.has(scene.id)) {
      ttsState = "running";
    } else if (tbQueued.includes(scene.id) || (state.voicingSceneBatch && !scene.tts_media_id)) {
      ttsState = "queued";
    } else if (scene.tts_media_id) {
      ttsState = "ready";
    } else {
      ttsState = "action_needed";
    }
  }

  const directMusic = activeJobs.find(
    (j) => j.job_type === "scene_music" && j.target_id === scene.id
  );
  let musicState = "none";
  if (directMusic) {
    musicState = directMusic.status === "queued" ? "queued" : "running";
  } else if (state.generatingSceneMusicIds.has(scene.id)) {
    musicState = "running";
  } else if (scene.music_media_id) {
    musicState = "ready";
  }

  return {
    videoState,
    ttsState,
    musicState,
    queuePos,
    queueTotal,
    pct,
    message,
    error,
    isVideoBusy: videoState === "running" || videoState === "queued",
    isTtsBusy: ttsState === "running" || ttsState === "queued",
    isMusicBusy: musicState === "running" || musicState === "queued",
  };
}

function getAssembleMediaStatus(project, renderedCount) {
  const active = getActiveJobs().find((j) => j.job_type === "assemble_film");
  if (active) {
    const isQueued = active.status === "queued";
    return {
      state: isQueued ? "queued" : "running",
      isBusy: true,
      pct: Number(active.progress_pct || 0),
      message: active.message || "Assembling final MP4 film...",
      error: "",
    };
  }
  if (state.assemblingFilm) {
    return {
      state: "running",
      isBusy: true,
      pct: 15,
      message: "Assembling final MP4 film...",
      error: "",
    };
  }
  const latest = findLatestJob((j) => j.job_type === "assemble_film");
  if (latest && latest.status === "failed" && !project.final_video_media_id) {
    return {
      state: "failed",
      isBusy: false,
      pct: 0,
      message: "",
      error: latest.error_public || "Final assembly failed — click Assemble Final Film to retry.",
    };
  }
  if (project.final_video_media_id) {
    return { state: "ready", isBusy: false, pct: 100, message: "", error: "" };
  }
  if (renderedCount === 0) {
    return { state: "blocked", isBusy: false, pct: 0, message: "", error: "" };
  }
  return { state: "action_needed", isBusy: false, pct: 0, message: "", error: "" };
}

function buildMediaStatusBlock({
  state: st,
  pillText,
  title,
  subtitle,
  actionLabel,
  onAction,
  secondaryActionLabel = "",
  onSecondaryAction = null,
  compact = false,
}) {
  const clsParts = ["media-status-block", `status-state-${st}`];
  if (compact) clsParts.push("compact");

  let indicator = null;
  let badgeCls = "badge badge-muted";
  if (st === "running") {
    indicator = el("span", { className: "status-spinner", "aria-hidden": "true" });
    badgeCls = "badge badge-running";
  } else if (st === "queued") {
    indicator = el("span", { className: "status-dot-queued", "aria-hidden": "true" });
    badgeCls = "badge badge-queued";
  } else if (st === "failed") {
    badgeCls = "badge badge-fail";
  } else if (st === "action_needed" || st === "blocked") {
    badgeCls = "badge badge-action";
  }

  const actionsRow =
    (actionLabel && onAction) || (secondaryActionLabel && onSecondaryAction)
      ? el(
          "div",
          { className: "btn-row media-status-btn" },
          actionLabel && onAction
            ? el("button", {
                type: "button",
                className: st === "failed" ? "btn btn-primary btn-sm" : "btn btn-primary btn-sm",
                text: actionLabel,
                onClick: (e) => {
                  e.stopPropagation();
                  onAction(e);
                },
              })
            : null,
          secondaryActionLabel && onSecondaryAction
            ? el("button", {
                type: "button",
                className: "btn btn-secondary btn-sm",
                text: secondaryActionLabel,
                onClick: (e) => {
                  e.stopPropagation();
                  onSecondaryAction(e);
                },
              })
            : null
        )
      : null;

  return el(
    "div",
    { className: clsParts.join(" ") },
    el("span", { className: badgeCls }, indicator, el("span", { text: pillText })),
    title ? el("div", { className: "media-status-title", text: title }) : null,
    subtitle ? el("div", { className: "media-status-sub", text: subtitle }) : null,
    actionsRow
  );
}

function buildMediaBusyOverlay({ state: st, label, sublabel = "" }) {
  const isQueued = st === "queued";
  const indicator = isQueued
    ? el("span", { className: "status-dot-queued", "aria-hidden": "true" })
    : el("span", { className: "status-spinner", "aria-hidden": "true" });
  return el(
    "div",
    { className: isQueued ? "media-busy-overlay is-queued" : "media-busy-overlay is-running" },
    el(
      "span",
      { className: isQueued ? "badge badge-queued" : "badge badge-running" },
      indicator,
      el("span", { text: label })
    ),
    sublabel ? el("span", { className: "media-busy-sub", text: sublabel }) : null
  );
}

async function selectProject(projectId, preserveStage = false) {
  state.creatingNew = false;
  state.editingDirection = false;
  state.activeAssetCategory = "all";
  clearOptimisticJobState();
  state.activeProjectId = projectId;
  const ws = await apiGet(`/api/projects/${projectId}`);
  state.workspace = ws;
  if (!preserveStage) {
    state.activeStage = inferStageFromStatus(ws.project.status, ws.assets, ws.scenes);
  }
  syncActiveSceneSelection();
  connectEvents(projectId);
  syncJobStateFromWorkspace();
  renderAll();
}

async function refreshWorkspace() {
  if (!state.activeProjectId) return;
  const ws = await apiGet(`/api/projects/${state.activeProjectId}`);
  state.workspace = ws;
  syncJobStateFromWorkspace();
  syncActiveSceneSelection();
  await loadProjects();
  renderAll();
}

function syncActiveSceneSelection() {
  const scenes = (state.workspace && state.workspace.scenes) || [];
  if (!scenes.length) {
    state.activeSceneId = null;
    return;
  }
  if (!state.activeSceneId || !scenes.some((s) => s.id === state.activeSceneId)) {
    state.activeSceneId = scenes[0].id;
  }
}

function inferStageFromStatus(status, assets, scenes) {
  if (status === "assembled") return "stage5";
  if (status === "scenes") return "stage4";
  if (status === "assets") return "stage3";
  if (status === "style_key") return "stage2";
  const hasStyle = (assets || []).some((a) => a.kind === "style_key" && a.approved);
  if (hasStyle) return "stage3";
  if (status === "blueprint" && (scenes || []).length > 0) return "stage1";
  return "stage1";
}

function hasPendingStudioWork() {
  return (
    getActiveJobs().length > 0 ||
    state.assemblingFilm ||
    state.renderingSceneBatch ||
    state.generatingAssetBatch ||
    state.voicingSceneBatch ||
    state.tighteningSceneBatch ||
    state.applyingContinuity ||
    state.savingFilm ||
    state.renderingSceneIds.size > 0 ||
    state.generatingAssetIds.size > 0 ||
    state.generatingStyleTargets.size > 0 ||
    state.generatingSceneMusicIds.size > 0
  );
}

function stopActiveJobWatchdog() {
  if (state.activeJobWatchdogTimer) {
    window.clearInterval(state.activeJobWatchdogTimer);
    state.activeJobWatchdogTimer = null;
  }
}

function ensureActiveJobWatchdog() {
  if (!state.activeProjectId || !hasPendingStudioWork()) {
    stopActiveJobWatchdog();
    return;
  }
  if (state.activeJobWatchdogTimer) return;
  state.activeJobWatchdogTimer = window.setInterval(() => {
    if (!state.activeProjectId || !hasPendingStudioWork()) {
      stopActiveJobWatchdog();
      return;
    }
    const sseOpen = state.eventSource && state.eventSource.readyState === 1;
    const silentMs = Date.now() - Number(state.lastSseActivityAt || 0);
    if (sseOpen && silentMs < 9000) return;
    const userTyping =
      document.activeElement &&
      (document.activeElement.tagName === "TEXTAREA" || document.activeElement.tagName === "INPUT");
    if (state.scrubbingVideo || userTyping) return;
    refreshWorkspace().catch(() => {});
  }, 6000);
}

function disconnectEvents() {
  stopActiveJobWatchdog();
  if (state.sseReconnectTimer) {
    window.clearTimeout(state.sseReconnectTimer);
    state.sseReconnectTimer = null;
  }
  state.sseReconnectAttempt = 0;
  if (state.eventSource) {
    state.eventSource.close();
    state.eventSource = null;
  }
  state.activeJob = null;
  renderJobBanner();
}

function scheduleEventsReconnect(projectId) {
  if (state.sseReconnectTimer || state.activeProjectId !== projectId) return;
  const attempt = state.sseReconnectAttempt;
  state.sseReconnectAttempt = Math.min(attempt + 1, 12);
  const delayMs = Math.min(10000, Math.round(1800 * Math.pow(1.6, Math.min(attempt, 4))));
  state.sseReconnectTimer = window.setTimeout(async () => {
    state.sseReconnectTimer = null;
    if (state.activeProjectId !== projectId) return;
    try {
      const fresh = await apiGet("/api/auth/session");
      state.session = fresh;
      setCsrfToken(fresh.csrf_token);
      if (!fresh.authenticated) {
        showLockScreen("Your studio session expired. Enter your password to continue.");
        return;
      }
      renderModeDot();
      if (state.activeProjectId === projectId) {
        state.sseReconnectAttempt = 0;
        connectEvents(projectId);
        // Sync latest job/project state after any transient disconnect or server restart
        refreshWorkspace().catch(() => {});
      }
    } catch {
      // Server may still be restarting (e.g. Cloud Run cold start); keep retrying with backoff
      if (state.activeProjectId === projectId && state.sseReconnectAttempt < 12) {
        scheduleEventsReconnect(projectId);
      }
    }
  }, delayMs);
}

function connectEvents(projectId) {
  disconnectEvents();
  const es = new EventSource(`/api/projects/${projectId}/events`);
  es.onopen = () => {
    state.sseReconnectAttempt = 0;
    state.lastSseActivityAt = Date.now();
  };
  es.onmessage = (evt) => {
    state.sseReconnectAttempt = 0;
    state.lastSseActivityAt = Date.now();
    try {
      const msg = JSON.parse(evt.data);
      if (msg.type === "job_update" && msg.payload) {
        const job = upsertWorkspaceJob(msg.payload) || msg.payload;
        state.activeJob = job;
        renderJobBanner();
        ensureActiveJobWatchdog();

        const isTerminal = job.status === "completed" || job.status === "failed";
        if (isTerminal) {
          if (job.job_type === "asset_batch") {
            state.generatingAssetBatch = false;
          } else if (job.job_type === "scene_batch") {
            state.renderingSceneBatch = false;
          } else if (job.job_type === "tts_batch") {
            state.voicingSceneBatch = false;
          } else if (job.job_type === "tighten_batch") {
            state.tighteningSceneBatch = false;
          } else if (job.job_type === "assemble_film") {
            state.assemblingFilm = false;
          } else if (job.job_type === "continuity_fix") {
            state.applyingContinuity = false;
          } else if (job.job_type === "save_backup") {
            state.savingFilm = false;
            if (job.status === "completed" && job.meta && job.meta.save_status && state.workspace) {
              state.workspace.save_status = job.meta.save_status;
            }
            renderTopbar();
          } else if (job.job_type && job.job_type.startsWith("style_") && job.job_type.endsWith("_generate")) {
            state.generatingStyleTargets.delete(job.job_type.slice(6, -9));
          } else if (job.job_type === "scene_video" && job.target_id) {
            state.renderingSceneIds.delete(job.target_id);
          } else if (job.job_type === "scene_music" && job.target_id) {
            state.generatingSceneMusicIds.delete(job.target_id);
          } else if (job.target_id) {
            state.generatingAssetIds.delete(job.target_id);
            state.generatingAssetModes.delete(job.target_id);
          }
        }

        const sig = getJobQueueSignature(job);
        const userTyping =
          document.activeElement &&
          (document.activeElement.tagName === "TEXTAREA" || document.activeElement.tagName === "INPUT");
        if (sig !== state.lastJobSignature) {
          state.lastJobSignature = sig;
          if (state.scrubbingVideo) {
            state.pendingWorkspaceRefresh = true;
          } else if (!userTyping) {
            renderWorkspace();
          }
        }

        if (job.status === "completed") {
          showToast(job.message || "Done");
          window.setTimeout(() => {
            if (state.activeJob && state.activeJob.id === job.id) {
              const nextActive = getActiveJobs()[0] || null;
              state.activeJob = nextActive;
              renderJobBanner();
            }
          }, 2800);
        } else if (job.status === "failed") {
          showToast(job.error_public || "Task failed.", true);
        }
      } else if (msg.type === "autosave_status" && msg.payload) {
        const payload = msg.payload;
        const pid = payload.project_id;
        if (pid) {
          if (payload.status === "saving") {
            state.autosavingProjectIds.add(pid);
          } else {
            state.autosavingProjectIds.delete(pid);
          }
          if (
            payload.status === "saved" &&
            state.workspace &&
            state.workspace.project &&
            state.workspace.project.id === pid
          ) {
            if (payload.save_status) {
              state.workspace.save_status = payload.save_status;
            }
            if (payload.backup && payload.backup.id) {
              const existing = Array.isArray(state.workspace.backups) ? state.workspace.backups : [];
              state.workspace.backups = [
                payload.backup,
                ...existing.filter((b) => b && b.id !== payload.backup.id),
              ];
            }
          }
          renderTopbar();
        }
      } else if (msg.type === "project_refresh") {
        refreshWorkspace().catch(() => {});
      }
    } catch {
      // ignore keepalive
    }
  };
  es.onerror = () => {
    if (state.eventSource !== es) return;
    es.close();
    state.eventSource = null;
    scheduleEventsReconnect(projectId);
  };
  state.eventSource = es;
  ensureActiveJobWatchdog();
}

function renderJobBanner() {
  const banner = document.getElementById("job-banner");
  clear(banner);
  if (!state.activeJob) {
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  const j = state.activeJob;
  const pct = Math.max(5, Math.min(100, Number(j.progress_pct || 0)));
  const activeCount = getActiveJobs().length;
  const multiSuffix = activeCount > 1 ? ` • ${activeCount} tasks active` : "";
  banner.appendChild(
    el("div", {
      text:
        j.status === "failed"
          ? `Failed: ${j.error_public || j.message}`
          : `${j.message} (${pct}%)${multiSuffix}`,
    })
  );
  banner.appendChild(
    el("progress", { className: "job-progress-meter", max: "100", value: String(pct) })
  );
}

function renderAll() {
  renderProjectList();
  renderTopbar();
  renderWorkspace();
}

async function duplicateProjectToMyFilms(project, btnEl = null) {
  if (!project || !project.id) return;
  const prevText = btnEl ? btnEl.textContent : "";
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.textContent = "Copying to Your Films…";
  }
  try {
    const res = await apiPost(`/api/projects/${project.id}/duplicate`, {});
    await loadProjects();
    if (res && res.project && res.project.id) {
      await selectProject(res.project.id);
      showToast(`Created your own editable copy: "${res.project.title}"`);
    } else {
      showToast("Duplicated film to Your Films.");
    }
  } catch (err) {
    showToast(err.message || "Could not duplicate film.", true);
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.textContent = prevText;
    }
  }
}

function renderProjectList() {
  const list = document.getElementById("project-list");
  clear(list);

  const personalFilms = state.projects.filter((p) => p.is_owner && !p.is_example);
  const exampleFilms = state.projects.filter((p) => p.is_example);

  const renderItem = (p, isExampleRow) => {
    const active = p.id === state.activeProjectId && !state.creatingNew;
    const canDelete = Boolean(p.can_edit);
    return el(
      "div",
      {
        className: active ? "project-item active" : "project-item",
        onClick: () => selectProject(p.id),
      },
      el(
        "div",
        { className: "flex-truncate" },
        el(
          "div",
          { className: "project-item-title-row" },
          el("span", { className: "project-item-title", text: p.title }),
          isExampleRow ? el("span", { className: "example-mini-pill", text: "Example" }) : null
        ),
        el("div", { className: "project-item-meta", text: `${p.aspect_ratio} • ${p.target_duration_sec}s` })
      ),
      canDelete
        ? el("button", {
            type: "button",
            className: "project-delete-btn",
            text: "×",
            title: "Delete film",
            onClick: async (e) => {
              e.stopPropagation();
              const ok = await confirmDialog("Delete Film", `Delete "${p.title}" and all its media?`, "Delete");
              if (!ok) return;
              await apiPost(`/api/projects/${p.id}/delete`, {});
              showToast("Film deleted");
              if (state.activeProjectId === p.id) {
                state.activeProjectId = null;
                state.workspace = null;
                state.creatingNew = true;
              }
              await loadProjects();
              const nextPersonal = state.projects.filter((x) => x.is_owner && !x.is_example);
              if (!state.activeProjectId && nextPersonal.length) {
                await selectProject(nextPersonal[0].id);
              } else {
                renderAll();
              }
            },
          })
        : null
    );
  };

  if (!personalFilms.length) {
    list.appendChild(
      el("div", {
        className: "project-list-empty",
        text: "No films yet — click + New Film or explore an example below.",
      })
    );
  } else {
    for (const p of personalFilms) {
      list.appendChild(renderItem(p, false));
    }
  }

  if (exampleFilms.length) {
    list.appendChild(
      el("div", { className: "sidebar-section-label sidebar-examples-heading", text: "Example Films" })
    );
    for (const p of exampleFilms) {
      list.appendChild(renderItem(p, true));
    }
  }
}

function buildImageSpeedToggle() {
  const isFast = state.imageQuality !== "pro";
  return el(
    "div",
    {
      className: "speed-toggle-pill",
      role: "group",
      "aria-label": "Image speed mode",
      title: "Switch between Fast Flash Image (~7s, Flow speed) and Nano Banana Pro (~15s, max fidelity)",
    },
    el("button", {
      type: "button",
      className: isFast ? "speed-toggle-btn active" : "speed-toggle-btn",
      text: "⚡ Fast",
      onClick: () => {
        if (state.imageQuality !== "fast") {
          state.imageQuality = "fast";
          renderWorkspace();
        }
      },
    }),
    el("button", {
      type: "button",
      className: !isFast ? "speed-toggle-btn active" : "speed-toggle-btn",
      text: "✨ Pro",
      onClick: () => {
        if (state.imageQuality !== "pro") {
          state.imageQuality = "pro";
          renderWorkspace();
        }
      },
    })
  );
}

function renderTopbar() {
  const topbar = document.getElementById("studio-topbar");
  const titleBar = document.getElementById("project-title-bar");
  const stepper = document.getElementById("stage-stepper");
  clear(titleBar);
  clear(stepper);

  if (state.creatingNew || !state.workspace) {
    topbar.classList.add("hidden");
    return;
  }
  topbar.classList.remove("hidden");

  const { project, assets, scenes } = state.workspace;
  const canEdit = project.can_edit !== false;
  titleBar.appendChild(el("h2", { className: "project-heading", text: project.title }));
  if (project.is_example) {
    titleBar.appendChild(
      el("span", {
        className: "badge badge-accent",
        text: canEdit ? "Shared Example" : "Example Showcase (Read-Only)",
      })
    );
  }
  if (canEdit) {
    const isSaving = isSaveFilmRunning();
    const isAutosaving = !isSaving && state.autosavingProjectIds.has(project.id);
    const isSaved = !isSaving && !isAutosaving && isFilmSavedCurrent();
    const saveStatus = state.workspace.save_status || {};
    const autosaveCfg = (state.session && state.session.autosave) || {};
    const autosaveOn = saveStatus.autosave_enabled !== false && autosaveCfg.enabled !== false;
    const intervalSec = Number(saveStatus.autosave_interval_sec || autosaveCfg.interval_sec || 120);
    const intervalTxt = formatAutosaveIntervalLabel(intervalSec);
    const saveWhere = getSavedVaultLabel();
    const savedByAuto = Boolean(saveStatus.last_saved_by_autosave);
    const savedAtTxt = saveStatus.last_saved_at ? ` at ${formatBackupTimestamp(saveStatus.last_saved_at)}` : "";
    const saveTopBtn = el("button", {
      type: "button",
      className: isSaved ? "btn btn-saved btn-sm" : "btn btn-secondary btn-sm",
      text: isSaving
        ? "Saving…"
        : isAutosaving
        ? "Autosaving…"
        : isSaved
        ? (savedByAuto ? "✓ Autosaved" : "✓ Saved")
        : "Save Film",
      disabled: isSaving || isAutosaving || isSaved,
      title: isAutosaving
        ? `Autosaving film checkpoint to ${saveWhere}…`
        : isSaved
        ? `${savedByAuto ? "Autosaved" : "Saved"}${savedAtTxt} in ${saveWhere}.${autosaveOn ? ` Generations autosave automatically ${intervalTxt}.` : ""}`
        : `Save a permanent recoverable snapshot now.${autosaveOn ? ` New generations also autosave automatically ${intervalTxt}.` : ""}`,
      onClick: () => triggerSaveFilmBackup(project.id),
    });
    titleBar.appendChild(saveTopBtn);
  } else {
    titleBar.appendChild(
      el("button", {
        type: "button",
        className: "btn btn-primary btn-sm",
        text: "Duplicate to My Films",
        title: "Create your own private editable copy of this Example Film under Your Films",
        onClick: (e) => duplicateProjectToMyFilms(project, e.currentTarget),
      })
    );
  }

  const styleAsset = assets.find((a) => a.kind === "style_key");
  const styleCfg = state.workspace.style_config || project.style_config || {};
  const castAssets = assets.filter((a) => a.kind !== "style_key");
  const doneMap = {
    stage1: scenes.length > 0,
    stage2: Boolean(styleCfg.locked || (styleAsset && styleAsset.approved)),
    stage3: castAssets.length > 0 && castAssets.every((a) => a.approved),
    stage4: scenes.length > 0 && scenes.every((s) => Boolean(s.video_media_id)),
    stage5: Boolean(project.final_video_media_id),
  };

  for (const st of STAGES) {
    const isActive = state.activeStage === st.id;
    const isDone = doneMap[st.id];
    const cls = isActive ? "stage-tab active" : isDone ? "stage-tab done" : "stage-tab";
    stepper.appendChild(
      el("button", {
        type: "button",
        className: cls,
        text: `${isDone && !isActive ? "✓ " : `${st.num}. `}${st.label}`,
        onClick: () => {
          state.activeStage = st.id;
          state.editingDirection = false;
          renderAll();
        },
      })
    );
  }
}

function activeModels() {
  const m = (state.session && state.session.models) || {};
  return {
    planner: m.planner || "gemini-4-hydrogen",
    vision_qa: m.vision_qa || "gemini-4-hydrogen",
    image: m.image || "gemini-3-pro-image",
    video: m.video || "gemini-omni-1.2-flash",
    tts: m.tts || "gemini-3.8-flash-tts",
    music: m.music || "lyria-3-pro-preview",
  };
}

function infoIcon(specOrFactory, extraClass = "") {
  return createInfoTrigger(specOrFactory, () => state.session, extraClass);
}

function getVoiceCatalog() {
  const cat = state.session && state.session.voice_catalog;
  if (Array.isArray(cat) && cat.length) return cat;
  const names = (state.session && state.session.narrator_voices) || ["Achird", "Charon", "Kore", "Orus", "Puck"];
  return names.map((name) => ({ name, gender: "", trait: "", pitch: "", best_for: "", tone: "indigo" }));
}

function formatVoiceOptionLabel(voiceName, suggestedVoice = "") {
  const meta = getVoiceCatalog().find((v) => v.name === voiceName);
  const tag = meta && meta.gender && meta.trait ? ` (${meta.gender}, ${meta.trait})` : "";
  const star = suggestedVoice && voiceName === suggestedVoice ? " ★ Suggested" : "";
  return `${voiceName}${star}${tag}`;
}

function buildStageModelsRow(entries) {
  return el(
    "div",
    { className: "stage-models-row" },
    ...entries.map(([role, modelName]) =>
      el(
        "span",
        { className: "model-pill" },
        el("span", { className: "model-pill-role", text: role }),
        el("span", { text: modelName })
      )
    )
  );
}

function attachMediaSessionRecovery(mediaEl) {
  if (!mediaEl || mediaEl.dataset.recoveryAttached === "1") return mediaEl;
  mediaEl.dataset.recoveryAttached = "1";
  let recoveredOnce = false;
  mediaEl.addEventListener("error", async () => {
    if (recoveredOnce) return;
    recoveredOnce = true;
    const savedTime = Number(mediaEl.currentTime || 0);
    const wasPlaying = !mediaEl.paused && !mediaEl.ended;
    const rawSrc = mediaEl.getAttribute("src") || "";
    if (!rawSrc || !rawSrc.includes("/api/media/")) return;
    try {
      const fresh = await apiGet("/api/auth/session");
      if (fresh && fresh.authenticated) {
        state.session = fresh;
        setCsrfToken(fresh.csrf_token);
        const restorePos = () => {
          if (savedTime > 0 && Number.isFinite(mediaEl.duration) && mediaEl.duration > 0) {
            try {
              mediaEl.currentTime = Math.min(savedTime, mediaEl.duration);
            } catch (_) {}
          }
          if (wasPlaying) {
            const p = mediaEl.play();
            if (p && typeof p.catch === "function") p.catch(() => {});
          }
        };
        mediaEl.addEventListener("loadedmetadata", restorePos, { once: true });
        mediaEl.load();
      }
    } catch {
      // ignore
    }
  });
  return mediaEl;
}

function renderWorkspace() {
  const root = document.getElementById("workspace-view");
  const prevMediaStates = new Map();
  if (root) {
    for (const v of root.querySelectorAll("video[src]")) {
      const src = v.getAttribute("src") || "";
      if (src && (v.currentTime > 0.05 || !v.paused)) {
        prevMediaStates.set(src, {
          currentTime: Number(v.currentTime || 0),
          wasPlaying: !v.paused && !v.ended,
          muted: Boolean(v.muted),
        });
      }
    }
  }
  clear(root);

  if (state.creatingNew || !state.workspace) {
    root.appendChild(buildNewFilmHeroView());
    return;
  }

  const project = state.workspace.project || {};
  if (project.can_edit === false) {
    root.appendChild(
      el(
        "div",
        { className: "example-readonly-banner" },
        el(
          "div",
          { className: "example-readonly-copy" },
          el("span", { className: "badge badge-accent", text: "Shared Example Film" }),
          el("span", {
            text: "Read-only showcase — watch the Final Film or inspect every stage, cast card, and shot prompt. Duplicate it to create your own editable copy.",
          })
        ),
        el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          text: "Duplicate to My Films",
          onClick: (e) => duplicateProjectToMyFilms(project, e.currentTarget),
        })
      )
    );
  }

  if (state.activeStage === "stage1") {
    root.appendChild(buildStage1StoryView());
  } else if (state.activeStage === "stage2") {
    root.appendChild(buildStage2StylesView());
  } else if (state.activeStage === "stage3") {
    root.appendChild(buildStage3CastView());
  } else if (state.activeStage === "stage4") {
    root.appendChild(buildStage4ScenesDirectorView());
  } else {
    root.appendChild(buildStage5FinalFilmView());
  }

  // Attach automatic session-recovery to every audio/video player and preserve active video playhead across re-renders
  for (const mediaEl of root.querySelectorAll("video[src], audio[src]")) {
    attachMediaSessionRecovery(mediaEl);
    if (mediaEl.tagName === "VIDEO") {
      const saved = prevMediaStates.get(mediaEl.getAttribute("src") || "");
      if (saved && saved.currentTime > 0.05) {
        const applySaved = () => {
          if (Number.isFinite(mediaEl.duration) && mediaEl.duration > 0) {
            try {
              mediaEl.currentTime = Math.min(saved.currentTime, mediaEl.duration);
            } catch (_) {}
          }
          if (saved.wasPlaying) {
            mediaEl.muted = saved.muted;
            const p = mediaEl.play();
            if (p && typeof p.catch === "function") p.catch(() => {});
          }
        };
        if (mediaEl.readyState >= 1) {
          applySaved();
        } else {
          mediaEl.addEventListener("loadedmetadata", applySaved, { once: true });
        }
      }
    }
  }
}

// ==================== NEW FILM: CLEAN HERO PITCH BOX ====================

function buildNewFilmHeroView() {
  const premiseInp = el("textarea", {
    className: "pitch-textarea",
    placeholder: "Describe your story in a sentence, paste a full script here, or click Upload Script...",
  });

  // Attached script state (populated via Upload Script or Paste Script)
  let attachedScript = null; // { filename, format, text, word_count, estimated_scenes, truncated }

  const scriptFileInput = el("input", {
    type: "file",
    className: "hidden",
    accept: ".txt,.md,.fountain,.docx,.fdx",
  });

  const scriptTextArea = el("textarea", {
    className: "script-editor-area",
    placeholder: "Paste or review your full script here (.txt, .md, .fountain, .docx, .fdx supported via Upload Script)...",
  });
  const userModified = {
    template: false,
    duration: false,
    audience: false,
    aspect: false,
    title: false,
    premise: false,
    voice: false,
  };
  let analyzeScriptTimer = null;
  let analyzeScriptSeq = 0;

  const durSel = el(
    "select",
    { className: "pill-select" },
    el("option", { value: "45", text: "45 sec" }),
    el("option", { value: "60", text: "60 sec", selected: "true" }),
    el("option", { value: "90", text: "90 sec" }),
    el("option", { value: "120", text: "2 min" }),
    el("option", { value: "150", text: "2.5 min" }),
    el("option", { value: "180", text: "3 min" }),
    el("option", { value: "240", text: "4 min" }),
    el("option", { value: "300", text: "5 min" })
  );

  const aspectSel = el(
    "select",
    { className: "pill-select" },
    el("option", { value: "16:9", text: "16:9 Wide" }),
    el("option", { value: "9:16", text: "9:16 Vertical" })
  );

  const templates = (state.session && state.session.pacing_templates) || [];
  const tplGroupOrder = [];
  const tplByGroup = new Map();
  for (const t of templates) {
    const g = t.group || "Playbooks";
    if (!tplByGroup.has(g)) {
      tplByGroup.set(g, []);
      tplGroupOrder.push(g);
    }
    tplByGroup.get(g).push(t);
  }
  const tplSel = el(
    "select",
    { className: "pill-select" },
    ...(tplGroupOrder.length > 1
      ? tplGroupOrder.map((gName) =>
          el(
            "optgroup",
            { label: gName },
            ...tplByGroup.get(gName).map((t) => el("option", { value: t.id, text: t.name }))
          )
        )
      : templates.map((t) => el("option", { value: t.id, text: t.name })))
  );

  // Progressive disclosure for optional settings
  const titleInp = el("input", { type: "text", placeholder: "Auto-generated from premise if left blank" });
  const audInp = el("input", { type: "text", value: "All ages" });
  const resSel = el(
    "select",
    {},
    el("option", { value: "720p", text: "720p (Fast preview)" }),
    el("option", { value: "1080p", text: "1080p (Full HD)" }),
    el("option", { value: "4k", text: "4K (Ultra HD)" })
  );
  const voices = (state.session && state.session.narrator_voices) || getVoiceCatalog().map((v) => v.name);
  const voiceSel = el(
    "select",
    {},
    el("option", { value: "", text: "Auto (Match Story)", selected: "true" }),
    ...voices.map((v) => el("option", { value: v, text: formatVoiceOptionLabel(v) }))
  );

  tplSel.addEventListener("change", () => { userModified.template = true; });
  durSel.addEventListener("change", () => { userModified.duration = true; });
  audInp.addEventListener("input", () => { userModified.audience = true; });
  aspectSel.addEventListener("change", () => { userModified.aspect = true; });
  titleInp.addEventListener("input", () => { userModified.title = Boolean(titleInp.value.trim()); });
  voiceSel.addEventListener("change", () => { userModified.voice = Boolean(voiceSel.value); });

  function looksLikeFullScriptText(raw) {
    const t = (raw || "").trim();
    if (t.length < 220) return false;
    const headingHits = t.match(
      /^\s*(?:[#>*_\-\[\(\s]*(?:SCENE|SHOT|BEAT|SEGMENT|CLIP)\s+\d+|(?:INT\.?|EXT\.?)\s+|\[\s*\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\s*\])/gim
    );
    if (headingHits && headingHits.length >= 2) return true;
    const lines = t.split(/\r?\n/).filter((ln) => ln.trim().length > 0);
    return t.length >= 450 && lines.length >= 5;
  }

  let premiseAutoPromoted = false;
  premiseInp.addEventListener("input", () => {
    const val = premiseInp.value.trim();
    if (!scriptTextArea.value.trim() && looksLikeFullScriptText(val)) {
      premiseAutoPromoted = true;
      userModified.premise = false;
      scriptTextArea.value = val;
      const words = (val.match(/\b[\w']+\b/g) || []).length;
      attachedScript = {
        filename: "Pasted Script",
        format: "txt",
        text: val,
        word_count: words,
        estimated_scenes: Math.max(3, Math.min(30, Math.round(words / 45) || 4)),
        truncated: false,
      };
      refreshScriptAttachUI();
      showToast("Full script detected — auto-detecting genre, scene count, voice & cast…");
      if (analyzeScriptTimer) window.clearTimeout(analyzeScriptTimer);
      analyzeScriptTimer = window.setTimeout(() => runPastedScriptAnalysis(val), 180);
      return;
    }
    premiseAutoPromoted = false;
    userModified.premise = Boolean(val);
  });

  function selectDurationValue(targetSec, sceneCount) {
    const cleanSec = Math.max(30, Math.min(600, Math.round(Number(targetSec) || 60)));
    const existingOpt = Array.from(durSel.options).find((o) => o.dataset.scriptAuto === "1");
    if (existingOpt) existingOpt.remove();
    const label = sceneCount && sceneCount >= 2 ? `${cleanSec}s (${sceneCount} scenes)` : `${cleanSec} sec`;
    const opt = el("option", { value: String(cleanSec), text: label });
    opt.dataset.scriptAuto = "1";
    durSel.appendChild(opt);
    durSel.value = String(cleanSec);
  }

  function applyDetectedScriptMeta(intel) {
    if (!intel) return;
    if (intel.suggested_pacing_template && !userModified.template) {
      const hasTpl = Array.from(tplSel.options).some((o) => o.value === intel.suggested_pacing_template);
      if (hasTpl) tplSel.value = intel.suggested_pacing_template;
    }
    if (intel.suggested_duration_sec && !userModified.duration) {
      const scCount = intel.explicit_scene_count >= 2 ? intel.explicit_scene_count : intel.estimated_scenes;
      selectDurationValue(intel.suggested_duration_sec, scCount);
    }
    if (intel.suggested_audience && !userModified.audience) {
      audInp.value = intel.suggested_audience;
    }
    if (intel.suggested_aspect_ratio && !userModified.aspect) {
      aspectSel.value = intel.suggested_aspect_ratio;
    }
    if (intel.suggested_narrator_voice && !userModified.voice) {
      const hasVoice = Array.from(voiceSel.options).some((o) => o.value === intel.suggested_narrator_voice);
      if (hasVoice) voiceSel.value = intel.suggested_narrator_voice;
    }
    if (intel.suggested_title && (!titleInp.value.trim() || !userModified.title)) {
      titleInp.value = intel.suggested_title;
    }
    if (intel.suggested_premise && (premiseAutoPromoted || !premiseInp.value.trim() || !userModified.premise)) {
      premiseInp.value = intel.suggested_premise;
      premiseAutoPromoted = false;
    }
  }

  async function runPastedScriptAnalysis(rawText) {
    const mySeq = ++analyzeScriptSeq;
    try {
      const intel = await apiPost("/api/projects/analyze-script", {
        text: rawText,
        filename: (attachedScript && attachedScript.filename) || "Pasted Script",
      });
      if (mySeq !== analyzeScriptSeq) return;
      attachedScript = { ...(attachedScript || {}), ...intel, text: rawText };
      applyDetectedScriptMeta(intel);
      refreshScriptAttachUI();
    } catch {
      // Non-fatal fallback; backend will also auto-detect on project create
    }
  }

  scriptTextArea.addEventListener("input", () => {
    const val = scriptTextArea.value.trim();
    if (analyzeScriptTimer) {
      window.clearTimeout(analyzeScriptTimer);
      analyzeScriptTimer = null;
    }
    if (!val && attachedScript && !attachedScript.filename) {
      attachedScript = null;
      refreshScriptAttachUI();
    } else if (val) {
      const words = (val.match(/\b[\w']+\b/g) || []).length;
      attachedScript = {
        ...(attachedScript || {}),
        filename: (attachedScript && attachedScript.filename) || "Pasted Script",
        format: (attachedScript && attachedScript.format) || "txt",
        text: val,
        word_count: words,
        estimated_scenes: (attachedScript && attachedScript.estimated_scenes) || Math.max(3, Math.min(30, Math.round(words / 45) || 4)),
        truncated: false,
      };
      refreshScriptAttachUI();
      if (val.length >= 40) {
        analyzeScriptTimer = window.setTimeout(() => runPastedScriptAnalysis(val), 750);
      }
    }
  });

  const scriptAttachBar = el("div", { className: "script-attach-bar hidden" });
  const scriptDrawer = el(
    "div",
    { className: "script-drawer hidden" },
    el("div", { className: "script-drawer-label", text: "Uploaded / Pasted Script (all scenes adapted 1-to-1; genre & details auto-detected)" }),
    scriptTextArea
  );
  const scriptMetaSpan = el("span", { className: "script-meta-text" });

  function refreshScriptBadgeOnly() {
    if (!attachedScript) return;
    const scLabel =
      attachedScript.explicit_scene_count >= 2
        ? `${attachedScript.explicit_scene_count} scenes`
        : `~${attachedScript.estimated_scenes} scenes`;
    const parts = [attachedScript.filename];
    if (attachedScript.suggested_pacing_template_name) {
      parts.push(attachedScript.suggested_pacing_template_name);
    }
    parts.push(scLabel);
    if (attachedScript.suggested_duration_sec) {
      parts.push(`~${attachedScript.suggested_duration_sec}s`);
    }
    parts.push(`${attachedScript.word_count} words`);
    if (attachedScript.truncated) parts.push("trimmed to 30k chars");
    scriptMetaSpan.textContent = parts.join(" • ");
  }

  function refreshScriptAttachUI() {
    clear(scriptAttachBar);
    if (!attachedScript) {
      scriptAttachBar.classList.add("hidden");
      scriptDrawer.classList.add("hidden");
      return;
    }
    refreshScriptBadgeOnly();
    scriptAttachBar.classList.remove("hidden");
    const togglePreviewBtn = el("button", {
      type: "button",
      className: "btn btn-ghost btn-sm",
      text: scriptDrawer.classList.contains("hidden") ? "View / Edit Script" : "Hide Script",
      onClick: () => {
        const isHidden = scriptDrawer.classList.toggle("hidden");
        togglePreviewBtn.textContent = isHidden ? "View / Edit Script" : "Hide Script";
      },
    });
    const removeScriptBtn = el("button", {
      type: "button",
      className: "btn btn-ghost btn-sm",
      text: "Remove",
      onClick: () => {
        attachedScript = null;
        scriptTextArea.value = "";
        scriptFileInput.value = "";
        const autoDurOpt = Array.from(durSel.options).find((o) => o.dataset.scriptAuto === "1");
        if (autoDurOpt) {
          autoDurOpt.remove();
          durSel.value = "60";
        }
        refreshScriptAttachUI();
      },
    });
    const detailPills = [];
    if (attachedScript.suggested_pacing_template_name) {
      detailPills.push(
        el("span", {
          className: "badge badge-accent",
          text: `Playbook: ${attachedScript.suggested_pacing_template_name}`,
        })
      );
    }
    if (attachedScript.explicit_scene_count >= 2 || attachedScript.estimated_scenes) {
      const scCnt =
        attachedScript.explicit_scene_count >= 2
          ? `${attachedScript.explicit_scene_count} scenes (1-to-1)`
          : `~${attachedScript.estimated_scenes} beats`;
      const durTxt = attachedScript.suggested_duration_sec ? ` • ~${attachedScript.suggested_duration_sec}s` : "";
      detailPills.push(el("span", { className: "badge badge-muted", text: `${scCnt}${durTxt}` }));
    }
    if (attachedScript.detected_tone) {
      detailPills.push(el("span", { className: "badge badge-muted", text: `Tone: ${attachedScript.detected_tone}` }));
    }
    if (attachedScript.suggested_audience) {
      detailPills.push(
        el("span", { className: "badge badge-muted", text: `Audience: ${attachedScript.suggested_audience}` })
      );
    }
    if (attachedScript.suggested_narrator_voice) {
      detailPills.push(
        el("span", { className: "badge badge-muted", text: `Voice: ${attachedScript.suggested_narrator_voice}` })
      );
    }
    if (Array.isArray(attachedScript.detected_characters) && attachedScript.detected_characters.length) {
      detailPills.push(
        el("span", {
          className: "badge badge-muted",
          text: `Cast: ${attachedScript.detected_characters.slice(0, 4).join(", ")}`,
        })
      );
    }

    scriptAttachBar.append(
      el(
        "div",
        { className: "script-attach-top" },
        el(
          "div",
          { className: "script-pill-info" },
          el("span", { className: "badge badge-pass", text: "Script Attached" }),
          scriptMetaSpan
        ),
        el("div", { className: "btn-row" }, togglePreviewBtn, removeScriptBtn)
      ),
      detailPills.length ? el("div", { className: "script-intel-pills" }, ...detailPills) : null
    );
  }

  const uploadScriptBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-sm",
    text: "Upload Script",
    onClick: () => scriptFileInput.click(),
  });

  const pasteScriptBtn = el("button", {
    type: "button",
    className: "btn btn-ghost btn-sm",
    text: "Paste Script",
    onClick: () => {
      scriptDrawer.classList.remove("hidden");
      scriptTextArea.focus();
    },
  });

  scriptFileInput.addEventListener("change", async () => {
    const file = scriptFileInput.files && scriptFileInput.files[0];
    if (!file) return;
    uploadScriptBtn.disabled = true;
    uploadScriptBtn.textContent = "Analyzing script...";
    try {
      const parsed = await apiUpload("/api/projects/parse-script", file);
      attachedScript = parsed;
      scriptTextArea.value = parsed.text || "";
      applyDetectedScriptMeta(parsed);
      refreshScriptAttachUI();
      showToast(
        `Detected ${parsed.detection_summary || `${parsed.estimated_scenes} scenes`} from ${parsed.filename}`
      );
    } catch (err) {
      showToast(err.message || "Failed to parse script file.", true);
    } finally {
      uploadScriptBtn.disabled = false;
      uploadScriptBtn.textContent = "Upload Script";
      scriptFileInput.value = "";
    }
  });

  const submitBtn = el("button", {
    type: "button",
    className: "btn btn-primary",
    text: "Continue →",
    onClick: async () => {
      const rawPremise = premiseInp.value.trim();
      const rawScript = scriptTextArea.value.trim();
      if (rawPremise.length < 5 && rawScript.length < 15) {
        showToast("Describe your story premise or upload/paste a script first.", true);
        return;
      }
      submitBtn.disabled = true;
      submitBtn.textContent = rawScript ? "Adapting script..." : "Writing storyboard...";
      try {
        const res = await apiPost("/api/projects", {
          premise: rawPremise,
          source_script: rawScript || null,
          script_filename: (attachedScript && attachedScript.filename) || (rawScript ? "Pasted Script" : null),
          title: titleInp.value.trim() || null,
          audience: audInp.value.trim() || "All ages",
          target_duration_sec: Number(durSel.value) || 60,
          aspect_ratio: aspectSel.value,
          resolution: resSel.value,
          pacing_template: tplSel.value,
          narrator_voice: voiceSel.value || null,
          skip_intake_questions: true,
          pacing_template_user_set: userModified.template,
          duration_user_set: userModified.duration,
          audience_user_set: userModified.audience,
          aspect_ratio_user_set: userModified.aspect,
          narrator_voice_user_set: userModified.voice,
        });
        await apiPost(`/api/projects/${res.project.id}/blueprint`, { answers: {} });
        await loadProjects();
        await selectProject(res.project.id);
      } catch (err) {
        showToast(err.message, true);
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = "Continue →";
      }
    },
  });

  const starters = el(
    "div",
    { className: "chip-list center-chips" },
    ...EXAMPLE_PREMISES.map((ex) =>
      el("button", {
        type: "button",
        className: "chip",
        text: ex.label,
        onClick: () => {
          premiseInp.value = ex.premise;
          durSel.value = String(ex.duration);
          tplSel.value = ex.template;
        },
      })
    ),
    el("button", {
      type: "button",
      className: "chip chip-calendar",
      text: "Season 1: GenMedia Calendar (10 Episodes) →",
      title: "Explore the 10-episode Season 1 Building with Generative Media publishing calendar & scripts",
      onClick: openPublishingCalendar,
    })
  );

  const moreOpts = el(
    "details",
    { className: "disclosure" },
    el("summary", { text: "Optional settings (title, audience, voice, resolution)" }),
    el(
      "div",
      { className: "disclosure-body" },
      el(
        "div",
        { className: "form-row" },
        el("div", { className: "field" }, el("label", { text: "Film Title" }), titleInp),
        el("div", { className: "field" }, el("label", { text: "Audience" }), audInp),
        el("div", { className: "field" }, el("label", { text: "Narrator Voice" }), voiceSel),
        el("div", { className: "field" }, el("label", { text: "Render Quality" }), resSel)
      )
    )
  );

  if (state.pendingNewFilmDraft) {
    const draft = state.pendingNewFilmDraft;
    state.pendingNewFilmDraft = null;
    if (draft.scriptData && draft.scriptData.text) {
      attachedScript = {
        filename: draft.scriptData.filename || `${draft.code || "season1"}.txt`,
        format: draft.scriptData.format || "txt",
        text: draft.scriptData.text,
        word_count: draft.scriptData.word_count || 0,
        estimated_scenes: draft.scriptData.estimated_scenes || 30,
        explicit_scene_count: draft.scriptData.explicit_scene_count || 30,
        suggested_pacing_template: draft.template,
        suggested_duration_sec: draft.duration,
        suggested_audience: draft.audience,
        suggested_narrator_voice: draft.voice,
        truncated: false,
      };
      scriptTextArea.value = draft.scriptData.text;
      refreshScriptAttachUI();
    }
    if (draft.premise) {
      premiseInp.value = draft.premise;
      userModified.premise = true;
    }
    if (draft.duration) {
      const hasDur = Array.from(durSel.options).some((o) => o.value === String(draft.duration));
      if (hasDur) {
        durSel.value = String(draft.duration);
      } else {
        selectDurationValue(draft.duration, 0);
      }
      userModified.duration = true;
    }
    if (draft.aspectRatio && Array.from(aspectSel.options).some((o) => o.value === draft.aspectRatio)) {
      aspectSel.value = draft.aspectRatio;
      userModified.aspect = true;
    }
    if (draft.template && Array.from(tplSel.options).some((o) => o.value === draft.template)) {
      tplSel.value = draft.template;
      userModified.template = true;
    }
    if (draft.title) {
      titleInp.value = draft.title;
      userModified.title = true;
    }
    if (draft.audience) {
      audInp.value = draft.audience;
      userModified.audience = true;
    }
    if (draft.voice && Array.from(voiceSel.options).some((o) => o.value === draft.voice)) {
      voiceSel.value = draft.voice;
      userModified.voice = true;
    }
    moreOpts.open = true;
  }

  const heroPipelineInfo = infoIcon(() => {
    const m = activeModels();
    const sk = (state.session && state.session.skills) || { core: [], playbooks: [] };
    return {
      title: "How StoryCraft Builds Your Film",
      stageLabel: "5-Stage Gemini Film Studio",
      summary:
        "StoryCraft pairs specialized Gemini models with production filmmaking skills at every stage—from blueprint and style casting through reference-locked video and lossless final assembly.",
      models: [
        { role: "Step 1 Blueprint, Style Prompts & Vision QA", model: m.planner, detail: "Writes structured story beats, suggests styles & voices, splits dual views, and audits assets/clips." },
        { role: "Step 2 & 3 Visual Style & Cast/Set Images", model: m.image, detail: "Generates style-locked single-perspective character, prop, and location references." },
        { role: "Step 2 & 4 Motion Previews & Scene Video", model: m.video, detail: "Renders 3–15s clips from up to 6 image references plus optional temporal motion reference." },
        { role: "Step 2 & 4 Narrator Voiceover", model: m.tts, detail: "Synthesizes locked narrator audio with SpeechMetadata tone control (never spoken aloud)." },
      ],
      skillIds: ["story-style-inspiration", "narrator-voice-casting", "nano-banana-assets", "omni-cinematic-direction", "causal-physics-world-lock", "rai-safe-prompt-craft"],
      playbookId: tplSel.value,
      steps: [
        "Parses your premise or uploaded script (.txt, .md, .fountain, .docx, .fdx) in memory.",
        "Applies your chosen Story Playbook + core craft skills to plan scenes, single-perspective cast/sets, visual & temporal styles, and narrator casting.",
        "Lets you approve Visual, Temporal & Audio styles first so every Cast, Set, and Scene clip stays visually and sonically consistent.",
        "Sizes every scene video clip to the exact measured TTS voiceover duration (Audio-First) and stitches the Final Cut with PyAV.",
      ],
      facts: [
        ["Active Skills Loaded", `${(sk.core || []).length} Core Skills • ${(sk.playbooks || []).length} Story Playbooks`],
        ["Selected Playbook", tplSel.value],
        ["Narrator Casting", voiceSel.value || "Auto (Match Story)"],
      ],
    };
  });

  const playbookInfo = infoIcon(() => {
    const m = activeModels();
    const selTpl = templates.find((t) => t.id === tplSel.value);
    return {
      title: "Story Playbook & Script Adaptation",
      stageLabel: "Step 1 Planning Controls",
      summary:
        "Your Story Playbook shapes scene duration targets, camera rhythm, visual craft rules, and spoken word pacing. Uploading or pasting a script preserves your exact beats and dialogue faithfully.",
      models: [
        { role: "Script Parser", model: "In-Memory Parser", detail: "Supports .txt, .md, .fountain, .docx, and .fdx with XXE & zip-slip safety." },
        { role: "Blueprint & Adaptation", model: m.planner, detail: "Converts your premise or full script into structured scenes, assets, and style suggestions." },
      ],
      skillIds: ["story-style-inspiration", "narrator-voice-casting", "omni-cinematic-direction"],
      playbookId: tplSel.value,
      steps: [
        "Injects the selected Playbook's pacing rhythm and filmmaking grammar directly into the Step 1 blueprint prompt.",
        "Automatically promotes long pasted scripts (>600 chars) into script-faithful adaptation mode.",
        "Auto-casts the best matching studio narrator voice when Narrator Voice is left on 'Auto (Match Story)'.",
      ],
      facts: [
        ["Selected Playbook", (selTpl && selTpl.name) || tplSel.value],
        ["Target Clip Length", selTpl ? `~${selTpl.scene_duration_target_sec}s per scene` : "~10s"],
        ["Target Film Duration", `${durSel.value}s (${aspectSel.value})`],
      ],
    };
  });

  return el(
    "div",
    { className: "centered-stage" },
    el(
      "div",
      {},
      el(
        "div",
        { className: "hero-title-row" },
        el("h2", { className: "hero-title", text: "What story do you want to tell?" }),
        heroPipelineInfo
      ),
      el("p", {
        className: "hero-sub",
        text: "StoryCraft guides you step-by-step: Story → Visual & Temporal Style → Cast & Sets → Scenes → Final Film.",
      })
    ),
    el(
      "div",
      { className: "pitch-box" },
      premiseInp,
      scriptAttachBar,
      scriptDrawer,
      el(
        "div",
        { className: "pitch-bar" },
        el(
          "div",
          { className: "inline-controls" },
          scriptFileInput,
          uploadScriptBtn,
          pasteScriptBtn,
          durSel,
          aspectSel,
          tplSel,
          playbookInfo
        ),
        submitBtn
      )
    ),
    starters,
    moreOpts
  );
}

const AUDIO_MODE_OPTIONS = [
  { id: "dialogue", label: "Dialogue", shortLabel: "Dialogue", badgeCls: "badge badge-teal" },
  { id: "narration", label: "Narrator", shortLabel: "Narrator", badgeCls: "badge badge-muted" },
  { id: "music_action", label: "♪ Music + Action", shortLabel: "♪ Music + Action", badgeCls: "badge badge-music" },
  { id: "ambient_only", label: "Ambient Only", shortLabel: "Ambient", badgeCls: "badge badge-muted" },
];

function resolveClientSceneAudioMode(scene) {
  if (!scene) return "narration";
  if (scene.effective_audio_mode && ["dialogue", "narration", "music_action", "ambient_only"].includes(scene.effective_audio_mode)) {
    return scene.effective_audio_mode;
  }
  const raw = String(scene.audio_mode || "auto").trim().toLowerCase();
  if (["dialogue", "narration", "music_action", "ambient_only"].includes(raw)) {
    return raw;
  }
  if ((scene.narration_text || "").trim()) return "narration";
  if (scene.dialogue_info && scene.dialogue_info.has_dialogue) return "dialogue";
  return "music_action";
}

function getAudioModeMeta(modeId) {
  return AUDIO_MODE_OPTIONS.find((m) => m.id === modeId) || AUDIO_MODE_OPTIONS[1];
}

// ==================== STAGE 1: STORYBOARD ====================

function buildStage1StoryView() {
  const { project, assets, scenes } = state.workspace;
  const canEdit = project.can_edit !== false;

  // If a project has not generated scenes yet, offer a clean 1-click Build Storyboard action (no multi-question wall)
  if (!scenes.length) {
    const buildBtn = el("button", {
      type: "button",
      className: "btn btn-primary",
      text: "Build Storyboard →",
      onClick: async () => {
        buildBtn.disabled = true;
        buildBtn.textContent = "Writing storyboard...";
        try {
          await apiPost(`/api/projects/${project.id}/blueprint`, { answers: {} });
          await refreshWorkspace();
        } catch (err) {
          showToast(err.message, true);
        } finally {
          buildBtn.disabled = false;
          buildBtn.textContent = "Build Storyboard →";
        }
      },
    });
    const preEditScriptBtn = canEdit
      ? el("button", {
          type: "button",
          className: "btn btn-secondary",
          text: project.source_script ? "Edit Script" : "Add Script",
          onClick: () => openEditScriptModal(project, false),
        })
      : null;

    return el(
      "div",
      { className: "centered-wide" },
      el(
        "div",
        { className: "stage-header" },
        el(
          "div",
          {},
          el("p", { className: "stage-eyebrow", text: "Step 1 of 5 • Story" }),
          el(
            "div",
            { className: "title-with-info" },
            el("h2", { className: "stage-title", text: project.title }),
            infoIcon(() => {
              const m = activeModels();
              return {
                title: "Step 1 • Story Blueprint Planning",
                stageLabel: "Step 1 of 5 • Story",
                summary:
                  "Clicking 'Build Storyboard' runs structured blueprint planning to create your scene list, single-perspective cast/props/sets, and story-matched Visual, Temporal & Audio style suggestions.",
                models: [
                  { role: "Blueprint & Style Planner", model: m.planner, detail: "Generates strict JSON storyboard, asset roster, and initial voice/style casting." },
                ],
                skillIds: [
                  "story-style-inspiration",
                  "narrator-voice-casting",
                  "character-acting-physicality",
                  "voice-dialogue-and-narration",
                  "omni-cinematic-direction",
                  "causal-physics-world-lock",
                  "ai-actor-performance",
                  "nano-banana-assets",
                ],
                playbookId: project.pacing_template,
                steps: [
                  "Reads your premise, optional uploaded script, audience, and chosen Story Playbook.",
                  "Splits any dual-perspective subjects (e.g., exterior + interior) into separate single-view assets automatically.",
                  "Writes 4-part filmmaking shot plans (SEQUENCE, EACH SHOT, SOUND) obeying Rigid World-Lock & Causal Motion Physics.",
                ],
                facts: [
                  ["Target Duration", `${project.target_duration_sec}s (${project.aspect_ratio})`],
                  ["Playbook", project.pacing_template],
                  ["Script Attached", project.source_script ? (project.script_filename || "Yes") : "Premise only"],
                ],
              };
            })
          ),
          el("p", { className: "stage-desc", text: project.premise }),
          buildStageModelsRow([["Planning", activeModels().planner]])
        ),
        el("div", { className: "btn-row" }, preEditScriptBtn, canEdit ? buildBtn : null)
      )
    );
  }

  // Clean, readable Script & Beat Sheet
  const assetById = new Map(assets.map((a) => [a.id, a]));
  const castOnly = assets.filter((a) => a.kind !== "style_key");

  const scriptRows = scenes.map((sc) => {
    const linkedNames = (sc.asset_ids || [])
      .map((id) => assetById.get(id))
      .filter(Boolean)
      .map((a) => a.name);
    const effMode = resolveClientSceneAudioMode(sc);
    const modeMeta = getAudioModeMeta(effMode);
    const hasNarr = Boolean((sc.narration_text || "").trim());
    const beatLine =
      effMode === "music_action"
        ? `Visual Action + Lyria Music Overlay: ${sc.beat_summary || sc.title}`
        : effMode === "ambient_only"
        ? `Silent Visual / Diegetic Foley: ${sc.beat_summary || sc.title}`
        : hasNarr
        ? `"${sc.narration_text}"`
        : sc.beat_summary || "On-screen character dialogue beat";

    return el(
      "div",
      { className: "script-row" },
      el("div", { className: "scene-num-circle", text: String(sc.scene_index) }),
      el(
        "div",
        {},
        el(
          "div",
          { className: "script-scene-title" },
          el("span", { text: sc.title }),
          el("span", { className: "badge badge-muted", text: `~${sc.duration_sec}s` }),
          el("span", { className: modeMeta.badgeCls, text: modeMeta.shortLabel }),
          sc.on_screen_text
            ? el("span", { className: "badge badge-warn", text: `Title: "${sc.on_screen_text}"` })
            : null,
          infoIcon(() => {
            const m = activeModels();
            const wordCount = (sc.narration_text || "").trim().split(/\s+/).filter(Boolean).length;
            return {
              title: `Scene ${sc.scene_index} • Story Beat Provenance`,
              stageLabel: "Step 1 of 5 • Storyboard Beat",
              summary:
                "Each storyboard beat pairs narration sized for Gemini Omni's 3–15s window with a structured multi-beat shot plan, ordered soundscape timeline, and up to 5 cast/set references.",
              models: [
                { role: "Beat & Shot Plan Writer", model: m.planner, detail: "Drafted narration, SEQUENCE/EACH SHOT choreography, and ordered SOUND timeline." },
                { role: "Prompt Compiler", model: "StoryCraft Compiler", detail: "Estimates audio-first duration and validates the ≤5 scene asset budget." },
              ],
              skillIds: ["omni-cinematic-direction", "character-acting-physicality", "voice-dialogue-and-narration", "causal-physics-world-lock", "ai-actor-performance"],
              playbookId: project.pacing_template,
              steps: [
                project.source_script
                  ? `Adapted directly from your uploaded script (${project.script_filename || "Script"}) while preserving key narration beats.`
                  : "Expanded from your story premise following the active Story Playbook's pacing rhythm.",
                `Estimated ~${sc.duration_sec}s clip length from ${wordCount} spoken words (~2.2 words/sec + 1s breathing room).`,
                "Linked only the specific single-perspective locations, characters, and props appearing in this beat.",
              ],
              facts: [
                ["Linked Assets", linkedNames.length ? `${linkedNames.join(", ")} (${linkedNames.length}/5)` : "None linked yet"],
                ["Estimated Duration", `~${sc.duration_sec}s (${wordCount} spoken words)`],
                ["On-Screen Text", sc.on_screen_text || "None"],
              ],
              promptLabel: "Inspect Scene Action & Sound Blueprint",
              promptText: `${sc.action_prompt || ""}\n\nSOUND:\n${sc.audio_prompt || ""}`.trim(),
            };
          })
        ),
        el("p", { className: "script-quote", text: beatLine }),
        el("p", {
          className: "script-action-summary",
          text: linkedNames.length ? `Appearing: ${linkedNames.join(", ")}` : sc.beat_summary,
        })
      ),
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-sm",
        text: "Edit",
        onClick: () => openEditSceneModal(project.id, sc),
      })
    );
  });

  const stage1ScriptInput = el("input", {
    type: "file",
    className: "hidden",
    accept: ".txt,.md,.fountain,.docx,.fdx",
  });
  const stage1EditScriptBtn = canEdit
    ? el("button", {
        type: "button",
        className: "btn btn-secondary",
        text: project.source_script ? "Edit Script" : "Write Script",
        onClick: () => openEditScriptModal(project, true),
      })
    : null;
  const stage1UploadScriptBtn = canEdit
    ? el("button", {
        type: "button",
        className: "btn btn-secondary",
        text: project.source_script ? "Replace Script" : "Upload Script",
        onClick: () => stage1ScriptInput.click(),
      })
    : null;
  if (stage1UploadScriptBtn) {
    stage1ScriptInput.addEventListener("change", async () => {
      const file = stage1ScriptInput.files && stage1ScriptInput.files[0];
      if (!file) return;
      stage1UploadScriptBtn.disabled = true;
      stage1UploadScriptBtn.textContent = "Adapting script...";
      try {
        const res = await apiUpload(`/api/projects/${project.id}/upload-script`, file);
        await refreshWorkspace();
        const summary = (res.script && res.script.detection_summary) || `${(res.script && res.script.word_count) || 0} words`;
        showToast(
          `Adapted storyboard from ${(res.script && res.script.filename) || file.name} (${summary}).`
        );
      } catch (err) {
        showToast(err.message || "Failed to upload script.", true);
      } finally {
        stage1UploadScriptBtn.disabled = false;
        stage1UploadScriptBtn.textContent = project.source_script ? "Replace Script" : "Upload Script";
        stage1ScriptInput.value = "";
      }
    });
  }

  const scriptWordCount = project.source_script ? (project.source_script.match(/\b[\w']+\b/g) || []).length : 0;
  const sourceScriptDisclosure = project.source_script
    ? el(
        "details",
        { className: "disclosure" },
        el("summary", {
          text: `Source Script: ${project.script_filename || "Uploaded Script"} (${scriptWordCount} words)`,
        }),
        el(
          "div",
          { className: "disclosure-body" },
          el(
            "div",
            { className: "source-script-toolbar" },
            el("span", {
              className: "muted-note",
              text: `${scriptWordCount.toLocaleString()} words • ${project.source_script.length.toLocaleString()} / 30,000 chars`,
            }),
            canEdit
              ? el("button", {
                  type: "button",
                  className: "btn btn-secondary btn-sm",
                  text: "Edit Script",
                  onClick: () => openEditScriptModal(project, true),
                })
              : null
          ),
          el("pre", { className: "source-script-pre", text: project.source_script })
        )
      )
    : null;

  return el(
    "div",
    { className: "centered-wide" },
    el(
      "div",
      { className: "stage-header" },
      el(
        "div",
        {},
        el("p", { className: "stage-eyebrow", text: "Step 1 of 5 • Story" }),
        el(
          "div",
          { className: "title-with-info" },
          el("h2", { className: "stage-title", text: "Storyboard" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Step 1 • Storyboard & Blueprint Generation",
              stageLabel: "Step 1 of 5 • Story",
              summary:
                "Your Storyboard was generated as a structured film blueprint—locking narrative beats, single-perspective Cast/Props/Sets, and initial story-matched Visual, Temporal & Audio styles before spending render credits.",
              models: [
                { role: "Blueprint Director", model: m.planner, detail: "Structured scene beats, asset descriptions, and initial style/voice casting." },
              ],
              skillIds: [
                "story-style-inspiration",
                "narrator-voice-casting",
                "character-acting-physicality",
                "voice-dialogue-and-narration",
                "omni-cinematic-direction",
                "causal-physics-world-lock",
                "ai-actor-performance",
                "nano-banana-assets",
              ],
              playbookId: project.pacing_template,
              steps: [
                project.source_script
                  ? `Parsed '${project.script_filename || "Uploaded Script"}' and adapted beats faithfully into ${scenes.length} scenes.`
                  : `Planned ${scenes.length} scenes targeting ${project.target_duration_sec}s total runtime.`,
                `Extracted ${castOnly.length} clean single-perspective Cast, Prop, and Location assets (auto-splitting dual exterior/interior needs).`,
                "Applied Story-Matched Style & Narrator Voice Casting skills to pre-populate Step 2 Styles.",
              ],
              facts: [
                ["Scenes Planned", String(scenes.length)],
                ["Cast, Props & Sets", String(castOnly.length)],
                ["Active Playbook", project.pacing_template],
                ["Narrator Voice", project.narrator_voice || "Charon"],
              ],
            };
          })
        ),
        el("p", {
          className: "stage-desc",
          text: `${scenes.length} scenes • ${castOnly.length} cast & sets${project.source_script ? ` • Adapted from ${project.script_filename || "uploaded script"}` : ""}`,
        }),
        buildStageModelsRow([["Story & Beats", activeModels().planner]])
      ),
      el(
        "div",
        { className: "btn-row" },
        canEdit ? stage1ScriptInput : null,
        stage1EditScriptBtn,
        stage1UploadScriptBtn,
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: "Next: Style →",
          onClick: async () => {
            if (canEdit) {
              await apiPost(`/api/projects/${project.id}/settings`, { status: "style_key" });
            }
            state.activeStage = "stage2";
            await refreshWorkspace();
          },
        })
      )
    ),
    sourceScriptDisclosure,
    el("div", { className: "script-list" }, ...scriptRows)
  );
}

function openEditScriptModal(project, hasScenes = true) {
  const nameInp = el("input", {
    type: "text",
    value: project.script_filename || (project.source_script ? "Edited Script" : "Custom Script"),
    placeholder: "e.g., 08_romeo_and_juliet.txt or Revised Script",
    maxlength: "120",
  });
  const scriptInp = el("textarea", {
    className: "script-editor-modal-area",
    value: project.source_script || project.premise || "",
    placeholder:
      "Write or modify your script here (scene headings, narration, dialogue, camera notes). Minimum 15 characters, up to 30,000 characters.",
    maxlength: "30000",
    spellcheck: "true",
  });
  const counterEl = el("span", { className: "script-editor-counter" });

  function updateCounter() {
    const val = scriptInp.value || "";
    const trimmedLen = val.trim().length;
    const words = (val.match(/\b[\w']+\b/g) || []).length;
    counterEl.textContent = `${words.toLocaleString()} words • ${val.length.toLocaleString()} / 30,000 chars`;
    counterEl.className =
      trimmedLen < 15 || val.length > 29000
        ? "script-editor-counter is-warn"
        : "script-editor-counter";
  }
  scriptInp.addEventListener("input", updateCounter);
  updateCounter();

  const saveOnlyBtn = el("button", {
    type: "button",
    className: "btn btn-secondary",
    text: "Save Script Only",
  });
  const saveAdaptBtn = el("button", {
    type: "button",
    className: "btn btn-primary",
    text: hasScenes ? "Save & Re-adapt Storyboard" : "Save & Build Storyboard",
  });

  async function submitScriptEdit(rebuildStoryboard) {
    const cleanText = (scriptInp.value || "").trim();
    if (cleanText.length < 15) {
      showToast("Please enter at least 15 characters of script text.", true);
      scriptInp.focus();
      return;
    }
    saveOnlyBtn.disabled = true;
    saveAdaptBtn.disabled = true;
    const origOnly = saveOnlyBtn.textContent;
    const origAdapt = saveAdaptBtn.textContent;
    if (rebuildStoryboard) {
      saveAdaptBtn.textContent = hasScenes ? "Re-adapting storyboard..." : "Building storyboard...";
    } else {
      saveOnlyBtn.textContent = "Saving script...";
    }
    try {
      const res = await apiPost(`/api/projects/${project.id}/script`, {
        source_script: scriptInp.value,
        script_filename: nameInp.value.trim() || null,
        rebuild_storyboard: rebuildStoryboard,
      });
      closeModal();
      await refreshWorkspace();
      const fname = (res.script && res.script.filename) || nameInp.value.trim() || "script";
      if (rebuildStoryboard) {
        const summary = (res.script && res.script.detection_summary) || `${(res.script && res.script.word_count) || 0} words`;
        showToast(`Adapted storyboard from ${fname} (${summary}).`);
      } else {
        showToast(`Saved script (${fname}) — existing scenes and renders kept intact.`);
      }
    } catch (err) {
      showToast(err.message || "Could not update script.", true);
      saveOnlyBtn.disabled = false;
      saveAdaptBtn.disabled = false;
      saveOnlyBtn.textContent = origOnly;
      saveAdaptBtn.textContent = origAdapt;
    }
  }

  saveOnlyBtn.addEventListener("click", () => submitScriptEdit(false));
  saveAdaptBtn.addEventListener("click", () => submitScriptEdit(true));

  const bodyNodes = [
    el(
      "div",
      { className: "script-editor-meta-row" },
      el("div", { className: "field script-editor-name-field" }, el("label", { text: "Script Name" }), nameInp),
      counterEl
    ),
    el("div", { className: "field" }, el("label", { text: "Script Text" }), scriptInp),
    hasScenes
      ? el(
          "div",
          { className: "script-rebuild-note" },
          el("strong", { text: "Tip: " }),
          el("span", {
            text: "Save & Re-adapt Storyboard regenerates Step 1 scenes and cast from your updated script. Choose Save Script Only to update the source script without replacing your current scenes, styles, or rendered clips.",
          })
        )
      : null,
  ];

  openModal(
    project.source_script ? "Edit Source Script" : "Write or Paste Script",
    bodyNodes,
    [saveOnlyBtn, saveAdaptBtn],
    { panelClass: "modal-panel-wide" }
  );
}

function openEditSceneModal(projectId, scene) {
  const titleInp = el("input", { type: "text", value: scene.title });
  const textInp = el("input", {
    type: "text",
    value: scene.on_screen_text || "",
    placeholder: "Optional on-screen card (e.g., France, 1782)",
  });
  const narrInp = el("textarea", {
    value: scene.narration_text || "",
    placeholder: "Write for the ear (breath units, ..., —) + optional tags: <short pause> <long pause> <breath> <sigh> <gasp> <whispering>",
  });
  const actionInp = el("textarea", { value: scene.action_prompt || "" });
  const audioInp = el("input", { type: "text", value: scene.audio_prompt || "" });

  openModal(
    `Edit Scene ${scene.scene_index}`,
    [
      el(
        "div",
        { className: "form-row" },
        el("div", { className: "field" }, el("label", { text: "Scene Title" }), titleInp),
        el("div", { className: "field" }, el("label", { text: "On-Screen Text" }), textInp)
      ),
      el("div", { className: "field" }, el("label", { text: "Narrator Voiceover" }), narrInp),
      el("div", { className: "field" }, el("label", { text: "Visual Action" }), actionInp),
      el("div", { className: "field" }, el("label", { text: "Ambient Soundscape" }), audioInp),
    ],
    [
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Save Changes",
        onClick: async () => {
          await apiPost(`/api/projects/${projectId}/scenes/${scene.id}/update`, {
            title: titleInp.value.trim(),
            on_screen_text: textInp.value.trim(),
            narration_text: narrInp.value.trim(),
            action_prompt: actionInp.value.trim(),
            audio_prompt: audioInp.value.trim(),
          });
          closeModal();
          await refreshWorkspace();
          showToast(`Saved Scene ${scene.scene_index}`);
        },
      }),
    ]
  );
}

// ==================== STAGE 2: MINIMAL STYLES SETUP (VISUAL + TEMPORAL + AUDIO) ====================

function buildStage2StylesView() {
  const { project } = state.workspace;
  const styleCfg = state.workspace.style_config || project.style_config || {};
  const visual = styleCfg.visual || {
    source_type: "prompt",
    prompt: "",
    media_id: null,
    media_kind: null,
    version: 0,
  };
  const temporal = styleCfg.temporal || {
    source_type: "prompt",
    prompt: "",
    media_id: null,
    media_kind: null,
    shared_with_visual: false,
    version: 0,
  };
  const audio = styleCfg.audio || {
    source_type: "prompt",
    voice: project.narrator_voice || "Charon",
    prompt: project.narrator_style || "",
    media_id: null,
    version: 0,
  };
  const music = styleCfg.music || {
    enabled: true,
    source_type: "prompt",
    prompt: "",
    instrumental: true,
    model_tier: "pro",
    use_style_key_ref: true,
    media_id: null,
    duration_sec: null,
    lyrics_or_structure: "",
    version: 0,
  };

  // Hidden file inputs
  const sharedVideoInp = el("input", {
    type: "file",
    accept: "video/mp4,video/quicktime,video/webm",
    className: "file-input-hidden",
  });
  const visualFileInp = el("input", {
    type: "file",
    accept: "image/png,image/jpeg,image/webp,video/mp4,video/quicktime,video/webm",
    className: "file-input-hidden",
  });
  const temporalVideoInp = el("input", {
    type: "file",
    accept: "video/mp4,video/quicktime,video/webm",
    className: "file-input-hidden",
  });
  const audioFileInp = el("input", {
    type: "file",
    accept: "audio/wav,audio/mpeg,audio/mp4,audio/ogg,.wav,.mp3,.m4a,.ogg",
    className: "file-input-hidden",
  });
  const musicFileInp = el("input", {
    type: "file",
    accept: "audio/mpeg,audio/wav,audio/mp4,audio/ogg,.mp3,.wav,.m4a,.ogg",
    className: "file-input-hidden",
  });

  async function handleStyleUpload(inputEl, target, label) {
    const file = inputEl.files && inputEl.files[0];
    inputEl.value = "";
    if (!file) return;
    showToast(`Uploading ${label}...`);
    try {
      const res = await apiUpload(`/api/projects/${project.id}/styles/upload?target=${target}`, file);
      showToast((res && res.message) || `Updated ${label}.`);
      await refreshWorkspace();
    } catch (err) {
      showToast(err.message || `Failed to upload ${label}.`, true);
    }
  }

  sharedVideoInp.addEventListener("change", () =>
    handleStyleUpload(sharedVideoInp, "both", "reference video")
  );
  visualFileInp.addEventListener("change", () =>
    handleStyleUpload(visualFileInp, "visual", "visual reference")
  );
  temporalVideoInp.addEventListener("change", () =>
    handleStyleUpload(temporalVideoInp, "temporal", "temporal video")
  );
  audioFileInp.addEventListener("change", () =>
    handleStyleUpload(audioFileInp, "audio", "audio reference")
  );
  musicFileInp.addEventListener("change", () =>
    handleStyleUpload(musicFileInp, "music", "music score")
  );

  const storyTitleLabel = (project.title || "this story").trim();

  function buildPromptRegenTools({ target, label, placeholder, chips, promptInfoSpec }) {
    const steerInput = el("input", {
      type: "text",
      className: "style-steer-input",
      placeholder,
      maxLength: 500,
    });
    const steerDrawer = el("div", { className: "style-steer-drawer hidden" });
    const freshBtn = el("button", {
      type: "button",
      className: "btn btn-ghost btn-xs",
      text: "↻ Refresh",
      title: `Generate a fresh alternative ${label.toLowerCase()} for this story`,
    });
    const steerToggleBtn = el("button", {
      type: "button",
      className: "btn btn-ghost btn-xs",
      text: "Refine",
      title: `Steer the ${label.toLowerCase()} with quick vibes or your own direction`,
      onClick: () => {
        const wasHidden = steerDrawer.classList.contains("hidden");
        steerDrawer.classList.toggle("hidden");
        if (wasHidden) steerInput.focus();
      },
    });
    const applyBtn = el("button", {
      type: "button",
      className: "btn btn-secondary btn-xs",
      text: "Apply",
    });

    async function runRegenerate(feedbackText) {
      const cleanFeedback = (feedbackText || "").trim();
      freshBtn.disabled = true;
      applyBtn.disabled = true;
      steerToggleBtn.disabled = true;
      freshBtn.textContent = "…";
      try {
        const res = await apiPost(`/api/projects/${project.id}/styles/suggest`, {
          target,
          feedback: cleanFeedback,
          different_angle: true,
        });
        showToast((res && res.message) || `Updated ${label.toLowerCase()}.`);
        await refreshWorkspace();
      } catch (err) {
        showToast(err.message || `Could not regenerate ${label.toLowerCase()}.`, true);
        freshBtn.disabled = false;
        applyBtn.disabled = false;
        steerToggleBtn.disabled = false;
        freshBtn.textContent = "↻ Refresh";
      }
    }

    freshBtn.addEventListener("click", () => runRegenerate(""));
    applyBtn.addEventListener("click", () => runRegenerate(steerInput.value));
    steerInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        runRegenerate(steerInput.value);
      }
    });

    const chipRow = el(
      "div",
      { className: "style-steer-chips" },
      ...chips.map((c) =>
        el("button", {
          type: "button",
          className: "style-steer-chip",
          text: c,
          onClick: () => runRegenerate(c),
        })
      )
    );
    const inputRow = el("div", { className: "style-steer-row" }, steerInput, applyBtn);
    steerDrawer.appendChild(chipRow);
    steerDrawer.appendChild(inputRow);

    const bar = el(
      "div",
      { className: "style-prompt-bar" },
      el(
        "span",
        { className: "title-with-info" },
        el("span", { className: "style-prompt-label", text: label }),
        promptInfoSpec ? infoIcon(promptInfoSpec) : null
      ),
      el("div", { className: "btn-row" }, freshBtn, steerToggleBtn)
    );

    return el("div", { className: "style-prompt-controls" }, bar, steerDrawer);
  }

  // Prompts (auto-saved on blur)
  const visualPromptInp = el("textarea", {
    className: "style-prompt-input",
    value: visual.prompt || "",
    placeholder: `Visual world, lighting, and palette for "${storyTitleLabel}"...`,
  });
  const temporalPromptInp = el("textarea", {
    className: "style-prompt-input",
    value: temporal.prompt || "",
    placeholder: `Continuous camera motion, cadence, and world-lock for "${storyTitleLabel}" (zero cuts)...`,
  });
  const audioPromptInp = el("textarea", {
    className: "style-prompt-input",
    value: audio.prompt || "",
    placeholder: `Narrator delivery for "${storyTitleLabel}" (tone, warmth, cadence — never spoken aloud)...`,
  });
  const musicPromptInp = el("textarea", {
    className: "style-prompt-input",
    value: music.prompt || "",
    placeholder: `Lyria 3 score prompt for "${storyTitleLabel}" (genre, instruments, BPM, emotional arc)...`,
  });

  const visualPromptTools = buildPromptRegenTools({
    target: "visual",
    label: "Visual prompt",
    placeholder: "e.g. Ghibli watercolor, darker 35mm noir, crisp 2D vectors...",
    chips: ["Painterly storybook", "Cinematic 35mm film", "Clean 2D editorial", "Moodier lighting"],
    promptInfoSpec: () => {
      const m = activeModels();
      const meta = visual.prompt_meta || {};
      return {
        title: "Visual Style Prompt • How This Prompt Was Written",
        stageLabel: "Step 2 of 5 • Generated Prompt Provenance",
        summary:
          "This Visual prompt was authored by Gemini using Story-Matched Visual Inspiration, Nano Banana Single-Perspective Asset craft, and your Story Playbook so the generated Style Key locks cohesive lighting, palette, and medium.",
        models: [
          { role: "Prompt Author", model: meta.model || m.planner, detail: "Studied the story world (and iconic genre lineage) plus active craft skills to draft this prompt." },
          { role: "Downstream Image Renderer", model: m.image, detail: "Renders the Master Style Key image from this prompt." },
        ],
        skillIds:
          Array.isArray(meta.skills_applied) && meta.skills_applied.length
            ? meta.skills_applied
            : ["story-style-inspiration", "nano-banana-assets", "reference-analyzer"],
        playbookId: meta.playbook || project.pacing_template,
        steps: [
          "Reads your story premise/script, audience, and active Story Playbook.",
          "Applies Story-Matched Visual Style & Nano Banana asset skills (concrete medium, 3–5 palette colors, motivated lighting, single coherent framing, zero text).",
          "Click '↻ Regenerate Prompt' for a noticeably fresh artistic angle, or 'Refine' to steer directly.",
        ],
        facts: [
          ["Generation Source", meta.source || "blueprint"],
          ["Creator Steering", meta.feedback || "None (auto-matched to story)"],
          ["Rendered Preview", visual.media_id ? `v${visual.version || 1}` : "Not rendered yet"],
        ],
        promptLabel: "Inspect Generated Visual Prompt",
        promptText: visualPromptInp.value.trim() || visual.prompt || "",
      };
    },
  });

  const temporalPromptTools = buildPromptRegenTools({
    target: "temporal",
    label: "Motion prompt",
    placeholder: "e.g. slower sweeping crane, smooth glide tracking, intimate push-in...",
    chips: ["Slower & dreamy", "Faster & energetic", "Intimate close-ups", "Locked-off tripod"],
    promptInfoSpec: () => {
      const m = activeModels();
      const meta = temporal.prompt_meta || {};
      return {
        title: "Temporal Motion Prompt • Skills & Zero-Jump-Cut Guard",
        stageLabel: "Step 2 of 5 • Generated Prompt Provenance",
        summary:
          "This Temporal prompt governs continuous IN-SHOT camera movement, pacing cadence, and rigid world-lock for the 4-second single-take reference video—explicitly forbidding edit-cut wording that causes mid-clip jump cuts.",
        models: [
          { role: "Prompt Author", model: meta.model || m.planner, detail: "Applied cinematic direction, camera path control, and causal physics skills while drafting this prompt." },
          { role: "Zero-Jump-Cut Sanitizer & 4-Part Compiler", model: "StoryCraft Compiler", detail: "Strips accidental cut/transition phrasing and wraps this prompt into REFERENCES / SEQUENCE / EACH SHOT / SOUND." },
          { role: "Motion Preview Video Renderer", model: m.video, detail: "Renders the 4s single continuous take reference video from the compiled prompt." },
        ],
        skillIds:
          Array.isArray(meta.skills_applied) && meta.skills_applied.length
            ? meta.skills_applied
            : ["story-style-inspiration", "omni-cinematic-direction", "camera-direction", "causal-physics-world-lock"],
        playbookId: meta.playbook || project.pacing_template,
        steps: [
          "Applies Camera Direction, Omni Cinematic Direction, Causal Physics World-Lock, and Story-Matched Style skills directly during prompt generation.",
          "Zero Jump-Cut Guard: forbids and deterministically strips edit-cut phrases ('cut transitions', 'clean cuts', 'eyeline cuts') so the 4s reference clip stays one unbroken continuous take.",
          "Compiles Rigid World-Lock (stationary scenery/props stay anchored with natural parallax) and a deliberate camera stopping cue before sending to Gemini Omni.",
        ],
        facts: [
          ["Generation Source", meta.source || "blueprint"],
          ["Zero Jump-Cut Guard", "Active (continuous single take enforced)"],
          ["Creator Steering", meta.feedback || "None (auto-matched to story)"],
        ],
        promptLabel: "Inspect Generated Motion Prompt (Editable)",
        promptText: temporalPromptInp.value.trim() || temporal.prompt || "",
        secondaryPromptLabel: "Inspect Compiled 4-Part Prompt Sent to Gemini Omni",
        secondaryPromptText: temporal.compiled_prompt || "",
      };
    },
  });

  const audioPromptTools = buildPromptRegenTools({
    target: "audio",
    label: "Narrator delivery",
    placeholder: "e.g. warmer bedtime voice, deeper dramatic tone, brisk tech explainer...",
    chips: ["Warmer & gentle", "Crisp & modern", "Dramatic & deep", "Playful & witty"],
    promptInfoSpec: () => {
      const m = activeModels();
      const meta = audio.prompt_meta || {};
      return {
        title: "Narrator Delivery Prompt • Voice Casting & Isolation",
        stageLabel: "Step 2 of 5 • Generated Prompt Provenance",
        summary:
          "This prompt guides Gemini 3.8 Flash TTS vocal performance via SpeechMetadata (never spoken aloud), while keeping non-vocal musical score and ambience strictly separate for Omni video clips.",
        models: [
          { role: "Voice Casting & Delivery Author", model: meta.model || m.planner, detail: "Casts from the 8 studio voices and writes story-tailored vocal pacing and non-vocal soundscape cues." },
          { role: "Narrator TTS Synthesizer", model: m.tts, detail: "Applies this prompt strictly inside SpeechMetadata(style=...)." },
        ],
        skillIds:
          Array.isArray(meta.skills_applied) && meta.skills_applied.length
            ? meta.skills_applied
            : ["narrator-voice-casting", "music-lipsync-timing"],
        playbookId: meta.playbook || project.pacing_template,
        steps: [
          "Evaluates story genre, audience, and emotional temperature to cast the optimal studio voice.",
          "Writes a 1-sentence vocal performance direction passed strictly via TTS SpeechMetadata (so delivery notes are never read out loud).",
          "Separates musical instrumentation & ambience into the Soundscape cue routed safely to Gemini Omni SOUND blocks.",
        ],
        facts: [
          ["Generation Source", meta.source || "blueprint"],
          ["Suggested / Active Voice", `${audio.suggested_voice || project.narrator_voice || "Charon"} / ${audio.voice || project.narrator_voice || "Charon"}`],
          ["Creator Steering", meta.feedback || "None (auto-matched to story)"],
        ],
        promptLabel: "Inspect Narrator Delivery Prompt (SpeechMetadata)",
        promptText: audioPromptInp.value.trim() || audio.prompt || "",
        secondaryPromptLabel: "Inspect Non-Vocal Music & Soundscape Cue (Omni SOUND)",
        secondaryPromptText: audio.soundscape_hint || "",
      };
    },
  });

  visualPromptInp.addEventListener("blur", async () => {
    const val = visualPromptInp.value.trim();
    if (val && val !== (visual.prompt || "").trim()) {
      try {
        await apiPost(`/api/projects/${project.id}/styles/update`, { visual_prompt: val });
        markWorkspaceUnsavedLocally();
      } catch {
        // retry on generate/continue
      }
    }
  });
  temporalPromptInp.addEventListener("blur", async () => {
    const val = temporalPromptInp.value.trim();
    if (val && val !== (temporal.prompt || "").trim()) {
      try {
        await apiPost(`/api/projects/${project.id}/styles/update`, { temporal_prompt: val });
        markWorkspaceUnsavedLocally();
      } catch {
        // retry on generate/continue
      }
    }
  });
  audioPromptInp.addEventListener("blur", async () => {
    const val = audioPromptInp.value.trim();
    if (val && val !== (audio.prompt || "").trim()) {
      try {
        await apiPost(`/api/projects/${project.id}/styles/update`, { audio_prompt: val });
        markWorkspaceUnsavedLocally();
      } catch {
        // retry on generate/continue
      }
    }
  });

  const musicPromptTools = buildPromptRegenTools({
    target: "music",
    label: "Music score prompt",
    placeholder: "e.g. Hans Zimmer cello pulse, upbeat synth groove, Studio Ghibli piano...",
    chips: ["Cinematic orchestral", "Warm acoustic piano", "Upbeat synth-pop", "Tense noir strings"],
    promptInfoSpec: () => {
      const m = activeModels();
      const meta = music.prompt_meta || {};
      return {
        title: "Lyria Music Score Prompt • 3-Bus Architecture",
        stageLabel: "Step 2 of 5 • Continuous Film Score",
        summary:
          "Generates a standalone continuous film score via Vertex AI Lyria 3 stored as Bus 3 (separate from video dialogue and narrator voiceover). Auto-ducks smoothly under speech and swells on Music + Action scenes.",
        models: [
          { role: "Score Prompt Composer", model: meta.model || m.planner, detail: "Writes concrete genre, instrumentation, tempo/BPM, and dynamic arc cues." },
          { role: "Music Generator", model: m.music, detail: "Synthesizes full-length (lyria-3-pro-preview) or 30s clip cues, optionally conditioned on your Visual Style Key." },
        ],
        skillIds: ["lyria-music-scoring", "story-style-inspiration", "music-lipsync-timing"],
        playbookId: meta.playbook || project.pacing_template,
        steps: [
          "Generates a separate stereo music stem (never baked destructively into scene video clips).",
          "Automatically instructs Gemini Omni NOT to generate competing background music (Anti-Score Clash).",
          "Continues seamlessly across scene cuts in Step 5, auto-ducking under dialogue/narration and swelling on Music + Action clips.",
        ],
        facts: [
          ["Track Mode", music.instrumental !== false ? "Instrumental Only (Recommended)" : "Vocals Allowed"],
          ["Lyria Tier", music.model_tier === "clip" ? "Fast 30s Clip (lyria-3-clip-preview)" : `Full Score (${m.music})`],
          ["Visual-to-Music Ref", music.use_style_key_ref !== false && visual.keyframe_media_id ? "Anchored to Visual Style Key" : "Prompt-only"],
        ],
        promptLabel: "Inspect Lyria Music Score Prompt",
        promptText: musicPromptInp.value.trim() || music.prompt || "",
      };
    },
  });

  musicPromptInp.addEventListener("blur", async () => {
    const val = musicPromptInp.value.trim();
    if (val && val !== (music.prompt || "").trim()) {
      try {
        await apiPost(`/api/projects/${project.id}/styles/update`, { music_prompt: val });
        markWorkspaceUnsavedLocally();
      } catch {
        // retry on generate/continue
      }
    }
  });

  // ---- 1. Visual Style Card ----
  const visualSt = getStyleMediaStatus("visual", Boolean(visual.media_id), false);
  const visualTag =
    visualSt.isBusy || visualSt.state === "failed" || visualSt.state === "action_needed"
      ? visualSt.badgeText
      : visual.media_kind === "video" && visual.media_id
      ? "Video"
      : visual.source_type === "image" && visual.media_id
      ? "Image"
      : visual.media_id
      ? `v${visual.version || 1}`
      : "Action Needed";
  const visualBadgeCls =
    visualSt.isBusy || visualSt.state === "failed" || visualSt.state === "action_needed"
      ? visualSt.badgeClass
      : visual.media_id
      ? "badge badge-pass"
      : "badge badge-action";

  async function triggerVisualStyleGenerate() {
    if (visualSt.isBusy) return;
    const prompt = visualPromptInp.value.trim();
    if (prompt.length < 3) {
      showToast("Enter a visual style prompt first.", true);
      return;
    }
    ensureEventsConnected(project.id);
    state.generatingStyleTargets.add("visual");
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/styles/generate`, {
        target: "visual",
        prompt,
        image_quality: state.imageQuality,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast("Generating Visual Style preview...");
    } catch (err) {
      state.generatingStyleTargets.delete("visual");
      renderWorkspace();
      showToast(err.message, true);
    }
  }

  const visualHasImage = Boolean(visual.media_id && visual.media_kind !== "video");
  const visualFrameCls = [
    "style-preview-frame",
    visual.media_id ? "" : "style-preview-empty",
    visualHasImage && !visualSt.isBusy ? "is-zoomable" : "",
    visualSt.state === "running"
      ? "media-state-running"
      : visualSt.state === "queued"
      ? "media-state-queued"
      : visualSt.state === "failed"
      ? "media-state-failed"
      : "",
  ]
    .filter(Boolean)
    .join(" ");

  const visualFrame = el("div", {
    className: visualFrameCls,
    title: visualHasImage ? "Click to inspect full image" : "",
    onClick: visualSt.isBusy
      ? null
      : visualHasImage
      ? () =>
          openImageLightbox([
            {
              src: `/api/media/${visual.media_id}?v=${visual.version || 1}`,
              title: "Visual Style Key",
              subtitle: `Master Style Key • v${visual.version || 1}`,
              prompt: visual.prompt || "",
              downloadUrl: `/api/media/${visual.media_id}?download=1`,
            },
          ])
      : visual.media_id
      ? null
      : () => visualFileInp.click(),
  });
  if (visual.media_id && visual.media_kind === "video") {
    visualFrame.appendChild(
      el("video", {
        src: `/api/media/${visual.media_id}?v=${visual.version || 1}`,
        controls: "true",
        muted: "true",
        loop: "true",
        playsinline: "true",
        preload: "auto",
      })
    );
    if (visualSt.isBusy) {
      visualFrame.appendChild(
        buildMediaBusyOverlay({
          state: visualSt.state,
          label: visualSt.badgeText,
          sublabel: "No action needed",
        })
      );
    }
  } else if (visual.media_id) {
    visualFrame.appendChild(
      el("img", {
        src: `/api/media/${visual.media_id}?v=${visual.version || 1}`,
        alt: "Visual style",
      })
    );
    if (visualSt.isBusy) {
      visualFrame.appendChild(
        buildMediaBusyOverlay({
          state: visualSt.state,
          label: visualSt.badgeText,
          sublabel: "No action needed",
        })
      );
    }
  } else if (visualSt.isBusy || visualSt.state === "failed") {
    visualFrame.appendChild(
      buildMediaStatusBlock({
        state: visualSt.state,
        pillText: visualSt.badgeText,
        title: visualSt.state === "failed" ? "Generation failed" : visualSt.title,
        subtitle: visualSt.subtitle,
        actionLabel: visualSt.state === "failed" ? "Retry" : "",
        onAction: visualSt.state === "failed" ? triggerVisualStyleGenerate : null,
        compact: true,
      })
    );
  } else {
    visualFrame.appendChild(
      el(
        "div",
        { className: "style-empty-minimal" },
        el("span", { className: "style-empty-minimal-title", text: "No keyframe yet" }),
        el("span", { className: "style-empty-minimal-sub", text: "Click Generate below or drop/click to upload" })
      )
    );
  }

  const visualGenBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-sm",
    disabled: visualSt.isBusy,
    text: visualSt.isBusy ? visualSt.badgeText : visual.media_id ? "Regenerate" : "Generate",
    onClick: triggerVisualStyleGenerate,
  });

  const visualCard = el(
    "div",
    { className: "panel style-card" },
    el(
      "div",
      { className: "style-card-header" },
      el(
        "div",
        { className: "title-with-info" },
        el("h3", { className: "style-card-title", text: "Visual" }),
        infoIcon(() => {
          const m = activeModels();
          const hasUploaded = visual.source_type === "image" || visual.source_type === "video";
          return {
            title: "Visual Style • Models & Skills",
            stageLabel: "Step 2 of 5 • Visual DNA",
            summary:
              visual.suggestion_note
                ? `Story match: ${visual.suggestion_note} — anchors rendering medium, color palette, and lighting across Cast, Sets, and Scenes.`
                : "Visual Style anchors your film's rendering medium, color palette, lighting, and lens texture across all Cast, Sets, and Scenes.",
            models: [
              { role: "Prompt Authoring & Refinement", model: m.planner, detail: "Studies the story world to write or steer the visual prompt." },
              { role: "Keyframe Rendering", model: m.image, detail: "Generates the Master Style Key preview image in your project aspect ratio." },
              { role: "Reference DNA Extraction", model: m.vision_qa, detail: "Extracts transferable medium, palette, and lighting DNA from uploaded references." },
            ],
            skillIds: hasUploaded
              ? ["story-style-inspiration", "reference-analyzer", "nano-banana-assets"]
              : ["story-style-inspiration", "nano-banana-assets"],
            playbookId: project.pacing_template,
            facts: [
              ["Source", visual.source_type || "prompt"],
              ["Preview", visual.media_id ? `v${visual.version || 1} (${visual.media_kind || "image"})` : "Not rendered yet"],
              ["Extracted Ref DNA", visual.analysis && visual.analysis.style_summary ? visual.analysis.style_summary : "None (prompt-driven)"],
            ],
            promptLabel: "Inspect Active Visual Style Prompt",
            promptText: visualPromptInp.value.trim() || visual.prompt || "",
          };
        })
      ),
      el("span", { className: visualBadgeCls, text: visualTag })
    ),
    visualFrame,
    visual.analysis && visual.analysis.style_summary
      ? el("div", { className: "style-dna-note", text: visual.analysis.style_summary })
      : null,
    visualPromptTools,
    visualPromptInp,
    el(
      "div",
      { className: "row-between" },
      el(
        "div",
        { className: "btn-row" },
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: "Upload",
          title: "Upload reference image or video",
          onClick: () => visualFileInp.click(),
        }),
        visual.media_id
          ? el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              text: "Clear",
              onClick: async () => {
                await apiPost(`/api/projects/${project.id}/styles/update`, { clear_visual_media: true });
                await refreshWorkspace();
              },
            })
          : null
      ),
      el("div", { className: "btn-row" }, buildImageSpeedToggle(), visualGenBtn)
    )
  );

  // ---- 2. Temporal Style Card ----
  const temporalSt = getStyleMediaStatus("temporal", Boolean(temporal.media_id), true);
  const temporalTag =
    temporalSt.isBusy || temporalSt.state === "failed"
      ? temporalSt.badgeText
      : temporal.shared_with_visual && temporal.media_id
      ? "Shared"
      : temporal.source_type === "video" && temporal.media_id
      ? "Video"
      : temporal.media_id
      ? `v${temporal.version || 1}`
      : "Prompt Only";
  const temporalBadgeCls =
    temporalSt.isBusy || temporalSt.state === "failed"
      ? temporalSt.badgeClass
      : temporal.media_id
      ? "badge badge-pass"
      : "badge badge-muted";

  async function triggerTemporalStyleGenerate() {
    if (temporalSt.isBusy) return;
    const prompt = temporalPromptInp.value.trim();
    if (prompt.length < 3) {
      showToast("Enter a temporal style prompt first.", true);
      return;
    }
    ensureEventsConnected(project.id);
    state.generatingStyleTargets.add("temporal");
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/styles/generate`, {
        target: "temporal",
        prompt,
        duration_sec: 4,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast("Generating 4s Temporal Style preview...");
    } catch (err) {
      state.generatingStyleTargets.delete("temporal");
      renderWorkspace();
      showToast(err.message, true);
    }
  }

  const temporalFrameCls = [
    "style-preview-frame",
    temporal.media_id ? "" : "style-preview-empty",
    temporalSt.state === "running"
      ? "media-state-running"
      : temporalSt.state === "queued"
      ? "media-state-queued"
      : temporalSt.state === "failed"
      ? "media-state-failed"
      : "",
  ]
    .filter(Boolean)
    .join(" ");

  const temporalFrame = el("div", {
    className: temporalFrameCls,
    onClick: temporal.media_id || temporalSt.isBusy ? null : () => temporalVideoInp.click(),
  });
  if (temporal.media_id) {
    temporalFrame.appendChild(
      el("video", {
        src: `/api/media/${temporal.media_id}?v=${temporal.version || 1}`,
        controls: "true",
        muted: "true",
        loop: "true",
        playsinline: "true",
        preload: "auto",
      })
    );
    if (temporalSt.isBusy) {
      temporalFrame.appendChild(
        buildMediaBusyOverlay({
          state: temporalSt.state,
          label: temporalSt.badgeText,
          sublabel: "No action needed",
        })
      );
    }
  } else if (temporalSt.isBusy || temporalSt.state === "failed") {
    temporalFrame.appendChild(
      buildMediaStatusBlock({
        state: temporalSt.state,
        pillText: temporalSt.badgeText,
        title: temporalSt.state === "failed" ? "Generation failed" : temporalSt.title,
        subtitle: temporalSt.subtitle,
        actionLabel: temporalSt.state === "failed" ? "Retry" : "",
        onAction: temporalSt.state === "failed" ? triggerTemporalStyleGenerate : null,
        compact: true,
      })
    );
  } else {
    temporalFrame.appendChild(
      el(
        "div",
        { className: "style-empty-minimal" },
        el("span", { className: "style-empty-minimal-title", text: "Optional 4s motion preview" }),
        el("span", { className: "style-empty-minimal-sub", text: "Generate below or click to upload reference video" })
      )
    );
  }

  const temporalGenBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-sm",
    disabled: temporalSt.isBusy,
    text: temporalSt.isBusy ? temporalSt.badgeText : temporal.media_id ? "Regenerate" : "Generate",
    onClick: triggerTemporalStyleGenerate,
  });

  const canShareVisualVideo =
    visual.media_kind === "video" && Boolean(visual.media_id) && !temporal.shared_with_visual;

  const temporalOptionsDrawer = el(
    "details",
    { className: "style-more-toggle" },
    el("summary", { text: "Options" }),
    el(
      "div",
      { className: "style-more-body btn-row" },
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-xs",
        text: "Use 1 video for Visual & Motion",
        onClick: () => sharedVideoInp.click(),
      }),
      canShareVisualVideo
        ? el("button", {
            type: "button",
            className: "btn btn-ghost btn-xs",
            text: "Match Visual Video",
            onClick: async () => {
              await apiPost(`/api/projects/${project.id}/styles/update`, {
                temporal_use_visual_video: true,
              });
              await refreshWorkspace();
            },
          })
        : null
    )
  );

  const temporalCard = el(
    "div",
    { className: "panel style-card" },
    el(
      "div",
      { className: "style-card-header" },
      el(
        "div",
        { className: "title-with-info" },
        el("h3", { className: "style-card-title", text: "Motion" }),
        infoIcon(() => {
          const m = activeModels();
          const hasUploaded = temporal.source_type === "video" && Boolean(temporal.media_id);
          return {
            title: "Motion & Pacing • Temporal Style",
            stageLabel: "Step 2 of 5 • Temporal DNA",
            summary:
              temporal.suggestion_note
                ? `Story match: ${temporal.suggestion_note} — governs camera trajectory, pacing, and single-take motion cadence.`
                : "Governs how the camera moves and how motion flows across time—separate from still visual look.",
            models: [
              { role: "Motion Prompt Authoring", model: m.planner, detail: "Matches camera trajectory and cadence to your story genre and playbook." },
              { role: "Motion Preview Video", model: m.video, detail: "Renders a 4s single-take motion study anchored to your Visual keyframe." },
              { role: "Temporal Video Analyzer", model: m.vision_qa, detail: "Extracts transferable motion DNA from uploaded reference videos." },
            ],
            skillIds: hasUploaded
              ? ["story-style-inspiration", "omni-cinematic-direction", "camera-direction", "reference-analyzer", "causal-physics-world-lock"]
              : ["story-style-inspiration", "omni-cinematic-direction", "camera-direction", "causal-physics-world-lock"],
            playbookId: project.pacing_template,
            facts: [
              ["Source", temporal.shared_with_visual ? "Shared reference video" : temporal.source_type || "prompt"],
              ["Video Reference", temporal.use_video_reference && temporal.media_id ? `Active (${temporal.duration_sec || 4}s)` : "Prompt-guided"],
              ["Extracted Motion DNA", temporal.analysis && temporal.analysis.motion_summary ? temporal.analysis.motion_summary : "None (prompt-driven)"],
            ],
            promptLabel: "Inspect Active Motion Prompt",
            promptText: temporalPromptInp.value.trim() || temporal.prompt || "",
            secondaryPromptLabel: "Inspect Compiled 4-Part Prompt Sent to Gemini Omni",
            secondaryPromptText: temporal.compiled_prompt || "",
          };
        })
      ),
      el("span", { className: temporalBadgeCls, text: temporalTag })
    ),
    temporalFrame,
    temporal.analysis && temporal.analysis.motion_summary
      ? el("div", { className: "style-dna-note", text: temporal.analysis.motion_summary })
      : null,
    temporalPromptTools,
    temporalPromptInp,
    el(
      "div",
      { className: "row-between" },
      el(
        "div",
        { className: "btn-row" },
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: "Upload",
          title: "Upload reference motion video",
          onClick: () => temporalVideoInp.click(),
        }),
        temporal.media_id
          ? el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              text: "Clear",
              onClick: async () => {
                await apiPost(`/api/projects/${project.id}/styles/update`, { clear_temporal_media: true });
                await refreshWorkspace();
              },
            })
          : null
      ),
      temporalGenBtn
    ),
    temporalOptionsDrawer
  );

  // ---- 3. Audio Style Card ----
  const voices = (state.session && state.session.narrator_voices) || getVoiceCatalog().map((v) => v.name);
  const currentVoice = audio.voice || project.narrator_voice || "Charon";
  const suggestedVoice =
    audio.suggested_voice ||
    (project.style_guide && project.style_guide.suggested_narrator_voice) ||
    "";
  const voiceSel = el(
    "select",
    {
      className: "pill-select style-voice-select",
      title: suggestedVoice
        ? `Narrator voice (Story-recommended: ${suggestedVoice} • ${voices.length} studio voices)`
        : `Narrator voice (${voices.length} studio voices)`,
      onChange: async () => {
        try {
          await apiPost(`/api/projects/${project.id}/styles/update`, {
            narrator_voice: voiceSel.value,
          });
          await refreshWorkspace();
        } catch (err) {
          showToast(err.message, true);
        }
      },
    },
    ...voices.map((v) => {
      const opt = el("option", { value: v, text: `Voice: ${formatVoiceOptionLabel(v, suggestedVoice)}` });
      if (v === currentVoice) opt.selected = true;
      return opt;
    })
  );

  const browseVoicesBtn = el("button", {
    type: "button",
    className: "btn btn-ghost btn-xs",
    text: `Browse ${voices.length} Voices`,
    title: "Open 30-Voice Studio to search, preview, and customize narrator performance",
    onClick: () => {
      const scenesList = (state.workspace && state.workspace.scenes) || [];
      const sampleLine =
        (scenesList[0] && scenesList[0].narration_text) ||
        project.premise ||
        "Hi there! We're introducing a new feature where I can read this aloud, in a natural, human-like voice.";
      openVoiceStudioModal({
        projectId: project.id,
        catalog: getVoiceCatalog(),
        currentVoice,
        suggestedVoice,
        performanceStyle: audioPromptInp.value.trim() || audio.prompt || "",
        sampleDialogue: sampleLine.slice(0, 220),
        previewMediaId: audio.media_id || null,
        showVoiceNameField: false,
        primaryActionLabel: "Use Narrator Voice",
        title: `Select Narrator Voice (${voices.length} Gemini TTS Voices)`,
        onSave: async ({ base_voice, performance_style }) => {
          await apiPost(`/api/projects/${project.id}/styles/update`, {
            narrator_voice: base_voice,
            audio_prompt: performance_style || audioPromptInp.value.trim() || audio.prompt,
          });
          showToast(`Narrator voice updated to ${base_voice}.`);
          await refreshWorkspace();
        },
      });
    },
  });

  const audioSt = getStyleMediaStatus("audio", Boolean(audio.media_id), true);
  const audioTag =
    audioSt.isBusy || audioSt.state === "failed"
      ? audioSt.badgeText
      : audio.source_type === "audio" && audio.media_id
      ? "Audio"
      : audio.media_id
      ? `v${audio.version || 1}`
      : currentVoice;
  const audioBadgeCls =
    audioSt.isBusy || audioSt.state === "failed"
      ? audioSt.badgeClass
      : audio.media_id
      ? "badge badge-pass"
      : "badge badge-muted";

  async function triggerAudioStyleGenerate() {
    if (audioSt.isBusy) return;
    const prompt = audioPromptInp.value.trim();
    if (prompt.length < 3) {
      showToast("Enter an audio style prompt first.", true);
      return;
    }
    ensureEventsConnected(project.id);
    state.generatingStyleTargets.add("audio");
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/styles/generate`, {
        target: "audio",
        prompt,
        narrator_voice: voiceSel.value,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast("Generating Audio Style preview...");
    } catch (err) {
      state.generatingStyleTargets.delete("audio");
      renderWorkspace();
      showToast(err.message, true);
    }
  }

  const audioFrameCls = [
    "style-audio-compact",
    audioSt.state === "running"
      ? "media-state-running"
      : audioSt.state === "queued"
      ? "media-state-queued"
      : audioSt.state === "failed"
      ? "media-state-failed"
      : "",
  ]
    .filter(Boolean)
    .join(" ");

  const audioFrame = el(
    "div",
    { className: audioFrameCls },
    el("div", { className: "style-voice-row" }, voiceSel, browseVoicesBtn),
    audioSt.isBusy || audioSt.state === "failed"
      ? buildMediaStatusBlock({
          state: audioSt.state,
          pillText: audioSt.badgeText,
          title: audioSt.state === "failed" ? "Voice audition failed" : audioSt.title,
          subtitle: audioSt.subtitle,
          actionLabel: audioSt.state === "failed" ? "Retry" : "",
          onAction: audioSt.state === "failed" ? triggerAudioStyleGenerate : null,
          compact: true,
        })
      : audio.media_id
      ? el("audio", {
          src: `/api/media/${audio.media_id}?v=${audio.version || 1}`,
          controls: "true",
          preload: "metadata",
        })
      : el("div", {
          className: "style-audio-empty-hint",
          text: "Click Audition below to hear this voice.",
        })
  );

  const audioGenBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-sm",
    disabled: audioSt.isBusy,
    text: audioSt.isBusy ? audioSt.badgeText : audio.media_id ? "Re-audition" : "Audition",
    onClick: triggerAudioStyleGenerate,
  });

  const narrationMode = audio.narration_mode === "native_omni" ? "native_omni" : "separate_tts";
  async function setNarrationMode(nextMode) {
    if (nextMode === narrationMode) return;
    try {
      await apiPost(`/api/projects/${project.id}/styles/update`, { narration_mode: nextMode });
      await refreshWorkspace();
      showToast(
        nextMode === "separate_tts"
          ? "Using Separate Studio TTS for off-screen narration."
          : "Using Native Omni video audio for off-screen narration."
      );
    } catch (err) {
      showToast(err.message || "Could not switch narration mode.", true);
    }
  }

  const audioOptionsDrawer = el(
    "details",
    { className: "style-more-toggle" },
    el("summary", {
      text: `Options • ${narrationMode === "separate_tts" ? "Separate Studio TTS" : "Native Omni VO"}`,
    }),
    el(
      "div",
      { className: "style-more-body stack-col-8" },
      el(
        "div",
        { className: "segmented-toggle" },
        el("button", {
          type: "button",
          className: narrationMode === "separate_tts" ? "seg-btn active" : "seg-btn",
          text: "Separate TTS (Recommended)",
          onClick: () => setNarrationMode("separate_tts"),
        }),
        el("button", {
          type: "button",
          className: narrationMode === "native_omni" ? "seg-btn active" : "seg-btn",
          text: "Native Omni Audio",
          onClick: () => setNarrationMode("native_omni"),
        })
      )
    )
  );

  const audioCard = el(
    "div",
    { className: "panel style-card" },
    el(
      "div",
      { className: "style-card-header" },
      el(
        "div",
        { className: "title-with-info" },
        el("h3", { className: "style-card-title", text: "Narrator" }),
        infoIcon(() => {
          const m = activeModels();
          return {
            title: "Narrator Voice & Hybrid Audio Split",
            stageLabel: "Step 2 of 5 • Off-Screen Narrator (Bus 2)",
            summary:
              audio.suggestion_note
                ? `Voice cast: ${audio.suggestion_note} — locked Separate Studio TTS for off-screen narration (Bus 2), native Gemini Omni for on-screen character dialogue (Bus 1).`
                : "Casts the studio off-screen narrator across 30 Gemini voices with SpeechMetadata emotion control (auto-fallback to gemini-2.5-pro-tts). On-screen characters speak via Gemini Omni.",
            models: [
              { role: "Voice Casting & Delivery Direction", model: m.planner, detail: "Selects from all 30 Gemini TTS voices." },
              { role: "Narrator Voice Synthesis", model: m.tts, detail: "3.8-gen Studio TTS with native SpeechMetadata emotion control & automatic gemini-2.5-pro-tts fallback." },
            ],
            skillIds: ["narrator-voice-casting", "spoken-dialogue-performance", "voice-dialogue-and-narration", "music-lipsync-timing"],
            playbookId: project.pacing_template,
            facts: [
              ["Active Voice", currentVoice],
              ["Narration Track", narrationMode === "separate_tts" ? "Separate Studio TTS" : "Native Omni Video Audio"],
              ["Story-Suggested Voice", suggestedVoice || currentVoice],
              ["Audio Preview", audio.media_id ? `v${audio.version || 1} (${audio.duration_sec ? `${audio.duration_sec.toFixed(1)}s` : "ready"})` : "Not auditioned yet"],
            ],
            promptLabel: "Inspect Narrator Delivery Direction",
            promptText: audioPromptInp.value.trim() || audio.prompt || "",
          };
        })
      ),
      el("span", { className: audioBadgeCls, text: audioTag })
    ),
    audioFrame,
    audioPromptTools,
    audioPromptInp,
    el(
      "div",
      { className: "row-between" },
      el(
        "div",
        { className: "btn-row" },
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: "Upload",
          title: "Upload reference audio clip",
          onClick: () => audioFileInp.click(),
        }),
        audio.media_id
          ? el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              text: "Clear",
              onClick: async () => {
                await apiPost(`/api/projects/${project.id}/styles/update`, { clear_audio_media: true });
                await refreshWorkspace();
              },
            })
          : null
      ),
      audioGenBtn
    ),
    audioOptionsDrawer
  );

  // ---- 4. Music Score Card (Lyria 3) ----
  const musicEnabled = music.enabled !== false;
  const musicInstrumental = music.instrumental !== false;
  const musicTier = music.model_tier === "clip" ? "clip" : "pro";
  const musicUseStyleRef = music.use_style_key_ref !== false;
  const musicSt = getStyleMediaStatus("music", Boolean(music.media_id), true);
  const musicTag =
    !musicEnabled
      ? "Off"
      : musicSt.isBusy || musicSt.state === "failed"
      ? musicSt.badgeText
      : music.source_type === "upload" && music.media_id
      ? `Uploaded${music.duration_sec ? ` • ${Number(music.duration_sec).toFixed(0)}s` : ""}`
      : music.media_id
      ? `v${music.version || 1}${music.duration_sec ? ` • ${Number(music.duration_sec).toFixed(0)}s` : ""}`
      : "Optional";
  const musicBadgeCls =
    !musicEnabled
      ? "badge badge-muted"
      : musicSt.isBusy || musicSt.state === "failed"
      ? musicSt.badgeClass
      : music.media_id
      ? "badge badge-music"
      : "badge badge-muted";

  async function updateMusicConfig(patch, toastMsg = "") {
    try {
      await apiPost(`/api/projects/${project.id}/styles/update`, patch);
      if (toastMsg) showToast(toastMsg);
      await refreshWorkspace();
    } catch (err) {
      showToast(err.message || "Could not update music settings.", true);
    }
  }

  async function triggerMusicStyleGenerate() {
    if (musicSt.isBusy) return;
    const prompt = musicPromptInp.value.trim();
    if (prompt.length < 3) {
      showToast("Enter a music score prompt first.", true);
      return;
    }
    ensureEventsConnected(project.id);
    state.generatingStyleTargets.add("music");
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/styles/generate`, {
        target: "music",
        prompt,
        music_instrumental: musicInstrumental,
        music_model_tier: musicTier,
        music_use_style_key_ref: musicUseStyleRef,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast(
        musicTier === "clip"
          ? "Composing 30s Lyria music score..."
          : "Composing full continuous Lyria 3 Pro film score..."
      );
    } catch (err) {
      state.generatingStyleTargets.delete("music");
      renderWorkspace();
      showToast(err.message || "Failed to generate music score.", true);
    }
  }

  const musicGenBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-sm",
    disabled: musicSt.isBusy || !musicEnabled,
    text: musicSt.isBusy ? musicSt.badgeText : music.media_id ? "Regenerate" : "Generate Score",
    onClick: triggerMusicStyleGenerate,
  });

  const musicStyleRefChk = el("input", {
    type: "checkbox",
    checked: musicUseStyleRef,
    onChange: () => updateMusicConfig({ music_use_style_key_ref: musicStyleRefChk.checked }),
  });

  const musicStageCls = [
    "style-audio-compact",
    musicSt.state === "running"
      ? "media-state-running"
      : musicSt.state === "queued"
      ? "media-state-queued"
      : musicSt.state === "failed"
      ? "media-state-failed"
      : "",
  ]
    .filter(Boolean)
    .join(" ");

  const musicPlayerStage = el(
    "div",
    { className: musicStageCls },
    el(
      "div",
      { className: "row-between" },
      el(
        "div",
        { className: "segmented-toggle" },
        el("button", {
          type: "button",
          className: musicInstrumental ? "seg-btn active" : "seg-btn",
          text: "Instrumental",
          onClick: () => {
            if (!musicInstrumental) updateMusicConfig({ music_instrumental: true });
          },
        }),
        el("button", {
          type: "button",
          className: !musicInstrumental ? "seg-btn active" : "seg-btn",
          text: "Vocals",
          onClick: () => {
            if (musicInstrumental) updateMusicConfig({ music_instrumental: false });
          },
        })
      ),
      el("button", {
        type: "button",
        className: musicEnabled ? "btn btn-ghost btn-xs" : "btn btn-secondary btn-xs",
        text: musicEnabled ? "On" : "Off",
        title: musicEnabled ? "Disable continuous film score" : "Enable continuous film score",
        onClick: () =>
          updateMusicConfig(
            { music_enabled: !musicEnabled },
            !musicEnabled ? "Film score enabled." : "Film score off (per-scene cues still available in Step 4)."
          ),
      })
    ),
    musicSt.isBusy || musicSt.state === "failed"
      ? buildMediaStatusBlock({
          state: musicSt.state,
          pillText: musicSt.badgeText,
          title: musicSt.state === "failed" ? "Music score failed" : "Composing score…",
          subtitle: musicSt.subtitle,
          actionLabel: musicSt.state === "failed" ? "Retry" : "",
          onAction: musicSt.state === "failed" ? triggerMusicStyleGenerate : null,
          compact: true,
        })
      : music.media_id
      ? el("audio", {
          src: `/api/media/${music.media_id}?v=${music.version || 1}`,
          controls: "true",
          preload: "metadata",
        })
      : el("div", {
          className: "style-audio-empty-hint",
          text: "Optional continuous score — ducks under speech, swells on Music + Action clips.",
        })
  );

  const musicOptionsDrawer = el(
    "details",
    { className: "style-more-toggle" },
    el("summary", {
      text: `Options • ${musicTier === "clip" ? "Fast 30s Clip" : "Full Score (Pro)"}${
        musicUseStyleRef ? " • Style Key Mood" : ""
      }`,
    }),
    el(
      "div",
      { className: "style-more-body stack-col-8" },
      el(
        "div",
        { className: "segmented-toggle" },
        el("button", {
          type: "button",
          className: musicTier === "pro" ? "seg-btn active" : "seg-btn",
          text: "Full Score (Pro)",
          onClick: () => {
            if (musicTier !== "pro") updateMusicConfig({ music_model_tier: "pro" });
          },
        }),
        el("button", {
          type: "button",
          className: musicTier === "clip" ? "seg-btn active" : "seg-btn",
          text: "Fast 30s Clip",
          onClick: () => {
            if (musicTier !== "clip") updateMusicConfig({ music_model_tier: "clip" });
          },
        })
      ),
      el(
        "label",
        { className: "checkbox-row" },
        musicStyleRefChk,
        "Match mood to Visual Style Key"
      ),
      music.lyrics_or_structure
        ? el("pre", { className: "source-script-pre", text: music.lyrics_or_structure })
        : null
    )
  );

  const musicCard = el(
    "div",
    { className: musicEnabled ? "panel style-card style-music-card" : "panel style-card style-music-card is-disabled" },
    el(
      "div",
      { className: "style-card-header" },
      el(
        "div",
        { className: "title-with-info" },
        el("h3", { className: "style-card-title", text: "Music" }),
        infoIcon(() => {
          const m = activeModels();
          return {
            title: "Lyria 3 Music Score • 3-Bus Multi-Stem Audio",
            stageLabel: "Step 2 of 5 • Continuous Film Score",
            summary:
              music.suggestion_note
                ? `Score match: ${music.suggestion_note} — stored as Bus 3 (separate from dialogue & narrator) so you can mix & match scenes without re-rendering video.`
                : "Composes an independent musical score stem via Vertex AI Lyria 3 (lyria-3-pro-preview / lyria-3-clip-preview) stored separately from video dialogue (Bus 1) and narrator voiceover (Bus 2).",
            models: [
              { role: "Full-Length Film Score", model: m.music, detail: "Generates cohesive full-length 44.1 kHz MP3 score." },
              { role: "Fast 30s Cue Preview", model: "lyria-3-clip-preview", detail: "Quick 30s musical cue ideal for fast iteration or per-scene overrides." },
            ],
            skillIds: ["lyria-music-scoring", "story-style-inspiration", "music-lipsync-timing"],
            playbookId: project.pacing_template,
            facts: [
              ["Score Status", musicEnabled ? (music.media_id ? `Ready (${music.duration_sec ? `${Number(music.duration_sec).toFixed(1)}s` : "active"})` : "Enabled (optional)") : "Off"],
              ["Vocal Mode", musicInstrumental ? "Instrumental Only (Default)" : "Vocals Allowed"],
              ["Lyria Tier", musicTier === "clip" ? "Fast 30s Clip" : `Pro Full Score (${m.music})`],
            ],
          };
        })
      ),
      el("span", { className: musicBadgeCls, text: musicTag })
    ),
    musicPlayerStage,
    musicPromptTools,
    musicPromptInp,
    el(
      "div",
      { className: "row-between" },
      el(
        "div",
        { className: "btn-row" },
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: "Upload",
          title: "Upload custom MP3 / WAV / M4A music track",
          onClick: () => musicFileInp.click(),
        }),
        music.media_id
          ? el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              text: "Clear",
              onClick: () => updateMusicConfig({ clear_music_media: true }, "Cleared film score track."),
            })
          : null
      ),
      musicGenBtn
    ),
    musicOptionsDrawer
  );

  const hasExistingStylePrompts = Boolean(
    (visual.prompt || "").trim() || (temporal.prompt || "").trim() || (audio.prompt || "").trim()
  );
  const suggestStylesBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-sm",
    text: hasExistingStylePrompts ? "↻ Refresh Prompts" : "Suggest from Story",
    title: "Generate fresh Visual, Motion, Voice, and Music prompts for this story",
    onClick: async () => {
      suggestStylesBtn.disabled = true;
      suggestStylesBtn.textContent = "Refreshing…";
      try {
        const res = await apiPost(`/api/projects/${project.id}/styles/suggest`, {
          target: "all",
          different_angle: hasExistingStylePrompts,
        });
        showToast((res && res.message) || "Refreshed story-matched styles.");
        await refreshWorkspace();
      } catch (err) {
        showToast(err.message || "Could not suggest styles.", true);
        suggestStylesBtn.disabled = false;
        suggestStylesBtn.textContent = hasExistingStylePrompts ? "↻ Refresh Prompts" : "Suggest from Story";
      }
    },
  });

  const hasCast = (state.workspace.assets || []).some((a) => a.kind !== "style_key");
  const continueBtn = el("button", {
    type: "button",
    className: "btn btn-primary",
    text: hasCast ? "Continue →" : "Save Styles",
    onClick: async () => {
      try {
        await apiPost(`/api/projects/${project.id}/styles/update`, {
          visual_prompt: visualPromptInp.value.trim(),
          temporal_prompt: temporalPromptInp.value.trim(),
          audio_prompt: audioPromptInp.value.trim(),
          music_prompt: musicPromptInp.value.trim(),
          narrator_voice: voiceSel.value,
          lock_styles: true,
        });
        if (hasCast) {
          state.activeStage = "stage3";
        } else {
          showToast("Styles saved.");
        }
        await refreshWorkspace();
      } catch (err) {
        showToast(err.message, true);
      }
    },
  });

  return el(
    "div",
    { className: "styles-stage" },
    sharedVideoInp,
    visualFileInp,
    temporalVideoInp,
    audioFileInp,
    musicFileInp,
    el(
      "div",
      { className: "stage-header" },
      el(
        "div",
        {},
        el("p", { className: "stage-eyebrow", text: "Step 2 of 5 • Style" }),
        el(
          "div",
          { className: "title-with-info" },
          el("h2", { className: "stage-title", text: "Style" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Step 2 • Style Studio Overview",
              stageLabel: "Step 2 of 5 • Visual, Motion, Voice & Music",
              summary:
                "Lock your film's Visual look, Motion cadence, Narrator Voice, and optional Lyria Music Score before generating Cast, Sets, or Scenes.",
              models: [
                { role: "Prompt & Ref DNA Director", model: m.planner, detail: "Writes story-matched prompts and analyzes uploaded references." },
                { role: "Visual Style Key", model: m.image, detail: "Renders the Master Style Key image." },
                { role: "Motion Preview", model: m.video, detail: "Renders an optional 4s motion preview." },
                { role: "Voice Audition", model: m.tts, detail: "Auditions the locked studio narrator voice." },
                { role: "Film Music Score", model: m.music, detail: "Composes a separate stereo music stem (Bus 3)." },
              ],
              skillIds: ["story-style-inspiration", "narrator-voice-casting", "lyria-music-scoring", "reference-analyzer", "omni-cinematic-direction", "rai-safe-prompt-craft"],
              playbookId: project.pacing_template,
            };
          })
        )
      ),
      el("div", { className: "btn-row" }, suggestStylesBtn, continueBtn)
    ),
    el("div", { className: "style-cards-grid" }, visualCard, temporalCard, audioCard, musicCard)
  );
}

// ==================== STAGE 3: CAST, PROPS & SETS (CATEGORIZED GALLERY) ====================

function buildAssetSceneUsageMap(scenes) {
  const usage = new Map();
  for (const sc of scenes || []) {
    for (const aid of sc.asset_ids || []) {
      if (!usage.has(aid)) usage.set(aid, []);
      usage.get(aid).push(sc.scene_index);
    }
  }
  return usage;
}

function assetHasGeneratedMedia(asset) {
  if (!asset) return false;
  if (asset.kind === "character") {
    const cp = asset.character_profile && typeof asset.character_profile === "object" ? asset.character_profile : {};
    return Boolean(cp.portrait_media_id || asset.media_id);
  }
  return Boolean(asset.media_id);
}

function assetHasFullMedia(asset) {
  if (!asset) return false;
  if (asset.kind === "character") {
    const cp = asset.character_profile && typeof asset.character_profile === "object" ? asset.character_profile : {};
    return Boolean((cp.portrait_media_id || asset.media_id) && cp.full_body_media_id);
  }
  return Boolean(asset.media_id);
}

function assetNeedsRestyle(asset) {
  if (!asset || !assetHasGeneratedMedia(asset) || asset.approved) return false;
  const qaStatus = asset.qa_status || "pending";
  if (qaStatus === "pending") return true;
  if (asset.kind === "character") {
    const cp = asset.character_profile && typeof asset.character_profile === "object" ? asset.character_profile : {};
    if (cp.full_body_media_id && (cp.full_body_qa_status || "pending") === "pending") return true;
  }
  return false;
}

function assetHasQaFlag(asset) {
  if (!asset) return false;
  const qaStatus = asset.qa_status || "pending";
  if (qaStatus === "fail" || qaStatus === "warn") return true;
  if (asset.kind === "character") {
    const cp = asset.character_profile && typeof asset.character_profile === "object" ? asset.character_profile : {};
    const fbQa = cp.full_body_media_id ? (cp.full_body_qa_status || "pending") : "pass";
    if (fbQa === "fail" || fbQa === "warn") return true;
  }
  return false;
}

function assetIsReady(asset) {
  if (!asset || !asset.approved || asset.qa_status !== "pass") return false;
  if (asset.kind === "character") {
    const cp = asset.character_profile && typeof asset.character_profile === "object" ? asset.character_profile : {};
    if (cp.full_body_media_id && cp.full_body_qa_status && cp.full_body_qa_status !== "pass") {
      return false;
    }
  }
  return true;
}

function assetCanBeApproved(asset) {
  if (!asset || asset.kind === "style_key") return false;
  return assetHasGeneratedMedia(asset) && !assetIsReady(asset);
}

function assetNeedsAttention(asset) {
  return assetHasQaFlag(asset) || assetNeedsRestyle(asset);
}

const MULTI_VIEW_SUFFIX_RE = /\s*\(([^)]{1,32})\)\s*$/;
const UNPAREN_VIEW_SUFFIX_RE = /\s+(Exterior|Interior|Closed|Open|Front|Back|Rear|Wide|Detail|Cockpit|Cabin)$/i;
const LEGACY_VIEW_LABEL_RE = /^(?:exterior|interior|closed|open|front|back|rear|wide|detail|cockpit|cabin|inside|outside|view\s*\d+)$/i;

function extractViewLabelFromAsset(asset, fallbackIdx = 1) {
  const vg = (asset && asset.view_group && typeof asset.view_group === "object") ? asset.view_group : {};
  if (vg.view_label) return String(vg.view_label);
  const rawName = String((asset && asset.name) || "").trim();
  const m = MULTI_VIEW_SUFFIX_RE.exec(rawName);
  if (m && m[1]) return m[1].trim();
  const m2 = UNPAREN_VIEW_SUFFIX_RE.exec(rawName);
  if (m2 && m2[1]) return m2[1].trim();
  return `View ${fallbackIdx}`;
}

function groupStage3Assets(allAssets) {
  const buckets = new Map();
  for (const cat of ASSET_CATEGORIES) {
    buckets.set(cat.kind, []);
  }
  const otherEntries = [];

  // 1. Collect explicit view_group.group_id siblings + legacy "(Exterior)"/"(Interior)" or "Exterior"/"Interior" sibling pairs
  const byGroupKey = new Map();
  const keyOrder = [];
  const legacyBuckets = new Map();

  for (const a of allAssets) {
    if (a.kind === "character") continue;
    const vg = (a.view_group && typeof a.view_group === "object") ? a.view_group : {};
    if (vg.group_id) {
      const gKey = `id:${vg.group_id}`;
      if (!byGroupKey.has(gKey)) {
        byGroupKey.set(gKey, []);
        keyOrder.push(gKey);
      }
      byGroupKey.get(gKey).push(a);
    } else {
      const rawName = String(a.name || "").trim();
      let base = "";
      const m = MULTI_VIEW_SUFFIX_RE.exec(rawName);
      if (m && LEGACY_VIEW_LABEL_RE.test(m[1].trim())) {
        base = rawName.replace(MULTI_VIEW_SUFFIX_RE, "").trim();
      } else {
        const m2 = UNPAREN_VIEW_SUFFIX_RE.exec(rawName);
        if (m2) {
          base = rawName.replace(UNPAREN_VIEW_SUFFIX_RE, "").trim();
        }
      }
      if (base) {
        const lKey = `legacy:${base.toLowerCase()}`;
        if (!legacyBuckets.has(lKey)) legacyBuckets.set(lKey, { base, items: [] });
        legacyBuckets.get(lKey).items.push(a);
      }
    }
  }

  const groupedAssetIds = new Set();
  const groupForFirstId = new Map();

  for (const gKey of keyOrder) {
    const items = byGroupKey.get(gKey) || [];
    if (items.length >= 2) {
      items.sort((a, b) => {
        const oa = Number((a.view_group && a.view_group.view_order) || 99);
        const ob = Number((b.view_group && b.view_group.view_order) || 99);
        return oa - ob;
      });
      const vg0 = items[0].view_group || {};
      const entry = {
        type: "group",
        groupId: String(vg0.group_id || gKey),
        groupName: String(vg0.group_name || String(items[0].name || "").replace(MULTI_VIEW_SUFFIX_RE, "").trim() || items[0].name),
        groupKind: vg0.group_kind === "location" || vg0.group_kind === "prop" ? vg0.group_kind : items[0].kind,
        rationale: String(vg0.rationale || "Grouped single-perspective views for the same subject."),
        views: items,
      };
      for (const it of items) groupedAssetIds.add(it.id);
      groupForFirstId.set(items[0].id, entry);
    }
  }

  for (const [lKey, info] of legacyBuckets.entries()) {
    if (info.items.length >= 2) {
      const entry = {
        type: "group",
        groupId: lKey,
        groupName: info.base,
        groupKind: info.items[0].kind === "location" ? "location" : "prop",
        rationale: "Grouped single-perspective views for the same subject.",
        views: info.items,
      };
      for (const it of info.items) groupedAssetIds.add(it.id);
      groupForFirstId.set(info.items[0].id, entry);
    }
  }

  // 2. Place entries into their category buckets preserving order
  for (const a of allAssets) {
    if (groupedAssetIds.has(a.id)) {
      const grp = groupForFirstId.get(a.id);
      if (grp) {
        if (buckets.has(grp.groupKind)) {
          buckets.get(grp.groupKind).push(grp);
        } else {
          otherEntries.push(grp);
        }
      }
      continue;
    }
    const single = { type: "single", asset: a };
    if (buckets.has(a.kind)) {
      buckets.get(a.kind).push(single);
    } else {
      otherEntries.push(single);
    }
  }

  return { buckets, otherEntries };
}

function stage3EntryNeedsAttention(entry) {
  if (entry.type === "group") {
    return entry.views.some(assetNeedsAttention);
  }
  return assetNeedsAttention(entry.asset);
}

function stage3EntryIsReady(entry) {
  if (entry.type === "group") {
    return entry.views.every(assetIsReady);
  }
  return assetIsReady(entry.asset);
}

function buildStage3CastView() {
  const { project, assets, scenes } = state.workspace;
  const canEdit = project.can_edit !== false;
  const styleCfg = state.workspace.style_config || project.style_config || {};
  const visual = styleCfg.visual || {};
  const allAssets = assets.filter((a) => a.kind !== "style_key");
  const sceneUsage = buildAssetSceneUsageMap(scenes);

  const anyGenerated = allAssets.some(assetHasGeneratedMedia);
  const allGenerated = allAssets.length > 0 && allAssets.every(assetHasFullMedia);
  const readyCount = allAssets.filter(assetIsReady).length;
  const flaggedCount = allAssets.filter(assetHasQaFlag).length;
  const restyleCount = allAssets.filter(assetNeedsRestyle).length;
  const attentionCount = allAssets.filter(assetNeedsAttention).length;
  const approvableCount = allAssets.filter(assetCanBeApproved).length;

  const assetStatuses = allAssets.map((a) => getAssetMediaStatus(a));
  const runningAssetCount = assetStatuses.filter((s) => s.state === "running").length;
  const queuedAssetCount = assetStatuses.filter((s) => s.state === "queued").length;
  const ungeneratedCount = assetStatuses.filter((s) => s.state === "action_needed" || s.state === "failed").length;
  const assetBatchJob = getActiveJobs().find((j) => j.job_type === "asset_batch");
  const isAssetBatchActive = Boolean(assetBatchJob) || state.generatingAssetBatch;
  const batchMeta = (assetBatchJob && assetBatchJob.meta && typeof assetBatchJob.meta === "object") ? assetBatchJob.meta : {};
  const batchDoneCount = Array.isArray(batchMeta.completed_ids) ? batchMeta.completed_ids.length : 0;
  const batchTotalCount = Number(batchMeta.total || 0);
  const batchBtnLabel =
    batchTotalCount > 0 ? `Generating Queue (${batchDoneCount}/${batchTotalCount})…` : "Generating Queue…";

  // Reset attention filter cleanly if all issues are resolved
  if (state.activeAssetCategory === "attention" && attentionCount === 0) {
    state.activeAssetCategory = "all";
  }

  async function triggerAssetBatch(force) {
    if (isAssetBatchActive) return;
    ensureEventsConnected(project.id);
    state.generatingAssetBatch = true;
    renderWorkspace();
    try {
      const res = await apiPost(
        `/api/projects/${project.id}/assets/generate-all`,
        force
          ? { force: true, image_quality: state.imageQuality }
          : { image_quality: state.imageQuality }
      );
      if (res && res.job) {
        registerStartedJob(res.job);
        showToast(res.job.message || "Queued Cast & Sets generation...");
      } else {
        state.generatingAssetBatch = false;
        renderWorkspace();
        showToast((res && res.message) || "All assets are already approved.");
      }
    } catch (err) {
      state.generatingAssetBatch = false;
      renderWorkspace();
      showToast(err.message || "Failed to start regeneration.", true);
    }
  }

  const primaryBtn = allGenerated && !isAssetBatchActive
    ? el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Continue →",
        title:
          approvableCount > 0 && canEdit
            ? "Keep current Cast & Sets as-is, mark step done, and continue to Scenes"
            : "Continue to Scenes",
        onClick: async (e) => {
          if (!canEdit) {
            state.activeStage = "stage4";
            renderAll();
            return;
          }
          const btn = e.currentTarget;
          btn.disabled = true;
          try {
            const res = await apiPost(`/api/projects/${project.id}/assets/approve`, {
              advance_to_scenes: true,
            });
            state.activeStage = "stage4";
            await refreshWorkspace();
            if (res && res.approved_count > 0) {
              showToast(
                `Kept ${res.approved_count} asset${res.approved_count === 1 ? "" : "s"} — Cast & Sets marked done.`
              );
            }
          } catch (err) {
            btn.disabled = false;
            showToast(err.message || "Could not complete Cast & Sets.", true);
          }
        },
      })
    : el("button", {
        type: "button",
        className: "btn btn-primary",
        disabled: isAssetBatchActive,
        text: isAssetBatchActive ? batchBtnLabel : "Generate All",
        onClick: () => triggerAssetBatch(false),
      });

  const visualThumbId =
    visual.keyframe_media_id || (visual.media_kind === "image" ? visual.media_id : null);
  const visualSummary =
    visual.source_type === "video" && visual.media_id
      ? "Matched to your Step 2 Visual Style reference video"
      : visual.source_type === "image" && visual.media_id
      ? "Matched to your Step 2 Visual Style reference image"
      : visual.prompt || "Matched to your Step 2 Visual Style";

  const styleAnchorChip = el(
    "button",
    {
      type: "button",
      className: "style-anchor-chip",
      title: `Step 2 Style: ${visualSummary}`,
      onClick: () => {
        state.activeStage = "stage2";
        renderAll();
      },
    },
    visualThumbId
      ? el("img", {
          className: "style-anchor-chip-thumb",
          src: `/api/media/${visualThumbId}?v=${visual.version || 1}`,
          alt: "Style Key",
        })
      : null,
    el("span", { text: visualThumbId ? "Style Key" : "Edit Style" })
  );

  // Bucket assets by category (grouping multi-view Props & Sets into unified cards like Cast cards!)
  const { buckets, otherEntries } = groupStage3Assets(allAssets);
  const allEntriesCount =
    Array.from(buckets.values()).reduce((sum, list) => sum + list.length, 0) + otherEntries.length;
  const attentionEntryCount =
    Array.from(buckets.values()).reduce((sum, list) => sum + list.filter(stage3EntryNeedsAttention).length, 0) +
    otherEntries.filter(stage3EntryNeedsAttention).length;

  // Category filter bar
  const filterTabs = [
    { id: "all", label: "All", count: allEntriesCount },
    ...ASSET_CATEGORIES.map((cat) => ({
      id: cat.kind,
      label: cat.shortLabel,
      count: (buckets.get(cat.kind) || []).length,
    })),
  ];
  if (attentionEntryCount > 0) {
    filterTabs.push({
      id: "attention",
      label: "Review",
      count: attentionEntryCount,
      warn: true,
    });
  }

  const keepAllBtn =
    approvableCount > 0 && canEdit && !isAssetBatchActive
      ? el("button", {
          type: "button",
          className: "btn btn-teal btn-sm",
          text: `✓ Keep All (${approvableCount})`,
          title: "Approve all generated assets as-is without regenerating",
          onClick: async (e) => {
            const btn = e.currentTarget;
            btn.disabled = true;
            try {
              const res = await apiPost(`/api/projects/${project.id}/assets/approve`, {
                advance_to_scenes: false,
              });
              await refreshWorkspace();
              const count = (res && res.approved_count) || approvableCount;
              showToast(`Kept ${count} asset${count === 1 ? "" : "s"} — Cast & Sets ready.`);
            } catch (err) {
              btn.disabled = false;
              showToast(err.message || "Could not approve assets.", true);
            }
          },
        })
      : null;

  const filterBar = el(
    "div",
    { className: "asset-toolbar" },
    el(
      "div",
      { className: "asset-filter-bar" },
      ...filterTabs.map((tab) => {
        const isActive = state.activeAssetCategory === tab.id;
        const cls = isActive
          ? "asset-filter-pill active"
          : tab.warn
          ? "asset-filter-pill warn"
          : "asset-filter-pill";
        return el(
          "button",
          {
            type: "button",
            className: cls,
            onClick: () => {
              state.activeAssetCategory = tab.id;
              renderWorkspace();
            },
          },
          el("span", { text: tab.label }),
          el("span", { className: "asset-filter-count", text: String(tab.count) })
        );
      })
    ),
    el("div", { className: "asset-toolbar-right" }, keepAllBtn, styleAnchorChip)
  );

  // Build categorized sections
  const sectionsWrap = el("div", { className: "asset-sections-stack" });
  const visibleCategories =
    state.activeAssetCategory === "all" || state.activeAssetCategory === "attention"
      ? ASSET_CATEGORIES
      : ASSET_CATEGORIES.filter((c) => c.kind === state.activeAssetCategory);

  for (const cat of visibleCategories) {
    const rawItems = buckets.get(cat.kind) || [];
    const items =
      state.activeAssetCategory === "attention" ? rawItems.filter(stage3EntryNeedsAttention) : rawItems;

    if (state.activeAssetCategory === "attention" && items.length === 0) {
      continue;
    }

    const catReady = rawItems.filter(stage3EntryIsReady).length;
    const sectionHeader = el(
      "div",
      { className: "asset-section-header" },
      el(
        "div",
        { className: "asset-section-heading" },
        el("h3", { className: "asset-section-title", text: cat.title }),
        rawItems.length > 0
          ? el("span", {
              className: catReady === rawItems.length ? "badge badge-pass" : "badge badge-muted",
              text: `${catReady}/${rawItems.length}`,
            })
          : null
      ),
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-sm",
        text: cat.addLabel,
        onClick: () => openAddAssetModal(project.id, cat.kind),
      })
    );

    const sectionEl = el("section", { className: "asset-category-section" }, sectionHeader);
    if (items.length > 0) {
      const hasMultiView = cat.kind === "character" || items.some((it) => it.type === "group");
      const gridCls = hasMultiView ? "asset-gallery asset-gallery-characters" : "asset-gallery";
      const grid = el("div", { className: gridCls });
      for (const entry of items) {
        if (entry.type === "group") {
          grid.appendChild(buildGroupedMultiViewAssetCard(project.id, entry, sceneUsage));
        } else {
          grid.appendChild(buildCleanAssetCard(project.id, entry.asset, sceneUsage.get(entry.asset.id) || []));
        }
      }
      sectionEl.appendChild(grid);
    } else {
      sectionEl.appendChild(el("div", { className: "asset-empty-row", text: cat.emptyText }));
    }
    sectionsWrap.appendChild(sectionEl);
  }

  if (otherEntries.length > 0 && (state.activeAssetCategory === "all" || state.activeAssetCategory === "attention")) {
    const filteredOther =
      state.activeAssetCategory === "attention" ? otherEntries.filter(stage3EntryNeedsAttention) : otherEntries;
    if (filteredOther.length > 0) {
      const grid = el("div", { className: "asset-gallery" });
      for (const entry of filteredOther) {
        if (entry.type === "group") {
          grid.appendChild(buildGroupedMultiViewAssetCard(project.id, entry, sceneUsage));
        } else {
          grid.appendChild(buildCleanAssetCard(project.id, entry.asset, sceneUsage.get(entry.asset.id) || []));
        }
      }
      sectionsWrap.appendChild(
        el(
          "section",
          { className: "asset-category-section" },
          el(
            "div",
            { className: "asset-section-header" },
            el(
              "div",
              { className: "asset-section-heading" },
              el("h3", { className: "asset-section-title", text: "Other Assets" }),
              el("span", { className: "badge badge-muted", text: String(filteredOther.length) })
            )
          ),
          grid
        )
      );
    }
  }

  const stageDescText =
    runningAssetCount > 0 || queuedAssetCount > 0
      ? `${runningAssetCount} generating, ${queuedAssetCount} queued (${readyCount}/${allAssets.length} ready)`
      : flaggedCount > 0
      ? `${readyCount}/${allAssets.length} ready • ${flaggedCount} need review`
      : restyleCount > 0
      ? `${readyCount}/${allAssets.length} ready • ${restyleCount} need restyle`
      : `${readyCount}/${allAssets.length} ready`;

  return el(
    "div",
    { className: "cast-stage" },
    el(
      "div",
      { className: "stage-header" },
      el(
        "div",
        {},
        el("p", { className: "stage-eyebrow", text: "Step 3 of 5" }),
        el(
          "div",
          { className: "title-with-info" },
          el("h2", { className: "stage-title", text: "Cast & Sets" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Step 3 • Style-Conditioned Asset Foundry & Vision QA",
              stageLabel: "Step 3 of 5 • Cast, Props & Sets",
              summary:
                "Generates consistent, single-perspective reference images for every character, prop, and location—anchored to your Step 2 Style Key and audited by Vision QA before Step 4 video rendering.",
              models: [
                { role: "Asset & Portrait Renderer", model: m.image, detail: "Generates clean single-view Cast, Prop, and Set images conditioned on your Step 2 Visual Style." },
                { role: "Character Voice (30 Voices)", model: m.tts, detail: "Synthesizes optional character voice auditions and acoustic voice profiles for dialogue scenes." },
                { role: "Optional 3s Motion Reel", model: m.video, detail: "Renders an optional 3s living character reference clip from Portrait & Full Body." },
                { role: "Automated Vision QA & View Split", model: m.vision_qa, detail: "Inspects each rendered asset for style lock, stray figures, text leaks, and multi-perspective cutaways." },
              ],
              skillIds: ["nano-banana-assets", "trademark-original-adaptation", "rai-safe-prompt-craft", "video-qa-continuity", "reference-analyzer"],
              playbookId: project.pacing_template,
              steps: [
                "Automatically analyzes props & sets before generating to proactively split multi-perspective subjects (e.g. Exterior + Interior, Closed + Open) into grouped single-view cards.",
                "Passes the Step 2 Visual Style keyframe + Visual DNA to lock lighting, texture, and palette across all assets.",
                "Characters render Image 1 (Portrait) first, then Image 2 (Full Body) anchored to Portrait for face consistency.",
                "Runs Gemini Vision QA automatically after render; click Edit or expand Prompts on any card to customize.",
              ],
              facts: [
                ["Total Assets", `${allAssets.length} (${readyCount} ready)`],
                ["Style Anchor", visualSummary],
                ["Vision QA Flagged", String(flaggedCount)],
                ["Awaiting Restyle", String(restyleCount)],
              ],
            };
          })
        ),
        el("p", {
          className: "stage-desc",
          text: stageDescText,
        })
      ),
      el(
        "div",
        { className: "btn-row" },
        buildImageSpeedToggle(),
        anyGenerated
          ? el("button", {
              type: "button",
              className: "btn btn-secondary",
              disabled: isAssetBatchActive,
              text: isAssetBatchActive ? batchBtnLabel : "Regen All",
              onClick: () => triggerAssetBatch(true),
            })
          : null,
        primaryBtn
      )
    ),
    filterBar,
    sectionsWrap
  );
}

function buildCleanAssetCard(projectId, asset, sceneNumbers = []) {
  const canEdit = !(state.workspace && state.workspace.project && state.workspace.project.can_edit === false);
  const qa = asset.qa_report || {};
  const qaStatus = asset.qa_status || "pending";
  const isCharacter = asset.kind === "character";
  const cprof = (asset.character_profile && typeof asset.character_profile === "object") ? asset.character_profile : {};
  const portraitMediaId = isCharacter ? (cprof.portrait_media_id || asset.media_id || null) : asset.media_id || null;
  const portraitVer = isCharacter ? (cprof.portrait_version || asset.version || 1) : (asset.version || 1);
  const fullBodyMediaId = isCharacter ? (cprof.full_body_media_id || null) : null;
  const fullBodyVer = isCharacter ? (cprof.full_body_version || 1) : 1;
  const fbQaStatus = isCharacter && fullBodyMediaId ? (cprof.full_body_qa_status || "pending") : "pass";
  const fbQa = isCharacter && cprof.full_body_qa_report && typeof cprof.full_body_qa_report === "object" ? cprof.full_body_qa_report : {};
  const portraitPromptVal = isCharacter ? (cprof.portrait_prompt || asset.visual_prompt || "") : (asset.visual_prompt || "");
  const fullBodyPromptVal = isCharacter ? (cprof.full_body_prompt || "") : "";
  const actingStyleVal = isCharacter ? (cprof.acting_style || "") : "";
  const actingRationaleVal = isCharacter ? (cprof.acting_rationale || "") : "";
  const charVideoId = isCharacter ? cprof.character_video_media_id || null : null;
  const charVoiceName = isCharacter ? (cprof.voice_name || cprof.base_voice || "") : "";
  const charBaseVoice = isCharacter ? (cprof.base_voice || "Achird") : "";
  const charPerf = isCharacter ? (cprof.performance_style || "") : "";
  const charPreviewId = isCharacter ? (cprof.voice_preview_media_id || null) : null;
  const charUseVidRef = cprof.use_video_reference !== false;

  const assetStatus = getAssetMediaStatus(asset);
  const isGenerating = assetStatus.state === "running";
  const isQueued = assetStatus.state === "queued";
  const isBusy = assetStatus.isBusy;

  const cardCls = isGenerating
    ? "asset-card is-running"
    : isQueued
    ? "asset-card is-queued"
    : assetStatus.state === "failed" || qaStatus === "fail" || fbQaStatus === "fail"
    ? "asset-card qa-fail"
    : assetStatus.state === "action_needed"
    ? "asset-card is-action"
    : assetIsReady(asset)
    ? "asset-card qa-pass"
    : "asset-card";

  // Hidden upload inputs (Character Portrait & Full Body, or single Prop/Set image)
  const portraitUploadInp = isCharacter
    ? el("input", { type: "file", accept: "image/png,image/jpeg,image/webp", className: "file-input-hidden" })
    : null;
  const fullBodyUploadInp = isCharacter
    ? el("input", { type: "file", accept: "image/png,image/jpeg,image/webp", className: "file-input-hidden" })
    : null;
  const singleUploadInp = !isCharacter
    ? el("input", { type: "file", accept: "image/png,image/jpeg,image/webp", className: "file-input-hidden" })
    : null;

  async function handleCharViewUpload(inp, view) {
    const file = inp.files && inp.files[0];
    inp.value = "";
    if (!file) return;
    try {
      await apiUpload(`/api/projects/${projectId}/assets/${asset.id}/upload?view=${view}`, file);
      await refreshWorkspace();
      showToast(`Uploaded ${view === "full_body" ? "Full Body" : "Portrait"} for ${asset.name}.`);
    } catch (err) {
      showToast(err.message || "Upload failed.", true);
    }
  }
  if (portraitUploadInp) {
    portraitUploadInp.addEventListener("change", () => handleCharViewUpload(portraitUploadInp, "portrait"));
  }
  if (fullBodyUploadInp) {
    fullBodyUploadInp.addEventListener("change", () => handleCharViewUpload(fullBodyUploadInp, "full_body"));
  }
  if (singleUploadInp) {
    singleUploadInp.addEventListener("change", async () => {
      const file = singleUploadInp.files && singleUploadInp.files[0];
      singleUploadInp.value = "";
      if (!file) return;
      try {
        await apiUpload(`/api/projects/${projectId}/assets/${asset.id}/upload`, file);
        await refreshWorkspace();
        showToast(`Uploaded image for ${asset.name}.`);
      } catch (err) {
        showToast(err.message || "Upload failed.", true);
      }
    });
  }

  async function triggerSingleAssetGenerate(payload = {}) {
    if (isBusy) return;
    ensureEventsConnected(projectId);
    state.generatingAssetIds.add(asset.id);
    state.generatingAssetModes.set(asset.id, "single");
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate`, {
        ...payload,
        image_quality: state.imageQuality,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast(`Generating ${asset.name}...`);
    } catch (err) {
      state.generatingAssetIds.delete(asset.id);
      state.generatingAssetModes.delete(asset.id);
      renderWorkspace();
      showToast(err.message || `Failed to regenerate ${asset.name}.`, true);
    }
  }

  function renderCharSlotStatus(slotState, slotName) {
    if (slotState === "running") {
      return buildMediaStatusBlock({
        state: "running",
        pillText: "Generating…",
        subtitle: "No action needed",
        compact: true,
      });
    }
    if (slotState === "queued_after_portrait") {
      return buildMediaStatusBlock({
        state: "queued",
        pillText: "Queued",
        subtitle: "After Portrait",
        compact: true,
      });
    }
    if (slotState === "queued") {
      const qLabel =
        assetStatus.queuePos && assetStatus.queueTotal
          ? `Queued #${assetStatus.queuePos}/${assetStatus.queueTotal}`
          : "Queued";
      return buildMediaStatusBlock({
        state: "queued",
        pillText: qLabel,
        subtitle: "Waiting in queue",
        compact: true,
      });
    }
    if (slotState === "failed") {
      const errText = assetStatus.error ? String(assetStatus.error).slice(0, 110) : `Retry ${slotName}`;
      return buildMediaStatusBlock({
        state: "failed",
        pillText: "! Failed",
        subtitle: errText,
        compact: true,
      });
    }
    return el("span", { className: "asset-empty-label", text: `+ Upload ${slotName}` });
  }

  const cardSceneMeta =
    sceneNumbers.length === 1
      ? `Scene ${sceneNumbers[0]}`
      : sceneNumbers.length > 1
      ? `Scenes ${sceneNumbers.join(", ")}`
      : "";

  function openCharacterLightbox(targetView) {
    const slides = [];
    let targetIdx = 0;
    if (portraitMediaId) {
      if (targetView === "portrait") targetIdx = slides.length;
      slides.push({
        src: `/api/media/${portraitMediaId}?v=${portraitVer}`,
        title: `${asset.name} • Portrait`,
        viewLabel: "Portrait",
        subtitle: [cardSceneMeta, `v${portraitVer}`].filter(Boolean).join(" • "),
        badge: qaStatus === "pass" ? "✓ Ready" : qaStatus === "fail" ? "! Issue" : qaStatus === "warn" ? "! Review" : "",
        badgeClass: qaStatus === "pass" ? "badge badge-pass" : qaStatus === "fail" ? "badge badge-fail" : "badge badge-warn",
        prompt: portraitPromptVal,
        downloadUrl: `/api/media/${portraitMediaId}?download=1`,
      });
    }
    if (fullBodyMediaId) {
      if (targetView === "full_body") targetIdx = slides.length;
      const fbQa = cprof.full_body_qa_status || qaStatus;
      slides.push({
        src: `/api/media/${fullBodyMediaId}?v=${fullBodyVer}`,
        title: `${asset.name} • Full Body`,
        viewLabel: "Full Body",
        subtitle: [cardSceneMeta, `v${fullBodyVer}`].filter(Boolean).join(" • "),
        badge: fbQa === "pass" ? "✓ Ready" : fbQa === "fail" ? "! Issue" : fbQa === "warn" ? "! Review" : "",
        badgeClass: fbQa === "pass" ? "badge badge-pass" : fbQa === "fail" ? "badge badge-fail" : "badge badge-warn",
        prompt: fullBodyPromptVal,
        downloadUrl: `/api/media/${fullBodyMediaId}?download=1`,
      });
    }
    if (slides.length) openImageLightbox(slides, targetIdx);
  }

  let thumb;
  if (isCharacter) {
    const pBusy = assetStatus.portraitState === "running" || assetStatus.portraitState === "queued";
    const pSlotCls = [
      "char-view-slot",
      portraitMediaId ? (pBusy ? "" : "is-zoomable") : "char-view-empty",
      assetStatus.portraitState === "running"
        ? "media-state-running"
        : assetStatus.portraitState === "queued"
        ? "media-state-queued"
        : "",
    ]
      .filter(Boolean)
      .join(" ");
    const pSlot = el("div", {
      className: pSlotCls,
      title: portraitMediaId ? `Click to inspect ${asset.name} Portrait` : "",
      onClick: pBusy
        ? null
        : portraitMediaId
        ? () => openCharacterLightbox("portrait")
        : () => portraitUploadInp.click(),
    });
    pSlot.appendChild(el("span", { className: "char-media-pill", text: "Portrait" }));
    if (portraitMediaId) {
      pSlot.appendChild(
        el("img", {
          src: `/api/media/${portraitMediaId}?v=${portraitVer}`,
          alt: `${asset.name} Portrait`,
        })
      );
      if (pBusy) {
        pSlot.appendChild(
          buildMediaBusyOverlay({
            state: assetStatus.portraitState,
            label: assetStatus.portraitState === "queued" ? "Queued…" : "Generating…",
          })
        );
      }
    } else {
      pSlot.appendChild(renderCharSlotStatus(assetStatus.portraitState, "Portrait"));
    }

    const fbBusy =
      assetStatus.fullBodyState === "running" ||
      assetStatus.fullBodyState === "queued" ||
      assetStatus.fullBodyState === "queued_after_portrait";
    const fbSlotCls = [
      "char-view-slot",
      fullBodyMediaId ? (fbBusy ? "" : "is-zoomable") : "char-view-empty",
      assetStatus.fullBodyState === "running"
        ? "media-state-running"
        : fbBusy
        ? "media-state-queued"
        : "",
    ]
      .filter(Boolean)
      .join(" ");
    const fbSlot = el("div", {
      className: fbSlotCls,
      title: fullBodyMediaId ? `Click to inspect ${asset.name} Full Body` : "",
      onClick: fbBusy
        ? null
        : fullBodyMediaId
        ? () => openCharacterLightbox("full_body")
        : () => fullBodyUploadInp.click(),
    });
    fbSlot.appendChild(el("span", { className: "char-media-pill", text: "Full Body" }));
    if (fullBodyMediaId) {
      fbSlot.appendChild(
        el("img", {
          src: `/api/media/${fullBodyMediaId}?v=${fullBodyVer}`,
          alt: `${asset.name} Full Body`,
        })
      );
      if (fbBusy) {
        fbSlot.appendChild(
          buildMediaBusyOverlay({
            state: assetStatus.fullBodyState === "running" ? "running" : "queued",
            label: assetStatus.fullBodyState === "running" ? "Generating…" : "Queued…",
          })
        );
      }
    } else {
      fbSlot.appendChild(renderCharSlotStatus(assetStatus.fullBodyState, "Full Body"));
    }

    thumb = el("div", { className: "char-dual-grid" }, portraitUploadInp, fullBodyUploadInp, pSlot, fbSlot);
  } else {
    const thumbCls = [
      "asset-thumb",
      asset.media_id && !isBusy ? "is-zoomable" : "",
      isGenerating ? "media-state-running" : isQueued ? "media-state-queued" : "",
    ]
      .filter(Boolean)
      .join(" ");
    thumb = el(
      "div",
      {
        className: thumbCls,
        title: asset.media_id ? `Click to inspect ${asset.name}` : "",
        onClick:
          asset.media_id && !isBusy
            ? (e) => {
                if (e && e.target === singleUploadInp) return;
                openImageLightbox([
                  {
                    src: `/api/media/${asset.media_id}?v=${asset.version || 1}`,
                    title: asset.name,
                    subtitle: [cardSceneMeta, `v${asset.version || 1}`].filter(Boolean).join(" • "),
                    badge: qaStatus === "pass" ? "✓ Ready" : qaStatus === "fail" ? "! Issue" : qaStatus === "warn" ? "! Review" : "",
                    badgeClass:
                      qaStatus === "pass" ? "badge badge-pass" : qaStatus === "fail" ? "badge badge-fail" : "badge badge-warn",
                    prompt: asset.visual_prompt || asset.description || "",
                    downloadUrl: `/api/media/${asset.media_id}?download=1`,
                  },
                ]);
              }
            : null,
      },
      singleUploadInp
    );
    if (asset.media_id) {
      thumb.appendChild(
        el("img", {
          src: `/api/media/${asset.media_id}?v=${asset.version}`,
          alt: asset.name,
        })
      );
      if (isBusy) {
        thumb.appendChild(
          buildMediaBusyOverlay({
            state: assetStatus.state,
            label: isQueued
              ? assetStatus.queuePos && assetStatus.queueTotal
                ? `Queued (#${assetStatus.queuePos}/${assetStatus.queueTotal})`
                : "Queued…"
              : "Regenerating…",
            sublabel: "No action needed",
          })
        );
      }
    } else if (isGenerating) {
      thumb.appendChild(
        buildMediaStatusBlock({
          state: "running",
          pillText: "Generating…",
          subtitle: "No action needed",
          compact: true,
        })
      );
    } else if (isQueued) {
      const qLabel =
        assetStatus.queuePos && assetStatus.queueTotal
          ? `Queued #${assetStatus.queuePos}/${assetStatus.queueTotal}`
          : "Queued";
      thumb.appendChild(
        buildMediaStatusBlock({
          state: "queued",
          pillText: qLabel,
          subtitle: "Waiting in queue",
          compact: true,
        })
      );
    } else if (assetStatus.state === "failed") {
      thumb.appendChild(
        buildMediaStatusBlock({
          state: "failed",
          pillText: "! Failed",
          subtitle: assetStatus.error || "Click Retry to generate.",
          actionLabel: "Retry",
          onAction: () => triggerSingleAssetGenerate({}),
          compact: true,
        })
      );
    } else {
      thumb.appendChild(
        el("button", {
          type: "button",
          className: "asset-empty-trigger",
          text: "+ Generate",
          onClick: () => triggerSingleAssetGenerate({}),
        })
      );
    }
  }

  const needsRestyle = assetNeedsRestyle(asset);
  const bothCharImgs = isCharacter && Boolean(portraitMediaId && fullBodyMediaId);
  let badgeText = "";
  let badgeCls = "";
  if (isGenerating) {
    badgeText = assetStatus.mode === "reel" ? "3s Reel…" : "Generating…";
    badgeCls = "badge badge-running";
  } else if (isQueued) {
    badgeText =
      assetStatus.queuePos && assetStatus.queueTotal
        ? `Queued #${assetStatus.queuePos}/${assetStatus.queueTotal}`
        : "Queued";
    badgeCls = "badge badge-queued";
  } else if (assetStatus.state === "failed") {
    badgeText = "! Failed";
    badgeCls = "badge badge-fail";
  } else if (qaStatus === "fail" || fbQaStatus === "fail") {
    badgeText = "! Issue";
    badgeCls = "badge badge-fail";
  } else if (qaStatus === "warn" || fbQaStatus === "warn") {
    badgeText = "! Review";
    badgeCls = "badge badge-warn";
  } else if (needsRestyle) {
    badgeText = "Restyle";
    badgeCls = "badge badge-warn";
  } else if (isCharacter && portraitMediaId && !fullBodyMediaId) {
    badgeText = "1/2";
    badgeCls = "badge badge-action";
  } else if (assetIsReady(asset)) {
    badgeText = "✓ Ready";
    badgeCls = "badge badge-pass";
  }

  const charPortraitInp = isCharacter
    ? el("textarea", {
        className: "char-mini-prompt",
        value: portraitPromptVal,
        placeholder: `Head-and-shoulders portrait prompt for ${asset.name}...`,
      })
    : null;
  const charFullBodyInp = isCharacter
    ? el("textarea", {
        className: "char-mini-prompt",
        value: fullBodyPromptVal,
        placeholder: `Full-body head-to-toe prompt for ${asset.name} (automatically uses Portrait as facial reference)...`,
      })
    : null;
  const charActingInp = isCharacter
    ? el("textarea", {
        className: "char-mini-prompt",
        value: actingStyleVal,
        placeholder: `How ${asset.name} acts physically (posture, gait, signature hand/eye mannerisms, reaction tempo — shapes Step 4 video movement)...`,
      })
    : null;

  if (charPortraitInp) {
    charPortraitInp.addEventListener("blur", async () => {
      const v = charPortraitInp.value.trim();
      if (v && v !== portraitPromptVal.trim()) {
        try {
          await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, { portrait_prompt: v });
          markWorkspaceUnsavedLocally();
        } catch {
          // saved on generate
        }
      }
    });
  }
  if (charFullBodyInp) {
    charFullBodyInp.addEventListener("blur", async () => {
      const v = charFullBodyInp.value.trim();
      if (v && v !== fullBodyPromptVal.trim()) {
        try {
          await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, { full_body_prompt: v });
          markWorkspaceUnsavedLocally();
        } catch {
          // saved on generate
        }
      }
    });
  }
  if (charActingInp) {
    charActingInp.addEventListener("blur", async () => {
      const v = charActingInp.value.trim();
      if (v !== actingStyleVal.trim()) {
        try {
          await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, { acting_style: v });
          await refreshWorkspace();
          showToast(`Updated ${asset.name}'s acting style & reshaped linked Step 4 scenes.`);
        } catch (err) {
          showToast(err.message || `Failed to save ${asset.name}'s acting style.`, true);
        }
      }
    });
  }

  async function triggerGenerateCharacterPersona(payload = {}) {
    if (isBusy) return;
    ensureEventsConnected(projectId);
    const mode = payload.mode || "both";
    state.generatingAssetIds.add(asset.id);
    state.generatingAssetModes.set(asset.id, mode);
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate-character`, {
        mode,
        portrait_prompt: payload.portrait_prompt || (charPortraitInp ? charPortraitInp.value.trim() : undefined),
        full_body_prompt: payload.full_body_prompt || (charFullBodyInp ? charFullBodyInp.value.trim() : undefined),
        include_video: mode === "reel" || Boolean(payload.include_video),
        include_voice_preview: Boolean(payload.include_voice_preview),
        duration_sec: 3,
        image_quality: state.imageQuality,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      const toastMap = {
        portrait: `Generating Portrait for ${asset.name}...`,
        full_body: `Generating Full Body for ${asset.name} using Portrait as facial reference...`,
        reel: `Generating 3s Living Character Reel for ${asset.name}...`,
        both: `Generating Portrait → Full Body for ${asset.name} (2 images)...`,
      };
      showToast(toastMap[mode] || toastMap.both);
    } catch (err) {
      state.generatingAssetIds.delete(asset.id);
      state.generatingAssetModes.delete(asset.id);
      renderWorkspace();
      showToast(err.message || `Failed to generate character ${asset.name}.`, true);
    }
  }

  function openCharacterVoicePicker() {
    const project = state.workspace && state.workspace.project;
    openVoiceStudioModal({
      projectId,
      catalog: getVoiceCatalog(),
      currentVoice: charBaseVoice || (project && project.narrator_voice) || "Achird",
      suggestedVoice: charBaseVoice || "",
      voiceName: charVoiceName || `${asset.name} ${charBaseVoice}`,
      performanceStyle: charPerf || `Natural, expressive character voice matching ${asset.name}.`,
      sampleDialogue:
        cprof.sample_dialogue ||
        `Hi there! I'm ${asset.name} — ready to step into the story.`,
      previewMediaId: charPreviewId,
      showVoiceNameField: true,
      primaryActionLabel: "Add to character",
      title: `Select a voice for ${asset.name}`,
      onSave: async ({ base_voice, voice_name, performance_style, sample_dialogue, voice_preview_media_id }) => {
        await apiPost(`/api/projects/${projectId}/assets/${asset.id}/voice`, {
          base_voice,
          voice_name,
          performance_style,
          sample_dialogue,
          voice_preview_media_id,
        });
        showToast(`Locked voice "${voice_name}" (${base_voice}) onto ${asset.name}.`);
        await refreshWorkspace();
      },
    });
  }

  async function triggerSplitAssetViews() {
    if (isBusy) return;
    ensureEventsConnected(projectId);
    state.generatingAssetIds.add(asset.id);
    state.generatingAssetModes.set(asset.id, "single");
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/split-views`, {});
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      await refreshWorkspace();
      showToast(`Split ${asset.name} into 2 single-view references — generating both...`);
    } catch (err) {
      state.generatingAssetIds.delete(asset.id);
      state.generatingAssetModes.delete(asset.id);
      renderWorkspace();
      showToast(err.message || `Failed to split ${asset.name}.`, true);
    }
  }

  const qaText = `${qa.summary || ""} ${(qa.issues || []).join(" ")}`.toLowerCase();
  const isMultiPerspectiveQA =
    Boolean(qa.multi_perspective_detected) ||
    /\b(cutaway|cross-section|two views|two perspectives|dual view|split-screen|turnaround|multi-angle|inset)\b/.test(
      qaText
    );

  let qaAlert = null;
  if ((qaStatus === "fail" || qaStatus === "warn") && qa.summary) {
    qaAlert = el(
      "div",
      { className: "qa-alert" },
      el("div", { text: qa.summary }),
      el(
        "div",
        { className: "btn-row" },
        isMultiPerspectiveQA
          ? el("button", {
              type: "button",
              className: "btn btn-primary btn-sm",
              disabled: isBusy,
              text: isGenerating ? "Splitting…" : isQueued ? "Queued…" : "Split into 2 Views",
              onClick: () => triggerSplitAssetViews(),
            })
          : null,
        qa.suggested_prompt_patch
          ? el("button", {
              type: "button",
              className: isMultiPerspectiveQA ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm",
              disabled: isBusy,
              text: isGenerating ? "Fixing…" : isQueued ? "Queued…" : "Fix & Regenerate",
              onClick: () => {
                if (isCharacter) {
                  triggerGenerateCharacterPersona({
                    mode: "portrait",
                    portrait_prompt: qa.suggested_prompt_patch,
                  });
                } else {
                  triggerSingleAssetGenerate({ use_qa_patch: true });
                }
              },
            })
          : null,
        canEdit
          ? el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              disabled: isBusy,
              text: "✓ Keep Anyway",
              onClick: async () => {
                try {
                  await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, { approved: true });
                  await refreshWorkspace();
                  showToast(`Approved ${asset.name}.`);
                } catch (err) {
                  showToast(err.message || `Could not approve ${asset.name}.`, true);
                }
              },
            })
          : null
      )
    );
  } else if (isCharacter && (fbQaStatus === "fail" || fbQaStatus === "warn") && fbQa.summary) {
    qaAlert = el(
      "div",
      { className: "qa-alert" },
      el("div", { text: `[Full Body] ${fbQa.summary}` }),
      el(
        "div",
        { className: "btn-row" },
        fbQa.suggested_prompt_patch
          ? el("button", {
              type: "button",
              className: "btn btn-primary btn-sm",
              disabled: isBusy,
              text: isGenerating ? "Fixing…" : isQueued ? "Queued…" : "Fix Full Body",
              onClick: () =>
                triggerGenerateCharacterPersona({
                  mode: "full_body",
                  full_body_prompt: fbQa.suggested_prompt_patch,
                }),
            })
          : null,
        canEdit
          ? el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              disabled: isBusy,
              text: "✓ Keep Anyway",
              onClick: async () => {
                try {
                  await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, { approved: true });
                  await refreshWorkspace();
                  showToast(`Approved ${asset.name}.`);
                } catch (err) {
                  showToast(err.message || `Could not approve ${asset.name}.`, true);
                }
              },
            })
          : null
      )
    );
  } else if (assetCanBeApproved(asset)) {
    qaAlert = el(
      "div",
      { className: "restyle-review-bar" },
      el("span", {
        className: "restyle-review-text",
        text: needsRestyle ? "Style updated" : "Ready to review",
      }),
      canEdit
        ? el("button", {
            type: "button",
            className: "btn btn-teal btn-xs",
            disabled: isBusy,
            text: "✓ Keep",
            title: `Keep current ${asset.name} without regenerating`,
            onClick: async (e) => {
              const btn = e.currentTarget;
              btn.disabled = true;
              try {
                await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, { approved: true });
                await refreshWorkspace();
                showToast(`Kept ${asset.name}.`);
              } catch (err) {
                btn.disabled = false;
                showToast(err.message || `Could not approve ${asset.name}.`, true);
              }
            },
          })
        : null
    );
  }

  const sceneLabel =
    sceneNumbers.length === 1
      ? `Scene ${sceneNumbers[0]}`
      : sceneNumbers.length > 1
      ? `Scenes ${sceneNumbers.join(", ")}`
      : "";

  return el(
    "div",
    { className: cardCls },
    thumb,
    el(
      "div",
      { className: "asset-body" },
      el(
        "div",
        { className: "asset-top-row" },
        el(
          "div",
          { className: "flex-truncate" },
          el(
            "div",
            { className: "title-with-info" },
            el("h4", { className: "asset-name", text: asset.name }),
            infoIcon(() => {
              const m = activeModels();
              const project = state.workspace && state.workspace.project;
              const styleCfg = (state.workspace && state.workspace.style_config) || (project && project.style_config) || {};
              const vis = styleCfg.visual || {};
              const kindRule =
                asset.kind === "prop"
                  ? "Strict single intact exterior view, completely empty/unoccupied (zero ghost passengers or stray hands)."
                  : asset.kind === "location"
                  ? "Strict single edge-to-edge eye-level architectural set (never a cutaway or tabletop diorama, zero crowd)."
                  : "Strict single-perspective clean standalone character portrait locking face, proportions, and costume.";
              return {
                title: isCharacter ? `${asset.name} • 2-Image Character Persona` : `${asset.name} • Asset Generation & QA`,
                stageLabel: isCharacter
                  ? "Step 3 of 5 • 2-Image Character Pipeline (Portrait → Full Body + Voice)"
                  : `Step 3 of 5 • ${asset.kind.toUpperCase()} Reference`,
                summary: isCharacter
                  ? "Follows StoryCraft's 2-image Character pipeline on Nano Banana Pro: Image 1 (Portrait) locks exact face, hair, and Step 2 medium on a clean studio backdrop, then Image 2 (Full Body) anchors directly to Image 1 (Portrait) + subject-free Visual DNA so face, wardrobe, and clean backdrop stay 100% locked with zero scene bleed."
                  : "Rendered by Nano Banana Pro (gemini-3-pro-image) using your Step 2 Master Style Key + subject-free Visual Style DNA (anti-scene-bleed) with view-aware Vision QA and automatic 1-retry self-healing.",
                models: isCharacter
                  ? [
                      { role: "Image 1 (Portrait) & Image 2 (Full Body)", model: m.image, detail: "Nano Banana Pro renders Portrait from [Style Key + Visual DNA], then Full Body directly from [Image 1 Portrait] for 100% face & studio-backdrop lock." },
                      { role: "View-Aware Vision QA + Auto-Heal", model: m.vision_qa, detail: "Audits Portrait & Full Body separately and triggers 1 automatic Nano Banana Pro self-healing retry if any defect is caught." },
                      { role: "Character Voice (30-Voice Roster)", model: m.tts, detail: "Synthesizes custom character voice auditions via SpeechMetadata." },
                      { role: "Optional 3s Motion Reel", model: m.video, detail: "Optional 3s zero-jump-cut character turntable video anchored to Portrait & Full Body." },
                    ]
                  : [
                      { role: "Image Rendering (Nano Banana Pro)", model: m.image, detail: "Style-conditioned single-perspective reference image with anti-scene-bleed and enclosed-interior framing." },
                      { role: "Vision QA + Auto-Heal", model: m.vision_qa, detail: "Verifies style lock, single-perspective framing, and empty-prop/set discipline; auto-heals once if a hard defect is caught." },
                    ],
                skillIds: isCharacter
                  ? ["nano-banana-assets", "character-acting-physicality", "video-qa-continuity", "narrator-voice-casting"]
                  : ["nano-banana-assets", "video-qa-continuity"],
                playbookId: project && project.pacing_template,
                steps: isCharacter
                  ? [
                      "Step A — Portrait (Image 1): Renders a head-and-shoulders portrait with generous headroom on a clean neutral studio backdrop anchored to Step 2 Visual Style DNA.",
                      "Step B — Full Body (Image 2): Anchors directly to Image 1 (Portrait) alongside your Full-Body prompt + Visual DNA so face, brushwork, and clean studio backdrop stay locked with zero candle/archway bleed.",
                      "Step C — View-Aware Vision QA + Auto-Heal: Audits Portrait & Full Body separately and auto-retries once if QA detects any defect.",
                      "Step D — Acting & Step 4 Scenes: Binds Portrait + Full Body into Omni's 6-image budget AND injects this character's physical Acting Style directly into EACH SHOT so their posture, gait, and mannerisms shape every video prompt.",
                    ]
                  : [
                      `Applies the ${asset.kind} craft rule: ${kindRule}`,
                      vis.keyframe_media_id
                        ? "Passes the Step 2 Master Style Key + extracted subject-free Visual DNA (ignoring rooms/arches/candles from the style key) so medium, palette, and lighting match cleanly."
                        : "Injects the Step 2 Visual Style direction cleanly to keep medium, palette, and lighting aligned.",
                      "Runs automated Vision QA after render and automatically self-heals once if any cutaway, medium drift, or stray figure is caught.",
                    ],
                facts: isCharacter
                  ? [
                      ["Image 1 (Portrait)", portraitMediaId ? `Ready (v${portraitVer})` : "Not generated yet"],
                      ["Image 2 (Full Body)", fullBodyMediaId ? `Ready (v${fullBodyVer}, locked to Portrait)` : "Not generated yet"],
                      ["How They Act", (charActingInp ? charActingInp.value.trim() : actingStyleVal) || "Not set yet — click ↻ Suggest"],
                      ["Character Voice", charVoiceName ? `${charVoiceName} (${charBaseVoice})` : `Default (${charBaseVoice})`],
                      ["Optional 3s Reel", charVideoId ? `Ready (${charUseVidRef ? "attached in Step 4" : "stored"})` : "Not generated"],
                      ["Used In", sceneLabel || "Not linked to a scene yet"],
                    ]
                  : [
                      ["Category", asset.kind],
                      ["Version & QA Status", `v${asset.version || 0} • ${qaStatus.toUpperCase()}${asset.approved ? " (Approved)" : ""}`],
                      ["Used In", sceneLabel || "Not linked to a scene yet"],
                      ["QA Summary", qa.summary || (asset.media_id ? "Passed checks" : "Not generated yet")],
                    ],
                promptLabel: isCharacter ? "Inspect Image 1 — Portrait Prompt" : "Inspect Asset Visual Prompt",
                promptText: isCharacter ? (charPortraitInp ? charPortraitInp.value.trim() : portraitPromptVal) : (asset.visual_prompt || asset.description || ""),
                secondaryPromptLabel: isCharacter ? "Inspect Image 2 — Full-Body Prompt (Uses Portrait Ref)" : "",
                secondaryPromptText: isCharacter ? (charFullBodyInp ? charFullBodyInp.value.trim() : fullBodyPromptVal) : "",
              };
            })
          ),
          el(
            "div",
            { className: "asset-meta-row" },
            sceneLabel ? el("span", { className: "asset-scene-meta", text: sceneLabel }) : null,
            isCharacter
              ? el("button", {
                  type: "button",
                  className: "char-voice-chip",
                  title: charPerf || "Choose character voice from 30 Gemini voices",
                  text: `Voice: ${charVoiceName || charBaseVoice}`,
                  onClick: openCharacterVoicePicker,
                })
              : null
          )
        ),
        badgeText ? el("span", { className: badgeCls, text: badgeText }) : null
      ),
      qaAlert,
      el(
        "div",
        { className: "row-between asset-card-actions" },
        isCharacter
          ? el("button", {
              type: "button",
              className: bothCharImgs ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm",
              disabled: isBusy,
              text: isGenerating ? "Generating…" : isQueued ? "Queued…" : bothCharImgs ? "Regenerate" : "Generate",
              title: "Generates Portrait first, then Full Body locked to Portrait",
              onClick: () => triggerGenerateCharacterPersona({ mode: "both" }),
            })
          : el("button", {
              type: "button",
              className: asset.media_id ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm",
              disabled: isBusy,
              text: isGenerating ? "Generating…" : isQueued ? "Queued…" : asset.media_id ? "Regenerate" : "Generate",
              onClick: () => triggerSingleAssetGenerate({}),
            }),
        el(
          "div",
          { className: "btn-row" },
          isCharacter
            ? el("button", {
                type: "button",
                className: "btn btn-ghost btn-sm",
                text: "Voice",
                title: "Select from 30 studio voices & audition character delivery",
                onClick: openCharacterVoicePicker,
              })
            : el("button", {
                type: "button",
                className: "btn btn-ghost btn-sm",
                text: "Upload",
                onClick: () => singleUploadInp.click(),
              }),
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-sm",
            text: "Edit",
            onClick: () => openAssetDetailModal(projectId, asset),
          })
        )
      ),
      isCharacter
        ? el(
            "details",
            { className: "style-more-toggle" },
            el("summary", {
              text: charVideoId ? "Prompts, Acting & 3s Reel ✓" : "Prompts, Acting & Reel",
            }),
            el(
              "div",
              { className: "style-more-body char-prompts-stack" },
              el(
                "div",
                { className: "char-prompt-block" },
                el(
                  "div",
                  { className: "style-prompt-bar" },
                  el("span", { className: "style-prompt-label", text: "Portrait" }),
                  el(
                    "div",
                    { className: "btn-row" },
                    el("button", {
                      type: "button",
                      className: "btn btn-ghost btn-xs",
                      text: "Upload",
                      onClick: () => portraitUploadInp.click(),
                    }),
                    el("button", {
                      type: "button",
                      className: "btn btn-secondary btn-xs",
                      disabled: isBusy,
                      text: isGenerating ? "Generating…" : isQueued ? "Queued…" : portraitMediaId ? "↻ Portrait" : "Gen Portrait",
                      onClick: () => triggerGenerateCharacterPersona({ mode: "portrait" }),
                    })
                  )
                ),
                charPortraitInp
              ),
              el(
                "div",
                { className: "char-prompt-block" },
                el(
                  "div",
                  { className: "style-prompt-bar" },
                  el("span", { className: "style-prompt-label", text: "Full Body" }),
                  el(
                    "div",
                    { className: "btn-row" },
                    el("button", {
                      type: "button",
                      className: "btn btn-ghost btn-xs",
                      text: "Upload",
                      onClick: () => fullBodyUploadInp.click(),
                    }),
                    el("button", {
                      type: "button",
                      className: "btn btn-secondary btn-xs",
                      disabled: isBusy,
                      text: isGenerating ? "Generating…" : isQueued ? "Queued…" : fullBodyMediaId ? "↻ Full Body" : "Gen Full Body",
                      onClick: () => triggerGenerateCharacterPersona({ mode: "full_body" }),
                    })
                  )
                ),
                charFullBodyInp
              ),
              el(
                "div",
                { className: "char-prompt-block" },
                el(
                  "div",
                  { className: "style-prompt-bar" },
                  el("span", { className: "style-prompt-label", text: "Acting Style" }),
                  el("button", {
                    type: "button",
                    className: "btn btn-secondary btn-xs",
                    disabled: isGenerating || state.generatingAssetBatch,
                    text: actingStyleVal ? "↻ Suggest" : "✨ Suggest",
                    onClick: async (e) => {
                      const btn = e.currentTarget;
                      const origText = btn.textContent;
                      btn.disabled = true;
                      btn.textContent = "...";
                      try {
                        const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/suggest-acting`, {});
                        if (res && res.acting_style && charActingInp) {
                          charActingInp.value = res.acting_style;
                        }
                        await refreshWorkspace();
                        showToast((res && res.message) || `Updated acting style for ${asset.name}.`);
                      } catch (err) {
                        showToast(err.message || `Failed to suggest acting style for ${asset.name}.`, true);
                        btn.disabled = false;
                        btn.textContent = origText;
                      }
                    },
                  })
                ),
                charActingInp
              ),
              charPreviewId
                ? el(
                    "div",
                    { className: "char-prompt-block" },
                    el("span", { className: "style-prompt-label", text: `Voice Audition (${charVoiceName || charBaseVoice})` }),
                    el("audio", {
                      src: `/api/media/${charPreviewId}`,
                      controls: "true",
                      preload: "metadata",
                      className: "char-voice-audio",
                    })
                  )
                : null,
              el(
                "div",
                { className: "char-prompt-block" },
                el(
                  "div",
                  { className: "style-prompt-bar" },
                  el("span", { className: "style-prompt-label", text: "3s Motion Reel" }),
                  el("button", {
                    type: "button",
                    className: "btn btn-secondary btn-xs",
                    disabled: isBusy,
                    text: charVideoId ? "↻ 3s Reel" : "+ 3s Reel",
                    onClick: () => triggerGenerateCharacterPersona({ mode: "reel", include_video: true }),
                  })
                ),
                charVideoId
                  ? el("video", {
                      className: "char-reel-video",
                      src: `/api/media/${charVideoId}?v=${cprof.character_video_version || 1}`,
                      controls: "true",
                      muted: "true",
                      loop: "true",
                      playsinline: "true",
                      preload: "auto",
                    })
                  : null
              )
            )
          )
        : null
    )
  );
}

function buildGroupedMultiViewAssetCard(projectId, groupEntry, sceneUsage) {
  const canEdit = !(state.workspace && state.workspace.project && state.workspace.project.can_edit === false);
  const views = groupEntry.views || [];
  const groupName = groupEntry.groupName || (views[0] && views[0].name) || "Multi-View Asset";
  const viewStatuses = views.map((v) => getAssetMediaStatus(v));

  const anyRunning = viewStatuses.some((s) => s.state === "running");
  const anyQueued = viewStatuses.some((s) => s.state === "queued");
  const anyBusy = anyRunning || anyQueued;
  const anyFailed = viewStatuses.some((s) => s.state === "failed");
  const anyQaFail = views.some((v) => v.qa_status === "fail");
  const anyQaWarn = views.some((v) => v.qa_status === "warn");
  const anyRestyle = views.some(assetNeedsRestyle);
  const generatedCount = views.filter((v) => Boolean(v.media_id)).length;
  const readyCount = views.filter(assetIsReady).length;
  const allReady = views.length > 0 && readyCount === views.length;
  const allGenerated = views.length > 0 && generatedCount === views.length;

  const cardCls = anyRunning
    ? "asset-card asset-card-grouped is-running"
    : anyQueued
    ? "asset-card asset-card-grouped is-queued"
    : anyFailed || anyQaFail
    ? "asset-card asset-card-grouped qa-fail"
    : allReady
    ? "asset-card asset-card-grouped qa-pass"
    : "asset-card asset-card-grouped";

  let badgeText = "";
  let badgeCls = "";
  if (anyRunning) {
    badgeText = "Generating…";
    badgeCls = "badge badge-running";
  } else if (anyQueued) {
    badgeText = "Queued";
    badgeCls = "badge badge-queued";
  } else if (anyFailed) {
    badgeText = "! Failed";
    badgeCls = "badge badge-fail";
  } else if (anyQaFail) {
    badgeText = "! Issue";
    badgeCls = "badge badge-fail";
  } else if (anyQaWarn) {
    badgeText = "! Review";
    badgeCls = "badge badge-warn";
  } else if (anyRestyle) {
    badgeText = "Restyle";
    badgeCls = "badge badge-warn";
  } else if (allReady) {
    badgeText = `✓ ${views.length}/${views.length} Ready`;
    badgeCls = "badge badge-pass";
  } else if (generatedCount > 0) {
    badgeText = `${generatedCount}/${views.length}`;
    badgeCls = "badge badge-action";
  }

  async function triggerGenerateAllViews() {
    if (anyBusy) return;
    ensureEventsConnected(projectId);
    for (const v of views) {
      state.generatingAssetIds.add(v.id);
      state.generatingAssetModes.set(v.id, "single");
    }
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${projectId}/assets/generate-group`, {
        asset_ids: views.map((v) => v.id),
        image_quality: state.imageQuality,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast(`Generating ${views.length} views for ${groupName}…`);
    } catch (err) {
      for (const v of views) {
        state.generatingAssetIds.delete(v.id);
        state.generatingAssetModes.delete(v.id);
      }
      renderWorkspace();
      showToast(err.message || `Failed to generate views for ${groupName}.`, true);
    }
  }

  async function triggerSingleViewGenerate(view, payload = {}) {
    const vSt = getAssetMediaStatus(view);
    if (vSt.isBusy) return;
    ensureEventsConnected(projectId);
    state.generatingAssetIds.add(view.id);
    state.generatingAssetModes.set(view.id, "single");
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${projectId}/assets/${view.id}/generate`, {
        ...payload,
        skip_multiview_check: true,
        image_quality: state.imageQuality,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast(`Generating ${view.name}…`);
    } catch (err) {
      state.generatingAssetIds.delete(view.id);
      state.generatingAssetModes.delete(view.id);
      renderWorkspace();
      showToast(err.message || `Failed to generate ${view.name}.`, true);
    }
  }

  function openGroupViewLightbox(clickedViewId) {
    const slides = [];
    let startIdx = 0;
    views.forEach((v, i) => {
      if (!v.media_id) return;
      if (v.id === clickedViewId) startIdx = slides.length;
      const lbl = extractViewLabelFromAsset(v, i + 1);
      const vSc = sceneUsage.get(v.id) || [];
      const scText = vSc.length === 1 ? `Scene ${vSc[0]}` : vSc.length > 1 ? `Scenes ${vSc.join(", ")}` : "";
      slides.push({
        src: `/api/media/${v.media_id}?v=${v.version || 1}`,
        title: `${groupName} • ${lbl}`,
        viewLabel: lbl,
        subtitle: [scText, `v${v.version || 1}`].filter(Boolean).join(" • "),
        badge: v.qa_status === "pass" ? "✓ Ready" : v.qa_status === "fail" ? "! Issue" : v.qa_status === "warn" ? "! Review" : "",
        badgeClass:
          v.qa_status === "pass" ? "badge badge-pass" : v.qa_status === "fail" ? "badge badge-fail" : "badge badge-warn",
        prompt: v.visual_prompt || v.description || "",
        downloadUrl: `/api/media/${v.media_id}?download=1`,
      });
    });
    if (slides.length) openImageLightbox(slides, startIdx);
  }

  // Build side-by-side visual view slots (matches Cast Portrait + Full Body card style!)
  const gridCls = views.length >= 3 ? "multi-view-grid-3" : "char-dual-grid";
  const thumbGrid = el("div", { className: gridCls });
  const uploadInputs = [];
  const promptBlocks = [];
  const qaAlerts = [];
  const combinedSceneNums = new Set();

  views.forEach((view, idx) => {
    const vLabel = extractViewLabelFromAsset(view, idx + 1);
    const vSt = viewStatuses[idx];
    const vBusy = vSt.isBusy;
    const vScenes = sceneUsage.get(view.id) || [];
    for (const sNum of vScenes) combinedSceneNums.add(sNum);

    const upInp = el("input", {
      type: "file",
      accept: "image/png,image/jpeg,image/webp",
      className: "file-input-hidden",
    });
    upInp.addEventListener("change", async () => {
      const file = upInp.files && upInp.files[0];
      upInp.value = "";
      if (!file) return;
      try {
        await apiUpload(`/api/projects/${projectId}/assets/${view.id}/upload`, file);
        await refreshWorkspace();
        showToast(`Uploaded ${vLabel} for ${groupName}.`);
      } catch (err) {
        showToast(err.message || "Upload failed.", true);
      }
    });
    uploadInputs.push(upInp);

    const slotCls = [
      "char-view-slot",
      view.media_id ? (vBusy ? "" : "is-zoomable") : "char-view-empty",
      vSt.state === "running" ? "media-state-running" : vSt.state === "queued" ? "media-state-queued" : "",
    ]
      .filter(Boolean)
      .join(" ");
    const slot = el("div", {
      className: slotCls,
      title: view.media_id ? `Click to inspect ${groupName} (${vLabel})` : "",
      onClick: vBusy
        ? null
        : view.media_id
        ? () => openGroupViewLightbox(view.id)
        : () => upInp.click(),
    });
    slot.appendChild(el("span", { className: "char-media-pill", text: vLabel }));

    if (view.media_id) {
      slot.appendChild(
        el("img", {
          src: `/api/media/${view.media_id}?v=${view.version || 1}`,
          alt: `${groupName} — ${vLabel}`,
        })
      );
      if (vBusy) {
        slot.appendChild(
          buildMediaBusyOverlay({
            state: vSt.state,
            label: vSt.state === "queued" ? "Queued…" : "Generating…",
          })
        );
      }
    } else if (vSt.state === "running") {
      slot.appendChild(
        buildMediaStatusBlock({
          state: "running",
          pillText: "Generating…",
          subtitle: "No action needed",
          compact: true,
        })
      );
    } else if (vSt.state === "queued") {
      slot.appendChild(
        buildMediaStatusBlock({
          state: "queued",
          pillText: "Queued",
          subtitle: "Waiting in queue",
          compact: true,
        })
      );
    } else if (vSt.state === "failed") {
      slot.appendChild(
        buildMediaStatusBlock({
          state: "failed",
          pillText: "! Failed",
          subtitle: vSt.error ? String(vSt.error).slice(0, 90) : `Retry ${vLabel}`,
          compact: true,
        })
      );
    } else {
      slot.appendChild(el("span", { className: "asset-empty-label", text: `+ Upload ${vLabel}` }));
    }
    thumbGrid.appendChild(slot);

    // Per-view QA alert if needed
    const qa = view.qa_report || {};
    if ((view.qa_status === "fail" || view.qa_status === "warn") && qa.summary) {
      qaAlerts.push(
        el(
          "div",
          { className: "qa-alert" },
          el("div", { text: `[${vLabel}] ${qa.summary}` }),
          el(
            "div",
            { className: "btn-row" },
            qa.suggested_prompt_patch
              ? el("button", {
                  type: "button",
                  className: "btn btn-primary btn-sm",
                  disabled: vBusy,
                  text: vBusy ? "Fixing…" : `Fix ${vLabel}`,
                  onClick: () => triggerSingleViewGenerate(view, { use_qa_patch: true }),
                })
              : null,
            canEdit
              ? el("button", {
                  type: "button",
                  className: "btn btn-ghost btn-sm",
                  disabled: vBusy,
                  text: "✓ Keep Anyway",
                  onClick: async () => {
                    try {
                      await apiPost(`/api/projects/${projectId}/assets/${view.id}/update`, { approved: true });
                      await refreshWorkspace();
                      showToast(`Approved ${groupName} (${vLabel}).`);
                    } catch (err) {
                      showToast(err.message || "Could not approve view.", true);
                    }
                  },
                })
              : null
          )
        )
      );
    }

    // Per-view prompt editor inside collapsed drawer
    const vPromptInp = el("textarea", {
      className: "char-mini-prompt",
      value: view.visual_prompt || "",
      placeholder: `Single-perspective prompt for ${groupName} (${vLabel})…`,
    });
    vPromptInp.addEventListener("blur", async () => {
      const val = vPromptInp.value.trim();
      if (val && val !== (view.visual_prompt || "").trim()) {
        try {
          await apiPost(`/api/projects/${projectId}/assets/${view.id}/update`, { visual_prompt: val });
          markWorkspaceUnsavedLocally();
        } catch {
          // saved on generate
        }
      }
    });
    const vSceneTag = vScenes.length ? ` • Sc ${vScenes.join(", ")}` : "";
    promptBlocks.push(
      el(
        "div",
        { className: "char-prompt-block" },
        el(
          "div",
          { className: "style-prompt-bar" },
          el("span", { className: "style-prompt-label", text: `${vLabel}${vSceneTag}` }),
          el(
            "div",
            { className: "btn-row" },
            el("button", {
              type: "button",
              className: "btn btn-ghost btn-xs",
              text: "Upload",
              onClick: () => upInp.click(),
            }),
            el("button", {
              type: "button",
              className: "btn btn-secondary btn-xs",
              disabled: vBusy,
              text: vBusy ? "Generating…" : view.media_id ? `↻ ${vLabel}` : `Gen ${vLabel}`,
              onClick: () => triggerSingleViewGenerate(view, { prompt_override: vPromptInp.value.trim() || undefined }),
            })
          )
        ),
        vPromptInp
      )
    );
  });

  for (const inp of uploadInputs) thumbGrid.appendChild(inp);

  const unalertedApprovableViews = views.filter(
    (v) =>
      assetCanBeApproved(v) &&
      !((v.qa_status === "fail" || v.qa_status === "warn") && v.qa_report && v.qa_report.summary)
  );
  if (unalertedApprovableViews.length > 0) {
    qaAlerts.push(
      el(
        "div",
        { className: "restyle-review-bar" },
        el("span", {
          className: "restyle-review-text",
          text: anyRestyle ? "Style updated" : "Ready to review",
        }),
        canEdit
          ? el("button", {
              type: "button",
              className: "btn btn-teal btn-xs",
              disabled: anyBusy,
              text: unalertedApprovableViews.length > 1 ? "✓ Keep Views" : "✓ Keep",
              title: `Keep current ${groupName} without regenerating`,
              onClick: async (e) => {
                const btn = e.currentTarget;
                btn.disabled = true;
                try {
                  await apiPost(`/api/projects/${projectId}/assets/approve`, {
                    asset_ids: unalertedApprovableViews.map((v) => v.id),
                    advance_to_scenes: false,
                  });
                  await refreshWorkspace();
                  showToast(`Kept ${groupName}.`);
                } catch (err) {
                  btn.disabled = false;
                  showToast(err.message || `Could not approve ${groupName}.`, true);
                }
              },
            })
          : null
      )
    );
  }

  const sortedScenes = Array.from(combinedSceneNums).sort((a, b) => a - b);
  const sceneLabel =
    sortedScenes.length === 1
      ? `Scene ${sortedScenes[0]}`
      : sortedScenes.length > 1
      ? `Scenes ${sortedScenes.join(", ")}`
      : "";

  return el(
    "div",
    { className: cardCls },
    thumbGrid,
    el(
      "div",
      { className: "asset-body" },
      el(
        "div",
        { className: "asset-top-row" },
        el(
          "div",
          { className: "flex-truncate" },
          el(
            "div",
            { className: "title-with-info" },
            el("h4", { className: "asset-name", text: groupName }),
            infoIcon(() => {
              const m = activeModels();
              const project = state.workspace && state.workspace.project;
              return {
                title: `${groupName} • ${views.length}-View Grouped ${groupEntry.groupKind === "location" ? "Set" : "Prop"}`,
                stageLabel: `Step 3 of 5 • Multi-View Group (${views.map((v, i) => extractViewLabelFromAsset(v, i + 1)).join(" + ")})`,
                summary:
                  groupEntry.rationale ||
                  "Automatically split into separate single-perspective views before image generation so Nano Banana Pro never renders a cutaway or split-screen composite, and each Step 4 scene receives the exact view it needs.",
                models: [
                  { role: "Pre-Generation View Analyzer", model: m.planner, detail: "Detects multi-perspective needs across asset prompts & linked scenes before image generation." },
                  { role: "Single-View Renderer", model: m.image, detail: "Renders each perspective cleanly anchored to your Step 2 Master Style Key." },
                  { role: "Vision QA", model: m.vision_qa, detail: "Audits each view individually for style consistency and clean single-perspective framing." },
                ],
                skillIds: ["nano-banana-assets", "video-qa-continuity"],
                playbookId: project && project.pacing_template,
                facts: views.map((v, i) => [
                  `View ${i + 1} (${extractViewLabelFromAsset(v, i + 1)})`,
                  v.media_id
                    ? `v${v.version || 1} • ${(v.qa_status || "pending").toUpperCase()}`
                    : "Not generated yet",
                ]),
                promptLabel: `Inspect ${extractViewLabelFromAsset(views[0], 1)} Prompt`,
                promptText: (views[0] && views[0].visual_prompt) || "",
                secondaryPromptLabel: views[1] ? `Inspect ${extractViewLabelFromAsset(views[1], 2)} Prompt` : "",
                secondaryPromptText: (views[1] && views[1].visual_prompt) || "",
              };
            })
          ),
          el(
            "div",
            { className: "asset-meta-row" },
            sceneLabel ? el("span", { className: "asset-scene-meta", text: sceneLabel }) : null,
            el("span", { className: "multi-view-count-chip", text: `${views.length} views` })
          )
        ),
        badgeText ? el("span", { className: badgeCls, text: badgeText }) : null
      ),
      ...qaAlerts,
      el(
        "div",
        { className: "row-between asset-card-actions" },
        el("button", {
          type: "button",
          className: allGenerated ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm",
          disabled: anyBusy,
          text: anyRunning ? "Generating…" : anyQueued ? "Queued…" : allGenerated ? "Regenerate" : "Generate",
          title: `Generate all ${views.length} single-perspective views for ${groupName}`,
          onClick: triggerGenerateAllViews,
        }),
        el(
          "div",
          { className: "btn-row" },
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-sm",
            text: "Edit",
            onClick: () => openMultiViewGroupModal(projectId, groupEntry),
          })
        )
      ),
      el(
        "details",
        { className: "style-more-toggle" },
        el("summary", { text: "Prompts & Views" }),
        el("div", { className: "style-more-body char-prompts-stack" }, ...promptBlocks)
      )
    )
  );
}

function openMultiViewGroupModal(projectId, groupEntry) {
  const views = groupEntry.views || [];
  const groupName = groupEntry.groupName || "Multi-View Asset";
  const editors = views.map((v, idx) => {
    const lbl = extractViewLabelFromAsset(v, idx + 1);
    const pInp = el("textarea", {
      className: "prompt-textarea-sm",
      value: v.visual_prompt || "",
    });
    const upInp = el("input", {
      type: "file",
      accept: "image/png,image/jpeg,image/webp",
      className: "file-input-hidden",
    });
    upInp.addEventListener("change", async () => {
      const file = upInp.files && upInp.files[0];
      upInp.value = "";
      if (!file) return;
      try {
        await apiUpload(`/api/projects/${projectId}/assets/${v.id}/upload`, file);
        closeModal();
        await refreshWorkspace();
        showToast(`Uploaded ${lbl} for ${groupName}.`);
      } catch (err) {
        showToast(err.message || "Upload failed.", true);
      }
    });
    return { view: v, label: lbl, promptInp: pInp, uploadInp: upInp };
  });

  const modalBody = [];
  for (const ed of editors) {
    modalBody.push(
      el(
        "div",
        { className: "field" },
        el(
          "div",
          { className: "row-between" },
          el("label", { text: `${ed.label} Prompt` }),
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-xs",
            text: `Upload ${ed.label}`,
            onClick: () => ed.uploadInp.click(),
          })
        ),
        ed.promptInp,
        ed.uploadInp
      )
    );
  }

  openModal(
    `Edit ${groupName} (${views.length} Views)`,
    modalBody,
    [
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Save & Regenerate All",
        onClick: async () => {
          try {
            for (const ed of editors) {
              const pVal = ed.promptInp.value.trim();
              if (pVal) {
                await apiPost(`/api/projects/${projectId}/assets/${ed.view.id}/update`, { visual_prompt: pVal });
              }
            }
            ensureEventsConnected(projectId);
            const res = await apiPost(`/api/projects/${projectId}/assets/generate-group`, {
              asset_ids: views.map((v) => v.id),
              image_quality: state.imageQuality,
            });
            if (res && res.job) registerStartedJob(res.job);
            closeModal();
            await refreshWorkspace();
          } catch (err) {
            showToast(err.message || "Could not regenerate views.", true);
          }
        },
      }),
      el("button", {
        type: "button",
        className: "btn btn-secondary",
        text: "Save",
        onClick: async () => {
          try {
            for (const ed of editors) {
              const pVal = ed.promptInp.value.trim();
              if (pVal) {
                await apiPost(`/api/projects/${projectId}/assets/${ed.view.id}/update`, { visual_prompt: pVal });
              }
            }
            closeModal();
            await refreshWorkspace();
            showToast(`Updated ${groupName} views.`);
          } catch (err) {
            showToast(err.message || "Could not save views.", true);
          }
        },
      }),
    ]
  );
}

function openAssetDetailModal(projectId, asset) {
  const isCharacter = asset.kind === "character";
  const cprof = (asset.character_profile && typeof asset.character_profile === "object") ? asset.character_profile : {};

  if (isCharacter) {
    const nameInp = el("input", { type: "text", value: asset.name });
    const portraitInp = el("textarea", {
      className: "prompt-textarea-sm",
      value: cprof.portrait_prompt || asset.visual_prompt || "",
    });
    const fullBodyInp = el("textarea", {
      className: "prompt-textarea-sm",
      value: cprof.full_body_prompt || "",
    });
    const actingInp = el("textarea", {
      className: "prompt-textarea-sm",
      value: cprof.acting_style || "",
      placeholder: `How ${asset.name} physically moves, holds posture, and reacts in Step 4 videos...`,
    });
    const pUpInp = el("input", { type: "file", accept: "image/png,image/jpeg,image/webp", className: "file-input-hidden" });
    const fbUpInp = el("input", { type: "file", accept: "image/png,image/jpeg,image/webp", className: "file-input-hidden" });

    async function doUpload(inp, view) {
      const file = inp.files && inp.files[0];
      inp.value = "";
      if (!file) return;
      try {
        await apiUpload(`/api/projects/${projectId}/assets/${asset.id}/upload?view=${view}`, file);
        closeModal();
        await refreshWorkspace();
        showToast(`Uploaded ${view === "full_body" ? "Full Body" : "Portrait"} for ${asset.name}.`);
      } catch (err) {
        showToast(err.message || "Upload failed.", true);
      }
    }
    pUpInp.addEventListener("change", () => doUpload(pUpInp, "portrait"));
    fbUpInp.addEventListener("change", () => doUpload(fbUpInp, "full_body"));

    openModal(
      `Edit ${asset.name}`,
      [
        el("div", { className: "field" }, el("label", { text: "Name" }), nameInp),
        el("div", { className: "field" }, el("label", { text: "Portrait Prompt" }), portraitInp),
        el("div", { className: "field" }, el("label", { text: "Full-Body Prompt (Anchored to Portrait)" }), fullBodyInp),
        el("div", { className: "field" }, el("label", { text: "Acting Style (Shapes Step 4 Motion)" }), actingInp),
        pUpInp,
        fbUpInp,
      ],
      [
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: "Save & Regenerate",
          onClick: async () => {
            try {
              await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, {
                name: nameInp.value.trim() || asset.name,
                portrait_prompt: portraitInp.value.trim(),
                full_body_prompt: fullBodyInp.value.trim(),
                acting_style: actingInp.value.trim(),
              });
              ensureEventsConnected(projectId);
              const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate-character`, {
                mode: "both",
                portrait_prompt: portraitInp.value.trim() || undefined,
                full_body_prompt: fullBodyInp.value.trim() || undefined,
                image_quality: state.imageQuality,
              });
              if (res && res.job) registerStartedJob(res.job);
              closeModal();
              await refreshWorkspace();
            } catch (err) {
              showToast(err.message, true);
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-secondary",
          text: "Save",
          onClick: async () => {
            try {
              await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, {
                name: nameInp.value.trim() || asset.name,
                portrait_prompt: portraitInp.value.trim(),
                full_body_prompt: fullBodyInp.value.trim(),
                acting_style: actingInp.value.trim(),
              });
              closeModal();
              await refreshWorkspace();
              showToast(`Updated ${nameInp.value.trim() || asset.name}.`);
            } catch (err) {
              showToast(err.message, true);
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-ghost",
          text: "Upload Portrait",
          onClick: () => pUpInp.click(),
        }),
        el("button", {
          type: "button",
          className: "btn btn-ghost",
          text: "Upload Full Body",
          onClick: () => fbUpInp.click(),
        }),
      ]
    );
    return;
  }

  const kindSel = el(
    "select",
    {},
    ...ASSET_CATEGORIES.map((cat) => {
      const opt = el("option", { value: cat.kind, text: cat.title });
      if (cat.kind === asset.kind) opt.selected = true;
      return opt;
    })
  );
  const nameInp = el("input", { type: "text", value: asset.name });
  const descInp = el("textarea", { className: "prompt-textarea-sm", value: asset.description || "" });
  const promptInp = el("textarea", { className: "prompt-textarea", value: asset.visual_prompt });
  const uploadInp = el("input", {
    type: "file",
    accept: "image/png,image/jpeg,image/webp",
    className: "file-input-hidden",
  });
  uploadInp.addEventListener("change", async () => {
    const file = uploadInp.files && uploadInp.files[0];
    if (!file) return;
    try {
      await apiUpload(`/api/projects/${projectId}/assets/${asset.id}/upload`, file);
      closeModal();
      await refreshWorkspace();
      showToast(`Uploaded replacement for ${asset.name}.`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  openModal(
    `Edit ${asset.name}`,
    [
      el("div", { className: "field" }, el("label", { text: "Category" }), kindSel),
      el("div", { className: "field" }, el("label", { text: "Name" }), nameInp),
      el("div", { className: "field" }, el("label", { text: "Description" }), descInp),
      el("div", { className: "field" }, el("label", { text: "Image Prompt" }), promptInp),
      uploadInp,
    ],
    [
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Save & Regenerate",
        onClick: async () => {
          try {
            await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, {
              kind: kindSel.value,
              name: nameInp.value.trim(),
              description: descInp.value.trim() || asset.description || nameInp.value.trim(),
              visual_prompt: promptInp.value.trim(),
            });
            await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate`, {
              prompt_override: promptInp.value.trim(),
            });
            closeModal();
          } catch (err) {
            showToast(err.message, true);
          }
        },
      }),
      el("button", {
        type: "button",
        className: "btn btn-secondary",
        text: "Save",
        onClick: async () => {
          try {
            await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, {
              kind: kindSel.value,
              name: nameInp.value.trim(),
              description: descInp.value.trim() || asset.description || nameInp.value.trim(),
              visual_prompt: promptInp.value.trim(),
            });
            closeModal();
            await refreshWorkspace();
            showToast(`Updated ${nameInp.value.trim()}.`);
          } catch (err) {
            showToast(err.message, true);
          }
        },
      }),
      el("button", {
        type: "button",
        className: "btn btn-secondary",
        text: "Split into 2 Views",
        onClick: async () => {
          try {
            if (!state.eventSource || state.eventSource.readyState === 2) {
              connectEvents(projectId);
            }
            const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/split-views`, {});
            if (res && res.job) {
              state.activeJob = res.job;
              renderJobBanner();
            }
            closeModal();
            await refreshWorkspace();
            showToast(`Split ${asset.name} into 2 single-view references — generating both...`);
          } catch (err) {
            showToast(err.message || `Failed to split ${asset.name}.`, true);
          }
        },
      }),
      el("button", {
        type: "button",
        className: "btn btn-ghost",
        text: "Upload Image",
        onClick: () => uploadInp.click(),
      }),
    ]
  );
}

function openAddAssetModal(projectId, defaultKind = "character") {
  const kindSel = el(
    "select",
    {},
    ...ASSET_CATEGORIES.map((cat) => {
      const opt = el("option", { value: cat.kind, text: cat.title });
      if (cat.kind === defaultKind) opt.selected = true;
      return opt;
    })
  );
  const nameInp = el("input", { type: "text", placeholder: "e.g., Royal Coach" });
  const descInp = el("textarea", { placeholder: "Brief concrete visual description..." });
  const actingInp = el("textarea", {
    placeholder: "Optional: How this character physically moves, holds posture, gestures, and reacts in Step 4 videos...",
  });
  const actingField = el(
    "div",
    { className: defaultKind === "character" ? "field" : "field hidden" },
    el("label", { text: "How This Character Acts (Shapes Step 4 Video Movement)" }),
    actingInp
  );
  kindSel.addEventListener("change", () => {
    actingField.classList.toggle("hidden", kindSel.value !== "character");
  });

  openModal(
    "Add Cast Member, Prop, or Set",
    [
      el("div", { className: "field" }, el("label", { text: "Category" }), kindSel),
      el("div", { className: "field" }, el("label", { text: "Name" }), nameInp),
      el("div", { className: "field" }, el("label", { text: "Visual Description" }), descInp),
      actingField,
    ],
    [
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Add Asset",
        onClick: async () => {
          const desc = descInp.value.trim();
          try {
            await apiPost(`/api/projects/${projectId}/assets`, {
              kind: kindSel.value,
              name: nameInp.value.trim(),
              description: desc,
              visual_prompt: `Clean isolated ${kindSel.value} reference of ${nameInp.value.trim()}: ${desc}. Zero unwanted stray people.`,
              acting_style: kindSel.value === "character" ? actingInp.value.trim() : "",
            });
            closeModal();
            await refreshWorkspace();
            showToast("Added to Cast, Props & Sets.");
          } catch (err) {
            showToast(err.message, true);
          }
        },
      }),
    ]
  );
}

function formatScrubTime(sec, showTenths = false) {
  const safe = Number.isFinite(sec) && sec > 0 ? sec : 0;
  const mins = Math.floor(safe / 60);
  const rem = safe - mins * 60;
  if (showTenths) {
    const whole = Math.floor(rem);
    const tenths = Math.floor((rem - whole) * 10);
    return `${mins}:${String(whole).padStart(2, "0")}.${tenths}`;
  }
  return `${mins}:${String(Math.floor(rem)).padStart(2, "0")}`;
}

/**
 * Always-visible, smooth draggable timeline transport bar synced bidirectionally
 * with an HTML5 <video> element (supports click/drag scrubbing, frame/time stepping,
 * live timecode, and optional scene-chapter indicators).
 */
function buildVideoScrubberBar(videoEl, options = {}) {
  const fallbackDuration = Number(options.fallbackDurationSec || 0);
  const showTenths = Boolean(options.showTenths);
  const frameStep = Boolean(options.frameStep);
  const jumpStepSec = Number(options.jumpStepSec || (frameStep ? 0.5 : 5));
  const sceneOffsets = Array.isArray(options.sceneOffsets) ? options.sceneOffsets : [];
  const totalPlannedSec = sceneOffsets.reduce((acc, s) => acc + (Number(s.duration) || 0), 0);

  let dragging = false;
  let wasPlayingBeforeDrag = false;
  let seekLockTarget = null;
  let seekLockUntil = 0;
  let lastIssuedSeekSec = null;
  let rafSeekId = null;
  let queuedSliderSec = null;

  const getDuration = () => {
    if (Number.isFinite(videoEl.duration) && videoEl.duration > 0) {
      return videoEl.duration;
    }
    return fallbackDuration > 0 ? fallbackDuration : 0;
  };

  const playBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-xs cinema-scrub-play-btn",
    text: "▶ Play",
    "aria-label": "Play or pause video",
  });

  const rangeInp = el("input", {
    type: "range",
    className: "cinema-scrubber-range",
    min: "0",
    max: "1000",
    step: "1",
    value: "0",
    "aria-label": options.ariaLabel || "Video timeline scrubber",
  });

  const timecodeEl = el("span", {
    className: "cinema-scrub-timecode",
    text: `${formatScrubTime(0, showTenths)} / ${formatScrubTime(fallbackDuration, showTenths)}`,
  });

  const chapterPillEl = sceneOffsets.length
    ? el("span", { className: "badge badge-muted cinema-scrub-chapter", text: sceneOffsets[0].label })
    : null;

  function findChapterAt(currentSec, dur) {
    if (!sceneOffsets.length) return null;
    const scale = totalPlannedSec > 0 && dur > 0 ? dur / totalPlannedSec : 1;
    let active = sceneOffsets[0];
    for (const item of sceneOffsets) {
      if (currentSec >= item.start * scale - 0.15) {
        active = item;
      } else {
        break;
      }
    }
    return active;
  }

  function syncUI(overrideSec = null) {
    const dur = getDuration();
    const lockActive =
      seekLockTarget !== null && (videoEl.seeking || performance.now() < seekLockUntil);
    const ct =
      overrideSec !== null
        ? overrideSec
        : lockActive
        ? seekLockTarget
        : Number(videoEl.currentTime || 0);
    const clamped = dur > 0 ? Math.max(0, Math.min(dur, ct)) : Math.max(0, ct);
    timecodeEl.textContent = `${formatScrubTime(clamped, showTenths)} / ${formatScrubTime(dur, showTenths)}`;
    if (!dragging && dur > 0) {
      rangeInp.value = String(Math.round((clamped / dur) * 1000));
    }
    playBtn.textContent = videoEl.paused || videoEl.ended ? "▶ Play" : "❚❚ Pause";
    if (chapterPillEl) {
      const ch = findChapterAt(clamped, dur);
      if (ch) chapterPillEl.textContent = ch.label;
    }
  }

  function applySeekNow(targetSec, { pauseFirst = false, force = false } = {}) {
    if (pauseFirst && !videoEl.paused) {
      try {
        videoEl.pause();
      } catch (_) {}
    }
    const dur = getDuration();
    const clamped = dur > 0 ? Math.max(0, Math.min(dur, targetSec)) : Math.max(0, targetSec);
    if (!force && lastIssuedSeekSec !== null && Math.abs(clamped - lastIssuedSeekSec) < 0.015) {
      syncUI(clamped);
      return;
    }
    lastIssuedSeekSec = clamped;
    seekLockTarget = clamped;
    seekLockUntil = performance.now() + 1500;
    if (Number.isFinite(videoEl.duration) && videoEl.duration > 0) {
      try {
        videoEl.currentTime = clamped;
      } catch (_) {}
    } else {
      const applyOnceLoaded = () => {
        if (Number.isFinite(videoEl.duration) && videoEl.duration > 0) {
          videoEl.currentTime = Math.max(0, Math.min(videoEl.duration, clamped));
        }
        syncUI();
      };
      videoEl.addEventListener("loadedmetadata", applyOnceLoaded, { once: true });
      try {
        videoEl.load();
      } catch (_) {}
    }
    syncUI(clamped);
  }

  function scheduleSliderSeek() {
    const dur = getDuration();
    if (dur <= 0) return;
    queuedSliderSec = (Number(rangeInp.value) / 1000) * dur;
    syncUI(queuedSliderSec);
    if (rafSeekId !== null) return;
    rafSeekId = window.requestAnimationFrame(() => {
      rafSeekId = null;
      if (queuedSliderSec !== null) {
        const target = queuedSliderSec;
        queuedSliderSec = null;
        applySeekNow(target);
      }
    });
  }

  function beginDrag() {
    if (dragging) return;
    dragging = true;
    state.scrubbingVideo = true;
    wasPlayingBeforeDrag = !videoEl.paused && !videoEl.ended;
    if (wasPlayingBeforeDrag) {
      try {
        videoEl.pause();
      } catch (_) {}
    }
    window.addEventListener("pointerup", finishDrag, { once: true });
    window.addEventListener("pointercancel", finishDrag, { once: true });
    window.addEventListener("mouseup", finishDrag, { once: true });
    window.addEventListener("touchend", finishDrag, { once: true });
  }

  function finishDrag() {
    if (!dragging) return;
    dragging = false;
    state.scrubbingVideo = false;
    window.removeEventListener("pointerup", finishDrag);
    window.removeEventListener("pointercancel", finishDrag);
    window.removeEventListener("mouseup", finishDrag);
    window.removeEventListener("touchend", finishDrag);
    if (rafSeekId !== null) {
      window.cancelAnimationFrame(rafSeekId);
      rafSeekId = null;
    }
    const dur = getDuration();
    if (dur > 0) {
      const finalSec = (Number(rangeInp.value) / 1000) * dur;
      applySeekNow(finalSec);
    }
    if (wasPlayingBeforeDrag) {
      wasPlayingBeforeDrag = false;
      const playPromise = videoEl.play();
      if (playPromise && typeof playPromise.catch === "function") {
        playPromise.catch(() => {});
      }
    }
    if (state.pendingWorkspaceRefresh) {
      state.pendingWorkspaceRefresh = false;
      renderWorkspace();
    }
  }

  playBtn.addEventListener("click", () => {
    if (videoEl.paused || videoEl.ended) {
      const playPromise = videoEl.play();
      if (playPromise && typeof playPromise.catch === "function") {
        playPromise.catch(() => {});
      }
    } else {
      videoEl.pause();
    }
    syncUI();
  });

  rangeInp.addEventListener("pointerdown", beginDrag);
  rangeInp.addEventListener("mousedown", beginDrag);
  rangeInp.addEventListener("touchstart", beginDrag, { passive: true });
  rangeInp.addEventListener("input", scheduleSliderSeek);
  rangeInp.addEventListener("change", () => {
    if (dragging) {
      finishDrag();
    } else {
      const dur = getDuration();
      if (dur > 0) applySeekNow((Number(rangeInp.value) / 1000) * dur);
    }
  });

  videoEl.addEventListener("seeked", () => {
    seekLockTarget = null;
    seekLockUntil = 0;
    lastIssuedSeekSec = null;
    syncUI();
  });
  for (const ev of ["loadedmetadata", "durationchange", "timeupdate", "play", "pause", "ended"]) {
    videoEl.addEventListener(ev, () => syncUI());
  }

  const seekToSeconds = (sec, opts) => applySeekNow(sec, { ...(opts || {}), force: true });

  const nudgeBtns = [];
  if (frameStep) {
    nudgeBtns.push(
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-xs",
        text: `−${jumpStepSec}s`,
        title: `Jump back ${jumpStepSec} seconds`,
        onClick: () => seekToSeconds((videoEl.currentTime || 0) - jumpStepSec),
      }),
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-xs",
        text: "‹ 1f",
        title: "Step back 1 frame (1/24s)",
        onClick: () => seekToSeconds((videoEl.currentTime || 0) - 1 / 24, { pauseFirst: true }),
      }),
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-xs",
        text: "1f ›",
        title: "Step forward 1 frame (1/24s)",
        onClick: () => seekToSeconds((videoEl.currentTime || 0) + 1 / 24, { pauseFirst: true }),
      }),
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-xs",
        text: `+${jumpStepSec}s`,
        title: `Jump forward ${jumpStepSec} seconds`,
        onClick: () => seekToSeconds((videoEl.currentTime || 0) + jumpStepSec),
      })
    );
  } else {
    nudgeBtns.push(
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-xs",
        text: `−${jumpStepSec}s`,
        title: `Jump back ${jumpStepSec} seconds`,
        onClick: () => seekToSeconds((videoEl.currentTime || 0) - jumpStepSec),
      }),
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-xs",
        text: `+${jumpStepSec}s`,
        title: `Jump forward ${jumpStepSec} seconds`,
        onClick: () => seekToSeconds((videoEl.currentTime || 0) + jumpStepSec),
      })
    );
  }

  const bar = el(
    "div",
    { className: "cinema-scrubber-bar" },
    el("div", { className: "cinema-scrub-controls" }, playBtn, ...nudgeBtns),
    el("div", { className: "cinema-scrub-track-wrap" }, rangeInp),
    el("div", { className: "cinema-scrub-meta" }, chapterPillEl, timecodeEl)
  );

  bar.seekTo = (sec, opts) => seekToSeconds(sec, opts);
  bar.getDuration = getDuration;
  syncUI();
  return bar;
}

// ==================== STAGE 4: MASTER-DETAIL SCENE DIRECTOR ====================

function buildStage4ScenesDirectorView() {
  const { project, assets, scenes } = state.workspace;
  const storyScenes = Array.isArray(state.workspace.story_scenes) ? state.workspace.story_scenes : [];
  if (!scenes.length) {
    return el("div", { className: "panel", text: "Create your storyboard in Step 1 first." });
  }
  syncActiveSceneSelection();
  const activeIdx = Math.max(0, scenes.findIndex((s) => s.id === state.activeSceneId));
  const scene = scenes[activeIdx];
  const castAssets = assets.filter((a) => a.kind !== "style_key");
  const assetsById = new Map(assets.map((a) => [a.id, a]));
  const storySceneById = new Map(storyScenes.map((ss) => [ss.id, ss]));
  const activeStoryScene = scene.story_scene_id ? storySceneById.get(scene.story_scene_id) || null : null;
  const activeShotNum = Number(scene.shot_index_in_scene || 0) || scene.scene_index;
  const prevSceneObj = activeIdx > 0 ? scenes[activeIdx - 1] : null;
  const nextSceneObj = activeIdx + 1 < scenes.length ? scenes[activeIdx + 1] : null;
  const prevSameSceneShot =
    prevSceneObj && scene.story_scene_id && prevSceneObj.story_scene_id === scene.story_scene_id
      ? prevSceneObj
      : null;
  const nextSameSceneShot =
    nextSceneObj && scene.story_scene_id && nextSceneObj.story_scene_id === scene.story_scene_id
      ? nextSceneObj
      : null;
  const formatShotCode = (sc) => {
    const ss = sc && sc.story_scene_id ? storySceneById.get(sc.story_scene_id) : null;
    if (ss && sc.shot_index_in_scene) {
      return `Shot ${ss.scene_number}.${sc.shot_index_in_scene}`;
    }
    return `Shot ${sc.scene_index}`;
  };
  const allRendered = scenes.every((s) => Boolean(s.video_media_id));
  const renderedCount = scenes.filter((s) => Boolean(s.video_media_id)).length;

  const sceneStatusById = new Map(scenes.map((sc) => [sc.id, getSceneMediaStatus(sc)]));
  const activeSt = sceneStatusById.get(scene.id) || getSceneMediaStatus(scene);
  const renderingSceneCount = Array.from(sceneStatusById.values()).filter((st) => st.videoState === "running").length;
  const queuedSceneCount = Array.from(sceneStatusById.values()).filter((st) => st.videoState === "queued").length;
  const unrenderedActionCount = Array.from(sceneStatusById.values()).filter(
    (st) => st.videoState === "action_needed" || st.videoState === "failed"
  ).length;

  const activeSceneBatchJob = getActiveJobs().find((j) => j.job_type === "scene_batch");
  const isSceneBatchActive = Boolean(activeSceneBatchJob) || state.renderingSceneBatch;
  const sbMeta = (activeSceneBatchJob && activeSceneBatchJob.meta && typeof activeSceneBatchJob.meta === "object")
    ? activeSceneBatchJob.meta
    : {};
  const sbDone = Array.isArray(sbMeta.completed_ids) ? sbMeta.completed_ids.length : 0;
  const sbTotal = Number(sbMeta.total || 0);

  const activeTtsBatchJob = getActiveJobs().find((j) => j.job_type === "tts_batch");
  const isTtsBatchActive = Boolean(activeTtsBatchJob) || state.voicingSceneBatch;
  const tbMeta = (activeTtsBatchJob && activeTtsBatchJob.meta && typeof activeTtsBatchJob.meta === "object")
    ? activeTtsBatchJob.meta
    : {};
  const tbDone = Array.isArray(tbMeta.completed_ids) ? tbMeta.completed_ids.length : 0;
  const tbTotal = Number(tbMeta.total || 0);

  const activeTightenBatchJob = getActiveJobs().find((j) => j.job_type === "tighten_batch");
  const isTightenBatchActive = Boolean(activeTightenBatchJob) || state.tighteningSceneBatch;
  const tgMeta = (activeTightenBatchJob && activeTightenBatchJob.meta && typeof activeTightenBatchJob.meta === "object")
    ? activeTightenBatchJob.meta
    : {};
  const tgRunning = Array.isArray(tgMeta.running_ids) ? tgMeta.running_ids : [];
  const tgQueued = Array.isArray(tgMeta.queued_ids) ? tgMeta.queued_ids : [];
  const tgDone = Array.isArray(tgMeta.completed_ids) ? tgMeta.completed_ids.length : 0;
  const tgTotal = Number(tgMeta.total || 0);

  const step4StyleCfg = state.workspace.style_config || project.style_config || {};
  const step4AudCfg = step4StyleCfg.audio || {};
  const step4NarrationMode = step4AudCfg.narration_mode === "native_omni" ? "native_omni" : "separate_tts";
  const hasSceneNarration = Boolean((scene.narration_text || "").trim());
  const audioFit = scene.audio_fit || {};
  const isAudioOverflow = hasSceneNarration && audioFit.status === "overflow";
  const isAudioTight = hasSceneNarration && audioFit.status === "tight";
  const overflowingScenes = scenes.filter((sc) => sc.audio_fit && sc.audio_fit.status === "overflow");
  const overflowingSceneCount = overflowingScenes.length;

  async function triggerTightenNarration(btnEl) {
    if (btnEl) {
      btnEl.disabled = true;
      btnEl.textContent = "Tightening…";
    }
    try {
      const res = await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/tighten-narration`, {
        revoice: step4NarrationMode === "separate_tts",
      });
      await refreshWorkspace();
      showToast((res && res.message) || `Tightened Scene ${scene.scene_index} narration to fit clip.`);
    } catch (err) {
      showToast(err.message || "Could not tighten narration.", true);
      if (btnEl) {
        btnEl.disabled = false;
        btnEl.textContent = "✂ Tighten to Fit";
      }
    }
  }

  async function triggerTightenAllOverflowing() {
    if (isTightenBatchActive) return;
    ensureEventsConnected(project.id);
    state.tighteningSceneBatch = true;
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/scenes/tighten-all`, {});
      if (res && res.job) {
        registerStartedJob(res.job);
        showToast(res.job.message || "Tightening overflowing scenes...");
      } else {
        state.tighteningSceneBatch = false;
        renderWorkspace();
        showToast((res && res.message) || "All scenes already fit within 15s.");
      }
    } catch (err) {
      state.tighteningSceneBatch = false;
      renderWorkspace();
      showToast(err.message || "Failed to tighten scenes.", true);
    }
  }

  async function triggerSceneVideoRender(targetScene) {
    const st = getSceneMediaStatus(targetScene);
    if (st.isVideoBusy) return;
    ensureEventsConnected(project.id);
    state.renderingSceneIds.add(targetScene.id);
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/scenes/${targetScene.id}/generate`, {});
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast(`Rendering Scene ${targetScene.scene_index}...`);
    } catch (err) {
      state.renderingSceneIds.delete(targetScene.id);
      renderWorkspace();
      showToast(err.message || `Failed to render Scene ${targetScene.scene_index}.`, true);
    }
  }

  async function triggerSceneTtsGenerate(targetScene) {
    const st = getSceneMediaStatus(targetScene);
    if (st.isTtsBusy) return;
    state.voicingSceneIds.add(targetScene.id);
    renderWorkspace();
    try {
      await apiPost(`/api/projects/${project.id}/scenes/${targetScene.id}/tts`, {});
      state.voicingSceneIds.delete(targetScene.id);
      await refreshWorkspace();
      showToast(`Scene ${targetScene.scene_index} voiceover ready.`);
    } catch (err) {
      state.voicingSceneIds.delete(targetScene.id);
      renderWorkspace();
      showToast(err.message || `Failed to voice Scene ${targetScene.scene_index}.`, true);
    }
  }

  async function triggerRenderAllScenes() {
    if (isSceneBatchActive) return;
    ensureEventsConnected(project.id);
    state.renderingSceneBatch = true;
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/scenes/generate-all`, {});
      if (res && res.job) {
        registerStartedJob(res.job);
        showToast(res.job.message || "Queued scene renders...");
      } else {
        state.renderingSceneBatch = false;
        renderWorkspace();
        showToast((res && res.message) || "All scenes are already approved.");
      }
    } catch (err) {
      state.renderingSceneBatch = false;
      renderWorkspace();
      showToast(err.message || "Failed to queue scene renders.", true);
    }
  }

  async function triggerVoiceAllScenes() {
    if (isTtsBatchActive) return;
    ensureEventsConnected(project.id);
    state.voicingSceneBatch = true;
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/scenes/tts-all`, {});
      if (res && res.job) {
        registerStartedJob(res.job);
        showToast(res.job.message || "Queued voiceovers...");
      } else {
        state.voicingSceneBatch = false;
        renderWorkspace();
        showToast((res && res.message) || "No narrator lines to voice.");
      }
    } catch (err) {
      state.voicingSceneBatch = false;
      renderWorkspace();
      showToast(err.message || "Failed to queue voiceovers.", true);
    }
  }

  // Compact voice switcher pill (all 30 official Gemini TTS voices)
  const voices = (state.session && state.session.narrator_voices) || getVoiceCatalog().map((v) => v.name);
  const voiceSel = el(
    "select",
    {
      className: "pill-select",
      title: `Locked narrator voice across all scenes (${voices.length} Gemini TTS voices)`,
      onChange: async () => {
        await apiPost(`/api/projects/${project.id}/settings`, {
          narrator_voice: voiceSel.value,
        });
        await refreshWorkspace();
        showToast(`Narrator voice locked to ${voiceSel.value}`);
      },
    },
    ...voices.map((v) => {
      const opt = el("option", { value: v, text: `Voice: ${formatVoiceOptionLabel(v)}` });
      if (v === project.narrator_voice) opt.selected = true;
      return opt;
    })
  );

  // Horizontal clickable Scene -> Shot Strip (grouped by constant-set Story Scene)
  const strip = el("div", { className: "scene-strip" });
  const buildShotPillBtn = (sc) => {
    const isSelected = sc.id === scene.id;
    const scSt = sceneStatusById.get(sc.id) || getSceneMediaStatus(sc);
    let statusLabel;
    let pillStatusCls = "scene-pill-status";
    let cardStateCls = "";

    const scFit = sc.audio_fit || {};
    if (scSt.videoState === "running") {
      statusLabel = "● Rendering";
      pillStatusCls = "scene-pill-status is-running";
      cardStateCls = "is-running";
    } else if (scSt.videoState === "queued") {
      statusLabel = scSt.queuePos ? `◌ Queue #${scSt.queuePos}` : "◌ Queued";
      pillStatusCls = "scene-pill-status is-queued";
      cardStateCls = "is-queued";
    } else if (tgRunning.includes(sc.id)) {
      statusLabel = "● Tightening";
      pillStatusCls = "scene-pill-status is-running";
      cardStateCls = "is-running";
    } else if (tgQueued.includes(sc.id)) {
      statusLabel = "◌ Tighten Queued";
      pillStatusCls = "scene-pill-status is-queued";
      cardStateCls = "is-queued";
    } else if (!sc.video_media_id && scFit.exceeds_max_clip) {
      statusLabel = `⚠ ${Number(scFit.effective_audio_sec || 0).toFixed(1)}s > 15s`;
      pillStatusCls = "scene-pill-status is-failed";
      cardStateCls = "is-failed";
    } else if (scSt.videoState === "failed") {
      statusLabel = "! Failed";
      pillStatusCls = "scene-pill-status is-failed";
      cardStateCls = "is-failed";
    } else if (sc.status === "approved") {
      statusLabel = "✓ Approved";
      pillStatusCls = "scene-pill-status is-pass";
    } else if (sc.video_media_id) {
      statusLabel = scFit.status === "overflow" ? "⚠ VO > Video" : "Ready";
      pillStatusCls = scFit.status === "overflow" ? "scene-pill-status is-action" : "scene-pill-status is-pass";
    } else if (scSt.ttsState === "running") {
      statusLabel = "● Voicing";
      pillStatusCls = "scene-pill-status is-running";
      cardStateCls = "is-running";
    } else if (scSt.ttsState === "queued") {
      statusLabel = "◌ Voice Queued";
      pillStatusCls = "scene-pill-status is-queued";
      cardStateCls = "is-queued";
    } else {
      statusLabel = "Needs Render";
      pillStatusCls = "scene-pill-status is-action";
      cardStateCls = "is-action";
    }

    const scMode = resolveClientSceneAudioMode(sc);
    const scCont = sc.continuity_info || {};
    const hasActiveAnchor = Boolean(scCont.active_anchor_media_id || sc.anchor_frame_media_id);
    const anchorIcon = hasActiveAnchor ? "🔗 " : "";
    const pillTitlePrefix = `${anchorIcon}${scMode === "music_action" ? "♪ " : ""}`;
    const pillCls = ["scene-pill-card", isSelected ? "active" : "", cardStateCls].filter(Boolean).join(" ");
    return el(
      "button",
      {
        type: "button",
        className: pillCls,
        onClick: () => {
          state.activeSceneId = sc.id;
          renderAll();
        },
      },
      el(
        "div",
        { className: "scene-pill-top" },
        el("span", { text: `${formatShotCode(sc)} • ${sc.duration_sec}s` }),
        el("span", { className: pillStatusCls, text: statusLabel })
      ),
      el("div", { className: "scene-pill-name", text: `${pillTitlePrefix}${sc.title}` })
    );
  };

  if (storyScenes.length > 0) {
    const groupedClusters = [];
    const clusterByKey = new Map();
    for (const sc of scenes) {
      const ss = sc.story_scene_id ? storySceneById.get(sc.story_scene_id) || null : null;
      const key = ss ? ss.id : `__ungrouped_${sc.id}`;
      if (!clusterByKey.has(key)) {
        const entry = { storyScene: ss, shots: [] };
        clusterByKey.set(key, entry);
        groupedClusters.push(entry);
      }
      clusterByKey.get(key).shots.push(sc);
    }

    for (const grp of groupedClusters) {
      const ss = grp.storyScene;
      const isClusterActive = grp.shots.some((sh) => sh.id === scene.id);
      if (ss) {
        const clusterCls = ["scene-group-cluster", isClusterActive ? "is-active-scene" : ""].filter(Boolean).join(" ");
        strip.appendChild(
          el(
            "div",
            { className: clusterCls },
            el(
              "button",
              {
                type: "button",
                className: "scene-group-header",
                title: `Scene ${ss.scene_number}: ${ss.title} (${grp.shots.length} shot${grp.shots.length === 1 ? "" : "s"})`,
                onClick: () => {
                  if (grp.shots.length) {
                    state.activeSceneId = grp.shots[0].id;
                    renderAll();
                  }
                },
              },
              el("span", {
                className: "scene-group-title",
                text: `SCENE ${ss.scene_number}: ${ss.title}`,
              }),
              el(
                "span",
                { className: "btn-row" },
                ss.master_plate_media_id
                  ? el("span", { className: "badge badge-pass", text: "Plate ✓" })
                  : null,
                el("span", {
                  className: "badge badge-muted",
                  text: `${grp.shots.length} shot${grp.shots.length === 1 ? "" : "s"}`,
                })
              )
            ),
            el("div", { className: "scene-group-shots" }, ...grp.shots.map(buildShotPillBtn))
          )
        );
      } else {
        for (const sh of grp.shots) {
          strip.appendChild(buildShotPillBtn(sh));
        }
      }
    }
  } else {
    for (const sc of scenes) {
      strip.appendChild(buildShotPillBtn(sc));
    }
  }

  // Resolve this scene's active audio mode and Bus 3 music source for synced live preview & controls
  const activeSceneAudioMode = resolveClientSceneAudioMode(scene);
  const step4MusicCfg = (step4StyleCfg && step4StyleCfg.music) || {};
  const filmScoreEnabled = step4MusicCfg.enabled !== false;
  const filmScoreMediaId = filmScoreEnabled ? step4MusicCfg.media_id || null : null;
  const sceneMusicSource = ["film_score", "scene_cue", "none"].includes(scene.music_source)
    ? scene.music_source
    : "film_score";

  // Cumulative timeline offset (seconds) for seamless continuous Film Score preview
  let autoMusicTimelineOffsetSec = 0;
  for (let i = 0; i < activeIdx; i += 1) {
    const prevDur = Number(scenes[i].duration_sec || 8);
    autoMusicTimelineOffsetSec += Math.max(0.5, prevDur - 0.25);
  }
  const effectiveMusicOffsetSec =
    scene.music_offset_sec !== null && scene.music_offset_sec !== undefined && scene.music_offset_sec !== ""
      ? Math.max(0, Number(scene.music_offset_sec) || 0)
      : sceneMusicSource === "scene_cue"
      ? 0
      : autoMusicTimelineOffsetSec;

  let previewMusicSpec = null;
  if (activeSceneAudioMode !== "ambient_only" && sceneMusicSource !== "none") {
    if (sceneMusicSource === "scene_cue" && scene.music_media_id) {
      previewMusicSpec = {
        mediaId: scene.music_media_id,
        offsetSec: effectiveMusicOffsetSec,
        label: "Custom Scene Cue",
        source: "scene_cue",
      };
    } else if (filmScoreMediaId) {
      previewMusicSpec = {
        mediaId: filmScoreMediaId,
        offsetSec: effectiveMusicOffsetSec,
        label: "Continuous Film Score",
        source: "film_score",
      };
    }
  }

  // Focused Single-Scene Cinema Stage
  const cinemaCls = [
    "cinema-frame",
    activeSt.videoState === "running"
      ? "media-state-running"
      : activeSt.videoState === "queued"
      ? "media-state-queued"
      : activeSt.videoState === "failed"
      ? "media-state-failed"
      : "",
  ]
    .filter(Boolean)
    .join(" ");
  const cinema = el("div", { className: cinemaCls });
  cinema.appendChild(
    infoIcon(() => {
      const m = activeModels();
      const sCfg = state.workspace.style_config || project.style_config || {};
      const tmp = sCfg.temporal || {};
      const prevScene = activeIdx > 0 ? scenes[activeIdx - 1] : null;
      const prevQa = (prevScene && prevScene.qa_report) || {};
      const linkedAssets = (scene.asset_ids || [])
        .map((id) => castAssets.find((a) => a.id === id))
        .filter(Boolean);
      const linkedNames = linkedAssets.map((a) => a.name);
      const linkedActing = linkedAssets
        .filter((a) => a.kind === "character" && a.character_profile && a.character_profile.acting_style)
        .map((a) => `${a.name}: ${a.character_profile.acting_style}`);
      const totalImgRefs = linkedNames.length + 1;
      return {
        title: `Scene ${scene.scene_index} • Video Render Provenance`,
        stageLabel: "Step 4 of 5 • Gemini Omni Video Generation",
        summary:
          "Scene clips are generated by Gemini Omni 1.2 Flash from a deterministically compiled 4-part prompt (REFERENCES / SEQUENCE / EACH SHOT / SOUND) anchored to your Style Key, up to 5 Cast/Set references, and each character's physical Acting Style.",
        models: [
          { role: "Video Synthesis", model: m.video, detail: `Renders ${scene.duration_sec}s clip (${project.aspect_ratio}, ${project.resolution}) with multi-reference visual & temporal locking.` },
          { role: "4-Part Prompt Compiler", model: "StoryCraft Compiler", detail: "Compiles REFERENCES, SEQUENCE, EACH SHOT (with Character Acting & Physicality), SOUND + Rigid World-Lock + active Failure Rulebook." },
          { role: "End-Frame Extraction & QA", model: m.vision_qa, detail: "Captures final frame for continuity handoff to the next scene and runs 4-axis Clip QA." },
        ],
        skillIds: ["omni-cinematic-direction", "character-acting-physicality", "voice-dialogue-and-narration", "causal-physics-world-lock", "rai-safe-prompt-craft", "ai-actor-performance", "two-character-blocking", "start-frame-cast-binding", "video-qa-continuity"],
        playbookId: project.pacing_template,
        steps: [
          "Audio-First Sizing: generates/measures this scene's TTS narration WAV first and sets clip duration cleanly to 3–15s.",
          `Attaches ${totalImgRefs}/6 reference images (Slot 1: Master Style Key${linkedNames.length ? `; Slots 2–${totalImgRefs}: ${linkedNames.join(", ")}` : ""}).`,
          linkedActing.length
            ? `Shapes character movement in EACH SHOT using ${linkedActing.length} Step 3 Character Acting profile(s).`
            : "Ready to shape character movement automatically whenever a linked character has an Acting Style in Step 3.",
          tmp.use_video_reference && tmp.media_id
            ? "Attaches your Step 2 Temporal reference video for matched camera trajectory and pacing."
            : "Compiles your Step 2 Temporal motion prompt directly into the SEQUENCE block.",
          "Enforces Rigid World-Lock (stationary props stay anchored in world space) and Cause → Contact → Effect physics, while keeping Omni SOUND strictly speech-free.",
          prevQa.observed_end_state
            ? `Injected continuity handoff from Scene ${prevScene.scene_index}'s observed end state.`
            : "Extracts the final frame after rendering to support continuity handoff to the following scene.",
        ],
        facts: [
          ["Clip Duration & Format", `${scene.duration_sec}s • ${project.aspect_ratio} • ${project.resolution}`],
          ["Reference Image Slots", `${totalImgRefs}/6 (${linkedNames.length ? linkedNames.join(", ") : "Master Style Key only"})`],
          ["Character Acting Active", linkedActing.length ? linkedActing.join(" | ") : "None attached"],
          ["Temporal Video Ref", tmp.use_video_reference && tmp.media_id ? "Attached" : "Prompt-guided"],
          ["Render Status", scene.video_media_id ? `Rendered (${scene.status})` : "Not rendered yet"],
        ],
        promptLabel: "Inspect Compiled 4-Part Video Prompt",
        promptText: scene.compiled_prompt || "(Not compiled yet)",
      };
    }, "craft-info-btn-overlay")
  );
  let musicPreviewBar = null;
  let frameCaptureBar = null;
  let sceneScrubberBar = null;
  if (scene.video_media_id) {
    const sceneVideoEl = el("video", {
      src: `/api/media/${scene.video_media_id}`,
      controls: "true",
      playsinline: "true",
      preload: "auto",
    });
    cinema.appendChild(sceneVideoEl);
    sceneScrubberBar = buildVideoScrubberBar(sceneVideoEl, {
      fallbackDurationSec: Number(scene.duration_sec || 8),
      showTenths: true,
      frameStep: true,
      jumpStepSec: 0.5,
      ariaLabel: `Timeline scrubber for ${scene.title}`,
    });

    if (nextSameSceneShot || activeStoryScene) {
      const nextShotLbl = nextSameSceneShot ? formatShotCode(nextSameSceneShot) : "";
      const upscale2kChk = el("input", { type: "checkbox", checked: "true" });
      const upscaleToggleLbl = el(
        "label",
        {
          className: "frame-upscale-toggle",
          title:
            "When enabled, upscales the captured video frame via Nano Banana Pro (2K, ~2752×1536) to remove compression softness before binding it as a reference plate.",
        },
        upscale2kChk,
        el("span", { text: "Crisp 2K Upscale" })
      );

      const captureBtns = [upscaleToggleLbl];
      if (nextSameSceneShot) {
        captureBtns.push(
          el("button", {
            type: "button",
            className: "btn btn-primary btn-xs",
            text: `Use Current Frame for ${nextShotLbl}`,
            title: `Capture the paused frame (upscaled to crisp 2K when checked) as ${nextShotLbl}'s continuity anchor`,
            onClick: async (e) => {
              const btn = e.currentTarget;
              const prevText = btn.textContent;
              try {
                sceneVideoEl.pause();
              } catch (_) {}
              const captureTs = Number(sceneVideoEl.currentTime || 0);
              const doUpscale = Boolean(upscale2kChk.checked);
              btn.disabled = true;
              btn.textContent = doUpscale
                ? `Upscaling @ ${captureTs.toFixed(1)}s to 2K…`
                : `Capturing @ ${captureTs.toFixed(1)}s…`;
              try {
                const res = await apiPost(
                  `/api/projects/${project.id}/scenes/${nextSameSceneShot.id}/capture-anchor-frame`,
                  {
                    source_scene_id: scene.id,
                    timestamp_sec: captureTs,
                    upscale: doUpscale,
                  }
                );
                await refreshWorkspace();
                showToast(
                  (res && res.message) ||
                    `Captured frame @ ${captureTs.toFixed(1)}s for ${nextShotLbl}.`
                );
              } catch (err) {
                showToast(err.message || "Could not capture frame.", true);
                btn.disabled = false;
                btn.textContent = prevText;
              }
            },
          })
        );
      }
      if (activeStoryScene) {
        captureBtns.push(
          el("button", {
            type: "button",
            className: "btn btn-secondary btn-xs",
            text: `Use as Scene ${activeStoryScene.scene_number} Master Plate`,
            title: `Capture the paused frame, upscale it crisp to 2K, and lock it as Scene ${activeStoryScene.scene_number}'s shared Master Blocking Plate across all shots in this set`,
            onClick: async (e) => {
              const btn = e.currentTarget;
              const prevText = btn.textContent;
              try {
                sceneVideoEl.pause();
              } catch (_) {}
              const captureTs = Number(sceneVideoEl.currentTime || 0);
              const doUpscale = Boolean(upscale2kChk.checked);
              btn.disabled = true;
              btn.textContent = doUpscale
                ? `Upscaling to 2K Master Plate…`
                : `Capturing Master Plate…`;
              try {
                const res = await apiPost(
                  `/api/projects/${project.id}/scenes/story-scenes/${activeStoryScene.id}/capture-master-plate`,
                  {
                    source_scene_id: scene.id,
                    timestamp_sec: captureTs,
                    upscale: doUpscale,
                  }
                );
                await refreshWorkspace();
                showToast(
                  (res && res.message) ||
                    `Locked crisp frame @ ${captureTs.toFixed(1)}s as Scene ${activeStoryScene.scene_number} Master Plate.`
                );
              } catch (err) {
                showToast(err.message || "Could not capture Master Plate frame.", true);
                btn.disabled = false;
                btn.textContent = prevText;
              }
            },
          })
        );
      }
      if (nextSameSceneShot) {
        captureBtns.push(
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-xs",
            text: `Open ${nextShotLbl} →`,
            onClick: () => {
              state.activeSceneId = nextSameSceneShot.id;
              renderAll();
            },
          })
        );
      }

      const captureSubtitle = nextSameSceneShot
        ? `Pause on a clean frame to upscale crisp to 2K and bind it to ${nextShotLbl} (${nextSameSceneShot.title}) or as Scene ${activeStoryScene ? activeStoryScene.scene_number : ""} Master Plate.`
        : `Pause on a sharp frame to upscale crisp to 2K and lock it as Scene ${activeStoryScene.scene_number}'s shared Master Blocking Plate.`;

      frameCaptureBar = el(
        "div",
        { className: "frame-capture-bar" },
        el(
          "div",
          { className: "btn-row" },
          el("span", { className: "badge badge-accent", text: "Scene Continuity" }),
          el("span", {
            className: "card-subtitle",
            text: captureSubtitle,
          })
        ),
        el("div", { className: "btn-row" }, ...captureBtns)
      );
    }

    if (previewMusicSpec) {
      musicPreviewBar = el(
        "div",
        { className: "music-preview-bar" },
        el(
          "div",
          { className: "btn-row" },
          el("span", { className: "badge badge-muted", text: "Raw Clip Audio (Bus 1)" }),
          el("span", {
            className: "card-subtitle",
            text: `Playing clip dialogue & foley only — ${previewMusicSpec.label} is overlaid continuously across the stitched film in Step 5.`,
          })
        ),
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-xs",
          text: "Open Step 5 Final Mix →",
          onClick: () => {
            state.activeStage = "stage5";
            renderAll();
          },
        })
      );
    }

    if (activeSt.isVideoBusy) {
      cinema.appendChild(
        buildMediaBusyOverlay({
          state: activeSt.videoState,
          label:
            activeSt.videoState === "queued"
              ? activeSt.queuePos
                ? `Queued for Re-render (#${activeSt.queuePos}/${activeSt.queueTotal})`
                : "Queued for Re-render"
              : `Rendering New Take${activeSt.pct ? ` (${activeSt.pct}%)` : "…"}`,
          sublabel: "In progress — no action needed",
        })
      );
    }
  } else if (activeSt.videoState === "running") {
    cinema.appendChild(
      buildMediaStatusBlock({
        state: "running",
        pillText: activeSt.pct ? `Rendering Now • ${activeSt.pct}%` : "Rendering Now",
        title: `Scene ${scene.scene_index}: "${scene.title}"`,
        subtitle: `${activeSt.message || "Gemini Omni is rendering this clip"} — no action needed.`,
      })
    );
  } else if (activeSt.videoState === "queued") {
    const qPill =
      activeSt.queuePos && activeSt.queueTotal
        ? `Queued (#${activeSt.queuePos} of ${activeSt.queueTotal})`
        : "Queued in Render All";
    cinema.appendChild(
      buildMediaStatusBlock({
        state: "queued",
        pillText: qPill,
        title: `Scene ${scene.scene_index}: "${scene.title}"`,
        subtitle: "Included in the active render queue — will start automatically, no action needed.",
      })
    );
  } else if (tgRunning.includes(scene.id)) {
    cinema.appendChild(
      buildMediaStatusBlock({
        state: "running",
        pillText: "Tightening Narration…",
        title: `Scene ${scene.scene_index}: "${scene.title}"`,
        subtitle: "Condensing narration & re-voicing so it fits cleanly inside 15s — no action needed.",
      })
    );
  } else if (tgQueued.includes(scene.id)) {
    cinema.appendChild(
      buildMediaStatusBlock({
        state: "queued",
        pillText: "Queued to Tighten",
        title: `Scene ${scene.scene_index}: "${scene.title}"`,
        subtitle: "Waiting in Tighten All queue — will condense & re-voice automatically, no action needed.",
      })
    );
  } else if (audioFit.exceeds_max_clip) {
    cinema.appendChild(
      buildMediaStatusBlock({
        state: "action_needed",
        pillText: `Auto-Fit Ready • Audio ${audioFit.effective_audio_sec}s > 15s`,
        title: `Scene ${scene.scene_index}: "${scene.title}"`,
        subtitle: "Clicking Render will automatically tighten & re-voice narration to fit inside 15s — or click ✂ Tighten to Fit below to preview the shorter script first.",
        actionLabel: "Auto-Fit & Render Scene",
        onAction: () => triggerSceneVideoRender(scene),
      })
    );
  } else if (activeSt.videoState === "failed") {
    cinema.appendChild(
      buildMediaStatusBlock({
        state: "failed",
        pillText: "! Render Failed — Action Needed",
        title: `Scene ${scene.scene_index}: "${scene.title}"`,
        subtitle: activeSt.error || "This clip failed to render. Click Fix Prompt & Retry to patch automatically.",
        actionLabel: "✨ Fix Prompt & Retry",
        onAction: async (e) => {
          const btn = e.currentTarget;
          btn.disabled = true;
          btn.textContent = "Fixing prompt…";
          try {
            ensureEventsConnected(project.id);
            const res = await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/fix-render-error`, {
              error_message: activeSt.error || "",
              regenerate_immediately: true,
            });
            if (res && res.job) {
              state.renderingSceneIds.add(scene.id);
              registerStartedJob(res.job);
            }
            await refreshWorkspace();
            showToast((res && res.diagnosis) || `Fixed Scene ${scene.scene_index} prompt & started re-render.`);
          } catch (err) {
            showToast(err.message || "Could not auto-fix prompt.", true);
            btn.disabled = false;
            btn.textContent = "✨ Fix Prompt & Retry";
          }
        },
        secondaryActionLabel: "Retry As-Is",
        onSecondaryAction: () => triggerSceneVideoRender(scene),
      })
    );
  } else {
    cinema.appendChild(
      buildMediaStatusBlock({
        state: "action_needed",
        pillText: "Action Needed • Not Rendered Yet",
        title: `Scene ${scene.scene_index}: "${scene.title}"`,
        subtitle: "Not queued — click Render This Scene below, or use Render All Scenes above.",
        actionLabel: "Render This Scene",
        onAction: () => triggerSceneVideoRender(scene),
      })
    );
  }

  // Narration + Audio strip
  const ttsInfoBtn = infoIcon(() => {
    const m = activeModels();
    const sCfg = state.workspace.style_config || project.style_config || {};
    const aud = sCfg.audio || {};
    return {
      title: `Scene ${scene.scene_index} • Narrator Voiceover (Audio-First)`,
      stageLabel: "Step 4 of 5 • Gemini TTS Synthesis",
      summary:
        "Narrator voiceover is synthesized first using your project's locked Gemini TTS voice so the exact measured audio duration drives this scene's video clip length (3–15s).",
      models: [
        { role: "Voiceover Synthesis", model: m.tts, detail: "Generates crisp PCM/WAV audio using SpeechMetadata(style=...) so vocal direction is never spoken aloud." },
      ],
      skillIds: ["narrator-voice-casting", "spoken-dialogue-performance"],
      playbookId: project.pacing_template,
      steps: [
        `Sends the scene narration transcript verbatim with locked voice '${project.narrator_voice || "Charon"}'.`,
        "Passes your Step 2 Narrator Delivery prompt separately in SpeechMetadata so delivery notes shape performance without being read out loud.",
        "Measures the resulting WAV length and automatically sets scene duration = ceil(audio + 1s), clamped to 3–15s.",
        "Automatically clears any stale Step 5 Final Cut MP4 on re-voicing so you never accidentally replay an older take.",
      ],
      facts: [
        ["Locked Voice", project.narrator_voice || "Charon"],
        ["Measured Audio", scene.tts_duration_sec ? `${Number(scene.tts_duration_sec).toFixed(2)}s → ${scene.duration_sec}s clip` : `Estimated ~${scene.duration_sec}s`],
        ["Delivery Direction", aud.prompt || project.narrator_style || "Default"],
      ],
      promptLabel: "Inspect Spoken Transcript",
      promptText: scene.narration_text || "",
    };
  });

  let ttsFitPill = null;
  if (hasSceneNarration) {
    const audioLenStr = audioFit.measured_sec
      ? `${Number(audioFit.measured_sec).toFixed(1)}s`
      : `~${Number(audioFit.estimated_sec || 0).toFixed(1)}s`;
    const limitLabel = scene.video_media_id
      ? `${audioFit.clip_duration_sec || scene.duration_sec}s video`
      : `${audioFit.clip_duration_sec || scene.duration_sec}s slot`;
    if (isAudioOverflow) {
      ttsFitPill = el("span", {
        className: "badge badge-fail",
        title: `Voiceover (${audioLenStr}) exceeds ${audioFit.effective_limit_sec || 15}s limit by ~${audioFit.overflow_sec || 0}s — click Tighten to Fit`,
        text: `⚠ Audio ${audioLenStr} > ${audioFit.effective_limit_sec || 15}s (+${Number(audioFit.overflow_sec || 0).toFixed(1)}s)`,
      });
    } else if (isAudioTight) {
      ttsFitPill = el("span", {
        className: "badge badge-warn",
        text: `Audio ${audioLenStr} / ${limitLabel} (Tight)`,
      });
    } else if (audioFit.measured_sec) {
      ttsFitPill = el("span", {
        className: "badge badge-pass",
        text: `Audio ${audioLenStr} / ${limitLabel} ✓ Fits`,
      });
    } else {
      ttsFitPill = el("span", {
        className: "badge badge-muted",
        text: `Est. ${audioLenStr} / ${limitLabel} (${audioFit.word_count || 0}w)`,
      });
    }
  }

  let ttsStatusPill = null;
  if (activeSt.ttsState === "running") {
    ttsStatusPill = el(
      "span",
      { className: "badge badge-running" },
      el("span", { className: "status-spinner", "aria-hidden": "true" }),
      el("span", { text: "Voicing…" })
    );
  } else if (activeSt.ttsState === "queued") {
    ttsStatusPill = el(
      "span",
      { className: "badge badge-queued" },
      el("span", { className: "status-dot-queued", "aria-hidden": "true" }),
      el("span", { text: "Voice Queued" })
    );
  } else if (activeSt.ttsState === "action_needed" && step4NarrationMode === "separate_tts") {
    ttsStatusPill = el("span", { className: "badge badge-action", text: "Not Voiced" });
  } else if (hasSceneNarration && step4NarrationMode === "native_omni") {
    ttsStatusPill = el("span", { className: "badge badge-teal", text: "Native Omni VO" });
  }

  const defaultDeliveryHint = step4AudCfg.prompt || project.narrator_style || "Warm, clear storytelling narrator";
  const emotionInp = hasSceneNarration
    ? el("input", {
        type: "text",
        className: "emotion-dir-input",
        value: scene.narration_delivery || "",
        placeholder: `Per-scene emotion / pacing (default: ${defaultDeliveryHint.slice(0, 68)})`,
      })
    : null;

  async function saveSceneEmotion(nextVal, autoRevoice = false) {
    const clean = (nextVal || "").trim();
    try {
      await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
        narration_delivery: clean,
      });
      if (autoRevoice && step4NarrationMode === "separate_tts") {
        await triggerSceneTtsGenerate(scene);
      } else {
        await refreshWorkspace();
        showToast(
          clean
            ? `Saved Scene ${scene.scene_index} emotion direction — click Re-voice to audition.`
            : `Reset Scene ${scene.scene_index} delivery to Step 2 default.`
        );
      }
    } catch (err) {
      showToast(err.message || "Failed to save emotion direction.", true);
    }
  }

  if (emotionInp) {
    emotionInp.addEventListener("blur", () => {
      const cur = emotionInp.value.trim();
      if (cur !== (scene.narration_delivery || "").trim()) {
        saveSceneEmotion(cur, false);
      }
    });
  }

  const EMOTION_PRESETS = [
    ["Hushed & tense", "Hushed, intimate, suspenseful whisper with careful slow pauses"],
    ["Warm & wondering", "Warm, gentle, awe-filled storytelling cadence with soft wonder"],
    ["Urgent & brisk", "Brisk, urgent, rising momentum with crisp articulation"],
    ["Solemn & measured", "Solemn, grounded, reflective weight with deliberate pauses"],
    ["Triumphant", "Bright, triumphant, uplifting warmth building to a clear smile"],
  ];

  const emotionControls = hasSceneNarration
    ? el(
        "div",
        { className: "emotion-dir-box" },
        el(
          "div",
          { className: "emotion-dir-row" },
          el("span", { className: "emotion-dir-label", text: "Emotion / Delivery" }),
          emotionInp,
          step4NarrationMode === "separate_tts"
            ? el("button", {
                type: "button",
                className: "btn btn-secondary btn-xs",
                disabled: activeSt.isTtsBusy,
                text: activeSt.isTtsBusy ? "Voicing…" : "Apply & Voice",
                title: "Save this scene's emotional direction and regenerate its Studio TTS voiceover immediately",
                onClick: () => saveSceneEmotion(emotionInp.value, true),
              })
            : null
        ),
        el(
          "div",
          { className: "style-steer-chips" },
          ...EMOTION_PRESETS.map(([lbl, dir]) =>
            el("button", {
              type: "button",
              className: "style-steer-chip",
              text: lbl,
              onClick: () => {
                emotionInp.value = dir;
                saveSceneEmotion(dir, step4NarrationMode === "separate_tts");
              },
            })
          ),
          (scene.narration_delivery || "").trim()
            ? el("button", {
                type: "button",
                className: "style-steer-chip",
                text: "Reset to Step 2",
                onClick: () => {
                  emotionInp.value = "";
                  saveSceneEmotion("", false);
                },
              })
            : null
        )
      )
    : null;

  const overflowBanner = isAudioOverflow
    ? el(
        "div",
        { className: "audio-overflow-banner" },
        el("span", {
          text: audioFit.exceeds_max_clip
            ? `Voiceover (${audioFit.effective_audio_sec}s) exceeds Gemini Omni's 15s max clip length. Tighten to ~${audioFit.max_recommended_words} words so speech never gets cut off.`
            : `Voiceover (${audioFit.effective_audio_sec}s) is longer than this rendered ${audioFit.clip_duration_sec}s clip. Tighten narration to fit or re-render the clip.`,
        }),
        el("button", {
          type: "button",
          className: "btn btn-primary btn-xs",
          text: "✂ Tighten to Fit",
          onClick: (e) => triggerTightenNarration(e.currentTarget),
        })
      )
    : null;

  const dialInfo = scene.dialogue_info || {};
  const hasCharDialogue = Boolean(dialInfo.has_dialogue);
  const dialLines = Array.isArray(dialInfo.dialogue_lines) ? dialInfo.dialogue_lines : [];
  const hasSpeechOverlap = Boolean(dialInfo.overlap_warning && step4NarrationMode === "separate_tts");

  const dialogueModePill = hasCharDialogue
    ? el("span", {
        className: hasSpeechOverlap ? "badge badge-warn" : "badge badge-teal",
        title: hasSpeechOverlap
          ? "On-screen character dialogue and off-screen narrator are both active in this scene"
          : "Characters speak aloud on screen with Gemini Omni lip-sync",
        text: hasSpeechOverlap
          ? "Speech + Narrator Overlap"
          : `On-Screen Speech (${dialLines.length || 1} line${(dialLines.length || 1) === 1 ? "" : "s"}${dialInfo.estimated_dialogue_sec ? ` • ~${dialInfo.estimated_dialogue_sec}s` : ""})`,
      })
    : hasSceneNarration
    ? el("span", {
        className: "badge badge-muted",
        title: "No character speaks on screen in this shot plan — only the off-screen narrator speaks. Open 'Edit Script, Shot Plan & Sound' below to add a spoken character line.",
        text: "Narrator Only (Silent Cast)",
      })
    : null;

  const speechOverlapBanner = hasSpeechOverlap
    ? el(
        "div",
        { className: "audio-overflow-banner" },
        el("span", {
          text: "On-screen character dialogue and off-screen narration are both set on this scene. Clear off-screen narration so the character's lip-synced voice isn't talked over.",
        }),
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-xs",
          text: "Clear Off-Screen Narrator",
          onClick: async (e) => {
            const btn = e.currentTarget;
            btn.disabled = true;
            btn.textContent = "Clearing…";
            try {
              await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
                narration_text: "",
              });
              await refreshWorkspace();
              showToast(`Cleared off-screen narration on Scene ${scene.scene_index} — character speaks cleanly on screen.`);
            } catch (err) {
              showToast(err.message || "Failed to clear narration.", true);
              btn.disabled = false;
              btn.textContent = "Clear Off-Screen Narrator";
            }
          },
        })
      )
    : null;

  const isMusicActionMode = activeSceneAudioMode === "music_action";
  const isAmbientOnlyMode = activeSceneAudioMode === "ambient_only";
  const isNarratorMode = activeSceneAudioMode === "narration";

  async function setSceneAudioMode(nextMode) {
    if (nextMode === activeSceneAudioMode && scene.audio_mode === nextMode) return;
    try {
      await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
        audio_mode: nextMode,
      });
      await refreshWorkspace();
      const modeLbl = getAudioModeMeta(nextMode).label;
      showToast(`Scene ${scene.scene_index} audio mode → ${modeLbl}`);
    } catch (err) {
      showToast(err.message || "Could not switch scene audio mode.", true);
    }
  }

  const audioModeSelectorRow = el(
    "div",
    { className: "scene-audio-mode-row" },
    el("span", { className: "emotion-dir-label", text: "Scene Audio Mode" }),
    el(
      "div",
      { className: "segmented-toggle" },
      ...AUDIO_MODE_OPTIONS.map((opt) =>
        el("button", {
          type: "button",
          className: activeSceneAudioMode === opt.id ? "seg-btn active" : "seg-btn",
          text: opt.label,
          onClick: () => setSceneAudioMode(opt.id),
        })
      )
    )
  );

  const narrationPrimaryText = isMusicActionMode
    ? "♪ Music + Action Overlay — Characters stay silent while Lyria 3 music takes foreground over subtle foley."
    : isAmbientOnlyMode
    ? "◌ Ambient Only — Pure diegetic foley & visual breathing room (no speech, no music)."
    : hasSceneNarration
    ? `"${scene.narration_text}"`
    : hasCharDialogue && dialLines.length
    ? `On-screen character speech: ${dialLines.map((ln) => `"${ln}"`).join("  /  ")}`
    : hasCharDialogue
    ? "On-screen character speech active (no off-screen narrator overlay)."
    : "(No off-screen narrator line — visual & diegetic sound only)";

  const narrationBar = el(
    "div",
    {
      className:
        isNarratorMode && isAudioOverflow
          ? "narration-bar has-overflow"
          : isMusicActionMode
          ? "narration-bar is-music-action"
          : "narration-bar",
    },
    audioModeSelectorRow,
    el(
      "div",
      { className: "row-between" },
      el("p", {
        className: "narration-line",
        text: narrationPrimaryText,
      }),
      el(
        "div",
        { className: "btn-row" },
        !isMusicActionMode && !isAmbientOnlyMode ? dialogueModePill : null,
        isNarratorMode ? ttsFitPill : null,
        isNarratorMode ? ttsStatusPill : null,
        isNarratorMode ? ttsInfoBtn : null,
        isNarratorMode && (isAudioOverflow || isAudioTight)
          ? el("button", {
              type: "button",
              className: isAudioOverflow ? "btn btn-primary btn-sm" : "btn btn-secondary btn-sm",
              text: "✂ Tighten to Fit",
              onClick: (e) => triggerTightenNarration(e.currentTarget),
            })
          : null,
        isNarratorMode && hasSceneNarration
          ? el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              disabled: activeSt.isTtsBusy,
              text:
                activeSt.ttsState === "running"
                  ? "Voicing…"
                  : activeSt.ttsState === "queued"
                  ? "Queued…"
                  : scene.tts_media_id
                  ? "Re-voice"
                  : "Generate Voiceover",
              onClick: () => triggerSceneTtsGenerate(scene),
            })
          : null
      )
    ),
    !isMusicActionMode && !isAmbientOnlyMode ? speechOverlapBanner : null,
    isNarratorMode ? overflowBanner : null,
    isNarratorMode && scene.tts_media_id
      ? el("audio", { src: `/api/media/${scene.tts_media_id}`, controls: "true", preload: "metadata" })
      : null,
    isNarratorMode ? emotionControls : null
  );

  // Per-Scene Music Overlay & Stem Mix Drawer (zero video re-render!)
  const sceneMusicFileInp = el("input", {
    type: "file",
    accept: "audio/mpeg,audio/wav,audio/mp4,audio/ogg,.mp3,.wav,.m4a,.ogg",
    className: "file-input-hidden",
  });
  sceneMusicFileInp.addEventListener("change", async () => {
    const file = sceneMusicFileInp.files && sceneMusicFileInp.files[0];
    sceneMusicFileInp.value = "";
    if (!file) return;
    showToast(`Uploading music cue for Scene ${scene.scene_index}...`);
    try {
      const res = await apiUpload(`/api/projects/${project.id}/scenes/${scene.id}/music/upload`, file);
      showToast((res && res.message) || `Attached music cue to Scene ${scene.scene_index}.`);
      await refreshWorkspace();
    } catch (err) {
      showToast(err.message || "Failed to upload scene music cue.", true);
    }
  });

  let sceneCueInstrumental = true;
  let sceneCueTier = "pro";
  const sceneMusicPromptInp = el("textarea", {
    className: "style-prompt-input",
    value: scene.music_prompt || "",
    placeholder: `Custom Lyria cue for Scene ${scene.scene_index} (genre, instruments, energy, BPM)...`,
  });

  const sceneMusicGainInp = el("input", {
    type: "number",
    min: "-24",
    max: "6",
    step: "1",
    value: String(scene.music_gain_db !== null && scene.music_gain_db !== undefined ? scene.music_gain_db : 0),
  });
  const sceneVideoAudioGainInp = el("input", {
    type: "number",
    min: "-60",
    max: "6",
    step: "1",
    value: String(
      scene.video_audio_gain_db !== null && scene.video_audio_gain_db !== undefined ? scene.video_audio_gain_db : 0
    ),
  });
  const sceneMusicOffsetInp = el("input", {
    type: "number",
    min: "0",
    max: "600",
    step: "0.5",
    value:
      scene.music_offset_sec !== null && scene.music_offset_sec !== undefined
        ? String(scene.music_offset_sec)
        : "",
    placeholder: `Auto (${autoMusicTimelineOffsetSec.toFixed(1)}s)`,
  });

  async function setSceneMusicSource(nextSrc) {
    if (nextSrc === sceneMusicSource) return;
    try {
      await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
        music_source: nextSrc,
      });
      await refreshWorkspace();
    } catch (err) {
      showToast(err.message || "Could not update music source.", true);
    }
  }

  async function triggerSceneMusicGenerate() {
    if (activeSt.isMusicBusy) return;
    ensureEventsConnected(project.id);
    state.generatingSceneMusicIds.add(scene.id);
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/music`, {
        prompt: sceneMusicPromptInp.value.trim() || null,
        instrumental: sceneCueInstrumental,
        model_tier: sceneCueTier,
        use_scene_visual_ref: true,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast(
        sceneCueTier === "pro"
          ? `Composing Lyria 3 Pro music cue for Scene ${scene.scene_index}...`
          : `Composing fast 30s Lyria cue for Scene ${scene.scene_index}...`
      );
    } catch (err) {
      state.generatingSceneMusicIds.delete(scene.id);
      renderWorkspace();
      showToast(err.message || "Failed to compose scene music cue.", true);
    }
  }

  const cueInstBtn = el("button", {
    type: "button",
    className: "seg-btn active",
    text: "Instrumental",
  });
  const cueVocBtn = el("button", {
    type: "button",
    className: "seg-btn",
    text: "Vocals",
  });
  cueInstBtn.addEventListener("click", () => {
    sceneCueInstrumental = true;
    cueInstBtn.className = "seg-btn active";
    cueVocBtn.className = "seg-btn";
  });
  cueVocBtn.addEventListener("click", () => {
    sceneCueInstrumental = false;
    cueInstBtn.className = "seg-btn";
    cueVocBtn.className = "seg-btn active";
  });

  const cueProBtn = el("button", {
    type: "button",
    className: "seg-btn active",
    text: "Lyria 3 Pro",
  });
  const cueClipBtn = el("button", {
    type: "button",
    className: "seg-btn",
    text: "Fast 30s",
  });
  cueProBtn.addEventListener("click", () => {
    sceneCueTier = "pro";
    cueProBtn.className = "seg-btn active";
    cueClipBtn.className = "seg-btn";
  });
  cueClipBtn.addEventListener("click", () => {
    sceneCueTier = "clip";
    cueProBtn.className = "seg-btn";
    cueClipBtn.className = "seg-btn active";
  });

  const musicOverlaySummaryLabel =
    isAmbientOnlyMode || sceneMusicSource === "none"
      ? "Step 5 Music Score Override (Muted for this scene in Step 5)"
      : sceneMusicSource === "scene_cue"
      ? `Step 5 Music Score Override (Custom Cue${scene.music_duration_sec ? ` • ${Number(scene.music_duration_sec).toFixed(0)}s` : ""})`
      : filmScoreMediaId
      ? "Step 5 Music Score Override (Continuous Film Score — applied when stitching Step 5)"
      : "Step 5 Music Score Override (No Film Score yet — set up in Step 2)";

  const musicOverlayDrawer = el(
    "details",
    {
      className: "disclosure",
    },
    el("summary", { text: musicOverlaySummaryLabel }),
    el(
      "div",
      { className: "disclosure-body stack-col-12" },
      sceneMusicFileInp,
      el(
        "div",
        { className: "row-between" },
        el(
          "div",
          { className: "segmented-toggle" },
          el("button", {
            type: "button",
            className: sceneMusicSource === "film_score" ? "seg-btn active" : "seg-btn",
            text: "Continue Film Score",
            onClick: () => setSceneMusicSource("film_score"),
          }),
          el("button", {
            type: "button",
            className: sceneMusicSource === "scene_cue" ? "seg-btn active" : "seg-btn",
            text: "Custom Scene Cue",
            onClick: () => setSceneMusicSource("scene_cue"),
          }),
          el("button", {
            type: "button",
            className: sceneMusicSource === "none" ? "seg-btn active" : "seg-btn",
            text: "No Music",
            onClick: () => setSceneMusicSource("none"),
          })
        ),
        !filmScoreMediaId && sceneMusicSource === "film_score"
          ? el("button", {
              type: "button",
              className: "btn btn-secondary btn-xs",
              text: "Go to Step 2 Film Score →",
              onClick: () => {
                state.activeStage = "stage2";
                renderAll();
              },
            })
          : null
      ),
      sceneMusicSource === "scene_cue"
        ? el(
            "div",
            { className: "stack-col-10 panel-soft" },
            el("div", { className: "style-prompt-label", text: "Custom Scene Cue Prompt (Lyria)" }),
            sceneMusicPromptInp,
            el(
              "div",
              { className: "row-between" },
              el(
                "div",
                { className: "btn-row" },
                el("div", { className: "segmented-toggle" }, cueInstBtn, cueVocBtn),
                el("div", { className: "segmented-toggle" }, cueProBtn, cueClipBtn)
              ),
              el(
                "div",
                { className: "btn-row" },
                el("button", {
                  type: "button",
                  className: "btn btn-secondary btn-sm",
                  text: "Upload MP3 / WAV",
                  onClick: () => sceneMusicFileInp.click(),
                }),
                scene.music_media_id
                  ? el("button", {
                      type: "button",
                      className: "btn btn-ghost btn-sm",
                      text: "Clear Cue",
                      onClick: async () => {
                        await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
                          clear_music_media: true,
                        });
                        await refreshWorkspace();
                        showToast(`Cleared custom cue on Scene ${scene.scene_index}.`);
                      },
                    })
                  : null,
                el("button", {
                  type: "button",
                  className: "btn btn-primary btn-sm",
                  disabled: activeSt.isMusicBusy,
                  text: activeSt.isMusicBusy
                    ? "Composing Cue…"
                    : scene.music_media_id
                    ? "Regenerate Cue"
                    : "Generate Scene Cue (Lyria)",
                  onClick: triggerSceneMusicGenerate,
                })
              )
            ),
            scene.music_media_id
              ? el("audio", {
                  src: `/api/media/${scene.music_media_id}`,
                  controls: "true",
                  preload: "metadata",
                })
              : null
          )
        : null,
      el(
        "div",
        { className: "form-row" },
        el("div", { className: "field" }, el("label", { text: "Music Trim (dB, -24 to +6)" }), sceneMusicGainInp),
        el("div", { className: "field" }, el("label", { text: "Video Dialogue/Foley Trim (dB)" }), sceneVideoAudioGainInp),
        el("div", { className: "field" }, el("label", { text: "Music Offset (sec, blank=Auto)" }), sceneMusicOffsetInp)
      ),
      el(
        "div",
        { className: "row-between" },
        el("span", {
          className: "card-subtitle",
          text: "Music is overlaid continuously across the stitched film in Step 5 (never baked onto individual Step 4 clips) — zero video re-render needed.",
        }),
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: "Save Mix Settings",
          onClick: async () => {
            const rawOff = sceneMusicOffsetInp.value.trim();
            await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
              music_prompt: sceneMusicPromptInp.value.trim(),
              music_gain_db: Math.max(-24, Math.min(6, Number(sceneMusicGainInp.value) || 0)),
              video_audio_gain_db: Math.max(-60, Math.min(6, Number(sceneVideoAudioGainInp.value) || 0)),
              music_offset_sec: rawOff === "" ? -1 : Math.max(0, Math.min(600, Number(rawOff) || 0)),
            });
            await refreshWorkspace();
            showToast(`Saved Scene ${scene.scene_index} music & audio mix.`);
          },
        })
      )
    )
  );

  // Director action row (clear, uncluttered)
  const renderBtnBusyText =
    activeSt.videoState === "running"
      ? "Rendering…"
      : activeSt.videoState === "queued"
      ? activeSt.queuePos
        ? `Queued (#${activeSt.queuePos})…`
        : "Queued…"
      : "";

  const actionsBar = el(
    "div",
    { className: "director-actions-bar" },
    el(
      "div",
      { className: "btn-row" },
      scene.video_media_id
        ? el("button", {
            type: "button",
            className: scene.status === "approved" ? "btn btn-teal" : "btn btn-primary",
            disabled: activeSt.isVideoBusy,
            text: scene.status === "approved" ? "✓ Scene Approved" : "Approve Scene",
            onClick: async () => {
              await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
                status: scene.status === "approved" ? "review" : "approved",
              });
              await refreshWorkspace();
            },
          })
        : el("button", {
            type: "button",
            className: "btn btn-primary",
            disabled: activeSt.isVideoBusy,
            text: activeSt.isVideoBusy
              ? renderBtnBusyText
              : activeSt.videoState === "failed"
              ? "Retry Render"
              : "Render Scene",
            onClick: () => triggerSceneVideoRender(scene),
          }),
      scene.video_media_id
        ? el("button", {
            type: "button",
            className: "btn btn-secondary",
            disabled: activeSt.isVideoBusy,
            text: activeSt.isVideoBusy ? renderBtnBusyText : "Re-render",
            onClick: () => triggerSceneVideoRender(scene),
          })
        : null,
      scene.video_media_id
        ? el("button", {
            type: "button",
            className: "btn btn-ghost btn-sm",
            text: "Audit Clip",
            onClick: async (e) => {
              const btn = e.currentTarget;
              btn.disabled = true;
              btn.textContent = "Auditing...";
              try {
                const res = await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/qa`, {});
                await refreshWorkspace();
                const st = (res.qa_report && res.qa_report.status) || "pass";
                showToast(`Clip QA complete (${st.toUpperCase()})`, st === "fail");
              } catch (err) {
                showToast(err.message, true);
                btn.disabled = false;
                btn.textContent = "Audit Clip";
              }
            },
          })
        : null,
      el("button", {
        type: "button",
        className: "btn btn-danger",
        text: "Something Looks Wrong?",
        onClick: () => openReportIssueModal(project.id, scene),
      })
    ),
    el(
      "div",
      { className: "btn-row" },
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-sm",
        disabled: activeIdx === 0,
        text: "← Prev",
        onClick: () => {
          state.activeSceneId = scenes[activeIdx - 1].id;
          renderAll();
        },
      }),
      activeIdx < scenes.length - 1
        ? el("button", {
            type: "button",
            className: "btn btn-secondary btn-sm",
            text: "Next Scene →",
            onClick: () => {
              state.activeSceneId = scenes[activeIdx + 1].id;
              renderAll();
            },
          })
        : el("button", {
            type: "button",
            className: "btn btn-teal btn-sm",
            text: "Go to Final Film →",
            onClick: () => {
              state.activeStage = "stage5";
              renderAll();
            },
          })
    )
  );

  // Progressive disclosure drawers (hidden by default!)
  const durInp = el("input", { type: "number", min: "3", max: "15", value: String(scene.duration_sec || 10) });
  const narrInp = el("textarea", {
    value: scene.narration_text || "",
    placeholder: "Write for the ear (breath units, ..., —) + optional tags: <short pause> <long pause> <breath> <sigh> <gasp> <whispering>",
  });
  const actionInp = el("textarea", {
    value: scene.action_prompt || "",
    placeholder: "SEQUENCE: ...\nShot 1 [0-4s]: Start frame: ... Action: ... Ends on: ...",
  });
  const audioInp = el("textarea", {
    value: scene.audio_prompt || "",
    placeholder: "Ordered sound timeline: first ..., then ..., ending on quiet ...",
  });
  const textInp = el("input", { type: "text", value: scene.on_screen_text || "" });

  const selectedIds = new Set(scene.asset_ids || []);
  const linkedCharsForVoice = castAssets.filter(
    (a) => a.kind === "character" && selectedIds.has(a.id)
  );
  const clearNarrOnSpeakChk = el("input", { type: "checkbox", checked: true });
  const voiceInsertRow = linkedCharsForVoice.length
    ? el(
        "div",
        { className: "stack-col-8" },
        el(
          "div",
          { className: "chip-list" },
          ...linkedCharsForVoice.map((c) => {
            const cp = (c.character_profile && typeof c.character_profile === "object") ? c.character_profile : {};
            const perf = (cp.performance_style || "").trim();
            const voiceTip = perf ? `${c.name} (${cp.base_voice || "studio voice"} — ${perf})` : c.name;
            return el("button", {
              type: "button",
              className: "chip",
              title: `Insert an on-screen lip-synced spoken line for ${voiceTip}`,
              text: `+ ${c.name} speaks`,
              onClick: () => {
                const snippet = `${c.name} looks up naturally and says warmly: "..."`;
                const cur = actionInp.value.trimEnd();
                actionInp.value = cur ? `${cur}\n${snippet}` : snippet;
                if (clearNarrOnSpeakChk.checked) {
                  narrInp.value = "";
                }
                actionInp.focus();
              },
            });
          })
        ),
        el(
          "label",
          { className: "checkbox-row" },
          clearNarrOnSpeakChk,
          "Clear off-screen narration when adding on-screen character speech (prevents narrator overlap)"
        )
      )
    : null;

  const editDrawer = el(
    "details",
    { className: "disclosure" },
    el("summary", { text: `Edit Script, Shot Plan & Sound (${scene.duration_sec}s)` }),
    el(
      "div",
      { className: "disclosure-body" },
      el(
        "div",
        { className: "form-row" },
        el("div", { className: "field" }, el("label", { text: "Clip Duration (3-15s)" }), durInp),
        el("div", { className: "field" }, el("label", { text: "On-Screen Title Text" }), textInp)
      ),
      el(
        "div",
        { className: "field" },
        el(
          "label",
          { className: "title-with-info" },
          el("span", { text: "Off-Screen Narrator Overlay (voice only — never shown in video)" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Off-Screen Narrator Overlay • Models & Skills",
              stageLabel: "Step 4 of 5 • Disembodied Narrator Voiceover",
              summary:
                "Delivered via locked Separate Studio TTS (Bus 2) by default, or optionally compiled as a plain-English off-screen narrator voiceover overlay inside Omni (never showing a narrator visually on screen), while also supporting Audio-First TTS duration sizing.",
              models: [
                { role: "Script Writer", model: m.planner, detail: "Drafted or adapted spoken narration sized to the playbook's words-per-10s cadence." },
                { role: "Video Voiceover & TTS Sizer", model: m.video, detail: "Layers off-screen narration over visuals without putting a narrator in frame; TTS measures clip timing." },
              ],
              skillIds: ["voice-dialogue-and-narration", "spoken-dialogue-performance", "narrator-voice-casting"],
              playbookId: project.pacing_template,
              steps: [
                "Compiles into REFERENCES + EACH SHOT + SOUND as an explicit off-screen narrator voiceover overlay.",
                "Explicitly instructs Gemini Omni NEVER to depict a narrator, host, or extra person in frame (keeping character mouths closed unless speaking their own dialogue).",
                "Leave blank on scenes that are pure on-screen character dialogue.",
              ],
            };
          })
        ),
        narrInp
      ),
      el(
        "div",
        { className: "field" },
        el(
          "label",
          { className: "title-with-info" },
          el("span", { text: "Sequence & Each Shot (Start frame • Action • Character Speech • Ends on)" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Generated Shot Plan & Character Dialogue • Models & Skills",
              stageLabel: "Step 4 of 5 • Sequence, Acting & Spoken Dialogue",
              summary:
                "Authored using StoryCraft's filmmaking craft skills—enforcing physical verbs, Character Acting, rigid world-lock, Cause → Contact → Effect motion, and natural-language character dialogue backed by Step 3 acoustic voice profiles.",
              models: [
                { role: "Shot Plan Director", model: m.planner, detail: "Drafts SEQUENCE + numbered Start frame / Action / Dialogue / Ends on beats." },
                { role: "Prompt Compiler & Video Model", model: m.video, detail: "Binds each speaker's plain-English acoustic voice profile into REFERENCES and renders lip-synced multi-speaker shots." },
              ],
              skillIds: [
                "omni-cinematic-direction",
                "voice-dialogue-and-narration",
                "character-acting-physicality",
                "camera-direction",
                "causal-physics-world-lock",
                "ai-actor-performance",
                "two-character-blocking",
                "start-frame-cast-binding",
              ],
              playbookId: project.pacing_template,
              steps: [
                "Use the `+ <Character> speaks` chips below to add natural lip-synced dialogue lines: `<Name> looks up naturally and says warmly: \"...\"`.",
                "Automatically binds each speaking character's plain-English acoustic voice profile into REFERENCES and enforces clean multi-speaker turn-taking & lip-sync.",
                "Keeps all untouched resting props rigidly world-locked during camera moves and obeys every camera stopping cue.",
              ],
            };
          })
        ),
        voiceInsertRow,
        actionInp
      ),
      el(
        "div",
        { className: "field" },
        el(
          "label",
          { className: "title-with-info" },
          el("span", { text: "Sound Timeline (in exact order heard)" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Generated Sound Timeline Prompt • Models & Skills",
              stageLabel: "Step 4 of 5 • Diegetic SFX, Music & Voice Mix",
              summary:
                "Describes chronological diegetic foley, ambience, intentional silence pauses, and subtle score for Gemini Omni—gently ducked beneath on-screen character dialogue and off-screen narration overlays.",
              models: [
                { role: "Soundscape Writer", model: m.planner, detail: "Aligns ordered foley & ambient cues to visual beats." },
                { role: "Video Audio Generator", model: m.video, detail: "Synthesizes synced ambient SFX/music bed alongside spoken character voices and off-screen narration." },
              ],
              skillIds: ["omni-cinematic-direction", "voice-dialogue-and-narration", "music-lipsync-timing"],
              playbookId: project.pacing_template,
              steps: [
                "Orders diegetic foley and ambient cues chronologically beside each visual beat.",
                "When character dialogue or off-screen narration is present, locks voice acoustics & ducks ambient SFX beneath speech; on speech-free scenes, appends 'No spoken dialogue. No voiceover narration.' automatically.",
              ],
            };
          })
        ),
        audioInp
      ),
      el(
        "div",
        { className: "btn-row" },
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: "Save Scene Changes",
          onClick: async () => {
            await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
              duration_sec: Math.max(3, Math.min(15, Number(durInp.value) || 10)),
              on_screen_text: textInp.value.trim(),
              narration_text: narrInp.value.trim(),
              action_prompt: actionInp.value.trim(),
              audio_prompt: audioInp.value.trim(),
            });
            await refreshWorkspace();
            showToast(`Updated ${formatShotCode(scene)}`);
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          disabled: activeSt.isVideoBusy,
          text: activeSt.isVideoBusy
            ? renderBtnBusyText
            : scene.video_media_id
            ? "Save & Re-render Shot"
            : "Save & Render Shot",
          onClick: async () => {
            await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
              duration_sec: Math.max(3, Math.min(15, Number(durInp.value) || 10)),
              on_screen_text: textInp.value.trim(),
              narration_text: narrInp.value.trim(),
              action_prompt: actionInp.value.trim(),
              audio_prompt: audioInp.value.trim(),
            });
            await refreshWorkspace();
            await triggerSceneVideoRender(scene);
          },
        })
      )
    )
  );
  const styleCfg = state.workspace.style_config || project.style_config || {};
  const visCfg = styleCfg.visual || {};
  const tmpCfg = styleCfg.temporal || {};
  const audCfg = styleCfg.audio || {};
  const visBadgeLabel =
    visCfg.media_kind === "video" && visCfg.media_id
      ? "✓ Visual (Ref Video)"
      : visCfg.media_id
      ? "✓ Visual (Image)"
      : "✓ Visual (Prompt)";
  const tmpBadgeLabel =
    tmpCfg.shared_with_visual && tmpCfg.media_id
      ? "✓ Temporal (Shared Video)"
      : tmpCfg.source_type === "video" && tmpCfg.media_id
      ? "✓ Temporal (Ref Video)"
      : tmpCfg.media_id
      ? "✓ Temporal (Preview)"
      : "✓ Temporal (Prompt)";
  const audBadgeLabel = `✓ Audio (${audCfg.voice || project.narrator_voice || "Charon"})`;

  const castDrawer = el(
    "details",
    { className: "disclosure" },
    el(
      "summary",
      {},
      el(
        "span",
        { className: "title-with-info" },
        el("span", { text: `Scene Styles, Cast & Props (${selectedIds.size + 1}/6 reference images attached)` }),
        infoIcon(() => {
          const m = activeModels();
          return {
            title: "Gemini Omni 6-Image Reference Budget",
            stageLabel: "Step 4 of 5 • Reference Slot Binding",
            summary:
              "Gemini Omni 1.2 Flash accepts up to 6 image references per clip. StoryCraft reserves Slot #1 for your Master Style Key and lets you attach up to 5 Cast, Prop, or Location references—each bound to one explicit job in the REFERENCES block.",
            models: [
              { role: "Multi-Reference Video Engine", model: m.video, detail: "Consumes up to 6 ordered image references plus optional Temporal reference video." },
            ],
            skillIds: ["omni-cinematic-direction", "nano-banana-assets"],
            steps: [
              "Slot 1 is always your Step 2 Visual Style Key (locking lighting, palette, and medium).",
              "Slots 2–6 bind Locations first (where the camera stands), then Characters, then Hero Props.",
              "Every attached reference is mapped explicitly by ordinal ('first image', 'second image'...) with zero deprecated model tags.",
            ],
            facts: [
              ["Attached Image Slots", `${selectedIds.size + 1} / 6`],
              ["Visual Style Slot", visBadgeLabel],
              ["Temporal Style", tmpBadgeLabel],
              ["Locked Audio Voice", audBadgeLabel],
            ],
          };
        })
      )
    ),
    el(
      "div",
      { className: "disclosure-body" },
      el(
        "div",
        { className: "chip-list" },
        el("span", { className: "badge badge-pass", text: visBadgeLabel }),
        el("span", { className: "badge badge-teal", text: tmpBadgeLabel }),
        el("span", { className: "badge badge-muted", text: audBadgeLabel }),
        ...castAssets
          .filter(
            (a) =>
              a.kind === "character" &&
              selectedIds.has(a.id) &&
              a.character_profile &&
              a.character_profile.acting_style
          )
          .map((a) =>
            el("span", {
              className: "badge badge-pass",
              text: `✓ Acting (${a.name})`,
            })
          ),
        ...castAssets
          .filter(
            (a) =>
              a.kind === "character" &&
              selectedIds.has(a.id) &&
              a.character_profile &&
              a.character_profile.character_video_media_id &&
              a.character_profile.use_video_reference !== false
          )
          .map((a) =>
            el("span", {
              className: "badge badge-teal",
              text: `✓ 3s Reel (${a.name})`,
            })
          ),
        ...castAssets.map((a) => {
          const isOn = selectedIds.has(a.id);
          return el("button", {
            type: "button",
            className: isOn ? "chip selected" : "chip",
            text: `${isOn ? "✓ " : "+ "}${a.name}`,
            onClick: async () => {
              const next = new Set(selectedIds);
              if (next.has(a.id)) {
                next.delete(a.id);
              } else {
                if (next.size >= 5) {
                  showToast("Each scene supports up to 5 cast/prop/set images plus the Master Look (6 total).", true);
                  return;
                }
                next.add(a.id);
              }
              await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
                asset_ids: Array.from(next),
              });
              await refreshWorkspace();
            },
          });
        })
      )
    )
  );

  const advancedDrawer = el(
    "details",
    { className: "disclosure" },
    el(
      "summary",
      {},
      el(
        "span",
        { className: "title-with-info" },
        el("span", { text: "Compiled Video Prompt (REFERENCES • SEQUENCE • EACH SHOT • SOUND)" }),
        infoIcon(() => {
          const m = activeModels();
          return {
            title: "Deterministic 4-Part Prompt Compiler",
            stageLabel: "Step 4 of 5 • Prompt Architecture",
            summary:
              "Before calling Gemini Omni 1.2 Flash, StoryCraft deterministically compiles your scene beat, Style DNA, active Story Playbook directive, Causal Physics lock, and Failure Rulebook into a strict 4-part filmmaking prompt.",
            models: [
              { role: "Prompt Compilation", model: "StoryCraft Compiler", detail: "Assembles REFERENCES, SEQUENCE, EACH SHOT, and SOUND with zero deprecated tags." },
              { role: "Target Video Model", model: m.video, detail: "Consumes the compiled prompt alongside ordered reference media." },
            ],
            skillIds: ["omni-cinematic-direction", "voice-dialogue-and-narration", "character-acting-physicality", "causal-physics-world-lock", "rai-safe-prompt-craft", "ai-actor-performance"],
            playbookId: project.pacing_template,
            steps: [
              "REFERENCES: Binds Slot 1 to Master Style Key, Slots 2–6 to locations/characters (Portrait + Full Body)/props, plus plain-English character acoustic voice locks and off-screen narration direction.",
              "SEQUENCE: Injects Temporal Style, Story Playbook motion cadence, previous-scene continuity handoff, and Rigid World-Lock physics.",
              "EACH SHOT: Injects each linked character's Step 3 Acting Style, preserves natural-language character dialogue lines, and appends off-screen narrator voiceover overlay when Native Omni VO is enabled (never shown visually in frame).",
              "SOUND: Directs lip-synced turn-taking & off-screen narration overlay cleanly over ducked diegetic SFX/music (or appends 'No spoken dialogue. No voiceover narration.' on speech-free scenes) plus active Failure Rulebook guardrails.",
            ],
          };
        })
      )
    ),
    el(
      "div",
      { className: "disclosure-body" },
      el("div", { className: "code-preview", text: scene.compiled_prompt || "(Not compiled yet)" })
    )
  );

  const sceneQa = scene.qa_report || {};
  let sceneQaStrip = null;
  if (sceneQa.status) {
    const axisCls = (v) =>
      v === "fail" ? "badge badge-fail" : v === "warn" ? "badge badge-warn" : "badge badge-pass";
    sceneQaStrip = el(
      "div",
      { className: sceneQa.status === "fail" ? "scene-qa-strip qa-fail" : "scene-qa-strip" },
      el(
        "div",
        { className: "row-between" },
        el(
          "div",
          { className: "btn-row" },
          el("span", { className: axisCls(sceneQa.identity_status), text: `Identity: ${sceneQa.identity_status || "pass"}` }),
          el("span", { className: axisCls(sceneQa.style_status), text: `Style: ${sceneQa.style_status || "pass"}` }),
          el("span", { className: axisCls(sceneQa.physics_status), text: `Physics: ${sceneQa.physics_status || "pass"}` }),
          el("span", { className: axisCls(sceneQa.staging_status), text: `Staging: ${sceneQa.staging_status || "pass"}` })
        ),
        infoIcon(() => {
          const m = activeModels();
          return {
            title: `Scene ${scene.scene_index} • 4-Axis Multimodal Clip QA`,
            stageLabel: "Step 4 of 5 • Video Quality & Continuity Audit",
            summary:
              "Samples sequential frames from the rendered clip alongside your Style Key and Cast references to catch identity drift, style mismatch, floating/sliding props, or broken staging.",
            models: [
              { role: "Multimodal Clip Auditor", model: m.vision_qa, detail: "Scores Identity, Style, Physics, and Staging from sampled video frames + reference images." },
            ],
            skillIds: ["video-qa-continuity", "causal-physics-world-lock"],
            playbookId: project.pacing_template,
            steps: [
              "Decodes evenly spaced keyframes from this rendered MP4 clip via PyAV.",
              "Compares character/prop fidelity, visual style lock, stationary-prop world-lock physics, and beat completion against the scene prompt.",
              "Records `observed_end_state` and automatically feeds it into the next scene's compiled continuity handoff.",
            ],
            facts: [
              ["Overall Verdict", (sceneQa.status || "pass").toUpperCase()],
              ["Observed End State", sceneQa.observed_end_state || "Not recorded"],
              ["Targeted Fix Block", sceneQa.fix_block || "None needed"],
            ],
          };
        })
      ),
      sceneQa.summary ? el("div", { className: "scene-qa-summary", text: sceneQa.summary }) : null,
      sceneQa.suggested_fix
        ? el("div", { className: "scene-qa-fix", text: `Suggested fix (${sceneQa.fix_block || "shot"}): ${sceneQa.suggested_fix}` })
        : null,
      sceneQa.applied && sceneQa.applied_summary
        ? el("div", { className: "continuity-applied-note", text: `✓ Applied: ${sceneQa.applied_summary}` })
        : null,
      (sceneQa.status !== "pass" && (sceneQa.suggested_fix || (Array.isArray(sceneQa.issues) && sceneQa.issues.length > 0)))
        ? el(
            "div",
            { className: "btn-row mt-8" },
            el("button", {
              type: "button",
              className: "btn btn-primary btn-xs",
              disabled: activeSt.isVideoBusy,
              text: sceneQa.applied ? "Re-apply Fix & Re-render" : "Apply Fix & Re-render",
              onClick: async (e) => {
                const btn = e.currentTarget;
                btn.disabled = true;
                btn.textContent = "Applying fix…";
                try {
                  ensureEventsConnected(project.id);
                  const res = await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/qa/apply`, {
                    regenerate: true,
                    save_project_rule: true,
                  });
                  if (res && res.job) {
                    state.renderingSceneIds.add(scene.id);
                    registerStartedJob(res.job);
                  }
                  await refreshWorkspace();
                  showToast((res && res.message) || `Applied Clip QA fix and queued Scene ${scene.scene_index} re-render.`);
                } catch (err) {
                  showToast(err.message || "Could not apply Clip QA fix.", true);
                  btn.disabled = false;
                  btn.textContent = "Apply Fix & Re-render";
                }
              },
            }),
            el("button", {
              type: "button",
              className: "btn btn-secondary btn-xs",
              disabled: activeSt.isVideoBusy,
              text: "Apply Prompt Only",
              onClick: async (e) => {
                const btn = e.currentTarget;
                btn.disabled = true;
                btn.textContent = "Patching…";
                try {
                  const res = await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/qa/apply`, {
                    regenerate: false,
                    save_project_rule: false,
                  });
                  await refreshWorkspace();
                  showToast((res && res.message) || `Patched Scene ${scene.scene_index} prompt — inspect or click Re-render.`);
                } catch (err) {
                  showToast(err.message || "Could not patch scene prompt.", true);
                  btn.disabled = false;
                  btn.textContent = "Apply Prompt Only";
                }
              },
            })
          )
        : null
    );
  }

  const stage4QueueSummary =
    isTightenBatchActive
      ? `Tightening overflowing narrations (${tgDone}/${tgTotal || overflowingSceneCount}) — no action needed.`
      : renderingSceneCount > 0 || queuedSceneCount > 0
      ? `${renderingSceneCount} rendering, ${queuedSceneCount} queued — no action needed (${renderedCount}/${scenes.length} clips ready).`
      : overflowingSceneCount > 0
      ? `${overflowingSceneCount} scene(s) have narration longer than 15s — click ✂ Tighten All (${overflowingSceneCount}) before rendering.`
      : unrenderedActionCount > 0
      ? `${renderedCount} of ${scenes.length} rendered • ${unrenderedActionCount} scene(s) not queued — click Render This Scene or Render All Scenes.`
      : `All ${scenes.length} scenes rendered — approve clips or proceed to Final Film.`;

  // Parent Story Scene Set & Master Blocking Plate bar
  let sceneContextBar = null;
  if (activeStoryScene) {
    const ssShots = scenes.filter((sh) => sh.story_scene_id === activeStoryScene.id);
    const ssLoc = activeStoryScene.location_asset_id
      ? assetsById.get(activeStoryScene.location_asset_id) || null
      : null;
    const plateMediaId = activeStoryScene.master_plate_media_id || (ssLoc && ssLoc.media_id) || null;
    const hasStagedPlate = Boolean(activeStoryScene.master_plate_media_id);
    const isStagingPlate = getActiveJobs().some(
      (j) => j.job_type === "stage_master_plate" && j.target_id === activeStoryScene.id
    );
    const plateThumb = plateMediaId
      ? el("img", {
          className: "scene-context-thumb",
          src: `/api/media/${plateMediaId}`,
          alt: hasStagedPlate
            ? `Scene ${activeStoryScene.scene_number} Master Blocking Plate`
            : `Scene ${activeStoryScene.scene_number} Location Set`,
          title: "Click to inspect full-size Scene reference plate",
          onClick: () =>
            openImageLightbox([
              {
                src: `/api/media/${plateMediaId}`,
                title: hasStagedPlate
                  ? `Scene ${activeStoryScene.scene_number} • Master Blocking Plate`
                  : `Scene ${activeStoryScene.scene_number} • Set Plate (${ssLoc ? ssLoc.name : activeStoryScene.title})`,
                subtitle: activeStoryScene.title,
                prompt: [activeStoryScene.blocking_notes, activeStoryScene.lighting_state].filter(Boolean).join(" | "),
                downloadUrl: `/api/media/${plateMediaId}?download=1`,
              },
            ]),
        })
      : null;

    const metaBits = [];
    if (activeStoryScene.blocking_notes) metaBits.push(`Blocking: ${activeStoryScene.blocking_notes}`);
    if (activeStoryScene.lighting_state) metaBits.push(`Lighting: ${activeStoryScene.lighting_state}`);
    if (!metaBits.length) {
      metaBits.push(
        hasStagedPlate
          ? "Master Blocking Plate locked — all shots inside this Scene share this constant set & spatial geography."
          : "Constant Set Scene — stage a Master Blocking Plate or add blocking notes to anchor character positions across angles."
      );
    }

    sceneContextBar = el(
      "div",
      { className: "scene-context-bar" },
      el(
        "div",
        { className: "scene-context-main" },
        plateThumb,
        el(
          "div",
          { className: "scene-context-copy" },
          el(
            "div",
            { className: "btn-row" },
            el("span", { className: "badge badge-accent", text: `SCENE ${activeStoryScene.scene_number}` }),
            el("strong", { text: activeStoryScene.title }),
            el("span", {
              className: "badge badge-muted",
              text: `${ssShots.length} shot${ssShots.length === 1 ? "" : "s"}`,
            }),
            hasStagedPlate
              ? el("span", { className: "badge badge-pass", text: "Master Blocking Plate ✓" })
              : null
          ),
          el("div", { className: "scene-context-meta", text: metaBits.join(" • ") })
        )
      ),
      el(
        "div",
        { className: "btn-row" },
        el("button", {
          type: "button",
          className: hasStagedPlate ? "btn btn-secondary btn-xs" : "btn btn-primary btn-xs",
          disabled: isStagingPlate,
          text: isStagingPlate
            ? "Staging Plate…"
            : hasStagedPlate
            ? "Restage Master Plate"
            : "Stage Master Blocking Plate",
          onClick: async () => {
            ensureEventsConnected(project.id);
            try {
              const res = await apiPost(
                `/api/projects/${project.id}/scenes/story-scenes/${activeStoryScene.id}/stage-master-plate`,
                { image_quality: "pro" }
              );
              if (res && res.job) registerStartedJob(res.job);
              renderWorkspace();
              showToast(`Staging Master Blocking Plate for Scene ${activeStoryScene.scene_number}…`);
            } catch (err) {
              showToast(err.message || "Could not stage Master Blocking Plate.", true);
            }
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-xs",
          text: "Edit Blocking",
          onClick: () =>
            openEditStorySceneModal(
              project,
              activeStoryScene,
              assets.filter((a) => a.kind === "location")
            ),
        })
      )
    );
  }

  // Within-Scene Continuity Anchor bar (shown on Shots 2+ inside a Scene, or if a custom anchor frame is attached)
  let continuityAnchorBar = null;
  if (prevSameSceneShot || scene.anchor_frame_media_id) {
    const contInfo = scene.continuity_info || {};
    const effContMode =
      contInfo.effective_mode ||
      (scene.continuity_mode && scene.continuity_mode !== "auto" ? scene.continuity_mode : "cut_anchor");
    const activeAnchorMid =
      effContMode === "independent"
        ? null
        : contInfo.active_anchor_media_id ||
          scene.anchor_frame_media_id ||
          (prevSameSceneShot && prevSameSceneShot.continuity_frame_media_id) ||
          null;
    const isManualAnchor = Boolean(scene.anchor_frame_media_id);
    const prevShotLbl = prevSameSceneShot ? formatShotCode(prevSameSceneShot) : "Previous Shot";

    const updateContMode = async (modeVal) => {
      try {
        await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/update`, {
          continuity_mode: modeVal,
        });
        await refreshWorkspace();
        const modeNames = {
          cut_anchor: "Cut Anchor (New Angle)",
          continuous_start_frame: "Continuous Start Frame",
          independent: "Independent Shot",
        };
        showToast(`${formatShotCode(scene)} continuity set to ${modeNames[modeVal] || modeVal}.`);
      } catch (err) {
        showToast(err.message || "Could not update continuity mode.", true);
      }
    };

    const modeOptions = [
      [
        "cut_anchor",
        "Cut Anchor (New Angle)",
        "Same set, new camera angle (wide → close-up / reverse). Anchors character positions, wardrobe & lighting without freezing frame 1.",
      ],
      [
        "continuous_start_frame",
        "Continuous Start Frame",
        "Unbroken single-take motion with zero cut. Starts pixel-aligned on the previous shot's exact closing frame.",
      ],
      [
        "independent",
        "Independent",
        "Time jump, cutaway/insert, or visual reset inside the same set. Uses only the Scene Set / Master Plate with no pulled frame.",
      ],
    ];

    const segRow = el(
      "div",
      { className: "segmented-mode-row" },
      ...modeOptions.map(([val, label, tip]) =>
        el("button", {
          type: "button",
          className: effContMode === val ? "seg-pill active" : "seg-pill",
          text: label,
          title: tip,
          onClick: () => updateContMode(val),
        })
      )
    );

    const activeModeGuide = {
      cut_anchor:
        "When to use Cut Anchor: standard edit to a new angle (wide → close-up, over-the-shoulder, reverse) in the same set — keeps character positions, wardrobe & lighting locked.",
      continuous_start_frame:
        "When to use Continuous Start Frame: unbroken single-take camera continuation with zero cut — starts pixel-matched on the prior clip's exact ending frame.",
      independent:
        "When to use Independent: time skip, prop cutaway, or lighting/blocking reset in the same set — inherits only the Scene Set / Master Plate without pulling the prior shot's frame.",
    }[effContMode] || "";

    const anchorPreviewBlock =
      effContMode === "independent"
        ? el("span", {
            className: "card-subtitle",
            text: "Independent shot — uses only the Scene Set / Master Plate without pulling a frame from the previous shot.",
          })
        : activeAnchorMid
        ? el(
            "div",
            { className: "continuity-anchor-preview" },
            el("img", {
              className: "continuity-anchor-thumb",
              src: `/api/media/${activeAnchorMid}`,
              alt: `Continuity anchor frame for ${formatShotCode(scene)}`,
              title: "Click to inspect pulled continuity anchor frame",
              onClick: () =>
                openImageLightbox([
                  {
                    src: `/api/media/${activeAnchorMid}`,
                    title: `${formatShotCode(scene)} • Continuity Anchor Frame`,
                    subtitle: isManualAnchor
                      ? `Manually captured @ ${Number(scene.anchor_timestamp_sec || 0).toFixed(1)}s`
                      : `Auto-extracted sharp frame from ${prevShotLbl}`,
                    downloadUrl: `/api/media/${activeAnchorMid}?download=1`,
                  },
                ]),
            }),
            el(
              "div",
              { className: "scene-context-copy" },
              el(
                "div",
                { className: "btn-row" },
                el("span", {
                  className: isManualAnchor ? "badge badge-pass" : "badge badge-accent",
                  text: isManualAnchor
                    ? `Captured @ ${Number(scene.anchor_timestamp_sec || 0).toFixed(1)}s`
                    : `Auto from ${prevShotLbl}`,
                }),
                el("span", {
                  className: "badge badge-muted",
                  text:
                    effContMode === "continuous_start_frame"
                      ? "Slot 1: Literal Start Frame"
                      : "Slot 3: Spatial/Blocking Ref",
                })
              ),
              el("div", {
                className: "scene-context-meta",
                text:
                  effContMode === "continuous_start_frame"
                    ? "Bound as the exact starting frame for unbroken camera motion with zero jump cut."
                    : "Bound as a spatial & blocking reference (NOT a literal start frame) so character positions match the set from a new angle.",
              })
            )
          )
        : el("span", {
            className: "card-subtitle",
            text: `Waiting on ${prevShotLbl} — render ${prevShotLbl} first (or click Render All Scenes to auto-chain shots sequentially inside each Scene).`,
          });

    const anchorActionBtns = [];
    if (prevSameSceneShot && prevSameSceneShot.video_media_id && effContMode !== "independent") {
      anchorActionBtns.push(
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-xs",
          text: "Auto-Pick Sharp Frame (2K)",
          onClick: async (e) => {
            const btn = e.currentTarget;
            btn.disabled = true;
            btn.textContent = "Scoring & upscaling to 2K…";
            try {
              const res = await apiPost(
                `/api/projects/${project.id}/scenes/${scene.id}/capture-anchor-frame`,
                { source_scene_id: prevSameSceneShot.id, auto_pick: true, upscale: true }
              );
              await refreshWorkspace();
              showToast((res && res.message) || "Picked & upscaled sharpest anchor frame.");
            } catch (err) {
              showToast(err.message || "Could not extract sharp frame.", true);
              btn.disabled = false;
              btn.textContent = "Auto-Pick Sharp Frame (2K)";
            }
          },
        })
      );
    }
    if (isManualAnchor) {
      anchorActionBtns.push(
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-xs",
          text: "Clear Custom",
          onClick: async () => {
            try {
              await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/capture-anchor-frame`, {
                clear: true,
              });
              await refreshWorkspace();
              showToast("Cleared custom anchor frame (reverted to auto-inherit).");
            } catch (err) {
              showToast(err.message || "Could not clear custom anchor.", true);
            }
          },
        })
      );
    }

    continuityAnchorBar = el(
      "div",
      { className: "continuity-anchor-bar" },
      el(
        "div",
        { className: "row-between" },
        el(
          "div",
          { className: "btn-row" },
          el("strong", { text: "Within-Scene Continuity Anchor" }),
          el("span", { className: "badge badge-muted", text: `${prevShotLbl} → ${formatShotCode(scene)}` })
        ),
        segRow
      ),
      activeModeGuide
        ? el("div", { className: "continuity-mode-guide", text: activeModeGuide })
        : null,
      el(
        "div",
        { className: "continuity-anchor-body" },
        anchorPreviewBlock,
        anchorActionBtns.length ? el("div", { className: "btn-row" }, ...anchorActionBtns) : null
      )
    );
  }

  const stage4Eyebrow = activeStoryScene
    ? `Step 4 of 5 • Scene ${activeStoryScene.scene_number}, Shot ${activeShotNum} • Clip #${scene.scene_index} of ${scenes.length}`
    : `Step 4 of 5 • Scene ${scene.scene_index} of ${scenes.length}`;

  return el(
    "div",
    {},
    el(
      "div",
      { className: "stage-header" },
      el(
        "div",
        {},
        el("p", { className: "stage-eyebrow", text: stage4Eyebrow }),
        el(
          "div",
          { className: "title-with-info" },
          el("h2", { className: "stage-title", text: scene.title }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Step 4 • Scene & Shot Director Pipeline",
              stageLabel: "Step 4 of 5 • Voice, Video & Within-Scene Continuity",
              summary:
                "Step 4 groups shots into constant-set Scenes, anchors each Scene with its Set / Master Blocking Plate, chains within-scene shots sequentially with sharpness-scored or user-captured anchor frames, and runs Vision QA.",
              models: [
                { role: "Narrator Voiceover", model: m.tts, detail: "Synthesizes locked narrator WAVs (single shot or 'Voice All' batch)." },
                { role: "Scene Video Render", model: m.video, detail: "Generates 3–15s multi-reference clips (Scenes render in parallel; Shots inside each Scene chain sequentially)." },
                { role: "Master Blocking Plate", model: m.image, detail: "Stages a constant-set establishing plate with characters in position for the Scene." },
                { role: "Clip Vision QA & Self-Healing", model: m.vision_qa, detail: "Audits clips on 4 axes and rewrites prompts/rules via 'Something Looks Wrong?'." },
              ],
              skillIds: ["omni-cinematic-direction", "voice-dialogue-and-narration", "character-acting-physicality", "causal-physics-world-lock", "ai-actor-performance", "two-character-blocking", "start-frame-cast-binding", "video-qa-continuity", "narrator-voice-casting"],
              playbookId: project.pacing_template,
              steps: [
                "Group consecutive shots filmed in the same constant set under one Scene (optionally stage a Master Blocking Plate).",
                "Generate voiceover first (or 'Voice All') so each shot's duration matches its exact spoken cadence.",
                "Render Shots inside each Scene sequentially (automatic in 'Render All Scenes') so Shot X.1's sharpest frame anchors Shot X.2's spatial blocking.",
                "Pause any rendered shot and click 'Use Current Frame for Shot X.(Y+1)' to override the anchor frame at any exact timestamp.",
              ],
            };
          })
        ),
        el("p", { className: "stage-desc", text: stage4QueueSummary }),
        buildStageModelsRow([
          ["Video", activeModels().video],
          ["Voiceover", activeModels().tts],
          ["Music", activeModels().music],
          ["Clip QA", activeModels().vision_qa],
        ])
      ),
      el(
        "div",
        { className: "btn-row" },
        voiceSel,
        overflowingSceneCount > 0 || isTightenBatchActive
          ? el("button", {
              type: "button",
              className: "btn btn-primary btn-sm",
              disabled: isTightenBatchActive,
              text: isTightenBatchActive
                ? tgTotal > 0
                  ? `Tightening (${tgDone}/${tgTotal})…`
                  : "Tightening All…"
                : `✂ Tighten All (${overflowingSceneCount})`,
              title: "Condense and re-voice all scenes whose narration exceeds their video clip length (<= 15s)",
              onClick: triggerTightenAllOverflowing,
            })
          : null,
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          disabled: isTtsBatchActive,
          text: isTtsBatchActive
            ? tbTotal > 0
              ? `Voicing (${tbDone}/${tbTotal})…`
              : "Voicing All…"
            : "Voice All",
          onClick: triggerVoiceAllScenes,
        }),
        el("button", {
          type: "button",
          className:
            allRendered || overflowingSceneCount > 0
              ? "btn btn-secondary btn-sm"
              : "btn btn-primary btn-sm",
          disabled: isSceneBatchActive,
          title: "Renders distinct Scenes in parallel while chaining Shots sequentially within each Scene for anchor continuity",
          text: isSceneBatchActive
            ? sbTotal > 0
              ? `Rendering Queue (${sbDone}/${sbTotal})…`
              : "Rendering Queue…"
            : "Render All Scenes",
          onClick: triggerRenderAllScenes,
        }),
        allRendered
          ? el("button", {
              type: "button",
              className: "btn btn-primary btn-sm",
              text: "Final Film →",
              onClick: () => {
                state.activeStage = "stage5";
                renderAll();
              },
            })
          : null
      )
    ),
    strip,
    el(
      "div",
      { className: "director-stage" },
      sceneContextBar,
      cinema,
      sceneScrubberBar,
      frameCaptureBar,
      continuityAnchorBar,
      musicPreviewBar,
      narrationBar,
      sceneQaStrip,
      actionsBar,
      el("div", { className: "stack-col-12" }, musicOverlayDrawer, editDrawer, castDrawer, advancedDrawer)
    )
  );
}

function openEditStorySceneModal(project, storyScene, locationAssets) {
  const titleInp = el("input", { type: "text", value: storyScene.title || "" });
  const blockingInp = el("textarea", {
    placeholder:
      "Describe constant spatial geography & character blocking across all shots in this Scene (e.g., 'Balcony railing upper-left; Juliet above, Romeo in moonlit shadows below right')...",
    text: storyScene.blocking_notes || "",
  });
  const lightingInp = el("input", {
    type: "text",
    placeholder: "e.g., Warm amber candlelight & golden chandelier glow",
    value: storyScene.lighting_state || "",
  });
  const locSel = el(
    "select",
    {},
    el("option", { value: "", text: "(None / Custom set)" }),
    ...(locationAssets || []).map((loc) => {
      const opt = el("option", { value: loc.id, text: loc.name });
      if (loc.id === storyScene.location_asset_id) opt.selected = true;
      return opt;
    })
  );
  const clearPlateChk = storyScene.master_plate_media_id
    ? el("input", { type: "checkbox", checked: false })
    : null;

  openModal(
    `Scene ${storyScene.scene_number} • Set, Blocking & Lighting`,
    [
      el("p", {
        className: "card-subtitle",
        text: "Locked across every shot inside this Scene so camera angle changes stay spatially grounded in the exact same set.",
      }),
      el("div", { className: "field mt-12" }, el("label", { text: "Scene Name" }), titleInp),
      el("div", { className: "field mt-10" }, el("label", { text: "Primary Location Set Asset" }), locSel),
      el("div", { className: "field mt-10" }, el("label", { text: "Constant Blocking & Spatial Map" }), blockingInp),
      el("div", { className: "field mt-10" }, el("label", { text: "Locked Lighting State" }), lightingInp),
      clearPlateChk
        ? el("label", { className: "checkbox-row mt-10" }, clearPlateChk, "Clear staged Master Blocking Plate")
        : null,
    ],
    [
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Save Scene Blocking",
        onClick: async () => {
          try {
            await apiPost(
              `/api/projects/${project.id}/scenes/story-scenes/${storyScene.id}/update`,
              {
                title: titleInp.value.trim() || storyScene.title,
                location_asset_id: locSel.value || "",
                blocking_notes: blockingInp.value.trim(),
                lighting_state: lightingInp.value.trim(),
                clear_master_plate: Boolean(clearPlateChk && clearPlateChk.checked),
              }
            );
            closeModal();
            await refreshWorkspace();
            showToast(`Saved Scene ${storyScene.scene_number} blocking & recompiled shots.`);
          } catch (err) {
            showToast(err.message || "Could not update Scene.", true);
          }
        },
      }),
    ]
  );
}

function openReportIssueModal(projectId, scene) {
  const issueInp = el("textarea", {
    placeholder:
      "Describe what looked off (e.g., 'Arthur stood holding the sword instead of pulling it out of the stone')...",
  });
  const saveRuleChk = el("input", { type: "checkbox", checked: true });
  const regenChk = el("input", { type: "checkbox", checked: true });

  openModal(
    `Fix Scene ${scene.scene_index} & Prevent Future Repeats`,
    [
      el("p", {
        className: "card-subtitle",
        text: "StoryCraft will rewrite this scene's motion prompt and optionally add a guardrail to your Rulebook so the mistake doesn't happen again.",
      }),
      el("div", { className: "field mt-12" }, el("label", { text: "What went wrong?" }), issueInp),
      el("label", { className: "checkbox-row" }, saveRuleChk, "Save guardrail to my Rulebook"),
      el("label", { className: "checkbox-row" }, regenChk, "Re-render this scene right now"),
    ],
    [
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Fix & Learn",
        onClick: async () => {
          if (issueInp.value.trim().length < 5) {
            showToast("Describe what went wrong first.", true);
            return;
          }
          try {
            if (regenChk.checked) {
              ensureEventsConnected(projectId);
              state.renderingSceneIds.add(scene.id);
            }
            const res = await apiPost(`/api/projects/${projectId}/scenes/${scene.id}/report-issue`, {
              issue_description: issueInp.value.trim(),
              save_global_rule: saveRuleChk.checked,
              regenerate_immediately: regenChk.checked,
            });
            closeModal();
            if (res && res.job) {
              registerStartedJob(res.job);
            }
            await refreshWorkspace();
            showToast(res.saved_rule ? "Scene patched & guardrail added to Rulebook!" : "Scene prompt patched!");
          } catch (err) {
            state.renderingSceneIds.delete(scene.id);
            showToast(err.message, true);
          }
        },
      }),
    ]
  );
}

// ==================== STAGE 5: FINAL FILM SCREENING ROOM ====================

function buildStage5FinalFilmView() {
  const { project, scenes } = state.workspace;
  const rendered = scenes.filter((s) => Boolean(s.video_media_id));

  const duckInput = el("input", { type: "number", min: "-30", max: "0", step: "1", value: "-14" });
  const musicGainInput = el("input", { type: "number", min: "-24", max: "6", step: "1", value: "0" });
  const musicDuckInput = el("input", { type: "number", min: "-32", max: "0", step: "1", value: "-17" });
  const xfadeSel = el(
    "select",
    {},
    el("option", { value: "0", text: "Hard Cuts (0s)" }),
    el("option", { value: "0.25", text: "Smooth Crossfade (0.25s)", selected: "true" }),
    el("option", { value: "0.5", text: "Gentle Dissolve (0.5s)" })
  );
  const currentStitchMode = state.stage5SmartStitchMode || "ai";
  const smartStitchSel = el(
    "select",
    {
      onChange: (e) => {
        state.stage5SmartStitchMode = e.target.value;
      },
    },
    el("option", {
      value: "ai",
      text: "AI Smart Stitch (Gemini + DSP)",
      selected: currentStitchMode === "ai" ? "true" : undefined,
    }),
    el("option", {
      value: "dsp",
      text: "Signal Smart Stitch (Fast DSP Only)",
      selected: currentStitchMode === "dsp" ? "true" : undefined,
    }),
    el("option", {
      value: "off",
      text: "Off — Raw Fixed-Length Clips",
      selected: currentStitchMode === "off" ? "true" : undefined,
    })
  );
  const srtChk = el("input", { type: "checkbox", checked: true });

  const assembleSt = getAssembleMediaStatus(project, rendered.length);

  async function triggerAssembleFilm() {
    if (assembleSt.isBusy || rendered.length === 0) return;
    ensureEventsConnected(project.id);
    const stitchMode = smartStitchSel.value || "ai";
    state.stage5SmartStitchMode = stitchMode;
    const useSmartStitch = stitchMode !== "off";
    const useAiStitch = stitchMode === "ai";
    state.assemblingFilm = true;
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/assemble`, {
        ambient_duck_db: Number(duckInput.value) || -14,
        music_gain_db: Number(musicGainInput.value) || 0,
        music_duck_db: Number(musicDuckInput.value) || -17,
        crossfade_sec: Number(xfadeSel.value) || 0,
        include_subtitles: srtChk.checked,
        smart_stitch: useSmartStitch,
        smart_stitch_use_ai: useAiStitch,
      });
      if (res && res.job) {
        registerStartedJob(res.job);
      }
      showToast(
        useSmartStitch
          ? "Running Smart Stitch & 3-bus audio mastering..."
          : "Assembling raw clips with 3-bus audio mix..."
      );
    } catch (err) {
      state.assemblingFilm = false;
      renderWorkspace();
      showToast(err.message, true);
    }
  }

  // Compute exact timeline offsets (using Smart Stitch report when available) so clicking a filmstrip tile jumps accurately
  const stitchReport =
    project.stitch_report && typeof project.stitch_report === "object" ? project.stitch_report : {};
  const stitchEditsList = Array.isArray(stitchReport.edits) ? stitchReport.edits : [];
  const stitchEditBySceneId = new Map(stitchEditsList.map((ed) => [ed.scene_id, ed]));
  let stage5VideoEl = null;
  let stage5ScrubberBar = null;
  const stage5SceneOffsets = [];
  let runningStage5OffsetSec = 0;
  for (const sc of rendered) {
    const savedEd = stitchEditBySceneId.get(sc.id);
    const hasExact =
      savedEd &&
      savedEd.video_media_id === sc.video_media_id &&
      typeof savedEd.assembled_start_sec === "number" &&
      typeof savedEd.assembled_duration_sec === "number";
    const startSec = hasExact ? savedEd.assembled_start_sec : runningStage5OffsetSec;
    const dSec = hasExact ? savedEd.assembled_duration_sec : Number(sc.duration_sec || 8);
    stage5SceneOffsets.push({
      sceneId: sc.id,
      sceneIndex: sc.scene_index,
      label: `Scene ${sc.scene_index}: ${sc.title}`,
      start: startSec,
      duration: dSec,
    });
    runningStage5OffsetSec = Math.max(runningStage5OffsetSec, startSec + dSec);
  }
  const stage5OffsetById = new Map(stage5SceneOffsets.map((o) => [o.sceneId, o]));

  const filmstrip = el("div", { className: "filmstrip" });
  for (const sc of scenes) {
    const scSt = getSceneMediaStatus(sc);
    const thumb = el("div", { className: "filmstrip-thumb" });
    if (sc.video_media_id) {
      if (sc.continuity_frame_media_id) {
        thumb.appendChild(
          el("img", {
            src: `/api/media/${sc.continuity_frame_media_id}`,
            alt: `Shot ${sc.scene_index}: ${sc.title}`,
            loading: "lazy",
          })
        );
      } else {
        thumb.appendChild(el("video", { src: `/api/media/${sc.video_media_id}`, muted: "true", preload: "none" }));
      }
      if (scSt.isVideoBusy) {
        thumb.appendChild(
          buildMediaBusyOverlay({
            state: scSt.videoState,
            label: scSt.videoState === "queued" ? "Queued…" : "Rendering…",
          })
        );
      }
    } else if (scSt.videoState === "running") {
      thumb.appendChild(
        buildMediaStatusBlock({ state: "running", pillText: "Rendering…", compact: true })
      );
    } else if (scSt.videoState === "queued") {
      thumb.appendChild(
        buildMediaStatusBlock({
          state: "queued",
          pillText: scSt.queuePos ? `Queue #${scSt.queuePos}` : "Queued",
          compact: true,
        })
      );
    } else if (scSt.videoState === "failed") {
      thumb.appendChild(
        buildMediaStatusBlock({ state: "failed", pillText: "! Failed", compact: true })
      );
    } else {
      thumb.appendChild(
        buildMediaStatusBlock({ state: "action_needed", pillText: "Needs Render", compact: true })
      );
    }
    const scOffset = stage5OffsetById.get(sc.id);
    const canJumpInFinal = Boolean(sc.video_media_id && project.final_video_media_id && scOffset);
    const tileCls = sc.video_media_id
      ? canJumpInFinal
        ? "filmstrip-tile filmstrip-tile-clickable"
        : "filmstrip-tile"
      : "filmstrip-tile filmstrip-tile-clickable";
    filmstrip.appendChild(
      el(
        "div",
        {
          className: tileCls,
          title: canJumpInFinal
            ? `Jump Final Film to Scene ${sc.scene_index} (~${formatScrubTime(scOffset.start)})`
            : sc.video_media_id
            ? `Scene ${sc.scene_index}: ${sc.title}`
            : "Click to open in Step 4 and render",
          onClick: canJumpInFinal
            ? () => {
                if (stage5ScrubberBar && stage5VideoEl) {
                  const actualDur = stage5ScrubberBar.getDuration();
                  const scale = runningStage5OffsetSec > 0 && actualDur > 0 ? actualDur / runningStage5OffsetSec : 1;
                  stage5ScrubberBar.seekTo(scOffset.start * scale);
                  screeningFrame.scrollIntoView({ behavior: "smooth", block: "nearest" });
                }
              }
            : sc.video_media_id
            ? null
            : () => {
                state.activeSceneId = sc.id;
                state.activeStage = "stage4";
                renderAll();
              },
        },
        thumb,
        el("div", { className: "tile-title", text: `${sc.scene_index}. ${sc.title}` }),
        el("div", {
          className: "project-item-meta",
          text: `${sc.duration_sec}s • ${getAudioModeMeta(resolveClientSceneAudioMode(sc)).shortLabel} • ${
            canJumpInFinal
              ? `Jump @ ${formatScrubTime(scOffset.start)}`
              : sc.video_media_id
              ? "Ready"
              : scSt.videoState === "running"
              ? "Rendering…"
              : scSt.videoState === "queued"
              ? "Queued"
              : "Step 4 Action Needed"
          }`,
        })
      )
    );
  }

  const assembleBtn = el("button", {
    type: "button",
    className: "btn btn-primary",
    disabled: rendered.length === 0 || assembleSt.isBusy,
    text: assembleSt.isBusy
      ? assembleSt.state === "queued"
        ? "Queued…"
        : `Assembling${assembleSt.pct ? ` (${assembleSt.pct}%)` : "…"}`
      : project.final_video_media_id
      ? "Re-Assemble Film"
      : "Assemble Final Film",
    onClick: triggerAssembleFilm,
  });

  const screeningFrameCls = [
    "cinema-frame",
    assembleSt.state === "running"
      ? "media-state-running"
      : assembleSt.state === "queued"
      ? "media-state-queued"
      : assembleSt.state === "failed"
      ? "media-state-failed"
      : "",
  ]
    .filter(Boolean)
    .join(" ");
  const screeningFrame = el("div", { className: screeningFrameCls });
  screeningFrame.appendChild(
    infoIcon(() => {
      const m = activeModels();
      const totalSec = rendered.reduce((acc, s) => acc + Number(s.duration_sec || 0), 0);
      return {
        title: "Final Cut Assembly & Audio Mix",
        stageLabel: "Step 5 of 5 • Deterministic Film Mastering",
        summary:
          "Assembles all rendered scene clips and locked Gemini TTS narration tracks into one continuous H.264/AAC MP4 with automatic ambient ducking, transitions, and frame-accurate .srt subtitles.",
        models: [
          { role: "Video & Audio Mastering", model: "PyAV (H.264 + AAC)", detail: "Deterministically stitches rendered Omni clips, overlays TTS narration, ducks ambient audio, and exports .srt." },
          { role: "Cross-Scene Continuity Audit", model: m.vision_qa, detail: "Inspects adjacent Scene N end-frames vs. Scene N+1 opening frames to flag visual jumps." },
        ],
        skillIds: ["video-qa-continuity", "music-lipsync-timing"],
        playbookId: project.pacing_template,
        steps: [
          `Stitches ${rendered.length} of ${scenes.length} rendered scene clips (~${totalSec}s combined) with normalized resolution and frame timing.`,
          `Mixes each scene's '${project.narrator_voice || "Charon"}' TTS track over the Omni diegetic SFX track with ${duckInput.value} dB background ducking.`,
          "Applies your chosen scene transition (hard cut, 0.25s crossfade, or 0.5s dissolve) and exports synchronized .srt captions.",
          "Whenever any scene is re-voiced or re-rendered in Step 4, the previous Final Cut is invalidated so you always assemble fresh takes.",
        ],
        facts: [
          ["Rendered Clips", `${rendered.length} / ${scenes.length}`],
          ["Narrator Voice", project.narrator_voice || "Charon"],
          ["Background Ducking", `${duckInput.value} dB`],
          ["Final MP4 Status", project.final_video_media_id ? "Assembled & ready to download" : "Not assembled yet"],
        ],
      };
    }, "craft-info-btn-overlay")
  );
  if (project.final_video_media_id) {
    stage5VideoEl = el("video", {
      src: `/api/media/${project.final_video_media_id}`,
      controls: "true",
      playsinline: "true",
      preload: "auto",
    });
    screeningFrame.appendChild(stage5VideoEl);
    stage5ScrubberBar = buildVideoScrubberBar(stage5VideoEl, {
      fallbackDurationSec: runningStage5OffsetSec || Number(project.target_duration_sec || 60),
      showTenths: false,
      frameStep: false,
      jumpStepSec: 5,
      sceneOffsets: stage5SceneOffsets,
      ariaLabel: `Final film timeline scrubber for ${project.title}`,
    });
    if (assembleSt.isBusy) {
      screeningFrame.appendChild(
        buildMediaBusyOverlay({
          state: assembleSt.state,
          label: assembleSt.state === "queued" ? "Queued for Re-Assembly…" : `Assembling Film (${assembleSt.pct || 20}%)…`,
          sublabel: "In progress — no action needed",
        })
      );
    }
  } else if (assembleSt.isBusy) {
    screeningFrame.appendChild(
      buildMediaStatusBlock({
        state: assembleSt.state,
        pillText: assembleSt.state === "queued" ? "Queued" : `Assembling Now • ${assembleSt.pct || 20}%`,
        title: "Mastering your final cut…",
        subtitle: `${assembleSt.message || "Stitching rendered clips & mixing narrator audio"} — no action needed.`,
      })
    );
  } else if (assembleSt.state === "failed") {
    screeningFrame.appendChild(
      buildMediaStatusBlock({
        state: "failed",
        pillText: "! Assembly Failed — Action Needed",
        title: "Final cut could not be assembled",
        subtitle: assembleSt.error || "Click below to try assembling again.",
        actionLabel: "Retry Assemble Film",
        onAction: triggerAssembleFilm,
      })
    );
  } else if (rendered.length > 0) {
    screeningFrame.appendChild(
      buildMediaStatusBlock({
        state: "action_needed",
        pillText: "Action Needed • Ready to Assemble",
        title: `${rendered.length} of ${scenes.length} scene clips ready`,
        subtitle: `Not queued — click Assemble Final Film to stitch clips with your '${project.narrator_voice}' narration.`,
        actionLabel: "Assemble Final Film",
        onAction: triggerAssembleFilm,
      })
    );
  } else {
    screeningFrame.appendChild(
      buildMediaStatusBlock({
        state: "blocked",
        pillText: "Action Needed • Scenes Not Rendered",
        title: "No rendered scene clips yet",
        subtitle: "Render at least one scene in Step 4 before assembling your final film.",
        actionLabel: "Go to Step 4 Scenes →",
        onAction: () => {
          state.activeStage = "stage4";
          renderAll();
        },
      })
    );
  }

  const mixDrawer = el(
    "details",
    { className: "disclosure" },
    el(
      "summary",
      {},
      el(
        "span",
        { className: "title-with-info" },
        el("span", { text: "AI Smart Stitch, 3-Bus Mix & Transition Options" }),
        infoIcon(() => ({
          title: "AI Smart Stitch & 3-Bus Multi-Stem Mastering",
          stageLabel: "Step 5 of 5 • Mix & Stitch Controls",
          summary:
            "Eliminates dead-air shot tails and sudden quiet dips using Gemini multimodal editorial analysis + cinema DSP (motion-safe trimming, room-tone tail extension, lip-sync-locked J/L-cut bridges, equal-power crossfades, and continuous timeline music ducking).",
          models: [
            { role: "AI Assistant Editor", model: activeModels().vision_qa, detail: "Reviews shot boundary audio, visual tail motion, and speech curves to plan safe trims & J/L-cuts." },
            { role: "Mastering Engine", model: "PyAV 3-Bus H.264 + AAC", detail: "In-process equal-power stereo stitching, room-tone continuity fill, timeline speech-gated ducking, and 48 kHz WAV stem export." },
          ],
          skillIds: ["lyria-music-scoring", "music-lipsync-timing"],
          steps: [
            "Analyzes every rendered shot for dead-air tails, early audio cutoffs, speech boundaries, and visual tail motion.",
            "Trims static dead tails safely (never clipping active speech) or keeps moving visual tails while filling quiet audio with matched room tone.",
            "Applies lip-sync-safe J/L-cut audio handles, equal-power cosine/sine crossfades (zero -3 dB mid-cut dip), and one continuous Bus 3 music ducking envelope across the full timeline.",
          ],
          facts: [
            ["Smart Stitch", smartStitchSel.value === "ai" ? "AI (Gemini + DSP)" : smartStitchSel.value === "dsp" ? "Signal DSP Only" : "Off (Raw Clips)"],
            ["Ambient Ducking", `${duckInput.value} dB`],
            ["Music Master Level", `${musicGainInput.value} dB`],
            ["Music Ducking (Speech)", `${musicDuckInput.value} dB`],
            ["Transition", `${xfadeSel.value}s`],
            ["Export Subtitles", srtChk.checked ? "Enabled (.srt)" : "Disabled"],
          ],
        }))
      )
    ),
    el(
      "div",
      { className: "disclosure-body stack-col-12" },
      el(
        "div",
        { className: "form-row" },
        el("div", { className: "field" }, el("label", { text: "Smart Stitch Mode" }), smartStitchSel),
        el("div", { className: "field" }, el("label", { text: "Scene Transition" }), xfadeSel),
        el("div", { className: "field" }, el("label", { text: "Background Foley Ducking (dB)" }), duckInput),
        el("div", { className: "field" }, el("label", { text: "Music Master Level (dB)" }), musicGainInput),
        el("div", { className: "field" }, el("label", { text: "Music Ducking Under Speech (dB)" }), musicDuckInput)
      ),
      el("p", {
        className: "card-subtitle",
        text: "AI Smart Stitch automatically trims dead quiet tails (preserving speech & active motion), fills early audio dropouts with matched room tone, bridges cuts with J/L audio handles, and uses equal-power crossfades.",
      }),
      el("label", { className: "checkbox-row" }, srtChk, "Export synced .srt subtitles")
    )
  );

  let smartStitchPanel = null;
  if (project.final_video_media_id && stitchEditsList.length > 0) {
    const stitchEnabled = Boolean(stitchReport.enabled);
    const totalTrimmed = Number(stitchReport.total_trimmed_sec || 0);
    const jlCount = Number(stitchReport.j_l_cut_count || 0);
    const rtCount = Number(stitchReport.room_tone_patched_count || 0);
    const engineBadgeText = stitchEnabled
      ? stitchReport.ai_used
        ? "✨ AI Smart Stitch"
        : "⚡ Smart Stitch DSP"
      : "Raw Clip Stitch";

    const editRows = stitchEditsList.map((ed) => {
      const tIn = Number(ed.trim_in_sec || 0);
      const tOut = Number(ed.trim_out_sec || 0);
      const badges = [];
      if (tIn >= 0.05) badges.push(el("span", { className: "badge badge-muted", text: `-${tIn.toFixed(2)}s head` }));
      if (tOut >= 0.05) badges.push(el("span", { className: "badge badge-pass", text: `-${tOut.toFixed(2)}s tail` }));
      if (ed.room_tone_patched) badges.push(el("span", { className: "badge badge-music", text: "Room-tone fill" }));
      const tr = String(ed.transition_to_next || "");
      const ov = Number(ed.audio_overlap_sec || 0);
      if (tr === "j_cut" && ov > 0) badges.push(el("span", { className: "badge badge-pass", text: `J-cut ${ov.toFixed(2)}s` }));
      else if (tr === "l_cut" && ov > 0) badges.push(el("span", { className: "badge badge-pass", text: `L-cut ${ov.toFixed(2)}s` }));

      return el(
        "div",
        { className: "rule-row" },
        el(
          "div",
          { className: "row-between" },
          el(
            "div",
            { className: "btn-row" },
            el("strong", { text: `Shot ${ed.scene_index}: ${ed.title || ""}` }),
            el("span", {
              className: "badge badge-muted",
              text: `${Number(ed.source_duration_sec || 0).toFixed(1)}s → ${Number(ed.assembled_duration_sec || 0).toFixed(1)}s`,
            }),
            ...badges
          ),
          el("span", {
            className: "card-subtitle",
            text: `@ ${formatScrubTime(Number(ed.assembled_start_sec || 0))}`,
          })
        ),
        ed.rationale ? el("p", { className: "card-subtitle", text: String(ed.rationale) }) : null
      );
    });

    smartStitchPanel = el(
      "details",
      { className: "disclosure" },
      el(
        "summary",
        {},
        el(
          "div",
          { className: "btn-row" },
          el("span", {
            className: stitchEnabled ? "badge badge-pass" : "badge badge-muted",
            text: engineBadgeText,
          }),
          totalTrimmed >= 0.1
            ? el("span", { className: "badge badge-muted", text: `-${totalTrimmed.toFixed(1)}s dead air removed` })
            : null,
          jlCount > 0
            ? el("span", { className: "badge badge-muted", text: `${jlCount} J/L-cut bridge${jlCount === 1 ? "" : "s"}` })
            : null,
          rtCount > 0
            ? el("span", { className: "badge badge-music", text: `${rtCount} room-tone fill${rtCount === 1 ? "" : "s"}` })
            : null,
          el("span", {
            className: "card-subtitle",
            text: String(stitchReport.summary || "View per-shot Smart Stitch cut decisions"),
          })
        )
      ),
      el("div", { className: "disclosure-body stack-col-10" }, ...editRows)
    );
  }

  const backups = state.workspace.backups || [];
  const isSavingStage5 = isSaveFilmRunning();
  const isSavedStage5 = !isSavingStage5 && isFilmSavedCurrent();
  const saveWhereStage5 = getSavedVaultLabel();
  const saveStage5Btn = el("button", {
    type: "button",
    className: isSavedStage5 ? "btn btn-saved" : "btn btn-secondary",
    text: isSavingStage5 ? "Saving…" : isSavedStage5 ? "✓ Saved" : "Save Film",
    disabled: isSavingStage5 || isSavedStage5,
    title: isSavedStage5
      ? `All current film changes are saved in ${saveWhereStage5}. Changes back to Save Film automatically when you edit or generate new content.`
      : "Save complete recoverable backup (all styles, cast, clips, voiceover & final MP4)",
    onClick: () => triggerSaveFilmBackup(project.id),
  });

  const backupListRows = backups.length
    ? backups.map((b) =>
        el(
          "div",
          { className: "rule-row" },
          el(
            "div",
            { className: "row-between" },
            el(
              "div",
              {},
              el("strong", { text: formatBackupTimestamp(b.created_at) }),
              el("span", {
                className: b.has_final_video ? "badge badge-pass ml-8" : "badge badge-muted ml-8",
                text: b.has_final_video ? "Full Film + MP4" : `${b.rendered_scene_count}/${b.scene_count} clips`,
              }),
              el("span", {
                className: "badge badge-muted ml-8",
                text: formatByteSize(b.byte_size),
              })
            ),
            el(
              "div",
              { className: "btn-row" },
              makeAuthenticatedDownloadLink(
                `/api/projects/backups/${b.id}/download`,
                "Download .zip",
                "btn btn-ghost btn-sm",
                "Downloading saved film backup (.zip)…"
              ),
              el("button", {
                type: "button",
                className: "btn btn-secondary btn-sm",
                text: "Recover Copy",
                onClick: async (e) => {
                  const btn = e.currentTarget;
                  btn.disabled = true;
                  btn.textContent = "Recovering...";
                  try {
                    const res = await apiPost(`/api/projects/backups/${b.id}/restore`, {});
                    await loadProjects();
                    if (res && res.project && res.project.id) {
                      await selectProject(res.project.id);
                    }
                    showToast(`Recovered "${res.project.title}" (${res.media_restored} files).`);
                  } catch (err) {
                    showToast(err.message || "Failed to recover backup.", true);
                    btn.disabled = false;
                    btn.textContent = "Recover Copy";
                  }
                },
              })
            )
          )
        )
      )
    : [
        el("p", {
          className: "card-subtitle",
          text: "No saved backups yet. Click Save Film to archive your script, styles, cast, scene clips, voiceover, and final MP4 into recoverable storage.",
        }),
      ];

  const backupsDrawer = el(
    "details",
    { className: "disclosure", open: backups.length > 0 ? "true" : undefined },
    el(
      "summary",
      {},
      el(
        "span",
        { className: "title-with-info" },
        el("span", { text: `Saved Film Backups & Recovery (${backups.length})` }),
        infoIcon(() => {
          const gcp = (state.session && state.session.gcp) || {};
          return {
            title: "Atomic Film Vault Backups",
            stageLabel: "Step 5 of 5 • Persistence & Recovery",
            summary:
              "Saves a complete self-contained archive (.zip) of your film—including script, styles, cast images, scene videos, TTS WAVs, QA reports, and Final MP4—into private storage.",
            models: [
              { role: "Vault Storage", model: gcp.storage_backend === "gcs" ? "Private GCS Bucket" : "Local Private Vault", detail: "Stores versioned film snapshots independently of edits or project deletion." },
            ],
            steps: [
              "Exports a normalized JSON manifest (project metadata, styles, scenes, assets, rules) plus every referenced media file.",
              "Packages everything into a verified .zip archive with safe path validation on restore.",
              "Lets you recover a full playable copy anytime via 'Recover Copy' or re-import a downloaded .zip.",
            ],
            facts: [
              ["Saved Snapshots", String(backups.length)],
              ["Storage Backend", gcp.storage_backend === "gcs" ? "Google Cloud Storage (Private)" : "Local Private Vault"],
            ],
          };
        })
      )
    ),
    el(
      "div",
      { className: "disclosure-body stack-col-12" },
      el(
        "div",
        { className: "row-between" },
        el("span", {
          className: "card-subtitle",
          text: "Saved backups persist even if a film is edited or deleted.",
        }),
        makeAuthenticatedDownloadLink(
          `/api/projects/${project.id}/export-backup`,
          "Download Full Backup (.zip)",
          "btn btn-ghost btn-sm",
          "Packaging full film .zip backup for download…"
        )
      ),
      ...backupListRows
    )
  );

  const stage5StyleCfg = state.workspace.style_config || project.style_config || {};
  const stage5NarrationMode = (stage5StyleCfg.audio && stage5StyleCfg.audio.narration_mode) || "separate_tts";
  const stage5MusicCfg = (stage5StyleCfg.music && typeof stage5StyleCfg.music === "object") ? stage5StyleCfg.music : {};
  const stage5ScoreActive = stage5MusicCfg.enabled !== false && Boolean(stage5MusicCfg.media_id);
  const stage5ScoreBar = el(
    "div",
    { className: "music-preview-bar" },
    el(
      "div",
      { className: "stack-col-6" },
      el(
        "div",
        { className: "btn-row" },
        el("span", {
          className: stage5ScoreActive ? "badge badge-music" : "badge badge-muted",
          text: stage5ScoreActive ? "♪ Continuous Stitched Score (Bus 3)" : "♪ Film Score (Bus 3 — Not Set)",
        }),
        el("span", {
          className: "card-subtitle",
          text: stage5ScoreActive
            ? `${stage5MusicCfg.duration_sec ? `${Number(stage5MusicCfg.duration_sec).toFixed(0)}s ` : ""}Lyria 3 score flows seamlessly from 0:00 across all ${rendered.length || scenes.length} stitched scenes (auto-ducked under speech, swells on Music + Action).`
            : "No continuous film score yet — compose a Lyria 3 score in Step 2 to overlay seamlessly across the stitched film.",
        })
      ),
      stage5ScoreActive
        ? el("audio", {
            src: `/api/media/${stage5MusicCfg.media_id}?v=${stage5MusicCfg.version || 1}`,
            controls: "true",
            preload: "metadata",
          })
        : null
    ),
    el("button", {
      type: "button",
      className: "btn btn-ghost btn-xs",
      text: stage5ScoreActive ? "Edit Score in Step 2 →" : "Compose Score in Step 2 →",
      onClick: () => {
        state.activeStage = "stage2";
        renderAll();
      },
    })
  );
  const overflowScenes =
    stage5NarrationMode === "separate_tts"
      ? rendered.filter((s) => s.audio_fit && s.audio_fit.status === "overflow")
      : [];
  const stage5OverflowNotice = overflowScenes.length
    ? el(
        "div",
        { className: "audio-overflow-banner" },
        el("span", {
          text: `Voiceover exceeds rendered clip length on ${overflowScenes
            .map((s) => `Scene ${s.scene_index}`)
            .join(", ")}. Assembly will hold the closing frame so speech is never cut off, or jump to Step 4 to tighten narration:`,
        }),
        el(
          "div",
          { className: "btn-row" },
          ...overflowScenes.map((s) =>
            el("button", {
              type: "button",
              className: "btn btn-secondary btn-xs",
              text: `Fix Scene ${s.scene_index}`,
              onClick: () => {
                state.activeSceneId = s.id;
                state.activeStage = "stage4";
                renderAll();
              },
            })
          )
        )
      )
    : null;

  const contReport =
    project.continuity_report && typeof project.continuity_report === "object"
      ? project.continuity_report
      : {};
  const contJunctions = Array.isArray(contReport.junctions) ? contReport.junctions : [];
  const flaggedJunctions = contJunctions.filter((j) => j && (j.status === "warn" || j.status === "fail"));
  const flaggedCount = flaggedJunctions.length;
  const contFixActive = isContinuityFixRunning();
  const contFixJob = getActiveJobs().find((j) => j.job_type === "continuity_fix") || null;
  const contReportStale = isContinuityReportStale(contReport, rendered);

  const runCheckContinuity = async (triggerBtn = null, { openDialog = true } = {}) => {
    const prevLabel = triggerBtn ? triggerBtn.textContent : "";
    if (triggerBtn) {
      triggerBtn.disabled = true;
      triggerBtn.textContent = "Checking…";
    }
    try {
      const res = await apiPost(`/api/projects/${project.id}/continuity-audit`, {});
      const rep = (res && res.continuity_report) || {};
      await refreshWorkspace();
      const freshProj = (state.workspace && state.workspace.project) || project;
      const freshScenes = (state.workspace && state.workspace.scenes) || scenes;
      if (openDialog) {
        openContinuityAuditModal(freshProj, freshScenes, rep);
      } else {
        const rem = (rep.junctions || []).filter((j) => j.status === "warn" || j.status === "fail").length;
        showToast(
          rem === 0
            ? "Continuity Audit complete — all scene junctions PASS."
            : `Continuity Audit found ${rem} junction flag${rem === 1 ? "" : "s"} — apply fixes below.`,
          rem > 0
        );
      }
    } catch (err) {
      showToast(err.message || "Continuity audit failed.", true);
    } finally {
      if (triggerBtn && document.body.contains(triggerBtn)) {
        triggerBtn.disabled = false;
        triggerBtn.textContent = prevLabel;
      }
    }
  };

  let continuityPanel = null;
  if (contJunctions.length > 0 || contFixActive) {
    const overallStatus = String(contReport.overall_status || (flaggedCount > 0 ? "warn" : "pass"));
    const overallBadgeCls =
      overallStatus === "fail"
        ? "badge badge-fail"
        : overallStatus === "warn"
        ? "badge badge-warn"
        : "badge badge-pass";
    const panelCls = [
      "continuity-audit-panel",
      flaggedCount > 0 ? "has-issues" : "all-pass",
    ].join(" ");

    continuityPanel = el(
      "div",
      { className: panelCls },
      el(
        "div",
        { className: "row-between continuity-panel-header" },
        el(
          "div",
          { className: "btn-row" },
          el("strong", { text: "Cross-Scene Continuity Audit" }),
          el("span", { className: overallBadgeCls, text: overallStatus.toUpperCase() }),
          contReportStale
            ? el("span", { className: "badge badge-warn", text: "Clips changed — Re-check" })
            : null
        ),
        el(
          "div",
          { className: "btn-row" },
          flaggedCount > 0
            ? el("button", {
                type: "button",
                className: "btn btn-primary btn-sm",
                disabled: contFixActive || assembleSt.isBusy,
                text: contFixActive
                  ? "Applying & Re-rendering…"
                  : `Apply All Fixes & Re-render (${flaggedCount})`,
                onClick: () =>
                  triggerApplyContinuityFeedback(project, {
                    regenerate: true,
                    save_project_rule: true,
                    re_audit_after_render: true,
                  }),
              })
            : null,
          flaggedCount > 0
            ? el("button", {
                type: "button",
                className: "btn btn-secondary btn-sm",
                disabled: contFixActive || assembleSt.isBusy,
                text: "Apply Prompts Only",
                onClick: () =>
                  triggerApplyContinuityFeedback(project, {
                    regenerate: false,
                    save_project_rule: true,
                    re_audit_after_render: false,
                  }),
              })
            : null,
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-sm",
            disabled: contFixActive || rendered.length < 2,
            text: "Re-check",
            onClick: (e) => runCheckContinuity(e.currentTarget, { openDialog: false }),
          })
        )
      ),
      contFixActive
        ? el("div", {
            className: "continuity-busy-strip",
            text: (contFixJob && contFixJob.message) || "Applying continuity feedback, re-rendering affected scenes in timeline order, and re-auditing…",
          })
        : null,
      contReport.summary
        ? el("p", { className: "card-subtitle", text: contReport.summary })
        : null,
      el(
        "div",
        { className: "stack-col-10" },
        ...contJunctions.map((j) =>
          buildContinuityJunctionRow(project, scenes, j, {
            isBusy: contFixActive || assembleSt.isBusy,
            inModal: false,
          })
        )
      )
    );
  }

  return el(
    "div",
    { className: "centered-wide" },
    el(
      "div",
      { className: "stage-header" },
      el(
        "div",
        {},
        el("p", { className: "stage-eyebrow", text: "Step 5 of 5 • Screening Room" }),
        el(
          "div",
          { className: "title-with-info" },
          el("h2", { className: "stage-title", text: project.final_video_media_id ? "Your film is ready" : "Assemble your final cut" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Step 5 • Screening Room & Continuity Audit",
              stageLabel: "Step 5 of 5 • Final Cut",
              summary:
                "Verifies cross-scene visual continuity across every junction and applies continuity feedback directly to scene prompts + project rules before mastering your final H.264/AAC film.",
              models: [
                { role: "Cross-Scene Continuity Audit", model: m.vision_qa, detail: "Compares Scene N end-frame against Scene N+1 opening frame across every junction." },
                { role: "Continuity Feedback Patcher", model: m.planner, detail: "Rewrites flagged scene prompts with rendered end-state handoffs, saves project continuity rules, re-renders in timeline order, and auto re-audits." },
                { role: "Final Cut Mastering", model: "PyAV (H.264 + True Stereo 48 kHz / 256 kbps AAC)", detail: "Stitches scene clips, runs loudness-calibrated True Stereo 3-bus mastering (Dialogue/Foley + Center Narrator + Lyria 3 Pro Score) with stereo-linked limiting, and writes .srt captions." },
              ],
              skillIds: ["video-qa-continuity", "music-lipsync-timing", "lyria-music-scoring"],
              playbookId: project.pacing_template,
              steps: [
                "Run 'Check Continuity' (when 2+ scenes are rendered) to inspect every Scene N end frame against Scene N+1's opening frame.",
                "Click 'Apply All Fixes & Re-render' (or fix a single junction) to patch scene prompts, lock project continuity rules, re-render in timeline order, and auto re-audit.",
                "Click 'Assemble Final Film' to stitch clips, master True Stereo 3-bus audio (Dialogue/Foley + Center Narrator + Lyria 3 Pro Score) at 48 kHz / 256 kbps AAC, and export .srt subtitles.",
                "Use 'Download Stems (.zip)' for time-aligned True Stereo 48 kHz 16-bit WAV stems, or 'Save Film' to archive a recoverable full-project .zip snapshot.",
              ],
              facts: [
                ["Rendered Scenes", `${rendered.length} / ${scenes.length}`],
                ["Continuity Status", contJunctions.length ? `${String(contReport.overall_status || "pass").toUpperCase()} (${flaggedCount} flag${flaggedCount === 1 ? "" : "s"})` : "Not checked yet"],
                ["Audio Master", "True Stereo 48 kHz • 256 kbps AAC • 3-Bus Linked Limiter"],
                ["Saved Backups", String(backups.length)],
              ],
            };
          })
        ),
        buildStageModelsRow([
          ["Continuity Audit", activeModels().vision_qa],
          ["Final Mix", "True Stereo 48 kHz • 256 kbps AAC"],
        ])
      ),
      el(
        "div",
        { className: "btn-row" },
        saveStage5Btn,
        project.final_video_media_id
          ? makeAuthenticatedDownloadLink(
              `/api/media/${project.final_video_media_id}?download=1`,
              "Download MP4",
              "btn btn-teal",
              "Starting MP4 download…"
            )
          : null,
        project.final_srt_media_id
          ? makeAuthenticatedDownloadLink(
              `/api/media/${project.final_srt_media_id}?download=1`,
              "Download .SRT",
              "btn btn-secondary",
              "Downloading .SRT subtitles…"
            )
          : null,
        rendered.length > 0
          ? makeAuthenticatedDownloadLink(
              () => {
                const params = new URLSearchParams({
                  ambient_duck_db: String(Number(duckInput.value) || -14),
                  music_gain_db: String(Number(musicGainInput.value) || 0),
                  music_duck_db: String(Number(musicDuckInput.value) || -17),
                  crossfade_sec: String(Number(xfadeSel.value) || 0.25),
                  smart_stitch: String((smartStitchSel.value || "ai") !== "off"),
                });
                return `/api/projects/${project.id}/export-stems?${params.toString()}`;
              },
              "Download Stems (.zip)",
              "btn btn-secondary",
              "Packaging time-aligned True Stereo 48 kHz WAV stems (.zip)…"
            )
          : null,
        rendered.length >= 2
          ? el("button", {
              type: "button",
              className: flaggedCount > 0 ? "btn btn-secondary btn-sm" : "btn btn-secondary btn-sm",
              disabled: contFixActive,
              text: flaggedCount > 0 ? `Check Continuity (${flaggedCount})` : "Check Continuity",
              onClick: (e) => runCheckContinuity(e.currentTarget, { openDialog: true }),
            })
          : null,
        assembleBtn
      )
    ),
    el("div", { className: "panel stack-col-18" }, screeningFrame, stage5ScrubberBar, smartStitchPanel, stage5OverflowNotice, continuityPanel, filmstrip, stage5ScoreBar, mixDrawer, backupsDrawer)
  );
}

// ==================== CONTINUITY AUDIT FEEDBACK APPLICATION ====================

function isContinuityFixRunning() {
  return Boolean(state.applyingContinuity || getActiveJobs().some((j) => j.job_type === "continuity_fix"));
}

function isContinuityReportStale(report, renderedScenes) {
  if (!report || !report.audited_video_ids || typeof report.audited_video_ids !== "object") return false;
  const audited = report.audited_video_ids;
  if (Object.keys(audited).length !== renderedScenes.length) return true;
  for (const sc of renderedScenes) {
    if (!audited[sc.id] || audited[sc.id] !== sc.video_media_id) return true;
  }
  return false;
}

async function triggerApplyContinuityFeedback(project, payload, { closeOnStart = false } = {}) {
  if (isContinuityFixRunning()) {
    showToast("A continuity improvement pass is already running.");
    return;
  }
  const willRegen = Boolean(payload && payload.regenerate);
  state.applyingContinuity = true;
  if (closeOnStart) {
    closeModal();
  }
  renderWorkspace();
  try {
    ensureEventsConnected(project.id);
    const res = await apiPost(`/api/projects/${project.id}/continuity-audit/apply`, payload || {});
    if (res && res.job) {
      registerStartedJob(res.job);
    } else {
      state.applyingContinuity = false;
    }
    await refreshWorkspace();
    showToast(
      (res && res.message) ||
        (willRegen
          ? "Continuity feedback applied — re-rendering affected scenes in timeline order…"
          : "Continuity feedback applied to scene prompts.")
    );
  } catch (err) {
    state.applyingContinuity = false;
    renderWorkspace();
    showToast(err.message || "Could not apply continuity feedback.", true);
  }
}

function buildContinuityJunctionRow(project, scenes, j, { isBusy = false, inModal = false } = {}) {
  const status = String(j.status || "pass");
  const badgeCls =
    status === "fail" ? "badge badge-fail" : status === "warn" ? "badge badge-warn" : "badge badge-pass";
  const isFlagged = status === "warn" || status === "fail";
  const cat = String(j.issue_category || "none");
  const targetMode = String(j.target_scene || "to_scene");
  const targetNum = targetMode === "from_scene" ? j.from_scene : j.to_scene;
  const targetLabel =
    targetMode === "both" ? `Scenes ${j.from_scene} & ${j.to_scene}` : `Scene ${targetNum}`;
  const targetSceneObj =
    scenes.find((s) => s.id === j.target_scene_id) ||
    scenes.find((s) => Number(s.scene_index) === Number(targetNum)) ||
    null;

  const junctionTitle =
    j.from_shot_label && j.to_shot_label
      ? `${j.from_shot_label} → ${j.to_shot_label}`
      : `Scene ${j.from_scene} → Scene ${j.to_scene}`;
  const boundaryBadge =
    j.same_story_scene === true
      ? el("span", {
          className: "badge badge-accent",
          title: "Shots inside the same constant-set Scene — strict blocking, lighting & set continuity check",
          text: "SAME SCENE",
        })
      : j.scene_boundary_type === "new_scene"
      ? el("span", {
          className: "badge badge-muted",
          title: "Narrative cut to a new Scene — location/lighting change expected",
          text: "NEW SCENE",
        })
      : null;

  return el(
    "div",
    { className: isFlagged ? "rule-row continuity-junction-flagged" : "rule-row" },
    el(
      "div",
      { className: "row-between" },
      el(
        "div",
        { className: "btn-row" },
        el("strong", { text: junctionTitle }),
        boundaryBadge,
        cat && cat !== "none"
          ? el("span", { className: "badge badge-muted", text: cat.toUpperCase() })
          : null,
        j.applied
          ? el("span", { className: "badge badge-pass", text: "✓ Applied" })
          : null
      ),
      el("span", { className: badgeCls, text: status.toUpperCase() })
    ),
    el("div", { className: "card-subtitle mt-8", text: j.summary || "" }),
    j.bridge_suggestion
      ? el("div", { className: "scene-qa-fix mt-6", text: `Bridge fix (${targetLabel}): ${j.bridge_suggestion}` })
      : null,
    j.applied && j.applied_summary
      ? el("div", { className: "continuity-applied-note mt-6", text: `Applied: ${j.applied_summary}` })
      : null,
    isFlagged
      ? el(
          "div",
          { className: "btn-row mt-10" },
          el("button", {
            type: "button",
            className: "btn btn-primary btn-xs",
            disabled: isBusy,
            text: j.applied ? `Re-apply & Re-render ${targetLabel}` : `Apply & Re-render ${targetLabel}`,
            onClick: () =>
              triggerApplyContinuityFeedback(
                project,
                {
                  from_scene: j.from_scene,
                  to_scene: j.to_scene,
                  regenerate: true,
                  save_project_rule: true,
                  re_audit_after_render: true,
                },
                { closeOnStart: inModal }
              ),
          }),
          el("button", {
            type: "button",
            className: "btn btn-secondary btn-xs",
            disabled: isBusy,
            text: "Apply Prompt",
            onClick: () =>
              triggerApplyContinuityFeedback(
                project,
                {
                  from_scene: j.from_scene,
                  to_scene: j.to_scene,
                  regenerate: false,
                  save_project_rule: true,
                  re_audit_after_render: false,
                },
                { closeOnStart: inModal }
              ),
          }),
          targetSceneObj
            ? el("button", {
                type: "button",
                className: "btn btn-ghost btn-xs",
                text: `Open Scene ${targetSceneObj.scene_index}`,
                onClick: () => {
                  if (inModal) closeModal();
                  state.activeSceneId = targetSceneObj.id;
                  state.activeStage = "stage4";
                  renderAll();
                },
              })
            : null
        )
      : null
  );
}

function openContinuityAuditModal(project, scenes, rep) {
  const junctions = Array.isArray(rep && rep.junctions) ? rep.junctions : [];
  const flagged = junctions.filter((j) => j && (j.status === "warn" || j.status === "fail"));
  const busy = isContinuityFixRunning();

  const rows = junctions.map((j) =>
    buildContinuityJunctionRow(project, scenes, j, { isBusy: busy, inModal: true })
  );

  const footerBtns = [];
  if (flagged.length > 0) {
    footerBtns.push(
      el("button", {
        type: "button",
        className: "btn btn-primary",
        disabled: busy,
        text: `Apply All Fixes & Re-render (${flagged.length})`,
        onClick: () =>
          triggerApplyContinuityFeedback(
            project,
            {
              regenerate: true,
              save_project_rule: true,
              re_audit_after_render: true,
            },
            { closeOnStart: true }
          ),
      }),
      el("button", {
        type: "button",
        className: "btn btn-secondary",
        disabled: busy,
        text: "Apply Prompts Only",
        onClick: () =>
          triggerApplyContinuityFeedback(
            project,
            {
              regenerate: false,
              save_project_rule: true,
              re_audit_after_render: false,
            },
            { closeOnStart: true }
          ),
      })
    );
  }

  openModal(
    "Cross-Scene Continuity Audit",
    [
      el("p", {
        className: "card-subtitle",
        text:
          (rep && rep.summary) ||
          (flagged.length
            ? `Found ${flagged.length} junction flag(s). Apply fixes below to patch scene prompts, lock project continuity rules, re-render in timeline order, and auto re-audit.`
            : "All audited scene junctions passed continuity review."),
      }),
      el("div", { className: "stack-col-12 mt-12" }, ...rows),
    ],
    footerBtns
  );
}

// ==================== SAVE & RECOVER FILM BACKUPS ====================

function formatByteSize(bytes) {
  const n = Number(bytes || 0);
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  if (n >= 1024) return `${Math.round(n / 1024)} KB`;
  return `${n} B`;
}

function formatAutosaveIntervalLabel(seconds) {
  const s = Math.max(1, Math.round(Number(seconds || 120)));
  if (s >= 60 && s % 60 === 0) {
    const mins = s / 60;
    return mins === 1 ? "every 1 min" : `every ${mins} min`;
  }
  return `every ${s}s`;
}

function formatBackupTimestamp(epochSec) {
  if (!epochSec) return "Saved snapshot";
  try {
    return new Date(Number(epochSec) * 1000).toLocaleString();
  } catch {
    return "Saved snapshot";
  }
}

function isSaveFilmRunning() {
  return Boolean(state.savingFilm || getActiveJobs().some((j) => j.job_type === "save_backup"));
}

function isFilmSavedCurrent() {
  const ws = state.workspace;
  if (!ws) return false;
  if (ws.save_status && typeof ws.save_status.is_saved_current === "boolean") {
    return ws.save_status.is_saved_current;
  }
  const activeBackend =
    (state.session && state.session.gcp && state.session.gcp.storage_backend) || "local";
  const matching = (Array.isArray(ws.backups) ? ws.backups : []).filter(
    (b) => activeBackend !== "gcs" || b.storage_backend === "gcs"
  );
  const latest = matching.length ? matching[0] : null;
  if (!latest || !latest.created_at) return false;
  const savedAt = Number(latest.created_at) || 0;
  const timestamps = [Number((ws.project && (ws.project.updated_at || ws.project.created_at)) || 0)];
  for (const a of ws.assets || []) timestamps.push(Number(a.updated_at || a.created_at || 0));
  for (const s of ws.scenes || []) timestamps.push(Number(s.updated_at || s.created_at || 0));
  const latestMod = Math.max(...timestamps);
  return savedAt + 0.05 >= latestMod;
}

function markWorkspaceUnsavedLocally() {
  if (!state.workspace) return;
  const nowSec = Date.now() / 1000;
  if (state.workspace.project) {
    state.workspace.project.updated_at = nowSec;
  }
  state.workspace.save_status = {
    ...(state.workspace.save_status || {}),
    is_saved_current: false,
    has_unsaved_changes: true,
    latest_modified_at: nowSec,
  };
  renderTopbar();
}

function getSavedVaultLabel() {
  const ws = state.workspace;
  const backend =
    (ws && ws.save_status && ws.save_status.storage_backend) ||
    (state.session && state.session.gcp && state.session.gcp.storage_backend) ||
    "local";
  return backend === "gcs" ? "Cloud Vault (GCS)" : "Local Vault";
}

function makeAuthenticatedDownloadLink(apiPathOrFn, label, className, noticeText = "") {
  const resolveSafePath = () => {
    const raw = typeof apiPathOrFn === "function" ? apiPathOrFn() : apiPathOrFn;
    return typeof raw === "string" && raw.startsWith("/api/") ? raw : "/api/auth/session";
  };
  return el("a", {
    className,
    href: resolveSafePath(),
    text: label,
    onClick: async (e) => {
      e.preventDefault();
      try {
        const fresh = await apiGet("/api/auth/session");
        state.session = fresh;
        setCsrfToken(fresh.csrf_token);
        if (!fresh.authenticated) {
          showLockScreen("Your studio session expired. Enter your password to continue.");
          return;
        }
        const safePath = resolveSafePath();
        if (noticeText) {
          showToast(noticeText);
        }
        window.location.assign(safePath);
      } catch (err) {
        showToast(err.message || "Could not start download — please refresh and try again.", true);
      }
    },
  });
}

async function triggerSaveFilmBackup(projectId) {
  if (isSaveFilmRunning()) {
    showToast("A film backup save is already in progress.");
    return;
  }
  if (isFilmSavedCurrent()) {
    showToast(`Film is already saved in ${getSavedVaultLabel()}.`);
    return;
  }
  state.savingFilm = true;
  renderTopbar();
  renderWorkspace();
  try {
    ensureEventsConnected(projectId);
    const res = await apiPost(`/api/projects/${projectId}/save?background=true`, {});
    if (res && res.job) {
      registerStartedJob(res.job);
      renderTopbar();
      if (res.already_running) {
        showToast("Film backup save is already in progress.");
      }
      return;
    }
    state.savingFilm = false;
    if (state.workspace && res) {
      if (res.backups) state.workspace.backups = res.backups;
      if (res.save_status) state.workspace.save_status = res.save_status;
    }
    const b = res && res.backup;
    const where = b && b.storage_backend === "gcs" ? "Cloud Vault (GCS)" : "Local Vault";
    showToast(`Film saved to ${where} (${formatByteSize(b && b.byte_size)})`);
    renderTopbar();
    renderWorkspace();
  } catch (err) {
    state.savingFilm = false;
    renderTopbar();
    renderWorkspace();
    showToast(err.message || "Failed to save film backup.", true);
  }
}

async function openRecoverFilmModal() {
  try {
    const data = await apiGet("/api/projects/backups");
    const backups = data.backups || [];

    const uploadInp = el("input", {
      type: "file",
      accept: ".zip,application/zip",
      className: "file-input-hidden",
    });
    uploadInp.addEventListener("change", async () => {
      const file = uploadInp.files && uploadInp.files[0];
      if (!file) return;
      try {
        showToast("Restoring film backup...");
        const res = await apiUpload("/api/projects/import-backup", file);
        closeModal();
        await loadProjects();
        if (res && res.project && res.project.id) {
          await selectProject(res.project.id);
        }
        showToast(`Recovered "${res.project.title}" (${res.media_restored} files).`);
      } catch (err) {
        showToast(err.message || "Failed to import film backup.", true);
      }
    });

    const listWrap = el("div", { className: "stack-col-12 mt-12" });
    if (!backups.length) {
      listWrap.appendChild(
        el("p", {
          className: "card-subtitle",
          text: "No saved film backups found in your Vault yet. Click Save Film on any project, or upload a .zip backup file below.",
        })
      );
    } else {
      for (const b of backups) {
        const labelStr = String(b.label || "").trim();
        const isAuto = labelStr.startsWith("Autosave");
        const subtitleParts = [
          formatBackupTimestamp(b.created_at),
          `${b.rendered_scene_count}/${b.scene_count} clips`,
          formatByteSize(b.byte_size),
          b.storage_backend === "gcs" ? "GCS Vault" : "Local Vault",
        ];
        if (labelStr && !isAuto) {
          subtitleParts.unshift(labelStr);
        }
        listWrap.appendChild(
          el(
            "div",
            { className: "rule-row" },
            el(
              "div",
              { className: "row-between" },
              el(
                "div",
                {},
                el(
                  "div",
                  { className: "backup-title-row" },
                  el("strong", { text: b.project_title || "Saved Film" }),
                  isAuto
                    ? el("span", {
                        className: "badge badge-muted",
                        text: labelStr,
                      })
                    : null
                ),
                el("div", {
                  className: "card-subtitle",
                  text: subtitleParts.join(" • "),
                })
              ),
              el(
                "div",
                { className: "btn-row" },
                makeAuthenticatedDownloadLink(
                  `/api/projects/backups/${b.id}/download`,
                  "Download .zip",
                  "btn btn-ghost btn-sm",
                  "Downloading saved film backup (.zip)…"
                ),
                el("button", {
                  type: "button",
                  className: "btn btn-primary btn-sm",
                  text: "Recover",
                  onClick: async (e) => {
                    const btn = e.currentTarget;
                    btn.disabled = true;
                    btn.textContent = "Recovering...";
                    try {
                      const res = await apiPost(`/api/projects/backups/${b.id}/restore`, {});
                      closeModal();
                      await loadProjects();
                      if (res && res.project && res.project.id) {
                        await selectProject(res.project.id);
                      }
                      showToast(`Recovered "${res.project.title}" (${res.media_restored} files).`);
                    } catch (err) {
                      showToast(err.message || "Failed to recover film.", true);
                      btn.disabled = false;
                      btn.textContent = "Recover";
                    }
                  },
                })
              )
            )
          )
        );
      }
    }

    openModal(
      "Recover Saved Film",
      [
        el("p", {
          className: "card-subtitle",
          text: "Restore a complete film (script, styles, cast, clips, voiceover & final MP4) from your saved Vault snapshots or upload a downloaded .zip backup.",
        }),
        listWrap,
        uploadInp,
      ],
      [
        el("button", {
          type: "button",
          className: "btn btn-secondary",
          text: "Upload .zip Backup",
          onClick: () => uploadInp.click(),
        }),
      ]
    );
  } catch (err) {
    showToast(err.message || "Could not load saved film backups.", true);
  }
}

// ==================== DRAWERS: RULEBOOK & STUDIO STATUS ====================

async function openRulebookModal() {
  try {
    const data = await apiGet("/api/rules");
    const rules = data.rules || [];

    const catSel = el(
      "select",
      {},
      ...["action", "character", "prop", "composition", "audio", "text"].map((c) =>
        el("option", { value: c, text: c })
      )
    );
    const symInp = el("input", { type: "text", placeholder: "e.g., Wise old king looks like Santa Claus" });
    const instInp = el("textarea", { placeholder: "Rule compiled into prompts to prevent this..." });

    const listWrap = el("div", {});
    for (const r of rules) {
      listWrap.appendChild(
        el(
          "div",
          { className: "rule-row" },
          el(
            "div",
            { className: "row-between" },
            el(
              "div",
              {},
              el("span", { className: "badge badge-warn", text: r.category }),
              el("strong", { className: "ml-8", text: r.symptom })
            ),
            el(
              "div",
              { className: "btn-row" },
              r.can_edit === false
                ? el("span", {
                    className: "badge badge-muted",
                    text: r.enabled ? "Built-in • Active" : "Built-in • Paused",
                    title: "Built-in studio guardrail rule (shared default)",
                  })
                : el("button", {
                    type: "button",
                    className: r.enabled ? "btn btn-teal btn-sm" : "btn btn-ghost btn-sm",
                    text: r.enabled ? "Active" : "Paused",
                    onClick: async () => {
                      await apiPost(`/api/rules/${r.id}/toggle`, { enabled: !r.enabled });
                      if (r.scope === "project" && r.project_id === state.activeProjectId) {
                        markWorkspaceUnsavedLocally();
                      }
                      await openRulebookModal();
                    },
                  }),
              r.can_edit === false
                ? null
                : el("button", {
                    type: "button",
                    className: "btn btn-ghost btn-sm",
                    text: "Remove",
                    onClick: async () => {
                      await apiPost(`/api/rules/${r.id}/delete`, {});
                      if (r.scope === "project" && r.project_id === state.activeProjectId) {
                        markWorkspaceUnsavedLocally();
                      }
                      await openRulebookModal();
                    },
                  })
            )
          ),
          el("div", { className: "card-subtitle mt-12", text: r.rule_instruction })
        )
      );
    }

    openModal("Guardrail Rulebook", [
      el("p", {
        className: "card-subtitle",
        text: "Active guardrails apply automatically to every scene prompt so you don't repeat expensive mistakes.",
      }),
      el("div", { className: "section-heading", text: `Saved Rules (${rules.length})` }),
      listWrap,
      el(
        "details",
        { className: "disclosure" },
        el("summary", { text: "+ Add a new guardrail rule" }),
        el(
          "div",
          { className: "disclosure-body" },
          el("div", { className: "field" }, el("label", { text: "Category" }), catSel),
          el("div", { className: "field" }, el("label", { text: "What goes wrong" }), symInp),
          el("div", { className: "field" }, el("label", { text: "Rule to prevent it" }), instInp),
          el("button", {
            type: "button",
            className: "btn btn-primary btn-sm",
            text: "Save Rule",
            onClick: async () => {
              try {
                await apiPost("/api/rules", {
                  category: catSel.value,
                  symptom: symInp.value.trim(),
                  rule_instruction: instInp.value.trim(),
                  scope: "global",
                });
                showToast("Rule added.");
                await openRulebookModal();
              } catch (err) {
                showToast(err.message, true);
              }
            },
          })
        )
      ),
    ]);
  } catch (err) {
    showToast(err.message, true);
  }
}

function openStudioStatusModal() {
  const s = state.session || {};
  const gcp = s.gcp || {};
  const m = s.models || {};

  const autosave = s.autosave || {};
  const autosaveLabel = autosave.enabled === false
    ? "Disabled"
    : `Active • ${formatAutosaveIntervalLabel(autosave.interval_sec || 120)} (last ${autosave.max_keep_per_project || 3} rolling checkpoints/film)`;

  const kv = el(
    "div",
    { className: "kv-grid panel-soft" },
    el("div", { className: "kv-label", text: "Mode" }),
    el("div", { text: s.mock_mode ? "Zero-Spend Dry-Run Mode" : "Live Gemini API" }),
    el("div", { className: "kv-label", text: "GCP Project" }),
    el("div", { text: gcp.project_id || "Not connected (run scripts/setup_gcp.sh)" }),
    el("div", { className: "kv-label", text: "Auth Mode" }),
    el("div", { text: gcp.auth_mode || "mock" }),
    el("div", { className: "kv-label", text: "Media Storage" }),
    el("div", { text: gcp.storage_backend === "gcs" ? "Private GCS Bucket" : "Local Private Vault" }),
    el("div", { className: "kv-label", text: "Generation Autosave" }),
    el("div", { text: autosaveLabel }),
    el("div", { className: "kv-label", text: "Planner & Vision QA" }),
    el("div", { text: m.planner || "-" }),
    el("div", { className: "kv-label", text: "Style & Cast Images" }),
    el("div", { text: m.image || "-" }),
    el("div", { className: "kv-label", text: "Scene Video" }),
    el("div", { text: m.video || "-" }),
    el("div", { className: "kv-label", text: "Narrator Voice" }),
    el("div", { text: m.tts || "-" })
  );

  const skillsData = s.skills || { core: [], playbooks: [], core_groups: [], playbook_groups: [] };
  const coreGroups = Array.isArray(skillsData.core_groups) ? skillsData.core_groups : [];
  const playbookGroups = Array.isArray(skillsData.playbook_groups) ? skillsData.playbook_groups : [];

  const skillsOverview = el(
    "div",
    { className: "studio-skills-overview panel-soft mt-12" },
    el(
      "div",
      { className: "row-between" },
      el(
        "div",
        {},
        el("strong", {
          className: "studio-skills-title",
          text: `Craft Skills Library (${(skillsData.core || []).length} core • ${(skillsData.playbooks || []).length} playbooks)`,
        }),
        el("div", {
          className: "muted-xs",
          text: `${coreGroups.length} filmmaking departments & ${playbookGroups.length} genre playbook groups`,
        })
      ),
      el("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: "Browse All Skills →",
        onClick: () => openSkillsLibraryModal(state.session),
      })
    ),
    coreGroups.length
      ? el(
          "div",
          { className: "studio-skills-section" },
          el("div", { className: "craft-info-heading", text: "Core Craft Departments" }),
          el(
            "div",
            { className: "studio-skills-pill-row" },
            ...coreGroups.map((grp, idx) =>
              el("button", {
                type: "button",
                className: "studio-skill-group-pill",
                text: `${idx + 1}. ${grp.title} (${(grp.skills || []).length})`,
                title: grp.description || "",
                onClick: () => openSkillsLibraryModal(state.session, { tab: "core", groupId: grp.id }),
              })
            )
          )
        )
      : null,
    playbookGroups.length
      ? el(
          "div",
          { className: "studio-skills-section" },
          el("div", { className: "craft-info-heading", text: "Genre Playbook Groups" }),
          el(
            "div",
            { className: "studio-skills-pill-row" },
            ...playbookGroups.map((grp) =>
              el("button", {
                type: "button",
                className: "studio-skill-group-pill is-playbook",
                text: `${grp.title} (${(grp.skills || []).length})`,
                title: grp.description || "",
                onClick: () => openSkillsLibraryModal(state.session, { tab: "playbooks", groupId: grp.id }),
              })
            )
          )
        )
      : null
  );

  openModal(
    "Studio & Cloud Status",
    [kv, skillsOverview],
    [
      el("button", {
        type: "button",
        className: "btn btn-ghost btn-sm",
        text: "Reset Local Session",
        onClick: async () => {
          closeModal();
          const ok = await confirmDialog(
            "Reset Local Session",
            "Invalidate your current session cookie and reload StoryCraft?",
            "Reset"
          );
          if (!ok) return;
          try {
            await apiPost("/api/auth/logout", {});
          } catch {
            // ignore
          }
          clearClientAuth();
          window.location.href = "/";
        },
      }),
    ]
  );
}

init();
