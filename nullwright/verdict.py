"""Verdict objects and the report a reviewer actually reads."""
from dataclasses import asdict, dataclass, field


def _line(value):
    """One line of text, so a name or note cannot forge a heading or a table row."""
    return " ".join(str(value).split()).replace("|", "\\|").replace("<", "&lt;")


@dataclass
class Verdict:
    name: str
    passed: bool
    metrics: dict = field(default_factory=dict)
    nulls: dict = field(default_factory=dict)
    notes: str = ""
    status: str = ""
    arms: dict = field(default_factory=dict)
    provenance: dict = field(default_factory=dict)

    def __post_init__(self):
        if not isinstance(self.passed, bool):
            raise TypeError("passed must be True or False")
        self.status = self.status or ("PASS" if self.passed else "FAIL")
        if self.status not in ("PASS", "FAIL", "INVALID") or (
                self.passed != (self.status == "PASS")):
            raise ValueError("status and passed disagree")

    def to_dict(self):
        return asdict(self)

    def render(self):
        out = [f"# Verdict: {_line(self.name)}", "", f"**Outcome:** {self.status}", ""]
        if not self.provenance:
            out.append("*Declared by the caller. Not computed from a lock and a ledger.*")
        elif self.status == "INVALID":
            out.append("*The evidence does not satisfy the locked protocol. "
                       "This is neither a pass nor a fail.*")
        elif not self.provenance.get("lock_matched_expected_digest"):
            out.append("*Computed, but no expected lock digest was supplied. "
                       "A reader cannot tell when it was made.*")
        else:
            out.append("*Computed from the lock and the ledger. The lock matches the digest supplied.*")
        if self.metrics:
            out += ["", "## Protocol and metrics", ""]
            out += [f"- {_line(k)}: {_line(v)}" for k, v in self.metrics.items()]
        if self.nulls:
            out += ["", "## Null tests", ""]
            out += [f"- {_line(k)}: {_line(v)}" for k, v in self.nulls.items()]
        if self.arms:
            out += ["", "## Arms (all of them)", "",
                    "| arm | n | mean score | smallest effect | worst p | Holm p | result |",
                    "|---|---|---|---|---|---|---|"]
            for name, a in self.arms.items():
                out.append(f"| {_line(name)} | {a['n']} | {a['mean']:.6g} | {a['effect']:.6g} "
                           f"| {a['p']:.4g} | {a['p_adjusted']:.4g} "
                           f"| {'PASS' if a['passed'] else 'FAIL'} |")
            out += ["", "| arm | null | p | effect | n | detail |", "|---|---|---|---|---|---|"]
            for name, a in self.arms.items():
                for test, t in a["tests"].items():
                    out.append(f"| {_line(name)} | {_line(test)} | {t['p']:.4g} "
                               f"| {t['effect']:.6g} | {a['n']} | {_line(t['detail'])} |")
        if self.notes:
            out += ["", "## Reason" if self.status == "INVALID" else "## Notes", "",
                    _line(self.notes)]
        if self.provenance:
            out += ["", "## Provenance", ""]
            out += [f"- {_line(k)}: {_line(v)}" for k, v in self.provenance.items()]
        return "\n".join(out) + "\n"
