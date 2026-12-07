import contextlib
import io
import json
import os
import unittest
from fractions import Fraction
from typing import Any, Dict, List, Optional

from conversion_gain_check.checks import evaluate
from conversion_gain_check.cli import main
from conversion_gain_check.model import InputError, load_worksheet
from conversion_gain_check.rules import fmt, split_basis

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pay(date: str, amount: str, paid_to: str = "owner", category: str = "award") -> Dict[str, Any]:
    return {"date": date, "amount": amount, "paid_to": paid_to, "category": category}


def rep(rid: str, acquired: str, cost: str, related: bool = False, **more: Any) -> Dict[str, Any]:
    o: Dict[str, Any] = {"id": rid, "acquired_on": acquired, "cost": cost, "from_related_person": related}
    o.update(more)
    return o


def sheet(basis: str = "18000.00", payments: Optional[List[Dict[str, Any]]] = None, reps: Optional[List[Dict[str, Any]]] = None, **more: Any) -> Dict[str, Any]:
    o: Dict[str, Any] = {
        "kind": "casualty", "property_use": "personal", "federally_declared_disaster": False, "taxpayer_type": "individual", "tax_year_end_month_day": "12-31",
        "event_date": "2026-01-10", "adjusted_basis": basis, "payments": payments or [pay("2026-02-01", "146000.00")], "expenses": "0.00",
        "special_assessment_retained": "0.00", "excluded_121_gain": "0.00", "other_realized_gains_this_year": [],
        "replacements": reps if reps is not None else [rep("R1", "2026-06-01", "144000.00")]}
    o.update(more)
    return o


def lines(o: Dict[str, Any]) -> List[str]:
    return [f.line("x") for f in evaluate(load_worksheet(json.dumps(o).encode("utf-8")))]


def has(out: List[str], text: str) -> bool:
    return any(text in x for x in out)


def run(args: List[str]) -> List[Any]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return [code, out.getvalue(), err.getvalue()]


class ConversionGainTests(unittest.TestCase):
    def test_pub_547_examples(self) -> None:
        out = lines(sheet())
        for text in ("gain 128000.00", "recognized 2000.00", "postponed 126000.00", "R1 basis 18000.00", "deadline 2028-12-31"):
            self.assertTrue(has(out, text), text)
        rental = lines(sheet("62000.00", [pay("2026-02-01", "67000.00")], [rep("R1", "2026-06-01", "110000.00")]))
        self.assertTrue(has(rental, "total basis 105000.00"))
        theft = lines(sheet(kind="theft", payments=[pay("2026-01-22", "146000.00")]))
        self.assertTrue(has(theft, "deadline 2028-12-31"))
        storm = sheet(payments=[pay("2025-12-10", "146000.00")], event_date="2025-12-01")
        self.assertTrue(has(lines(storm), "deadline 2027-12-31"))
        storm.update({"property_use": "main_home", "federally_declared_disaster": True})
        self.assertTrue(has(lines(storm), "deadline 2029-12-31"))
        tornado = sheet("100000.00", [pay("2026-02-01", "215000.00"), pay("2026-02-01", "25000.00", category="unscheduled_contents")], property_use="main_home",
                        federally_declared_disaster=True)
        self.assertTrue(has(lines(tornado), "AR 215000.00 from payments 215000.00"))
        tornado["federally_declared_disaster"] = False
        self.assertTrue(has(lines(tornado), "AR 240000.00 from payments 240000.00"))

    def test_pub_544_examples(self) -> None:
        paid = [pay("2026-02-01", "148000.00"), pay("2026-02-01", "50000.00", "lienholder"), pay("2026-02-01", "2000.00", "taxes"),
                pay("2026-02-01", "900.00", category="interest"), pay("2026-02-01", "700.00", category="relocation")]
        self.assertTrue(has(lines(sheet("150000.00", paid)), "AR 200000.00 from payments 200000.00 less expenses 0.00 and assessment 0.00 (left out 1600.00)"))
        small = sheet("1000.00", [pay("2026-02-01", "5000.00")], expenses="300.00", special_assessment_retained="700.00")
        self.assertTrue(has(lines(small), "AR 4000.00 from payments 5000.00 less expenses 300.00 and assessment 700.00"))
        threat = sheet("100000.00", [pay("2025-10-01", "150000.00")], [rep("R1", "2024-06-05", "150000.00")], event_date="2025-09-04", threat_date="2024-04-03")
        self.assertTrue(has(lines(threat), "R1 counts"))
        threat["threat_date"] = "2024-07-01"
        self.assertTrue(has(lines(threat), "R1 does not count: acquired before the earlier of the threat and event dates"))

    def test_exclusion_first_ordering(self) -> None:
        o = sheet("100000.00", [pay("2026-02-01", "700000.00")], [rep("R1", "2026-06-01", "650000.00")], property_use="main_home", excluded_121_gain="250000.00")
        out = lines(o)
        self.assertTrue(has(out, "recognized 0.00 (not stated)"))
        self.assertTrue(has(out, "total basis 300000.00 (cost 650000.00 less postponed 350000.00)"))
        o["stated"] = {"bases": {"R1": "100000.00"}}
        self.assertTrue(has(lines(o), "exclusion-first error: total basis 300000.00 vs stated 100000.00, which is the 1033-before-121 order"))
        o["stated"] = {"bases": {"R1": "300000.00"}}
        self.assertFalse(has(lines(o), " error: "))
        o["replacements"] = [rep("R1", "2026-06-01", "400000.00")]
        del o["stated"]
        out = lines(o)
        self.assertTrue(has(out, "recognized 50000.00 (not stated)"))
        self.assertTrue(has(out, "R1 basis 100000.00 (not stated)"))
        o["stated"] = {"recognized": "300000.00", "postponed": "999.00"}
        out = lines(o)
        self.assertTrue(has(out, "exclusion-first error: recognized 50000.00 vs stated 300000.00, which is the 1033-before-121 order"))
        self.assertTrue(has(out, "recognized-and-basis info: recognized 50000.00 (compared under exclusion-first)"))
        self.assertTrue(has(out, "recognized-and-basis error: postponed 300000.00 vs stated 999.00"))
        o["replacements"] = [rep("R1", "2026-06-01", "650000.00")]
        o["stated"] = {"recognized": "999.00", "postponed": "550000.00"}
        out = lines(o)
        self.assertTrue(has(out, "exclusion-first error: postponed 350000.00 vs stated 550000.00, which is the 1033-before-121 order"))
        self.assertTrue(has(out, "recognized-and-basis error: recognized 0.00 vs stated 999.00"))
        self.assertTrue(has(out, "recognized-and-basis info: postponed 350000.00 (compared under exclusion-first)"))
        o["stated"] = {"recognized": "999.00", "bases": {"R1": "100000.00"}}
        out = lines(o)
        self.assertTrue(has(out, "exclusion-first error: total basis 300000.00 vs stated 100000.00, which is the 1033-before-121 order"))
        self.assertTrue(has(out, "recognized-and-basis error: recognized 0.00 vs stated 999.00"))
        del o["stated"]
        o["property_use"] = "personal"
        self.assertTrue(has(lines(o), "exclusion-first error: excluded_121_gain 250000.00 vs 0.00"))

    def test_replacement_window(self) -> None:
        pays = [pay("2025-11-20", "120000.00"), pay("2026-01-15", "50000.00"), pay("2026-03-02", "40000.00")]
        o = sheet("180000.00", pays, [rep("R1", "2026-09-01", "210000.00")], event_date="2025-11-01")
        self.assertTrue(has(lines(o), "deadline 2028-12-31 (not stated)"))
        o["stated"] = {"deadline": "2027-12-31"}
        self.assertTrue(has(lines(o), "replacement-window error: deadline 2028-12-31 vs stated 2027-12-31"))
        fiscal = sheet("100000.00", [pay("2026-02-01", "150000.00")], [rep("R1", "2026-09-01", "150000.00")], kind="condemnation",
                       property_use="business_or_investment_realty", tax_year_end_month_day="06-30")
        self.assertTrue(has(lines(fiscal), "deadline 2029-06-30"))
        late = sheet(reps=[rep("R1", "2029-01-01", "100.00", completed_on="2029-02-01"), rep("R2", "2027-01-01", "100.00", completed_on="2029-02-01")])
        out = lines(late)
        self.assertTrue(has(out, "R1 does not count: acquired after the deadline"))
        self.assertTrue(has(out, "R2 does not count: completed after the deadline"))
        o["extended_deadline"] = "2029-12-31"
        self.assertTrue(has(lines(o), "replacement-window error: deadline 2029-12-31 vs stated 2027-12-31"))
        o["extended_deadline"] = "2028-06-30"
        self.assertTrue(has(lines(o), "extended_deadline 2028-06-30 is before the normal deadline 2028-12-31"))
        o["payments"] = [pay("2026-01-01", "10.00")]
        self.assertTrue(has(lines(o), "no payment brings receipts above the basis: no gain year"))

    def test_basis_split_cent_residue(self) -> None:
        costs = [Fraction("123456.78"), Fraction("76543.21"), Fraction("33333.33")]
        shares, residue, big = split_basis(costs, Fraction("133333.32"))
        self.assertEqual([fmt(s) for s in shares], ["70546.72", "43738.98", "19047.62"])
        self.assertEqual((fmt(residue), big, fmt(sum(shares, Fraction(0)))), ("-0.01", 0, "133333.32"))
        reps = [rep("R1", "2026-05-01", "123456.78"), rep("R2", "2026-06-01", "76543.21"), rep("R3", "2026-07-01", "33333.33")]
        o = sheet("100000.00", [pay("2026-02-01", "200000.00")], reps)
        out = lines(o)
        self.assertTrue(has(out, "total basis 133333.32 (cost 233333.32 less postponed 100000.00)"))
        self.assertTrue(has(out, "rounding residue -0.01 goes to R1, the largest cost"))
        o["stated"] = {"bases": {"R1": "70546.73", "R2": "43738.98", "R3": "19047.62"}}
        self.assertTrue(has(lines(o), "recognized-and-basis error: R1 basis 70546.72 vs stated 70546.73"))
        o["stated"] = {"bases": {"R1": "70546.73", "R2": "43738.97", "R3": "19047.62"}}
        self.assertTrue(has(lines(o), "recognized-and-basis warn: R1 basis 70546.72 vs stated 70546.73, a rounding cent"))
        o["stated"] = {"bases": {"R1": "70000.00", "R2": "43738.98", "R3": "19047.62"}}
        self.assertTrue(has(lines(o), "recognized-and-basis error: R1 basis 70546.72 vs stated 70000.00"))

    def test_basis_split_never_negative(self) -> None:
        costs = [Fraction("1000.00")] * 20
        shares, residue, big = split_basis(costs, Fraction("0.10"))
        self.assertIsNone(big)
        self.assertEqual(fmt(residue), "-0.10")
        self.assertEqual(fmt(sum(shares, Fraction(0))), "0.10")
        self.assertTrue(all(s >= 0 for s in shares))
        self.assertEqual([fmt(s) for s in shares], ["0.01"] * 10 + ["0.00"] * 10)
        reps = [rep("R%d" % (i + 1), "2026-06-01", "1000.00") for i in range(20)]
        stated_bases = {"R%d" % (i + 1): ("0.01" if i < 10 else "0.00") for i in range(20)}
        o = sheet("0.10", [pay("2026-02-01", "20000.00")], reps, stated={"bases": stated_bases})
        out = lines(o)
        self.assertFalse(has(out, " error: "))
        self.assertFalse(has(out, " warn: "))
        self.assertTrue(has(out, "rounding residue -0.10 distributed across rounded-up replacements to keep bases nonnegative"))
        alt_bases = {"R%d" % (i + 1): ("0.00" if i < 10 else "0.01") for i in range(20)}
        o["stated"] = {"bases": alt_bases}
        out = lines(o)
        self.assertFalse(has(out, " error: "))
        self.assertTrue(has(out, " warn: "))

    def test_rounding_cent_and_exclusion_total_ignore_nonqualifying_replacements(self) -> None:
        reps = [rep("R1", "2026-06-01", "1.00"), rep("R2", "2026-06-02", "1.00"), rep("R3", "2029-06-01", "1.00")]
        o = sheet("0.01", [pay("2026-02-01", "2.00")], reps, stated={"bases": {"R1": "0.01", "R2": "0.00", "R3": "1.00"}})
        out = lines(o)
        self.assertFalse(has(out, " error: "))
        self.assertTrue(has(out, "recognized-and-basis warn: R1 basis 0.00 vs stated 0.01, a rounding cent"))
        self.assertTrue(has(out, "recognized-and-basis warn: R2 basis 0.01 vs stated 0.00, a rounding cent"))
        self.assertTrue(has(out, "recognized-and-basis info: R3 basis 1.00 vs stated 1.00"))
        o["stated"] = {"bases": {"R1": "0.01", "R2": "0.00", "R3": "0.99"}}
        out = lines(o)
        self.assertTrue(has(out, "recognized-and-basis error: R3 basis 1.00 vs stated 0.99"))
        o["stated"] = {"bases": {"R1": "0.01", "R2": "0.00"}}
        out = lines(o)
        self.assertFalse(has(out, " error: "))
        self.assertTrue(has(out, "recognized-and-basis warn: R1 basis 0.00 vs stated 0.01, a rounding cent"))
        ex = sheet("100000.00", [pay("2026-02-01", "700000.00")],
                   [rep("R1", "2026-06-01", "650000.00"), rep("R2", "2029-06-01", "50000.00")],
                   property_use="main_home", excluded_121_gain="250000.00",
                   stated={"bases": {"R1": "100000.00", "R2": "49999.00"}})
        out = lines(ex)
        self.assertTrue(has(out, "exclusion-first error: total basis 300000.00 vs stated 100000.00, which is the 1033-before-121 order"))
        self.assertTrue(has(out, "recognized-and-basis error: R2 basis 50000.00 vs stated 49999.00"))

    def test_related_party(self) -> None:
        gains = sheet("100000.00", [pay("2026-02-01", "170000.00")], [rep("R1", "2026-06-01", "170000.00", True)], other_realized_gains_this_year=["45000.00"])
        self.assertTrue(has(lines(gains), "related-party error: R1 from a related person does not qualify"))
        gains["other_realized_gains_this_year"] = ["30000.00"]
        out = lines(gains)
        self.assertTrue(has(out, "related-party info: does not apply: gain 70000.00 plus other gains 30000.00 against 100000.00"))
        self.assertFalse(has(out, " error: "))
        gains["taxpayer_type"] = "c_corp"
        self.assertTrue(has(lines(gains), "related-party error: R1 from a related person does not qualify"))
        gains["replacements"][0]["related_seller_bought_from_unrelated_on"] = "2027-01-01"
        self.assertTrue(has(lines(gains), "related-party info: R1 from a related person qualifies"))
        gains["replacements"][0]["related_seller_bought_from_unrelated_on"] = "2029-01-01"
        self.assertTrue(has(lines(gains), "related-party error: R1"))

    def test_bad_input(self) -> None:
        good = json.dumps(sheet()).encode("utf-8")
        self.assertRaises(InputError, load_worksheet, good.replace(b'"18000.00"', b"18000.5"))
        for key, value in (("kind", "flood"), ("property_use", "farm"), ("tax_year_end_month_day", "02-30"), ("event_date", "2026-13-01"), ("extra", 1),
                           ("federally_declared_disaster", "yes"), ("other_realized_gains_this_year", ["-1.00"]), ("replacements", [rep("A", "2026-01-01", "0.00")])):
            self.assertRaises(InputError, load_worksheet, json.dumps(sheet(**{key: value})).encode("utf-8"))
        empty = sheet()
        empty["payments"] = []
        self.assertRaises(InputError, load_worksheet, json.dumps(empty).encode("utf-8"))
        self.assertRaises(InputError, load_worksheet, json.dumps(sheet(reps=[rep("A", "2026-01-01", "1.00"), rep("A", "2026-01-01", "1.00")])).encode("utf-8"))
        self.assertRaises(InputError, load_worksheet, json.dumps(sheet(stated={"bases": {"Z": "1.00"}})).encode("utf-8"))
        self.assertRaises(InputError, load_worksheet, b"[1]")
        self.assertRaises(InputError, load_worksheet, bytes([255]))

    def test_cli_and_samples(self) -> None:
        self.assertEqual(run([])[0:2], [2, ""])
        self.assertEqual(run(["--x"])[2], "error: expected one or more worksheet files" + chr(10))
        code, out, err = run([os.path.join(ROOT, "samples", "float.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.endswith("a float literal is not allowed; use a decimal string" + chr(10)))
        self.assertEqual(run([os.path.join(ROOT, "samples", "missing.json")])[0], 2)
        for name, want in (("cottage", 0), ("split", 0), ("ordering_error", 1), ("window_error", 1), ("related_error", 1)):
            code, out, err = run([os.path.join(ROOT, "samples", name + ".json")])
            self.assertEqual(code, want, name)
            self.assertTrue(all(32 <= ord(c) < 127 or c == chr(10) for c in out))


if __name__ == "__main__":
    unittest.main()
