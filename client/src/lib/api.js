// Set VITE_API_URL at build time when the backend is deployed elsewhere.
export const API = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

const KEY_STORAGE = "pasupu_api_key";

export function getApiKey() {
  try {
    return localStorage.getItem(KEY_STORAGE) || import.meta.env.VITE_API_KEY || "";
  } catch {
    return import.meta.env.VITE_API_KEY || "";
  }
}

export function setApiKey(value) {
  try {
    if (value) localStorage.setItem(KEY_STORAGE, value);
    else localStorage.removeItem(KEY_STORAGE);
  } catch {
    // Storage blocked: the key lasts for this visit only via VITE_API_KEY.
  }
}

/** Absolute URL for media the browser loads itself (<video src>, downloads, EventSource),
 *  which cannot send headers: the API key rides along as a query parameter. */
export function mediaUrl(path) {
  if (!path) return "";
  const url = new URL(path.startsWith("http") ? path : `${API}${path}`);
  const key = getApiKey();
  if (key) url.searchParams.set("api_key", key);
  return url.toString();
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function detailMessage(payload, fallback) {
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  // FastAPI validation errors: [{loc, msg}, ...]
  if (Array.isArray(detail) && detail[0]?.msg) return detail.map((d) => d.msg).join("; ");
  return fallback;
}

export async function apiFetch(path, { method = "GET", body, json, signal } = {}) {
  const headers = {};
  const key = getApiKey();
  if (key) headers["X-API-Key"] = key;
  let payloadBody = body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    payloadBody = JSON.stringify(json);
  }
  let response;
  try {
    response = await fetch(`${API}${path}`, { method, headers, body: payloadBody, signal });
  } catch (err) {
    if (err.name === "AbortError") throw err;
    throw new ApiError("The dubbing server can't be reached. Check that the backend is running.", 0);
  }
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const fallback =
      response.status === 401
        ? "The server needs an API key. Add it under Library → Server access."
        : response.status === 429
          ? "Too many requests. Wait a moment and try again."
          : `Request failed (${response.status}).`;
    throw new ApiError(detailMessage(payload, fallback), response.status);
  }
  return payload;
}

/** POST a FormData with upload progress (fetch can't report it). Resolves with the JSON body. */
export function uploadWithProgress(path, form, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API}${path}`);
    const key = getApiKey();
    if (key) xhr.setRequestHeader("X-API-Key", key);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total);
    };
    xhr.onload = () => {
      let payload = null;
      try {
        payload = JSON.parse(xhr.responseText);
      } catch {
        // Non-JSON error page
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(payload);
      else reject(new ApiError(detailMessage(payload, `Upload failed (${xhr.status}).`), xhr.status));
    };
    xhr.onerror = () => reject(new ApiError("The upload was interrupted. Check the connection and try again.", 0));
    xhr.send(form);
  });
}

const SETTLED = new Set(["completed", "failed", "cancelled", "awaiting_review"]);

/** Follow a job: server-sent events, falling back to polling when the stream fails.
 *  Returns a function that stops following. */
export function watchJob(jobId, onJob, onError) {
  let stopped = false;
  let source = null;
  let timer = null;

  function poll() {
    if (stopped) return;
    apiFetch(`/api/dubbing/jobs/${jobId}`)
      .then((job) => {
        if (stopped) return;
        onJob(job);
        if (!SETTLED.has(job.status)) timer = setTimeout(poll, 2000);
      })
      .catch((err) => {
        if (stopped) return;
        onError?.(err);
        timer = setTimeout(poll, 5000);
      });
  }

  if (typeof EventSource === "undefined") {
    poll();
  } else {
    source = new EventSource(mediaUrl(`/api/dubbing/jobs/${jobId}/events`));
    let received = false;
    source.onmessage = (event) => {
      received = true;
      const job = JSON.parse(event.data);
      onJob(job);
      if (SETTLED.has(job.status)) {
        source.close();
        source = null;
      }
    };
    source.addEventListener("gone", () => {
      source?.close();
      source = null;
      onError?.(new ApiError("This job no longer exists on the server.", 404));
    });
    source.onerror = () => {
      // Closed after a settled status, or the stream broke: poll instead.
      if (!source) return;
      source.close();
      source = null;
      if (!stopped) (received ? poll : () => setTimeout(poll, 500))();
    };
  }

  return () => {
    stopped = true;
    source?.close();
    clearTimeout(timer);
  };
}
