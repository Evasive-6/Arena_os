"""Comprehensive unit tests for bracket generation (sizes 2..32) and advancement."""

import pytest
from httpx import ASGITransport, AsyncClient

from models.common import MatchStatus, TournamentFormat
from services.bracket import (
    SeededTeam,
    advance_match_result,
    compute_round_robin_standings,
    generate_bracket,
    withdraw_team,
)
from services.bracket_app import app as bracket_app


def _make_teams(n: int) -> list[SeededTeam]:
    return [
        SeededTeam(team_id=f"team-{i:02d}", name=f"Team {i}", rating=2000 - i * 25)
        for i in range(1, n + 1)
    ]


@pytest.mark.parametrize("n", list(range(2, 33)))
def test_single_elimination_all_sizes_2_to_32(n: int) -> None:
    teams = _make_teams(n)
    res = generate_bracket("t1", TournamentFormat.SINGLE_ELIM, teams)

    # Simulate tournament to completion (always picking team_a as winner)
    matches = res.matches
    while True:
        ready = [m for m in matches if m.status == MatchStatus.READY]
        if not ready:
            break
        for m in ready:
            advance_match_result(matches, m.id, 13, 7, winner_id=m.team_a_id)

    assert all(m.status == MatchStatus.COMPLETED for m in matches)
    final_match = max(matches, key=lambda m: m.round)
    assert final_match.winner_id == "team-01"


@pytest.mark.parametrize("n", list(range(2, 33)))
def test_double_elimination_all_sizes_2_to_32(n: int) -> None:
    teams = _make_teams(n)
    res = generate_bracket("t2", TournamentFormat.DOUBLE_ELIM, teams)

    matches = res.matches
    while True:
        ready = [m for m in matches if m.status == MatchStatus.READY]
        if not ready:
            break
        for m in ready:
            advance_match_result(matches, m.id, 2, 0, winner_id=m.team_a_id)

    gf = next(m for m in matches if m.bracket_section == "grand_final")
    assert gf.status == MatchStatus.COMPLETED
    assert gf.winner_id is not None


@pytest.mark.parametrize("n", list(range(2, 33)))
def test_round_robin_all_sizes_2_to_32(n: int) -> None:
    teams = _make_teams(n)
    res = generate_bracket("t3", TournamentFormat.ROUND_ROBIN, teams)
    expected_matches = n * (n - 1) // 2
    assert len(res.matches) == expected_matches

    pairs = {frozenset((m.team_a_id, m.team_b_id)) for m in res.matches}
    assert len(pairs) == expected_matches


def test_double_elim_grand_final_reset() -> None:
    teams = _make_teams(4)
    res = generate_bracket("t-gf", TournamentFormat.DOUBLE_ELIM, teams)
    matches = res.matches

    # Play until GF1 is ready
    while True:
        gf = next(m for m in matches if m.bracket_section == "grand_final")
        if gf.status == MatchStatus.READY:
            break
        ready = [
            m for m in matches
            if m.status == MatchStatus.READY and m.bracket_section != "grand_final"
        ]
        assert ready, "Expected ready matches before GF"
        for m in ready:
            advance_match_result(matches, m.id, 2, 1, winner_id=m.team_a_id)

    gf = next(m for m in matches if m.bracket_section == "grand_final")
    gf_reset = next(m for m in matches if m.bracket_section == "grand_final_reset")

    # LB winner (team_b) wins GF1 -> triggers reset
    advance_match_result(matches, gf.id, 1, 2, winner_id=gf.team_b_id)
    assert gf_reset.status == MatchStatus.READY
    assert gf_reset.team_a_id == gf.team_a_id
    assert gf_reset.team_b_id == gf.team_b_id


def test_round_robin_standings_tiebreaker_head_to_head() -> None:
    teams = _make_teams(3)
    res = generate_bracket("t-rr", TournamentFormat.ROUND_ROBIN, teams)
    matches = res.matches

    # team-01 beats team-02 (13-10), team-02 beats team-03 (13-5), team-03 beats team-01 (13-12)
    for m in matches:
        pair = {m.team_a_id, m.team_b_id}
        if pair == {"team-01", "team-02"}:
            winner = "team-01"
            sa, sb = (13, 10) if m.team_a_id == "team-01" else (10, 13)
        elif pair == {"team-02", "team-03"}:
            winner = "team-02"
            sa, sb = (13, 5) if m.team_a_id == "team-02" else (5, 13)
        else:
            winner = "team-03"
            sa, sb = (13, 12) if m.team_a_id == "team-03" else (12, 13)
        advance_match_result(matches, m.id, sa, sb, winner_id=winner)

    standings = compute_round_robin_standings(matches, teams)
    # All have 3 points; team-02 has +5 diff, team-01 has +2 diff, team-03 has -7 diff
    assert [s.team_id for s in standings] == ["team-02", "team-01", "team-03"]


def test_withdraw_team_awards_forfeit_and_advances_opponent() -> None:
    teams = _make_teams(4)
    res = generate_bracket("t-wd", TournamentFormat.SINGLE_ELIM, teams)
    matches = res.matches

    r1_m1 = next(m for m in matches if m.round == 1 and m.position == 1)
    withdrawn = r1_m1.team_a_id
    expected_advancer = r1_m1.team_b_id
    assert withdrawn and expected_advancer

    withdraw_team(matches, withdrawn)
    assert r1_m1.status == MatchStatus.COMPLETED
    assert r1_m1.winner_id == expected_advancer

    final = next(m for m in matches if m.round == 2)
    assert expected_advancer in (final.team_a_id, final.team_b_id)


async def test_bracket_microservice_generate_endpoint() -> None:
    transport = ASGITransport(app=bracket_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/brackets/generate",
            json={
                "tournament_id": "t-api",
                "format": "single_elim",
                "teams": [t.model_dump() for t in _make_teams(5)],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_rounds"] == 3
        assert len(data["matches"]) == 7
