import threading
import time
import unittest

from gpp.scribe import mel_bank, once
from gpp.typist import Typist, change, trust


class OnceTest(unittest.TestCase):
    def test_what_the_model_really_said_twice(self):
        line = "Login page ka button blue color mein change karo."
        for said, wanted in ((f"{line} Login page ka button blue color mein change karo", line),
                             ("Is error ko dekho aur batao ki problem kahan hai? Is error ko dekho aur batao",
                              "Is error ko dekho aur batao ki problem kahan hai?"),
                             ("Is function mein bug hai. Isko fix karo aur test bhi likho. Isko fix karo aur test bhi likho.",
                              "Is function mein bug hai. Isko fix karo aur test bhi likho."),
                             ("Is error ko dekho aur batao ki problem kahan hai? Kahan hai? Is error ko dekho",
                              "Is error ko dekho aur batao ki problem kahan hai?")):
            self.assertEqual(once(said), wanted)

    def test_normal_sentences_stay(self):
        for line in ("Haan theek hai, kar do.", "Dheere dheere karo, jaldi jaldi mat karo.", "Hello", "",
                     "Page ka title badlo aur page ka color bhi badlo."):
            self.assertEqual(once(line), line)

    def test_filters(self):
        bank = mel_bank()
        self.assertEqual(bank.shape, (128, 201))
        self.assertTrue((bank.max(axis=1) > 0).all() and (bank >= 0).all())


class TrustTest(unittest.TestCase):
    def test_when_the_careful_text_wins(self):
        for better, quick, answer in (
                ("Login page ka button blue color mein change karo.", "login page ka parchan blue column mein change karo", True),
                ("Commit karo aur GitHub par push kar do.", "kamit karo aur kitaab par push karju", True),
                ("Is error ko dekho.", "is error ko dekho", False),          # the same words
                ("", "is error ko dekho", False), ("Toh toh karein.", "login page ka button blue karo", False),
                ("Haanti pe.", "haan theek hai", False)):
            self.assertEqual(trust(better, quick), answer, (better, quick))

    def test_only_what_differs_is_written_again(self):
        self.assertEqual(change("login page ka column karo ", "Login page ka color karo. "), (9, "or karo. "))
        self.assertEqual(change("abc ", "abc "), (0, ""))
        self.assertEqual(change("", "naya "), (0, "naya "))


class Page:
    """A text box, as the keys that arrive would leave it."""

    def __init__(self):
        self.text_, self.erased = "", 0

    def text(self, words):
        self.text_ += words

    def erase(self, n):
        self.erased += n
        self.text_ = self.text_[:len(self.text_) - n] if n else self.text_


class TypistTest(unittest.TestCase):
    def setUp(self):
        self.page, self.told, self.front, self.place, self.touched = Page(), [], 7, True, -1.0
        self.typist = Typist(self.page, lambda: self.front, lambda: self.place, lambda since: self.touched > since,
                             lambda *what: self.told.append(what))

    def done(self):
        ready = threading.Event()
        self.typist.jobs.put((ready.set,))
        self.assertTrue(ready.wait(2))
        return self.page.text_

    def test_corrects_only_the_wrong_part(self):
        self.typist.write([((1, 0), "login page ka parchan blue karo")], 7)
        self.typist.better((1, 0), "Login page ka button blue karo.")
        self.assertEqual(self.done(), "login page ka button blue karo. ")
        self.assertEqual(self.page.erased, len("parchan blue karo "))

    def test_corrects_an_earlier_sentence(self):
        self.typist.write([((1, 0), "ek kitaab"), ((1, 1), "do line")], 7)
        self.typist.write([((2, 0), "teen line")], 7)
        self.typist.better((1, 0), "ek github")
        self.assertEqual(self.done(), "ek github do line teen line ")

    def test_leaves_it_when_something_else_happened(self):
        for change_ in ("front", "touched"):
            self.setUp()
            self.typist.write([((1, 0), "galat shabd")], 7)
            self.done()
            setattr(self, change_, 99 if change_ == "front" else time.perf_counter() + 1)
            self.typist.better((1, 0), "sahi shabd")
            self.assertEqual(self.done(), "galat shabd ")

    def test_after_something_else_a_new_text_begins(self):
        self.typist.write([((1, 0), "pehla")], 7)
        self.done()
        self.touched = time.perf_counter()
        time.sleep(0.01)
        self.typist.write([((2, 0), "doosra")], 7)
        self.typist.better((1, 0), "badla hua")   # too late for this one
        self.typist.better((2, 0), "doosra theek")
        self.assertEqual(self.done(), "pehla doosra theek ")

    def test_take_back(self):
        self.typist.write([((1, 0), "ek"), ((1, 1), "do")], 7)
        self.typist.write([((2, 0), "teen")], 7)
        nothing = []
        self.typist.take_back(lambda: nothing.append(1))
        self.assertEqual(self.done(), "ek do ")
        self.typist.better((2, 0), "teeen")       # it is gone
        self.typist.take_back(lambda: nothing.append(1))
        self.assertEqual((self.done(), nothing), ("", []))
        self.typist.take_back(lambda: nothing.append(1))
        self.done()
        self.assertEqual(nothing, [1])

    def test_no_place_to_write(self):
        self.place = False
        self.typist.write([((1, 0), "kahin nahi")], 7)
        self.assertEqual((self.done(), self.told), ("", [("noplace", "kahin nahi")]))


if __name__ == "__main__":
    unittest.main()
