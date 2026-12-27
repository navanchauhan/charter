"""Tools that sandboxed checks cannot read must not look like failing work."""

import os
import unittest
from unittest import mock

from test_charter import CharterTest
from test_trust import needs_sandbox


@needs_sandbox
class Tools(CharterTest):
    def setUp(self):
        super().setUp()
        self.tools = self.dir / "tools"
        self.tools.mkdir()
        path = mock.patch.dict(os.environ, PATH=f"{self.tools}{os.pathsep}{os.environ['PATH']}")
        path.start()
        self.addCleanup(path.stop)

    def tool(self, name, script):
        path = self.tools / name
        path.write_text(script)
        path.chmod(0o755)
        return path

    def order(self, *extra):
        (self.dir / "order.json").unlink(missing_ok=True)
        return super().order("--isolation", "sandbox", *extra)

    def test_unreadable_tool_is_unavailable_until_it_is_allowed(self):
        self.tool("charter-tool", '#!/bin/sh\nexec python3 "$@"\n')
        for check in self.spec["checks"]:
            check["argv"][0] = "charter-tool"
        self.assertEqual(self.order(), 1)
        self.assertIn("baseline unknown: lowercase was unavailable", self.err)
        self.assertEqual(self.order("--allow-read", self.tools), 0, self.err)

    def test_link_to_an_unreadable_tool_is_unavailable(self):
        hidden = self.dir / "hidden"
        hidden.mkdir()
        self.tool("charter-tool", "#!/bin/sh\nexit 1\n").rename(hidden / "charter-tool")
        (self.tools / "charter-tool").symlink_to(hidden / "charter-tool")
        self.spec["checks"][1]["argv"] = ["charter-tool"]
        self.assertEqual(self.order("--allow-read", self.tools), 1)
        self.assertIn("baseline unknown: separators was unavailable", self.err)

    def test_unreadable_tool_does_not_hide_a_readable_one(self):
        self.tool("python3", "#!/bin/sh\nexit 1\n")
        self.assertEqual(self.order(), 0, self.err)
        self.assertIn("baseline lowercase: passed", self.err)


if __name__ == "__main__":
    unittest.main()
