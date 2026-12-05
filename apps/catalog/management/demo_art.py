"""Draws simple placeholder banner photos so image banners can be seen in the demo."""
import io
from PIL import Image, ImageDraw
from django.core.files.base import ContentFile


def banner(name, left, right, kind):
    width, height = 1600, 600
    mask = Image.linear_gradient("L").rotate(90).resize((width, height))
    image = Image.composite(Image.new("RGB", (width, height), right), Image.new("RGB", (width, height), left), mask)
    draw = ImageDraw.Draw(image, "RGBA")
    for x, y, r in ((1400, 90, 190), (1050, 520, 150), (180, 560, 120)):
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 26))
    for n, x in enumerate((960, 1120, 1280)):
        top = 190 - (n == 1) * 70
        if kind == "water":
            draw.rounded_rectangle((x, top + 50, x + 120, 520), 36, fill=(205, 236, 253, 235))
            draw.rounded_rectangle((x + 36, top, x + 84, top + 62), 10, fill=(7, 68, 107, 255))
            draw.rectangle((x, 330, x + 120, 420), fill=(255, 255, 255, 240))
        else:
            draw.rounded_rectangle((x, top + 80, x + 132, 520), 28, fill=(232, 147, 12, 245))
            draw.rounded_rectangle((x + 14, top + 40, x + 118, top + 88), 10, fill=(90, 52, 8, 255))
            draw.rectangle((x, 340, x + 132, 430), fill=(255, 246, 223, 245))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=84)
    return ContentFile(out.getvalue(), name=name)
