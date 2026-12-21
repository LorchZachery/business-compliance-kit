"""SKILL.md frontmatter must load in strict YAML parsers (Codex, npx skills, Claude.ai, ChatGPT), not only Claude Code."""
import json
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SKILL = os.path.join(ROOT, "skills", "app-business-review", "SKILL.md")


class Frontmatter(unittest.TestCase):
    def test_name_and_description_follow_the_agent_skills_spec(self):
        with open(SKILL, encoding="utf-8") as f:
            front = f.read().split("---")[1]
        self.assertRegex(front, r"(?m)^name: app-business-review$")
        desc = re.search(r"(?m)^description: (.*)$", front).group(1)
        if desc[0] in "'\"":  # quoted scalar: strip the quotes
            self.assertEqual(desc[-1], desc[0])
            desc = desc[1:-1]
        else:  # plain scalar: these break strict YAML parsers
            self.assertNotIn(": ", desc)
            self.assertNotIn(" #", desc)
        self.assertLessEqual(len(desc), 1024)
        self.assertNotRegex(desc, "[<>]")  # OpenAI's skill validator rejects angle brackets


class Versions(unittest.TestCase):
    def test_one_version_everywhere(self):
        """Claude Code updates installed plugins only when plugin.json's version changes: bump all copies together."""
        def load(name):
            with open(os.path.join(ROOT, ".claude-plugin", name), encoding="utf-8") as f:
                return json.load(f)
        with open(SKILL, encoding="utf-8") as f:
            skill = re.search(r'(?m)^  version: "([^"]+)"$', f.read()).group(1)
        market = load("marketplace.json")
        self.assertEqual({load("plugin.json")["version"], market["metadata"]["version"], skill}, {load("plugin.json")["version"]})
        self.assertNotIn("version", market["plugins"][0])  # plugin.json is the one source for the plugin's version

if __name__ == "__main__":
    unittest.main()
