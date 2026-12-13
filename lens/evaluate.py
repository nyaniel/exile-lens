"""Transparent preferences over real PoB outputs. No fallback gear rating."""
import math

DAMAGE = {"FullDPS": "Full DPS", "MinionDPS": "Minion DPS",
          "CombinedDPS": "Skill DPS", "TotalDPS": "Hit DPS"}
ELEMENTS = ("Fire", "Cold", "Lightning", "Chaos")


def percent(a, b):
    if a is None or b is None or a <= 0 or not all(map(math.isfinite, (a, b))):
        return None
    return (b / a - 1) * 100


def assess(info, item, weight=60):
    before = info["before"]
    key = next((k for k in DAMAGE if before.get(k, 0) > 0), "CombinedDPS")
    choices = []
    for swap in item["swaps"]:
        after = swap["after"]
        dps = percent(before.get(key), after.get(key))
        ehp = percent(before.get("TotalEHP"), after.get("TotalEHP"))
        issues = []
        if item["requiredLevel"] > info["level"]:
            issues.append(f"Requires level {item['requiredLevel']}")
        if item.get("classRestriction") and item["classRestriction"] != info["class"]:
            issues.append("Wrong class")
        for stat in ("Str", "Dex", "Int"):
            short = after.get("Req" + stat, 0) - after.get(stat, 0)
            if short > 0:
                issues.append(f"{stat} short by {short:g}")
        for resource in ("Spirit", "Mana"):
            if after.get(resource + "Unreserved", 0) < 0:
                issues.append(f"Insufficient {resource}")
        if info["disabled"] or dps is None or ehp is None:
            issues.append("Check main skill and defences in PoB")
        if swap["partial"]:
            skipped = swap.get("skippedMod", "")
            issues.append(f"PoB skipped “{skipped}”" if skipped and skipped.isprintable()
                          and skipped != "a modifier" else "PoB skipped a modifier")
        if swap.get("dropsOffhand"):
            issues.append("Removes off-hand")
        for element in ELEMENTS:
            if element == "Chaos" and after.get("ChaosInoculation"):
                continue
            k = element + "Resist"
            if k in before and k in after and after[k] < before[k]:
                issues.append(f"{element} {before[k]:g}% → {after[k]:g}%")
        if after.get("MovementSpeedMod", 0) < before.get("MovementSpeedMod", 0) - 0.001:
            issues.append("Movement speed falls")
        if dps is not None and dps < -0.05:
            issues.append("Damage falls")
        if ehp is not None and ehp < -0.05:
            issues.append("Effective HP falls")
        score = None if dps is None or ehp is None else (weight * dps + (100 - weight) * ehp) / 100
        if issues:
            verdict = "Review"
        elif score > 0.05:
            verdict = "Upgrade"
        else:
            verdict = "Sidegrade"
        reference = "export"
        if info.get("guide"):
            reference = "worn" if swap["slot"] in info.get("worn", ()) else "guide"
        if reference != "guide" and swap.get("sameItem") and item["requiredLevel"] <= info["level"]:
            verdict = "Matches worn"
        choices.append({**swap, "dps": dps, "ehp": ehp, "score": score, "reference": reference,
                        "issues": issues, "verdict": verdict})
    # The item already in use wins over a hypothetical second copy, even
    # when it has a parsing warning or the other ring is much weaker.
    choices.sort(key=lambda c: (c["reference"] == "guide", not c.get("sameItem"), bool(c["issues"]),
                                c["score"] is None, -(c["score"] or 0), c["slot"]))
    return {"name": item["name"], "metric": key, "choices": choices, "level": item["requiredLevel"]}


def headline(info, result):
    """Short overlay verdict, without treating a guide placeholder as worn."""
    best = result["choices"][0]
    if result["level"] > info["level"]:
        return f"Needs level {result['level']}", "warn"
    if best["reference"] == "guide":
        return "Guide only", "warn"
    if best["verdict"] == "Matches worn":
        return "Matches worn", "muted"
    if best["verdict"] == "Upgrade":
        return "Upgrade", "good"
    if best["verdict"] == "Sidegrade":
        return "Sidegrade", "muted"
    if best["score"] is not None and not best["partial"]:
        if max(best["dps"], best["ehp"]) <= 0.05 and min(best["dps"], best["ehp"]) < -0.05:
            return "Keep yours", "loss"
        if best["dps"] * best["ehp"] < 0:
            return "Trade-off", "warn"
    return "Review", "warn"


def rank(items, budget):
    """Compare independent replacements, denominated in one currency."""
    results = []
    for index, price, result in items:
        best = result["choices"][0]
        eligible = best["verdict"] == "Upgrade" and (budget is None or price <= budget)
        value = best["score"] / price if eligible and price else None
        results.append({**result, "index": index, "price": price, "eligible": eligible, "value": value})
    results.sort(key=lambda x: (not x["eligible"], x["price"] != 0, -(x["value"] or 0),
                                -(x["choices"][0]["score"] or 0), x["price"]))
    return results


def number(n):
    if n is None:
        return "—"
    return f"{n:,.2f}".rstrip("0").rstrip(".")


def change(n):
    return "—" if n is None else f"{n:+.1f}%"


def rows(info, result, swap):
    """Shared display fields. Percent for damage/EHP, absolute for the rest."""
    a, b = info["before"], swap["after"]
    for key, label, delta in ((result["metric"], DAMAGE[result["metric"]], swap["dps"]),
                              ("TotalEHP", "Effective HP", swap["ehp"])):
        yield label, number(a.get(key)), number(b.get(key)), change(delta), delta or 0
    others = [(el + "Resist", el + " res", "%") for el in ELEMENTS] + [
        ("MovementSpeedMod", "Move speed", "%"), ("SpiritUnreserved", "Free Spirit", ""),
        ("Life", "Life", ""), ("EnergyShield", "Energy shield", ""), ("Mana", "Mana", ""),
        ("Armour", "Armour", ""), ("Evasion", "Evasion", ""), ("Str", "Strength", ""),
        ("Dex", "Dexterity", ""), ("Int", "Intelligence", ""),
        ("PhysicalMaximumHitTaken", "Max phys hit", "")]
    for key, label, unit in others:
        if key not in a or key not in b or math.isclose(a[key], b[key], abs_tol=0.005):
            continue
        if key == "ChaosResist" and b.get("ChaosInoculation"):
            continue
        old, new = a[key], b[key]
        if key == "MovementSpeedMod":
            old, new = (old - 1) * 100, (new - 1) * 100
        delta = new - old
        yield (label, number(old) + unit, number(new) + unit,
               ("+" if delta > 0 else "") + number(delta) + (" pp" if unit else ""), delta)
