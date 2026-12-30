import io
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.template import Context, Template
from django.test import TestCase, override_settings
from PIL import Image

from core.models import Preferences
from core.testing.images import image_bytes
from .models import Album, Photo
from .services.photos import add_photo

User = get_user_model()
SIZES = {'square': {'geometry': '20x20', 'crop': 'center'}, 'large': {'geometry': '50x50', 'upscale': False}}


def body(response):
  return b''.join(response.streaming_content) if response.streaming else response.content


class FileViewTests(TestCase):
  def setUp(self):
    self.media = tempfile.mkdtemp(prefix='phtchv-test-media-')
    override = override_settings(MEDIA_ROOT=self.media, SENDFILE_ROOT=self.media, PHTCHV_THUMBNAILS=SIZES)
    override.enable()
    self.addCleanup(override.disable)
    self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
    self.owner = User.objects.create_user('owner', password='x')
    self.stranger = User.objects.create_user('stranger', password='x')
    self.album = Album.objects.create(title='Parijs', year=2008, user=self.owner, status='p')
    self._colour = 0

  def photo(self, album=None, **fields):
    self._colour += 1
    data = image_bytes(width=200, height=100, color=(self._colour, 0, 0), exif={'gps': True, 'model': 'NIKON D80'})
    fields.setdefault('status', 'p')
    return add_photo(album or self.album, io.BytesIO(data), user=self.owner, **fields).photo

  def get(self, url, user=None):
    self.client.logout()
    if user:
      self.client.force_login(user)
    return self.client.get(url)

  def assertServes(self, photo, user, size=None):
    url = photo.get_thumbnail_url(size) if size else photo.get_image_url()
    response = self.get(url, user)
    self.assertEqual(response.status_code, 200, url)
    return response

  def assertHidden(self, photo, user):
    for url in (photo.get_image_url(), photo.get_thumbnail_url('square'), photo.get_thumbnail_url('large')):
      self.assertEqual(self.get(url, user).status_code, 404, url)

  # Who may see it

  def test_community_photo_for_signed_in(self):
    photo = self.photo()
    self.assertServes(photo, self.stranger)

  def test_community_photo_hidden_when_signed_out(self):
    self.assertHidden(self.photo(), None)

  def test_private_photo_only_for_owner(self):
    photo = self.photo(visibility='q')
    self.assertServes(photo, self.owner)
    self.assertHidden(photo, self.stranger)

  def test_friends_photo(self):
    friend = User.objects.create_user('friend', password='x')
    Preferences.objects.create(user=self.owner).family.add(friend)
    photo = self.photo(visibility='f')
    self.assertServes(photo, friend)
    self.assertHidden(photo, self.stranger)

  def test_photo_in_concept_album_hidden_from_others(self):
    album = Album.objects.create(title='Draft', year=2009, user=self.owner)
    photo = self.photo(album=album)
    self.assertServes(photo, self.owner)
    self.assertHidden(photo, self.stranger)

  def test_public_photo_in_community_album_hidden_when_signed_out(self):
    self.assertHidden(self.photo(visibility='p'), None)

  def test_public_photo_in_public_album_for_anyone(self):
    album = Album.objects.create(title='Open', year=2009, user=self.owner, status='p', visibility='p')
    self.assertServes(self.photo(album=album, visibility='p'), None)

  def test_deleted_photo_hidden_even_from_owner(self):
    self.assertHidden(self.photo(status='x'), self.owner)

  def test_unknown_token(self):
    self.assertEqual(self.get('/photos/doesnotexist/image/', self.owner).status_code, 404)

  # What it serves

  def test_image_without_exif(self):
    response = self.assertServes(self.photo(), self.owner)
    self.assertEqual(response['Content-Type'], 'image/jpeg')
    image = Image.open(io.BytesIO(body(response)))
    self.assertEqual(dict(image.getexif()), {})

  def test_thumbnail_sizes(self):
    photo = self.photo()
    square = Image.open(io.BytesIO(body(self.assertServes(photo, self.owner, 'square'))))
    large = Image.open(io.BytesIO(body(self.assertServes(photo, self.owner, 'large'))))
    self.assertEqual((square.size, large.size), ((20, 20), (50, 25)))

  def test_unknown_size(self):
    self.assertEqual(self.get(self.photo().get_thumbnail_url('huge'), self.owner).status_code, 404)

  def test_missing_file(self):
    photo = self.photo()
    photo.image.storage.delete(photo.image.name)
    self.assertEqual(self.get(photo.get_image_url(), self.owner).status_code, 404)
    self.assertEqual(self.get(photo.get_thumbnail_url('square'), self.owner).status_code, 404)

  def test_headers(self):
    response = self.assertServes(self.photo(), self.owner)
    self.assertEqual(response['Cache-Control'], 'private, max-age=3600')
    self.assertEqual(response['Content-Security-Policy'], 'sandbox')
    self.assertEqual(response['X-Content-Type-Options'], 'nosniff')

  def test_no_direct_media_address(self):
    """private/ is never served as such: a guessed media path leads nowhere."""
    photo = self.photo(visibility='p')
    self.assertEqual(self.get(f'/media/{photo.image.name}', self.owner).status_code, 404)

  def test_get_only(self):
    self.client.force_login(self.owner)
    self.assertEqual(self.client.post(self.photo().get_image_url()).status_code, 405)

  def test_thumb_url_filter(self):
    photo = self.photo()
    rendered = Template("{% load photos_tags %}{{ photo|thumb_url:'square' }}").render(Context({'photo': photo}))
    self.assertEqual(rendered, f'/photos/{photo.token}/thumb/square/')

  def test_admin_shows_previews(self):
    admin = User.objects.create_superuser('admin', password='x')
    photo = self.photo()
    self.client.force_login(admin)
    response = self.client.get(f'/admin/photos/album/{self.album.pk}/change/')
    self.assertContains(response, photo.get_thumbnail_url('square'))
