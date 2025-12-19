# Email Enrichment Pipeline

Automated system to generate personalized cold outreach emails from LinkedIn Sales Navigator exports.

## Pipeline Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│  1. LINKEDIN → VAYNE                                                │
│     Set up search criteria, export to CSV                           │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  2. DROP CSV IN stage_1_raw/                                        │
│     Run: python scripts/process.py                                  │
│                                                                     │
│     • Formats/cleans columns                                        │
│     • Dedupes against master-leads.csv                              │
│     • Deletes original                                              │
│     • Moves output to stage_2_findymail/                            │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  3. FINDYMAIL (manual)                                              │
│     Upload CSV from stage_2_findymail/                              │
│     Download result (with findymail_email column)                   │
│     Drop back in stage_2_findymail/ (replace original)              │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  4. FILTER EMAILS                                                   │
│     Run: python scripts/filter.py                                   │
│                                                                     │
│     • Removes rows without findymail_email                          │
│     • Reports discovery rate stats                                  │
│     • Replaces file in stage_2_findymail/                           │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  5. ENRICH EMAILS                                                   │
│     Run: python scripts/enrich.py                                   │
│                                                                     │
│     • Prompts to select campaign (from campaigns/*.yaml)            │
│     • Prompts to select file                                        │
│     • Generates personalized emails via Claude API                  │
│     • Deletes from stage_2                                          │
│     • Moves output to stage_3_enriched/                             │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│  6. INSTANTLY (manual)                                              │
│     Upload CSV from stage_3_enriched/                               │
│     Move file to stage_4_archived/                                  │
└─────────────────────────────────────────────────────────────────────┘
```

## Folder Structure

```
leads/
├── campaigns/              ← Campaign configs (YAML)
│   └── rfi_gc_q1.yaml
├── scripts/
│   ├── process.py          ← Format + dedup + move
│   ├── filter.py           ← Remove rows without emails
│   └── enrich.py           ← AI email generation
├── stage_1_raw/            ← Drop raw Vayne CSVs here
├── stage_2_findymail/      ← After process / before+after Findymail
├── stage_3_enriched/       ← Ready for Instantly
├── stage_4_archived/       ← Completed campaigns
├── tests/
├── master-leads.csv        ← Universal dedup list (auto-generated)
├── .env                    ← API keys
└── .gitignore
```

## Setup

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install python-dotenv anthropic pyyaml

# Add API keys to .env
echo "ANTHROPIC_API_KEY=your_key_here" > .env
```

## Usage

```bash
# Activate environment
source venv/bin/activate

# Step 1: Process raw CSV
python scripts/process.py

# Step 2: Findymail (manual upload/download)

# Step 3: Filter to emails only
python scripts/filter.py

# Step 4: Generate emails
python scripts/enrich.py

# Step 5: Upload to Instantly (manual)
```

## Campaign Configs

Create new campaigns by adding YAML files to `campaigns/`. See `rfi_gc_q1.yaml` for template.

Key sections:
- `template_email` - Structure you're aiming for
- `prompt` - Instructions to AI
- `offering` - What you're selling
- `pain_points` - Problems to reference
- `examples` - Sample emails for AI reference

## Notes

- `master-leads.csv` prevents duplicate Findymail lookups across all campaigns
- Files auto-delete and move between stages (except final archive step)
- Use `python scripts/enrich.py --test 3` to test on 3 rows before full run