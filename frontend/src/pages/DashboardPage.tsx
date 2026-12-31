import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, Check, Users } from "lucide-react";
import { apiFetch, NotificationPublic, RatingHistoryItem, TeamPublic } from "../api/client";
import { RatingChart } from "../components/RatingChart";
import { useAuth } from "../context/AuthContext";

export function DashboardPage() {
  const { user } = useAuth();
  const [teams, setTeams] = useState<TeamPublic[]>([]);
  const [history, setHistory] = useState<RatingHistoryItem[]>([]);
  const [notifications, setNotifications] = useState<NotificationPublic[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!user) return;
    Promise.all([
      apiFetch<TeamPublic[]>("/teams/me").catch(() => []),
      apiFetch<RatingHistoryItem[]>(`/users/${user.id}/rating-history`).catch(() => []),
      apiFetch<NotificationPublic[]>("/notifications/me").catch(() => []),
    ])
      .then(([t, h, n]) => {
        setTeams(t);
        setHistory(h);
        setNotifications(n);
      })
      .finally(() => setLoading(false));
  }, [user]);

  const markRead = async (id: string) => {
    await apiFetch(`/notifications/${id}/read`, { method: "POST" });
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, read: true } : n)));
  };

  if (!user) {
    return <p className="text-sm text-slate-400">Please sign in to view your dashboard.</p>;
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Welcome back, {user.name}</h1>
          <p className="text-sm text-slate-400">
            Role: <span className="capitalize text-cyan-400">{user.role}</span> • Current Elo:{" "}
            <span className="font-semibold text-white">{user.rating}</span>
          </p>
        </div>
        <Link
          to="/tournaments"
          className="rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
        >
          Find a Tournament
        </Link>
      </div>

      {loading ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
          Loading dashboard...
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2 space-y-6">
            <RatingChart history={history} />

            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-lg font-bold text-white">
                  <Users className="h-5 w-5 text-cyan-400" />
                  My Teams
                </h2>
                <Link to="/teams" className="text-xs text-cyan-400 hover:underline">
                  Manage Teams
                </Link>
              </div>
              {teams.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-5 text-sm text-slate-400">
                  You are not in any team yet.
                </div>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  {teams.map((t) => (
                    <div
                      key={t.id}
                      className="rounded-xl border border-slate-800 bg-slate-900/70 p-4"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-white">{t.name}</span>
                        <span className="rounded bg-slate-800 px-2 py-0.5 text-xs uppercase text-cyan-300">
                          {t.game}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-400">
                        {t.members.length} members • {t.rating} Elo
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>

          <section className="space-y-3">
            <h2 className="flex items-center gap-2 text-lg font-bold text-white">
              <Bell className="h-5 w-5 text-violet-400" />
              Notifications
            </h2>
            <div className="rounded-xl border border-slate-800 bg-slate-900/70 divide-y divide-slate-800">
              {notifications.length === 0 ? (
                <p className="p-4 text-sm text-slate-400">No notifications yet.</p>
              ) : (
                notifications.map((n) => (
                  <div key={n.id} className="p-3.5 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-cyan-300 uppercase">{n.type}</span>
                      {!n.read && (
                        <button
                          onClick={() => markRead(n.id)}
                          className="inline-flex items-center gap-1 text-slate-400 hover:text-white"
                        >
                          <Check className="h-3 w-3" /> Read
                        </button>
                      )}
                    </div>
                    <p className={n.read ? "text-slate-500" : "text-slate-200"}>{n.message}</p>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
