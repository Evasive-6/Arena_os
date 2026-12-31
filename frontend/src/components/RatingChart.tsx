import { RatingHistoryItem } from "../api/client";

export function RatingChart({ history }: { history: RatingHistoryItem[] }) {
  if (history.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-sm text-slate-400">
        Play a confirmed match to unlock your Elo progression chart.
      </div>
    );
  }

  const width = 480;
  const height = 160;
  const pad = 20;
  const ratings = history.map((h) => h.new_rating);
  const minR = Math.min(...ratings, 950);
  const maxR = Math.max(...ratings, 1050);
  const span = Math.max(1, maxR - minR);

  const points = history
    .map((h, i) => {
      const x =
        history.length === 1
          ? width / 2
          : pad + (i / (history.length - 1)) * (width - pad * 2);
      const y = height - pad - ((h.new_rating - minR) / span) * (height - pad * 2);
      return `${x},${y}`;
    })
    .join(" ");

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
        <span>Elo Rating History</span>
        <span className="font-semibold text-cyan-400">
          Latest: {history[history.length - 1].new_rating}
        </span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-36">
        <polyline
          fill="none"
          stroke="#22d3ee"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
          points={points}
        />
      </svg>
    </div>
  );
}
