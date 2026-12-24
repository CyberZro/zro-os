"""Track AI spending against the monthly limit. Only real charges count towards it."""
from __future__ import annotations

import json
import os

from . import core


def _ledger():
    return core.CONTROL / "ai-costs.jsonl"


def record(source: str, usd: float, billed: bool, note: str = "") -> None:
    """billed=False is for work covered by a subscription. It is shown, but not counted."""
    if usd <= 0:
        return
    core.private_dir(core.CONTROL)
    fd = os.open(_ledger(), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"time": core.stamp(), "source": source, "usd": round(usd, 6),
                                 "billed": billed, "note": note}) + "\n")


def summary(config: dict, month: str | None = None) -> dict:
    month = month or core.now().astimezone().strftime("%Y-%m")
    billed = covered = 0.0
    if _ledger().exists():
        for line in _ledger().read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            if core.parse_stamp(entry["time"]).astimezone().strftime("%Y-%m") == month:
                if entry["billed"]:
                    billed += entry["usd"]
                else:
                    covered += entry["usd"]
    plans = config["budget"]["subscriptions"]
    fixed = sum(p["monthly_usd"] or 0 for p in plans)
    limit = float(config["budget"]["monthly_limit_usd"])
    total = fixed + billed
    return {"month": month, "limit": limit, "subscriptions": fixed, "billed": round(billed, 2), "total": round(total, 2),
            "covered_by_plans": round(covered, 2), "missing_prices": [p["name"] for p in plans if p["monthly_usd"] is None],
            "warn": total >= limit * float(config["budget"]["warn_at"]), "over": total >= limit}
