# Verification record · 2026-12-12

## Engine selection

The upstream checker fetched PoB2 v0.23.1. The newest release at review was [v0.25.0](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/tag/v0.25.0). We selected [86854871610b](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/commit/86854871610bb027d672a9a6076dba260398d9b2), the PoB2 default branch head checked on 2026-12-12. The [intervening changes](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/compare/v0.25.0...86854871610bb027d672a9a6076dba260398d9b2) included 1.0 data and calculation fixes. This is a post-release snapshot. Values can differ from the desktop release even when both report 0.25.0. Compare the same revision, skill selection, weapon set, configuration, enemy and gear.

The worker requires PoB2's active tree version `1_0`. The separate save-format field `targetVersion="0_1"` is expected for these PoB2 saves. The code never changes an old tree version string to force a match.

## Reproducible comparisons

Run `make test` from the repository. The first build fetches only the source pins. The following tests run offline.

1. [The application](../native/worker.lua) asks upstream for a miscellaneous calculator and uses temporary slot replacements. [The independent control](../tests/reference.lua) starts stock LuaJIT with PoB's own HeadlessWrapper, loads a fresh build, adds a real PoB item, equips it in the slot, populates the item controls, triggers ordinary frame recalculation and reads the main panel output. No application scoring code is used for the control. Both paths use identical upstream source data and the same Unicode library.
2. [Integration tests](../tests/integration_pob.py) compare every numeric field returned by the application with the control. Tolerance is 1e-8 relative or 1e-6 absolute. Nine states cover Spark and both rings, Lightning Arrow and bow/quiver on weapon sets 1 and 3, including their baselines. They check exact slot sets, repeated results, a changed build at the same path and an intentionally false saved Life value. The synthetic Spark fixture recalculates to 1,234 Life. The new ring gives 1,307 in Ring 2. Replacing Ring 1 costs 25 fire resistance points and triggers Review.
3. A separate check on an early-game planner conversion and synthetic swaps was repeated against both the pin and v0.25.0. The eight states per engine matched their respective equipped controls. Absolute damage differed between revisions. The guide and user files are not test inputs distributed here.
4. Other cases cover a missing base, a skipped modifier, guide-only recording and refusal to overwrite external builds, code decoding, expansion limits, invalid input, selection of ZIP entries, one paste invocation on success and failure, malformed local messages, warnings and budget ordering. A separate probe verifies the jailed worker can read its own files but cannot read a sibling file, write, fork or open a network socket.

The control exercises upstream behavior on trusted, synthetic data outside the application sandbox. Do not run arbitrary third-party saves through that test harness. This is parity testing with PoB. It cannot verify GGG's internal formulas or guarantee coverage of all skills, rare mechanics, jewels, buffs or special equipment.

## Desktop and package checks

For 0.2.0 on Arch, 14 Python unit tests, four PoB and isolation tests, the Lua binding test and the installed Wayland smoke test passed. The Lua test invokes the exact callback on simulated window classes. Focus loss and missing compositor metadata suppress clipboard reads in the CLI tests. The Wayland test changes the clipboard from a ring to a quiver before saving. Only the ring shown on the card is saved in the temporary draft's second ring slot. A stale build digest blocks recording.

The live Hyprland setup reported a non-consuming, non-repeating Ctrl+C binding, matched the Steam PoE2 window class and launched the installed application through the compositor with `warm`. These checks do not generate key presses or copy items from a game. The full Nix rebuild and nested Hyprland checks below used 0.1.0.

- Arch x86-64, GTK 4.24, gtk4-layer-shell 1.3, Python 3.14, LuaJIT 2.1 and libseccomp 2.6. Tested the CLI, staged install and user installation. The overlay was mapped on a live Hyprland 0.57 session at scale 1.5. A sample card appeared at logical (42, 42), the active window stayed unchanged and the layer disappeared on expiry. The compositor reported ordinary non-repeating shortcuts.
- `bash tests/wayland.sh` starts a disposable headless Sway compositor with two outputs at 1.0 and 1.5 scale. A fullscreen terminal keeps focus. The test uses a private clipboard, checks its contents after a comparison, verifies an overlay surface, zero keyboard interaction, pointer-region submission, two corners and a clean stop. Run `bash tests/wayland.sh ./result/bin/exile-lens` to exercise a Nix build.
- A separate run used a temporary wlroots display with wl_compositor and xdg_wm_base version 6, an AMD render node and a nested Hyprland 0.57.2 session inside a private network, PID and desktop namespace. A fullscreen foot window kept focus and fullscreen state while the installed application displayed its 418 × 294 layer at (42, 42) on the 1920 × 1080 virtual output. The test clipboard was unchanged, dismiss removed the layer, and stop exited. The minimal desktop had no working settings portal. This extra hardware-dependent setup is separate from the portable Sway test.
- The flake was built with an isolated Nix store on Arch, with its test phase enabled. The Nix-built launcher and graphical session were exercised separately. The default flake target is x86_64-linux. Real NixOS deployment, other architectures and a running PoE2 fullscreen session were not tested.

For an engine update, review upstream changes and license files, set the new archive revision and digest in [sources.json](../sources.json), use a fresh build directory and rerun `make test`, `nix flake check` and the Wayland test. Recheck upstream slot semantics, tree version and quest assumptions before accepting a changed baseline.
