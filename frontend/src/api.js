// Module M4 – Web interface: API client – owner: Muhammad Hammad – implements FR-UI-01..04
// All calls to the backend go through api(). Errors become an ApiError with a readable message.

const TOKEN_KEY = "fyp_token";
export const OFFLINE_MESSAGE = "The server is not reachable. Please check that the backend is running and try again.";

export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.status = status; // 0 = no answer from the backend
  }
}

export const token = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (value) => localStorage.setItem(TOKEN_KEY, value),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

let onSessionEnd = () => {};
export function setSessionEndHandler(handler) {
  onSessionEnd = handler;
}

export async function api(method, path, body) {
  const headers = {};
  const sentToken = token.get();
  if (sentToken) headers.Authorization = `Bearer ${sentToken}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(OFFLINE_MESSAGE);
  }
  if (response.status === 204) return null;

  let data = null;
  try {
    data = await response.json();
  } catch {
    // no JSON: the dev server answers like this when the backend is stopped
  }
  if (response.ok && data !== null) return data;
  if (response.status === 401 && sentToken) onSessionEnd();
  if (typeof data?.detail === "string") throw new ApiError(data.detail, response.status);
  throw new ApiError(response.status >= 500 ? OFFLINE_MESSAGE : `Unexpected answer from the server (${response.status}).`, response.status);
}
