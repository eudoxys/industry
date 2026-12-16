"""@private NAICS code helpers shared by the source readers

The catalog keeps facilities whose NAICS code starts with one of `KEEP`
and none of `DROP` (DESIGN.md method step 1 and decision 15).
"""

KEEP = ("11","21","2213","31","32","33","493")
"""NAICS prefixes kept: agriculture, mining, water and sewage, manufacturing,
and warehousing and storage (refrigerated warehousing)"""

DROP = ("2211","518210")
"""NAICS prefixes dropped: electric power generation and data centers"""

def clean(code) -> str:
    """Normalize a NAICS code to its digits (e.g., `"331313.0"` -> `"331313"`)"""
    text = str(code).strip()
    if text.endswith(".0"):
        text = text[:-2]
    return text if text.isdigit() else ""

def keep_naics(code) -> bool:
    """Check whether a NAICS code is in the catalog scope"""
    text = clean(code)
    return bool(text) and text.startswith(KEEP) and not text.startswith(DROP)

def first_kept(codes:str) -> str:
    """Get the first in-scope code of a comma separated NAICS list (`""` if none)"""
    for code in str(codes).split(","):
        if keep_naics(code):
            return clean(code)
    return ""

def sector(code) -> str:
    """Shape sector of a NAICS code: `manufacturing`, `mining`, `water`,
    `agriculture`, `warehousing`, or `""`"""
    text = clean(code)
    if text.startswith(("31","32","33")):
        return "manufacturing"
    if text.startswith("21"):
        return "mining"
    if text.startswith("2213"):
        return "water"
    if text.startswith("11"):
        return "agriculture"
    if text.startswith("493"):
        return "warehousing"
    return ""

def agricultural(code) -> bool:
    """Decision 8: true when the NAICS code starts with `11`"""
    return clean(code).startswith("11")
