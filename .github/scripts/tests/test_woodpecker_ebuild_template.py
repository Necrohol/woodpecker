import importlib.util
from pathlib import Path
import unittest


SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "update_overlay.py"
SPEC = importlib.util.spec_from_file_location("update_overlay", SCRIPT)
update_overlay = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(update_overlay)


class WoodpeckerEbuildTemplateTests(unittest.TestCase):
    def test_server_accepts_forgejo_or_gitea(self):
        template = update_overlay.get_ebuild_template("server", "")
        self.assertIn("|| ( www-apps/forgejo www-apps/gitea )", template)

    def test_other_packages_do_not_depend_on_an_scm_server(self):
        for package in ("agent", "cli"):
            with self.subTest(package=package):
                template = update_overlay.get_ebuild_template(package, "")
                self.assertNotIn("www-apps/forgejo", template)
                self.assertNotIn("www-apps/gitea", template)


if __name__ == "__main__":
    unittest.main()
