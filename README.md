# Exile Lens

An offline Wayland overlay for Path of Exile 2 **1.0**. Compare an item with your equipped gear in the current build, including both ring slots. See the effect on damage, survival and requirements while the game keeps focus. Rank offers you found yourself by improvement per currency unit.

**Hover an identified drop and tap Mouse Back.** In Steam PoE2 on Hyprland, the rear thumb button makes one Ctrl+C copy. Exile Lens reads the clipboard once and compares the item. The card clears itself after six seconds or the next check. You can move straight to the next drop. If copying fails, the previous item can still be on the clipboard.

### Should I craft this drop?

The **Craft** section appears on the same card for supported magic and rare equipment. The top verdict compares the item as it dropped. Crafting examples use the same skill, build, weapon set and replacement slot. **Forward always saves the original item**. Nothing spends currency or interacts with the crafting UI.

| Card advice | What to do while leveling |
| --- | --- |
| Try one Augment | A magic item with an open affix has a useful possible outcome. If you spend an Orb of Augmentation, check the result again. |
| Keep base | Set it aside or wear it. Save your Regal or Exalted Orbs. |
| Protect rolls or Potential | Review the risk of losing a useful affix. A Chaos replacement is random. |
| Roll potential | The high end of the existing rolls helps in PoB. Save Divines while leveling. |
| Skip crafting | No compelling improvement in the examples checked. |

**Vs worn** compares a single example with your equipped item. Quality, Chaos loss and Divine roll changes are relative to the **unmodified drop**. The card shows examples, without predicting odds, market value or a guaranteed result. A Chaos loss is measured before the new modifier. The two Divine scenarios move visible numeric rolls together to their low and high endpoints. Actual rolls can vary independently. [Currency effects](https://poe2db.tw/us/Crafting), [Divine Orb](https://www.poe2wiki.net/wiki/Divine_Orb) and [quality rules](https://poe2db.tw/us/Quality) provide background.

Use detailed item text with prefix and suffix names and ranges. Plain magic names can sometimes identify affixes. If the card cannot resolve the affixes, it withholds spending advice. Corrupted, mirrored, sanctified and special crafts are excluded. A guide placeholder needs a saved item before a spending comparison. See [limits and thresholds](docs/VERIFICATION.md#crafting-previews).

### Tell the overlay what you wear

If you use an Exile Lens guide draft, do this once for each equipped item and again when you change it.

1. Hover your **equipped** item and tap **Mouse Back**.
2. Once the card shows the right item, tap **Mouse Forward** to save it as worn. When two slots are shown, use **Shift+Forward** for the second one, such as Ring 2.
3. For **drops**, tap **Back** alone. The card shows the saved item's name, an upgrade verdict, damage, effective HP and the main trade-offs. Comparing never changes the saved gear.

Rechecking the saved item shows **Matches worn** with zero change. An exact match takes priority over the benefit of putting a second copy in another slot. If you already use a sceptre, another sceptre replaces it in the same hand. Your compatible focus or shield stays equipped. When changing which hand holds the sceptre, save the replacement in its old slot first.

**Manual leveling.** Tap **Shift+Back** to go up one level, **Ctrl+Back** to go down, or use `exile-lens level 25`. The current card recalculates. Ordinary drafts retain their skills, passives, quests and gear. Linked Witch guides also advance their estimated skills and passives. An item's required level is never used as your character level.

Keyboard controls still work. **Ctrl+C** compares in PoE2. **Super+F4** saves the visible item and **Super+Shift+F4** saves it in the second slot. **Super+F3** dismisses the card. **Super+F2** manually checks the clipboard from any window.

**Guide only** means this slot still has a placeholder or no saved item. **Worn** uses your saved item. **Matches worn** means the copied text matches your saved item. A skipped modifier warning affects the calculation and still allows saving. Other equipment, skills, passives and character level still come from the draft. **PoB** uses the active equipment in your own PoB2 export. Only the default Exile Lens draft permits saving through the overlay. Saving a snapshot changes no game state.

Exile Lens is an independent, substantially modified fork [based on PoE Upgrade Checker](https://github.com/ets-public/poe2-upgrade-checker). It replaces the Electron app, input helpers, updater, online services and comparison code. This is a community tool. Grinding Gear Games and the Path of Building team have not endorsed it.

## Install on Arch or Omarchy

Requires x86-64 Linux with Landlock and seccomp enabled, Python 3.11+, and a Wayland compositor supporting layer shell and clipboard data control. Build and run as your normal user. Only package management needs root.

```sh
sudo pacman -S --needed base-devel git curl python python-gobject python-cairo gtk4 gtk4-layer-shell luajit libseccomp wl-clipboard
git clone https://github.com/nyaniel/exile-lens.git
cd exile-lens
make -j2
make test
make install
~/.local/bin/exile-lens --version
```

The first build downloads two hash-checked source archives, including the large upstream PoB repository. Allow roughly 1 GiB free. The installed program uses about 60 MiB on disk. `make install` uses `~/.local/lib/exile-lens` and a symlink in `~/.local/bin`. Add that directory to your PATH or use the absolute path. No daemon, login entry, game integration, per-GPU package or driver setting is required.

### Nix and NixOS

From the checkout with flakes enabled, run `nix flake check` and `nix build`, then `./result/bin/exile-lens --version`. Install for the user with `nix profile add .`. A NixOS flake can take `github:nyaniel/exile-lens` as an input and add `inputs.exile-lens.packages.x86_64-linux.default` to `environment.systemPackages`. The package includes its Wayland dependencies. Use a kernel with Landlock in the active LSM list. The worker fails closed if isolation cannot be set up.

## Choose your baseline

**For real comparisons**, open your current character in [Path of Building Community for PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2). Use the 1.0 tree, select the actual equipment and weapon set, check gems, links, configuration and enemy, and select the damage skill. Check what counts toward Full DPS. Save XML or put the raw export code in a text file. Links and account cookies are never accepted.

```sh
install -d -m700 ~/.config/exile-lens
exile-lens stats --build "/path/to/current.xml"
# Copy only when ready to replace the active baseline.
install -m600 "/path/to/current.xml" ~/.config/exile-lens/build.xml
exile-lens stats
```

The default uses `$XDG_CONFIG_HOME/exile-lens/build.xml` if set. To follow a PoB save directly, supply `--build /absolute/path.xml` to every command, including dismiss and stop. Changes are picked up on the next manual check. Equipment always comes from the profile and explicit saves. The optional Witch level reader is described below.

**Starting with a guide** works too. A [Build Planner](https://www.pathofexile.com/developer/docs/game#buildplanner) `.build` or ZIP contains targets, often with only text hints for equipment. `plan` converts one variant into an editable PoB2 draft. This example uses a bow you copied into a local item text file. Choose a new output path.

```sh
exile-lens plan guide.zip --variant 1 --level 10 --gem-level 4 --act 1 \
  --main "Lightning Arrow" --only-main --early-points 11 \
  --gear "Weapon 1=bow.txt" --out draft.xml
exile-lens stats --build draft.xml
```

- Variant numbers start at 1 in ZIP order. Select a stage containing a passive tree, skills and some usable gear. `--early-points N` takes the first N non-ascendancy passives in export order and leaves the character unascended. Verify the path and quest points in PoB2. The planner might not order nodes by allocation.
- `--act` sets the resistance penalty and estimates fixed quest bonuses using PoB area levels. Omitting it retains PoB defaults, which may grant endgame rewards. `--only-main` omits other groups. Supports start at level one and quality at zero. Flexible attribute passives prioritize `--attribute dex` by default and can cover other requirements if points allow.
- The importer recognizes numbered modifiers below a base name. It skips free prose, unique placeholders, flasks and charms. It does not reconstruct exact rolls, sockets, implicit values, quest choices, buffs or rotations. Supply `--gear "Ring 1=ring.txt"` and other slots as needed. A guide is always marked **Guide estimate**. Compare against a real PoB save when available.

As a terminal alternative to the save shortcut, use one of the following commands. **record saves the copied item in the private draft**. It checks the slot in PoB, validates the new build and replaces the draft atomically. It refuses ordinary PoB exports and never acts on the game.

```sh
exile-lens record "Weapon 1" --clipboard
exile-lens record "Weapon 2" --item quiver.txt
exile-lens record "Ring 1" --item left-ring.txt
```

### Switch between classes

With a guide draft already active, keep a separate draft for each other class in the adjacent `profiles` directory. Use the lowercase class name for its filename. For example, to add a Witch alongside a Ranger, use the following once with an appropriate guide.

```sh
profiles="${XDG_CONFIG_HOME:-$HOME/.config}/exile-lens/profiles"
install -d -m700 "$profiles"
exile-lens plan witch.zip --variant 1 --level 1 --gem-level 1 --act 1 \
  --attribute int --early-points 0 --main Unearth --only-main --out "$profiles/witch.xml"
exile-lens switch witch
```

Run `exile-lens switch` to list the active class and saved alternatives. Use `exile-lens switch ranger` to return. The active file is always `build.xml`. Each switch stores the outgoing file with its current level and equipment, checks the requested profile in PoB and makes it active. The next item check uses the new class. The old comparison cannot save gear into the new draft.

Keep one draft per class. Use ordinary files on the same filesystem. Switching refuses conflicting filenames, symlinks and ordinary PoB saves. If a weapon-granted skill would fall back to Punch at import, choose an available gem with `--main`. Only a linked leveling guide advances its estimated skills with the character level.

### Follow the Witch minion guide

The optional leveling mode supports the [Infernalist Witch leveling ZIP](https://mobalytics.gg/poe-2/builds/god-slayer-minions-mattjestic) with its first three campaign variants. Start with a Witch guide draft. The following command **opts into reading local level-up messages** and replaces the guide sections. Back up any hand-edited gems or passives first. Your equipped items and recorded slots are kept.

```sh
exile-lens follow "/path/to/witch-guide.zip" --client-log
```

- On setup and each manual comparison of the default profile, the app checks the latest 4 MiB of `~/.local/share/Steam/steamapps/common/Path of Exile 2/logs/Client.txt`. That file can contain chat. Only complete English Witch and Infernalist level-up lines are used. There is no background watcher. Initial setup needs one identifiable Witch. The first link uses the highest level observed for her, even if the draft had a higher manual level. Manual corrections last until the next higher logged level.
- The overlay uses the guide's skills, supports and connected passive path. It estimates gem levels and quest rewards. It does not observe your actual sockets, minion counts, quest completion or tree. Check the [model and stage assumptions](docs/VERIFICATION.md#witch-guide-progression) if the numbers look off. The card lists the skills counted towards DPS. **Level sync paused** means it kept your last estimate.
- Run `exile-lens follow --off` with the Witch active to remove the local link and freeze the last estimate. Profiles without a link and non-default builds do not use this feature.

## Bind in Hyprland

Check for conflicts with `hyprctl binds` and back up your user configuration. On Omarchy, paste the [Hyprland Lua bindings](packaging/hyprland.lua) into `~/.config/hypr/bindings.lua`. Replace any earlier Exile Lens block. On plain Hyprland, add the same block to your Lua config. For a Nix installation change the `local lens` line to `local lens = "exile-lens"` if the program is on PATH.

The mouse shortcuts take over Back and Forward (`mouse:275` and `mouse:276`) only while Steam PoE2 has focus. If you use those buttons for skills, set `local thumb_buttons = false` in the block. Back sends one Ctrl+C chord to the focused window. Forward saves from the displayed card and sends nothing to the game. Physical Ctrl+C passes through as usual.

The game-specific shortcuts require matching current and initial window classes (`steam_app_2694490`). The CLI briefly waits for Proton to offer the text, then asks `hyprctl` to confirm the game is still focused before requesting it. No clipboard monitoring or retries. If you use a different launcher, manually copy the item and press **Super+F2**.

Reload with `hyprctl reload` and check `hyprctl configerrors`. Keep these as normal non-repeating binds. Never trigger a check from hover movement, a timer or a clipboard watcher.

- Position the card with `show --monitor DP-1 --corner top-left --margin 42 --seconds 6`. Use `hyprctl monitors` for connector names. Margins are logical pixels. With no match the compositor chooses the output. Top-left keeps the inventory side free.
- The overlay uses a nonexclusive OVERLAY layer with no keyboard interaction and an empty pointer region. No window rules, XWayland privileges or keyboard hooks. The Cairo renderer needs no GPU-specific adjustments. Exclusive compositor policies or gamescope sessions may change visibility. Run the bind in the outer Hyprland session.
- First use loads PoB. Subsequent checks reuse one isolated worker until five minutes of inactivity. Optional `exile-lens warm &` starts it without reading the clipboard. `exile-lens stop` releases the session. To preview without reading the clipboard, run `./exile-lens show --build tests/fixtures/spark.xml --item tests/fixtures/ring.txt` from the built checkout. The initial launcher stays alive until idle or stopped.

## Evaluate drops and compare offers

Save copied English item text as files. Commands below run from the checkout. A dash as the check filename reads stdin. Add `--json` for every legal slot, PoB values and warnings.

```sh
./exile-lens check --build tests/fixtures/spark.xml tests/fixtures/ring.txt
./exile-lens check --build tests/fixtures/spark.xml tests/fixtures/magic.txt
./exile-lens check --json --build tests/fixtures/spark.xml tests/fixtures/craft-rare.txt
exile-lens rank --budget 5 --currency exalted --damage-weight 60 \
  0=drop.txt 1.5=listing-a.txt 4=listing-b.txt
```

Each candidate replaces one item in the same baseline. The card prioritizes saved slots over placeholders, then the best clean comparison. `check` shows all alternatives. The damage metric stays fixed across the comparison, preferring Full DPS, then minion, combined skill or total hit DPS. The default score is 60% of the relative damage change plus 40% of the relative effective HP change, both in percentage points. Set `--damage-weight` from 0 to 100. These preferences belong to Exile Lens.

**Upgrade** requires a score above 0.05 and no detected warnings. **Review** flags missing numbers, an inactive main skill, unmet requirements, lost resistance, speed or off-hand, skipped modifiers, or a damage or EHP loss beyond the 0.05% tolerance. An improvement below the threshold is a **Sidegrade**. Review the individual stats for breakpoints, ailment avoidance, maximum hits and effects PoB cannot model. PoB scenarios cannot guarantee in-game damage.

`rank` lists free qualifying upgrades first, then improvements per unit of the one currency you entered. It values only the actual items. Crafting examples are confined to `show` and `check`. Warnings and over-budget offers remain visible outside the eligible list. There is no market feed, cross-currency conversion or multi-item optimization.

## Verification and maintenance

- `make unit` runs Python-only tests. `make test` includes the sandbox and [independent upstream comparisons](tests/reference.lua). Run `bash tests/wayland.sh` for a disposable two-output fullscreen session with Sway, foot, jq and wl-clipboard. This uses a separate clipboard.
- [Audit and architecture](docs/AUDIT.md) covers removed functionality, privacy boundaries and the [retired dependency inventory](docs/npm-inventory.md). [Verification notes](docs/VERIFICATION.md) document what was tested and what remains uncertain.
- Pinned inputs live in [sources.json](sources.json) and [flake.lock](flake.lock). There is no updater. Check the diff before taking a new revision. Rebuild, retest, stop the old session and reinstall. When changing source hashes, use a fresh checkout or fresh archive cache.
- To uninstall, stop the session, remove the Exile Lens binding block and reload. Remove the dedicated user installation directory and symlink, or remove the Nix profile entry. Keep or delete your private draft separately.

## License and credits

Copyright (C) 2025–2026 the PoE Upgrade Checker authors (github.com/ets-public) and contributors. Modified as **Exile Lens** in 2026. [GPL version 3](LICENSE) with [additional terms and original credits](NOTICE.md). [Historical route credits](docs/route-notices.md) are retained. Path of Building and luautf8 ship with their own licenses. Game data belongs to Grinding Gear Games. [GGG third-party policy](https://www.pathofexile.com/developer/docs) applies. Report issues to [this fork](https://github.com/nyaniel/exile-lens).
