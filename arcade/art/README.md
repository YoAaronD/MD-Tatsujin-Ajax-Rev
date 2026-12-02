# Art

- `marker.png` — the hitbox marker, used by `build_patch.py` when present. 80x16 PNG in screen
  orientation: five 16x16 frames (level, slight left, full left, slight right, full right; screen
  directions, cosmetic only: the hit disc is the same both ways); the hit disc is centred between
  pixels 7 and 8. Indexed or RGBA (RGBA colours must match the slot colours exactly). Keep the palette indices (colours live in `build_patch.py`, MK_WEAPON / MK_FIXED):
  0 transparent; 3 rim light and 4 outline are fixed; all others follow the weapon (red shown):
  1 core light, 2 core mid, 5 core speckle, 6 core centre, 7 core edge, 8 dark rim shade,
  9 / 10 rim greys. Slots 11-15 are free: ask for colours to be added.
- `ship_reference.png` — the ship in the same three poses (32x32 each, its centre = the marker
  centre), for lining things up. Not used by the build.

Regenerate `marker.png` from the built-in art: `python3 tools/marker_png.py export art/marker.png`.
