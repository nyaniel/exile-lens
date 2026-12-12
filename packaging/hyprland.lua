-- BEGIN EXILE LENS
do
    -- A physical Ctrl+C still reaches PoE2. Read the copy once in this game only.
    local lens = '"$HOME/.local/bin/exile-lens"'
    hl.bind("CTRL + C", function()
        local w = hl.get_active_window()
        if w and w.class == "steam_app_2694490" and w.initial_class == w.class then
            hl.exec_cmd(lens .. " show --poe-copy")
        end
    end, { non_consuming = true, description = "PoE2 only · compare copied gear once" })

    local function bind(keys, description, args)
        hl.bind(keys, hl.dsp.exec_cmd(lens .. " " .. args), { description = description })
    end
    bind("SUPER + F2", "Compare gear (read clipboard once)", "show")
    bind("SUPER + F3", "Dismiss gear comparison", "dismiss")
    bind("SUPER + F4", "Save shown gear as worn", "remember")
    bind("SUPER + SHIFT + F4", "Save shown gear in second slot", "remember --second")
end
-- END EXILE LENS
