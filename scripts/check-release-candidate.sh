#!/usr/bin/env bash
# Reject stale candidates before an irreversible upload or branch publication.
set -euo pipefail
release_sha="${1:?Missing released main SHA}"
mode="${2:-}"
[[ -z "$mode" || "$mode" == --unpublished ]]
git fetch origin +refs/heads/main:refs/remotes/origin/main \
  +refs/heads/staging:refs/remotes/origin/staging
test "$(git rev-parse origin/main)" = "$release_sha"
git diff --quiet "$release_sha" origin/staging
test "$(git ls-tree "$release_sha" VERSION | cut -d' ' -f1)" = 100644
version=$(git show "$release_sha:VERSION")
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
if [[ "$mode" == --unpublished ]]; then
  test "$(git rev-parse HEAD)" = "$release_sha"
  # Query the remote, including annotated tags, rather than trust cached tags.
  test -z "$(git ls-remote --tags origin "refs/tags/v$version" "refs/tags/v$version^{}")"
fi
