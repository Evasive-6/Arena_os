"""Pure bracket generation, advancement, standings, and forfeit propagation."""

import math
import uuid

from models.common import MatchStatus, TournamentFormat
from services.bracket.types import (
    BracketGenerationResponse,
    BracketMatch,
    RoundRobinStanding,
    SeededTeam,
)


def _next_power_of_two(n: int) -> int:
    return 1 << (n - 1).bit_length()


def standard_seed_order(bracket_size: int) -> list[int]:
    """Return 1-indexed seed positions ordered so 1 meets 2 only in the final."""
    order = [1, 2]
    while len(order) < bracket_size:
        next_size = len(order) * 2 + 1
        expanded: list[int] = []
        for seed in order:
            expanded.append(seed)
            expanded.append(next_size - seed)
        order = expanded
    return order


def _sort_teams_by_rating(teams: list[SeededTeam]) -> list[SeededTeam]:
    return sorted(teams, key=lambda t: (-t.rating, t.team_id))


def _refresh_match_status(match: BracketMatch) -> None:
    if match.status in (MatchStatus.COMPLETED, MatchStatus.DISPUTED, MatchStatus.IN_PROGRESS):
        return
    if match.team_a_id and match.team_b_id:
        match.status = MatchStatus.READY
    else:
        match.status = MatchStatus.PENDING


def _place_team_in_slot(
    matches_by_id: dict[str, BracketMatch],
    target_id: str | None,
    slot: str | None,
    team_id: str | None,
) -> None:
    if not target_id or not team_id:
        return
    target = matches_by_id[target_id]
    if slot == "a":
        target.team_a_id = team_id
    elif slot == "b":
        target.team_b_id = team_id
    _refresh_match_status(target)


def _build_single_elim_tree(
    tournament_id: str,
    teams: list[SeededTeam],
    section: str = "winners",
) -> tuple[list[BracketMatch], int]:
    """Build a single-elimination tree and return (matches, total_rounds)."""
    sorted_teams = _sort_teams_by_rating(teams)
    n = len(sorted_teams)
    p = _next_power_of_two(n)
    total_rounds = int(math.log2(p))
    seed_positions = standard_seed_order(p)

    # Map 1-based seed -> team_id or None (bye)
    seed_to_team: dict[int, str | None] = {
        idx + 1: (sorted_teams[idx].team_id if idx < n else None)
        for idx in range(p)
    }

    rounds_matches: list[list[BracketMatch]] = []
    for r in range(1, total_rounds + 1):
        count = p // (2**r)
        layer = [
            BracketMatch(
                id=str(uuid.uuid4()),
                tournament_id=tournament_id,
                round=r,
                position=pos + 1,
                bracket_section=section,
            )
            for pos in range(count)
        ]
        rounds_matches.append(layer)

    # Link next_match_id
    for r_idx in range(total_rounds - 1):
        curr_layer = rounds_matches[r_idx]
        next_layer = rounds_matches[r_idx + 1]
        for pos_idx, match in enumerate(curr_layer):
            parent = next_layer[pos_idx // 2]
            match.next_match_id = parent.id
            match.next_match_slot = "a" if pos_idx % 2 == 0 else "b"

    # Populate Round 1
    first_round = rounds_matches[0]
    for pos_idx, match in enumerate(first_round):
        seed_a = seed_positions[pos_idx * 2]
        seed_b = seed_positions[pos_idx * 2 + 1]
        match.team_a_id = seed_to_team[seed_a]
        match.team_b_id = seed_to_team[seed_b]

        if match.team_a_id and match.team_b_id:
            match.status = MatchStatus.READY
        elif match.team_a_id or match.team_b_id:
            # Bye match: auto-advance the present team
            winner = match.team_a_id or match.team_b_id
            match.is_bye = True
            match.winner_id = winner
            match.status = MatchStatus.COMPLETED

    all_matches = [m for layer in rounds_matches for m in layer]
    matches_by_id = {m.id: m for m in all_matches}

    # Propagate Round 1 bye winners to Round 2
    for m in first_round:
        if m.is_bye and m.winner_id:
            _place_team_in_slot(matches_by_id, m.next_match_id, m.next_match_slot, m.winner_id)

    return all_matches, total_rounds


def generate_single_elimination(
    tournament_id: str,
    teams: list[SeededTeam],
) -> BracketGenerationResponse:
    """Generate a rating-seeded single elimination bracket with top-seed byes."""
    if len(teams) < 2:
        raise ValueError("At least 2 teams are required to generate a bracket.")
    matches, total_rounds = _build_single_elim_tree(tournament_id, teams)
    return BracketGenerationResponse(
        tournament_id=tournament_id,
        format=TournamentFormat.SINGLE_ELIM,
        total_rounds=total_rounds,
        matches=matches,
    )


def generate_double_elimination(
    tournament_id: str,
    teams: list[SeededTeam],
) -> BracketGenerationResponse:
    """Generate winners bracket, losers bracket, grand final, and reset match."""
    if len(teams) < 2:
        raise ValueError("At least 2 teams are required to generate a bracket.")

    wb_matches, wb_rounds = _build_single_elim_tree(tournament_id, teams, section="winners")
    wb_by_round: dict[int, list[BracketMatch]] = {}
    for m in wb_matches:
        wb_by_round.setdefault(m.round, []).append(m)

    # Special case: 2 teams -> WB Final + LB Final (skipped/1-match) + GF + GF Reset
    if wb_rounds == 1:
        wb_final = wb_by_round[1][0]
        gf = BracketMatch(
            id=str(uuid.uuid4()),
            tournament_id=tournament_id,
            round=2,
            position=1,
            bracket_section="grand_final",
            status=MatchStatus.PENDING,
        )
        gf_reset = BracketMatch(
            id=str(uuid.uuid4()),
            tournament_id=tournament_id,
            round=3,
            position=1,
            bracket_section="grand_final_reset",
            status=MatchStatus.PENDING,
        )
        wb_final.next_match_id = gf.id
        wb_final.next_match_slot = "a"
        wb_final.loser_next_match_id = gf.id
        wb_final.loser_next_match_slot = "b"
        gf.next_match_id = gf_reset.id
        gf.next_match_slot = "a"
        return BracketGenerationResponse(
            tournament_id=tournament_id,
            format=TournamentFormat.DOUBLE_ELIM,
            total_rounds=3,
            matches=[wb_final, gf, gf_reset],
        )

    # Build Losers Bracket for wb_rounds >= 2:
    # Total LB rounds = 2 * (wb_rounds - 1)
    lb_rounds_count = 2 * (wb_rounds - 1)
    lb_by_round: dict[int, list[BracketMatch]] = {}

    for lb_r in range(1, lb_rounds_count + 1):
        # Round 1 & 2 have len(wb_by_round[1]) // 2 matches, halving every 2 LB rounds
        halvings = (lb_r - 1) // 2
        count = max(1, (len(wb_by_round[1]) // 2) >> halvings)
        lb_by_round[lb_r] = [
            BracketMatch(
                id=str(uuid.uuid4()),
                tournament_id=tournament_id,
                round=lb_r,
                position=pos + 1,
                bracket_section="losers",
            )
            for pos in range(count)
        ]

    # Link LB internal next_match_id
    for lb_r in range(1, lb_rounds_count):
        curr = lb_by_round[lb_r]
        nxt = lb_by_round[lb_r + 1]
        if len(curr) == len(nxt):
            # Minor -> Major (drop-down round): each match feeds slot "a" of same position
            for idx, m in enumerate(curr):
                m.next_match_id = nxt[idx].id
                m.next_match_slot = "a"
        else:
            # Major -> Minor (reduction round): 2 matches feed 1 match
            for idx, m in enumerate(curr):
                parent = nxt[idx // 2]
                m.next_match_id = parent.id
                m.next_match_slot = "a" if idx % 2 == 0 else "b"

    # Link WB losers into LB
    # WB R1 losers -> LB R1 (2-to-1)
    for idx, wb_m in enumerate(wb_by_round[1]):
        lb_target = lb_by_round[1][idx // 2]
        wb_m.loser_next_match_id = lb_target.id
        wb_m.loser_next_match_slot = "a" if idx % 2 == 0 else "b"

    # WB Rk (k >= 2) losers -> LB R(2*(k-1)) slot "b" (reversed order to avoid early rematches)
    for wb_r in range(2, wb_rounds + 1):
        lb_target_round = 2 * (wb_r - 1)
        wb_layer = wb_by_round[wb_r]
        lb_layer = lb_by_round[lb_target_round]
        reversed_lb = list(reversed(lb_layer))
        for idx, wb_m in enumerate(wb_layer):
            target = reversed_lb[idx]
            wb_m.loser_next_match_id = target.id
            wb_m.loser_next_match_slot = "b"

    # Grand Final & Reset
    gf = BracketMatch(
        id=str(uuid.uuid4()),
        tournament_id=tournament_id,
        round=wb_rounds + 1,
        position=1,
        bracket_section="grand_final",
    )
    gf_reset = BracketMatch(
        id=str(uuid.uuid4()),
        tournament_id=tournament_id,
        round=wb_rounds + 2,
        position=1,
        bracket_section="grand_final_reset",
    )

    wb_final = wb_by_round[wb_rounds][0]
    wb_final.next_match_id = gf.id
    wb_final.next_match_slot = "a"

    lb_final = lb_by_round[lb_rounds_count][0]
    lb_final.next_match_id = gf.id
    lb_final.next_match_slot = "b"

    gf.next_match_id = gf_reset.id
    gf.next_match_slot = "a"

    # Handle WB Round 1 byes that drop "no team" into LB Round 1:
    # If both WB feeders to an LB R1 match are byes, mark that LB R1 match as a bye too.
    # If exactly one WB feeder is a bye, the other WB R1 loser gets a bye in LB R1.
    for lb_m in lb_by_round[1]:
        feeders = [w for w in wb_by_round[1] if w.loser_next_match_id == lb_m.id]
        if all(f.is_bye for f in feeders):
            lb_m.is_bye = True
            lb_m.status = MatchStatus.COMPLETED

    lb_flat = [m for r in sorted(lb_by_round) for m in lb_by_round[r]]
    all_matches = wb_matches + lb_flat + [gf, gf_reset]
    _resolve_pending_lb_byes(all_matches, {m.id: m for m in all_matches})
    return BracketGenerationResponse(
        tournament_id=tournament_id,
        format=TournamentFormat.DOUBLE_ELIM,
        total_rounds=wb_rounds + 2,
        matches=all_matches,
    )


def generate_round_robin(
    tournament_id: str,
    teams: list[SeededTeam],
) -> BracketGenerationResponse:
    """Generate a single round-robin schedule using the circle (Berger) method."""
    if len(teams) < 2:
        raise ValueError("At least 2 teams are required to generate a bracket.")

    ordered = [t.team_id for t in _sort_teams_by_rating(teams)]
    if len(ordered) % 2 == 1:
        ordered.append("__BYE__")

    n = len(ordered)
    rounds = n - 1
    half = n // 2
    matches: list[BracketMatch] = []

    rotating = ordered[1:]
    fixed = ordered[0]

    for r in range(1, rounds + 1):
        round_teams = [fixed] + rotating
        pos = 1
        for i in range(half):
            team_a = round_teams[i]
            team_b = round_teams[n - 1 - i]
            if team_a == "__BYE__" or team_b == "__BYE__":
                continue
            matches.append(
                BracketMatch(
                    id=str(uuid.uuid4()),
                    tournament_id=tournament_id,
                    round=r,
                    position=pos,
                    bracket_section="round_robin",
                    team_a_id=team_a,
                    team_b_id=team_b,
                    status=MatchStatus.READY,
                )
            )
            pos += 1
        rotating = [rotating[-1]] + rotating[:-1]

    return BracketGenerationResponse(
        tournament_id=tournament_id,
        format=TournamentFormat.ROUND_ROBIN,
        total_rounds=rounds,
        matches=matches,
    )


def generate_bracket(
    tournament_id: str,
    fmt: TournamentFormat,
    teams: list[SeededTeam],
) -> BracketGenerationResponse:
    """Dispatch bracket generation for the requested tournament format."""
    if fmt == TournamentFormat.SINGLE_ELIM:
        return generate_single_elimination(tournament_id, teams)
    if fmt == TournamentFormat.DOUBLE_ELIM:
        return generate_double_elimination(tournament_id, teams)
    if fmt == TournamentFormat.ROUND_ROBIN:
        return generate_round_robin(tournament_id, teams)
    raise ValueError(f"Unsupported tournament format: {fmt}")


def advance_match_result(
    matches: list[BracketMatch],
    match_id: str,
    score_a: int,
    score_b: int,
    winner_id: str | None = None,
) -> list[BracketMatch]:
    """Record a match outcome and propagate winner (and loser in double-elim) forward."""
    by_id = {m.id: m for m in matches}
    match = by_id.get(match_id)
    if match is None:
        raise ValueError(f"Match {match_id} not found.")

    if winner_id is None:
        if score_a > score_b and match.team_a_id:
            winner_id = match.team_a_id
        elif score_b > score_a and match.team_b_id:
            winner_id = match.team_b_id

    match.score_a = score_a
    match.score_b = score_b
    match.winner_id = winner_id
    match.status = MatchStatus.COMPLETED
    match.version += 1

    loser_id: str | None = None
    if winner_id and match.team_a_id and match.team_b_id:
        loser_id = match.team_b_id if winner_id == match.team_a_id else match.team_a_id

    # Grand final reset logic: only activate reset if LB winner (team_b) beats WB winner (team_a)
    if match.bracket_section == "grand_final" and match.next_match_id:
        reset_match = by_id[match.next_match_id]
        if winner_id == match.team_b_id:
            reset_match.team_a_id = match.team_a_id
            reset_match.team_b_id = match.team_b_id
            reset_match.status = MatchStatus.READY
        else:
            reset_match.is_bye = True
            reset_match.winner_id = winner_id
            reset_match.status = MatchStatus.COMPLETED
        return matches

    if winner_id and match.next_match_id:
        _place_team_in_slot(by_id, match.next_match_id, match.next_match_slot, winner_id)

    if loser_id and match.loser_next_match_id:
        _place_team_in_slot(by_id, match.loser_next_match_id, match.loser_next_match_slot, loser_id)

    # Auto-advance any LB match whose only opponent came from a WB bye
    _resolve_pending_lb_byes(matches, by_id)
    return matches


def _resolve_pending_lb_byes(
    matches: list[BracketMatch],
    by_id: dict[str, BracketMatch],
) -> None:
    """Propagate empty bye slots through all Losers Bracket rounds."""
    changed = True
    while changed:
        changed = False
        for m in matches:
            if m.bracket_section != "losers" or m.status == MatchStatus.COMPLETED:
                continue

            wb_feeders = [
                w for w in matches
                if w.bracket_section == "winners" and w.loser_next_match_id == m.id
            ]
            lb_feeders = [
                lb for lb in matches
                if lb.bracket_section == "losers" and lb.next_match_id == m.id
            ]
            dead_feeders = sum(1 for w in wb_feeders if w.is_bye) + sum(
                1 for lb in lb_feeders
                if lb.status == MatchStatus.COMPLETED and lb.is_bye and lb.winner_id is None
            )
            total_feeders = len(wb_feeders) + len(lb_feeders)

            if total_feeders > 0 and dead_feeders == total_feeders:
                m.is_bye = True
                m.winner_id = None
                m.status = MatchStatus.COMPLETED
                changed = True
            elif (
                dead_feeders >= 1
                and (m.team_a_id or m.team_b_id)
                and not (m.team_a_id and m.team_b_id)
            ):
                present = m.team_a_id or m.team_b_id
                m.is_bye = True
                m.winner_id = present
                m.status = MatchStatus.COMPLETED
                _place_team_in_slot(by_id, m.next_match_id, m.next_match_slot, present)
                changed = True


def withdraw_team(matches: list[BracketMatch], team_id: str) -> list[BracketMatch]:
    """Award forfeits for any active/pending matches of a withdrawn team and propagate."""
    for m in matches:
        if m.status == MatchStatus.COMPLETED:
            continue
        if m.team_a_id == team_id or m.team_b_id == team_id:
            opponent = m.team_b_id if m.team_a_id == team_id else m.team_a_id
            if opponent:
                score_a, score_b = (0, 1) if m.team_a_id == team_id else (1, 0)
                advance_match_result(matches, m.id, score_a, score_b, winner_id=opponent)
            else:
                # Clear empty slot if opponent hasn't arrived yet
                if m.team_a_id == team_id:
                    m.team_a_id = None
                else:
                    m.team_b_id = None
                _refresh_match_status(m)
    return matches


def compute_round_robin_standings(
    matches: list[BracketMatch],
    teams: list[SeededTeam],
) -> list[RoundRobinStanding]:
    """Compute standings sorted by points, head-to-head, score difference, and rating."""
    standings: dict[str, RoundRobinStanding] = {
        t.team_id: RoundRobinStanding(team_id=t.team_id) for t in teams
    }
    ratings = {t.team_id: t.rating for t in teams}
    h2h_points: dict[tuple[str, str], int] = {}

    for m in matches:
        if m.status != MatchStatus.COMPLETED or not m.team_a_id or not m.team_b_id:
            continue
        a, b = m.team_a_id, m.team_b_id
        if a not in standings or b not in standings:
            continue

        standings[a].played += 1
        standings[b].played += 1
        standings[a].score_for += m.score_a
        standings[a].score_against += m.score_b
        standings[b].score_for += m.score_b
        standings[b].score_against += m.score_a

        if m.score_a > m.score_b or m.winner_id == a:
            standings[a].wins += 1
            standings[a].points += 3
            standings[b].losses += 1
            h2h_points[(a, b)] = h2h_points.get((a, b), 0) + 3
        elif m.score_b > m.score_a or m.winner_id == b:
            standings[b].wins += 1
            standings[b].points += 3
            standings[a].losses += 1
            h2h_points[(b, a)] = h2h_points.get((b, a), 0) + 3
        else:
            standings[a].draws += 1
            standings[b].draws += 1
            standings[a].points += 1
            standings[b].points += 1
            h2h_points[(a, b)] = h2h_points.get((a, b), 0) + 1
            h2h_points[(b, a)] = h2h_points.get((b, a), 0) + 1

    for st in standings.values():
        st.score_diff = st.score_for - st.score_against

    # Group by points to compute head-to-head points among tied teams
    by_points: dict[int, list[str]] = {}
    for tid, st in standings.items():
        by_points.setdefault(st.points, []).append(tid)

    tied_h2h: dict[str, int] = {}
    for pts_group in by_points.values():
        for tid in pts_group:
            tied_h2h[tid] = sum(h2h_points.get((tid, opp), 0) for opp in pts_group if opp != tid)

    return sorted(
        standings.values(),
        key=lambda s: (
            -s.points,
            -tied_h2h.get(s.team_id, 0),
            -s.score_diff,
            -ratings.get(s.team_id, 1000),
            s.team_id,
        ),
    )
