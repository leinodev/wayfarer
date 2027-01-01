"""The only thing core loads from this package (by name, see app.core.modules.KNOWN_MODULES)."""

from pathlib import Path

from app.core.modules import ModuleSpec
from modules.finances import (
    models,  # noqa: F401  (register every table on FinBase.metadata)
    portability,
)
from modules.finances.db import FinBase
from modules.finances.notify import REMINDERS
from modules.finances.repositories import purge_orphans
from modules.finances.routes import (
    assets,
    calendar,
    categories,
    graph,
    items,
    links,
    settings,
    trips,
)
from modules.finances.seed import seed

SPEC = ModuleSpec(
    id="finances",
    label="Finances",
    routers=[
        settings.router,
        categories.router,
        items.router,
        links.router,
        calendar.router,
        graph.router,
        assets.router,
        trips.router,
    ],
    metadata=FinBase.metadata,
    migrations_ini=Path(__file__).resolve().parent / "alembic.ini",
    seed=seed,
    gc=purge_orphans,
    reminders=REMINDERS,
    export=portability.export,
    import_rows=portability.import_rows,
    delete_user=portability.delete_user,
)
