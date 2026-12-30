# phtchv

A photo archive for Django: events full of photos, the people in them and the
places they were taken - tagged, commented on, and shown only to whom you
choose. *phtchv* is "photoarchive" without the vowels.

Its first site is **N8** ([n8.cmns.nl](https://n8.cmns.nl)): nightlife photos
from 2007-2012.

## What it does
- **Import** folders of photos with a management command. A folder name like
  `2009-07-11 Rauw --- Tivoli` becomes an event on that date at that venue.
  Photos are turned upright and stored once (duplicates are found by
  content), without their EXIF data: the date and camera go into the
  database, the rest (such as GPS) is dropped.
- **Browse** events by year, photos one by one (← → Esc), people, groups and
  venues - each page shows only what the viewer may see.
- **Curate** in edit mode, on the pages themselves: titles, dates, venues,
  descriptions, who's in a photo, tags, the cover, status (draft, published,
  revoked, deleted) and visibility. Select photos to tag many at once, or set
  the status of a whole event.
- **Private by default**: every photo is served through a visibility check;
  new accounts need approval.
- **Housekeeping** for staff: remove deleted items for good, find files no
  photo uses.
- **Your own words and look**: what a site calls people, places and events
  (N8: artists, venues, events) and its theme are settings.

Built on [cmnsd](https://github.com/arnecoomans/cmnsd), a shared Django base
(models, editing, API, accounts), included as a git submodule.

## Requirements
Python 3.12+, Django 6, SQLite or PostgreSQL. Image handling uses Pillow (with
HEIF support); thumbnails sorl-thumbnail.

## Getting started
```sh
git clone --recurse-submodules <this repository> phtchv
cd phtchv
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # set at least SECRET_KEY
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createcachetable
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py runserver
```

## Importing photos
Put folders of photos in `n8_import/` (or point `IMPORT_ROOT` elsewhere):

```sh
.venv/bin/python manage.py import_photos --dry-run     # see what would happen
.venv/bin/python manage.py import_photos               # import, as drafts
.venv/bin/python manage.py import_photos --status p    # import, published
.venv/bin/python manage.py thumbnails --pending        # make missing thumbnails
```

Run `import_photos --help` for the options (an existing event, a venue, the
owner, visibility). Importing again skips what's already there.

## Configuration
Everything site-specific lives in `.env`; `.env.example` lists the settings:
the site's name and theme, database, mail, import folder, and for production
the proxy and file-serving (nginx `X-Accel-Redirect`) settings.

## Themes
A theme is a folder in `themes/` chosen with `THEME=` in `.env`. Its templates
come first, and whatever it doesn't override falls back to the default ones;
its static files are served under `theme/`. See
[themes/README.md](themes/README.md).

## Tests
```sh
.venv/bin/python manage.py test
```

## Licence
The code is released under the [MIT License](LICENSE).

The photos on N8 and N8's logo are **not** part of that: they're © Arne
Coomans, all rights reserved.
