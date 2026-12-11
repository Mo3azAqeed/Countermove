# Countermove

Competitor ad intelligence for e-commerce brands that ends in a decision: which competitor ads are winning, why, who makes them, roughly what they spend, and **what to test on Monday**.

> Status: early prototype. The pipeline runs end to end on a real test run (LMNT vs Liquid I.V. vs Nuun, 11 Dec 2026). Product decisions are still open: see [docs/decisions](docs/decisions).

## Why

Ad libraries (Foreplay, Atria, BigSpy) give you a library to scroll. Countermove gives you a weekly decision, backed by evidence you can click, with every number labelled **SEEN** (read from a public source) or **INFERRED** (our estimate, assumption shown).

## Quick start

```bash
pip install -e ".[dev]"
pytest
```

Run a teardown from the saved test data (no network, no cost):

```bash
countermove teardown --you "LMNT:drinklmnt.com" --vs "Liquid I.V.:liquid-iv.com" --vs "Nuun Hydration:nuunlife.com" --category electrolyte --replay tests/fixtures --date 2026-12-11 -o report.md
```

Run it live (needs a treg org token, see [.env.example](.env.example)):

```bash
countermove teardown --you "LMNT:drinklmnt.com" --vs "Liquid I.V.:liquid-iv.com" --budget 0.50 --record recordings/
```

## Docs

| | |
|---|---|
| [Product vision](docs/product/vision.md) | Who it's for, the promise, what's different |
| [Product flows](docs/product/flows.md) | The 10 user flows and the expansion areas |
| [Architecture](docs/specs/architecture.md) | How the system fits together |
| [Specs](docs/specs) | Data model, data layer, scoring, spend, creators, alerts, vertical packs |
| [Roadmap](docs/roadmap.md) | Milestones to a paid pilot |
| [Decisions](docs/decisions) | Proposed and accepted decisions (ADRs) |
| [What we need from the founders](docs/needs-from-founders.md) | Open inputs, accounts and keys |
| [Research](docs/research) | Market and data-source research, the first test run |

## Repository layout

```
src/countermove/
  models.py        the contract: Brand, Ad, Creator
  treg.py          the one place we call the data layer (live, replay, record)
  adapters/        one module per platform: meta, google, tiktok
  store.py         daily snapshots (SQLite now, Postgres schema-compatible)
  analyze.py       winner score, tiers, brand profile, spend range
  verticals/       market packs; ecommerce.py holds every e-commerce assumption
  pipeline.py      one teardown run
  report.py        the teardown in Markdown
  cli.py           countermove teardown ...
tests/             replay tests over real saved responses
docs/              product, specs, decisions, research
```
