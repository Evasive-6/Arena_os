import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { Radio } from "lucide-react";
import { apiFetch, BracketViewResponse, TeamPublic } from "../api/client";
import { VisualBracket } from "../components/VisualBracket";
import { useAuth } from "../context/AuthContext";
import { useTournamentWs } from "../hooks/useTournamentWs";

export function TournamentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [view, setView] = useState<BracketViewResponse | null>(null);
  const [myTeams, setMyTeams] = useState<TeamPublic[]>([]);
  const [selectedTeamId, setSelectedTeamId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadBracket = useCallback(async () => {
    if (!id) return;
    const data = await apiFetch<BracketViewResponse>(`/tournaments/${id}/bracket`);
    setView(data);
  }, [id]);

  useEffect(() => {
    loadBracket().catch((e) => setErr(e instanceof Error ? e.message : "Failed to load"));
    if (user) {
      apiFetch<TeamPublic[]>("/teams/me")
        .then((teams) => {
          setMyTeams(teams);
          if (teams.length > 0) setSelectedTeamId(teams[0].id);
        })
        .catch(() => undefined);
    }
  }, [id, user, loadBracket]);

  const { connected } = useTournamentWs(
    id,
    (resyncData) => setView(resyncData),
    () => {
      loadBracket().catch(() => undefined);
    },
  );

  const handleRegister = async () => {
    if (!id || !selectedTeamId) return;
    setMsg(null);
    setErr(null);
    try {
      const res = await apiFetch<{
        registered: boolean;
        payment_required: boolean;
        message: string;
      }>(`/tournaments/${id}/register`, {
        method: "POST",
        body: JSON.stringify({ team_id: selectedTeamId }),
      });
      if (res.payment_required) {
        const order = await apiFetch<{ razorpay_order_id: string }>("/payments/create-order", {
          method: "POST",
          body: JSON.stringify({
            tournament_id: id,
            team_id: selectedTeamId,
            idempotency_key: `reg-${id}-${selectedTeamId}`,
          }),
        });
        setMsg(`Razorpay order created (${order.razorpay_order_id}). Complete checkout to finalize.`);
      } else {
        setMsg(res.message);
        await loadBracket();
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Registration failed");
    }
  };

  if (err && !view) {
    return <div className="text-sm text-rose-400">{err}</div>;
  }
  if (!view) {
    return <div className="text-sm text-slate-400">Loading tournament...</div>;
  }

  const { tournament, matches, standings } = view;

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase text-cyan-400">
              <span>{tournament.game}</span>
              <span>•</span>
              <span>{tournament.format.replace("_", " ")}</span>
            </div>
            <h1 className="mt-1 text-3xl font-extrabold text-white">{tournament.title}</h1>
            <p className="mt-1 text-sm text-slate-400">
              {tournament.registered_teams.length}/{tournament.max_teams} teams • Team Size:{" "}
              {tournament.team_size} • Prize Pool: ₹{(tournament.prize_pool / 100).toFixed(0)}
            </p>
          </div>
          <div className="flex items-center gap-2 rounded-full border border-slate-700 bg-slate-950 px-3 py-1 text-xs">
            <Radio className={`h-3.5 w-3.5 ${connected ? "text-emerald-400" : "text-slate-500"}`} />
            <span>{connected ? "Live Sync" : tournament.status.replace("_", " ")}</span>
          </div>
        </div>

        {tournament.rules && (
          <p className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs text-slate-300">
            {tournament.rules}
          </p>
        )}

        {user && tournament.status === "registration_open" && myTeams.length > 0 && (
          <div className="flex flex-wrap items-center gap-3 pt-2">
            <select
              value={selectedTeamId}
              onChange={(e) => setSelectedTeamId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              {myTeams.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} ({t.game})
                </option>
              ))}
            </select>
            <button
              onClick={handleRegister}
              className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
            >
              Register Team
            </button>
          </div>
        )}

        {msg && <p className="text-sm text-emerald-300">{msg}</p>}
        {err && <p className="text-sm text-rose-300">{err}</p>}
      </div>

      <VisualBracket format={tournament.format} matches={matches} standings={standings} />
    </div>
  );
}
