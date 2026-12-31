import React, { useEffect, useState } from "react";
import { apiFetch, TournamentPublic } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function OrganizerPage() {
  const { user } = useAuth();
  const [tournaments, setTournaments] = useState<TournamentPublic[]>([]);
  const [title, setTitle] = useState("");
  const [game, setGame] = useState("valorant");
  const [format, setFormat] = useState<"single_elim" | "double_elim" | "round_robin">("single_elim");
  const [maxTeams, setMaxTeams] = useState(8);
  const [teamSize, setTeamSize] = useState(1);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    const res = await apiFetch<{ items: TournamentPublic[] }>("/tournaments?limit=50");
    setTournaments(res.items.filter((t) => t.organizer_id === user?.id || user?.role === "admin"));
  };

  useEffect(() => {
    if (user) load().catch(() => undefined);
  }, [user]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    try {
      await apiFetch("/tournaments", {
        method: "POST",
        body: JSON.stringify({
          title,
          game,
          format,
          max_teams: maxTeams,
          team_size: teamSize,
        }),
      });
      setTitle("");
      setMsg("Tournament created in draft.");
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to create tournament");
    }
  };

  const openReg = async (id: string) => {
    await apiFetch(`/tournaments/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "registration_open" }),
    });
    await load();
  };

  const startTourney = async (id: string) => {
    setErr(null);
    try {
      await apiFetch(`/tournaments/${id}/start`, { method: "POST" });
      setMsg("Bracket generated and tournament started!");
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to start");
    }
  };

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold text-white">Organizer Console</h1>
      {msg && <div className="text-sm text-emerald-300">{msg}</div>}
      {err && <div className="text-sm text-rose-300">{err}</div>}

      <form
        onSubmit={handleCreate}
        className="grid gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-5 sm:grid-cols-5"
      >
        <input
          type="text"
          required
          placeholder="Tournament Title"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="sm:col-span-2 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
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
        <select
          value={format}
          onChange={(e) => setFormat(e.target.value as "single_elim" | "double_elim" | "round_robin")}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        >
          <option value="single_elim">Single Elim</option>
          <option value="double_elim">Double Elim</option>
          <option value="round_robin">Round Robin</option>
        </select>
        <button
          type="submit"
          className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
        >
          Create
        </button>
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <span>Max Teams:</span>
          <input
            type="number"
            min={2}
            max={64}
            value={maxTeams}
            onChange={(e) => setMaxTeams(Number(e.target.value))}
            className="w-16 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
          />
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-400">
          <span>Team Size:</span>
          <input
            type="number"
            min={1}
            max={10}
            value={teamSize}
            onChange={(e) => setTeamSize(Number(e.target.value))}
            className="w-16 rounded border border-slate-700 bg-slate-950 px-2 py-1 text-white"
          />
        </div>
      </form>

      <div className="space-y-3">
        {tournaments.map((t) => (
          <div
            key={t.id}
            className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800 bg-slate-900/70 p-4"
          >
            <div>
              <h2 className="font-bold text-white">{t.title}</h2>
              <p className="text-xs text-slate-400">
                {t.game} • {t.status} • {t.registered_teams.length}/{t.max_teams} teams
              </p>
            </div>
            <div className="flex gap-2">
              {t.status === "draft" && (
                <button
                  onClick={() => openReg(t.id)}
                  className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-semibold text-cyan-300"
                >
                  Open Registration
                </button>
              )}
              {(t.status === "draft" || t.status === "registration_open") && (
                <button
                  onClick={() => startTourney(t.id)}
                  className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950"
                >
                  Start &amp; Generate Bracket
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
