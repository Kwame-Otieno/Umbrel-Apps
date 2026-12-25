import unittest

from scripts.update_apps import (
    compare_semver,
    replace_manifest_scalar,
    replace_service_image,
    version_from_tag,
)


class UpdateAppsTests(unittest.TestCase):
    def test_semver_comparison_includes_prerelease_order(self):
        self.assertGreater(compare_semver("1.2.0", "1.1.9"), 0)
        self.assertLess(compare_semver("1.2.0-rc.2", "1.2.0"), 0)
        self.assertGreater(compare_semver("1.2.0-rc.10", "1.2.0-rc.2"), 0)

    def test_release_tag_normalizes_leading_v(self):
        pattern = r"^v?(?P<version>\d+\.\d+\.\d+)$"
        self.assertEqual(version_from_tag("v2.4.1", pattern), "2.4.1")
        self.assertIsNone(version_from_tag("release-current", pattern))

    def test_service_image_update_preserves_other_services(self):
        compose = (
            "services:\n"
            "  app_proxy:\n"
            "    environment:\n"
            "      APP_PORT: 3000\n"
            "  web:\n"
            "    image: old/image:1.0\n"
            "    ports:\n"
            '      - "3000:3000"\n'
        )

        result = replace_service_image(compose, "web", "ghcr.io/example/web:2.0.0")

        self.assertIn("    image: ghcr.io/example/web:2.0.0\n", result)
        self.assertIn("      APP_PORT: 3000\n", result)
        self.assertIn('      - "3000:3000"\n', result)

    def test_manifest_update_replaces_multiline_release_notes(self):
        manifest = (
            'version: "1.0.0"\n'
            "releaseNotes: >-\n"
            "  Previous release note.\n"
            'path: ""\n'
        )

        result = replace_manifest_scalar(manifest, "version", "2.0.0")
        result = replace_manifest_scalar(result, "releaseNotes", "Updated release.")

        self.assertIn('version: "2.0.0"\n', result)
        self.assertIn('releaseNotes: "Updated release."\n', result)
        self.assertIn('path: ""\n', result)
        self.assertNotIn("Previous release note.", result)


if __name__ == "__main__":
    unittest.main()
