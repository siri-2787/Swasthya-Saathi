"""Multilingual & code-mixed text normalizer for ASHA/ANM questions.

Handles English, Hinglish, Roman Hindi, Devanagari Hindi, and common
regional/spelling variations found in frontline health-worker queries.
"""

from __future__ import annotations

import re
import unicodedata

# Devanagari -> Roman/English canonical tokens for key clinical & question words
DEVANAGARI_MAP: list[tuple[str, str]] = [
    ("गर्भवती", "pregnant"),
    ("गर्भ", "garbh pregnancy"),
    ("प्रसव", "prasav delivery"),
    ("डिलीवरी", "delivery"),
    ("जन्म", "janam birth"),
    ("नवजात", "navjaat newborn"),
    ("बच्चा", "bachcha child"),
    ("बच्चे", "bachche child"),
    ("बच्ची", "bachchi child"),
    ("शिशु", "shishu infant"),
    ("माँ", "maa mother"),
    ("मां", "maa mother"),
    ("दूध", "doodh breastmilk"),
    ("स्तनपान", "breastfeeding"),
    ("खून", "khoon"),
    ("रक्तस्राव", "bleeding"),
    ("झटके", "fits"),
    ("मिर्गी", "mirgi fits"),
    ("दौरा", "daura fits"),
    ("बेहोश", "behosh unconscious"),
    ("सुस्त", "sust lethargic"),
    ("बुखार", "bukhar fever"),
    ("तेज़ बुखार", "tez bukhar high fever"),
    ("तेज बुखार", "tez bukhar high fever"),
    ("ताप", "taap fever"),
    ("सांस", "saans breathing"),
    ("साँस", "saans breathing"),
    ("पसली", "pasli chest indrawing"),
    ("खांसी", "khansi cough"),
    ("खाँसी", "khansi cough"),
    ("दस्त", "dast diarrhoea"),
    ("उल्टी", "ulti vomiting"),
    ("सूजन", "sujan swelling"),
    ("दर्द", "dard pain"),
    ("पेट", "pet abdomen"),
    ("सिर", "sir head"),
    ("चेहरा", "chehra face"),
    ("पैर", "pair foot"),
    ("हाथ", "haath hand"),
    ("आंखें", "aankhein eyes"),
    ("आँखें", "aankhein eyes"),
    ("धंसी", "dhansi sunken"),
    ("नाल", "naal cord"),
    ("पीलिया", "peeliya jaundice"),
    ("पीला", "peela yellow"),
    ("पीली", "peeli pale"),
    ("हथेली", "hatheli palm"),
    ("ठंडा", "thanda cold"),
    ("गर्म", "garam warm"),
    ("वजन", "wajan weight"),
    ("टीका", "tika vaccine"),
    ("टीके", "tike vaccine"),
    ("गोली", "goli tablet"),
    ("दवाई", "dawai medicine"),
    ("दवा", "dawa medicine"),
    ("बदबू", "badbu foul smell"),
    ("मवाद", "mawad pus"),
    ("पानी", "paani water"),
    ("थैली", "thaili water bag"),
    ("पेशाब", "peshab urine"),
    ("चक्कर", "chakkar dizziness"),
    ("धुंधला", "dhundhla blurred"),
    ("कंपकंपी", "tremors"),
    ("पसीना", "pasina sweating"),
    ("सीने", "seene chest"),
    ("छाती", "chhati chest"),
    ("लकवा", "lakwa paralysis"),
    ("गर्दन", "gardan neck"),
    ("अकड़", "akad stiff"),
    ("नीला", "neela blue"),
    ("कमज़ोर", "kamzor weak"),
    ("कमजोर", "kamzor weak"),
    ("महीने", "mahine"),
    ("महीना", "mahine"),
    ("सप्ताह", "saptah week"),
    ("हफ्ते", "hafte weeks"),
    ("दिन", "din days"),
    ("साल", "saal years"),
    ("घंटे", "ghante hours"),
    ("मिनट", "minute"),
    ("आ रहा", "aa raha"),
    ("बह रहा", "beh raha"),
    ("में", "me"),
    ("के बाद", "ke baad"),
    ("स्राव", "discharge"),
    ("बदबूदार", "badbu"),
    ("चल रही", "chalna"),
    ("पहला", "pehla first"),
    ("कब", "kab when"),
    ("कितना", "kitna how much"),
    ("कितनी", "kitni how much"),
    ("क्या", "kya what"),
    ("नहीं", "nahi not"),
]

# Common spelling / transliteration variants -> canonical token
SPELLING_VARIANTS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:bacha|baccha|bachha|bache|bacche|bachchi|bachi|bachchon|bachon|mulala|mula)\b"), "bachcha"),
    (re.compile(r"\b(?:navjat|navjaat|naya bachcha)\b"), "newborn"),
    (re.compile(r"\b(?:garbhwati|garbhvati|garbhavati|hamila|pet se)\b"), "pregnant"),
    (re.compile(r"\b(?:prasav|dilevery|delivary|dilivery|jachcha|jaccha)\b"), "delivery"),
    (re.compile(r"\b(?:bukhaar|bukhar|bhukar|taap|tap|jwar|jwaram|jor)\b"), "bukhar"),
    (re.compile(r"\b(?:jhatka|jhatke|jatke|mirgi|daura|daure|convulsion|convulsions|seizure|seizures|fits|khichuni|moorcha)\b"), "fits"),
    (re.compile(r"\b(?:behosh|behoshi|behos|unconscious|faint|fainted|oggyan)\b"), "behosh"),
    (re.compile(r"\b(?:sust|susth|lethargic|lethargy|drowsy|unresponsive|limp|nistej)\b"), "sust"),
    (re.compile(r"\b(?:khun|khoon|rakta|raktam|rokto)\b"), "khoon"),
    (re.compile(r"\b(?:bliding|bleeding|bleed)\b"), "bleeding"),
    (re.compile(r"\b(?:sans|saans|brething|breathing|shwas|shash|oopiri)\b"), "saans"),
    (re.compile(r"\b(?:pasli|pasali|pasliya|pasliyan|pasliyaan|paslya)\b"), "pasli"),
    (re.compile(r"\b(?:sujan|soojan|suja|sooja|swelling|swollen|oedema|edema|suj|vaapu)\b"), "sujan"),
    (re.compile(r"\b(?:ulti|ultee|ultiyan|vomiting|vomit|vomits|vomited|qai|bomi|vanthulu|vaanthi)\b"), "ulti"),
    (re.compile(r"\b(?:dast|dasth|loose motion|loose motions|diarrhea|diarrhoea|patle dast)\b"), "dast"),
    (re.compile(r"\b(?:doodh|dudh|breastfeed|breastfeeding|suckle|suck)\b"), "doodh"),
    (re.compile(r"\b(?:dhundhla|dhundla|dhundhali|blurr|blurred|blurring)\b"), "dhundhla"),
    (re.compile(r"\b(?:badbu|badboo|foul smelling|foul-smelling|smelly)\b"), "badbu"),
    (re.compile(r"\b(?:chehra|chehre|chehre pe|muh|mukh)\b"), "chehra"),
    (re.compile(r"\b(?:pair|pairon|pairo|paon)\b"), "pair"),
    (re.compile(r"\b(?:haath|hath|hathon)\b"), "haath"),
    (re.compile(r"\b(?:sir|sar|matha)\b"), "sir"),
    (re.compile(r"\b(?:seena|seene|chhati|chhaati)\b"), "seene"),
    (re.compile(r"\b(?:chakkar|chakar|giddiness|dizziness|dizzy)\b"), "chakkar"),
    (re.compile(r"\b(?:peela|peeli|piliya|peeliya)\b"), "peela"),
    (re.compile(r"\b(?:thanda|thandi|thand)\b"), "thanda"),
    (re.compile(r"\b(?:mahina|mahine|mahino|maheena|maheene|month|months|varsh|varshachya|saal|sal)\b"), lambda m: "mahine" if m.group(0)[0] == "m" else "saal"),
    (re.compile(r"\b(?:hafta|hafte|hafto|week|weeks|wk|wks)\b"), "weeks"),
    (re.compile(r"\b(?:din|dino|dinon|day|days)\b"), "days"),
    (re.compile(r"\b(?:ghanta|ghante|ghanto|hour|hours|hr|hrs)\b"), "hours"),
    (re.compile(r"\b(?:minat|minute|minutes|min|mins)\b"), "minutes"),
    (re.compile(r"\b(?:nahi|nahin|na|nai|nhi|nhe)\b"), "nahi"),
    (re.compile(r"\b(?:teeka|tika|teeke|tike|teekakaran|tikakaran)\b"), "tika"),
    (re.compile(r"\b(?:dawai|dawa|dava|davai|dawaiyan|medicine|medicines)\b"), "dawai"),
    (re.compile(r"\b(?:goli|goliya|tablet|tablets|tab)\b"), "goli"),
    (re.compile(r"\b(?:wajan|wazan|vajan|weight|wt)\b"), "weight"),
    (re.compile(r"\b(?:marij|mareez|mariz|patient)\b"), "patient"),
    (re.compile(r"\b(?:shugar|sugar|suger|madhumeh|diabetes|diabetic)\b"), "sugar"),
    (re.compile(r"\b(?:aankh|aankhen|aankhein|aankho|ankh|ankhe)\b"), "aankh"),
    (re.compile(r"\b(?:naal|umbilical|umbilicus|nabhi)\b"), "naal"),
    (re.compile(r"\b(?:mawad|mavad|pus)\b"), "pus"),
    (re.compile(r"\b(?:khujli|daane|phode|phoda|pustule|pustules|boil)\b"), "pustules"),
    (re.compile(r"\b(?:saamp|saap|snake)\b"), "snake"),
    (re.compile(r"\b(?:zeher|jahar|poison|poisoning|pesticide|kerosene)\b"), "poison"),
    (re.compile(r"\b(?:aag|jal|burn|burns)\b"), "burn"),
    (re.compile(r"\b(?:gardan|neck)\b"), "gardan"),
    (re.compile(r"\b(?:akad|akdan|akdi|stiff)\b"), "akad"),
    (re.compile(r"\b(?:neela|nila|neeli|blue|cyanosis)\b"), "neela"),
    (re.compile(r"\b(?:peshab|peshaab|urine)\b"), "urine"),
]


def normalize_text(text: str) -> str:
    """Return a clean, lowercase, canonicalized text representation for rule matching."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)

    # Replace Devanagari medical & structural words before lowercasing
    for dev, rom in DEVANAGARI_MAP:
        if dev in t:
            t = t.replace(dev, f" {rom} ")

    t = t.lower()
    for a, b in (("–", "-"), ("—", "-"), ("−", "-"), ("≥", ">="), ("≤", "<="), ("°", " "), ("\u00a0", " ")):
        t = t.replace(a, b)

    # Normalize hyphenated age expressions like "10-day-old", "8-month-old"
    t = re.sub(r"\b(\d+)\s*-\s*(day|days|week|weeks|month|months|year|years)\s*-\s*old\b", r"\1 \2 old", t)

    # Keep numeric expressions like 1.6 kg, 140/90, 3-4, 99.5, >=180 intact; clean other punctuation
    t = re.sub(r"[,;:!?\"'()\[\]{}]+", " ", t)
    t = re.sub(r"(?<=\d)\s*-\s*(?=\d)", "-", t)
    t = re.sub(r"(?<=\d)(?=[a-z])", " ", t)
    t = re.sub(r"\s+", " ", t).strip()

    # Apply spelling & Hinglish/Marathi canonicalization
    for pattern, repl in SPELLING_VARIANTS:
        t = pattern.sub(repl, t)

    t = re.sub(r"\s+", " ", t).strip()
    return t
