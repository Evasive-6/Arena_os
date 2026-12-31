export interface UserPublic {
  id: string;
  name: string;
  email: string;
  role: "player" | "organizer" | "admin";
  game_handles: Record<string, string>;
  rating: number;
  created_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface TournamentPublic {
  id: string;
  title: string;
  game: string;
  organizer_id: string;
  format: "single_elim" | "double_elim" | "round_robin";
  max_teams: number;
  team_size: number;
  entry_fee: number;
  prize_pool: number;
  rules: string;
  status: "draft" | "registration_open" | "in_progress" | "completed" | "cancelled";
  registered_teams: string[];
  created_at: string;
}

export interface LeaderboardEntry {
  rank: number;
  user_id: string;
  name: string;
  rating: number;
  game_handles: Record<string, string>;
}

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

const ACCESS_KEY = "arenaos_access_token";
const REFRESH_KEY = "arenaos_refresh_token";

export function getStoredTokens() {
  return {
    accessToken: localStorage.getItem(ACCESS_KEY),
    refreshToken: localStorage.getItem(REFRESH_KEY),
  };
}

export function setStoredTokens(access: string, refresh: string) {
  localStorage.setItem(ACCESS_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearStoredTokens() {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

async function tryRefreshToken(): Promise<string | null> {
  const { refreshToken } = getStoredTokens();
  if (!refreshToken) return null;

  const res = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!res.ok) {
    clearStoredTokens();
    return null;
  }
  const pair: TokenPair = await res.json();
  setStoredTokens(pair.access_token, pair.refresh_token);
  return pair.access_token;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true,
): Promise<T> {
  const { accessToken } = getStoredTokens();
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401 && retryOn401) {
    const newAccess = await tryRefreshToken();
    if (newAccess) {
      headers.set("Authorization", `Bearer ${newAccess}`);
      const retried = await fetch(`${API_BASE}${path}`, { ...options, headers });
      if (retried.ok) {
        return retried.status === 204 ? (undefined as T) : retried.json();
      }
    }
  }

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }

  return res.status === 204 ? (undefined as T) : res.json();
}
