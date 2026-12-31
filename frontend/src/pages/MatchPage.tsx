import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { apiFetch, MatchPublic } from "../api/client";
import { useAuth } from "../context/AuthContext";

export function MatchPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [match, setMatch] = useState<MatchPublic | null>(null);
  const [scoreA, setScoreA] = useState(0);
  const [scoreB, setScoreB] = useState(0);
  const [disputeReason, setDisputeReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = async () => {
    if (!id) return;
    const m = await apiFetch<MatchPublic>(`/matches/${id}`);
    setMatch(m);
    setScoreA(m.score_a);
    setScoreB(m.score_b);
  };

  useEffect(() => {
    load().catch((e) => setErr(e instanceof Error ? e.message : "Failed to load match"));
  }, [id]);

  const handleReport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!match) return;
    setErr(null);
    setMsg(null);
    try {
      const updated = await apiFetch<MatchPublic>(`/matches/${match.id}/report`, {
        method: "POST",
        body: JSON.stringify({
          score_a: scoreA,
          score_b: scoreB,
          expected_version: match.version,
        }),
      });
      setMatch(updated);
      setMsg("Score reported. Waiting for opposing captain confirmation.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Report failed");
    }
  };

  const handleConfirm = async () => {
    if (!match) return;
    setErr(null);
    try {
      const updated = await apiFetch<MatchPublic>(`/matches/${match.id}/confirm`, {
        method: "POST",
      });
      setMatch(updated);
      setMsg("Match result confirmed and bracket updated.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Confirmation failed");
    }
  };

  const handleDispute = async () => {
    if (!match || !disputeReason) return;
    setErr(null);
    try {
      const updated = await apiFetch<MatchPublic>(`/matches/${match.id}/dispute`, {
        method: "POST",
        body: JSON.stringify({ reason: disputeReason }),
      });
      setMatch(updated);
      setMsg("Dispute submitted for organizer review.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Dispute failed");
    }
  };

  if (!match) return <div className="text-sm text-slate-400">{err || "Loading match..."}</div>;

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
        <div className="flex items-center justify-between text-xs uppercase text-cyan-400 font-semibold">
          <span>
            Round {match.round} • Match {match.position}
          </span>
          <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-200">
            {match.status.replace("_", " ")} (v{match.version})
          </span>
        </div>

        <div className="grid grid-cols-3 items-center text-center py-4">
          <div>
            <div className="text-xs text-slate-400">Team A</div>
            <div className="font-mono text-sm font-bold text-white">
              {match.team_a_id?.slice(0, 8) || "TBD"}
            </div>
          </div>
          <div className="text-3xl font-black text-cyan-400">
            {match.score_a} : {match.score_b}
          </div>
          <div>
            <div className="text-xs text-slate-400">Team B</div>
            <div className="font-mono text-sm font-bold text-white">
              {match.team_b_id?.slice(0, 8) || "TBD"}
            </div>
          </div>
        </div>

        {user && (match.status === "ready" || match.status === "in_progress") && (
          <form onSubmit={handleReport} className="flex items-end gap-3 pt-2">
            <div>
              <label className="block text-xs text-slate-400">Score A</label>
              <input
                type="number"
                min={0}
                value={scoreA}
                onChange={(e) => setScoreA(Number(e.target.value))}
                className="mt-1 w-24 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400">Score B</label>
              <input
                type="number"
                min={0}
                value={scoreB}
                onChange={(e) => setScoreB(Number(e.target.value))}
                className="mt-1 w-24 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
              />
            </div>
            <button
              type="submit"
              className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Report Score
            </button>
          </form>
        )}

        {user && match.status === "awaiting_confirmation" && (
          <div className="space-y-3 pt-2">
            <button
              onClick={handleConfirm}
              className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Confirm Result
            </button>
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="Dispute reason..."
                value={disputeReason}
                onChange={(e) => setDisputeReason(e.target.value)}
                className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
              />
              <button
                onClick={handleDispute}
                className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-semibold text-rose-300"
              >
                Dispute
              </button>
            </div>
          </div>
        )}

        {msg && <p className="text-sm text-emerald-300">{msg}</p>}
        {err && <p className="text-sm text-rose-300">{err}</p>}
      </div>

      {match.recap && (
        <div className="rounded-xl border border-violet-500/30 bg-violet-500/10 p-5 space-y-2">
          <div className="flex items-center gap-2 text-xs font-bold uppercase text-violet-300">
            <Sparkles className="h-4 w-4" />
            AI Match Recap
          </div>
          <p className="text-sm text-slate-200">{match.recap}</p>
        </div>
      )}
    </div>
  );
}
