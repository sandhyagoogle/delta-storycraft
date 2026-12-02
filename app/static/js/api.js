/**
 * Authenticated BFF API client using HttpOnly session cookies + in-memory Synchronizer CSRF token.
 * No tokens are ever written to localStorage or sessionStorage.
 */

let csrfToken = "";
let sessionRefreshHandler = null;

export function setCsrfToken(token) {
  csrfToken = token || "";
}

export function setSessionRefreshHandler(fn) {
  sessionRefreshHandler = typeof fn === "function" ? fn : null;
}

export function clearClientAuth() {
  csrfToken = "";
}

async function fetchWithAutoReauth(path, buildInit) {
  let res = await fetch(path, buildInit());
  if (
    res.status === 401 &&
    sessionRefreshHandler &&
    !path.startsWith("/api/auth/")
  ) {
    const recovered = await sessionRefreshHandler();
    if (recovered) {
      res = await fetch(path, buildInit());
    }
  }
  return parseJsonResponse(res);
}

export async function apiGet(path) {
  return fetchWithAutoReauth(path, () => ({
    method: "GET",
    credentials: "same-origin",
    headers: { Accept: "application/json" },
  }));
}

export async function apiPost(path, payload = {}) {
  return fetchWithAutoReauth(path, () => ({
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      "X-CSRF-Token": csrfToken,
    },
    body: JSON.stringify(payload),
  }));
}

export async function apiUpload(path, file) {
  return fetchWithAutoReauth(path, () => {
    const form = new FormData();
    form.append("file", file);
    return {
      method: "POST",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "X-CSRF-Token": csrfToken,
      },
      body: form,
    };
  });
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
