# Art

- `marker.png` — the hitbox marker, used by `build_patch.py` when present. 48x16 indexed PNG in
  screen orientation: three 16x16 frames (level, slight bank, full bank); the hit disc is centred
  between pixels 7 and 8. Keep the palette indices: 0 transparent, 1 core light, 2 core dark (both
  recoloured per weapon in game; red shown), 3 rim, 4 outline, 5 inner ring. Edit pixels freely; to
  add colours 6-15, ask for them to be added to the marker palette in `build_patch.py`.
- `ship_reference.png` — the ship in the same three poses (32x32 each, its centre = the marker
  centre), for lining things up. Not used by the build.

Regenerate `marker.png` from the built-in art: `python3 tools/marker_png.py export art/marker.png`.
