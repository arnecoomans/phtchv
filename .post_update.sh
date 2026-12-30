#!/bin/bash
# phtchv: site-specific steps after every update. Run by update.sh
# (cmnsd/resources/update.sh) with the virtual environment active, just
# before the restart. UPDATE_CHANGED=1 when the pull brought changes.
# Each step is safe to repeat. Steps that cost time only report what's
# pending (--pending) and say what to run by hand.
set -e

# The cache table (settings CACHES: the database) - made once, left alone after.
python manage.py createcachetable

# Login links that are used, revoked or expired, older than 30 days (cmnsd/login_links.py).
python manage.py login_links_cleanup

# Thumbnails still to make: photos added without them (--no-thumbnails), or
# every photo after a size in PHTCHV_THUMBNAILS changed. A hint only - the
# run itself reads every image: python manage.py thumbnails (by hand).
# After a size change, the old files stay: python manage.py thumbnail cleanup.
python manage.py thumbnails --pending

# Files in IMPORT_ROOT not imported yet (by path; opens nothing). Silent on
# a server without an import folder.
python manage.py import_photos --pending

# Warnings worth seeing after an update.
python manage.py check
