"""Check what the agent account's GitHub token can reach, reading only.

USAGE:  python3 scripts/github_token_check.py <gh-agent> <owner> <agent-user> <record> <repo>...

Called by scripts/github-token-check.sh, which reads the GitHub config. Every
call is a GET through <gh-agent>; nothing is written to GitHub and the token
is never printed. A token is safe when it is fine-grained, expires, reaches
the configured repos and nothing else, and can read no admin setting (webhooks,
deploy keys, Actions secrets or permissions) nor the account's keys or emails:
it cannot read them, so it cannot change them. The verdict goes to <record>
as JSON, for session-ground-truth.py. Exit 0 safe, 1 problems, 2 not checked.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

EXPIRY_WARNING_DAYS = 14
# endpoint under repos/<owner>/<repo>/ -> what a 200 there shows the token holds
REPO_PROBES = {
    "hooks": "Webhooks access",
    "keys": "Administration access (deploy keys)",
    "actions/permissions": "Administration access (Actions settings)",
    "actions/secrets": "Secrets access",
}
ACCOUNT_PROBES = {
    "user/keys": "account access to SSH keys",
    "user/emails": "account access to email addresses",
}
STATUS = re.compile(r"^HTTP/[\d.]+\s+(\d{3})")
GH_STATUS = re.compile(r"\(HTTP (\d{3})\)")


def get(gh_agent: str, endpoint: str) -> tuple[int | None, dict[str, str], str]:
    """(status, headers lower-cased, body) of one GET; status None when no
    answer came back at all."""
    try:
        done = subprocess.run(["sh", gh_agent, "api", "-i", "--method", "GET", endpoint],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None, {}, ""
    head, _, body = done.stdout.replace("\r\n", "\n").partition("\n\n")
    lines = head.splitlines()
    status = None
    if lines and STATUS.match(lines[0]):
        status = int(STATUS.match(lines[0]).group(1))
    elif GH_STATUS.search(done.stderr):
        status = int(GH_STATUS.search(done.stderr).group(1))
    headers = {}
    for line in lines[1:]:
        key, sep, value = line.partition(":")
        if sep:
            headers[key.strip().lower()] = value.strip()
    return status, headers, body


def check(gh_agent: str, owner: str, agent_user: str, repos: list[str],
          now: datetime) -> tuple[list[str], list[str]] | None:
    """(facts, problems), or None when GitHub could not be asked."""
    facts, problems = [], []
    status, headers, body = get(gh_agent, "user")
    if status is None:
        return None
    if status != 200:
        return [], [f"the token was refused (HTTP {status}): it is missing, expired or revoked"]
    try:
        login = json.loads(body).get("login")
    except (ValueError, AttributeError):
        login = None
    facts.append(f"account: {login}")
    if str(login).lower() != agent_user.lower():                # GitHub logins ignore case
        problems.append(f"the token belongs to {login}, not GH_AGENT_USER {agent_user}")

    if "x-oauth-scopes" in headers:
        scopes = headers["x-oauth-scopes"] or "none"
        facts.append(f"type: classic (scopes: {scopes})")
        problems.append("a classic token reaches every repository the account can: make a "
                        "fine-grained one limited to the configured repos, or, where the "
                        "repos' owner is a personal account a fine-grained token cannot "
                        "reach, take the agent account off every other repository")
    else:
        facts.append("type: fine-grained")

    expiry = headers.get("github-authentication-token-expiration")
    if not expiry:
        problems.append("the token never expires: give it an expiry date")
    else:
        try:
            when = datetime.strptime(expiry.replace(" UTC", ""), "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            days = (when - now).days
            facts.append(f"expires: {when.date()} ({days} days)")
            if days < EXPIRY_WARNING_DAYS:
                problems.append(f"the token expires in {days} days: renew it")
        except ValueError:
            facts.append(f"expires: {expiry}")

    status, _, body = get(gh_agent, "user/repos?per_page=100")
    try:
        reached = sorted(r["full_name"] for r in json.loads(body)) if status == 200 else None
    except (ValueError, KeyError, TypeError):
        reached = None
    wanted = sorted(f"{owner}/{r}" for r in repos)
    if reached is None:
        problems.append(f"could not list the repositories the token reaches (HTTP {status})")
    else:
        extra = [r for r in reached if r not in wanted]
        facts.append(f"reaches: {', '.join(reached) or 'nothing listed'}")
        if extra:
            problems.append(f"it reaches {len(extra)} repositories beyond the configured ones: "
                            f"{', '.join(extra[:10])}{' ...' if len(extra) > 10 else ''}")

    for repo in repos:
        status, _, _ = get(gh_agent, f"repos/{owner}/{repo}")
        if status != 200:
            problems.append(f"it cannot read {owner}/{repo} (HTTP {status}), a configured repo")
            continue
        for probe, what in REPO_PROBES.items():
            if get(gh_agent, f"repos/{owner}/{repo}/{probe}")[0] == 200:
                problems.append(f"it has {what} on {repo}: it needs none")
    for probe, what in ACCOUNT_PROBES.items():
        if get(gh_agent, probe)[0] == 200:
            problems.append(f"it has {what}: it needs none")
    if not any(p.startswith("it has") for p in problems):
        facts.append("admin settings, secrets, and the account's keys and emails: none readable")
    return facts, problems


def main(argv: list[str]) -> int:
    if len(argv) < 5:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    gh_agent, owner, agent_user, record, *repos = argv
    now = datetime.now(timezone.utc)
    result = check(gh_agent, owner, agent_user, repos, now)
    if result is None:
        print("github token: NOT CHECKED -- GitHub did not answer (offline, or gh is missing)")
        return 2
    facts, problems = result
    for line in facts:
        print(f"  {line}")
    verdict = "safe" if not problems else "PROBLEMS"
    print(f"github token: {verdict}")
    for line in problems:
        print(f"  - {line}")
    try:
        Path(record).parent.mkdir(parents=True, exist_ok=True)
        Path(record).write_text(json.dumps({"checked": now.isoformat(timespec="seconds"),
                                            "problems": problems}) + "\n", encoding="utf-8")
    except OSError as error:
        print(f"  (the result could not be recorded in {record}: {error})")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
