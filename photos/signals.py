from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Photo


@receiver(post_delete, sender=Photo)
def delete_photo_files(sender, instance, **kwargs):
  """A photo deleted for good takes its files along - once the delete is
  committed, so a rolled-back delete keeps them. (Status 'deleted' is not
  this: that row and its files stay.)"""
  from .services.photos import delete_files
  transaction.on_commit(lambda: delete_files(instance))
