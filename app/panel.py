"""Owner panel: one message, edited in place, inline buttons only, two per row."""
from __future__ import annotations

import os
import random
import time

from telebot import types

STARTED = time.time()


def _btn(text: str, data: str, style: str = "primary", emoji_id: str | None = None):
    try:
        b = types.InlineKeyboardButton(text=text, callback_data=data, style=style)
    except TypeError:
        b = types.InlineKeyboardButton(text=text, callback_data=data)
    if emoji_id:
        try:
            b.icon_custom_emoji_id = emoji_id
        except Exception:
            pass
    return b


def _link(text: str, url: str, style: str = "primary"):
    try:
        return types.InlineKeyboardButton(text=text, url=url, style=style)
    except TypeError:
        return types.InlineKeyboardButton(text=text, url=url)


class Panel:
    def __init__(self, app):
        self.app = app
        self.db = app.db
        self.cfg = app.cfg

    # ---------------------------------------------------------------- text
    def bot_username(self) -> str:
        try:
            return self.app.bot.get_me().username or "bot"
        except Exception:
            return "bot"

    def header(self, extra: str = "") -> str:
        paused = "متوقفة ⏸️" if self.db.paused() else "تعمل ✅"
        line = (f"🛠️ <b>لوحة التحكم</b> — {self.bot_username()}\n"
                f"الأوامر: /admin · /start · إلغاء\n"
                f"الحالة: {paused}")
        return line + (f"\n{extra}" if extra else "")

    # -------------------------------------------------------------- markup
    def markup(self, user_id: int):
        b = _btn
        kb = types.InlineKeyboardMarkup()
        kb.row(b("📦 الطلبات", "p:jobs", "primary"), b("🧩 الخدمات", "p:services", "primary"))
        kb.row(b("📣 التسويق", "p:market", "primary"), b("💰 المال", "p:money", "primary"))
        kb.row(b("🎨 الشكل", "p:look", "primary"), b("👥 المستخدمون", "p:users", "primary"))
        kb.row(b("📊 الاحصائيات", "p:stats", "primary"), b("⚙️ الاعدادات", "p:settings", "primary"))
        kb.row(b("👁️ معاينة", "p:preview", "primary"), b("📶 الحالة", "p:status", "success"))
        kb.row(b("🔗 ازرار الاونلاين", "p:links", "primary"), b("🌐 اللغة", "p:lang", "primary"))
        paused = self.db.paused()
        kb.row(b("🚧 وضع الصيانة", "p:maint", "danger" if paused else "success"),
               b("🧰 أدوات الإدارة", "p:tools", "primary"))
        kb.row(b("🤖 اعدادات البوت (BotFather)", "p:botfather", "primary"))
        kb.row(b("💬 الردود", "p:replies", "primary"), b("⛔ حظر الاعضاء", "p:bans", "danger"))
        kb.row(b("✅ الطلبات المنجزة", "p:done", "success"), b("💎 النقاط", "p:points", "primary"))
        kb.row(b("🎡 عجلة الحظ", "p:wheel", "success"), b("🏆 المسابقة الاسبوعية", "p:contest", "primary"))
        kb.row(b("🏠 القائمة الرئيسية", "menu:home", "primary"))
        return kb

    def back(self):
        kb = types.InlineKeyboardMarkup()
        kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
        return kb

    # --------------------------------------------------------------- views
    def show(self, chat_id: int, user, extra: str = ""):
        self.app.panel(chat_id, self.header(extra), self.markup(user.id))

    def handle(self, call, data: str, lang: str):
        chat_id = call.message.chat.id
        user = call.from_user
        sec = data.split(":", 1)[1] if ":" in data else "home"
        if sec == "home":
            self.show(chat_id, user)
        elif sec == "jobs":
            rows = self.db.recent_generations(10)
            lines = [f"#{r['id']} {r['kind']} · {r['prompt'][:28]} · {r['user_id']}" for r in rows] or ["لا طلبات بعد"]
            self.app.panel(chat_id, self.header("📦 <b>آخر الطلبات</b>\n" + "\n".join(lines)), self.back())
        elif sec == "done":
            rows = [r for r in self.db.recent_generations(50) if r["kind"] in ("image", "logo")]
            lines = [f"✅ #{r['id']} {r['kind']} · {r['prompt'][:26]}" for r in rows[:10]] or ["لا شيء بعد"]
            self.app.panel(chat_id, self.header("✅ <b>الطلبات المنجزة</b>\n" + "\n".join(lines)), self.back())
        elif sec == "services":
            kb = types.InlineKeyboardMarkup()
            kb.row(_btn("🎨 صنع صورة", "menu:image", "success"), _btn("🏷️ صنع شعار", "menu:logo", "primary"))
            kb.row(_btn("😀 الإيموجيات", "emoji:home", "success"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header("🧩 <b>الخدمات</b>\nاختر خدمة لتجربتها كما يراها المستخدم."), kb)
        elif sec == "market":
            uname = self.bot_username()
            ref = f"https://t.me/{uname}?start=ref_{user.id}"
            text = (self.header("📣 <b>التسويق</b>\n"
                                f"رابط البوت: https://t.me/{uname}\n"
                                f"رابط الدعوة: {ref}\n\n"
                                f"رسالة جاهزة:\nجرّب بوت الصور والشعارات: https://t.me/{uname}"))
            kb = types.InlineKeyboardMarkup()
            kb.row(_link("🔗 فتح البوت", f"https://t.me/{uname}", "success"))
            kb.row(_btn("📋 نسخ رابط الدعوة", "p:copyref", "primary"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, text, kb)
        elif sec == "copyref":
            kb = types.InlineKeyboardMarkup()
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header(f"📋 رابط دعوتك:\nhttps://t.me/{self.bot_username()}?start=ref_{user.id}"), kb)
        elif sec == "money":
            c = self.db.counts()
            top = self.db.top_points(0, 5)
            lines = [f"• {r['username'] or r['user_id']}: {r['points']}" for r in top] or ["—"]
            text = (self.header("💰 <b>المال والاستخدام</b>\n"
                                f"لا مدفوعات في هذا البوت.\n"
                                f"حد اليوم لكل مستخدم: {self.cfg.daily_limit}\n"
                                f"إنشاءات اليوم: {c['today']} · المجموع: {c['total']}\n\n"
                                "<b>أكثر النقاط:</b>\n" + "\n".join(lines)))
            self.app.panel(chat_id, text, self.back())
        elif sec == "look":
            kb = types.InlineKeyboardMarkup()
            kb.row(_btn(f"النمط: {self.db.get_setting('def_style', 'realistic')}", "p:style", "primary"),
                   _btn(f"المقاس: {self.db.get_setting('def_size', 'square')}", "p:size", "primary"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header("🎨 <b>الشكل</b>\nالنمط والمقاس الافتراضيان للمستخدمين الجدد."), kb)
        elif sec == "style":
            self.db.set_setting("def_style", {"realistic": "anime", "anime": "3d", "3d": "logo", "logo": "icon", "icon": "realistic"}.get(self.db.get_setting("def_style", "realistic"), "realistic"))
            self.handle(call, "p:look", lang)
        elif sec == "size":
            self.db.set_setting("def_size", {"square": "portrait", "portrait": "landscape", "landscape": "square"}.get(self.db.get_setting("def_size", "square"), "square"))
            self.handle(call, "p:look", lang)
        elif sec == "users":
            rows = self.db.recent_users(10)
            lines = [f"• {r['username'] or r['user_id']} ({r['user_id']})" for r in rows] or ["لا مستخدمون"]
            kb = types.InlineKeyboardMarkup()
            for r in rows[:5]:
                kb.row(_btn(f"⛔ حظر {r['user_id']}", f"p:ban:{r['user_id']}", "danger"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header(f"👥 <b>المستخدمون</b> ({len(rows)})\n" + "\n".join(lines)), kb)
        elif sec.startswith("ban:"):
            uid = int(sec.split(":", 1)[1])
            self.db.ban(uid, "من اللوحة")
            self.handle(call, "p:users", lang)
        elif sec == "bans":
            rows = self.db.bans()
            lines = [f"⛔ {r['user_id']} — {r['reason'] or ''}" for r in rows] or ["لا محظورين"]
            kb = types.InlineKeyboardMarkup()
            for r in rows[:5]:
                kb.row(_btn(f"✅ رفع الحظر {r['user_id']}", f"p:unban:{r['user_id']}", "success"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header("⛔ <b>حظر الاعضاء</b>\n" + "\n".join(lines)), kb)
        elif sec.startswith("unban:"):
            self.db.unban(int(sec.split(":", 1)[1]))
            self.handle(call, "p:bans", lang)
        elif sec == "stats":
            c = self.db.counts()
            errs = 0
            try:
                with open("data/error_log.txt", encoding="utf-8") as fh:
                    errs = sum(1 for line in fh if line.strip()) // 3
            except Exception:
                pass
            text = self.header("📊 <b>الاحصائيات</b>\n"
                               f"👥 المستخدمون: {c['users']} (محظور: {c['banned']})\n"
                               f"🎨 صور: {c['images']} · 🏷️ شعارات: {c['logos']}\n"
                               f"اليوم: {c['today']} · المجموع: {c['total']}\n"
                               f"أخطاء مسجلة: {errs}")
            self.app.panel(chat_id, text, self.back())
        elif sec == "settings":
            kb = types.InlineKeyboardMarkup()
            dm = self.db.get_setting("delete_user_messages", "1") == "1"
            sv = self.db.get_setting("service_on", "1") == "1"
            kb.row(_btn(f"حذف رسائل المستخدم: {'نعم' if dm else 'لا'}", "p:toggle_dm", "success" if dm else "danger"),
                   _btn(f"خدمة الصور: {'مفعلة' if sv else 'متوقفة'}", "p:toggle_svc", "success" if sv else "danger"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header("⚙️ <b>الاعدادات</b>"), kb)
        elif sec == "toggle_dm":
            cur = self.db.get_setting("delete_user_messages", "1") == "1"
            self.db.set_setting("delete_user_messages", "0" if cur else "1")
            self.handle(call, "p:settings", lang)
        elif sec == "toggle_svc":
            cur = self.db.get_setting("service_on", "1") == "1"
            self.db.set_setting("service_on", "0" if cur else "1")
            self.handle(call, "p:settings", lang)
        elif sec == "preview":
            kb = types.InlineKeyboardMarkup()
            kb.row(_btn("🎨 صنع صورة", "menu:image", "success"), _btn("🏷️ صنع شعار", "menu:logo", "primary"))
            kb.row(_btn("⭐ المحفوظة", "list:saved", "primary"), _btn("❤️ المفضلة", "list:favorite", "danger"))
            kb.row(_btn("🕘 الأخيرة", "list:recent", "primary"), _btn("😀 الإيموجيات", "emoji:home", "success"))
            kb.row(_btn("⚙️ الإعدادات", "menu:settings", "primary"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, "👁️ <b>معاينة</b> — هكذا يرى المستخدم القائمة:\n\nاختر ما تريد صنعه 👇", kb)
        elif sec == "status":
            up = int(time.time() - STARTED)
            c = self.db.counts()
            sv = self.db.get_setting("service_on", "1") == "1"
            text = self.header("📶 <b>الحالة</b>\n"
                               f"مدة التشغيل: {up // 3600}س {(up % 3600) // 60}د\n"
                               f"قائمة الانتظار: 0 · اليوم: {c['today']}\n"
                               f"خدمة الصور: {'تعمل' if sv else 'متوقفة'}\n"
                               f"الصيانة: {'مفعلة' if self.db.paused() else 'مطفأة'}")
            self.app.panel(chat_id, text, self.back())
        elif sec == "links":
            uname = self.bot_username()
            kb = types.InlineKeyboardMarkup()
            kb.row(_link("🔗 فتح البوت", f"https://t.me/{uname}", "success"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header(f"🔗 <b>ازرار الاونلاين</b>\nhttps://t.me/{uname}"), kb)
        elif sec == "lang":
            cur = self.db.get_setting("def_lang", "ar")
            self.db.set_setting("def_lang", "en" if cur == "ar" else "ar")
            self.handle(call, "p:home", lang)
        elif sec == "maint":
            self.db.set_setting("paused", "0" if self.db.paused() else "1")
            self.handle(call, "p:home", lang)
        elif sec == "tools":
            kb = types.InlineKeyboardMarkup()
            kb.row(_btn("♻️ تصفير حد مستخدم", "admin:reset", "primary"),
                   _btn("📢 رسالة جماعية", "admin:broadcast", "danger"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header("🧰 <b>أدوات الإدارة</b>"), kb)
        elif sec == "botfather":
            kb = types.InlineKeyboardMarkup()
            kb.row(_link("🤖 فتح BotFather", "https://t.me/BotFather", "primary"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            self.app.panel(chat_id, self.header("🤖 <b>اعدادات البوت</b>\n"
                                               "من BotFather تغيّر الاسم والوصف والصورة.\n"
                                               "لتغيير التوكن: /revoke ثم ضع التوكن الجديد في متغيرات الاستضافة وأعد التشغيل."), kb)
        elif sec == "replies":
            keys = {"welcome": "رسالة الترحيب", "main_menu": "نص القائمة", "ask_prompt": "طلب وصف الصورة",
                    "ask_logo_name": "طلب اسم الشعار", "daily_limit": "رسالة حد اليوم", "paused": "رسالة الصيانة",
                    "label:make_image": "زر صنع صورة", "label:make_logo": "زر صنع شعار",
                    "label:emojis": "زر الإيموجيات"}
            kb = types.InlineKeyboardMarkup()
            items = list(keys.items())
            for i in range(0, len(items), 2):
                kb.row(*[_btn(f"✏️ {label}", f"p:edit:{k}", "primary") for k, label in items[i:i + 2]])
            kb.row(_btn("🖼️ صورة الترحيب", "p:welcomephoto", "success"),
                   _btn("♻️ استعادة الافتراضي", "p:resettexts", "danger"))
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            photo = "مضبوطة ✅" if self.db.text("welcome_photo") else "لا"
            cur = "\n".join(f"• {label}: {(self.db.text(k) or 'الافتراضي')[:40]}" for k, label in items)
            self.app.panel(chat_id, self.header(f"💬 <b>الردود</b>\nصورة الترحيب: {photo}\n" + cur), kb)
        elif sec == "welcomephoto":
            self.app.STATE[user.id] = {"step": "set_welcome_photo"}
            kb = types.InlineKeyboardMarkup()
            kb.row(_btn("🔙 إلغاء", "p:replies", "primary"))
            self.app.panel(chat_id, self.header("🖼️ أرسل الصورة التي تريدها في /start"), kb)
        elif sec == "resettexts":
            with self.db.lock, self.db.conn:
                self.db.conn.execute("DELETE FROM texts")
            self.handle(call, "p:replies", lang)
        elif sec.startswith("edit:"):
            key = sec.split(":", 1)[1]
            self.app.STATE[user.id] = {"step": f"set_text:{key}"}
            kb = types.InlineKeyboardMarkup()
            kb.row(_btn("🔙 إلغاء", "p:replies", "primary"))
            self.app.panel(chat_id, self.header(f"✏️ أرسل النص الجديد لـ {key}"), kb)
        elif sec == "points":
            top = self.db.top_points(0, 10)
            lines = [f"{i + 1}. {r['username'] or r['user_id']} — {r['points']}" for i, r in enumerate(top)] or ["لا نقاط بعد"]
            self.app.panel(chat_id, self.header("💎 <b>النقاط</b>\nنقطة لكل صورة أو شعار.\n\n" + "\n".join(lines)), self.back())
        elif sec == "wheel":
            done = self.db.spin_today(user.id)
            kb = types.InlineKeyboardMarkup()
            kb.row(_btn("🔙 رجوع للوحة", "p:home", "primary"))
            if done:
                self.app.panel(chat_id, self.header(f"🎡 <b>عجلة الحظ</b>\nلعبت اليوم وربحت +{done['reward']} محاولة."), kb)
            else:
                reward = random.randint(1, 3)
                self.db.add_spin(user.id, reward)
                bonus = int(self.db.get_setting(f"bonus:{user.id}", "0")) + reward
                self.db.set_setting(f"bonus:{user.id}", str(bonus))
                self.app.panel(chat_id, self.header(f"🎡 <b>عجلة الحظ</b>\nربحت +{reward} محاولة اليوم! حدك الآن {self.cfg.daily_limit + bonus}."), kb)
        elif sec == "contest":
            top = self.db.top_points(7, 10)
            lines = [f"{i + 1}. {r['username'] or r['user_id']} — {r['points']}" for i, r in enumerate(top)] or ["لا مشاركات هذا الأسبوع"]
            self.app.panel(chat_id, self.header("🏆 <b>المسابقة الاسبوعية</b>\nآخر 7 أيام:\n" + "\n".join(lines)), self.back())
        else:
            self.show(chat_id, user)
