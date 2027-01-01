from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from cmnsd.models.access import filter_accessible

from .context_processors.terms import terms
from .testing import request_for
from .models import Comment, Preferences, Tag, clean_comment_visibility

User = get_user_model()


class HeaderTests(TestCase):
  def test_sign_in_and_register_when_signed_out(self):
    from django.urls import reverse
    response = self.client.get('/')
    self.assertContains(response, reverse('login'))
    self.assertContains(response, reverse('register'))


class TermsTests(TestCase):
  @override_settings(PHTCHV_TERMS={'person': ('artist', 'artists')})
  def test_singular_and_plural(self):
    self.assertEqual(terms(None)['terms'], {'person': 'artist', 'person_plural': 'artists'})

  @override_settings(PHTCHV_TERMS={'person': ('traveller', 'travellers')})
  def test_another_site_other_words(self):
    self.assertEqual(terms(None)['terms']['person_plural'], 'travellers')


class FamilyVisibilityTests(TestCase):
  """'Family' rows: the owner and the users in the owner's Preferences.family."""

  def setUp(self):
    self.owner = User.objects.create_user('owner')
    self.relative = User.objects.create_user('relative')
    self.stranger = User.objects.create_user('stranger')
    Preferences.objects.create(user=self.owner).family.add(self.relative)
    self.tag = Tag.objects.create(name='Backstage', user=self.owner, status='p', visibility='f')

  def visible(self, user):
    return self.tag in filter_accessible(Tag.objects.all(), request_for(user))

  def test_owner_sees_it(self):
    self.assertTrue(self.visible(self.owner))

  def test_family_sees_it(self):
    self.assertTrue(self.visible(self.relative))

  def test_other_account_does_not(self):
    self.assertFalse(self.visible(self.stranger))

  def test_signed_out_does_not(self):
    self.assertFalse(self.visible(None))

  def test_community_is_the_default(self):
    tag = Tag.objects.create(name='Techno', user=self.owner)
    self.assertEqual(tag.visibility, 'c')
    self.assertEqual(tag.status, 'c')   # concept: the owner publishes


class CommentTests(TestCase):
  def setUp(self):
    self.owner = User.objects.create_user('owner')
    self.other = User.objects.create_user('other')
    self.private_tag = Tag.objects.create(name='Mine', user=self.owner, status='p', visibility='q')
    self.comment = Comment.objects.create(
      target=self.private_tag, user=self.owner, content='hello', status='p', visibility='c',
    )

  def test_hidden_with_its_target(self):
    """A community comment on a private row stays hidden from others."""
    self.assertNotIn(self.comment, filter_accessible(Comment.objects.all(), request_for(self.other)))

  def test_shown_with_its_target(self):
    self.assertIn(self.comment, filter_accessible(Comment.objects.all(), request_for(self.owner)))

  def test_never_wider_than_its_target(self):
    with self.assertRaises(ValidationError):
      clean_comment_visibility('p', self.private_tag)

  def test_defaults_to_its_target(self):
    self.assertEqual(clean_comment_visibility('', self.private_tag), 'q')


class SiteTests(TestCase):
  def test_home_page(self):
    response = self.client.get(reverse('core:home'))
    self.assertContains(response, 'N8')

  def test_home_counts_more_albums(self):
    from django.contrib.auth import get_user_model
    from photos.models import Album
    owner = get_user_model().objects.create_user('owner', password='x')
    for day in range(1, 16):
      Album.objects.create(title=f'Night {day}', year=2008, month=1, day=day, user=owner, status='p', visibility='p')
    Album.objects.create(title='Hidden', year=2009, user=owner, status='p', visibility='q')
    response = self.client.get(reverse('core:home'), HTTP_HOST='localhost')
    self.assertEqual(response.context['more_albums'], 3)
    self.assertContains(response, 'and 3 more')
    self.assertContains(response, reverse('photos:album_list'))

  def test_registration_needs_approval(self):
    from django.conf import settings
    self.assertTrue(settings.CMNSD_REGISTRATION_REQUIRES_APPROVAL)


class ThemeTests(TestCase):
  """The theme (themes/<THEME>/) comes first; templates it lacks fall back."""

  def test_theme_extends_default_base(self):
    response = self.client.get(reverse('core:home'))
    self.assertContains(response, 'theme/theme.css')   # from the theme's base.html
    self.assertContains(response, 'cmnsd.js/index.js')   # from the default base.html it extends

  def test_logo_and_favicon(self):
    response = self.client.get(reverse('core:home'), HTTP_HOST='localhost')
    self.assertContains(response, 'theme/logo.svg')
    self.assertContains(response, 'theme/favicon.svg')
    self.assertContains(response, 'apple-touch-icon')
    response = self.client.get('/favicon.ico', HTTP_HOST='localhost')
    self.assertEqual(response.status_code, 301)
    self.assertTrue(response['Location'].endswith('theme/favicon.ico'))

  def test_brand_falls_back_to_the_name(self):
    from django.template.loader import render_to_string
    from django.conf import settings
    with self.settings(TEMPLATES=[{**settings.TEMPLATES[0], 'DIRS': [settings.BASE_DIR / 'templates']}]):
      self.assertEqual(render_to_string('brand.html', {'site_name': 'Elsewhere'}).strip(), 'Elsewhere')

  def test_template_without_theme_version_falls_back(self):
    from django.template.loader import get_template
    from django.conf import settings
    origin = get_template('core/home.html').origin.name
    self.assertNotIn(str(settings.THEME_DIR), origin)


class FamilyLabelTests(TestCase):
  def test_n8_calls_family_friends(self):
    """Only the word changes (CMNSD_VISIBILITY_FAMILY_LABEL): 'f' stays 'f'."""
    tag = Tag(visibility='f')
    self.assertEqual(tag.get_visibility_display(), 'Friends')


class AccountMenuTests(TestCase):
  def setUp(self):
    from photos.models import Album
    self.user = User.objects.create_user('kim', password='x', first_name='Kim', last_name='Jansen')
    self.staff = User.objects.create_superuser('staff', password='x')
    self.album = Album.objects.create(title='Parijs', year=2008, user=self.staff, status='p')

  def test_menu_for_signed_in(self):
    self.client.force_login(self.user)
    response = self.client.get(reverse('core:home'))
    self.assertContains(response, 'Kim Jansen')
    self.assertContains(response, reverse('profile'))
    self.assertContains(response, reverse('logout'))
    self.assertNotContains(response, reverse('admin:index'))

  def test_staff_get_admin_and_housekeeping(self):
    self.client.force_login(self.staff)
    response = self.client.get(reverse('core:home'))
    self.assertContains(response, reverse('admin:index'))
    self.assertContains(response, reverse('photos:housekeeping'))

  def test_edit_this_in_admin_uses_the_sites_word(self):
    self.client.force_login(self.staff)
    response = self.client.get(self.album.get_absolute_url())
    self.assertContains(response, reverse('admin:photos_album_change', args=[self.album.pk]))
    self.assertContains(response, 'Edit this event in the admin')

  def test_no_edit_this_link_for_others(self):
    self.client.force_login(self.user)
    response = self.client.get(self.album.get_absolute_url())
    self.assertNotContains(response, reverse('admin:photos_album_change', args=[self.album.pk]))

  def test_profile_page(self):
    self.client.force_login(self.user)
    self.assertEqual(self.client.get(reverse('profile')).status_code, 200)
