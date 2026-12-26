import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from gpp.apps import ICONS, PANELS, Own, Profiles, Watcher, recognise, site_of
from gpp.commands import Catalog, Mine
from gpp.programs import Program, Window

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
EXPLORER = r"C:\Windows\explorer.exe"
PROGRAMS = [Program("Google Chrome", "Chrome", CHROME), Program("Microsoft Edge", "MSEdge", EDGE),
            Program("Notepad", "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App", ""),
            Program("Antigravity IDE", "Google.AntigravityIDE", r"C:\Programs\Antigravity IDE\Antigravity IDE.exe"),
            Program("WhatsApp", "Chrome._crx_hnpfjngllnobngcgfapefoaidbinmjnm", r"C:\chrome_proxy.exe"),
            Program("Claude", "Claude_pzs8sxrjxfjjc!Claude", "")]
PROFILES = Profiles()


def seen(title="", path="", id_="", kind="Chrome_WidgetWin_1"):
    here = recognise(Window(7, title, path, id_, kind), PROGRAMS, PROFILES)
    return here.name, here.profile.id


class RecogniseTest(unittest.TestCase):
    def test_the_ai_programs(self):
        """Taken from the real windows of this PC."""
        store = r"C:\Program Files\WindowsApps"
        for path, id_, name, profile in (
                (store + r"\Claude_19.56994.1.0_x64__pzs8sxrjxfjjc\app\claude.exe", "Claude_pzs8sxrjxfjjc!Claude", "Claude", "claude"),
                (store + r"\OpenAI.Codex_26.1218.6710.0_x64__2p2nqsd0c76g0\app\ChatGPT.exe", "OpenAI.Codex_2p2nqsd0c76g0!App", "ChatGPT", "chatgpt"),
                (r"C:\Programs\Antigravity\Antigravity.exe", "", "Antigravity", "antigravity"),
                (r"C:\Programs\Antigravity IDE\Antigravity IDE.exe", "", "Antigravity IDE", "any")):
            self.assertEqual(seen("Naya kaam - kuch bhi", path, id_), (name, profile))

    def test_websites_by_the_title_of_the_browser(self):
        for path, title, name, profile in (
                (CHROME, "(3) Lo-fi beats - YouTube - Google Chrome", "YouTube", "youtube"),
                (EDGE, "YouTube and 3 more pages - Personal - Microsoft\u200b Edge", "YouTube", "youtube"),
                (CHROME, "Claude 5 review - YouTube - Google Chrome", "YouTube", "youtube"),
                (CHROME, "Inbox (3) - someone@example.com - Gmail - Google Chrome", "Gmail", "browser"),
                (CHROME, "react hooks - Google Search - Google Chrome", "Google", "browser"),
                (CHROME, "How YouTube works - Some blog - Google Chrome", "Google Chrome", "browser"),
                (EDGE, "Naya tab - Personal - Microsoft\u200b Edge", "Microsoft Edge", "browser")):
            self.assertEqual(seen(title, path), (name, profile), title)

    def test_a_website_does_not_have_the_shortcuts_of_the_program(self):
        """Ctrl+Shift+I chooses the model in the Claude program and opens the developer tools of a browser."""
        self.assertEqual(PROFILES["claude"].keys["chat.model"], "ctrl shift i")
        self.assertEqual(seen("Ek chat - Claude - Google Chrome", CHROME), ("Claude", "browser"))
        self.assertEqual(seen("ChatGPT - Google Chrome", CHROME), ("ChatGPT", "chatgpt-web"))
        self.assertEqual(PROFILES["chatgpt-web"].keys, {"chat.new": "ctrl shift o"})

    def test_websites_installed_as_a_program(self):
        self.assertEqual(seen("Lo-fi beats - YouTube", CHROME, "Chrome._crx_agimnkijcamfeangaknmldooml"), ("YouTube", "youtube"))
        self.assertEqual(seen("(2) WhatsApp Web", CHROME, "Chrome._crx_hnpfjngllnobngcgfapefoaidbinmjnm"), ("WhatsApp", "browser"))

    def test_the_explorer_and_the_desktop_are_the_same_program(self):
        self.assertEqual(seen("Downloads - File Explorer", EXPLORER, "Microsoft.Windows.Explorer", "CabinetWClass"), ("File Explorer", "explorer"))
        for kind in ("Progman", "WorkerW", "Shell_TrayWnd"):
            self.assertEqual(seen("Program Manager", EXPLORER, "", kind), ("Desktop", "desktop"))

    def test_the_start_menu(self):
        for exe in ("SearchHost.exe", "StartMenuExperienceHost.exe"):
            self.assertEqual(seen("Search", rf"C:\Windows\SystemApps\{exe}", "", "Windows.UI.Core.CoreWindow"), ("Start menu", "start"))

    def test_everything_else(self):
        self.assertEqual(seen("notes.txt - Notepad", r"C:\WindowsApps\Notepad\Notepad.exe", "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App"),
                         ("Notepad", "any"))
        self.assertEqual(seen("OBS 32", r"C:\tools\obs64.exe"), ("obs64", "any"))
        self.assertEqual(seen(), ("", "any"))  # it may not even be asked, like a program of the administrator

    def test_the_part_of_a_title_that_is_the_website(self):
        known = {"youtube": "YouTube", "github": "GitHub"}
        for title, name in (("GitHub - gpp/gpp: controller", "GitHub"), ("(12) YouTube", "YouTube"), ("YouTube Help", ""), ("", ""),
                            ("a – YouTube — Mozilla Firefox", "YouTube")):
            self.assertEqual(site_of(title, known), name, title)


class MenuTest(unittest.TestCase):
    """The round menu of every program, as its file says."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.catalog = Catalog(Mine(folder.name))

    def test_every_entry_has_all_it_needs(self):
        for p in PROFILES.values():
            self.assertEqual(len(p.menu), 8, p.id)
            self.assertEqual(len(set(p.menu)), 8, p.id)
            for id_ in p.menu:
                self.assertTrue(0 < len(self.catalog.short(id_)) <= 15, id_)
                self.assertTrue(8 < len(self.catalog.about(id_)) < 52, id_)
                self.assertIn(id_, ICONS)
                if id_ not in PANELS and id_ not in p.press:
                    order = self.catalog.order(id_, p.keys)
                    self.assertTrue(order.kind == "own" or order.what != id_, (p.id, id_, order))

    def test_the_same_things_are_always_in_the_same_place(self):
        for p in PROFILES.values():
            if p.id not in ("pc", "desktop"):
                self.assertEqual((p.menu[5], p.menu[6]), ("pc", "all"), p.id)
            self.assertIn(p.menu[4], ("prompts", "folder.up", "video.find", "window.desktop"), p.id)

    def test_programs_without_a_menu_of_their_own_get_the_usual_one(self):
        self.assertEqual(PROFILES["any"].menu, ("tab.new", "page.find", "text.save", "window.close", "prompts", "pc", "all", "text.undo"))
        self.assertEqual(PROFILES["start"].menu, PROFILES["any"].menu)

    def test_a_shortcut_of_the_program_wins(self):
        self.assertEqual(self.catalog.order("chat.new", PROFILES["claude"].keys).what, "ctrl n")
        self.assertEqual(self.catalog.order("chat.new", PROFILES["chatgpt"].keys).what, "ctrl shift o")
        self.assertEqual(self.catalog.order("tab.new", {}), ("tab.new", "Open a new tab", "keys", "ctrl t"))
        self.assertEqual(self.catalog.order("window.close", {}).kind, "own")

    def test_nothing_in_the_files_is_left_over(self):
        used = {id_ for p in PROFILES.values() for id_ in p.menu}
        self.assertEqual(set(ICONS) - used - {"own"}, set())
        self.assertEqual((set(self.catalog.words["short"]) | set(self.catalog.words["about"])) - used, set())
        for p in PROFILES.values():
            self.assertEqual(set(p.press) - set(p.menu), set(), p.id)


class OwnTest(unittest.TestCase):
    """What the person has added to the menus is kept."""

    MARK = {"name": "Share", "called": "Share", "kind": 50000, "sort": "btn", "place": ["end", 40.0, "start", 20.0]}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.own = Own(self.folder)

    def test_kept(self):
        icon = self.MARK | {"name": "Bhejo", "called": ""}
        self.own.pin("claude", 2, self.MARK)
        self.own.show("claude", icon)
        again = Own(self.folder)
        self.assertEqual((again.pins("claude"), again.shown("claude")), ({2: self.MARK}, [icon]))
        self.assertEqual((again.pins("Notepad"), again.shown("Notepad")), ({}, []))
        again.unpin("claude", 2)
        self.assertEqual((again.pins("claude"), Own(self.folder).pins("claude")), ({}, {}))

    def test_a_full_disk_is_not_the_end(self):
        """It then counts until GP++ is closed."""
        with mock.patch("gpp.apps.save_json", side_effect=OSError("full")):
            self.own.pin("claude", 2, self.MARK)
        self.assertEqual(self.own.pins("claude"), {2: self.MARK})

    def test_one_button_is_in_the_menu_only_once(self):
        self.own.pin("claude", 2, self.MARK)
        self.own.pin("claude", 3, self.MARK)
        self.assertEqual(self.own.pins("claude"), {3: self.MARK})

    def test_the_same_name_replaces_the_older_one(self):
        self.own.show("claude", self.MARK)
        self.own.show("claude", self.MARK | {"sort": "other"})
        self.assertEqual([m["sort"] for m in self.own.shown("claude")], ["other"])

    def test_a_damaged_file_is_not_the_end(self):
        good = json.dumps(self.MARK)
        for broken in ("", "[]", '{"claude": 5}', '{"claude": {"menu": {"9": %s, "x": %s, "1": {"name": "a"}}, "shown": [7, {"name": 3}]}}' % (good, good),
                       '{"claude": {"menu": [], "shown": {"a": 1}}}', '{"claude": {"menu": {"1": %s}}}' % good.replace('"end"', "7")):
            (self.folder / "apps.json").write_text(broken, encoding="utf-8")
            own = Own(self.folder)
            self.assertEqual((own.pins("claude"), own.shown("claude")), ({}, []), broken)


class WatcherTest(unittest.TestCase):
    def setUp(self):
        self.window, self.title, self.told, self.broken = 7, "Downloads", [], None
        self.watcher = Watcher(lambda: self.window, self.look, lambda *what: self.told.append(what), every=0.005)
        self.addCleanup(self.watcher.stop)

    def look(self, window):
        if self.broken:
            raise self.broken("gone in this very moment")
        return Window(window, self.title, EXPLORER, "", "CabinetWClass")

    def until(self, count):
        end = time.perf_counter() + 2
        while len(self.told) < count and time.perf_counter() < end:
            time.sleep(0.005)
        time.sleep(0.03)
        self.assertEqual(len(self.told), count, self.told)
        return self.told[-1][1] if self.told else None

    def test_tells_only_when_something_else_is_in_front(self):
        self.watcher.start()
        self.assertEqual(self.until(1).name, "File Explorer")
        self.title = "Bilder"            # another folder is still the Explorer
        self.until(1)
        self.window = 8                  # a second window of it: its buttons are others
        self.assertEqual(self.until(2).window, 8)

    def test_a_new_page_in_the_same_window(self):
        self.look = self.watcher.look = lambda window: Window(window, self.title, CHROME, "", "")
        self.watcher.programs = PROGRAMS
        self.watcher.start()
        self.assertEqual(self.until(1).name, "Google Chrome")
        self.title = "Lo-fi beats - YouTube - Google Chrome"
        self.assertEqual(self.until(2).profile.id, "youtube")

    def test_no_window_for_a_moment_changes_nothing(self):
        self.watcher.start()
        self.until(1)
        self.window = 0
        self.until(1)

    def test_the_list_of_open_programs_is_not_a_program(self):
        """While L1 and R1 walk through it, the name on the bar stays."""
        self.watcher.start()
        self.until(1)
        look = self.watcher.look
        self.watcher.look = lambda window: look(window)._replace(kind="XamlExplorerHostIslandWindow")
        self.window = 9
        self.until(1)

    def test_an_error_does_not_end_it(self):
        self.broken = OSError
        self.watcher.start()
        self.until(0)
        self.broken = ValueError
        self.until(0)
        self.broken = None
        self.until(1)
        self.assertTrue(self.watcher.thread.is_alive())

    def test_can_be_asked_at_once(self):
        """Someone presses Enter in the very moment another program comes to the front."""
        self.assertEqual(self.watcher.now(9), recognise(self.look(9), [], self.watcher.profiles))
        self.assertEqual([t for t in threading.enumerate() if t.name == "front"], [])


if __name__ == "__main__":
    unittest.main()
