"""The only thing core loads from this package (by name, see app.core.modules.KNOWN_MODULES)."""

from pathlib import Path

from app.core.modules import ModuleSpec
from modules.travelling import (
    models,  # noqa: F401  (register every table on TrvBase.metadata)
    portability,
)
from modules.travelling.db import TrvBase
from modules.travelling.entities import KIND, TripEntities
from modules.travelling.repositories import purge_orphans
from modules.travelling.routes import globe, goals, places, trips
from modules.travelling.seed import seed

SPEC = ModuleSpec(
    id="travelling",
    label="Travelling",
    routers=[places.router, trips.router, goals.router, globe.router],
    metadata=TrvBase.metadata,
    migrations_ini=Path(__file__).resolve().parent / "alembic.ini",
    seed=seed,
    gc=purge_orphans,
    export=portability.export,
    import_rows=portability.import_rows,
    delete_user=portability.delete_user,
    entities={KIND: TripEntities()},
)
