from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PhotosConfig(AppConfig):
  name = 'photos'
  verbose_name = _('photos')

  def ready(self):
    from pillow_heif import register_heif_opener
    register_heif_opener()   # HEIC/HEIF from phones, as any other image
    from . import signals  # noqa: F401
