import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiFetch, TournamentPublic } from "../api/client";

export function TournamentsPage() {
  const [items, setItems] = useState<TournamentPublic[]>([]);
  const [game, setGame] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    if (game) params.set("game", game);
    if (statusFilter) params.set("status", statusFilter);
    apiFetch<{ items: TournamentPublic[] }>(`/tournaments?${params.toString()}`)
      .then((res) => setItems(res.items))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [game, statusFilter]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-white">Tournaments</h1>
        <div className="flex gap-3">
          <select
            value={game}
            onChange={(e) => setGame(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-white"
          >
            <option value="">All Games</option>
            <option value="valorant">Valorant</option>
            <option value="free_fire">Free Fire</option>
            <option value="bgmi">BGMI</option>
            <option value="minecraft">Minecraft</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-sm text-white"
          >
            <option value="">All Statuses</option>
            <option value="registration_open">Registration Open</option>
            <option value="in_progress">In Progress</option>
            <option value="completed">Completed</option>
          </select>
        </div>
      </div>

      {loading ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
          Loading tournaments...
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
          No tournaments match your filters.
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((t) => (
            <Link
              key={t.id}
              to={`/tournaments/${t.id}`}
              className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 hover:border-cyan-500/50 transition"
            >
              <div className="flex items-center justify-between text-xs uppercase text-cyan-400 font-semibold">
                <span>{t.game}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                  {t.status.replace("_", " ")}
                </span>
              </div>
              <h2 className="mt-2 text-lg font-bold text-white">{t.title}</h2>
              <p className="mt-2 text-xs text-slate-400">
                Format: {t.format.replace("_", " ")} • Team size: {t.team_size}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Teams: {t.registered_teams.length}/{t.max_teams} • Fee:{" "}
                {t.entry_fee > 0 ? `₹${(t.entry_fee / 100).toFixed(0)}` : "Free"}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
