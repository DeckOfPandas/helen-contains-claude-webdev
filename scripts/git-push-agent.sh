#!/bin/sh
# Push as the agent account over HTTPS, without naming the credential and
# without it ever being in a URL. An SSH `origin` has no key in the container,
# so the URL is built here.
#
# USAGE:
#   sh scripts/git-push-agent.sh <branch>:<branch> [repo] [dir]
#   sh scripts/git-push-agent.sh :<branch>              # delete a remote branch
#
# `repo` defaults to the first of GH_REPOS; `dir` is the checkout to push FROM
# and defaults to here. Nothing checks that the two match: pushing from a
# nested clone of another repo, give both.
#
# A push that succeeds is recorded in `dir` as origin/<branch>, and a deletion
# removes that, so `git log origin/<branch>..HEAD` lists what is not pushed.
#
# REFUSES: a destination of `main` or `master` however spelled (`x:main`,
# `+x:main`, `x:refs/heads/main`, `:main`), unless the repo is in
# MAIN_PUSH_REPOS; a refspec with no colon, since a bare name or HEAD pushes to
# whatever is checked out; one starting `-`; a repo outside GH_REPOS; and a
# `dir` that is absolute, contains `..` or starts `-`.
#
# GitHub itself refuses a push that adds or changes a file under
# .github/workflows/ unless the token has the `workflow` scope (README.md,
# "GitHub agent account"). The refusal names the scope; the fix is a new token,
# not a retry.
set -eu

WRAPPER=git-push-agent.sh
here="$(cd "$(dirname "$0")" && pwd)"
. "$here/_github_conf.sh"
load_conf

[ "$#" -ge 1 ] && [ "$#" -le 3 ] || refuse "usage: sh scripts/git-push-agent.sh <branch>:<branch> [repo] [dir]"
refspec="$1"
repo="${2:-$DEFAULT_REPO}"
dir="${3:-.}"

case "$refspec" in
  -*) refuse "'$refspec' starts with '-', which git would read as an option" ;;
  *:*) ;;
  *) refuse "give the refspec as <branch>:<branch>, never a bare name or HEAD" ;;
esac
check_repo "$repo"
check_dir "$dir"

destination="${refspec##*:}"
case "$destination" in
  main | */main | master | */master)
    # shellcheck disable=SC2086
    in_list "$repo" $MAIN_PUSH_REPOS \
      || refuse "that pushes to $repo's $destination, which only moves by a merged PR (MAIN_PUSH_REPOS in $conf_name)" ;;
esac

source="${refspec%%:*}"
source="${source#+}"
sha=""
if [ -n "$source" ]; then
  # Read before the push, so a commit made meanwhile is not recorded as sent.
  sha="$(git -C "$dir" rev-parse --verify --quiet "$source^{commit}" 2>/dev/null || true)"
fi

set -- git -C "$dir" \
  -c "credential.helper=!sh '${here}/git-credential-agent-token.sh'" \
  push "https://github.com/$GH_OWNER/${repo}.git" "$refspec"
[ -z "${AGENT_WRAPPER_DRY_RUN:-}" ] || run_or_print "$@"
"$@"

# Git records a push as origin/<branch> only when it goes to a named remote,
# and this one goes to a URL. The push has succeeded by here, so a record that
# cannot be written is a warning, never a failure.
branch="${destination#refs/heads/}"
branch="${branch#heads/}"
case "$branch" in
  refs/*) exit 0 ;;
esac
if [ -z "$source" ]; then
  set -- -d "refs/remotes/origin/$branch"
elif [ -n "$sha" ]; then
  set -- "refs/remotes/origin/$branch" "$sha"
else
  exit 0
fi
git -C "$dir" update-ref "$@" \
  || echo "$WRAPPER: pushed, but origin/$branch could not be updated here" >&2
