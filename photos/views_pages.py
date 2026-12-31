"""The album and photo pages. File serving: views.py."""
from itertools import groupby

from django.views.generic import ListView

from core.models import Tag
from cmnsd.edit.mode import can_edit

from core.views import TokenDetailView
from people.models import Person
from .models import Album, Appearance, Photo
from .services.curation import bulk_photo_state


class AlbumListView(ListView):
  """albums/ - every album this viewer may see, newest first, by year."""
  template_name = 'photos/album_list.html'
  context_object_name = 'albums'

  def get_queryset(self):
    return Album.objects.visible_to(self.request).with_cover(self.request).select_related('location')

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    context['years'] = [(year, list(albums)) for year, albums in groupby(context['albums'], key=lambda album: album.year)]
    return context


class AlbumDetailView(TokenDetailView):
  """albums/<token>/<slug>/ - an album's photos, people, location and groups,
  as far as this viewer may see them."""
  model = Album
  template_name = 'photos/album_detail.html'
  context_object_name = 'album'

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    album, request = self.object, self.request
    context.update({
      'photos': album.photos.visible_to(request).in_order(),
      'people': album.people(request),
      'groups': album.groups.visible_to(request),
      'tags': Tag.objects.visible_to(request).filter(albums=album),
    })
    if context['editing']:
      context['bulk_photos'] = bulk_photo_state(album)
      # Drafts among its photos keep the state panel open.
      context['draft_photos'] = any(
        choice['value'] == Photo.Status.CONCEPT and choice['count']
        for field, choices in context['bulk_photos'] if field == 'status' for choice in choices
      )
    return context


class PhotoDetailView(TokenDetailView):
  """photos/<token>/ - one photo, large, with who's in it and where; the
  previous and next photo in its album that this viewer may see."""
  model = Photo
  template_name = 'photos/photo_detail.html'
  context_object_name = 'photo'

  def get_queryset(self):
    return super().get_queryset().select_related('album', 'location', 'album__location')

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    photo, request = self.object, self.request
    siblings = list(photo.album.photos.visible_to(request).in_order().values_list('pk', 'token'))
    index = next(number for number, (pk, _token) in enumerate(siblings) if pk == photo.pk)
    context.update({
      'album': photo.album,
      'previous_token': siblings[index - 1][1] if index > 0 else None,
      'next_token': siblings[index + 1][1] if index + 1 < len(siblings) else None,
      'position': index + 1,
      'total': len(siblings),
      'people': self._people(photo),
      'can_edit_album': can_edit(photo.album, request.user),
      'tags': Tag.objects.visible_to(request).filter(photos=photo),
      'author': self._author(photo),
    })
    return context

  def _author(self, photo):
    """The photographer's person, if this viewer may see them; an account
    without a person isn't shown (no usernames on the page)."""
    if not photo.author_id:
      return None
    return Person.objects.visible_to(self.request).filter(account_id=photo.author_id).first()

  def _people(self, photo):
    """Who's in it, as far as this viewer may see - with the note of their
    appearance ("on stage") on each."""
    people = []
    for appearance in Appearance.objects.visible_to(self.request).filter(photo=photo).select_related('person'):
      appearance.person.appearance_note = appearance.note
      people.append(appearance.person)
    return people
