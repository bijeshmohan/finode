"""JSON API for a person's profile (`/api/profile`) and the currencies they can choose."""

from fastapi import APIRouter, Depends, HTTPException

from ..auth.identity import require_authenticated_user
from ..currencies import offered
from ..dependencies import Profiles
from ..schemas.profile import CurrencyRead, ProfileRead, ProfileUpdate

router = APIRouter(
    prefix="/profile",
    tags=["profile"],
    dependencies=[Depends(require_authenticated_user)],
)


@router.get("/", response_model=ProfileRead)
def get_profile(profiles: Profiles):
    return profiles.read()


@router.patch("/", response_model=ProfileRead)
def update_profile(data: ProfileUpdate, profiles: Profiles):
    try:
        return profiles.update(data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None


@router.get("/currencies", response_model=list[CurrencyRead])
def currencies(profiles: Profiles):
    """The currencies you can choose for your books (changing it relabels, never converts)."""
    mine = profiles.read().default_currency
    return [CurrencyRead(code=c.code, name=c.name, decimals=c.decimals, symbol=c.symbol) for c in offered(mine)]
