"""Curating on the pages (edit mode): blocks, choices, links, people, cover."""
import json

from django.contrib.auth import get_user_model
from django.urls import reverse

from core.models import Tag
from people.models import Person, PersonGroup
from places.models import Location
from .models import Album, Appearance, Photo
from .test_pages import PageTestCase

User = get_user_model()


class CurationTestCase(PageTestCase):
  def setUp(self):
    super().setUp()
    self.editor = User.objects.create_superuser('editor', password='x')

  def edit_mode(self, user):
    self.client.logout()
    self.client.force_login(user)
    self.client.post(reverse('cmnsd_ui:edit_mode'), {'on': '1', 'next': '/'})

  def form_url(self, obj, model, block):
    return reverse('cmnsd_api:object_form', args=[model, obj.token, block])

  def save_block(self, obj, model, block, data):
    obj.refresh_from_db()
    payload = {f'{block}-{key}': value for key, value in data.items()}
    payload['_modified'] = obj.date_modified.isoformat()
    return self.client.post(self.form_url(obj, model, block), payload)

  def action(self, obj, model, action, data=None):
    return self.client.post(
      reverse('cmnsd_api:object_field', args=[model, obj.token, action]),
      json.dumps(data or {}), content_type='application/json',
    )


class EditModeTests(CurationTestCase):
  def test_switch_only_for_editors(self):
    self.client.force_login(self.editor)
    self.assertContains(self.client.get('/'), 'ph-edit-toggle')
    self.client.force_login(self.stranger)
    self.assertNotContains(self.client.get('/'), 'ph-edit-toggle')

  def test_no_edit_controls_without_edit_mode(self):
    self.client.force_login(self.editor)
    response = self.client.get(self.album.get_absolute_url())
    self.assertNotContains(response, 'edit-block__open')
    self.assertNotContains(response, 'data-cmnsd-picker')

  def test_album_page_in_edit_mode(self):
    self.edit_mode(self.editor)
    response = self.client.get(self.album.get_absolute_url())
    for block in ('title', 'date', 'location', 'description'):
      self.assertContains(response, self.form_url(self.album, 'album', block))
    self.assertContains(response, 'data-cmnsd-picker=persongroup')
    self.assertContains(response, 'data-cmnsd-picker=tag')
    self.assertContains(response, 'edit-choices')

  def test_photo_page_people_and_tags_beside_the_photo(self):
    photo = self.photo()
    self.edit_mode(self.editor)
    html = self.client.get(photo.get_absolute_url()).content.decode()
    side = html.index('ph-photo-stage__side')
    self.assertLess(side, html.index('ph-photo-details'))
    panel = html[side:html.index('ph-photo-details')]
    self.assertIn('relation-photo-people', panel)
    self.assertIn('relation-photo-tags', panel)
    self.assertEqual(html.count('id=relation-photo-people'), 1)

  def test_photo_page_in_edit_mode(self):
    photo = self.photo()
    self.edit_mode(self.editor)
    response = self.client.get(photo.get_absolute_url())
    self.assertContains(response, 'data-cmnsd-picker=person')
    self.assertContains(response, 'data-cmnsd-action=tag_person')
    self.assertContains(response, 'data-cmnsd-action=set_cover')

  def test_photo_page_pictured_with_add_person(self):
    photo = self.photo()
    self.edit_mode(self.editor)
    html = self.client.get(photo.get_absolute_url()).content.decode()
    panel = html[html.index('ph-photo-stage__side'):html.index('relation-photo-tags')]
    self.assertIn('Pictured', panel)
    self.assertIn('Add person', panel)
    self.assertNotIn('Add pictured', html)

  def test_photo_page_focuses_the_person_picker(self):
    # Browsing an album in edit mode means tagging people: type, Enter, ->.
    photo = self.photo()
    self.edit_mode(self.editor)
    html = self.client.get(photo.get_absolute_url()).content.decode()
    self.assertEqual(html.count('autofocus'), 1)
    people, tags = html.index('relation-photo-people'), html.index('relation-photo-tags')
    self.assertTrue(people < html.index('autofocus') < tags)
    self.client.post(reverse('cmnsd_ui:edit_mode'), {'on': '', 'next': '/'})
    self.assertNotContains(self.client.get(photo.get_absolute_url()), 'autofocus')


class StatePanelTests(CurationTestCase):
  """Status and visibility fold away for something published."""
  PANEL = 'data-cmnsd-section=edit.state'

  def setUp(self):
    super().setUp()
    self.edit_mode(self.editor)

  def test_published_album_folds(self):
    self.photo()
    response = self.client.get(self.album.get_absolute_url())
    self.assertContains(response, self.PANEL)
    self.assertContains(response, 'edit-choices')

  def test_draft_album_stays_open(self):
    Album.objects.filter(pk=self.album.pk).update(status='c')
    self.assertNotContains(self.client.get(self.album.get_absolute_url()), self.PANEL)

  def test_draft_photos_keep_album_open(self):
    self.photo(status='c')
    self.assertNotContains(self.client.get(self.album.get_absolute_url()), self.PANEL)

  def test_remembers_closed(self):
    from core.models import Preferences
    Preferences.objects.update_or_create(user=self.editor, defaults={'ui_state': {'sections': {'edit.state': False}}})
    html = self.client.get(self.photo().get_absolute_url()).content.decode()
    tag = html[html.index('<details class=ph-state-panel'):]
    self.assertFalse(tag[:tag.index('>')].endswith(' open'))
    Preferences.objects.filter(user=self.editor).update(ui_state={'sections': {'edit.state': True}})
    self.assertContains(self.client.get(self.photo().get_absolute_url()), 'data-cmnsd-section=edit.state open')

  def test_every_kind(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    crew = PersonGroup.objects.create(name='The Crew', user=self.owner, status='p')
    for obj in (kim, crew, self.venue, self.photo()):
      self.assertContains(self.client.get(obj.get_absolute_url()), self.PANEL, msg_prefix=str(obj))

  def test_not_without_edit_mode(self):
    self.client.post(reverse('cmnsd_ui:edit_mode'), {'on': '', 'next': '/'})
    self.assertNotContains(self.client.get(self.album.get_absolute_url()), self.PANEL)


class TagPhotosTests(CurationTestCase):
  """Select photos in an album, add a person or a tag to all of them."""

  def setUp(self):
    super().setUp()
    self.photos = [self.photo() for _ in range(3)]
    self.edit_mode(self.editor)

  def tag(self, photos, **data):
    return self.action(self.album, 'album', 'tag_photos', {'photos': ','.join(photo.token for photo in photos), **data})

  def test_bar_in_edit_mode_only(self):
    response = self.client.get(self.album.get_absolute_url())
    self.assertContains(response, 'data-ph-select')
    self.assertContains(response, 'data-cmnsd-action=tag_photos', count=3)
    self.assertContains(response, f'data-photo-token={self.photos[0].token}')
    self.client.post(reverse('cmnsd_ui:edit_mode'), {'on': '', 'next': '/'})
    self.assertNotContains(self.client.get(self.album.get_absolute_url()), 'data-ph-select')

  def test_person_on_selected_photos(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    Appearance.objects.create(photo=self.photos[0], person=kim, user=self.owner)
    response = self.tag(self.photos[:2], kind='person', token=kim.token)
    self.assertEqual(response.status_code, 200)
    self.assertIn('Kim added to 1 photo. 1 had it already.', json.dumps(response.json()))
    self.assertEqual(set(Appearance.objects.filter(person=kim).values_list('photo', flat=True)), {self.photos[0].pk, self.photos[1].pk})

  def test_new_person_by_name(self):
    self.tag(self.photos, kind='person', name='Lou')
    lou = Person.objects.get(name='Lou')
    self.assertEqual(Appearance.objects.filter(person=lou).count(), 3)

  def test_tag_by_name_and_again(self):
    self.tag(self.photos[:2], kind='tag', name='Crowd')
    crowd = Tag.objects.get(name='Crowd')
    self.tag(self.photos, kind='tag', token=crowd.token)
    self.assertEqual(sorted(crowd.photos.values_list('pk', flat=True)), sorted(photo.pk for photo in self.photos))

  def test_only_this_albums_visible_photos(self):
    other = Album.objects.create(title='Other', year=2008, user=self.owner, status='p')
    elsewhere, deleted = self.photo(album=other), self.photo(status='x')
    self.tag([elsewhere, deleted, self.photos[0]], kind='person', name='Kim')
    self.assertEqual(list(Appearance.objects.values_list('photo', flat=True)), [self.photos[0].pk])

  def test_nothing_selected(self):
    self.assertEqual(self.tag([], kind='person', name='Kim').status_code, 400)
    self.assertFalse(Person.objects.filter(name='Kim').exists())

  def test_not_for_others(self):
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertEqual(self.tag(self.photos, kind='person', name='Kim').status_code, 403)
    self.assertFalse(Appearance.objects.exists())


class PersonBlockTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.edit_mode(self.editor)

  def test_page_in_edit_mode(self):
    response = self.client.get(self.kim.get_absolute_url())
    for block in ('name', 'description'):
      self.assertContains(response, self.form_url(self.kim, 'person', block))
    self.assertContains(response, 'edit-choices')

  def test_name_and_bio(self):
    self.save_block(self.kim, 'person', 'name', {'name': 'Kim Larsen'})
    self.save_block(self.kim, 'person', 'description', {'description': 'Resident at *Tivoli*.'})
    self.kim.refresh_from_db()
    self.assertEqual((self.kim.name, self.kim.description), ('Kim Larsen', 'Resident at *Tivoli*.'))
    response = self.client.get(self.kim.get_absolute_url(), follow=True)
    self.assertContains(response, '<em>Tivoli</em>')

  def test_empty_name_refused(self):
    self.assertEqual(self.save_block(self.kim, 'person', 'name', {'name': ''}).status_code, 400)

  def test_not_for_others(self):
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertEqual(self.save_block(self.kim, 'person', 'name', {'name': 'Taken'}).status_code, 403)
    self.assertNotContains(self.client.get(self.kim.get_absolute_url()), self.form_url(self.kim, 'person', 'name'))


class PersonRelationTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.edit_mode(self.editor)

  def test_pickers_on_the_page(self):
    response = self.client.get(self.kim.get_absolute_url())
    self.assertContains(response, 'data-cmnsd-picker=persongroup')
    self.assertContains(response, 'data-cmnsd-picker=tag')

  def test_link_group_and_tag(self):
    self.action(self.kim, 'person', 'link', {'relation': 'groups', 'name': 'The Crew'})
    response = self.action(self.kim, 'person', 'link', {'relation': 'tags', 'name': 'Resident'})
    self.assertEqual(response.status_code, 200)
    self.assertIn('Resident', response.json()['html'])
    self.assertEqual(list(self.kim.groups.values_list('name', flat=True)), ['The Crew'])
    self.assertEqual(list(self.kim.tags.values_list('name', flat=True)), ['Resident'])

  def test_not_for_others(self):
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertEqual(self.action(self.kim, 'person', 'link', {'relation': 'tags', 'name': 'X'}).status_code, 403)


class GroupBlockTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.crew = PersonGroup.objects.create(name='The Crew', user=self.owner, status='p')
    self.edit_mode(self.editor)

  def test_page_in_edit_mode(self):
    response = self.client.get(self.crew.get_absolute_url())
    for block in ('name', 'description'):
      self.assertContains(response, self.form_url(self.crew, 'persongroup', block))
    self.assertContains(response, 'edit-choices')
    self.assertContains(response, 'data-cmnsd-picker=tag')

  def test_name_description_tag(self):
    self.save_block(self.crew, 'persongroup', 'name', {'name': 'The Night Crew'})
    self.save_block(self.crew, 'persongroup', 'description', {'description': 'Since 2007.'})
    self.action(self.crew, 'persongroup', 'link', {'relation': 'tags', 'name': 'Organisers'})
    self.crew.refresh_from_db()
    self.assertEqual((self.crew.name, self.crew.description), ('The Night Crew', 'Since 2007.'))
    self.assertEqual(list(self.crew.tags.values_list('name', flat=True)), ['Organisers'])

  def test_not_for_others(self):
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertEqual(self.save_block(self.crew, 'persongroup', 'name', {'name': 'Taken'}).status_code, 403)


class LocationBlockTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.edit_mode(self.editor)

  def test_page_in_edit_mode(self):
    response = self.client.get(self.venue.get_absolute_url())
    for block in ('parent', 'name', 'address', 'description'):
      self.assertContains(response, self.form_url(self.venue, 'location', block))
    self.assertContains(response, 'edit-choices')
    self.assertContains(response, 'data-cmnsd-picker=tag')
    for block in ('parent', 'name', 'address', 'description'):
      self.assertEqual(self.client.get(self.form_url(self.venue, 'location', block)).status_code, 200, block)

  def test_name_address_description(self):
    self.save_block(self.venue, 'location', 'name', {'name': 'Suikerfabriek'})
    self.save_block(self.venue, 'location', 'address', {'address': 'Danzigerkade 1', 'latitude': '52.39', 'longitude': '4.88'})
    self.save_block(self.venue, 'location', 'description', {'description': 'Gone since 2012.'})
    self.venue.refresh_from_db()
    self.assertEqual(
      (self.venue.name, self.venue.address, self.venue.latitude, self.venue.description),
      ('Suikerfabriek', 'Danzigerkade 1', 52.39, 'Gone since 2012.'),
    )

  def test_half_a_position_refused(self):
    response = self.save_block(self.venue, 'location', 'address', {'address': '', 'latitude': '52.39', 'longitude': ''})
    self.assertEqual(response.status_code, 400)

  def test_move_and_no_loop(self):
    city = self.venue.parent
    rotterdam = Location.objects.create(name='Rotterdam', user=self.owner, status='p')
    self.save_block(self.venue, 'location', 'parent', {'parent': rotterdam.token})
    self.venue.refresh_from_db()
    self.assertEqual(self.venue.parent, rotterdam)
    self.assertEqual(self.save_block(rotterdam, 'location', 'parent', {'parent': self.venue.token}).status_code, 400)
    self.save_block(self.venue, 'location', 'parent', {'parent': ''})
    self.venue.refresh_from_db()
    self.assertIsNone(self.venue.parent)
    self.assertTrue(Location.objects.filter(pk=city.pk).exists())

  def test_not_for_others(self):
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertEqual(self.save_block(self.venue, 'location', 'name', {'name': 'Taken'}).status_code, 403)


class AlbumBlockTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.edit_mode(self.editor)

  def test_every_form_opens(self):
    for block in ('title', 'date', 'location', 'description'):
      response = self.client.get(self.form_url(self.album, 'album', block))
      self.assertEqual(response.status_code, 200, block)
      self.assertIn('<form', response.json()['html'])
    photo = self.photo()
    for block in ('caption', 'location'):
      self.assertEqual(self.client.get(self.form_url(photo, 'photo', block)).status_code, 200, block)

  def test_title(self):
    response = self.save_block(self.album, 'album', 'title', {'title': 'Sonar Kollektiv Night'})
    self.assertEqual(response.status_code, 200)
    self.album.refresh_from_db()
    self.assertEqual(self.album.title, 'Sonar Kollektiv Night')

  def test_partial_date(self):
    self.save_block(self.album, 'album', 'date', {'year': '2008', 'month': '', 'day': '', 'end_date': ''})
    self.album.refresh_from_db()
    self.assertEqual((self.album.year, self.album.month, self.album.day), (2008, None, None))

  def test_end_date_before_start_refused(self):
    response = self.save_block(self.album, 'album', 'date', {'year': '2007', 'month': '12', 'day': '21', 'end_date': '2007-12-01'})
    self.assertEqual(response.status_code, 400)

  def test_location(self):
    paradiso = Location.objects.create(name='Paradiso', user=self.owner, status='p')
    self.save_block(self.album, 'album', 'location', {'location': paradiso.token})
    self.album.refresh_from_db()
    self.assertEqual(self.album.location, paradiso)

  def test_status_and_visibility(self):
    self.save_block(self.album, 'album', 'status', {'status': 'c'})
    self.save_block(self.album, 'album', 'visibility', {'visibility': 'f'})
    self.album.refresh_from_db()
    self.assertEqual((self.album.status, self.album.visibility), ('c', 'f'))

  def test_stale_save_refused(self):
    url = self.form_url(self.album, 'album', 'title')
    response = self.client.post(url, {'title-title': 'X', '_modified': '2000-01-01T00:00:00+00:00'})
    self.assertEqual(response.status_code, 409)

  def test_not_for_others(self):
    self.client.force_login(self.stranger)
    response = self.save_block(self.album, 'album', 'title', {'title': 'Hacked'})
    self.assertEqual(response.status_code, 403)
    self.album.refresh_from_db()
    self.assertEqual(self.album.title, 'Sonar Kollektiv')


class AlbumRelationTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.edit_mode(self.editor)

  def test_link_existing_tag(self):
    tag = Tag.objects.create(name='Techno', user=self.owner, status='p')
    response = self.action(self.album, 'album', 'link', {'relation': 'tags', 'token': tag.token})
    self.assertEqual(response.status_code, 200)
    self.assertEqual(list(self.album.tags.all()), [tag])
    self.assertIn('Techno', response.json()['html'])

  def test_create_group_by_name(self):
    self.action(self.album, 'album', 'link', {'relation': 'groups', 'name': 'Sonar Kollektiv'})
    group = PersonGroup.objects.get()
    self.assertEqual((group.name, group.status), ('Sonar Kollektiv', 'p'))
    self.assertEqual(list(self.album.groups.all()), [group])

  def test_unlink(self):
    tag = Tag.objects.create(name='Techno', user=self.owner, status='p')
    self.album.tags.add(tag)
    self.action(self.album, 'album', 'unlink', {'relation': 'tags', 'token': tag.token})
    self.assertFalse(self.album.tags.exists())
    self.assertTrue(Tag.objects.filter(pk=tag.pk).exists())

  def test_not_for_others(self):
    tag = Tag.objects.create(name='Techno', user=self.owner, status='p')
    self.client.force_login(self.stranger)
    self.assertEqual(self.action(self.album, 'album', 'link', {'relation': 'tags', 'token': tag.token}).status_code, 403)


class PhotoCurationTests(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.photo_ = self.photo()
    self.edit_mode(self.editor)

  def test_tag_existing_person(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    response = self.action(self.photo_, 'photo', 'tag_person', {'token': kim.token})
    self.assertEqual(response.status_code, 200)
    self.assertTrue(Appearance.objects.filter(photo=self.photo_, person=kim, user=self.editor).exists())
    self.assertIn('Kim', response.json()['html'])

  def test_tag_new_person_by_name(self):
    self.action(self.photo_, 'photo', 'tag_person', {'name': 'Jimmy Woo'})
    person = Person.objects.get()
    self.assertEqual((person.name, person.status), ('Jimmy Woo', 'p'))
    self.assertTrue(self.photo_.appearances.filter(person=person).exists())

  def test_tag_by_name_reuses_existing(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.action(self.photo_, 'photo', 'tag_person', {'name': 'kim'})
    self.assertEqual(Person.objects.count(), 1)
    self.assertTrue(self.photo_.appearances.filter(person=kim).exists())

  def test_tag_twice_refused(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.action(self.photo_, 'photo', 'tag_person', {'token': kim.token})
    self.assertEqual(self.action(self.photo_, 'photo', 'tag_person', {'token': kim.token}).status_code, 400)

  def test_hidden_person_not_taggable(self):
    secret = Person.objects.create(name='Secret', user=self.stranger, status='p', visibility='q')
    self.assertEqual(self.action(self.photo_, 'photo', 'tag_person', {'token': secret.token}).status_code, 400)
    self.assertFalse(Appearance.objects.exists())

  def test_untag(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    Appearance.objects.create(photo=self.photo_, person=kim, user=self.owner)
    self.action(self.photo_, 'photo', 'untag_person', {'token': kim.token})
    self.assertFalse(Appearance.objects.exists())
    self.assertTrue(Person.objects.filter(pk=kim.pk).exists())

  def test_set_cover(self):
    first = Photo.objects.get(pk=self.photo_.pk)
    Photo.objects.filter(pk=first.pk).update(is_cover=True)
    second = self.photo()
    self.action(second, 'photo', 'set_cover', {})
    self.assertEqual(list(self.album.photos.filter(is_cover=True)), [second])

  def test_caption_and_tag(self):
    self.save_block(self.photo_, 'photo', 'caption', {'caption': 'Front row'})
    self.action(self.photo_, 'photo', 'link', {'relation': 'tags', 'name': 'Crowd'})
    self.photo_.refresh_from_db()
    self.assertEqual(self.photo_.caption, 'Front row')
    self.assertEqual(list(self.photo_.tags.values_list('name', flat=True)), ['Crowd'])

  def test_status_of_all_photos(self):
    draft = self.photo(status='c')
    revoked = self.photo(status='r')
    deleted = self.photo(status='x')
    self.action(self.album, 'album', 'set_photos', {'status': 'p'})
    statuses = dict(Photo.objects.values_list('pk', 'status'))
    self.assertEqual([statuses[self.photo_.pk], statuses[draft.pk], statuses[revoked.pk]], ['p', 'p', 'p'])
    self.assertEqual(statuses[deleted.pk], 'x')
    self.action(self.album, 'album', 'set_photos', {'status': 'c'})
    self.assertEqual(set(self.album.photos.exclude(pk=deleted.pk).values_list('status', flat=True)), {'c'})

  def test_visibility_of_all_photos(self):
    deleted = self.photo(status='x', visibility='c')
    self.action(self.album, 'album', 'set_photos', {'visibility': 'f'})
    self.photo_.refresh_from_db()
    deleted.refresh_from_db()
    self.assertEqual(self.photo_.visibility, 'f')
    self.assertEqual(deleted.visibility, 'c')

  def test_no_deleting_all_at_once(self):
    response = self.action(self.album, 'album', 'set_photos', {'status': 'x'})
    self.assertEqual(response.status_code, 400)
    self.photo_.refresh_from_db()
    self.assertEqual(self.photo_.status, 'p')

  def test_bulk_buttons_in_edit_mode_only(self):
    url = self.album.get_absolute_url()
    self.assertNotContains(self.get(url, self.editor), 'set_photos')
    self.photo(status='c')
    self.edit_mode(self.editor)
    response = self.client.get(url)
    # status: 1 published + 1 draft - nothing has all; visibility: all community
    self.assertContains(response, 'data-cmnsd-action=set_photos', count=6)
    self.assertContains(response, 'Friends')
    self.assertContains(response, 'Revoke 2 photos?')
    self.assertContains(response, 'class=ph-bulk__count>all<')
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertNotContains(self.client.get(url), 'set_photos')

  def test_not_for_others(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.client.force_login(self.stranger)
    self.assertEqual(self.action(self.photo_, 'photo', 'tag_person', {'token': kim.token}).status_code, 403)
    self.assertEqual(self.action(self.photo_, 'photo', 'set_cover', {}).status_code, 403)
    self.assertEqual(self.action(self.album, 'album', 'set_photos', {'status': 'r'}).status_code, 403)

  def test_pickers(self):
    Person.objects.create(name='Kim', user=self.owner, status='p')
    Location.objects.create(name='Paradiso', user=self.owner, status='p')
    response = self.client.get('/api/person/', {'q': 'ki', 'format': 'picker'})
    self.assertContains(response, 'Kim')
    response = self.client.get('/api/location/', {'q': 'para', 'format': 'picker'})
    self.assertContains(response, 'Paradiso')
