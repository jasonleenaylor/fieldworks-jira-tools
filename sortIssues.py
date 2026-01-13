#!/usr/bin/env python3
"""
Script to sort Jira issues from a JSON file according to complex priority rules.

Sorts by:
1. Highest priority: Issues with "dls-priority" label
2. Second highest: Issues with "regression/new_feature_bug" label (within dls-priority, regressions come first)
3. High priority: Issues with both custom fields (Severity/Benefit and User Impact) having values 2 or 3
4. Medium-high priority: Issues with one of the impact or severity scores equal to 3
5. Normal priority: All other issues sorted by their standard priority

Outputs a CSV with issue ID, summary, and link to the Jira issue.
"""

import json
import csv
import sys
import argparse

def load_json_data(file_path):
    """Load JSON data from a file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except json.JSONDecodeError:
        print(f"Error: {file_path} is not valid JSON")
        sys.exit(1)
    except FileNotFoundError:
        print(f"Error: File {file_path} not found")
        sys.exit(1)

def get_custom_field_value(fields, field_id):
    """
    Extract numeric value from a custom field.
    Returns -1 if the field is not found or not a number.
    """
    field_value = fields.get(field_id)
    
    # Handle different types of custom fields
    if field_value is None:
        return -1
    
    # Try to extract a numeric value
    try:
        if isinstance(field_value, (int, float)):
            return field_value
        elif isinstance(field_value, dict) and "value" in field_value:
            # For select/option fields that have a value property
            value_str = field_value.get("value", "")
            # Try to convert to int if it's a number
            if value_str.isdigit():
                return int(value_str)
            return -1
        elif isinstance(field_value, str) and field_value.isdigit():
            return int(field_value)
        else:
            return -1
    except (ValueError, AttributeError):
        return -1

def has_label(issue, label_name):
    """Check if an issue has a specific label."""
    fields = issue.get("fields", {})
    labels = fields.get("labels", [])
    
    # Labels can be a list of strings or a list of label objects
    if isinstance(labels, list):
        for label in labels:
            if isinstance(label, str):
                if label.lower() == label_name.lower():
                    return True
            elif isinstance(label, dict) and "name" in label:
                if label["name"].lower() == label_name.lower():
                    return True
    
    return False

def get_issue_priority_sort_key(issue, jira_instance):
    fields = issue.get("fields", {})
    key = issue.get("key", "")

    # Check for DLS priority label (highest priority)
    has_dls_priority = has_label(issue, "dls-priority")
    
    # Check for regression label
    has_regression = has_label(issue, "regression")

    # Get Rank (Backlog order)
    rank = fields.get("customfield_11121", "")

    # Get values from custom fields
    severity_benefit = get_custom_field_value(fields, "customfield_11621")
    user_impact = get_custom_field_value(fields, "customfield_11620")

    # Get priority and status
    priority_name = fields.get("priority", {}).get("name", "Unprioritized").lower()
    status_name = fields.get("status", {}).get("name", "").lower()

    # Map priority names to numeric values (higher = more important)
    priority_map = {
        "blocker": 5,
        "critical": 4,
        "major": 3,
        "minor": 2,
        "unprioritized": 1
    }
    priority_value = priority_map.get(priority_name, 0)

    # Condition 0: DLS priority issues (highest priority)
    if has_dls_priority:
        return (0, 0 if has_regression else 1, rank, priority_value)

    # Condition 1: Regression issues (second highest)
    if has_regression:
        return (1, rank, priority_value)

    # Condition 2: Both custom fields are 2 or 3
    if (severity_benefit in [2, 3]) and (user_impact in [2, 3]):
        return (2, rank, priority_value)

    # Condition 3: One of the impact or severity scores is 3
    if severity_benefit == 3 or user_impact == 3:
        return (3, rank, priority_value)    
    
    # Default case: Sort by standard priority
    return (4, rank, priority_value)


def export_to_csv(sorted_issues, output_file, jira_instance):
    """Export sorted issues to a CSV file, including labels and priority information."""
    with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)

        # Write header
        writer.writerow(['Issue ID', 'Summary', 'Jira Link', 'Has DLS Priority', 'Regression/Incomplete Feature', 'Severity/Benefit', 'User Impact', 'Priority', 'Labels'])

        # Write each issue
        for issue in sorted_issues:
            key = issue.get("key", "")
            fields = issue.get("fields", {})
            summary = fields.get("summary", "")

            # Create link to Jira issue
            link = f"{jira_instance}/browse/{key}" if jira_instance else key

            # Get custom field values for reference
            severity_benefit = get_custom_field_value(fields, "customfield_11621")
            user_impact = get_custom_field_value(fields, "customfield_11620")
            
            # Get rank
            rank = fields.get("customfield_11121", "")

            # Get priority name
            priority_name = fields.get("priority", {}).get("name", "")

            # Check for labels
            has_dls = has_label(issue, "dls-priority")
            has_regression_label = has_label(issue, "regression") or has_label(issue, "new_feature_bug")
            
            # Get all labels for display
            labels = fields.get("labels", [])
            if isinstance(labels, list):
                label_names = []
                for label in labels:
                    if isinstance(label, str):
                        label_names.append(label)
                    elif isinstance(label, dict) and "name" in label:
                        label_names.append(label["name"])
                labels_str = ", ".join(label_names)
            else:
                labels_str = ""

            # Write to CSV
            writer.writerow([key, summary, link, has_dls, has_regression_label, severity_benefit, user_impact, priority_name, labels_str])

def main():
    """Main function to parse arguments and process the data."""
    parser = argparse.ArgumentParser(description='Sort Jira issues from JSON file and export to CSV.')
    
    parser.add_argument('input_file', help='JSON file containing Jira issues')
    parser.add_argument('output_file', help='Output CSV file name')
    parser.add_argument('--jira', default='https://jira.sil.org', help='Jira instance URL (default: https://jira.sil.org)')
    
    args = parser.parse_args()
    
    # Load JSON data
    data = load_json_data(args.input_file)
    
    # Extract issues from the data structure
    issues = []
    if isinstance(data, dict) and "issues" in data:
        issues = data["issues"]
    elif isinstance(data, list):
        issues = data
    else:
        print("Error: Invalid JSON structure. Expected an object with 'issues' array or an array of issues.")
        sys.exit(1)
    
    print(f"Loaded {len(issues)} issues from {args.input_file}")
    
    # Sort issues based on priority rules
    sorted_issues = sorted(issues, key=lambda issue: get_issue_priority_sort_key(issue, args.jira))
    
    # Export to CSV
    export_to_csv(sorted_issues, args.output_file, args.jira)
    print(f"Exported {len(sorted_issues)} sorted issues to {args.output_file}")

if __name__ == "__main__":
    main()