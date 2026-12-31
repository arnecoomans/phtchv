"""Roles: what someone is (artist, staff, friend) - on the person, several
at once, changed whenever; not per photo."""
from django.urls import reverse

from photos.test_curation import CurationTestCase
from .models import Person, Role


class RoleTestCase(CurationTestCase):
  def setUp(self):
    super().setUp()
    self.artist = Role.objects.create(name='artist', user=self.owner, status='p')
    self.staff = Role.objects.create(name='staff', user=self.owner, status='p')
    self.kim = Person.objects.create(name='Kim', user=self.owner, status='p')
    self.lou = Person.objects.create(name='Lou', user=self.owner, status='p')
    self.kim.roles.add(self.artist, self.staff)
    self.lou.roles.add(self.staff)


class RoleModelTests(RoleTestCase):
  def test_several_roles_and_back(self):
    self.assertEqual(sorted(self.kim.roles.values_list('name', flat=True)), ['artist', 'staff'])
    self.assertEqual(sorted(self.staff.people.values_list('name', flat=True)), ['Kim', 'Lou'])

  def test_slug_from_name(self):
    self.assertEqual(self.artist.slug, 'artist')


class RoleEditTests(RoleTestCase):
  def setUp(self):
    super().setUp()
    self.edit_mode(self.editor)

  def test_picker_on_the_person_page(self):
    self.assertContains(self.client.get(self.lou.get_absolute_url()), 'data-cmnsd-picker=role')

  def test_link_existing_and_new(self):
    self.assertEqual(self.action(self.lou, 'person', 'link', {'relation': 'roles', 'token': self.artist.token}).status_code, 200)
    response = self.action(self.lou, 'person', 'link', {'relation': 'roles', 'name': 'friend'})
    self.assertEqual(response.status_code, 200)
    self.assertIn('friend', response.json()['html'])
    self.assertEqual(sorted(self.lou.roles.values_list('name', flat=True)), ['artist', 'friend', 'staff'])

  def test_unlink(self):
    self.action(self.kim, 'person', 'unlink', {'relation': 'roles', 'token': self.staff.token})
    self.assertEqual(list(self.kim.roles.values_list('name', flat=True)), ['artist'])

  def test_picker_finds_roles(self):
    response = self.client.get(reverse('cmnsd_api:object_list', args=['role']), {'q': 'art', 'format': 'picker'})
    self.assertContains(response, self.artist.token)

  def test_not_for_others(self):
    self.client.logout()
    self.client.force_login(self.stranger)
    self.assertEqual(self.action(self.lou, 'person', 'link', {'relation': 'roles', 'name': 'X'}).status_code, 403)


class RolePageTests(RoleTestCase):
  def test_roles_on_the_person_page(self):
    response = self.get(self.kim.get_absolute_url(), self.stranger)
    self.assertContains(response, 'Roles')
    self.assertContains(response, 'artist')

  def test_hidden_role_not_shown(self):
    Role.objects.filter(pk=self.artist.pk).update(visibility='q')
    response = self.get(self.kim.get_absolute_url(), self.stranger)
    self.assertNotContains(response, 'artist')

  def test_people_list_by_role(self):
    response = self.get(reverse('people:person_list') + '?role=artist', self.stranger)
    self.assertContains(response, 'Kim')
    self.assertNotContains(response, 'Lou')

  def test_role_filters_on_the_list(self):
    friend = Role.objects.create(name='friend', user=self.owner, status='p')   # nobody has it
    response = self.get(reverse('people:person_list'), self.stranger)
    self.assertContains(response, '?role=artist')
    self.assertContains(response, '?role=staff')
    self.assertNotContains(response, f'?role={friend.slug}')
    self.assertContains(response, 'Lou')

  def test_hidden_role_no_filter(self):
    Role.objects.filter(pk=self.artist.pk).update(visibility='q')
    response = self.get(reverse('people:person_list') + '?role=artist', self.stranger)
    self.assertNotContains(response, '?role=artist')
    self.assertContains(response, 'Lou')   # an unknown role: everyone
