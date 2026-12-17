export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "")
).replace(/\/$/, "");

let csrfToken = "";

export function readCookie(name) {
  const prefix = `${name}=`;
  const item = document.cookie.split(";").map((cookie) => cookie.trim()).find((cookie) => cookie.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

export async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      credentials: "include",
      ...options,
    });
  } catch {
    throw new Error("Could not reach the backend. Check that Django is running and VITE_API_BASE_URL is correct.");
  }

  const contentType = response.headers.get("content-type") || "";
  const payload = response.status === 204
    ? null
    : contentType.includes("application/json")
      ? await response.json()
      : null;
  if (!response.ok) {
    const apiError = payload?.error;
    const error = new Error(apiError?.message || `Request failed with status ${response.status}.`);
    error.code = apiError?.code;
    error.details = apiError?.details || {};
    error.status = response.status;
    throw error;
  }
  return payload;
}

export async function bootstrapCsrf() {
  const payload = await request("/api/auth/csrf/");
  csrfToken = payload?.csrfToken || "";
}

export function csrfHeaders(json = true) {
  return {
    ...(json ? { "Content-Type": "application/json" } : {}),
    "X-CSRFToken": csrfToken,
  };
}

export function errorMessage(error) {
  const details = error?.details;
  if (details && typeof details === "object") {
    const fieldMessages = Object.entries(details)
      .flatMap(([field, messages]) => (Array.isArray(messages) ? messages : [messages]).map((message) => `${field}: ${message}`))
      .filter(Boolean);
    if (fieldMessages.length) return fieldMessages.join(" · ");
  }
  return error?.message || "The request could not be completed.";
}
