"""Tillar: fayldagi uch harfli belgidan qisqa kodga, koddan o'z nomiga."""

LANGS = {
    "uz": ("uzb",), "ru": ("rus",), "en": ("eng",), "tr": ("tur",), "kk": ("kaz",),
    "ky": ("kir",), "tg": ("tgk",), "tk": ("tuk",), "kaa": (), "az": ("aze",),
    "ko": ("kor",), "ja": ("jpn",), "zh": ("chi", "zho"), "hi": ("hin",),
    "ar": ("ara",), "fa": ("per", "fas"), "de": ("ger", "deu"), "fr": ("fre", "fra"),
    "es": ("spa",), "it": ("ita",), "pt": ("por",), "uk": ("ukr",), "pl": ("pol",),
    "be": ("bel",), "ka": ("geo", "kat"), "hy": ("arm", "hye"), "he": ("heb",),
    "ur": ("urd",), "ta": ("tam",), "te": ("tel",), "th": ("tha",), "vi": ("vie",),
    "id": ("ind",), "cs": ("cze", "ces"), "sv": ("swe",), "nl": ("dut", "nld"),
    "tt": ("tat",), "ps": ("pus",), "ba": ("bak",), "ro": ("rum", "ron"),
}
NAMES = {
    "uz": "O‘zbekcha", "ru": "Русский", "en": "English", "tr": "Türkçe", "kk": "Қазақша",
    "ky": "Кыргызча", "tg": "Тоҷикӣ", "tk": "Türkmençe", "kaa": "Qaraqalpaqsha",
    "az": "Azərbaycanca", "ko": "한국어", "ja": "日本語", "zh": "中文", "hi": "हिन्दी",
    "ar": "العربية", "fa": "فارسی", "de": "Deutsch", "fr": "Français", "es": "Español",
    "it": "Italiano", "pt": "Português", "uk": "Українська", "pl": "Polski",
    "be": "Беларуская", "ka": "ქართული", "hy": "Հայերեն", "he": "עברית", "ur": "اردو",
    "ta": "தமிழ்", "te": "తెలుగు", "th": "ไทย", "vi": "Tiếng Việt", "id": "Indonesia",
    "cs": "Čeština", "sv": "Svenska", "nl": "Nederlands", "tt": "Татарча", "ps": "پښتو",
    "ba": "Башҡортса", "ro": "Română",
}
CODE = {k: k for k in LANGS}
for _short, _longs in LANGS.items():
    for _l in _longs:
        CODE[_l] = _short
