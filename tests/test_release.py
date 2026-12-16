from contextlib import redirect_stdout
import copy
from dataclasses import replace
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from packlib import PackError, load_pack
import publish


class ReleaseTests(unittest.TestCase):
    def test_default_release_preview_never_uploads(self):
        output = io.StringIO()
        with patch.object(sys, "argv", ["publish.py", "--target", "modrinth"]), \
                patch.object(publish, "verify_archive"), \
                patch.object(publish, "urlopen") as upload, \
                patch.object(publish.subprocess, "run") as gh, redirect_stdout(output):
            self.assertEqual(publish.main(), 0)
        result = json.loads(output.getvalue())
        self.assertTrue(result["dry_run"])
        self.assertFalse(result["publication_enabled"])
        upload.assert_not_called()
        gh.assert_not_called()

    def test_publication_needs_both_source_enablement_and_exact_confirmation(self):
        pack = load_pack()
        confirmation = f"{pack.meta['slug']}-{pack.meta['version']}"
        with self.assertRaisesRegex(PackError, "disabled"):
            publish.require_publication(pack, confirmation)
        meta = copy.deepcopy(pack.meta)
        meta["publishing"]["enabled"] = True
        enabled = replace(pack, meta=meta)
        with self.assertRaisesRegex(PackError, "requires --confirm"):
            publish.require_publication(enabled, "a different version")
        publish.require_publication(enabled, confirmation)


if __name__ == "__main__":
    unittest.main()
