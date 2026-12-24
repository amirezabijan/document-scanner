"""The image processing part: a photo of a paper goes in, a clean flat scan comes out.

This file knows nothing about the web page. Each function does one step, in this order:

    shrink -> find_edges -> biggest_four_sided_shape -> flatten -> even_light -> black_and_white

A picture is a table of numbers (a NumPy array). Each number is a brightness: 0 is black, 255 is white.
OpenCV keeps the colours in the order blue, green, red (BGR).
"""

import cv2
import numpy as np

WORK_SIZE = 700          # the search for the paper runs on a small copy: faster, and less noise
MIN_PAGE_SHARE = 0.12    # a shape smaller than 12% of the photo is not accepted as the paper
SHARPEST_CORNER = 45     # degrees
STYLES = ("color", "gray", "bw")


def shrink(photo, longest=WORK_SIZE):
    """Make the photo smaller so that its longest side is `longest` pixels. Never makes it bigger."""
    scale = longest / max(photo.shape[:2])
    if scale >= 1:
        return photo
    return cv2.resize(photo, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def to_smooth_gray(photo):
    """Step 1. Remove colour, then blur a little so that small dots are not mistaken for edges."""
    gray = cv2.cvtColor(photo, cv2.COLOR_BGR2GRAY)
    return cv2.GaussianBlur(gray, (5, 5), 0)


def find_edges(gray):
    """Step 2. Canny marks the places where brightness changes quickly, such as paper to table.

    A change above 120 is an edge. A change between 40 and 120 counts only if it touches a strong edge.
    """
    edges = cv2.Canny(gray, 40, 120)
    # "Closing" grows the lines and shrinks them again. This joins small gaps in the outline.
    return cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))


def order_corners(points):
    """Sort four points clockwise: top left, top right, bottom right, bottom left."""
    points = np.asarray(points, dtype=np.float32).reshape(4, 2)
    middle = points.mean(axis=0)
    angles = np.arctan2(points[:, 1] - middle[1], points[:, 0] - middle[0])
    points = points[np.argsort(angles)]
    # The top left corner has the smallest x + y. Turn the list until it comes first.
    return np.roll(points, -int(points.sum(axis=1).argmin()), axis=0)


def biggest_four_sided_shape(mask):
    """Step 3. Look at the outlines in a black and white picture. Return the biggest one with 4 corners."""
    outlines, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    # The hull is like a rubber band around the outline, so a small gap or fold does not matter.
    hulls = sorted((cv2.convexHull(o) for o in outlines), key=cv2.contourArea, reverse=True)
    for hull in hulls[:10]:
        if cv2.contourArea(hull) < MIN_PAGE_SHARE * mask.size:
            break
        # Straighten the outline: points closer than 2% of its length to a straight line are dropped.
        corners = cv2.approxPolyDP(hull, 0.02 * cv2.arcLength(hull, True), True)
        if len(corners) == 4 and looks_like_paper(corners):
            return order_corners(corners)
    return None


def looks_like_paper(corners):
    """A paper has corners of 90 degrees. The camera angle changes them, but not to a very sharp corner.

    This refuses shapes made by a shadow. "Not found" is better than a wrong answer.
    """
    points = order_corners(corners)
    to_next = np.roll(points, -1, axis=0) - points
    to_previous = np.roll(points, 1, axis=0) - points
    lengths = np.linalg.norm(to_next, axis=1) * np.linalg.norm(to_previous, axis=1)
    angles = np.degrees(np.arccos(np.clip((to_next * to_previous).sum(axis=1) / lengths, -1, 1)))
    return angles.min() > SHARPEST_CORNER and angles.max() < 180 - SHARPEST_CORNER


def find_paper(photo):
    """Steps 1 to 3 together. Corners are fractions from 0 to 1, so they fit a photo of any size."""
    small = shrink(photo)
    height, width = small.shape[:2]
    gray = to_smooth_gray(small)
    edges = find_edges(gray)
    corners = biggest_four_sided_shape(edges)
    found = corners is not None
    if not found:
        # Start with a frame inside the photo. The user drags it to the right place.
        corners = np.float32([[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]) * [width, height]

    outline = small.copy()
    if found:
        cv2.polylines(outline, [np.int32(np.round(corners))], True, (60, 160, 0), 4, cv2.LINE_AA)
    return {
        "found": found,
        "corners": np.float32(corners / [width, height]),
        "pictures": {"gray": gray, "edges": edges, "outline": outline},
    }


def check_corners(corners):
    """Refuse corners that cannot be a paper: outside the photo, crossed lines, or almost no area."""
    corners = np.asarray(corners, dtype=np.float32)
    if corners.shape != (4, 2) or not np.isfinite(corners).all():
        raise ValueError("Send exactly four corners.")
    if corners.min() < 0 or corners.max() > 1:
        raise ValueError("A corner is outside the photo.")
    # The area is positive only if the corners go clockwise. Otherwise the scan would be a mirror image.
    if not cv2.isContourConvex(corners) or cv2.contourArea(corners, oriented=True) < 0.005:
        raise ValueError("The corners must make a simple four-sided shape.")
    return corners


def flatten(photo, corners, ratio=None):
    """Step 4. Pull the four corners to the corners of a rectangle, as if the camera was exactly above.

    `ratio` is width divided by height, for example 1 for a square. Without it, the paper keeps its own shape.
    """
    height, width = photo.shape[:2]
    top_left, top_right, bottom_right, bottom_left = source = np.float32(check_corners(corners) * [width, height])
    # The longer of two opposite sides gives the size, so no detail is lost.
    new_width = max(1, round(float(max(np.linalg.norm(top_right - top_left), np.linalg.norm(bottom_right - bottom_left)))))
    new_height = max(1, round(float(max(np.linalg.norm(bottom_left - top_left), np.linalg.norm(bottom_right - top_right)))))
    if ratio:
        # Keep the same number of pixels, but with exactly the chosen shape.
        area = new_width * new_height
        new_width, new_height = max(1, round((area * ratio) ** 0.5)), max(1, round((area / ratio) ** 0.5))
    target = np.float32([[0, 0], [new_width, 0], [new_width, new_height], [0, new_height]])
    matrix = cv2.getPerspectiveTransform(source, target)
    return cv2.warpPerspective(photo, matrix, (new_width, new_height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def trim(page, share=0.007):
    """Cut 0.7% from every side. A corner is never perfect, so a thin line of the table can be left there."""
    height, width = page.shape[:2]
    x, y = round(width * share), round(height * share)
    return page[y:height - y, x:width - x]


def even_light(page):
    """Step 5. Remove shadows.

    First guess how the empty paper looks: "dilate" replaces each dot with its brightest neighbour,
    so thin dark letters disappear and only paper and shadow stay. Then divide the page by this guess.
    Paper divided by paper is 1, which becomes white, also inside a shadow.
    """
    size = max(15, max(page.shape[:2]) // 50) | 1  # "| 1" makes the number odd, as OpenCV needs
    paper = cv2.medianBlur(cv2.dilate(page, np.ones((size, size), np.uint8)), size)
    return cv2.divide(page, paper, scale=255)


def black_and_white(page):
    """Step 6. Each dot becomes black or white. It is compared with its own neighbours, not with one fixed limit."""
    # The small blur removes camera noise, which would become black dots on the paper.
    gray = cv2.GaussianBlur(cv2.cvtColor(page, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    size = max(15, max(gray.shape) // 40) | 1
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, size, 15)


def scan(photo, corners, style="bw", ratio=None):
    """Steps 4 to 6 together. Returns the picture after each step."""
    if style not in STYLES:
        raise ValueError(f"The style must be one of: {', '.join(STYLES)}.")
    if ratio is not None and not 0.2 <= ratio <= 5:
        raise ValueError("The size must be between 1:5 and 5:1.")
    flat = trim(flatten(photo, corners, ratio))
    even = even_light(flat)
    if style == "color":
        result = even
    elif style == "gray":
        result = cv2.cvtColor(even, cv2.COLOR_BGR2GRAY)
    else:
        result = black_and_white(even)
    return {"flat": flat, "even": even, "result": result}
