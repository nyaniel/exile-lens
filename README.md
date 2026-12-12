# Exile Lens

An offline Wayland overlay for Path of Exile 2 **1.0**. Compare an item with your equipped gear in the current build, including both ring slots. See the effect on damage, survival and requirements while the game keeps focus. Rank offers you found yourself by improvement per currency unit.

**In game** hover an identified item, press **Ctrl+C** yourself, release the keys, then press **Super+F2**. The shortcut reads the current clipboard **once**, even if a different app owns it. A card appears for six seconds. **Super+F3** dismisses it. If copying failed, a previous item may still be on the clipboard. Check the name on the card.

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

The default uses `$XDG_CONFIG_HOME/exile-lens/build.xml` if set. To follow a PoB save directly, supply `--build /absolute/path.xml` to every command, including dismiss and stop. Changes are picked up on the next manual check. Character levels and gear never sync from the game.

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

After copying a generated draft to the default path, replace its placeholders as you play. Hover an item you already wear, press Ctrl+C, then run one command manually. **record saves the copied item in the private draft**. It checks the slot in PoB, validates the new build and replaces the draft atomically. It refuses ordinary PoB exports and never acts on the game.

```sh
exile-lens record "Weapon 1" --clipboard
exile-lens record "Weapon 2" --item quiver.txt
exile-lens record "Ring 1" --item left-ring.txt
```

## Bind in Hyprland

Check for conflicts with `hyprctl binds`. For Omarchy, add these lines to `~/.config/hypr/bindings.lua` using the installed absolute path. Back up the file first.

```lua
local lens = os.getenv("HOME") .. "/.local/bin/exile-lens"
o.bind("SUPER + F2", "Compare copied gear", lens .. " show")
o.bind("SUPER + F3", "Dismiss gear comparison", lens .. " dismiss")
```

On plain Hyprland with Lua configuration and the program on PATH, use these equivalents.

```lua
hl.bind("SUPER + F2", hl.dsp.exec_cmd("exile-lens show"))
hl.bind("SUPER + F3", hl.dsp.exec_cmd("exile-lens dismiss"))
```

Reload with `hyprctl reload` and check `hyprctl configerrors`. Keep these as normal non-repeating binds. Never bind a timer, clipboard watcher or input macro to `show`.

- Position the card with `show --monitor DP-1 --corner top-left --margin 42 --seconds 6`. Use `hyprctl monitors` for connector names. Margins are logical pixels. With no match the compositor chooses the output. Top-left keeps the inventory side free.
- The overlay uses a nonexclusive OVERLAY layer with no keyboard interaction and an empty pointer region. No window rules, XWayland privileges or keyboard hooks. The Cairo renderer needs no GPU-specific adjustments. Exclusive compositor policies or gamescope sessions may change visibility. Run the bind in the outer Hyprland session.
- First use loads PoB. Subsequent checks reuse one isolated worker until five minutes of inactivity. Optional `exile-lens warm &` starts it without reading the clipboard. `exile-lens stop` releases the session. To preview without reading the clipboard, run `./exile-lens show --build tests/fixtures/spark.xml --item tests/fixtures/ring.txt` from the built checkout. The initial launcher stays alive until idle or stopped.

## Evaluate drops and compare offers

Save copied English item text as files. Commands below run from the checkout. A dash as the check filename reads stdin. Add `--json` for every legal slot, PoB values and warnings.

```sh
./exile-lens check --build tests/fixtures/spark.xml tests/fixtures/ring.txt
exile-lens rank --budget 5 --currency exalted --damage-weight 60 \
  0=drop.txt 1.5=listing-a.txt 4=listing-b.txt
```

Each candidate replaces one item in the same baseline. The card shows the best clean slot first. `check` shows all alternatives. The damage metric stays fixed across the comparison, preferring Full DPS, then minion, combined skill or total hit DPS. The default score is 60% of the relative damage change plus 40% of the relative effective HP change, both in percentage points. Set `--damage-weight` from 0 to 100. These preferences belong to Exile Lens.

**Upgrade** requires a score above 0.05 and no detected warnings. **Review** flags missing numbers, an inactive main skill, unmet requirements, lost resistance, speed or off-hand, skipped modifiers, or a damage or EHP loss beyond the 0.05% tolerance. An improvement below the threshold is a **Sidegrade**. Review the individual stats for breakpoints, ailment avoidance, maximum hits and effects PoB cannot model. PoB scenarios cannot guarantee in-game damage.

`rank` lists free qualifying upgrades first, then improvements per unit of the one currency you entered. Warnings and over-budget offers remain visible outside the eligible list. There is no market feed, cross-currency conversion or multi-item optimization.

## Verification and maintenance

- `make unit` runs Python-only tests. `make test` includes the sandbox and [independent upstream comparisons](tests/reference.lua). Run `bash tests/wayland.sh` for a disposable two-output fullscreen session with Sway, foot, jq and wl-clipboard. This uses a separate clipboard.
- [Audit and architecture](docs/AUDIT.md) covers removed functionality, privacy boundaries and the [retired dependency inventory](docs/npm-inventory.md). [Verification notes](docs/VERIFICATION.md) document what was tested and what remains uncertain.
- Pinned inputs live in [sources.json](sources.json) and [flake.lock](flake.lock). There is no updater. Check the diff before taking a new revision. Rebuild, retest, stop the old session and reinstall. When changing source hashes, use a fresh checkout or fresh archive cache.
- To uninstall, stop the session, remove the two bindings and reload. Remove the dedicated user installation directory and symlink, or remove the Nix profile entry. Keep or delete your private draft separately.

## License and credits

Copyright (C) 2025–2026 the PoE Upgrade Checker authors (github.com/ets-public) and contributors. Modified as **Exile Lens** in 2026. [GPL version 3](LICENSE) with [additional terms and original credits](NOTICE.md). [Historical route credits](docs/route-notices.md) are retained. Path of Building and luautf8 ship with their own licenses. Game data belongs to Grinding Gear Games. [GGG third-party policy](https://www.pathofexile.com/developer/docs) applies. Report issues to [this fork](https://github.com/nyaniel/exile-lens).
