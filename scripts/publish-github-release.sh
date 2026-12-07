#!/usr/bin/env bash
# Publish the reviewed tag, or confirm its existing public release.
set -euo pipefail
tag="${1:?Missing version tag}"
release_sha="${2:?Missing released main SHA}"
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
if git show-ref --verify --quiet "refs/tags/$tag"; then
  test "$(git rev-parse "$tag^{commit}")" = "$release_sha"
fi

# Verify the current remote object, not a potentially stale local tag.
verify_remote_tag() {
  git fetch --no-tags origin "refs/tags/$tag"
  test "$(git rev-parse 'FETCH_HEAD^{commit}')" = "$release_sha"
}

# A successful API listing includes drafts; lookup errors must stop publication.
query=".[] | select(.tag_name == \"$tag\") | .draft"
state=$(gh api --paginate "repos/${GH_REPO:?Missing repository}/releases" --jq "$query")
case "$state" in
  false)
    verify_remote_tag
    printf 'Release %s is already published at this commit.\n' "$tag"
    ;;
  true)
    printf 'Release %s is a draft. Review it before publishing.\n' "$tag" >&2
    exit 1
    ;;
  '')
    remote_tag=$(git ls-remote --refs origin "refs/tags/$tag")
    if [[ -z "$remote_tag" ]]; then
      # Reserve only an absent tag; a concurrent creator must make this fail.
      git push --force-with-lease="refs/tags/$tag:" origin "$release_sha:refs/tags/$tag"
    fi
    verify_remote_tag
    gh release create "$tag" --verify-tag --target "$release_sha" --title "$tag" --generate-notes
    ;;
  *)
    printf 'Ambiguous release status for %s.\n' "$tag" >&2
    exit 1
    ;;
esac
