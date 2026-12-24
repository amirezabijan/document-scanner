"""Tests of the web server: real requests, without opening a browser."""

import base64
import io
import json

import cv2
import numpy as np
import pytest
from PIL import Image

import app as web
from samples.make_samples import make_photo


@pytest.fixture(scope="module")
def picture():
    photo, truth = make_photo(np.random.default_rng(4), size=(900, 1200))
    return Image.fromarray(cv2.cvtColor(photo, cv2.COLOR_BGR2RGB)), truth


@pytest.fixture
def client():
    return web.app.test_client()


def as_file(image, kind="JPEG", **options):
    data = io.BytesIO()
    image.save(data, kind, **options)
    data.seek(0)
    return data, f"photo.{kind.lower()}"


def decode(url):
    return base64.b64decode(url.split(",")[1])


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "HEIF"])
def test_finds_the_paper_in_every_file_type(client, picture, kind):
    image, truth = picture
    answer = client.post("/api/find", data={"photo": as_file(image, kind)}).get_json()
    assert answer["found"]
    assert np.abs(np.array(answer["corners"]) - truth).max() < 0.01


def test_a_photo_that_the_phone_saved_sideways_is_turned(client, picture):
    image, truth = picture
    exif = Image.Exif()
    exif[0x0112] = 6  # "turn me 90 degrees clockwise"
    sideways = image.transpose(Image.Transpose.ROTATE_90)
    answer = client.post("/api/find", data={"photo": as_file(sideways, exif=exif)}).get_json()
    assert np.abs(np.array(answer["corners"]) - truth).max() < 0.01


@pytest.mark.parametrize("style", ["bw", "gray", "color"])
def test_scan_gives_a_picture_and_a_pdf(client, picture, style):
    image, truth = picture
    answer = client.post("/api/scan", data={
        "photo": as_file(image), "corners": json.dumps(truth.tolist()), "style": style,
    }).get_json()
    result = Image.open(io.BytesIO(decode(answer["png"])))
    assert result.size == (answer["width"], answer["height"])
    assert decode(answer["pdf"]).startswith(b"%PDF")


def test_wrong_requests_get_a_clear_message(client, picture):
    image, truth = picture
    good = json.dumps(truth.tolist())
    text = (io.BytesIO(b"this is not a photo"), "a.jpg")
    half = (io.BytesIO(as_file(image)[0].read()[:5000]), "half.jpg")
    for address, data in [
        ("/api/find", {}),
        ("/api/find", {"photo": text}),
        ("/api/find", {"photo": half}),
        ("/api/scan", {"photo": as_file(image)}),
        ("/api/scan", {"photo": as_file(image), "corners": "null"}),
        ("/api/scan", {"photo": as_file(image), "corners": '[["a", 1], [1, 2]]'}),
        ("/api/scan", {"photo": as_file(image), "corners": "[[0,0],[1,1],[1,0],[0,1]]"}),
        ("/api/scan", {"photo": as_file(image), "corners": good, "style": "gold"}),
        ("/api/scan", {"photo": as_file(image), "corners": good, "ratio": "wide"}),
        ("/api/scan", {"photo": as_file(image), "corners": good, "ratio": "nan"}),
    ]:
        response = client.post(address, data=data)
        assert response.status_code == 400, (address, data)
        assert response.get_json()["error"]


def test_a_very_big_file_is_refused(client):
    response = client.post("/api/find", data={"photo": (io.BytesIO(b"0" * 31_000_000), "big.jpg")})
    assert response.status_code == 413


def test_the_page_and_the_examples_open(client):
    assert b"Document scanner" in client.get("/").data
    for name in ("1-easy", "2-shadow", "3-white-table"):
        assert client.get(f"/samples/{name}.jpg").status_code == 200
    assert client.get("/samples/missing.jpg").status_code == 404
