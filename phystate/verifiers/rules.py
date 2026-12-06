"""Rule verifier: user-supplied threshold rules for any variable from any source.

This is how IoT sensors, drone products and enterprise records feed a verdict without
new code. The rules are yours: this project does not validate them.

Rule keys
---------
id            label shown in the result
variable      variable name as produced by the adapter
source_kind   optional (string or list) to restrict which sources the rule reads
window_days   [start, end] in days since the claimed planting date
stat          mean | min | max | sum | count | last
op            >= | <= | > | <
value         number to compare against
min_obs       default 1; fewer observations in the window -> inconclusive
on_fail       "contradicts" (default) or "inconclusive"
role          "secondary" (default) or "primary"
"""

from __future__ import annotations

import operator

import numpy as np

from ..schema import Assessment, Status
from .base import Verifier

_OPS = {">=": operator.ge, "<=": operator.le, ">": operator.gt, "<": operator.lt}
_STATS = {
    "mean": np.mean, "min": np.min, "max": np.max, "sum": np.sum,
    "count": lambda a: float(len(a)), "last": lambda a: a[-1],
}


def validate_rule(rule: dict) -> None:
    for key in ("id", "variable", "window_days", "stat", "op", "value"):
        if key not in rule:
            raise ValueError(f"rule {rule.get('id', rule)} is missing '{key}'")
    if rule["stat"] not in _STATS:
        raise ValueError(f"rule {rule['id']}: stat must be one of {sorted(_STATS)}")
    if rule["op"] not in _OPS:
        raise ValueError(f"rule {rule['id']}: op must be one of {sorted(_OPS)}")
    if rule.get("on_fail", "contradicts") not in ("contradicts", "inconclusive"):
        raise ValueError(f"rule {rule['id']}: on_fail must be 'contradicts' or 'inconclusive'")
    if rule.get("role", "secondary") not in ("primary", "secondary"):
        raise ValueError(f"rule {rule['id']}: role must be 'primary' or 'secondary'")


class RulesVerifier(Verifier):
    name = "rule"

    def assess(self, claim, evidence, cfg, ctx):
        out = []
        for rule in cfg.get("rules", []):
            validate_rule(rule)
            role = rule.get("role", "secondary")
            kinds = rule.get("source_kind")
            kinds = [kinds] if isinstance(kinds, str) else kinds
            matched = [e for e in evidence if e.variable == rule["variable"]
                       and (not kinds or e.kind.value in kinds)]
            label = f"rule:{rule['id']}"
            if not matched:
                out.append(Assessment(label, role, Status.INCONCLUSIVE,
                                      f"no evidence for variable '{rule['variable']}'",
                                      [], {"reason": "no_evidence"}))
                continue
            a, b = rule["window_days"]
            for ev in matched:
                d = ev.days_since(claim.planting_date)
                vals = ev.values[(d >= a) & (d <= b)]
                details = {"n_obs": int(vals.size), "window_days": [a, b]}
                if vals.size < rule.get("min_obs", 1):
                    details["reason"] = "coverage"
                    out.append(Assessment(label, role, Status.INCONCLUSIVE,
                                          f"{ev.source_id}: {vals.size} observation(s) in window, need "
                                          f"{rule.get('min_obs', 1)}", [ev.source_id], details))
                    continue
                observed = float(_STATS[rule["stat"]](vals))
                details["observed"] = round(observed, 4)
                ok = bool(_OPS[rule["op"]](observed, rule["value"]))
                text = (f"{ev.source_id}: {rule['stat']}({rule['variable']}) over days {a}-{b} = "
                        f"{observed:.3g}, required {rule['op']} {rule['value']}")
                if ok:
                    details["reason"] = "rule_met"
                    out.append(Assessment(label, role, Status.SUPPORTS, text + " (met)", [ev.source_id], details))
                else:
                    details["reason"] = "rule_failed"
                    status = Status(rule.get("on_fail", "contradicts"))
                    out.append(Assessment(label, role, status, text + " (not met)", [ev.source_id], details))
        return out
