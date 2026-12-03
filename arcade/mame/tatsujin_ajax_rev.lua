-- Tatsujin Ajax Rev. (arcade) for stock MAME's truxton set.
-- The patched game needs 512 KB of program ROM; the real board (and stock MAME) has 256 KB.
-- This script patches the loaded ROMs in memory (your truxton.zip is not changed) and
-- serves the extra 256 KB at $40000-$7FFFF from tatsujin_ajax_rev_hi.bin.
-- Usage (all three files in one folder, run MAME from anywhere):
--   mame truxton -autoboot_script "C:\path\to\tatsujin_ajax_rev.lua"
local dir = debug.getinfo(1, 'S').source:match('^@(.*[/\\])') or ''
local function slurp(name, mode)
  local f = assert(io.open(dir .. name, mode), 'Tatsujin Ajax Rev.: cannot open ' .. dir .. name)
  local d = f:read('a'); f:close(); return d
end
local hi = slurp('tatsujin_ajax_rev_hi.bin', 'rb')
local patch = slurp('tatsujin_ajax_rev_patch.txt', 'r')
local regions = manager.machine.memory.regions
for rn, ofs, hex in patch:gmatch('(%w+) (%x+) (%x+)') do
  local r = assert(regions[':' .. rn], 'Tatsujin Ajax Rev.: region :' .. rn .. ' missing (not the truxton set?)')
  local o = tonumber(ofs, 16)
  for i = 1, #hex, 2 do r:write_u8(o + (i - 1) // 2, tonumber(hex:sub(i, i + 1), 16)) end
end
local byte = string.byte
local space = manager.machine.devices[':maincpu'].spaces['program']
ajaxrev_tap = space:install_read_tap(0x40000, 0x7ffff, 'ajaxrev', function(offset, data, mask)
  local i = offset - 0x40000 + 1
  return (byte(hi, i) << 8) | byte(hi, i + 1)
end)
emu.print_info('Tatsujin Ajax Rev. patch applied')
