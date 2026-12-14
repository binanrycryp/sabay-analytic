"""Global intelligence contracts: news ageing, asset-class relevance, sentiment split.

The properties under test are the ones that keep the desk honest: a duplicate story
is one story, an undated story cannot be aged and is therefore not evidence, an
asset class only sees the metrics it actually reads, and positioning data is never
mixed into the same number as a sentiment proxy.
"""

from __future__ import annotations

from app.services import intel

NOW = 1_800_000_000_000
MINUTE = 60_000


def item(title: str, *, minutes_old: int | None = 10, source: str = "Reuters", category: str = "economic", **extra):
    row = {"title": title, "source": source, "category": category, **extra}
    if minutes_old is not None:
        row["published_at"] = NOW - minutes_old * MINUTE
    return row


# --------------------------------------------------------------------- news


def test_a_duplicate_story_from_another_outlet_is_one_story():
    feed = [item("Fed holds rates steady as inflation cools"), item("Fed holds rates steady, inflation cools")]
    block = intel.news_intel(feed, now=NOW)
    assert block["fresh"] == 1
    assert block["dropped_duplicates"] == 1


def test_an_undated_headline_is_reported_not_counted():
    block = intel.news_intel([item("Something happened", minutes_old=None)], now=NOW)
    assert block["undated"] == 1
    assert block["fresh"] == 0
    assert block["items"][0]["kind"] == "uncertain"
    assert "cannot be aged" in block["items"][0]["freshness_note"]


def test_a_stale_headline_keeps_its_place_but_loses_its_warrant():
    block = intel.news_intel([item("Old CPI story", minutes_old=60 * 30)], now=NOW)
    row = block["items"][0]
    assert row["fresh"] is False
    assert row["kind"] == "uncertain"
    assert block["fresh"] == 0
    assert block["stale"] == 1


def test_freshness_windows_depend_on_the_category():
    breaking = intel.news_intel([item("Wick print", minutes_old=90, category="breaking")], now=NOW)
    economic = intel.news_intel([item("CPI print", minutes_old=90, category="economic")], now=NOW)
    assert breaking["fresh"] == 0, "a breaking line is stale after an hour"
    assert economic["fresh"] == 1, "an economic release is readable for hours"


def test_source_tiers_are_stated_not_inferred():
    block = intel.news_intel(
        [
            item("A", source="Reuters"),
            item("B", source="Federal Reserve"),
            item("C", source="Coindesk"),
            item("D", source="some blog"),
        ],
        now=NOW,
    )
    tiers = {row["source"]: row["reliability"] for row in block["items"]}
    assert tiers == {
        "Reuters": "primary",
        "Federal Reserve": "official",
        "Coindesk": "secondary",
        "some blog": "unrated",
    }


def test_an_empty_feed_says_so_instead_of_looking_calm():
    block = intel.news_intel([], now=NOW)
    assert block["items"] == []
    assert block["missing"] == ["no headline source returned anything for this instrument"]


def test_publication_time_and_event_time_are_kept_apart():
    block = intel.news_intel([item("NFP", event_at=NOW + 4 * 60 * MINUTE)], now=NOW)
    row = block["items"][0]
    assert row["published_at"] == NOW - 10 * MINUTE
    assert row["event_at"] == NOW + 4 * 60 * MINUTE


# ------------------------------------------------------------- fundamentals


def test_gold_is_not_asked_for_on_chain_flows():
    block = intel.fundamentals("metals", {"real_yields": 1.9, "network_activity": 42})
    keys = {row["key"] for row in block["rows"]}
    assert "network_activity" not in keys
    assert "network_activity" in block["not_applicable"]
    assert "real_yields" in keys


def test_crypto_reads_network_activity_and_funding():
    block = intel.fundamentals("crypto", {"network_activity": 0.7, "funding": 0.02})
    available = [row["key"] for row in block["rows"] if row["available"]]
    assert available == ["network_activity", "funding"]


def test_missing_fundamentals_are_named_not_blank():
    block = intel.fundamentals("forex", {})
    assert block["coverage"] == "0/5"
    assert len(block["missing"]) == 5
    assert "macro provider returned nothing" in block["missing_note"]


def test_partial_coverage_is_reported_as_a_ratio():
    block = intel.fundamentals("metals", {"real_yields": 1.2})
    assert block["coverage"] == "1/4"


def test_an_unknown_asset_class_claims_nothing():
    block = intel.fundamentals("weather", {"real_yields": 1.2})
    assert block["rows"] == []
    assert block["coverage"] == "0/0"


# ---------------------------------------------------------------- sentiment


def test_positioning_and_proxies_are_kept_in_separate_buckets():
    view = intel.sentiment_view(fear_greed=72, funding=0.02, open_interest_change=3.5)
    assert [row["name"] for row in view.direct] == ["funding rate", "open interest change"]
    assert [row["name"] for row in view.proxies] == ["fear & greed"]
    assert view.state in {"bullish", "neutral"}


def test_extreme_retail_positioning_is_called_crowded():
    view = intel.sentiment_view(retail_long_pct=82)
    assert any("crowded" in line for line in view.conflicts)


def test_extreme_fear_is_flagged_as_a_risk_not_a_signal():
    view = intel.sentiment_view(fear_greed=9)
    assert any("extreme fear" in line for line in view.conflicts)


def test_no_sources_means_unavailable_not_neutral():
    view = intel.sentiment_view()
    assert view.state == "unavailable"
    assert "every sentiment source" in view.missing
    payload = view.as_payload()
    assert payload["direct"] == [] and payload["proxies"] == []


def test_nothing_is_claimed_about_institutions():
    view = intel.sentiment_view(fear_greed=50, social=0.1)
    payload = view.as_payload()
    assert payload["direct"] == []
    assert "institution" not in str(payload).lower()


# ------------------------------------------------------------ evidence glue


def test_the_three_blocks_land_in_the_evidence_registry_with_their_warrant():
    from app.services.snapshot import EvidenceRegistry

    registry = EvidenceRegistry(as_of=NOW, fingerprint="fp")
    news = intel.news_intel([item("Fed speaks")], now=NOW)
    fundamentals = intel.fundamentals("forex", {"inflation": 3.1})
    view = intel.sentiment_view(fear_greed=65, funding=0.03)
    intel.record_on(registry, news=news, fundamentals_block=fundamentals, sentiment=view)

    kinds = {(row.source, row.kind) for row in registry.items}
    assert ("news", "observed") in kinds
    assert ("sentiment", "observed") in kinds
    assert ("sentiment", "inferred") in kinds
    assert ("fundamentals", "uncertain") in kinds, "partial coverage is an uncertainty, not a fact"
