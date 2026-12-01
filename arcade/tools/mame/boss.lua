-- Boss kill-time measurement (load AFTER run.lua's settings: this file is prepended to run.lua
-- by scripts/boss.sh). Damage model (NOTES.md): big enemies get HP in +$1C at $82A8 (scaled by
-- power 2:3:4), hits add to +$2A, $82CE accumulates them in +$2C, death when +$2C >= +$1C.
--
--   TJ_WEAPON  0 red, 8 green, $10 blue (poked every frame from TJ_ARM)
--   TJ_ARM     frame from which weapon/power are forced (default 1200)
--   TJ_MINHP   smallest initial HP to track (default 300: bosses and big mid-size enemies)
--   TJ_DIST    vertical distance kept under the boss in pixels (default 80)
--   TJ_SWEEP   frames of a 64 px left-right sweep at the start of each fight (blue lock-on; default 0)
-- Writes TJ_OUT/boss.txt: one line per tracked enemy.
local space  = manager.machine.devices[":maincpu"].spaces["program"]
local bpc    = manager.machine.devices[":maincpu"].state["PC"]
local bscr   = manager.machine.screens[":screen"]
local bout   = (os.getenv("TJ_OUT") or "tj_out")
os.execute('mkdir -p "' .. bout .. '"')
local bfh    = io.open(bout .. "/boss.txt", "w")
local WEAPON = tonumber(os.getenv("TJ_WEAPON") or "0")
local ARM    = tonumber(os.getenv("TJ_ARM") or "1200")
local MINHP  = tonumber(os.getenv("TJ_MINHP") or "300")
local DIST   = tonumber(os.getenv("TJ_DIST") or "80")
local SWEEP  = tonumber(os.getenv("TJ_SWEEP") or "0")
local P = 0x81820
-- TJ_ONLY: comma-separated progress values ($81D1C) to track, e.g. the five stage bosses of loop 1
-- on the Japanese board: "17,39,57,77,99" (others are skipped, so a mid-size enemy the ship can't
-- reach doesn't block the boss behind it)
local only = nil
if os.getenv("TJ_ONLY") then
    only = {}
    for v in string.gmatch(os.getenv("TJ_ONLY"), "%d+") do only[tonumber(v)] = true end
end

local cur = nil      -- {base, hp, born, first, frames}
boss_tap = space:install_write_tap(0x80000, 0x83fff, "bossinit", function(offset, data, mask)
    if bpc.value == 0x82ac and data >= MINHP and data < 0xF000 and not cur
       and (not only or only[space:read_u16(0x81d1c)]) then
        cur = {base = offset - 0x1c, hp = data, born = bscr:frame_number(), first = nil,
               prog = space:read_u16(0x81d1c)}
    end
end)

boss_sub = emu.add_machine_frame_notifier(function()
    local f = bscr:frame_number()
    if f >= ARM then
        space:write_u16(P + 0x20, WEAPON); space:write_u16(P + 0x22, WEAPON)
        space:write_u16(P + 0x24, 2); space:write_u8(P + 0x1b, space:read_u8(P + 0x1b) | 0x10)
    end
    if not cur then return end
    local b = cur.base
    local t = f - cur.born
    local acc = space:read_u16(b + 0x2c)
    local dead
    if t > 2 and not cur.first and acc > 0 then cur.first = f end
    if t == 90 then bscr:snapshot(string.format("%s/boss_%06d.png", bout, cur.born)) end
    if os.getenv("TJ_BOSSDEBUG") and t < 400 and t % 4 == 0 then
        bfh:write(string.format("  t %d acc %d hp %d flags18 %04X w0 %04X w2 %04X x %04X y %04X\n", t, acc,
            space:read_u16(b + 0x1c), space:read_u16(b + 0x18), space:read_u16(b), space:read_u16(b + 2),
            space:read_u16(b + 6), space:read_u16(b + 4)))
    end
    dead = t > 2 and acc >= cur.hp     -- ($82D8: death when accumulated damage reaches HP)
    -- keep the ship under the boss
    local bx, by = space:read_u16(b + 6), space:read_u16(b + 4)
    local dx = 0
    if SWEEP > 0 and t < SWEEP then dx = math.floor(((t % 60) / 60.0 * 128 - 64) * 256) end
    local x = math.max(0x0800, math.min(0x7000, bx + dx))
    local y = math.max(0x1000, by - DIST * 256)
    space:write_u16(P + 6, x & 0xffff); space:write_u16(P + 4, y & 0xffff)
    if dead or t > 60 * 120 then
        bfh:write(string.format("boss obj %06X progress %3d hp %5d born %6d first %6d end %6d kill_frames %5d %s\n",
            b, cur.prog, cur.hp, cur.born, cur.first or -1, f, cur.first and (f - cur.first) or -1,
            dead and "" or "TIMEOUT"))
        bfh:flush(); cur = nil
    end
end)
