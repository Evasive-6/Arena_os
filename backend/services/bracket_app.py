"""Standalone FastAPI microservice for bracket generation and Elo calculation."""

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel

from services.bracket import (
    BracketGenerationRequest,
    BracketGenerationResponse,
    BracketMatch,
    RoundRobinStanding,
    SeededTeam,
    advance_match_result,
    compute_round_robin_standings,
    generate_bracket,
    withdraw_team,
)
from services.ratings import EloUpdateResult, calculate_elo_update


class AdvanceRequest(BaseModel):
    matches: list[BracketMatch]
    match_id: str
    score_a: int
    score_b: int
    winner_id: str | None = None


class WithdrawRequest(BaseModel):
    matches: list[BracketMatch]
    team_id: str


class StandingsRequest(BaseModel):
    matches: list[BracketMatch]
    teams: list[SeededTeam]


class EloRequest(BaseModel):
    rating_a: int
    rating_b: int
    score_a: int
    score_b: int
    k_factor: int = 32


app = FastAPI(title="ArenaOS Bracket & Rating Service", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "bracket-service"}


@app.post("/brackets/generate", response_model=BracketGenerationResponse)
async def generate_endpoint(payload: BracketGenerationRequest) -> BracketGenerationResponse:
    try:
        return generate_bracket(payload.tournament_id, payload.format, payload.teams)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.post("/brackets/advance", response_model=list[BracketMatch])
async def advance_endpoint(payload: AdvanceRequest) -> list[BracketMatch]:
    try:
        return advance_match_result(
            payload.matches,
            payload.match_id,
            payload.score_a,
            payload.score_b,
            payload.winner_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.post("/brackets/withdraw", response_model=list[BracketMatch])
async def withdraw_endpoint(payload: WithdrawRequest) -> list[BracketMatch]:
    return withdraw_team(payload.matches, payload.team_id)


@app.post("/brackets/standings", response_model=list[RoundRobinStanding])
async def standings_endpoint(payload: StandingsRequest) -> list[RoundRobinStanding]:
    return compute_round_robin_standings(payload.matches, payload.teams)


@app.post("/ratings/calculate", response_model=EloUpdateResult)
async def calculate_elo_endpoint(payload: EloRequest) -> EloUpdateResult:
    return calculate_elo_update(
        payload.rating_a,
        payload.rating_b,
        payload.score_a,
        payload.score_b,
        payload.k_factor,
    )
