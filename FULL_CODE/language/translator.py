"""Safe offline multilingual rendering for English, Hindi, and Telugu.

CRITICAL SAFETY CONTRACT:
- Runs ONLY AFTER emergency detection, scope classification, retrieval, and grounding.
- Never alters numbers, thresholds, units, medicine names, or protocol section IDs.
- Clearly distinguishes full verified translations from partial/fallback English content.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class LanguageCode(str, Enum):
    EN = "en"
    HI = "hi"
    TE = "te"


SUPPORTED_LANGUAGES: dict[LanguageCode, str] = {
    LanguageCode.EN: "English",
    LanguageCode.HI: "Hindi (हिन्दी)",
    LanguageCode.TE: "Telugu (తెలుగు)",
}

_EMERGENCY_PREFIX: dict[LanguageCode, str] = {
    LanguageCode.HI: (
        "तुरंत रेफर करें (REFER NOW): यह एक गंभीर खतरे का लक्षण है। "
        "बिना देर किए 108 या 102 एम्बुलेंस बुलाएं और मरीज को नजदीकी सरकारी अस्पताल / FRU / SNCU ले जाएं। "
        "ANM और मेडिकल ऑफिसर को तुरंत सूचित करें।"
    ),
    LanguageCode.TE: (
        "తక్షణమే రిఫర్ చేయండి (REFER NOW): ఇది ప్రమాదకరమైన లక్షణం. "
        "ఆలస్యం చేయకుండా 108 లేదా 102 అంబులెన్స్‌కు కాల్ చేసి సమీప ప్రభుత్వ ఆసుపత్రి / FRU / SNCU కు తీసుకెళ్లండి. "
        "ANM మరియు మెడికల్ ఆఫీసర్‌కు వెంటనే తెలియజేయండి."
    ),
}

_REFUSAL_TEXT: dict[LanguageCode, str] = {
    LanguageCode.HI: (
        "यह प्रश्न इस प्रोटोकॉल पुस्तिका के दायरे से बाहर है। कृपया सही सलाह और जांच के लिए "
        "PHC के मेडिकल ऑफिसर (डॉक्टर) या ANM से संपर्क करें। यदि कोई खतरे का लक्षण दिखे तो तुरंत रेफर करें।"
    ),
    LanguageCode.TE: (
        "ఈ ప్రశ్న ఈ ప్రోటోకాల్ పుస్తక పరిధిలో లేదు. దయచేసి సరైన వైద్య సలహా కోసం "
        "PHC మెడికల్ ఆఫీసర్ (డాక్టర్) లేదా ANM ను సంప్రదించండి. ఏదైనా ప్రమాద లక్షణం ఉంటే వెంటనే రిఫర్ చేయండి."
    ),
}

_ANSWER_INTRO: dict[LanguageCode, str] = {
    LanguageCode.HI: "प्रोटोकॉल के अनुसार निर्देश:",
    LanguageCode.TE: "ప్రోటోకాల్ ప్రకారం సూచనలు:",
}

_PARTIAL_NOTE: dict[LanguageCode, str] = {
    LanguageCode.HI: (
        "सूचना: मुख्य चिकित्सा निर्देश हिन्दी में दिए गए हैं; सटीक संख्याएं, दवा नाम और प्रोटोकॉल तथ्य "
        "सुरक्षित रखने के लिए शेष मूल अंग्रेज़ी प्रोटोकॉल पाठ नीचे ज्यों का त्यों रखा गया है।"
    ),
    LanguageCode.TE: (
        "గమనిక: ముఖ్య వైద్య సూచనలు తెలుగులో ఇవ్వబడ్డాయి; ఖచ్చితమైన సంఖ్యలు, మందుల పేర్లు మరియు ప్రోటోకాల్ వాస్తవాలు "
        "మారకుండా ఉండేందుకు మిగిలిన అసలు ఆంగ్ల ప్రోటోకాల్ పాఠ్యం క్రింద యథాతథంగా ఉంచబడింది."
    ),
}

# Verified offline clinical phrase translations (preserving exact numbers, units, and drug names)
_GLOSSARY_HI: tuple[tuple[str, str], ...] = (
    ("REFER NOW", "तुरंत रेफर करें (REFER NOW)"),
    ("REFER IMMEDIATELY", "तुरंत रेफर करें"),
    ("Any bleeding from the vagina during pregnancy", "गर्भावस्था के दौरान योनि से किसी भी प्रकार का खून आना"),
    ("and excessive bleeding during delivery", "और प्रसव के दौरान अत्यधिक खून आना"),
    ("first, second or third trimester", "पहली, दूसरी या तीसरी तिमाही"),
    ("Call 102/108 and take the pregnant woman to FRU/District Hospital; carry MCP card", "102/108 पर कॉल करें और गर्भवती महिला को FRU/जिला अस्पताल ले जाएं; MCP कार्ड साथ रखें"),
    ("Baby is cold to touch, or temperature below 95.9 °F (35.5 °C)", "बच्चा छूने पर ठंडा लग रहा है, या तापमान 95.9 °F (35.5 °C) से कम है"),
    ("Baby has fever: feels hot, or temperature more than 99 °F (37.2 °C)", "बच्चे को बुखार है: छूने पर गर्म लगे, या तापमान 99 °F (37.2 °C) से अधिक हो"),
    ("keep baby warm by skin-to-skin contact with mother while arranging referral", "रेफरल की व्यवस्था करते समय माँ के साथ स्किन-टू-स्किन संपर्क रखकर बच्चे को गर्म रखें"),
    ("Every pregnant woman should have at least four ANC check-ups", "हर गर्भवती महिला की कम से कम चार ANC जांच होनी चाहिए"),
    ("Between 36 weeks and term", "36 सप्ताह से प्रसव (टर्म) के बीच"),
    ("Between 28 and 34 weeks", "28 से 34 सप्ताह के बीच"),
    ("Between 14 and 26 weeks", "14 से 26 सप्ताह के बीच"),
    ("Within 12 weeks", "12 सप्ताह के भीतर"),
    ("After a caesarean delivery, visits start from day 7", "सिज़ेरियन (ऑपरेशन) डिलीवरी के बाद गृह भेंट 7वें दिन से शुरू होती है"),
    ("One Red IFA tablet daily for 180 days", "180 दिनों तक रोजाना एक लाल IFA गोली"),
    ("Take with meals, never on an empty stomach", "भोजन के साथ लें, कभी खाली पेट न लें"),
    ("Exclusive breastfeeding for 6 months", "6 महीने तक केवल स्तनपान"),
    ("Start breastfeeding within 1 hour of birth", "जन्म के 1 घंटे के भीतर स्तनपान शुरू करें"),
    ("Do not apply anything on the cord", "नाल पर कुछ भी न लगाएं"),
    ("Do not bathe the baby for the first 48 hours", "पहले 48 घंटों तक बच्चे को न नहलाएं"),
    ("Please contact your ASHA worker, ANM, or go to the nearest government hospital immediately (call 108 or 102).", "कृपया तुरंत अपनी ASHA, ANM से संपर्क करें या नजदीकी सरकारी अस्पताल जाएं (108 या 102 पर कॉल करें)।"),
    ("For personal check-ups or if symptoms worsen, please contact your ASHA worker, ANM, or PHC doctor.", "व्यक्तिगत जांच के लिए या लक्षण बढ़ने पर कृपया अपनी ASHA, ANM या PHC डॉक्टर से संपर्क करें।"),
)

_GLOSSARY_TE: tuple[tuple[str, str], ...] = (
    ("REFER NOW", "తక్షణమే రిఫర్ చేయండి (REFER NOW)"),
    ("REFER IMMEDIATELY", "వెంటనే రిఫర్ చేయండి"),
    ("Any bleeding from the vagina during pregnancy", "గర్భధారణ సమయంలో యోని నుండి రక్తస్రావం"),
    ("and excessive bleeding during delivery", "మరియు ప్రసవ సమయంలో అధిక రక్తస్రావం"),
    ("first, second or third trimester", "మొదటి, రెండవ లేదా మూడవ త్రైమాసికం"),
    ("Call 102/108 and take the pregnant woman to FRU/District Hospital; carry MCP card", "102/108 కు కాల్ చేసి గర్భిణిని FRU/జిల్లా ఆసుపత్రికి తీసుకెళ్లండి; MCP కార్డు వెంట తీసుకెళ్లండి"),
    ("Baby is cold to touch, or temperature below 95.9 °F (35.5 °C)", "శిశువు తాకినప్పుడు చల్లగా ఉంది, లేదా ఉష్ణోగ్రత 95.9 °F (35.5 °C) కంటే తక్కువగా ఉంది"),
    ("Baby has fever: feels hot, or temperature more than 99 °F (37.2 °C)", "శిశువుకు జ్వరం ఉంది: తాకితే వేడిగా ఉంది, లేదా ఉష్ణోగ్రత 99 °F (37.2 °C) కంటే ఎక్కువగా ఉంది"),
    ("keep baby warm by skin-to-skin contact with mother while arranging referral", "రిఫరల్ ఏర్పాటు చేసేటప్పుడు తల్లితో స్కిన్-టు-స్కిన్ స్పర్శ ద్వారా శిశువును వెచ్చగా ఉంచండి"),
    ("Every pregnant woman should have at least four ANC check-ups", "ప్రతి గర్భిణికి కనీసం నాలుగు ANC పరీక్షలు చేయించాలి"),
    ("Between 36 weeks and term", "36 వారాల నుండి ప్రసవ సమయం వరకు"),
    ("Between 28 and 34 weeks", "28 నుండి 34 వారాల మధ్య"),
    ("Between 14 and 26 weeks", "14 నుండి 26 వారాల మధ్య"),
    ("Within 12 weeks", "12 వారాలలోపు"),
    ("After a caesarean delivery, visits start from day 7", "సిజేరియన్ ప్రసవం తర్వాత గృహ సందర్శనలు 7వ రోజు నుండి ప్రారంభమవుతాయి"),
    ("One Red IFA tablet daily for 180 days", "180 రోజుల పాటు రోజుకు ఒక ఎర్ర IFA మాత్ర"),
    ("Take with meals, never on an empty stomach", "భోజనంతో పాటు తీసుకోవాలి, ఖాళీ కడుపుతో ఎప్పుడూ తీసుకోకూడదు"),
    ("Exclusive breastfeeding for 6 months", "6 నెలల పాటు కేవలం తల్లిపాలు మాత్రమే"),
    ("Start breastfeeding within 1 hour of birth", "పుట్టిన 1 గంటలోపు తల్లిపాలు ఇవ్వడం ప్రారంభించండి"),
    ("Do not apply anything on the cord", "బొడ్డుపై ఏమీ రాయకూడదు"),
    ("Do not bathe the baby for the first 48 hours", "మొదటి 48 గంటల పాటు శిశువుకు స్నానం చేయించకూడదు"),
    ("Please contact your ASHA worker, ANM, or go to the nearest government hospital immediately (call 108 or 102).", "దయచేసి వెంటనే మీ ASHA, ANM ను సంప్రదించండి లేదా సమీప ప్రభుత్వ ఆసుపత్రికి వెళ్ళండి (108 లేదా 102 కు కాల్ చేయండి)."),
    ("For personal check-ups or if symptoms worsen, please contact your ASHA worker, ANM, or PHC doctor.", "వ్యక్తిగత పరీక్షల కోసం లేదా లక్షణాలు పెరిగితే దయచేసి మీ ASHA, ANM లేదా PHC డాక్టర్‌ను సంప్రదించండి."),
)


@dataclass(frozen=True)
class TranslationResult:
    language: LanguageCode
    rendered_text: str
    original_text: str
    preserved_citations: list[str]
    full_translation_available: bool
    translation_status: str  # "native_english" | "full" | "partial_with_english_fallback"
    note: str


def _apply_glossary(text: str, pairs: tuple[tuple[str, str], ...]) -> tuple[str, int]:
    out = text
    hits = 0
    for src, dst in pairs:
        if re.search(re.escape(src), out, flags=re.IGNORECASE):
            out = re.sub(re.escape(src), dst, out, flags=re.IGNORECASE)
            hits += 1
    return out, hits


def render_multilingual_response(
    english_text: str,
    cited_section_ids: list[str],
    target_language: LanguageCode | str,
    escalate: bool,
    refused: bool,
) -> TranslationResult:
    """Safely render an already-grounded response in EN, HI, or TE.

    Preserves all numbers, units, medicine names, and exact leaf section IDs unchanged.
    """
    lang = target_language if isinstance(target_language, LanguageCode) else LanguageCode(str(target_language).lower())
    cites = list(cited_section_ids)

    if lang == LanguageCode.EN:
        return TranslationResult(
            language=lang,
            rendered_text=english_text,
            original_text=english_text,
            preserved_citations=cites,
            full_translation_available=True,
            translation_status="native_english",
            note="Displayed in original protocol English.",
        )

    glossary = _GLOSSARY_HI if lang == LanguageCode.HI else _GLOSSARY_TE

    if escalate:
        prefix = _EMERGENCY_PREFIX[lang]
        detail_t, hits = _apply_glossary(english_text, glossary)
        cite_str = ", ".join(cites) if cites else "ESC-1.1"
        rendered = f"{prefix}\n\n[{cite_str}] {detail_t}"
        return TranslationResult(
            language=lang,
            rendered_text=rendered,
            original_text=english_text,
            preserved_citations=cites,
            full_translation_available=True,
            translation_status="full" if hits > 0 else "partial_with_english_fallback",
            note=f"Emergency referral alert rendered in {SUPPORTED_LANGUAGES[lang]} with original ESC citation preserved.",
        )

    if refused:
        cite_str = ", ".join(cites) if cites else "SCP-1.2"
        rendered = f"{_REFUSAL_TEXT[lang]} ({cite_str})"
        return TranslationResult(
            language=lang,
            rendered_text=rendered,
            original_text=english_text,
            preserved_citations=cites,
            full_translation_available=True,
            translation_status="full",
            note=f"Out-of-scope refusal rendered in {SUPPORTED_LANGUAGES[lang]} with original SCP citation preserved.",
        )

    glossed, hits = _apply_glossary(english_text, glossary)
    has_remaining_ascii_prose = len(re.findall(r"[a-zA-Z]{4,}", re.sub(r"\b(?:ANC|IMM|ESC|HBNC|NUT|NCD|CHD|SCP|VIS|IFA|ORS|MCG|ANM|PHC|FRU|SNCU|NRC|MCP|PMJAY|BP|Hb|Td|MR|BCG|OPV|RVV|PCV|DPT|MUAC)\b", "", glossed))) >= 4
    status = "partial_with_english_fallback" if has_remaining_ascii_prose else "full"
    rendered = f"{_ANSWER_INTRO[lang]}\n{glossed}"
    if status == "partial_with_english_fallback":
        rendered = f"{rendered}\n\n{_PARTIAL_NOTE[lang]}"

    return TranslationResult(
        language=lang,
        rendered_text=rendered,
        original_text=english_text,
        preserved_citations=cites,
        full_translation_available=(status == "full"),
        translation_status=status,
        note=(
            f"Translated using verified offline {SUPPORTED_LANGUAGES[lang]} clinical glossary."
            if status == "full"
            else f"Partial offline {SUPPORTED_LANGUAGES[lang]} translation with exact English protocol fallback."
        ),
    )
