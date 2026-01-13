#!/usr/bin/env python3
"""pullIssues.py

Script to pull all open issues from a specific Jira project with multiple Fix Versions.

This file is both:
- A CLI script (see `main()`)
- A small library used by `jiratools.py`
"""

from __future__ import annotations

import requests
import json
import argparse
import sys
import csv
from datetime import datetime


def json_dumps_pretty(data) -> str:
    return json.dumps(data, indent=2)


def build_jql(project_key: str, fix_versions: list[str]) -> str:
    """Build the JQL query used for pulling open issues for given fix versions."""
    if len(fix_versions) == 1:
        version_clause = f'fixVersion = "{fix_versions[0]}"'
    else:
        version_clause = 'fixVersion IN (' + ', '.join([f'"{v}"' for v in fix_versions]) + ')'

    return (
        f'project = "{project_key}" AND {version_clause} '
        'AND status != Closed AND status != Done AND status != Resolved'
    )


def fetch_jira_search(
    *,
    base_url: str,
    api_token: str,
    project_key: str,
    fix_versions: list[str],
    max_results: int = 1000,
) -> dict:
    """Fetch Jira search response (full response JSON dict).

    This returns the raw Jira search response structure, including the `issues` array.
    """
    jql_query = build_jql(project_key, fix_versions)
    api_endpoint = f"{base_url.rstrip('/')}/rest/api/2/search"

    params = {
        "jql": jql_query,
        "maxResults": max_results,
        "fields": "key,summary,status,assignee,priority,issuetype,created,updated,fixVersions,labels,customfield_11621,customfield_11620,customfield_11121",
    }

    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {api_token}",
    }

    response = requests.get(api_endpoint, params=params, headers=headers)
    response.raise_for_status()
    return response.json()

def get_jira_issues(base_url, username, api_token, project_key, fix_versions, output_format="console"):
    """
    Pull all open issues from a Jira project for specific fix versions.
    
    Args:
        base_url (str): The URL of your Jira instance (e.g., 'https://jira.sil.org')
        username (str): Your Jira username (email)
        api_token (str): Your Jira API token
        project_key (str): The key of the Jira project (e.g., 'PROJ')
        fix_versions (list): List of fix versions to filter by
        output_format (str): Output format - 'console', 'csv', or 'json'
    
    Returns:
        list: The list of issues matching the criteria
    """
    # Keep username for backward-compatible CLI, though auth is done via Bearer token.
    _ = username
    
    jql_query = build_jql(project_key, fix_versions)

    try:
        data = fetch_jira_search(
            base_url=base_url.rstrip('/'),
            api_token=api_token,
            project_key=project_key,
            fix_versions=fix_versions,
            max_results=1000,
        )
        issues = data.get("issues", [])
        
        # Process issues based on output format
        if output_format == "console":
            print_issues_to_console(issues, project_key, fix_versions)
        elif output_format == "csv":
            export_issues_to_csv(issues, project_key, fix_versions)
        elif output_format == "json":
            export_issues_to_json(issues, project_key, fix_versions, data)
        
        return issues
    
    except requests.exceptions.HTTPError as http_err:
        print(f"HTTP error occurred: {http_err}")
        status_code = getattr(getattr(http_err, "response", None), "status_code", None)
        if status_code == 401:
            print("Authentication failed. Check your username and API token.")
        elif status_code == 400:
            print(f"Bad request. JQL query may be invalid: {jql_query}")
        sys.exit(1)
    except requests.exceptions.ConnectionError:
        print(f"Failed to connect to {base_url}. Please check the URL and your network connection.")
        sys.exit(1)
    except requests.exceptions.RequestException as err:
        print(f"An error occurred: {err}")
        sys.exit(1)
    except json.JSONDecodeError:
        print("Failed to parse the response from Jira.")
        sys.exit(1)

def get_fix_version_name(issue):
    """Extract fix version names from an issue."""
    fix_versions = issue["fields"].get("fixVersions", [])
    if fix_versions:
        return ", ".join([v["name"] for v in fix_versions])
    return "No version"

def get_labels(issue):
    """Extract labels from an issue."""
    labels = issue["fields"].get("labels", [])
    if labels:
        return ", ".join(labels)
    return ""

def print_issues_to_console(issues, project_key, fix_versions):
    """Print issues to console in a formatted way."""
    versions_str = ", ".join(fix_versions)
    print(f"\nFound {len(issues)} open issues for {project_key} with Fix Version(s) '{versions_str}':\n")
    
    if not issues:
        print("No issues found matching the criteria.")
        return
    
    # Print header
    print(f"{'Key':<12} {'Type':<12} {'Priority':<10} {'Status':<12} {'Fix Version':<15} {'Labels':<25} {'Assignee':<20} {'Summary'}")
    print("-" * 140)
    
    # Print each issue
    for issue in issues:
        fields = issue["fields"]
        key = issue["key"]
        issue_type = fields["issuetype"]["name"] if fields.get("issuetype") else "N/A"
        priority = fields["priority"]["name"] if fields.get("priority") else "N/A"
        status = fields["status"]["name"] if fields.get("status") else "N/A"
        fix_version = get_fix_version_name(issue)
        labels = get_labels(issue)
        assignee = fields["assignee"]["displayName"] if fields.get("assignee") else "Unassigned"
        summary = fields["summary"]
        
        print(f"{key:<12} {issue_type:<12} {priority:<10} {status:<12} {fix_version:<15} {labels:<25} {assignee:<20} {summary}")

def export_issues_to_csv(issues, project_key, fix_versions):
    """Export issues to a CSV file."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    # Join multiple versions with underscore for filename
    versions_for_filename = "_".join([v.replace(" ", "") for v in fix_versions])
    filename = f"{project_key}_fixversions_{versions_for_filename}_{timestamp}.csv"
    
    with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
        fieldnames = ['Key', 'Type', 'Priority', 'Status', 'Fix Version', 'Labels', 'Assignee', 'Created', 'Updated', 'Summary']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        
        writer.writeheader()
        for issue in issues:
            fields = issue["fields"]
            writer.writerow({
                'Key': issue["key"],
                'Type': fields["issuetype"]["name"] if fields.get("issuetype") else "N/A",
                'Priority': fields["priority"]["name"] if fields.get("priority") else "N/A",
                'Status': fields["status"]["name"] if fields.get("status") else "N/A",
                'Fix Version': get_fix_version_name(issue),
                'Labels': get_labels(issue),
                'Assignee': fields["assignee"]["displayName"] if fields.get("assignee") else "Unassigned",
                'Created': fields.get("created", "N/A"),
                'Updated': fields.get("updated", "N/A"),
                'Summary': fields["summary"]
            })
    
    print(f"\nExported {len(issues)} issues to {filename}")

def export_issues_to_json(issues, project_key, fix_versions, full_data):
    """Export issues to a JSON file with full response structure."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    # Join multiple versions with underscore for filename
    versions_for_filename = "_".join([v.replace(" ", "") for v in fix_versions])
    filename = f"{project_key}_fixversions_{versions_for_filename}_{timestamp}.json"
    
    with open(filename, 'w', encoding='utf-8') as jsonfile:
        # Export the full data structure including the "issues" wrapper
        json.dump(full_data, jsonfile, indent=2)
    
    print(f"\nExported {len(issues)} issues to {filename}")

def main():
    """Main function to parse arguments and call the API function."""
    parser = argparse.ArgumentParser(description='Pull open issues from Jira for a specific project and fix version(s).')
    
    parser.add_argument('--url', required=True, help='Jira instance URL (e.g., https://jira.sil.org)')
    parser.add_argument('--username', required=True, help='Jira username (email)')
    parser.add_argument('--token', required=True, help='Jira API token')
    parser.add_argument('--project', required=True, help='Jira project key')
    parser.add_argument('--fixversion', action='append', required=True, dest='fixversions',
                        help='Fix version(s) to filter by. Can be used multiple times for multiple versions.')
    parser.add_argument('--output', choices=['console', 'csv', 'json'], default='console',
                        help='Output format (default: console)')
    
    args = parser.parse_args()
    
    get_jira_issues(
        base_url=args.url.rstrip('/'),  # Remove trailing slash if present
        username=args.username,
        api_token=args.token,
        project_key=args.project,
        fix_versions=args.fixversions,
        output_format=args.output
    )

if __name__ == "__main__":
    main()