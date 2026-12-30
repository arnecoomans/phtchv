# Themes

One folder per theme; `.env` picks one with `THEME=<folder>` (default `n8`).

- `templates/` - comes before the project's `templates/`. Put only the templates
  the theme changes here; everything else falls back. A theme template can
  extend the default of the same name (`{% extends 'base.html' %}` in
  `templates/base.html`) and override only some blocks.
- `static/` - served under `theme/`: `{% static 'theme/theme.css' %}`, whatever
  the theme is called.

## Logo and icons
- `templates/brand.html` - what the header's home link shows (default: the
  site's name as text; N8: its logo).
- `{% block favicon %}` in the theme's `base.html` - the icon links; put the
  files in the theme's `static/` (served as `theme/...`). `/favicon.ico`
  redirects to `theme/favicon.ico` when the theme has one.
- N8 draws its logo and icons with `themes/n8/brand/make_icons.py` (one
  geometry, SVG and PNG/ICO) - change it there and run it again.
