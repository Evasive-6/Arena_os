import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { MatchPublic, RoundRobinStanding } from "../api/client";

interface VisualBracketProps {
  format: "single_elim" | "double_elim" | "round_robin";
  matches: MatchPublic[];
  standings?: RoundRobinStanding[];
}

function MatchCard({ match }: { match: MatchPublic }) {
  return (
    <motion.div
      layout
      initial={{ opacity: 0.7, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1 }}
      className="w-56 rounded-xl border border-slate-800 bg-slate-900/90 p-3 shadow-sm hover:border-cyan-500/50 transition"
    >
      <div className="mb-1.5 flex items-center justify-between text-[10px] uppercase tracking-wider text-slate-400">
        <span>
          R{match.round} • M{match.position}
        </span>
        <span
          className={`rounded px-1.5 py-0.5 font-semibold ${
            match.status === "completed"
              ? "bg-emerald-500/15 text-emerald-300"
              : match.status === "disputed"
                ? "bg-rose-500/15 text-rose-300"
                : match.status === "ready"
                  ? "bg-cyan-500/15 text-cyan-300"
                  : "bg-slate-800 text-slate-400"
          }`}
        >
          {match.status.replace("_", " ")}
        </span>
      </div>

      <div className="space-y-1 text-xs">
        <div
          className={`flex items-center justify-between rounded px-2 py-1 ${
            match.winner_id && match.winner_id === match.team_a_id
              ? "bg-cyan-500/15 text-cyan-200 font-semibold"
              : "bg-slate-950/70 text-slate-200"
          }`}
        >
          <span className="truncate">{match.team_a_id ? match.team_a_id.slice(0, 8) : "TBD"}</span>
          <span className="font-mono">{match.score_a}</span>
        </div>
        <div
          className={`flex items-center justify-between rounded px-2 py-1 ${
            match.winner_id && match.winner_id === match.team_b_id
              ? "bg-cyan-500/15 text-cyan-200 font-semibold"
              : "bg-slate-950/70 text-slate-200"
          }`}
        >
          <span className="truncate">{match.team_b_id ? match.team_b_id.slice(0, 8) : "TBD"}</span>
          <span className="font-mono">{match.score_b}</span>
        </div>
      </div>

      {!match.is_bye && (
        <Link
          to={`/matches/${match.id}`}
          className="mt-2 block text-center text-[11px] font-medium text-cyan-400 hover:underline"
        >
          Open Match →
        </Link>
      )}
    </motion.div>
  );
}

function BracketSection({ title, matches }: { title: string; matches: MatchPublic[] }) {
  if (matches.length === 0) return null;
  const rounds = Array.from(new Set(matches.map((m) => m.round))).sort((a, b) => a - b);

  return (
    <div className="space-y-3">
      <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300">{title}</h3>
      <div className="flex gap-6 overflow-x-auto pb-3">
        {rounds.map((r) => (
          <div key={r} className="flex flex-col justify-around gap-4">
            <div className="text-xs font-semibold text-slate-500">Round {r}</div>
            {matches
              .filter((m) => m.round === r)
              .sort((a, b) => a.position - b.position)
              .map((m) => (
                <MatchCard key={m.id} match={m} />
              ))}
          </div>
        ))}
      </div>
    </div>
  );
}

export function VisualBracket({ format, matches, standings = [] }: VisualBracketProps) {
  if (matches.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
        Bracket has not been generated yet. Waiting for organizer to start the tournament.
      </div>
    );
  }

  if (format === "round_robin") {
    return (
      <div className="space-y-6">
        {standings.length > 0 && (
          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/70">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">#</th>
                  <th className="px-4 py-2.5">Team</th>
                  <th className="px-4 py-2.5">P</th>
                  <th className="px-4 py-2.5">W</th>
                  <th className="px-4 py-2.5">D</th>
                  <th className="px-4 py-2.5">L</th>
                  <th className="px-4 py-2.5">Diff</th>
                  <th className="px-4 py-2.5">Pts</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {standings.map((s, idx) => (
                  <tr key={s.team_id} className="text-slate-200">
                    <td className="px-4 py-2 font-bold text-slate-400">{idx + 1}</td>
                    <td className="px-4 py-2 font-mono">{s.team_id.slice(0, 8)}</td>
                    <td className="px-4 py-2">{s.played}</td>
                    <td className="px-4 py-2">{s.wins}</td>
                    <td className="px-4 py-2">{s.draws}</td>
                    <td className="px-4 py-2">{s.losses}</td>
                    <td className="px-4 py-2">{s.score_diff}</td>
                    <td className="px-4 py-2 font-bold text-cyan-400">{s.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <BracketSection title="Round Robin Schedule" matches={matches} />
      </div>
    );
  }

  if (format === "double_elim") {
    const winners = matches.filter((m) => m.bracket_section === "winners");
    const losers = matches.filter((m) => m.bracket_section === "losers");
    const finals = matches.filter(
      (m) => m.bracket_section === "grand_final" || m.bracket_section === "grand_final_reset",
    );
    return (
      <div className="space-y-8">
        <BracketSection title="Winners Bracket" matches={winners} />
        <BracketSection title="Losers Bracket" matches={losers} />
        <BracketSection title="Grand Final" matches={finals} />
      </div>
    );
  }

  return <BracketSection title="Single Elimination Bracket" matches={matches} />;
}
