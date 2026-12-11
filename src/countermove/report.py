"""Write the teardown. Every number is labelled SEEN (read from a public source) or INFERRED
(our estimate, with its assumption printed)."""
from __future__ import annotations

from .analyze import Profile, tier, winner_score
from .pipeline import RunResult


def _clip(s, n=140):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _life(a, today):
    d = a.days_active(today)
    if d is not None:
        return f"{d} days"
    return f"{a.plays:,} plays" if a.plays else "—"


def _today(p: Profile):
    return getattr(p, "_today")


def render(res: RunResult, vertical=None) -> str:
    from .verticals import get as get_vertical
    vertical = vertical or get_vertical("ecommerce")
    for p in res.profiles:
        p._today = res.today
    own = next((p for p in res.profiles if p.is_own), None)
    comps = [p for p in res.profiles if not p.is_own]
    L = [f"# Competitor ad teardown — {res.today.isoformat()}", ""]
    L.append(f"Brands: " + ", ".join(f"**{p.brand}**{' (you)' if p.is_own else ''}" for p in res.profiles)
             + f". Data cost: ${res.cost_usd:.3f} across {res.calls} calls.")
    L += ["", "Labels: **SEEN** = read from a public ad library. **INFERRED** = our estimate; the assumption is printed.", ""]

    L += ["## What to test Monday", ""]
    recs = vertical.recommend(own, comps, res.today)
    L += [f"{i}. {r}" for i, r in enumerate(recs, 1)] or ["No clear gaps found in this sample."]

    L += ["", "## Side by side", "",
          "| | " + " | ".join(p.brand for p in res.profiles) + " |",
          "|---|" + "---|" * len(res.profiles)]
    def row(label, f):
        L.append(f"| {label} | " + " | ".join(str(f(p)) for p in res.profiles) + " |")
    row("Meta active ads (SEEN)", lambda p: p.meta_total if p.meta_total is not None else "—")
    row("Sampled for analysis", lambda p: p.meta_sampled)
    row("Median days live", lambda p: int(p.median_days) if p.median_days is not None else "—")
    row("Ads live ≥60 days", lambda p: p.over60)
    row("Launched last 14 days", lambda p: p.new14)
    row("Partnership (creator) ads", lambda p: p.partnership_ads)
    row("Playbook", lambda p: p.strategy.split(" (")[0])
    row("Google ads (SEEN)", lambda p: p.google_total if p.google_total is not None else "—")
    row("Google advertiser (SEEN)", lambda p: p.google_advertiser or "—")
    row("TikTok US ads/creator posts", lambda p: p.tiktok_ads)
    row("Creators found", lambda p: len(p.creators))
    row("Meta spend / month (INFERRED)",
        lambda p: f"${p.spend_low:,}–${p.spend_high:,}" if p.spend_low is not None else "—")

    for p in res.profiles:
        L += ["", f"## {p.brand}{' (you)' if p.is_own else ''}", "",
              f"**Playbook:** {p.strategy}.", ""]
        if p.formats:
            L.append("**Formats (top Meta ads):** " + ", ".join(f"{k} {v}" for k, v in p.formats.most_common()))
        if p.offers:
            L.append("**Offers and claims:** " + ", ".join(f"{k} ({v})" for k, v in p.offers.most_common(6)))
        if p.landing:
            L.append("**Where ads send people:** " + ", ".join(f"`{k}` ({v})" for k, v in p.landing.most_common(3)))
        if p.top:
            L += ["", "**Top ads by winner score**", "", "| Score | Tier | Days live / plays | Platform | Format | Creator | Copy |",
                  "|---|---|---|---|---|---|---|"]
            for s, a in p.top:
                link = f"[{a.platform}]({a.url})" if a.url else a.platform
                L.append(f"| {s} | {tier(a, res.today)} | {_life(a, res.today)} | {link} | {a.format or ''} | "
                         f"{a.creator_name or a.creator_handle or ''} | {_clip(a.body or a.headline, 120).replace('|', '/')} |")
        if p.google_oldest:
            L += ["", "**Longest-running Google ads (SEEN):** " + ", ".join(
                f"[{a.format} since {a.started}]({a.url})" for a in p.google_oldest)]
        if p.creators:
            L += ["", "**Creators (SEEN)**", "", "| Platform | Creator | Evidence | Code | Plays | Sample |", "|---|---|---|---|---|---|"]
            for c in sorted(p.creators, key=lambda c: -(c.plays or 0))[:12]:
                sample = f"[post]({c.sample_url})" if c.sample_url else ""
                L.append(f"| {c.platform} | {c.name or c.handle} (@{c.handle}) | {c.trust} | {c.discount_code or ''} | "
                         f"{f'{c.plays:,}' if c.plays else ''} | {sample} |")
        if p.spend_low is not None:
            L += ["", f"**Meta spend estimate:** ${p.spend_low:,}–${p.spend_high:,} a month. {p.spend_note}."]

    if res.category_top:
        L += ["", "## Category winners on TikTok (Creative Center)", "",
              "| Brand | Likes | CTR rank | Copy |", "|---|---|---|---|"]
        for a in res.category_top[:10]:
            L.append(f"| {a.brand if a.brand != '?' else '(not given)'} | {a.likes or ''} | {a.ctr_rank if a.ctr_rank is not None else ''} | "
                     f"{_clip(a.body, 110).replace('|', '/')} |")

    if res.changes and any(c["new"] or c["stopped"] for c in res.changes.values()):
        L += ["", "## Since the last snapshot", ""]
        for (b, plat), c in res.changes.items():
            if c["new"] or c["stopped"]:
                L.append(f"- {b} / {plat}: {len(c['new'])} new, {len(c['stopped'])} stopped")
    if res.notes:
        L += ["", "## Notes", ""] + [f"- {n}" for n in res.notes]
    L += ["", "## Limits", "",
          "- Meta: the analysis uses the first page of ads, which Meta orders by impressions. Raise `--meta-pages` for full coverage.",
          "- Spend is an estimate. Meta, Google and TikTok publish spend only for political or EU-delivered ads.",
          "- TikTok has no US ad library. US coverage comes from ads seen on the brand's account, creators found via partnership hashtags, and Creative Center top ads.",
          ""]
    return "\n".join(L)
