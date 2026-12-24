"""The web server. It receives a photo, calls scanner.py and sends pictures back.

It saves nothing: each request brings the photo with it, and the photo is forgotten after the answer.
Run:  python app.py      then open  http://127.0.0.1:5050
"""

import base64
import io
import json
import os
from pathlib import Path

import cv2
import numpy as np
from flask import Flask, abort, jsonify, request, send_from_directory
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener
from werkzeug.exceptions import HTTPException

import scanner

register_heif_opener()  # iPhones save photos as HEIC. This teaches Pillow to open them.

HERE = Path(__file__).parent
LONGEST_SIDE = 2600           # pixels. Bigger photos are made smaller: text stays sharp and it is fast.
MAX_PIXELS = 100_000_000      # refuse pictures that would fill the memory

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1000 * 1000  # 30 MB


def read_photo():
    """Turn the uploaded file into a BGR picture that is the right way up."""
    file = request.files.get("photo")
    if file is None:
        abort(400, "Choose a photo first.")
    try:
        image = Image.open(file.stream)
        if image.width * image.height > MAX_PIXELS:
            abort(400, "This photo has too many pixels.")
        # Phones save the photo sideways with a note "turn me". This line follows the note.
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        abort(400, "This file is not a photo I can open. Use JPG, PNG or HEIC.")
    photo = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
    return scanner.shrink(photo, LONGEST_SIDE)


def read_corners():
    try:
        return scanner.check_corners(json.loads(request.form.get("corners", "")))
    except (TypeError, ValueError) as error:
        message = str(error) if type(error) is ValueError else "The corners are missing."
        abort(400, message)


def read_ratio():
    """The chosen size as width divided by height. Nothing means "free size"."""
    try:
        return float(request.form["ratio"]) if request.form.get("ratio") else None
    except ValueError:
        abort(400, "The size is not a number.")


def as_data_url(picture, kind="jpg"):
    """Pack a picture as text, so that one JSON answer can carry several pictures."""
    _, data = cv2.imencode(f".{kind}", picture)
    name = {"jpg": "jpeg", "png": "png"}[kind]
    return f"data:image/{name};base64,{base64.b64encode(data).decode()}"


@app.get("/")
def page():
    return send_from_directory(HERE / "static", "index.html")


@app.get("/samples/<name>.jpg")
def sample(name):
    return send_from_directory(HERE / "samples", f"{name}.jpg")


@app.post("/api/find")
def find():
    """Look for the paper. Sends back the corners and the pictures of steps 1 to 3."""
    photo = read_photo()
    answer = scanner.find_paper(photo)
    return jsonify(
        found=answer["found"],
        corners=answer["corners"].tolist(),
        photo=as_data_url(scanner.shrink(photo, 1400)),
        steps={name: as_data_url(picture) for name, picture in answer["pictures"].items()},
    )


@app.post("/api/scan")
def make_scan():
    """Make the scan from the photo and the corners. Sends back the pictures of steps 4 to 6."""
    photo, corners = read_photo(), read_corners()
    try:
        pictures = scanner.scan(photo, corners, request.form.get("style", "bw"), read_ratio())
    except ValueError as error:
        abort(400, str(error))
    result = pictures["result"]
    pdf = io.BytesIO()
    pdf_page = result if result.ndim == 2 else cv2.cvtColor(result, cv2.COLOR_BGR2RGB)
    # Choose the resolution so that the longer side is as long as A4 paper (11.69 inches).
    Image.fromarray(pdf_page).save(pdf, "PDF", resolution=max(result.shape[:2]) / 11.69)
    return jsonify(
        steps={name: as_data_url(scanner.shrink(pictures[name])) for name in ("flat", "even", "result")},
        png=as_data_url(result, "png"),
        pdf="data:application/pdf;base64," + base64.b64encode(pdf.getvalue()).decode(),
        width=result.shape[1],
        height=result.shape[0],
    )


@app.errorhandler(HTTPException)
def show_error(error):
    """Send every error as a short sentence that the page can show."""
    message = "The photo is bigger than 30 MB." if error.code == 413 else error.description
    return jsonify(error=message), error.code


if __name__ == "__main__":
    # 127.0.0.1 means: only this computer can open the page.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5050")))
