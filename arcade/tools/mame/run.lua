-- Tatsujin Ajax Rev. (arcade) - MAME autoboot driver script.
--
--   TJ_OUT=/abs/out /opt/src/mame/tj truxton -rompath ROMS -video none -sound none \
--        -nothrottle -snapview native -autoboot_script tools/mame/run.lua
--
-- Region is forced to Japan (territory jumper 0) unless TJ_REGION is set.
-- Environment:
--   TJ_OUT     output folder (absolute path)
--   TJ_FRAMES  frames to run (default 600)
--   TJ_SNAPS   frame numbers to save as PNG ("60,300" or "100-200/10")
--   TJ_DUMPS   frame numbers at which to dump work RAM $80000-$83FFF to ram_NNNNN.bin, plus
--              spriteram/spritesizeram/paletteram_0/_1_NNNNN.bin (big-endian words)
--   TJ_INPUTS  file, lines "frame port field value" e.g. "400 :SYSTEM Coin 1 1"
--              (value held from that frame until changed; for :DSWA/:DSWB fields the
--              value is the raw field value, e.g. "1100 :DSWA Service Mode 4" = invulnerable)
--   TJ_POKES   file, lines "frame-[frame] addr value" (word writes every frame in range,
--              e.g. "600-99999 81234 0000")
--   TJ_PEEK    hex word addresses logged every frame to log.txt
--   TJ_INVULN  any value: player can't be hit (see below)
--   TJ_COVER   frame at which to start ROM read coverage (writes cover.bin at exit)
local out    = os.getenv("TJ_OUT") or "tj_out"
local frames = tonumber(os.getenv("TJ_FRAMES") or "600")
local scr    = manager.machine.screens[":screen"]
local space  = manager.machine.devices[":maincpu"].spaces["program"]
local ports  = manager.machine.ioport.ports
os.execute('mkdir -p "' .. out .. '"')
local log = io.open(out .. "/log.txt", "w")

local function frameset(spec)
    local set = {}
    for part in string.gmatch(spec or "", "[^,]+") do
        local a, b, step = part:match("^(%d+)-(%d+)/(%d+)$")
        if not a then a, b = part:match("^(%d+)-(%d+)$"); step = 1 end
        if a then
            for i = tonumber(a), tonumber(b), tonumber(step) do set[i] = true end
        elseif tonumber(part) then set[tonumber(part)] = true end
    end
    return set
end
local snaps = frameset(os.getenv("TJ_SNAPS"))
local dumps = frameset(os.getenv("TJ_DUMPS"))
local peeks = {}
for a in string.gmatch(os.getenv("TJ_PEEK") or "", "%x+") do peeks[#peeks + 1] = tonumber(a, 16) end

local region = tonumber(os.getenv("TJ_REGION") or "0")
for _, field in pairs(ports[":TJUMP"].fields) do
    if field.name == "Region" then field.user_value = region end
end

local events, held = {}, {}
local f = os.getenv("TJ_INPUTS")
if f then
    for line in io.lines(f) do
        local fr, port, name, val = line:match("^(%d+)%s+(%S+)%s+(.-)%s+(%w+)%s*$")
        if fr then events[#events + 1] = {tonumber(fr), port, name, tonumber(val)} end
    end
end
local pokes = {}
f = os.getenv("TJ_POKES")
if f then
    for line in io.lines(f) do
        local a, b, addr, val = line:match("^(%d+)-?(%d*)%s+(%x+)%s+(%x+)")
        if a then pokes[#pokes + 1] = {tonumber(a), tonumber(b) or tonumber(a), tonumber(addr, 16), tonumber(val, 16)} end
    end
end

local cov, cover_at = {}, tonumber(os.getenv("TJ_COVER") or "-1")
-- reads made by the ROM checksum routines don't count (MAME reports PC already past the
-- reading instruction, so the ranges run 2-4 bytes long; boot check $5050-$5078, hidden $1328-$132C,
-- in-game checks $3090-$3096, $43DE-$43E6, $4C9E-$4CA8)
local ccpu = manager.machine.devices[":maincpu"]
local pcstate = ccpu.state["PC"]
local function is_checksum(pc)
    return (pc >= 0x5050 and pc <= 0x5078) or (pc >= 0x1328 and pc <= 0x132c) or (pc >= 0x3090 and pc <= 0x3096)
        or (pc >= 0x43de and pc <= 0x43e6) or (pc >= 0x4c9e and pc <= 0x4ca8)
end
local function arm_cover()
    cover_tap = space:install_read_tap(0x000000, 0x03ffff, "cover", function(offset, data, mask)
        if offset >= 0x3000 and is_checksum(pcstate.value) then return end
        if (mask & 0xff00) ~= 0 then cov[offset] = true end
        if (mask & 0x00ff) ~= 0 then cov[offset + 1] = true end
    end)
end

-- TJ_INVULN=1: the game's own invulnerability (Service Mode DIP, tested at $517E in the
-- player-hit routine), faked only for that one read so the title loop doesn't enter test mode.
if os.getenv("TJ_INVULN") then
    invuln_pc = manager.machine.devices[":maincpu"].state["PC"]
    invuln_tap = space:install_read_tap(0x81b78, 0x81b79, "invuln", function(offset, data, mask)
        local pc = invuln_pc.value
        if pc >= 0x517e and pc <= 0x518a then return data | 0x0004 end
    end)
end

local n = 0
frame_sub = emu.add_machine_frame_notifier(function()
    n = n + 1
    collectgarbage("step", 1000)   -- tap callbacks allocate; without this MAME grows to GBs
    if n == cover_at then arm_cover() end
    for _, e in ipairs(events) do
        if e[1] == n then held[e[2] .. "|" .. e[3]] = e end
    end
    for k, e in pairs(held) do
        local fld = ports[e[2]].fields[e[3]]
        if e[2]:match("^:DSW") then          -- DIP switch: value is the raw field value
            fld.user_value = e[4]; held[k] = nil
        else fld:set_value(e[4]) end
    end
    for _, p in ipairs(pokes) do
        if n >= p[1] and n <= p[2] then space:write_u16(p[3], p[4]) end
    end
    if #peeks > 0 then
        local s = {}
        for _, a in ipairs(peeks) do s[#s + 1] = string.format("%04X", space:read_u16(a)) end
        log:write(string.format("F %d %s\n", n, table.concat(s, " ")))
    end
    if snaps[n] then scr:snapshot(string.format("%s/f%05d.png", out, n)) end
    if dumps[n] then
        local fh = io.open(string.format("%s/ram_%05d.bin", out, n), "wb")
        fh:write(space:read_range(0x80000, 0x83fff, 8)); fh:close()
        -- video state: FCU sprite RAM (256 x 4 words), sprite size LUT, both palette RAMs
        local sh = manager.machine.memory.shares
        for _, name in ipairs({"spriteram", "spritesizeram", "paletteram_0", "paletteram_1"}) do
            local m = sh[":" .. name]
            if m then
                local t = {}
                for i = 0, m.size - 2, 2 do t[#t + 1] = string.pack(">I2", m:read_u16(i)) end
                local vf = io.open(string.format("%s/%s_%05d.bin", out, name, n), "wb")
                vf:write(table.concat(t)); vf:close()
            end
        end
    end
    if n >= frames then
        if cover_at >= 0 then
            local fh = io.open(out .. "/cover.bin", "wb")
            local t = {}
            for a = 0, 0x3ffff do t[#t + 1] = cov[a] and "\1" or "\0" end
            fh:write(table.concat(t)); fh:close()
        end
        log:close(); manager.machine:exit()
    end
end)
