import re

# DRAP / Common Pakistani Brands to Generic Name Mapping
# Focus: Indoor, Perioperative, and Post-operative medications

DRAP_BRAND_MAPPING = {
    # 1. ANTIBIOTICS (Pre-op prophylaxis & Post-op infections)
    "augmentin": "amoxicillin + clavulanic acid",
    "azomax": "azithromycin",
    "zithromax": "azithromycin",
    "velosef": "cephradine",
    "ciproxin": "ciprofloxacin",
    "flagyl": "metronidazole",
    "fortum": "ceftazidime",
    "rocephin": "ceftriaxone",
    "claforan": "cefotaxime",
    "zinacef": "cefuroxime",
    "vancocin": "vancomycin",
    "tazocin": "piperacillin + tazobactam",
    "meronem": "meropenem",
    "amikin": "amikacin",
    "garamycin": "gentamicin",

    # 2. ANALGESICS / ANTI-PYRETICS / NSAIDs (Post-op pain)
    "panadol": "paracetamol",
    "calpol": "paracetamol",
    "brufen": "ibuprofen",
    "ponstan": "mefenamic acid",
    "tramal": "tramadol",
    "keto": "ketorolac",
    "toradol": "ketorolac",
    "diclofenac": "diclofenac sodium",
    "voltral": "diclofenac sodium",
    "celebrex": "celecoxib",
    "nims": "nimesulide",

    # 3. OPIOID ANALGESICS (Severe perioperative pain)
    "morphine": "morphine sulfate",
    "pethidine": "pethidine",
    "fentanyl": "fentanyl",
    "nalbuphine": "nalbuphine",

    # 4. ANTIEMETICS (Post-op nausea & vomiting)
    "zofran": "ondansetron",
    "emeset": "ondansetron",
    "gravinate": "dimenhydrinate",
    "maxolon": "metoclopramide",
    "motilium": "domperidone",
    "vomil": "ondansetron",

    # 5. PPI / H2 BLOCKERS (Stress ulcer prophylaxis)
    "risek": "omeprazole",
    "nexum": "esomeprazole",
    "losec": "omeprazole",
    "peltac": "famotidine",
    "pepcid": "famotidine",
    "controloc": "pantoprazole",

    # 6. ANTICOAGULANTS (DVT prophylaxis)
    "clexane": "enoxaparin",
    "fragmin": "dalteparin",
    "heparin": "heparin",
    "warf": "warfarin",

    # 7. CORTICOSTEROIDS (Anti-inflammatory / Post-op swelling)
    "solucortef": "hydrocortisone",
    "solu-medrol": "methylprednisolone",
    "dexamethasone": "dexamethasone",
    "decadron": "dexamethasone",

    # 8. IV FLUIDS (Rehydration & Intra-op maintenance)
    "normal saline": "sodium chloride 0.9%",
    "ns": "sodium chloride 0.9%",
    "ringer lactate": "ringer's lactate",
    "rl": "ringer's lactate",
    "dextrose": "dextrose 5%",
    "d5w": "dextrose 5%",

    # 9. MUSCLE RELAXANTS / ANESTHETICS (Perioperative)
    "esmeron": "rocuronium",
    "zemuron": "rocuronium",
    "norcuron": "vecuronium",
    "propofol": "propofol",
    "diprivan": "propofol",
    "ketalar": "ketamine",

    # 10. CARDIOVASCULAR (Intra-op & Post-op BP control)
    "concor": "bisoprolol",
    "tenormin": "atenolol",
    "zestril": "lisinopril",
    "lipitor": "atorvastatin",
    "norad": "norepinephrine",
    "adrenaline": "epinephrine",
    "deralin": "propranolol",

    # 11. DIABETES & INSULIN (Perioperative glucose control)
    "glucophage": "metformin",
    "novorapid": "insulin aspart",
    "lantus": "insulin glargine",
    "mixtard": "insulin human 30/70",

    # 12. RESPIRATORY (Post-op breathing / Asthma)
    "ventolin": "salbutamol",
    "seretide": "fluticasone + salmeterol",
    "symbicort": "budesonide + formoterol",
    "aminophylline": "aminophylline"
}

def get_generic_name(brand_name: str) -> str:
    """
    Takes a brand name and returns the generic name if it exists in our database.
    """
    brand_lower = brand_name.lower().strip()
    return DRAP_BRAND_MAPPING.get(brand_lower, brand_name)

def scan_text_for_brands(text: str) -> list:
    """
    Scans a text (like OCR output) and finds whole-word local brands,
    returning a list of {brand, generic} dictionaries without false substring matches.
    """
    found_drugs = []
    text_lower = text.lower()
    
    for brand, generic in DRAP_BRAND_MAPPING.items():
        pattern = rf"\b{re.escape(brand)}\b"
        if re.search(pattern, text_lower):
            found_drugs.append({"brand": brand.capitalize(), "generic": generic})
            
    return found_drugs