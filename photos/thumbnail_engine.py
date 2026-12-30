"""sorl-thumbnail engine (THUMBNAIL_ENGINE). Copied from fmly
(content/thumbnail_engine.py), without its portrait rotation.

The stock PIL engine decodes the whole image before scaling it down: a
10-megapixel camera JPEG costs ~30 MB just to make a 600px square, and a
gallery asks for dozens at once. JPEG can decode at 1/2, 1/4 or 1/8 of its
size (Pillow's Image.draft): this asks for the smallest draft still at
least as large as the thumbnail. A no-op for other formats.
"""
from sorl.thumbnail.engines.pil_engine import Engine as PILEngine


class Engine(PILEngine):
  def create(self, image, geometry, options):
    width, height = geometry
    if not options.get('cropbox') and (width or height):
      image.draft('RGB', (width or height, height or width))
    return super().create(image, geometry, options)
