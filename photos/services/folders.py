"""Reading an import folder's name: YYYY-MM-DD <title> [--- <location>].

  2007-12-21 Sonar Kollektiv --- Sugarfactory     -> 2007-12-21, "Sonar Kollektiv", "Sugarfactory"
  2008-09-30 dinsdag---legerdesstijls---jimmy-woo -> 2008-09-30, "Dinsdag Legerdesstijls", "Jimmy Woo"
  2008-10-01 parijs                               -> 2008-10-01, "Parijs", no location

The last `---` part is the location, the rest the title. Lower-case words
get a capital and hyphens become spaces; words with capitals of their own
("DJ", "Sonar Kollektiv") stay as they are.
"""
import datetime
import re
from dataclasses import dataclass

FOLDER_NAME = re.compile(r'^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})(?:\s+(?P<rest>.+))?$')
SEPARATOR = re.compile(r'\s*-{3,}\s*')


@dataclass
class FolderName:
  date: datetime.date
  title: str
  location: str   # '' for none


def tidy(text):
  """'jimmy-woo' -> 'Jimmy Woo'; 'Sonar Kollektiv' and 'DJ' untouched."""
  words = re.sub(r'[-_]+', ' ', text).split()
  return ' '.join(word[0].upper() + word[1:] if word.islower() else word for word in words)


def parse(name):
  """The date, title and location in a folder name, or None when it doesn't fit."""
  match = FOLDER_NAME.match(name.strip())
  if not match:
    return None
  try:
    date = datetime.date(int(match['year']), int(match['month']), int(match['day']))
  except ValueError:
    return None
  parts = [part for part in SEPARATOR.split(match['rest'] or '') if part.strip()]
  location = tidy(parts.pop()) if len(parts) > 1 else ''
  title = tidy(' '.join(parts)) or date.isoformat()
  return FolderName(date=date, title=title, location=location)
