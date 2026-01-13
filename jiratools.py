#!/usr/bin/env python3
"""jiratools.py

Combined CLI that can:
- Pull Jira issues (like pullIssues.py)
- Sort/export issues (like sortIssues.py)

It supports optionally loading CLI defaults from an env file and saving resolved args back to an env file.

For offline sorting from an existing JSON export, no third-party packages are required.
For live Jira pulling, `requests` is required (via `pullIssues.py`).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import sortIssues


@dataclass(frozen=True)
class Config:
    url: str
    token: str
    project: str
    fixversions: Tuple[str, ...]
    max_results: int


def _parse_env_lines(text: str) -> Dict[str, str]:
    values: Dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        # Strip surrounding quotes if present
        if (len(value) >= 2) and ((value[0] == value[-1]) and value.startswith(("\"", "'"))):
            value = value[1:-1]
        values[key] = value
    return values


def load_env_file(path: Path) -> Dict[str, str]:
    if not path.exists():
        raise FileNotFoundError(f"Env file not found: {path}")
    return _parse_env_lines(path.read_text(encoding="utf-8"))


def _split_csv_list(value: str) -> List[str]:
    items = [v.strip() for v in value.split(",")]
    return [v for v in items if v]


def apply_env_defaults(args: argparse.Namespace, env: Dict[str, str]) -> None:
    # Only fill values that the user did not provide on the CLI.
    def set_if_missing(attr: str, key: str) -> None:
        if getattr(args, attr, None):
            return
        if key in env and env[key]:
            setattr(args, attr, env[key])

    set_if_missing("url", "JIRA_URL")
    set_if_missing("token", "JIRA_TOKEN")
    set_if_missing("project", "JIRA_PROJECT")

    if not getattr(args, "fixversions", None):
        raw = env.get("JIRA_FIXVERSIONS") or env.get("JIRA_FIXVERSION")
        if raw:
            args.fixversions = _split_csv_list(raw)

    set_if_missing("input_json", "JIRA_INPUT_JSON")
    set_if_missing("save_json", "JIRA_SAVE_JSON")
    set_if_missing("output_csv", "JIRA_OUTPUT_CSV")


def save_env_file(path: Path, args: argparse.Namespace) -> None:
    # Warn: token is a secret; user explicitly asked for save support.
    lines = [
        "# jiratools arguments",
        f"JIRA_URL={args.url}",
        f"JIRA_PROJECT={args.project}",
        f"JIRA_FIXVERSIONS={','.join(args.fixversions or [])}",
        "# WARNING: secrets below",
        f"JIRA_TOKEN={args.token}",
    ]
    if args.input_json:
        lines.append(f"JIRA_INPUT_JSON={args.input_json}")
    if args.save_json:
        lines.append(f"JIRA_SAVE_JSON={args.save_json}")
    if args.output_csv:
        lines.append(f"JIRA_OUTPUT_CSV={args.output_csv}")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_config(args: argparse.Namespace) -> Config:
    missing = []
    for name in ("url", "token", "project"):
        if not getattr(args, name, None):
            missing.append(name)

    # token/url/project are not required when doing sort-only from --input-json.
    if args.input_json:
        missing = [m for m in missing if m not in ("url", "token", "project")]

    if missing:
        raise ValueError(f"Missing required argument(s): {', '.join(missing)}")

    url = (args.url or "").rstrip("/")

    return Config(
        url=url,
        token=args.token or "",
        project=args.project or "",
        fixversions=tuple(args.fixversions or ()),
        max_results=args.max_results,
    )


def default_timestamped_name(prefix: str, suffix: str) -> str:
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{ts}{suffix}"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pull Jira issues and/or sort them into a CSV in a single run."
    )

    parser.add_argument("--env", dest="env_file", help="Load defaults from env file (key=value).")
    parser.add_argument(
        "--save-env",
        dest="save_env_file",
        help="Save resolved arguments to env file (WARNING: includes token).",
    )

    parser.add_argument("--url", help="Jira instance base URL (e.g., https://jira.sil.org)")
    parser.add_argument("--token", help="Jira API token (Bearer token)")
    parser.add_argument("--project", help="Jira project key (e.g., LT)")
    parser.add_argument(
        "--fixversion",
        action="append",
        dest="fixversions",
        help="Fix version filter. Repeat for multiple versions.",
    )

    parser.add_argument(
        "--max-results",
        type=int,
        default=1000,
        help="Max results to request from Jira search API (default: 1000)",
    )

    parser.add_argument(
        "--input-json",
        help="Skip pulling from Jira; sort issues from an existing Jira JSON export.",
    )
    parser.add_argument(
        "--save-json",
        help="If pulling from Jira, also save the Jira search JSON response to this path.",
    )
    parser.add_argument(
        "--output-csv",
        help="Write sorted CSV to this path (default: sortedIssues.csv).",
    )

    args = parser.parse_args(argv)

    # Load env defaults (if provided)
    if args.env_file:
        env_path = Path(args.env_file)
        env_values = load_env_file(env_path)
        apply_env_defaults(args, env_values)

    # Provide defaults not covered by env
    if not args.output_csv:
        args.output_csv = "sortedIssues.csv"

    try:
        config = build_config(args)
    except ValueError as exc:
        print(f"Error: {exc}")
        return 2

    # Use --url as the base for issue links (optional in sort-only mode).
    issue_link_base = config.url

    # Save env (if requested) after defaults are applied
    if args.save_env_file:
        save_env_file(Path(args.save_env_file), args)
        print(f"Saved env file: {args.save_env_file}")

    # Load issues
    issues: List[dict]
    if args.input_json:
        data = sortIssues.load_json_data(args.input_json)
        if isinstance(data, dict) and "issues" in data:
            issues = data["issues"]
        elif isinstance(data, list):
            issues = data
        else:
            print(
                "Error: Invalid JSON structure. Expected an object with 'issues' array or an array of issues."
            )
            return 2
        print(f"Loaded {len(issues)} issues from {args.input_json}")
    else:
        if not config.fixversions:
            print("Error: --fixversion is required when pulling from Jira")
            return 2

        # Lazy import so sort-only mode works without `requests` installed.
        import pullIssues

        full_data = pullIssues.fetch_jira_search(
            base_url=config.url,
            api_token=config.token,
            project_key=config.project,
            fix_versions=list(config.fixversions),
            max_results=config.max_results,
        )
        issues = full_data.get("issues", [])
        print(f"Pulled {len(issues)} issues from Jira")

        if args.save_json:
            Path(args.save_json).write_text(
                pullIssues.json_dumps_pretty(full_data), encoding="utf-8"
            )
            print(f"Saved JSON: {args.save_json}")

    # Sort + export
    sorted_issues = sorted(
        issues,
        key=lambda issue: sortIssues.get_issue_priority_sort_key(issue, issue_link_base),
    )
    sortIssues.export_to_csv(sorted_issues, args.output_csv, issue_link_base)
    print(f"Exported {len(sorted_issues)} sorted issues to {args.output_csv}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
