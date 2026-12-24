"""GET /v1/me: the signed-in user and their scout points."""

from fastapi import APIRouter, Depends

from .. import ids
from ..auth.tokens import CurrentUser, required_user
from ..schemas import ErrorOut, UserOut

router = APIRouter(tags=["me"])


@router.get("/v1/me", response_model=UserOut, responses={401: {"model": ErrorOut}})
def me(user: CurrentUser = Depends(required_user)):
    return UserOut(id=ids.encode("user", user.id), display_name=user.display_name, scout_points=user.scout_points)
