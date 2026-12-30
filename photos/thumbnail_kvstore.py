"""sorl-thumbnail key-value store, safe for parallel requests
(THUMBNAIL_KVSTORE). Copied from fmly (content/thumbnail_kvstore.py).

A page showing new photos asks for their thumbnails at the same time; each
request records the source, then its thumbnail. sorl's cached DB store
also caches "not known": a request that looked the source up just before
another stored it can write that over the record, after which the other's
thumbnail is refused (ThumbnailError "Cannot add thumbnails for source ...
that is not in kvstore"). Here the source is then stored again and the
thumbnail added once more.
"""
from sorl.thumbnail.helpers import ThumbnailError
from sorl.thumbnail.kvstores.cached_db_kvstore import KVStore as CachedDBKVStore


class KVStore(CachedDBKVStore):
  def set(self, image_file, source=None):
    try:
      super().set(image_file, source)
    except ThumbnailError:
      if source is None:
        raise
      super().set(source)
      super().set(image_file, source)
