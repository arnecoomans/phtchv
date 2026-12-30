from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase

from core.models import Comment, Preferences, clean_comment_visibility
from core.testing import request_for
from .models import Person, PersonGroup

User = get_user_model()


class PersonTests(TestCase):
  def setUp(self):
    self.owner = User.objects.create_user('owner')

  def test_defaults_concept_and_community(self):
    person = Person.objects.create(name='Jimmy Woo', user=self.owner)
    self.assertEqual((person.status, person.visibility), ('c', 'c'))

  def test_slug_from_name_unique(self):
    first = Person.objects.create(name='DJ Kim', user=self.owner)
    second = Person.objects.create(name='DJ Kim', user=self.owner)
    self.assertEqual((first.slug, second.slug), ('dj-kim', 'dj-kim-2'))

  def test_account_is_optional(self):
    self.assertIsNone(Person.objects.create(name='No Account', user=self.owner).account)

  def test_account_links_one_person(self):
    account = User.objects.create_user('kim')
    person = Person.objects.create(name='Kim', user=self.owner, account=account)
    self.assertEqual(account.person, person)
    with self.assertRaises(IntegrityError):
      Person.objects.create(name='Kim again', user=self.owner, account=account)

  def test_deleting_the_account_keeps_the_person(self):
    account = User.objects.create_user('kim')
    person = Person.objects.create(name='Kim', user=self.owner, account=account)
    account.delete()
    person.refresh_from_db()
    self.assertIsNone(person.account)

  def test_groups(self):
    band = PersonGroup.objects.create(name='The Band', user=self.owner)
    person = Person.objects.create(name='Drummer', user=self.owner)
    person.groups.add(band)
    self.assertEqual(list(band.members.all()), [person])


class PeopleVisibilityTests(TestCase):
  def setUp(self):
    self.owner = User.objects.create_user('owner')
    self.relative = User.objects.create_user('relative')
    self.stranger = User.objects.create_user('stranger')
    Preferences.objects.create(user=self.owner).family.add(self.relative)

  def visible(self, model, obj, user):
    return obj in model.objects.visible_to(request_for(user))

  def test_community_person_hidden_when_signed_out(self):
    person = Person.objects.create(name='A', user=self.owner, status='p')
    self.assertTrue(self.visible(Person, person, self.stranger))
    self.assertFalse(self.visible(Person, person, None))

  def test_concept_person_only_for_owner(self):
    person = Person.objects.create(name='Draft', user=self.owner)
    self.assertTrue(self.visible(Person, person, self.owner))
    self.assertFalse(self.visible(Person, person, self.stranger))

  def test_family_group(self):
    group = PersonGroup.objects.create(name='Crew', user=self.owner, status='p', visibility='f')
    self.assertTrue(self.visible(PersonGroup, group, self.relative))
    self.assertFalse(self.visible(PersonGroup, group, self.stranger))

  def test_comment_on_private_person_stays_private(self):
    person = Person.objects.create(name='Private', user=self.owner, status='p', visibility='q')
    with self.assertRaises(ValidationError):
      clean_comment_visibility('c', person)
    comment = Comment.objects.create(target=person, user=self.owner, content='hi', status='p', visibility='q')
    self.assertEqual(list(person.get_visible_comments(request_for(self.owner))), [comment])
    self.assertNotIn(comment, Comment.filter_visibility(Comment.objects.all(), request_for(self.stranger)))
