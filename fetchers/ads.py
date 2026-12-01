#!/usr/bin/env python3
"""Pull Google Ads search terms into data/ads/ as CSV.

Usage:
    pip install google-ads
    # credentials live in google-ads.yaml (gitignored) or the path in GOOGLE_ADS_CONFIG
    python fetchers/ads.py 1234567890 2026-03-01 2026-05-31            # dry run
    python fetchers/ads.py 1234567890 2026-03-01 2026-05-31 --run      # contacts Google Ads

If you don't have API access, export the Search terms report as CSV instead.
The Google Ads API is free to query but needs a developer token and OAuth credentials.
"""

import csv
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def main():
    args = [a for a in sys.argv[1:] if a != "--run"]
    should_run = "--run" in sys.argv[1:]
    if len(args) != 3:
        sys.exit("Usage: ads.py CUSTOMER_ID START(YYYY-MM-DD) END(YYYY-MM-DD) [--run]")
    customer_id, start, end = args
    customer_id = customer_id.replace("-", "")

    if not re.fullmatch(r"\d{10}", customer_id):
        sys.exit("Customer ID must be 10 digits (dashes optional).")
    for d in (start, end):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            sys.exit("Dates must use YYYY-MM-DD.")

    config = os.environ.get("GOOGLE_ADS_CONFIG", os.path.join(ROOT, "google-ads.yaml"))

    if not should_run:
        print("Dry run: would query Google Ads (search_term_view), read-only.")
        print(f"Customer ID: {customer_id}")
        print(f"Date range: {start} to {end}")
        print(f"Credentials file: {config}")
        print("Data sent: customer ID, date range, credentials. Cost: none (API is free, rate-limited).")
        print("Re-run with --run to execute.")
        return

    from google.ads.googleads.client import GoogleAdsClient  # imported late so dry run needs no package

    client = GoogleAdsClient.load_from_storage(config)
    service = client.get_service("GoogleAdsService")
    query = f"""
        SELECT
            search_term_view.search_term,
            metrics.impressions,
            metrics.clicks,
            metrics.cost_micros,
            metrics.conversions
        FROM search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
        ORDER BY metrics.impressions DESC
    """

    # One row per search term per campaign/ad group; aggregate by term.
    totals = {}
    for row in service.search(customer_id=customer_id, query=query):
        t = totals.setdefault(row.search_term_view.search_term,
                              {"impressions": 0, "clicks": 0, "cost": 0.0, "conversions": 0.0})
        t["impressions"] += row.metrics.impressions
        t["clicks"] += row.metrics.clicks
        t["cost"] += row.metrics.cost_micros / 1_000_000
        t["conversions"] += row.metrics.conversions

    out_dir = os.path.join(ROOT, "data", "ads")
    os.makedirs(out_dir, exist_ok=True)
    dest = os.path.join(out_dir, f"ads-search-terms-{start}_{end}.csv")
    with open(dest, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["search_term", "impressions", "clicks", "cost", "conversions", "cpa"])
        for term, t in sorted(totals.items(), key=lambda kv: -kv[1]["impressions"]):
            cpa = round(t["cost"] / t["conversions"], 2) if t["conversions"] else ""
            w.writerow([term, t["impressions"], t["clicks"], round(t["cost"], 2),
                        round(t["conversions"], 2), cpa])
    print(f"Saved {len(totals)} search terms -> {dest}")


if __name__ == "__main__":
    main()
