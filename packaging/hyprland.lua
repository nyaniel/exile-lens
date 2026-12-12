-- BEGIN EXILE LENS
do
    local lens = '"$HOME/.local/bin/exile-lens"'
    local thumb_buttons = true  -- Set false if you use these buttons for skills.
    local check = lens .. " show --poe-copy" .. (thumb_buttons and " --thumb-buttons" or "")
    local function in_game(w)
        return w ~= nil and w.class == "steam_app_2694490" and w.initial_class == w.class
    end

    -- A physical Ctrl+C still reaches PoE2.
    hl.bind("CTRL + C", function()
        if in_game(hl.get_active_window()) then
            hl.exec_cmd(check)
        end
    end, { non_consuming = true, description = "PoE2 only · compare copied gear once" })

    if thumb_buttons then
        -- Consume the side buttons only in PoE2. Recheck focus on the press.
        local buttons = {}
        local function button(keys, description, action)
            local binding = hl.bind(keys, function()
                if in_game(hl.get_active_window()) then action() end
            end, { description = "PoE2 only · " .. description })
            table.insert(buttons, binding)
        end
        button("mouse:275", "Copy and compare hovered gear", function()
            -- One complete Ctrl+C on press. No repeat, release callback or timer.
            -- Proton also needs the modifier key events, beyond the X11 state mask.
            hl.dispatch(hl.dsp.send_key_state({ mods = "", key = "Control_L", state = "down" }))
            hl.dispatch(hl.dsp.send_key_state({ mods = "CTRL", key = "C", state = "down" }))
            hl.dispatch(hl.dsp.send_key_state({ mods = "CTRL", key = "C", state = "up" }))
            hl.dispatch(hl.dsp.send_key_state({ mods = "CTRL", key = "Control_L", state = "up" }))
            hl.exec_cmd(check)
        end)
        button("mouse:276", "Save shown gear as worn", function() hl.exec_cmd(lens .. " remember") end)
        button("SHIFT + mouse:276", "Save shown gear in second slot", function()
            hl.exec_cmd(lens .. " remember --second")
        end)
        button("SHIFT + mouse:275", "Raise guide level", function() hl.exec_cmd(lens .. " adjust up") end)
        button("CTRL + mouse:275", "Lower guide level", function() hl.exec_cmd(lens .. " adjust down") end)
        local function follow_focus(w)
            for _, binding in ipairs(buttons) do
                if tostring(binding) ~= "HL.Keybind(expired)" then binding:set_enabled(in_game(w)) end
            end
        end
        hl.on("window.active", follow_focus)
        hl.on("config.reloaded", function() follow_focus(hl.get_active_window()) end)
        follow_focus(hl.get_active_window())
    end

    local function bind(keys, description, args)
        hl.bind(keys, hl.dsp.exec_cmd(lens .. " " .. args), { description = description })
    end
    bind("SUPER + F2", "Compare gear (read clipboard once)", "show")
    bind("SUPER + F3", "Dismiss gear comparison", "dismiss")
    bind("SUPER + F4", "Save shown gear as worn", "remember")
    bind("SUPER + SHIFT + F4", "Save shown gear in second slot", "remember --second")
end
-- END EXILE LENS
