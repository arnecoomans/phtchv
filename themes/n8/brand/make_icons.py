"""Draws N8's logo and icons: "N8" as neon tubing - the N one line, the 8
two rings - pink with a light core, glowing, on the theme's near-black.

One geometry, two outputs: SVG (written as text) and PNG/ICO (drawn with
Pillow, no SVG renderer needed). Run from the project root after changing
anything here:

  .venv/bin/python themes/n8/brand/make_icons.py

Writes themes/n8/static/: logo.svg (the header), favicon.svg, favicon.ico
(16/32/48), favicon-32.png, apple-touch-icon.png (180), icon-192.png,
icon-512.png.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / 'static'
PINK = '#ff2e88'
CORE = '#ffd6e8'
BG = '#08080b'

# In a 64 x 64 box: the N as a polyline, the 8 as two circles (cx, cy, r).
N = [(13, 47), (13, 17), (31, 47), (31, 17)]
EIGHT = [(46.5, 23.75, 6.75), (46.5, 39.0, 8.0)]
TUBE = 5.0      # the pink tube's width
CORE_W = 1.8    # its light core
GLOW = 3.0      # blur radius of the glow


def svg(view_box, background, scale_note=''):
  points = ' '.join(f'{x},{y}' for x, y in N)
  shapes = lambda colour, width: (
    f'<polyline points="{points}" stroke="{colour}" stroke-width="{width}"/>'
    + ''.join(f'<circle cx="{cx}" cy="{cy}" r="{r}" stroke="{colour}" stroke-width="{width}"/>' for cx, cy, r in EIGHT)
  )
  bg = f'<rect width="64" height="64" rx="13" fill="{BG}"/>' if background else ''
  return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}" role="img" aria-label="N8">
  <title>N8</title>{scale_note}
  <defs><filter id="glow" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="{GLOW}"/></filter></defs>
  {bg}
  <g fill="none" stroke-linecap="round" stroke-linejoin="round">
    <g filter="url(#glow)" opacity="0.9">{shapes(PINK, TUBE + 2)}</g>
    {shapes(PINK, TUBE)}
    {shapes(CORE, CORE_W)}
  </g>
</svg>
'''


def draw(size, background=True):
  """The icon at `size` px, drawn at 4x and scaled down (smooth edges)."""
  big = size * 4
  k = big / 64

  def strokes(colour, width):
    layer = Image.new('RGBA', (big, big), (0, 0, 0, 0))
    pen = ImageDraw.Draw(layer)
    w = max(1, round(width * k))
    pen.line([(x * k, y * k) for x, y in N], fill=colour, width=w, joint='curve')
    for x, y in (N[0], N[-1]):   # round caps
      pen.ellipse([x * k - w / 2, y * k - w / 2, x * k + w / 2, y * k + w / 2], fill=colour)
    for cx, cy, r in EIGHT:
      pen.ellipse([(cx - r) * k - w / 2, (cy - r) * k - w / 2, (cx + r) * k + w / 2, (cy + r) * k + w / 2], outline=colour, width=w)
    return layer

  image = Image.new('RGBA', (big, big), (0, 0, 0, 0))
  if background:
    ImageDraw.Draw(image).rounded_rectangle([0, 0, big - 1, big - 1], radius=round(13 * k), fill=BG)
  glow = strokes(PINK, TUBE + 2).filter(ImageFilter.GaussianBlur(GLOW * k))
  image.alpha_composite(glow)
  image.alpha_composite(glow)
  image.alpha_composite(strokes(PINK, TUBE))
  image.alpha_composite(strokes(CORE, CORE_W))
  return image.resize((size, size), Image.LANCZOS)


def main():
  OUT.mkdir(parents=True, exist_ok=True)
  # The header logo: no background, cropped to the letters (plus glow room).
  (OUT / 'logo.svg').write_text(svg('5 9 55 46', background=False))
  (OUT / 'favicon.svg').write_text(svg('0 0 64 64', background=True))
  draw(32).save(OUT / 'favicon-32.png')
  draw(180).save(OUT / 'apple-touch-icon.png')
  draw(192).save(OUT / 'icon-192.png')
  draw(512).save(OUT / 'icon-512.png')
  draw(256).save(OUT / 'favicon.ico', sizes=[(16, 16), (32, 32), (48, 48)])
  print(f'Written to {OUT}')


if __name__ == '__main__':
  main()
