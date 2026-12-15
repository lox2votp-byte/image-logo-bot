"""AI Image & Logo Maker Telegram bot.

Run: BOT_TOKEN=... OWNER_ID=... python3 bot.py
Token/owner are read from environment only. Never hardcode secrets.
"""
from __future__ import annotations

import logging
import os
import threading
import time
import traceback

import telebot
from telebot import types

from app.config import Config
from app.db import DB
from app.emojis import expand_codes, page_count, page_items, rows, tg_emoji_html
from app.i18n import detect_lang, t
from app.images import SIZES, STYLES, as_file, build_prompt_url, fetch_image
from app.logo import COLORS, make_logo
from app.textutil import entity_text, escape_html
from app.panel import Panel

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("image-logo-bot")

CHANNEL_URL = "https://t.me/H_E_D_F"
POWERED_BY = '✦ Powered by <a href="https://t.me/Botifyabot">@Botifyabot</a>'

# per-user conversation state: {user_id: {"step":..., "prompt":..., ...}}
STATE: dict[int, dict] = {}
PANEL: dict[int, int] = {}  # chat_id -> panel message_id (single panel edited in place)


def btn(text: str, data: str, style: str = "success", emoji_id: str | None = None):
    kwargs = {"text": text, "callback_data": data}
    try:
        b = types.InlineKeyboardButton(style=style, **kwargs)
    except TypeError:
        b = types.InlineKeyboardButton(**kwargs)
    if emoji_id:
        try:
            b.icon_custom_emoji_id = emoji_id
        except Exception:
            pass
    return b


class Bot:
    def __init__(self, config: Config, db: DB | None = None):
        self.cfg = config
        self.db = db or DB(config.db_path)
        self.bot = telebot.TeleBot(config.bot_token, parse_mode="HTML")
        self.ui = Panel(self)
        self._register()

    # -- helpers ---------------------------------------------------------
    def lang_of(self, user) -> str:
        stored = self.db.user_lang(user.id)
        return stored or detect_lang(getattr(user, "language_code", None))

    def _t(self, key: str, lang: str) -> str:
        return self.db.text(key) or t(key, lang)

    def _label(self, key: str, lang: str) -> str:
        return self.db.text("label:" + key) or t(key, lang)

    def is_owner(self, user_id: int) -> bool:
        return user_id == self.cfg.owner_id

    def panel(self, chat_id: int, text: str, markup=None, edit: bool = True):
        """Single panel per chat: edit in place when possible."""
        if edit and chat_id in PANEL:
            try:
                self.bot.edit_message_text(text, chat_id, PANEL[chat_id],
                                           reply_markup=markup, parse_mode="HTML")
                return
            except Exception:
                pass
        msg = self.bot.send_message(chat_id, text, reply_markup=markup, parse_mode="HTML")
        PANEL[chat_id] = msg.message_id

    def main_menu_markup(self, user_id: int, lang: str):
        kb = types.InlineKeyboardMarkup()
        kb.row(btn(self._label("make_image", lang), "menu:image", "success"),
               btn(self._label("make_logo", lang), "menu:logo", "primary"))
        kb.row(btn(t("saved", lang), "list:saved", "primary"),
               btn(t("favorites", lang), "list:favorite", "danger"),
               btn(t("recent", lang), "list:recent", "primary"))
        kb.row(btn(self._label("emojis", lang), "emoji:home", "success"),
               btn(t("settings", lang), "menu:settings", "primary"))
        if self.is_owner(user_id):
            kb.row(btn(t("owner_panel", lang), "admin:home", "danger"))
        return kb

    def show_main_menu(self, chat_id: int, user):
        lang = self.lang_of(user)
        self.panel(chat_id, self._t("main_menu", lang), self.main_menu_markup(user.id, lang))

    def home_row(self, lang: str):
        return [btn(t("home", lang), "menu:home", "success")]

    # -- registration ------------------------------------------------------
    def _register(self):
        bot = self.bot

        @bot.message_handler(commands=["start"])
        def on_start(message):
            try:
                self.handle_start(message)
            except Exception:
                self._error(message.chat.id)

        @bot.message_handler(commands=["admin"])
        def on_admin(message):
            try:
                if not self.is_owner(message.from_user.id):
                    self.bot.reply_to(message, t("owner_only", self.lang_of(message.from_user)))
                    return
                self.ui.show(message.chat.id, message.from_user)
            except Exception:
                self._error(message.chat.id)

        @bot.callback_query_handler(func=lambda c: True)
        def on_callback(call):
            log.info("callback from %s: %s", call.from_user.id, (call.data or "")[:40])
            try:
                self.handle_callback(call)
            except Exception:
                self._error(call.message.chat.id if call.message else None)
            finally:
                try:
                    bot.answer_callback_query(call.id)
                except Exception:
                    pass

        @bot.message_handler(content_types=["photo"])
        def on_photo(message):
            try:
                self.handle_photo(message)
            except Exception:
                self._error(message.chat.id)

        @bot.message_handler(content_types=["text"])
        def on_text(message):
            log.info("update from %s: %s", message.from_user.id, (message.text or "")[:40])
            try:
                self.handle_text(message)
            except Exception:
                self._error(message.chat.id)

    def _error(self, chat_id):
        log.error("handler error\n%s", traceback.format_exc())
        try:
            os.makedirs("data", exist_ok=True)
            with open("data/error_log.txt", "a", encoding="utf-8") as fh:
                fh.write(f"{time.ctime()}\n{traceback.format_exc()}\n")
        except Exception:
            pass
        if chat_id:
            try:
                self.bot.send_message(chat_id, "⚠️ حدث خطأ، حاول مرة أخرى. / Something went wrong, try again.")
            except Exception:
                pass

    # -- /start welcome ----------------------------------------------------
    def handle_start(self, message):
        user = message.from_user
        lang = detect_lang(getattr(user, "language_code", None))
        self.db.ensure_user(user.id, getattr(user, "username", None), lang)
        lang = self.lang_of(user)
        self.db.set_welcomed(user.id)
        # One line, then the menu: no channel gate, no extra text.
        photo = self.db.text("welcome_photo")
        if photo:
            msg = self.bot.send_photo(message.chat.id, photo,
                                      caption=self._t("welcome", lang),
                                      reply_markup=self.main_menu_markup(user.id, lang),
                                      parse_mode="HTML")
            PANEL[message.chat.id] = msg.message_id
        else:
            self.panel(message.chat.id, self._t("welcome", lang),
                       self.main_menu_markup(user.id, lang), edit=False)

    # -- callbacks -----------------------------------------------------------
    def handle_callback(self, call):
        user = call.from_user
        chat_id = call.message.chat.id
        data = call.data or ""
        self.db.ensure_user(user.id, getattr(user, "username", None),
                            detect_lang(getattr(user, "language_code", None)))
        lang = self.lang_of(user)

        if data == "welcome:continue":
            self.db.set_welcomed(user.id)  # bypass saved locally; no membership check
            self.show_main_menu(chat_id, user)
            return
        if data.startswith("p:"):
            if not self.is_owner(user.id):
                self.bot.answer_callback_query(call.id, t("owner_only", lang), show_alert=True)
                return
            self.ui.handle(call, data, lang)
            return
        if data.startswith("admin:") or data.startswith("broadcast:"):
            if not self.is_owner(user.id):
                self.bot.answer_callback_query(call.id, t("owner_only", lang), show_alert=True)
                return
            self.handle_admin(call, data, lang)
            return
        if data == "menu:home":
            STATE.pop(user.id, None)
            self.show_main_menu(chat_id, user)
        elif data == "menu:image":
            STATE[user.id] = {"step": "image_prompt"}
            kb = types.InlineKeyboardMarkup(); kb.row(*self.home_row(lang))
            self.panel(chat_id, self._t("ask_prompt", lang), kb)
        elif data == "menu:logo":
            STATE[user.id] = {"step": "logo_name"}
            kb = types.InlineKeyboardMarkup(); kb.row(*self.home_row(lang))
            self.panel(chat_id, self._t("ask_logo_name", lang), kb)
        elif data == "menu:settings":
            kb = types.InlineKeyboardMarkup()
            kb.row(btn(t("lang_toggle", lang), "settings:lang", "primary"))
            kb.row(*self.home_row(lang))
            self.panel(chat_id, t("settings", lang), kb)
        elif data == "settings:lang":
            self.db.set_lang(user.id, "en" if lang == "ar" else "ar")
            self.show_main_menu(chat_id, user)
        elif data.startswith("style:"):
            st = STATE.setdefault(user.id, {})
            st["style"] = data.split(":", 1)[1]
            kb = types.InlineKeyboardMarkup()
            labels = {"square": "⬜ مربع", "portrait": "📱 عمودي", "landscape": "🖥️ أفقي"}
            kb.row(*[btn(labels[s], f"size:{s}", "success") for s in SIZES])
            kb.row(*self.home_row(lang))
            self.panel(chat_id, t("ask_size", lang), kb)
        elif data.startswith("size:"):
            st = STATE.get(user.id, {})
            st["size"] = data.split(":", 1)[1]
            self.generate_image(chat_id, user, lang)
        elif data.startswith("logocolor:"):
            st = STATE.get(user.id, {})
            st["color"] = data.split(":", 1)[1]
            self.generate_logo(chat_id, user, lang)
        elif data.startswith("list:"):
            self.show_list(chat_id, user, lang, data.split(":", 1)[1])
        elif data.startswith("fav:") or data.startswith("save:"):
            flag = "favorite" if data.startswith("fav:") else "saved"
            gen_id = int(data.split(":", 1)[1])
            result = self.db.toggle_flag(gen_id, user.id, flag)
            if result is not None:
                self.bot.answer_callback_query(call.id, "✅" if result else "↩️")
        elif data.startswith("copy:"):
            gen = self.db.get_generation(int(data.split(":", 1)[1]))
            if gen and gen["user_id"] == user.id:
                self.bot.send_message(chat_id, f"📋 <code>{escape_html(gen['prompt'] or '')}</code>", parse_mode="HTML")
        elif data.startswith("del:"):
            gid = int(data.split(":", 1)[1])
            if self.db.delete_generation(gid, user.id):
                self.bot.answer_callback_query(call.id, "🗑 حُذف")
                self.show_list(chat_id, user, lang, "recent")
        elif data.startswith("again:"):
            gen = self.db.get_generation(int(data.split(":", 1)[1]))
            if gen and gen["user_id"] == user.id and gen["kind"] == "image":
                STATE[user.id] = {"step": "image_ready", "prompt": gen["prompt"],
                                  "style": gen["style"], "size": gen["size"]}
                self.generate_image(chat_id, user, lang)
        elif data == "emoji:home":
            self.show_emoji_home(chat_id, user, lang)
        elif data.startswith("emoji:page:"):
            self.show_emoji_page(chat_id, user, lang, int(data.rsplit(":", 1)[1]))
        elif data.startswith("emoji:section:"):
            self.show_emoji_section(chat_id, user, lang, data.rsplit(":", 1)[1])
        elif data.startswith("emoji:save:") or data.startswith("emoji:fav:"):
            kind = "saved" if data.startswith("emoji:save:") else "favorite"
            code = int(data.rsplit(":", 1)[1])
            added = self.db.toggle_emoji_saved(user.id, code, kind)
            self.bot.answer_callback_query(call.id, "✅ أُضيف" if added else "↩️ أُزيل")
        elif data.startswith("emoji:pick:"):
            self.pick_emoji(chat_id, user, lang, int(data.rsplit(":", 1)[1]))

    # -- text input ------------------------------------------------------------
    def handle_text(self, message):
        user = message.from_user
        chat_id = message.chat.id
        self.db.ensure_user(user.id, getattr(user, "username", None),
                            detect_lang(getattr(user, "language_code", None)))
        lang = self.lang_of(user)
        if self.db.is_banned(user.id) and not self.is_owner(user.id):
            self.bot.send_message(chat_id, "⛔ أنت محظور من استخدام البوت.")
            return
        text = (message.text or "").strip()

        # custom emoji entities in user text -> save as {100+} codes
        for entity in (message.entities or []):
            if getattr(entity, "type", "") == "custom_emoji" and getattr(entity, "custom_emoji_id", None):
                code = self.db.add_custom_emoji(user.id, entity.custom_emoji_id)
                self.bot.send_message(
                    chat_id, f"✅ حُفظ الإيموجي بكود {{{code}}}: "
                             f"{tg_emoji_html(1)}".replace(
                                 tg_emoji_html(1),
                                 f'<tg-emoji emoji-id="{entity.custom_emoji_id}">✨</tg-emoji>'),
                    parse_mode="HTML")

        st = STATE.get(user.id, {})
        step = st.get("step")
        if step == "broadcast_text" and self.is_owner(user.id):
            st["broadcast"] = text
            kb = types.InlineKeyboardMarkup()
            kb.row(btn("📢 تأكيد الإرسال للكل", "broadcast:confirm", "danger"),
                   btn("❌ إلغاء", "admin:home", "primary"))
            self.panel(chat_id, f"معاينة:\n{escape_html(text)}", kb)
            return
        if isinstance(step, str) and step.startswith("set_text:") and self.is_owner(user.id):
            key = step.split(":", 1)[1]
            self.db.set_text(key, text[:1000])
            STATE.pop(user.id, None)
            self.ui.show(chat_id, user, "✅ حُفظ النص.")
            return
        if step == "reset_user" and self.is_owner(user.id):
            if text.isdigit():
                self.db.reset_today(int(text))
                self.panel(chat_id, f"✅ صُفّر حد المستخدم {text} لليوم.", self.admin_markup(lang))
            return
        if step == "image_prompt" and text:
            st.update(step="image_style", prompt=text[:500])
            kb = types.InlineKeyboardMarkup()
            buttons = [btn(label, f"style:{key}", "success") for key, (label, _) in STYLES.items()]
            for row in [buttons[i:i + 3] for i in range(0, len(buttons), 3)]:
                kb.row(*row)
            kb.row(*self.home_row(lang))
            self.panel(chat_id, t("ask_style", lang), kb)
        elif step == "logo_name" and text:
            st.update(step="logo_slogan", name=text[:40])
            kb = types.InlineKeyboardMarkup(); kb.row(*self.home_row(lang))
            self.panel(chat_id, t("ask_logo_slogan", lang), kb)
        elif step == "logo_slogan":
            st.update(step="logo_color", slogan=text[:60])
            kb = types.InlineKeyboardMarkup()
            labels = {"green": "🟢 أخضر", "blue": "🔵 أزرق", "purple": "🟣 بنفسجي",
                      "orange": "🟠 برتقالي", "dark": "⚫ داكن", "gold": "🟡 ذهبي",
                      "clear": "⬜ شفاف PNG"}
            buttons = [btn(labels[c], f"logocolor:{c}", "success") for c in COLORS]
            for row in [buttons[i:i + 3] for i in range(0, len(buttons), 3)]:
                kb.row(*row)
            kb.row(*self.home_row(lang))
            self.panel(chat_id, t("ask_logo_color", lang), kb)
        else:
            self.show_main_menu(chat_id, user)
            return
        if self.cfg.delete_user_messages:
            try:
                self.bot.delete_message(chat_id, message.message_id)
            except Exception:
                pass

    def handle_photo(self, message):
        user = message.from_user
        if not self.is_owner(user.id):
            return
        if STATE.get(user.id, {}).get("step") == "set_welcome_photo":
            file_id = message.photo[-1].file_id
            self.db.set_text("welcome_photo", file_id)
            STATE.pop(user.id, None)
            self.ui.show(message.chat.id, user, "✅ حُفظت صورة الترحيب.")

    # -- generation --------------------------------------------------------------
    def _check_limit(self, chat_id, user, lang) -> bool:
        if self.db.paused() and not self.is_owner(user.id):
            self.panel(chat_id, self._t("paused", lang), self.main_menu_markup(user.id, lang))
            return False
        bonus = int(self.db.get_setting(f"bonus:{user.id}", "0") or 0)
        if not self.is_owner(user.id) and self.db.today_count(user.id) >= self.cfg.daily_limit + bonus:
            self.panel(chat_id, self._t("daily_limit", lang), self.main_menu_markup(user.id, lang))
            return False
        return True

    def _result_markup(self, gen_id: int, lang: str):
        kb = types.InlineKeyboardMarkup()
        kb.row(btn("❤️ مفضلة", f"fav:{gen_id}", "danger"),
               btn("⭐ حفظ", f"save:{gen_id}", "primary"),
               btn(t("again", lang), f"again:{gen_id}", "success"))
        kb.row(btn("📋 نسخ الوصف", f"copy:{gen_id}", "primary"),
               btn("🗑 حذف", f"del:{gen_id}", "danger"))
        kb.row(*self.home_row(lang))
        return kb

    def generate_image(self, chat_id, user, lang):
        if not self._check_limit(chat_id, user, lang):
            return
        st = STATE.get(user.id, {})
        prompt, style, size = st.get("prompt", ""), st.get("style", "realistic"), st.get("size", "square")
        self.panel(chat_id, t("generating", lang))
        url = build_prompt_url(self.cfg.pollinations_base, prompt, style, size,
                               seed=int(time.time()) % 100000)
        try:
            data = fetch_image(url)
        except Exception:
            log.warning("pollinations failed\n%s", traceback.format_exc())
            kb = types.InlineKeyboardMarkup(); kb.row(*self.home_row(lang))
            self.panel(chat_id, t("gen_failed", lang), kb)
            return
        gen_id = self.db.add_generation(user.id, "image", prompt, style, size, url=url)
        self.db.add_point(user.id, 1)
        caption = f"🎨 {escape_html(prompt[:200])}"
        msg = self.bot.send_photo(chat_id, as_file(data), caption=caption,
                                  reply_markup=self._result_markup(gen_id, lang), parse_mode="HTML")
        PANEL[chat_id] = msg.message_id
        STATE.pop(user.id, None)

    def generate_logo(self, chat_id, user, lang):
        if not self._check_limit(chat_id, user, lang):
            return
        st = STATE.get(user.id, {})
        name, slogan, color = st.get("name", "Logo"), st.get("slogan", ""), st.get("color", "green")
        self.panel(chat_id, t("generating", lang))
        data = make_logo(name, slogan, color)
        gen_id = self.db.add_generation(user.id, "logo", name, color, "square")
        self.db.add_point(user.id, 1)
        msg = self.bot.send_photo(chat_id, as_file(data, "logo.png"),
                                  caption=f"🏷️ {escape_html(name)}",
                                  reply_markup=self._result_markup(gen_id, lang), parse_mode="HTML")
        PANEL[chat_id] = msg.message_id
        STATE.pop(user.id, None)

    # -- lists ---------------------------------------------------------------------
    def show_list(self, chat_id, user, lang, kind: str):
        items = self.db.list_generations(user.id, kind)
        if not items:
            kb = types.InlineKeyboardMarkup(); kb.row(*self.home_row(lang))
            self.panel(chat_id, t("empty_list", lang), kb)
            return
        lines = []
        for g in items:
            icon = "🎨" if g["kind"] == "image" else "🏷️"
            lines.append(f"{icon} #{g['id']} {escape_html((g['prompt'] or '')[:60])}")
        kb = types.InlineKeyboardMarkup(); kb.row(*self.home_row(lang))
        self.panel(chat_id, "\n".join(lines), kb)

    # -- emoji picker ----------------------------------------------------------------
    def show_emoji_home(self, chat_id, user, lang):
        kb = types.InlineKeyboardMarkup()
        kb.row(btn("⭐ المحفوظة", "emoji:section:saved", "primary"),
               btn("❤️ المفضلة", "emoji:section:favorite", "danger"),
               btn("🕘 المستخدمة مؤخراً", "emoji:section:recent", "primary"))
        kb.row(btn("😀 كل الإيموجيات (1-96)", "emoji:page:0", "success"))
        kb.row(*self.home_row(lang))
        self.panel(chat_id, t("emoji_title", lang), kb)

    def _emoji_grid(self, codes: list[int]):
        kb = types.InlineKeyboardMarkup()
        from app.emojis import emoji_id_for_code
        buttons = [btn(str(code), f"emoji:pick:{code}", "primary",
                       emoji_id=emoji_id_for_code(code)) for code in codes]
        for row in rows(buttons):
            kb.row(*row)
        return kb

    def show_emoji_page(self, chat_id, user, lang, page: int):
        page = max(0, min(page, page_count() - 1))
        codes = [code for code, _ in page_items(page)]
        kb = self._emoji_grid(codes)
        nav = []
        if page > 0:
            nav.append(btn(t("prev", lang), f"emoji:page:{page - 1}", "primary"))
        if page < page_count() - 1:
            nav.append(btn(t("next", lang), f"emoji:page:{page + 1}", "success"))
        if nav:
            kb.row(*nav)
        kb.row(btn("⭐ حفظ/إلغاء آخر إيموجي", "emoji:section:saved", "primary"))
        kb.row(*self.home_row(lang))
        self.panel(chat_id, f"{t('emoji_title', lang)}\nصفحة {page + 1}/{page_count()}", kb)

    def show_emoji_section(self, chat_id, user, lang, section: str):
        if section == "recent":
            codes = self.db.recent_emojis(user.id)
        else:
            codes = self.db.saved_emojis(user.id, section)
        if not codes:
            kb = types.InlineKeyboardMarkup()
            kb.row(btn("😀 كل الإيموجيات", "emoji:page:0", "success"))
            kb.row(*self.home_row(lang))
            self.panel(chat_id, t("empty_list", lang), kb)
            return
        kb = self._emoji_grid(codes[:16])
        kb.row(*self.home_row(lang))
        self.panel(chat_id, t("emoji_title", lang), kb)

    def pick_emoji(self, chat_id, user, lang, code: int):
        self.db.record_emoji_use(user.id, code)
        text = self.db.append_design_text(user.id, "{%d}" % code)
        custom = self.db.custom_emojis(user.id)
        snippet = expand_codes("{%d}" % code, custom)
        kb = types.InlineKeyboardMarkup()
        kb.row(btn("⭐ حفظ", f"emoji:save:{code}", "primary"),
               btn("❤️ مفضلة", f"emoji:fav:{code}", "danger"))
        kb.row(btn("😀 المزيد", "emoji:page:0", "success"), *self.home_row(lang))
        self.panel(chat_id,
                   f"{snippet} أُضيف الكود <code>{{{code}}}</code>\n"
                   f"نص تصميمك: {escape_html(text)}\n"
                   f"HTML: <code>{escape_html(snippet)}</code>", kb)

    # -- admin -------------------------------------------------------------------------
    def admin_markup(self, lang: str):
        paused = self.db.paused()
        kb = types.InlineKeyboardMarkup()
        kb.row(btn("📈 إحصائيات", "admin:stats", "primary"),
               btn("👥 المستخدمون", "admin:users", "primary"))
        kb.row(btn("▶️ استئناف الإنشاء" if paused else "⏸️ إيقاف الإنشاء",
                   "admin:toggle_pause", "success" if paused else "danger"))
        kb.row(btn("♻️ تصفير حد مستخدم", "admin:reset", "primary"),
               btn("📢 رسالة جماعية", "admin:broadcast", "danger"))
        kb.row(*self.home_row(lang))
        return kb

    def show_admin(self, chat_id, user):
        lang = self.lang_of(user)
        s = self.db.stats()
        self.panel(chat_id,
                   f"🛠️ لوحة المالك\n👥 المستخدمون: {s['users']}\n"
                   f"🎨 إنشاءات اليوم: {s['today']}\n📦 المجموع: {s['total']}\n"
                   f"الحالة: {'متوقف ⏸️' if self.db.paused() else 'يعمل ✅'}",
                   self.admin_markup(lang))

    def handle_admin(self, call, data: str, lang: str):
        user, chat_id = call.from_user, call.message.chat.id
        if data == "admin:home" or data == "admin:stats":
            self.show_admin(chat_id, user)
        elif data == "admin:users":
            ids = self.db.all_user_ids()
            self.panel(chat_id, f"👥 عدد المستخدمين: {len(ids)}", self.admin_markup(lang))
        elif data == "admin:toggle_pause":
            self.db.set_setting("paused", "0" if self.db.paused() else "1")
            self.show_admin(chat_id, user)
        elif data == "admin:reset":
            STATE[user.id] = {"step": "reset_user"}
            self.panel(chat_id, "أرسل معرف المستخدم الرقمي لتصفير حده اليوم:", self.admin_markup(lang))
        elif data == "admin:broadcast":
            STATE[user.id] = {"step": "broadcast_text"}
            self.panel(chat_id, "أرسل نص الرسالة الجماعية:", self.admin_markup(lang))
        elif data == "broadcast:confirm":
            text = STATE.get(user.id, {}).get("broadcast", "")
            sent = 0
            for uid in self.db.all_user_ids():
                try:
                    self.bot.send_message(uid, escape_html(text), parse_mode="HTML")
                    sent += 1
                except Exception:
                    continue
            STATE.pop(user.id, None)
            self.panel(chat_id, f"✅ أُرسلت إلى {sent} مستخدم.", self.admin_markup(lang))

    # -- background ----------------------------------------------------------------------
    def background_loop(self):
        while True:
            time.sleep(6 * 3600)
            try:
                self.db.backup(self.cfg.backup_dir, keep=20)
                log.info("backup done")
            except Exception:
                log.error("backup failed\n%s", traceback.format_exc())

    def run(self):
        threading.Thread(target=self.background_loop, daemon=True).start()
        log.info("bot starting (polling)")
        self.bot.infinity_polling(timeout=30, long_polling_timeout=25)


def main():
    config = Config.from_env()
    Bot(config).run()


if __name__ == "__main__":
    main()
