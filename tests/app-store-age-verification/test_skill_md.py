"""SKILL.md frontmatter must load in strict YAML parsers (Codex, npx skills, Claude.ai, ChatGPT), not only Claude Code."""
import os
import re
import unittest

SKILL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "app-store-age-verification", "SKILL.md")


class Frontmatter(unittest.TestCase):
    def test_name_and_description_follow_the_agent_skills_spec(self):
        with open(SKILL, encoding="utf-8") as f:
            front = f.read().split("---")[1]
        self.assertRegex(front, r"(?m)^name: app-store-age-verification$")
        desc = re.search(r"(?m)^description: (.*)$", front).group(1)
        if desc[0] in "'\"":  # quoted scalar: strip the quotes
            self.assertEqual(desc[-1], desc[0])
            desc = desc[1:-1]
        else:  # plain scalar: these break strict YAML parsers
            self.assertNotIn(": ", desc)
            self.assertNotIn(" #", desc)
        self.assertLessEqual(len(desc), 1024)
        self.assertNotRegex(desc, "[<>]")  # OpenAI's skill validator rejects angle brackets


if __name__ == "__main__":
    unittest.main()
