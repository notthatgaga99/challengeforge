from collections.abc import AsyncIterator
import time

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader
from sqlalchemy.ext.asyncio import AsyncSession

from challengeforge.application import UnitOfWork
from challengeforge.application.challenges import ChallengeService
from challengeforge.application.evaluations import EvaluationService
from challengeforge.application.hackathons import HackathonService
from challengeforge.application.leaderboards import LeaderboardService
from challengeforge.application.search import SearchService
from challengeforge.application.submissions import SubmissionService
from challengeforge.config import Settings
from challengeforge.domain.exceptions import Unauthenticated
from challengeforge.identity import CurrentUser
from challengeforge.persistence.repositories import UserRepository
from challengeforge.persistence.session import get_session_factory
from challengeforge.request_profile import current_profile, timed_stage
from challengeforge.storage.base import ArtifactStorage
from challengeforge.storage.factory import build_artifact_storage

USER_HEADER = APIKeyHeader(name="X-User-Id", auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


async def get_db_session(
    settings: Settings = Depends(get_app_settings),
) -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with factory() as session:
        profile = current_profile()
        if settings.request_profiling_enabled and profile is not None:
            # Force early checkout so pool wait is separable from SQL time.
            started = time.perf_counter()
            await session.connection()
            profile.pool_wait_ms += (time.perf_counter() - started) * 1000.0
        yield session


def get_storage(settings: Settings = Depends(get_app_settings)) -> ArtifactStorage:
    return build_artifact_storage(settings)


def get_uow(
    session: AsyncSession = Depends(get_db_session),
    storage: ArtifactStorage = Depends(get_storage),
    settings: Settings = Depends(get_app_settings),
) -> UnitOfWork:
    return UnitOfWork(session=session, storage=storage, settings=settings)


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_app_settings),
    x_user_id: str | None = Depends(USER_HEADER),
) -> CurrentUser:
    from challengeforge.identity.passwords import SESSION_COOKIE
    from challengeforge.identity.sessions import SessionRepository

    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with timed_stage("identity"):
            user = await SessionRepository(session).user_for_token(token)
        if user is None:
            raise Unauthenticated("Sign in required.")
        return CurrentUser.from_user(user)

    # Load experiments may still pass a user id. The product path does not.
    if settings.auth_allow_user_header and x_user_id:
        try:
            from uuid import UUID

            user_id = UUID(x_user_id)
        except ValueError as exc:
            raise Unauthenticated("Invalid X-User-Id.") from exc
        with timed_stage("identity"):
            user = await UserRepository(session).get(user_id)
        if user is None:
            raise Unauthenticated("Unknown development user.")
        return CurrentUser.from_user(user)

    raise Unauthenticated("Sign in required.")


def hackathon_service(uow: UnitOfWork = Depends(get_uow)) -> HackathonService:
    return HackathonService(uow)


def challenge_service(uow: UnitOfWork = Depends(get_uow)) -> ChallengeService:
    return ChallengeService(uow)


def submission_service(uow: UnitOfWork = Depends(get_uow)) -> SubmissionService:
    return SubmissionService(uow)


def evaluation_service(uow: UnitOfWork = Depends(get_uow)) -> EvaluationService:
    return EvaluationService(uow)


def search_service(uow: UnitOfWork = Depends(get_uow)) -> SearchService:
    return SearchService(uow)


def leaderboard_service(uow: UnitOfWork = Depends(get_uow)) -> LeaderboardService:
    return LeaderboardService(uow)
