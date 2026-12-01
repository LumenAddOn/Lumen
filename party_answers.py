"""Party mode's check of a typed answer: is what someone typed on their phone the card's answer?

Plain Python (3.9), no Anki, no Qt. party_engine.Game calls grade() for typed questions; tests/test_party_answers.py
holds a corpus of real med-school answers (doses, lab values, eponyms, genes, drug classes) that must pass or
must be refused.

How it reads an answer, in order:
1. Alternatives: "epinephrine/adrenaline", "A or B", "X; Y" (two parts), and brackets as optional parts:
   "Vitamin K (+ PCC)" takes "Vitamin K" and "Vitamin K PCC"; "Myocardial infarction (MI)" also takes "MI".
2. One spelling for things people write many ways: case, accents, Greek letters and their names (and TNF-a for
   TNF-alpha), symbols (<=, >=, ~, +/-, up and down arrows), decimal commas, thousands commas, "x10^9",
   roman numerals after "type", "factor", "class"..., "q8h" and "twice daily", "IV" and "intravenous".
3. Numbers become quantities: a comparator (< and <= are one side, > and >= the other, ~ is optional), a
   value or a range ("7.35-7.45", "7.35 to 7.45", "7.4 +/- 0.05") and a unit. A missing unit is fine
   ("<100" for "<100 g/ml"), a different one isn't ("100 mg" for "100 mcg"), a converted one is ("1 g" for
   "1000 mg"), and so are a rate per minute in other words ("12-20/min" for "12-20 breaths/min") and a
   concentration without its litre ("135-145 mEq" for "135-145 mEq/L"; a rate keeps its time: "3.5 g" is not
   "3.5 g/day"). The comparator's side must match ("<100" is not ">100" and not "100"; "within 4.5 hours" takes
   "4.5 hours" and "<4.5 hours"). Numbers never get typos. A proportion is one number however it is written:
   "1 in 4", "one in four", "1/4", "a quarter", "25%" and "0.25" are all 25%; two fractions as written are one
   only with the same numbers ("3 out of 6" for "Grade 3/6", but a murmur's "1/2" is no "3/6"), and "stage 3/4"
   is stage 3 or 4.
4. The words left are compared as a bag (order doesn't matter): typos within the usual budget, plural and
   singular, synonyms (increased, elevated, high...), abbreviations by initials ("MI", "ACE inhibitor"),
   chemical symbols (Na, K+), extra or missing articles. Extra words that matter (a hedge like "kidney or
   liver") are wrong. A list ("A, B and C") is matched item by item in any order, with partial credit; a bare
   number after a numbered name is another of its kind ("Factors II, VII, IX and X": factor X).
5. A quantity alone is the answer when the words before it only name what it measures: a label ("INR 2-3"), a
   word the question names ("Nephrotic-range proteinuria?" takes ">3.5 g/day" for "Proteinuria >3.5 g/day"), or
   up to two words before a threshold or a range ("<7" for "Hemoglobin <7 g/dL"), or a verb that only says it is
   given ("7 days" for "Treat for 7 days"), but never a direction ("Increased by >50%") or a condition
   ("Hypokalemia (K <3.5)"). Otherwise it is wrong ("500 mg" for "Amoxicillin 500 mg"), or part of a phrase's
   answer ("3 months" for "Anticoagulate for 3 months", see grade).
6. A phrase that gives something the other direction is wrong even with all the answer's words ("decreased
   preload, increased afterload" for "Increased preload and decreased afterload"), and so is a flow or an order
   the other way round ("left to right shunt" for "Right-to-left shunt", "T3 to T4" for "T4 to T3", "RV to LV" for
   "Left ventricle to right ventricle", "bundle of His to AV node", "QRS complex before P wave") or a cause
   turned round ("vomiting due to hypokalemia" for "Hypokalemia due to vomiting"); a flow said not to be ("right
   to left, not left to right") and a test's name ("nose to finger test") are no flows. A relation either way round
   ("linked to", "similar to", "connects A to B") has no order, and "vomiting leading to hypokalemia" is the
   same cause as "Hypokalemia due to vomiting".

grade() returns (credit, matched, total): credit 1.0 is right, 0 < credit < 1 for lists (matched of total items)
and for a phrase's quantity without what it measures (see 5), 0.0 is wrong.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

# ====================================================================== tables
_GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ζ": "zeta", "η": "eta", "θ": "theta",
          "ι": "iota", "κ": "kappa", "λ": "lambda", "μ": "mu", "ν": "nu", "ξ": "xi", "ο": "omicron", "π": "pi", "ρ": "rho",
          "σ": "sigma", "ς": "sigma", "τ": "tau", "υ": "upsilon", "φ": "phi", "ϕ": "phi", "χ": "chi", "ψ": "psi", "ω": "omega"}
GREEK_NAMES = frozenset(_GREEK.values())
# "TNF-a" for TNF-alpha: the Latin letter people type for a Greek one
_GREEK_LATIN = {"alpha": "a", "beta": "b", "gamma": "g", "delta": "d", "epsilon": "e", "kappa": "k", "lambda": "l", "sigma": "s",
                "theta": "t", "omega": "w", "mu": "m", "pi": "p", "rho": "r", "tau": "t", "zeta": "z", "eta": "h", "chi": "x",
                "phi": "f", "psi": "y", "xi": "x", "nu": "n", "iota": "i", "upsilon": "u", "omicron": "o"}
_SUPER = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4", "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "⁻": "-"}
_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
_NUMBER_WORDS.update(thirty="30", forty="40", fifty="50", hundred="100")
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
# a roman numeral after one of these is a number ("type II", "factor VIII", "CN IV", "class I")
_ROMAN_AFTER = frozenset("""type types factor factors class phase stage grade complex nerve nerves cn lead leads collagen
mhc hla group schedule level levels tier degree step part zone ig cranial ventricle heart sound sounds""".split())
# "a" after these is a letter ("vitamin A", "hepatitis A", "group A strep"), not an article
_LETTER_TAKERS = frozenset("""vitamin vit hepatitis hep type group class protein factor complex lipoprotein apolipoprotein apo
influenza flu strep streptococcus streptococci ig immunoglobulin zone band fiber fibre grade phase stage schedule blood
kinase channel receptor site chain toxin subunit region cell cells plan""".split())
# words that never change an answer (typed or not): articles and the like
FILLER = frozenset("the a an of is are its it to in by for on at as".split())
# in a bag of words "and" joins nothing, and a lone "a" left after parse() is a letter ("vitamin a")
_BAG_SKIP = (FILLER - {"a", "an"}) | {"and"}
# the generic tail of an eponym: "Cushing" is enough for "Cushing syndrome" (but "Cushing disease" is not it)
_TAILS = frozenset("disease syndrome sign signs phenomenon law triad reflex test maneuver manoeuvre disorder".split())
# a quantity's label: optional before a number ("pH 7.35-7.45" takes "7.35-7.45", "INR 2-3" takes "2-3"); so are the
# answer's other words before its number when they only name what is measured (see _subject)
_LABELS = frozenset("""ph bp hr rr temp temperature spo2 sao2 pao2 paco2 map level value inr gcs qt qtc ldl hdl hba1c a1c
bmi tsh egfr gfr fev1 fvc hb hgb dose count rate target range duration threshold cutoff""".split())
# words before a quantity that only say when it starts or ends ("After 6 weeks", "From 5 to 10 mg"; "within" before
# a number is a comparator)
_QTY_PREPS = frozenset("after until till during lasting from".split())
# verbs that only say the quantity is given, so they add nothing to it ("Treat for 7 days", "Give 0.5 mg"; not
# "Anticoagulate for 3 months", which says what to give): optional before a quantity, typed or not
_GIVEN = frozenset("""treat treats treated treating treatment treatments therapy give gives given giving take takes taken
continue continued repeat repeated""".split())
# how a dose is given: optional after a dose ("0.3 mg" for "0.3 mg IM"), but a different one is wrong
_ROUTES = frozenset("intravenous iv intravenously intramuscular im intramuscularly subcutaneous sc subq sq subcut oral po orally "
                    "sublingual sl inhaled topical".split())
# letters a vitamin name can be (so "B12" is enough for "vitamin B12")
_VITAMIN = re.compile(r"^(?:a|b|b1|b2|b3|b5|b6|b7|b9|b12|c|d|d2|d3|e|k|k1|k2)$")
# the generic head after a structure's name: "mitral" is enough for "Mitral valve", "vagus" for "Vagus nerve"
_HEADS = frozenset("nerve nerves valve gland glands artery arteries vein veins muscle muscles lobe".split())
# the salt after a drug's name: "protamine" is enough for "Protamine sulfate" (but "sulfate" alone isn't it)
_SALTS = frozenset("""sulfate sulphate hydrochloride hcl phosphate acetate citrate maleate mesylate succinate tartrate
besylate gluconate chloride bromide""".split())
# the metal before a drug's name: "bicarbonate" is enough for "Sodium bicarbonate"
_CATIONS = frozenset("sodium potassium".split())
# names that are also English words, so the word list can't tell they are names ("Graves" for "Graves disease")
_NAME_WORDS = frozenset("graves bell bells still hunter turner down downs potter baker bakers christmas conn".split())
# a vitamin's chemical name and its letter, so "Thiamine (vitamin B1)" takes "vitamin B1" (and "B1") alone
_VITAMIN_NAMES = {"retinol": "a", "thiamine": "b1", "thiamin": "b1", "riboflavin": "b2", "niacin": "b3", "nicotinamide": "b3",
                  "pantothenate": "b5", "pyridoxine": "b6", "pyridoxal": "b6", "biotin": "b7", "folate": "b9", "cobalamin": "b12",
                  "cyanocobalamin": "b12", "hydroxocobalamin": "b12", "ascorbate": "c", "calciferol": "d", "cholecalciferol": "d3",
                  "ergocalciferol": "d2", "tocopherol": "e", "phylloquinone": "k1", "phytonadione": "k1", "menaquinone": "k2",
                  "folic acid": "b9", "ascorbic acid": "c", "pantothenic acid": "b5", "nicotinic acid": "b3"}

# synonyms: every word in a group counts as the group's first word (written for Lumen)
_SYN_GROUPS = (
    "increased increase increases increasing elevated elevation elevate high higher raised raise raises rise rises rising up "
    "upregulated upregulation hyperactive",
    "decreased decrease decreases decreasing reduced reduce reduces reducing reduction low lower lowered down diminished "
    "diminishes diminish fall falls drop drops downregulated downregulation",
    "positive pos",
    "negative neg",
    "without wo",
    "with w",
    "inhibitor inhibitors inhibition inhibits inhibit blocker blockers blocks block blocking antagonist antagonists",
    "sodium na",
    "potassium k",
    "calcium ca",
    "chloride cl",
    "magnesium mg",
    "iron fe",
    "phosphate phosphorus phos po4",
    "bicarbonate bicarb hco3",
    "water h2o",
    "oxygen o2",
    "copper cu",
    "zinc zn",
    "lithium li",
    "vitamin vit",
    "streptococcus strep",
    "staphylococcus staph",
    "hepatitis hep",
    "epinephrine adrenaline",
    "norepinephrine noradrenaline",
    "acetaminophen paracetamol apap",
    "albuterol salbutamol",
    "furosemide frusemide",
    "lidocaine lignocaine",
    "meperidine pethidine",
    "glyburide glibenclamide",
    "cyclosporine ciclosporin cyclosporin",
    "tuberculosis tb",
    "hypertension htn",
    "antibiotic antibiotics abx",
    "diagnosis dx",
    "history hx",
    "fracture fx",
    "intravenous iv intravenously",
    "intramuscular im intramuscularly",
    "subcutaneous sc subq sq subcut subcutaneously",
    "oral po orally",
    "sublingual sl",
    "left lt",
    "right rt",
    "deficiency deficient",
    "hypothalamus hypothalamic",
    "kidney renal kidneys",
    "liver hepatic",
    "heart cardiac",
    "lung pulmonary lungs",
    "bone osseous",
    "receptor receptors",
    "embolism embolus emboli",
    "rifampin rifampicin",
    "hemoglobin haemoglobin hgb hb",
    "hematocrit haematocrit hct",
    "platelets platelet plt plts",
    "creatinine creat",
    "bilirubin bili",
    "risk chance probability",
)
SYN = {}
for _g in _SYN_GROUPS:
    _ws = _g.split()
    for _w in _ws:
        SYN.setdefault(_w, _ws[0])

# phrases that mean one thing, rewritten before anything else (written for Lumen)
_PHRASES = (
    (r"\bq\s*\.?\s*(\d+)\s*(?:h|hr|hrs|hour|hours)\b\.?", r" every \1 h "),
    (r"\bevery\s+(\d+)\s*(?:h|hr|hrs|hour|hours)\b", r" every \1 h "),
    (r"\bevery 12 h\b|\bb\.?i\.?d\b\.?|\btwice (?:a |per |each )?day\b|\btwice daily\b|\b2 ?(?:times|x) ?(?:/|a|per|each)? ?(?:day|daily)\b",
     " 2xday "),
    (r"\bevery 8 h\b|\bt\.?i\.?d\b\.?|\bthrice (?:a |per |each )?day\b|\bthrice daily\b|\b3 ?(?:times|x) ?(?:/|a|per|each)? ?(?:day|daily)\b",
     " 3xday "),
    (r"\bevery 6 h\b|\bq\.?i\.?d\b\.?|\b4 ?(?:times|x) ?(?:/|a|per|each)? ?(?:day|daily)\b", " 4xday "),
    (r"\bevery 24 h\b|\bq\s*\.?\s*d\b\.?|\bo\.?d\b\.?|\bonce (?:a |per |each )?day\b|\bonce daily\b|\b1 ?x ?(?:/|a|per)? ?(?:day|daily)\b|"
     r"\bevery day\b|\bqday\b|\bdaily\b", " 1xday "),
    (r"\bp\.?r\.?n\b\.?|\bas needed\b|\bwhen needed\b", " asneeded "),
    (r"\bq\.?h\.?s\b\.?|\bat bedtime\b|\bbefore bed\b|\bnightly\b", " atbedtime "),
    (r"\bper os\b|\bby mouth\b|\bp\.o\b\.?", " oral "),
    (r"\bi\.v\b\.?", " intravenous "),
    (r"\bi\.m\b\.?", " intramuscular "),
    (r"\ba ?-? ?fib\b", " atrial fibrillation "),
    (r"\br ?-? ?to ?-? ?l\b", " right to left "),   # "R to L shunt", "R->L"
    (r"\bl ?-? ?to ?-? ?r\b", " left to right "),
    # a shunt always has a direction: "L-R shunt", "left-right shunt" (not "left-right disorientation")
    (r"\b(?:right|r) ?- ?(?:left|l)\b(?= (?:shunt|shunts|shunting)\b)", " right to left "),
    (r"\b(?:left|l) ?- ?(?:right|r)\b(?= (?:shunt|shunts|shunting)\b)", " left to right "),
    (r"\bace ?-? ?i\b|\bacei\b|\bace ?-? ?inhibitors?\b", " angiotensin converting enzyme inhibitor "),
    (r"\barbs?\b", " angiotensin receptor blocker "),
    (r"\bangiotensin (?:ii|2) receptor", " angiotensin receptor"),
    (r"\ba1at\b|\baat deficiency\b", " alpha1 antitrypsin "),
    (r"\bnsaids?\b", " nonsteroidal antiinflammatory drug "),
    (r"\bssris?\b", " selective serotonin reuptake inhibitor "),
    (r"\bppis?\b", " proton pump inhibitor "),
    (r"\bdegrees? (?:celsius|centigrade|c)\b|\bdeg ?c\b", " c "),
    (r"\bdegrees? (?:fahrenheit|f)\b|\bdeg ?f\b", " f "),
    (r"\bmm ?hg\b", " mmhg "),
    (r"\bcm ?h2o\b", " cmh2o "),
    (r"\bbeats? ?(?:per|/|a|an) ?min(?:ute)?s?\b", " bpm "),
    (r"\b(?:breaths?|respirations?) ?(?:per|/|a|an) ?min(?:ute)?s?\b", " brpm "),
    (r"(\d)\s*(?:breaths|respirations)\b", r"\1 brpm "),
    (r"(\d)\s*beats\b", r"\1 bpm "),
    (r"(\d)\s*(?:percent|per cent|pct)\b", r"\1 % "),
    (r"(\d)\s*(?:times|fold|-fold)\b", r"\1 x "),
)
_PHRASES = tuple((re.compile(p), r) for p, r in _PHRASES)

# comparators in words, only right before a number
_NUMAHEAD = r"(?=\s*[-.]?\d)"
_CMP_WORDS = (
    (rf"\b(?:at least|no less than|not less than|minimum(?: of)?|min\.?|greater than or equal to|more than or equal to){_NUMAHEAD}",
     " >= "),
    (rf"\b(?:at most|no more than|not more than|up to|maximum(?: of)?|max\.?|less than or equal to){_NUMAHEAD}", " <= "),
    (rf"\b(?:less than|lower than|fewer than|smaller than|under|below|beneath){_NUMAHEAD}", " < "),
    (rf"\b(?:greater than|more than|higher than|larger than|bigger than|over|above|exceeding|exceeds|exceed){_NUMAHEAD}", " > "),
    (rf"\b(?:about|approximately|approx\.?|around|roughly|circa|ca\.|nearly|almost|ish){_NUMAHEAD}", " ~ "),
)
_CMP_WORDS = tuple((re.compile(p), r) for p, r in _CMP_WORDS)

# units: name -> (canonical, dimension, factor to the base unit); dimension None when it isn't converted
_UNIT_ROWS = (
    ("g", "mass", 1.0, "g gm gms gram grams gramme grammes"),
    ("mg", "mass", 1e-3, "mg mgs milligram milligrams"),
    ("mcg", "mass", 1e-6, "mcg ug ugs microgram micrograms"),
    ("ng", "mass", 1e-9, "ng nanogram nanograms"),
    ("pg", "mass", 1e-12, "pg picogram picograms"),
    ("kg", "mass", 1e3, "kg kgs kilo kilos kilogram kilograms"),
    ("l", "vol", 1.0, "l liter liters litre litres"),
    ("dl", "vol", 1e-1, "dl deciliter deciliters decilitre decilitres"),
    ("ml", "vol", 1e-3, "ml mls milliliter milliliters millilitre millilitres cc ccs"),
    ("ul", "vol", 1e-6, "ul mcl microliter microliters microlitre microlitres"),
    ("fl", "vol", 1e-15, "fl femtoliter femtoliters femtolitre femtolitres"),
    ("mol", "mol", 1.0, "mol mole moles"),
    ("mmol", "mol", 1e-3, "mmol millimole millimoles"),
    ("umol", "mol", 1e-6, "umol micromole micromoles"),
    ("nmol", "mol", 1e-9, "nmol nanomole nanomoles"),
    ("meq", None, 1.0, "meq meqs milliequivalent milliequivalents"),
    ("u", None, 1.0, "u iu units unit"),
    ("s", "time", 1.0, "s sec secs second seconds"),
    ("ms", "time", 1e-3, "ms msec msecs millisecond milliseconds"),
    ("min", "time", 60.0, "min mins minute minutes"),
    ("h", "time", 3600.0, "h hr hrs hour hours"),
    ("d", "time", 86400.0, "d day days"),
    ("wk", "time", 604800.0, "wk wks week weeks"),
    ("mo", None, 1.0, "mo mos month months"),
    ("y", None, 1.0, "y yr yrs year years"),
    ("m", "len", 1.0, "m meter meters metre metres"),
    ("cm", "len", 1e-2, "cm centimeter centimeters centimetre centimetres"),
    ("mm", "len", 1e-3, "mm millimeter millimeters millimetre millimetres"),
    ("um", "len", 1e-6, "um micron microns micrometer micrometers micrometre micrometres"),
    ("nm", "len", 1e-9, "nm nanometer nanometers nanometre nanometres"),
    ("%", None, 1.0, "%"),
    ("mmhg", None, 1.0, "mmhg"),
    ("cmh2o", None, 1.0, "cmh2o"),
    ("kpa", None, 1.0, "kpa"),
    ("bpm", None, 1.0, "bpm"),
    ("brpm", None, 1.0, "brpm rpm"),
    ("c", None, 1.0, "c"),
    ("f", None, 1.0, "f"),
    ("deg", None, 1.0, "deg degree degrees"),
    ("kcal", None, 1.0, "kcal kcals calorie calories cal"),
    ("mosm", None, 1.0, "mosm mosmol"),
    ("osm", None, 1.0, "osm osmol"),
    ("x", None, 1.0, "x"),
    ("hpf", None, 1.0, "hpf"),
    ("mm3", "vol", 1e-6, "mm3"),
    ("cells", None, 1.0, "cells cell"),
    ("j", None, 1.0, "j joule joules"),
    ("gy", None, 1.0, "gy gray"),
    ("mv", None, 1.0, "mv millivolt millivolts"),
    ("hz", None, 1.0, "hz hertz"),
)
UNITS = {}
for _c, _d, _f, _names in _UNIT_ROWS:
    for _n in _names.split():
        UNITS[_n] = (_c, _d, _f)
# a unit after a number only when it's one of these, or one of them with "/" after it (mg/dL, mg/kg/day)
_UNIT_PIECE = re.compile(r"^(?:e-?\d{1,2}|" + "|".join(sorted((re.escape(k) for k in UNITS), key=len, reverse=True)) + r")$")
_MAGNITUDE = re.compile(r"^e(-?\d{1,2})$")


def _fold(s: str) -> str:
    """Latin accents off ("Ménière" is "meniere"); other scripts keep their marks."""
    d = unicodedata.normalize("NFKD", s)
    return unicodedata.normalize("NFC", "".join(ch for ch in d if not 0x300 <= ord(ch) <= 0x36f))


def _roman(tok: str):
    """A roman numeral (1 to 39) as an int, or None."""
    if not tok or any(ch not in "ivxl" for ch in tok) or len(tok) > 6:
        return None
    total, prev = 0, 0
    for ch in reversed(tok):
        v = _ROMAN[ch]
        total = total - v if v < prev else total + v
        prev = max(prev, v)
    if not 0 < total < 40:
        return None
    # canonical form only ("iiii" or "vx" aren't numerals)
    out = ""
    n = total
    for v, r in ((10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= v:
            out += r
            n -= v
    return total if out == tok else None


# ====================================================================== text to one spelling
_DASHES = re.compile("[\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d]")
_APOS = re.compile("['\u2019\u02bc`\u00b4]")


def prep(s, greek_latin: bool = False) -> str:
    """One spelling for an answer (see the module's notes). greek_latin: Greek letters as the Latin letter
    people type for them ("tnf a"), for a second reading of the answer."""
    s = str(s or "")
    s = "".join(("^" + _SUPER[ch]) if ch in _SUPER else ch for ch in s)
    s = s.replace("^^", "^").replace("^-^", "^-")
    s = unicodedata.normalize("NFKC", s)
    s = _DASHES.sub("-", s)
    # micro before a unit ("µg", "μL") is a u; any other mu is the Greek letter
    s = re.sub(r"[µμΜ](?=(?:g|l|L|m|mol|M|eq)\b)", "u", s)
    s = s.casefold()
    out = []
    for ch in s:
        if ch in _GREEK:
            out.append(" " + (_GREEK_LATIN[_GREEK[ch]] if greek_latin else _GREEK[ch]) + "\x02")
        else:
            out.append(ch)
    s = re.sub("\x02(?=\\d)", "", _fold("".join(out))).replace("\x02", " ")
    if greek_latin:
        s = re.sub(r"\b(" + "|".join(sorted(GREEK_NAMES, key=len, reverse=True)) + r")\b",
                   lambda m: _GREEK_LATIN.get(m.group(1), m.group(1)), s)
    s = s.replace("\u2264", " <= ").replace("\u2a7d", " <= ").replace("\u2265", " >= ").replace("\u2a7e", " >= ")
    s = s.replace("\u2248", " ~ ").replace("\u223c", " ~ ").replace("~", " ~ ").replace("\u00b1", " +/- ")
    s = re.sub(r"\+-(?=\s*[\d.])", " +/- ", s)   # (not the "+-" of "K+-ATPase")
    s = s.replace("\u2191", " increased ").replace("\u2193", " decreased ").replace("\u2192", " to ").replace("\u21d2", " to ")
    s = re.sub(r"-+>|\u27f6|\u2794|\u279c", " to ", s)   # "A -> B" (not "=>": some type that for >=)
    s = s.replace("\u00d7", "x").replace("\u00b7", " ").replace("\u00b0", " ").replace("&", " and ")
    s = re.sub(r"\bw/o\b", " without ", s)
    s = re.sub(r"\bw/(?=\s|[a-z])", " with ", s)
    s = re.sub(r"\+ ?ve\b", " positive ", s)
    s = re.sub(r"(?<![a-z0-9])- ?ve\b", " negative ", s)
    s = _APOS.sub("", s)
    # numbers: thousands commas, decimal commas, leading dots, "x 10^9"
    s = re.sub(r"\b([1-9]\d{0,2})((?:,\d{3})+)(?![\d,])", lambda m: m.group(1) + m.group(2).replace(",", ""), s)
    s = re.sub(r"(\d),(\d)", r"\1.\2", s)
    s = re.sub(r"(?<![\d.])\.(\d)", r"0.\1", s)
    # "x 10^9/L" is part of the unit (so "150-450" is right for "150-450 x10^9/L"): the unit "e9/l"
    s = re.sub(r"(\d(?:\.\d+)?)\s*[x*]\s*10\s*\^\s*(-?\d+)", r"\1 e\2", s)
    s = re.sub(r"\b10\s*\^\s*(-?\d+)", r"1e\1", s)
    s = re.sub(r"(?:/|\bper )\s*24\s*-?\s*(?:h|hr|hrs|hours?)\b", "/d", s)   # "g/24 h" is "g/day"
    s = _PER.sub(r"\1/\2", _PER.sub(r"\1/\2", s))   # (twice: "mg per kg per day")
    s = _PER_NUM.sub(r"\1/", _PER_A.sub(r"\1/\2", s))   # "3 liters a day", "20 per minute"
    s = re.sub(r"(\d)\s*/\s*(\d)", r"\1/\2", s)
    s = s.replace("+/-", " pm ").replace("<=", " le ").replace(">=", " ge ")
    s = s.replace("<", " lt ").replace(">", " gt ")
    for pat, rep in _CMP_WORDS:
        s = pat.sub(rep.replace(">=", "ge").replace("<=", "le").replace("<", "lt").replace(">", "gt").replace("~", " ~ "), s)
    s = re.sub(r"\bbetween\s+(-?[\d.]+(?:e-?\d+)?\s*[a-z%/]*)\s+(?:and|to)\s+(?=-?[\d.])", r"\1 to ", s)
    # a count in words before "times" or hours is a number for the frequencies below ("three times a day" is TID)
    s = _COUNT_WORD.sub(lambda m: _NUMBER_WORDS[m.group(1)], s)
    for pat, rep in _PHRASES:
        s = pat.sub(rep, s)
    # glue: "il-6", "cox 2", "5-ht", "brca 1" are one word; "beta-blocker" is two
    s = re.sub(r"([a-z])-(\d)", r"\1\2", s)
    s = re.sub(r"(\d)-([a-z])", r"\1\2", s)
    s = re.sub(r"([a-z])-(?=[a-z])", r"\1 ", s)
    s = re.sub(r"\b([a-z]{1,5})\s+(\d{1,3})\b(?![.\d/])", _glue, s)
    words = s.split()
    out = []
    for i, w in enumerate(words):
        w2 = w.strip(".,;:!?\"()[]{}")
        if w2 in _NUMBER_WORDS:
            w = _NUMBER_WORDS[w2]
        else:
            r = _roman(w2)
            prev = out[-1] if out else ""
            if r is not None and (prev in _ROMAN_AFTER or (len(w2) >= 2 and w2 not in ("iv", "vi", "xi", "li", "di", "mix", "xl"))
                                  or (w2 in ("iv",) and prev in _ROMAN_AFTER)):
                w = str(r)
        out.append(w)
    s = " ".join(out)
    s = _ALT.sub(_alt, s)
    s = re.sub(r"\b([a-z]{2,5})\s+(\d{1,3})\b(?![.\d/])", _glue, s)
    # a proportion as a percent that keeps how it was written: "1 in 4", "1 out of 4", "1/4", "a quarter", "three
    # quarters of" (see _percent)
    s = _FRACTION.sub(_percent, _ONE_IN.sub(_percent, s))
    s = _HALF_OF.sub(" 50 % " + _FRAC + "1:2 ", _FRACTION_WORD.sub(_percent, s))
    return re.sub(r"\s+", " ", s).strip()


# "stage 3/4" is stage 3 or 4 (two next numbers after a word that numbers a kind; not a murmur's "grade 3/4")
_ALT = re.compile(r"\b(stages?|types?|class|phase|levels?|tier|step|zone|degree|schedule|part|group) (\d{1,2})/(\d{1,2})\b(?![\d/.])")


def _alt(m) -> str:
    return f"{m.group(1)} {m.group(2)} or {m.group(3)}" if int(m.group(3)) == int(m.group(2)) + 1 else m.group(0)


# "1 in 4" (not "2 in 3 days", a rate) and "1/4" (not "120/80", "1/4/2020" or "47,xx/46,xy")
_ONE_IN = re.compile(r"(?<![\w.,/])(\d+) (?:in|out of) (\d+)(?![\w.,/])(?! (?:" + "|".join(
    sorted((re.escape(k) for k in UNITS if k.isalpha() and UNITS[k][0] != "cells"), key=len, reverse=True)) + r")\b)")
_FRACTION = re.compile(r"(?<![\w.,/])(\d+)/(\d+)(?![\w.,/])")
# "a quarter", "two thirds": only before "of", a word for a risk or at the end ("a third nerve palsy", "a fourth
# heart sound" and "one and a half times" are no proportions)
_PARTS = {"half": "2", "halves": "2", "third": "3", "thirds": "3", "quarter": "4", "quarters": "4", "fourth": "4",
          "fourths": "4", "fifth": "5", "fifths": "5", "tenth": "10", "tenths": "10"}
_PART_END = r"(?= of\b| (?:chance|risk|probability)\b|\s*[,;.)]|\s*$)"
_FRACTION_WORD = re.compile(r"(?<![\w.])(?<!and )(a|an|\d+) (" + "|".join(_PARTS) + r")" + _PART_END)
_HALF_OF = re.compile(r"(?<![\w.])(?<!a )(?<!an )half" + _PART_END)   # ("half of sons", "half"; not "a half-life")


_PERCENT = re.compile(r"(?<![\w.,/])(\d+(?:\.\d+)?)\s*(?:%|percent\b|per cent\b|pct\b)")
_BARE = re.compile(r"(?<![\w.,/])0\.\d+(?![\w.,/%])")
# a written fraction's own numbers ride along after its percent in prep's text (parse reads them: Qty.frac)
_FRAC = "\x03"


def _fraction(m):
    """(n, d) for a proportion matched by _ONE_IN, _FRACTION or _FRACTION_WORD, or None (n must be under d)."""
    n, d = m.group(1), m.group(2)
    n, d = (1 if n in ("a", "an") else int(n)), int(_PARTS.get(d, d))
    return (n, d) if 0 < n < d <= 100000 else None


def _percent(m) -> str:
    """A proportion as a percent and its own numbers ("1 in 4": " 25 % \x031:4 "), or the text as it was."""
    f = _fraction(m)
    return f" {100.0 * f[0] / f[1]:.6g} % {_FRAC}{f[0]}:{f[1]} " if f else m.group(0)


def proportions(text, values=()) -> tuple:
    """(s, found) for key words: text casefolded with number words as digits, and each proportion in it as (start,
    end, percent, (n, d) or None for a percent): "One in four chance" has "1 in 4" (25.0, (1, 4)), "25% risk" has
    "25%" (25.0, None). A bare fraction ("0.25") is one only when it is one of values, the answer's percents."""
    s = re.sub(r"(?<=[a-z])-(?=[a-z])", " ", str(text or "").casefold())
    s = " ".join(_NUMBER_WORDS.get(w, w) for w in s.split())
    found: list = []

    def free(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y, _, _ in found)
    for pat in (_ONE_IN, _FRACTION, _FRACTION_WORD):
        for m in pat.finditer(s):
            f = _fraction(m)
            if f and free(m.start(), m.end()):
                found.append((m.start(), m.end(), 100.0 * f[0] / f[1], f))
    for m in _HALF_OF.finditer(s):
        if free(m.start(), m.end()):
            found.append((m.start(), m.end(), 50.0, (1, 2)))
    for m in _PERCENT.finditer(s):
        if free(m.start(), m.end()):
            found.append((m.start(), m.end(), float(m.group(1)), None))
    for m in _BARE.finditer(s) if values else ():
        x = float(m.group()) * 100
        if any(_same(x, v) for v in values) and free(m.start(), m.end()):
            found.append((m.start(), m.end(), x, None))
    return s, sorted(found)


def same_proportion(x: float, fx, y: float, fy) -> bool:
    """Two proportions are one: two written fractions with the same numbers ("3 out of 6" for "3/6"; a murmur's "1/2"
    is no "3/6"), or a fraction and a percent with the same value ("1 in 4" for "25%")."""
    return fx == fy if fx and fy else _pct_same(x, y)


# "mg per kg" is "mg/kg" (not "vitamin d per day")
_PER = re.compile(r"\b(" + "|".join(sorted((re.escape(k) for k in UNITS if k.isalpha() and (len(k) > 1 or k in "glu")),
                                             key=len, reverse=True))
                  + r")\s+per\s+(" + "|".join(sorted((re.escape(k) for k in UNITS if k.isalpha()), key=len, reverse=True))
                  + r")\b")

# "a" and "each" as "per" before a time ("3 liters a day"; not "vitamin a day"), and "per" right after a number
# ("20 per minute")
_TIMES = "|".join("day days week weeks wk wks hour hours hr hrs minute minutes min mins month months year years".split())
_LONG_UNITS = "|".join(sorted((re.escape(k) for k in UNITS if k.isalpha() and len(k) > 1), key=len, reverse=True))
_PER_A = re.compile(r"\b(" + _LONG_UNITS + r"|g|l|u)\s+(?:a|an|each)\s+(" + _TIMES + r")\b")
_PER_NUM = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:per\s+(?=(?:" + _LONG_UNITS + r")\b)|(?:a|an|each)\s+(?=(?:" + _TIMES + r")\b))")

# words that never take a number glued to them ("at 37", "day 5" stays two words is fine either way)
_SMALL_GLUE = frozenset("""at in on by of to and or the a an is are was be for from with than then as per each every
about under over above below after before up down day days week weeks month months year years hour hours times dose doses
take takes give gives""".split())
_COUNT_WORD = re.compile(r"\b(" + "|".join(sorted(_NUMBER_WORDS, key=len, reverse=True))
                         + r")(?=\s*(?:times|x)\b|\s+(?:h|hr|hrs|hours?)\b)")


def _glue(m) -> str:
    """A short word and the number after it as one name ("brca 1", "cox 2", "il 6"), except a word that never
    takes one, a quantity's label ("inr 2", "ph 7"), or any word before a range (the range's label: "PSA 4-10",
    "PSA 4 to 10"; but "q 4-6 h" is q4-6h)."""
    w = m.group(1)
    if (w in FILLER or w in _SMALL_GLUE or w in UNITS or w in _LABELS
            or w in ("lt", "gt", "le", "ge", "pm", "to", "and", "or", "every")):
        return m.group(0)
    if w != "q" and _RANGE_NEXT.match(m.string, m.end()):
        return m.group(0)
    if _ONE_IN.match(m.string, m.start(2)):   # ("grade 3 out of 6" is a grade and a proportion)
        return m.group(0)
    return w + m.group(2)


_RANGE_NEXT = re.compile(r"\s*-\s*\d|\s+to\s+\d")


# ====================================================================== tokens and quantities
_TOK = re.compile("(?P<frac>\x03\\d+:\\d+)|" r"(?P<cmp>\b(?:lt|gt|le|ge|pm|within)\b|~)|(?P<num>(?<![a-z0-9.])-?\d+(?:\.\d+)?(?:e-?\d+)?(?![\d:]|/\d))"
                  r"|(?P<word>[^\W_]+(?:[:/][^\W_]+)*%?)|(?P<pct>%)|(?P<slash>/)|(?P<dash>-)")


class Qty:
    """A number as typed or as the answer has it: comparator (None, "lt", "gt", "~"), lo..hi, a unit and, for a
    proportion written as a fraction ("1 in 4", "3/6", "a quarter"), its numbers (n, d)."""

    __slots__ = ("cmp", "lo", "hi", "unit", "frac")

    def __init__(self, cmp, lo: float, hi: float, unit: str, frac=None) -> None:
        self.cmp, self.lo, self.hi, self.unit, self.frac = cmp, lo, hi, unit, frac

    def __repr__(self) -> str:   # (for test failures)
        return f"Qty({self.cmp}, {self.lo}, {self.hi}, {self.unit!r}" + (f", {self.frac}" if self.frac else "") + ")"


def _unit_info(unit: str):
    """(factor, dimensions) for a unit like "mg/dl" or "mg/kg/day", or None when a piece isn't known."""
    if not unit:
        return None
    parts = unit.split("/")
    factor, dims = 1.0, {}
    for i, p in enumerate(parts):
        if not p and i == 0:   # "/ul"
            continue
        sign = 1 if i == 0 else -1
        m = _MAGNITUDE.match(p)
        if m:   # "e9/l": a count of 10^9 per litre
            factor = factor * 10.0 ** (sign * int(m.group(1)))
            continue
        row = UNITS.get(p)
        if row is None:
            return None
        canon, dim, f = row
        if canon == "cells":   # a count: "<200 cells/mm3" is "<200/mm3"
            continue
        if canon in _PER_MINUTE:   # "12-20 breaths/min" is "12-20/min"
            factor = factor / 60.0 if sign > 0 else factor * 60.0
            dims["time"] = dims.get("time", 0) - sign
            continue
        key = dim or canon
        factor = factor * f if sign > 0 else factor / f
        dims[key] = dims.get(key, 0) + sign
    return factor, tuple(sorted((k, v) for k, v in dims.items() if v))


# rates per minute, whatever is counted (beats, breaths)
_PER_MINUTE = frozenset(("bpm", "brpm"))
# one scale for a temperature: "38 degrees" is "38 C"
_DEGREES = frozenset(("deg", "c", "f"))


def canon_unit(unit: str) -> str:
    """One spelling for a unit; a counted thing is singular ("wbcs/hpf" is "wbc/hpf")."""
    return "/".join(UNITS[p][0] if p in UNITS else (p[:-1] if len(p) > 3 and p.endswith("s") else p)
                    for p in unit.split("/"))


def _same(x: float, y: float) -> bool:
    return abs(x - y) <= 1e-9 * max(1.0, abs(x), abs(y))


def qty_equal(t: Qty, a: Qty) -> bool:
    """The typed quantity says what the answer's says (see the module's notes)."""
    if "within" in (t.cmp, a.cmp):   # "within 4.5 hours": "4.5 hours" and "<4.5 hours" say it too
        if (a.cmp if t.cmp == "within" else t.cmp) not in (None, "~", "lt", "le", "within"):
            return False
    elif a.cmp in ("lt", "le"):
        if t.cmp not in ("lt", "le"):
            return False
    elif a.cmp in ("gt", "ge"):
        if t.cmp not in ("gt", "ge"):
            return False
    elif t.cmp not in (None, "~"):
        return False
    if (t.lo == t.hi) != (a.lo == a.hi):
        return False
    tf = af = 1.0
    tu, au = canon_unit(t.unit), canon_unit(a.unit)
    if t.unit and a.unit and tu != au and not ("deg" in (tu, au) and {tu, au} <= _DEGREES):
        ti, ai = _unit_info(t.unit), _unit_info(a.unit)
        if ti is not None and ai is not None and ti[1] != ai[1]:
            ai = _per_dropped(t.unit, a.unit, ti)
        if ti is None or ai is None or ti[1] != ai[1]:
            return False
        tf, af = ti[0], ai[0]
    elif "%" in (tu, au):   # (both percents, or one without a unit)
        if t.frac and a.frac:   # (two written fractions: "1/2" is no murmur's "3/6")
            return t.frac == a.frac
        if _pct_same(t.lo, a.lo) and _pct_same(t.hi, a.hi):
            return True
        # a fraction for a percent: "0.25" for "25%", "<0.7" for "<70%"
        bare, pct = (t, a) if not t.unit else (a, t)
        return not bare.unit and 0 < bare.hi <= 1 and _same(bare.lo * 100, pct.lo) and _same(bare.hi * 100, pct.hi)
    return _same(t.lo * tf, a.lo * af) and _same(t.hi * tf, a.hi * af)


def _places(x: float):
    """How many decimals x has, up to 2 (None: more, like 33.3333 for "1 in 3")."""
    for k in range(3):
        if abs(x * 10 ** k - round(x * 10 ** k)) < 1e-6:
            return k
    return None


def _pct_same(x: float, y: float) -> bool:
    """Two percents are one, or a proportion that doesn't end is the other as rounded ("1 in 3" for "33%" or
    "33.3%"; not for "30%")."""
    if _same(x, y):
        return True
    for v, w in ((x, y), (y, x)):
        k = _places(w)
        if k is not None and _places(v) is None and abs(round(v, k) - w) < 1e-9:
            return True
    return False


def _per_dropped(t_unit: str, a_unit: str, ti):
    """A concentration's unit without its "per litre" when that is all the typed one left out ("135 to 145 mEq"
    for "135-145 mEq/L", "<7 g" for "<7 g/dL", "<200 cells" for "<200 cells/mm3"), else None. A rate keeps its
    time ("3.5 g" is not "3.5 g/day") and a dose its weight ("15 mg" is not "15 mg/kg")."""
    if "/" in t_unit or a_unit.count("/") != 1:
        return None
    num, den = a_unit.split("/")
    row = UNITS.get(den)
    if not num or row is None or row[1] != "vol":
        return None
    ni = _unit_info(num)
    return ni if ni is not None and ni[1] == ti[1] else None


class Parsed:
    """An answer read for checking: its quantities in order, its words, and how many of the words come before
    the first quantity (its label: "INR" in "INR 2-3")."""

    __slots__ = ("qtys", "words", "raw", "lead")

    def __init__(self, qtys: list, words: list, raw: str, lead: int = 0) -> None:
        self.qtys, self.words, self.raw, self.lead = qtys, words, raw, lead


def _take_unit(toks: list, i: int):
    """(unit, next index) for the unit right after a number at toks[i], or ("", i)."""
    pieces: list = []
    j = i
    if j < len(toks) and toks[j][0] == "pct":
        return "%", j + 1
    if j < len(toks) and toks[j][0] == "slash" and j + 1 < len(toks) and toks[j + 1][0] == "word" \
            and _UNIT_PIECE.match(toks[j + 1][1]):
        pieces, j = [""], j + 1   # "/ul", "/mm3"
    while j < len(toks) and toks[j][0] == "word":
        w = toks[j][1]
        if "/" in w and all(_UNIT_PIECE.match(p) for p in w.split("/") if p):
            pieces += w.split("/")
            j += 1
        elif not pieces and "/" in w and re.fullmatch(r"[a-z]{2,12}", w.split("/")[0]) \
                and all(_UNIT_PIECE.match(p) for p in w.split("/")[1:]):
            pieces += w.split("/")   # a counted thing per unit: "wbc/hpf", "copies/ml"
            j += 1
        elif _UNIT_PIECE.match(w) and (not pieces or pieces[-1] == "" or (j > i and toks[j - 1][0] == "slash")):
            pieces.append(w)
            j += 1
        else:
            break
        if j < len(toks) and toks[j][0] == "slash" and j + 1 < len(toks) and toks[j + 1][0] == "word" \
                and _UNIT_PIECE.match(toks[j + 1][1]):
            j += 1
            continue
        break
    if not pieces or pieces == [""]:
        return "", i
    return "/".join(pieces), j


@lru_cache(maxsize=4096)
def parse(s: str, greek_latin: bool = False) -> Parsed:
    """An answer read for checking (kept: a question's answer is read once, not once per phone)."""
    text = prep(s, greek_latin)
    toks = [(m.lastgroup, m.group(m.lastgroup)) for m in _TOK.finditer(text)]
    qtys: list = []
    words: list = []
    first = -1   # (how many words came before the first quantity)
    i = 0
    n = len(toks)
    while i < n:
        kind, val = toks[i]
        cmp = None
        if kind == "cmp" and val != "pm" and i + 1 < n and toks[i + 1][0] == "num":
            cmp = "~" if val == "~" else val
            i += 1
            kind, val = toks[i]
        if kind == "num":
            lo = float(val)
            unit, i = _take_unit(toks, i + 1)
            frac = None
            if unit == "%" and i < n and toks[i][0] == "frac":
                frac = tuple(int(x) for x in toks[i][1][1:].split(":"))
                i += 1
            hi = lo
            if i + 1 < n and toks[i][0] in ("dash", "word") and (toks[i][1] in ("-", "to")) and toks[i + 1][0] == "num":
                hi = float(toks[i + 1][1])
                unit2, i = _take_unit(toks, i + 2)
                unit = unit or unit2
            elif i + 1 < n and toks[i] == ("cmp", "pm") and toks[i + 1][0] == "num":
                d = float(toks[i + 1][1])
                unit2, i = _take_unit(toks, i + 2)
                unit = unit or unit2
                lo, hi = lo - d, lo + d
            if hi < lo:
                lo, hi = hi, lo
            if not qtys:
                first = len(words)
            qtys.append(Qty(cmp, lo, hi, unit, frac if lo == hi else None))
            continue
        if kind == "word":
            words.append(val)
        elif kind == "cmp" and val != "~":
            words.append(val)
        i += 1
    # "a" is an article unless it's a letter ("vitamin a", "hepatitis a", a lone "a" at the end)
    out = []
    lead = 0
    for k, w in enumerate(words):
        if w in ("a", "an") and k + 1 < len(words) and not (out and out[-1] in _LETTER_TAKERS):
            continue
        out.append(w)
        lead += k < first
    return Parsed(qtys, out, text, lead)


# ====================================================================== words
def typo_budget(n: int) -> int:
    """Typos allowed in a word of n letters (3 only from 16: "levothyroxine" is 3 from "liothyronine")."""
    if n <= 4:
        return 0
    if n <= 7:
        return 1
    if n <= 15:
        return 2
    return 3


def osa(a: str, b: str, budget: int) -> int:
    """Optimal string alignment distance (an adjacent swap counts 1), or budget + 1 once it's past the
    budget (stops early)."""
    if abs(len(a) - len(b)) > budget:
        return budget + 1
    prev2: list = []
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        best = i
        for j in range(1, len(b) + 1):
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                v = min(v, prev2[j - 2] + 1)
            cur[j] = v
            best = min(best, v)
        if best > budget:
            return budget + 1
        prev2, prev = prev, cur
    return min(prev[-1], budget + 1)


def _singulars(w: str) -> set:
    """w and the singular forms it could be the plural of (kidneys, bacteria, diagnoses, vertebrae, cortices)."""
    out = {w}
    if len(w) < 4:
        return out
    if w.endswith("ies"):
        out.add(w[:-3] + "y")
    if w.endswith("ices"):
        out |= {w[:-4] + "ex", w[:-4] + "ix"}
    if w.endswith("ses"):
        out.add(w[:-2] + "is")
    if w.endswith("es"):
        out.add(w[:-2])
    if w.endswith("s") and not w.endswith("ss"):
        out.add(w[:-1])
    if w.endswith("ae"):
        out.add(w[:-1])
    if w.endswith("i"):
        out.add(w[:-1] + "us")
    if w.endswith("a"):
        out |= {w[:-1] + "um", w[:-1] + "on"}
    return out


def _digits(w: str) -> list:
    return re.findall(r"\d+", w)


# A typo is a letter or two slipped. A different syllable ("amoxicillin" for "ampicillin", "prednisone" for
# "prednisolone", "hypokalemia" for "hyperkalemia") or the other half of a pair that means something else
# ("microcytic" and "macrocytic", "osteoblast" and "osteoclast", "lactase" and "lactose") is another word, however
# few letters differ: exams test exactly these. (Written for Lumen.)
_CONTRAST = ("hyper hypo", "micro macro mega", "endo exo ecto meso", "inter intra", "ante anti", "blast clast cyte",
             "itic otic", "itis osis", "osis olysis", "ostomy otomy ectomy", "phagia phasia", "ase ose", "ate ite ide",
             "ureter urethr", "ileo ilio", "ileum ilium", "perin peron", "osmolar osmolal", "entrop ectrop")
# these only where the word starts: "enophthalmos" and "exophthalmos", "abductor" and "adductor"
_CONTRAST_START = ("en ex", "ab ad")


def _british(w: str) -> str:
    """British ae and oe as e ("oesophagus", "haemoglobin"; not in words under 5 letters)."""
    return re.sub(r"[ao]e(?=[a-z])", "e", w) if len(w) >= 5 else w


def _single(w: str) -> str:
    """Doubled letters as one (words of 5 letters or more: "XXY" is not "XY")."""
    return re.sub(r"([a-z])\1+", r"\1", w) if len(w) >= 5 else w


def letters(w: str) -> str:
    """British spelling and doubled letters folded ("haemorrhage", "hemorrhage" and "hemorhage" are one)."""
    return _single(_british(w))


def spell(w: str) -> str:
    """letters(), and ph as f ("sulphate", "cefalexin"): the same word spelled another way. (Not for typos: as
    one letter, "nephro" would be a typo away from "neuro".)"""
    return letters(w.replace("ph", "f") if len(w) >= 5 else w)


_CONTRASTS = tuple((tuple(letters(m) for m in g.split()), False) for g in _CONTRAST) + \
    tuple((tuple(g.split()), True) for g in _CONTRAST_START)


# where each letter sits on a phone's keyboard (row, column): a finger slips onto a neighbouring key
_KEYS = {ch: (r, c + off) for r, (row, off) in enumerate((("qwertyuiop", 0.0), ("asdfghjkl", 0.5), ("zxcvbnm", 1.5)))
         for c, ch in enumerate(row)}


def _near(x: str, y: str) -> bool:
    px, py = _KEYS.get(x), _KEYS.get(y)
    return bool(px and py) and abs(px[0] - py[0]) <= 1 and abs(px[1] - py[1]) <= 1.0


def _syllable(t: str, a: str) -> bool:
    """Every letter between the shared start and the shared end differs, and there are 2 or more: another
    syllable ("ox" for "pi", "o" for "er"), not slipped letters (a finger on the next keys over, "of" for "id",
    is a slip)."""
    p = 0
    while p < len(t) and p < len(a) and t[p] == a[p]:
        p += 1
    e = 0
    while e < len(t) - p and e < len(a) - p and t[-1 - e] == a[-1 - e]:
        e += 1
    tm, am = t[p:len(t) - e], a[p:len(a) - e]
    n = max(len(tm), len(am))
    if len(tm) == len(am) and all(_near(x, y) for x, y in zip(tm, am)):
        return False
    return n >= 2 and osa(tm, am, n) >= n


def _contrast(t: str, a: str) -> bool:
    """Swapping one half of a contrast pair in t for the other brings it closer to a (see _CONTRAST)."""
    la = letters(a)
    d = osa(letters(t), la, len(t) + len(a))
    for group, start in _CONTRASTS:
        for m1 in group:
            i = t.find(m1)
            while i >= 0 and not (start and i):
                for m2 in group:
                    if m2 != m1 and osa(letters(t[:i] + m2 + t[i + len(m1):]), la, d) < d:
                        return True
                i = t.find(m1, i + 1)
    return False


def slip(t: str, a: str, budget: int) -> bool:
    """t is a typo of a (one word, or words run together): the same first letter, within the budget, and not a
    different syllable or the other half of a contrast pair."""
    if t == a:
        return True
    if budget <= 0:
        return False
    # as typed, or British ("oesophagas"); a doubled letter doesn't make a syllable ("arythmia" is a slip)
    for lt, la in {(t, a), (_british(t), _british(a))}:
        if not lt or not la or lt[0] != la[0]:
            continue
        d = osa(lt, la, budget)
        if d > budget or (d >= 2 and _syllable(lt, la) and _syllable(_single(lt), _single(la))):
            continue
        return not _contrast(t, a) and not _contrast(a, t)
    return False


# words that say the opposite of each other (by their synonym group's first word, or as written: "lower" is in
# the "decreased" group), for answers checked by key words
_OPPOSITES = frozenset(tuple(sorted(p.split())) for p in (
    "increased decreased", "positive negative", "left right", "with without", "anterior posterior", "superior inferior",
    "medial lateral", "proximal distal", "afferent efferent", "dominant recessive", "acidosis alkalosis",
    "agonist inhibitor", "sympathetic parasympathetic", "internal external", "acute chronic", "benign malignant",
    "systolic diastolic", "arterial venous", "central peripheral", "excitatory inhibitory", "ipsilateral contralateral",
    "flexion extension", "intracellular extracellular", "dilation constriction", "vasodilation vasoconstriction",
    "upper lower", "stimulate inhibitor", "stimulatory inhibitory", "dorsal ventral", "pronation supination",
    "inversion eversion", "inspiration expiration", "inspiratory expiratory", "deficiency excess",
    "dilation vasoconstriction", "vasodilation constriction", "into out", "inward outward", "influx efflux"))
# the words that say a direction or a side (not "with": it joins things more than it points)
_POLAR = frozenset(w for p in _OPPOSITES for w in p) - {"with", "without"}
# the forms of a word that has an opposite, for opposite() only (not synonyms: "activates" is not "stimulates")
_OPP_GROUPS = (
    "stimulate stimulates stimulated stimulating stimulation stimulator stimulators activate activates activated "
    "activating activation activator activators",
    "inhibitor inhibited inhibiting",
    "dilation dilatation dilate dilates dilated dilating dilator dilators",
    "constriction constrict constricts constricted constricting constrictor constrictors",
    "vasodilation vasodilatation vasodilate vasodilates vasodilated vasodilating vasodilator vasodilators",
    "vasoconstriction vasoconstrict vasoconstricts vasoconstricted vasoconstricting vasoconstrictor vasoconstrictors",
)
_OPP_FORM = {w: g.split()[0] for g in _OPP_GROUPS for w in g.split()}


def _opp_form(w: str) -> str:
    return _OPP_FORM.get(w) or SYN.get(w, w)


def opposite(t: str, a: str) -> bool:
    """t says the opposite of a ("high" and "decreased", "left" and "rt", "upper" and "lower", "stimulates" and
    "inhibits"), or is the other half of a contrast pair ("hypokalemia" and "hyperkalemia")."""
    if tuple(sorted((t, a))) in _OPPOSITES or tuple(sorted((_opp_form(t), _opp_form(a)))) in _OPPOSITES:
        return True
    if t == a or len(t) < 5 or len(a) < 5:
        return False
    la = letters(a)
    for group, start in _CONTRASTS:
        for m1 in group:
            i = t.find(m1)
            while i >= 0 and not (start and i):
                if any(m2 != m1 and letters(t[:i] + m2 + t[i + len(m1):]) == la for m2 in group):
                    return True
                i = t.find(m1, i + 1)
    return False


_CLAUSE = re.compile(r"[,;]|\b(?:and|but|while|whereas)\b", re.I)
_NOT_THINGS = frozenset("and or nor but not either maybe possibly probably perhaps both than then very more less".split())


def _directions(text: str) -> list:
    """(thing, readings) for each thing a direction or side is said of, clause by clause: "Increased preload and
    decreased afterload" gives preload [{increased}] and afterload [{decreased}]. Directions belong to the thing
    right after them ("increased preload") or, with none there, right before them ("preload increased"); a thing
    between two ("increased preload decreased afterload", no "and") could be either's: two readings. A clause with
    only directions shares the next one's thing ("anterior and posterior pituitary")."""
    out = []
    shared: set = set()
    for part in _CLAUSE.split(str(text or "")):
        pw = parse(part).words
        if len(pw) >= 2 and pw[-1] == "in":   # "in" that ends a clause is "into" ("3 Na out and 2 K in")
            pw = pw[:-1] + ["into"]
        ws = [w for w in pw if w not in FILLER and w not in _NOT_THINGS]
        things = [i for i, w in enumerate(ws) if not _polar(w) and len(w) >= 2 and w.isalpha()]
        if not things:
            shared |= {_opp_form(w) for w in ws if _polar(w)}
            continue
        for i in things:
            b, e = i, i + 1
            while b and _polar(ws[b - 1]):
                b -= 1
            while e < len(ws) and _polar(ws[e]):
                e += 1
            readings = [r for r in ({_opp_form(x) for x in ws[b:i]}, {_opp_form(x) for x in ws[i + 1:e]}, shared) if r]
            if readings:
                out.append((ws[i], readings))
        shared = set()
    return out


def swapped(typed, answer, known=frozenset()) -> bool:
    """The typed answer gives something the opposite direction or side the answer gives it, with the answer's own
    words ("decreased preload, increased afterload" for "Increased preload and decreased afterload"), or has the
    answer's flow or order the other way round ("left to right shunt" for "Right-to-left shunt")."""
    said = _directions(answer)
    for w, readings in _directions(typed) if said else ():
        da = set()
        for x, rs in said:
            if word_equal(w, x, known):
                da = da.union(*rs)
        if da and all(any(d not in da and any(opposite(d, y) for y in da) for d in r) for r in readings):
            return True
    return _reversed(typed, answer, known)


# a flow or an order between two things: "A to B", "A-to-B", "from A to B", "A -> B", "A into B", "A before B"; "B
# from A" and "B after A" are A to B. Each side is the run of words and numbers next to the marker, up to a small word,
# with a name's "of" in it ("Conversion of T4 to T3": conversion T4, T3; "AV node to bundle of His": AV node, bundle His)
_FLOW_TO = frozenset(("to", "into"))
# an order in time: "P wave before QRS complex" (1: the side before the word comes first), "QRS complex after P wave"
# (-1); "followed by" and "preceded by" with their "by"
_ORDER = {"before": 1, "precede": 1, "precedes": 1, "preceding": 1, "then": 1,
          "after": -1, "follow": -1, "follows": -1, "following": -1}
_ORDER_BY = {"followed": 1, "preceded": -1}
_NOT_SIDE = (FILLER | _NOT_THINGS | _FLOW_TO | frozenset(_ORDER) | frozenset(_ORDER_BY)
             | frozenset("from out lt gt le ge pm within".split()))
# a relation either way round is no flow: "HLA-B27 linked to ankylosing spondylitis", "similar to", "equal to",
# "connects the pulmonary artery to the aorta", "distinguishes central from nephrogenic DI"
_NO_ORDER = frozenset("""link links linked linking relate relates related relating similar equal equals equivalent identical
comparable compare compares compared comparing proportional adjacent close next connect connects connected connecting
join joins joined joining attach attaches attached attaching bind binds bound binding parallel perpendicular analogous
homologous corresponding contrast opposed addition relative according different distinct differ differs differing
distinguish distinguishes distinguished distinguishing differentiate differentiates differentiated differentiating
separate separates separating tell tells telling apart aside""".split())
# a cause after "to": "Hypokalemia due to vomiting" is vomiting to hypokalemia, as "vomiting leading to hypokalemia"
# and "hypokalemia from vomiting" say it
_CAUSED = frozenset("due secondary owing attributable response".split())
_SIDE_WORD = re.compile(r"[a-z0-9]+(?:\.\d+)?")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _side_word(ws: list, j: int) -> bool:
    return 0 <= j < len(ws) and ws[j] not in _NOT_SIDE and bool(_SIDE_WORD.fullmatch(ws[j]))


def _side(ws: list, i: int, step: int, of: bool = True) -> tuple:
    """(words, span): the side that starts at ws[i] and runs the way of step (1 or -1), in reading order, and how
    many places it took. of: a name's "of" between two side words stays in it ("bundle of His", "loop of Henle")."""
    out: list = []
    j = i
    while 0 <= j < len(ws):
        if not out and ws[j] in ("the", "a", "an"):   # ("to the aorta")
            j += step
            continue
        if of and ws[j] == "of" and out and _side_word(ws, j + step):
            j += step
            continue
        if not _side_word(ws, j):
            break
        out.append(ws[j])
        j += step
    return (out[::-1] if step < 0 else out), abs(j - i)


def _flows(text, of: bool = True) -> tuple:
    """(from, to) word runs for each flow or order the text says, clause by clause (not a range: "5 to 10 mg"). A
    chain says each step and its ends ("A to B to C": A to B, B to C and A to C). of: sides read through a name's
    "of" ("bundle of His"), else up to it ("His")."""
    return tuple(f[0] if of else f[1] for f in _flows_of(str(text or "")))


@lru_cache(maxsize=1024)
def _flows_of(text: str) -> tuple:   # (kept: a question's answer is read once, not once per phone)
    """((from, to) through "of", (from, to) up to it) for each flow (see _flows)."""
    out = []
    for part in _CLAUSE.split(text):
        ws = [w.strip(".,;:!?\"()[]{}") for w in prep(part).split()]
        if ws[:1] in (["not"], ["never"], ["no"]):   # ("right to left, not left to right": what it is not)
            continue
        last = None   # (the clause's last plain "A to B", for a chain)
        for i, w in enumerate(ws):
            plain = turn = False
            if w in _FLOW_TO:
                if 0 < i < len(ws) - 1 and _NUMBER.fullmatch(ws[i - 1]) and _NUMBER.fullmatch(ws[i + 1]):
                    continue
                left, right = i - 1, i + 1
                caused = bool(i) and ws[i - 1] in _CAUSED
                plain = not caused
            elif w == "from" and not _FLOW_TO & set(ws[i + 1:]):
                left, right, turn, caused = i - 1, i + 1, True, False
            elif w in _ORDER or (w in _ORDER_BY and ws[i + 1:i + 2] == ["by"]):
                left, right, caused = i - 1, i + (2 if w in _ORDER_BY else 1), False
                turn = (_ORDER.get(w) or _ORDER_BY[w]) < 0
            else:
                continue
            (a, near), (b, _) = _side(ws, left, -1), _side(ws, right, 1)
            na, nb = _side(ws, left, -1, False)[0], _side(ws, right, 1, False)[0]
            if b and b[-1] in _TAILS:   # a name: "finger-to-nose test", "heel-to-shin test"
                last = None
                continue
            if caused:
                a, b, na, nb = b, [x for x in a if x not in _CAUSED], nb, [x for x in na if x not in _CAUSED]
            elif turn:
                a, b, na, nb = b, a, nb, na
            # (the relation's word is next to the marker or a verb just before the near side: "connects the X to")
            if not (a and b and na and nb) or _NO_ORDER & set(ws[max(0, i - near - 2):i]):
                last = None
                continue
            out.append(((a, b), (na, nb)))
            start = (a, na)
            if plain and last and last[0][1] == a:
                start = (last[0][0], last[1][0])
                out.append(((start[0], b), (start[1], nb)))
            last = ((start[0], b), (start[1], nb)) if plain else None
    return tuple(out)


def _abbr_of(short: str, words: list, must) -> bool:
    """short is the initials of a run of 2 or more of words with one of must in it ("rv": right ventricle)."""
    for k in range(len(words) - 1):
        for m in range(k + 2, len(words) + 1):
            if _initials(words[k:m]) == short and any(x in must for x in words[k:m]):
                return True
    return False


def _side_hits(ws: list, side: list, ds: list, eq) -> int:
    """How many times a typed side ws says one of ds, the words that tell the answer's side apart from its other
    side: as written, a synonym or a slip (eq), or by initials either way ("rv" for right ventricle, "pa" for
    pulmonary artery, "right lower quadrant" for "RLQ")."""
    n = 0
    for w in ws:
        if any(eq(w, d) for d in ds) or (w.isalpha() and 2 <= len(w) <= 6 and _abbr_of(w, side, ds)):
            n += 1
    for d in ds:
        if d.isalpha() and 2 <= len(d) <= 6 and not any(eq(w, d) for w in ws) and _abbr_of(d, ws, ws):
            n += 1
    return n


def _reversed(typed, answer, known=frozenset()) -> bool:
    """A flow or order of the answer's typed the other way round: the typed "from" side has the answer's "to" side
    and the typed "to" side its "from" side, more than the right way round ("AV node to SA node" for "SA node to AV
    node", "RV to LV" for "Left ventricle to right ventricle"; "converts DHT to testosterone" for "Converts
    testosterone to DHT", where "converts" is on the "from" side either way). Each side counts only by the words the
    other side lacks ("node"), and a typed flow that is also one of the answer's, the right way round, is fine (an
    answer may say both: "Left-to-right shunt that reverses to right-to-left"). Symmetric pairs have no order ("A
    and B", "between A and B", "A-B interaction")."""
    said = []
    for readings in _flows_of(str(answer or "")):
        for k, (a, b) in enumerate(readings):
            da = [x for x in a if not any(word_equal(x, y, known) for y in b)]
            db = [y for y in b if not any(word_equal(y, x, known) for x in a)]
            if da and db and not all(_NUMBER.fullmatch(w) for w in da + db):   # ("5 mg to 10 mg" is a range)
                said.append((k, a, da, b, db))
    if not said:
        return False
    seen: dict = {}

    def eq(w: str, d: str) -> bool:   # (word_equal, once per pair of words)
        k = (w, d)
        if k not in seen:
            seen[k] = word_equal(w, d, known)
        return seen[k]
    # each side is read through a name's "of" and up to it: "bundle of His to AV node" is turned round only through
    # it, "inhibits peripheral conversion of T3 to T4" only up to it (through it, the shared words outweigh T3 and T4);
    # turned round in one reading and the right way round in neither
    # (and a typed flow the right way round anywhere clears the rest: "shunt reverses to right to left" says "right to
    # left" whatever "reverses to right" reads as, and "L to R shunt becomes R to L" ends the right way round)
    any_back = any_ahead = False
    for typed_readings in _flows_of(str(typed or "")):
        back = ahead = False
        done = set()
        for k, a, da, b, db in said:
            ta, tb = typed_readings[k]
            key = (tuple(ta), tuple(tb), tuple(a), tuple(b))
            if key in done:   # (the two readings are one when neither side has an "of")
                continue
            done.add(key)
            ab, ba = _side_hits(ta, b, db, eq), _side_hits(tb, a, da, eq)
            aa, bb = _side_hits(ta, a, da, eq), _side_hits(tb, b, db, eq)
            back = back or (ab and ba and ab + ba > aa + bb)
            ahead = ahead or (aa and bb and aa + bb > ab + ba)
        any_ahead = any_ahead or ahead
        any_back = any_back or back
    # (both ways round as a hedge is still wrong: "left to right or right to left")
    if any_ahead and any_back:
        return bool(re.search(r"\b(?:or|either|and/or|whichever)\b", str(typed or "").lower()))
    return any_back


def word_equal(t: str, a: str, known=frozenset()) -> bool:
    """One typed word is the answer's word: the same, a synonym, the other number (plural, singular), the
    Latin letter for a Greek one, British spelling, or a typo (see slip(); not a different real word)."""
    if t == a:
        return True
    if SYN.get(t, t) == SYN.get(a, a):
        return True
    if _digits(t) != _digits(a):
        return False
    ts, as_ = _singulars(t), _singulars(a)
    if ts & as_:
        return True
    if any(SYN.get(x, x) == SYN.get(y, y) for x in ts for y in as_ if x in SYN or y in SYN):
        return True
    if a in GREEK_NAMES and t == _GREEK_LATIN.get(a):
        return True
    if spell(t) == spell(a):
        return True
    if not slip(t, a, typo_budget(sum(1 for ch in a if ch.isalpha()))):
        return False
    if t in known and not (ts & as_) and not any(x in known and x in as_ for x in ts):
        return False   # a real, different word: "ileum" for "ilium"
    return True


def _initials(words: list) -> str:
    return "".join(w[0] for w in words if w and not w.isdigit())


def _bag(tw: list, aw: list, known, optional=frozenset(), eponym: bool = False, typed_qty: bool = False) -> bool:
    """Every answer word is matched by one typed word (any order), initials can stand for a run of words
    either way, and no typed word that matters is left over."""
    tw = [w for w in tw if w not in _BAG_SKIP]
    aw = [w for w in aw if w not in _BAG_SKIP]
    t_used = [False] * len(tw)
    a_used = [False] * len(aw)
    # a genus by its initial: "S. pneumoniae" for "Streptococcus pneumoniae", "E. coli" for "Escherichia coli"
    for j in range(len(tw) - 1):
        if len(tw[j]) == 1 and tw[j].isalpha():
            for i in range(len(aw) - 1):
                if not a_used[i] and len(aw[i]) >= 5 and aw[i].isalpha() and aw[i][0] == tw[j] \
                        and word_equal(tw[j + 1], aw[i + 1], known):
                    a_used[i] = a_used[i + 1] = t_used[j] = t_used[j + 1] = True
                    break
    # same, then synonyms and forms, then typos
    for strict in (True, False):
        for i, a in enumerate(aw):
            if a_used[i]:
                continue
            for j, t in enumerate(tw):
                if t_used[j]:
                    continue
                if (t == a or SYN.get(t, t) == SYN.get(a, a)) if strict else word_equal(t, a, known):
                    a_used[i] = t_used[j] = True
                    break
    # initials: a typed "mi" for "myocardial infarction", or typed words for the answer's "mi"
    for j, t in enumerate(tw):
        if t_used[j] or not t.isalpha() or not 2 <= len(t) <= 6:
            continue
        for k in range(len(aw)):
            for m in range(k + 2, len(aw) + 1):
                run = list(range(k, m))
                if any(a_used[x] for x in run):
                    break
                if _initials([aw[x] for x in run]) == t:
                    for x in run:
                        a_used[x] = True
                    t_used[j] = True
                    break
            if t_used[j]:
                break
    for i, a in enumerate(aw):
        if a_used[i] or not a.isalpha() or not 2 <= len(a) <= 6:
            continue
        free = [j for j in range(len(tw)) if not t_used[j]]
        for s in range(len(free)):
            for e in range(s + 2, len(free) + 1):
                run = free[s:e]
                if run != list(range(run[0], run[0] + len(run))):
                    break
                if _initials([tw[x] for x in run]) == a:
                    for x in run:
                        t_used[x] = True
                    a_used[i] = True
                    break
            if a_used[i]:
                break
    if not all(t_used):
        # a typed answer more complete than the card's: "Mitral valve" for "Mitral", "Protamine sulfate" for
        # "Protamine", "Graves disease" for "Graves". Only the generic word right after one typed as the answer
        # has it (not a synonym: "renal artery" isn't "Kidney"), when the answer has no word of its kind (a
        # disease's tail only after a person's name)
        hit = list(t_used)
        for j, w in enumerate(tw):
            if hit[j] or not j or not hit[j - 1] or not _as_written(tw[j - 1], aw, known):
                continue
            for kind, ok in ((_HEADS, True), (_SALTS, j == len(tw) - 1 and tw[j - 1] not in _SALTS), (_TAILS, eponym)):
                if w in kind and ok and not any(x in kind for x in aw):
                    t_used[j] = True
        if not all(t_used):
            return False
    left = [aw[i] for i in range(len(aw)) if not a_used[i]]
    if not left:
        return True
    typed_tails = {w for w in tw if w in _TAILS}
    for w in left:
        if w in optional:
            continue
        if eponym and w in _TAILS and not (typed_tails - set(aw)):
            continue
        return False
    return typed_qty or len(left) < len(aw)   # (something must have been typed)


def _as_written(t: str, aw: list, known) -> bool:
    """t is one of the answer's words itself, or a slip or another spelling of it (not a synonym)."""
    return any(t == a or (SYN.get(t, t) != SYN.get(a, a) and word_equal(t, a, known)) for a in aw)


def _compact(words: list) -> str:
    return "".join(w for w in words if w not in _BAG_SKIP)


def _compact_close(t: str, a: str, known, typos: bool = True) -> bool:
    """The words run together (beta-blocker, betablocker), within the typo budget of the whole (typos only when
    the words were split differently: with the same words, each word had its own typo budget already)."""
    if not t or not a:
        return False
    if t == a or (t.endswith("s") and t[:-1] == a) or (a.endswith("s") and a[:-1] == t):
        return True
    if not typos:
        return False
    if _digits(t) != _digits(a):
        return False
    if spell(t) == spell(a):
        return True
    if not slip(t, a, typo_budget(sum(1 for ch in a if ch.isalpha()))):
        return False
    return not (t in known and a not in _singulars(t) and t not in _singulars(a))


# ====================================================================== alternatives and lists
def _has_letters(s: str, n: int) -> bool:
    return len(re.findall(r"[^\W\d_]", s)) >= n


def _abbrev_of(short: str, long_: str) -> bool:
    """"MI" for "myocardial infarction" (either way round), by initials."""
    s = re.sub(r"[^a-z]", "", _fold(short.casefold()))
    words = [w for w in re.findall(r"[a-z]+", prep(long_)) if w not in FILLER]
    if not 2 <= len(s) <= 8 or len(words) < 2:
        return False
    return _initials(words) == s or _initials(words).startswith(s) and len(s) >= len(words) - 1


def _top_split(pat, s: str) -> list:
    """s split by the regex pat, never inside brackets ("Vitamin K (+ PCC/FFP)" has no "/" to split at)."""
    depth, at = 0, []
    for ch in s:
        at.append(depth)
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth:
            depth -= 1
    out, last = [], 0
    for m in pat.finditer(s):
        if m.end() > m.start() and not at[m.start()]:
            out.append(s[last:m.start()])
            last = m.end()
    return out + [s[last:]]


def _same_thing(parts: list) -> bool:
    """The sides of "A/B" name one thing: synonyms ("epinephrine/adrenaline") or one abbreviates the other."""
    for x, y in zip(parts, parts[1:]):
        if [SYN.get(w, w) for w in parse(x).words] != [SYN.get(w, w) for w in parse(y).words] \
                and not _abbrev_of(x, y) and not _abbrev_of(y, x):
            return False
    return True


_SLASH = re.compile(r"\s*/\s*")


def _combo(x: str) -> list:
    """The parts of "A/B" when they are two things, so it's a list: "Sacubitril/valsartan", "TMP/SMX" (one of
    them is half right). [] when it's one name ("GPIIb/IIIa", "Na+/K+ ATPase") or two names for one thing."""
    if "/" not in x or re.search(r"\d", x):
        return []
    parts = [p.strip() for p in _top_split(_SLASH, x)]
    if len(parts) < 2 or not all(_has_letters(p, 3) for p in parts):
        return []
    if any(re.fullmatch(r"(?i)[ivxl]+[a-z]?", p) for p in parts[1:]):
        return []
    return [] if _same_thing(parts) else parts


def _vitamin(x: str) -> str:
    """The vitamin x names ("b1" for "vitamin B1", "B1" or "Thiamine"), or ""."""
    p = parse(x)
    if p.qtys:
        return ""
    ws = p.words
    if len(ws) == 2 and ws[0] in ("vitamin", "vit") and _VITAMIN.match(ws[1]):
        return ws[1]
    if len(ws) == 1 and len(ws[0]) >= 2 and _VITAMIN.match(ws[0]):   # ("B1"; a lone "a" or "c" is too vague)
        return ws[0]
    return _VITAMIN_NAMES.get(" ".join(ws), "")


def _same_vitamin(x: str, y: str) -> bool:
    """x and y name one vitamin: "Thiamine (vitamin B1)", "Cholecalciferol (vitamin D)" (but not "Vitamin C
    (scurvy)")."""
    v, w = _vitamin(x), _vitamin(y)
    if not v or not w:
        return False
    return v == w or (v[0] == w[0] and v[0] in "dk" and min(len(v), len(w)) == 1)


def variants(answer) -> list:
    """The answers that count, as raw strings (see the module's notes, part 1). At most 16."""
    return list(_variants(re.sub(r"\s+", " ", str(answer or "")).strip()))


@lru_cache(maxsize=1024)
def _variants(a: str) -> tuple:
    out = [a]

    def add(x: str) -> None:
        x = re.sub(r"\s+", " ", x).strip(" ;,.:")
        if x and _has_letters(x, 1) or re.search(r"\d", x or ""):
            if x not in out:
                out.append(x)

    # brackets: without them, with them as plain words, and alone when they name the same thing (never
    # otherwise: "kidney" isn't "Hepatic gluconeogenesis (liver/kidney)")
    for m in re.finditer(r"[(\[]([^()\[\]]*)[)\]]", a):
        inner = m.group(1).strip()
        outer = (a[:m.start()] + " " + a[m.end():]).strip()
        add(outer)
        add(a[:m.start()] + " " + inner + " " + a[m.end():])
        alias = re.sub(r"(?i)^(?:or|aka|a\.k\.a\.?|also|also called|also known as|i\.e\.?|ie|=)\s+", "", inner)
        if alias != inner or _abbrev_of(inner, outer) or _abbrev_of(outer, inner) or _same_vitamin(inner, outer):
            add(alias)
    plain = a
    while re.search(r"[(\[][^()\[\]]*[)\]]", plain):
        plain = re.sub(r"\s*[(\[][^()\[\]]*[)\]]", "", plain)
    add(plain)
    # alternatives, from the answer without its brackets: "A or B", and "A/B" when both name one thing (any
    # other "A/B" is a list, see list_items)
    x = re.sub(r"\s+", " ", plain).strip(" ;,.:")
    parts = None
    if re.search(r"\s+or\s+", x) and not re.search(r"\d", x):
        parts = re.split(r"\s+or\s+", x)
    elif "/" in x and not re.search(r"\d", x):
        parts = [p for p in re.split(r"\s*/\s*", x)]
        if not all(_has_letters(p, 3) for p in parts) or _combo(x) or not _same_thing(parts):
            parts = None
    if parts and len(parts) >= 2 and all(_has_letters(p, 2) or re.search(r"\d", p) for p in parts):
        for p in parts:
            add(p)
    return tuple(out[:16])


# a list's separators: commas (not "4,000" or "47,XXY"), semicolons, "and", "&", " + ", new lines
_LIST_SPLIT = re.compile(r"\s*(?:,(?=\s)|(?<!\d),|;|\band\b|&|\s\+\s|\n)\s*")


def list_items(s: str) -> list:
    """The items of a list answer ("A, B and C", "A; B", "Sacubitril/valsartan"), or [] when it isn't one.
    Never split inside brackets."""
    return list(_list_items(s))


@lru_cache(maxsize=1024)
def _list_items(s: str) -> tuple:
    if re.search(r"\bbetween\b", s, re.I):
        return ()
    # "1,000" and "7,4" aren't lists (prep reads those as numbers)
    if re.fullmatch(r"[\d.,\s]+", s.strip()):
        return ()
    items = []
    for x in _top_split(_LIST_SPLIT, s.replace("&", " & ")):
        x = x.strip()
        items += _combo(x) or [x]
    items = [x for x in items if x and re.search(r"[^\W_]", x)]
    if len(items) < 2:
        return ()
    # a bare number after a numbered name is another of its kind: "Factors II, VII, IX and X" is factors II, VII, IX
    # and X ("X" alone is a letter), "IL-1, 6 and 8" is IL-1, IL-6 and IL-8
    name = ""
    bare = []
    for k, x in enumerate(items):
        if x.isdigit() and len(x) <= 3 or _roman(x.lower()) is not None:
            if name:
                items[k] = name + " " + x
            else:
                bare.append(k)
        else:
            kind = numbered_name(x)
            name = re.match(r"[a-z]*", kind).group() if kind else ""
    if len(bare) >= 2:   # a list of numerals: "II, VII, IX, X"
        for k in bare:
            r = _roman(items[k].lower())
            items[k] = items[k] if r is None else str(r)
    return tuple(items)


def numbered_name(text) -> str:
    """The kind of name text is when it is only a name and its number ("IL-6": "il#", "CD4": "cd#", "Factor VIII":
    "factor#"), else "" (a quantity, "TNF-alpha", or a thing a number qualifies: "Type 2 diabetes")."""
    p = parse(str(text or ""))
    ws = [w for w in p.words if w not in FILLER]
    if len(ws) != 1:
        return ""
    w = ws[0]
    m = re.fullmatch(r"([a-z]+)(\d+)([a-z]?)", w)
    if not p.qtys and m:
        return _one_name(m.group(1)) + "#" + m.group(3)
    if w.isalpha() and p.lead == 1 and len(p.qtys) == 1:
        q = p.qtys[0]
        if q.cmp is None and q.lo == q.hi and not q.unit and float(q.lo).is_integer():
            return _one_name(w) + "#"
    return ""


def _one_name(w: str) -> str:
    """A numbered name's word as one of its kind ("factors" in "Factors II" is "factor", as in "factor X")."""
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


# ====================================================================== the check
def _eponym(raw: str, english) -> bool:
    """The answer names a person: a possessive, or a capitalised word that isn't the first one or isn't
    an ordinary word ("Cushing syndrome", "Graves' disease", "Wilson disease"). `english` is the English word list
    alone: a party's deck words have the names in them."""
    if re.search(r"[A-Za-z](?:'s|s'|\u2019s|s\u2019)(?:\s|$)", raw):
        return True
    ws = re.findall(r"[A-Za-z][A-Za-z'\u2019]*", raw)
    for k, w in enumerate(ws):
        if w[:1].isupper() and len(w) >= 3 and not w.isupper():
            lw = re.sub(r"['\u2019]", "", w.lower())
            if k > 0 or lw not in english or lw in _NAME_WORDS:
                if lw not in _TAILS:
                    return True
    return False


def context_words(text) -> frozenset:
    """The words of a question, read like an answer's (for _named)."""
    return frozenset(w for w in parse(str(text or "")[:2000]).words if w not in FILLER)


def _stem_same(x: str, y: str) -> bool:
    """One word is a form of the other: "treat" and "treatment", "anticoagulate" and "anticoagulation" (not
    "calcium" and "calcitonin")."""
    if len(x) > len(y):
        x, y = y, x
    if len(x) < 4:
        return False
    n = 0
    while n < len(x) and x[n] == y[n]:
        n += 1
    return n >= 4 and x[n:] in ("", "e", "y", "a", "s", "es", "ed", "al", "ic")


def _named(w: str, context) -> bool:
    """The question names w (as written, a synonym, the other number or another form of it)."""
    if not context:
        return False
    if w in context:
        return True
    ws = _singulars(w)
    return any(SYN.get(c, c) == SYN.get(w, w) or (_singulars(c) & ws) or _stem_same(c, w) for c in context)


def _polar(w: str) -> bool:
    """w says a direction or a side ("Increased by >50%", "Systolic <90 mmHg")."""
    return _opp_form(w) in _POLAR


# a condition named for a value too high or too low: what the threshold defines, not what it measures
_DIRECTED = re.compile(r"^(?:hyper|hypo|tachy|brady)[a-z]{3}")


def _dose(unit: str) -> bool:
    """A dose's unit: an amount given, not one measured in a volume ("mg", "mg/kg/day", "units"; not "mg/dL")."""
    info = _unit_info(unit)
    if info is None:
        return False
    dims = dict(info[1])
    return (dims.get("mass", 0) > 0 or dims.get("u", 0) > 0) and dims.get("vol", 0) >= 0


def _subject(a: Parsed, context) -> list:
    """The answer's words before its quantity when they only say what is measured, so the quantity alone is the
    answer: labels ("INR 2-3"), "after" or "until" ("After 6 weeks"), a verb that only says it is given ("Treat
    for 7 days"), words the question names ("Nephrotic-range proteinuria?": "Proteinuria >3.5 g/day"), and up to
    two words before a threshold or a range ("CD4 <200", "Hemoglobin <7 g/dL", "Fasting glucose >126 mg/dL",
    "Treat for 5-7 days"), except a direction ("Increased by >50%") or a condition ("Hypokalemia (K <3.5)": the
    question may ask for it). A single value or a dose's range keeps its subject ("Amoxicillin 500 mg",
    "Methotrexate 7.5-25 mg", "MI within 6 months"). [] when not."""
    lead = [w for w in a.words[:a.lead] if w not in FILLER]
    if not lead or len(lead) > 2:
        return []
    bound = any(q.cmp in ("lt", "le", "gt", "ge") or (q.lo != q.hi and not _dose(q.unit)) for q in a.qtys)
    for w in lead:
        if not (w in _LABELS or w in _QTY_PREPS or w in _GIVEN or _named(w, context)
                or (bound and not _polar(w) and not _DIRECTED.match(w))):
            return []
    return lead


def _one(t: Parsed, a: Parsed, known, raw_answer: str, english=None, context=(), part: bool = False) -> bool:
    """One typed reading against one reading of the answer (no lists): right or not. part: the words before
    the answer's quantity may all be missing (for a phrase's part credit, see grade)."""
    if len(t.qtys) != len(a.qtys):
        return False
    if not all(qty_equal(x, y) for x, y in zip(t.qtys, a.qtys)):
        return False
    optional = set()
    if a.qtys or any(re.search(r"\d", w) for w in a.words):
        optional |= _LABELS | _ROUTES | {w for w in a.words if w in UNITS and w not in ("x", "d", "y", "m", "s", "h", "c", "f", "l", "u")}
    # the same quantity typed: the answer's words before it, when they only say what is measured (part: when
    # they are words, "500 mg" for "Amoxicillin 500 mg"; not "9;22" for "t(9;22)")
    if a.qtys and t.qtys:
        if not part:
            optional |= set(_subject(a, context))
        elif all(w.isalpha() and len(w) >= 2 for w in a.words[:a.lead] if w not in FILLER):
            optional |= set(a.words[:a.lead])
    for k, w in enumerate(a.words):
        if w in ("vitamin", "vit") and k + 1 < len(a.words) and _VITAMIN.match(a.words[k + 1]):
            optional.add(w)
        elif k and (w in _HEADS or (w in _SALTS and k == len(a.words) - 1 and a.words[k - 1] not in _SALTS)):
            optional.add(w)   # "Mitral valve", "Protamine sulfate"
        elif not k and w in _CATIONS and len(a.words) == 2 and a.words[1] not in _SALTS:
            optional.add(w)   # "Sodium bicarbonate" (but not "Sodium chloride")
    # "vitamin B12" for "B12": the typed "vitamin" is the answer's letter's name; "give" or "treat" with a quantity
    # add nothing ("7 days of treatment" for "Treat for 7 days", "give 0.5 mg" for "0.5 mg"); and "from A to B" is
    # "A to B", either way round
    tws = [w for k, w in enumerate(t.words) if not (w in ("vitamin", "vit") and "vitamin" not in a.words
                                                     and k + 1 < len(t.words) and _VITAMIN.match(t.words[k + 1]))
           and not (w in _GIVEN and a.qtys and t.qtys and w not in a.words)
           and not (w == "from" and w not in a.words and _FLOW_TO & set(t.words[k + 1:]))]
    if "from" in a.words and _FLOW_TO & set(a.words[a.words.index("from") + 1:]):
        optional.add("from")
    eponym = _eponym(raw_answer, known if english is None else english)
    if not a.words and not tws:
        return bool(a.qtys)
    if _bag(tws, a.words, known, optional, eponym, bool(t.qtys)):
        return True
    tw = [w for w in tws if w not in _BAG_SKIP]
    aw = [w for w in a.words if w not in _BAG_SKIP]
    return bool(aw) and _compact_close("".join(tw), "".join(aw), known, typos=len(tw) != len(aw))


def _readings(answer: str) -> list:
    out = [parse(answer)]
    if any(ch in answer for ch in _GREEK) or re.search(r"(?i)\b(" + "|".join(GREEK_NAMES) + r")\b", answer):
        out.append(parse(answer, greek_latin=True))
    return out


def _right(typed: str, answer: str, known, english=None, context=(), part: bool = False) -> bool:
    t = parse(typed)
    if not t.words and not t.qtys:
        return False
    return any(_one(t, a, known, answer, english, context, part) for a in _readings(answer))


def grade(typed, answer, known=frozenset(), english=None, context=(), parts: bool = False) -> tuple:
    """(credit, matched, total). total > 1 only when the answer is a list and the typed one got some of it, or
    (parts) when the typed answer is the answer's quantity without the words before it, or those words without
    it ("3 months" or "anticoagulate" for "Anticoagulate for 3 months": 1 of 2; see _part).
    known: the words of the real-word guard (the English word list and the deck's own). english: the English word
    list alone, to tell a person's name from an ordinary word (None: known). context: the question's words
    (context_words), so a quantity alone is enough when the question names what it measures. parts: the answer is
    a phrase, which earns credit for its parts (party_engine: 4 words or more); a short one is all or nothing
    ("500 mg" for "Amoxicillin 500 mg" is wrong)."""
    typed = re.sub(r"\s+", " ", str(typed or "")).strip()
    if not typed or not re.search(r"[^\W_]", typed):
        return 0.0, 0, 0
    # far more words than the answer has can't be it, and would cost seconds to check ("b k q z ..." x 60); "SIADH"
    # spelled out is 6 words
    if len(_WORD.findall(typed)) > 3 * len(_WORD.findall(str(answer or ""))) + 6:
        return 0.0, 0, 0
    known = known or frozenset()
    if swapped(typed, answer, known):
        return 0.0, 0, 0
    best = (0.0, 0, 0)
    vs = variants(answer)
    variants_first = vs[0]
    for v in vs:
        if _right(typed, v, known, english, context):
            return 1.0, 1, 1
        items = list_items(v) if v == variants_first else []
        if len(items) >= 2:
            titems = list_items(typed) or [typed]
            used = [False] * len(titems)
            hit = 0
            for it in items:
                for j, ti in enumerate(titems):
                    if not used[j] and _right(ti, it, known, english, context):
                        used[j] = True
                        hit += 1
                        break
            total = max(len(items), len(titems))
            if hit and hit / total > best[0]:
                best = (hit / total, hit, total) if hit < total else (1.0, 1, 1)
    for v in vs if parts and not best[0] else ():
        got = _part(typed, v, known, english, context)
        if got:
            return got
    return best


def _part(typed: str, answer: str, known, english, context):
    """A phrase's quantity without the words before it ("3 months" for "Anticoagulate for 3 months") or those
    words without the quantity ("anticoagulate"): (credit, matched, total), counting each quantity and each of
    those words, or None."""
    a = parse(answer)
    lead = [w for w in a.words[:a.lead] if w not in FILLER]
    if not a.qtys or not lead or all(w in _GIVEN for w in lead):   # ("treat" alone says nothing of "Treat for 7 days")
        return None
    n = len(a.qtys) + len(lead)
    if parse(typed).qtys:
        if _right(typed, answer, known, english, context, part=True):
            return len(a.qtys) / n, len(a.qtys), n
    elif _right(typed, " ".join(lead), known, english):
        return len(lead) / n, len(lead), n
    return None


_WORD = re.compile(r"[^\W_]+")


def right(typed, answer, known=frozenset(), english=None, context=()) -> bool:   # (all of it)
    return grade(typed, answer, known, english, context)[0] >= 1.0
