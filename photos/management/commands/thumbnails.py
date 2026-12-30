from django.core.management.base import BaseCommand, CommandError

from photos.models import Album, Photo
from photos.services import thumbnails


class Command(BaseCommand):
  help = "Makes the thumbnails of photos ahead of their first view (sizes: PHTCHV_THUMBNAILS)."

  def add_arguments(self, parser):
    parser.add_argument('--album', help="Only this album (slug)")
    parser.add_argument('--force', action='store_true', help="Throw existing thumbnails away first")
    parser.add_argument('--pending', action='store_true', help="Only count photos with thumbnails still to make - make nothing (.post_update.sh)")

  def handle(self, *args, album=None, force=False, pending=False, **options):
    photos = Photo.objects.select_related('album').order_by('album', 'order', 'pk')
    if album:
      try:
        photos = photos.filter(album=Album.objects.get(slug=album))
      except Album.DoesNotExist:
        raise CommandError(f"No album with slug {album!r}.")
    if pending:
      count = len(thumbnails.missing(photos.iterator()))
      if count:
        self.stdout.write(self.style.WARNING(
          f"{count} photo(s) without all thumbnails (new photos, or a changed size in PHTCHV_THUMBNAILS): "
          "python manage.py thumbnails"
        ))
      return
    total = photos.count()
    failed = 0
    for number, photo in enumerate(photos.iterator(), start=1):
      try:
        thumbnails.generate(photo, force=force)
      except Exception as error:
        failed += 1
        self.stderr.write(f"{photo.token} ({photo.album}): {error}")
      if number % 50 == 0 or number == total:
        self.stdout.write(f"{number}/{total}", ending='\r' if number < total else '\n')
    self.stdout.write(self.style.SUCCESS(f"Thumbnails for {total - failed} photo(s)") + (f", {failed} failed" if failed else ''))
