"""Packaging checks for the Business Compliance Kit as one plugin (stdlib only)."""
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
FOOTER = ("<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · "
          "[admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>")

# Skills with no lorchlabs.com page. Take a name out when its page goes live, and add the link to the README.
NO_PAGE_YET = {"california-saas-tax-checker", "debt-collector-call-checker"}


def read(*p):
    with open(os.path.join(KIT, *p), encoding="utf-8") as fh:
        return fh.read()


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return m.group(1) if m else None


class KitTests(unittest.TestCase):
    def setUp(self):
        self.parts = json.loads(read("PARTS.json"))
        self.plugin = json.loads(read(".claude-plugin", "plugin.json"))
        self.market = json.loads(read(".claude-plugin", "marketplace.json"))
        self.readme = read("README.md")

    def test_skills_match_parts(self):
        found = sorted(d for d in os.listdir(os.path.join(KIT, "skills")) if not d.startswith("."))
        self.assertEqual(found, sorted(self.parts))
        for p in self.parts:
            self.assertTrue(os.path.isdir(os.path.join(HERE, p)), p + " tests missing")
            self.assertTrue(os.path.isfile(os.path.join(KIT, "parts", p, "README.md")), p)

    def test_versions_and_names(self):
        self.assertEqual(self.plugin["name"], "business-compliance-kit")
        entry = self.market["plugins"][0]
        self.assertEqual(len(self.market["plugins"]), 1)
        self.assertEqual(entry["name"], self.plugin["name"])
        self.assertEqual(entry["version"], self.plugin["version"])
        self.assertEqual(entry["source"], "./")

    def test_plugin_description_and_keywords(self):
        d = self.plugin["description"]
        self.assertLessEqual(len(d), 1024)
        self.assertNotRegex(d, "[<>]")
        self.assertEqual(len(self.plugin["keywords"]), len(set(self.plugin["keywords"])))

    def test_readme_lists_every_part_and_links_its_page(self):
        for p in self.parts:
            self.assertIn(f"skills/{p}", self.readme, p)
        for p in self.parts:
            if p in NO_PAGE_YET:
                self.assertNotIn(f"lorchlabs.com/skills/{p}", self.readme, p)  # would be a dead link
            else:
                self.assertIn(f"lorchlabs.com/skills/{p}", self.readme, p)

    def test_readme_footer_and_no_personal_names(self):
        self.assertTrue(self.readme.rstrip().endswith(FOOTER))
        # the GitHub account name (LorchZachery) is fine; a bare personal name is not
        for text in (self.readme, json.dumps(self.plugin), json.dumps(self.market)):
            self.assertNotRegex(text, r"\bZachery\b")

    def test_skill_frontmatter(self):
        for p in self.parts:
            fm = frontmatter(read("skills", p, "SKILL.md"))
            self.assertIsNotNone(fm, p)
            self.assertRegex(fm, rf"(?m)^name: {re.escape(p)}$")
            m = re.search(r"(?m)^description: (.*)$", fm)
            self.assertIsNotNone(m, p)
            desc = m.group(1)
            self.assertLessEqual(len(desc), 1024, p)
            self.assertNotRegex(desc, "[<>]", p)
            if not desc.startswith(('"', "'")):
                # a plain YAML scalar can't hold ": " or " #"; skill installers skip the skill if it does
                self.assertNotIn(": ", desc, p)
                self.assertNotIn(" #", desc, p)

    def test_no_build_junk(self):
        for root, dirs, files in os.walk(os.path.join(KIT, "skills")):
            self.assertNotIn("__pycache__", dirs, root)
            self.assertFalse([f for f in files if f.endswith(".pyc")], root)


if __name__ == "__main__":
    unittest.main()
