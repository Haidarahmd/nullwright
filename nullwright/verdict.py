"""Verdict objects and the report a reviewer actually reads."""
from dataclasses import dataclass, field, asdict


@dataclass
class Verdict:
    name: str
    passed: bool
    metrics: dict = field(default_factory=dict)
    nulls: dict = field(default_factory=dict)
    notes: str = ""

    def to_dict(self):
        return asdict(self)

    def render(self):
        lines = [f"# Verdict: {self.name}", ""]
        lines.append(f"**Outcome:** {'PASS' if self.passed else 'FAIL'}")
        if self.metrics:
            lines += ["", "## Metrics"]
            lines += [f"- {k}: {v}" for k, v in self.metrics.items()]
        if self.nulls:
            lines += ["", "## Null tests"]
            lines += [f"- {k}: {v}" for k, v in self.nulls.items()]
        if self.notes:
            lines += ["", "## Notes", "", self.notes]
        return "\n".join(lines) + "\n"
