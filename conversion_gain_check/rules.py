"""IRC 1033 arithmetic: 26 U.S.C. 1033(a)(2), (b)(2), (g)(4), (h)(1), (i); 121(d)(5)(B); IRS Pubs. 544 and 547."""
import datetime
from fractions import Fraction
from typing import List, Optional, Tuple

RELATED_LIMIT = Fraction(100000)


def cents(x: Fraction) -> Fraction:
    return Fraction((x * 100 * 2 + 1) // 2, 100)


def fmt(x: Fraction) -> str:
    n = abs(int(cents(x) * 100))
    return "%s%d.%02d" % ("-" if x < 0 and n else "", n // 100, n % 100)


def year_end_after(d: datetime.date, year_end: Tuple[int, int]) -> datetime.date:
    """The last day of the tax year that contains d."""
    end = datetime.date(d.year, year_end[0], year_end[1])
    return end if d <= end else datetime.date(d.year + 1, year_end[0], year_end[1])


def add_years(d: datetime.date, years: int) -> datetime.date:
    return datetime.date(d.year + years, d.month, d.day)


def period_years(use: str, kind: str, disaster: bool) -> int:
    """4 for a main home in a federally declared disaster, 3 for condemned business or investment real estate, else 2."""
    if use == "main_home" and disaster:
        return 4
    if kind == "condemnation" and use == "business_or_investment_realty":
        return 3
    return 2


def recognized_gain(gain: Fraction, realized: Fraction, cost: Fraction) -> Fraction:
    """Gain recognized = the smaller of the gain and the amount realized not reinvested."""
    return min(gain, max(realized - cost, Fraction(0))) if gain > 0 else Fraction(0)


def split_basis(costs: List[Fraction], total_basis: Fraction) -> Tuple[List[Fraction], Fraction, Optional[int]]:
    """Share the basis by cost, rounding each half up; the cent residue goes to the largest cost unless negative residue would drop it below zero."""
    total = sum(costs, Fraction(0))
    if total == 0:
        return [Fraction(0) for _ in costs], Fraction(0), None
    exact = [c * total_basis / total for c in costs]
    shares = [cents(x) for x in exact]
    residue = total_basis - sum(shares, Fraction(0))
    big = max(range(len(costs)), key=lambda i: (costs[i], -i))
    if residue != 0:
        if shares[big] + residue >= 0:
            shares[big] += residue
        else:
            remaining = -residue
            penny = Fraction(1, 100)
            rounded_up = [i for i in range(len(costs)) if shares[i] > exact[i]]
            rounded_up.sort(key=lambda i: (-(shares[i] - exact[i]), costs[i], -i))
            for i in rounded_up:
                if remaining <= 0:
                    break
                take = min(shares[i], penny, remaining)
                shares[i] -= take
                remaining -= take
            if remaining > 0:
                for i in sorted(range(len(costs)), key=lambda i: (costs[i], -i)):
                    if remaining <= 0:
                        break
                    take = min(shares[i], remaining)
                    shares[i] -= take
                    remaining -= take
            return shares, residue, None
    return shares, residue, big
