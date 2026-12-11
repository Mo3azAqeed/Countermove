"""Vertical packs. The core (collect, snapshot, score, report) is market-agnostic; a pack
supplies the market-specific parts. Add a market by adding a module that defines PACK."""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Vertical:
    name: str
    offer_patterns: dict[str, str]        # offer/angle name -> regex over ad copy
    daily_band: dict[str, tuple[int, int]]  # tier -> INFERRED daily spend per active ad (USD)
    recommend: Callable                    # (own, competitors, today) -> list[str]


def get(name: str) -> Vertical:
    return importlib.import_module(f"{__name__}.{name}").PACK
