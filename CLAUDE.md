# phtchv (site: N8)

A reusable Django photo archive on cmnsd3; N8 (nightlife photos) is its first site.
Plan and decisions: `docs/PLAN.md`. Read it before substantive work.

## Commands
```sh
.venv/bin/python manage.py test            # everything
.venv/bin/python manage.py test core       # one app
.venv/bin/python manage.py runserver
```

## Layout
- `phtchv/` - settings and urls (site specifics come from `.env`, see `.env.example`)
- `core/` - Preferences (with `family`), Tag, Comment, CommentableMixin, the `terms` context processor
- `people/` - Person (optional `account`), PersonGroup (`members`), Role (`Person.roles`: artist, staff, friend - current, not per photo; the people list filters on it, `?role=<slug>`)
- `places/` - Location (nestable: "Amsterdam: Paradiso")
- `photos/` - Album (partial date, people derived from photos), Photo (visible only with its album; `author`: the photographer, a user shown as their person via `Person.account`), Appearance (person in photo)
- `photos/services/` - `images.py` (recognise, EXIF, upright + strip, resize; no models), `photos.py` (`add_photo`: hash-dedupe, clean copy), `thumbnails.py` (sorl, named sizes), `folders.py` (folder name → date/title/location), `importer.py`
- Pages: `core.views.TokenDetailView` (token finds, slug redirects, hidden 404s) for every detail page; `photos/views_pages.py`, `people/views.py`, `places/views.py`; URLs `albums/`, `photos/<token>/`, `people/`, `groups/`, `locations/`
- `templates/` - `base.html`, `header.html`, `includes/` (album_grid, photo_grid, pills, name_list); app templates in each app; small named blocks so a theme overrides parts
- `static/css/phtchv/base.css` - layout on CSS variables; `ph-` class prefix (Bootstrap collisions)
- `places/locations.py` - `visible_path`/`|location_name:request`: a location's name with only the parents the viewer may see
- Edit mode (cmnsd): blocks in `templates/<api model>/blocks/`, forms in `<app>/forms.py` (`core.forms.choice_forms` for status/visibility, `core.forms.text_form` for a name/description, `places.forms.location_field` for a location picker); shared name/description blocks in `templates/includes/blocks/`, relations via `includes/relation.html`, pickers in `templates/<model>/<model>_picker.html`, action chips in `templates/<model>/actions/`; curation logic in `photos/services/curation.py` (also `set_photos`: status/visibility of all photos in an album; `tag_photos`: a person, a tag or the photographer on selected photos - `templates/album/select_bar.html` + `static/js/phtchv/select.js`); styles in `static/css/phtchv/edit.css` (loaded for editors)
- `/housekeeping/` (staff): `photos/views_housekeeping.py` + `photos/services/housekeeping.py` - purge every status-x row with files/comments, unused files, orphan comments; report missing files, empty albums
- Header: account menu (`<details data-cmnsd-menu>`): profile, staff links (`{% admin_change object %}` from `core_tags`), sign out
- `photos/views.py` - the only way to a photo file: visibility check, then sendfile; `{{ photo|thumb_url:'square' }}`
- `photos/management/commands/` - `import_photos`, `thumbnails` (both with `--pending` for `.post_update.sh`)
- `core/testing/` - `request_for(user)` for visibility tests, `images.jpeg_file()` for generated test images
- `cmnsd/` - git submodule, branch `fmly` (shared with fmly: a change there reaches fmly too)
- `themes/<THEME>/` - templates and static files of the site's theme; templates fall back to `templates/` (see `themes/README.md`)
- `n8_import/` - photos to import (gitignored)

## Conventions
- 2-space indentation, Google docstrings.
- Generic model names (Person, Location, Album); the words a site shows come from
  `PHTCHV_TERMS` through `{{ terms.* }}`, never hard-coded in templates.
- Everything a viewer gets goes through `Model.objects.visible_to(request)` (cmnsd's
  `filter_accessible`, plus model rules: a photo also needs its album visible).
- Tests first; test a viewer who may NOT see something.
- Reuse cmnsd's helpers (response, lookup, cmnsd.js) before writing new ones.
