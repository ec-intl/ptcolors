"""Check that release credentials cannot leak into build or PR jobs."""

import re
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReleaseAppBoundaryTests(unittest.TestCase):
    """Enforce the privileged release job's security boundary."""

    @classmethod
    def setUpClass(cls):
        workflows = ROOT / ".github/workflows"
        path = workflows / "cd.yml"
        if not path.exists():
            path = workflows / "release.yml"
        cls.workflow = textwrap.dedent(path.read_text().removeprefix("---\n"))
        match = re.search(
            r"(?ms)^  publication:\n(.*?)(?=^  [\w-]+:\n|\Z)", cls.workflow
        )
        if match is None:
            raise AssertionError("Missing isolated publication job")
        cls.publication = match.group(1)
        cls.other_jobs = cls.workflow.replace(cls.publication, "")

    def test_credentials_are_main_only_and_repository_scoped(self):
        """Reject broad installation tokens and credentials in other jobs."""
        self.assertIn("environment: release-branches", self.publication)
        self.assertIn("github.event_name == 'push'", self.publication)
        self.assertIn("github.ref == 'refs/heads/main'", self.publication)
        self.assertIn("client-id: ${{ vars.RELEASE_APP_CLIENT_ID }}", self.publication)
        self.assertIn(
            "private-key: ${{ secrets.RELEASE_APP_PRIVATE_KEY }}", self.publication
        )
        self.assertIn(
            "repositories: ${{ github.event.repository.name }}", self.publication
        )
        self.assertIn("permission-contents: write", self.publication)
        self.assertNotIn("skip-token-revoke:", self.publication)
        self.assertNotIn("RELEASE_APP_", self.other_jobs)
        for path in (ROOT / ".github/workflows").glob("*.y*ml"):
            if "Create release branch token" not in path.read_text():
                self.assertNotIn("RELEASE_APP_PRIVATE_KEY", path.read_text())

    def test_publication_and_reset_share_one_token_and_transaction(self):
        """Keep tag publication unprivileged and branch updates atomic."""
        self.assertIn(
            "token: ${{ steps.release-app.outputs.token }}", self.publication
        )
        self.assertIn(
            'bash scripts/sync-release-branches.sh "$GITHUB_SHA"', self.publication
        )
        self.assertNotIn("publish-github-release.sh", self.publication)
        self.assertIn("needs: publication", self.other_jobs)
        self.assertIn("GH_TOKEN: ${{ github.token }}", self.other_jobs)
        script = (ROOT / "scripts/sync-release-branches.sh").read_text()
        transaction = script.split("git push --atomic origin", 1)[1]
        transaction = transaction.split("\nif ", 1)[0]
        for branch in ("production", "$major", "staging"):
            self.assertIn("refs/heads/" + branch, transaction)
        self.assertIn("cancel-in-progress: false", self.workflow)


if __name__ == "__main__":
    unittest.main()
