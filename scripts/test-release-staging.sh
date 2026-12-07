#!/usr/bin/env bash
# Exercise real Git refs, including a staging update during the push.
set -euo pipefail
script_dir="$(cd "$(dirname "$0")" && pwd)"
python3 "$script_dir/test-release-app.py"
fixture="$(mktemp -d)"
trap 'rm -rf "$fixture"' EXIT
printf 'VERSION\n.eci/runtime\n' > "$fixture/manifest"
export ECI_RELEASE_MANIFEST="$fixture/manifest"
export GIT_AUTHOR_NAME='Release test' GIT_COMMITTER_NAME='Release test'
export GIT_AUTHOR_EMAIL='test@example.invalid' GIT_COMMITTER_EMAIL='test@example.invalid'
original_path="$PATH"
ECI_TEST_GIT="$(command -v git)"
export ECI_TEST_GIT
for scenario in identical missing-major new-content stale-main concurrent-staging concurrent-production concurrent-major synchronized-staging synchronized-production synchronized-major concurrent-reset tag-query-failure tag-conflict-lightweight tag-conflict-annotated tag-match-lightweight tag-match-annotated; do
  export PATH="$original_path"
  remote="$fixture/$scenario.git"
  work="$fixture/$scenario"
  git init --bare -q "$remote"
  git init -q "$work"
  cd "$work"
  git remote add origin "$remote"
  echo 1.4.0 > VERSION
  mkdir .eci
  echo runtime > .eci/runtime
  chmod +x .eci/runtime
  echo development > development-only.txt
  git add VERSION .eci/runtime development-only.txt
  git commit -qm base
  base=$(git rev-parse HEAD)
  git branch -M main
  echo 1.5.0 > VERSION
  git commit -qam release
  released=$(git rev-parse HEAD)
  # Same tree as main, but a different parent history as after a squash.
  staged=$(git commit-tree 'HEAD^{tree}' -p "$base" -m staging)
  git push -q origin main "$staged:refs/heads/staging"
  git push -q origin "$base:refs/heads/production"
  production="$base"
  major=""
  if [[ "$scenario" != missing-major ]]; then
    git push -q origin "$base:refs/heads/v1"
    major="$base"
  fi
  if [[ "$scenario" == synchronized-* || "$scenario" == concurrent-reset ]]; then
    bash "$script_dir/sync-release-branches.sh" "$released"
    production=$(git --git-dir="$remote" rev-parse production)
    major="$production"
    case "$scenario" in
      synchronized-staging|concurrent-reset)
        git --git-dir="$remote" update-ref refs/heads/production "$base"
        git --git-dir="$remote" update-ref refs/heads/v1 "$base"
        production="$base"; major="$base"; staged="$released"
        ;;
      synchronized-production)
        git --git-dir="$remote" update-ref refs/heads/v1 "$base"
        git --git-dir="$remote" update-ref refs/heads/staging "$staged"
        major="$base"
        ;;
      synchronized-major)
        git --git-dir="$remote" update-ref refs/heads/staging "$staged"
        ;;
    esac
  fi
  if [[ "$scenario" == new-content ]]; then
    git checkout -q --detach "$staged"
    echo 1.5.1 > VERSION
    git commit -qam new-content
    git push -q origin HEAD:staging
    staged=$(git rev-parse HEAD)
  elif [[ "$scenario" == stale-main ]]; then
    echo 1.5.1 > VERSION
    git commit -qam newer-main
    git push -q origin HEAD:main
  elif [[ "$scenario" == concurrent-* || "$scenario" == synchronized-* ]]; then
    moved=$(git commit-tree 'HEAD^{tree}' -p "$staged" -m concurrent)
    # Make the object available remotely without updating staging yet.
    git push -q origin "$moved:refs/heads/future"
    case "$scenario" in
      concurrent-staging|synchronized-staging|concurrent-reset) target=staging; staged="$moved" ;;
      concurrent-production|synchronized-production) target=production; production="$moved" ;;
      concurrent-major|synchronized-major) target=v1; major="$moved" ;;
    esac
    printf '#!/bin/sh\ngit --git-dir="%s" update-ref refs/heads/%s %s\n' \
      "$remote" "$target" "$moved" > .git/hooks/pre-push
    if [[ "$scenario" == concurrent-reset ]]; then
      # The first push publishes atomically; race only the final staging reset.
      printf '#!/bin/sh
if test -f "%s"; then git --git-dir="%s" update-ref refs/heads/staging %s; else touch "%s"; fi
' \
        "$work/pushed" "$remote" "$moved" "$work/pushed" > .git/hooks/pre-push
    fi
    chmod +x .git/hooks/pre-push
  fi
  if [[ "$scenario" == tag-query-failure ]]; then
    mkdir "$work/bin"
    cat > "$work/bin/git" <<'GIT_WRAPPER'
#!/usr/bin/env bash
if [[ "${1:-}" == ls-remote && "${2:-}" == --tags ]]; then
  echo 'Simulated remote tag query failure' >&2
  exit 42
fi
exec "$ECI_TEST_GIT" "$@"
GIT_WRAPPER
    chmod +x "$work/bin/git"
    export PATH="$work/bin:$PATH"
  elif [[ "$scenario" == tag-conflict-* || "$scenario" == tag-match-* ]]; then
    tag_target="$released"
    [[ "$scenario" != tag-conflict-* ]] || tag_target="$base"
    if [[ "$scenario" == *-annotated ]]; then
      git tag -a v1.5.0 "$tag_target" -m release
    else
      git tag v1.5.0 "$tag_target"
    fi
    git push -q origin refs/tags/v1.5.0
  fi
  if [[ "$scenario" == new-content || "$scenario" == stale-main || "$scenario" == tag-* ]]; then
    if bash "$script_dir/check-release-candidate.sh" "$released" --unpublished && touch "$work/uploaded"; then
      exit 1
    fi
    test ! -e "$work/uploaded"
  else
    bash "$script_dir/check-release-candidate.sh" "$released" --unpublished
  fi
  if [[ "$scenario" == identical ]]; then
    git tag v1.5.0 "$released"
    git push -q origin refs/tags/v1.5.0
    if bash "$script_dir/check-release-candidate.sh" "$released" --unpublished && touch "$work/uploaded"; then
      exit 1
    fi
    test ! -e "$work/uploaded"
    git --git-dir="$remote" update-ref -d refs/tags/v1.5.0
  fi
  if bash "$script_dir/sync-release-branches.sh" "$released"; then
    [[ "$scenario" == identical || "$scenario" == missing-major || "$scenario" == tag-match-* ]]
    expected="$released"
    production=$(git --git-dir="$remote" rev-parse production)
    major="$production"
    git diff --exit-code "$released" "$production" -- VERSION .eci/runtime
    test "$(git --git-dir="$remote" ls-tree --name-only "$production")" = "$(printf '.eci\nVERSION')"
    test "$(git --git-dir="$remote" rev-parse "$production:VERSION")" = "$(git rev-parse "$released:VERSION")"
    test "$(git --git-dir="$remote" rev-parse "$production:.eci/runtime")" = "$(git rev-parse "$released:.eci/runtime")"
    # An already synchronized release is safe to retry.
    bash "$script_dir/sync-release-branches.sh" "$released"
    retried=$(git --git-dir="$remote" rev-parse production)
    git diff --exit-code "$production" "$retried"
    production="$retried"; major="$retried"
  else
    [[ "$scenario" != identical && "$scenario" != missing-major && "$scenario" != tag-match-* ]]
    expected="$staged"
    if [[ "$scenario" == concurrent-reset ]]; then
      production=$(git --git-dir="$remote" rev-parse production)
      major="$production"
      git diff --exit-code "$released" "$production" -- VERSION .eci/runtime
    fi
  fi
  test "$(git --git-dir="$remote" rev-parse staging)" = "$expected"
  test "$(git --git-dir="$remote" rev-parse production)" = "$production"
  actual_major=$(git --git-dir="$remote" rev-parse --verify refs/heads/v1 2>/dev/null || true)
  test "$actual_major" = "$major"
done
echo 'Release staging synchronization tests passed.'
