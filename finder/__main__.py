"""Command line: python -m finder shops.csv --profile profiles/field-service.json"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from finder.detect import find_phrases, find_software
from finder.fetch import Fetcher, Site
from finder.score import score_shop, tier

# Accept the column names people really use in their sheets.
ALIASES = {
    "company": ("company", "company name", "name", "title", "business name"),
    "website": ("website", "url", "site", "domain"),
    "reviews": ("reviews", "review count", "reviewscount", "google reviews"),
}
COLUMNS = ["tier", "score", "company", "website", "status", "software", "signals", "why", "evidence"]


def load_shops(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise SystemExit(f"{path} has no rows.")
    headers = {(h or "").strip().lower(): h for h in rows[0]}
    pick = {field: next((headers[a] for a in names if a in headers), None) for field, names in ALIASES.items()}
    for needed in ("company", "website"):
        if pick[needed] is None:
            raise SystemExit(f"{path} needs a '{needed}' column. Found: {', '.join(filter(None, headers.values()))}")

    shops, seen = [], set()
    for row in rows:
        company = (row[pick["company"]] or "").strip()
        website = (row[pick["website"]] or "").strip()
        key = (company.lower(), website.lower().rstrip("/"))
        if not company or key in seen:
            continue
        seen.add(key)
        raw = (row[pick["reviews"]] or "").replace(",", "").strip() if pick["reviews"] else ""
        try:
            reviews = int(float(raw))
        except ValueError:
            reviews = None
        shops.append({"company": company, "website": website, "reviews": reviews})
    return shops


def offline_fetch(folder: Path):
    """Read saved pages instead of the internet, so the demo works anywhere."""

    def fetch(website: str) -> Site:
        page = folder / (website.split("//")[-1].strip("/") + ".html")
        if not website:
            return Site("", "no_website")
        if not page.exists():
            return Site(website, "error: no saved page")
        return Site(website, "ok", {website: page.read_text(encoding="utf-8")})

    return fetch


def check_shop(shop: dict, fetch, profile: dict) -> dict:
    site = fetch(shop["website"])
    row = {"company": shop["company"], "website": shop["website"], "status": site.status,
           "tier": "-", "score": "", "software": "", "signals": "", "why": "", "evidence": ""}
    if site.status != "ok":
        return row  # not checked is not the same as scored low
    signals = find_software(site, profile["software"]) + find_phrases(site, profile["phrases"])
    score, reasons = score_shop(shop, signals, profile)
    row.update(
        score=score,
        tier=tier(score, profile),
        software=", ".join(s.label for s in signals if s.key == "software"),
        signals=", ".join(s.label for s in signals if s.key != "software"),
        why="; ".join(reasons),
        evidence=" | ".join(f"{s.label}: {s.evidence}" for s in signals),
    )
    return row


def safe_cell(value):
    """Web text can start with '=' and run as a formula in Excel. Don't let it."""
    return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@") and value != "-" else value


def summarize(rows: list[dict]) -> str:
    checked = [r for r in rows if r["status"] == "ok"]
    lines = [f"Companies in list:    {len(rows)}", f"Websites checked:     {len(checked)}"]
    skipped = Counter(r["status"].split(":")[0] for r in rows if r["status"] != "ok")
    lines += [f"  skipped, {name}: {count}" for name, count in skipped.most_common()]
    with_software = [r for r in checked if r["software"]]
    if checked:
        share = 100 * len(with_software) / len(checked)
        lines.append(f"Software detected:    {len(with_software)} ({share:.0f}% of checked)")
    tools = Counter(name for r in with_software for name in r["software"].split(", "))
    lines += [f"  {name}: {count}" for name, count in tools.most_common()]
    tiers = Counter(r["tier"] for r in checked)
    lines.append("Tiers:                " + ", ".join(f"{t}={tiers.get(t, 0)}" for t in "ABC"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="finder", description="Rank companies by public buying signals.")
    parser.add_argument("shops", type=Path, help="CSV with company and website columns")
    parser.add_argument("--profile", type=Path, default=Path("profiles/field-service.json"))
    parser.add_argument("--out", type=Path, default=Path("output/ranked.csv"))
    parser.add_argument("--limit", type=int, help="only check the first N companies")
    parser.add_argument("--workers", type=int, default=6, help="sites checked at the same time")
    parser.add_argument("--offline", type=Path, help="folder of saved pages, for the demo")
    args = parser.parse_args(argv)

    profile = json.loads(args.profile.read_text(encoding="utf-8"))
    shops = load_shops(args.shops)[: args.limit]
    fetch = offline_fetch(args.offline) if args.offline else Fetcher().fetch
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(lambda shop: check_shop(shop, fetch, profile), shops))
    rows.sort(key=lambda r: (r["score"] == "", -(r["score"] or 0), r["company"]))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows({k: safe_cell(v) for k, v in row.items()} for row in rows)

    print(f"\nProfile: {profile['name']}\n{summarize(rows)}\n\nTop matches:")
    for row in [r for r in rows if r["score"] != ""][:5]:
        print(f"  {row['tier']} {row['score']:>3}  {row['company']}\n         {row['why']}")
    print(f"\nFull list: {args.out}")


if __name__ == "__main__":
    main()
