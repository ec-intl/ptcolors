#!/usr/bin/env bash
# Verify release decisions without contacting GitHub or publishing anything.
set -euo pipefail
script_dir="$(cd "$(dirname "$0")" && pwd)"
fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
cd "$fixture"
git init -q
git -c user.name='Release test' -c user.email='test@example.invalid' commit -qm base --allow-empty
first=$(git rev-parse HEAD)
git -c user.name='Release test' -c user.email='test@example.invalid' commit -qm candidate --allow-empty
candidate=$(git rev-parse HEAD)
git init -q --bare remote.git
git remote add origin "$fixture/remote.git"
git push -q origin HEAD:refs/heads/main
export RELEASE_TEST_REMOTE="$fixture/remote.git"
export RELEASE_TEST_GIT
RELEASE_TEST_GIT=$(command -v git)
export GH_REPO=example/fixture
export TAG_MARKER="$fixture/created"
export RELEASE_TEST_SHA="$candidate"
mkdir bin
cat > bin/gh <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" == api ]]; then
  test "$2" = --paginate
  test "$3" = 'repos/example/fixture/releases'
  test "$4" = --jq
  test "$5" = '.[] | select(.tag_name == "v1.1.1") | .draft'
  case "$RELEASE_TEST_STATE" in
    absent) exit 0 ;;
    error) exit 42 ;;
    ambiguous) printf 'false\ntrue\n' ;;
    *) printf '%s\n' "$RELEASE_TEST_STATE" ;;
  esac
else
  test "$*" = "release create v1.1.1 --verify-tag --target $RELEASE_TEST_SHA --title v1.1.1 --generate-notes"
  touch "$TAG_MARKER"
fi
STUB
cat > bin/git <<'STUB'
#!/usr/bin/env bash
set -euo pipefail
if [[ "$1" == push && -n "${RELEASE_TEST_RACE:-}" ]]; then
  "$RELEASE_TEST_GIT" --git-dir="$RELEASE_TEST_REMOTE" update-ref refs/tags/v1.1.1 "$RELEASE_TEST_RACE"
fi
if [[ "$1" == fetch && -n "${RELEASE_TEST_MOVE:-}" ]]; then
  "$RELEASE_TEST_GIT" --git-dir="$RELEASE_TEST_REMOTE" update-ref refs/tags/v1.1.1 "$RELEASE_TEST_MOVE"
fi
exec "$RELEASE_TEST_GIT" "$@"
STUB
chmod +x bin/gh bin/git
export PATH="$fixture/bin:$PATH"
publish() {
  RELEASE_TEST_STATE="$1" bash "$script_dir/publish-github-release.sh" v1.1.1 "$candidate"
}
expect_failure() {
  if publish "$1"; then
    exit 1
  fi
  test ! -e "$TAG_MARKER"
}
expect_failure true
expect_failure error
expect_failure ambiguous
publish absent
test -f "$TAG_MARKER"
rm "$TAG_MARKER"
git tag v1.1.1 "$first"
expect_failure false
git tag -f v1.1.1 "$candidate" >/dev/null
publish false
test ! -e "$TAG_MARKER"
expect_failure true
# A remote conflict unseen by the local checkout must not publish.
git --git-dir="$RELEASE_TEST_REMOTE" update-ref refs/tags/v1.1.1 "$first"
expect_failure absent
expect_failure false
test "$(git --git-dir="$RELEASE_TEST_REMOTE" rev-parse refs/tags/v1.1.1)" = "$first"

# Competing creation after the remote lookup must fail the absent-ref lease.
git --git-dir="$RELEASE_TEST_REMOTE" update-ref -d refs/tags/v1.1.1
export RELEASE_TEST_RACE="$first"
expect_failure absent
unset RELEASE_TEST_RACE
test "$(git --git-dir="$RELEASE_TEST_REMOTE" rev-parse refs/tags/v1.1.1)" = "$first"

# Re-read the remote even after this process successfully reserved the tag.
git --git-dir="$RELEASE_TEST_REMOTE" update-ref -d refs/tags/v1.1.1
export RELEASE_TEST_MOVE="$first"
expect_failure absent
unset RELEASE_TEST_MOVE

# A missing remote tag cannot count as an already-published rerun.
git --git-dir="$RELEASE_TEST_REMOTE" update-ref -d refs/tags/v1.1.1
expect_failure false
printf 'GitHub release status tests passed.\n'
