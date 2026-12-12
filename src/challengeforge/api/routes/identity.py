from fastapi import APIRouter, Depends, Request, Response

from challengeforge.api.deps import get_current_user, get_uow
from challengeforge.api.schemas import SessionCreateRequest, UserResponse
from challengeforge.application import UnitOfWork
from challengeforge.domain.exceptions import Unauthenticated
from challengeforge.identity import CurrentUser
from challengeforge.identity.passwords import SESSION_COOKIE
from challengeforge.identity.sessions import SessionRepository

router = APIRouter()


def _set_session_cookie(response: Response, token: str, *, days: int) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        max_age=days * 24 * 60 * 60,
        path="/",
    )


@router.post("/sessions", response_model=UserResponse)
async def create_session(
    payload: SessionCreateRequest,
    response: Response,
    uow: UnitOfWork = Depends(get_uow),
) -> UserResponse:
    user = await uow.users.authenticate(payload.user_id, payload.password)
    if user is None:
        raise Unauthenticated("Invalid credentials.")
    token = await SessionRepository(uow.session).issue(
        user.id, days=uow.settings.auth_session_days
    )
    await uow.session.commit()
    _set_session_cookie(response, token, days=uow.settings.auth_session_days)
    return UserResponse(id=user.id, display_name=user.display_name, role=user.role.value)


@router.delete("/sessions", status_code=204)
async def delete_session(
    request: Request,
    response: Response,
    uow: UnitOfWork = Depends(get_uow),
) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await SessionRepository(uow.session).revoke(token)
        await uow.session.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=UserResponse)
async def me(actor: CurrentUser = Depends(get_current_user)) -> UserResponse:
    return UserResponse(id=actor.id, display_name=actor.display_name, role=actor.role.value)


@router.get("/dev/users", response_model=list[UserResponse])
async def list_dev_users(uow: UnitOfWork = Depends(get_uow)) -> list[UserResponse]:
    """Names for the local sign-in switcher. Passwords are not included."""
    users = await uow.users.list_all()
    return [
        UserResponse(id=u.id, display_name=u.display_name, role=u.role.value) for u in users
    ]
