from listinglint import Listing, lint, price_stats
from listinglint import main
import json


def good():
    return Listing(
        title="Sony A7 III mirrorless camera with 28-70mm kit lens",
        price=95000,
        description="Used for two years, shutter count about 18k. No scratches, includes charger, two batteries and original box.",
        category="cameras",
        condition="good",
        image_count=6,
    )


def codes(r):
    return {i.code for i in r.issues}


def test_clean_listing_scores_100():
    r = lint(good())
    assert r.score == 100 and r.ok and not r.issues


def test_missing_basics_flagged():
    r = lint(Listing(title="phone", price=5000))
    assert {"title-short", "title-vague", "desc-missing", "condition-missing", "images-none"} <= codes(r)
    assert not r.ok


def test_invalid_price():
    r = lint(Listing(title="Nintendo Switch OLED console", price=0, description="x" * 50, condition="new", image_count=4))
    assert "price-invalid" in codes(r)


def test_red_flags_detected():
    l = good()
    l.description += " Contact me on WhatsApp 9876543210, advance payment needed."
    r = lint(l)
    assert "red-flag" in codes(r)
    msgs = " ".join(i.message for i in r.issues)
    assert "off-platform" in msgs and "advance payment" in msgs and "phone number" in msgs


def test_price_stats_needs_five():
    assert price_stats([1, 2, 3]) is None
    s = price_stats([90, 95, 100, 105, 110])
    assert s["median"] == 100


def test_price_too_low_flagged_with_comparables():
    comps = [90000, 92000, 95000, 97000, 99000, 100000]
    l = good()
    l.price = 9000
    assert "price-too-low" in codes(lint(l, comps))
    l.price = 95000
    assert "price-too-low" not in codes(lint(l, comps))


def test_no_price_check_without_enough_comparables():
    l = good()
    l.price = 10
    assert "price-too-low" not in codes(lint(l, [100, 200]))


def test_cli_exit_code(tmp_path, capsys):
    f = tmp_path / "l.json"
    f.write_text(json.dumps([{"title": "phone", "price": 100}]))
    assert main([str(f), "--min-score", "80"]) == 1
    assert main([str(f)]) == 0
    assert "desc-missing" in capsys.readouterr().out


def test_army_transfer_story_flagged():
    l = good()
    l.description += " My father is in the army and got a sudden transfer, selling urgently."
    assert "red-flag" in codes(lint(l))


def test_qr_payment_flagged():
    l = good()
    l.description += " Scan the QR to pay courier charges first."
    assert "red-flag" in codes(lint(l))


def test_category_detail_hints():
    l = good()
    l.description = "Used for two years, no scratches, includes charger, two batteries and original box."
    r = lint(l)  # cameras category, no shutter count mentioned
    assert "detail-missing" in codes(r)
    l.description += " Shutter count 18000."
    assert "detail-missing" not in codes(lint(l))


def test_unknown_category_has_no_hints():
    l = good()
    l.category = "furniture"
    assert "detail-missing" not in codes(lint(l))


import pytest

LEGIT_TEXTS = [
    "Antminer-style crypto mining rig with 6x GTX 1660. Ran a year, selling because I stopped crypto mining.",
    "Two XLR signal cables and a DI box, no hum. Courier at buyer's cost after payment.",
    "Navy blue Nike hoodie, the heat transfer print is intact.",
    "Olive army green jacket. Comes with a data transfer cable for the mini fan in the pocket.",
    "Sennheiser HD 569, signal is clean on both channels.",
]
SCAM_TEXTS = [
    "Pay via gift card, USDT also fine.",
    "Crypto only please.",
    "Contact me on Signal, pay first.",
    "Army officer, sudden transfer, selling urgently.",
    "CRPF posted to new city, need to sell fast.",
]


def _text_codes(text):
    l = good()
    l.description = "Used lightly, works perfectly, includes charger, box and bill. Shutter count 5000. " + text
    return codes(lint(l))


@pytest.mark.parametrize("text", LEGIT_TEXTS)
def test_legit_text_not_flagged(text):
    assert "red-flag" not in _text_codes(text)


@pytest.mark.parametrize("text", SCAM_TEXTS)
def test_scam_text_flagged(text):
    assert "red-flag" in _text_codes(text)


def test_low_ratio_is_configurable():
    comps = [90000, 92000, 95000, 97000, 99000, 100000]
    l = good()
    l.price = 60000  # z is very negative but still 60% of median
    assert "price-too-low" not in codes(lint(l, comps))
    assert "price-too-low" in codes(lint(l, comps, low_ratio=0.7))


def test_summary_has_no_listing_text(tmp_path, capsys):
    f = tmp_path / "l.json"
    f.write_text(json.dumps([{"title": "SECRET TITLE xyz", "price": 123456, "description": "private words"},
                             {"title": "phone", "price": 100}]))
    main([str(f), "--summary"])
    out = capsys.readouterr().out
    assert "listings: 2" in out and "desc-short" in out or "desc-missing" in out
    assert "SECRET" not in out and "private" not in out and "123456" not in out
