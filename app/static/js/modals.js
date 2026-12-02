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

export function closeModal() {
  const root = modalRoot();
  if (!root) return;
  clear(root);
  root.classList.add("hidden");
}

export function openModal(title, bodyNodes, footerButtons = [], options = {}) {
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
