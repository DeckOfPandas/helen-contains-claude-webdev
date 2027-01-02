# Helen Contains Claude, web dev edition

A quickstart kit for Claude Code in Docker for web projects, built to solve three problems:

1. I want Claude working on my project, not on the rest of my machine.
2. I want it to stop asking permission for things that are obviously fine, such as the clearly baffling `ls -l tmp/`.
3. One day, tired, I will say yes to `git reset --hard` or to committing my GitHub token, so don't ever ask me those questions.

The threat model is only honest mistakes. Hooks make printing the token hard, not impossible.

## 1. Boundaries

**Container.** Only the project is mounted, at `/workspace`. No home directory, no SSH keys. Claude's login and config live in a per-project Docker volume. It runs as my uid, never root, and is `--rm`, so anything installed mid-session is gone when I exit, which is the correct amount of time for a unit of my attention to exist. One container per project: parallel sessions use git worktrees. Only the ports I list are published, and only on `127.0.0.1` unless `PORTS_ON_LAN=1`.

**Network** (on by default; `run.sh --no-firewall` opens it for one run). Outbound traffic is dropped except to Anthropic, npm, GitHub, `storage.googleapis.com`, whatever the toggles need, and `EXTRA_ALLOWED_DOMAINS`. The list is baked into the image, root-owned, and the firewall script takes no arguments. It checks itself on start: example.com must fail, api.github.com must work.

**Secrets.** Claude never reads its own login (the config volume, apart from `projects/`, where memory and transcripts live), `.env` files, `.claude/settings.local.json` or a process's environment. A hook refuses those from every tool, Bash included, and refuses searches rooted above the config folder. It names paths rather than walling off everything outside the project, because a wall that can't parse a command asks about it, and those questions trained me to click Yes.

**GitHub.** Claude pushes as a separate bot account, invited only to the repos I choose. Git gets the token from a credential helper, never a URL or `.git/config`. Every wrapper checks the repo against `scripts/github.local.conf`, which is parsed, not sourced:
- `git-push-agent.sh` refuses `main` in all its spellings;
- `gh-write.sh` opens and edits PRs and issues, and can't merge, approve, close or touch settings; a repo in `PR_ONLY_REPOS` gets PRs only, and one in `ISSUE_ONLY_REPOS` issues only, for a project that supervises others;
- `gh-read.sh` sends GETs and nothing else.

## 2. No asking about obviously fine things

Most prompts are the permission checker failing to parse a command and asking just in case, which trains me to click Yes without reading properly. Inside the container, the container is the boundary, so:

- **Prompts are off in the container.** `.devcontainer/managed-settings.json` sets `bypassPermissions`, which applies only inside the image, never on the host. Pipes, chains, `cd`, shell variables, `git -C` and `sed` simply run. What the container cannot contain is held by the hooks in section 3 and by settings `deny` and `ask` rules, which Claude Code applies in every mode and to every part of a chained command. The first session in a fresh container asks once to confirm the mode.
- **GitHub still asks, unless it goes through a wrapper.** The bot token can reach other repos I use it for (`TOKEN_ALSO_REACHES`); the wrappers reach only this project's. So `gh`, `gh-agent.sh`, `git push` and `curl`/`wget` to GitHub ask first, and a script or inline program that does any of them is refused, to be run where the ask rule can show it.
- **On the host, or with prompts back on,** the allow list and the wrappers keep sessions quiet as before: read-only git, `git add --`, `git commit -F`, pytest, the screenshot tools and every wrapper. A rule ending ` *` accepts any argument, so `tests/kit/test_allow_list.py` fails on a new one until it's reviewed.
- **Checking its own work.** With `WITH_PLAYWRIGHT=1`: screenshots in Chromium and WebKit, crops, computed styles. A session-start hook says where Claude is: container or host, branch, dirty or clean, behind `main`, behind this kit, and whether the GitHub token has been checked.
- **Checking the GitHub token.** `scripts/github-token-check.sh` reads, never writes: is the agent's token fine-grained, expiring, limited to the configured repos, and unable to read admin settings, secrets or the account's keys? The first session in each clone is asked to run it, and again every 30 days or until a problem is fixed.

## 3. No asking about scary things

A dangerous command is refused, not offered as a question.
- `chmod`, `chown`, `chgrp`, `sudo`, in a command, a chain or a program Claude runs; merging and approving PRs.
- Commits or merges on `main`.
- `reset --hard`, `checkout --`, `restore`, `clean -f` over uncommitted work; `stash drop`/`clear` while stashes exist.
- Printing secrets in any of the usual ways, including from inside a script Claude wrote to get around the other guards.
- Git reads that write files or run programs (`--output`, `--ext-diff`, ...).
- A script or inline program that reaches GitHub other than through the wrappers.
- Issue or PR bursts, which get the account flagged as spam: a second may follow the first after 30 seconds, then each waits 2 minutes, and the 30-second allowance comes back after 10 quiet minutes (GitHub publishes no limit, so the kit only spaces them out). `github-public-status.sh` checks for the flag (404 logged out, 200 through the API).

Each hook's mechanism is in [`.claude/hooks/README.md`](.claude/hooks/README.md).

## Getting started

Needs Docker and `python3` on the host (WSL2 + Docker Desktop is fine).

0. **Make the project.** Create an empty repo on GitHub, with **New repository** and no template. Clone it beside a clone of the kit, and in the new one run:

       python3 ../helen-contains-claude-webdev/tools/kit/sync.py --kit ../helen-contains-claude-webdev --adopt

   Don't press **Use this template** on the kit, or copy it: its `kit/` folder marks a repo as the kit itself, so the project would think it was the kit and never sync. [Already did?](#made-from-the-template)

1. **Name it:** `python3 .devcontainer/set-project-name.py myproject` (image, container, volumes).

2. **Pick toolchains** in `.devcontainer/kit.env`:

   | Toggle | Adds |
   |---|---|
   | *(always)* | Debian bookworm, git, curl, jq, Python 3, pytest (with `-n` to run in parallel), Node, `gh`, Claude Code |
   | `WITH_RUBY=1` | Ruby, build headers, a persistent bundle cache |
   | `WITH_PLAYWRIGHT=1` | Playwright with Chromium and WebKit, npm and pip bindings |
   | `WITH_AUDIVERIS=1` | Audiveris (sheet-music PDFs to MusicXML) with its OCR model, Pillow, PyMuPDF and pypdf. x86_64 only |
   | `WITH_PY_REQS=1` | `.devcontainer/requirements.txt` (exact pins only) |

   Plus `PORTS`, `EXTRA_ALLOWED_DOMAINS` and `MOUNT_DOTFILES`. Give each project on a machine its own block of ports so they can run side by side.

3. **GitHub** (skip if Claude won't push). A bot account invited to the chosen repos, with a classic PAT (`repo`, plus `workflow` to touch `.github/workflows/`). Then two gitignored files, the only per-machine setup a project needs:
   - `.claude/settings.local.json`, from `settings.local.example.json`, holding the token;
   - `scripts/github.local.conf`, from `scripts/github.conf`: owner, repos, bot account, and optionally `MAIN_PUSH_REPOS`, `PR_ONLY_REPOS`, `ISSUE_ONLY_REPOS` and `NESTED_DIRS` (gitignored clones inside the project, such as a private drafts repo; paths may nest). Worktrees read the main checkout's copy.

4. **Fill in `CLAUDE.md`'s "This project" section.** The kit's rules arrive via `@.claude/kit/RULES.md`.

5. **Run:** `bash .devcontainer/run.sh`, then `claude` or `claude --worktree whatever`. Logging in (via Anthropic) is only required once per project. `--rebuild` starts from scratch. VS Code's **Reopen in Container** uses the same image.

Handy hint: **to pin the Claude Code version**, `PIN_CLAUDE_CODE=2.1.0 bash .devcontainer/run.sh`.

## Staying in step

`kit/manifest` gives every file one owner: kit files arrive by sync, project files are never touched, and `.claude/settings.json` and `devcontainer.json` are generated from a kit part plus `settings.project.json` and `kit.env`.

- **Sync:** tell Claude "sync the kit" (`/kit-sync`). One PR, or nothing if the kit hasn't moved.
- **Editing a kit file in a project** turns the suite red. Change it in the kit, then sync.
- **A file the project must own outright** goes in `.claude/kit/watched`: never overwritten, and the sync report says when the kit's version moves.
- **A Jekyll site** must exclude `scripts`, `tests` and `tools`; a test checks.
- **Never start Claude inside a nested clone.** No rules or hooks load there, and the image warns you.

### Made from the template

A project made with **Use this template**, or by copying the kit, starts with "this repo is the kit" at session start. To turn it into a project, on a branch of it and before writing any `CLAUDE.md` or README of its own, with the kit cloned beside it:

    rm -r kit README.md docs/maintaining-the-kit.md CLAUDE.md
    python3 tools/kit/sync.py --kit ../helen-contains-claude-webdev --adopt
    python3 .devcontainer/set-project-name.py myproject

Adopting replaces any kit file the project has changed; add `--dry-run` to list them first. Then carry on from step 2 of Getting started.

## Easy to get wrong

- **A hook change takes effect from the checkout the session started in**, usually `main`. A branch that fixes a guard is still guarded by the old one until it's merged and pulled.
- **Pushing `.github/workflows/`** needs the `workflow` scope.
- **A Pages workflow publishes nothing** until Settings → Pages → Source is GitHub Actions.
- **The firewall allows GitHub by its published ranges** (`api.github.com/meta`) and resolves every other host once. If another host's CDN rotates, `sudo /usr/local/bin/init-firewall.sh` re-resolves; it is safe to re-run while the firewall is live.
- **Upstream base-image and apt changes don't trigger a rebuild.** Use `--rebuild`.
- **To try a branch's container changes**, run its worktree's `run.sh` from the host.
- **`.devcontainer/kit.local.env`** (gitignored) can override `PROJECT_NAME`, `PORTS` and `PORTS_ON_LAN` for one machine. Name and ports are mostly for the kit's own checkout; a project should commit both.
- **VS Code:** export `AGENT_GH_TOKEN` in the shell it starts from. VS Code starts its container itself, so it runs without the firewall.

Working on the kit itself: [`docs/maintaining-the-kit.md`](docs/maintaining-the-kit.md).
