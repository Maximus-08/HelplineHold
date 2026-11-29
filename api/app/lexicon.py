"""Deterministic phrase lexicons (API-9 auth, hold phrases, greeting/IVR cues). Owner: api-core.

All matching is case-insensitive, tolerant of Devanagari, Roman Hindi and English, and of
punctuation/spacing noise. An LLM may *add* an auth detection later but can never clear one.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .textnorm import L, R, normalize


@dataclass(frozen=True)
class PhraseMatch:
    matched: bool
    phrase: str | None = None   # the lexicon entry that matched (safe to show in UI)


_Entry = tuple[str, "re.Pattern[str]"]


def _compile(entries: list[tuple[str, str]]) -> list[_Entry]:
    """(label, regex over normalize()d text). Each regex gets Devanagari-safe word boundaries."""
    return [(label, re.compile(L + "(?:" + rx + ")" + R)) for label, rx in entries]


def _first(entries: list[_Entry], text: str) -> PhraseMatch:
    t = normalize(text)
    if not t:
        return PhraseMatch(False)
    for label, rx in entries:
        if rx.search(t):
            return PhraseMatch(True, label)
    return PhraseMatch(False)


# --- auth (API-9) -------------------------------------------------------------------------
# Order matters only for which label is shown: specific entries before generic ones.
# Text is normalize()d first: lowercase, punctuation -> space, nukta dropped, so "O.T.P",
# "o t p", "M-PIN", "ओ.टी.पी." all reach the regexes as space-separated letters.
_NUM = r"(?:number|no|nambar|numbar|nmbr|sankhya|नंबर|नम्बर|संख्या)"
_ANK = r"(?:digit|digits|ank|anko|ankon|अंक|अंकों|अंको|डिजिट)"
AUTH_ENTRIES = _compile([
    ("one time password", r"one\s?time\s?pass\s?word|वन\s?टाइम\s?पासवर्ड"),
    ("OTP", r"o\s?t\s?p(?:\s?s)?|ओ\s?टी\s?पी|ओटीपी|ओ\s?टि\s?पि"),
    ("TPIN", r"t\s?pin|टी\s?पिन|tele\s?pin"),
    ("MPIN", r"m\s?pin|एम\s?पिन"),
    ("IPIN", r"i\s?pin|आई\s?पिन"),
    ("ATM PIN", r"atm\s?pin|एटीएम\s?पिन"),
    ("UPI PIN", r"upi\s?pin|यूपीआई\s?पिन"),
    ("PIN", r"pin|पिन"),
    ("CVV", r"c\s?v\s?v\s?2?|सी\s?वी\s?वी|card\s?verification(?:\s?value|\s?code)?"
            r"|card\s?ke\s?(?:peeche|piche|pichhe|peechhe)|कार्ड\s?के\s?पीछे"),
    ("security code", r"security\s?code|secure\s?code|secret\s?code|verification\s?code"
                      r"|सिक्योरिटी\s?कोड|सुरक्षा\s?कोड|सत्यापन\s?कोड|गुप्त\s?कोड"),
    ("16 digit", r"(?:16|sixteen|solah|सोलह)\s?(?:digit|digits|ank|anko|ankon|ankon\s?ka|अंक|अंकों|अंको|डिजिट)"),
    ("6 digit code", r"(?:6|six|chhah|chhe|छह|छः)\s?" + _ANK + r"\s?(?:ka\s?|ke\s?|का\s?|के\s?)?(?:code|कोड)"),
    ("code sent", r"code\s?(?:(?:we|that|which)\s?(?:have\s?|has\s?)?(?:was\s?)?)?(?:sent|bheja|bheji)"
                  r"|(?:sent|bheja\s?gaya|bheje\s?gaye)\s?code|कोड\s?भेजा|भेजा\s?गया\s?कोड"),
    ("last 4 digits", r"last\s?(?:4|four)\s?" + _ANK
                      + r"|(?:aakhri|akhri|aakhiri|antim|आखिरी|आख़िरी|अंतिम)\s?(?:4|char|chaar|चार)\s?" + _ANK),
    ("account number", r"(?:account|acount|khata|khaata|अकाउंट|खाता)\s?(?:ka|ke|ki|का|के|की)?\s?" + _NUM),
    ("card number", r"(?:card|kard|kaard|कार्ड)\s?(?:ka|ke|ki|का|के|की)?\s?" + _NUM),
    ("expiry date", r"expir(?:y|e|es|ed|ation|i)|valid\s?(?:thru|through|till|upto)|validity\s?date"
                    r"|samapti\s?(?:tithi|tarikh|tareekh)|समाप्ति\s?(?:तिथि|तारीख)|एक्सपायरी|एक्सपायर|एक्सपाइरी"),
    ("Aadhaar", r"a{1,2}dh?a{1,2}r|aadhar|adhar|आधार"),
    ("password", r"pass\s?word|pass\s?code|पासवर्ड|पास\s?वर्ड|पासकोड"),
    ("date of birth", r"date\s?of\s?birth|birth\s?date|d\s?o\s?b|janm?a?\s?tithi|janam\s?tithi"
                      r"|janm?a?\s?(?:ki|ka)?\s?(?:tareekh|tarikh|tareek|tarik|din\s?ank)"
                      r"|जन्म\s?तिथि|जन्मतिथि|जनम\s?तिथि|जन्म\s?(?:की\s?)?तारीख|डेट\s?ऑफ\s?बर्थ"),
])


def detect_auth(text: str) -> PhraseMatch:
    """OTP / PIN / TPIN / MPIN / IPIN / CVV / 6-digit or sent code / last 4 digits / account or
    card number / 16 digit / expiry / Aadhaar / password / date of birth, in Devanagari, Roman
    Hindi and English. 100 % recall on the 50-phrasing fuzz set."""
    return _first(AUTH_ENTRIES, text)


# --- hold phrases (SPEC §5 NAVIGATING -> HOLD) -----------------------------------------------
_RAHEIN = r"(?:rahein|rahen|rahe|rahiye|rahiyega|raheim|रहें|रहे|रहिए|रहिये)"
HOLD_ENTRIES = _compile([
    ("please hold", r"(?:please|kindly|kripya)\s?hold(?:\s?on)?|hold\s?(?:on|karein|kijiye)"),
    ("stay on the line", r"(?:stay|remain|be)\s?on\s?the\s?line|stay\s?connected"),
    ("line par bane rahein", r"line\s?(?:par|pe|per|pr)\s?(?:bane|bani|bana|banein)\s?" + _RAHEIN
                             + r"|लाइन\s?पर\s?बने\s?" + _RAHEIN),
    ("sabhi executives vyast hain", r"(?:executives?|agents?|pratinidhi|adhikari)\s?(?:abhi\s?)?(?:vyast|vyst|busy)"
                                     r"|(?:एग्जीक्यूटिव्स|एग्जीक्यूटिव|प्रतिनिधि)\s?(?:अभी\s?)?व्यस्त"),
    ("executives are busy", r"(?:executives?|agents?|representatives?|associates?|lines?)\s?(?:are|is)\s?"
                            r"(?:currently\s?|all\s?)?(?:busy|engaged)"),
    ("aapki call humare liye mahatvapurn hai",
     r"call\s?(?:humare|hamare|hamaare|hmare)\s?liye\s?(?:mahatvapurn|mahatvapoorn|mahatwapurn|mahatvpurn|important)"
     r"|कॉल\s?हमारे\s?लिए\s?महत्वपूर्ण|your\s?call\s?is\s?(?:important|valuable)"),
    ("transfer ki ja rahi hai", r"transfer\s?(?:ki|kiya|kar)\s?(?:ja|jaa)\s?(?:rahi|raha|rhi)"
                                r"|ट्रांसफर\s?की\s?जा\s?रही|being\s?transferred|transferring\s?your\s?call"),
    ("kripya pratiksha karein", r"(?:pratiksha|intezaar|intezar|intjar|intazar|prateeksha)\s?(?:karein|karen|kare|kijiye)"
                                r"|प्रतीक्षा\s?करें|इंतजार\s?करें|please\s?wait"),
    ("next available executive", r"agle\s?uplabdh|next\s?available"),
])


def detect_hold_phrase(text: str) -> PhraseMatch:
    """"please hold", "stay on the line", "sabhi executives vyast hain", "line par bane rahein",
    "aapki call humare liye mahatvapurn hai", "transfer ki ja rahi hai", ..."""
    return _first(HOLD_ENTRIES, text)


# --- human greeting cues (API-8) ---------------------------------------------------------------
GREETING_ENTRIES = _compile([
    ("hello", r"hello|helo|hallo|हेलो|हैलो|हलो"),
    ("namaste", r"namaste|namastey|namaskar|नमस्ते|नमस्कार"),
    ("good morning", r"good\s?(?:morning|afternoon|evening)"),
    ("my name is", r"my\s?name\s?is|this\s?is\s?\w+\s?(?:speaking|here)"),
    ("mera naam", r"mera\s?naam|mera\s?nam|मेरा\s?नाम"),
    ("bol rahi/raha hoon", r"bol\s?(?:rahi|raha|rhi|rha)\s?(?:hoon|hun|hu|hoo)|बोल\s?(?:रही|रहा)\s?(?:हूं|हूँ|हू)"),
    ("how may I help", r"how\s?(?:may|can)\s?i\s?(?:help|assist)|how\s?can\s?we\s?help"),
    ("kya madad kar sakti/sakta hoon",
     r"madad\s?kar\s?(?:sakti|sakta|sakte)|sahayata\s?kar\s?(?:sakti|sakta|sakte)"
     r"|मदद\s?कर\s?(?:सकती|सकता|सकते)|सहायता\s?कर\s?(?:सकती|सकता|सकते)"),
])


def detect_greeting(text: str) -> PhraseMatch:
    """Human greeting cues (API-8): hello, namaste, my name is, mera naam, main <name> bol rahi/raha
    hoon, how may I help, main aapki kya madad kar sakti/sakta hoon, ..."""
    return _first(GREETING_ENTRIES, text)


# --- IVR cues (argue against a human) ----------------------------------------------------------
IVR_ENTRIES = _compile([
    ("dabayein", r"dabayein|dabayen|dabaein|dabaen|dabaye|dabaiye|dabao|दबाएं|दबाएँ|दबाइए|दबाये"),
    ("press", r"press\s?(?:\d|star|hash|zero|one|two|three|four|five|six|seven|eight|nine)|press"),
    ("mukhya menu", r"(?:mukhya|main|pichhle|pichle|previous|purane)\s?(?:menu|menyu)|मुख्य\s?मेन्यू|मुख्य\s?मेनू|मेन्यू|मेनू"),
    ("invalid option", r"galat\s?vikalp|invalid\s?(?:option|choice|input|entry)|dobara\s?koshish|try\s?again"
                       r"|koi\s?input\s?nahi|no\s?input|call\s?samapt|गलत\s?विकल्प|दोबारा\s?कोशिश"),
    ("welcome", r"(?:mein|me|में)\s?(?:aapka|apka|आपका)\s?swagat|swagat\s?hai|welcome\s?to|thank\s?you\s?for\s?calling"
                r"|स्वागत\s?है"),
    ("website/app", r"website|vebsite|app\s?ka\s?upyog|online\s?portal|portal\s?par|वेबसाइट|पोर्टल"),
    ("sms/missed call", r"sms\s?karein|sms\s?karen|missed\s?call\s?(?:dein|den|de)|एसएमएस\s?करें|मिस्ड\s?कॉल"),
    ("wapas bheja ja raha", r"wapas\s?bheja\s?ja\s?raha|vapas\s?bheja\s?ja\s?raha|वापस\s?भेजा\s?जा\s?रहा"),
    ("darj karein", r"darj\s?(?:karein|karen|kare|kijiye)|enter\s?(?:your|the)|दर्ज\s?करें"),
    ("pehchaan ho gayi", r"pehchaan\s?ho\s?gayi|pehchan\s?ho\s?gayi|verification\s?(?:successful|complete)"
                         r"|पहचान\s?हो\s?गई"),
])


def detect_ivr_cue(text: str) -> PhraseMatch:
    """Machine-prompt cues that argue *against* a human: menu grammar (dabayein / press),
    hold phrases, "aapki call ... mahatvapurn", "mukhya menu", "invalid option", ..."""
    m = _first(IVR_ENTRIES, text)
    if m.matched:
        return m
    h = detect_hold_phrase(text)
    return PhraseMatch(True, h.phrase) if h.matched else PhraseMatch(False)


# --- queue position -------------------------------------------------------------------------
_NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhah": 6, "chhe": 6,
    "chah": 6, "che": 6, "saat": 7, "sat": 7, "aath": 8, "ath": 8, "nau": 9, "das": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
}
_N = r"(\d{1,3}|" + "|".join(sorted(map(re.escape, _NUM_WORDS), key=len, reverse=True)) + ")"
_QUEUE_RES = [re.compile(L + rx + R) for rx in [
    r"caller\s?(?:number|no)?\s?" + _N,
    r"(?:you\s?are|your\s?(?:call\s?)?is)\s?(?:number\s?)?" + _N + r"\s?(?:st|nd|rd|th)?\s?(?:in\s?(?:the\s?)?(?:queue|line))",
    r"(?:queue|line)\s?(?:position|number)\s?(?:is\s?)?" + _N,
    r"position\s?(?:number\s?)?" + _N,
    r"(?:line|queue|qatar|katar|kataar|कतार|लाइन)\s?(?:mein|me|में)\s?" + _N + r"\s?(?:ve|re|th|वें)?\s?"
    r"(?:number|no|sthan|sthaan|स्थान|नंबर)\s?(?:par|pe|पर)",
    _N + r"\s?(?:ve|re|वें)?\s?(?:number|sthan|sthaan|स्थान|नंबर)\s?(?:par|pe|पर)\s?(?:hain|hai|हैं|है)",
]]


def parse_queue_position(text: str) -> int | None:
    """"You are caller number 5" / "aap line mein 3 number par hain" -> 5 / 3. None if absent."""
    t = normalize(text)
    for rx in _QUEUE_RES:
        m = rx.search(t)
        if m:
            g = m.group(1)
            n = int(g) if g.isdigit() else _NUM_WORDS.get(g)
            if n is not None and 0 < n < 1000:
                return n
    return None
