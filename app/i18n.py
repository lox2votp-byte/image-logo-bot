"""Arabic/English strings. Language auto-detected from language_code, toggle in settings."""
from __future__ import annotations

STRINGS = {
    "welcome": {
        "ar": "🎨 <b>أهلاً بك في بوت صنع الصور والشعارات بالذكاء الاصطناعي</b>\n\n"
              "انضم إلى قناتنا لمتابعة الجديد، ثم اضغط متابعة لفتح القائمة الرئيسية.",
        "en": "🎨 <b>Welcome to the AI Image &amp; Logo Maker bot</b>\n\n"
              "Join our channel for updates, then press Continue to open the main menu.",
    },
    "join_channel": {"ar": "📢 الانضمام للقناة", "en": "📢 Join channel"},
    "continue": {"ar": "✅ متابعة", "en": "✅ Continue"},
    "main_menu": {"ar": "اختر ما تريد صنعه 👇", "en": "Choose what to create 👇"},
    "make_image": {"ar": "🎨 صنع صورة", "en": "🎨 Make image"},
    "make_logo": {"ar": "🏷️ صنع شعار", "en": "🏷️ Make logo"},
    "saved": {"ar": "⭐ المحفوظة", "en": "⭐ Saved"},
    "favorites": {"ar": "❤️ المفضلة", "en": "❤️ Favorites"},
    "recent": {"ar": "🕘 الأخيرة", "en": "🕘 Recent"},
    "emojis": {"ar": "😀 الإيموجيات", "en": "😀 Emojis"},
    "settings": {"ar": "⚙️ الإعدادات", "en": "⚙️ Settings"},
    "owner_panel": {"ar": "🛠️ لوحة المالك", "en": "🛠️ Owner panel"},
    "ask_prompt": {"ar": "✍️ اكتب وصف الصورة بالعربية أو الإنجليزية:",
                   "en": "✍️ Write the image prompt in Arabic or English:"},
    "ask_style": {"ar": "اختر الأسلوب:", "en": "Choose a style:"},
    "ask_size": {"ar": "اختر المقاس:", "en": "Choose a size:"},
    "generating": {"ar": "⏳ جارٍ إنشاء صورتك…", "en": "⏳ Generating your image…"},
    "gen_failed": {"ar": "⚠️ تعذّر إنشاء الصورة الآن، خدمة الصور المجانية غير متاحة مؤقتاً. حاول بعد قليل.",
                   "en": "⚠️ Image generation failed; the free image service is temporarily unavailable. Try again soon."},
    "daily_limit": {"ar": "⛔ وصلت إلى حد اليوم. حاول غداً.", "en": "⛔ Daily limit reached. Try tomorrow."},
    "paused": {"ar": "⏸️ الإنشاء متوقف مؤقتاً من الإدارة.", "en": "⏸️ Generation is temporarily paused by admin."},
    "ask_logo_name": {"ar": "🏷️ اكتب اسم الشعار:", "en": "🏷️ Write the logo name:"},
    "ask_logo_slogan": {"ar": "اكتب الشعار الفرعي (أو أرسل - لتخطيه):",
                        "en": "Write a slogan (or send - to skip):"},
    "ask_logo_color": {"ar": "اختر لون الشعار:", "en": "Choose a logo color:"},
    "empty_list": {"ar": "لا يوجد شيء هنا بعد.", "en": "Nothing here yet."},
    "home": {"ar": "🏠 القائمة", "en": "🏠 Menu"},
    "again": {"ar": "🔄 إعادة", "en": "🔄 Again"},
    "prev": {"ar": "⬅️ السابق", "en": "⬅️ Prev"},
    "next": {"ar": "التالي ➡️", "en": "Next ➡️"},
    "emoji_title": {"ar": "😀 اختر إيموجي مميزاً، سيُضاف كوده إلى نص تصميمك:",
                    "en": "😀 Pick a premium emoji; its code is added to your design text:"},
    "owner_only": {"ar": "⛔ للمالك فقط.", "en": "⛔ Owner only."},
    "lang_toggle": {"ar": "🌐 English", "en": "🌐 العربية"},
}


def detect_lang(language_code: str | None) -> str:
    return "ar" if (language_code or "").lower().startswith("ar") else "en"


def t(key: str, lang: str) -> str:
    entry = STRINGS.get(key, {})
    return entry.get(lang) or entry.get("ar") or key
