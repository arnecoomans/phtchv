"""housekeeping/ - what deleting and importing left behind, for staff:
a report, and removing it for good (photos/services/housekeeping.py)."""
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _, ngettext
from django.views.decorators.http import require_http_methods

from .services import housekeeping

@staff_member_required
@require_http_methods(['GET', 'POST'])
def housekeeping_view(request):
  """GET: the report - nothing changes. POST: remove for good what the
  report offers (every deleted row, unused files, comments on nothing),
  then back to the report."""
  if request.method == 'POST':
    removed, skipped = housekeeping.purge_deleted()
    files = housekeeping.delete_files(housekeeping.orphan_files())
    comments, _rows = housekeeping.orphan_comments().delete()
    housekeeping.cleanup_thumbnail_records()
    done = [f'{count} {label}' for label, count in removed.items()]
    if files:
      done.append(ngettext('%(count)s unused file', '%(count)s unused files', files) % {'count': files})
    if comments:
      done.append(ngettext('%(count)s comment on nothing', '%(count)s comments on nothing', comments) % {'count': comments})
    if done:
      messages.success(request, _("Removed for good: %(what)s.") % {'what': ', '.join(done)})
    else:
      messages.info(request, _("Nothing to remove."))
    for row in skipped:
      messages.warning(request, _("Kept %(row)s: others lie within it - remove those first.") % {'row': row})
    return redirect('photos:housekeeping')

  deleted = [(model._meta.verbose_name_plural, list(rows[:50]), rows.count()) for model, rows in housekeeping.deleted_rows().items()]
  deleted = [entry for entry in deleted if entry[2]]
  orphans = housekeeping.orphan_files()
  comments = housekeeping.orphan_comments().count()
  return render(request, 'photos/housekeeping.html', {
    'deleted': deleted,
    'orphans': orphans,
    'orphan_comments': comments,
    'missing': housekeeping.missing_files(),
    'empty_albums': list(housekeeping.empty_albums()),
    'removable': bool(deleted or orphans or comments),
  })
