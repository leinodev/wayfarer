"""A minimal pluggable module used by the module-contract tests."""

from fastapi import APIRouter
from sqlalchemy import MetaData

from app.core.modules import ModuleSpec

router = APIRouter(prefix="/fake", tags=["fake"])


@router.get("/ping")
def ping() -> dict[str, str]:
    return {"pong": "yes"}


SPEC = ModuleSpec(id="fake", label="Fake", routers=[router], metadata=MetaData())
