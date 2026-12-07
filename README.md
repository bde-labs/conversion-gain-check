# conversion-gain-check

Recheck the arithmetic and replacement deadline on a made-up involuntary-conversion worksheet.

[![Checks](https://github.com/bde-labs/conversion-gain-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/conversion-gain-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own files
uvx --from git+https://github.com/bde-labs/conversion-gain-check conversion-gain-check path/to/worksheet.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/conversion-gain-check
conversion-gain-check path/to/worksheet.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/conversion-gain-check.git && cd conversion-gain-check
python3 -B -m conversion_gain_check samples/cottage.json
```

The bundled sample exits 0:

```
samples/cottage.json amount-realized info: AR 146000.00 from payments 146000.00 less expenses 0.00 and assessment 0.00 (left out 0.00), basis 18000.00
samples/cottage.json amount-realized info: gain 128000.00 vs stated 128000.00
samples/cottage.json exclusion-first info: AR' 146000.00 and gain' 128000.00 after the 121 exclusion 0.00
samples/cottage.json replacement-window info: gain year ends 2026-12-31 (receipts pass the basis on 2026-02-01), 2-year period
samples/cottage.json replacement-window info: deadline 2028-12-31 vs stated 2028-12-31
samples/cottage.json replacement-window info: R1 counts
samples/cottage.json related-party info: applies: gain 128000.00 plus other gains 0.00 against 100000.00
samples/cottage.json recognized-and-basis info: recognized 2000.00 vs stated 2000.00
samples/cottage.json recognized-and-basis info: postponed 126000.00 vs stated 126000.00
samples/cottage.json recognized-and-basis info: total basis 18000.00 (cost 144000.00 less postponed 126000.00)
samples/cottage.json recognized-and-basis info: R1 basis 18000.00 vs stated 18000.00
files: 1, errors: 0, warnings: 0
```

This is an engineering checker on **made-up** involuntary-conversion worksheets (26 U.S.C. 1033). It is not legal, tax or financial advice. It redoes the arithmetic and the deadline of one worksheet and compares them with the figures the worksheet states. The rules are restated by section number from 26 U.S.C. 1033, 26 U.S.C. 121(d)(5)(B) and IRS Pubs. 544 and 547; no text is copied. Python 3 standard library only, no network, no files written.

## Use

    python3 -B -m conversion_gain_check WORKSHEET_FILE [WORKSHEET_FILE ...]
    bash check

A worksheet is JSON (see `samples/`). Money is a decimal string with at most 2 decimals; a float literal, an unknown key or a bad date exits 2. Output is one line per finding, `<file> <check-id> <severity>: <expected> vs <stated>`, then `files: N, errors: X, warnings: W`. The optional `stated` object holds the figures the worksheet claims (`gain`, `recognized`, `postponed`, `deadline`, `bases`); a figure that is not stated is reported as `(not stated)`. Exit 0 with no `error`, 1 with at least one, 2 for bad input or usage.

## Checks

- `amount-realized`: the amount realized is the payments counted (award, other, and unscheduled contents unless the property is a main home in a federally declared disaster; interest and relocation are left out) less `expenses` and `special_assessment_retained`. Payments to the owner, the lienholder and for taxes all count. Gain is the amount realized less `adjusted_basis`, not below 0.
- `exclusion-first`: for a main home the `excluded_121_gain` comes off both the amount realized and the gain before 1033 is applied. A stated recognized gain, postponed gain or total basis that matches the 1033-then-121 order instead is one `error`. An exclusion on any other property is an `error`.
- `replacement-window`: the gain year is the tax year holding the first payment (by date) at which running receipts pass the basis. The deadline is the end of that year plus 4 years (main home in a federally declared disaster), 3 years (condemnation of business or investment real estate) or 2 years, or `extended_deadline` when given. A replacement counts only if acquired on or after the earlier of the event and threat dates, on or before the deadline, and, if `completed_on` is given, completed by the deadline.
- `related-party`: applies to a C corporation, a partnership with C-corporation control, or anyone whose gain plus `other_realized_gains_this_year` is more than 100,000.00. A replacement bought from a related person then does not count unless `related_seller_bought_from_unrelated_on` falls inside the window.
- `recognized-and-basis`: recognized gain is the smaller of the gain after exclusion and the amount realized after exclusion less the cost of the qualifying replacements, not below 0. Postponed gain is the rest. Total basis is the total cost less postponed gain, split by cost; the cent residue goes to the largest cost (the first on a tie), or is distributed across rounded-up replacements if taking it from one would make its basis negative, and a stated basis one cent off the split is a `warn`.

## Open facts and the choices made here

Treas. Reg. 1.1033(a)-2 was not read. Disaster extensions by IRS notice are an input (`extended_deadline`), not looked up. Cash-basis timing is assumed. Which property gets a rounding cent is this tool's convention, not a rule. Replacement property held on the disposition date and the purchase of corporate control are not modelled. Every listed replacement is assumed to qualify by type. Out of scope: computing the 121 exclusion, 1031 exchanges, loss deductions, livestock, stock basis cuts, depreciation recapture and state tax.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/conversion-gain-check/issues) or start a [discussion](https://github.com/bde-labs/conversion-gain-check/discussions). Run `bash check` from the repository root to verify all tests offline.
