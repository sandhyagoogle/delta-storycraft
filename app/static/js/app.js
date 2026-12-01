/**
 * StoryCraft — Calm, Guided 5-Stage AI Film Studio Frontend
 * Strict DOM construction (zero innerHTML, zero inline styles), progressive disclosure,
 * Master-Detail Stage 4 Scene Director, SSE live progress, and Guardrail Rulebook.
 */

import { apiGet, apiPost, apiUpload, clearClientAuth, setCsrfToken } from "./api.js";
import { clear, el } from "./dom.js";
import { closeModal, confirmDialog, openModal, showToast } from "./modals.js";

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

const state = {
  session: null,
  projects: [],
  activeProjectId: null,
  workspace: null,
  activeStage: "stage1",
  activeSceneId: null,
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

  document.getElementById("btn-open-rules").addEventListener("click", openRulebookModal);
  document.getElementById("btn-open-settings").addEventListener("click", openStudioStatusModal);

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
    placeholder: "What story do you want to tell? Describe it in one or two sentences...",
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
  const voices = (state.session && state.session.narrator_voices) || ["Charon", "Kore", "Puck"];
  const voiceSel = el(
    "select",
    {},
    ...voices.map((v) => el("option", { value: v, text: v }))
  );

  const submitBtn = el("button", {
    type: "button",
    className: "btn btn-primary",
    text: "Continue →",
    onClick: async () => {
      if (premiseInp.value.trim().length < 5) {
        showToast("Describe your story premise in a sentence first.", true);
        return;
      }
      submitBtn.disabled = true;
      submitBtn.textContent = "Writing storyboard...";
      try {
        const res = await apiPost("/api/projects", {
          premise: premiseInp.value.trim(),
          title: titleInp.value.trim() || null,
          audience: audInp.value.trim() || "All ages",
          target_duration_sec: Number(durSel.value) || 60,
          aspect_ratio: aspectSel.value,
          resolution: resSel.value,
          pacing_template: tplSel.value,
          narrator_voice: voiceSel.value,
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

  return el(
    "div",
    { className: "centered-stage" },
    el(
      "div",
      {},
      el("h2", { className: "hero-title", text: "What story do you want to tell?" }),
      el("p", {
        className: "hero-sub",
        text: "StoryCraft guides you step-by-step: Story → Visual & Temporal Style → Cast & Sets → Scenes → Final Film.",
      })
    ),
    el(
      "div",
      { className: "pitch-box" },
      premiseInp,
      el(
        "div",
        { className: "pitch-bar" },
        el("div", { className: "inline-controls" }, durSel, aspectSel, tplSel),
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
          el("h2", { className: "stage-title", text: project.title }),
          el("p", { className: "stage-desc", text: project.premise })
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
            : null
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
        el("h2", { className: "stage-title", text: "Storyboard" }),
        el("p", {
          className: "stage-desc",
          text: `${scenes.length} scenes • ${castOnly.length} cast & sets`,
        })
      ),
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
    ),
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

  // Prompts (auto-saved on blur)
  const visualPromptInp = el("textarea", {
    className: "style-prompt-input",
    value: visual.prompt || "",
    placeholder: "Describe look, colors, and texture...",
  });
  const temporalPromptInp = el("textarea", {
    className: "style-prompt-input",
    value: temporal.prompt || "",
    placeholder: "Describe motion, camera, and pacing...",
  });
  const audioPromptInp = el("textarea", {
    className: "style-prompt-input",
    value: audio.prompt || "",
    placeholder: "Describe voice tone, music, and soundscape...",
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
        el("h3", { className: "style-card-title", text: "Visual" }),
        el("p", { className: "style-card-sub", text: "Look, colors, texture" })
      ),
      el("span", { className: visual.media_id ? "badge badge-pass" : "badge badge-muted", text: visualTag })
    ),
    visualFrame,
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
        el("h3", { className: "style-card-title", text: "Temporal" }),
        el("p", { className: "style-card-sub", text: "Motion, camera, pacing" })
      ),
      el("span", { className: temporal.media_id ? "badge badge-pass" : "badge badge-muted", text: temporalTag })
    ),
    temporalFrame,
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
  const voices = (state.session && state.session.narrator_voices) || [
    "Charon",
    "Kore",
    "Puck",
    "Fenrir",
    "Aoede",
    "Leda",
    "Orus",
    "Zephyr",
  ];
  const currentVoice = audio.voice || project.narrator_voice || "Charon";
  const voiceSel = el(
    "select",
    {
      className: "pill-select style-voice-select",
      title: "Narrator voice",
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
      const opt = el("option", { value: v, text: `Voice: ${v}` });
      if (v === currentVoice) opt.selected = true;
      return opt;
    })
  );

  const audioTag =
    audio.source_type === "audio" && audio.media_id
      ? "Audio"
      : audio.media_id
      ? `v${audio.version || 1}`
      : currentVoice;

  const audioFrame = el(
    "div",
    { className: "style-preview-frame style-audio-stage" },
    voiceSel,
    audio.media_id
      ? el("audio", {
          src: `/api/media/${audio.media_id}?v=${audio.version || 1}`,
          controls: "true",
          preload: "metadata",
        })
      : el("div", {
          className: "style-empty-note",
          text: "Generate to audition voice, or upload an audio clip",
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
        el("h3", { className: "style-card-title", text: "Audio" }),
        el("p", { className: "style-card-sub", text: "Voice, music, soundscape" })
      ),
      el("span", { className: audio.media_id ? "badge badge-pass" : "badge badge-muted", text: audioTag })
    ),
    audioFrame,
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
        el("h2", { className: "stage-title", text: "Style" })
      ),
      el(
        "div",
        { className: "btn-row" },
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

// ==================== STAGE 3: CAST & SETS (IMAGE-FIRST GALLERY) ====================

function buildStage3CastView() {
  const { project, assets } = state.workspace;
  const cast = assets.filter((a) => a.kind !== "style_key");
  const allGenerated = cast.length > 0 && cast.every((a) => Boolean(a.media_id));
  const flaggedCount = cast.filter((a) => a.qa_status === "fail" || a.qa_status === "warn").length;

  const primaryBtn =
    allGenerated && flaggedCount === 0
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
          text: allGenerated ? "Regenerate Unapproved" : "Generate All Cast & Sets",
          onClick: async () => {
            await apiPost(`/api/projects/${project.id}/assets/generate-all`, {});
          },
        });

  const gallery = el("div", { className: "asset-gallery" });
  for (const asset of cast) {
    gallery.appendChild(buildCleanAssetCard(project.id, asset));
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
        el("p", { className: "stage-eyebrow", text: "Step 3 of 5 • Cast, Props & Sets" }),
        el("h2", { className: "stage-title", text: "Check your characters and locations" }),
        el("p", {
          className: "stage-desc",
          text:
            flaggedCount > 0
              ? `Vision QA flagged ${flaggedCount} asset(s) below so unwanted details don't leak into your scenes.`
              : "Every asset is matched to your locked look and automatically checked for stray details.",
        })
      ),
      el(
        "div",
        { className: "btn-row" },
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          text: "+ Add Asset",
          onClick: () => openAddAssetModal(project.id),
        }),
        allGenerated && flaggedCount > 0
          ? el("button", {
              type: "button",
              className: "btn btn-secondary",
              text: "Skip to Scenes →",
              onClick: async () => {
                await apiPost(`/api/projects/${project.id}/settings`, { status: "scenes" });
                state.activeStage = "stage4";
                await refreshWorkspace();
              },
            })
          : null,
        primaryBtn
      )
    ),
    gallery
  );
}

function buildCleanAssetCard(projectId, asset) {
  const qa = asset.qa_report || {};
  const qaStatus = asset.qa_status || "pending";
  const cardCls =
    qaStatus === "fail" ? "asset-card qa-fail" : qaStatus === "pass" ? "asset-card qa-pass" : "asset-card";

  const thumb = el("div", { className: "asset-thumb" });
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

  const badgeText =
    qaStatus === "pass"
      ? "✓ Ready"
      : qaStatus === "fail"
      ? "! Issue Caught"
      : qaStatus === "warn"
      ? "! Review"
      : "Pending";
  const badgeCls =
    qaStatus === "pass"
      ? "badge badge-pass"
      : qaStatus === "fail"
      ? "badge badge-fail"
      : qaStatus === "warn"
      ? "badge badge-warn"
      : "badge badge-muted";

  let qaAlert = null;
  if ((qaStatus === "fail" || qaStatus === "warn") && qa.summary) {
    qaAlert = el(
      "div",
      { className: "qa-alert" },
      el("div", { text: qa.summary }),
      qa.suggested_prompt_patch
        ? el("button", {
            type: "button",
            className: "btn btn-primary btn-sm",
            text: "Fix & Regenerate",
            onClick: async () => {
              await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate`, {
                use_qa_patch: true,
              });
            },
          })
        : null
    );
  }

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
          {},
          el("h3", { className: "asset-name", text: asset.name }),
          el("div", { className: "asset-kind", text: asset.kind })
        ),
        el("span", { className: badgeCls, text: badgeText })
      ),
      qaAlert,
      el(
        "div",
        { className: "row-between" },
        el("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: asset.media_id ? "Regenerate" : "Generate",
          onClick: async () => {
            await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate`, {});
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          text: "Edit / Upload",
          onClick: () => openAssetDetailModal(projectId, asset),
        })
      )
    )
  );
}

function openAssetDetailModal(projectId, asset) {
  const nameInp = el("input", { type: "text", value: asset.name });
  const promptInp = el("textarea", { value: asset.visual_prompt });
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
      el("div", { className: "field" }, el("label", { text: "Name" }), nameInp),
      el("div", { className: "field" }, el("label", { text: "Visual Prompt" }), promptInp),
      uploadInp,
    ],
    [
      el("button", {
        type: "button",
        className: "btn btn-primary",
        text: "Save & Regenerate",
        onClick: async () => {
          await apiPost(`/api/projects/${projectId}/assets/${asset.id}/update`, {
            name: nameInp.value.trim(),
            visual_prompt: promptInp.value.trim(),
          });
          await apiPost(`/api/projects/${projectId}/assets/${asset.id}/generate`, {
            prompt_override: promptInp.value.trim(),
          });
          closeModal();
        },
      }),
      el("button", {
        type: "button",
        className: "btn btn-secondary",
        text: "Upload Image",
        onClick: () => uploadInp.click(),
      }),
    ]
  );
}

function openAddAssetModal(projectId) {
  const kindSel = el(
    "select",
    {},
    el("option", { value: "character", text: "Character" }),
    el("option", { value: "prop", text: "Prop" }),
    el("option", { value: "location", text: "Location" })
  );
  const nameInp = el("input", { type: "text", placeholder: "e.g., Royal Coach" });
  const descInp = el("textarea", { placeholder: "Brief concrete visual description..." });

  openModal(
    "Add Cast Member, Prop, or Location",
    [
      el("div", { className: "field" }, el("label", { text: "Type" }), kindSel),
      el("div", { className: "field" }, el("label", { text: "Name" }), nameInp),
      el("div", { className: "field" }, el("label", { text: "Visual Description" }), descInp),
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
            });
            closeModal();
            await refreshWorkspace();
            showToast("Added to Cast & Sets.");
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

  // Compact voice switcher pill
  const voices = (state.session && state.session.narrator_voices) || ["Charon", "Kore", "Puck"];
  const voiceSel = el(
    "select",
    {
      className: "pill-select",
      title: "Locked narrator voice across all scenes",
      onChange: async () => {
        await apiPost(`/api/projects/${project.id}/settings`, {
          narrator_voice: voiceSel.value,
        });
        await refreshWorkspace();
        showToast(`Narrator voice locked to ${voiceSel.value}`);
      },
    },
    ...voices.map((v) => {
      const opt = el("option", { value: v, text: `Voice: ${v}` });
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
  const narrationBar = el(
    "div",
    { className: "narration-bar" },
    el(
      "div",
      { className: "row-between" },
      el("p", { className: "narration-line", text: `"${scene.narration_text}"` }),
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
  const actionInp = el("textarea", { value: scene.action_prompt || "" });
  const textInp = el("input", { type: "text", value: scene.on_screen_text || "" });

  const editDrawer = el(
    "details",
    { className: "disclosure" },
    el("summary", { text: `Edit Script, Action & Duration (${scene.duration_sec}s)` }),
    el(
      "div",
      { className: "disclosure-body" },
      el(
        "div",
        { className: "form-row" },
        el("div", { className: "field" }, el("label", { text: "Clip Duration (3-15s)" }), durInp),
        el("div", { className: "field" }, el("label", { text: "On-Screen Title Text" }), textInp)
      ),
      el("div", { className: "field" }, el("label", { text: "Narrator Script" }), narrInp),
      el("div", { className: "field" }, el("label", { text: "Physical Action Direction" }), actionInp),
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
          });
          await refreshWorkspace();
          showToast(`Updated Scene ${scene.scene_index}`);
        },
      })
    )
  );

  const selectedIds = new Set(scene.asset_ids || []);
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
    el("summary", { text: `Scene Styles, Cast & Props (${selectedIds.size + 1}/6 reference images attached)` }),
    el(
      "div",
      { className: "disclosure-body" },
      el(
        "div",
        { className: "chip-list" },
        el("span", { className: "badge badge-pass", text: visBadgeLabel }),
        el("span", { className: "badge badge-teal", text: tmpBadgeLabel }),
        el("span", { className: "badge badge-muted", text: audBadgeLabel }),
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
    el("summary", { text: "Advanced: View compiled video prompt & active guardrails" }),
    el(
      "div",
      { className: "disclosure-body" },
      el("div", { className: "code-preview", text: scene.compiled_prompt || "(Not compiled yet)" })
    )
  );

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
        el("h2", { className: "stage-title", text: scene.title })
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
    el("summary", { text: "Mix & Transition Options" }),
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
        el("h2", { className: "stage-title", text: project.final_video_media_id ? "Your film is ready" : "Assemble your final cut" })
      ),
      el(
        "div",
        { className: "btn-row" },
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
        assembleBtn
      )
    ),
    el("div", { className: "panel stack-col-18" }, screeningFrame, filmstrip, mixDrawer)
  );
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

  openModal(
    "Studio & Cloud Status",
    [kv],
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
