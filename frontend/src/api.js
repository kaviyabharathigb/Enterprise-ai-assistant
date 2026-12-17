export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

export function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers ?? {});
  const token = sessionStorage.getItem("copilot_access_token");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return fetch(url, { ...options, headers });
}
