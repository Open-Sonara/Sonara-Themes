# Official Sonara themes

The official themes for [Sonara](https://github.com/Open-Sonara/Sonara), the self-hosted music platform. They are listed in the [Sonara registry](https://github.com/Open-Sonara/Sonara-Registry), where administrators install them; everyone then picks one in their appearance settings.

| Theme | Modes | Look |
|-------|-------|------|
| [Midnight](themes/midnight) | dark, light | Deep blue-black surfaces with a soft violet accent; rounded font, 12 px corners |
| [Paper](themes/paper) | light, dark | Warm off-white pages and ink-like text with a terracotta accent; serif font, 6 px corners |
| [Nocturne](themes/nocturne) | dark | Ink-black with a violet glow over the page (a background image) and a lavender accent; pairs with the Nocturne layout template in the registry (simple sidebar, Now Playing on the right) |
| [Ultraviolet](themes/ultraviolet) | dark, light | Near-black with a vivid ultraviolet accent (`#ab01e9` in light mode, a brighter shade in dark mode so it stays readable) |

Each folder has a `preview.png`. Nocturne's preview is drawn by hand to show the layout it pairs with; `--preview nocturne` would replace it with the generic swatch.

## What a theme is

A theme is **data, not code**: the twelve color tokens for dark and/or light mode, a corner radius (0–24 px), one of the fonts Sonara ships (`system`, `serif`, `mono`, `rounded`) and optional preview and background images. Stylesheets and scripts are never accepted, so a theme can't break the interface or load anything from elsewhere. The format and rules are in [THEMES.md](https://github.com/Open-Sonara/Sonara-Docs/blob/main/THEMES.md).

**Contrast:** every palette must pass the same checks Sonara applies before installing (WCAG):

| Pair | At least |
|------|----------|
| `text` on `background`, `surface` and `surface_alt` | 4.5:1 |
| `text_muted` on `background` | 3:1 |
| `accent_text` on `accent` | 4.5:1 |
| `accent` and `focus` on `background` | 3:1 |

## Working on themes

```bash
python scripts/build_themes.py --check                 # format and contrast of every theme (standard library)
python scripts/build_themes.py --preview midnight      # redraw themes/midnight/preview.png (needs Pillow)
python scripts/build_themes.py --release midnight      # freeze themes/midnight/theme.json as a release
python scripts/build_themes.py --key <key> --export ../Sonara-Registry/official   # signed registry entries
```

A release freezes `theme.json` as `themes/<name>/releases/<version>/theme.json`, with each image replaced by its address and SHA-256 checksum, the form Sonara installs. Releases are never edited afterwards (the registry publishes their checksums), so bump `version` for every change. Exporting signs new releases and each theme's registry entry with the official key; Sonara-Registry then rebuilds its index.

Making a community theme? Build it in your own repository with the same format and submit it to the [Sonara registry](https://github.com/Open-Sonara/Sonara-Registry).

## License

MIT.
