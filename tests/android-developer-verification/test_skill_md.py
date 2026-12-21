"""SKILL.md frontmatter must load in strict YAML parsers (Codex, npx skills, Claude.ai, ChatGPT), not only Claude Code."""
import os
import re
import unittest

SKILL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "android-developer-verification", "SKILL.md")


class Frontmatter(unittest.TestCase):
    def test_name_and_description_follow_the_agent_skills_spec(self):
        with open(SKILL, encoding="utf-8") as f:
            front = f.read().split("---")[1]
        self.assertRegex(front, r"(?m)^name: android-developer-verification$")
        desc = re.search(r"(?m)^description: (.*)$", front).group(1)
        if desc[0] in "'\"":  # quoted scalar: strip the quotes
            self.assertEqual(desc[-1], desc[0])
            desc = desc[1:-1]
        else:  # plain scalar: these break strict YAML parsers
            self.assertNotIn(": ", desc)
            self.assertNotIn(" #", desc)
        self.assertLessEqual(len(desc), 1024)
        self.assertNotRegex(desc, "[<>]")  # OpenAI's skill validator rejects angle brackets


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FOOTER = ("<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · "
          "[admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>")


class RepoFiles(unittest.TestCase):
    def test_readme_ends_with_footer(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            self.assertEqual(f.read().rstrip("\n").splitlines()[-1], FOOTER)

    def test_plugin_manifests_parse_and_agree(self):
        import json
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            plugin = json.load(f)
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
            market = json.load(f)
        self.assertEqual(plugin["name"], "android-developer-verification")
        self.assertEqual(market["plugins"][0]["name"], plugin["name"])
        self.assertEqual(plugin["version"], market["metadata"]["version"])
        self.assertEqual(plugin["repository"], "https://github.com/LorchZachery/android-developer-verification")

    def test_skill_md_files_exist(self):
        with open(SKILL, encoding="utf-8") as f:
            body = f.read()
        base = os.path.dirname(SKILL)
        for ref in re.findall(r"`((?:references|scripts)/[\w.-]+)`", body):
            self.assertTrue(os.path.isfile(os.path.join(base, ref)), ref)


class Workflow(unittest.TestCase):
    def setUp(self):
        with open(SKILL, encoding="utf-8") as f:
            self.text = f.read()

    def test_16_certs_json_is_created_before_it_is_used(self):
        made = self.text.find("--json > certs.json")
        used = self.text.find("--certs certs.json")
        self.assertNotEqual(made, -1)
        self.assertNotEqual(used, -1)
        self.assertLess(made, used)

    def test_01_skill_md_describes_how_git_is_invoked(self):
        self.assertIn("git ls-files", self.text)
        self.assertIn("fsmonitor", self.text)

    def test_15_menu_name_not_stated_as_fact(self):
        for line in self.text.splitlines():
            if "Test and release" in line:
                self.assertIn("unverified", line)


if __name__ == "__main__":
    unittest.main()
