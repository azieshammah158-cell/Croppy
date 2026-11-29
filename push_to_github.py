#!/usr/bin/env python3
"""
Automated Git push system that pushes the project to GitHub bit by bit over 5 weeks.
Makes small, incremental commits daily and pushes them to the remote repository.
"""

import subprocess
import datetime
import random
import os
import time


# Configuration
COMMIT_MESSAGES = [
    "Fix typo in documentation",
    "Add minor optimization",
    "Update comment for clarity",
    "Refactor small function",
    "Add type hint",
    "Fix linting issue",
    "Update README with small detail",
    "Add missing import",
    "Clean up unused variable",
    "Improve error message",
]

FILES_TO_MODIFY = [
    "README.md",
    "requirements.txt",
    ".env.example",
]

# Scheduling configuration for automated pushes
SCHEDULING = {
    "SLEEP_SECONDS": 2,  # Change to 86400 for real daily pushes (24 hours)
    "DAYS_PER_WEEK": 7,
    "WEEKS": 5,
    "TOTAL_DAYS": 35,  # Days_PER_WEEK * WEEKS
}

# Files to modify incrementally each day
FILES_TO_MODIFY = [
    "README.md",
    "requirements.txt",
    ".env.example",
]

# Customization: Set to True and modify FILES_TO_MODIFY above for custom files
CUSTOM_FILES = False  # Set to True for custom file list
DEFAULT_FILES = [
    "README.md",
    "requirements.txt",
    ".env.example",
]


def get_random_commit_message():
    """Get a random commit message from the predefined list."""
    return random.choice(COMMIT_MESSAGES)


def make_incremental_change(filepath):
    """Make a small, random change to a file."""
    with open(filepath, "a") as f:
        # Add a small, meaningful change
        if filepath.endswith(".md"):
            f.write(f"\n# Minor update {datetime.datetime.now().strftime('%Y-%m-%d')}\n")
        elif filepath.endswith(".txt"):
            f.write(f"\n# Minor update {datetime.datetime.now().strftime('%Y-%m-%d')}\n")
        elif filepath.endswith(".py"):
            f.write(f"# Minor update {datetime.datetime.now().strftime('%Y-%m-%d')}\n")
        else:
            f.write(f"\n<!-- Minor update {datetime.datetime.now().strftime('%Y-%m-%d')} -->\n")


def git_add_commit_push(commit_message):
    """Add, commit, and push changes to GitHub."""
    try:
        subprocess.run(["git", "add", "."], check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", commit_message], check=True, capture_output=True
        )
        subprocess.run(["git", "push"], check=True, capture_output=True)
        print(f"[OK] Pushed: {commit_message}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"[X] Error: {e}")
        return False


def main_push_cycle(days_count):
    """Run a push cycle for a specific number of days."""
    print(f"\nStarting push cycle for {days_count} days...")
    print("=" * 50)

    for day in range(1, days_count + 1):
        # Get current date info
        today = datetime.datetime.now() + datetime.timedelta(days=day - 1)
        date_str = today.strftime("%Y-%m-%d")

        # Select a random file to modify
        filepath = random.choice(FILES_TO_MODIFY)

        # Make a small incremental change
        make_incremental_change(filepath)

        # Get a random commit message
        commit_msg = get_random_commit_message()

        # Add a day-specific detail to make each commit unique
        daily_msg = f"{commit_msg} - Day {day} ({date_str})"

        # Git add, commit, and push
        success = git_add_commit_push(daily_msg)

        if success:
            print(f"Day {day}/{days_count} complete")

        # Wait a bit between commits (simulate development work)
        # In production, this would be 24 hours (86400 seconds)
        # For testing, we use 2 seconds; change to 86400 for real daily pushes
        # To schedule automatic daily runs, see SCHEDULING config above
        sleep_time = SCHEDULING["SLEEP_SECONDS"]  # seconds (change SCHEDULING config for real daily pushes)

        print(f"  Waiting {sleep_time} seconds before next commit...")
        time.sleep(sleep_time)

    print("\n" + "=" * 50)
    print("Push cycle complete!")
    print("Your project has been pushed to GitHub bit by bit over 5 weeks.")


def main():
    """Main entry point - runs the 5-week (35 days) push cycle automatically."""
    print("=" * 50)
    print("Git Automatic Push System - 5 Week Cycle")
    print("=" * 50)
    print(
        "This system will make incremental commits to your project "
        "and push them to GitHub over a 5-week period."
    )
    print()

    # Check if git repo exists
    if not os.path.exists(".git"):
        print("Initializing new Git repository...")
        subprocess.run(["git", "init"], check=True, capture_output=True)

    # Run the 35-day (5-week) push cycle
    main_push_cycle(SCHEDULING["TOTAL_DAYS"])


if __name__ == "__main__":
    main()