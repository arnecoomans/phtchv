# Themes

One folder per theme; `.env` picks one with `THEME=<folder>` (default `n8`).

- `templates/` - comes before the project's `templates/`. Put only the templates
  the theme changes here; everything else falls back. A theme template can
  extend the default of the same name (`{% extends 'base.html' %}` in
  `templates/base.html`) and override only some blocks.
- `static/` - served under `theme/`: `{% static 'theme/theme.css' %}`, whatever
  the theme is called.
