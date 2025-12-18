"""
process.py - Format and deduplicate raw Vayne CSV exports

Takes raw LinkedIn Sales Navigator / Vayne exports and:
- Cleans/renames columns
- Dedupes against master-leads.csv
- Deletes original file
- Moves output to stage_2_findymail/

Usage:
    python scripts/process.py                    # Process all CSVs in stage_1_raw/
    python scripts/process.py batch.csv          # Process specific file

Input:  stage_1_raw/[filename].csv
Output: stage_2_findymail/[filename].csv
"""

import sys
import csv
import os
from pathlib import Path
from datetime import datetime

# Project paths
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
STAGE_1_DIR = PROJECT_ROOT / "stage_1_raw"
STAGE_2_DIR = PROJECT_ROOT / "stage_2_findymail"
MASTER_FILE = PROJECT_ROOT / "master-leads.csv"

# Primary key for deduplication
PRIMARY_KEY = "member_id"

# Column mapping: old name -> new name
COLUMN_MAP = {
    "member linkedin id": "member_id",
    "first name": "first_name",
    "last name": "last_name",
    "job title": "job_title",
    "company": "company",
    "headline": "headline",
    "summary": "summary",
    "linkedin url": "linkedin_url",
    "location": "location",
    "corporate website": "website",
    "linkedin description": "company_description",
    "linkedin industry": "industry",
    "linkedin employees": "employee_count",
    "linkedin company location": "company_location",
    "linkedin specialities": "specialties",
    "linkedin founded year": "founded_year",
    "linkedin company revenue range": "revenue_range",
}

# Columns to keep (in order)
COLUMNS_TO_KEEP = [
    "member_id",
    "first_name",
    "last_name",
    "job_title",
    "headline",
    "company",
    "website",
    "industry",
    "employee_count",
    "revenue_range",
    "company_description",
    "specialties",
    "location",
    "company_location",
    "founded_year",
    "summary",
    "linkedin_url",
]

# Required fields (row skipped if missing)
REQUIRED_FIELDS = ["first_name", "company"]


def load_master_ids() -> set:
    """Load existing member IDs from master-leads.csv"""
    if not MASTER_FILE.exists():
        return set()
    
    ids = set()
    with open(MASTER_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            member_id = row.get(PRIMARY_KEY, "").strip()
            if member_id:
                ids.add(member_id)
    return ids


def update_master(new_ids: list):
    """Add new member_ids to master-leads.csv"""
    file_exists = MASTER_FILE.exists()
    
    mode = "a" if file_exists else "w"
    with open(MASTER_FILE, mode, encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[PRIMARY_KEY])
        
        if not file_exists:
            writer.writeheader()
        
        for member_id in new_ids:
            writer.writerow({PRIMARY_KEY: member_id})


def process_file(input_path: Path, master_ids: set) -> tuple[int, int, int, set]:
    """
    Process a single CSV file.
    Returns: (total_rows, kept_rows, duplicate_rows, new_ids)
    """
    new_rows = []
    new_ids = set()
    total_rows = 0
    duplicate_count = 0
    skipped_count = 0
    
    with open(input_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        
        for row in reader:
            total_rows += 1
            
            # Map old column names to new names
            new_row = {}
            for old_name, new_name in COLUMN_MAP.items():
                value = row.get(old_name, "").strip()
                new_row[new_name] = value
            
            # Check required fields
            missing = [f for f in REQUIRED_FIELDS if not new_row.get(f)]
            if missing:
                skipped_count += 1
                continue
            
            # Check for duplicate
            member_id = new_row.get(PRIMARY_KEY, "").strip()
            if member_id and member_id in master_ids:
                duplicate_count += 1
                continue
            
            # Add to output
            new_rows.append(new_row)
            if member_id:
                new_ids.add(member_id)
                master_ids.add(member_id)  # Prevent dupes within same batch
    
    # Write output to stage_2
    output_path = STAGE_2_DIR / input_path.name
    
    with open(output_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS_TO_KEEP)
        writer.writeheader()
        writer.writerows(new_rows)
    
    return total_rows, len(new_rows), duplicate_count, new_ids, output_path


def select_file() -> list[Path]:
    """Interactive file selection."""
    files = sorted(STAGE_1_DIR.glob("*.csv"))
    
    if not files:
        print(f"\nERROR: No CSV files found in {STAGE_1_DIR.name}/")
        print("Drop your Vayne exports there and run again.")
        sys.exit(1)
    
    print("\n" + "─" * 50)
    print("SELECT FILE")
    print("─" * 50)
    print("  [0] Process ALL files")
    
    for i, path in enumerate(files, 1):
        with open(path, "r", encoding="utf-8") as f:
            row_count = sum(1 for _ in f) - 1
        print(f"  [{i}] {path.name} ({row_count} rows)")
    
    while True:
        try:
            choice = input(f"\nEnter number (0-{len(files)}): ").strip()
            idx = int(choice)
            if idx == 0:
                print(f"\n✓ Processing all {len(files)} files")
                return files
            elif 1 <= idx <= len(files):
                selected = files[idx - 1]
                print(f"\n✓ Selected: {selected.name}")
                return [selected]
        except (ValueError, IndexError):
            pass
        print("Invalid selection. Try again.")


def main():
    print("=" * 50)
    print("PROCESS RAW CSV")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 50)
    
    # Load existing master IDs
    master_ids = load_master_ids()
    print(f"Master contains: {len(master_ids)} existing IDs")
    
    # Interactive file selection
    files_to_process = select_file()
    
    print(f"Files to process: {len(files_to_process)}")
    
    # Process each file
    all_new_ids = set()
    
    for input_path in files_to_process:
        print(f"\n{'─'*50}")
        print(f"Processing: {input_path.name}")
        print("─" * 50)
        
        total, kept, dupes, new_ids, output_path = process_file(input_path, master_ids)
        all_new_ids.update(new_ids)
        
        print(f"  Total rows:    {total}")
        print(f"  Duplicates:    {dupes}")
        print(f"  Output rows:   {kept}")
        print(f"  → {output_path.name}")
        
        # Delete original file
        os.remove(input_path)
        print(f"  ✓ Deleted original from stage_1_raw/")
    
    # Update master with all new IDs
    if all_new_ids:
        update_master(list(all_new_ids))
    
    # Summary
    print("\n" + "=" * 50)
    print("DONE")
    print("=" * 50)
    print(f"New leads added to master: {len(all_new_ids)}")
    print(f"Master total: {len(master_ids)}")
    print(f"\nNext step: Upload files from stage_2_findymail/ to Findymail")
    print(f"           Then drop results back in stage_2_findymail/")


if __name__ == "__main__":
    main()