import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { Flame, Trophy, Zap } from "lucide-react";
import { apiFetch, LeaderboardEntry, TournamentPublic } from "../api/client";

export function LandingPage() {
  const [tournaments, setTournaments] = useState<TournamentPublic[]>([]);
  const [leaders, setLeaders] = useState<LeaderboardEntry[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiFetch<{ items: TournamentPublic[] }>("/tournaments?limit=4").catch(() => ({ items: [] })),
      apiFetch<{ items: LeaderboardEntry[] }>("/leaderboard?limit=5").catch(() => ({ items: [] })),
    ])
      .then(([tData, lData]) => {
        setTournaments(tData.items);
        setLeaders(lData.items);
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-12">
      <motion.section
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        className="relative overflow-hidden rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-950 to-slate-900 p-8 sm:p-12"
      >
        <div className="max-w-2xl space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs font-semibold text-cyan-300">
            <Zap className="h-3.5 w-3.5" />
            Real-Time Esports Tournament OS
          </div>
          <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-white">
            Compete. Stream Brackets Live. Climb the <span className="text-cyan-400">Elo</span>.
          </h1>
          <p className="text-slate-400 text-base sm:text-lg">
            Automated single &amp; double elimination brackets, instant WebSocket score sync,
            Razorpay entry fees, and AI-powered match recaps for Valorant, BGMI, Free Fire, and Minecraft.
          </p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              to="/tournaments"
              className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 transition"
            >
              Browse Tournaments
            </Link>
            <Link
              to="/register"
              className="rounded-xl border border-slate-700 bg-slate-900 px-5 py-2.5 text-sm font-semibold text-slate-200 hover:bg-slate-800 transition"
            >
              Create Account
            </Link>
          </div>
        </div>
      </motion.section>

      <div className="grid gap-8 lg:grid-cols-3">
        <section className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-xl font-bold text-white">
              <Trophy className="h-5 w-5 text-cyan-400" />
              Featured Tournaments
            </h2>
            <Link to="/tournaments" className="text-sm text-cyan-400 hover:underline">
              View all
            </Link>
          </div>

          {loading ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
              Loading tournaments...
            </div>
          ) : tournaments.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
              No tournaments live yet. Sign in as an organizer to launch the first bracket.
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {tournaments.map((t) => (
                <Link
                  key={t.id}
                  to={`/tournaments/${t.id}`}
                  className="rounded-xl border border-slate-800 bg-slate-900/70 p-5 hover:border-cyan-500/50 transition"
                >
                  <div className="flex items-center justify-between text-xs uppercase tracking-wider text-cyan-400 font-semibold">
                    <span>{t.game}</span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                      {t.status.replace("_", " ")}
                    </span>
                  </div>
                  <h3 className="mt-2 text-lg font-bold text-white">{t.title}</h3>
                  <p className="mt-1 text-xs text-slate-400">
                    {t.format.replace("_", " ")} • {t.registered_teams.length}/{t.max_teams} teams
                  </p>
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-4">
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <Flame className="h-5 w-5 text-violet-400" />
            Top Elo Leaderboard
          </h2>
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 divide-y divide-slate-800">
            {leaders.length === 0 ? (
              <p className="p-5 text-sm text-slate-400">Leaderboard updates after first confirmed match.</p>
            ) : (
              leaders.map((entry) => (
                <div key={entry.user_id} className="flex items-center justify-between px-4 py-3">
                  <div className="flex items-center gap-3">
                    <span className="text-xs font-bold text-slate-500 w-5">#{entry.rank}</span>
                    <span className="text-sm font-medium text-white">{entry.name}</span>
                  </div>
                  <span className="text-sm font-semibold text-cyan-400">{entry.rating}</span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
