/**
 * StoryCraft — Calm, Guided 5-Stage AI Film Studio Frontend
 * Strict DOM construction (zero innerHTML, zero inline styles), progressive disclosure,
 * Master-Detail Stage 4 Scene Director, SSE live progress, and Guardrail Rulebook.
 */

import { apiGet, apiPost, apiUpload, clearClientAuth, setCsrfToken, setSessionRefreshHandler } from "./api.js?v=20261201b";
import { createInfoTrigger } from "./craft_info.js?v=20261201c";
import { clear, el } from "./dom.js?v=20261201b";
import { closeModal, confirmDialog, openModal, showToast } from "./modals.js?v=20261201c";
import { openVoiceStudioModal } from "./voice_studio.js?v=20261201a";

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
  generatingAssetBatch: false,
  editingDirection: false,
  creatingNew: false,
  eventSource: null,
  activeJob: null,
};

async function init() {
  document.getElementById("btn-new-film").addEventListener("click", () => {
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
          skillIds: ["omni-cinematic-direction", "causal-physics-world-lock", "video-qa-continuity"],
          steps: [
            "Seeds 12 production-tested failure rules (e.g., 1-image = 1-perspective, empty props, rigid world-lock physics, clean voice bed).",
            "When you report an issue in Step 4, the planner rewrites the failing beat and extracts a compact reusable rule.",
            "Enabled global and project rules are appended deterministically during Step 4 prompt compilation.",
          ],
        };
      })
    );
  }
  document.getElementById("btn-open-settings").addEventListener("click", openStudioStatusModal);

  setSessionRefreshHandler(async () => {
    try {
      const fresh = await apiGet("/api/auth/session");
      state.session = fresh;
      setCsrfToken(fresh.csrf_token);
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
    renderModeDot();
    await loadProjects();
    if (state.projects.length > 0) {
      await selectProject(state.projects[0].id);
    } else {
      state.creatingNew = true;
      renderAll();
    }
  } catch (err) {
    showToast(err.message || "Failed to initialize StoryCraft.", true);
  }
}

function renderModeDot() {
  const slot = document.getElementById("mode-dot-slot");
  clear(slot);
  const isMock = Boolean(state.session && state.session.mock_mode);
  const gcp = (state.session && state.session.gcp) || {};
  const label = isMock
    ? "Dry-Run Mode"
    : gcp.project_id
    ? `GCP: ${gcp.project_id}`
    : "Live Gemini API";

  slot.appendChild(el("span", { className: isMock ? "status-dot mock" : "status-dot live" }));
  slot.appendChild(el("span", { text: label }));
}

async function loadProjects() {
  const data = await apiGet("/api/projects");
  state.projects = data.projects || [];
  renderProjectList();
}

async function selectProject(projectId, preserveStage = false) {
  state.creatingNew = false;
  state.editingDirection = false;
  state.activeAssetCategory = "all";
  state.generatingAssetIds.clear();
  state.generatingAssetBatch = false;
  state.activeProjectId = projectId;
  const ws = await apiGet(`/api/projects/${projectId}`);
  state.workspace = ws;
  if (!preserveStage) {
    state.activeStage = inferStageFromStatus(ws.project.status, ws.assets, ws.scenes);
  }
  syncActiveSceneSelection();
  connectEvents(projectId);
  renderAll();
}

async function refreshWorkspace() {
  if (!state.activeProjectId) return;
  const ws = await apiGet(`/api/projects/${state.activeProjectId}`);
  state.workspace = ws;
  const runningJobs = (ws.jobs || []).filter((j) => j.status === "queued" || j.status === "running");
  if (!runningJobs.some((j) => j.job_type === "asset_batch")) {
    state.generatingAssetBatch = false;
  }
  const activeTargetIds = new Set(runningJobs.filter((j) => j.target_id).map((j) => j.target_id));
  for (const aid of Array.from(state.generatingAssetIds)) {
    if (!activeTargetIds.has(aid)) {
      state.generatingAssetIds.delete(aid);
    }
  }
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

function disconnectEvents() {
  if (state.eventSource) {
    state.eventSource.close();
    state.eventSource = null;
  }
  state.activeJob = null;
  renderJobBanner();
}

function connectEvents(projectId) {
  disconnectEvents();
  const es = new EventSource(`/api/projects/${projectId}/events`);
  es.onmessage = (evt) => {
    try {
      const msg = JSON.parse(evt.data);
      if (msg.type === "job_update") {
        state.activeJob = msg.payload;
        renderJobBanner();
        if (msg.payload.status === "completed" || msg.payload.status === "failed") {
          if (msg.payload.job_type === "asset_batch") {
            state.generatingAssetBatch = false;
          } else if (msg.payload.target_id) {
            state.generatingAssetIds.delete(msg.payload.target_id);
          }
        }
        if (msg.payload.status === "completed") {
          showToast(msg.payload.message || "Done");
          window.setTimeout(() => {
            if (state.activeJob && state.activeJob.id === msg.payload.id) {
              state.activeJob = null;
              renderJobBanner();
            }
          }, 2800);
        } else if (msg.payload.status === "failed") {
          showToast(msg.payload.error_public || "Task failed.", true);
        }
      } else if (msg.type === "project_refresh") {
        refreshWorkspace().catch(() => {});
      }
    } catch {
      // ignore keepalive
    }
  };
  state.eventSource = es;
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
  banner.appendChild(
    el("div", {
      text: j.status === "failed" ? `Failed: ${j.error_public || j.message}` : `${j.message} (${pct}%)`,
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

function renderProjectList() {
  const list = document.getElementById("project-list");
  clear(list);
  if (!state.projects.length) {
    list.appendChild(el("div", { className: "project-item-meta", text: "No films yet" }));
    return;
  }
  for (const p of state.projects) {
    const active = p.id === state.activeProjectId && !state.creatingNew;
    list.appendChild(
      el(
        "div",
        {
          className: active ? "project-item active" : "project-item",
          onClick: () => selectProject(p.id),
        },
        el(
          "div",
          { className: "flex-truncate" },
          el("div", { className: "project-item-title", text: p.title }),
          el("div", { className: "project-item-meta", text: `${p.aspect_ratio} • ${p.target_duration_sec}s` })
        ),
        el("button", {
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
            if (!state.activeProjectId && state.projects.length) {
              await selectProject(state.projects[0].id);
            } else {
              renderAll();
            }
          },
        })
      )
    );
  }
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
  titleBar.appendChild(el("h2", { className: "project-heading", text: project.title }));
  const saveTopBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-sm",
    text: "Save Film",
    title: "Save complete recoverable backup (all styles, cast, clips, voiceover & final MP4)",
    onClick: () => triggerSaveFilmBackup(project.id, saveTopBtn),
  });
  titleBar.appendChild(saveTopBtn);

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

function renderWorkspace() {
  const root = document.getElementById("workspace-view");
  clear(root);

  if (state.creatingNew || !state.workspace) {
    root.appendChild(buildNewFilmHeroView());
    return;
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
  scriptTextArea.addEventListener("input", () => {
    const val = scriptTextArea.value.trim();
    if (!val && attachedScript && !attachedScript.filename) {
      attachedScript = null;
      refreshScriptAttachUI();
    } else if (val) {
      const words = (val.match(/\b[\w']+\b/g) || []).length;
      attachedScript = {
        filename: (attachedScript && attachedScript.filename) || "Pasted Script",
        format: (attachedScript && attachedScript.format) || "txt",
        text: val,
        word_count: words,
        estimated_scenes: (attachedScript && attachedScript.estimated_scenes) || Math.max(3, Math.min(10, Math.round(words / 45) || 4)),
        truncated: false,
      };
      refreshScriptBadgeOnly();
    }
  });

  const scriptAttachBar = el("div", { className: "script-attach-bar hidden" });
  const scriptDrawer = el(
    "div",
    { className: "script-drawer hidden" },
    el("div", { className: "script-drawer-label", text: "Uploaded / Pasted Script (adapted faithfully into scenes)" }),
    scriptTextArea
  );
  const scriptMetaSpan = el("span", { className: "script-meta-text" });

  function refreshScriptBadgeOnly() {
    if (!attachedScript) return;
    const parts = [
      attachedScript.filename,
      `${attachedScript.word_count} words`,
      `~${attachedScript.estimated_scenes} scenes`,
    ];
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
        refreshScriptAttachUI();
      },
    });
    scriptAttachBar.append(
      el(
        "div",
        { className: "script-pill-info" },
        el("span", { className: "badge badge-pass", text: "Script Attached" }),
        scriptMetaSpan
      ),
      el("div", { className: "btn-row" }, togglePreviewBtn, removeScriptBtn)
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
    uploadScriptBtn.textContent = "Reading script...";
    try {
      const parsed = await apiUpload("/api/projects/parse-script", file);
      attachedScript = parsed;
      scriptTextArea.value = parsed.text || "";
      if (!premiseInp.value.trim() && parsed.suggested_premise) {
        premiseInp.value = parsed.suggested_premise;
      }
      if (!titleInp.value.trim() && parsed.suggested_title) {
        titleInp.value = parsed.suggested_title;
      }
      refreshScriptAttachUI();
      showToast(`Script loaded: ${parsed.filename} (${parsed.word_count} words)`);
    } catch (err) {
      showToast(err.message || "Failed to parse script file.", true);
    } finally {
      uploadScriptBtn.disabled = false;
      uploadScriptBtn.textContent = "Upload Script";
      scriptFileInput.value = "";
    }
  });

  const durSel = el(
    "select",
    { className: "pill-select" },
    el("option", { value: "45", text: "45 sec" }),
    el("option", { value: "60", text: "60 sec", selected: "true" }),
    el("option", { value: "90", text: "90 sec" }),
    el("option", { value: "120", text: "2 min" })
  );

  const aspectSel = el(
    "select",
    { className: "pill-select" },
    el("option", { value: "16:9", text: "16:9 Wide" }),
    el("option", { value: "9:16", text: "9:16 Vertical" })
  );

  const templates = (state.session && state.session.pacing_templates) || [];
  const tplSel = el(
    "select",
    { className: "pill-select" },
    ...templates.map((t) => el("option", { value: t.id, text: t.name }))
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
    )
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
      skillIds: ["story-style-inspiration", "narrator-voice-casting", "nano-banana-assets", "omni-cinematic-direction", "causal-physics-world-lock"],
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

// ==================== STAGE 1: STORYBOARD ====================

function buildStage1StoryView() {
  const { project, assets, scenes } = state.workspace;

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
        buildBtn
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
        el("p", { className: "script-quote", text: `"${sc.narration_text}"` }),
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
  const stage1UploadScriptBtn = el("button", {
    type: "button",
    className: "btn btn-secondary",
    text: project.source_script ? "Replace Script" : "Upload Script",
    onClick: () => stage1ScriptInput.click(),
  });
  stage1ScriptInput.addEventListener("change", async () => {
    const file = stage1ScriptInput.files && stage1ScriptInput.files[0];
    if (!file) return;
    stage1UploadScriptBtn.disabled = true;
    stage1UploadScriptBtn.textContent = "Adapting script...";
    try {
      const res = await apiUpload(`/api/projects/${project.id}/upload-script`, file);
      await refreshWorkspace();
      showToast(
        `Adapted storyboard from ${(res.script && res.script.filename) || file.name} (${(res.script && res.script.word_count) || 0} words).`
      );
    } catch (err) {
      showToast(err.message || "Failed to upload script.", true);
    } finally {
      stage1UploadScriptBtn.disabled = false;
      stage1UploadScriptBtn.textContent = project.source_script ? "Replace Script" : "Upload Script";
      stage1ScriptInput.value = "";
    }
  });

  const sourceScriptDisclosure = project.source_script
    ? el(
        "details",
        { className: "disclosure" },
        el("summary", {
          text: `Source Script: ${project.script_filename || "Uploaded Script"} (${(project.source_script.match(/\b[\w']+\b/g) || []).length} words)`,
        }),
        el(
          "div",
          { className: "disclosure-body" },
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
        stage1ScriptInput,
        stage1UploadScriptBtn,
        el("button", {
          type: "button",
          className: "btn btn-primary",
          text: "Next: Style →",
          onClick: async () => {
            await apiPost(`/api/projects/${project.id}/settings`, { status: "style_key" });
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

function openEditSceneModal(projectId, scene) {
  const titleInp = el("input", { type: "text", value: scene.title });
  const textInp = el("input", {
    type: "text",
    value: scene.on_screen_text || "",
    placeholder: "Optional on-screen card (e.g., France, 1782)",
  });
  const narrInp = el("textarea", { value: scene.narration_text || "" });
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
      text: "↻ Regenerate Prompt",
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
      text: "Rewrite",
    });

    async function runRegenerate(feedbackText) {
      const cleanFeedback = (feedbackText || "").trim();
      freshBtn.disabled = true;
      applyBtn.disabled = true;
      steerToggleBtn.disabled = true;
      freshBtn.textContent = "Rewriting...";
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
        freshBtn.textContent = "↻ Regenerate Prompt";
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
      } catch {
        // retry on generate/continue
      }
    }
  });

  // ---- 1. Visual Style Card ----
  const visualTag =
    visual.media_kind === "video" && visual.media_id
      ? "Video"
      : visual.source_type === "image" && visual.media_id
      ? "Image"
      : visual.media_id
      ? `v${visual.version || 1}`
      : "Prompt";

  const visualFrame = el("div", {
    className: visual.media_id ? "style-preview-frame" : "style-preview-frame style-preview-empty",
    onClick: visual.media_id ? null : () => visualFileInp.click(),
  });
  if (visual.media_id && visual.media_kind === "video") {
    visualFrame.appendChild(
      el("video", {
        src: `/api/media/${visual.media_id}?v=${visual.version || 1}`,
        controls: "true",
        muted: "true",
        loop: "true",
        playsinline: "true",
        preload: "metadata",
      })
    );
  } else if (visual.media_id) {
    visualFrame.appendChild(
      el("img", {
        src: `/api/media/${visual.media_id}?v=${visual.version || 1}`,
        alt: "Visual style",
      })
    );
  } else {
    visualFrame.appendChild(
      el("div", {
        className: "style-empty-note",
        text: "Click to upload image/video, or generate below",
      })
    );
  }

  const visualGenBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-sm",
    text: visual.media_id ? "Regenerate" : "Generate",
    onClick: async () => {
      const prompt = visualPromptInp.value.trim();
      if (prompt.length < 3) {
        showToast("Enter a visual style prompt first.", true);
        return;
      }
      visualGenBtn.disabled = true;
      visualGenBtn.textContent = "Generating...";
      try {
        await apiPost(`/api/projects/${project.id}/styles/generate`, {
          target: "visual",
          prompt,
        });
      } catch (err) {
        showToast(err.message, true);
        visualGenBtn.disabled = false;
        visualGenBtn.textContent = visual.media_id ? "Regenerate" : "Generate";
      }
    },
  });

  const visualCard = el(
    "div",
    { className: "panel style-card" },
    el(
      "div",
      { className: "style-card-header" },
      el(
        "div",
        {},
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
                "Visual Style anchors your film's rendering medium, color palette, lighting, and lens texture—locking visual cohesion across all Step 3 Cast/Set images and Step 4 Scene videos.",
              models: [
                { role: "Prompt Authoring & Refinement", model: m.planner, detail: "Studies the story world (and iconic genre/franchise craft) to write or steer the visual prompt." },
                { role: "Keyframe Rendering", model: m.image, detail: "Generates the Master Style Key preview image in your project aspect ratio." },
                { role: "Reference DNA Extraction", model: m.vision_qa, detail: "Extracts transferable medium, palette, and lighting DNA if you upload a reference image/video." },
              ],
              skillIds: hasUploaded
                ? ["story-style-inspiration", "reference-analyzer", "nano-banana-assets"]
                : ["story-style-inspiration", "nano-banana-assets"],
              playbookId: project.pacing_template,
              steps: [
                "Studies the story's setting, era, emotional tone, and genre lineage to draft a concrete visual prompt.",
                "Use '↻ Regenerate Prompt' for a fresh artistic angle or 'Refine' to steer the prompt directly.",
                "Generates a Style Key image via Nano Banana (or extracts Visual DNA from an uploaded image/video).",
                "Locks the resulting keyframe into Reference Slot #1 for all Cast, Props, Sets, and Omni video clips.",
              ],
              facts: [
                ["Source Mode", visual.source_type || "prompt"],
                ["Preview Version", visual.media_id ? `v${visual.version || 1} (${visual.media_kind || "image"})` : "Prompt only (not rendered yet)"],
                ["Extracted Ref DNA", visual.analysis && visual.analysis.style_summary ? "Active" : "None (prompt-driven)"],
              ],
              promptLabel: "Inspect Active Visual Style Prompt",
              promptText: visualPromptInp.value.trim() || visual.prompt || "",
            };
          })
        ),
        el("p", { className: "style-card-sub", text: `Look, colors, texture • ${activeModels().image}` })
      ),
      el("span", { className: visual.media_id ? "badge badge-pass" : "badge badge-muted", text: visualTag })
    ),
    visualFrame,
    visual.suggestion_note
      ? el("div", { className: "style-suggestion-note", text: `Story match: ${visual.suggestion_note}` })
      : null,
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
          text: "Image / Video",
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
      visualGenBtn
    )
  );

  // ---- 2. Temporal Style Card ----
  const temporalTag =
    temporal.shared_with_visual && temporal.media_id
      ? "Shared"
      : temporal.source_type === "video" && temporal.media_id
      ? "Video"
      : temporal.media_id
      ? `v${temporal.version || 1}`
      : "Prompt";

  const temporalFrame = el("div", {
    className: temporal.media_id ? "style-preview-frame" : "style-preview-frame style-preview-empty",
    onClick: temporal.media_id ? null : () => temporalVideoInp.click(),
  });
  if (temporal.media_id) {
    temporalFrame.appendChild(
      el("video", {
        src: `/api/media/${temporal.media_id}?v=${temporal.version || 1}`,
        controls: "true",
        muted: "true",
        loop: "true",
        playsinline: "true",
        preload: "metadata",
      })
    );
  } else {
    temporalFrame.appendChild(
      el("div", {
        className: "style-empty-note",
        text: "Click to upload video, or generate below",
      })
    );
  }

  const temporalGenBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-sm",
    text: temporal.media_id ? "Regenerate" : "Generate",
    onClick: async () => {
      const prompt = temporalPromptInp.value.trim();
      if (prompt.length < 3) {
        showToast("Enter a temporal style prompt first.", true);
        return;
      }
      temporalGenBtn.disabled = true;
      temporalGenBtn.textContent = "Generating...";
      try {
        await apiPost(`/api/projects/${project.id}/styles/generate`, {
          target: "temporal",
          prompt,
          duration_sec: 4,
        });
      } catch (err) {
        showToast(err.message, true);
        temporalGenBtn.disabled = false;
        temporalGenBtn.textContent = temporal.media_id ? "Regenerate" : "Generate";
      }
    },
  });

  const canShareVisualVideo =
    visual.media_kind === "video" && Boolean(visual.media_id) && !temporal.shared_with_visual;

  const temporalCard = el(
    "div",
    { className: "panel style-card" },
    el(
      "div",
      { className: "style-card-header" },
      el(
        "div",
        {},
        el(
          "div",
          { className: "title-with-info" },
          el("h3", { className: "style-card-title", text: "Temporal" }),
          infoIcon(() => {
            const m = activeModels();
            const hasUploaded = temporal.source_type === "video" && Boolean(temporal.media_id);
            return {
              title: "Temporal Style • Motion & Pacing",
              stageLabel: "Step 2 of 5 • Temporal DNA",
              summary:
                "Temporal Style governs how the camera moves, how shots transition, and how energy flows across time—separate from still visual look.",
              models: [
                { role: "Motion Prompt Authoring", model: m.planner, detail: "Matches camera trajectory and cadence to your story genre and playbook." },
                { role: "Motion Preview Video", model: m.video, detail: "Renders a 4s single-take motion study anchored to your Visual keyframe." },
                { role: "Temporal Video Analyzer", model: m.vision_qa, detail: "Samples frames from an uploaded reference video to extract transferable motion DNA." },
              ],
              skillIds: hasUploaded
                ? ["story-style-inspiration", "omni-cinematic-direction", "camera-direction", "reference-analyzer", "causal-physics-world-lock"]
                : ["story-style-inspiration", "omni-cinematic-direction", "camera-direction", "causal-physics-world-lock"],
              playbookId: project.pacing_template,
              steps: [
                "Applies Camera Direction, Omni Cinematic Direction, Causal Physics World-Lock, and Story-Matched Style skills so the motion prompt describes one unbroken continuous camera trajectory (zero jump-cut wording).",
                "Sanitizes any accidental cut/transition phrasing before compiling the 4s single-take motion study prompt for Gemini Omni.",
                "Compiles Temporal Style into every Step 4 Scene SEQUENCE block while preserving rigid world-lock for stationary props.",
              ],
              facts: [
                ["Source Mode", temporal.shared_with_visual ? "Shared reference video" : temporal.source_type || "prompt"],
                ["Video Reference Active", temporal.use_video_reference && temporal.media_id ? `Yes (${temporal.duration_sec || 4}s)` : "Prompt-guided"],
                ["Zero Jump-Cut Guard", "Active (strips cut/transition terms for single-take clips)"],
                ["Extracted Motion DNA", temporal.analysis && temporal.analysis.motion_summary ? "Active" : "None (prompt-driven)"],
              ],
              promptLabel: "Inspect Active Temporal Motion Prompt",
              promptText: temporalPromptInp.value.trim() || temporal.prompt || "",
              secondaryPromptLabel: "Inspect Compiled 4-Part Prompt Sent to Gemini Omni",
              secondaryPromptText: temporal.compiled_prompt || "",
            };
          })
        ),
        el("p", { className: "style-card-sub", text: `Motion, camera, pacing • ${activeModels().video}` })
      ),
      el("span", { className: temporal.media_id ? "badge badge-pass" : "badge badge-muted", text: temporalTag })
    ),
    temporalFrame,
    temporal.suggestion_note
      ? el("div", { className: "style-suggestion-note", text: `Story match: ${temporal.suggestion_note}` })
      : null,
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
          text: "Video",
          onClick: () => temporalVideoInp.click(),
        }),
        canShareVisualVideo
          ? el("button", {
              type: "button",
              className: "btn btn-ghost btn-sm",
              text: "Same as Visual",
              onClick: async () => {
                await apiPost(`/api/projects/${project.id}/styles/update`, {
                  temporal_use_visual_video: true,
                });
                await refreshWorkspace();
              },
            })
          : null,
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
    )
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
    title: "Open Flow-style 30-Voice Studio to search, preview, and customize narrator performance",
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

  const audioTag =
    audio.source_type === "audio" && audio.media_id
      ? "Audio"
      : audio.media_id
      ? `v${audio.version || 1}`
      : currentVoice;

  const audioFrame = el(
    "div",
    { className: "style-preview-frame style-audio-stage" },
    el("div", { className: "style-voice-row" }, voiceSel, browseVoicesBtn),
    audio.media_id
      ? el("audio", {
          src: `/api/media/${audio.media_id}?v=${audio.version || 1}`,
          controls: "true",
          preload: "metadata",
        })
      : el("div", {
          className: "style-empty-note",
          text: "Generate to audition voice, browse all 30 voices, or upload an audio clip",
        })
  );

  const audioGenBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-sm",
    text: audio.media_id ? "Regenerate" : "Generate",
    onClick: async () => {
      const prompt = audioPromptInp.value.trim();
      if (prompt.length < 3) {
        showToast("Enter an audio style prompt first.", true);
        return;
      }
      audioGenBtn.disabled = true;
      audioGenBtn.textContent = "Generating...";
      try {
        await apiPost(`/api/projects/${project.id}/styles/generate`, {
          target: "audio",
          prompt,
          narrator_voice: voiceSel.value,
        });
      } catch (err) {
        showToast(err.message, true);
        audioGenBtn.disabled = false;
        audioGenBtn.textContent = audio.media_id ? "Regenerate" : "Generate";
      }
    },
  });

  const audioCard = el(
    "div",
    { className: "panel style-card" },
    el(
      "div",
      { className: "style-card-header" },
      el(
        "div",
        {},
        el(
          "div",
          { className: "title-with-info" },
          el("h3", { className: "style-card-title", text: "Audio" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Audio & Narrator Voice Casting",
              stageLabel: "Step 2 of 5 • Voice & Soundscape",
              summary:
                "Casts the best-fit studio narrator voice for your story, writes story-informed vocal delivery direction for TTS, and keeps non-vocal music/soundscape cues cleanly separated for Omni video clips.",
              models: [
                { role: "Voice Casting & Delivery Direction", model: m.planner, detail: "Selects from the 8 studio voices and crafts separate vocal delivery vs. score/ambience cues." },
                { role: "Narrator Voice Synthesis", model: m.tts, detail: "Synthesizes audition clips and Step 4 scene narration using SpeechMetadata(style=...) so tone directions are never spoken aloud." },
              ],
              skillIds: ["narrator-voice-casting", "music-lipsync-timing"],
              playbookId: project.pacing_template,
              steps: [
                "Matches the story's world, audience, and emotional register to one of 8 studio voices (Kore, Puck, Charon, Fenrir, Aoede, Leda, Orus, Zephyr).",
                "Sends the Delivery prompt strictly via TTS SpeechMetadata (never concatenated into the spoken transcript).",
                "Routes only the non-vocal Music & Soundscape cue into Gemini Omni's SOUND block so video clips stay speech-free for clean voiceover mixing.",
              ],
              facts: [
                ["Active Voice", currentVoice],
                ["Story-Suggested Voice", suggestedVoice || currentVoice],
                ["Audio Preview", audio.media_id ? `v${audio.version || 1} (${audio.duration_sec ? `${audio.duration_sec.toFixed(1)}s` : "ready"})` : "Not auditioned yet"],
                ["Non-Vocal Soundscape", audio.soundscape_hint || "Derived per scene"],
              ],
              promptLabel: "Inspect Narrator Delivery Direction (SpeechMetadata)",
              promptText: audioPromptInp.value.trim() || audio.prompt || "",
            };
          })
        ),
        el("p", { className: "style-card-sub", text: `Narrator voice & delivery • ${activeModels().tts}` })
      ),
      el("span", { className: audio.media_id ? "badge badge-pass" : "badge badge-muted", text: audioTag })
    ),
    audioFrame,
    audio.suggestion_note
      ? el("div", { className: "style-suggestion-note", text: `Voice cast: ${audio.suggestion_note}` })
      : null,
    audioPromptTools,
    audioPromptInp,
    audio.soundscape_hint
      ? el("div", { className: "style-soundscape-hint", text: `Music & soundscape: ${audio.soundscape_hint}` })
      : null,
    el(
      "div",
      { className: "row-between" },
      el(
        "div",
        { className: "btn-row" },
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: "Audio",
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
    )
  );

  const hasExistingStylePrompts = Boolean(
    (visual.prompt || "").trim() || (temporal.prompt || "").trim() || (audio.prompt || "").trim()
  );
  const suggestStylesBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-sm",
    text: hasExistingStylePrompts ? "↻ Regenerate All Prompts" : "Suggest from Story",
    title: "Study this story and generate fresh Visual, Temporal, and Narrator Audio prompts",
    onClick: async () => {
      suggestStylesBtn.disabled = true;
      suggestStylesBtn.textContent = "Rewriting all...";
      try {
        const res = await apiPost(`/api/projects/${project.id}/styles/suggest`, {
          target: "all",
          different_angle: hasExistingStylePrompts,
        });
        showToast((res && res.message) || "Applied fresh story-matched style & voice recommendations.");
        await refreshWorkspace();
      } catch (err) {
        showToast(err.message || "Could not suggest styles.", true);
        suggestStylesBtn.disabled = false;
        suggestStylesBtn.textContent = hasExistingStylePrompts ? "↻ Regenerate All Prompts" : "Suggest from Story";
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
              stageLabel: "Step 2 of 5 • Visual, Temporal & Audio",
              summary:
                "Step 2 locks three independent creative axes—Visual look, Temporal camera/motion cadence, and Narrator Voice/Audio—before generating any Cast, Set, or Scene renders.",
              models: [
                { role: "Story-Matched Style & Voice Director", model: m.planner, detail: "Generates initial suggestions, fresh alternatives, and custom-steered rewrites." },
                { role: "Visual Style Key", model: m.image, detail: "Renders the Master Style Key reference image." },
                { role: "Temporal Motion Study", model: m.video, detail: "Renders an optional 4s motion preview clip." },
                { role: "Voice Audition", model: m.tts, detail: "Auditions the locked narrator voice on Scene 1's opening line." },
              ],
              skillIds: ["story-style-inspiration", "narrator-voice-casting", "reference-analyzer", "omni-cinematic-direction"],
              playbookId: project.pacing_template,
              steps: [
                "Auto-populates story-matched prompts and recommended voice when the blueprint is created.",
                "Use per-card '↻ Regenerate Prompt' or 'Refine' (or '↻ Regenerate All Prompts') to explore fresh angles or steer any card independently.",
                "Upload your own image, video, or audio clip anytime—Vision QA extracts transferable Style/Motion DNA without copying subjects.",
                "Saving/locking styles automatically recompiles all scenes and marks existing Cast/Sets for restyling if Visual Style changed.",
              ],
            };
          })
        ),
        buildStageModelsRow([
          ["Visual", activeModels().image],
          ["Temporal", activeModels().video],
          ["Audio", activeModels().tts],
          ["Ref DNA", activeModels().planner],
        ])
      ),
      el(
        "div",
        { className: "btn-row" },
        suggestStylesBtn,
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          text: "Use 1 video for Visual & Temporal",
          onClick: () => sharedVideoInp.click(),
        }),
        continueBtn
      )
    ),
    el("div", { className: "style-cards-grid" }, visualCard, temporalCard, audioCard)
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

function assetNeedsAttention(asset) {
  const qaStatus = asset.qa_status || "pending";
  const needsRestyle = qaStatus === "pending" && Boolean(asset.media_id) && !asset.approved;
  return qaStatus === "fail" || qaStatus === "warn" || needsRestyle;
}

function buildStage3CastView() {
  const { project, assets, scenes } = state.workspace;
  const styleCfg = state.workspace.style_config || project.style_config || {};
  const visual = styleCfg.visual || {};
  const allAssets = assets.filter((a) => a.kind !== "style_key");
  const sceneUsage = buildAssetSceneUsageMap(scenes);

  const anyGenerated = allAssets.some((a) => Boolean(a.media_id));
  const allGenerated = allAssets.length > 0 && allAssets.every((a) => Boolean(a.media_id));
  const readyCount = allAssets.filter((a) => a.qa_status === "pass" && Boolean(a.approved)).length;
  const flaggedCount = allAssets.filter((a) => a.qa_status === "fail" || a.qa_status === "warn").length;
  const restyleCount = allAssets.filter((a) => Boolean(a.media_id) && !a.approved && a.qa_status === "pending").length;
  const attentionCount = allAssets.filter(assetNeedsAttention).length;

  // Reset attention filter cleanly if all issues are resolved
  if (state.activeAssetCategory === "attention" && attentionCount === 0) {
    state.activeAssetCategory = "all";
  }

  async function triggerAssetBatch(force) {
    if (state.generatingAssetBatch) return;
    if (!state.eventSource || state.eventSource.readyState === 2) {
      connectEvents(project.id);
    }
    state.generatingAssetBatch = true;
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${project.id}/assets/generate-all`, force ? { force: true } : {});
      if (res && res.job) {
        state.activeJob = res.job;
        renderJobBanner();
        showToast(res.job.message || "Regenerating Cast & Sets...");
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

  const primaryBtn = allGenerated
    ? el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Continue to Scenes →",
        onClick: async () => {
          await apiPost(`/api/projects/${project.id}/settings`, { status: "scenes" });
          state.activeStage = "stage4";
          await refreshWorkspace();
        },
      })
    : el("button", {
        type: "button",
        className: "btn btn-primary",
        disabled: state.generatingAssetBatch,
        text: state.generatingAssetBatch ? "Generating..." : "Generate All Cast & Sets",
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

  const styleAnchorBar = el(
    "div",
    { className: "style-anchor-bar" },
    visualThumbId
      ? el(
          "div",
          { className: "style-anchor-thumb" },
          el("img", {
            src: `/api/media/${visualThumbId}?v=${visual.version || 1}`,
            alt: "Step 2 Visual Style",
          })
        )
      : el("span", { className: "badge badge-muted", text: "Prompt Style" }),
    el(
      "div",
      { className: "style-anchor-info" },
      el(
        "div",
        { className: "title-with-info" },
        el("span", { className: "style-anchor-label", text: "Step 2 Visual Style" }),
        infoIcon(() => {
          const m = activeModels();
          return {
            title: "Master Style Key Anchor",
            stageLabel: "Step 3 of 5 • Style Conditioning",
            summary:
              "Every character, prop, and location in Step 3 is conditioned on this Master Style Key (both its image pixels and extracted Visual DNA) so your entire cast belongs to one cohesive film world.",
            models: [
              { role: "Style-Conditioned Asset Renderer", model: m.image, detail: "Receives the Master Style Key as visual reference alongside each asset's single-perspective prompt." },
            ],
            skillIds: ["nano-banana-assets", "reference-analyzer"],
            playbookId: project.pacing_template,
            steps: [
              "Passes the Step 2 Visual Style keyframe (and extracted Style DNA if uploaded) to Nano Banana during every asset render.",
              "Enforces kind-specific composition rules (isolated characters, empty unoccupied props, edge-to-edge unoccupied sets).",
              "Automatically flags existing cast images for restyling whenever Step 2 Visual Style changes.",
            ],
            facts: [
              ["Anchor Mode", visualThumbId ? `${visual.source_type || "prompt"} keyframe (v${visual.version || 1})` : "Prompt-only style anchor"],
              ["Style Summary", visualSummary],
            ],
          };
        })
      ),
      el("span", { className: "style-anchor-text", text: visualSummary })
    ),
    el("button", {
      type: "button",
      className: "btn btn-ghost btn-sm",
      text: "Edit Style",
      onClick: () => {
        state.activeStage = "stage2";
        renderAll();
      },
    })
  );

  // Bucket assets by category
  const buckets = new Map();
  for (const cat of ASSET_CATEGORIES) {
    buckets.set(cat.kind, []);
  }
  const otherAssets = [];
  for (const asset of allAssets) {
    if (buckets.has(asset.kind)) {
      buckets.get(asset.kind).push(asset);
    } else {
      otherAssets.push(asset);
    }
  }

  // Category filter bar
  const filterTabs = [
    { id: "all", label: "All", count: allAssets.length },
    ...ASSET_CATEGORIES.map((cat) => ({
      id: cat.kind,
      label: cat.shortLabel,
      count: buckets.get(cat.kind).length,
    })),
  ];
  if (attentionCount > 0) {
    filterTabs.push({
      id: "attention",
      label: "Needs Attention",
      count: attentionCount,
      warn: true,
    });
  }

  const filterBar = el(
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
      state.activeAssetCategory === "attention" ? rawItems.filter(assetNeedsAttention) : rawItems;

    if (state.activeAssetCategory === "attention" && items.length === 0) {
      continue;
    }

    const catReady = rawItems.filter((a) => a.qa_status === "pass" && Boolean(a.approved)).length;
    const sectionHeader = el(
      "div",
      { className: "asset-section-header" },
      el(
        "div",
        { className: "asset-section-heading" },
        el("h3", { className: "asset-section-title", text: cat.title }),
        el("span", {
          className: catReady === rawItems.length && rawItems.length > 0 ? "badge badge-pass" : "badge badge-muted",
          text: rawItems.length > 0 ? `${catReady}/${rawItems.length} ready` : "0",
        })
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
      const gridCls = cat.kind === "character" ? "asset-gallery asset-gallery-characters" : "asset-gallery";
      const grid = el("div", { className: gridCls });
      for (const asset of items) {
        grid.appendChild(buildCleanAssetCard(project.id, asset, sceneUsage.get(asset.id) || []));
      }
      sectionEl.appendChild(grid);
    } else {
      sectionEl.appendChild(el("div", { className: "asset-empty-row", text: cat.emptyText }));
    }
    sectionsWrap.appendChild(sectionEl);
  }

  if (otherAssets.length > 0 && (state.activeAssetCategory === "all" || state.activeAssetCategory === "attention")) {
    const filteredOther =
      state.activeAssetCategory === "attention" ? otherAssets.filter(assetNeedsAttention) : otherAssets;
    if (filteredOther.length > 0) {
      const grid = el("div", { className: "asset-gallery" });
      for (const asset of filteredOther) {
        grid.appendChild(buildCleanAssetCard(project.id, asset, sceneUsage.get(asset.id) || []));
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
    flaggedCount > 0
      ? `${readyCount} of ${allAssets.length} ready • Vision QA flagged ${flaggedCount} asset(s) below.`
      : restyleCount > 0
      ? `Step 2 Visual Style changed — regenerate ${restyleCount} asset(s) to match the new look.`
      : `${readyCount} of ${allAssets.length} ready • All generated in your Step 2 Visual Style.`;

  return el(
    "div",
    {},
    el(
      "div",
      { className: "stage-header" },
      el(
        "div",
        {},
        el("p", { className: "stage-eyebrow", text: "Step 3 of 5 • Cast, Props & Sets" }),
        el(
          "div",
          { className: "title-with-info" },
          el("h2", { className: "stage-title", text: "Cast, Props & Sets" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Step 3 • Style-Conditioned Asset Foundry & Vision QA",
              stageLabel: "Step 3 of 5 • Cast, Props & Sets",
              summary:
                "Generates consistent, single-perspective reference images for every character, prop, and location—then automatically audits each image with multimodal Vision QA before Step 4 video rendering.",
              models: [
                { role: "Asset Image Synthesis", model: m.image, detail: "Generates clean single-view Cast, Prop, and Set images conditioned on your Step 2 Visual Style." },
                { role: "Automated Vision QA & View Split", model: m.vision_qa, detail: "Inspects each rendered asset for visual consistency, ghost people, text leaks, and multi-perspective cutaways." },
              ],
              skillIds: ["nano-banana-assets", "video-qa-continuity", "reference-analyzer"],
              playbookId: project.pacing_template,
              steps: [
                "Wraps each asset prompt with strict single-perspective & kind-specific craft directives (zero turnarounds, zero cutaways, empty props/sets).",
                "Conditions Nano Banana on the Step 2 Master Style Key image so lighting, texture, and palette match.",
                "Runs Gemini Vision QA immediately after render; if a multi-view composite or defect is spotted, offers 1-click 'Split into 2 Views' or 'Fix & Regenerate'.",
              ],
              facts: [
                ["Total Assets", `${allAssets.length} (${readyCount} approved & QA-passed)`],
                ["Vision QA Flagged", String(flaggedCount)],
                ["Awaiting Restyle", String(restyleCount)],
              ],
            };
          })
        ),
        el("p", {
          className: "stage-desc",
          text: stageDescText,
        }),
        buildStageModelsRow([
          ["Assets & Portraits", activeModels().image],
          ["Character Reel (3s)", activeModels().video],
          ["30 Studio Voices", activeModels().tts],
          ["Vision QA & Split", activeModels().vision_qa],
        ])
      ),
      el(
        "div",
        { className: "btn-row" },
        anyGenerated
          ? el("button", {
              type: "button",
              className: "btn btn-secondary",
              disabled: state.generatingAssetBatch,
              text: state.generatingAssetBatch ? "Regenerating All..." : "Regenerate All",
              onClick: () => triggerAssetBatch(true),
            })
          : null,
        primaryBtn
      )
    ),
    styleAnchorBar,
    filterBar,
    sectionsWrap
  );
}

function buildCleanAssetCard(projectId, asset, sceneNumbers = []) {
  const qa = asset.qa_report || {};
  const qaStatus = asset.qa_status || "pending";
  const isCharacter = asset.kind === "character";
  const cprof = (asset.character_profile && typeof asset.character_profile === "object") ? asset.character_profile : {};
  const portraitMediaId = isCharacter ? (cprof.portrait_media_id || asset.media_id || null) : asset.media_id || null;
  const portraitVer = isCharacter ? (cprof.portrait_version || asset.version || 1) : (asset.version || 1);
  const fullBodyMediaId = isCharacter ? (cprof.full_body_media_id || null) : null;
  const fullBodyVer = isCharacter ? (cprof.full_body_version || 1) : 1;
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

  const cardCls =
    qaStatus === "fail" ? "asset-card qa-fail" : qaStatus === "pass" ? "asset-card qa-pass" : "asset-card";

  // Hidden per-view upload inputs for Character Portrait & Full Body
  const portraitUploadInp = isCharacter
    ? el("input", { type: "file", accept: "image/png,image/jpeg,image/webp", className: "file-input-hidden" })
    : null;
  const fullBodyUploadInp = isCharacter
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

  let thumb;
  if (isCharacter) {
    const pSlot = el("div", {
      className: portraitMediaId ? "char-view-slot" : "char-view-slot char-view-empty",
      onClick: portraitMediaId ? null : () => portraitUploadInp.click(),
    });
    pSlot.appendChild(el("span", { className: "char-media-pill", text: "1. Portrait" }));
    if (portraitMediaId) {
      pSlot.appendChild(
        el("img", {
          src: `/api/media/${portraitMediaId}?v=${portraitVer}`,
          alt: `${asset.name} Portrait`,
        })
      );
    } else {
      pSlot.appendChild(el("span", { className: "char-view-placeholder", text: "Face & hair anchor" }));
    }

    const fbSlot = el("div", {
      className: fullBodyMediaId ? "char-view-slot" : "char-view-slot char-view-empty",
      onClick: fullBodyMediaId ? null : () => fullBodyUploadInp.click(),
    });
    fbSlot.appendChild(el("span", { className: "char-media-pill", text: "2. Full Body" }));
    if (fullBodyMediaId) {
      fbSlot.appendChild(
        el("img", {
          src: `/api/media/${fullBodyMediaId}?v=${fullBodyVer}`,
          alt: `${asset.name} Full Body`,
        })
      );
    } else {
      fbSlot.appendChild(el("span", { className: "char-view-placeholder", text: "Uses Portrait as ref" }));
    }

    thumb = el("div", { className: "char-dual-grid" }, portraitUploadInp, fullBodyUploadInp, pSlot, fbSlot);
  } else {
    thumb = el("div", { className: "asset-thumb" });
    if (asset.media_id) {
      thumb.appendChild(
        el("img", {
          src: `/api/media/${asset.media_id}?v=${asset.version}`,
          alt: asset.name,
        })
      );
    } else {
      thumb.appendChild(el("span", { text: "Not generated yet" }));
    }
  }

  const needsRestyle = qaStatus === "pending" && Boolean(asset.media_id) && !asset.approved;
  const bothCharImgs = isCharacter && Boolean(portraitMediaId && fullBodyMediaId);
  const badgeText =
    qaStatus === "pass"
      ? bothCharImgs
        ? "✓ 2/2 Images"
        : isCharacter && portraitMediaId
        ? "1/2 Portrait"
        : "✓ Ready"
      : qaStatus === "fail"
      ? "! Issue Caught"
      : qaStatus === "warn"
      ? "! Review"
      : needsRestyle
      ? "Restyle"
      : "Pending";
  const badgeCls =
    qaStatus === "pass"
      ? "badge badge-pass"
      : qaStatus === "fail"
      ? "badge badge-fail"
      : qaStatus === "warn" || needsRestyle
      ? "badge badge-warn"
      : "badge badge-muted";

  async function triggerSingleAssetGenerate(payload = {}) {
    if (state.generatingAssetIds.has(asset.id)) return;
    if (!state.eventSource || state.eventSource.readyState === 2) {
      connectEvents(projectId);
    }
    state.generatingAssetIds.add(asset.id);
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate`, payload);
      if (res && res.job) {
        state.activeJob = res.job;
        renderJobBanner();
      }
      showToast(`Generating ${asset.name}...`);
    } catch (err) {
      state.generatingAssetIds.delete(asset.id);
      renderWorkspace();
      showToast(err.message || `Failed to regenerate ${asset.name}.`, true);
    }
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
    if (state.generatingAssetIds.has(asset.id)) return;
    if (!state.eventSource || state.eventSource.readyState === 2) {
      connectEvents(projectId);
    }
    const mode = payload.mode || "both";
    state.generatingAssetIds.add(asset.id);
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate-character`, {
        mode,
        portrait_prompt: payload.portrait_prompt || (charPortraitInp ? charPortraitInp.value.trim() : undefined),
        full_body_prompt: payload.full_body_prompt || (charFullBodyInp ? charFullBodyInp.value.trim() : undefined),
        include_video: mode === "reel" || Boolean(payload.include_video),
        include_voice_preview: Boolean(payload.include_voice_preview),
        duration_sec: 3,
      });
      if (res && res.job) {
        state.activeJob = res.job;
        renderJobBanner();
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
    if (state.generatingAssetIds.has(asset.id)) return;
    if (!state.eventSource || state.eventSource.readyState === 2) {
      connectEvents(projectId);
    }
    state.generatingAssetIds.add(asset.id);
    renderWorkspace();
    try {
      const res = await apiPost(`/api/projects/${projectId}/assets/${asset.id}/split-views`, {});
      if (res && res.job) {
        state.activeJob = res.job;
        renderJobBanner();
      }
      await refreshWorkspace();
      showToast(`Split ${asset.name} into 2 single-view references — generating both...`);
    } catch (err) {
      state.generatingAssetIds.delete(asset.id);
      renderWorkspace();
      showToast(err.message || `Failed to split ${asset.name}.`, true);
    }
  }

  const isGenerating = state.generatingAssetIds.has(asset.id);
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
              disabled: isGenerating,
              text: isGenerating ? "Splitting..." : "Split into 2 Views",
              onClick: () => triggerSplitAssetViews(),
            })
          : null,
        qa.suggested_prompt_patch
          ? el("button", {
              type: "button",
              className: isMultiPerspectiveQA ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm",
              disabled: isGenerating,
              text: isGenerating ? "Fixing..." : "Fix & Regenerate",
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
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          disabled: isGenerating,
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
      )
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
                  ? "Step 3 of 5 • Flow-Style 2-Image Character (Portrait → Full Body + Voice)"
                  : `Step 3 of 5 • ${asset.kind.toUpperCase()} Reference`,
                summary: isCharacter
                  ? "Follows the Google Flow 2-image Character pipeline on Nano Banana Pro: Image 1 (Portrait) locks exact face, hair, and Step 2 medium on a clean studio backdrop, then Image 2 (Full Body) anchors directly to Image 1 (Portrait) + subject-free Visual DNA so face, wardrobe, and clean backdrop stay 100% locked with zero scene bleed."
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
          sceneLabel ? el("div", { className: "asset-scene-meta", text: sceneLabel }) : null
        ),
        el("span", { className: badgeCls, text: badgeText })
      ),
      !isCharacter && (asset.description || asset.visual_prompt)
        ? el("p", { className: "asset-desc", text: asset.description || asset.visual_prompt })
        : null,
      isCharacter
        ? el(
            "div",
            { className: "char-prompts-stack" },
            el(
              "div",
              { className: "char-prompt-block" },
              el(
                "div",
                { className: "style-prompt-bar" },
                el(
                  "span",
                  { className: "title-with-info" },
                  el("span", { className: "style-prompt-label", text: "1. Portrait prompt" }),
                  infoIcon(() => {
                    const m = activeModels();
                    return {
                      title: `${asset.name} • Image 1: Portrait Prompt`,
                      stageLabel: "Step 3 of 5 • Character Face & Hair Anchor",
                      summary:
                        "Generates a tight head-and-shoulders close-up portrait conditioned on your Step 2 Visual Style keyframe, locking exact facial identity before Full Body is rendered.",
                      models: [
                        { role: "Prompt Author", model: m.planner, detail: "Drafted dedicated facial portrait prompt following nano-banana-assets." },
                        { role: "Portrait Renderer", model: m.image, detail: "Generates Image 1 anchored to [Step 2 Style Key]." },
                      ],
                      skillIds: ["nano-banana-assets", "video-qa-continuity"],
                      steps: [
                        "Locks exact face, eyes, hair, expression, age, and neckline in Step 2 Visual Style.",
                        "Feeds directly as Reference Image #2 when generating Full Body so the face never drifts.",
                      ],
                      promptLabel: "Portrait Prompt",
                      promptText: charPortraitInp.value.trim(),
                    };
                  })
                ),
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
                    disabled: isGenerating || state.generatingAssetBatch,
                    text: isGenerating ? "..." : portraitMediaId ? "↻ Portrait" : "Gen Portrait",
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
                el(
                  "span",
                  { className: "title-with-info" },
                  el("span", { className: "style-prompt-label", text: "2. Full-body prompt (uses Portrait ref)" }),
                  infoIcon(() => {
                    const m = activeModels();
                    return {
                      title: `${asset.name} • Image 2: Full-Body Prompt`,
                      stageLabel: "Step 3 of 5 • Portrait-Locked Full Body",
                      summary:
                        "Uses this dedicated full-body prompt while passing Image 1 (Portrait) + subject-free Visual Style DNA to Nano Banana Pro (gemini-3-pro-image)—locking exact face, hair, brushwork, and clean studio backdrop into a full head-to-toe figure with zero scene bleed.",
                      models: [
                        { role: "Prompt Author", model: m.planner, detail: "Drafted dedicated head-to-toe silhouette, wardrobe, and footwear prompt." },
                        { role: "Full-Body Renderer (Nano Banana Pro)", model: m.image, detail: "Anchored directly to [Image 1 Portrait] + Visual Style DNA for zero face drift or background bleed." },
                        { role: "Face-Lock Vision QA + Auto-Heal", model: m.vision_qa, detail: "Compares Full Body directly against Portrait and auto-heals once if any defect is caught." },
                      ],
                      skillIds: ["nano-banana-assets", "video-qa-continuity"],
                      steps: [
                        "Automatically generates Image 1 (Portrait) first if it doesn't exist yet.",
                        "Passes Image 1 (Portrait) as the primary reference alongside your Full-Body prompt + Visual DNA so candles/arches from the Step 2 Style Key never bleed behind the character.",
                        "Regenerating Full Body keeps your approved Portrait face completely intact while updating outfit or posture.",
                      ],
                      promptLabel: "Full-Body Prompt",
                      promptText: charFullBodyInp.value.trim(),
                      secondaryPromptLabel: cprof.full_body_compiled_prompt ? "Inspect Compiled Full-Body Prompt Sent to Nano Banana Pro" : "",
                      secondaryPromptText: cprof.full_body_compiled_prompt || "",
                    };
                  })
                ),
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
                    disabled: isGenerating || state.generatingAssetBatch,
                    text: isGenerating ? "..." : fullBodyMediaId ? "↻ Full Body" : "Gen Full Body",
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
                el(
                  "span",
                  { className: "title-with-info" },
                  el("span", { className: "style-prompt-label", text: "3. How this character acts (shapes Step 4 video)" }),
                  infoIcon(() => {
                    const m = activeModels();
                    const curActing = charActingInp ? charActingInp.value.trim() : actingStyleVal;
                    return {
                      title: `${asset.name} • Character Acting & Physicality`,
                      stageLabel: "Step 3 → Step 4 • Video Movement Shaping",
                      summary:
                        "Describes concrete observable physicality—posture/weight, gait/tempo, signature hand & eye mannerisms, and emotional reaction rhythm. Whenever this character appears in Step 4, the compiler injects this profile directly into EACH SHOT so Gemini Omni shapes their movements accordingly.",
                      models: [
                        { role: "Acting Director", model: m.planner, detail: "Drafts or refreshes physical acting direction following character-acting-physicality." },
                        { role: "4-Part Prompt Compiler & Video Model", model: m.video, detail: "Injects this acting profile into EACH SHOT of every linked Step 4 scene (and optional 3s Reel) with multi-character contrast." },
                      ],
                      skillIds: ["character-acting-physicality", "ai-actor-performance", "causal-physics-world-lock"],
                      steps: [
                        "Translates character psychology into camera-readable body mechanics (zero abstract adjectives alone).",
                        "Editing this field automatically recompiles all linked Step 4 scene video prompts on blur.",
                        "When 2+ characters share a Step 4 shot, adds explicit physical contrast so Gemini Omni never animates them as synchronized clones.",
                      ],
                      facts: [
                        ["Active Acting Profile", curActing || "Not set yet — click ↻ Suggest"],
                        ["Why It Fits", actingRationaleVal || "Authored from story premise & scene beats"],
                        ["Linked Scenes", sceneLabel || "Applies automatically once linked to a scene"],
                      ],
                      promptLabel: "Character Acting Profile",
                      promptText: curActing || "(Empty — click ↻ Suggest to generate)",
                    };
                  })
                ),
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
            )
          )
        : null,
      isCharacter
        ? el(
            "div",
            { className: "char-voice-strip" },
            el(
              "div",
              { className: "char-voice-row" },
              el(
                "div",
                { className: "char-voice-meta" },
                el("span", {
                  className: "char-voice-title",
                  text: `Voice: ${charVoiceName || charBaseVoice}`,
                }),
                charPerf
                  ? el("span", { className: "char-voice-sub", text: charPerf })
                  : el("span", { className: "char-voice-sub", text: "Pick from 30 Gemini TTS voices & customize performance" })
              ),
              el("button", {
                type: "button",
                className: "btn btn-ghost btn-xs",
                text: "Select Voice",
                onClick: openCharacterVoicePicker,
              })
            ),
            charPreviewId
              ? el("audio", {
                  src: `/api/media/${charPreviewId}`,
                  controls: "true",
                  preload: "metadata",
                  className: "char-voice-audio",
                })
              : null
          )
        : null,
      isCharacter && charVideoId
        ? el(
            "details",
            { className: "disclosure" },
            el("summary", { text: `3s Living Character Reel (v${cprof.character_video_version || 1})` }),
            el(
              "div",
              { className: "disclosure-body" },
              el("video", {
                className: "char-reel-video",
                src: `/api/media/${charVideoId}?v=${cprof.character_video_version || 1}`,
                controls: "true",
                muted: "true",
                loop: "true",
                playsinline: "true",
                preload: "metadata",
              })
            )
          )
        : null,
      qaAlert,
      el(
        "div",
        { className: "row-between asset-card-actions" },
        isCharacter
          ? el("button", {
              type: "button",
              className: "btn btn-primary btn-sm",
              disabled: isGenerating || state.generatingAssetBatch,
              text: isGenerating ? "Generating..." : bothCharImgs ? "Regen Both" : "Generate Both",
              title: "Generates Image 1 (Portrait) first, then Image 2 (Full Body) using Portrait as facial reference",
              onClick: () => triggerGenerateCharacterPersona({ mode: "both" }),
            })
          : el("button", {
              type: "button",
              className: "btn btn-secondary btn-sm",
              disabled: isGenerating || state.generatingAssetBatch,
              text: isGenerating ? "Generating..." : asset.media_id ? "Regenerate" : "Generate",
              onClick: () => triggerSingleAssetGenerate({}),
            }),
        el(
          "div",
          { className: "btn-row" },
          isCharacter
            ? el("button", {
                type: "button",
                className: "btn btn-ghost btn-xs",
                disabled: isGenerating || state.generatingAssetBatch,
                text: charVideoId ? "↻ 3s Reel" : "+ 3s Reel",
                title: "Optionally generate a 3s living motion reference clip from Portrait & Full Body",
                onClick: () => triggerGenerateCharacterPersona({ mode: "reel", include_video: true }),
              })
            : null,
          el("button", {
            type: "button",
            className: "btn btn-ghost btn-sm",
            text: isCharacter ? "Edit" : "Edit / Upload",
            onClick: () => openAssetDetailModal(projectId, asset),
          })
        )
      )
    )
  );
}

function openAssetDetailModal(projectId, asset) {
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

// ==================== STAGE 4: MASTER-DETAIL SCENE DIRECTOR ====================

function buildStage4ScenesDirectorView() {
  const { project, assets, scenes } = state.workspace;
  if (!scenes.length) {
    return el("div", { className: "panel", text: "Create your storyboard in Step 1 first." });
  }
  syncActiveSceneSelection();
  const activeIdx = Math.max(0, scenes.findIndex((s) => s.id === state.activeSceneId));
  const scene = scenes[activeIdx];
  const castAssets = assets.filter((a) => a.kind !== "style_key");
  const allRendered = scenes.every((s) => Boolean(s.video_media_id));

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

  // Horizontal clickable Scene Strip
  const strip = el("div", { className: "scene-strip" });
  for (const sc of scenes) {
    const isSelected = sc.id === scene.id;
    const statusLabel =
      sc.status === "approved"
        ? "✓ Approved"
        : sc.video_media_id
        ? "Ready"
        : sc.tts_media_id
        ? "Voiced"
        : "Draft";
    strip.appendChild(
      el(
        "button",
        {
          type: "button",
          className: isSelected ? "scene-pill-card active" : "scene-pill-card",
          onClick: () => {
            state.activeSceneId = sc.id;
            renderAll();
          },
        },
        el(
          "div",
          { className: "scene-pill-top" },
          el("span", { text: `Scene ${sc.scene_index}` }),
          el("span", { text: `${sc.duration_sec}s • ${statusLabel}` })
        ),
        el("div", { className: "scene-pill-name", text: sc.title })
      )
    );
  }

  // Focused Single-Scene Cinema Stage
  const cinema = el("div", { className: "cinema-frame" });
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
        skillIds: ["omni-cinematic-direction", "character-acting-physicality", "voice-dialogue-and-narration", "causal-physics-world-lock", "ai-actor-performance", "two-character-blocking", "video-qa-continuity"],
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
  if (scene.video_media_id) {
    cinema.appendChild(
      el("video", {
        src: `/api/media/${scene.video_media_id}`,
        controls: "true",
        preload: "metadata",
      })
    );
  } else {
    cinema.appendChild(el("div", { text: `Scene ${scene.scene_index}: "${scene.title}"` }));
    cinema.appendChild(
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Render This Scene",
        onClick: async () => {
          await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/generate`, {});
        },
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
      skillIds: ["narrator-voice-casting"],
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

  const narrationBar = el(
    "div",
    { className: "narration-bar" },
    el(
      "div",
      { className: "row-between" },
      el("p", { className: "narration-line", text: `"${scene.narration_text}"` }),
      el(
        "div",
        { className: "btn-row" },
        ttsInfoBtn,
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          text: scene.tts_media_id ? "Re-voice" : "Generate Voiceover",
          onClick: async () => {
            try {
              await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/tts`, {});
              await refreshWorkspace();
              showToast(`Scene ${scene.scene_index} voiceover ready.`);
            } catch (err) {
              showToast(err.message, true);
            }
          },
        })
      )
    ),
    scene.tts_media_id
      ? el("audio", { src: `/api/media/${scene.tts_media_id}`, controls: "true", preload: "metadata" })
      : null
  );

  // Director action row (clear, uncluttered)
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
            text: "Render Scene",
            onClick: async () => {
              await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/generate`, {});
            },
          }),
      scene.video_media_id
        ? el("button", {
            type: "button",
            className: "btn btn-secondary",
            text: "Re-render",
            onClick: async () => {
              await apiPost(`/api/projects/${project.id}/scenes/${scene.id}/generate`, {});
            },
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
  const narrInp = el("textarea", { value: scene.narration_text || "" });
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
  const voiceInsertRow = linkedCharsForVoice.length
    ? el(
        "div",
        { className: "chip-list" },
        ...linkedCharsForVoice.map((c) => {
          const cp = (c.character_profile && typeof c.character_profile === "object") ? c.character_profile : {};
          const vName = cp.voice_name || `${c.name} ${cp.base_voice || "Achird"}`;
          return el("button", {
            type: "button",
            className: "chip",
            title: `Insert spoken line using @${vName} into this shot`,
            text: `+ @${vName} speaks`,
            onClick: () => {
              const snippet = `${c.name} speaks steadily using @${vName}: "..."`;
              const cur = actionInp.value.trimEnd();
              actionInp.value = cur ? `${cur}\n${snippet}` : snippet;
              actionInp.focus();
            },
          });
        })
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
                "Compiled directly into the video prompt as an off-screen narrator voiceover overlay referencing @Narrator <Voice> (never showing a narrator visually on screen), while also supporting Audio-First TTS duration sizing.",
              models: [
                { role: "Script Writer", model: m.planner, detail: "Drafted or adapted spoken narration sized to the playbook's words-per-10s cadence." },
                { role: "Video Voiceover & TTS Sizer", model: m.video, detail: "Layers off-screen narration over visuals without putting a narrator in frame; TTS measures clip timing." },
              ],
              skillIds: ["voice-dialogue-and-narration", "narrator-voice-casting"],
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
          el("span", { text: "Sequence & Each Shot (Start frame • Action • @Voice Dialogue • Ends on)" }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Generated Shot Plan & Character Dialogue • Models & Skills",
              stageLabel: "Step 4 of 5 • Sequence, Acting & @Voice Dialogue",
              summary:
                "Authored using StoryCraft's filmmaking craft skills—enforcing physical verbs, Character Acting, rigid world-lock, Cause → Contact → Effect motion, and inline character dialogue using Step 3 @<Voice Name> references.",
              models: [
                { role: "Shot Plan Director", model: m.planner, detail: "Drafts SEQUENCE + numbered Start frame / Action / @Voice Dialogue / Ends on beats." },
                { role: "Prompt Compiler & Video Model", model: m.video, detail: "Expands @<Voice Name> tags with acoustic profiles and renders lip-synced multi-speaker shots." },
              ],
              skillIds: [
                "omni-cinematic-direction",
                "voice-dialogue-and-narration",
                "character-acting-physicality",
                "camera-direction",
                "causal-physics-world-lock",
                "ai-actor-performance",
                "two-character-blocking",
              ],
              playbookId: project.pacing_template,
              steps: [
                "Use the + @Voice chips below to direct characters speaking in their cast voice: `<Name> speaks steadily using @<Voice Name>: \"...\"`.",
                "Automatically binds each speaking character's @<Voice Name> acoustic profile into REFERENCES and enforces clean multi-speaker turn-taking & lip-sync.",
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
                "Describes chronological diegetic foley, ambience, intentional silence pauses, and subtle score for Gemini Omni—gently ducked beneath character @Voice dialogue and off-screen narration overlays.",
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
          showToast(`Updated Scene ${scene.scene_index}`);
        },
      })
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
            skillIds: ["omni-cinematic-direction", "voice-dialogue-and-narration", "character-acting-physicality", "causal-physics-world-lock", "ai-actor-performance"],
            playbookId: project.pacing_template,
            steps: [
              "REFERENCES: Binds Slot 1 to Master Style Key, Slots 2–6 to locations/characters (Portrait + Full Body)/props, plus @<Voice Name> character voice locks and @Narrator off-screen voiceover lock.",
              "SEQUENCE: Injects Temporal Style, Story Playbook motion cadence, previous-scene continuity handoff, and Rigid World-Lock physics.",
              "EACH SHOT: Injects each linked character's Step 3 Acting Style, preserves inline `@<Voice Name>` character dialogue lines, and appends off-screen narrator voiceover overlay (never shown visually in frame).",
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
        : null
    );
  }

  return el(
    "div",
    {},
    el(
      "div",
      { className: "stage-header" },
      el(
        "div",
        {},
        el("p", { className: "stage-eyebrow", text: `Step 4 of 5 • Scene ${scene.scene_index} of ${scenes.length}` }),
        el(
          "div",
          { className: "title-with-info" },
          el("h2", { className: "stage-title", text: scene.title }),
          infoIcon(() => {
            const m = activeModels();
            return {
              title: "Step 4 • Scene Director Pipeline",
              stageLabel: "Step 4 of 5 • Voice, Video & Clip QA",
              summary:
                "Step 4 directs each scene individually or in batch: Audio-First TTS narration locks clip timing, the deterministic 4-part compiler prepares the prompt, Gemini Omni renders the clip, and Vision QA audits continuity.",
              models: [
                { role: "Narrator Voiceover", model: m.tts, detail: "Synthesizes locked narrator WAVs (single scene or 'Voice All' batch)." },
                { role: "Scene Video Render", model: m.video, detail: "Generates 3–15s multi-reference video clips (single or 'Render All Scenes')." },
                { role: "Clip Vision QA & Self-Healing", model: m.vision_qa, detail: "Audits clips on 4 axes and rewrites prompts/rules via 'Something Looks Wrong?'." },
              ],
              skillIds: ["omni-cinematic-direction", "voice-dialogue-and-narration", "character-acting-physicality", "causal-physics-world-lock", "ai-actor-performance", "two-character-blocking", "video-qa-continuity", "narrator-voice-casting"],
              playbookId: project.pacing_template,
              steps: [
                "Generate voiceover first (or 'Voice All') so each scene's duration matches its exact spoken cadence.",
                "Render clips with Visual Style + Cast/Set references (up to 6 images) and optional Temporal video reference.",
                "Run 'Audit Clip' to score Identity/Style/Physics/Staging and pass Scene N's closing visual state into Scene N+1.",
                "Use 'Something Looks Wrong?' anytime to auto-patch the scene and save a reusable Rulebook guardrail.",
              ],
            };
          })
        ),
        buildStageModelsRow([
          ["Video", activeModels().video],
          ["Voiceover", activeModels().tts],
          ["Clip QA", activeModels().vision_qa],
        ])
      ),
      el(
        "div",
        { className: "btn-row" },
        voiceSel,
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          text: "Voice All",
          onClick: async () => {
            await apiPost(`/api/projects/${project.id}/scenes/tts-all`, {});
          },
        }),
        el("button", {
          type: "button",
          className: allRendered ? "btn btn-secondary btn-sm" : "btn btn-primary btn-sm",
          text: "Render All Scenes",
          onClick: async () => {
            await apiPost(`/api/projects/${project.id}/scenes/generate-all`, {});
          },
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
      cinema,
      narrationBar,
      sceneQaStrip,
      actionsBar,
      el("div", { className: "stack-col-12" }, editDrawer, castDrawer, advancedDrawer)
    )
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
            const res = await apiPost(`/api/projects/${projectId}/scenes/${scene.id}/report-issue`, {
              issue_description: issueInp.value.trim(),
              save_global_rule: saveRuleChk.checked,
              regenerate_immediately: regenChk.checked,
            });
            closeModal();
            await refreshWorkspace();
            showToast(res.saved_rule ? "Scene patched & guardrail added to Rulebook!" : "Scene prompt patched!");
          } catch (err) {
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
  const xfadeSel = el(
    "select",
    {},
    el("option", { value: "0", text: "Hard Cuts (0s)" }),
    el("option", { value: "0.25", text: "Smooth Crossfade (0.25s)", selected: "true" }),
    el("option", { value: "0.5", text: "Gentle Dissolve (0.5s)" })
  );
  const srtChk = el("input", { type: "checkbox", checked: true });

  const filmstrip = el("div", { className: "filmstrip" });
  for (const sc of scenes) {
    const thumb = el("div", { className: "filmstrip-thumb" });
    if (sc.video_media_id) {
      thumb.appendChild(el("video", { src: `/api/media/${sc.video_media_id}`, muted: "true", preload: "metadata" }));
    } else {
      thumb.appendChild(el("span", { text: "Not rendered" }));
    }
    filmstrip.appendChild(
      el(
        "div",
        { className: "filmstrip-tile" },
        thumb,
        el("div", { className: "tile-title", text: `${sc.scene_index}. ${sc.title}` }),
        el("div", { className: "project-item-meta", text: `${sc.duration_sec}s` })
      )
    );
  }

  const assembleBtn = el("button", {
    type: "button",
    className: "btn btn-primary",
    disabled: rendered.length === 0,
    text: project.final_video_media_id ? "Re-Assemble Film" : "Assemble Final Film",
    onClick: async () => {
      try {
        await apiPost(`/api/projects/${project.id}/assemble`, {
          ambient_duck_db: Number(duckInput.value) || -14,
          crossfade_sec: Number(xfadeSel.value) || 0,
          include_subtitles: srtChk.checked,
        });
      } catch (err) {
        showToast(err.message, true);
      }
    },
  });

  const screeningFrame = el("div", { className: "cinema-frame" });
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
    screeningFrame.appendChild(
      el("video", { src: `/api/media/${project.final_video_media_id}`, controls: "true" })
    );
  } else {
    screeningFrame.appendChild(
      el("div", {
        text:
          rendered.length > 0
            ? `${rendered.length} of ${scenes.length} scene clips ready to stitch with your '${project.narrator_voice}' narration.`
            : "Render at least one scene in Step 4 to assemble your film.",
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
        el("span", { text: "Mix & Transition Options" }),
        infoIcon(() => ({
          title: "Audio Ducking, Crossfade & Subtitle Mastering",
          stageLabel: "Step 5 of 5 • Mix Controls",
          summary:
            "Fine-tune how StoryCraft balances Gemini Omni's ambient sound effects against Gemini TTS voiceover, transitions between scenes, and generates .srt caption files.",
          models: [
            { role: "Mastering Engine", model: "PyAV H.264 + AAC", detail: "In-process lossless-timestamp video stitching and dual-track audio mixing." },
          ],
          skillIds: ["music-lipsync-timing"],
          steps: [
            "Attenuates each clip's ambient SFX/music bed by your Background Ducking dB while narrator speech plays.",
            "Blends adjacent scenes using hard cuts (0s) or smooth opacity/audio crossfades (0.25s / 0.5s).",
            "Writes frame-accurate .srt subtitles synced to each scene's true timeline offset.",
          ],
          facts: [
            ["Ambient Ducking", `${duckInput.value} dB`],
            ["Transition", `${xfadeSel.value}s`],
            ["Export Subtitles", srtChk.checked ? "Enabled (.srt)" : "Disabled"],
          ],
        }))
      )
    ),
    el(
      "div",
      { className: "disclosure-body" },
      el(
        "div",
        { className: "form-row" },
        el("div", { className: "field" }, el("label", { text: "Background Ducking (dB)" }), duckInput),
        el("div", { className: "field" }, el("label", { text: "Scene Transition" }), xfadeSel)
      ),
      el("label", { className: "checkbox-row" }, srtChk, "Export synced .srt subtitles")
    )
  );

  const backups = state.workspace.backups || [];
  const saveStage5Btn = el("button", {
    type: "button",
    className: "btn btn-secondary",
    text: "Save Film",
    onClick: () => triggerSaveFilmBackup(project.id, saveStage5Btn),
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
              el("a", {
                className: "btn btn-ghost btn-sm",
                href: `/api/projects/backups/${b.id}/download`,
                text: "Download .zip",
              }),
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
        el("a", {
          className: "btn btn-ghost btn-sm",
          href: `/api/projects/${project.id}/export-backup`,
          text: "Download Full Backup (.zip)",
        })
      ),
      ...backupListRows
    )
  );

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
                "Verifies cross-scene visual continuity across every junction before mastering your final H.264/AAC film, synchronized .srt subtitles, and recoverable Vault archive.",
              models: [
                { role: "Cross-Scene Continuity Audit", model: m.vision_qa, detail: "Compares Scene N end-frame against Scene N+1 opening frame across every junction." },
                { role: "Final Cut Mastering", model: "PyAV (H.264 + AAC)", detail: "Stitches scene clips, mixes voiceover with ambient ducking, and writes .srt captions." },
              ],
              skillIds: ["video-qa-continuity", "music-lipsync-timing"],
              playbookId: project.pacing_template,
              steps: [
                "Run 'Check Continuity' (when 2+ scenes are rendered) to inspect every transition seam for costume, lighting, or spatial jumps.",
                "Click 'Assemble Final Film' to stitch clips, mix locked narrator audio, duck ambient SFX, and export .srt subtitles.",
                "Use 'Save Film' to archive a recoverable full-project .zip snapshot to your private media vault.",
              ],
              facts: [
                ["Rendered Scenes", `${rendered.length} / ${scenes.length}`],
                ["Saved Backups", String(backups.length)],
              ],
            };
          })
        ),
        buildStageModelsRow([
          ["Continuity Audit", activeModels().vision_qa],
          ["Final Mix", "PyAV H.264 + AAC"],
        ])
      ),
      el(
        "div",
        { className: "btn-row" },
        saveStage5Btn,
        project.final_video_media_id
          ? el("a", {
              className: "btn btn-teal",
              href: `/api/media/${project.final_video_media_id}?download=1`,
              text: "Download MP4",
            })
          : null,
        project.final_srt_media_id
          ? el("a", {
              className: "btn btn-secondary",
              href: `/api/media/${project.final_srt_media_id}?download=1`,
              text: "Download .SRT",
            })
          : null,
        rendered.length >= 2
          ? el("button", {
              type: "button",
              className: "btn btn-secondary btn-sm",
              text: "Check Continuity",
              onClick: async (e) => {
                const btn = e.currentTarget;
                btn.disabled = true;
                btn.textContent = "Checking...";
                try {
                  const res = await apiPost(`/api/projects/${project.id}/continuity-audit`, {});
                  const rep = res.continuity_report || {};
                  const rows = (rep.junctions || []).map((j) =>
                    el(
                      "div",
                      { className: "rule-row" },
                      el(
                        "div",
                        { className: "row-between" },
                        el("strong", { text: `Scene ${j.from_scene} → Scene ${j.to_scene}` }),
                        el("span", {
                          className:
                            j.status === "fail"
                              ? "badge badge-fail"
                              : j.status === "warn"
                              ? "badge badge-warn"
                              : "badge badge-pass",
                          text: (j.status || "pass").toUpperCase(),
                        })
                      ),
                      el("div", { className: "card-subtitle mt-12", text: j.summary || "" }),
                      j.bridge_suggestion
                        ? el("div", { className: "scene-qa-fix", text: `Bridge tip: ${j.bridge_suggestion}` })
                        : null
                    )
                  );
                  openModal("Cross-Scene Continuity Audit", [
                    el("p", { className: "card-subtitle", text: rep.summary || "Continuity audit complete." }),
                    el("div", { className: "stack-col-12 mt-12" }, ...rows),
                  ]);
                } catch (err) {
                  showToast(err.message, true);
                } finally {
                  btn.disabled = false;
                  btn.textContent = "Check Continuity";
                }
              },
            })
          : null,
        assembleBtn
      )
    ),
    el("div", { className: "panel stack-col-18" }, screeningFrame, filmstrip, mixDrawer, backupsDrawer)
  );
}

// ==================== SAVE & RECOVER FILM BACKUPS ====================

function formatByteSize(bytes) {
  const n = Number(bytes || 0);
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  if (n >= 1024) return `${Math.round(n / 1024)} KB`;
  return `${n} B`;
}

function formatBackupTimestamp(epochSec) {
  if (!epochSec) return "Saved snapshot";
  try {
    return new Date(Number(epochSec) * 1000).toLocaleString();
  } catch {
    return "Saved snapshot";
  }
}

async function triggerSaveFilmBackup(projectId, btnEl) {
  const origText = btnEl ? btnEl.textContent : "Save Film";
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.textContent = "Saving...";
  }
  try {
    const res = await apiPost(`/api/projects/${projectId}/save`, {});
    if (state.workspace && res && res.backups) {
      state.workspace.backups = res.backups;
    }
    const b = res && res.backup;
    const where = b && b.storage_backend === "gcs" ? "Cloud Vault (GCS)" : "Local Vault";
    showToast(`Film saved to ${where} (${formatByteSize(b && b.byte_size)})`);
    renderWorkspace();
  } catch (err) {
    showToast(err.message || "Failed to save film backup.", true);
  } finally {
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.textContent = origText;
    }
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
                el("strong", { text: b.project_title || "Saved Film" }),
                el("div", {
                  className: "card-subtitle",
                  text: `${formatBackupTimestamp(b.created_at)} • ${b.rendered_scene_count}/${b.scene_count} clips • ${formatByteSize(b.byte_size)} • ${b.storage_backend === "gcs" ? "GCS Vault" : "Local Vault"}`,
                })
              ),
              el(
                "div",
                { className: "btn-row" },
                el("a", {
                  className: "btn btn-ghost btn-sm",
                  href: `/api/projects/backups/${b.id}/download`,
                  text: "Download .zip",
                }),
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
              el("button", {
                type: "button",
                className: r.enabled ? "btn btn-teal btn-sm" : "btn btn-ghost btn-sm",
                text: r.enabled ? "Active" : "Paused",
                onClick: async () => {
                  await apiPost(`/api/rules/${r.id}/toggle`, { enabled: !r.enabled });
                  await openRulebookModal();
                },
              }),
              el("button", {
                type: "button",
                className: "btn btn-ghost btn-sm",
                text: "Remove",
                onClick: async () => {
                  await apiPost(`/api/rules/${r.id}/delete`, {});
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
    el("div", { className: "kv-label", text: "Planner & Vision QA" }),
    el("div", { text: m.planner || "-" }),
    el("div", { className: "kv-label", text: "Style & Cast Images" }),
    el("div", { text: m.image || "-" }),
    el("div", { className: "kv-label", text: "Scene Video" }),
    el("div", { text: m.video || "-" }),
    el("div", { className: "kv-label", text: "Narrator Voice" }),
    el("div", { text: m.tts || "-" })
  );

  const skillsData = s.skills || { core: [], playbooks: [] };
  const skillsDrawer = el(
    "details",
    { className: "disclosure mt-12" },
    el("summary", {
      text: `Active Gemini-Adapted Skills (${(skillsData.core || []).length} core • ${(skillsData.playbooks || []).length} playbooks)`,
    }),
    el(
      "div",
      { className: "disclosure-body stack-col-12" },
      ...(skillsData.core || []).map((sk) =>
        el(
          "div",
          { className: "row-between" },
          el("span", { text: sk.title }),
          el("span", { className: "badge badge-muted", text: sk.stage })
        )
      )
    )
  );

  openModal(
    "Studio & Cloud Status",
    [kv, skillsDrawer],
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
