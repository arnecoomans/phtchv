import datetime
import io
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse

from core.testing.images import image_bytes
from people.models import Person, PersonGroup
from places.models import Location
from .models import Album, Appearance
from .services.photos import add_photo

User = get_user_model()
SIZES = {'square': {'geometry': '20x20', 'crop': 'center'}, 'large': {'geometry': '50x50', 'upscale': False}}


class PageFixture:
  """An owner, a stranger, a published album at a venue in a city, photos."""

  def setUp(self):
    self.media = tempfile.mkdtemp(prefix='phtchv-test-media-')
    override = override_settings(MEDIA_ROOT=self.media, SENDFILE_ROOT=self.media, PHTCHV_THUMBNAILS=SIZES)
    override.enable()
    self.addCleanup(override.disable)
    self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
    self.owner = User.objects.create_user('owner', password='x')
    self.stranger = User.objects.create_user('stranger', password='x')
    self.venue = Location.objects.create(name='Amsterdam: Sugarfactory', user=self.owner, status='p')
    self.album = Album.objects.create(
      title='Sonar Kollektiv', year=2007, month=12, day=21, location=self.venue, user=self.owner, status='p',
    )
    self._colour = 0

  def photo(self, album=None, **fields):
    self._colour += 1
    fields.setdefault('status', 'p')
    data = image_bytes(color=(self._colour, 0, 0))
    photo = add_photo(album or self.album, io.BytesIO(data), user=self.owner, **fields).photo
    photo.order = self._colour
    photo.save()
    return photo

  def get(self, url, user=None):
    self.client.logout()
    if user:
      self.client.force_login(user)
    return self.client.get(url)


class PageTestCase(PageFixture, TestCase):
  pass


class AlbumPageTests(PageTestCase):
  def test_list_uses_the_sites_words(self):
    response = self.get(reverse('photos:album_list'), self.stranger)
    self.assertContains(response, '<h1 class="ph-page-title">Events</h1>', html=True)
    self.assertContains(response, 'Sonar Kollektiv')

  def test_list_hides_what_the_viewer_may_not_see(self):
    Album.objects.create(title='Secret night', year=2008, user=self.owner, status='p', visibility='q')
    response = self.get(reverse('photos:album_list'), self.stranger)
    self.assertNotContains(response, 'Secret night')

  def test_cover_is_never_a_hidden_photo(self):
    visible = self.photo()
    hidden = self.photo(visibility='q', is_cover=True)
    response = self.get(reverse('photos:album_list'), self.stranger)
    self.assertContains(response, visible.get_thumbnail_url('square'))
    self.assertNotContains(response, hidden.token)

  def test_count_is_what_the_viewer_may_see(self):
    self.photo()
    self.photo(visibility='q')
    self.assertContains(self.get(reverse('photos:album_list'), self.stranger), '1 photo<')
    self.assertContains(self.get(reverse('photos:album_list'), self.owner), '2 photos<')

  def test_detail(self):
    photo = self.photo()
    response = self.get(self.album.get_absolute_url(), self.stranger)
    self.assertContains(response, 'Sonar Kollektiv')
    self.assertContains(response, photo.get_absolute_url())
    self.assertContains(response, 'Amsterdam: Sugarfactory')

  def test_detail_hides_private_photos(self):
    hidden = self.photo(visibility='q')
    self.assertNotContains(self.get(self.album.get_absolute_url(), self.stranger), hidden.token)

  def test_detail_shows_people_from_photos(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    Appearance.objects.create(photo=self.photo(), person=kim, user=self.owner)
    self.assertContains(self.get(self.album.get_absolute_url(), self.stranger), kim.get_absolute_url())

  def test_hidden_album_404(self):
    album = Album.objects.create(title='Draft', year=2009, user=self.owner)
    self.assertEqual(self.get(album.get_absolute_url(), self.stranger).status_code, 404)
    self.assertEqual(self.get(album.get_absolute_url(), self.owner).status_code, 200)

  def test_signed_out_404(self):
    self.assertEqual(self.get(self.album.get_absolute_url()).status_code, 404)

  def test_old_slug_redirects(self):
    url = reverse('photos:album_detail', kwargs={'token': self.album.token, 'slug': 'old-name'})
    self.assertRedirects(self.get(url, self.stranger), self.album.get_absolute_url(), status_code=301)
    url = reverse('photos:album_detail_by_token', kwargs={'token': self.album.token})
    self.assertRedirects(self.get(url, self.stranger), self.album.get_absolute_url(), status_code=301)

  def test_hidden_parent_location_left_out(self):
    city = self.venue.parent
    city.visibility = 'q'
    city.save()
    response = self.get(self.album.get_absolute_url(), self.stranger)
    self.assertContains(response, 'Sugarfactory')
    self.assertNotContains(response, 'Amsterdam')

  def test_hidden_location_not_shown(self):
    self.venue.visibility = 'q'
    self.venue.save()
    self.assertNotContains(self.get(self.album.get_absolute_url(), self.stranger), 'Sugarfactory')


class UnpublishedLookTests(PageTestCase):
  """Drafts and revoked photos in gray (.ph-unpublished) - for whoever sees them."""

  def test_draft_photo_gray_in_grid_and_page(self):
    draft = self.photo(status='c')
    self.assertContains(self.get(self.album.get_absolute_url(), self.owner), 'ph-unpublished')
    self.assertContains(self.get(draft.get_absolute_url(), self.owner), 'ph-photo ph-unpublished')

  def test_published_photo_in_colour(self):
    photo = self.photo()
    self.assertNotContains(self.get(self.album.get_absolute_url(), self.owner), 'ph-unpublished')
    self.assertNotContains(self.get(photo.get_absolute_url(), self.owner), 'ph-unpublished')

  def test_draft_album_card_gray_with_badge(self):
    self.photo()
    self.album.status = 'c'
    self.album.save()
    response = self.get(reverse('photos:album_list'), self.owner)
    self.assertContains(response, 'ph-album-card ph-unpublished')
    self.assertContains(response, 'Concept')

  def test_card_gray_when_its_cover_is_a_draft(self):
    self.photo(status='c', is_cover=True)
    self.assertContains(self.get(reverse('photos:album_list'), self.owner), 'ph-album-card ph-unpublished')


class PhotoPageTests(PageTestCase):
  def test_detail_with_neighbours(self):
    first, second, third = self.photo(), self.photo(), self.photo()
    response = self.get(second.get_absolute_url(), self.stranger)
    self.assertContains(response, '2 / 3')
    self.assertContains(response, first.get_absolute_url())
    self.assertContains(response, third.get_absolute_url())
    self.assertContains(response, second.get_thumbnail_url('large'))

  def test_escape_back_to_the_album_at_this_photo(self):
    photo = self.photo()
    response = self.get(photo.get_absolute_url(), self.stranger)
    # The minifier drops attribute quotes: match without them.
    self.assertContains(response, f'{self.album.get_absolute_url()}#photo-{photo.token}')
    self.assertContains(response, 'data-key=Escape')
    self.assertContains(self.get(self.album.get_absolute_url(), self.stranger), f'id=photo-{photo.token}')

  def test_neighbours_skip_hidden_photos(self):
    first = self.photo()
    hidden = self.photo(visibility='q')
    third = self.photo()
    response = self.get(first.get_absolute_url(), self.stranger)
    self.assertContains(response, '1 / 2')
    self.assertContains(response, third.get_absolute_url())
    self.assertNotContains(response, hidden.token)

  def test_caption_markdown_and_plain_alt(self):
    # The minifier writes &amp; back as & where it's unambiguous.
    photo = self.photo(caption='**Kim** on [stage](https://example.org) & more')
    html = self.get(photo.get_absolute_url(), self.stranger).content.decode()
    self.assertIn('<strong>Kim</strong>', html)
    self.assertIn('alt="Kim on stage & more"', html)
    self.assertNotIn('**Kim**', html)
    grid = self.get(self.album.get_absolute_url(), self.stranger).content.decode()
    self.assertIn('title="Kim on stage & more"', grid)
    self.assertNotIn('**Kim**', grid)

  def test_camera_facts_only_for_signed_in(self):
    Album.objects.filter(pk=self.album.pk).update(visibility='p')
    photo = self.photo(visibility='p')
    photo.camera = 'NIKON D40'
    photo.taken_at = timezone.make_aware(datetime.datetime(2007, 9, 17, 2, 45))
    photo.save()
    signed_in = self.get(photo.get_absolute_url(), self.stranger)
    self.assertContains(signed_in, 'NIKON D40')
    self.assertContains(signed_in, '17 September 2007')
    self.assertContains(signed_in, f'{photo.width} × {photo.height}')
    signed_out = self.get(photo.get_absolute_url())
    self.assertEqual(signed_out.status_code, 200)
    self.assertNotContains(signed_out, 'NIKON D40')
    self.assertNotContains(signed_out, '17 September 2007')
    self.assertNotContains(signed_out, f'{photo.width} × {photo.height}')

  def test_hidden_photo_404(self):
    self.assertEqual(self.get(self.photo(visibility='q').get_absolute_url(), self.stranger).status_code, 404)

  def test_photo_in_hidden_album_404(self):
    album = Album.objects.create(title='Draft', year=2009, user=self.owner)
    self.assertEqual(self.get(self.photo(album=album).get_absolute_url(), self.stranger).status_code, 404)

  def test_hidden_person_not_named(self):
    photo = self.photo()
    Appearance.objects.create(photo=photo, person=Person.objects.create(name='Kim', user=self.owner, status='p'), user=self.owner)
    Appearance.objects.create(photo=photo, person=Person.objects.create(name='Hidden Name', user=self.owner, status='p', visibility='q'), user=self.owner)
    response = self.get(photo.get_absolute_url(), self.stranger)
    self.assertContains(response, 'Kim')
    self.assertNotContains(response, 'Hidden Name')


class AlbumStateBadgeTests(PageTestCase):
  def test_signed_in_see_status_and_visibility(self):
    response = self.get(self.album.get_absolute_url(), self.stranger)
    self.assertContains(response, 'ph-state--badges')
    self.assertContains(response, 'Published')
    self.assertContains(response, 'Community')

  def test_visitors_dont(self):
    Album.objects.filter(pk=self.album.pk).update(visibility='p')
    self.assertNotContains(self.get(self.album.get_absolute_url()), 'ph-state--badges')


class PeoplePageTests(PageTestCase):
  def test_person_page_shows_only_visible_photos(self):
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    shown, hidden = self.photo(), self.photo(visibility='q')
    for photo in (shown, hidden):
      Appearance.objects.create(photo=photo, person=kim, user=self.owner)
    response = self.get(kim.get_absolute_url(), self.stranger)
    self.assertContains(response, shown.get_absolute_url())
    self.assertNotContains(response, hidden.token)

  def test_person_list_uses_the_sites_words(self):
    Person.objects.create(name='Kim', user=self.owner, status='p')
    Person.objects.create(name='Secret', user=self.owner, status='p', visibility='q')
    response = self.get(reverse('people:person_list'), self.stranger)
    self.assertContains(response, '<h1 class="ph-page-title">People</h1>', html=True)
    self.assertContains(response, 'Kim')
    self.assertNotContains(response, 'Secret')

  def test_person_list_az_with_albums(self):
    older = Album.objects.create(title='Older Night', year=2005, user=self.owner, status='p')
    hidden = Album.objects.create(title='Hidden Night', year=2006, user=self.owner, status='p', visibility='q')
    kim, lou = (Person.objects.create(name=name, user=self.owner, status='p') for name in ('Kim', 'Lou'))
    Appearance.objects.create(photo=self.photo(album=older), person=kim, user=self.owner)
    Appearance.objects.create(photo=self.photo(), person=kim, user=self.owner)
    Appearance.objects.create(photo=self.photo(album=hidden), person=lou, user=self.owner)
    response = self.get(reverse('people:person_list'), self.stranger)
    seen = {person.name: [album.title for album in person.seen_in] for person in response.context['people']}
    self.assertEqual(seen, {'Kim': ['Sonar Kollektiv', 'Older Night'], 'Lou': []})
    self.assertContains(response, older.get_absolute_url())
    self.assertNotContains(response, 'Hidden Night')

  def test_person_page_per_album(self):
    older = Album.objects.create(title='Older Night', year=2005, user=self.owner, status='p')
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    first, second, third = self.photo(), self.photo(album=older), self.photo(album=older)
    for photo in (first, second, third):
      Appearance.objects.create(photo=photo, person=kim, user=self.owner)
    response = self.get(kim.get_absolute_url(), self.stranger)
    self.assertEqual(
      [(album.title, photos) for album, photos in response.context['albums']],
      [('Sonar Kollektiv', [first]), ('Older Night', [second, third])],
    )
    self.assertContains(response, older.get_absolute_url())

  def test_group_list_counts_visible_albums(self):
    crew = PersonGroup.objects.create(name='The Crew', user=self.owner, status='p')
    self.album.groups.add(crew)
    Album.objects.create(title='Hidden', year=2006, user=self.owner, status='p', visibility='q').groups.add(crew)
    response = self.get(reverse('people:group_list'), self.stranger)
    self.assertEqual([group.album_count for group in response.context['groups']], [1])
    self.assertContains(response, 'title="1 event"')

  def test_group_page(self):
    group = PersonGroup.objects.create(name='The Crew', user=self.owner, status='p')
    kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    kim.groups.add(group)
    self.album.groups.add(group)
    response = self.get(group.get_absolute_url(), self.stranger)
    self.assertContains(response, kim.get_absolute_url())
    self.assertContains(response, self.album.get_absolute_url())

  def test_hidden_person_404(self):
    secret = Person.objects.create(name='Secret', user=self.owner, status='p', visibility='q')
    self.assertEqual(self.get(secret.get_absolute_url(), self.stranger).status_code, 404)


class LocationPageTests(PageTestCase):
  def test_city_shows_albums_within_it(self):
    response = self.get(self.venue.parent.get_absolute_url(), self.stranger)
    self.assertContains(response, self.album.get_absolute_url())
    self.assertContains(response, self.venue.get_absolute_url())

  def test_list_leaves_hidden_parent_out(self):
    city = self.venue.parent
    city.visibility = 'q'
    city.save()
    response = self.get(reverse('places:location_list'), self.stranger)
    self.assertContains(response, 'Sugarfactory')
    self.assertNotContains(response, 'Amsterdam')

  def test_list_counts_albums_within(self):
    Album.objects.create(title='Hidden', year=2006, location=self.venue, user=self.owner, status='p', visibility='q')
    response = self.get(reverse('places:location_list'), self.stranger)
    counts = {location.name: location.album_count for location, _name in response.context['locations']}
    self.assertEqual(counts, {'Amsterdam': 1, 'Sugarfactory': 1})

  def test_list_shows_full_path(self):
    self.assertContains(self.get(reverse('places:location_list'), self.stranger), 'Amsterdam: Sugarfactory')


class HomePageTests(PageTestCase):
  def test_newest_albums_for_signed_in(self):
    self.photo()
    response = self.get(reverse('core:home'), self.stranger)
    self.assertContains(response, 'Newest events')
    self.assertContains(response, self.album.get_absolute_url())

  def test_signed_out_sees_no_community_albums(self):
    response = self.get(reverse('core:home'))
    self.assertNotContains(response, 'Sonar Kollektiv')
    self.assertContains(response, reverse('login'))

  def test_theme_applied(self):
    self.assertContains(self.get(reverse('core:home')), 'theme/theme.css')
