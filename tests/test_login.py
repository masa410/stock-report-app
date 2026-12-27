"""ログインを覚える札の試験（ダミーの合い言葉と鍵だけを使う）。"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login_token as lt

NOW = 1_800_000_000
PW, KEY = "dummy-pass", "dummy-secret"


class TestLoginToken(unittest.TestCase):
    def setUp(self):
        self.token = lt.make(PW, KEY, NOW)

    def test_valid_within_hours(self):
        self.assertTrue(lt.check(self.token, PW, KEY, NOW))
        self.assertTrue(lt.check(self.token, PW, KEY, NOW + lt.HOURS * 3600 - 1))

    def test_expired(self):
        self.assertFalse(lt.check(self.token, PW, KEY, NOW + lt.HOURS * 3600))

    def test_password_or_key_changed(self):
        self.assertFalse(lt.check(self.token, "other", KEY, NOW))
        self.assertFalse(lt.check(self.token, PW, "other", NOW))

    def test_tampered_or_broken(self):
        expires, sig = self.token.split(".")
        self.assertFalse(lt.check("%d.%s" % (int(expires) + 1, sig), PW, KEY, NOW))
        for bad in (None, "", "abc", "123", "9999999999.deadbeef", expires + ".", expires + ".あ", "9" * 40 + ".x"):
            self.assertFalse(lt.check(bad, PW, KEY, NOW), bad)

    def test_no_password_never_passes(self):
        self.assertFalse(lt.check(self.token, "", KEY, NOW))

    def test_password_is_not_in_token(self):
        self.assertNotIn(PW, self.token)


if __name__ == "__main__":
    unittest.main()
