"""
rfi-write.py - Generate RFI cold emails using Claude AI

Reads enriched CSV from 4_write/, generates personalized emails,
and moves to 5_uploaded/

Usage:
    python rfi-write.py              # Interactive mode
    python rfi-write.py --test 3     # Test mode (process only 3 rows)
"""

import os
import sys
import csv
import time
import argparse
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
import anthropic

# Project paths
SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
INPUT_DIR = SCRIPT_DIR  # 4_write/
OUTPUT_DIR = PROJECT_ROOT / "5_ready"

# Load environment
load_dotenv(PROJECT_ROOT / ".env")

# Initialize Anthropic client
client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# Model settings
MODEL = "claude-3-5-haiku-20241022"
MAX_TOKENS = 400
TEMPERATURE = 0.7


# ==============================================================================
# HARDCODED CAMPAIGN: RFI AUTOMATION FOR GENERAL CONTRACTORS
# ==============================================================================

OFFERING = """
AI-powered document search for RFI response.
Search drawings, specs, submittals, past RFIs instantly.
Integrates with Procore, email, shared drives.
Result: 50-65% reduction in RFI processing time.
"""

# Tier 1: Revenue data available (most specific)
TEMPLATE_TIER_1 = """Hey {first_name},

Ran the numbers on {company}.

At ${rfi_revenue_millions}M in annual volume, you're processing roughly {rfi_annual_rfis} RFIs a year. That's {rfi_annual_hours:,} hours of PM time on receive-log-route-relay. Just admin. Not even counting submittals.

We built an AI doc search that cuts that in half. PMs ask a question, it pulls the answer from your drawings, specs, and past RFIs. Works with Procore, email, whatever you're using.

Worth a 15-min look?"""

# Tier 2: Employee count only (estimated)
TEMPLATE_TIER_2 = """Hey {first_name},

Did some back-of-napkin math on {company}.

At {rfi_employee_count} people, you're likely processing {rfi_annual_rfis}+ RFIs a year. That's {rfi_hours_per_week} hours a week of PM time on receive-log-route-relay. Just the admin loop. Not even counting submittals.

We built an AI doc search that cuts that in half. PMs ask a question, it pulls the answer from your drawings, specs, and past RFIs. Plugs into whatever you're already using.

Is RFI turnaround a bottleneck right now?"""

# Tier 3: No data (fallback)
TEMPLATE_TIER_3 = """Hey {first_name},

Mid-sized GCs like {company} typically burn 600+ hours a year on RFI admin. That's 15 weeks of PM time on receive-log-route-relay. Just pushing paper. Not even counting submittals.

We built an AI doc search that cuts that in half. PMs ask a question, it pulls the answer from your drawings, specs, and past RFIs. Works with Procore, email, shared drives.

Is RFI turnaround something you've been thinking about?"""

PROMPT_INSTRUCTIONS = """Write a cold email for {first_name} at {company}.

Use the template provided - keep the structure and stats exactly as given.
Your only job is to make minor adjustments for natural flow.

Rules:
- Keep it under 90 words
- Do NOT change the calculated numbers
- Do NOT add exclamation marks
- Do NOT add "hope this finds you well" or filler
- Do NOT add a sign-off or signature
- Sound like a person, not a marketer
- Keep sentences short and punchy"""


# ==============================================================================
# EMAIL GENERATION
# ==============================================================================

def get_template(tier: int) -> str:
    """Get template based on data tier."""
    if tier == 1:
        return TEMPLATE_TIER_1
    elif tier == 2:
        return TEMPLATE_TIER_2
    else:
        return TEMPLATE_TIER_3


def fill_template(template: str, row: dict) -> str:
    """Fill template with row data."""
    # Build format dict from row
    format_dict = {
        "first_name": row.get("first_name", "").strip(),
        "company": row.get("company", "").strip(),
        "rfi_employee_count": row.get("rfi_employee_count", ""),
        "rfi_revenue_millions": row.get("rfi_revenue_millions", ""),
        "rfi_annual_rfis": row.get("rfi_annual_rfis", ""),
        "rfi_annual_hours": int(row.get("rfi_annual_hours", 0) or 0),
        "rfi_annual_cost": int(row.get("rfi_annual_cost", 0) or 0),
        "rfi_hours_per_week": row.get("rfi_hours_per_week", ""),
    }
    
    return template.format(**format_dict)


def build_prompt(row: dict) -> str:
    """Build the full prompt for Claude."""
    first_name = row.get("first_name", "").strip()
    company = row.get("company", "").strip()
    job_title = row.get("job_title", "").strip()
    company_desc = row.get("company_description", "").strip()
    industry = row.get("industry", "").strip()
    
    tier = int(row.get("rfi_data_tier", 3) or 3)
    template = get_template(tier)
    filled_template = fill_template(template, row)
    
    prompt = f"""LEAD:
- Name: {first_name}
- Title: {job_title}
- Company: {company}
- Industry: {industry or 'Construction'}
- Description: {company_desc[:500] if company_desc else 'N/A'}

CALCULATED METRICS (Tier {tier}):
- Annual RFIs: {row.get('rfi_annual_rfis', '')}
- Annual Hours: {row.get('rfi_annual_hours', '')}
- Hours/Week: {row.get('rfi_hours_per_week', '')}

PRE-FILLED TEMPLATE:
{filled_template}

WHAT WE OFFER:
{OFFERING}

INSTRUCTIONS:
{PROMPT_INSTRUCTIONS.format(first_name=first_name, company=company)}

Write the final email. Keep the numbers and structure, just smooth out the language:"""

    return prompt


def generate_email(row: dict) -> tuple[str, str]:
    """
    Generate email for a lead.
    Returns: (email_text, status)
    """
    email_address = row.get("findymail_email", "").strip()
    if not email_address:
        return "", "no_email"
    
    first_name = row.get("first_name", "").strip()
    company = row.get("company", "").strip()
    
    if not first_name or not company:
        return "", "missing_data"
    
    prompt = build_prompt(row)
    
    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
            messages=[{"role": "user", "content": prompt}]
        )
        
        email_text = response.content[0].text.strip()
        return email_text, "success"
        
    except anthropic.RateLimitError:
        print("    Rate limited, waiting 60s...")
        time.sleep(60)
        return generate_email(row)
        
    except Exception as e:
        print(f"    API Error: {str(e)[:100]}")
        return "", "error"


# ==============================================================================
# FILE PROCESSING
# ==============================================================================

def get_csv_files() -> list[Path]:
    """Get all CSV files in 4_write/."""
    return sorted([f for f in INPUT_DIR.glob("*.csv")])


def select_file() -> Path:
    """Interactive file selection."""
    files = get_csv_files()
    
    if not files:
        print(f"\nERROR: No CSV files found in 4_write/")
        print("Run rfi-calculate.py first.")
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


def process_file(csv_path: Path, limit: int = None) -> tuple[int, int, int, Path]:
    """
    Process CSV, generate emails.
    Returns: (success_count, skip_count, error_count, output_path)
    """
    # Read
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)
    
    # Add output columns
    for col in ["generated_email", "write_status", "written_at"]:
        if col not in fieldnames:
            fieldnames.append(col)
    
    output_path = OUTPUT_DIR / csv_path.name
    
    total = len(rows) if limit is None else min(limit, len(rows))
    success_count = 0
    skip_count = 0
    error_count = 0
    
    print(f"\nGenerating {total} emails...")
    print("─" * 50)
    
    for i, row in enumerate(rows[:total]):
        if row.get("write_status") == "success":
            print(f"  [{i+1}/{total}] Skipping (already done)")
            skip_count += 1
            continue
        
        first_name = row.get("first_name", "?")
        company = row.get("company", "?")
        tier = row.get("rfi_data_tier", "?")
        print(f"  [{i+1}/{total}] {first_name} @ {company}...", end=" ", flush=True)
        
        email_text, status = generate_email(row)
        
        row["generated_email"] = email_text
        row["write_status"] = status
        row["written_at"] = datetime.now().isoformat()
        
        if status == "success":
            success_count += 1
            print(f"✓ (T{tier})")
        elif status == "no_email":
            skip_count += 1
            print("skipped (no email)")
        else:
            error_count += 1
            print(f"✗ ({status})")
        
        # Write progress
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        
        if status == "success":
            time.sleep(0.3)
    
    return success_count, skip_count, error_count, output_path


def main():
    parser = argparse.ArgumentParser(description="Generate RFI cold emails")
    parser.add_argument("--test", type=int, help="Test mode: process only N rows")
    args = parser.parse_args()
    
    print("=" * 50)
    print("RFI EMAIL WRITER")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 50)
    
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("\nERROR: ANTHROPIC_API_KEY not found in .env")
        sys.exit(1)
    
    csv_path = select_file()
    print(f"\n✓ Selected: {csv_path.name}")
    
    # Count and estimate
    with open(csv_path, "r", encoding="utf-8") as f:
        row_count = sum(1 for _ in f) - 1
    
    process_count = row_count if args.test is None else min(args.test, row_count)
    est_cost = (process_count * 1000 / 1_000_000 * 1.0) + (process_count * 200 / 1_000_000 * 5.0)
    
    print(f"\n{'─'*50}")
    print(f"Rows to process: {process_count}")
    print(f"Estimated cost: ${est_cost:.4f}")
    print("─" * 50)
    
    if args.test is None and row_count > 20:
        confirm = input(f"\nProcess all {row_count} rows? (y/n): ").strip().lower()
        if confirm != "y":
            print("Cancelled.")
            sys.exit(0)
    
    success, skip, error, output_path = process_file(csv_path, args.test)
    
    if args.test is None:
        os.remove(csv_path)
        print(f"\n✓ Deleted original from 4_write/")
    
    print("\n" + "=" * 50)
    print("DONE")
    print("=" * 50)
    print(f"Emails generated: {success}")
    print(f"Skipped: {skip}")
    print(f"Errors: {error}")
    print(f"\nOutput: 5_ready/{output_path.name}")
    print(f"\nNext step: Upload to Instantly")


if __name__ == "__main__":
    main()