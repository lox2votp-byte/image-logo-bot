import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.config import Config
from app.db import DB
from app.emojis import (READY_EMOJIS_LIST, emoji_id_for_code, expand_codes,
                        page_count, page_items, tg_emoji_html)
from app.images import build_prompt_url
from app.logo import make_logo
from app.textutil import escape_html, utf16_len, utf16_offset_map


def fake_user(uid=111, lang="ar"):
    u = MagicMock()
    u.id = uid
    u.username = "tester"
    u.language_code = lang
    return u


def fake_message(uid=111, text="/start", lang="ar"):
    m = MagicMock()
    m.from_user = fake_user(uid, lang)
    m.chat.id = uid
    m.text = text
    m.message_id = 1
    m.entities = []
    return m


class TestEmojis(unittest.TestCase):
    def test_list_96(self):
        self.assertEqual(len(READY_EMOJIS_LIST), 96)
        self.assertEqual(emoji_id_for_code(1), READY_EMOJIS_LIST[0])
        self.assertEqual(emoji_id_for_code(96), READY_EMOJIS_LIST[95])
        self.assertIsNone(emoji_id_for_code(97))

    def test_pagination(self):
        self.assertEqual(page_count(), 6)
        self.assertEqual(len(page_items(0)), 16)
        self.assertEqual(page_items(0)[0][0], 1)
        self.assertEqual(page_items(5)[-1][0], 96)

    def test_expand_codes(self):
        html = expand_codes("hi {1} and {100}", {100: "999"})
        self.assertIn(f'emoji-id="{READY_EMOJIS_LIST[0]}"', html)
        self.assertIn('emoji-id="999"', html)
        self.assertIn("<tg-emoji", tg_emoji_html(2))


class TestHelpers(unittest.TestCase):
    def test_escape_and_utf16(self):
        self.assertEqual(escape_html("<b>&"), "&lt;b&gt;&amp;")
        self.assertEqual(utf16_len("a😀b"), 4)
        self.assertEqual(utf16_offset_map("a😀b"), [0, 1, 3, 4])

    def test_prompt_url(self):
        url = build_prompt_url("https://image.pollinations.ai/prompt",
                               "قطة لطيفة", "anime", "portrait", seed=7)
        self.assertTrue(url.startswith("https://image.pollinations.ai/prompt/"))
        self.assertIn("width=832", url)
        self.assertIn("seed=7", url)
        self.assertNotIn(" ", url)

    def test_logo_png(self):
        data = make_logo("BLOX STUDIO", "قصص رعب", "green")
        self.assertTrue(data.startswith(b"\x89PNG"))
        self.assertGreater(len(data), 5000)
        data_ar = make_logo("أسامة", "شعار", "blue")
        self.assertTrue(data_ar.startswith(b"\x89PNG"))


class TestBotFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = DB(os.path.join(self.tmp.name, "test.db"))
        cfg = Config(bot_token="TEST:TOKEN", owner_id=999, daily_limit=2,
                     db_path=os.path.join(self.tmp.name, "test.db"))
        with patch("bot.telebot.TeleBot") as MockBot:
            self.mock_bot = MockBot.return_value
            self.mock_bot.send_message.return_value.message_id = 42
            self.mock_bot.send_photo.return_value.message_id = 43
            import bot as bot_module
            self.app = bot_module.Bot(cfg, db=self.db)
            self.app.bot = self.mock_bot

    def tearDown(self):
        self.tmp.cleanup()

    def test_welcome_then_bypass_saved(self):
        self.app.handle_start(fake_message(111))
        sent_text = self.mock_bot.send_message.call_args[0][1]
        self.assertIn("Powered by", sent_text)
        self.assertEqual(sent_text.count("Powered by"), 1)
        markup = self.mock_bot.send_message.call_args[1]["reply_markup"]
        flat = [b for row in markup.keyboard for b in row]
        self.assertTrue(any(getattr(b, "url", None) == "https://t.me/H_E_D_F" for b in flat))
        self.assertFalse(self.db.welcomed(111))
        call = MagicMock()
        call.from_user = fake_user(111)
        call.message.chat.id = 111
        call.data = "welcome:continue"
        call.id = "1"
        self.app.handle_callback(call)
        self.assertTrue(self.db.welcomed(111))

    def test_owner_check(self):
        self.assertTrue(self.app.is_owner(999))
        self.assertFalse(self.app.is_owner(111))
        call = MagicMock()
        call.from_user = fake_user(111)
        call.message.chat.id = 111
        call.data = "admin:stats"
        call.id = "2"
        self.app.handle_callback(call)
        self.mock_bot.answer_callback_query.assert_called()

    def test_daily_limit(self):
        self.db.ensure_user(111, "t", "ar")
        self.assertEqual(self.db.today_count(111), 0)
        self.db.add_generation(111, "image", "a", "anime", "square")
        self.db.add_generation(111, "image", "b", "anime", "square")
        self.assertEqual(self.db.today_count(111), 2)
        self.assertFalse(self.app._check_limit(111, fake_user(111), "ar"))
        self.db.reset_today(111)
        self.assertEqual(self.db.today_count(111), 0)

    def test_emoji_pick_and_custom_code(self):
        self.db.ensure_user(111, "t", "ar")
        self.app.pick_emoji(111, fake_user(111), "ar", 5)
        self.assertEqual(self.db.recent_emojis(111), [5])
        code = self.db.add_custom_emoji(111, "12345")
        self.assertEqual(code, 100)
        code2 = self.db.add_custom_emoji(111, "67890")
        self.assertEqual(code2, 101)


if __name__ == "__main__":
    unittest.main()
