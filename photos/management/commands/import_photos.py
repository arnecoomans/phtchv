from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from photos.models import Album, Photo
from photos.services import importer
from places.models import Location


class Command(BaseCommand):
  help = (
    "Imports photos from folders under IMPORT_ROOT. One folder is one album, named "
    "'YYYY-MM-DD title [--- location]'. Safe to run again: known images are skipped."
  )

  def add_arguments(self, parser):
    parser.add_argument('directory', nargs='?', help="A folder of album folders, or one album folder (default: IMPORT_ROOT)")
    parser.add_argument('--album', help="Import into this existing album (slug) - for a folder whose name doesn't fit")
    parser.add_argument('--location', help="Location (slug) for new albums, over the folder name's")
    parser.add_argument('--user', help="Owner of what's imported (default: the only superuser)")
    parser.add_argument('--author', help="Photographer of the new photos (a username; shown as their person)")
    parser.add_argument('--status', choices=['c', 'p'], default=Photo._meta.get_field('status').default,
                        help="Status of new albums, photos and locations (default: concept)")
    parser.add_argument('--visibility', choices=['p', 'c', 'f', 'q'], default=Photo._meta.get_field('visibility').default,
                        help="Visibility of new albums, photos and locations (default: community)")
    parser.add_argument('--no-thumbnails', action='store_true', help="Leave thumbnails to their first view (or manage.py thumbnails)")
    parser.add_argument('--dry-run', action='store_true', help="Show what would happen, write nothing")
    parser.add_argument('--pending', action='store_true',
                        help="Only count files not imported yet, by path - open nothing, write nothing (.post_update.sh)")

  def handle(self, *args, **options):
    root = Path(settings.IMPORT_ROOT)
    directory = Path(options['directory'] or root)
    if not directory.is_absolute():
      directory = Path.cwd() / directory
    if not importer.inside(directory, root):
      raise CommandError(f"{directory} is not inside IMPORT_ROOT ({root}).")
    if not directory.is_dir():
      if options['pending']:
        return   # no import folder on this server: nothing pending
      raise CommandError(f"{directory} is not a folder.")

    if options['pending']:
      pending = importer.pending_files(directory)
      if pending:
        self.stdout.write(self.style.WARNING(
          f"{sum(pending.values())} file(s) in {len(pending)} folder(s) of {directory} not imported yet: "
          "python manage.py import_photos --dry-run, then without"
        ))
        for name, count in pending.items():
          self.stdout.write(f"  {name}: {count}")
      return

    dry_run = options['dry_run']
    user = None if dry_run and not options['user'] else self.owner(options['user'])
    author = self.author(options['author'])
    album = self.lookup(Album, options['album'], 'album')
    location = self.lookup(Location, options['location'], 'location')
    folders = [directory] if album else importer.album_folders(directory)
    if album and len(folders) != 1:
      raise CommandError("--album takes one album folder.")

    if dry_run:
      self.stdout.write(self.style.WARNING("Dry run: nothing is written."))
    reports = []
    for folder in folders:
      self.stdout.write(f"{folder.name}")
      report = importer.import_folder(
        folder, user=user, status=options['status'], visibility=options['visibility'],
        album=album, location=location, author=author, dry_run=dry_run,
        make_thumbnails=not options['no_thumbnails'], progress=self.progress,
      )
      self.stdout.write('\n' if not report.skipped else '', ending='')
      for error in report.errors:
        self.stderr.write(f"  ! {error}")
      reports.append(report)
    self.summary(reports, dry_run)

  def owner(self, username):
    User = get_user_model()
    if username:
      try:
        return User.objects.get(username=username)
      except User.DoesNotExist:
        raise CommandError(f"No user {username!r}.")
    superusers = list(User.objects.filter(is_superuser=True)[:2])
    if len(superusers) != 1:
      raise CommandError("Say who owns the import: --user USERNAME.")
    return superusers[0]

  def author(self, username):
    """The photographer's user, or None. Without a person (Person.account)
    the credit isn't shown: said, not refused."""
    if not username:
      return None
    try:
      author = get_user_model().objects.get(username=username)
    except get_user_model().DoesNotExist:
      raise CommandError(f"No user {username!r}.")
    if not hasattr(author, 'person'):
      self.stdout.write(self.style.WARNING(
        f"{username} has no person (Account on a person, in the admin): the credit won't show until linked."
      ))
    return author

  def lookup(self, model, slug, label):
    if not slug:
      return None
    try:
      return model.objects.get(slug=slug)
    except model.DoesNotExist:
      raise CommandError(f"No {label} with slug {slug!r}.")

  def progress(self, report, path, outcome):
    marks = {'added': '.', 'known': '=', 'not_image': '-', 'error': '!'}
    self.stdout.write(marks.get(outcome, '?'), ending='')
    self.stdout.flush()

  def summary(self, reports, dry_run):
    added_label = 'to add' if dry_run else 'added'
    self.stdout.write('')
    header = f"{'folder':<45} {'album':<50} {added_label:>7} {'known':>6} {'other':>6} {'errors':>6}"
    self.stdout.write(header)
    self.stdout.write('-' * len(header))
    for report in reports:
      if report.skipped:
        self.stdout.write(self.style.WARNING(f"{report.folder[:45]:<45} skipped: {report.skipped}"))
        continue
      self.stdout.write(
        f"{report.folder[:45]:<45} {report.album[:50]:<50} {report.added:>7} {report.known:>6} {report.not_images:>6} {len(report.errors):>6}"
      )
    totals = [sum(getattr(report, name) for report in reports) for name in ('added', 'known', 'not_images')]
    errors = sum(len(report.errors) for report in reports)
    self.stdout.write('-' * len(header))
    self.stdout.write(f"{'total':<96} {totals[0]:>7} {totals[1]:>6} {totals[2]:>6} {errors:>6}")
    self.stdout.write("Legend: . added  = known  - not an image  ! error. 'other': files that aren't images.")
