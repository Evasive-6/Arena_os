import http from "k6/http";
import ws from "k6/ws";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "15s", target: 50 },
    { duration: "30s", target: 200 },
    { duration: "15s", target: 0 },
  ],
  thresholds: {
    http_req_duration: ["p(95)<300"],
    http_req_failed: ["rate<0.01"],
  },
};

const BASE_URL = __ENV.API_URL || "http://localhost:8000";
const WS_URL = __ENV.WS_URL || "ws://localhost:8000";

export default function () {
  const healthRes = http.get(`${BASE_URL}/health`);
  check(healthRes, { "health status is 200": (r) => r.status === 200 });

  const tourneyRes = http.get(`${BASE_URL}/tournaments?limit=20`);
  check(tourneyRes, { "tournaments status is 200": (r) => r.status === 200 });

  const lbRes = http.get(`${BASE_URL}/leaderboard?limit=20`);
  check(lbRes, { "leaderboard status is 200": (r) => r.status === 200 });

  // Optional WebSocket connection check when WS_TOKEN and TOURNAMENT_ID are provided
  if (__ENV.WS_TOKEN && __ENV.TOURNAMENT_ID) {
    const url = `${WS_URL}/ws/tournaments/${__ENV.TOURNAMENT_ID}?token=${__ENV.WS_TOKEN}`;
    const res = ws.connect(url, {}, function (socket) {
      socket.on("open", () => {
        socket.send("ping");
      });
      socket.setTimeout(() => {
        socket.close();
      }, 1000);
    });
    check(res, { "ws connected": (r) => r && r.status === 101 });
  }

  sleep(1);
}
