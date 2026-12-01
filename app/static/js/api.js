/**
 * Authenticated BFF API client using HttpOnly session cookies + in-memory Synchronizer CSRF token.
 * No tokens are ever written to localStorage or sessionStorage.
 */

let csrfToken = "";

export function setCsrfToken(token) {
  csrfToken = token || "";
}

export function clearClientAuth() {
  csrfToken = "";
}

export async function apiGet(path) {
  const res = await fetch(path, {
    method: "GET",
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  });
  return parseJsonResponse(res);
}

export async function apiPost(path, payload = {}) {
  const res = await fetch(path, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      "X-CSRF-Token": csrfToken,
    },
    body: JSON.stringify(payload),
  });
  return parseJsonResponse(res);
}

export async function apiUpload(path, file) {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(path, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      "X-CSRF-Token": csrfToken,
    },
    body: form,
  });
  return parseJsonResponse(res);
}

async function parseJsonResponse(res) {
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const msg = (data && (data.detail || data.message)) || `Request failed (${res.status})`;
    throw new Error(String(msg));
  }
  return data;
}
