#!/usr/bin/env python3
"""Monthly hosting / API cost model at several user counts, cost per user, and the price
needed for a target gross margin.

Usage:
  python3 cost_model.py usage.json          readable markdown
  python3 cost_model.py usage.json --json   machine-readable JSON

usage.json (see assets/example-usage.json). Prices are INPUTS: look up current prices and
put the source URL and date next to each one.
  user_tiers           monthly active users to model, default [100, 10000, 1000000]
  target_gross_margin  e.g. 0.75 for 75%
  store_fee            share of revenue the store/payment processor keeps, e.g. 0.15
  paying_ratio         share of active users who pay, e.g. 0.05 (default 1.0)
  services: list of
    name        required
    fixed       monthly base fee, or plan steps [[min_users, monthly_fee], ...]
    unit        what is metered, e.g. "GB", "1M tokens", "MAU", "SMS"
    unit_price  price per unit
    per_user    units each active user uses per month
    free_units  units per month included free
    evidence    file:line that drives this cost
    source      pricing page URL and date checked

cost = fixed + max(0, users * per_user - free_units) * unit_price
price = (total / (users * paying_ratio)) / ((1 - store_fee) * (1 - target_gross_margin))
Standard library only.
"""
import argparse
import json
import sys


def fail(msg):
    raise SystemExit("error: " + msg)


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        fail("cannot read %s: %s" % (path, e))
    if not isinstance(cfg, dict) or not isinstance(cfg.get("services"), list) or not cfg["services"]:
        fail("usage file needs a non-empty 'services' list")
    for i, s in enumerate(cfg["services"]):
        if not isinstance(s, dict):
            fail("service #%d must be an object like {\"name\": ..., \"unit_price\": ...}" % (i + 1))
        if not s.get("name"):
            fail("service #%d has no name" % (i + 1))
        for k in ("unit_price", "per_user", "free_units"):
            if not is_num(s.get(k, 0)) or s.get(k, 0) < 0:
                fail("%s: '%s' must be a number >= 0" % (s["name"], k))
        fixed = s.get("fixed", 0)
        if not (is_num(fixed) or (isinstance(fixed, list) and all(isinstance(x, list) and len(x) == 2 and all(map(is_num, x)) for x in fixed))):
            fail("%s: 'fixed' must be a number or [[min_users, monthly_fee], ...]" % s["name"])
    tiers = cfg.get("user_tiers", [1])
    if not isinstance(tiers, list) or not all(is_num(u) and u > 0 for u in tiers):
        fail("'user_tiers' must be a list of user counts > 0, e.g. [100, 10000, 1000000]")
    m = cfg.get("target_gross_margin", 0.7)
    f = cfg.get("store_fee", 0.0)
    p = cfg.get("paying_ratio", 1.0)
    if not (all(map(is_num, (m, f, p))) and 0 <= m < 1 and 0 <= f < 1 and 0 < p <= 1):
        fail("need 0 <= target_gross_margin < 1, 0 <= store_fee < 1, 0 < paying_ratio <= 1")
    return cfg


def fixed_fee(fixed, users):
    if isinstance(fixed, list):
        steps = [fee for min_users, fee in sorted(fixed) if users >= min_users]
        return steps[-1] if steps else 0.0
    return float(fixed or 0)


def service_cost(s, users):
    billable = max(0.0, users * s.get("per_user", 0) - s.get("free_units", 0))
    return fixed_fee(s.get("fixed", 0), users) + billable * s.get("unit_price", 0)


def formula(s):
    parts = []
    fixed = s.get("fixed", 0)
    if isinstance(fixed, list):
        parts.append("plan: " + "; ".join("$%g from %s users" % (fee, "{:,}".format(u)) for u, fee in sorted(fixed)))
    elif fixed:
        parts.append("$%g" % fixed)
    if s.get("unit_price"):
        unit = s.get("unit", "unit")
        usage = "users x %g" % s.get("per_user", 0)
        if s.get("free_units"):
            usage = "(%s - %s free, min 0)" % (usage, "{:,}".format(s["free_units"]))
        parts.append("%s x $%g per %s" % (usage, s["unit_price"], unit))
    return " + ".join(parts) or "$0"


def model(cfg):
    tiers = cfg.get("user_tiers") or [100, 10000, 1000000]
    margin, fee, paying = cfg.get("target_gross_margin", 0.7), cfg.get("store_fee", 0.0), cfg.get("paying_ratio", 1.0)
    rows = [{"name": s["name"], "costs": [round(service_cost(s, u), 4) for u in tiers], "formula": formula(s),
             "evidence": s.get("evidence", ""), "source": s.get("source", "")} for s in cfg["services"]]
    totals = [sum(r["costs"][i] for r in rows) for i in range(len(tiers))]
    per_user = [t / u for t, u in zip(totals, tiers)]
    price = [cpu / paying / ((1 - fee) * (1 - margin)) for cpu in per_user]
    mid = len(tiers) // 2
    drivers = sorted(rows, key=lambda r: -r["costs"][mid])[:5]
    return {"priced_on": cfg.get("priced_on", ""), "tiers": tiers,
            "services": rows, "totals": totals, "cost_per_user": per_user,
            "price_per_paying_user": price, "target_gross_margin": margin, "store_fee": fee, "paying_ratio": paying,
            "top_drivers_at": tiers[mid],
            "top_drivers": [{"name": r["name"], "cost": r["costs"][mid],
                             "share": (r["costs"][mid] / totals[mid]) if totals[mid] else 0, "evidence": r["evidence"]} for r in drivers]}


def money(v):
    return "${:,.2f}".format(v) if abs(v) >= 1 or v == 0 else "${:.4f}".format(v)


def render(res):
    head = ["Service"] + ["{:,} users".format(u) for u in res["tiers"]] + ["Formula"]
    lines = ["# Monthly cost model" + (" (prices as of %s)" % res["priced_on"] if res["priced_on"] else ""), "",
             "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in res["services"]:
        lines.append("| " + " | ".join([r["name"]] + [money(c) for c in r["costs"]] + [r["formula"]]) + " |")
    lines.append("| **Total** | " + " | ".join("**%s**" % money(t) for t in res["totals"]) + " | |")
    lines.append("| Cost per active user | " + " | ".join(money(c) for c in res["cost_per_user"]) + " | |")
    lines.append("| Price per paying user for %d%% gross margin | " % round(res["target_gross_margin"] * 100) +
                 " | ".join(money(p) for p in res["price_per_paying_user"]) + " | store fee %d%%, %g%% of users pay |"
                 % (round(res["store_fee"] * 100), res["paying_ratio"] * 100))
    lines += ["", "## Biggest costs at {:,} users".format(res["top_drivers_at"]), ""]
    lines += ["%d. %s: %s/month (%d%%)%s" % (i + 1, d["name"], money(d["cost"]), round(d["share"] * 100),
                                             " - driven by " + d["evidence"] if d["evidence"] else "")
              for i, d in enumerate(res["top_drivers"])]
    lines += ["", "Estimate, not a quote. Re-check every unit price against the provider's pricing page."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("usage", help="usage JSON file (see assets/example-usage.json)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    args = ap.parse_args(argv)
    res = model(load(args.usage))
    print(json.dumps(res, indent=2) if args.json else render(res))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
