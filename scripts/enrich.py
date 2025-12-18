"""
enrich.py - Generate personalized cold emails using Claude AI

Interactive script that:
- Prompts for campaign selection
- Prompts for file selection
- Generates personalized emails
- Deletes from stage_2
- Moves output to stage_3

Usage:
    python scripts/enrich.py              # Interactive mode
    python scripts/enrich.py --test 3     # Test mode (process only 3 rows)
"""

import os
import sys
import csv
import time
import argparse
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
import yaml
import anthropic

# Project paths
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
STAGE_2_DIR = PROJECT_ROOT / "stage_2_findymail"
STAGE_3_DIR = PROJECT_ROOT / "stage_3_enriched"
CAMPAIGNS_DIR = PROJECT_ROOT / "campaigns"

# Load environment
load_dotenv(PROJECT_ROOT / ".env")

# Initialize Anthropic client
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# Model settings
MODEL = "claude-3-5-haiku-20241022"
MAX_TOKENS = 300
TEMPERATURE = 0.7


def get_campaigns() -> list[Path]:
    """Get all campaign config files."""
    return sorted(CAMPAIGNS_DIR.glob("*.yaml"))


def get_files_to_process() -> list[Path]:
    """Get all CSV files in stage_2."""
    return sorted(STAGE_2_DIR.glob("*.csv"))


def select_campaign() -> dict:
    """Interactive campaign selection."""
    campaigns = get_campaigns()
    
    if not campaigns:
        print(f"\nERROR: No campaign configs found in {CAMPAIGNS_DIR.name}/")
        print("Create a .yaml config file first.")
        sys.exit(1)
    
    print("\n" + "─" * 50)
    print("SELECT CAMPAIGN")
    print("─" * 50)
    
    for i, path in enumerate(campaigns, 1):
        with open(path, "r") as f:
            config = yaml.safe_load(f)
        desc = config.get("description", "No description")
        print(f"  [{i}] {path.stem}")
        print(f"      {desc}")
    
    while True:
        try:
            choice = input(f"\nEnter number (1-{len(campaigns)}): ").strip()
            idx = int(choice) - 1
            if 0 <= idx < len(campaigns):
                selected = campaigns[idx]
                with open(selected, "r") as f:
                    config = yaml.safe_load(f)
                print(f"\n✓ Selected: {selected.stem}")
                return config
        except (ValueError, IndexError):
            pass
        print("Invalid selection. Try again.")


def select_file() -> Path:
    """Interactive file selection."""
    files = get_files_to_process()
    
    if not files:
        print(f"\nERROR: No CSV files found in {STAGE_2_DIR.name}/")
        print("Process raw files first, then run Findymail.")
        sys.exit(1)
    
    print("\n" + "─" * 50)
    print("SELECT FILE")
    print("─" * 50)
    
    for i, path in enumerate(files, 1):
        # Count rows
        with open(path, "r", encoding="utf-8") as f:
            row_count = sum(1 for _ in f) - 1
        print(f"  [{i}] {path.name} ({row_count} rows)")
    
    while True:
        try:
            choice = input(f"\nEnter number (1-{len(files)}): ").strip()
            idx = int(choice) - 1
            if 0 <= idx < len(files):
                selected = files[idx]
                print(f"\n✓ Selected: {selected.name}")
                return selected
        except (ValueError, IndexError):
            pass
        print("Invalid selection. Try again.")


def build_prompt(row: dict, config: dict) -> str:
    """Build the prompt for email generation."""
    
    # Extract lead data
    first_name = row.get("first_name", "").strip()
    last_name = row.get("last_name", "").strip()
    job_title = row.get("job_title", "").strip()
    headline = row.get("headline", "").strip()
    company = row.get("company", "").strip()
    company_desc = row.get("company_description", "").strip()
    industry = row.get("industry", "").strip()
    employee_count = row.get("employee_count", "").strip()
    specialties = row.get("specialties", "").strip()
    location = row.get("location", "").strip()
    
    # Build lead context
    lead_context = f"""LEAD:
- Name: {first_name} {last_name}
- Title: {job_title}
- Headline: {headline or 'N/A'}
- Company: {company}
- Industry: {industry or 'N/A'}
- Size: {employee_count or 'N/A'} employees
- Specialties: {specialties or 'N/A'}
- Location: {location or 'N/A'}
- Description: {company_desc or 'No description'}"""

    # Build examples text
    examples_text = ""
    for ex in config.get("examples", []):
        examples_text += f"\nExample ({ex['context']}):\n{ex['email']}\n"
    
    # Assemble full prompt
    prompt = f"""{lead_context}

TEMPLATE:
{config.get('template_email', '')}

WHAT WE OFFER:
{config.get('offering', '')}

PAIN POINTS TO CONSIDER:
{chr(10).join('- ' + p for p in config.get('pain_points', []))}

EXAMPLES:
{examples_text}

INSTRUCTIONS:
{config.get('prompt', '')}

Write the email now for {first_name} at {company}:"""

    return prompt


def generate_email(row: dict, config: dict) -> tuple[str, str]:
    """
    Generate personalized email for a lead.
    Returns: (email_text, status)
    """
    # Check if we have an email address (from Findymail)
    email_address = row.get("findymail_email", "").strip()
    if not email_address:
        return "", "no_email"
    
    # Check minimum required data
    first_name = row.get("first_name", "").strip()
    company = row.get("company", "").strip()
    
    if not first_name or not company:
        return "", "missing_data"
    
    # Build prompt
    prompt = build_prompt(row, config)
    
    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
        
        email_text = response.content[0].text.strip()
        return email_text, "success"
        
    except anthropic.RateLimitError:
        print("    Rate limited, waiting 60s...")
        time.sleep(60)
        return generate_email(row, config)
        
    except Exception as e:
        print(f"    API Error: {str(e)[:100]}")
        return "", f"error"


def process_file(csv_path: Path, config: dict, limit: int = None) -> tuple[int, int, int]:
    """
    Process a CSV file, generating emails for each row.
    Returns: (success_count, skip_count, error_count)
    """
    # Read all rows
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)
    
    # Add output columns if not present
    for col in ["generated_email", "enrichment_status", "enriched_at"]:
        if col not in fieldnames:
            fieldnames.append(col)
    
    # Prepare output path
    output_path = STAGE_3_DIR / csv_path.name
    
    # Process rows
    total = len(rows) if limit is None else min(limit, len(rows))
    success_count = 0
    skip_count = 0
    error_count = 0
    
    print(f"\nProcessing {total} rows...")
    print("─" * 50)
    
    for i, row in enumerate(rows[:total]):
        # Check if already processed
        if row.get("enrichment_status") == "success":
            print(f"  [{i+1}/{total}] Skipping (already done)")
            skip_count += 1
            continue
        
        first_name = row.get("first_name", "?")
        company = row.get("company", "?")
        print(f"  [{i+1}/{total}] {first_name} @ {company}...", end=" ", flush=True)
        
        # Generate email
        email_text, status = generate_email(row, config)
        
        # Update row
        row["generated_email"] = email_text
        row["enrichment_status"] = status
        row["enriched_at"] = datetime.now().isoformat()
        
        if status == "success":
            success_count += 1
            print("✓")
        elif status == "no_email":
            skip_count += 1
            print("skipped (no email)")
        else:
            error_count += 1
            print(f"✗ ({status})")
        
        # Write progress after each row (resume-friendly)
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        
        # Small delay to avoid rate limits
        if status == "success":
            time.sleep(0.3)
    
    return success_count, skip_count, error_count, output_path


def main():
    parser = argparse.ArgumentParser(description="Generate personalized cold emails")
    parser.add_argument("--test", type=int, help="Test mode: process only N rows")
    args = parser.parse_args()
    
    print("=" * 50)
    print("EMAIL ENRICHMENT")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 50)
    
    # Check API key
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("\nERROR: ANTHROPIC_API_KEY not found in .env")
        sys.exit(1)
    
    # Interactive selections
    config = select_campaign()
    csv_path = select_file()
    
    # Count rows and estimate cost
    with open(csv_path, "r", encoding="utf-8") as f:
        row_count = sum(1 for _ in f) - 1
    
    process_count = row_count if args.test is None else min(args.test, row_count)
    est_cost = (process_count * 800 / 1_000_000 * 1.0) + (process_count * 150 / 1_000_000 * 5.0)
    
    print(f"\n{'─'*50}")
    print(f"Rows to process: {process_count}")
    print(f"Estimated cost: ${est_cost:.4f}")
    print("─" * 50)
    
    if args.test is None and row_count > 20:
        confirm = input(f"\nProcess all {row_count} rows? (y/n): ").strip().lower()
        if confirm != "y":
            print("Cancelled.")
            sys.exit(0)
    
    # Process
    success, skip, error, output_path = process_file(csv_path, config, args.test)
    
    # Delete original from stage_2 (only if not in test mode and fully processed)
    if args.test is None:
        os.remove(csv_path)
        print(f"\n✓ Deleted original from stage_2_findymail/")
    
    # Summary
    print("\n" + "=" * 50)
    print("DONE")
    print("=" * 50)
    print(f"Emails generated: {success}")
    print(f"Skipped: {skip}")
    print(f"Errors: {error}")
    print(f"\nOutput: {output_path}")
    print(f"\nNext step: Upload to Instantly")
    print(f"           Then move to stage_4_archived/")


if __name__ == "__main__":
    main()