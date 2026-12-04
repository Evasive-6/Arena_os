"""Team management business logic."""

import uuid
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from models.common import InviteStatus, utc_now
from schemas.team import (
    TeamCreateRequest,
    TeamInviteItem,
    TeamInviteRequest,
    TeamPublic,
    TeamUpdateRequest,
)


def _to_team_public(doc: dict[str, Any]) -> TeamPublic:
    return TeamPublic(
        id=doc["id"],
        name=doc["name"],
        game=doc["game"],
        captain_id=doc["captain_id"],
        members=list(doc.get("members", [])),
        invites=[
            TeamInviteItem(user_id=inv["user_id"], status=InviteStatus(inv["status"]))
            for inv in doc.get("invites", [])
        ],
        rating=int(doc.get("rating", 1000)),
        created_at=doc["created_at"],
    )


async def _ensure_not_in_game_team(
    db: AsyncIOMotorDatabase,
    user_id: str,
    game: str,
) -> None:
    existing = await db.teams.find_one({"game": game, "members": user_id})
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User is already a member of a team for {game}.",
        )


async def create_team(
    db: AsyncIOMotorDatabase,
    captain_id: str,
    payload: TeamCreateRequest,
) -> TeamPublic:
    """Create a new team with the current user as captain."""
    game = payload.game.lower().strip()
    name = payload.name.strip()

    await _ensure_not_in_game_team(db, captain_id, game)

    if await db.teams.find_one({"name": name}) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A team with this name already exists.",
        )

    team_doc = {
        "id": str(uuid.uuid4()),
        "name": name,
        "game": game,
        "captain_id": captain_id,
        "members": [captain_id],
        "invites": [],
        "rating": 1000,
        "created_at": utc_now(),
    }
    try:
        await db.teams.insert_one(team_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A team with this name already exists.",
        ) from exc

    return _to_team_public(team_doc)


async def get_team(db: AsyncIOMotorDatabase, team_id: str) -> TeamPublic:
    """Fetch a team by ID."""
    doc = await db.teams.find_one({"id": team_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")
    return _to_team_public(doc)


async def list_my_teams(db: AsyncIOMotorDatabase, user_id: str) -> list[TeamPublic]:
    """List all teams where the user is a member."""
    docs = await db.teams.find({"members": user_id}).to_list(length=50)
    return [_to_team_public(d) for d in docs]


async def update_team(
    db: AsyncIOMotorDatabase,
    team_id: str,
    actor_id: str,
    payload: TeamUpdateRequest,
) -> TeamPublic:
    """Update team details (captain only)."""
    doc = await db.teams.find_one({"id": team_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")
    if doc["captain_id"] != actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the team captain can update this team.",
        )

    updates: dict[str, Any] = {}
    if payload.name is not None:
        new_name = payload.name.strip()
        conflict = await db.teams.find_one({"name": new_name})
        if conflict is not None and conflict["id"] != team_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A team with this name already exists.",
            )
        updates["name"] = new_name

    if updates:
        await db.teams.update_one({"id": team_id}, {"$set": updates})
    return await get_team(db, team_id)


async def invite_member(
    db: AsyncIOMotorDatabase,
    team_id: str,
    actor_id: str,
    payload: TeamInviteRequest,
) -> TeamPublic:
    """Invite a player by email or username to join the team (captain only)."""
    doc = await db.teams.find_one({"id": team_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")
    if doc["captain_id"] != actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the team captain can send invites.",
        )

    identifier = payload.email_or_name.strip()
    target_user = await db.users.find_one(
        {"$or": [{"email": identifier.lower()}, {"name": identifier}]}
    )
    if target_user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target user not found.")

    target_id = target_user["id"]
    if target_id in doc.get("members", []):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this team.",
        )

    invites: list[dict[str, str]] = list(doc.get("invites", []))
    for inv in invites:
        if inv["user_id"] == target_id and inv["status"] == InviteStatus.PENDING.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An invite is already pending for this user.",
            )

    invites = [inv for inv in invites if inv["user_id"] != target_id]
    invites.append({"user_id": target_id, "status": InviteStatus.PENDING.value})
    await db.teams.update_one({"id": team_id}, {"$set": {"invites": invites}})
    return await get_team(db, team_id)


async def accept_invite(
    db: AsyncIOMotorDatabase,
    team_id: str,
    target_user_id: str,
    actor_id: str,
) -> TeamPublic:
    """Accept a pending team invite for target_user_id."""
    if actor_id != target_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only accept your own team invites.",
        )

    doc = await db.teams.find_one({"id": team_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")

    await _ensure_not_in_game_team(db, target_user_id, doc["game"])

    invites: list[dict[str, str]] = list(doc.get("invites", []))
    found = False
    for inv in invites:
        if inv["user_id"] == target_user_id and inv["status"] == InviteStatus.PENDING.value:
            inv["status"] = InviteStatus.ACCEPTED.value
            found = True
            break

    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pending invite found for this user.",
        )

    members = list(doc.get("members", []))
    if target_user_id not in members:
        members.append(target_user_id)

    await db.teams.update_one(
        {"id": team_id},
        {"$set": {"invites": invites, "members": members}},
    )
    return await get_team(db, team_id)


async def remove_member(
    db: AsyncIOMotorDatabase,
    team_id: str,
    target_user_id: str,
    actor_id: str,
) -> TeamPublic:
    """Remove a member from a team (captain can remove others; member can leave)."""
    doc = await db.teams.find_one({"id": team_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")

    is_captain = doc["captain_id"] == actor_id
    if not is_captain and actor_id != target_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the captain can remove another member.",
        )
    if target_user_id == doc["captain_id"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Captain cannot be removed from their own team.",
        )
    if target_user_id not in doc.get("members", []):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not a member of this team.",
        )

    members = [m for m in doc["members"] if m != target_user_id]
    await db.teams.update_one({"id": team_id}, {"$set": {"members": members}})
    return await get_team(db, team_id)
