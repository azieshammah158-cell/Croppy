#!/usr/bin/env python3
"""Publish this project to GitHub one stage at a time.

Each stage adds a real group of project files and makes one commit dated
today. Run a single stage per day so the upload happens gradually:

    python tools/push_stages.py status
    python tools/push_stages.py 1
    python tools/push_stages.py 2      # next day

The remote and branch can be overridden with environment variables:

    CROPPY_REMOTE_URL   (default: https://github.com/azieshammah158-cell/Croppy.git)
    CROPPY_BRANCH       (default: main)
"""

import os
import subprocess
import sys

REMOTE_NAME = "origin"
REMOTE_URL = os.environ.get(
    "CROPPY_REMOTE_URL", "https://github.com/azieshammah158-cell/Croppy.git"
)
BRANCH = os.environ.get("CROPPY_BRANCH", "main")

# Ordered stages. Every path is a real part of the project; nothing here
# exists only to create a commit.
STAGES = {
    1: (
        "Set up Django project config, accounts app, and base templates",
        [
            ".gitignore",
            ".env.example",
            "manage.py",
            "config/",
            "accounts/",
            "templates/base.html",
            "templates/includes/",
            "templates/accounts/",
            "static/css/site.css",
        ],
    ),
    2: (
        "Add farms app for farm, field, and crop management",
        ["farms/", "templates/farms/"],
    ),
    3: (
        "Add disease knowledge base app",
        ["knowledge/", "templates/knowledge/"],
    ),
    4: (
        "Add ML diagnosis backends and diagnosis API",
        ["diagnosis/"],
    ),
    5: (
        "Add disease reports with diagnosis workflow and CSV export",
        ["reports/", "templates/reports/"],
    ),
    6: (
        "Add dashboard with outbreak alerts and seed_db command",
        ["dashboard/", "templates/dashboard/", "management/"],
    ),
    7: (
        "Add test suite, project docs, and publishing tooling",
        ["tests/", "pytest.ini", "README.md", "tools/"],
    ),
}


def git(*args, check=True):
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed:\n{result.stderr or result.stdout}")
    return result


def current_branch():
    return git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()


def branch_exists(name):
    return git("rev-parse", "--verify", "--quiet", name, check=False).returncode == 0


def ensure_remote():
    existing = git("remote", check=False).stdout.split()
    if REMOTE_NAME in existing:
        git("remote", "set-url", REMOTE_NAME, REMOTE_URL)
    else:
        git("remote", "add", REMOTE_NAME, REMOTE_URL)


def switch_to_publish_branch():
    """Check out the publish branch, creating it without parents for stage 1."""
    if current_branch() == BRANCH:
        return
    if branch_exists(BRANCH):
        git("checkout", BRANCH)
        return
    git("checkout", "--orphan", BRANCH)
    # Unstage everything but leave the files on disk; stages re-add them.
    git("rm", "-r", "-f", "--cached", ".", check=False)


def stage_is_done(number, message):
    return git("log", "--format=%s", check=False).stdout.splitlines().count(message) > 0


def run_stage(number):
    if number not in STAGES:
        sys.exit(f"Unknown stage {number}. Valid stages: {sorted(STAGES)}")
    message, paths = STAGES[number]
    if stage_is_done(number, message):
        sys.exit(f"Stage {number} is already committed.")

    ensure_remote()
    switch_to_publish_branch()

    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        sys.exit(f"Stage {number} is missing files: {', '.join(missing)}")

    for path in paths:
        git("add", "--", path)

    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        sys.exit(f"Stage {number} has nothing new to commit.")

    git("commit", "-m", message)
    push = git("push", "-u", REMOTE_NAME, BRANCH, check=False)
    if push.returncode != 0:
        print(f"Stage {number} committed locally: {message}")
        print("Push failed. Check your GitHub login, then run:")
        print(f"    git push -u {REMOTE_NAME} {BRANCH}")
        sys.exit(push.stderr or push.stdout)
    print(f"Stage {number} pushed: {message}")


def show_status():
    print(f"Remote : {REMOTE_NAME} -> {REMOTE_URL}")
    print(f"Branch : {BRANCH}\n")
    for number in sorted(STAGES):
        message, paths = STAGES[number]
        done = stage_is_done(number, message)
        print(f"[{'x' if done else ' '}] {number}. {message}")
        for path in paths:
            print(f"        {path}")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    arg = sys.argv[1]
    if arg == "status":
        show_status()
    elif arg.isdigit():
        run_stage(int(arg))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
