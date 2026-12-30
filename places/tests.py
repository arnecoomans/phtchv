from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from core.testing import request_for
from .models import Location

User = get_user_model()


class LocationTests(TestCase):
  def setUp(self):
    self.owner = User.objects.create_user('owner')

  def test_compound_name_makes_parent(self):
    venue = Location.objects.create(name='Amsterdam: Sugarfactory', user=self.owner, status='p')
    self.assertEqual(venue.name, 'Sugarfactory')
    self.assertEqual(venue.parent.name, 'Amsterdam')
    self.assertEqual(str(venue), 'Amsterdam: Sugarfactory')

  def test_parent_made_with_childs_status_and_visibility(self):
    venue = Location.objects.create(name='Paris: Rex Club', user=self.owner, status='p', visibility='p')
    self.assertEqual((venue.parent.status, venue.parent.visibility), ('p', 'p'))

  def test_existing_parent_is_reused(self):
    first = Location.objects.create(name='Amsterdam: Paradiso', user=self.owner)
    second = Location.objects.create(name='Amsterdam: Melkweg', user=self.owner)
    self.assertEqual(first.parent, second.parent)

  def test_not_within_itself(self):
    city = Location.objects.create(name='Amsterdam', user=self.owner)
    venue = Location.objects.create(name='Club', parent=city, user=self.owner)
    city.parent = venue
    with self.assertRaises(ValidationError):
      city.save()

  def test_coordinates_both_or_neither(self):
    with self.assertRaises(ValidationError):
      Location.objects.create(name='Half', user=self.owner, latitude=52.37)
    Location.objects.create(name='Whole', user=self.owner, latitude=52.37, longitude=4.89)

  def test_coordinates_in_range(self):
    with self.assertRaises(ValidationError):
      Location.objects.create(name='Nowhere', user=self.owner, latitude=91, longitude=0)

  def test_private_location_hidden_from_others(self):
    location = Location.objects.create(name='Home', user=self.owner, status='p', visibility='q')
    other = User.objects.create_user('other')
    self.assertIn(location, Location.objects.visible_to(request_for(self.owner)))
    self.assertNotIn(location, Location.objects.visible_to(request_for(other)))
