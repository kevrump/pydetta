-- Usage: wrk -s requests.lua URL -- json|items|create|users
local scenario

function init(args)
   scenario = args[1]
   math.randomseed(1)
end

function request()
   if scenario == "json" then
      return wrk.format("GET", "/json")
   elseif scenario == "items" then
      return wrk.format("GET", "/items/" .. math.random(10000) .. "?q=hello")
   elseif scenario == "create" then
      return wrk.format("POST", "/items", { ["Content-Type"] = "application/json" },
         '{"name": "Lamp", "price": 19.5, "tags": ["home", "light"]}')
   end
   return wrk.format("GET", "/users/" .. math.random(10000))
end

function done(summary, latency, requests)
   local errors = summary.errors
   io.write(string.format("RESULT %f %f %d\n",
      summary.requests / (summary.duration / 1e6), latency:percentile(99) / 1000,
      errors.connect + errors.read + errors.write + errors.status + errors.timeout))
end
