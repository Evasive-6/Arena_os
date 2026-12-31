import { useEffect, useRef, useState } from "react";
import { apiFetch, BracketViewResponse, getStoredTokens, WS_BASE } from "../api/client";

export function useTournamentWs(
  tournamentId: string | undefined,
  onResync: (data: BracketViewResponse) => void,
  onUpdate: () => void,
) {
  const [connected, setConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!tournamentId) return;
    const { accessToken } = getStoredTokens();
    if (!accessToken) return;

    let closedByUser = false;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let attempt = 0;

    async function connect() {
      if (closedByUser || !tournamentId) return;
      try {
        const { ws_token } = await apiFetch<{ ws_token: string }>(
          `/ws/token?tournament_id=${tournamentId}`,
          { method: "POST" },
        );
        const ws = new WebSocket(`${WS_BASE}/ws/tournaments/${tournamentId}?token=${ws_token}`);
        wsRef.current = ws;

        ws.onopen = () => {
          attempt = 0;
          setConnected(true);
        };

        ws.onmessage = (evt) => {
          try {
            const msg = JSON.parse(evt.data);
            if (msg.event === "resync" && msg.payload) {
              onResync(msg.payload as BracketViewResponse);
            } else if (
              msg.event === "match_updated" ||
              msg.event === "bracket_updated" ||
              msg.event === "tournament_status_changed"
            ) {
              onUpdate();
            } else if (msg.event === "ping") {
              ws.send("ping");
            }
          } catch {
            // ignore malformed frame
          }
        };

        ws.onclose = () => {
          setConnected(false);
          if (!closedByUser) {
            const delay = Math.min(10000, 1000 * 2 ** attempt);
            attempt += 1;
            retryTimer = setTimeout(connect, delay);
          }
        };
      } catch {
        setConnected(false);
      }
    }

    connect();

    return () => {
      closedByUser = true;
      if (retryTimer) clearTimeout(retryTimer);
      wsRef.current?.close();
    };
  }, [tournamentId]);

  return { connected };
}
