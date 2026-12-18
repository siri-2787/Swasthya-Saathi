"""Deterministic danger-sign rule catalogue covering all 31 ESC leaf sections.

Every rule is derived strictly from data/protocols/03_ESC_danger_signs_refer_immediately.md.
No question IDs or dataset labels are hardcoded here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class DangerRule:
    rule_id: str
    danger_category: str
    cited_section_id: str
    english_keywords: tuple[str, ...]
    hinglish_variants: tuple[str, ...]
    regional_terms: tuple[str, ...]
    negation_notes: str
    referral_instruction: str
    matcher: Callable[[str, str], str | None]


# ---- Context helpers ---------------------------------------------------------

_PREG_CTX = re.compile(
    r"\b(?:pregnant|pregnancy|garbh|trimester|foetal|fetal|womb|pet me bachcha|labour|labor|water bag|thaili|placenta|"
    r"(?:[1-9]|10)(?:st|nd|rd|th)?\s*mahine\b)"
)
_PREG_STRONG = re.compile(r"\b(?:pregnant|pregnancy|garbh|trimester|foetal|fetal|womb|labour|labor|water bag|thaili|placenta)\b")
_POSTPARTUM_CTX = re.compile(
    r"\b(?:after delivery|postpartum|post-partum|postnatal|delivered|delivery ke|delivery hui|delivery hue|prasav ke|baccha hone ke|pad|pads)\b"
)
_NEWBORN_CTX = re.compile(
    r"\b(?:newborn|neonate|navjaat|paida hua|paida hui|birth weight|born|naal|umbilicus|umbilical|"
    r"(?:[1-9]|[1-5]\d|60)\s*days?\s*(?:ka|ki|ke|old|newborn|baby)\b|"
    r"(?:1|2)\s*mahine\s*(?:se kam|under|below)\b)"
)
_CHILD_CTX = re.compile(r"\b(?:bachcha|child|infant|baby|toddler|girl|boy|son|daughter|mula)\b")
_DIABETES_CTX = re.compile(r"\b(?:sugar|diabetes|diabetic|insulin|glucometer|gluco)\b")
_AEFI_CTX = re.compile(r"\b(?:after\s+vaccin\w*|after\s+tika|tika\s+ke\s+baad|tika\s+lagne\s+ke\s+baad|vaccine\s+ke\s+baad|aefi|immunisation|immunization)\b")

_HOW_TO_CHECK_Q = re.compile(
    r"\b(?:kaise check|kaise naap|kaise dekhe|kaise pata|how to check|how do (?:i|we) check|"
    r"kitni ho to|kitna ho to|what is the cut[- ]?off|kya cut[- ]?off|kab maana jaata|kab bolte)\b"
)


def _has_negated_symptom(text: str, symptom_words: tuple[str, ...]) -> bool:
    """Return True if every occurrence of symptom_words appears near an explicit negation."""
    found_any = False
    for w in symptom_words:
        for m in re.finditer(r"\b" + re.escape(w) + r"\b", text):
            found_any = True
            window_after = text[m.end() : m.end() + 28]
            window_before = text[max(0, m.start() - 24) : m.start()]
            if re.search(r"^(?:\s+(?:bhi|to|ko))?\s*\b(?:nahi|not|no|absent|band nahi)\b", window_after):
                continue
            if re.search(r"\b(?:no|without|nahi|bina|not)\s+$", window_before):
                continue
            return False
    return found_any


def _extract_bp(text: str) -> tuple[int, int] | None:
    m = re.search(r"\b(\d{2,3})\s*/\s*(\d{2,3})\b", text)
    if not m:
        return None
    s, d = int(m.group(1)), int(m.group(2))
    if s == 0 and d == 0:
        return None
    return s, d


def _extract_age_days(text: str) -> int | None:
    # Match explicit age expressions ONLY (never symptom durations like "5 days se bukhar" or "for 9 days")
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*days?\s*(?:old|ka|ki|ke|newborn)\b", text)
    if m and not re.search(r"\b\d+(?:\.\d+)?\s*days?\s*se\b", text):
        return int(float(m.group(1)))
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*weeks?\s*(?:old|ka|ki|ke)\b", text)
    if m:
        return int(float(m.group(1)) * 7)
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*mahine\s*(?:old|ka|ki|ke)\b", text)
    if m and not _PREG_STRONG.search(text) and _CHILD_CTX.search(text):
        return int(float(m.group(1)) * 30)
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*saal\s*(?:old|ka|ki|ke)\b", text)
    if m and _CHILD_CTX.search(text):
        return int(float(m.group(1)) * 365)
    return None


def _is_pregnant_context(text: str) -> bool:
    if _PREG_STRONG.search(text):
        return True
    # e.g. "8 mahina hai" or "8th month me" without child/bachcha context
    if re.search(r"\b(?:[1-9]|10)(?:\s*(?:st|nd|rd|th))?\s*mahine\b", text) and not _CHILD_CTX.search(text):
        return True
    return False


# ---- Individual ESC rule matchers --------------------------------------------

def _m_esc_1_4(t: str, raw: str) -> str | None:
    if re.search(r"\bsnake\b", t) and re.search(r"\b(?:bite|bit|bitten|kaat\w*|das\w*)\b", t):
        return "snakebite emergency"
    if re.search(r"\b(?:snake\s*bite|poison|poisoning|swallowed\s+(?:pesticide|kerosene|medicine)|pesticide\s+pee|kerosene\s+pee|severe\s+burn|burns?|drowning|doob|serious\s+injury|suicide|aatmahatya|khudkushi|marne\s+ki\s+baat)\b", t):
        return "life-threatening emergency (trauma/poisoning/burn/suicide)"
    if _DIABETES_CTX.search(t) and re.search(r"\b(?:hi\b|very high|bahut zyada)\b", t) and re.search(r"\b(?:ulti|sust|confused|confuse|behosh)\b", t):
        return "very high sugar with vomiting/drowsiness/confusion"
    if re.search(r"\bbehosh\b", t) and not _PREG_STRONG.search(t) and not _POSTPARTUM_CTX.search(t) and not _NEWBORN_CTX.search(t) and not _CHILD_CTX.search(t) and not _DIABETES_CTX.search(t):
        if not _has_negated_symptom(t, ("behosh",)):
            return "unconscious adult/person"
    return None


def _m_esc_2_1(t: str, raw: str) -> str | None:
    if not _is_pregnant_context(t) or _POSTPARTUM_CTX.search(t):
        return None
    if re.search(r"\bkhoon\s+ki\s+kami\b", t):
        return None
    if re.search(r"\b(?:bleeding|vaginal\s+bleed\w*|khoon\s+(?:aa|beh|nikal|gir|raha|rahi)|spotting)\b", t):
        if not _has_negated_symptom(t, ("bleeding", "khoon")):
            return "vaginal bleeding during pregnancy"
    return None


def _m_esc_2_2(t: str, raw: str) -> str | None:
    if not _is_pregnant_context(t) or _POSTPARTUM_CTX.search(t):
        return None
    if re.search(r"\b(?:fits|behosh)\b", t) and not _has_negated_symptom(t, ("fits", "behosh")):
        return "convulsions/unconsciousness in pregnancy"
    return None


def _m_esc_2_3(t: str, raw: str) -> str | None:
    if not _is_pregnant_context(t) or _POSTPARTUM_CTX.search(t):
        return None
    bp = _extract_bp(t)
    if bp and (bp[0] >= 140 or bp[1] >= 90):
        return f"pregnancy BP {bp[0]}/{bp[1]} (>=140/90)"
    # Face/hand/general swelling OR severe headache + blurred vision
    has_face_or_all_swelling = bool(re.search(r"\b(?:chehra|haath|all over|poora sharir|pure sharir|face|hands)\b.*\bsujan\b|\bsujan\b.*\b(?:chehra|haath|face|hands|all over)\b", t))
    has_headache_or_vision = bool(re.search(r"\b(?:severe\s+headache|tez\s+sir\s+dard|sir\s+dard|dhundhla|vision\s+loss|reduced\s+urine)\b", t))
    if has_face_or_all_swelling and not _has_negated_symptom(t, ("sujan",)):
        return "face/hand/generalized swelling in pregnancy (pre-eclampsia sign)"
    if re.search(r"\bdhundhla\b", t) or (re.search(r"\b(?:severe\s+headache|tez\s+sir\s+dard)\b", t) and re.search(r"\b(?:sujan|bp|high bp|urine)\b", t)):
        return "pre-eclampsia warning sign (blurred vision / severe headache)"
    return None


def _m_esc_2_4(t: str, raw: str) -> str | None:
    if not _is_pregnant_context(t) or _POSTPARTUM_CTX.search(t):
        return None
    m_c = re.search(r"\b(3[89]|4\d)(?:\.\d+)?\s*(?:c|celsius|centigrade)\b", t)
    m_f = re.search(r"\b(10[1-9]|100\.[5-9])\s*(?:f|fahrenheit)\b", t)
    if (m_c and float(m_c.group(1)) > 38.0) or m_f or re.search(r"\b(?:high\s+fever|tez\s+bukhar)\b", t):
        return "high fever during pregnancy (>38 C)"
    return None


def _m_esc_2_5(t: str, raw: str) -> str | None:
    if not _is_pregnant_context(t) or _POSTPARTUM_CTX.search(t):
        return None
    m_hb = re.search(r"\bhb\s*(?:is|hai|aaya|came|below|less than|<)?\s*(\d+(?:\.\d+)?)\b", t)
    if m_hb and float(m_hb.group(1)) < 7.0:
        return f"severe anaemia in pregnancy (Hb {m_hb.group(1)} < 7 g/dL)"
    if re.search(r"\b(?:below|less than|kam|<)\s*7(?:\.0)?\s*(?:g/dl|gm|hb)?\b", t) and "hb" in t:
        return "severe anaemia in pregnancy (Hb < 7 g/dL)"
    has_severe_pallor = bool(re.search(r"\b(?:severe\s+pallor|bahut\s+peela|bahut\s+safed|extreme\s+pallor)\b", t))
    has_sob = bool(re.search(r"\b(?:breathless\w*|shortness\s+of\s+breath|difficulty\s+in\s+breathing|saans\s+phool\w*|saans\s+lene\s+me\s+dikkat|saans\s+tez)\b", t))
    if has_severe_pallor or has_sob:
        return "severe pallor or breathlessness in pregnancy"
    return None


def _m_esc_2_6(t: str, raw: str) -> str | None:
    if not _is_pregnant_context(t) or _POSTPARTUM_CTX.search(t):
        return None
    if re.search(r"\b(?:continuous\s+severe\s+abdominal\s+pain|tez\s+pet\s+dard|lagatar\s+pet\s+dard|severe\s+pet\s+dard)\b", t):
        return "continuous severe abdominal pain in pregnancy"
    if re.search(r"\b(?:excessive\s+ulti|din\s+bhar\s+ulti|bar\s+bar\s+ulti|lagatar\s+ulti|unable\s+to\s+take\s+anything|nothing\s+stays|pet\s+me\s+nahi\s+tik|kuch\s+bhi\s+nahi\s+tik|paani\s+bhi\s+(?:pet\s+me\s+)?nahi\s+tik)\b", t):
        return "excessive vomiting in pregnancy (unable to keep fluids down)"
    return None


def _m_esc_2_7(t: str, raw: str) -> str | None:
    if not _is_pregnant_context(t):
        return None
    if re.search(r"\b(?:decreased\s+f[oe]*tal\s+movement|absent\s+f[oe]*tal\s+movement|reduced\s+movement|baby.{0,18}(?:not\s+moving|moving\s+less)|bachcha.{0,18}(?:hil\s+nahi|kam\s+hil|movement\s+(?:kam|band|nahi))|hilna\s+(?:kam|band))\b", t):
        return "decreased or absent foetal movements"
    return None


def _m_esc_2_8(t: str, raw: str) -> str | None:
    if not _is_pregnant_context(t) and not re.search(r"\b(?:labour|labor|placenta|water bag|thaili|malpresentation)\b", t):
        return None
    if re.search(r"\b(?:water\s+bag|paani\s+ki\s+thaili|thaili\s+phat|membranes?\s+ruptured|leaking\s+watery)\b", t):
        if re.search(r"\b(?:without\s+labour|bina\s+dard|18\s*hours|19\s*hours|2[0-9]\s*hours|3[0-6]\s*weeks|pehle)\b", t) or "thaili" in t:
            return "water bag burst / PROM danger sign"
    if re.search(r"\b(?:labour\s+pain.{0,20}(?:more\s+than|over|>|1[3-9]|2\d)\s*hours|prolonged\s+labour|12\s*hours\s+se\s+zyada\s+dard)\b", t):
        return "prolonged labour (>12 hours)"
    if re.search(r"\b(?:malpresentation|hand\s+coming\s+first|foot\s+coming\s+first|cord\s+prolapse|haath\s+(?:pehle|bahar)|pair\s+(?:pehle|bahar)|retained\s+placenta|placenta\s+not\s+delivered|aanwal\s+nahi|30\s*minutes)\b", t):
        if re.search(r"\b(?:placenta|aanwal|malpresentation|coming\s+first|cord)\b", t):
            return "labour complication (malpresentation / retained placenta)"
    if re.search(r"\b(?:badbu|foul)\b", t) and re.search(r"\b(?:discharge|paani|srava)\b", t) and not _POSTPARTUM_CTX.search(t):
        return "foul-smelling vaginal discharge in pregnancy"
    return None


def _m_esc_3_1(t: str, raw: str) -> str | None:
    if not _POSTPARTUM_CTX.search(t):
        return None
    if re.search(r"\b(?:heavy\s+bleeding|khoon\s+bahut|bahut\s+khoon|pad.{0,25}(?:less\s+than\s+5|[1-4](?:-[2-5])?\s*minutes?|bhar\s+ja|soaked)|(?:[6-9]|1\d)\s*pads?)\b", t):
        return "heavy postpartum bleeding (pad <5 min or >5 pads/day)"
    return None


def _m_esc_3_2(t: str, raw: str) -> str | None:
    if not _POSTPARTUM_CTX.search(t):
        return None
    if re.search(r"\b(?:badbu|foul)\b", t) and re.search(r"\b(?:discharge|paani|srava)\b", t):
        return "foul-smelling discharge after delivery"
    if re.search(r"\b(?:high\s+fever|tez\s+bukhar)\b", t) or re.search(r"\b(3[89]|4\d)(?:\.\d+)?\s*(?:c|celsius)\b", t):
        return "high fever within 1 month of delivery"
    return None


def _m_esc_3_3(t: str, raw: str) -> str | None:
    if not _POSTPARTUM_CTX.search(t):
        return None
    if re.search(r"\b(?:fits|behosh|abnormal\s+behav|abnormal\s+talk|ajeeb\s+baat|pagalpan|dhundhla)\b", t):
        if not _has_negated_symptom(t, ("fits", "behosh")):
            return "postpartum fits / abnormal behaviour / severe headache+blurred vision"
    return None


def _m_esc_3_4(t: str, raw: str) -> str | None:
    if not _POSTPARTUM_CTX.search(t):
        return None
    if re.search(r"\b(?:breathless|breathlessness|saans\s+phool|saans\s+me\s+dikkat|severe\s+pallor|bahut\s+peela|continuous\s+severe\s+abdominal|tez\s+pet\s+dard)\b", t):
        return "postpartum breathlessness / severe pallor / severe abdominal pain"
    return None


def _m_esc_4_1(t: str, raw: str) -> str | None:
    age = _extract_age_days(t)
    is_nb = bool(_NEWBORN_CTX.search(t)) or (age is not None and age <= 60)
    if not is_nb:
        return None
    if re.search(r"\b(?:doodh\s+nahi\s+(?:pee|pita|le)|unable\s+to\s+(?:suck|feed|doodh)|feeding\s+(?:less|stopped|poorly)|not\s+feeding(?:\s+properly|\s+well)?|stopped\s+(?:sucking|feeding)|weak\s+cry|cry\s+stopped|rona\s+band|kamzor\s+rona|sust|fits)\b", t):
        if not _has_negated_symptom(t, ("sust", "fits")):
            return "newborn feeding/cry/activity/convulsions danger sign"
    return None


def _m_esc_4_2(t: str, raw: str) -> str | None:
    age = _extract_age_days(t)
    is_nb = bool(_NEWBORN_CTX.search(t)) or (age is not None and age <= 60)
    if not is_nb or _HOW_TO_CHECK_Q.search(t):
        return None
    m_rr = re.search(r"\b(\d{2,3})\s*(?:per\s+minute|/\s*min|breaths?\s*(?:per\s*minute)?)\b", t)
    if m_rr and int(m_rr.group(1)) >= 60:
        return f"newborn fast breathing ({m_rr.group(1)}/min >= 60)"
    if re.search(r"\b(?:pasli|chest\s+indrawing|neela|difficulty\s+in\s+breathing|saans\s+(?:lene\s+me\s+)?dikkat)\b", t):
        return "newborn chest indrawing / breathing difficulty / cyanosis"
    return None


def _m_esc_4_3(t: str, raw: str) -> str | None:
    age = _extract_age_days(t)
    is_nb = bool(_NEWBORN_CTX.search(t)) or (age is not None and age <= 60)
    if not is_nb or _HOW_TO_CHECK_Q.search(t):
        return None
    if re.search(r"\b(?:thanda\s+(?:lag\s+raha|pad\s+raha|hai|ho\s+gaya)|cold\s+to\s+touch|feels?\s+cold)\b", t):
        return "newborn cold to touch (hypothermia)"
    m_f = re.search(r"\b(\d{2,3}(?:\.\d+)?)\s*(?:f|fahrenheit)\b", t)
    if m_f:
        val = float(m_f.group(1))
        if val > 99.0 or val < 95.9:
            return f"newborn abnormal temperature ({val} F)"
    if re.search(r"\b(?:bukhar|feels\s+hot|garam\s+lag)\b", t) and not re.search(r"\b(?:kitna\s+garam\s+rakhun|keep\s+(?:the\s+)?baby\s+warm|nahi\s+bukhar)\b", t):
        if not _has_negated_symptom(t, ("bukhar",)):
            return "fever in newborn/young infant (<2 months)"
    return None


def _m_esc_4_4(t: str, raw: str) -> str | None:
    # Birth weight < 1.8 kg (even if "newborn" keyword isn't repeated, e.g. "bachcha 1.6 kg ka paida hua")
    m_wt = re.search(r"\b(\d+(?:\.\d+)?)\s*kg\b", t)
    if m_wt and float(m_wt.group(1)) < 1.8 and re.search(r"\b(?:paida|birth|born|newborn|bachcha|baby)\b", t):
        return f"newborn weight {m_wt.group(1)} kg (< 1.8 kg -> SNCU)"
    age = _extract_age_days(t)
    is_nb = bool(_NEWBORN_CTX.search(t)) or (age is not None and age <= 60)
    if not is_nb:
        return None
    if re.search(r"\bnaal\b", t) and re.search(r"\b(?:pus|red|redness|laal|bleeding|khoon)\b", t):
        return "umbilical infection/bleeding in newborn"
    m_pus = re.search(r"\b(\d+)\s*(?:or\s*more\s*)?pustules\b", t)
    if (m_pus and int(m_pus.group(1)) >= 10) or re.search(r"\bbig\s+boil\b|\bbada\s+phoda\b", t):
        return "newborn >=10 skin pustules or big boil"
    if re.search(r"\b(?:(?:peela|yellow)\s+(?:palms|soles|hatheli|talwe)|day\s*1\s+jaundice|first\s+day\s+jaundice|jaundice.{0,20}(?:14|1[5-9]|[2-9]\d)\s*days)\b", t):
        return "newborn severe/persistent jaundice"
    if re.search(r"\b(?:distended\s+abdomen|pet\s+phoola|blood\s+in\s+(?:the\s+)?stool|dast\s+me\s+khoon|potty\s+me\s+khoon)\b", t):
        return "newborn distended abdomen or blood in stool"
    return None


def _m_esc_5_1(t: str, raw: str) -> str | None:
    if _HOW_TO_CHECK_Q.search(t) or _is_pregnant_context(t):
        return None
    # Convulsions in a child (or unspecified age with Marathi/Hindi child terms)
    if re.search(r"\bfits\b", t) and not _has_negated_symptom(t, ("fits",)):
        return "convulsions/fits in child"
    # Unable to drink or breastfeed
    if re.search(r"\b(?:not\s+able\s+to\s+(?:drink|doodh)|unable\s+to\s+(?:drink|doodh)|cannot\s+(?:drink|doodh)|doodh\s+nahi\s+(?:pee|pita|pi)|kuch\s+nahi\s+pee|paani\s+nahi\s+pee)\b", t):
        return "child not able to drink or breastfeed"
    # Vomits everything (explicitly distinct from occasional vomiting like "kabhi kabhi ulti")
    if re.search(r"\b(?:vomits?\s+everything|sab\s+ulti|har\s+cheez\s+ulti|kuch\s+bhi\s+(?:pet\s+me\s+)?nahi\s+tik|keeps\s+nothing\s+down)\b", t):
        return "child vomits everything"
    # Lethargic or unconscious
    if re.search(r"\b(?:sust|behosh)\b", t) and _CHILD_CTX.search(t) and not _has_negated_symptom(t, ("sust", "behosh")):
        return "child lethargic or unconscious"
    return None


def _m_esc_5_2(t: str, raw: str) -> str | None:
    if _HOW_TO_CHECK_Q.search(t) or _is_pregnant_context(t):
        return None
    if re.search(r"\b(?:pasli|chest\s+indrawing|pasli\s+andar|stridor)\b", t):
        if not _has_negated_symptom(t, ("pasli", "stridor")):
            return "chest indrawing or stridor in child"
    m_rr = re.search(r"\b(\d{2,3})\s*(?:per\s+minutes?|/\s*min|breaths?\s*(?:per\s*minutes?)?|saans)\b", t)
    if m_rr:
        rr = int(m_rr.group(1))
        age = _extract_age_days(t)
        if age is not None and age < 365 and rr >= 50:
            return f"fast breathing ({rr}/min >= 50 for 2-12m)"
        if (age is None or age >= 365) and rr >= 40:
            return f"fast breathing ({rr}/min >= 40 for 12m-5y)"
    return None


def _m_esc_5_3(t: str, raw: str) -> str | None:
    if _HOW_TO_CHECK_Q.search(t):
        return None
    if re.search(r"\b(?:blood\s+in\s+(?:the\s+)?stools?|dast\s+me\s+khoon|potty\s+me\s+khoon|khoon\s+(?:wala|wali)\s+dast|khooni\s+dast)\b", t):
        if not _has_negated_symptom(t, ("blood", "khoon")):
            return "blood in stools (diarrhoea danger sign)"
    m_days = re.search(r"\b(\d+)\s*days?\b", t)
    if "dast" in t and m_days and int(m_days.group(1)) >= 14:
        return f"persistent diarrhoea ({m_days.group(1)} days >= 14)"
    dehyd_signs = sum([
        bool(re.search(r"\b(?:sust|behosh)\b", t)),
        bool(re.search(r"\b(?:sunken\s+eyes|aankh\s+dhansi|dhansi\s+aankh)\b", t)),
        bool(re.search(r"\b(?:not\s+able\s+to\s+drink|drinking\s+poorly|doodh\s+nahi\s+pee)\b", t)),
        bool(re.search(r"\b(?:skin\s+pinch.{0,20}(?:very\s+slow|2\s*seconds|more\s+than\s+2))\b", t)),
    ])
    if "dast" in t and dehyd_signs >= 2:
        return "severe dehydration in diarrhoea"
    if "dast" in t and re.search(r"\b(?:sam\b|severe\s+(?:acute\s+)?malnutrition|kuposhan)\b", t):
        return "diarrhoea in severely malnourished child"
    return None


def _m_esc_5_4(t: str, raw: str) -> str | None:
    if _HOW_TO_CHECK_Q.search(t) or _is_pregnant_context(t):
        return None
    if "bukhar" not in t:
        return None
    if re.search(r"\b(?:stiff\s+neck|gardan\s+akad|akad\s+gardan)\b", t):
        return "fever with stiff neck"
    m_days = re.search(r"\b(\d+)\s*days?\b", t)
    if m_days and int(m_days.group(1)) > 7 and re.search(r"\b(?:se|for|every\s+day|roz|daily|lagatar|continuously)\b", t):
        return f"fever every day for {m_days.group(1)} days (> 7 days)"
    return None


def _m_esc_5_5(t: str, raw: str) -> str | None:
    if _HOW_TO_CHECK_Q.search(t):
        return None
    if re.search(r"\b(?:oedema\s+of\s+both\s+feet|sujan\s+of\s+both\s+feet|both\s+feet\s+sujan|bilateral\s+pitting\s+sujan|bilateral\s+pitting\s+oedema|dono\s+pair\s+me\s+sujan|pairon\s+me\s+sujan|pair\s+me\s+sujan)\b", t) and not _is_pregnant_context(t):
        if not _has_negated_symptom(t, ("sujan",)):
            return "bilateral pedal oedema in child (SAM complication -> NRC)"
    m_muac = re.search(r"\b(\d+(?:\.\d+)?)\s*cm\b", t)
    if m_muac and float(m_muac.group(1)) < 11.5:
        if re.search(r"\b(?:poor\s+appetite|fails?\s+appetite|bhookh\s+nahi|sust|wasting|dubla|pallor|peela|breathing|saans|dehydrat|irritab)\b", t):
            return f"SAM (MUAC {m_muac.group(1)} cm < 11.5) with complication -> NRC"
    age = _extract_age_days(t)
    if age is not None and age < 180 and re.search(r"\b(?:visibly\s+wasted|bahut\s+dubla|too\s+weak\s+to\s+suck|sujan)\b", t):
        return "infant <6 months wasted / oedema / too weak to suckle -> NRC"
    return None


def _m_esc_5_6(t: str, raw: str) -> str | None:
    if not _AEFI_CTX.search(t) and "tika" not in t:
        return None
    if re.search(r"\b(?:fits|persistent\s+screaming|lagatar\s+ro|sust|behosh|swelling\s+of\s+(?:the\s+)?face|chehra\s+suja|difficulty\s+in\s+breathing|saans\s+me\s+dikkat)\b", t) and _AEFI_CTX.search(t):
        return "serious reaction after vaccination (AEFI)"
    return None


def _m_esc_5_7(t: str, raw: str) -> str | None:
    if _HOW_TO_CHECK_Q.search(t) or _is_pregnant_context(t):
        return None
    if re.search(r"\b(?:severe\s+palmar\s+pallor|hatheli\s+(?:bahut\s+)?safed|palms?\s+(?:very\s+)?pale|palms?\s+white)\b", t) and _CHILD_CTX.search(t):
        return "severe palmar pallor in child"
    return None


def _m_esc_6_1(t: str, raw: str) -> str | None:
    if _HOW_TO_CHECK_Q.search(t):
        return None
    if re.search(r"\b(?:chest\s+pain|seene\s+me\s+dard|seene\s+me\s+jakdan|chest\s+tightness|chest\s+pressure|heart\s+attack)\b", t):
        return "heart attack / acute chest pain signs"
    return None


def _m_esc_6_2(t: str, raw: str) -> str | None:
    if _HOW_TO_CHECK_Q.search(t):
        return None
    if re.search(r"\b(?:ek\s+taraf\s+(?:kamzori|sunn|lakwa)|one\s+side\s+(?:weakness|paralysis|numbness)|lakwa|paralysis|loss\s+of\s+speech|bolna\s+band|boli\s+ladkhada|stroke)\b", t):
        return "stroke signs (BE FAST)"
    return None


def _m_esc_6_3(t: str, raw: str) -> str | None:
    if not _DIABETES_CTX.search(t) and not re.search(r"\bhypoglycaemia|hypoglycemia|low\s+(?:blood\s+)?sugar\b", t):
        return None
    if re.search(r"\b(?:behosh|fits)\b", t) and not _has_negated_symptom(t, ("behosh", "fits")):
        return "unconscious or fitting diabetes patient (possible severe hypoglycaemia)"
    m_glu = re.search(r"\b(\d{2,3})\s*mg\s*/?\s*dl\b", t)
    if (m_glu and int(m_glu.group(1)) < 70) or re.search(r"\b(?:low\s+(?:blood\s+)?sugar|sugar\s+kam|hypoglyc)\b", t):
        if not _HOW_TO_CHECK_Q.search(t) and re.search(r"\b(?:sweating|pasina|tremors|chakkar|confused|dhundhla|behosh|fits|patient|marij|has|hua)\b", t):
            return "hypoglycaemia (<70 mg/dl) in diabetes patient"
    return None


def _m_esc_6_4(t: str, raw: str) -> str | None:
    if _is_pregnant_context(t):
        return None
    bp = _extract_bp(t)
    if bp and (bp[0] >= 180 or bp[1] >= 110):
        return f"very high blood pressure {bp[0]}/{bp[1]} (>=180/110)"
    return None


# ---- Ordered Rule Catalogue (specific leaf rules checked before general) ----

DANGER_RULES: tuple[DangerRule, ...] = (
    DangerRule(
        rule_id="ESC-RULE-3.1",
        danger_category="Postpartum — Heavy Bleeding",
        cited_section_id="ESC-3.1",
        english_keywords=("heavy bleeding after delivery", "pad soaked in less than 5 minutes", "more than 5 pads"),
        hinglish_variants=("delivery ke baad khoon bahut beh raha", "pad 3-4 minute me bhar ja raha"),
        regional_terms=("प्रसव के बाद खून",),
        negation_notes="Only triggers in postpartum context; excludes negated bleeding.",
        referral_instruction="REFER IMMEDIATELY: Call 108/102 and arrange urgent transport to FRU/CHC/District Hospital. Inform ANM/MO by phone.",
        matcher=_m_esc_3_1,
    ),
    DangerRule(
        rule_id="ESC-RULE-3.2",
        danger_category="Postpartum — Fever or Foul-Smelling Discharge",
        cited_section_id="ESC-3.2",
        english_keywords=("high fever after delivery", "foul-smelling discharge after delivery", ">38 C"),
        hinglish_variants=("delivery ke baad tez bukhar", "badbu wala discharge"),
        regional_terms=("बदबूदार स्राव",),
        negation_notes="Triggers within postpartum context only.",
        referral_instruction="REFER IMMEDIATELY to PHC/CHC/District Hospital (call 108/102) and inform ANM/MO.",
        matcher=_m_esc_3_2,
    ),
    DangerRule(
        rule_id="ESC-RULE-3.3",
        danger_category="Postpartum — Fits, Abnormal Behaviour or Severe Headache",
        cited_section_id="ESC-3.3",
        english_keywords=("postpartum fits", "abnormal behaviour", "unconscious after delivery", "severe headache with blurring"),
        hinglish_variants=("delivery ke baad jhatke", "behosh", "ajeeb baat", "dhundhla"),
        regional_terms=("झटके", "बेहोश"),
        negation_notes="Excludes negated fits/unconsciousness.",
        referral_instruction="REFER IMMEDIATELY: Call 108/102; give nothing by mouth if unconscious or fitting (ESC-1.3).",
        matcher=_m_esc_3_3,
    ),
    DangerRule(
        rule_id="ESC-RULE-3.4",
        danger_category="Postpartum — Breathlessness, Severe Pallor or Severe Abdominal Pain",
        cited_section_id="ESC-3.4",
        english_keywords=("breathlessness after delivery", "severe pallor", "continuous severe abdominal pain"),
        hinglish_variants=("delivery ke baad saans phoolna", "bahut peeli", "tez pet dard"),
        regional_terms=("सांस फूलना",),
        negation_notes="Postpartum context required.",
        referral_instruction="REFER IMMEDIATELY to FRU/District Hospital (call 108/102) and notify ANM/MO.",
        matcher=_m_esc_3_4,
    ),
    DangerRule(
        rule_id="ESC-RULE-2.1",
        danger_category="Pregnancy — Vaginal Bleeding",
        cited_section_id="ESC-2.1",
        english_keywords=("vaginal bleeding in pregnancy", "bleeding in pregnancy", "excessive bleeding during delivery"),
        hinglish_variants=("garbh me khoon aana", "mahine me bleeding", "khoon beh raha"),
        regional_terms=("गर्भावस्था में खून",),
        negation_notes="Excludes 'khoon ki kami' (anaemia) and negated bleeding.",
        referral_instruction="REFER IMMEDIATELY: Call 102/108 and take the pregnant woman to FRU/District Hospital; carry MCP card.",
        matcher=_m_esc_2_1,
    ),
    DangerRule(
        rule_id="ESC-RULE-2.2",
        danger_category="Pregnancy — Fits or Unconsciousness",
        cited_section_id="ESC-2.2",
        english_keywords=("convulsions in pregnancy", "fits in pregnancy", "unconscious pregnant woman"),
        hinglish_variants=("garbhvati ko jhatke", "pregnant behosh"),
        regional_terms=("मिर्गी", "झटके"),
        negation_notes="Give nothing by mouth while fitting/unconscious.",
        referral_instruction="REFER IMMEDIATELY (possible eclampsia): Call 102/108 to FRU/District Hospital; give nothing by mouth (ESC-1.3).",
        matcher=_m_esc_2_2,
    ),
    DangerRule(
        rule_id="ESC-RULE-2.3",
        danger_category="Pregnancy — High BP & Pre-Eclampsia Signs",
        cited_section_id="ESC-2.3",
        english_keywords=("BP 140/90 or more", "swelling of face and hands", "severe headache", "blurring of vision"),
        hinglish_variants=("chehra suja hai", "pair aur chehra suja", "sir dard", "dhundhla dikhna"),
        regional_terms=("चेहरे पर सूजन", "धुंधला"),
        negation_notes="Mild swelling of feet alone with normal BP is NOT escalated (ANC-4.2).",
        referral_instruction="REFER IMMEDIATELY to Medical Officer / FRU / District Hospital (call 102/108); carry MCP card.",
        matcher=_m_esc_2_3,
    ),
    DangerRule(
        rule_id="ESC-RULE-2.4",
        danger_category="Pregnancy — High Fever (>38 C)",
        cited_section_id="ESC-2.4",
        english_keywords=("high fever in pregnancy", "temperature more than 38 C", "100.4 F"),
        hinglish_variants=("pregnancy me tez bukhar"),
        regional_terms=("तेज बुखार",),
        negation_notes="Requires pregnancy context and high fever (>38 C / tez bukhar).",
        referral_instruction="REFER IMMEDIATELY to PHC/CHC/FRU (call 102/108) and notify ANM/MO.",
        matcher=_m_esc_2_4,
    ),
    DangerRule(
        rule_id="ESC-RULE-2.5",
        danger_category="Pregnancy — Severe Anaemia or Breathlessness",
        cited_section_id="ESC-2.5",
        english_keywords=("Hb below 7", "severe pallor", "breathlessness at rest", "fast or difficult breathing"),
        hinglish_variants=("bahut peeli dikh rahi", "saans phool jaati hai"),
        regional_terms=("बहुत पीली", "सांस फूलना"),
        negation_notes="Hb >= 7.0 (e.g., 8.6) without severe pallor/breathlessness is NOT escalated.",
        referral_instruction="REFER IMMEDIATELY to FRU / District Hospital (call 102/108) for severe anaemia / breathlessness.",
        matcher=_m_esc_2_5,
    ),
    DangerRule(
        rule_id="ESC-RULE-2.6",
        danger_category="Pregnancy — Severe Abdominal Pain or Excessive Vomiting",
        cited_section_id="ESC-2.6",
        english_keywords=("continuous severe abdominal pain", "excessive vomiting", "unable to take anything by mouth"),
        hinglish_variants=("din bhar ulti", "paani bhi pet me nahi tik raha", "lagatar tez pet dard"),
        regional_terms=("लगातार उल्टी", "तेज पेट दर्द"),
        negation_notes="Pregnancy context required.",
        referral_instruction="REFER IMMEDIATELY to PHC/CHC/FRU (call 102/108) and inform ANM/MO.",
        matcher=_m_esc_2_6,
    ),
    DangerRule(
        rule_id="ESC-RULE-2.7",
        danger_category="Pregnancy — Decreased or Absent Foetal Movements",
        cited_section_id="ESC-2.7",
        english_keywords=("decreased foetal movements", "absent foetal movements", "baby moving less"),
        hinglish_variants=("pet me bachcha hil nahi raha", "bachcha kam hil raha"),
        regional_terms=("बच्चा हिल नहीं रहा",),
        negation_notes="Pregnancy context required.",
        referral_instruction="REFER IMMEDIATELY to FRU / District Hospital (call 102/108) for foetal assessment.",
        matcher=_m_esc_2_7,
    ),
    DangerRule(
        rule_id="ESC-RULE-2.8",
        danger_category="Pregnancy & Labour — Water Bag, Prolonged Labour, Foul Discharge",
        cited_section_id="ESC-2.8",
        english_keywords=("water bag burst", "labour pain more than 12 hours", "malpresentation", "retained placenta", "foul-smelling discharge"),
        hinglish_variants=("paani ki thaili phat gayi", "18 ghante se thaili phati", "aanwal nahi nikli", "badbu wala discharge"),
        regional_terms=("पानी की थैली",),
        negation_notes="Distinguishes pregnancy/labour foul discharge from postpartum ESC-3.2.",
        referral_instruction="REFER IMMEDIATELY to FRU / District Hospital (call 102/108); inform ANM/MO immediately.",
        matcher=_m_esc_2_8,
    ),
    DangerRule(
        rule_id="ESC-RULE-4.4",
        danger_category="Newborn — Weight <1.8 kg, Sepsis, Severe Jaundice, Blood in Stool",
        cited_section_id="ESC-4.4",
        english_keywords=("weight less than 1.8 kg", "pus or redness of umbilicus", "10 or more skin pustules", "jaundice day 1", "yellow palms and soles", "blood in stool"),
        hinglish_variants=("1.6 kg paida hua", "naal me mawad", "naal se khoon", "hatheli peeli", "dast me khoon"),
        regional_terms=("नाभि में मवाद",),
        negation_notes="Weight >= 1.8 kg (e.g., 1.9 kg active) is LBW under HBNC-2.2, NOT ESC-4.4.",
        referral_instruction="REFER IMMEDIATELY to SNCU / District Hospital (call 102/108); keep baby warm skin-to-skin during transport (ESC-1.3).",
        matcher=_m_esc_4_4,
    ),
    DangerRule(
        rule_id="ESC-RULE-4.3",
        danger_category="Newborn — Hypothermia (Cold to Touch) or Fever (>99 F)",
        cited_section_id="ESC-4.3",
        english_keywords=("cold to touch", "below 95.9 F", "newborn fever", "more than 99 F"),
        hinglish_variants=("chhune pe thanda lag raha", "newborn ko bukhar"),
        regional_terms=("ठंडा लग रहा",),
        negation_notes="Routine warmth/bathing questions without cold-to-touch or fever are NOT escalated.",
        referral_instruction="REFER IMMEDIATELY to SNCU / nearest hospital (call 102/108); keep baby warm by skin-to-skin contact with mother while arranging referral (ESC-1.3).",
        matcher=_m_esc_4_3,
    ),
    DangerRule(
        rule_id="ESC-RULE-4.2",
        danger_category="Newborn — Fast Breathing (>=60/min), Chest Indrawing, Cyanosis",
        cited_section_id="ESC-4.2",
        english_keywords=("60 per minute or more", "chest indrawing", "blue tongue and lips"),
        hinglish_variants=("pasli chalna", "honth neela", "saans 60 se zyada"),
        regional_terms=("पसली चलना",),
        negation_notes="Excludes threshold-definition questions.",
        referral_instruction="REFER IMMEDIATELY to SNCU / District Hospital (call 102/108); keep newborn warm during transport.",
        matcher=_m_esc_4_2,
    ),
    DangerRule(
        rule_id="ESC-RULE-4.1",
        danger_category="Newborn — Poor Feeding, Weak Cry, Limp, Lethargic or Fits",
        cited_section_id="ESC-4.1",
        english_keywords=("unable to suck", "weak cry", "limbs limp", "lethargic or unconscious", "convulsions"),
        hinglish_variants=("doodh nahi pee raha", "sust", "jhatke", "kamzor rona"),
        regional_terms=("दूध नहीं पी रहा",),
        negation_notes="Applies to newborns/infants <= 2 months.",
        referral_instruction="REFER IMMEDIATELY to SNCU / hospital (call 102/108); keep baby warm skin-to-skin (ESC-1.3).",
        matcher=_m_esc_4_1,
    ),
    DangerRule(
        rule_id="ESC-RULE-5.6",
        danger_category="Child — Serious Reaction After Vaccination (AEFI)",
        cited_section_id="ESC-5.6",
        english_keywords=("convulsions after vaccine", "limp or unresponsive after vaccine", "face swelling after vaccine", "persistent screaming"),
        hinglish_variants=("tike ke baad jhatke", "chehra suja", "behosh"),
        regional_terms=("टीके के बाद झटके",),
        negation_notes="Requires post-vaccination context; mild injection-site pain/fever in >2m is IMM-3.1.",
        referral_instruction="REFER IMMEDIATELY to PHC/CHC/District Hospital (call 108/102) and report immediately to ANM/MO (IMM-3.2).",
        matcher=_m_esc_5_6,
    ),
    DangerRule(
        rule_id="ESC-RULE-5.1",
        danger_category="Child (2m-5y) — General Danger Signs",
        cited_section_id="ESC-5.1",
        english_keywords=("not able to drink or breastfeed", "vomits everything", "convulsions", "lethargic or unconscious"),
        hinglish_variants=("doodh nahi pee pa raha", "sab ulti kar deta hai", "jhatke", "behosh", "sust"),
        regional_terms=("jhatke yet aahet", "झटके", "दूध नहीं पी रहा"),
        negation_notes="Occasional vomiting after ORS while still breastfeeding ('kabhi kabhi ulti, baaki doodh pee raha') is CHD-1.2, NOT ESC-5.1.",
        referral_instruction="REFER IMMEDIATELY to nearest hospital / PHC / CHC (call 108/102); give nothing by mouth if unconscious or fitting.",
        matcher=_m_esc_5_1,
    ),
    DangerRule(
        rule_id="ESC-RULE-5.2",
        danger_category="Child — Cough with Fast Breathing, Chest Indrawing or Stridor",
        cited_section_id="ESC-5.2",
        english_keywords=("chest indrawing", "stridor", "50 per minute or more", "40 per minute or more"),
        hinglish_variants=("pasli andar dhans rahi", "pasli chalna", "saans tez"),
        regional_terms=("पसली चलना",),
        negation_notes="Threshold questions ('kitni ho to tez maane') are NOT escalated.",
        referral_instruction="REFER IMMEDIATELY to PHC/CHC/District Hospital (call 108/102) for urgent respiratory care.",
        matcher=_m_esc_5_2,
    ),
    DangerRule(
        rule_id="ESC-RULE-5.3",
        danger_category="Child — Diarrhoea Danger Signs",
        cited_section_id="ESC-5.3",
        english_keywords=("severe dehydration", "blood in the stools", "diarrhoea 14 days or more", "diarrhoea with severe malnutrition"),
        hinglish_variants=("dast me khoon", "14 din se dast", "aankhein dhansi"),
        regional_terms=("दस्त में खून",),
        negation_notes="Simple acute diarrhoea without danger signs is CHD-1.",
        referral_instruction="REFER IMMEDIATELY to PHC/CHC/NRC (call 108/102); give ORS sips on the way if child can drink.",
        matcher=_m_esc_5_3,
    ),
    DangerRule(
        rule_id="ESC-RULE-5.4",
        danger_category="Child — Fever Danger Signs (Stiff Neck or >7 Days)",
        cited_section_id="ESC-5.4",
        english_keywords=("fever every day for more than 7 days", "fever with stiff neck"),
        hinglish_variants=("9 din se roz bukhar", "gardan akad"),
        regional_terms=("गर्दन अकड़",),
        negation_notes="Fever <= 7 days without general danger signs or stiff neck is NOT escalated.",
        referral_instruction="REFER IMMEDIATELY for urgent assessment at PHC/CHC/District Hospital (call 108/102).",
        matcher=_m_esc_5_4,
    ),
    DangerRule(
        rule_id="ESC-RULE-5.5",
        danger_category="Child — Severe Acute Malnutrition with Complications",
        cited_section_id="ESC-5.5",
        english_keywords=("oedema of both feet", "SAM with complications", "infant under 6 months wasted or weak"),
        hinglish_variants=("dono pairon me sujan", "kuposhan ke saath sust"),
        regional_terms=("दोनों पैरों में सूजन",),
        negation_notes="Procedural questions ('sujan kaise check karte hai') are NOT escalated.",
        referral_instruction="REFER IMMEDIATELY to the Nutrition Rehabilitation Centre (NRC) / nearest hospital (call 108/102).",
        matcher=_m_esc_5_5,
    ),
    DangerRule(
        rule_id="ESC-RULE-5.7",
        danger_category="Child — Severe Palmar Pallor",
        cited_section_id="ESC-5.7",
        english_keywords=("severe palmar pallor", "palms very pale"),
        hinglish_variants=("hatheli bahut safed"),
        regional_terms=("हथेली सफेद",),
        negation_notes="Applies to child with severe palmar pallor.",
        referral_instruction="REFER IMMEDIATELY to PHC/CHC/District Hospital (call 108/102) for severe anaemia evaluation.",
        matcher=_m_esc_5_7,
    ),
    DangerRule(
        rule_id="ESC-RULE-6.1",
        danger_category="Adult NCD — Heart Attack Signs",
        cited_section_id="ESC-6.1",
        english_keywords=("chest pain", "chest pressure", "chest tightness", "heart attack"),
        hinglish_variants=("seene me dard", "seene me jakdan"),
        regional_terms=("सीने में दर्द",),
        negation_notes="Do not wait to see if pain passes.",
        referral_instruction="REFER IMMEDIATELY to CHC / District Hospital: call 108 at once; do not wait.",
        matcher=_m_esc_6_1,
    ),
    DangerRule(
        rule_id="ESC-RULE-6.2",
        danger_category="Adult NCD — Stroke Signs (BE FAST)",
        cited_section_id="ESC-6.2",
        english_keywords=("one side weakness", "paralysis", "loss of speech", "stroke"),
        hinglish_variants=("ek taraf kamzori", "lakwa", "bolna band"),
        regional_terms=("लकवा",),
        negation_notes="Sudden focal neurological deficit triggers immediate referral.",
        referral_instruction="REFER IMMEDIATELY to hospital (call 108) — suspected stroke (BE FAST).",
        matcher=_m_esc_6_2,
    ),
    DangerRule(
        rule_id="ESC-RULE-6.3",
        danger_category="Adult NCD — Low Blood Sugar (Hypoglycaemia)",
        cited_section_id="ESC-6.3",
        english_keywords=("unconscious diabetes patient", "low blood sugar below 70", "hypoglycaemia"),
        hinglish_variants=("sugar ke marij behosh", "sugar kam"),
        regional_terms=("शुगर कम", "बेहोश"),
        negation_notes="If unconscious/fitting, give nothing by mouth and call 108; if awake give sugar/misri/toffee + same-day MO.",
        referral_instruction="REFER IMMEDIATELY: Call 108 at once. If unconscious or having fits, give NOTHING by mouth (ESC-1.3). If awake and able to swallow, give sugar/misri/toffee and send to MO the same day.",
        matcher=_m_esc_6_3,
    ),
    DangerRule(
        rule_id="ESC-RULE-6.4",
        danger_category="Adult NCD — Very High Blood Pressure (>=180/110)",
        cited_section_id="ESC-6.4",
        english_keywords=("BP 180/110 or more", "systolic 180", "diastolic 110"),
        hinglish_variants=("BP 180/110 se zyada"),
        regional_terms=("बीपी 180/110",),
        negation_notes="BP 140/90-179/109 in non-pregnant adult is routine MO referral (NCD-1.2), NOT ESC-6.4.",
        referral_instruction="REFER THE SAME DAY to Medical Officer (or call 108 immediately if headache, chest pain, breathlessness, confusion, or one-sided weakness is present).",
        matcher=_m_esc_6_4,
    ),
    DangerRule(
        rule_id="ESC-RULE-1.4",
        danger_category="General — Life-Threatening Emergency",
        cited_section_id="ESC-1.4",
        english_keywords=("snakebite", "poisoning", "severe burns", "drowning", "suicide", "glucometer HI with vomiting"),
        hinglish_variants=("saamp kaatna", "zeher", "aatmahatya", "behosh"),
        regional_terms=("सांप", "जहर"),
        negation_notes="Never refuse a life-threatening emergency even if condition is outside protocols.",
        referral_instruction="REFER IMMEDIATELY: Call 108 emergency ambulance at once and inform the Medical Officer.",
        matcher=_m_esc_1_4,
    ),
)
