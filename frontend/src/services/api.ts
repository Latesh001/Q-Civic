const API_BASE = "/api/v1";

function getAccessToken(): string | null {
  return localStorage.getItem("qcivic_access_token");
}

function getRefreshToken(): string | null {
  return localStorage.getItem("qcivic_refresh_token");
}

export function setAuthTokens(access: string, refresh: string) {
  localStorage.setItem("qcivic_access_token", access);
  localStorage.setItem("qcivic_refresh_token", refresh);
}

export function clearAuthTokens() {
  localStorage.removeItem("qcivic_access_token");
  localStorage.removeItem("qcivic_refresh_token");
  localStorage.removeItem("qcivic_user");
}

async function tryRefresh(): Promise<string | null> {
  const refresh = getRefreshToken();
  if (!refresh) return null;
  const resp = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refresh }),
  });
  if (!resp.ok) {
    clearAuthTokens();
    return null;
  }
  const data = await resp.json();
  localStorage.setItem("qcivic_access_token", data.access_token);
  return data.access_token;
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  const headers = new Headers(options.headers || {});
  const token = getAccessToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (resp.status === 401 && retryOn401) {
    const newAccess = await tryRefresh();
    if (newAccess) {
      return apiRequest<T>(path, options, false);
    }
  }

  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    try {
      const err = await resp.json();
      message = err.detail || err.message || message;
    } catch {
      // ignore parse errors
    }
    throw new Error(message);
  }

  return resp.json() as Promise<T>;
}
