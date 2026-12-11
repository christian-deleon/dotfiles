-- Pods makes its AirPods mic the configured default source on every connect,
-- and the configured node normally outranks everything. Runs after that pick
-- and overrides it while the desk mic is plugged in; without the mic this
-- hook does nothing, so the AirPods (or the laptop mic) stay the default.

local preferred_sources = {
  "^alsa_input%.usb%-JIAYZ_BY%-GM18CU_",
}

local log = Log.open_topic ("s-prefer-dock-mic")

SimpleEventHook {
  name = "custom/prefer-dock-mic",
  after = { "default-nodes/find-selected-default-node",
            "default-nodes/find-stored-default-node" },
  before = { "default-nodes/find-best-default-node",
             "default-nodes/apply-default-node" },
  interests = {
    EventInterest {
      Constraint { "event.type", "=", "select-default-node" },
      Constraint { "default-node.type", "=", "audio.source" },
    },
  },
  execute = function (event)
    local available = event:get_data ("available-nodes")
    available = available and available:parse ()
    if not available then
      return
    end

    for _, pattern in ipairs (preferred_sources) do
      for _, props in ipairs (available) do
        local name = props ["node.name"]
        if name and name:find (pattern) then
          log:info ("preferring " .. name .. " as default source")
          event:set_data ("selected-node-priority", 50000)
          event:set_data ("selected-node", name)
          return
        end
      end
    end
  end
}:register ()
