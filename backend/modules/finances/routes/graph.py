"""The flow graph of incomes, expenses, categories, goals and assets for one time window."""

import logging
from dataclasses import asdict

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import DbDep, UserDep
from app.models import Goal
from modules.finances.deps import FinSettingsDep, FxDep
from modules.finances.models import FinAsset, FinItem, FinLink, FinOccurrenceMark
from modules.finances.schemas import (
    FinanceGraphOut,
    FinGraphEdgeOut,
    FinGraphNodeOut,
    FinGraphTotalsOut,
    FinGraphWarningOut,
    FinRangeOut,
)
from modules.finances.services.assets import is_liability
from modules.finances.services.flows import AssetInfo, build_graph
from modules.finances.services.recurrence import Window, window_range

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/finances", tags=["finances"])


@router.get("/graph", response_model=FinanceGraphOut)
def get_graph(
    db: DbDep, user: UserDep, settings: FinSettingsDep, fx: FxDep, window: Window = "regular"
) -> FinanceGraphOut:
    today = fx.today
    span = window_range(window, today)
    items = db.scalars(
        select(FinItem)
        .where(FinItem.user_id == user.id, FinItem.archived_at.is_(None))
        .options(selectinload(FinItem.categories))
    ).all()
    links = db.scalars(select(FinLink).where(FinLink.user_id == user.id)).all()
    marks = {}
    if span is not None:
        rows = db.scalars(
            select(FinOccurrenceMark).where(
                FinOccurrenceMark.user_id == user.id, FinOccurrenceMark.occurs_on.between(*span)
            )
        )
        marks = {(m.item_id, m.occurs_on): m for m in rows}
    goal_ids = {i.goal_id for i in items if i.goal_id}
    goal_titles = dict(
        (goal_id, title)
        for goal_id, title in db.execute(
            select(Goal.id, Goal.title).where(Goal.user_id == user.id, Goal.id.in_(goal_ids))
        )
    )
    asset_ids = {i.asset_id for i in items if i.asset_id}
    assets = {
        a.id: AssetInfo(a.name, is_liability(a.type))
        for a in db.scalars(
            select(FinAsset).where(FinAsset.user_id == user.id, FinAsset.id.in_(asset_ids))
        )
    }
    base = settings.base_currency
    lo, hi = span or (today, today)
    fx.prepare(lo, hi, {i.currency for i in items} | {base})
    graph = build_graph(
        items=items,
        categories={i.id: i.categories for i in items},
        links=links,
        marks=marks,
        span=span,
        today=today,
        converter=fx,
        base=base,
        goal_titles=goal_titles,
        assets=assets,
    )
    logger.info(
        "fin_graph_built",
        extra={"nodes": len(graph.nodes), "edges": len(graph.edges), "window": window},
    )
    return FinanceGraphOut(
        window=window,
        range=FinRangeOut(start=span[0], end=span[1]) if span else None,
        base_currency=base,
        nodes=[FinGraphNodeOut(**asdict(n)) for n in graph.nodes],
        edges=[FinGraphEdgeOut(**asdict(e)) for e in graph.edges],
        totals=FinGraphTotalsOut(**asdict(graph.totals)),
        warnings=[FinGraphWarningOut(**asdict(w)) for w in graph.warnings],
    )
