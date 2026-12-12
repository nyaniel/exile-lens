"""Conservative one-step what-ifs. Only PoB evaluates the hypothetical items."""
import re
from collections import Counter

from .engine import Problem
from .evaluate import ELEMENTS, assess, change, percent

# Advanced copy headers identify whole affixes, including hybrid modifiers.
HEADER = re.compile(r'^\{ (Prefix|Suffix) Modifier "([^"]+)"(?: .*)? \}$')
ROLL = re.compile(r'(-?\d+(?:\.\d+)?)\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)')
SPECIAL = re.compile(r'\b(?:Fractured|Desecrated|Veiled|Sanctified|Corrupted|Mirrored|Unmodifiable)\b', re.I)
MAX_EXAMPLES = 16


def blocks(lines):
    """Index complete explicit affixes. Never treat a stat line as a slot."""
    found = []
    for i, line in enumerate(lines):
        match = HEADER.fullmatch(line)
        if match:
            end = i + 1
            while end < len(lines) and not lines[end].startswith(("{ ", "--------")):
                end += 1
            if end == i + 1:
                return []
            found.append((match[1], match[2], i, end))
    return found


def endpoints(lines, end):
    """Move only visible rolled values to the indicated end of each range."""
    active = False
    trial = []
    for line in lines:
        if line.startswith(("{ ", "--------")):
            active = bool(HEADER.fullmatch(line) or line.startswith("{ Implicit Modifier"))
        elif active:
            line = ROLL.sub(lambda m: m[end] + "(" + m[2] + "-" + m[3] + ")", line)
        trial.append(line)
    return "\n".join(trial)


def addition(raw, plan, mod):
    if plan["rarity"] == "MAGIC" and plan["prefixes"] + plan["suffixes"] == 2:
        # A Regal changes rarity, which can itself matter for a build.
        raw = re.sub(r"(?im)^Rarity: Magic\n[^\n]+", lambda _: "Rarity: Rare\nExample\n" + plan["base"],
                     raw, count=1)
    return raw + f'\n{{ {mod["side"]} Modifier "{mod["name"]}" }}\n{mod["line"]}'


def shifts(before, after, metric):
    """Effects relative to the unmodified drop. Resist changes are percentage points."""
    values = {"DPS": percent(before.get(metric), after.get(metric)),
              "EHP": percent(before.get("TotalEHP"), after.get("TotalEHP"))}
    for key, label in [(e + "Resist", e + " res") for e in ELEMENTS] + [("MovementSpeedMod", "speed")]:
        if key in after and key in before:
            values[label] = (after[key] - before[key]) * (100 if label == "speed" else 1)
    return {k: v for k, v in values.items() if v is not None}


def effect(label, value):
    return f"{change(value)} {label}" if label in ("DPS", "EHP") else f"{value:+.1f} pp {label}"


def summary(plan):
    parts = [plan["rarity"].title()]
    if plan.get("ilvl"):
        parts.append(f"Item level {plan['ilvl']}")
    if "openPrefixes" in plan:
        for side in ("Prefix", "Suffix"):
            count = plan["open" + side + "es"]
            if count:
                parts.append(f"{count} open {side.lower()}" + ("es" if count > 1 else ""))
        if not (plan["openPrefixes"] or plan["openSuffixes"]):
            parts.append("No open affixes")
    return "  ·  ".join(parts)


def quality_trial(raw):
    if "\nQuality:" in raw:
        return re.sub(r"(?m)^Quality: .*", "Quality: +20%", raw, count=1)
    return raw.replace("\n--------\n", "\n--------\nQuality: +20%\n", 1)


def candidates_for(engine, raw, plan, lines, mods, trial, tip):
    # Removing a whole affix includes all lines of a hybrid. The loss is
    # before replacement. An ordinary Chaos Orb cannot target an affix.
    base, candidates, replaced = raw, plan.get("examples", []), None
    if plan["rarity"] == "RARE":
        losses, removals = [], []
        for _, name, start, end in mods:
            reduced = "\n".join(lines[:start] + lines[end:])
            outcome = trial(reduced)
            if outcome and outcome["delta"]:
                key, value = min(outcome["delta"].items(), key=lambda pair: pair[1])
                if value < -0.05:
                    losses.append(dict(affix=name, stat=key, change=value))
                removals.append((value, outcome["score"], name, reduced))
        if losses:
            tip["risk"] = min(losses, key=lambda r: r["change"])
        if not (plan["openPrefixes"] or plan["openSuffixes"]) and removals:
            # Illustrate one replacement for the smallest modeled loss.
            # Ask PoB for eligibility again with that affix removed.
            _, _, replaced, base = max(removals)
            reduced_plan = engine.compare(base, crafting=True).get("plan", {})
            if len(reduced_plan.get("affixes", [])) == 5:
                candidates = reduced_plan.get("examples", [])
    return base, candidates, replaced


def roll_examples(lines, trial, best, tip):
    detail = tip["details"]
    reroll = False
    # Two roll examples, never claimed to be odds or absolute min/max builds.
    low, high = endpoints(lines, 2), endpoints(lines, 3)
    if low != high:
        a, b = trial(low), trial(high)
        if a and b:
            tip["rolls"] = {"low": a["delta"], "high": b["delta"]}
            reroll = (not b["issues"] and b["score"] >= 1 and b["score"] - best["score"] >= 3
                      and a["score"] >= best["score"] - 1)
            spreads = {k: abs(a["delta"][k] - b["delta"][k])
                       for k in a["delta"] if k in b["delta"]}
            if spreads and max(spreads.values()) > 0.05:
                key = max(spreads, key=spreads.get)
                unit = "%" if key in ("DPS", "EHP") else " pp"
                detail.append(f"Divine low / high  ·  {a['delta'][key]:+.1f}{unit} / "
                              f"{b['delta'][key]:+.1f}{unit} {key} vs this item")
            else:
                detail.append("Save Divines  ·  Little change in the tested stats.")
    return reroll


def advice(engine, info, raw, plan, result, weight, obsolete):
    best = result["choices"][0]
    tip = {k: plan[k] for k in ("rarity", "ilvl", "prefixes", "suffixes", "openPrefixes",
                               "openSuffixes") if k in plan}
    tip.update(slot=best["slot"], summary=summary(plan))
    detail = tip["details"] = []

    def finish(title, tone="muted"):
        return dict(tip, title=title, tone=tone)

    if plan.get("reason") == "locked":
        return finish("Locked · skip crafting")
    if plan.get("reason") == "special" or SPECIAL.search(raw):
        return finish("Special modifiers · check manually", "warn")
    lines = raw.splitlines()
    mods = blocks(lines)
    if plan.get("reason") or (plan["advanced"] and
            Counter((s, name) for s, name, _, _ in mods) !=
            Counter((m["side"], m["name"]) for m in plan["affixes"])):
        tip["summary"] = summary({"rarity": plan["rarity"], "ilvl": plan.get("ilvl")})
        detail.append("Copy with modifier details to check open slots.")
        return finish("Affixes unclear · save currency")
    if result["level"] > info["level"] or best["dropsOffhand"] or info["disabled"]:
        return finish("Wait · check requirements")
    if best["reference"] == "guide":
        return finish("Save worn gear first")
    if best["score"] is None:
        return finish("Check build first", "warn")

    magic = plan["rarity"] == "MAGIC"
    free = plan["openPrefixes"] + plan["openSuffixes"]
    action = ("Augment" if free else "Regal") if magic else ("Exalt" if free else "Chaos")
    tip["step"] = action
    metric = result["metric"]

    def trial(text):
        if obsolete():
            raise Problem("Comparison superseded.")
        item = engine.compare(text)
        comparison = assess(info, item, weight)
        swap = next((s for s in comparison["choices"] if s["slot"] == best["slot"]), None)
        if not swap or swap["score"] is None or swap["dropsOffhand"]:
            return None
        return dict(dps=swap["dps"], ehp=swap["ehp"], score=swap["score"], issues=swap["issues"],
                    delta=shifts(best["after"], swap["after"], metric))

    base, candidates, replaced = candidates_for(engine, raw, plan, lines, mods, trial, tip)
    # Only use single-step examples. Do not compound perfect outcomes.
    tested = []
    for mod in candidates[:MAX_EXAMPLES]:
        outcome = trial(addition(base, plan, mod))
        if not outcome or outcome["score"] <= best["score"] + 0.05:
            continue
        tested.append(dict(outcome, mod=mod["line"], side=mod["side"], id=mod["id"]))
    example = max(tested, key=lambda t: (not t["issues"], t["score"]), default=None)
    if example:
        tip["example"] = example
        if replaced:
            example["replaces"] = replaced
            detail.append(f"Chaos example  ·  “{replaced}” → {example['mod']}")
        else:
            detail.append(f"{action} example  ·  {example['mod']}")
        warning = "  ·  Review" if example["issues"] else ""
        detail.append(f"Vs worn  ·  {change(example['dps'])} DPS  ·  {change(example['ehp'])} EHP" + warning)

    if "quality" in plan:
        quality = trial(quality_trial(raw))
        if quality:
            gains = quality["delta"]
            key = max(("DPS", "EHP"), key=lambda k: gains.get(k, 0))
            if gains.get(key, 0) >= 0.05:
                tip["quality"] = quality
                detail.append(f"Quality {plan['quality']}% → 20%  ·  {effect(key, gains[key])} vs this item")

    if loss := tip.get("risk"):
        detail.append(f"Chaos risk  ·  Losing “{loss['affix']}”  ·  "
                      f"{effect(loss['stat'], loss['change'])} before replacement")

    reroll = mods and roll_examples(lines, trial, best, tip)

    # A useful example must beat worn gear with a margin and no guardrail
    # warnings. A skipped modifier still allows previews, never a spend signal.
    current = best["verdict"] in ("Upgrade", "Matches worn")
    potential = example and not example["issues"] and example["score"] >= 1
    if best["partial"] or any(issue.startswith(("Wrong class", "Check main")) for issue in best["issues"]):
        if best["verdict"] == "Matches worn":
            return finish("Keep as is · save currency", "warn")
        if best["partial"] and (best["score"] >= 1 or (example and example["score"] >= 1)):
            return finish("Potential · check modifier", "warn")
        return finish("Review · save currency", "warn")
    if action == "Augment" and potential and best["score"] >= -3 and example["score"] - best["score"] >= 1:
        return finish("Try one Augment", "good")
    if reroll:
        return finish("Roll potential · save Divines", "good")
    if action == "Augment" and potential and not current and best["score"] < -3:
        return finish("Long shot · skip crafting")
    if current or potential:
        if action == "Chaos":
            return finish("Protect rolls · save Chaos" if current else "Potential · risky swap", "warn")
        return finish("Keep base · save " + action, "good")
    if best["score"] >= 1:
        return finish("Trade-offs · hold currency", "warn")
    return finish("Skip crafting")


def compare(engine, info, raw, weight=60, *, obsolete=lambda: False):
    """Keep the as-dropped comparison intact even when no preview is possible."""
    item = engine.compare(raw, crafting=True)
    result = assess(info, item, weight)
    if "plan" in item:
        try:
            result["craft"] = advice(engine, info, raw.split("\nNote:", 1)[0], item["plan"], result, weight, obsolete)
        except Problem:
            result["craft"] = {"title": "Preview unavailable", "tone": "warn", "details": [],
                               "slot": result["choices"][0]["slot"], "summary": "Save currency"}
    return result
