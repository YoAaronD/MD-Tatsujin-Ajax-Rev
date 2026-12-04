-- Tatsujin Ajax Rev. as a MAME plugin: when the truxton set starts, patch its ROMs in memory and supply
-- the extra 256 KB of program at $40000-$7FFFF (stock MAME maps only 256 KB). truxton.zip is untouched.
-- Every other game is left alone. Turn it on in MAME: Plugin Options > Tatsujin Ajax Rev.
local exports = { name = 'ajaxrev', version = '1.0', description = 'Tatsujin Ajax Rev.', license = 'MIT', author = { name = 'Tatsujin Ajax Rev.' } }
local ajaxrev = exports
local dir = debug.getinfo(1, 'S').source:match('^@(.*[/\\])') or ''
local reset_sub, tap, tap_p1, tap_region
-- Button 3 (rapid shot): stock MAME's truxton has only 2 buttons, so the plugin adds it to the P1 port
-- the sound CPU reads (bit 6). Any of these MAME input codes counts as button 3:
local BUTTON3 = { 'KEYCODE_SPACE', 'JOYCODE_1_BUTTON3' }

local function slurp(name, mode)
	local f = io.open(dir .. name, mode)
	if not f then emu.print_error('ajaxrev: cannot open ' .. dir .. name) return nil end
	local d = f:read('a'); f:close(); return d
end

local function apply()
	if emu.romname() ~= 'truxton' then return end
	local hi, patch = slurp('tatsujin_ajax_rev_hi.bin', 'rb'), slurp('tatsujin_ajax_rev_patch.txt', 'r')
	if not hi or not patch then return end
	local regions = manager.machine.memory.regions
	for rn, ofs, hex in patch:gmatch('(%w+) (%x+) (%x+)') do
		local r, o = regions[':' .. rn], tonumber(ofs, 16)
		for i = 1, #hex, 2 do r:write_u8(o + (i - 1) // 2, tonumber(hex:sub(i, i + 1), 16)) end
	end
	local byte = string.byte
	local space = manager.machine.devices[':maincpu'].spaces['program']
	local input = manager.machine.input
	local b3 = {}
	for _, t in ipairs(BUTTON3) do local c = input:code_from_token(t); if c then b3[#b3 + 1] = c end end
	local io = manager.machine.devices[':audiocpu'].spaces['io']
	if tap_p1 then tap_p1:remove() end
	tap_p1 = io:install_read_tap(0x00, 0x00, 'ajaxrev_b3', function(offset, data, mask)
		for _, c in ipairs(b3) do if input:code_pressed(c) then return data | 0x40 end end
		return data
	end)
	-- Region: the hack is made for the Japanese board (TATSUJIN title, notice screen, layout); stock MAME
	-- defaults the territory jumpers to Europe (TRUXTON). Force Japan (jumpers 1-3 = 0).
	if tap_region then tap_region:remove() end
	tap_region = io:install_read_tap(0x70, 0x70, 'ajaxrev_region', function(offset, data, mask)
		return data & 0xf8
	end)
	if tap then tap:remove() end
	tap = space:install_read_tap(0x40000, 0x7ffff, 'ajaxrev', function(offset, data, mask)
		local i = offset - 0x40000 + 1
		return (byte(hi, i) << 8) | byte(hi, i + 1)
	end)
	emu.print_info('ajaxrev: Tatsujin Ajax Rev. applied')
end

function ajaxrev.startplugin()
	reset_sub = emu.add_machine_reset_notifier(apply)
end

return exports
