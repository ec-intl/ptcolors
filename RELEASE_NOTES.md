# ptcolors v1.1.1 — release candidate

Package uploads reject existing filenames rather than assuming they contain the
same build. If upload succeeds but a later release job fails, rerun only failed
jobs in that same workflow run; do not rerun the successful upload job.

## Release workflow

After an optional PyPI upload, branch publication uses the built-in GitHub
token to update `production` and `v1` and synchronize `staging`. The final
GitHub release job runs only after branch publication succeeds. The earlier
release-log files are historical.

Prepared from staging for human review on 2026-11-19. No tag, release, or deployment has been published.

## Included change record

- dependency: Update setuptools and align pytest environments.
- release: Validate package distributions with Twine 6.2.0.

These candidate notes are prepared on the release branch for review before promotion.

## Net change inventory

- `requirements.txt`
- `requirements/production.txt`
- `requirements/staging.txt`
- `requirements/testing.txt`

## Promotion

Honor any explicit release hold. Confirm that the publishing identity can
update the three branches under their effective rules before approving the
release candidate, because a package upload can happen before those writes.

Enable auto-merge only when the owner authorizes the exact staging-to-main
candidate to merge after its required checks pass. Enabling it starts PR
validation and can send the candidate through the merge queue; it is not a
check-only preview. Verify publication separately after merge.

A rerun does not count a draft GitHub release as published. Review any existing
draft before retrying publication.
