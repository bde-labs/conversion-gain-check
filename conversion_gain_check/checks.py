import datetime
from fractions import Fraction
from typing import Dict, List, NamedTuple, Optional, Set

from .model import Finding, Payment, Replacement, Worksheet
from .rules import RELATED_LIMIT, add_years, fmt, period_years, recognized_gain, split_basis, year_end_after

ZERO = Fraction(0)


class Window(NamedTuple):
    gain_date: Optional[datetime.date]
    year_end: Optional[datetime.date]
    years: int
    deadline: Optional[datetime.date]


def add(out: List[Finding], check: str, severity: str, message: str) -> None:
    out.append(Finding(check, severity, message))


def compare(out: List[Finding], check: str, label: str, expected: Fraction, stated: Optional[Fraction]) -> None:
    if stated is None:
        add(out, check, "info", "%s %s (not stated)" % (label, fmt(expected)))
    else:
        add(out, check, "info" if stated == expected else "error", "%s %s vs stated %s" % (label, fmt(expected), fmt(stated)))


def counts(ws: Worksheet, p: Payment) -> bool:
    if p.category in ("interest", "relocation"):
        return False
    return not (p.category == "unscheduled_contents" and ws.use == "main_home" and ws.disaster)


def find_window(ws: Worksheet, counted: List[Payment]) -> Window:
    years = period_years(ws.use, ws.kind, ws.disaster)
    running = ZERO
    for p in sorted(counted, key=lambda x: x.date):
        running += p.amount
        if running > ws.basis:
            end = year_end_after(p.date, ws.year_end)
            return Window(p.date, end, years, ws.extended if ws.extended is not None else add_years(end, years))
    return Window(None, None, years, ws.extended)


def reasons(ws: Worksheet, r: Replacement, start: datetime.date, w: Window, in_scope: bool) -> List[str]:
    out: List[str] = []
    if r.acquired < start:
        out.append("acquired before the earlier of the threat and event dates")
    if w.deadline is not None and r.acquired > w.deadline:
        out.append("acquired after the deadline")
    if w.deadline is not None and r.completed is not None and r.completed > w.deadline:
        out.append("completed after the deadline")
    if in_scope and r.related:
        window_ok = r.unrelated_on is not None and start <= r.unrelated_on and (w.deadline is None or r.unrelated_on <= w.deadline)
        if not window_ok:
            out.append("bought from a related person (1033(i))")
    return out


def evaluate(ws: Worksheet) -> List[Finding]:
    out: List[Finding] = []
    st = ws.stated
    counted = [p for p in ws.payments if counts(ws, p)]
    paid = sum((p.amount for p in counted), ZERO)
    left_out = sum((p.amount for p in ws.payments), ZERO) - paid
    realized = max(paid - ws.expenses - ws.assessment, ZERO)
    gain = max(realized - ws.basis, ZERO)

    # amount-realized
    add(out, "amount-realized", "info", "AR %s from payments %s less expenses %s and assessment %s (left out %s), basis %s" % (
        fmt(realized), fmt(paid), fmt(ws.expenses), fmt(ws.assessment), fmt(left_out), fmt(ws.basis)))
    compare(out, "amount-realized", "gain", gain, st.gain)
    if gain == 0:
        add(out, "amount-realized", "info", "no gain: nothing to postpone")

    # exclusion-first
    excluded = min(ws.excluded, gain) if ws.use == "main_home" else ZERO
    if ws.use != "main_home" and ws.excluded > 0:
        add(out, "exclusion-first", "error", "excluded_121_gain %s vs 0.00 for a property that is not a main home" % fmt(ws.excluded))
    elif ws.excluded > gain and ws.use == "main_home":
        add(out, "exclusion-first", "warn", "excluded_121_gain %s is more than the gain %s; only the gain is excluded" % (fmt(ws.excluded), fmt(gain)))
    realized2, gain2 = realized - excluded, gain - excluded
    add(out, "exclusion-first", "info", "AR' %s and gain' %s after the 121 exclusion %s" % (fmt(realized2), fmt(gain2), fmt(excluded)))

    # replacement-window
    w = find_window(ws, counted)
    start = min(ws.event, ws.threat) if ws.threat is not None else ws.event
    in_scope = ws.taxpayer in ("c_corp", "partnership_c_controlled") or gain + sum(ws.others, ZERO) > RELATED_LIMIT
    why = {r.id: reasons(ws, r, start, w, in_scope) for r in ws.replacements}
    if w.gain_date is None or w.year_end is None:
        add(out, "replacement-window", "info", "no payment brings receipts above the basis: no gain year")
        if st.deadline is not None:
            add(out, "replacement-window", "warn", "stated deadline %s but there is no gain year" % st.deadline)
    else:
        add(out, "replacement-window", "info", "gain year ends %s (receipts pass the basis on %s), %d-year period%s" % (
            w.year_end, w.gain_date, w.years, ", extended_deadline used" if ws.extended is not None else ""))
        if ws.extended is not None and w.deadline is not None and w.deadline < add_years(w.year_end, w.years):
            add(out, "replacement-window", "error", "extended_deadline %s is before the normal deadline %s" % (ws.extended, add_years(w.year_end, w.years)))
        stated = "(not stated)" if st.deadline is None else "vs stated %s" % st.deadline
        add(out, "replacement-window", "info" if st.deadline in (None, w.deadline) else "error", "deadline %s %s" % (w.deadline, stated))
    for r in ws.replacements:
        others = [x for x in why[r.id] if "related" not in x]
        add(out, "replacement-window", "info" if not others else "warn", "%s %s" % (r.id, "counts" if not others else "does not count: " + ", ".join(others)))

    # related-party
    add(out, "related-party", "info", "%s: gain %s plus other gains %s against %s" % (
        "applies" if in_scope else "does not apply", fmt(gain), fmt(sum(ws.others, ZERO)), fmt(RELATED_LIMIT)))
    for r in ws.replacements:
        if in_scope and r.related:
            bad = any("related" in x for x in why[r.id])
            add(out, "related-party", "error" if bad else "info", "%s from a related person %s" % (r.id, "does not qualify" if bad else "qualifies: the seller bought from an unrelated person in the window"))

    # recognized-and-basis
    good = [r for r in ws.replacements if not why[r.id]]
    good_ids = {r.id for r in good}
    cost = sum((r.cost for r in good), ZERO)
    recognized = recognized_gain(gain2, realized2, cost)
    postponed = gain2 - recognized
    alt_recognized = recognized_gain(gain, realized, cost)
    alt = (alt_recognized, gain - alt_recognized, cost - (gain - alt_recognized))
    stated_total = sum((st.bases[r.id] for r in good), ZERO) if good and all(r.id in st.bases for r in good) else None
    blamed: Set[str] = set()
    if excluded > 0:
        for label, mine, theirs, stated in (("recognized", recognized, alt[0], st.recognized), ("postponed", postponed, alt[1], st.postponed),
                                            ("total basis", cost - postponed, alt[2], stated_total)):
            if stated is not None and stated == theirs and stated != mine:
                blamed.add(label)
                add(out, "exclusion-first", "error", "%s %s vs stated %s, which is the 1033-before-121 order" % (label, fmt(mine), fmt(stated)))
    if "recognized" in blamed:
        add(out, "recognized-and-basis", "info", "recognized %s (compared under exclusion-first)" % fmt(recognized))
    else:
        compare(out, "recognized-and-basis", "recognized", recognized, st.recognized)
    if "postponed" in blamed:
        add(out, "recognized-and-basis", "info", "postponed %s (compared under exclusion-first)" % fmt(postponed))
    else:
        compare(out, "recognized-and-basis", "postponed", postponed, st.postponed)
    shares, residue, big = split_basis([r.cost for r in good], cost - postponed)
    basis: Dict[str, Fraction] = {r.id: r.cost for r in ws.replacements}
    basis.update({r.id: shares[i] for i, r in enumerate(good)})
    add(out, "recognized-and-basis", "info", "total basis %s (cost %s less postponed %s)" % (fmt(cost - postponed), fmt(cost), fmt(postponed)))
    if residue != 0:
        if big is not None:
            add(out, "recognized-and-basis", "info", "rounding residue %s goes to %s, the largest cost" % (fmt(residue), good[big].id))
        else:
            add(out, "recognized-and-basis", "info", "rounding residue %s distributed across rounded-up replacements to keep bases nonnegative" % fmt(residue))
    for r in ws.replacements:
        got = st.bases.get(r.id)
        if got is not None and r.id in good_ids and "total basis" in blamed and got != basis[r.id]:
            continue
        if got is not None and r.id in good_ids and got != basis[r.id] and abs(got - basis[r.id]) <= Fraction(1, 100) and stated_total == cost - postponed:
            add(out, "recognized-and-basis", "warn", "%s basis %s vs stated %s, a rounding cent" % (r.id, fmt(basis[r.id]), fmt(got)))
        else:
            compare(out, "recognized-and-basis", "%s basis" % r.id, basis[r.id], got)
    return out
