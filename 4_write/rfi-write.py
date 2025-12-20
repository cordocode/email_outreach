"""
rfi-write.py - Generate RFI cold emails using Claude AI

Reads enriched CSV from 4_write/, generates personalized emails
based on 3 archetypes, and moves to 5_ready/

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
MAX_TOKENS = 500
TEMPERATURE = 0.8


# ==============================================================================
# ARCHETYPES
# ==============================================================================

# Keywords to detect archetype from job title
ARCHETYPE_KEYWORDS = {
    "operator": [
        "coo", "chief operating", "vp op", "vice president op", "director of op",
        "operations manager", "ops manager", "operations director"
    ],
    "builder": [
        "project manager", "pm", "project exec", "superintendent", "site manager",
        "field manager", "construction manager", "estimator", "preconstruction"
    ],
    "owner": [
        "ceo", "chief executive", "president", "founder", "owner", "principal",
        "managing partner", "partner"
    ]
}

def detect_archetype(job_title: str) -> str:
    """Detect archetype from job title. Default to 'builder' if unclear."""
    title_lower = job_title.lower() if job_title else ""
    
    for archetype, keywords in ARCHETYPE_KEYWORDS.items():
        for keyword in keywords:
            if keyword in title_lower:
                return archetype
    
    return "builder"  # Default - most common


# ==============================================================================
# CAMPAIGN COPY
# ==============================================================================

OFFERING = """
We're an integration company. We connect AI to YOUR project data - drawings, 
specs, submittals, past RFIs - so PMs can search everything instantly instead 
of digging through folders and email threads. Works with Procore, shared drives, 
whatever you're already using. Nothing new to learn.
"""

# The Operator - cares about systems, efficiency, time back
TEMPLATE_OPERATOR = """Hey {first_name},

{personalized_opener}

At {company}'s size, your PMs are probably burning {rfi_hours_per_week}+ hours a week just on RFI logistics. Receive, log, route, chase, relay. Repeat. That's {rfi_annual_hours:,} hours a year on admin that doesn't build anything.

Everyone's pitching AI tools right now. We're not that. We're an integration company - we connect AI to your actual project data so PMs can search drawings, specs, and past RFIs instantly. No new platform. Plugs into whatever you're already using.

If you're skeptical, I get it. But if this could work, the math is hard to ignore.

Worth a 15-min look?"""

# The Builder - in the trenches, feels the pain daily
TEMPLATE_BUILDER = """Hey {first_name},

{personalized_opener}

You're probably spending {rfi_hours_per_week}+ hours a week on RFI admin. Logging, routing, chasing responses, searching through folders for answers that already exist somewhere. It's brutal.

I know everyone's selling AI right now. This isn't another tool you have to learn. We build integrations that let you search all your project docs - drawings, specs, past RFIs - from one place. Ask a question, get the answer. Works with Procore, email, shared drives.

Half the time the answer's already in your docs. The other half, at least you're not digging.

Is RFI turnaround eating your week right now?"""

# The Owner - cares about money, growth, competitive edge
TEMPLATE_OWNER = """Hey {first_name},

{personalized_opener}

Quick math on {company}: at your volume, you're likely processing {rfi_annual_rfis}+ RFIs a year. That's {rfi_annual_hours:,} hours of PM time on receive-log-route-relay. Just admin. Before submittals, before change orders, before the actual building.

Everyone's got an AI pitch right now. We're not a tool company - we're integrators. We connect AI to your actual project data so it can surface answers from your drawings, specs, and past RFIs. Your data, not generic training.

If it works, you're buying back PM capacity without adding headcount. If it doesn't, you've lost 15 minutes.

Worth a look?"""

# Fallback for tier 3 (no data)
TEMPLATE_FALLBACK = """Hey {first_name},

{personalized_opener}

Mid-sized GCs like {company} typically burn 600+ hours a year on RFI admin. That's 15 weeks of PM time on receive-log-route-relay. Just pushing paper.

I know everyone's selling AI tools right now. We're different - we're an integration company. We connect AI to your actual project docs so PMs can search drawings, specs, and past RFIs instantly. Your data, not generic training. Plugs into whatever you're already using.

Half skeptical? Makes sense. But if this could work, the value's there.

Is RFI turnaround something you've been thinking about?"""


PROMPT_INSTRUCTIONS = """You are writing a cold email for {first_name}, a {archetype_label} at {company}.

THEIR COMPANY DESCRIPTION:
{company_description}

YOUR TASK:
1. Write a personalized opener (1-2 sentences max) that references something specific about their company from the description above. This should feel like you actually looked them up. If the description is empty or generic, use something about their role or industry instead.

2. Then use the template below - keep the structure, stats, and objection-handling exactly as written. Only adjust for natural flow.

TEMPLATE TO USE:
{template}

RULES:
- The personalized opener should be specific and observational, not complimentary
- Do NOT change the calculated numbers
- Do NOT add exclamation marks
- Do NOT add "hope this finds you well" or any filler
- Do NOT add a sign-off or signature
- Keep it under 100 words total
- Sound like a person who did 2 minutes of research, not a marketer
- Match the company's tone if they seem formal/casual based on description

OUTPUT FORMAT:
Just write the email. No preamble, no "Here's the email:", just the email itself."""


# ==============================================================================
# EMAIL GENERATION
# ==============================================================================

def get_archetype_label(archetype: str) -> str:
    """Human-readable archetype label."""
    labels = {
        "operator": "operations leader",
        "builder": "project manager",
        "owner": "company leader"
    }
    return labels.get(archetype, "construction professional")


def get_template(archetype: str, tier: int) -> str:
    """Get template based on archetype and data tier."""
    if tier == 3:
        return TEMPLATE_FALLBACK
    
    templates = {
        "operator": TEMPLATE_OPERATOR,
        "builder": TEMPLATE_BUILDER,
        "owner": TEMPLATE_OWNER
    }
    return templates.get(archetype, TEMPLATE_BUILDER)


def build_prompt(row: dict) -> str:
    """Build the full prompt for Claude."""
    first_name = row.get("first_name", "").strip()
    company = row.get("company", "").strip()
    job_title = row.get("job_title", "").strip()
    company_desc = row.get("company_description", "").strip()
    
    tier = int(row.get("rfi_data_tier", 3) or 3)
    archetype = detect_archetype(job_title)
    archetype_label = get_archetype_label(archetype)
    template = get_template(archetype, tier)
    
    # Pre-fill template with data (except personalized_opener)
    format_dict = {
        "first_name": first_name,
        "company": company,
        "rfi_employee_count": row.get("rfi_employee_count", ""),
        "rfi_revenue_millions": row.get("rfi_revenue_millions", ""),
        "rfi_annual_rfis": row.get("rfi_annual_rfis", ""),
        "rfi_annual_hours": int(row.get("rfi_annual_hours", 0) or 0),
        "rfi_annual_cost": int(row.get("rfi_annual_cost", 0) or 0),
        "rfi_hours_per_week": row.get("rfi_hours_per_week", ""),
        "personalized_opener": "{personalized_opener}",  # AI fills this
    }
    
    filled_template = template.format(**format_dict)
    
    prompt = PROMPT_INSTRUCTIONS.format(
        first_name=first_name,
        archetype_label=archetype_label,
        company=company,
        company_description=company_desc[:800] if company_desc else "(No description available)",
        template=filled_template
    )
    
    return prompt, archetype


def generate_email(row: dict) -> tuple[str, str, str]:
    """
    Generate email for a lead.
    Returns: (email_text, status, archetype)
    """
    email_address = row.get("findymail_email", "").strip()
    if not email_address:
        return "", "no_email", ""
    
    first_name = row.get("first_name", "").strip()
    company = row.get("company", "").strip()
    
    if not first_name or not company:
        return "", "missing_data", ""
    
    prompt, archetype = build_prompt(row)
    
    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
            messages=[{"role": "user", "content": prompt}]
        )
        
        email_text = response.content[0].text.strip()
        return email_text, "success", archetype
        
    except anthropic.RateLimitError:
        print("    Rate limited, waiting 60s...")
        time.sleep(60)
        return generate_email(row)
        
    except Exception as e:
        print(f"    API Error: {str(e)[:100]}")
        return "", "error", ""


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


def process_file(csv_path: Path, limit: int = None) -> tuple[int, int, int, dict, Path]:
    """
    Process CSV, generate emails.
    Returns: (success_count, skip_count, error_count, archetype_counts, output_path)
    """
    # Read
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)
    
    # Add output columns
    for col in ["generated_email", "write_status", "archetype", "written_at"]:
        if col not in fieldnames:
            fieldnames.append(col)
    
    output_path = OUTPUT_DIR / csv_path.name
    
    total = len(rows) if limit is None else min(limit, len(rows))
    success_count = 0
    skip_count = 0
    error_count = 0
    archetype_counts = {"operator": 0, "builder": 0, "owner": 0}
    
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
        
        email_text, status, archetype = generate_email(row)
        
        row["generated_email"] = email_text
        row["write_status"] = status
        row["archetype"] = archetype
        row["written_at"] = datetime.now().isoformat()
        
        if status == "success":
            success_count += 1
            archetype_counts[archetype] = archetype_counts.get(archetype, 0) + 1
            print(f"✓ (T{tier}/{archetype[0].upper()})")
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
    
    return success_count, skip_count, error_count, archetype_counts, output_path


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
    est_cost = (process_count * 1200 / 1_000_000 * 1.0) + (process_count * 300 / 1_000_000 * 5.0)
    
    print(f"\n{'─'*50}")
    print(f"Rows to process: {process_count}")
    print(f"Estimated cost: ${est_cost:.4f}")
    print("─" * 50)
    
    if args.test is None and row_count > 20:
        confirm = input(f"\nProcess all {row_count} rows? (y/n): ").strip().lower()
        if confirm != "y":
            print("Cancelled.")
            sys.exit(0)
    
    success, skip, error, archetype_counts, output_path = process_file(csv_path, args.test)
    
    if args.test is None:
        os.remove(csv_path)
        print(f"\n✓ Deleted original from 4_write/")
    
    print("\n" + "=" * 50)
    print("DONE")
    print("=" * 50)
    print(f"Emails generated: {success}")
    print(f"Skipped: {skip}")
    print(f"Errors: {error}")
    print(f"\nArchetype breakdown:")
    print(f"  Operators: {archetype_counts.get('operator', 0)}")
    print(f"  Builders:  {archetype_counts.get('builder', 0)}")
    print(f"  Owners:    {archetype_counts.get('owner', 0)}")
    print(f"\nOutput: 5_ready/{output_path.name}")
    print(f"\nNext step: Upload to Instantly")


if __name__ == "__main__":
    main()