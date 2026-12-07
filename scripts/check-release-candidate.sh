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
# A separate assignment preserves lookup failures instead of treating them as absence.
tag_refs=$(git ls-remote --tags origin "refs/tags/v$version" "refs/tags/v$version^{}")
if [[ "$mode" == --unpublished ]]; then
  test "$(git rev-parse HEAD)" = "$release_sha"
  test -z "$tag_refs"
else
  # Annotated tags identify the commit through their peeled ref.
  tag_sha=""
  peeled_sha=""
  while read -r sha ref; do
    case "$ref" in
      "refs/tags/v$version") tag_sha="$sha" ;;
      "refs/tags/v$version^{}") peeled_sha="$sha" ;;
    esac
  done <<< "$tag_refs"
  test -z "$tag_refs" || test "${peeled_sha:-$tag_sha}" = "$release_sha"
fi
