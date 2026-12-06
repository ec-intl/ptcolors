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
  test "$*" = "release create v1.1.1 --target $RELEASE_TEST_SHA --title v1.1.1 --generate-notes"
  touch "$TAG_MARKER"
fi
STUB
chmod +x bin/gh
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
printf 'GitHub release status tests passed.\n'
