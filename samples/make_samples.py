"""Makes the example photos. They are drawn by the computer, so we know exactly where the paper is.

That lets us measure the scanner: we compare the corners it finds with the true corners.
Run:  python samples/make_samples.py
"""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

LINES = [
    "The library is open every day from 08:30 to 22:00.",
    "During the exam weeks it stays open until midnight.",
    "",
    "You can borrow up to five books for two weeks.",
    "Please return them on time, so that other students",
    "can use them too.",
    "",
    "Quiet study rooms are on the second floor. You can",
    "reserve a room for two hours at the front desk.",
    "",
    "Lost something? Ask at the desk on the ground floor.",
]


def draw_page(width=1000, height=1414):
    page = Image.new("RGB", (width, height), (250, 249, 245))
    pen = ImageDraw.Draw(page)
    pen.text((90, 100), "Library notice", font=ImageFont.load_default(76), fill=(25, 30, 45))
    pen.text((90, 205), "Example text for the document scanner", font=ImageFont.load_default(30), fill=(90, 95, 105))
    for number, line in enumerate(LINES):
        pen.text((90, 310 + number * 58), line, font=ImageFont.load_default(33), fill=(35, 38, 48))
    pen.rectangle((90, 1040, 910, 1290), outline=(35, 60, 120), width=4)
    pen.text((120, 1070), "Opening hours", font=ImageFont.load_default(36), fill=(35, 60, 120))
    pen.text((120, 1135), "Monday to Friday     08:30 to 22:00", font=ImageFont.load_default(30), fill=(35, 38, 48))
    pen.text((120, 1190), "Saturday and Sunday  10:00 to 18:00", font=ImageFont.load_default(30), fill=(35, 38, 48))
    return cv2.cvtColor(np.array(page), cv2.COLOR_RGB2BGR)


def draw_table(rng, size, color):
    """A plain table with soft lines, a little like wood."""
    width, height = size
    lines = cv2.GaussianBlur(rng.normal(0, 1, (height, width)).astype(np.float32), (0, 0), sigmaX=60, sigmaY=1.5)
    lines = lines / lines.std() * 7
    return np.clip(np.float32(color) + lines[..., None], 0, 255)


def make_photo(rng, table=(60, 85, 120), shadow=0.35, noise=5, tilt=0.09, angle=12, size=(1200, 1600)):
    """Put the page on a table, seen from the side, with a shadow, noise and blur. Returns photo and true corners."""
    width, height = size
    page = draw_page()
    page_height, page_width = page.shape[:2]
    scale = 0.70 * min(width / page_width, height / page_height)
    half = np.float32([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * [page_width * scale / 2, page_height * scale / 2]
    turn = np.radians(rng.uniform(-angle, angle))
    corners = half @ np.float32([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]])
    corners += [width / 2, height / 2]
    corners += rng.uniform(-tilt, tilt, (4, 2)) * page_width * scale  # each corner moves: this is the camera angle
    corners = np.float32(np.clip(corners, 15, [width - 15, height - 15]))

    source = np.float32([[0, 0], [page_width, 0], [page_width, page_height], [0, page_height]])
    matrix = cv2.getPerspectiveTransform(source, corners)
    paper = cv2.warpPerspective(page, matrix, size, flags=cv2.INTER_AREA).astype(np.float32)
    mask = cv2.warpPerspective(np.ones((page_height, page_width), np.float32), matrix, size)[..., None]
    photo = draw_table(rng, size, table) * (1 - mask) + paper * mask

    # A soft shadow that starts at a random line across the photo.
    y, x = np.mgrid[0:height, 0:width]
    direction = rng.uniform(0, 2 * np.pi)
    distance = (x - width / 2) * np.cos(direction) + (y - height / 2) * np.sin(direction)
    photo *= (1 - shadow / (1 + np.exp(-distance / 90)))[..., None]
    photo = cv2.GaussianBlur(photo, (0, 0), 0.9) + rng.normal(0, noise, photo.shape)
    return np.uint8(np.clip(photo, 0, 255)), corners / np.float32([width, height])


SAMPLES = {
    "1-easy": dict(seed=4, table=(60, 85, 120), shadow=0.15),
    "2-shadow": dict(seed=8, table=(70, 80, 95), shadow=0.6),
    "3-white-table": dict(seed=11, table=(222, 226, 228), shadow=0.2),
}


def main():
    folder = Path(__file__).parent
    for name, options in SAMPLES.items():
        options = dict(options)
        photo, _ = make_photo(np.random.default_rng(options.pop("seed")), **options)
        cv2.imwrite(str(folder / f"{name}.jpg"), photo, [cv2.IMWRITE_JPEG_QUALITY, 88])


if __name__ == "__main__":
    main()
