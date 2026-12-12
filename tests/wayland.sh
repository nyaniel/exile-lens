#!/usr/bin/env bash
# Only the disposable nested compositor receives the synthetic clipboard.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
app=${1:-./exile-lens}
runtime=$(mktemp -d)
export XDG_RUNTIME_DIR=$runtime
export XDG_CONFIG_HOME="$runtime/config-home"
unset DISPLAY WAYLAND_DISPLAY WAYLAND_SOCKET SWAYSOCK HYPRLAND_INSTANCE_SIGNATURE
export WLR_BACKENDS=headless WLR_HEADLESS_OUTPUTS=2 WLR_RENDERER=pixman XDG_CURRENT_DESKTOP=sway
cat > "$runtime/config" <<'CONF'
output HEADLESS-1 mode 1024x768 pos 0 0
output HEADLESS-2 mode 1920x1080 pos 1024 0 scale 1.5
default_border none
CONF
sway -c "$runtime/config" >"$runtime/compositor.log" 2>&1 &
pid=$!
cleanup() {
    if [[ -n ${lens:-} ]]; then kill "$lens" 2>/dev/null || true; fi
    if [[ -n ${owner:-} ]]; then
        kill "$owner" 2>/dev/null || true
        wait "$owner" 2>/dev/null || true
    fi
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    rm -rf -- "$runtime"
}
trap cleanup EXIT
for i in {1..60}; do
    sockets=("$runtime"/sway-ipc.*.sock)
    [[ -S "$runtime/wayland-1" && -S ${sockets[0]} ]] && break
    sleep .1
done
export WAYLAND_DISPLAY=wayland-1 SWAYSOCK=${sockets[0]}
[[ -S "$runtime/$WAYLAND_DISPLAY" && -S "$SWAYSOCK" ]]
swaymsg -t get_outputs | jq -e 'any(.[]; .name=="HEADLESS-2" and .scale==1.5)' >/dev/null
swaymsg 'focus output HEADLESS-2' >/dev/null
foot --config=/dev/null --title=FullscreenFixture sleep 40 >"$runtime/foot.log" 2>&1 &
sleep .6
swaymsg 'fullscreen enable' >/dev/null
focused() {
    swaymsg -t get_tree | jq -er '..|objects|select(.focused==true and .fullscreen_mode==1)|.id'
}
window=$(focused)
wl-copy --foreground --type text/plain < tests/fixtures/ring.txt &
owner=$!
sleep .2
kill -0 "$owner"
mkdir -p "$XDG_CONFIG_HOME/exile-lens"
build="$XDG_CONFIG_HOME/exile-lens/build.xml"
sed 's/<Build level="90"/<Build exileLensGuide="true" level="31"/' tests/fixtures/spark.xml > "$build"
trace="$runtime/trace"
WAYLAND_DEBUG=client "$app" show --thumb-buttons --build "$build" --corner top-right --monitor HEADLESS-2 --seconds 18 2>"$trace" &
lens=$!
# There are two maps on a cold start, the loading message and the result.
for i in {1..150}; do
    [[ $(grep -c 'set_margin(42, 42, 0, 0)' "$trace" || true) -ge 2 ]] && break
    kill -0 "$lens" || { tail "$trace"; exit 1; }
    sleep .1
done
[[ $(grep -c 'set_margin(42, 42, 0, 0)' "$trace") -ge 2 ]]
[[ $(focused) == "$window" ]]
wl-paste -n | cmp tests/fixtures/ring.txt -
# Change clipboard owner before saving. Remember must use the visible card.
wl-copy --foreground --type text/plain < tests/fixtures/quiver.txt &
next_owner=$!
wait "$owner" || true
owner=$next_owner
# A level-32 ring cannot be saved yet. Raising the guide level should
# recalculate that card, without picking up the quiver on the clipboard.
"$app" remember --second
"$app" adjust up
for i in {1..150}; do
    [[ $(grep -c 'set_margin(42, 42, 0, 0)' "$trace" || true) -ge 4 ]] && break
    sleep .1
done
grep -q '<Build .*level="32"' "$build"
! grep -q 'exileLensWorn="true"' "$build" || exit 1
[[ $(focused) == "$window" ]]
"$app" remember --second
for i in {1..150}; do
    grep -q 'exileLensWorn="true"' "$build" && break
    sleep .1
done
grep -q 'name="Ring 2" itemId="2" exileLensWorn="true"' "$build"
grep -q 'Storm Coil' "$build"
wl-paste -n | cmp tests/fixtures/quiver.txt -
# Exercise a real card with two recorded ring slots and a crafting preview.
"$app" show --build "$build" --item tests/fixtures/magic.txt --monitor HEADLESS-2 --corner top-right
sleep .6
"$app" dismiss --build "$build"
sed -i 's/name="Ring 1" itemId="1"/name="Ring 1" itemId="1" exileLensWorn="true"/' "$build"
cp "$build" "$runtime/saved"
maps=$(grep -c 'set_margin(42, 42, 0, 0)' "$trace")
"$app" show --build "$build" --item tests/fixtures/craft-rare.txt --monitor HEADLESS-2 --corner top-right
for i in {1..150}; do
    [[ $(grep -c 'set_margin(42, 42, 0, 0)' "$trace") -ge $((maps + 2)) ]] && break
    sleep .1
done
height=$(grep -oE 'set_size\([0-9]+, [0-9]+\)' "$trace" | tail -1 | cut -d' ' -f2 | tr -d ')')
[[ $height -ge 300 && $height -lt 675 ]]
[[ $(focused) == "$window" ]]
wl-paste -n | cmp tests/fixtures/quiver.txt -
"$app" dismiss --build "$build"
"$app" show --build "$build" --item tests/fixtures/bow.txt --corner bottom-left --monitor HEADLESS-1 --seconds 1
sleep 1.6
"$app" remember
[[ $(focused) == "$window" ]]
"$app" stop --build "$build"
wait "$lens"
lens=
cmp "$build" "$runtime/saved"
grep -q 'get_layer_surface(.*3, "exile-lens")' "$trace"
grep -q 'set_keyboard_interactivity(0)' "$trace"
grep -q 'set_margin(0, 0, 42, 42)' "$trace"
grep -q 'set_input_region(wl_region' "$trace"
! grep -Eq 'Traceback|CRITICAL|set_keyboard_interactivity\([12]\)' "$trace" || exit 1
echo "PASS · private clipboard, level change, ring save, two-ring craft card, fullscreen focus, two outputs and input policy"
