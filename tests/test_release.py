from datetime import date
import io
import json
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from countershaft import release
from countershaft.archive import build
from countershaft.project import PackError, load_project

from .support import ProjectTestCase


class ReleaseTests(ProjectTestCase):
    def test_notes_come_from_the_version_section(self):
        self.assertEqual(release.notes(self.project, "1.1.0"), "- First.\n")
        with self.assertRaisesRegex(PackError, "no entries"):
            release.notes(self.project, "9.9.9")

    def test_prepare_moves_unreleased_entries_and_sets_the_version(self):
        result = release.prepare(self.project, "1.3.0", today=date(2026, 2, 3))
        self.assertEqual(result["tag"], "v1.3.0")
        changelog = (self.root / "CHANGELOG.md").read_text()
        self.assertIn("## [Unreleased]\n\n## [1.3.0] - 2026-02-03\n\n- Added a thing.", changelog)
        project = load_project(self.root)
        self.assertEqual(project.version, "1.3.0")
        self.assertEqual(release.notes(project), "- Added a thing.\n")
        with self.assertRaisesRegex(PackError, "already has"):
            release.prepare(project, "1.3.0")
        with self.assertRaisesRegex(PackError, "Unreleased"):
            release.prepare(project, "1.4.0")

    def test_prepare_rejects_build_metadata_and_bad_versions(self):
        for version in ["1.3.0+dev.abc", "1.3"]:
            with self.subTest(version=version), self.assertRaises(PackError):
                release.prepare(self.project, version)

    def test_version_type_follows_the_prerelease_label(self):
        for version, kind in [
            ("1.0.0", "release"),
            ("1.0.0-beta.2", "beta"),
            ("1.0.0-rc.1", "beta"),
            ("1.0.0-alpha", "alpha"),
            ("1.0.0-research.1", "alpha"),
        ]:
            self.assertEqual(release.version_type(version), kind)

    def test_modrinth_dry_run_describes_the_upload_without_sending_it(self):
        archive = self.root / build(self.project, "1.1.0")["archive"]
        with patch.object(release, "urlopen") as request:
            result = release.modrinth_upload(self.project, archive, token="", dry_run=True)
        request.assert_not_called()
        self.assertEqual(result["version_number"], "1.1.0")
        self.assertEqual(result["project_id"], "test-project")
        self.assertEqual(result["loaders"], ["neoforge"])
        self.assertEqual(result["changelog"], "- First.\n")
        self.assertTrue(result["featured"])

    def test_prereleases_go_to_modrinth_unfeatured(self):
        archive = self.root / build(self.project, "1.1.0-beta.1")["archive"]
        with patch.object(release, "notes", return_value="- Testing.\n"):
            result = release.modrinth_upload(self.project, archive, token="", dry_run=True)
        self.assertEqual(result["version_type"], "beta")
        self.assertFalse(result["featured"])

    def test_upload_sends_the_project_id_looked_up_from_the_slug(self):
        archive = self.root / build(self.project, "1.1.0")["archive"]
        responses = [{"id": "AbCd1234"}, {"id": "VeRs5678"}]
        requests = []

        def fake_urlopen(request, timeout):
            requests.append(request)
            response = MagicMock()
            response.__enter__.return_value = io.BytesIO(json.dumps(responses.pop(0)).encode())
            return response

        with patch.object(release, "urlopen", side_effect=fake_urlopen):
            result = release.modrinth_upload(self.project, archive, token="secret")
        lookup, upload = requests
        self.assertTrue(lookup.full_url.endswith("/project/test-project"))
        self.assertEqual(lookup.get_header("Authorization"), "secret")
        self.assertIn(b'"project_id": "AbCd1234"', upload.data)
        self.assertEqual(result["version_id"], "VeRs5678")

    def test_upload_uses_the_configured_id_when_the_project_is_hidden(self):
        archive = self.root / build(self.project, "1.1.0")["archive"]
        uploads = []

        def fake_urlopen(request, timeout):
            if "/project/" in request.full_url:
                raise HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b'{"error":"not_found"}'))
            uploads.append(request)
            response = MagicMock()
            response.__enter__.return_value = io.BytesIO(b'{"id": "VeRs5678"}')
            return response

        with patch.object(release, "urlopen", side_effect=fake_urlopen):
            release.modrinth_upload(self.project, archive, token="secret")
        self.assertIn(b'"project_id": "test-project"', uploads[0].data)

    def test_dev_builds_never_go_to_modrinth(self):
        archive = self.root / build(self.project, "1.2.0+dev.abc1234")["archive"]
        with self.assertRaisesRegex(PackError, "--release"):
            release.modrinth_upload(self.project, archive, token="token", dry_run=True)
