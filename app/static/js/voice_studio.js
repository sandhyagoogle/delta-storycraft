/**
 * Flow-Inspired 30-Voice Studio Modal for Narrator & Character Voice Casting.
 * Strictly DOM-constructed (zero innerHTML, zero inline styles).
 */

import { apiPost } from "./api.js?v=20261201b";
import { clear, el } from "./dom.js?v=20261201b";
import { closeModal, openModal, showToast } from "./modals.js?v=20261201c";

/**
 * Open the 2-column 30-Voice Studio modal (inspired by Google Flow):
 * - Left: Searchable, filterable list of all 30 Gemini 3.8 Flash TTS voices
 *         with color-coded orbs + gender/trait/pitch subtitles.
 * - Right: Preview audio stage ("▶ Preview"), Sample dialogue, Customize performance,
 *          Voice name, and primary CTA ("Add to character" or "Use Narrator Voice").
 */
export function openVoiceStudioModal({
  projectId,
  catalog = [],
  currentVoice = "Achird",
  suggestedVoice = "",
  voiceName = "",
  performanceStyle = "",
  sampleDialogue = "Hi there! We're introducing a new feature where I can read this aloud, in a natural, human-like voice.",
  previewMediaId = null,
  showVoiceNameField = true,
  primaryActionLabel = "Add to character",
  title = "Select a voice",
  onSave,
}) {
  const voices =
    catalog && catalog.length
      ? catalog
      : [
          { name: "Achernar", gender: "Female", trait: "soft", pitch: "high pitch", best_for: "Gentle fairytales", tone: "amber" },
          { name: "Achird", gender: "Male", trait: "friendly", pitch: "mid pitch", best_for: "Warm protagonists", tone: "indigo" },
          { name: "Charon", gender: "Male", trait: "informative", pitch: "lower pitch", best_for: "Documentaries", tone: "crimson" },
          { name: "Kore", gender: "Female", trait: "firm", pitch: "mid pitch", best_for: "Storytellers", tone: "coral" },
          { name: "Orus", gender: "Male", trait: "firm", pitch: "mid-low pitch", best_for: "Classic fantasy", tone: "gold" },
        ];

  let selectedVoice = voices.some((v) => v.name === currentVoice) ? currentVoice : voices[0].name;
  let genderFilter = "all";
  let searchQuery = "";
  let activePreviewId = previewMediaId || null;
  let isPreviewing = false;

  const searchInp = el("input", {
    type: "text",
    className: "voice-search-input",
    placeholder: `Search all ${voices.length} Gemini TTS voices (name, trait, pitch)...`,
  });

  const filterRow = el("div", { className: "voice-filter-row" });
  const listWrap = el("div", { className: "voice-list-scroll" });

  const sampleInp = el("textarea", {
    className: "voice-field-textarea",
    value: sampleDialogue || "",
    maxLength: 240,
    placeholder: "Type a short sample line to audition this voice...",
  });
  const sampleCounter = el("span", {
    className: "voice-char-counter",
    text: `${(sampleInp.value || "").length} / 240`,
  });
  sampleInp.addEventListener("input", () => {
    sampleCounter.textContent = `${sampleInp.value.length} / 240`;
  });

  const perfInp = el("textarea", {
    className: "voice-field-textarea",
    value: performanceStyle || "",
    maxLength: 320,
    placeholder: "e.g. Youthful noble lead; earnest, warm, slightly breathless tenor",
  });

  const nameInp = el("input", {
    type: "text",
    value: voiceName || `${selectedVoice} Custom`,
    maxLength: 80,
    placeholder: "e.g. Romeo Achird Custom",
  });
  let nameUserEdited = Boolean(voiceName && voiceName.trim());
  nameInp.addEventListener("input", () => {
    nameUserEdited = true;
  });

  const previewBanner = el("div", { className: "voice-preview-banner" });
  const previewMetaLine = el("div", { className: "voice-preview-meta" });
  const audioSlot = el("div", { className: "voice-preview-audio-slot" });

  function getSelectedObj() {
    return voices.find((v) => v.name === selectedVoice) || voices[0];
  }

  function renderPreviewBanner() {
    const obj = getSelectedObj();
    clear(previewMetaLine);
    previewMetaLine.appendChild(el("strong", { text: obj.name }));
    previewMetaLine.appendChild(
      el("span", {
        className: "voice-preview-traits",
        text: `${obj.gender}, ${obj.trait}, ${obj.pitch}`,
      })
    );
    if (obj.best_for) {
      previewMetaLine.appendChild(el("div", { className: "voice-preview-best", text: obj.best_for }));
    }

    clear(audioSlot);
    if (activePreviewId) {
      audioSlot.appendChild(
        el("audio", {
          src: `/api/media/${activePreviewId}`,
          controls: "true",
          preload: "auto",
          className: "voice-preview-player",
        })
      );
    }
  }

  const previewBtn = el("button", {
    type: "button",
    className: "btn voice-preview-btn",
    text: "▶ Preview",
    onClick: async () => {
      if (isPreviewing) return;
      const line = sampleInp.value.trim();
      if (line.length < 2) {
        showToast("Enter a short sample dialogue line first.", true);
        return;
      }
      isPreviewing = true;
      previewBtn.disabled = true;
      previewBtn.textContent = "Synthesizing...";
      try {
        const res = await apiPost(`/api/projects/${projectId}/voices/preview`, {
          voice: selectedVoice,
          sample_dialogue: line,
          performance_style: perfInp.value.trim(),
        });
        activePreviewId = res.media_id;
        renderPreviewBanner();
        const audioEl = audioSlot.querySelector("audio");
        if (audioEl) {
          audioEl.play().catch(() => {
            // browser autoplay policy fallback; controls remain playable
          });
        }
      } catch (err) {
        showToast(err.message || "Failed to preview voice.", true);
      } finally {
        isPreviewing = false;
        previewBtn.disabled = false;
        previewBtn.textContent = "▶ Preview";
      }
    },
  });

  previewBanner.appendChild(previewBtn);
  previewBanner.appendChild(previewMetaLine);
  previewBanner.appendChild(audioSlot);

  function renderFilters() {
    clear(filterRow);
    const fCount = voices.filter((v) => v.gender === "Female").length;
    const mCount = voices.filter((v) => v.gender === "Male").length;
    const tabs = [
      { id: "all", label: `All (${voices.length})` },
      { id: "Female", label: `Female (${fCount})` },
      { id: "Male", label: `Male (${mCount})` },
    ];
    for (const t of tabs) {
      filterRow.appendChild(
        el("button", {
          type: "button",
          className: genderFilter === t.id ? "voice-filter-pill active" : "voice-filter-pill",
          text: t.label,
          onClick: () => {
            genderFilter = t.id;
            renderFilters();
            renderVoiceList();
          },
        })
      );
    }
  }

  function renderVoiceList() {
    clear(listWrap);
    const q = searchQuery.trim().toLowerCase();
    const filtered = voices.filter((v) => {
      if (genderFilter !== "all" && v.gender !== genderFilter) return false;
      if (!q) return true;
      const hay = `${v.name} ${v.gender} ${v.trait} ${v.pitch} ${v.best_for || ""}`.toLowerCase();
      return hay.includes(q);
    });

    if (!filtered.length) {
      listWrap.appendChild(el("div", { className: "voice-empty-state", text: "No matching voices found." }));
      return;
    }

    for (const v of filtered) {
      const isSelected = v.name === selectedVoice;
      const isSuggested = suggestedVoice && v.name === suggestedVoice;
      const orbCls = `voice-orb tone-${v.tone || "indigo"}`;
      listWrap.appendChild(
        el(
          "button",
          {
            type: "button",
            className: isSelected ? "voice-option-item active" : "voice-option-item",
            onClick: () => {
              selectedVoice = v.name;
              activePreviewId = null;
              if (!nameUserEdited) {
                nameInp.value = `${v.name} Custom`;
              }
              renderVoiceList();
              renderPreviewBanner();
            },
          },
          el("span", { className: orbCls, text: "♪" }),
          el(
            "div",
            { className: "voice-option-copy" },
            el(
              "div",
              { className: "voice-option-title" },
              el("span", { text: v.name }),
              isSuggested ? el("span", { className: "badge badge-pass voice-sugg-badge", text: "★ Suggested" }) : null
            ),
            el("div", {
              className: "voice-option-sub",
              text: `${v.gender}, ${v.trait}, ${v.pitch}`,
            })
          )
        )
      );
    }
  }

  searchInp.addEventListener("input", () => {
    searchQuery = searchInp.value;
    renderVoiceList();
  });

  const saveBtn = el("button", {
    type: "button",
    className: "btn btn-primary btn-block voice-save-cta",
    text: primaryActionLabel,
    onClick: async () => {
      saveBtn.disabled = true;
      saveBtn.textContent = "Saving...";
      try {
        await onSave({
          base_voice: selectedVoice,
          voice_name: nameInp.value.trim() || `${selectedVoice} Custom`,
          performance_style: perfInp.value.trim(),
          sample_dialogue: sampleInp.value.trim(),
          voice_preview_media_id: activePreviewId,
        });
        closeModal();
      } catch (err) {
        showToast(err.message || "Could not save voice selection.", true);
        saveBtn.disabled = false;
        saveBtn.textContent = primaryActionLabel;
      }
    },
  });

  renderFilters();
  renderVoiceList();
  renderPreviewBanner();

  const leftCol = el("div", { className: "voice-studio-sidebar" }, searchInp, filterRow, listWrap);
  const rightCol = el(
    "div",
    { className: "voice-studio-main" },
    previewBanner,
    el(
      "div",
      { className: "voice-field-card" },
      el("div", { className: "row-between" }, el("label", { className: "voice-field-label", text: "Sample dialogue" }), sampleCounter),
      sampleInp
    ),
    el(
      "div",
      { className: "voice-field-card" },
      el("label", { className: "voice-field-label", text: "Customize performance (sent via SpeechMetadata, never spoken aloud)" }),
      perfInp
    ),
    showVoiceNameField
      ? el(
          "div",
          { className: "voice-field-card" },
          el("label", { className: "voice-field-label", text: "Voice name" }),
          nameInp
        )
      : null,
    saveBtn
  );

  openModal(title, [el("div", { className: "voice-studio-grid" }, leftCol, rightCol)], [], {
    panelClass: "modal-panel-wide",
  });
}
