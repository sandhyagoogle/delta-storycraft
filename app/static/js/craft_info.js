/**
 * Subtle Craft Provenance Info ("i") Triggers & X-Ray Modal
 * Strictly DOM-constructed (zero innerHTML, zero inline styles) to explain
 * which models, Gemini skills, story playbook, and pipeline steps generated any output.
 */

import { el } from "./dom.js?v=20261201b";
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

/**
 * Open a structured, scannable Craft Provenance modal explaining:
 * - Models used (prompt/creative/QA/mix)
 * - Active Gemini core skills + active story playbook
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

  // 2. Skills & Playbook Applied
  const resolvedSkills = [];
  for (const sid of skillIds || []) {
    const sk = coreMap.get(sid);
    if (sk) {
      resolvedSkills.push({
        kind: sk.group || "Core Skill",
        isPlaybook: false,
        title: sk.title || sid,
        file: sk.file || `skills/core/${sid}.md`,
        description: sk.description || sk.stage || "",
      });
    }
  }
  if (playbookId) {
    const pb = playbookMap.get(playbookId);
    const tpl = getPlaybookTemplateMeta(session, playbookId);
    if (pb) {
      resolvedSkills.push({
        kind: pb.group ? `Playbook • ${pb.group}` : "Story Playbook",
        isPlaybook: true,
        title: pb.title || (tpl && tpl.name) || playbookId,
        file: pb.file || `skills/playbooks/${playbookId}.md`,
        description: pb.description || (tpl && tpl.rhythm) || "",
      });
    } else if (tpl) {
      resolvedSkills.push({
        kind: tpl.group ? `Playbook • ${tpl.group}` : "Pacing Playbook",
        isPlaybook: true,
        title: tpl.name,
        file: `playbook:${tpl.id}`,
        description: tpl.rhythm || "",
      });
    }
  }

  if (resolvedSkills.length) {
    body.push(
      el(
        "div",
        { className: "craft-info-section" },
        el("div", {
          className: "craft-info-heading",
          text: `Skills Applied (${resolvedSkills.length})`,
        }),
        el(
          "div",
          { className: "craft-info-skill-list" },
          ...resolvedSkills.map((sk) =>
            el(
              "div",
              { className: "craft-info-skill-card" },
              el(
                "div",
                { className: "craft-info-skill-top" },
                el("strong", { className: "craft-info-skill-name", text: sk.title }),
                el("span", {
                  className: sk.isPlaybook ? "badge badge-teal" : "badge badge-muted",
                  text: sk.kind,
                })
              ),
              sk.description
                ? el("p", { className: "craft-info-skill-desc", text: sk.description })
                : null,
              el("div", { className: "craft-info-skill-file", text: sk.file })
            )
          )
        )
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
