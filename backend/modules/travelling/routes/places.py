"""Search the bundled place list (offline: nothing typed here leaves the machine)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import UserDep
from modules.travelling.deps import PlacesDep
from modules.travelling.schemas import PlaceHit

router = APIRouter(prefix="/travelling", tags=["travelling"])


@router.get("/places", response_model=list[PlaceHit])
def search_places(
    _user: UserDep,
    index: PlacesDep,
    q: Annotated[str, Query(min_length=2, max_length=80)],
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> list[PlaceHit]:
    return [
        PlaceHit(
            geoname_id=p.geoname_id,
            name=p.name,
            country_code=p.country_code,
            country_name=p.country_name,
            lat=p.lat,
            lon=p.lon,
        )
        for p in index.search(q, limit)
    ]
