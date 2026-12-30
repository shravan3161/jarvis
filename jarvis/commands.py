"""What a few plain words want: small commands that Jarvis carries out by itself, and whether something is to be done at
all or only answered.

A small command has to be understood to the last word. Whatever has more in it goes to Claude, which takes longer but
doesn't guess.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from typing import Any

from jarvis import status
from jarvis.language import words_of
from jarvis.lines import AT_ONCE, GLADLY, MONTHS, WEEKDAYS, Line, fixed_lines
from jarvis.matching import plain
from jarvis.voice.text import NOT_WORDS, usual_words

LONGEST_COMMAND = 80
# By how many percent the sound gets louder when nobody says how much
STEP = 10


@dataclass(frozen=True)
class Command:
    """What the owner wants done or wants to know.

    tool: the one that does it, or "" if the line is the whole answer. line: what Jarvis says when it is done.
    only_if: how the result has to begin for the line to be true, or several ways.
    """

    line: Line
    tool: str = ""
    given: dict[str, Any] = field(default_factory=dict)
    only_if: str | tuple[str, ...] = ""


@dataclass(frozen=True)
class Site:
    name: str
    address: str


SITES = {
    "youtube, you tube, यूट्यूब, यू ट्यूब, यूटयूब": Site("YouTube", "https://www.youtube.com/"),
    "google, गूगल": Site("Google", "https://www.google.com/"),
    "gmail, g mail, google mail, जीमेल, जी मेल": Site("Gmail", "https://mail.google.com/"),
    "whatsapp, whats app, whatsapp web, व्हाट्सएप, व्हाट्सऐप, वॉट्सऐप, वॉट्सएप, वाट्सएप": Site("WhatsApp", "https://web.whatsapp.com/"),
    "facebook, फेसबुक": Site("Facebook", "https://www.facebook.com/"),
    "instagram, insta, इंस्टाग्राम, इंस्टा": Site("Instagram", "https://www.instagram.com/"),
    "twitter, ट्विटर": Site("X", "https://x.com/"),
    "linkedin, linked in, लिंक्डइन": Site("LinkedIn", "https://www.linkedin.com/"),
    "telegram, telegram web, टेलीग्राम": Site("Telegram", "https://web.telegram.org/"),
    "zomato, ज़ोमैटो, ज़ोमेटो": Site("Zomato", "https://www.zomato.com/"),
    "swiggy, स्विगी": Site("Swiggy", "https://www.swiggy.com/"),
    "amazon, अमेज़न, अमेज़ॉन": Site("Amazon", "https://www.amazon.in/"),
    "flipkart, फ्लिपकार्ट": Site("Flipkart", "https://www.flipkart.com/"),
    "netflix, नेटफ्लिक्स": Site("Netflix", "https://www.netflix.com/"),
    "hotstar, jio hotstar, jiohotstar, हॉटस्टार": Site("Hotstar", "https://www.hotstar.com/"),
    "prime video, amazon prime, प्राइम वीडियो": Site("Prime Video", "https://www.primevideo.com/"),
    "spotify, स्पॉटिफाई, स्पॉटिफ़ाई": Site("Spotify", "https://open.spotify.com/"),
    "github, git hub": Site("GitHub", "https://github.com/"),
    "chatgpt, chat gpt, चैट जीपीटी": Site("ChatGPT", "https://chatgpt.com/"),
    "google maps, maps, गूगल मैप्स, गूगल मैप": Site("Google Maps", "https://www.google.com/maps"),
    "google drive, गूगल ड्राइव": Site("Google Drive", "https://drive.google.com/"),
    "google docs, गूगल डॉक्स": Site("Google Docs", "https://docs.google.com/document/"),
    "google sheets, गूगल शीट्स": Site("Google Sheets", "https://docs.google.com/spreadsheets/"),
    "google calendar, गूगल कैलेंडर": Site("Google Calendar", "https://calendar.google.com/"),
    "google photos, गूगल फोटोज़": Site("Google Photos", "https://photos.google.com/"),
    "google meet, गूगल मीट": Site("Google Meet", "https://meet.google.com/"),
    "wikipedia, विकिपीडिया": Site("Wikipedia", "https://www.wikipedia.org/"),
    "reddit, रेडिट": Site("Reddit", "https://www.reddit.com/"),
    "canva, कैनवा": Site("Canva", "https://www.canva.com/"),
    "stack overflow": Site("Stack Overflow", "https://stackoverflow.com/"),
}
# How the recogniser writes the names of apps in Hindi
APPS_IN_HINDI = {
    "कैलकुलेटर": "calculator", "नोटपैड": "notepad", "क्रोम": "chrome", "गूगल क्रोम": "google chrome", "सेटिंग्स": "settings",
    "सेटिंग": "settings", "कैमरा": "camera", "वर्ड": "word", "एक्सेल": "excel", "पावरपॉइंट": "powerpoint", "पेंट": "paint",
    "फाइल एक्सप्लोरर": "file explorer", "स्पॉटिफाई": "spotify", "कैलेंडर": "calendar", "घड़ी": "clock", "एज": "microsoft edge",
}  # fmt: skip
NUMBERS = {
    "ten": 10, "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40, "fifty": 50, "half": 50, "sixty": 60, "seventy": 70,
    "seventy five": 75, "eighty": 80, "ninety": 90, "hundred": 100, "one hundred": 100, "a hundred": 100, "full": 100, "max": 100,
    "maximum": 100, "zero": 0, "das": 10, "bees": 20, "tees": 30, "chalis": 40, "pachas": 50, "aadha": 50, "saath": 60, "sattar": 70,
    "assi": 80, "nabbe": 90, "sau": 100, "दस": 10, "बीस": 20, "तीस": 30, "चालीस": 40, "पचास": 50, "आधा": 50, "आधी": 50, "साठ": 60,
    "सत्तर": 70, "अस्सी": 80, "नब्बे": 90, "सौ": 100, "फुल": 100, "पूरा": 100, "पूरी": 100,
}  # fmt: skip

# [..] may be left out, and one of (..|..) is said. {thing} is the sound or the light, and the others are what is said
# about it.
GAPS = {"{name}": r"(?P<name>(?: \S+){1,4}?)", "{n}": f"(?P<n> \\d{{1,3}}|{'|'.join(f' {number}' for number in NUMBERS)})"}
FOR_ME = "[(for me|now|again|once more)]"
OPEN = (
    f"(open|launch|open up|start|start up|run) [(the|my)] {{name}} [(app|application|website|site|page)] {FOR_ME}",
    f"go to {{name}} {FOR_ME}",
    "{name} [(ko|app|website)] (kholo|khol do|khol|kholna|kholiye|open karo|open kar do|open|chalu karo|chalu kar do|start karo|launch karo)",
    "{name} [(को|ऐप|एप)] (खोलो|खोल दो|खोल|खोलना|खोलिए|खोलिये|ओपन करो|ओपन कर दो|चालू करो|चालू कर दो|स्टार्ट करो)",
)
CLOSE = (
    "(close|quit|exit) [(the|my)] {name} [(app|application|window)] [now]",
    "{name} [(ko|app)] (band karo|band kar do|close karo|close kar do)",
    "{name} [(को|ऐप|एप)] (बंद करो|बंद कर दो|क्लोज़ करो|क्लोज़ कर दो)",
)
SOUND = "(volume|sound|awaaz|awaz|aawaz|aawaaz|वॉल्यूम|वाल्यूम|आवाज़|आवाज|साउंड)"
LIGHT = "(brightness|screen brightness|roshni|ब्राइटनेस|ब्राइटनैस|स्क्रीन ब्राइटनेस|रोशनी)"
UP = (
    "[turn] [(the|my)] {thing} up",
    "turn up [(the|my)] {thing}",
    "(increase|raise|boost) [(the|my)] {thing}",
    "{thing} [(ko|thoda|thodi|aur|को|थोड़ा|थोड़ी|और)] (badhao|badha do|badhana|tez karo|tez kar do|zyada karo|up karo|bada do)",
    "{thing} [(को|थोड़ा|थोड़ी|और)] (बढ़ाओ|बढ़ा दो|बढ़ाना|तेज़ करो|तेज़ कर दो|ज़्यादा करो|ज़्यादा कर दो)",
)
DOWN = (
    "[turn] [(the|my)] {thing} down",
    "turn down [(the|my)] {thing}",
    "(decrease|reduce|lower) [(the|my)] {thing}",
    "{thing} [(ko|thoda|thodi|aur)] (kam karo|kam kar do|ghatao|ghata do|dheere karo|dheemi karo|dheema karo|down karo)",
    "{thing} [(को|थोड़ा|थोड़ी|और)] (कम करो|कम कर दो|घटाओ|घटा दो|धीरे करो|धीमी करो|धीमा करो)",
)
SET = (
    "[(set|put|turn|change|make|bring)] [(the|my)] {thing} [level] [(up|down)] [(to|at)] {n} [(percent|per cent)]",
    "(increase|raise|decrease|reduce|lower) [(the|my)] {thing} to {n} [(percent|per cent)]",
    "turn (up|down) [(the|my)] {thing} to {n} [(percent|per cent)]",
    "{n} {thing}",
    "{thing} [ko] {n} [(percent|per cent|pratishat)] [(par|pe)] (karo|kar do|set karo|set kar do|rakho)",
    "{thing} [को] {n} [(प्रतिशत|परसेंट|फीसदी)] [पर] (करो|कर दो|सेट करो|सेट कर दो|रखो)",
)
BY_UP = ("(increase|raise|turn up) [(the|my)] {thing} by {n} [(percent|per cent)]", "[turn] [the] {thing} up by {n} [(percent|per cent)]")
BY_DOWN = (
    "(decrease|reduce|lower|turn down) [(the|my)] {thing} by {n} [(percent|per cent)]",
    "[turn] [the] {thing} down by {n} [(percent|per cent)]",
)
LOUDER = ("[make it] [(a bit|a little)] louder", "turn it up [(a bit|a little)]")
QUIETER = ("[make it] [(a bit|a little)] (quieter|softer)", "turn it down [(a bit|a little)]")
MUTE = (
    "mute [(the|my)] [(sound|volume|pc|computer|laptop|speakers|speaker|audio)]",
    f"{SOUND} (mute karo|mute kar do|band karo|band kar do|म्यूट करो|म्यूट कर दो|बंद करो|बंद कर दो)",
    "(mute karo|mute kar do|म्यूट करो|म्यूट कर दो)",
)
UNMUTE = (
    "unmute [(the|my)] [(sound|volume|pc|computer|laptop|speakers|speaker|audio)]",
    "(unmute karo|unmute kar do|अनम्यूट करो|अनम्यूट कर दो)",
)
MUSIC = "(music|song|video|gaana|gana|gaane|म्यूज़िक|म्यूजिक|गाना|गाने|वीडियो)"
PAUSE = (
    f"(pause|resume|unpause) [(the|this|my|it)] [{MUSIC}]",
    f"{MUSIC} [(ko|को)] (roko|rok do|pause karo|pause kar do|band karo|band kar do|रोको|रोक दो|पॉज़ करो|पॉज़ कर दो|बंद करो|बंद कर दो)",
)
NEXT = (
    "[(play|go to)] [the] next [(song|track|video|music|one)]",
    "skip [(this|the)] [(song|track|video|one)]",
    "(agla|agle|next) (gaana|gana|song|track|video) [(chalao|chala do|bajao|baja do|lagao|laga do|play karo)]",
    "(अगला|नेक्स्ट) (गाना|सॉन्ग|वीडियो) [(चलाओ|चला दो|बजाओ|बजा दो|लगाओ|लगा दो|प्ले करो)]",
)
PREVIOUS = (
    "[(play|go to|go back to)] [the] previous [(song|track|video|one)]",
    "(pichla|pichhla|previous) (gaana|gana|song|track|video) [(chalao|chala do|bajao|baja do|lagao|laga do|play karo)]",
    "(पिछला|प्रीवियस) (गाना|सॉन्ग|वीडियो) [(चलाओ|चला दो|बजाओ|बजा दो|लगाओ|लगा दो|प्ले करो)]",
)
LOCK = (
    "lock [(the|my|this)] (screen|pc|computer|laptop)",
    "(screen|pc|computer|laptop) [ko] lock (karo|kar do)",
    "(स्क्रीन|पीसी|कंप्यूटर|कम्प्यूटर|लैपटॉप) [को] लॉक (करो|कर दो)",
)
TIME = (
    "what time is it [(now|right now)]", "(what's|what is|tell me) the [current] time [(now|right now)]", "[the] time",
    "[abhi] (time|samay) kya (hua|ho raha|hua hai|ho raha hai|hai|chal raha hai)", "[abhi] kitne baje [(hai|hain|rahe hain|hue hain)]",
    "[abhi] kitna (time|baja) [(hua|hua hai|hai)]",
    "[अभी] (समय|टाइम|वक़्त|वक्त) क्या (हुआ|हुआ है|है|हो रहा है|हो गया है)", "[अभी] कितने बजे [(है|हैं|हुए हैं|रहे हैं)]", "[अभी] कितना (समय|टाइम) [(हुआ|हुआ है|है)]",
)  # fmt: skip
DATE = (
    "(what's|what is) [today's] [the] date [today]", "what date is [it] today", "what day is (it|today|it today)", "(what's|what is) today",
    "aaj [ki] (kya|kaun si|konsi|kaunsi) (date|tareekh|tarikh) hai", "aaj [ki] (date|tareekh|tarikh) kya hai",
    "aaj (kya|kaun sa|konsa|kaunsa) din hai", "आज [की] (तारीख|डेट) क्या है", "आज (क्या|कौन सी) (तारीख|डेट) है", "आज (क्या|कौन सा) दिन है",
)  # fmt: skip
BATTERY = (
    "how much battery [(is left|do i have|do i have left|is there|have i got)]", "(what's|what is|check) [(the|my)] battery [(level|percentage|status)]",
    "[(the|my)] battery (level|percentage|status)", "[(laptop|pc)] [(ki|ka)] battery (kitni|kitna) [(hai|bachi hai|bacha hai|percent hai|charge hai)]",
    "[(लैपटॉप|पीसी)] [(की|का)] (बैटरी|बैट्री) (कितनी|कितना) [(है|बची है|परसेंट है|चार्ज है)]",
)  # fmt: skip

OPENED = Line("{name} is open.", "{name} खुल गया है।")
CLOSED = Line("{name} is closed.", "{name} बंद हो गया है।")
DONE_THAT = Line("Done.", "हो गया।")
BATTERY_IS = Line("The battery is at {n} percent.", "बैटरी {n} प्रतिशत है।")
CHARGING = Line("The battery is at {n} percent, and it's charging.", "बैटरी {n} प्रतिशत है और चार्ज हो रही है।")
IT_IS = Line("It's {time}.", "{time} हैं।")
TODAY_IS = Line("It's {weekday}, {day} {month}.", "आज {weekday}, {day} {month} है।")
O_CLOCK = Line("{hour} {half}", "ठीक {hour} बजे")
PAST = Line("{hour}:{minute:02} {half}", "{hour} बजकर {minute} मिनट हुए")

# What somebody says who wants something done, as the first word in English and at the end in Hindi. Asking for words, as
# with "tell me", isn't among them, because the answer itself comes just as soon.
QUICK_FIRST = set(
    "open launch start run play turn switch set put increase decrease raise lower reduce close quit lock mute unmute pause resume "
    "skip restart scroll click press type enable disable minimize maximize show".split()
)
WORK_FIRST = set(
    "make create build write draft send message text email mail call download upload edit cut trim crop convert design draw copy move "
    "delete remove rename find search look check add remind remember save install update clean organise organize sort book order join "
    "schedule change fix clone redesign merge record take get generate develop code prepare publish post reply forward share "
    "print scan translate compress resize rotate extract unzip zip research compare".split()
)
HINDI_END = {
    "karo", "karna", "kariye", "kholo", "bhejo", "banao", "chalao", "lagao", "bajao", "likho", "dhundho", "dhundo", "dhoondo", "hatao", "badhao",
    "ghatao", "jodo", "kaato", "kato", "roko", "badlo", "rakho", "dalo", "daalo", "करो", "करना", "करिए", "खोलो", "भेजो", "बनाओ", "चलाओ", "लगाओ", "बजाओ",
    "लिखो", "ढूंढो", "हटाओ", "बढाओ", "घटाओ", "जोडो", "काटो", "रोको", "बदलो", "रखो", "डालो",
}  # fmt: skip
# In front of "do", which is also an English word
HINDI_BEFORE_DO = {
    "kar", "khol", "bhej", "bana", "chala", "laga", "baja", "likh", "dhund", "dhundh", "dhoond", "hata", "badha", "ghata", "jod", "kaat", "kat",
    "rok", "badal", "rakh", "dal", "daal", "कर", "खोल", "भेज", "बना", "चला", "लगा", "बजा", "लिख", "ढूंढ", "हटा", "बढा", "घटा", "जोड", "काट", "रोक",
    "बदल", "रख", "डाल",
}  # fmt: skip
QUICK_IN_HINDI = {"kholo", "khol", "chalao", "chala", "bajao", "baja", "band", "badhao", "badha", "ghatao", "ghata", "roko", "rok"}
QUICK_IN_HINDI |= {"खोलो", "खोल", "चलाओ", "चला", "बजाओ", "बजा", "बंद", "बढाओ", "बढा", "घटाओ", "घटा", "रोको", "रोक"}
POLITE_BEGINNINGS = (
    "can you please", "could you please", "would you please", "will you please", "can you", "could you", "would you", "will you",
    "i want you to", "i need you to", "i would like you to", "i'd like you to", "please", "kindly", "just", "now", "okay", "ok", "so", "and", "then",
    "also", "zara", "jara", "jaldi se", "ज़रा", "जल्दी से", "प्लीज़",
)  # fmt: skip


def lines_to_keep() -> list[str]:
    """All that Jarvis says word for word again and again, in both languages."""
    lines = [*fixed_lines(), *map(without_sir, (*AT_ONCE, *GLADLY))]
    return [said for line in lines for said in (line.en, line.hi)]


def first_words(text: str, turn: int, says_sir: bool = True) -> Line | None:
    """What Jarvis can say at once, long before the work is done. None: the owner wants an answer, and that comes first.

    turn: a number that goes up, so that it isn't the same line every time.
    """
    words = _without_politeness(usual_words(text))
    if len(words) < 2 or not NOT_WORDS.isdisjoint([*words[:2], *words[-3:-1]]):
        return None
    ending = words[-2] if words[-1] in ("do", "दो") else words[-1]
    if ending in (HINDI_BEFORE_DO if words[-1] in ("do", "दो") else HINDI_END):
        lines = AT_ONCE if not QUICK_IN_HINDI.isdisjoint(words[-3:]) else GLADLY
    elif words[0] in QUICK_FIRST:
        lines = AT_ONCE
    elif words[0] in WORK_FIRST:
        lines = GLADLY
    else:
        return None
    return one_of(lines, turn, says_sir)


def one_of(lines: tuple[Line, ...], turn: int, says_sir: bool = True) -> Line:
    line = lines[turn % len(lines)]
    return line if says_sir else without_sir(line)


def without_sir(line: Line) -> Line:
    return Line(line.en.replace(", sir", ""), re.sub(r",?\s*सर(?=[,।])", "", line.hi))


class AtOnce:
    """What Jarvis says and does by itself, before Claude has even begun."""

    def __init__(
        self,
        find_app: Callable[[str], str | None],
        now: Callable[[], datetime] = datetime.now,
        says_sir: Callable[[], bool] = lambda: True,
    ) -> None:
        self._find_app = find_app
        self._now = now
        self._says_sir = says_sir
        self._turn = 0

    def command(self, text: str) -> Command | None:
        return command_in(text, self._find_app, self._now())

    def words(self, text: str, command: Command | None) -> Line | None:
        """For a spoken request. None: what is asked for is an answer."""
        if command:
            line = one_of(AT_ONCE, self._turn, self._says_sir()) if command.tool else None
        else:
            line = first_words(text, self._turn, self._says_sir())
        self._turn += line is not None
        return line


def prepare() -> None:
    """Makes the table of the commands, so that the first one doesn't have to wait for it."""
    _table()


def command_in(text: str, find_app: Callable[[str], str | None], now: datetime) -> Command | None:
    """The small command that these words are, if they are nothing else.

    find_app: the full name of the installed app that is meant by a name, if it can be only that one.
    """
    if len(text) > LONGEST_COMMAND:
        return None
    said = "".join(f" {word}" for word in _without_politeness(usual_words(text)))
    for pattern, make in _table():
        if (found := pattern.fullmatch(said)) and (command := make(_Said(found.groupdict(), find_app, now))):
            return command
    return None


def _without_politeness(words: list[str]) -> list[str]:
    while beginning := next((each for each in _beginnings() if words[: len(each)] == each and len(words) > len(each)), None):
        words = words[len(beginning) :]
    return words


@cache
def _beginnings() -> list[list[str]]:
    return sorted((_words(each) for each in POLITE_BEGINNINGS), key=len, reverse=True)


# The table of the commands


@dataclass(frozen=True)
class _Said:
    gaps: dict[str, str]
    find_app: Callable[[str], str | None]
    now: datetime


Make = Callable[[_Said], "Command | None"]


@cache
def _table() -> list[tuple[re.Pattern[str], Make]]:
    rows: list[tuple[tuple[str, ...], str, Make]] = []
    for thing, tool in ((SOUND, "volume"), (LIGHT, "brightness")):
        rows += [
            (UP, thing, _calls(tool, action="up", percent=STEP)),
            (DOWN, thing, _calls(tool, action="down", percent=STEP)),
            (BY_UP, thing, _changes(tool, "up")),
            (BY_DOWN, thing, _changes(tool, "down")),
            (SET, thing, _changes(tool, "set")),
        ]
    rows += [
        (LOUDER, "", _calls("volume", action="up", percent=STEP)),
        (QUIETER, "", _calls("volume", action="down", percent=STEP)),
        (MUTE, "", _calls("volume", action="mute")),
        (UNMUTE, "", _calls("volume", action="unmute")),
        (PAUSE, "", _calls("media_key", action="play_pause")),
        (NEXT, "", _calls("media_key", action="next")),
        (PREVIOUS, "", _calls("media_key", action="previous")),
        (LOCK, "", _calls("lock_screen")),
        (TIME, "", lambda said: Command(_time_line(said.now))),
        (DATE, "", lambda said: Command(_date_line(said.now))),
        (BATTERY, "", _tells_battery),
        (OPEN, "", _opens),
        (CLOSE, "", _closes),
    ]
    return [(_pattern(template.replace("{thing}", thing)), make) for templates, thing, make in rows for template in templates]


def _pattern(template: str) -> re.Pattern[str]:
    """Matches words that have a space in front of each."""
    parts = []
    for part in re.findall(r"[\[\]()|]|\{\w+\}|[^\s\[\]()|{}]+", template):
        if part in "[(":
            parts.append("(?:")
        elif part == "]":
            parts.append(")?")
        elif part in ")|":
            parts.append(part)
        elif part in GAPS:
            parts.append(GAPS[part])
        else:
            parts += [f" {re.escape(word)}" for word in _words(part)]
    return re.compile("".join(parts))


def _words(text: str) -> list[str]:
    """As the recogniser's words are compared: Hindi letters can be written in more than one way."""
    return words_of(re.sub("[\u093c\u200c\u200d]", "", unicodedata.normalize("NFC", text)).replace("ँ", "ं"))


def _calls(tool: str, **given: Any) -> Make:
    return lambda said: Command(DONE_THAT, tool, given)


def _changes(tool: str, action: str) -> Make:
    def make(said: _Said) -> Command | None:
        number = said.gaps["n"].strip()
        percent = int(number) if number.isdecimal() else _numbers()[number]
        return Command(DONE_THAT, tool, {"action": action, "percent": percent}) if percent <= 100 else None

    return make


def _opens(said: _Said) -> Command | None:
    name = said.gaps["name"].strip()
    app, site = said.find_app(_apps_in_hindi().get(name, name)), _sites().get(name)
    if app and (not site or plain(app) == name):
        # Its window may not have appeared yet.
        is_open = ("Opened", f"{app} was already open")
        return Command(OPENED.filled(name=app), "open_app", {"name": app}, only_if=is_open)
    return Command(OPENED.filled(name=site.name), "open_website", {"url": site.address}) if site else None


def _closes(said: _Said) -> Command | None:
    name = said.gaps["name"].strip()
    app = said.find_app(_apps_in_hindi().get(name, name))
    # An app that asks the owner to save something first stays open.
    return Command(CLOSED.filled(name=app), "close_app", {"name": app}, only_if="Closed") if app else None


def _tells_battery(said: _Said) -> Command | None:
    level = status.battery()
    if level is None:
        return None
    percent, is_charging = level
    return Command((CHARGING if is_charging else BATTERY_IS).filled(n=percent))


@cache
def _numbers() -> dict[str, int]:
    return {" ".join(_words(said)): number for said, number in NUMBERS.items()}


@cache
def _apps_in_hindi() -> dict[str, str]:
    return {" ".join(_words(said)): name for said, name in APPS_IN_HINDI.items()}


@cache
def _sites() -> dict[str, Site]:
    return {" ".join(_words(name)): site for names, site in SITES.items() for name in names.split(",")}


def _time_line(now: datetime) -> Line:
    hour, half = now.hour % 12 or 12, "AM" if now.hour < 12 else "PM"
    line = PAST if now.minute else O_CLOCK
    return IT_IS.filled(time=line.filled(hour=hour, minute=now.minute, half=half))


def _date_line(now: datetime) -> Line:
    weekday, month = Line(f"{now:%A}", WEEKDAYS[now.weekday()]), Line(f"{now:%B}", MONTHS[now.month - 1])
    return TODAY_IS.filled(weekday=weekday, day=now.day, month=month)


def the_only_one(said: str, names: list[str]) -> str | None:
    """The app that is meant, if it can be no other: "chrome" is Google Chrome, but "note" isn't Notepad."""
    known = {plain(name): name for name in names}
    if len(known) != 1 or not set(plain(said).split()) <= set(next(iter(known)).split()):
        return None
    return next(iter(known.values()))
