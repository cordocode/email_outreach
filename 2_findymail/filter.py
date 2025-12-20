"""
filter.py - Remove rows without emails after Findymail enrichment

Takes Findymail-enriched CSVs and:
- Removes rows without findymail_email
- Reports discovery rate statistics
- Moves output to 3_enrich/
- Deletes original from 2_findymail/

Usage:
    python filter.py              # Interactive file selection
    python filter.py --all        # Process all CSVs in 2_findymail/
"""

import sys
import csv
import os
import argparse
from pathlib import Path
from datetime import datetime

# Project paths
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
INPUT_DIR = SCRIPT_DIR  # 2_findymail/
OUTPUT_DIR = PROJECT_ROOT / "3_enrich"

# Email column from Findymail
EMAIL_COLUMN = "findymail_email"


def get_files_to_process() -> list[Path]:
    """Get all CSV files in 2_findymail/."""
    return sorted([f for f in INPUT_DIR.glob("*.csv")])


def check_has_email_column(csv_path: Path) -> bool:
    """Check if file has the findymail_email column."""
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return EMAIL_COLUMN in (reader.fieldnames or [])


def select_file() -> list[Path]:
    """Interactive file selection."""
    files = get_files_to_process()
    
    if not files:
        print(f"\nERROR: No CSV files found in 2_findymail/")
        print("Run Findymail first, then drop results back in 2_findymail/")
        sys.exit(1)
    
    # Check which files have been through Findymail
    enriched_files = []
    unenriched_files = []
    
    for path in files:
        if check_has_email_column(path):
            enriched_files.append(path)
        else:
            unenriched_files.append(path)
    
    if not enriched_files:
        print(f"\nERROR: No files with '{EMAIL_COLUMN}' column found.")
        print("Make sure you've run Findymail and downloaded the results.")
        if unenriched_files:
            print(f"\nFiles waiting for Findymail:")
            for f in unenriched_files:
                print(f"  - {f.name}")
        sys.exit(1)
    
    print("\n" + "─" * 50)
    print("SELECT FILE TO FILTER")
    print("─" * 50)
    print("  [0] Process ALL enriched files")
    
    for i, path in enumerate(enriched_files, 1):
        with open(path, "r", encoding="utf-8") as f:
            row_count = sum(1 for _ in f) - 1
        print(f"  [{i}] {path.name} ({row_count} rows)")
    
    if unenriched_files:
        print(f"\n  (Files not yet enriched: {len(unenriched_files)})")
    
    while True:
        try:
            choice = input(f"\nEnter number (0-{len(enriched_files)}): ").strip()
            idx = int(choice)
            if idx == 0:
                print(f"\n✓ Processing all {len(enriched_files)} enriched files")
                return enriched_files
            elif 1 <= idx <= len(enriched_files):
                selected = enriched_files[idx - 1]
                print(f"\n✓ Selected: {selected.name}")
                return [selected]
        except (ValueError, IndexError):
            pass
        print("Invalid selection. Try again.")


def filter_file(csv_path: Path) -> tuple[int, int, int, float, Path]:
    """
    Filter a CSV file, removing rows without emails.
    Returns: (total_rows, kept_rows, removed_rows, discovery_rate, output_path)
    """
    # Read all rows
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)
    
    total_rows = len(rows)
    
    # Filter to rows with emails
    rows_with_email = []
    rows_without_email = []
    
    for row in rows:
        email = row.get(EMAIL_COLUMN, "").strip()
        if email:
            rows_with_email.append(row)
        else:
            rows_without_email.append(row)
    
    kept_rows = len(rows_with_email)
    removed_rows = len(rows_without_email)
    
    # Calculate discovery rate
    discovery_rate = (kept_rows / total_rows * 100) if total_rows > 0 else 0
    
    # Write to 3_enrich/
    output_path = OUTPUT_DIR / csv_path.name
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_with_email)
    
    # Delete original from 2_findymail/
    os.remove(csv_path)
    
    return total_rows, kept_rows, removed_rows, discovery_rate, output_path


def main():
    parser = argparse.ArgumentParser(description="Filter CSVs to rows with emails only")
    parser.add_argument("--all", action="store_true", help="Process all files without prompting")
    args = parser.parse_args()
    
    print("=" * 50)
    print("FILTER - REMOVE ROWS WITHOUT EMAILS")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 50)
    
    # Get files to process
    if args.all:
        files = [f for f in get_files_to_process() if check_has_email_column(f)]
        if not files:
            print(f"\nERROR: No enriched CSV files found in 2_findymail/")
            sys.exit(1)
        print(f"\nProcessing all {len(files)} enriched files...")
    else:
        files = select_file()
    
    # Process each file
    total_all = 0
    kept_all = 0
    removed_all = 0
    
    for csv_path in files:
        print(f"\n{'─'*50}")
        print(f"Filtering: {csv_path.name}")
        print("─" * 50)
        
        total, kept, removed, rate, output_path = filter_file(csv_path)
        
        total_all += total
        kept_all += kept
        removed_all += removed
        
        print(f"  Total rows:      {total}")
        print(f"  With email:      {kept}")
        print(f"  Without email:   {removed}")
        print(f"  Discovery rate:  {rate:.1f}%")
        print(f"  → Moved to 3_enrich/{output_path.name}")
        print(f"  ✓ Deleted original from 2_findymail/")
    
    # Summary
    print("\n" + "=" * 50)
    print("DONE")
    print("=" * 50)
    
    if len(files) > 1:
        overall_rate = (kept_all / total_all * 100) if total_all > 0 else 0
        print(f"Files processed:     {len(files)}")
        print(f"Total rows:          {total_all}")
        print(f"Rows with email:     {kept_all}")
        print(f"Rows removed:        {removed_all}")
        print(f"Overall discovery:   {overall_rate:.1f}%")
    
    print(f"\nNext step: cd ../3_enrich && python enrich.py")


if __name__ == "__main__":
    main()