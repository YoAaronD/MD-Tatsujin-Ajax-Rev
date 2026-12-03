Tatsujin Ajax Rev. (arcade) for MAME

Your truxton.zip is not changed. The script patches the ROMs in memory when MAME starts
and supplies the extra 256 KB of program the hack needs (stock MAME only has 256 KB).

1. Put these three files in one folder (any folder):
   tatsujin_ajax_rev.lua, tatsujin_ajax_rev_hi.bin, tatsujin_ajax_rev_patch.txt
2. Start MAME from a command prompt:
   mame truxton -autoboot_script "C:\path\to\tatsujin_ajax_rev.lua"
   (MAME 0.227 or newer; truxton.zip in your usual rompath. The CRC warning does not appear:
   the zip itself is untouched.)
3. "AJAX REV." under the title logo means it worked.
