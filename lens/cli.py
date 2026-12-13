"""Command line and explicit user actions. No input hooks or Internet clients."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from .engine import ENGINE_REV, ITEM_LIMIT, Engine, Problem, clipboard, default_build, parse_item, read_file
from .evaluate import assess, change, number, rank, rows
from .crafting import compare


def amount(value):
    x = float(value)
    if not math.isfinite(x) or not (x == 0 or 0.000001 <= x <= 1e9):
        raise argparse.ArgumentTypeError("Use zero or a finite positive price up to one billion.")
    return x


def parser():
    p = argparse.ArgumentParser(prog="exile-lens", description="Offline PoB2 gear comparisons for Wayland.",
                                epilog="Unaffiliated with Grinding Gear Games. GPLv3 with terms in NOTICE.md.")
    p.add_argument("--version", action="version", version=f"Exile Lens 0.4.0 · PoB2 {ENGINE_REV[:12]}")
    commands = p.add_subparsers(dest="action", required=True)
    default = default_build()
    for action, help_text in [
        ("check", "Compare one item file or stdin (-)."),
        ("rank", "Sort local offers by improvement per currency unit."),
        ("show", "Read the clipboard once and show a click-through card."),
        ("warm", "Prepare PoB and wait for manual checks without reading the clipboard."),
        ("dismiss", "Hide the current card."),
        ("stop", "Stop the local overlay and release its build."),
        ("stats", "Verify a PoB2 export and view its baseline."),
    ]:
        cmd = commands.add_parser(action, help=help_text)
        cmd.add_argument("--build", type=Path, default=default, help="PoB2 XML or code file (default %(default)s)")
        if action in ("rank", "check", "show"):
            cmd.add_argument("--damage-weight", type=int, default=60, metavar="0..100",
                             help="Damage share of the score, in percent (default 60).")
        if action in ("check", "rank", "stats"):
            cmd.add_argument("--json", action="store_true", help="Include raw PoB numbers and all swaps.")
        if action == "check":
            cmd.add_argument("file")
        if action == "show":
            source = cmd.add_mutually_exclusive_group()
            source.add_argument("--item", metavar="FILE", help="Show a test item without using the clipboard.")
            source.add_argument("--poe-copy", action="store_true",
                                help="Only read after a manual copy if Steam PoE2 is still focused.")
            cmd.add_argument("--thumb-buttons", action="store_true",
                             help="Show the Hyprland mouse save shortcuts on the card.")
            cmd.add_argument("--monitor", help="Output connector such as DP-1 (default compositor choice).")
            cmd.add_argument("--corner", choices=["top-left", "top-right", "bottom-left", "bottom-right"],
                             default="top-left")
            cmd.add_argument("--seconds", type=int, default=6)
            cmd.add_argument("--margin", type=int, default=42, help="Edge distance in logical pixels.")
        if action == "rank":
            cmd.add_argument("offers", nargs="+", metavar="PRICE=ITEM_FILE")
            cmd.add_argument("--budget", type=amount)
            cmd.add_argument("--currency", choices=["divine", "exalted", "chaos", "gold"], default="divine")
    switch = commands.add_parser("switch", help="List guide drafts or switch to a saved class, keeping each class's gear.")
    switch.set_defaults(build=default)
    follow = commands.add_parser("follow", help="Advance the Witch minion guide on gear checks using local Steam Client.txt.")
    follow.set_defaults(build=default)
    follow.add_argument("archive", type=Path, nargs="?", help="Witch leveling guide ZIP with Act 1 and later stages.")
    mode = follow.add_mutually_exclusive_group(required=True)
    mode.add_argument("--client-log", action="store_true", help="Link this guide to local Witch level messages.")
    mode.add_argument("--off", action="store_true", help="Stop following this character and retain the last estimate.")
    switch.add_argument("profile", metavar="CLASS", nargs="?", help="Saved class name, for example witch.")
    remember = commands.add_parser("remember", help="Save the visible comparison as worn in the default draft.")
    remember.set_defaults(build=default)
    remember.add_argument("--second", action="store_true", help="Select Ring 2 or the off-hand when ambiguous.")
    level = commands.add_parser("level", help="Set the character level in your guide draft and keep your gear.")
    level.set_defaults(build=default)
    level.add_argument("level", type=int, metavar="1..100")
    adjust = commands.add_parser("adjust", help="Step the guide level by one and refresh the visible card.")
    adjust.set_defaults(build=default)
    adjust.add_argument("direction", choices=["up", "down"])
    record = commands.add_parser("record", help="Update one equipped slot in the default local guide draft.")
    record.set_defaults(build=default)
    record.add_argument("slot", help="Exact slot, such as 'Weapon 1' or 'Ring 2'.")
    source = record.add_mutually_exclusive_group(required=True)
    source.add_argument("--clipboard", action="store_true", help="Read one copied item and save it in the draft.")
    source.add_argument("--item", metavar="FILE", help="Item text file.")
    plan = commands.add_parser("plan", help="Make an estimated PoB2 XML from a local planner .build or ZIP.")
    plan.add_argument("file", type=Path)
    plan.add_argument("--variant", type=int, default=1, help="One-based index in ZIP order.")
    plan.add_argument("--level", type=int, required=True)
    plan.add_argument("--gem-level", type=int, required=True, help="Estimated active gem level.")
    plan.add_argument("--main", help="Active skill name (default first skill).")
    plan.add_argument("--early-points", type=int, metavar="N",
                      help="Before ascending, use the first N non-ascendancy passives in file order.")
    plan.add_argument("--act", type=int, choices=range(1, 7),
                      help="Use the act penalty and estimate quest rewards from area levels.")
    plan.add_argument("--only-main", action="store_true", help="Only include the main skill and its supports.")
    plan.add_argument("--attribute", choices=["str", "dex", "int"], default="dex",
                      help="Priority for flexible +5 nodes after meeting requirements.")
    plan.add_argument("--gear", action="append", default=[], metavar="SLOT=FILE")
    plan.add_argument("--out", type=Path, required=True, help="New output file. Existing files are never replaced.")
    return p


def item_file(path):
    return parse_item(sys.stdin.buffer.read(ITEM_LIMIT + 1) if path == "-" else read_file(path, ITEM_LIMIT, "item"))


def poe_focused():
    # Give Proton time to offer the text, then fail closed if focus has moved.
    time.sleep(0.075)
    try:
        raw = subprocess.check_output(["hyprctl", "-j", "activewindow"], timeout=0.5,
                                      stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        window = json.loads(raw)
        return window.get("class") == window.get("initialClass") == "steam_app_2694490"
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return False


def plan(args):
    from .planner import balance, convert, variant
    if not (1 <= args.level <= 100 and 1 <= args.gem_level <= 20):
        raise Problem("Set level 1–100 and gem level 1–20.")
    if args.early_points is not None and not 0 <= args.early_points <= 150:
        raise Problem("Use 0–150 early points.")
    xml = convert(variant(args.file, args.variant), args.level, args.gem_level, args.main,
                  args.attribute, args.gear, args.early_points, args.act, args.only_main)
    with TemporaryDirectory() as folder:
        tmp = Path(folder) / "draft.xml"
        engine = Engine(tmp)
        try:
            tmp.write_bytes(xml)
            info = engine.load()
            adjusted = balance(xml, info["before"], args.attribute)
            if adjusted != xml:
                tmp.write_bytes(adjusted)
                info = engine.load()
            # PoB can silently select Punch for a weapon-granted planner gem.
            # Summon effects may also include " Minion" after the gem name.
            actual = info["skill"].casefold()
            if (info["disabled"] or actual == "punch"
                    or (args.main and args.main.casefold() not in (actual, actual.removesuffix(" minion")))):
                raise Problem("PoB could not activate the main skill. Check the weapon or choose --main explicitly.")
            with args.out.open("xb") as out:
                out.write(adjusted)
        finally:
            engine.close()
    print("Created an estimated PoB2 draft. Check gear, passive points, gem levels and buffs in PoB2.")
    summary(info)


def summary(info):
    print(f"PoB2 {ENGINE_REV[:12]} · {info['class']} {info['level']} · {info['skill']} · "
          f"weapon set {info['weaponSet']}" + (" · GUIDE ESTIMATE" if info["guide"] else ""))
    if info.get("guideSkills"):
        print("  Guide DPS · " + " + ".join(info["guideSkills"]))
    if info.get("followPaused"):
        print("  Level sync paused · Using the last saved guide estimate.")


def display(info, result):
    print(result["name"])
    for choice in result["choices"]:
        print(f"  {choice['slot']} · {choice['replacing']} → {choice['verdict']}")
        for label, old, new, delta, _ in rows(info, result, choice):
            print(f"    {label:16} {old:>11} → {new:>11}   {delta:>9}")
        for issue in choice["issues"]:
            print("    ! " + issue)
    if tip := result.get("craft"):
        print(f"  Craft · {tip['slot']} · {tip['title']}")
        for line in [tip["summary"], *tip["details"]]:
            print(f"    {line}")


def offers(args, engine, info):
    candidates = []
    for index, spec in enumerate(args.offers, 1):
        value, _, path = spec.partition("=")
        try:
            price = amount(value)
            if not path:
                raise ValueError
        except (ValueError, argparse.ArgumentTypeError):
            raise Problem(f"Offer {index} needs a nonnegative price and path, e.g. 2=ring.txt.") from None
        try:
            item = engine.compare(item_file(path))
        except Problem as e:
            raise Problem(f"Offer {index} · {e}") from None
        candidates.append((index, price, assess(info, item, args.damage_weight)))
    return rank(candidates, args.budget)


def run(args):
    if not 0 <= getattr(args, "damage_weight", 60) <= 100:
        raise Problem("Damage weight must be between 0 and 100.")
    if args.action == "plan":
        return plan(args)
    if args.action == "follow":
        from .progression import follow, unfollow
        if bool(args.archive) != args.client_log:
            raise Problem("Use follow guide.zip --client-log or follow --off.")
        summary(follow(args.build, args.archive) if args.client_log else unfollow(args.build))
        return
    if args.action == "switch":
        from .planner import switch
        active, saved = switch(args.build, args.profile)
        if saved is None:
            # Hide any previous comparison. The next check loads the changed draft.
            from .session import dispatch
            try:
                dispatch(args.build, {"action": "dismiss"})
            except (Problem, OSError):
                pass  # The CLI also works outside a Wayland session.
        print(f"Active · {active.title()}")
        for name in saved or []:
            print(f"{name.title()} · exile-lens switch {name}")
        return
    if args.action == "level":
        from .planner import set_level
        info = set_level(args.build, args.level)
        summary(info)
        print("Updated the guide estimate and kept your gear." if info.get("guideSkills") else
              "Kept your equipment, passives, gems and quest settings.")
        return
    if args.action == "record":
        from .planner import record
        info = record(args.build, args.slot, clipboard() if args.clipboard else item_file(args.item))
        print(f"Updated {args.slot} in the local guide draft.")
        summary(info)
        return
    if args.action in ("show", "dismiss", "stop", "warm", "remember", "adjust"):
        from .session import dispatch
        msg = {"action": args.action}
        if args.action == "adjust":
            msg["delta"] = 1 if args.direction == "up" else -1
        if args.action == "remember":
            msg["second"] = args.second
        if args.action == "show":
            if not 1 <= args.seconds <= 60 or not 0 <= args.margin <= 500:
                raise Problem("Use 1–60 seconds and a margin of 0–500 pixels.")
            if args.poe_copy and not poe_focused():
                return
            msg.update(weight=args.damage_weight, monitor=args.monitor, corner=args.corner,
                       seconds=args.seconds, margin=args.margin, can_save=args.item is None,
                       thumb_buttons=args.thumb_buttons)
            try:
                msg["item"] = item_file(args.item) if args.item else clipboard()
            except Problem as e:
                msg["error"] = str(e)
        return dispatch(args.build, msg)
    item = item_file(args.file) if args.action == "check" else None
    engine = Engine(args.build)
    try:
        info = engine.gear_build() if args.action in ("check", "rank") else engine.load()
        result = {"engine": ENGINE_REV, "build": info}
        if args.action == "check":
            result["item"] = compare(engine, info, item, args.damage_weight)
        elif args.action == "rank":
            result.update(offers=offers(args, engine, info), currency=args.currency, budget=args.budget)
        if args.json:
            print(json.dumps(result, allow_nan=False, ensure_ascii=False))
            return
        summary(info)
        if args.action == "stats":
            for k, v in info["before"].items():
                if not isinstance(v, bool):
                    print(f"  {k:27} {number(v):>12}")
        elif args.action == "check":
            display(info, result["item"])
        else:
            for row in result["offers"]:
                best = row["choices"][0]
                if row["eligible"]:
                    label = f"{row['value']:.2f} pts/{args.currency}" if row["price"] else "Free upgrade"
                elif args.budget is not None and row["price"] > args.budget:
                    label = "Over budget"
                else:
                    label = " · ".join([best["verdict"], *best["issues"]])
                print(f"#{row['index']}  {row['name']} · {best['slot']} · {row['price']:g} {args.currency}"
                      f" · DPS {change(best['dps'])} · EHP {change(best['ehp'])} · {label}")
    finally:
        engine.close()


def main():
    try:
        return run(parser().parse_args())
    except Problem as e:
        print(f"Exile Lens · {e}", file=sys.stderr)
    except FileExistsError:
        print("Choose a new output path. The file already exists.", file=sys.stderr)
    except (OSError, TimeoutError):
        print("Check file permissions and the Wayland session.", file=sys.stderr)
    except KeyboardInterrupt:
        return 130
    return 1
