"""countermove teardown --you "LMNT:drinklmnt.com" --vs "Liquid I.V.:liquid-iv.com" --vs "Nuun Hydration:nuunlife.com"

A brand is NAME[:DOMAIN[:META_PAGE_ID]]. Without a page id the resolver finds the page.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .models import Brand
from .pipeline import run
from .report import render
from .store import Store
from .verticals import get as get_vertical
from .treg import RecordingClient, ReplayClient, TregClient


def parse_brand(s: str, own=False) -> Brand:
    parts = (s.split(":") + [None, None])[:3]
    return Brand(name=parts[0], domain=parts[1] or None, meta_page_id=parts[2] or None, is_own=own)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="countermove")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("teardown", help="analyse your brand against competitors")
    t.add_argument("--you", help="your brand: NAME[:DOMAIN[:META_PAGE_ID]]")
    t.add_argument("--vs", action="append", default=[], help="a competitor (repeat up to 5)")
    t.add_argument("--category", help="keyword for TikTok Creative Center top ads, e.g. electrolyte")
    t.add_argument("--meta-pages", type=int, default=1)
    t.add_argument("--replay", help="answer from saved responses in this folder (no cost)")
    t.add_argument("--record", help="save every live response to this folder")
    t.add_argument("--budget", type=float, default=0.50, help="max USD for this run")
    t.add_argument("--db", default="countermove.db")
    t.add_argument("--date", help="treat this date as today (YYYY-MM-DD)")
    t.add_argument("--customer", default="dev")
    t.add_argument("--vertical", default="ecommerce", help="market pack, e.g. ecommerce")
    t.add_argument("-o", "--out", help="write the report here (default: stdout)")
    a = ap.parse_args(argv)

    brands = ([parse_brand(a.you, own=True)] if a.you else []) + [parse_brand(x) for x in a.vs]
    if not brands:
        ap.error("give --you and/or --vs")
    if a.replay:
        client = ReplayClient(a.replay)
    else:
        client = TregClient(customer=a.customer, budget_usd=a.budget)
        if a.record:
            client = RecordingClient(client, a.record)
    today = date.fromisoformat(a.date) if a.date else date.today()
    res = run(client, brands, Store(a.db), today, a.category, a.meta_pages, a.customer, a.vertical)
    md = render(res, get_vertical(a.vertical))
    if a.out:
        Path(a.out).write_text(md)
        print(f"wrote {a.out} (${res.cost_usd:.3f}, {res.calls} calls)", file=sys.stderr)
    else:
        print(md)


if __name__ == "__main__":
    main()
