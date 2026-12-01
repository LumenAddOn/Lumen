"""Party mode's typed-answer checker (party_answers.py) against real med-school answers: python3 -I tests/test_party_answers.py

Each row is (what someone typed, the card's answer, the credit it must get). Doses, lab values and ranges,
comparators, units, eponyms, gene and protein names, drug classes, abbreviations, Greek letters, lists, brackets,
typos, and the answers that must still be refused.
"""
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("party_answers", os.path.join(ROOT, "party_answers.py"))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)
try:
    KNOWN = frozenset(w.strip() for w in open(os.path.join(ROOT, "web", "data", "words.txt"), encoding="utf-8"))
except OSError:
    KNOWN = frozenset()

RIGHT, WRONG = 1, 0
CASES = [
    # ---- comparators and units (the case that started this: "<100" for "<100 g/ml")
    ("<100", "<100 g/ml", RIGHT), ("< 100", "<100 g/ml", RIGHT), ("less than 100", "<100 g/ml", RIGHT), ("under 100", "<100 mg/dL", RIGHT),
    ("below 100 mg/dl", "<100 mg/dL", RIGHT), ("<100 mg/dl", "<100 mg/dL", RIGHT), ("≤100", "<100", RIGHT), ("<=100", "<100", RIGHT),
    (">126", "≥126 mg/dL", RIGHT), ("at least 126", "≥126 mg/dL", RIGHT), ("126 or more", "≥126 mg/dL", WRONG),
    ("<100 mg/dl", "<100 g/ml", WRONG), (">100", "<100 g/ml", WRONG), ("100", "<100 g/ml", WRONG), ("<10", "<100", WRONG),
    ("~70%", "70%", RIGHT), ("70%", "~70%", RIGHT), ("about 70 percent", "~70%", RIGHT), ("70", "70%", RIGHT), ("7%", "70%", WRONG),
    # ---- doses
    ("0.5 mg/kg", "0.5 mg/kg", RIGHT), (".5mg/kg", "0.5 mg/kg", RIGHT), ("0,5 mg/kg", "0.5 mg/kg", RIGHT), ("500 mcg/kg", "0.5 mg/kg", RIGHT),
    ("500 ug/kg", "0.5 mg/kg", RIGHT), ("5 mg/kg", "0.5 mg/kg", WRONG), ("0.5 mg", "0.5 mg/kg", WRONG), ("1000 mg", "1 g", RIGHT),
    ("1 g", "1000 mg", RIGHT), ("100 mcg", "100 mg", WRONG), ("1,000 mg", "1000 mg", RIGHT), ("0.3 mg", "0.3 mg IM", RIGHT),
    ("0.3 mg im", "0.3 mg intramuscularly", RIGHT), ("0.3 mg iv", "0.3 mg intramuscularly", WRONG), ("2.5 mg", "2.5 mg", RIGHT),
    ("25 mg", "2.5 mg", WRONG), ("q8h", "every 8 hours", RIGHT), ("every 8 h", "q8h", RIGHT), ("tid", "every 8 hours", RIGHT),
    ("bid", "twice daily", RIGHT), ("twice a day", "BID", RIGHT), ("tid", "twice daily", WRONG), ("once daily", "qd", RIGHT),
    ("prn", "as needed", RIGHT), ("po", "by mouth", RIGHT), ("IV", "intravenous", RIGHT),
    # ---- lab values and ranges
    ("7.35-7.45", "pH 7.35\u20137.45", RIGHT), ("7.35 to 7.45", "7.35-7.45", RIGHT), ("between 7.35 and 7.45", "7.35-7.45", RIGHT),
    ("7.4", "7.35-7.45", WRONG), ("7.35-7.5", "7.35-7.45", WRONG), ("135-145", "135-145 mEq/L", RIGHT),
    ("135-145 mEq/L", "135\u2013145 mEq/L", RIGHT), ("135-145 mg/dl", "135-145 mEq/L", WRONG), ("4.5 x 10^9/L", "4.5×10⁹/L", RIGHT),
    ("7.35-7.45", "7.4 ± 0.05", RIGHT), ("7.4 +/- 0.05", "7.4 ± 0.05", RIGHT), ("120/80", "BP 120/80 mmHg", RIGHT),
    ("12/80", "120/80", WRONG), ("38 C", "38 °C", RIGHT), ("38", "38°C", RIGHT), ("39", "38°C", WRONG), ("5 days", "5 days", RIGHT),
    ("5 weeks", "5 days", WRONG), ("5", "5 days", RIGHT), ("7,4", "7.4", RIGHT), ("1945", "1945", RIGHT), ("1946", "1945", WRONG),
    # ---- eponyms
    ("Cushing", "Cushing syndrome", RIGHT), ("cushings", "Cushing syndrome", RIGHT), ("Cushing disease", "Cushing syndrome", WRONG),
    ("crohn disease", "Crohn's disease", RIGHT), ("crohns", "Crohn's disease", RIGHT), ("Graves", "Graves' disease", RIGHT),
    ("menieres", "Ménière's disease", RIGHT), ("kidney", "Kidney disease", WRONG), ("Wilson", "Wilson disease", RIGHT),
    ("hashimoto thyroiditis", "Hashimoto's thyroiditis", RIGHT), ("hashimoto", "Hashimoto's thyroiditis", WRONG),
    # ---- genes and proteins
    ("brca 1", "BRCA1", RIGHT), ("BRCA-1", "BRCA1", RIGHT), ("BRCA2", "BRCA1", WRONG), ("HLA B27", "HLA-B27", RIGHT),
    ("hlab27", "HLA-B27", RIGHT), ("HLA-B7", "HLA-B27", WRONG), ("IL 6", "IL-6", RIGHT), ("IL-1", "IL-6", WRONG), ("cftr", "CFTR", RIGHT),
    ("TNF-a", "TNF-α", RIGHT), ("tnf alpha", "TNF-α", RIGHT), ("TNFa", "TNF-α", RIGHT), ("TNF-b", "TNF-α", WRONG),
    ("IFN gamma", "IFN-γ", RIGHT), ("alpha 1 antitrypsin", "α1-antitrypsin", RIGHT), ("a1at", "α1-antitrypsin", RIGHT),
    ("factor 8", "Factor VIII", RIGHT), ("factor 9", "Factor VIII", WRONG), ("IgG", "IgM", WRONG), ("T4", "T3", WRONG),
    ("p53", "p53", RIGHT), ("5-HT", "5HT", RIGHT),
    # ---- drug classes and abbreviations
    ("beta blocker", "β-blocker", RIGHT), ("betablockers", "beta-blocker", RIGHT), ("b-blocker", "β-blocker", RIGHT),
    ("ACE inhibitor", "Angiotensin-converting enzyme inhibitor", RIGHT), ("ACEi", "ACE inhibitors", RIGHT),
    ("ARB", "Angiotensin II receptor blocker", RIGHT), ("ssri", "Selective serotonin reuptake inhibitor", RIGHT),
    ("nsaids", "NSAID", RIGHT), ("ppi", "Proton pump inhibitors", RIGHT), ("loop diuretics", "Loop diuretic", RIGHT),
    ("thiazide", "Loop diuretic", WRONG), ("MI", "Myocardial infarction", RIGHT), ("myocardial infarction", "MI", RIGHT),
    ("MI", "Myocardial infarction (MI)", RIGHT), ("afib", "Atrial fibrillation", RIGHT), ("DVT", "Deep vein thrombosis", RIGHT),
    ("PE", "Deep vein thrombosis", WRONG), ("copd", "Chronic obstructive pulmonary disease", RIGHT),
    ("adrenaline", "epinephrine (adrenaline)", RIGHT), ("epinephrine", "Adrenaline", RIGHT), ("paracetamol", "acetaminophen", RIGHT),
    ("sodium potassium atpase", "Na+/K+ ATPase", RIGHT), ("na k atpase", "Na+/K+-ATPase", RIGHT), ("na+", "Na+/K+ ATPase", WRONG),
    ("B12", "Vitamin B12", RIGHT), ("vit b12", "Vitamin B12", RIGHT), ("vitamin b6", "Vitamin B12", WRONG),
    ("hep a", "hepatitis A", RIGHT), ("hepatitis", "hepatitis A", WRONG), ("hepatitis b", "hepatitis A", WRONG),
    ("high potassium", "hyperkalemia", WRONG), ("increased ADH", "↑ ADH", RIGHT), ("elevated adh", "increased ADH", RIGHT),
    ("high adh", "increased ADH", RIGHT), ("low adh", "increased ADH", WRONG), ("decreased hepatic gluconeogenesis", "Decreases hepatic gluconeogenesis", RIGHT),
    ("↓ hepatic gluconeogenesis", "Decreases hepatic gluconeogenesis", RIGHT), ("increases hepatic gluconeogenesis", "Decreases hepatic gluconeogenesis", WRONG),
    ("olol", "-olol", RIGHT), ("-pril", "-olol", WRONG),
    # ---- articles, plurals, typos, the real-word guard
    ("the liver", "liver", RIGHT), ("a liver", "liver", RIGHT), ("liver", "The liver", RIGHT), ("kidneys", "kidney", RIGHT),
    ("bacterium", "bacteria", RIGHT), ("vertebra", "vertebrae", RIGHT), ("mitochondria", "mitochondrion", RIGHT),
    ("diagnoses", "diagnosis", RIGHT), ("cortices", "cortex", RIGHT), ("pancrease", "pancreas", RIGHT), ("hypothalmus", "hypothalamus", RIGHT),
    ("ileum", "ilium", WRONG), ("lung", "lungs", RIGHT), ("lunk", "lung", WRONG), ("kidney or liver", "kidney", WRONG),
    ("kidney/liver", "kidney", WRONG), ("not kidney", "kidney", WRONG), ("streptococcus pneumoniae", "Streptococcus pneumoniae", RIGHT),
    ("strep pneumoniae", "Streptococcus pneumoniae", RIGHT), ("staphylococcus aureus", "Streptococcus pneumoniae", WRONG),
    ("S. pneumoniae", "Streptococcus pneumoniae", RIGHT), ("E. coli", "Escherichia coli", RIGHT), ("e coli", "Escherichia coli", RIGHT),
    ("S. aureus", "Streptococcus pneumoniae", WRONG), ("staph aureus", "Staphylococcus aureus", RIGHT),
    # ---- brackets, alternatives, lists
    ("vitamin k", "Vitamin K (+ PCC)", RIGHT), ("vitamin k pcc", "Vitamin K (+ PCC)", RIGHT), ("pcc", "Vitamin K (+ PCC)", WRONG),
    ("cold agglutinins", "cold agglutinins (IgM)", RIGHT), ("IgM", "cold agglutinins (IgM)", WRONG),
    ("ACE inhibitor", "ACE inhibitor; ARB", 0.5), ("arb", "ACE inhibitor; ARB", 0.5), ("ACE inhibitor", "ACE inhibitor or ARB", RIGHT),
    ("potassium sodium", "sodium and potassium", RIGHT), ("potassium, sodium", "sodium and potassium", RIGHT),
    ("sodium", "sodium and potassium", 0.5), ("fever, rash and arthritis", "Rash, arthritis, fever", RIGHT),
    ("fever and rash", "Rash, arthritis, fever", 2 / 3), ("fever, rash, arthritis, cough", "Rash, arthritis, fever", 0.75),
    ("1, 2, 3", "1, 2, 3", RIGHT),
    # ---- contrast pairs: a letter or two apart, opposite in meaning (never a typo)
    ("hypokalemia", "hyperkalemia", WRONG), ("hyperkalemia", "hypokalemia", WRONG), ("hypotension", "hypertension", WRONG),
    ("hypothyroidism", "hyperthyroidism", WRONG), ("hypoglycemia", "hyperglycemia", WRONG), ("hypocalcemia", "hypercalcemia", WRONG),
    ("hyporeflexia", "hyperreflexia", WRONG), ("hyperreflexia", "hyporeflexia", WRONG), ("hypoplasia", "hyperplasia", WRONG),
    ("hypoparathyroidism", "hyperparathyroidism", WRONG), ("hypokalaemia", "hyperkalemia", WRONG), ("microcytic", "macrocytic", WRONG),
    ("macrocephaly", "microcephaly", WRONG), ("osteoclast", "osteoblast", WRONG), ("osteoblast", "osteoclast", WRONG),
    ("endocytosis", "exocytosis", WRONG), ("exophthalmos", "enophthalmos", WRONG), ("nephrotic", "nephritic", WRONG),
    ("nephritic", "nephrotic", WRONG), ("dysphasia", "dysphagia", WRONG), ("lactose", "lactase", WRONG), ("nitrite", "nitrate", WRONG),
    ("intracellular", "intercellular", WRONG), ("ectropion", "entropion", WRONG), ("ureteral", "urethral", WRONG),
    ("spondylosis", "spondylolysis", WRONG), ("myositis", "myelitis", WRONG), ("colostomy", "colotomy", WRONG),
    ("doxorubicin", "daunorubicin", WRONG), ("levothyroxine", "liothyronine", WRONG), ("ampicillin", "amoxicillin", WRONG),
    ("amoxicillin", "ampicillin", WRONG), ("prednisone", "prednisolone", WRONG), ("prednisolone", "prednisone", WRONG),
    ("sulfasalazine", "sulfadiazine", WRONG), ("chlorpropamide", "chlorpromazine", WRONG), ("valacyclovir", "valganciclovir", WRONG),
    ("nephroblastoma", "neuroblastoma", WRONG), ("vinblastine", "vincristine", WRONG), ("cortisone", "cortisol", WRONG),
    # ---- ...while slips of the fingers and other spellings still count
    ("hyperkalaemia", "hyperkalemia", RIGHT), ("hyperkalmia", "hyperkalemia", RIGHT), ("macrocytc", "macrocytic", RIGHT),
    ("arythmia", "arrhythmia", RIGHT), ("metropolol", "metoprolol", RIGHT), ("carbamezapine", "carbamazepine", RIGHT),
    ("droperofol", "droperidol", RIGHT), ("amoxycillin", "amoxicillin", RIGHT), ("cephalexin", "cefalexin", RIGHT),
    ("oesophagus", "esophagus", RIGHT), ("haemoglobin", "hemoglobin", RIGHT), ("diarrhoea", "diarrhea", RIGHT),
    ("rifampicin", "rifampin", RIGHT), ("myosis", "miosis", RIGHT), ("acclovir", "acyclovir", RIGHT), ("47,XYY", "47,XXY", WRONG),
    # ---- "A/B": two drugs (or two things) are a list; one name or two names for one thing are not
    ("valsartan", "Sacubitril/valsartan", 0.5), ("sacubitril valsartan", "Sacubitril/valsartan", RIGHT),
    ("valsartan/sacubitril", "Sacubitril/valsartan", RIGHT), ("ampicillin", "Ampicillin/sulbactam", 0.5), ("TMP", "TMP/SMX", 0.5),
    ("TMP-SMX", "TMP/SMX", RIGHT), ("levodopa", "Carbidopa/levodopa", 0.5), ("isoniazid", "Isoniazid; rifampin", 0.5),
    ("GPIb", "GPIIb/IIIa", WRONG), ("IIIa", "GPIIb/IIIa", WRONG), ("GP IIb/IIIa", "GPIIb/IIIa", RIGHT),
    ("adrenaline", "Epinephrine/adrenaline", RIGHT), ("MI", "MI/myocardial infarction", RIGHT),
    ("FFP if severe", "Vitamin K (+ PCC/FFP if severe)", WRONG), ("FFP severe", "Vitamin K (+ PCC/FFP if severe)", WRONG),
    ("vitamin K", "Vitamin K (+ PCC/FFP if severe)", RIGHT), ("kidney", "Hepatic gluconeogenesis (liver/kidney)", WRONG),
    ("hepatic gluconeogenesis", "Hepatic gluconeogenesis (liver/kidney)", RIGHT), ("9;22", "t(9;22)", WRONG),
    # ---- lab values with their magnitude and unit (both may be left out)
    ("150-450", "150-450 x10^9/L", RIGHT), ("150-450", "150-450 ×10⁹/L", RIGHT), ("4-11", "4.0-11.0 x 10^9/L", RIGHT),
    ("150-450 x 10^9/l", "150-450 x10^9/L", RIGHT), ("150,000-450,000/uL", "150-450 x10^9/L", RIGHT), ("15-45", "150-450 x10^9/L", WRONG),
    ("150000-450000", "150,000-450,000/uL", RIGHT), (">3.5", ">3.5 g/24 h", RIGHT), (">3.5 g/day", ">3.5 g/24 h", RIGHT),
    ("> 3.5g/24hr", ">3.5 g/24 h", RIGHT), (">3.5 g per day", ">3.5 g/24 h", RIGHT), (">3.5 g", ">3.5 g/24 h", WRONG),
    ("<150", "<150 mg/24 hours", RIGHT), (">5", ">5 WBC/hpf", RIGHT), (">5 wbcs/hpf", ">5 WBC/hpf", RIGHT),
    (">5 rbc/hpf", ">5 WBC/hpf", WRONG), ("<4", "<4,000 cells/uL", WRONG), ("1 to 2 mg per kg", "1-2 mg/kg", RIGHT),
    # ---- a generic head or a salt can be left out; the eponym that is also an English word
    ("protamine", "Protamine sulfate", RIGHT), ("protamine sulphate", "Protamine sulfate", RIGHT), ("sulfate", "Protamine sulfate", WRONG),
    ("oculomotor", "Oculomotor nerve (CN III)", RIGHT), ("thyroid", "Thyroid gland", RIGHT), ("mitral", "Mitral valve", RIGHT),
    ("tricuspid", "Mitral valve", WRONG), ("mitral stenosis", "Mitral valve", WRONG), ("vagus", "Vagus nerve", RIGHT),
    ("bicarbonate", "Sodium bicarbonate", RIGHT), ("chloride", "Sodium chloride", WRONG), ("Graves", "Graves disease", RIGHT),
    ("vitamin B12", "B12", RIGHT), ("vitamin b6", "B12", WRONG), ("pulmonary embolus", "Pulmonary embolism", RIGHT),
    # ---- ...and typed when the card leaves it out (after the answer's own word, not a synonym of it)
    ("Mitral valve", "Mitral", RIGHT), ("mitrel valve", "Mitral", RIGHT), ("Protamine sulfate", "Protamine", RIGHT),
    ("thyroid gland", "Thyroid", RIGHT), ("vagus nerve", "Vagus", RIGHT), ("Graves disease", "Graves", RIGHT),
    ("Cushing syndrome", "Cushing", RIGHT), ("tricuspid valve", "Mitral", WRONG), ("mitral stenosis", "Mitral", WRONG),
    ("sulfate", "Protamine", WRONG), ("heart disease", "Heart", WRONG), ("renal artery", "Kidney", WRONG),
    ("pulmonary artery", "Lung", WRONG), ("hepatic vein", "Liver", WRONG), ("valve", "Mitral", WRONG),
    # ---- a number alone when the card names what it measures
    ("≤8", "GCS ≤8", RIGHT), (">500", "QTc >500 ms", RIGHT), ("2-3", "INR 2-3", RIGHT), ("<70", "LDL <70 mg/dL", RIGHT),
    ("≥ 6.5%", "HbA1c ≥6.5%", RIGHT), ("over 30", "BMI >30", RIGHT), ("<200", "CD4 <200", RIGHT), ("4-10", "PSA 4-10", RIGHT),
    ("inr 2-3", "INR 2-3", RIGHT), (">8", "GCS ≤8", WRONG), ("3-4", "INR 2-3", WRONG), (">70", "LDL <70 mg/dL", WRONG),
    ("200", "CD4 <200", WRONG), ("500 mg", "Amoxicillin 500 mg", WRONG), ("ldl 2-3", "INR 2-3", WRONG), ("q 4-6 h", "q4-6h", RIGHT),
    # ---- frequencies in words, and a bracket that names the same vitamin
    ("three times a day", "TID", RIGHT), ("four times a day", "QID", RIGHT), ("two times a day", "BID", RIGHT),
    ("three times daily", "TID", RIGHT), ("every four hours", "q4h", RIGHT), ("two times a day", "TID", WRONG),
    ("vitamin B1", "Thiamine (vitamin B1)", RIGHT), ("B1", "Thiamine (vitamin B1)", RIGHT), ("thiamine", "Thiamine (vitamin B1)", RIGHT),
    ("B12", "Cobalamin (vitamin B12)", RIGHT), ("vitamin B6", "Thiamine (vitamin B1)", WRONG), ("scurvy", "Vitamin C (scurvy)", WRONG),
    # ---- a quantity alone when the words before it only name what is measured: up to two before a threshold or
    # a range; never a direction or a condition, and a single value keeps its subject
    ("<7", "Hemoglobin <7 g/dL", RIGHT), ("<3.5 mEq/L", "Potassium <3.5 mEq/L", RIGHT), ("<70", "Glucose <70 mg/dL", RIGHT),
    (">126", "Fasting glucose >126 mg/dL", RIGHT), ("5-7 days", "Treat for 5-7 days", RIGHT), (">40", "Age >40", RIGHT),
    ("<50000", "Platelets <50,000/uL", RIGHT), (">3.5 g/day", "Proteinuria >3.5 g/day", RIGHT),
    ("sodium <3.5", "Potassium <3.5 mEq/L", WRONG), (">3.5", "Potassium <3.5 mEq/L", WRONG), ("<8", "Hemoglobin <7 g/dL", WRONG),
    (">50%", "Increased by more than 50%", WRONG), ("<3.5", "Hypokalemia (K <3.5)", WRONG), ("<90", "Systolic <90 mmHg", WRONG),
    ("3 months", "Anticoagulate for 3 months", WRONG), ("2 g", "Magnesium 2 g IV", WRONG), ("6 months", "MI within 6 months", WRONG),
    ("7.5-25 mg", "Methotrexate 7.5-25 mg", WRONG), ("12-16", "Hemoglobin 12-16 g/dL", RIGHT), ("<4 g/day", "Acetaminophen <4 g/day", RIGHT),
    ("magnesium 2 g", "Magnesium 2 g IV", RIGHT), ("6 weeks", "After 6 weeks", RIGHT), ("hgb less than 7 g/dL", "Hemoglobin <7 g/dL", RIGHT),
    ("plt <50,000", "Platelets <50,000/uL", RIGHT), ("hct <7", "Hemoglobin <7 g/dL", WRONG),
    # ---- a rate per minute in any words, a concentration without its litre, a temperature in degrees
    ("12-20/min", "12-20 breaths/min", RIGHT), ("12-20 per minute", "12-20 breaths/min", RIGHT), ("12-20 rpm", "12-20 breaths/min", RIGHT),
    ("12-20 breaths/minute", "12-20 breaths/min", RIGHT), ("12 to 20 breaths per minute", "12-20 breaths/min", RIGHT),
    ("12-20 breaths", "12-20 breaths/min", RIGHT), ("60-100 per minute", "60-100 beats/min", RIGHT), ("60-100 bpm", "60-100 beats/min", RIGHT),
    ("12-20 per hour", "12-20 breaths/min", WRONG), ("20-30/min", "12-20 breaths/min", WRONG),
    ("135 to 145 mEq", "135-145 mEq/L", RIGHT), ("<7 g", "Hemoglobin <7 g/dL", RIGHT), ("<200 cells", "<200 cells/mm3", RIGHT),
    ("<200/mm3", "<200 cells/mm3", RIGHT), (">38 degrees", "Fever >38 \u00b0C", RIGHT), ("over 3 liters a day", "Polyuria >3 L/day", RIGHT),
    (">3 L per day", "Polyuria >3 L/day", RIGHT), ("15 mg", "15 mg/kg", WRONG), ("135 to 145 mmHg", "135-145 mEq/L", WRONG),
    # ---- "within" is at most
    ("4.5 hours", "Within 4.5 hours", RIGHT), ("<4.5 hours", "Within 4.5 hours", RIGHT), ("within 4.5 h", "<4.5 hours", RIGHT),
    ("2-4 h", "Within 2-4 hours", RIGHT), (">4.5 hours", "Within 4.5 hours", WRONG), ("within 6 hours", "Within 4.5 hours", WRONG),
    # ---- the other direction for one thing, with the answer's own words, is wrong
    ("decreased preload, increased afterload", "Increased preload and decreased afterload", WRONG),
    ("low preload and high afterload", "Increased preload and decreased afterload", WRONG),
    ("preload increased and afterload decreased", "Increased preload and decreased afterload", RIGHT),
    ("decreased afterload and increased preload", "Increased preload and decreased afterload", RIGHT),
    ("gram negative cocci and gram positive rods", "Gram-positive cocci and gram-negative rods", WRONG),
    ("posterior and anterior pituitary", "Anterior and posterior pituitary", RIGHT),
    ("dilation of efferent arteriole", "Vasoconstriction of efferent arteriole", WRONG),
    # ---- a flow or an order the other way round is wrong ("A to B", "A-to-B", "from A to B", "A -> B", "A into B");
    # symmetric pairs have no order, and "from A to B" is "A to B"
    ("left to right shunt", "Right-to-left shunt", WRONG), ("left-to-right shunt", "Right-to-left shunt", WRONG),
    ("L->R shunt", "Right-to-left shunt", WRONG), ("L to R shunt", "Right-to-left shunt", WRONG),
    ("shunt from left to right", "Right-to-left shunt", WRONG), ("right to left shunt", "Right-to-left shunt", RIGHT),
    ("R to L shunt", "Right-to-left shunt", RIGHT), ("R→L shunt", "Right-to-left shunt", RIGHT), ("right-to-left", "Left-to-right", WRONG),
    ("low to high concentration", "High to low concentration", WRONG), ("from high to low concentration", "High to low concentration", RIGHT),
    ("conversion of T3 to T4", "Conversion of T4 to T3", WRONG), ("T4 -> T3 conversion", "Conversion of T4 to T3", RIGHT),
    ("AV node to SA node", "SA node to AV node", WRONG), ("from the SA node to the AV node", "SA node to AV node", RIGHT),
    ("pulmonary artery to aorta", "Aorta to pulmonary artery", WRONG), ("from the pulmonary artery to the aorta", "Aorta to pulmonary artery", WRONG),
    ("right lower quadrant to periumbilical", "Periumbilical to right lower quadrant", WRONG),
    ("shifts potassium out of cells", "Shifts potassium into cells", WRONG), ("shifts potassium into cells", "Shifts potassium into cells", RIGHT),
    ("converts DHT to testosterone", "Converts testosterone to DHT", WRONG), ("angiotensin II to angiotensin I", "Angiotensin I to angiotensin II", WRONG),
    ("medial to lateral", "Lateral to medial", WRONG), ("FVC to FEV1 ratio <0.7", "FEV1 to FVC ratio <0.7", WRONG),
    ("left to right shunt that reverses to right to left", "Left-to-right shunt that reverses to right-to-left", RIGHT),
    ("amiodarone and warfarin", "Warfarin and amiodarone", RIGHT), ("between amiodarone and warfarin", "Between warfarin and amiodarone", RIGHT),
    ("amiodarone-warfarin interaction", "Warfarin-amiodarone interaction", RIGHT), ("10 mg to 5 mg", "5 mg to 10 mg", RIGHT),
    ("5-10 mg", "From 5 to 10 mg", RIGHT),
    # a relation either way round is no flow; a cause said the other way ("B leading to A" for "A due to B") is the
    # same one, a cause turned round is not
    ("ankylosing spondylitis linked to HLA-B27", "HLA-B27 linked to ankylosing spondylitis", RIGHT),
    ("specificity equal to sensitivity", "Sensitivity equal to specificity", RIGHT), ("clopidogrel similar to aspirin", "Aspirin similar to clopidogrel", RIGHT),
    ("connects the aorta to the pulmonary artery", "Connects the pulmonary artery to the aorta", RIGHT),
    ("differentiates ulcerative colitis from Crohn disease", "Differentiates Crohn disease from ulcerative colitis", RIGHT),
    ("hypokalemia due to vomiting", "Hypokalemia due to vomiting", RIGHT), ("vomiting due to hypokalemia", "Hypokalemia due to vomiting", WRONG),
    ("hyperkalemia secondary to arrhythmia", "Hyperkalemia leads to arrhythmia", WRONG),
    # a side by its initials ("RV" for right ventricle, round 3's first fix let "from" and "->" make these right), a
    # side named "X of Y", an order in time, a chain, "in" and "out" in two clauses, a shunt's "L-R"
    ("RV to LV", "Left ventricle to right ventricle", WRONG), ("from RV to LV", "Left ventricle to right ventricle", WRONG),
    ("RV -> LV", "From left ventricle to right ventricle", WRONG), ("LV to RV", "Left ventricle to right ventricle", RIGHT),
    ("from LA to RA", "Right atrium to left atrium", WRONG), ("RA to LA", "Right atrium to left atrium", RIGHT),
    ("PA to aorta", "Aorta to pulmonary artery", WRONG), ("from PA to aorta", "Aorta to pulmonary artery", WRONG),
    ("aorta to PA", "Aorta to pulmonary artery", RIGHT), ("from RA to IVC", "Inferior vena cava to right atrium", WRONG),
    ("RA to IVC", "IVC to right atrium", WRONG), ("IVC to RA", "Inferior vena cava to right atrium", RIGHT),
    ("from RLQ to periumbilical", "Periumbilical to right lower quadrant", WRONG), ("periumbilical to RLQ", "Periumbilical to right lower quadrant", RIGHT),
    ("right lower quadrant to periumbilical", "Periumbilical to RLQ", WRONG),
    ("bundle of His to AV node", "AV node to bundle of His", WRONG), ("AV node to bundle of His", "AV node to bundle of His", RIGHT),
    ("Purkinje fibers to bundle of His", "Bundle of His to Purkinje fibers", WRONG),
    ("distal convoluted tubule to loop of Henle", "Loop of Henle to distal convoluted tubule", WRONG),
    ("loop of Henle to distal convoluted tubule", "Loop of Henle to distal convoluted tubule", RIGHT),
    ("pulmonary veins to lungs to pulmonary artery", "Pulmonary artery to lungs to pulmonary veins", WRONG),
    ("pulmonary artery to lungs to pulmonary veins", "Pulmonary artery to lungs to pulmonary veins", RIGHT),
    ("QRS complex before P wave", "P wave before QRS complex", WRONG), ("P wave before QRS complex", "P wave before QRS complex", RIGHT),
    ("anti-HBs appears before HBsAg", "HBsAg appears before anti-HBs", WRONG),
    ("3 Na in and 2 K out", "3 Na out and 2 K in", WRONG), ("3 Na out and 2 K in", "3 Na out and 2 K in", RIGHT),
    ("left-right shunt", "Right-to-left shunt", WRONG), ("L-R shunt", "Right-to-left shunt", WRONG), ("R-L shunt", "Right-to-left shunt", RIGHT),
    ("right-left shunt", "Right-to-left shunt", RIGHT), ("right-left disorientation", "Left-right disorientation", RIGHT),
    # a test's name is no flow, and a flow said not to be is not the typed one
    ("nose to finger test", "Finger-to-nose test", RIGHT), ("shin to heel test", "Heel-to-shin test", RIGHT),
    # ---- a proportion is one number however it is written; another proportion is wrong
    ("1 in 4", "25%", RIGHT), ("one in four", "25%", RIGHT), ("1 out of 4", "25%", RIGHT), ("1/4", "25%", RIGHT), ("a quarter", "25%", RIGHT),
    ("0.25", "25%", RIGHT), ("25 percent", "1 in 4", RIGHT), ("1 in 2", "25%", WRONG), ("a third", "25%", WRONG), ("2.5", "25%", WRONG),
    ("1 in 3", "33%", RIGHT), ("1 in 3", "33.3%", RIGHT), ("1 in 3", "30%", WRONG), ("67%", "Two thirds", RIGHT), ("half of sons", "50% of sons", RIGHT),
    ("1 in 4 chance for each child", "25% risk for each child", RIGHT), ("1 in 2 chance for each child", "25% risk for each child", WRONG),
    ("<0.4", "<40%", RIGHT), (">0.4", "<40%", WRONG), ("55-70%", "0.55-0.70", RIGHT), ("3 in 5 days", "60%", WRONG),
    ("a third heart sound", "Third heart sound", RIGHT), ("a fourth heart sound", "Fourth heart sound", RIGHT), ("a half-life of 6 hours", "Half-life of 6 hours", RIGHT),
    ("80/120", "120/80", WRONG), ("grade 3/6 murmur", "Grade 2/6 murmur", WRONG), ("20/400", "20/200", WRONG),
    ("increased chance of DVT", "Increased risk of DVT", RIGHT), ("positive risk ratio", "Positive likelihood ratio", WRONG),
    ("a quarter chance for each child", "25% risk for each child", RIGHT), ("a third chance for each child", "25% risk for each child", WRONG),
    ("half", "50%", RIGHT), ("half", "25%", WRONG), ("one half", "50%", RIGHT),
    # two fractions as written are one only with the same numbers (a murmur's grade, a strength, a pain score)
    ("grade 3 out of 6 holosystolic murmur", "Grade 3/6 holosystolic murmur", RIGHT),
    ("grade 1/2 holosystolic murmur", "Grade 3/6 holosystolic murmur", WRONG), ("pain 7 out of 10", "Pain 7/10", RIGHT), ("pain 8/10", "Pain 7/10", WRONG),
    # ...and "stage 3/4" after a word that numbers a kind is stage 3 or 4
    ("stage 3/4", "Stage 3 or 4", RIGHT), ("stage 3 or 4", "Stage 3/4", RIGHT), ("stage 2/3", "Stage 3 or 4", WRONG),
    # ---- a list of numbered names, item by item (in a party, see test_party.py)
    ("IL-1, IL-8 and TNF-alpha", "IL-1, IL-6 and TNF-alpha", 2 / 3), ("factor VIII and factor X", "Factor VIII and factor IX", 0.5),
    ("factors 2, 7, 9 and 10", "Factors II, VII, IX and X", RIGHT), ("factors II, VII, IX and XI", "Factors II, VII, IX and X", 0.75),
    ("factor II, factor VII, factor IX and factor XI", "Factors II, VII, IX and X", 0.75), ("CN 9, 10 and 11", "CN IX, X and XI", RIGHT),
    ("CN 3, 4 and 6", "CN III, IV and VI", RIGHT),
    # ---- a verb that only says it is given adds nothing to a quantity
    ("7 days", "Treat for 7 days", RIGHT), ("seven days", "Treat for 7 days", RIGHT), ("7 days of treatment", "Treat for 7 days", RIGHT),
    ("10 days of therapy", "Treat for 10 days", RIGHT), ("6 months", "Continue for 6 months", RIGHT), ("5 days", "Treat for 7 days", WRONG),
    ("treat for 5 days", "Treat for 7 days", WRONG), ("0.5 mg", "Give 0.5 mg IM", RIGHT), ("0.5 mg iv", "Give 0.5 mg IM", WRONG),
    ("give amoxicillin 500 mg", "Amoxicillin 500 mg", RIGHT), ("give 500 mg", "Amoxicillin 500 mg", WRONG),
    # ---- empty and junk
    ("", "kidney", WRONG), ("   ", "kidney", WRONG), ("???", "kidney", WRONG),
]

# (typed, answer, the question, parts, credit): the question names what a quantity measures, and a phrase (4 words
# or more, party_engine) earns part credit for its quantity or its words alone
IN_PARTY = [
    (">3.5 g/day", "Proteinuria >3.5 g/day", "Nephrotic-range proteinuria?", True, 1.0),
    ("3 months", "Anticoagulate for 3 months", "How long to anticoagulate after a provoked DVT?", True, 1.0),
    ("3 months", "Anticoagulate for 3 months", "Management of a provoked DVT?", True, 0.5),
    ("anticoagulate", "Anticoagulate for 3 months", "Management of a provoked DVT?", True, 0.5),
    ("6 months", "Anticoagulate for 3 months", "Management of a provoked DVT?", True, 0.0),
    ("81 mg", "Aspirin 81 mg", "Dose of aspirin for secondary prevention?", False, 1.0),
    ("81 mg", "Aspirin 81 mg", "Antiplatelet for secondary prevention, with its dose?", False, 0.0),
    ("<90", "Systolic <90 mmHg", "Systolic blood pressure in shock?", False, 1.0),
    ("<3.5", "Hypokalemia (K <3.5)", "Define hypokalemia", False, 1.0),
    (">50%", "Increased by more than 50%", "Change in X after Y?", True, 0.5),
    ("decreased by more than 50%", "Increased by more than 50%", "Change in X after Y?", True, 0.0),
    ("6 months", "MI within 6 months", "Contraindication to elective surgery?", True, 0.5),
    ("50 mEq", "Sodium bicarbonate 50 mEq", "TCA overdose treatment?", True, 1 / 3),
    ("500 mg", "Amoxicillin 500 mg", "First-line for strep pharyngitis, with its dose?", False, 0.0),
    ("9;22", "t(9;22)", "Translocation in CML?", True, 0.0),
    ("7 days", "Treat for 7 days", "Duration of antibiotics for X?", True, 1.0),
    ("treat", "Treat for 7 days", "Duration of antibiotics for X?", True, 0.0),
    ("3 months", "Anticoagulate for 3 months", "Management of a provoked DVT?", True, 0.5),
    ("left to right shunt", "Right-to-left shunt", "Shunt direction in tetralogy of Fallot?", True, 0.0),
    # a fraction in a phrase, typed alone, earns its part (round 3's first fix gave these nothing)
    ("20/200", "Visual acuity 20/200", "Legal blindness?", True, 1 / 3), ("4/5", "Right arm strength 4/5", "Strength after the stroke?", True, 0.25),
    ("II, VII, IX, X", "Factors II, VII, IX and X", "Vitamin K dependent clotting factors?", True, 1.0),
]

EPONYMS = (("Cushing", "Cushing syndrome"), ("Addison", "Addison disease"), ("Conn", "Conn syndrome"), ("Horner", "Horner syndrome"),
           ("Kawasaki", "Kawasaki disease"), ("Marfan", "Marfan syndrome"), ("Wilson", "Wilson disease"), ("Kidney", "Kidney disease"))
DECK = frozenset(w.lower() for _n, a in EPONYMS for w in a.split())

fails = 0
for typed, answer, want in CASES:
    got = A.grade(typed, answer, KNOWN)[0]
    if abs(got - want) > 1e-9:
        fails += 1
        print(f"FAIL {typed!r} for {answer!r}: got {got}, want {want}  ({A.prep(typed)!r} | {A.prep(answer)!r})")
for typed, answer, question, parts, want in IN_PARTY:
    got = A.grade(typed, answer, KNOWN, None, A.context_words(question), parts)[0]
    if abs(got - want) > 1e-9:
        fails += 1
        print(f"FAIL in a party {typed!r} for {answer!r} ({question!r}): got {got}, want {want}")
# helpers
helpers = 0
for name, got, want in (
    ("variants: brackets optional and alias", {"Myocardial infarction", "MI"} <= set(A.variants("Myocardial infarction (MI)")), True),
    ("units convert by dimension", (A.qty_equal(A.Qty(None, 1, 1, "g"), A.Qty(None, 1000, 1000, "mg")),
                                    A.qty_equal(A.Qty(None, 1, 1, "g"), A.Qty(None, 1, 1, "ml"))), (True, False)),
    ("roman numerals only where they're numbers", (A.prep("type II"), A.prep("CN IV"), A.prep("IV fluids")), ("type2", "cn4", "iv fluids")),
    ("no dashes in the checker", ("\u2014" in open(os.path.join(ROOT, "party_answers.py"), encoding="utf-8").read()), False),
    ("far more words than the answer: wrong without a check", A.grade(" ".join("bkqz" * 15), "Acute kidney injury"), (0.0, 0, 0)),
    ("a bracket is never split", A.list_items("Vitamin K (+ PCC/FFP if severe)"), []),
    ("the opposite", (A.opposite("high", "decreased"), A.opposite("hypokalemia", "hyperkalemia"), A.opposite("renal", "kidney")),
     (True, True, False)),
    ("the opposite, as written and in any form", [A.opposite(t, a) for t, a in (
        ("upper", "lower"), ("left", "right"), ("stimulates", "inhibits"), ("activates", "inhibits"), ("vasodilation", "vasoconstriction"),
        ("vasodilator", "vasoconstriction"), ("dilation", "vasoconstriction"), ("vasodilates", "constriction"),
        ("blocks", "inhibits"), ("lower", "decreased"))], [True] * 8 + [False] * 2),
    ("forms of one word, for the question's words", [A._stem_same(x, y) for x, y in (
        ("treat", "treatment"), ("anticoagulate", "anticoagulation"), ("proteinuria", "proteinuric"), ("calcium", "calcitonin"),
        ("glucose", "glucagon"), ("age", "agent"))], [True] * 3 + [False] * 3),
    ("swapped directions, clause by clause", [A.swapped(t, a, KNOWN) for t, a in (
        ("increased preload decreased afterload", "Increased preload and decreased afterload"),
        ("decreased preload increased afterload", "Increased preload and decreased afterload"),
        ("preload \u2193 afterload \u2191", "Increased preload and decreased afterload"),
        ("decreased GFR late and increased GFR early", "Increased GFR early and decreased GFR late"),
        ("acute MI and chronic HF", "Chronic MI and acute HF"))], [False, True, True, False, True]),
    ("flows, as their from and to sides", [list(A._flows(x)) for x in ("Right-to-left shunt", "from the pulmonary artery to the aorta", "T3 from T4",
                                                                 "Warfarin and amiodarone", "Between A and B", "5 to 10 mg")],
     [[(["right"], ["left", "shunt"])], [(["pulmonary", "artery"], ["aorta"])], [(["t4"], ["t3"])], [], [], []]),
    ("proportions read as percents that keep their numbers", [A.prep(x) for x in (
        "1 in 4", "one in four", "1/4", "a quarter", "two thirds of", "half", "120/80", "1 in 2 days", "a third nerve palsy", "one and a half",
        "grade 3 out of 6")],
     ["25 % \x031:4", "25 % \x031:4", "25 % \x031:4", "25 % \x031:4", "66.6667 % \x032:3 of", "50 % \x031:2", "120/80", "1 in 2 days",
      "a third nerve palsy", "1 and a half", "grade 50 % \x033:6"]),
    ("a written fraction's numbers", [(q.lo, q.frac) for x in ("Grade 3/6 murmur", "1 in 4", "25%", "0.25") for q in A.parse(x).qtys],
     [(50.0, (3, 6)), (25.0, (1, 4)), (25.0, None), (0.25, None)]),
    ("two written fractions are one only with the same numbers; a fraction and a percent by value",
     [A.right(t, a) for t, a in (("3 out of 6", "3/6"), ("1/2", "3/6"), ("50%", "3/6"), ("one in four", "1/4"), ("2/8", "1 in 4"),
                                 ("a quarter", "25%"), ("0.25", "1 in 4"))],
     [True, False, True, True, False, True, True]),
    ("flows: a name's 'of', an order in time, a chain", [list(A._flows(x)) for x in (
        "AV node to bundle of His", "P wave before QRS complex", "QRS complex after P wave", "P wave followed by QRS complex",
        "Pulmonary artery to lungs to pulmonary veins", "connects the bundle of His to the AV node")],
     [[(["av", "node"], ["bundle", "his"])], [(["p", "wave"], ["qrs", "complex"])], [(["p", "wave"], ["qrs", "complex"])],
      [(["p", "wave"], ["qrs", "complex"])],
      [(["pulmonary", "artery"], ["lungs"]), (["lungs"], ["pulmonary", "veins"]), (["pulmonary", "artery"], ["pulmonary", "veins"])], []]),
    ("a side by its initials, either way", [A.swapped(t, a, KNOWN) for t, a in (
        ("RV to LV", "Left ventricle to right ventricle"), ("from RV to LV", "Left ventricle to right ventricle"),
        ("LV to RV", "Left ventricle to right ventricle"), ("PA to aorta", "Aorta to pulmonary artery"),
        ("right lower quadrant to periumbilical", "Periumbilical to RLQ"), ("periumbilical to RLQ", "Periumbilical to right lower quadrant"),
        ("LV to LA", "Left atrium to left ventricle"), ("LA to LV", "Left atrium to left ventricle"))],
     [True, True, False, True, True, False, True, False]),
    ("a flow said not to be is not the typed one", [A.swapped(t, "Right-to-left shunt", KNOWN) for t in (
        "right to left, not left to right", "left to right, not right to left", "left to right shunt, never right to left")],
     [False, True, True]),
    ("a list of numbered names, item by item", [A.list_items(x) for x in ("Factors II, VII, IX and X", "II, VII, IX, X", "IL-1, 6 and 8",
                                                                           "Vitamins A, D, E and K")],
     [["Factors II", "factor VII", "factor IX", "factor X"], ["2", "7", "9", "10"], ["IL-1", "il 6", "il 8"], ["Vitamins A", "D", "E", "K"]]),
    ("no flow in a relation either way round; a cause after 'to' turns round", [list(A._flows(x)) for x in (
        "HLA-B27 linked to ankylosing spondylitis", "Connects pulmonary artery to aorta", "Distinguishes central from nephrogenic DI",
        "Hypokalemia due to vomiting", "hypokalemia from vomiting")],
     [[], [], [], [(["vomiting"], ["hypokalemia"])], [(["vomiting"], ["hypokalemia"])]]),
    ("a cause said the other way is not turned round", [A.swapped(t, a, KNOWN) for t, a in (
        ("vomiting leading to hypokalemia", "Hypokalemia due to vomiting"), ("hypokalemia from vomiting", "Hypokalemia due to vomiting"),
        ("arrhythmia secondary to hyperkalemia", "Hyperkalemia leads to arrhythmia"), ("hypokalemia leading to vomiting", "Hypokalemia due to vomiting"))],
     [False, False, False, True]),
    ("proportions for key words", [[(p[0][a:b], v, f) for a, b, v, f in p[1]] for p in (A.proportions(x, (25.0,)) for x in (
        "One in four chance", "a quarter", "0.25 risk", "0.5 risk", "1/4", "25% chance", "grade 3 out of 6"))],
     [[("1 in 4", 25.0, (1, 4))], [("a quarter", 25.0, (1, 4))], [("0.25", 25.0, None)], [], [("1/4", 25.0, (1, 4))], [("25%", 25.0, None)],
      [("3 out of 6", 50.0, (3, 6))]]),
    # the right way round anywhere clears a stray turn ("shunt reverses to right to left"), but not as a hedge
    ("a flow said the right way round, after a turn", [A.swapped(t, "Right-to-left shunt", KNOWN) for t in (
        "shunt reverses to right to left", "left to right shunt reverses to right to left", "shunt switches to right-to-left",
        "left to right or right to left shunt", "either left to right or right to left", "left to right shunt")],
     [False, False, False, True, True, True]),
    ("numbered names", [A.numbered_name(x) for x in ("IL-6", "CD4", "Factor VIII", "COX-2", "Type 2 diabetes", "TNF-alpha", "<200 mg", "Factors II")],
     ["il#", "cd#", "factor#", "cox#", "", "", "", "factor#"]),
    # a party's words have the deck's in them ("cushing"): only the English list tells a name from a word
    ("short eponyms with the deck's words", [A.grade(n, a, KNOWN | DECK, KNOWN)[0] for n, a in EPONYMS], [1.0] * 7 + [0.0]),
):
    helpers += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {got!r}, want {want!r}")
total = len(CASES) + len(IN_PARTY) + helpers
print(f"{total - fails}/{total} passed" + (f", {fails} FAILED" if fails else ""))
sys.exit(1 if fails else 0)
