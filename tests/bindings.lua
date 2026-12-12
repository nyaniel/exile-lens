-- Run the real binding block with simulated focus and a recording dispatcher.
local current, commands, bindings, events, keys = nil, {}, {}, {}, {}
local desktop = {class="terminal", initial_class="terminal"}
local game = {class="steam_app_2694490", initial_class="steam_app_2694490"}
local changed = {class=game.class, initial_class="other"}
hl = {
    get_active_window = function() return current end,
    on = function(event, callback) events[event] = callback end,
    exec_cmd = function(cmd) table.insert(commands, cmd) end,
    dispatch = function(state)
        assert(not state.window)
        table.insert(keys, state.key .. ":" .. state.state .. ":" .. state.mods)
    end,
    dsp = {
        exec_cmd = function(cmd) return cmd end,
        send_key_state = function(state) return state end,
    },
    bind = function(chord, action, opts)
        assert(not opts.locked and not opts.repeating and not opts.release)
        assert(not bindings[chord])
        local bind = {action=action, opts=opts, enabled=true}
        function bind:set_enabled(enabled)
            assert(type(enabled) == "boolean")
            self.enabled = enabled
        end
        bindings[chord] = bind
        return bind
    end,
}
dofile("packaging/hyprland.lua")
local copy = bindings["CTRL + C"]
local back, forward, second = bindings["mouse:275"], bindings["mouse:276"], bindings["SHIFT + mouse:276"]
local up, down = bindings["SHIFT + mouse:275"], bindings["CTRL + mouse:275"]
assert(copy.opts.non_consuming)
local function verify_buttons(enabled)
    for _, bind in ipairs({back, forward, second, up, down}) do
        assert(bind.enabled == enabled and not bind.opts.non_consuming)
    end
end
local function focus(window)
    current = window
    events["window.active"](window)
    verify_buttons(window == game)
end
verify_buttons(false)
copy.action()
focus(desktop)
copy.action()
focus(changed)
copy.action()
assert(#commands == 0 and #keys == 0)
focus(game)
assert(#commands == 0 and #keys == 0)
copy.action()
assert(#commands == 1 and commands[1]:match(" show %-%-poe%-copy %-%-thumb%-buttons$") and #keys == 0)
back.action()
assert(#commands == 2 and commands[2] == commands[1])
assert(table.concat(keys, " ") == "Control_L:down: C:down:CTRL C:up:CTRL Control_L:up:CTRL")
forward.action()
second.action()
assert(#commands == 4 and #keys == 4)
assert(commands[3]:match(" remember$") and commands[3] == bindings["SUPER + F4"].action)
assert(commands[4]:match(" remember %-%-second$") and commands[4] == bindings["SUPER + SHIFT + F4"].action)
up.action()
down.action()
assert(#commands == 6 and #keys == 4)
assert(commands[5]:match(" adjust up$") and commands[6]:match(" adjust down$"))
-- If focus changes between matching and dispatch, no copy or save.
current = desktop
back.action()
forward.action()
second.action()
up.action()
down.action()
assert(#commands == 6 and #keys == 4)
events["config.reloaded"]()
verify_buttons(false)
focus(game)
focus(nil)
assert(bindings["SUPER + F2"].action:match(" show$"))
assert(bindings["SUPER + F3"].action:match(" dismiss$"))
print("PASS · PoE2 focus, reload, one copy per Back, local Forward saves and keyboard fallback")
