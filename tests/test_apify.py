"""
test_apify.py - Test Apify Website Content Crawler on sample leads

Reads a CSV, finds rows with corporate websites, scrapes them via Apify,
and outputs results to tests/apify_output_sample.json

Usage:
    python tests/test_apify.py                           # Uses default test CSV in root
    python tests/test_apify.py path/to/file.csv          # Specify CSV
    python tests/test_apify.py path/to/file.csv 3        # Specify CSV and number of sites to scrape
"""

import os
import sys
import csv
import json
import time
import requests
from pathlib import Path
from dotenv import load_dotenv

# Load .env from parent directory (leads/)
script_dir = Path(__file__).parent
project_root = script_dir.parent
load_dotenv(project_root / ".env")

APIFY_TOKEN = os.getenv("APIFY_TOKEN")
if not APIFY_TOKEN:
    print("ERROR: APIFY_TOKEN not found in .env file")
    sys.exit(1)

# Apify Website Content Crawler actor
ACTOR_ID = "apify~website-content-crawler"
APIFY_API_BASE = "https://api.apify.com/v2"


def get_websites_from_csv(csv_path: str, limit: int = 3) -> list[dict]:
    """Extract rows that have corporate websites from CSV."""
    results = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            website = row.get("corporate website", "").strip()
            if website:
                results.append({
                    "first_name": row.get("first name", ""),
                    "company": row.get("company", ""),
                    "website": website,
                    "linkedin_description": row.get("linkedin description", ""),
                })
                if len(results) >= limit:
                    break
    return results


def scrape_website(url: str, max_pages: int = 3) -> dict:
    """
    Run Apify Website Content Crawler on a single URL.
    Returns the scraped content or error info.
    """
    # Ensure URL has protocol
    if not url.startswith("http"):
        url = "https://" + url
    
    # Actor input configuration
    run_input = {
        "startUrls": [{"url": url}],
        "maxCrawlPages": max_pages,
        "crawlerType": "cheerio",  # Fast, lightweight - no JS rendering
        "maxConcurrency": 5,
        "proxyConfiguration": {"useApifyProxy": True},
        # Return clean text, not HTML
        "saveHtml": False,
        "saveMarkdown": True,
        "removeElementsCssSelector": "nav, footer, header, .cookie-banner, #cookie-consent",
    }
    
    # Start the actor run
    print(f"  Starting Apify crawl for: {url}")
    start_response = requests.post(
        f"{APIFY_API_BASE}/acts/{ACTOR_ID}/runs",
        params={"token": APIFY_TOKEN},
        json=run_input,
        timeout=30
    )
    
    if start_response.status_code != 201:
        return {"error": f"Failed to start run: {start_response.text}", "url": url}
    
    run_data = start_response.json()["data"]
    run_id = run_data["id"]
    print(f"  Run started: {run_id}")
    
    # Poll for completion
    max_wait = 120  # seconds
    poll_interval = 5
    elapsed = 0
    
    while elapsed < max_wait:
        time.sleep(poll_interval)
        elapsed += poll_interval
        
        status_response = requests.get(
            f"{APIFY_API_BASE}/actor-runs/{run_id}",
            params={"token": APIFY_TOKEN},
            timeout=30
        )
        
        status = status_response.json()["data"]["status"]
        print(f"  Status: {status} ({elapsed}s)")
        
        if status == "SUCCEEDED":
            break
        elif status in ["FAILED", "ABORTED", "TIMED-OUT"]:
            return {"error": f"Run {status}", "url": url, "run_id": run_id}
    
    if elapsed >= max_wait:
        return {"error": "Timeout waiting for results", "url": url, "run_id": run_id}
    
    # Fetch results from dataset
    dataset_id = run_data["defaultDatasetId"]
    results_response = requests.get(
        f"{APIFY_API_BASE}/datasets/{dataset_id}/items",
        params={"token": APIFY_TOKEN, "format": "json"},
        timeout=30
    )
    
    items = results_response.json()
    
    # Get run stats for cost info
    final_run = requests.get(
        f"{APIFY_API_BASE}/actor-runs/{run_id}",
        params={"token": APIFY_TOKEN},
        timeout=30
    ).json()["data"]
    
    usage = final_run.get("usage", {})
    
    return {
        "url": url,
        "run_id": run_id,
        "pages_scraped": len(items),
        "usage_usd": usage.get("ACTOR_COMPUTE_UNITS", 0) * 0.25,  # Approx cost
        "items": items
    }


def main():
    # Parse arguments
    csv_path = sys.argv[1] if len(sys.argv) > 1 else str(project_root / "processed-Test_1-simple.csv")
    num_sites = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    
    print(f"Reading from: {csv_path}")
    print(f"Sites to scrape: {num_sites}")
    print("-" * 50)
    
    # Get websites from CSV
    leads = get_websites_from_csv(csv_path, limit=num_sites)
    
    if not leads:
        print("No rows with corporate websites found in CSV")
        sys.exit(1)
    
    print(f"Found {len(leads)} leads with websites:\n")
    for lead in leads:
        print(f"  - {lead['company']}: {lead['website']}")
    print()
    
    # Scrape each website
    results = []
    total_cost = 0
    
    for i, lead in enumerate(leads, 1):
        print(f"\n[{i}/{len(leads)}] Scraping {lead['company']}...")
        scrape_result = scrape_website(lead["website"])
        
        results.append({
            "lead": lead,
            "scrape": scrape_result
        })
        
        if "usage_usd" in scrape_result:
            total_cost += scrape_result["usage_usd"]
            print(f"  Cost: ${scrape_result['usage_usd']:.4f}")
        
        if "error" in scrape_result:
            print(f"  ERROR: {scrape_result['error']}")
    
    # Save results
    output_path = project_root / "tests" / "apify_output_sample.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    
    print("\n" + "=" * 50)
    print(f"Results saved to: {output_path}")
    print(f"Total estimated cost: ${total_cost:.4f}")
    print(f"Cost per lead: ${total_cost/len(leads):.4f}")
    print(f"\nAt this rate, 10,000 leads would cost ~${(total_cost/len(leads)) * 10000:.2f}")


if __name__ == "__main__":
    main()