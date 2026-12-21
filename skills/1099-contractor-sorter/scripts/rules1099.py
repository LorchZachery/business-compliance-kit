"""1099 rules: federal thresholds by payment year, due dates, and state thresholds.

Checked 2026-12-20. Sources are in references/rules.md. Update RULES_CHECKED and the tables when the IRS
announces the inflation-adjusted figure for 2027 payments.
"""
import datetime as dt

RULES_CHECKED = "2026-12-20"

# Federal minimum per payee per calendar year, by the year the payment was made (IRC 6041(a) as amended by
# P.L. 119-21 sec. 70433: $2,000 for payments after 2025, indexed for inflation after 2026).
FEDERAL = {
    "nec": {"label": "1099-NEC box 1 (nonemployee compensation)", "old": 600, "new": 2000},
    "rent": {"label": "1099-MISC box 1 (rents)", "old": 600, "new": 2000},
    "medical": {"label": "1099-MISC box 6 (medical and health care payments)", "old": 600, "new": 2000},
    "other": {"label": "1099-MISC box 3 (other income, prizes, awards)", "old": 600, "new": 2000},
    "royalty": {"label": "1099-MISC box 2 (royalties)", "old": 10, "new": 10},
    "attorney_proceeds": {"label": "1099-MISC box 10 (gross proceeds paid to an attorney)", "old": 600, "new": 600},
}
FORM_OF = {"nec": "1099-NEC", "rent": "1099-MISC", "medical": "1099-MISC", "other": "1099-MISC",
           "royalty": "1099-MISC", "attorney_proceeds": "1099-MISC"}


def federal_threshold(kind, year):
    """Return (amount, note). note is non-empty when the figure is a guess for a future year."""
    row = FEDERAL[kind]
    if year <= 2025:
        return row["old"], ""
    if year == 2026 or row["new"] == row["old"]:
        return row["new"], ""
    return row["new"], (f"The ${row['new']:,} figure is indexed for inflation for {year} payments; the IRS had not "
                        f"announced the {year} amount when these rules were checked ({RULES_CHECKED}). Check it.")


# State rules for 1099-NEC / 1099-MISC. threshold None = follows federal. filing: yes | withholding | no | no_tax.
# official=True means the figure was read on the state's own site or code; False = secondary source, verify.
STATES = {
    "AL": ("yes", 1500, True, "Ala. Admin. Code r. 810-3-26-.01 ($1,500 nonwage payments by resident payers)"),
    "AK": ("no_tax", None, True, "no personal income tax"),
    "AZ": ("withholding", None, False, "only if Arizona tax was withheld"),
    "AR": ("yes", 2500, True, "Arkansas DFA: $2,500 when no Arkansas tax withheld; any amount if withheld"),
    "CA": ("yes", None, True, "FTB: follows federal; Combined Federal/State Filing counts"),
    "CO": ("withholding", None, False, "only if Colorado tax was withheld"),
    "CT": ("yes", None, False, "follows federal"),
    "DE": ("yes", None, False, "follows federal"),
    "DC": ("yes", 600, True, "DC OTR 1099 e-file specifications: $600 or more (nonresidents only if DC withholding)"),
    "FL": ("no_tax", None, True, "no personal income tax"),
    "GA": ("withholding", None, False, "only if Georgia tax was withheld"),
    "HI": ("yes", 600, False, "HAR ch. 235 / Form N-196; $600 per secondary source"),
    "ID": ("yes", None, False, "follows federal"),
    "IL": ("no", None, True, "IDOR Pub. 110: not filed unless requested"),
    "IN": ("withholding", None, False, "only if Indiana tax was withheld"),
    "IA": ("withholding", None, False, "only if Iowa tax was withheld"),
    "KS": ("yes", None, False, "follows federal"),
    "KY": ("withholding", None, False, "only if Kentucky tax was withheld"),
    "LA": ("yes", None, False, "follows federal"),
    "ME": ("withholding", None, False, "only if Maine tax was withheld"),
    "MD": ("withholding", None, True, "Comptroller: only when Maryland tax was withheld"),
    "MA": ("yes", None, False, "follows federal"),
    "MI": ("yes", None, False, "follows federal"),
    "MN": ("withholding", None, False, "only if Minnesota tax was withheld"),
    "MS": ("yes", 600, True, "MS DOR 89-700-25 (rev. 1/13/2026): required if payments exceed $600"),
    "MO": ("yes", None, False, "follows federal"),
    "MT": ("yes", 600, True, "MT DOR Employer and Information Agent Guide: 1099-NEC/MISC $600"),
    "NE": ("withholding", None, False, "only if Nebraska tax was withheld"),
    "NV": ("no_tax", None, True, "no personal income tax"),
    "NH": ("no_tax", None, True, "no tax on wages"),
    "NJ": ("yes", 1000, True, "NJ-WT / GIT-ER: $1,000 or more, or any NJ tax withheld"),
    "NM": ("no", None, False, "not required"),
    "NY": ("no", None, True, "NYS-50: no state 1099-NEC/MISC filing"),
    "NC": ("withholding", None, False, "only if North Carolina tax was withheld"),
    "ND": ("yes", None, False, "follows federal"),
    "OH": ("withholding", None, False, "only if Ohio tax was withheld"),
    "OK": ("yes", 750, True, "OAC 710:50-3-50: payments totaling $750 or more"),
    "OR": ("yes", None, False, "follows federal"),
    "PA": ("yes", None, False, "follows federal"),
    "RI": ("yes", None, False, "follows federal"),
    "SC": ("withholding", None, False, "only if South Carolina tax was withheld"),
    "SD": ("no_tax", None, True, "no personal income tax"),
    "TN": ("no_tax", None, True, "no tax on wages"),
    "TX": ("no_tax", None, True, "no personal income tax"),
    "UT": ("withholding", None, False, "only if Utah tax was withheld"),
    "VT": ("withholding", None, False, "only if Vermont tax was withheld"),
    "VA": ("withholding", None, False, "only if Virginia tax was withheld"),
    "WA": ("no_tax", None, True, "no personal income tax"),
    "WV": ("withholding", None, False, "only if West Virginia tax was withheld"),
    "WI": ("yes", 600, True, "WI DOR fall 2025 practitioner Q&A Q33 + Pub. 117: stays $600 until state law changes"),
    "WY": ("no_tax", None, True, "no personal income tax"),
}
STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan",
    "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
    "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming",
}
FILING_TEXT = {"yes": "files 1099s with the state", "withholding": "only when state tax was withheld",
               "no": "no state filing for 1099-NEC/MISC", "no_tax": "no state income tax, so no state filing"}


# States whose rule is "exceeds" the amount rather than "or more".
OVER_STATES = {"MS"}


def state_code(s):
    if not s:
        return None
    t = str(s).strip().upper().replace(".", "")
    if t in STATES:
        return t
    for code, name in STATE_NAMES.items():
        if name.upper() == t:
            return code
    return None


def state_rule(code, year):
    """Return dict for a state's rule for payments made in `year`, or None."""
    code = state_code(code)
    if not code:
        return None
    filing, thr, official, source = STATES[code]
    fed, _ = federal_threshold("nec", year)
    if year <= 2025:
        eff = thr if thr is not None else 600
    else:
        eff = thr if thr is not None else fed
    return {"state": code, "name": STATE_NAMES[code], "filing": filing, "filing_text": FILING_TEXT[filing],
            "threshold": eff if filing == "yes" else None, "own_threshold": thr, "official_source": official,
            "source": source, "lower_than_federal": filing == "yes" and eff < fed,
            "strictly_over": code in OVER_STATES}


def state_meets(rule, amount):
    """True if `amount` reaches the state's threshold (Mississippi: must exceed it)."""
    if not rule or rule["threshold"] is None:
        return False
    return amount > rule["threshold"] if rule.get("strictly_over") else amount >= rule["threshold"]


# ---- due dates ----

def _nth_weekday(year, month, weekday, n):
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def federal_holidays(year):
    days = {dt.date(year, 1, 1), _nth_weekday(year, 1, 0, 3), _nth_weekday(year, 2, 0, 3),
            dt.date(year, 4, 16)}  # DC Emancipation Day also moves IRS deadlines
    obs = set()
    for d in days:
        if d.weekday() == 5:
            obs.add(d - dt.timedelta(days=1))
        elif d.weekday() == 6:
            obs.add(d + dt.timedelta(days=1))
        else:
            obs.add(d)
    return obs


def next_business_day(d):
    hol = federal_holidays(d.year)
    while d.weekday() >= 5 or d in hol:
        d += dt.timedelta(days=1)
    return d


def _last_feb(y):
    return dt.date(y, 3, 1) - dt.timedelta(days=1)


def due_dates(tax_year):
    """Federal due dates for forms reporting payments made in tax_year."""
    y = tax_year + 1
    return [
        {"form": "1099-NEC", "what": "copy to the contractor and to the IRS (paper or e-file)",
         "statutory": dt.date(y, 1, 31), "due": next_business_day(dt.date(y, 1, 31)),
         "note": "no automatic extension for 1099-NEC"},
        {"form": "1099-MISC", "what": "copy to the recipient (boxes 1-7, 9, 11-14)",
         "statutory": dt.date(y, 1, 31), "due": next_business_day(dt.date(y, 1, 31)), "note": ""},
        {"form": "1099-MISC", "what": "copy to the recipient when box 8 or 10 has an amount",
         "statutory": dt.date(y, 2, 15), "due": next_business_day(dt.date(y, 2, 15)), "note": ""},
        {"form": "1099-MISC", "what": "to the IRS on paper", "statutory": _last_feb(y),
         "due": next_business_day(_last_feb(y)), "note": "Form 8809 gives an automatic 30-day extension"},
        {"form": "1099-MISC", "what": "to the IRS e-filed (IRIS)", "statutory": dt.date(y, 3, 31),
         "due": next_business_day(dt.date(y, 3, 31)), "note": "Form 8809 gives an automatic 30-day extension"},
    ]
