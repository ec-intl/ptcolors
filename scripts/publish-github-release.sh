#!/usr/bin/env bash
# Publish the reviewed tag, or confirm its existing public release.
set -euo pipefail
tag="${1:?Missing version tag}"
release_sha="${2:?Missing released main SHA}"
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
if git show-ref --verify --quiet "refs/tags/$tag"; then
  test "$(git rev-parse "$tag^{commit}")" = "$release_sha"
fi

# A successful API listing includes drafts; lookup errors must stop publication.
query=".[] | select(.tag_name == \"$tag\") | .draft"
state=$(gh api --paginate "repos/${GH_REPO:?Missing repository}/releases" --jq "$query")
case "$state" in
  false)
    test "$(git rev-parse "$tag^{commit}")" = "$release_sha"
    printf 'Release %s is already published at this commit.\n' "$tag"
    ;;
  true)
    printf 'Release %s is a draft. Review it before publishing.\n' "$tag" >&2
    exit 1
    ;;
  '')
    gh release create "$tag" --target "$release_sha" --title "$tag" --generate-notes
    ;;
  *)
    printf 'Ambiguous release status for %s.\n' "$tag" >&2
    exit 1
    ;;
esac
