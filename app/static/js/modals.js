/**
 * Accessible custom modals and toast notifications (zero native alert/confirm/prompt).
 */

import { clear, el } from "./dom.js";

const modalRoot = () => document.getElementById("modal-root");
const toastRoot = () => document.getElementById("toast-root");

export function showToast(message, isError = false) {
  const root = toastRoot();
  if (!root) return;
  const item = el("div", {
    className: isError ? "toast error" : "toast",
    text: message,
  });
  root.appendChild(item);
  window.setTimeout(() => {
    item.remove();
  }, 4200);
}

let activeModalKeyHandler = null;
let activeBackdropClickHandler = null;

function detachModalListeners() {
  if (activeModalKeyHandler) {
    window.removeEventListener("keydown", activeModalKeyHandler);
    activeModalKeyHandler = null;
  }
  const root = modalRoot();
  if (root && activeBackdropClickHandler) {
    root.removeEventListener("click", activeBackdropClickHandler);
    activeBackdropClickHandler = null;
  }
}

export function closeModal() {
  detachModalListeners();
  const root = modalRoot();
  if (!root) return;
  clear(root);
  root.classList.add("hidden");
}

export function openModal(title, bodyNodes, footerButtons = [], options = {}) {
  detachModalListeners();
  const root = modalRoot();
  if (!root) return;
  clear(root);

  const closeBtn = el("button", {
    type: "button",
    className: "btn btn-ghost btn-sm",
    text: "Close",
    onClick: closeModal,
  });

  const panelCls = options && options.panelClass ? `modal-panel ${options.panelClass}` : "modal-panel";
  const panel = el(
    "div",
    { className: panelCls },
    el(
      "div",
      { className: "card-header" },
      el("h2", { className: "card-title", text: title }),
      closeBtn
    ),
    el("div", {}, ...(Array.isArray(bodyNodes) ? bodyNodes : [bodyNodes])),
    footerButtons.length
      ? el("div", { className: "btn-row" }, ...footerButtons)
      : null
  );

  root.appendChild(panel);
  root.classList.remove("hidden");
}

export function openImageLightbox(rawItems, startIndex = 0) {
  const items = (Array.isArray(rawItems) ? rawItems : [rawItems]).filter((it) => it && it.src);
  if (!items.length) return;

  detachModalListeners();
  const root = modalRoot();
  if (!root) return;
  clear(root);

  let idx = Math.max(0, Math.min(items.length - 1, Number(startIndex) || 0));
  let zoomed = false;

  const titleEl = el("h2", { className: "card-title lightbox-title" });
  const badgeEl = el("span", { className: "badge hidden" });
  const subtitleEl = el("div", { className: "lightbox-meta" });
  const pillsWrap = el("div", { className: "lightbox-view-pills" });
  const zoomBtn = el("button", {
    type: "button",
    className: "btn btn-ghost btn-sm",
    text: "Zoom 100%",
  });
  const downloadLink = el("a", {
    className: "btn btn-ghost btn-sm",
    text: "Download",
    download: "",
  });
  const closeBtn = el("button", {
    type: "button",
    className: "btn btn-secondary btn-sm",
    text: "Close",
    onClick: closeModal,
  });

  const imgEl = el("img", { className: "lightbox-img" });
  const stageEl = el("div", { className: "lightbox-stage" }, imgEl);
  const prevBtn = el("button", {
    type: "button",
    className: "lightbox-nav lightbox-nav-prev",
    text: "‹",
    "aria-label": "Previous view",
  });
  const nextBtn = el("button", {
    type: "button",
    className: "lightbox-nav lightbox-nav-next",
    text: "›",
    "aria-label": "Next view",
  });

  const promptTextEl = el("pre", { className: "lightbox-prompt-text" });
  const promptDrawer = el(
    "details",
    { className: "style-more-toggle lightbox-prompt-drawer hidden" },
    el("summary", { text: "Inspect Prompt" }),
    el("div", { className: "style-more-body" }, promptTextEl)
  );

  function setZoom(nextZoom) {
    zoomed = Boolean(nextZoom);
    stageEl.classList.toggle("is-zoomed", zoomed);
    imgEl.classList.toggle("is-zoomed", zoomed);
    zoomBtn.textContent = zoomed ? "Fit Screen" : "Zoom 100%";
  }

  zoomBtn.addEventListener("click", () => setZoom(!zoomed));
  imgEl.addEventListener("click", () => setZoom(!zoomed));

  function renderSlide() {
    const cur = items[idx];
    setZoom(false);
    titleEl.textContent = cur.title || "Image Inspection";
    if (cur.badge) {
      badgeEl.textContent = cur.badge;
      badgeEl.className = cur.badgeClass || "badge badge-muted";
    } else {
      badgeEl.textContent = "";
      badgeEl.className = "badge hidden";
    }
    subtitleEl.textContent = cur.subtitle || "";
    subtitleEl.classList.toggle("hidden", !cur.subtitle);

    imgEl.src = cur.src;
    imgEl.alt = cur.title || "Expanded preview";

    if (cur.downloadUrl) {
      downloadLink.href = cur.downloadUrl;
      downloadLink.classList.remove("hidden");
    } else {
      downloadLink.classList.add("hidden");
    }

    if (cur.prompt) {
      promptTextEl.textContent = cur.prompt;
      promptDrawer.classList.remove("hidden");
      promptDrawer.open = false;
    } else {
      promptDrawer.classList.add("hidden");
    }

    const multi = items.length > 1;
    prevBtn.classList.toggle("hidden", !multi);
    nextBtn.classList.toggle("hidden", !multi);
    clear(pillsWrap);
    if (multi) {
      pillsWrap.classList.remove("hidden");
      items.forEach((it, i) => {
        pillsWrap.appendChild(
          el("button", {
            type: "button",
            className: i === idx ? "lightbox-pill active" : "lightbox-pill",
            text: it.viewLabel || `View ${i + 1}`,
            onClick: () => {
              idx = i;
              renderSlide();
            },
          })
        );
      });
    } else {
      pillsWrap.classList.add("hidden");
    }
  }

  prevBtn.addEventListener("click", () => {
    idx = (idx - 1 + items.length) % items.length;
    renderSlide();
  });
  nextBtn.addEventListener("click", () => {
    idx = (idx + 1) % items.length;
    renderSlide();
  });

  const stageWrap = el("div", { className: "lightbox-stage-wrap" }, prevBtn, stageEl, nextBtn);

  const panel = el(
    "div",
    { className: "modal-panel lightbox-panel" },
    el(
      "div",
      { className: "lightbox-header" },
      el(
        "div",
        { className: "lightbox-heading" },
        el("div", { className: "lightbox-title-row" }, titleEl, badgeEl),
        subtitleEl
      ),
      el("div", { className: "btn-row" }, pillsWrap, zoomBtn, downloadLink, closeBtn)
    ),
    stageWrap,
    promptDrawer
  );

  activeModalKeyHandler = (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      closeModal();
    } else if (items.length > 1 && e.key === "ArrowLeft") {
      e.preventDefault();
      idx = (idx - 1 + items.length) % items.length;
      renderSlide();
    } else if (items.length > 1 && e.key === "ArrowRight") {
      e.preventDefault();
      idx = (idx + 1) % items.length;
      renderSlide();
    }
  };
  activeBackdropClickHandler = (e) => {
    if (e.target === root) {
      closeModal();
    }
  };
  window.addEventListener("keydown", activeModalKeyHandler);
  root.addEventListener("click", activeBackdropClickHandler);

  renderSlide();
  root.appendChild(panel);
  root.classList.remove("hidden");
}

export function confirmDialog(title, message, confirmLabel = "Confirm") {
  return new Promise((resolve) => {
    openModal(
      title,
      [el("p", { className: "card-subtitle", text: message })],
      [
        el("button", {
          type: "button",
          className: "btn btn-danger",
          text: confirmLabel,
          onClick: () => {
            closeModal();
            resolve(true);
          },
        }),
        el("button", {
          type: "button",
          className: "btn btn-secondary",
          text: "Cancel",
          onClick: () => {
            closeModal();
            resolve(false);
          },
        }),
      ]
    );
  });
}
