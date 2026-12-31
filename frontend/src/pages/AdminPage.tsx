import { useEffect, useState } from "react";
import { apiFetch, AuditLogPublic, UserPublic } from "../api/client";

export function AdminPage() {
  const [users, setUsers] = useState<UserPublic[]>([]);
  const [logs, setLogs] = useState<AuditLogPublic[]>([]);
  const [refundId, setRefundId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => {
    const [u, l] = await Promise.all([
      apiFetch<UserPublic[]>("/admin/users"),
      apiFetch<AuditLogPublic[]>("/admin/audit-log"),
    ]);
    setUsers(u);
    setLogs(l);
  };

  useEffect(() => {
    load().catch(() => undefined);
  }, []);

  const handleRefund = async () => {
    if (!refundId) return;
    await apiFetch("/admin/refunds", {
      method: "POST",
      body: JSON.stringify({ payment_id: refundId, reason: "Admin refund" }),
    });
    setRefundId("");
    setMsg("Payment refunded.");
    await load();
  };

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold text-white">Admin Panel</h1>
      {msg && <div className="text-sm text-emerald-300">{msg}</div>}

      <div className="flex gap-2">
        <input
          type="text"
          placeholder="Payment ID to refund"
          value={refundId}
          onChange={(e) => setRefundId(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <button
          onClick={handleRefund}
          className="rounded-lg bg-rose-500 px-4 py-2 text-sm font-semibold text-white"
        >
          Issue Refund
        </button>
      </div>

      <section className="space-y-3">
        <h2 className="text-lg font-bold text-white">Users ({users.length})</h2>
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900/70">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Email</th>
                <th className="px-4 py-2.5">Role</th>
                <th className="px-4 py-2.5">Rating</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="px-4 py-2 text-white">{u.name}</td>
                  <td className="px-4 py-2 text-slate-400">{u.email}</td>
                  <td className="px-4 py-2 text-cyan-300 uppercase">{u.role}</td>
                  <td className="px-4 py-2">{u.rating}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold text-white">Audit Log</h2>
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 divide-y divide-slate-800 text-xs">
          {logs.map((l) => (
            <div key={l.id} className="p-3 flex justify-between">
              <span>
                <strong className="text-cyan-300">{l.action}</strong> on {l.entity} ({l.entity_id.slice(0, 8)})
              </span>
              <span className="text-slate-500">{new Date(l.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
