# Document scanner

Image Processing final project, Istanbul Okan University, December 2026. Author: Amirreza Bizhaniaval.

Take a photo of a paper. The app finds the paper, makes it flat, removes shadows and gives you a clean scan as a PDF or a picture.

![The page](docs/images/page.png)

- **Report:** [docs/REPORT.md](docs/REPORT.md)
- **Slides (5):** [docs/presentation.pdf](docs/presentation.pdf) or [PowerPoint](docs/presentation.pptx)

## Start it

You need Python 3.12 or newer. In a terminal, inside this folder:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

Then open <http://127.0.0.1:5050>. After the installation it works without internet. On Windows, use `.venv\Scripts\` in place of `.venv/bin/`.

## Use it

1. Choose a photo, use the camera, or click an example.
2. Check the four corners. Drag a corner if it is in the wrong place, or move it with the arrow keys.
3. Choose a size: free, A4, 1:1, 4:3, 16:9 or 9:16. Drag the frame to choose which part of the page to keep.
4. Choose black and white, gray or color. **Turn** rotates the page.
5. Save it as a PDF or a picture.

The app runs on your own computer and does not save your photos.

## Files

| File | What it does |
|---|---|
| `scanner.py` | All the image processing, one function for each step |
| `app.py` | The web server: receives the photo, sends back the pictures |
| `static/` | The page: HTML, CSS and JavaScript |
| `samples/make_samples.py` | Draws the three example photos |
| `samples/measure.py` | Measures how often the paper is found |
| `tests/` | 35 automatic tests |

## Test it

```bash
.venv/bin/pytest
.venv/bin/python samples/measure.py 200
```
