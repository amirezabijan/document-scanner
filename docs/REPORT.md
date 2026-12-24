# Project report: Document scanner

Amirreza Bizhaniaval, Image Processing final project, December 2026

## 1. The problem

A phone photo of a paper is not a good document. The paper looks tilted, the table is in the picture, and a shadow makes the text hard to read. This project turns such a photo into a clean, flat page.

**Goal:** the user gives one photo and gets a scan. If the app makes a mistake, the user can correct it by hand.

## 2. How it works

A picture is a table of numbers. In a gray picture, 0 is black and 255 is white. Every step below changes these numbers. The code is in [`scanner.py`](../scanner.py).

![The six steps](images/steps.png)

| Step | What happens | Why | OpenCV function |
|---|---|---|---|
| 1. Gray and smooth | Color is removed. A 5 × 5 Gaussian blur mixes each dot with its neighbors. | Small dots from the camera must not look like edges. | `cvtColor`, `GaussianBlur` |
| 2. Find edges | Canny marks places where the brightness changes quickly. Closing joins small gaps in the lines. | The border between paper and table is such a place. | `Canny`, `morphologyEx` |
| 3. Find the paper | The outlines are simplified. The biggest one with four corners is the paper. | A paper has four corners and is usually the biggest object. | `findContours`, `convexHull`, `approxPolyDP` |
| 4. Make it flat | The four corners are moved to the corners of a rectangle. | It removes the camera angle. | `getPerspectiveTransform`, `warpPerspective` |
| 5. Remove shadow | The page is divided by the light on the empty paper. | A shadow makes paper and text darker by the same factor, so division removes it. | `dilate`, `medianBlur`, `divide` |
| 6. Clean result | Each dot becomes black or white. It is compared with the average around it. | One fixed limit for the whole page fails when the light is uneven. | `adaptiveThreshold` |

### The search uses a small copy
Steps 1 to 3 run on a copy of at most 700 pixels. This is faster and has less noise. The corners are saved as fractions from 0 to 1, so they also fit the big photo. Steps 4 to 6 use the big photo, so the text stays sharp.

### Two limits in Canny
A brightness change above 120 is a strong edge. A change between 40 and 120 counts only if it touches a strong edge. This keeps weak parts of the paper's border and drops most of the noise.

### The perspective step
A 3 × 3 matrix describes how each point moves. It has 8 unknown numbers. Each corner gives 2 equations (one for x, one for y), so 4 corners give exactly the 8 equations we need.

### The shadow step, with numbers
Paper has brightness 240 in good light and 120 in a shadow. Text has 40 in good light and 20 in the same shadow.

| | Good light | Shadow |
|---|---|---|
| Paper ÷ paper | 240 ÷ 240 = 1 (white) | 120 ÷ 120 = 1 (white) |
| Text ÷ paper | 40 ÷ 240 = 0.17 (dark) | 20 ÷ 120 = 0.17 (dark) |

After the division, both sides are the same. To know the brightness of the empty paper, `dilate` replaces each dot with its brightest neighbor. Thin dark letters disappear, and only paper and shadow stay.

### Choosing a size
The user can keep the whole paper (free size) or choose A4, 1:1, 4:3, 16:9 or 9:16. The app then puts a frame of this shape on the paper, and only the part inside the frame is kept. The page is cut, not stretched, so the letters keep their shape.

The frame is a rectangle on the flat page. The same kind of 3 × 3 matrix as in step 4 shows where this rectangle is in the tilted photo. The four corners of the frame then go through steps 4 to 6.

## 3. The program

```
Browser (static/)  --photo-->  app.py  -->  scanner.py  -->  OpenCV
                  <--pictures--
```

- The page sends the photo to `/api/find`, which answers with the four corners and the pictures of steps 1 to 3.
- The page then sends the photo, the corners and the chosen size to `/api/scan`, which answers with steps 4 to 6, a PNG and a PDF. This happens again after every correction.
- The server saves nothing.
- It accepts JPG, PNG and HEIC (iPhone). It also turns photos that a phone saved sideways.
- Wrong files, impossible corners and files above 30 MB get a clear message.

**Tools:** Python, OpenCV, NumPy, Flask, Pillow, and plain HTML, CSS and JavaScript.

## 4. Results

`samples/measure.py` draws photos of a paper with a random position, angle, table, shadow and noise. The computer draws them, so the true corners are known. A result is correct if every corner is closer to its true place than 1% of the photo's diagonal.

| Table | Correct | Wrong shape | Not found |
|---|---|---|---|
| Dark | 200 of 200 | 0 | 0 |
| Medium | 199 of 200 | 1 | 0 |
| Very bright, almost white | 44 of 200 | 28 | 128 |

The app works well when the table is darker than the paper. On a white table there is almost no brightness change at the border, so there is no edge to find. The user can then drag the corners.

**Important:** these photos are drawn, not real. They show how the method behaves, but they do not prove the same score for real photos.

There are also 35 automatic tests. They check every step, every size, all file types, sideways photos and wrong input.

### An idea that did not work
The first version had a second method for bright tables: split the photo into bright and dark parts with Otsu's threshold. In a test with 60 bright-table photos it found no extra correct paper and gave 13 wrong answers. The shadow was often stronger than the difference between paper and table. The method was removed. "Not found" is better than a wrong answer.

## 5. Limits

- White paper on a white table is often not found.
- The paper must be flat. A curved book page stays curved.
- All four corners should be in the photo.
- Pale colors and light pencil can disappear in black and white. Gray or color is better for them.
- The app does not read the text. It only makes the picture clean.

## 6. Next steps

- Measure with real photos.
- Use color as well as brightness to find the paper.
- Read the text (OCR), so that the PDF can be searched.

## 7. Use of AI

AI use is allowed in this course. The author chose the project from three ideas that the AI assistant suggested. Claude (Anthropic) wrote the code, the tests, the example photos, this report and the slides. The measurements above come from running the program.

## 8. Sources

- OpenCV documentation: <https://docs.opencv.org>
- J. Canny, "A Computational Approach to Edge Detection", IEEE Transactions on Pattern Analysis and Machine Intelligence, 1986
