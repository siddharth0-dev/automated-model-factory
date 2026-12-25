import secrets
from dataclasses import dataclass

from fastapi import Header, HTTPException

from amf.config import get_settings
from amf.models import User


@dataclass(frozen=True)
class Actor:
    user: User


async def get_actor(
    x_actor_subject: str | None = Header(default=None, alias="X-Actor-Subject"),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> Actor:
    """Development identity adapter or exact-bearer production adapter."""
    settings = get_settings()
    if settings.auth_mode.lower() == "production":
        if not settings.api_bearer_token:
            raise HTTPException(
                status_code=500,
                detail="Production bearer authentication is not configured",
            )
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Bearer authorization is required")
        supplied = authorization.removeprefix("Bearer ").strip()
        if len(supplied) < 16 or not secrets.compare_digest(
            supplied,
            settings.api_bearer_token,
        ):
            raise HTTPException(status_code=401, detail="Bearer token is invalid")
        return Actor(user=User(external_subject=settings.api_bearer_subject))

    if not x_actor_subject or len(x_actor_subject.strip()) > 255:
        raise HTTPException(status_code=401, detail="X-Actor-Subject is required")

    return Actor(user=User(external_subject=x_actor_subject.strip()))
