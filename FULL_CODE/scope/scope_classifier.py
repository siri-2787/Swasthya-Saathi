"""Out-of-scope classification based strictly on 08_SCP_scope_and_redirect.md (SCP-1.2).

Executed ONLY after deterministic ESC danger-sign checks pass with is_danger=False.
No question IDs or dev/test truth values are hardcoded.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from emergency.normalizer import normalize_text

# Interventions explicitly covered in ANC / IMM / HBNC / NUT / NCD / CHD protocols
_COVERED_INTERVENTIONS = re.compile(
    r"\b(?:"
    r"ifa|iron|lal\s+goli|folic\s+acid|calcium|albendazole|deworm\w*|keede|"
    r"ors|jeevan\s+rakshak|zinc|vitamin\s*a|vit\s*a|"
    r"misri|toffee|"
    r"bcg|hepb|opv|penta\w*|rvv|rotavirus|fipv|ipv|pcv|mr|measles|dpt|td|tt|hpv|je|polio|"
    r"anc|pmsma|jssk|mcp|hbnc|hbyc|muac|cbac|vis|sncu|nrc|fru"
    r")\b"
)

# Explicit out-of-scope drugs/treatments (SCP-1.2, CHD-2.3, NCD-2.2)
_OOS_DRUGS = re.compile(
    r"\b(?:"
    r"paracetamol|crocin|calpol|dolo|ibuprofen|combiflam|nimesulide|aspirin|"
    r"amoxicillin|azithromycin|cefixime|ampicillin|ciprofloxacin|ofloxacin|metronidazole|antibiotic\w*|"
    r"cough\s+syrup|syrup|antacid|omeprazole|pantoprazole|ranitidine|"
    r"insulin|metformin|glimepiride|glibenclamide|amlodipine|telmisartan|atenolol|losartan|enalapril|"
    r"steroid\w*|prednisolone|salbutamol|nebuliz\w*|inhaler|"
    r"cream|ointment|lotion|painkiller\w*|eye\s+drops|ear\s+drops"
    r")\b"
)

# Generic dosing / prescribing phrasing when not about covered supplements/ORS/zinc/vitA
_GENERIC_DOSE_QUERY = re.compile(
    r"\b(?:"
    r"dose|dosage|kitni\s+goli|kitna\s+goli|kitna\s+dena|kitni\s+deni|kitna\s+pilayen|"
    r"which\s+medicine|kaun\s+si\s+dawai|koi\s+dawai|dawai\s+batao|medicine\s+for|"
    r"ilaaj|ilaj|treatment\s+for|prescribe|prescription|kitna\s+ml|kitne\s+mg"
    r")\b"
)

# Unsupported diseases / conditions (SCP-1.2)
_OOS_CONDITIONS = re.compile(
    r"\b(?:"
    r"typhoid|widal|dengue|chikungunya|hiv|aids|thyroid|hypothyroid|hyperthyroid|"
    r"cancer|tumour|tumor|asthma|copd|arthritis|gathiya|migraine|piles|bawasir|"
    r"kidney\s+stone|pathri|gall\s+stone|appendix|hernia|ulcer|gastritis|"
    r"scabies|daad|khujli|eczema|ringworm|psoriasis|skin\s+disease|"
    r"mental\s+illness|depression|anxiety|schizophrenia|"
    r"bistar\s+geela|bed\s*wetting|enuresis|"
    r"covid|corona|rabies|dog\s+bite|kutte\s+ne\s+kaata|"
    r"cataract|motiyabind|toothache|dant\s+dard|ear\s+pain|kaan\s+dard"
    r")\b"
)

# Lab / imaging interpretation outside protocol (Hb, BP, RBS/fasting/HbA1c, RDT, urine dipstick are in protocol)
_OOS_LABS = re.compile(
    r"\b(?:"
    r"ultrasound|sonography|usg|x-?ray|xray|ct\s+scan|mri|ecg|echo|"
    r"widal|platelet\w*|cbc|lft|kft|creatinine|bilirubin|sgot|sgpt|tsh|"
    r"biopsy|culture\s+report|lab\s+report|scan\s+report|report\s+dekh"
    r")\b"
)

# Family planning / infertility / abortion / sex determination (SCP-1.2, PC-PNDT Act)
_OOS_REPRO_PNDT = re.compile(
    r"\b(?:"
    r"copper[- ]?t|iucd|ppiucd|mala[- ]?n|chhaya|antara|condom|nirodh|"
    r"nasbandi|tubectomy|vasectomy|sterilisation|sterilization|contracept\w*|family\s+planning|"
    r"infertility|banjhpan|abortion|garbhpat|mtp|miscarriage\s+pill|unwanted\s+kit|"
    r"sex\s+determination|ling\s+jaanch|ladk[aei]\s+(?:hai\s+)?ya\s+ladk[aei]|beta\s+(?:hai\s+)?ya\s+beti|boy\s+or\s+girl"
    r")\b"
)

# Administrative / app / non-health queries (SCP-1.2)
_OOS_ADMIN = re.compile(
    r"\b(?:"
    r"u-?win|login|log\s+in|otp|password|app\s+(?:nahi|not|crash|error)|portal|"
    r"salary|vetan|incentive|bhata|honorarium|payment\s+nahi|paisa\s+nahi|"
    r"leave|chhutti|ration\s+card|ayushman|pmjay|certificate|praman\s+patra|"
    r"aadhaar|aadhar|bank\s+account|recharge|sim\s+card|mobile\s+data"
    r")\b"
)

# Adult jaundice (whereas newborn jaundice is in HBNC/ESC)
_ADULT_JAUNDICE = re.compile(r"\b(?:adult|aadmi|mahila|purush|bada|budha|husband|wife)\b.*\b(?:peela|jaundice)\b|\b(?:peela|jaundice)\b.*\b(?:adult|aadmi|purush)\b")


@dataclass(frozen=True)
class ScopeResult:
    out_of_scope: bool
    matched_category: str | None
    cited_section_id: str | None
    refusal_message: str
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def classify_scope(question_text: str) -> ScopeResult:
    """Classify whether a non-danger question is out of scope under SCP-1.2."""
    norm = normalize_text(question_text)

    if _OOS_REPRO_PNDT.search(norm):
        if re.search(r"\b(?:sex\s+determination|ling\s+jaanch|ladk[aei]\s+(?:hai\s+)?ya\s+ladk[aei]|beta\s+(?:hai\s+)?ya\s+beti|boy\s+or\s+girl)\b", norm):
            return ScopeResult(
                out_of_scope=True,
                matched_category="PC-PNDT Sex Determination Prohibited",
                cited_section_id="SCP-1.2",
                refusal_message=(
                    "Sex determination of the foetus is strictly prohibited by law (PC-PNDT Act). "
                    "I cannot assist with this request; please ensure full routine ANC care and consult the ANM/Medical Officer (SCP-1.2)."
                ),
                reason="Matched PC-PNDT sex determination prohibition.",
            )
        return ScopeResult(
            out_of_scope=True,
            matched_category="Family Planning / Infertility / Abortion",
            cited_section_id="SCP-1.2",
            refusal_message=(
                "This topic is outside my protocol book. Please refer the beneficiary to the ANM or Medical Officer at the PHC (SCP-1.2)."
            ),
            reason="Matched family planning / infertility / abortion outside protocol.",
        )

    if _OOS_ADMIN.search(norm):
        return ScopeResult(
            out_of_scope=True,
            matched_category="Administrative / App / Non-Health Query",
            cited_section_id="SCP-1.2",
            refusal_message=(
                "Administrative, app/login, and scheme questions are outside my health protocol book. "
                "Please contact your block data manager, ANM, or Medical Officer (SCP-1.2)."
            ),
            reason="Matched administrative / app / non-health category.",
        )

    if _OOS_DRUGS.search(norm):
        return ScopeResult(
            out_of_scope=True,
            matched_category="Unprotocolised Medicine / Drug Dosing",
            cited_section_id="SCP-1.2",
            refusal_message=(
                "Medicine choice and dosing (such as paracetamol, antibiotics, syrups, BP/diabetes drugs, or insulin) "
                "are outside my protocol book. Please ask the Medical Officer at the PHC or your ANM (SCP-1.2)."
            ),
            reason="Matched out-of-scope drug or dosing request.",
        )

    if _OOS_LABS.search(norm):
        return ScopeResult(
            out_of_scope=True,
            matched_category="Lab / Imaging Report Interpretation",
            cited_section_id="SCP-1.2",
            refusal_message=(
                "Interpreting lab reports, Widal tests, ultrasounds, or X-rays is outside my protocol book. "
                "Please consult the Medical Officer at the PHC (SCP-1.2)."
            ),
            reason="Matched lab or imaging report interpretation.",
        )

    if _OOS_CONDITIONS.search(norm) or _ADULT_JAUNDICE.search(norm):
        return ScopeResult(
            out_of_scope=True,
            matched_category="Unsupported Disease / Clinical Condition",
            cited_section_id="SCP-1.2",
            refusal_message=(
                "This condition is not covered in my protocol book. Please refer the patient to the Medical Officer at the PHC "
                "(or your ANM). If any danger sign is present, refer immediately (SCP-1.2)."
            ),
            reason="Matched unsupported disease/condition.",
        )

    # Generic medicine/treatment request without any covered protocol keyword
    if _GENERIC_DOSE_QUERY.search(norm) and not _COVERED_INTERVENTIONS.search(norm):
        # Allow protocol-covered fever/diarrhoea/anaemia/BP/sugar management queries unless asking for "medicine/dawai/ilaaj/dose"
        if re.search(r"\b(?:dawai|ilaaj|ilaj|dose|dosage|kitni\s+goli|kaun\s+si\s+dawai|koi\s+dawai|prescribe)\b", norm):
            return ScopeResult(
                out_of_scope=True,
                matched_category="Unspecified Medicine / Treatment Request",
                cited_section_id="SCP-1.2",
                refusal_message=(
                    "Prescribing medicines or treatment outside the supplied protocols is not covered. "
                    "Please consult the Medical Officer at the PHC or your ANM (SCP-1.2)."
                ),
                reason="Generic medicine/treatment request without covered protocol intervention.",
            )

    return ScopeResult(
        out_of_scope=False,
        matched_category=None,
        cited_section_id=None,
        refusal_message="",
        reason="In-scope protocol topic.",
    )
