"""Small generated images for tests - never real photos."""
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def jpeg_bytes(width=40, height=30, color=(200, 30, 90)):
  buffer = io.BytesIO()
  Image.new('RGB', (width, height), color).save(buffer, 'JPEG')
  return buffer.getvalue()


def jpeg_file(name='test.jpg', **kwargs):
  return SimpleUploadedFile(name, jpeg_bytes(**kwargs), content_type='image/jpeg')
