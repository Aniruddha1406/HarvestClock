"""Translate solver schedule rows into dated public plan allocations."""

from collections import deque
from datetime import date

from ..database.errors import Conflict
from ..models import v1 as dto
from ..optimizer.scheduler import SolverResult


def build_allocations(
    result: SolverResult,
    markets: dto.Markets,
) -> list[dto.Allocation]:
    """Convert daily CP-SAT SolverResult into v1 Allocation rows with exact paise totals."""
    assert result.amounts_paise is not None
    quote_prices: dict[tuple[str, str, date], int] = {
        (m.id, q.crop_id, q.day): q.price_paise_per_kg
        for m in markets.markets
        for q in m.quotes
    }
    batches: dict[str, deque[list[object]]] = {}
    raw_rows: list[dict[str, object]] = []

    workers_by_batch = {(cid, row.day): workers for row in result.schedule for cid, workers in row.workers.items()}
    for day_entry in result.schedule:
        batches.clear()
        for (cid, harvest_day), (sold, _) in sorted(day_entry.batches.items()):
            if sold:
                batches.setdefault(cid, deque()).append([harvest_day, sold, workers_by_batch[cid, harvest_day]])

        for market_id, crop_sales in day_entry.sales_kg.items():
            for cid, sold_qty in crop_sales.items():
                remaining = sold_qty
                while remaining > 0:
                    queue = batches.get(cid)
                    if not queue:
                        raise Conflict(f"Schedule inconsistency: sold {cid} without prior harvest.")
                    batch = queue[0]
                    harvest_day = batch[0]
                    avail_qty = int(batch[1])  # type: ignore[arg-type]
                    avail_workers = int(batch[2])  # type: ignore[arg-type]
                    take_qty = min(remaining, avail_qty)
                    if take_qty == avail_qty:
                        workers_alloc = max(1, avail_workers)
                        queue.popleft()
                    else:
                        workers_alloc = max(1, min(avail_workers - 1 if avail_workers > 1 else 1, round(avail_workers * take_qty / avail_qty)))
                        batch[1] = avail_qty - take_qty
                        batch[2] = max(1, avail_workers - workers_alloc)
                    price = quote_prices[(market_id, cid, day_entry.day)]
                    raw_rows.append(
                        {
                            "crop_id": cid,
                            "market_id": market_id,
                            "harvest_day": harvest_day,
                            "sale_day": day_entry.day,
                            "quantity_kg": take_qty,
                            "workers": workers_alloc,
                            "revenue_paise": take_qty * price,
                        }
                    )
                    remaining -= take_qty

    if not raw_rows:
        return []

    total_cost = result.amounts_paise["cost"]
    total_qty = sum(int(r["quantity_kg"]) for r in raw_rows)  # type: ignore[arg-type]
    allocated_cost = 0
    allocations: list[dto.Allocation] = []

    for idx, row in enumerate(raw_rows):
        qty = int(row["quantity_kg"])  # type: ignore[arg-type]
        rev = int(row["revenue_paise"])  # type: ignore[arg-type]
        if idx == len(raw_rows) - 1:
            cost = total_cost - allocated_cost
        else:
            cost = (total_cost * qty) // total_qty if total_qty > 0 else 0
            allocated_cost += cost
        allocations.append(
            dto.Allocation(
                crop_id=str(row["crop_id"]),
                market_id=str(row["market_id"]),
                harvest_day=row["harvest_day"],  # type: ignore[arg-type]
                sale_day=row["sale_day"],  # type: ignore[arg-type]
                quantity_kg=qty,
                workers=int(row["workers"]),  # type: ignore[arg-type]
                revenue_paise=rev,
                cost_paise=cost,
                net_paise=rev - cost,
            )
        )
    return allocations
