import React, { useEffect, useState } from "react";
import { apiFetch, ScrimSuggestion, TeamPublic } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function TeamsPage() {
  const { user } = useAuth();
  const [teams, setTeams] = useState<TeamPublic[]>([]);
  const [name, setName] = useState("");
  const [game, setGame] = useState("valorant");
  const [inviteInputs, setInviteInputs] = useState<Record<string, string>>({});
  const [scrims, setScrims] = useState<Record<string, ScrimSuggestion[]>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadTeams = async () => {
    const data = await apiFetch<TeamPublic[]>("/teams/me");
    setTeams(data);
  };

  useEffect(() => {
    if (user) loadTeams().catch(() => undefined);
  }, [user]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await apiFetch("/teams", {
        method: "POST",
        body: JSON.stringify({ name, game }),
      });
      setName("");
      setMessage("Team created successfully.");
      await loadTeams();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create team");
    }
  };

  const handleInvite = async (teamId: string) => {
    const emailOrName = inviteInputs[teamId];
    if (!emailOrName) return;
    setError(null);
    try {
      await apiFetch(`/teams/${teamId}/invites`, {
        method: "POST",
        body: JSON.stringify({ email_or_name: emailOrName }),
      });
      setInviteInputs((prev) => ({ ...prev, [teamId]: "" }));
      setMessage("Invite sent.");
      await loadTeams();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invite failed");
    }
  };

  const loadScrims = async (teamId: string) => {
    const list = await apiFetch<ScrimSuggestion[]>(`/scrims/suggestions?team_id=${teamId}`);
    setScrims((prev) => ({ ...prev, [teamId]: list }));
  };

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold text-white">Team Management &amp; Scrim Finder</h1>

      {message && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-300">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="grid gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 sm:grid-cols-3"
      >
        <input
          type="text"
          required
          placeholder="Team Name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <select
          value={game}
          onChange={(e) => setGame(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="valorant">Valorant</option>
          <option value="free_fire">Free Fire</option>
          <option value="bgmi">BGMI</option>
          <option value="minecraft">Minecraft</option>
        </select>
        <button
          type="submit"
          className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
        >
          Create Team
        </button>
      </form>

      <div className="grid gap-5 md:grid-cols-2">
        {teams.map((t) => (
          <div key={t.id} className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-white">{t.name}</h2>
                <p className="text-xs text-slate-400 uppercase">
                  {t.game} • {t.rating} Elo • {t.members.length} members
                </p>
              </div>
              <button
                onClick={() => loadScrims(t.id)}
                className="rounded-lg border border-violet-500/40 bg-violet-500/10 px-3 py-1.5 text-xs font-medium text-violet-300 hover:bg-violet-500/20"
              >
                Find Scrims
              </button>
            </div>

            {t.captain_id === user?.id && (
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Invite by email or username"
                  value={inviteInputs[t.id] || ""}
                  onChange={(e) =>
                    setInviteInputs((prev) => ({ ...prev, [t.id]: e.target.value }))
                  }
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                />
                <button
                  onClick={() => handleInvite(t.id)}
                  className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-cyan-300 hover:bg-slate-700"
                >
                  Invite
                </button>
              </div>
            )}

            {scrims[t.id] && (
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs space-y-1">
                <div className="font-semibold text-slate-300">Recommended Scrim Opponents</div>
                {scrims[t.id].length === 0 ? (
                  <p className="text-slate-500">No nearby teams found.</p>
                ) : (
                  scrims[t.id].map((s) => (
                    <div key={s.team_id} className="flex justify-between text-slate-300">
                      <span>{s.name}</span>
                      <span className="text-cyan-400">
                        {s.rating} Elo (±{s.rating_diff})
                      </span>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
