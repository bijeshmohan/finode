"""Whether finode is up, for whatever watches it. Nobody signs in to ask, and the answer says nothing else."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from ..dependencies import get_db_session
from ..schemas.health import Health

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=Health)
def alive():
    """The server answers. The container's own check asks this one: a database that is away is not a reason to take the
    server out of the proxy."""
    return Health(status="ok")


@router.get("/ready", response_model=Health)
def ready(db: Session = Depends(get_db_session)):
    """The server answers and reaches its database (503 when it does not): what to watch from outside."""
    try:
        db.connection().execute(text("select 1"))
    except SQLAlchemyError:
        logger.exception("the database cannot be reached")
        raise HTTPException(status_code=503, detail="the database cannot be reached") from None
    return Health(status="ok")
