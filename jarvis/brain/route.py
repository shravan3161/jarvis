"""Which requests a small and cheap model can answer as well, for an owner who has chosen "Auto".

It works on the words alone, costs nothing and takes no time. When in doubt it says no: a small thing that the strong
model does costs a few cents, but a big thing that the small one does costs the owner a good answer.
"""

from __future__ import annotations

import re

MOST_WORDS = 12
LONGEST_TEXT = 90
# Above so many tokens the small model would have to read so much anew that nothing is saved.
LARGEST_TALK = 40_000

_GREETING = re.compile(
    r"(?:(?:hey|hi|hello|hiya|yo|good (?:morning|afternoon|evening|night)|thanks|thank you|thank you so much|thanks a lot"
    r"|how are you|how are you doing|how's it going|what's up|bye|goodbye|see you|namaste|namaskar|shukriya|dhanyavaad"
    r"|kaise ho|kaise hain|kaise hain aap|aap kaise hain|नमस्ते|नमस्कार|शुक्रिया|धन्यवाद|कैसे हो|आप कैसे हैं)"
    r"(?:[ ,]+(?:jarvis|sir|today|there|again))*[ ,.!?।]*)+",
    re.IGNORECASE,
)
_LOOKUP = re.compile(
    r"(?:(?:hey|hi|ok|okay|please|so|and|jarvis)[ ,]+)*"
    r"(?:(?:what|who|when|where)(?:'s| is| are| was| were)\b|what (?:time|day|date|year)\b|which (?:day|year|country|city)\b"
    r"|how (?:much|many|old|far|tall|long|big|high|deep|heavy) (?:is|are|was|were|do i|does|did)\b"
    r"|how (?:do you|to) (?:say|spell|pronounce)\b|(?:will|is) it (?:rain|snow|be |going to |raining|hot|cold|sunny|cloudy|windy)"
    r"|(?:define|spell|convert)\b|(?:do i need|should i take) an umbrella\b)"
    r"|.+ (?:kya|kaun|kab|kahan|kitna|kitni|kitne) (?:hai|hain|baja hai|baje hain)[ .!?]*$"
    r"|.+ (?:क्या|कौन|कब|कहाँ|कहां|कितना|कितनी|कितने) (?:है|हैं|बजे हैं|बजा है)[ .!?।]*$",
    re.IGNORECASE,
)
# What asks for work, for care, or for something that has to be looked at first
_WORK = re.compile(
    r"\b(?:make|build|create|write|draft|design|draw|edit|change|fix|debug|solve|prove|calculate|plan|book|send|text|message"
    r"|email|e-mail|mail|whatsapp|delete|move|rename|install|download|remind|remember|schedule|open|close|run|search my"
    r"|code|script|program|function|bug|error|python|javascript|sql|website|web site|site|page|app|skill|document|report"
    r"|essay|article|letter|invoice|presentation|powerpoint|slides?|excel|spreadsheet|word file|pdf|files?|folders?|photos?"
    r"|pictures?|videos?|screen|camera|clipboard|research|compare|comparison|difference|versus|vs|best|better|analy[sz]e"
    r"|review|summari[sz]e|summary|explain|detail|details|detailed|thorough|thoroughly|deep|step by step|strategy|why"
    r"|this|these|those|above|earlier|dose|dosage|medicine|tablets?|symptoms?|pregnant|legal|law|contract|tax|taxes|invest"
    r"|investment|loan|wrong|then|also|banao|bana|likho|bhejo|bhej)\b",
    re.IGNORECASE,
)


def is_small(text: str) -> bool:
    """Whether these words are only a greeting, or one short question with a short answer."""
    words = " ".join(text.replace("’", "'").split())
    if not words or "\n" in text.strip() or len(words) > LONGEST_TEXT or len(words.split()) > MOST_WORDS:
        return False
    if _GREETING.fullmatch(words):
        return True
    # Two questions in one are more than a short one.
    if len(re.findall(r"[?？.!।](?=\s|$)", words)) > 1 or re.search(r"https?:|[\\/{}<>=`]|\bwww\.", words):
        return False
    return bool(_LOOKUP.match(words)) and not _WORK.search(words)
