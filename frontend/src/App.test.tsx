import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";

describe("ArenaOS App Shell", () => {
  it("renders landing hero and navigation links", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({ items: [] }),
      }),
    );

    render(<App />);
    expect(await screen.findByText(/Real-Time Esports Tournament OS/i)).toBeInTheDocument();
    expect(screen.getByText(/Featured Tournaments/i)).toBeInTheDocument();
    expect(screen.getByText(/Top Elo Leaderboard/i)).toBeInTheDocument();
  });
});
