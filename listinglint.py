"""listing-lint: lint second-hand marketplace listings (quality, price sanity, scam red flags)."""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

__version__ = "0.4.0"

CONDITIONS = {"new", "like new", "good", "fair", "poor", "for parts"}


@dataclass
class Listing:
    title: str
    price: float
    description: str = ""
    category: str = ""
    condition: Optional[str] = None
    image_count: int = 0

    @classmethod
    def from_dict(cls, d: dict) -> "Listing":
        return cls(
            title=str(d.get("title", "")),
            price=float(d.get("price", 0) or 0),
            description=str(d.get("description", "") or ""),
            category=str(d.get("category", "") or ""),
            condition=(str(d["condition"]).lower() if d.get("condition") else None),
            image_count=int(d.get("image_count", 0) or 0),
        )


@dataclass
class Issue:
    code: str
    severity: str  # "error" | "warning" | "info"
    message: str
    penalty: int


@dataclass
class Report:
    score: int
    issues: List[Issue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)


# Phrases that commonly signal off-platform / advance-payment scams.
RED_FLAGS = [
    (re.compile(r"\b(whats\s*app|telegram)\b|\bwa\.me\b|\b(on|via|contact|reach|msg|message|chat|dm)\s+(me\s+)?(on\s+)?signal\b|\bsignal\s+(app|number|id)\b", re.I), "asks to move chat off-platform"),
    (re.compile(r"\b(advance|token)\s+(payment|amount)\b|\bpay\s+first\b", re.I), "asks for advance payment"),
    (re.compile(r"\b(pay|payment|accept|send|only)\b\W+(?:\w+\W+){0,4}(gift\s*cards?|crypto(?:currency)?|bitcoin|usdt)\b"
                r"|\b(gift\s*cards?|crypto(?:currency)?|bitcoin|usdt)\b\W+(?:\w+\W+){0,2}(only|payment|accepted|also\s+fine|preferred)\b", re.I),
     "asks for gift card or crypto payment"),
    (re.compile(r"(?<!\d)\d{10}(?!\d)"), "contains a phone number"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "contains an email address"),
    (re.compile(r"\b(army|crpf|cisf|bsf|air\s*force)\b.{0,40}\b(transfer(?!\s+(print|cable|speed|learning|tape|paper))|posting|posted)\b", re.I | re.S),
     "uses the 'army/transfer' urgent-sale story common in scams"),
    (re.compile(r"\b(courier|delivery|shipping)\s+(charges?|fee)\b.{0,30}\b(first|advance|pay)\b|\bscan\s+(the\s+)?qr\b", re.I | re.S),
     "asks the buyer to pay fees or scan a QR code first"),
]

# Category-specific details a good listing should mention: (regex, advice).
CATEGORY_HINTS = {
    "cameras": [(re.compile(r"shutter|actuation|clicks", re.I), "Mention the shutter count.")],
    "phones": [
        (re.compile(r"battery|health", re.I), "Mention battery health."),
        (re.compile(r"imei|bill|invoice|warranty", re.I), "Mention bill, warranty or IMEI status."),
    ],
    "consoles": [(re.compile(r"controller|pad|warranty|bill|invoice", re.I), "Mention included controllers and warranty/bill.")],
    "laptops": [(re.compile(r"battery|ssd|ram|gb", re.I), "Mention RAM, storage and battery condition.")],
    "collectibles": [(re.compile(r"authentic|genuine|original|sealed|certificate|coa", re.I), "Mention authenticity (sealed, certificate or provenance).")],
}

SHOUTING = re.compile(r"[A-Z]{4,}")
VAGUE_TITLES = {"phone", "laptop", "camera", "console", "item", "sale", "selling", "for sale"}


def price_stats(prices: Iterable[float]) -> Optional[Dict[str, float]]:
    """Median and MAD of comparable prices. None if fewer than 5 comparables."""
    vals = [p for p in prices if p and p > 0]
    if len(vals) < 5:
        return None
    med = statistics.median(vals)
    mad = statistics.median(abs(v - med) for v in vals)
    return {"median": med, "mad": mad, "n": len(vals)}


def _add(issues: List[Issue], code: str, sev: str, msg: str, pen: int) -> None:
    issues.append(Issue(code, sev, msg, pen))


def lint(listing: Listing, comparables: Optional[Iterable[float]] = None, low_ratio: float = 0.4) -> Report:
    """Score a listing 0-100 and return the issues found.

    `comparables` is an optional iterable of prices for *like-for-like* items (same
    model, not just same category); with at least 5 of them the price is checked
    against a robust (median/MAD) range. A price is only called too low when it is
    also below `low_ratio` x the median (default 0.4).
    """
    issues: List[Issue] = []
    title = listing.title.strip()
    desc = listing.description.strip()

    # Title
    if len(title) < 10:
        _add(issues, "title-short", "warning", "Title is very short; include brand and model.", 10)
    if title.lower() in VAGUE_TITLES:
        _add(issues, "title-vague", "error", "Title is too generic to be searchable.", 20)
    letters = [c for c in title if c.isalpha()]
    if len(letters) > 6 and sum(c.isupper() for c in letters) / len(letters) > 0.7:
        _add(issues, "title-caps", "info", "Title is mostly capital letters.", 3)

    # Description
    if len(desc) == 0:
        _add(issues, "desc-missing", "error", "No description.", 25)
    elif len(desc) < 40:
        _add(issues, "desc-short", "warning", "Description is very short; mention usage, defects and what's included.", 12)

    # Condition
    if not listing.condition:
        _add(issues, "condition-missing", "warning", "Condition not specified.", 10)
    elif listing.condition not in CONDITIONS:
        _add(issues, "condition-unknown", "info", f"Unrecognised condition '{listing.condition}'.", 3)

    # Images
    if listing.image_count == 0:
        _add(issues, "images-none", "error", "No photos.", 25)
    elif listing.image_count < 3:
        _add(issues, "images-few", "warning", "Add at least 3 photos from different angles.", 8)

    # Price
    if listing.price <= 0:
        _add(issues, "price-invalid", "error", "Price must be greater than zero.", 30)
    elif comparables is not None:
        stats = price_stats(comparables)
        if stats:
            spread = max(stats["mad"] * 1.4826, stats["median"] * 0.05)
            z = (listing.price - stats["median"]) / spread
            if z < -3 and listing.price < stats["median"] * low_ratio:
                _add(issues, "price-too-low", "warning",
                     f"Price is far below similar listings (median {stats['median']:.0f}); possible scam or typo.", 15)
            elif z > 3:
                _add(issues, "price-too-high", "info",
                     f"Price is far above similar listings (median {stats['median']:.0f}).", 8)

    # Category-specific details
    for pattern, advice in CATEGORY_HINTS.get(listing.category.lower(), []):
        if desc and not pattern.search(f"{title} {desc}"):
            _add(issues, "detail-missing", "info", advice, 4)

    # Red flags in text
    text = f"{title}\n{desc}"
    for pattern, why in RED_FLAGS:
        if pattern.search(text):
            _add(issues, "red-flag", "error", f"Red flag: {why}.", 20)

    score = max(0, 100 - sum(i.penalty for i in issues))
    return Report(score=score, issues=issues)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="listinglint", description="Lint marketplace listings from a JSON file.")
    p.add_argument("file", help="JSON file containing a list of listing objects")
    p.add_argument("--min-score", type=int, default=0, help="exit 1 if any listing scores below this")
    p.add_argument("--json", action="store_true", help="print machine-readable output")
    p.add_argument("--summary", action="store_true",
                   help="print only aggregate counts per issue code (no titles, text or prices), safe to share")
    args = p.parse_args(argv)

    with open(args.file, encoding="utf-8") as f:
        raw = json.load(f)
    listings = [Listing.from_dict(d) for d in raw]

    by_cat = {}
    for l in listings:
        by_cat.setdefault(l.category, []).append(l.price)

    results, worst = [], 100
    for l in listings:
        comps = [x for x in by_cat[l.category]] if l.category else None
        r = lint(l, comps)
        worst = min(worst, r.score)
        results.append((l, r))

    if args.summary:
        counts: Dict[str, int] = {}
        for _, r in results:
            for i in r.issues:
                counts[i.code] = counts.get(i.code, 0) + 1
        n = len(results)
        scores = sorted(r.score for _, r in results)
        print(f"listings: {n}")
        if n:
            print(f"median score: {scores[n // 2]}, min: {scores[0]}")
        for code, c in sorted(counts.items(), key=lambda kv: -kv[1]):
            print(f"{code}: {c} ({100 * c / n:.0f}%)")
    elif args.json:
        print(json.dumps([
            {"title": l.title, "score": r.score,
             "issues": [{"code": i.code, "severity": i.severity, "message": i.message} for i in r.issues]}
            for l, r in results], indent=2, ensure_ascii=False))
    else:
        for l, r in results:
            print(f"[{r.score:3d}] {l.title}")
            for i in r.issues:
                print(f"       {i.severity:7s} {i.code}: {i.message}")
    return 1 if worst < args.min_score else 0


if __name__ == "__main__":
    sys.exit(main())
