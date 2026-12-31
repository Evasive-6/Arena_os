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

export interface TeamInviteItem {
  user_id: string;
  status: "pending" | "accepted" | "declined";
}

export interface TeamPublic {
  id: string;
  name: string;
  game: string;
  captain_id: string;
  members: string[];
  invites: TeamInviteItem[];
  rating: number;
  created_at: string;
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

export interface MatchPublic {
  id: string;
  tournament_id: string;
  round: number;
  position: number;
  bracket_section: string;
  team_a_id: string | null;
  team_b_id: string | null;
  score_a: number;
  score_b: number;
  status: "pending" | "ready" | "in_progress" | "awaiting_confirmation" | "disputed" | "completed";
  reported_by?: string | null;
  confirmed_by?: string | null;
  winner_id: string | null;
  next_match_id?: string | null;
  loser_next_match_id?: string | null;
  recap?: string | null;
  is_bye?: boolean;
  version: number;
  updated_at?: string;
}

export interface RoundRobinStanding {
  team_id: string;
  played: number;
  wins: number;
  draws: number;
  losses: number;
  points: number;
  score_for: number;
  score_against: number;
  score_diff: number;
}

export interface BracketViewResponse {
  tournament: TournamentPublic;
  matches: MatchPublic[];
  standings: RoundRobinStanding[];
}

export interface LeaderboardEntry {
  rank: number;
  user_id: string;
  name: string;
  rating: number;
  game_handles: Record<string, string>;
}

export interface RatingHistoryItem {
  id: string;
  user_id: string;
  match_id: string;
  tournament_id: string;
  old_rating: number;
  new_rating: number;
  delta: number;
  created_at: string;
}

export interface NotificationPublic {
  id: string;
  user_id: string;
  type: string;
  message: string;
  read: boolean;
  created_at: string;
}

export interface PaymentPublic {
  id: string;
  user_id: string;
  team_id: string;
  tournament_id: string;
  razorpay_order_id: string;
  razorpay_payment_id: string | null;
  amount: number;
  status: "created" | "paid" | "failed" | "refunded";
  idempotency_key: string;
  created_at: string;
}

export interface AuditLogPublic {
  id: string;
  actor_id: string;
  action: string;
  entity: string;
  entity_id: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  created_at: string;
}

export interface ScrimSuggestion {
  team_id: string;
  name: string;
  game: string;
  rating: number;
  rating_diff: number;
}

export const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
export const WS_BASE = import.meta.env.VITE_WS_BASE_URL || "ws://localhost:8000";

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
