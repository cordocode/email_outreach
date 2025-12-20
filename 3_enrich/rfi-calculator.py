"""
rfi-calculate.py - Calculate RFI metrics for each lead

Reads CSV from 3_enrich/, calculates personalized RFI metrics,
adds columns, and moves to 4_write/

Usage:
    python rfi-calculate.py
"""

import sys
import csv
import os
import re
from pathlib import Path
from datetime import datetime
from typing import Optional

# Project paths
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
INPUT_DIR = SCRIPT_DIR  # 3_enrich/
OUTPUT_DIR = PROJECT_ROOT / "4_write"


# ==============================================================================
# CONSTANTS (Research-backed)
# ==============================================================================

RFIS_PER_MILLION = 17.2           # Navigant study: mid-market projects
HOURS_PER_RFI = 2.5               # GC admin time: receive, log, route, track, relay
PM_HOURLY_RATE = 50               # $100k salary / 2000 hours
REVENUE_PER_EMPLOYEE = 175_000    # Fallback: estimate revenue from headcount

# Fallback values for tier 3
FALLBACK_RFIS = 300
FALLBACK_HOURS = 750
FALLBACK_COST = 37_500


# ==============================================================================
# PARSING FUNCTIONS
# ==============================================================================

def parse_employee_count(raw: str) -> Optional[int]:
    """
    Parse employee count from LinkedIn formats.
    Handles: "51-200", "201-500", "51-200 employees", "100", etc.
    """
    if not raw or not str(raw).strip():
        return None
    
    raw = str(raw).strip().lower()
    raw = re.sub(r'\s*(employees?|people|staff).*', '', raw, flags=re.IGNORECASE)
    raw = raw.strip()
    
    # Range pattern: "51-200"
    range_match = re.search(r'(\d+(?:,\d{3})*)\s*[-–—to]+\s*(\d+(?:,\d{3})*)', raw)
    if range_match:
        low = int(range_match.group(1).replace(',', ''))
        high = int(range_match.group(2).replace(',', ''))
        return (low + high) // 2
    
    # Single number
    single_match = re.search(r'(\d+(?:,\d{3})*)', raw)
    if single_match:
        return int(single_match.group(1).replace(',', ''))
    
    return None


def parse_revenue(raw: str) -> Optional[float]:
    """
    Parse revenue from LinkedIn formats.
    Handles: "10M USD - 20M USD", "2.5M USD - 5M USD", "$10M-$20M", etc.
    """
    if not raw or not str(raw).strip():
        return None
    
    raw = str(raw).strip()
    
    def parse_amount(s: str) -> Optional[float]:
        s = s.strip().upper()
        s = re.sub(r'[,$USD\s]', '', s)
        
        match = re.search(r'([\d.]+)\s*([KMB])?', s)
        if not match:
            return None
        
        num = float(match.group(1))
        multiplier = match.group(2)
        
        if multiplier == 'K':
            return num * 1_000
        elif multiplier == 'M':
            return num * 1_000_000
        elif multiplier == 'B':
            return num * 1_000_000_000
        else:
            if num < 1000:
                return num * 1_000_000
            return num
    
    # Range pattern
    range_match = re.search(r'([\d.$]+\s*[KMB]?)\s*(?:USD\s*)?[-–—to]+\s*([\d.$]+\s*[KMB]?)', raw, re.IGNORECASE)
    if range_match:
        low = parse_amount(range_match.group(1))
        high = parse_amount(range_match.group(2))
        if low and high:
            return (low + high) / 2
    
    # Single amount
    raw_clean = re.sub(r'\+.*', '', raw)
    single = parse_amount(raw_clean)
    if single:
        return single
    
    return None


# ==============================================================================
# CALCULATOR
# ==============================================================================

def calculate_rfi_metrics(row: dict) -> dict:
    """
    Calculate RFI metrics from a CSV row.
    Returns dict of new columns to add.
    """
    employees = parse_employee_count(row.get("employee_count", ""))
    revenue = parse_revenue(row.get("revenue_range", ""))
    
    # Determine revenue and tier
    if revenue and revenue > 0:
        final_revenue = revenue
        revenue_source = "provided"
        data_tier = 1
    elif employees and employees > 0:
        final_revenue = employees * REVENUE_PER_EMPLOYEE
        revenue_source = "estimated"
        data_tier = 2
    else:
        # Tier 3 fallback
        return {
            "rfi_data_tier": 3,
            "rfi_employee_count": "",
            "rfi_revenue_millions": "",
            "rfi_annual_rfis": FALLBACK_RFIS,
            "rfi_annual_hours": FALLBACK_HOURS,
            "rfi_annual_cost": FALLBACK_COST,
            "rfi_hours_per_week": round(FALLBACK_HOURS / 50, 1),
        }
    
    # Calculate
    revenue_millions = final_revenue / 1_000_000
    annual_rfis = int(revenue_millions * RFIS_PER_MILLION)
    annual_hours = int(annual_rfis * HOURS_PER_RFI)
    annual_cost = int(annual_hours * PM_HOURLY_RATE)
    hours_per_week = round(annual_hours / 50, 1)
    
    return {
        "rfi_data_tier": data_tier,
        "rfi_employee_count": employees or "",
        "rfi_revenue_millions": round(revenue_millions, 1),
        "rfi_annual_rfis": annual_rfis,
        "rfi_annual_hours": annual_hours,
        "rfi_annual_cost": annual_cost,
        "rfi_hours_per_week": hours_per_week,
    }


# ==============================================================================
# FILE PROCESSING
# ==============================================================================

def get_csv_files() -> list[Path]:
    """Get all CSV files in 3_enrich/."""
    return sorted([f for f in INPUT_DIR.glob("*.csv")])


def select_file() -> Path:
    """Interactive file selection."""
    files = get_csv_files()
    
    if not files:
        print(f"\nERROR: No CSV files found in 3_enrich/")
        sys.exit(1)
    
    print("\n" + "─" * 50)
    print("SELECT FILE")
    print("─" * 50)
    
    for i, path in enumerate(files, 1):
        with open(path, "r", encoding="utf-8") as f:
            row_count = sum(1 for _ in f) - 1
        print(f"  [{i}] {path.name} ({row_count} rows)")
    
    while True:
        try:
            choice = input(f"\nEnter number (1-{len(files)}): ").strip()
            idx = int(choice) - 1
            if 0 <= idx < len(files):
                return files[idx]
        except (ValueError, IndexError):
            pass
        print("Invalid selection. Try again.")


def process_file(csv_path: Path) -> tuple[int, dict, Path]:
    """
    Process CSV, add calculator columns.
    Returns: (row_count, tier_counts, output_path)
    """
    # Read
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)
    
    # Add new columns
    new_columns = [
        "rfi_data_tier",
        "rfi_employee_count", 
        "rfi_revenue_millions",
        "rfi_annual_rfis",
        "rfi_annual_hours",
        "rfi_annual_cost",
        "rfi_hours_per_week",
    ]
    for col in new_columns:
        if col not in fieldnames:
            fieldnames.append(col)
    
    # Process each row
    tier_counts = {1: 0, 2: 0, 3: 0}
    
    for row in rows:
        metrics = calculate_rfi_metrics(row)
        row.update(metrics)
        tier_counts[metrics["rfi_data_tier"]] += 1
    
    # Write to 4_write/
    output_path = OUTPUT_DIR / csv_path.name
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    
    # Delete original
    os.remove(csv_path)
    
    return len(rows), tier_counts, output_path


def main():
    print("=" * 50)
    print("RFI CALCULATOR")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 50)
    
    csv_path = select_file()
    print(f"\n✓ Selected: {csv_path.name}")
    
    print(f"\nCalculating RFI metrics...")
    row_count, tier_counts, output_path = process_file(csv_path)
    
    print("\n" + "=" * 50)
    print("DONE")
    print("=" * 50)
    print(f"Rows processed: {row_count}")
    print(f"\nTier distribution:")
    print(f"  T1 (revenue known):  {tier_counts[1]}")
    print(f"  T2 (emp estimated):  {tier_counts[2]}")
    print(f"  T3 (fallback):       {tier_counts[3]}")
    print(f"\n✓ Deleted original from 3_enrich/")
    print(f"✓ Output: 4_write/{output_path.name}")
    print(f"\nNext step: cd ../4_write && python rfi-write.py")


if __name__ == "__main__":
    main()