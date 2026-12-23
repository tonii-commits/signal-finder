"""Score a shop from 0 to 100 and say why.

Every point comes from the profile file, so changing the strategy means editing
JSON, not code. Every score carries its reasons, because a rep will not trust
a number they can't check.
"""

from __future__ import annotations

from finder.detect import Signal


def score_shop(shop: dict, signals: list[Signal], profile: dict) -> tuple[int, list[str]]:
    points, reasons = 0, []

    def add(value: int, why: str) -> None:
        nonlocal points
        if value:
            points += value
            reasons.append(f"{why} ({value:+d})")

    rules = profile["scoring"]
    software = [s.label for s in signals if s.key == "software"]
    if software:
        best = max(software, key=lambda name: rules["software"].get(name, rules["other_software"]))
        add(rules["software"].get(best, rules["other_software"]), f"uses {best}")
    else:
        add(rules["no_software_found"], "no software found on site")

    for signal in signals:
        if signal.key != "software":
            add(rules["signals"].get(signal.key, 0), signal.label)

    name = shop["company"].lower()
    for trade, value in rules["trades"].items():
        if trade in name:
            add(value, f"name has '{trade}'")
            break

    low, high = rules["reviews"]["min"], rules["reviews"]["max"]
    if shop["reviews"] is not None and low <= shop["reviews"] <= high:
        add(rules["reviews"]["points"], f"{shop['reviews']} reviews, in the {low}-{high} range")

    return max(0, min(100, points)), reasons


def tier(score: int, profile: dict) -> str:
    cut = profile["scoring"]["tiers"]
    return "A" if score >= cut["A"] else "B" if score >= cut["B"] else "C"
