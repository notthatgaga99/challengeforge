"""Server sessions. Callers see a token; the database stores only its hash."""

from __future__ import annotations

import secrets
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from challengeforge.domain.models import User
from challengeforge.identity.passwords import hash_token
from challengeforge.persistence.mapping import user_to_domain, utcnow
from challengeforge.persistence.models import SessionRow, UserRow


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def issue(self, user_id: UUID, *, days: int) -> str:
        token = secrets.token_urlsafe(32)
        now = utcnow()
        self.session.add(
            SessionRow(
                id=uuid4(),
                user_id=user_id,
                token_hash=hash_token(token),
                expires_at=now + timedelta(days=days),
                created_at=now,
            )
        )
        await self.session.flush()
        return token

    async def user_for_token(self, token: str) -> User | None:
        if not token:
            return None
        now = utcnow()
        result = await self.session.execute(
            select(UserRow)
            .join(SessionRow, SessionRow.user_id == UserRow.id)
            .where(
                SessionRow.token_hash == hash_token(token),
                SessionRow.expires_at > now,
            )
        )
        row = result.scalar_one_or_none()
        return user_to_domain(row) if row else None

    async def revoke(self, token: str) -> None:
        if not token:
            return
        await self.session.execute(
            delete(SessionRow).where(SessionRow.token_hash == hash_token(token))
        )
