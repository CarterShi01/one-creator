import unittest
from oc_app.capabilities.account.sharing import SharingRole


class SharingMcpTests(unittest.IsolatedAsyncioTestCase):
    async def test_draft_tools_do_not_publish_a_final_send_capability(self):
        role = SharingRole()
        names = {tool.name for tool in role.tools}
        self.assertTrue({"create-draft", "get-draft", "update-draft", "edit-draft-file"} <= names)
        self.assertFalse(any("send" in name for name in names))
        self.assertNotIn("list-inbox", names)


if __name__ == "__main__":
    unittest.main()
