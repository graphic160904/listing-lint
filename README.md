# listing-lint

Lint second-hand marketplace listings. Give it a listing and it returns a 0–100 quality score plus a list of concrete issues: weak titles, missing photos or condition, suspicious prices, and scam-style red flags such as asking to move to WhatsApp or pay in advance.

Built for C2C marketplaces (gaming, photography, tech, collectibles) but it has no dependencies and works for any listing-style data.

## Install

```bash
pip install git+https://github.com/graphic160904/listing-lint
```

## Use as a library

```python
from listinglint import Listing, lint

listing = Listing(
    title="PS5 DISC EDITION",
    price=4000,
    description="Urgent sale. Whatsapp me 9876543210, advance payment only.",
    category="consoles",
    image_count=1,
)

# comparables = prices of similar listings (optional, needs at least 5)
report = lint(listing, comparables=[38000, 40000, 42000, 43000, 45000])
print(report.score, report.ok)
for issue in report.issues:
    print(issue.severity, issue.code, issue.message)
```

## Use from the command line

```bash
listinglint examples.json              # human-readable
listinglint examples.json --json       # machine-readable
listinglint examples.json --min-score 70   # exit 1 if any listing scores below 70
```

`--summary` prints only counts per issue code (no titles, descriptions or prices), so you can share results about private data without sharing the data.

Input is a JSON list of objects with `title`, `price`, and optionally `description`, `category`, `condition`, `image_count`. Listings in the same `category` are used as price comparables for each other.

## Checks

| Code | Severity | What it catches |
|------|----------|-----------------|
| `title-short`, `title-vague`, `title-caps` | warning/error/info | Titles that are too short, generic or shouting |
| `desc-missing`, `desc-short` | error/warning | No or thin description |
| `condition-missing`, `condition-unknown` | warning/info | Missing or non-standard condition |
| `images-none`, `images-few` | error/warning | No photos, or fewer than 3 |
| `price-invalid` | error | Price is zero or negative |
| `price-too-low`, `price-too-high` | warning/info | Price far outside comparables (median/MAD, robust to outliers) |
| `red-flag` | error | Off-platform chat, advance payment, gift card/crypto, phone numbers, emails, the "army transfer" story, pay-courier-first / scan-QR requests |
| `detail-missing` | info | Category-specific details missing (shutter count for cameras, battery health for phones, authenticity for collectibles, etc.) |

## Notes on price checks

The price check is only as good as the comparables. Pass prices for the *same model* where you can; grouping a whole category (camera bodies together with lenses, say) will produce false alarms. A price is flagged as too low only when it is both a statistical outlier and below `low_ratio` (default 0.4) of the median, and you can tune that: `lint(listing, comps, low_ratio=0.3)`.

## Development

```bash
pip install -e . pytest
pytest
```

## Contributing

Issues and PRs are welcome. Good first contributions: more red-flag patterns (especially regional ones), more languages for the title/description checks, and per-category rules (e.g. camera listings should mention shutter count). Please add a test with every new check.

## License

MIT
