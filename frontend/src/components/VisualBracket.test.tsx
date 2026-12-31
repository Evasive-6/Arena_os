import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { VisualBracket } from "./VisualBracket";
import { MatchPublic } from "../api/client";

const sampleMatch: MatchPublic = {
  id: "match-1",
  tournament_id: "t-1",
  round: 1,
  position: 1,
  bracket_section: "winners",
  team_a_id: "team-alpha",
  team_b_id: "team-beta",
  score_a: 13,
  score_b: 9,
  status: "completed",
  winner_id: "team-alpha",
  version: 2,
};

describe("VisualBracket", () => {
  it("renders single elimination bracket", () => {
    render(
      <MemoryRouter>
        <VisualBracket format="single_elim" matches={[sampleMatch]} />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Single Elimination Bracket/i)).toBeInTheDocument();
    expect(screen.getByText(/team-alp/i)).toBeInTheDocument();
  });

  it("renders double elimination sections", () => {
    render(
      <MemoryRouter>
        <VisualBracket
          format="double_elim"
          matches={[
            sampleMatch,
            { ...sampleMatch, id: "m-lb", bracket_section: "losers" },
            { ...sampleMatch, id: "m-gf", bracket_section: "grand_final" },
          ]}
        />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Winners Bracket/i)).toBeInTheDocument();
    expect(screen.getByText(/Losers Bracket/i)).toBeInTheDocument();
    expect(screen.getByText(/Grand Final/i)).toBeInTheDocument();
  });

  it("renders round robin standings table", () => {
    render(
      <MemoryRouter>
        <VisualBracket
          format="round_robin"
          matches={[{ ...sampleMatch, bracket_section: "round_robin" }]}
          standings={[
            {
              team_id: "team-alpha",
              played: 1,
              wins: 1,
              draws: 0,
              losses: 0,
              points: 3,
              score_for: 13,
              score_against: 9,
              score_diff: 4,
            },
          ]}
        />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Round Robin Schedule/i)).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });
});
