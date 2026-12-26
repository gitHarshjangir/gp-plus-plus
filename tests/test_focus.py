import unittest

from gpp.focus import in_field, judge


class FocusTest(unittest.TestCase):
    def test_what_windows_said_in_real_programs(self):
        for name, kind, framework, read_only, answer in (
                ("input or textarea in Edge", 50004, "Chrome", False, True), ("editable part of a page", 50026, "Chrome", True, True),
                ("page without a field", 50030, "Chrome", True, False), ("button on a page", 50000, "Chrome", True, False),
                ("page that is still loading", 50033, "Chrome", True, True), ("Word document", 50030, "Win32", False, True),
                ("file in the Explorer", 50007, "DirectUI", True, False), ("no answer", None, None, None, True)):
            self.assertEqual(judge(kind, framework, read_only), answer, name)

    def test_letters_are_shortcuts_only_outside_of_fields(self):
        for name, kind, read_only, answer in (("search box of YouTube", 50003, False, True), ("text field", 50004, True, True),
                                              ("comment that is being written", 50026, False, True), ("the page itself", 50030, True, False),
                                              ("a button", 50000, True, False), ("no answer", None, None, False)):
            self.assertEqual(in_field(kind, read_only), answer, name)


if __name__ == "__main__":
    unittest.main()
