-- Personal keybinding overrides. Omarchy defaults load first.
-- See current bindings: omarchy menu keybindings --print

local home = os.getenv("HOME") or ""

require("hypr.classic-workspaces")

-- Browser profiles (stock SUPER+SHIFT+ALT+B is private mode).
-- Skip omarchy-launch-browser: 4.0 systemd-runs the process (drops Hyprland's
-- activation token) and treats --profile-directory as a URL, then focuses the
-- first existing browser window. Pre-4.0 was uwsm-app, which still works.
hl.unbind("SUPER + SHIFT + RETURN")
o.bind("SUPER + SHIFT + RETURN", "Browser", { launch = 'google-chrome-stable --new-window --profile-directory=Default' })
hl.unbind("SUPER + SHIFT + B")
o.bind("SUPER + SHIFT + B", "Browser", { launch = 'google-chrome-stable --new-window --profile-directory=Default' })
hl.unbind("SUPER + SHIFT + ALT + B")
o.bind("SUPER + SHIFT + ALT + B", "Browser (thazen.com)", { launch = 'google-chrome-stable --new-window --profile-directory="Profile 2"' })

o.bind("SUPER + SHIFT + K", "K9s", { tui = "k9s" })
o.bind("SUPER + SHIFT + V", "VMware Workstation", {
  focus = "^[Vv]mware$",
  launch = "env GDK_SCALE=1 GDK_DPI_SCALE=1 vmware",
})

-- Stock SUPER+SHIFT+G is Signal.
hl.unbind("SUPER + SHIFT + G")
o.bind("SUPER + SHIFT + G", "Grok Bot", {
  focus = "^grok-bot$",
  launch = home .. "/.local/share/grok-bot/appimage",
})

-- Stock binds SUPER+/ to monitor scale cycling; passwords stay on SUPER+SHIFT+/.
hl.unbind("SUPER + SLASH")
hl.unbind("SUPER + ALT + SLASH")

-- Web apps. Unbind only where Quattro already claims the chord.
o.bind("SUPER + A", "Grok", 'omarchy-launch-webapp "https://grok.com" --profile-directory="Default"')
o.bind("SUPER + M", "Proton Mail", 'omarchy-launch-webapp "https://mail.proton.me/u/0/inbox" --profile-directory="Default"')
o.bind("SUPER + SHIFT + T", "Todoist", 'omarchy-launch-webapp "https://app.todoist.com/app/today" --profile-directory="Default"')
-- Stock SUPER+SHIFT+A is ChatGPT.
hl.unbind("SUPER + SHIFT + A")
o.bind("SUPER + SHIFT + A", "Claude", 'omarchy-launch-webapp "https://claude.ai" --profile-directory="Default"')
-- Stock HEY Calendar, Email and New email; HEY isn't used here.
hl.unbind("SUPER + SHIFT + C")
hl.unbind("SUPER + SHIFT + E")
hl.unbind("SUPER + SHIFT + ALT + E")
o.bind("SUPER + SHIFT + C", "Open WebUI", 'omarchy-launch-webapp "https://chat.deleon.me/" --profile-directory="Default"')
hl.unbind("SUPER + SHIFT + X")
o.bind("SUPER + SHIFT + X", "X", 'omarchy-launch-webapp "https://x.com/" --profile-directory="Default"')
hl.unbind("SUPER + SHIFT + Y")
o.bind("SUPER + SHIFT + Y", "YouTube", 'omarchy-launch-webapp "https://youtube.com/" --profile-directory="Profile 1"')
hl.unbind("SUPER + SHIFT + ALT + A")
o.bind("SUPER + SHIFT + ALT + A", "Athenis", 'omarchy-launch-webapp "https://app.athenis.io/" --profile-directory="Default"')
o.bind("SUPER + SHIFT + ALT + T", "Twitch", 'omarchy-launch-webapp "https://www.twitch.tv/" --profile-directory="Profile 1"')
o.bind("SUPER + SHIFT + ALT + K", "kick", 'omarchy-launch-webapp "https://www.kick.com/" --profile-directory="Profile 1"')
-- Stock SUPER+ALT+SHIFT+F opens Files in the terminal's directory.
hl.unbind("SUPER + ALT + SHIFT + F")
o.bind("SUPER + SHIFT + ALT + F", "Dropbox", 'omarchy-launch-webapp "https://www.dropbox.com/home" --profile-directory="Default"')
hl.unbind("SUPER + SHIFT + ALT + G")
o.bind("SUPER + SHIFT + ALT + G", "Grafana", 'omarchy-launch-webapp "https://cedeleon.grafana.net" --profile-directory="Default"')
o.bind("SUPER + SHIFT + ALT + H", "HomeAssistant", 'omarchy-launch-webapp "http://homeassistant.local:8123/config/" --profile-directory="Default"')
o.bind("SUPER + SHIFT + ALT + S", "Slack", 'omarchy-launch-webapp "https://app.slack.com/client/" --profile-directory="Profile 2"')
o.bind("SUPER + SHIFT + ALT + V", "TradingView", 'omarchy-launch-webapp "https://www.tradingview.com/chart/" --profile-directory="Default"')

-- Copilot key / SUPER+CTRL+X: push-to-talk with whichever dictation backend
-- Omarchy has selected (stock is menu + toggle).
hl.unbind("SUPER + SHIFT + code:201")
hl.unbind("SUPER + CTRL + X")
if o.dictation_installed and o.dictation_installed() then
  o.bind("SUPER + SHIFT + code:201", "Dictation (start)", "omarchy-dictation start")
  o.bind("SUPER + SHIFT + code:201", "Dictation (stop)", "omarchy-dictation stop", { release = true })
  o.bind("SUPER + CTRL + X", "Dictation (start)", "omarchy-dictation start")
  o.bind("SUPER + CTRL + X", "Dictation (stop)", "omarchy-dictation stop", { release = true })
end

o.bind("SHIFT + PRINT", "Screenshot to dev server", home .. "/.config/hypr/screenshot-to-dev.sh")

o.bind("SUPER + CTRL + M", "Cycle monitor arrangement", home .. "/.config/hypr/monitor-setup.sh --swap")

-- Stock SUPER+CTRL+R is reminder-set; rescue stays on this chord.
hl.unbind("SUPER + CTRL + R")
o.bind("SUPER + CTRL + R", "Rescue displays (force on)", home .. "/.config/hypr/screen-rescue.sh", { locked = true })

-- Stock bind reloads Hyprland (flashes eDP-1 / reshuffles desk OLEDs).
hl.unbind("SUPER + CTRL + BACKSPACE")
o.bind("SUPER + CTRL + BACKSPACE", "Square focused window", home .. "/.config/hypr/square-tile-toggle.sh")

o.bind("SUPER + CTRL + SHIFT + W", "Work layout (workspaces 6 + 7)", require("hypr.worklayout").apply)
