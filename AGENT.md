# Agent guide (jiratools)

This repo contains small, script-oriented Python utilities for pulling Jira issues and producing sorted CSV exports.

## Goals

- Keep scripts easy to run from the command line on Windows.
- Avoid committing generated artifacts (CSV/JSON outputs) or secrets.
- Prefer small, focused changes over large refactors.

## Repo conventions

- Entry points are plain Python scripts (no package install required).
- Always guard CLI execution with `if __name__ == "__main__":`.
- Keep network calls isolated so sorting can be tested offline from saved JSON.

## Credentials & secrets

- Jira tokens are secrets. Never hardcode them.
- Support loading arguments from an env file (e.g. `.env`) and saving args to an env file for convenience.
- Ensure env files remain ignored by git (`.gitignore` already covers `.env*` / `*.env`).

## Coding style

- Keep code compatible with Python 3.9+.
- Use `argparse` for CLI.
- Prefer pure functions where practical (`parse_env_file`, `sort_issues`, etc.).
- Use explicit error messages + non-zero exit codes for failures.

## Common tasks

### Run pull-only (live Jira)

```powershell
python .\pullIssues.py --url https://jira.sil.org --username you@company.com --token <TOKEN> --project LT --fixversion "FW 9.3" --output json
```

### Run sort-only (offline)

```powershell
python .\sortIssues.py .\some_export.json .\sorted.csv --jira https://jira.sil.org
```

### Combined run (preferred)

```powershell
python .\jiratools.py --env .\.env --save-json .\export.json --output-csv .\sorted.csv
```

## Adding new features

