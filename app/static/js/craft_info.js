/**
 * Craft Provenance Info ("i") Triggers, X-Ray Modal & Grouped Craft Skills Library
 * Strictly DOM-constructed (zero innerHTML, zero inline styles) to explain
 * which models, grouped craft skills, story playbook, and pipeline steps generated any output.
 */

import { clear, el } from "./dom.js?v=20261201b";
import { openModal } from "./modals.js?v=20261202d";

function getSkillIndex(session) {
  const skills = (session && session.skills) || {};
  const coreMap = new Map();
  const playbookMap = new Map();
  for (const s of skills.core || []) {
    coreMap.set(s.id, s);
  }
  for (const p of skills.playbooks || []) {
    playbookMap.set(p.id, p);
  }
  return { coreMap, playbookMap };
}

function getPlaybookTemplateMeta(session, templateId) {
  const templates = (session && session.pacing_templates) || [];
  return templates.find((t) => t.id === templateId) || null;
}

function renderStagePills(stages) {
  const list = Array.isArray(stages) ? stages.filter(Boolean) : [];
  if (!list.length) return null;
  return el(
    "div",
    { className: "skill-stage-pills" },
    ...list.map((st) => el("span", { className: "skill-stage-pill", text: st }))
  );
}

/**
 * Open the grouped, searchable Craft Skills Library modal displaying all
 * Core Craft Skills (organized by filmmaking department) and Genre Playbooks
 * (organized by format group) with plain-English titles and summaries.
 */
export function openSkillsLibraryModal(session, options = {}) {
  const skills = (session && session.skills) || {};
  const coreGroups = Array.isArray(skills.core_groups) ? skills.core_groups : [];
  const playbookGroups = Array.isArray(skills.playbook_groups) ? skills.playbook_groups : [];
  const coreTotal = (skills.core || []).length;
  const playbookTotal = (skills.playbooks || []).length;

  let activeTab = options.tab === "playbooks" ? "playbooks" : "core";
  let query = String(options.query || "").trim();
  const focusGroupId = options.groupId || "";

  const tabCoreBtn = el("button", {
    type: "button",
    className: "seg-pill",
    text: `Core Craft Skills (${coreTotal})`,
  });
  const tabPlaybooksBtn = el("button", {
    type: "button",
    className: "seg-pill",
    text: `Genre Playbooks (${playbookTotal})`,
  });

  const searchInp = el("input", {
    type: "text",
    className: "skills-search-input",
    placeholder: "Filter skills by name, topic, or stage (e.g. camera, voice, start frame)...",
    value: query,
    "aria-label": "Filter Craft Skills",
  });

  const contentHost = el("div", { className: "skills-library-groups" });

  function matchesFilter(skill, group, qLower) {
    if (!qLower) return true;
    const rawHay = [
      skill.title || "",
      skill.summary || "",
      skill.description || "",
      skill.group || "",
      (skill.stages || []).join(" "),
      group.title || "",
    ]
      .join(" ")
      .toLowerCase();
    const normHay = rawHay.replace(/[-_/]+/g, " ");
    const tokens = qLower.replace(/[-_/]+/g, " ").split(/\s+/).filter(Boolean);
    return tokens.every((tok) => normHay.includes(tok));
  }

  let highlightedEl = null;

  function renderGroups() {
    tabCoreBtn.classList.toggle("active", activeTab === "core");
    tabPlaybooksBtn.classList.toggle("active", activeTab === "playbooks");

    clear(contentHost);
    highlightedEl = null;
    const groups = activeTab === "playbooks" ? playbookGroups : coreGroups;
    const qLower = query.trim().toLowerCase();
    let shownSkills = 0;

    for (let i = 0; i < groups.length; i += 1) {
      const grp = groups[i];
      const matched = (grp.skills || []).filter((sk) => matchesFilter(sk, grp, qLower));
      if (!matched.length) continue;
      shownSkills += matched.length;

      const orderNum = String(grp.order || i + 1).padStart(2, "0");
      const countText = matched.length === 1 ? "1 skill" : `${matched.length} skills`;
      const isFocused = Boolean(focusGroupId && grp.id === focusGroupId);

      const groupEl = el(
        "details",
        {
          className: isFocused ? "skill-group-card is-highlighted" : "skill-group-card",
          open: true,
        },
        el(
          "summary",
          { className: "skill-group-summary" },
          el(
            "div",
            { className: "skill-group-title-wrap" },
            el("span", { className: "skill-group-num", text: orderNum }),
            el(
              "div",
              { className: "skill-group-heading-copy" },
              el("strong", { className: "skill-group-title", text: grp.title }),
              grp.description
                ? el("span", { className: "skill-group-desc", text: grp.description })
                : null
            )
          ),
          el("span", {
            className: activeTab === "playbooks" ? "badge badge-teal" : "badge badge-muted",
            text: countText,
          })
        ),
        el(
          "div",
          { className: "skill-card-grid" },
          ...matched.map((sk) =>
            el(
              "div",
              { className: "skill-library-card" },
              el(
                "div",
                { className: "skill-library-card-top" },
                el("strong", { className: "skill-library-card-title", text: sk.title }),
                renderStagePills(sk.stages)
              ),
              el("p", {
                className: "skill-library-card-summary",
                text: sk.summary || sk.description || "",
              })
            )
          )
        )
      );

      if (isFocused) highlightedEl = groupEl;
      contentHost.appendChild(groupEl);
    }

    if (!shownSkills) {
      contentHost.appendChild(
        el(
          "div",
          { className: "skills-empty-state" },
          el("p", {
            text: query
              ? `No ${activeTab === "playbooks" ? "Genre Playbooks" : "Core Craft Skills"} match "${query}". Try another term or switch tabs.`
              : "No skills loaded yet.",
          })
        )
      );
    }
  }

  tabCoreBtn.addEventListener("click", () => {
    activeTab = "core";
    renderGroups();
  });
  tabPlaybooksBtn.addEventListener("click", () => {
    activeTab = "playbooks";
    renderGroups();
  });
  searchInp.addEventListener("input", () => {
    query = searchInp.value;
    renderGroups();
  });

  renderGroups();

  const intro = el("p", {
    className: "craft-info-summary",
    text: "StoryCraft organizes filmmaking guidance into 6 Core Craft Departments (applied automatically across Steps 1–5) and 4 Genre Playbook groups (selectable in Step 1).",
  });

  const toolbar = el(
    "div",
    { className: "skills-library-toolbar" },
    el("div", { className: "segmented-mode-row" }, tabCoreBtn, tabPlaybooksBtn),
    searchInp
  );

  openModal("Craft Skills Library", [intro, toolbar, contentHost], [], {
    panelClass: "modal-panel-wide",
  });

  if (highlightedEl) {
    window.requestAnimationFrame(() => {
      highlightedEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  }
}

/**
 * Open a structured, scannable Craft Provenance modal explaining:
 * - Models used (prompt/creative/QA/mix)
 * - Active story playbook & core craft skills grouped by filmmaking department
 * - Step-by-step how the output was generated
 * - Live snapshot facts for this specific project/card/asset/scene
 * - Optional collapsible prompt inspector
 */
export function openCraftInfoModal(spec, session) {
  const {
    title = "How This Was Generated",
    stageLabel = "",
    summary = "",
    models = [],
    skillIds = [],
    playbookId = null,
    steps = [],
    facts = [],
    promptLabel = "",
    promptText = "",
    secondaryPromptLabel = "",
    secondaryPromptText = "",
  } = spec || {};

  const { coreMap, playbookMap } = getSkillIndex(session);
  const body = [];

  if (stageLabel) {
    body.push(el("div", { className: "craft-info-eyebrow", text: stageLabel }));
  }
  if (summary) {
    body.push(el("p", { className: "craft-info-summary", text: summary }));
  }

  // 1. Models Used
  if (models.length) {
    body.push(
      el(
        "div",
        { className: "craft-info-section" },
        el("div", { className: "craft-info-heading", text: "Models Used" }),
        el(
          "div",
          { className: "craft-info-model-list" },
          ...models.map((item) =>
            el(
              "div",
              { className: "craft-info-model-row" },
              el(
                "div",
                { className: "craft-info-model-meta" },
                el("span", { className: "craft-info-model-role", text: item.role }),
                item.detail ? el("span", { className: "craft-info-model-detail", text: item.detail }) : null
              ),
              el("span", { className: "craft-info-model-chip", text: item.model })
            )
          )
        )
      )
    );
  }

  // 2. Story Playbook & Core Skills Applied (grouped logically by department)
  let playbookCard = null;
  if (playbookId) {
    const pb = playbookMap.get(playbookId);
    const tpl = getPlaybookTemplateMeta(session, playbookId);
    if (pb) {
      playbookCard = {
        group: pb.group || "Story Playbook",
        title: pb.title || (tpl && tpl.name) || playbookId,
        summary: pb.summary || pb.description || (tpl && tpl.rhythm) || "",
        stages: pb.stages || ["Step 1", "Step 4"],
      };
    } else if (tpl) {
      playbookCard = {
        group: tpl.group || "Classic Format",
        title: tpl.name,
        summary: tpl.description || tpl.rhythm || "",
        stages: ["Step 1", "Step 4"],
      };
    }
  }

  const seenSkillIds = new Set();
  const groupedCore = new Map();
  let totalSkillsCount = playbookCard ? 1 : 0;

  for (const sid of skillIds || []) {
    if (seenSkillIds.has(sid)) continue;
    const sk = coreMap.get(sid);
    if (!sk) continue;
    seenSkillIds.add(sid);
    totalSkillsCount += 1;
    const grpKey = sk.group_id || sk.group || "core";
    if (!groupedCore.has(grpKey)) {
      groupedCore.set(grpKey, {
        title: sk.group || "Core Craft",
        order: Number(sk.group_order) || 99,
        items: [],
      });
    }
    groupedCore.get(grpKey).items.push({
      title: sk.title || sid,
      summary: sk.summary || sk.description || "",
      stages: sk.stages || [],
    });
  }

  const sortedCoreGroups = Array.from(groupedCore.values()).sort((a, b) => a.order - b.order);

  if (totalSkillsCount > 0) {
    const groupNodes = [];

    if (playbookCard) {
      groupNodes.push(
        el(
          "div",
          { className: "craft-info-skill-group" },
          el(
            "div",
            { className: "craft-info-skill-group-label" },
            el("span", { text: `Story Playbook • ${playbookCard.group}` })
          ),
          el(
            "div",
            { className: "craft-info-skill-card is-playbook" },
            el(
              "div",
              { className: "craft-info-skill-top" },
              el("strong", { className: "craft-info-skill-name", text: playbookCard.title }),
              el("span", { className: "badge badge-teal", text: "Playbook" })
            ),
            playbookCard.summary
              ? el("p", { className: "craft-info-skill-desc", text: playbookCard.summary })
              : null
          )
        )
      );
    }

    for (const grp of sortedCoreGroups) {
      groupNodes.push(
        el(
          "div",
          { className: "craft-info-skill-group" },
          el(
            "div",
            { className: "craft-info-skill-group-label" },
            el("span", { text: grp.title }),
            el("span", { className: "craft-info-skill-group-count", text: String(grp.items.length) })
          ),
          el(
            "div",
            { className: "craft-info-skill-list" },
            ...grp.items.map((sk) =>
              el(
                "div",
                { className: "craft-info-skill-card" },
                el(
                  "div",
                  { className: "craft-info-skill-top" },
                  el("strong", { className: "craft-info-skill-name", text: sk.title }),
                  renderStagePills(sk.stages)
                ),
                sk.summary
                  ? el("p", { className: "craft-info-skill-desc", text: sk.summary })
                  : null
              )
            )
          )
        )
      );
    }

    body.push(
      el(
        "div",
        { className: "craft-info-section" },
        el(
          "div",
          { className: "craft-info-heading-row" },
          el("div", {
            className: "craft-info-heading",
            text: `Craft Skills Applied (${totalSkillsCount})`,
          }),
          el("button", {
            type: "button",
            className: "btn-link-subtle",
            text: "Browse all skills →",
            onClick: () => openSkillsLibraryModal(session),
          })
        ),
        el("div", { className: "craft-info-skill-groups" }, ...groupNodes)
      )
    );
  }

  // 3. How Output Was Generated
  if (steps.length) {
    body.push(
      el(
        "div",
        { className: "craft-info-section" },
        el("div", { className: "craft-info-heading", text: "How This Output Is Generated" }),
        el(
          "ol",
          { className: "craft-info-steps" },
          ...steps.map((st) => el("li", { text: st }))
        )
      )
    );
  }

  // 4. Live Context Snapshot
  const cleanFacts = (facts || []).filter((pair) => pair && pair[0] && pair[1]);
  if (cleanFacts.length) {
    const kvNodes = [];
    for (const [k, v] of cleanFacts) {
      kvNodes.push(el("div", { className: "kv-label", text: k }));
      kvNodes.push(el("div", { className: "craft-info-fact-val", text: String(v) }));
    }
    body.push(
      el(
        "div",
        { className: "craft-info-section" },
        el("div", { className: "craft-info-heading", text: "Current Settings & Inputs" }),
        el("div", { className: "kv-grid panel-soft craft-info-kv" }, ...kvNodes)
      )
    );
  }

  // 5. Optional Prompt Inspector(s)
  if (promptText && String(promptText).trim()) {
    body.push(
      el(
        "details",
        { className: "disclosure craft-info-prompt-drawer" },
        el("summary", { text: promptLabel || "Inspect Prompt Sent to Model" }),
        el(
          "div",
          { className: "disclosure-body" },
          el("div", { className: "code-preview", text: String(promptText).trim() })
        )
      )
    );
  }
  if (secondaryPromptText && String(secondaryPromptText).trim()) {
    body.push(
      el(
        "details",
        { className: "disclosure craft-info-prompt-drawer" },
        el("summary", { text: secondaryPromptLabel || "Inspect Compiled Prompt" }),
        el(
          "div",
          { className: "disclosure-body" },
          el("div", { className: "code-preview", text: String(secondaryPromptText).trim() })
        )
      )
    );
  }

  openModal(title, body);
}

/**
 * Create a tiny, whisper-subtle circular "i" button that blends quietly beside
 * headings, card titles, and labels and opens the Craft Provenance popup on click.
 */
export function createInfoTrigger(specOrFactory, getSession, extraClass = "") {
  const cls = extraClass ? `craft-info-btn ${extraClass}` : "craft-info-btn";
  return el("button", {
    type: "button",
    className: cls,
    text: "i",
    title: "How this was generated (models, skills & pipeline)",
    "aria-label": "Inspect models, skills, and generation details",
    onClick: (e) => {
      e.stopPropagation();
      e.preventDefault();
      const spec = typeof specOrFactory === "function" ? specOrFactory() : specOrFactory;
      const session = typeof getSession === "function" ? getSession() : getSession;
      openCraftInfoModal(spec, session);
    },
  });
}
