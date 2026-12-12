-- Exercise the actual Hyprland callback without sending keys or accessing a desktop.
local current, commands, bindings = nil, {}, {}
hl = {
    get_active_window = function() return current end,
    exec_cmd = function(cmd) table.insert(commands, cmd) end,
    dsp = {exec_cmd = function(cmd) return cmd end},
    bind = function(keys, action, opts)
        assert(not opts.locked and not opts.repeating)
        bindings[keys] = {action=action, opts=opts}
    end,
}
dofile("packaging/hyprland.lua")
local copy = bindings["CTRL + C"]
assert(copy.opts.non_consuming and not copy.opts.release)
copy.action()
current = {class="terminal", initial_class="terminal"}
copy.action()
current = {class="steam_app_2694490", initial_class="other"}
copy.action()
assert(#commands == 0)
current.initial_class = current.class
copy.action()
assert(#commands == 1 and commands[1]:match(" show %-%-poe%-copy$"))
assert(bindings["SUPER + F4"].action:match(" remember$"))
assert(bindings["SUPER + SHIFT + F4"].action:match(" remember %-%-second$"))
print("PASS · Ctrl+C passes through and only launches a check in PoE2")
