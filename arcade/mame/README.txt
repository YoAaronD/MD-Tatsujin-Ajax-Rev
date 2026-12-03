Tatsujin Ajax Rev. (arcade) for MAME

A MAME plugin: when you start Tatsujin (the truxton set), it patches the game in memory and supplies
the extra program space the hack needs. Your truxton.zip is not changed, so MAME shows no checksum
warning. Other games are not touched. Needs MAME 0.227 or newer.

1. Copy the "ajaxrev" folder into MAME's "plugins" folder (next to hiscore, cheat, ...).
2. Start MAME, open General Settings > Plugins (or Plugin Options) and turn on "Tatsujin Ajax Rev.".
   Restart MAME when it asks.
3. Start Tatsujin as usual. "AJAX REV." under the title logo means it worked.

While the plugin is on, truxton always starts as Ajax Rev. For the original game, choose
OPTIONS > RULES: ORIGINAL in the game's menu, or turn the plugin off.
Command line instead of the menu: mame truxton -plugin ajaxrev
