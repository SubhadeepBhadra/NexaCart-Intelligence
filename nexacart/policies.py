"""Policy revisions and structured conflict checks."""
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import json

@dataclass(frozen=True)
class Policy:
    id: str
    version: int
    region: str
    start: date
    end: date | None
    fact: str
    value: object
    title: str
    text: str
    tags: str

    @property
    def ref(self):
        return f"{self.id}@v{self.version}:{self.region}"

    @property
    def search_text(self):
        return f"{self.title} {self.text} {self.tags}"

class Registry:
    def __init__(self, path=None):
        path = Path(path or Path(__file__).resolve().parents[1]/"data"/"policies.json")
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.policies = tuple(Policy(r["id"], int(r["version"]),r["region"],date.fromisoformat(r["from"]),date.fromisoformat(r["until"]) if r["until"] else None,r["fact"],r["value"],r["title"],r["text"],r["tags"]) for r in raw)
        if len({p.ref for p in self.policies}) != len(self.policies):
            raise ValueError("Duplicate policy revision identifiers")
        if any(p.end and p.end < p.start for p in self.policies):
            raise ValueError("Invalid policy effective date range")
        if any(p.region not in {"all","india","pilot"} for p in self.policies):
            raise ValueError("Invalid policy scope")

    def active(self, as_of: date, region="india"):
        if region not in {"india","pilot"}:
            raise ValueError("Unknown policy region")
        return [p for p in self.policies if p.region in {"all",region} and p.start <= as_of and (not p.end or as_of <= p.end)]

    def conflicts(self, as_of, region="india"):
        by_fact = {}
        for p in self.active(as_of,region):
            by_fact.setdefault(p.fact,[]).append(p)
        return {fact: rows for fact,rows in by_fact.items()
                if len({json.dumps(p.value,sort_keys=True) for p in rows}) > 1}

    def fact(self, name, as_of, region="india"):
        rows=[p for p in self.active(as_of,region) if p.fact==name]
        if name in self.conflicts(as_of,region):
            raise ValueError("Conflicting active policy values")
        if not rows:
            raise LookupError("No policy effective on selected date")
        return rows[0]
