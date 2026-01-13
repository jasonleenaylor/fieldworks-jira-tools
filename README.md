# jiratools

Small Python utilities to pull Jira issues via JQL and export a sorted CSV for review/triage.

This repo intentionally does **not** track exported Jira data (CSV/JSON) — see `.gitignore`.

## Requirements

- Python 3.x
- `requests` (only required for live Jira pulls)

Install dependency:

```powershell
python -m pip install requests
```

## Scripts

### jiratools.py (preferred)

Combined CLI that can pull from Jira and/or sort an existing JSON export to CSV.

If `--output-csv` is omitted, it writes a timestamped filename like `sortedIssues_YYYYMMDD_HHMMSS.csv`.

Offline (sort only):

```powershell
python .\jiratools.py --input-json .\export.json --output-csv .\sorted.csv --url https://jira.sil.org
```

Live pull + save JSON + output CSV:

```powershell
python .\jiratools.py \
   --url https://jira.sil.org \
   --project LT \
   --fixversion "FW 9.3" \
   --fixversion "FW 9.2" \
   --fixversion "FW 9.1" \
   --token <JIRA_API_TOKEN> \
   --save-json .\latest.json \
   --output-csv .\latest_sorted.csv
```

Env file support:

- Load defaults: `--env .\.env`
- Save current args: `--save-env .\.env` (WARNING: writes `JIRA_TOKEN`)

Supported keys:

- `JIRA_URL`
- `JIRA_PROJECT`
- `JIRA_FIXVERSIONS` (comma-separated)
- `JIRA_TOKEN`
- `JIRA_INPUT_JSON`
- `JIRA_SAVE_JSON`
- `JIRA_OUTPUT_CSV`

### pullIssues.py

Fetches open issues for a Jira project filtered by one or more Fix Versions.

It queries:

- `project = "<project>"`
- `fixVersion = ...` or `fixVersion IN (...)`
- excludes `Closed`, `Done`, `Resolved`

It requests fields needed by the sorter (`labels`, `customfield_11621`, `customfield_11620`, `customfield_11121`, etc.) and can output to:

- console (default)
- CSV
- JSON (full Jira search response structure)

Usage:

```powershell
python .\pullIssues.py \
  --url https://jira.sil.org \
  --username you@company.com \
  --token <JIRA_API_TOKEN> \
  --project LT \
  --fixversion "FW 9.3" \
  --fixversion "FW 9.2" \
  --fixversion "FW 9.1" \
  --output json
```

Notes:
- Auth uses a Bearer token via the `Authorization: Bearer ...` header.
- Output filenames are timestamped and include the project and fix versions.

### sortIssues.py

Reads a Jira issue export (JSON) and produces a sorted CSV according to a set of priority rules.

High-level sorting rules (in order):

1. Issues with label `dls-priority`
   - within these, `regression` comes first
2. Issues with label `regression`
3. Issues where both custom fields are 2 or 3:
   - `customfield_11621` (Severity/Benefit)
   - `customfield_11620` (User Impact)
4. Issues where either custom field equals 3
5. Otherwise, by Jira priority (Blocker/Critical/Major/Minor/Unprioritized)

It also uses the Rank field (`customfield_11121`) to maintain backlog ordering within priority buckets.

Usage:

```powershell
python .\sortIssues.py .\LT_fixversions_FW9.3_FW9.2_FW9.1_20251117_131149.json .\sorted.csv --jira https://jira.sil.org
```

The output CSV includes a clickable Jira link per issue.

## Typical workflow

1. Pull issues for one or more fix versions into JSON and produce a sorted CSV:

```powershell
python .\jiratools.py --env .\.env --save-json .\latest.json --output-csv .\latest_sorted.csv
```

2. If you already have a JSON export, sort it offline:

```powershell
python .\jiratools.py --input-json .\latest.json --output-csv .\latest_sorted.csv --url https://jira.sil.org
```

The older scripts (`pullIssues.py`, `sortIssues.py`) remain available for one-off use.
