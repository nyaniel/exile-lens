# Exile Lens 0.4.0 · 2026-12-13

- Added optional on-demand Steam level tracking for the Infernalist Witch campaign guide. A linked profile advances its estimated skills, supports, passive path and act bonuses on gear checks. Recorded equipment stays intact.
- Show the skills included in the damage estimate and keep the last validated draft when sync is unavailable. Other profiles continue to use manual levels.

# Exile Lens 0.3.2 · 2026-12-13

- Rechecking saved gear prioritizes the worn slot and shows zero change. A hypothetical second copy cannot win the comparison.
- Compare a sceptre in its existing hand, retain a compatible focus or shield and reject a second sceptre. Read the level cap on granted skills from copied gear.

# Exile Lens 0.3.1 · 2026-12-13

- List and switch class drafts with `exile-lens switch`. Each class keeps its saved equipment, guide settings and level.
- Catch PoB's fallback to Punch during guide imports. Recognize minion skills when the calculated skill name adds “Minion” to the gem name.

# Exile Lens 0.3.0 · 2026-12-13

- Added conservative crafting advice to magic and rare comparisons. See open affixes, sample additions, quality gains, random removal risks and numeric reroll examples for your own build.
- Added independent PoB equip tests for the previews. Recording an item retains the original rolls. Fixed a display error when comparing two saved rings.

# Exile Lens 0.2.2 · 2026-12-12

- Adjust the guide level in Steam PoE2 with Shift+Back and Ctrl+Back. Recheck the visible item using the cached copy. Set an exact level with `exile-lens level N`.
- Explain blocked saves with the required level, even in slots that still have guide equipment. Show exact matches to saved gear and identify a modifier skipped by PoB.

# Exile Lens 0.2.1 · 2026-12-12

- Tap Mouse Back to compare hovered gear in Steam PoE2. Hyprland sends one Ctrl+C chord for that press. The side buttons return to normal on focus loss.
- Tap Mouse Forward to save the visible item or Shift+Forward for the second slot. The card shows the active controls. Keyboard shortcuts remain available.

# Exile Lens 0.2.0 · 2026-12-12

- Added single-press Steam PoE2 comparisons on Hyprland. Ctrl+C passes through, with a second focus check before the single clipboard request.
- Save the visible item as worn with Super+F4 or use Super+Shift+F4 for a second slot. Only the default local guide draft can be updated.
- Distinguish guide placeholders from saved equipment in the card. Prioritize saved slots and show short verdicts for losses, level requirements and trade-offs.

# Exile Lens 0.1.0 · 2026-12-12

First native Linux version. This is an independent modification of the [upstream 0.5.9 tree](https://github.com/ets-public/poe2-upgrade-checker/tree/1b3110949bb54b869265a5f767e06bd25fc7885c).

- Replaced Electron, X11, simulated copy and clipboard polling with native Wayland layer shell and explicit compositor shortcuts.
- Replaced the dual-game calculation service and fallback scoring with a restricted PoB2 worker for the 1.0 tree. Added independent equip-and-recalculate tests.
- Added local guide conversion, manual gear snapshots, warnings and budget ranking from local offers.
- Removed telemetry, account access, network services, auto-update, log and game directory access, route data, website, installers and publishing workflows.
- Added Arch installation, a locked x86-64 Nix flake, and a [source and privacy audit](docs/AUDIT.md).

[Earlier history and contributor credits](https://github.com/ets-public/poe2-upgrade-checker/blob/1b3110949bb54b869265a5f767e06bd25fc7885c/CHANGELOG.md) remain in Git. See [NOTICE.md](NOTICE.md) for the original license terms.
