"""Deterministic review-oriented return eligibility. Never initiates refunds."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Decision:
    status: str
    reason: str
    sources: tuple

def assess_return(registry, as_of, region, days, category, unused, packaging, proof, damaged):
    if isinstance(days,bool) or not isinstance(days,int) or days<0:raise ValueError("Days must be a non-negative integer")
    if category not in {"standard","personalized","digital","opened_hygiene"}:raise ValueError("Unknown category")
    try:
        window=registry.fact("return_days",as_of,region)
        excluded=registry.fact("excluded_categories",as_of,region)
        damage=registry.fact("damage_report_days",as_of,region)
    except (ValueError,LookupError):
        return Decision("REVIEW","Missing or conflicting applicable policy.",())
    if damaged:
        return Decision("REVIEW",f"Defect claims require human review; the reporting window is {damage.value} calendar days.",(damage.ref,))
    if category in excluded.value:
        return Decision("INELIGIBLE","Category excluded from change-of-mind returns.",(excluded.ref,))
    if days>window.value:
        return Decision("INELIGIBLE",f"Outside the {window.value}-day return window.",(window.ref,))
    if not all((unused,packaging,proof)):
        return Decision("REVIEW","Required product condition or proof is missing.",(window.ref,))
    return Decision("ELIGIBLE","Meets the stated demo return criteria; actual order and condition still require verification.",(window.ref,excluded.ref))
