from fastapi import APIRouter, Request

from app.core.modules import ModuleSpec
from app.schemas.module import ModuleOut

router = APIRouter(tags=["modules"])


@router.get("/modules", response_model=list[ModuleOut])
def list_modules(request: Request) -> list[ModuleOut]:
    """Server configuration, not user data: the same list for everyone."""
    specs: list[ModuleSpec] = request.app.state.modules
    return [ModuleOut(id=s.id, label=s.label) for s in specs]
