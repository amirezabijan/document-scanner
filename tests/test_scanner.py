"""Tests of the image processing. The test photos are drawn by the computer, so the right answer is known."""

import cv2
import numpy as np
import pytest

import scanner
from samples.make_samples import draw_page, draw_table, make_photo

SQUARE = [[0, 0], [1, 0], [1, 1], [0, 1]]


def test_finds_the_corners_of_a_paper_with_a_shadow():
    photo, truth = make_photo(np.random.default_rng(8), shadow=0.6)
    answer = scanner.find_paper(photo)
    assert answer["found"]
    assert np.abs(answer["corners"] - truth).max() < 0.01


def test_an_empty_table_is_not_a_paper():
    table = np.uint8(draw_table(np.random.default_rng(1), (900, 1200), (60, 85, 120)))
    answer = scanner.find_paper(table)
    assert not answer["found"]
    scanner.check_corners(answer["corners"])  # the start frame can still be used for a scan


def test_corners_are_sorted_clockwise_from_the_top_left():
    mixed = [[90, 80], [10, 12], [95, 10], [8, 85]]
    assert scanner.order_corners(mixed).tolist() == [[10, 12], [95, 10], [90, 80], [8, 85]]


def test_a_shape_with_a_very_sharp_corner_is_not_a_paper():
    assert scanner.looks_like_paper(np.float32([[0, 0], [100, 5], [95, 140], [5, 135]]))
    assert not scanner.looks_like_paper(np.float32([[0, 0], [100, 0], [30, 20], [0, 100]]))


def test_flatten_gives_back_the_original_page():
    photo, truth = make_photo(np.random.default_rng(4), shadow=0, noise=0)
    flat = scanner.flatten(photo, truth)
    page = cv2.resize(draw_page(), (flat.shape[1], flat.shape[0]), interpolation=cv2.INTER_AREA)
    assert np.abs(flat.astype(int) - page).mean() < 6  # of 255


def test_even_light_removes_a_shadow_and_keeps_the_letters():
    page = np.full((800, 600, 3), 240, np.uint8)
    cv2.putText(page, "Hello", (80, 400), cv2.FONT_HERSHEY_SIMPLEX, 4, (30, 30, 30), 6)
    shadow = np.linspace(1, 0.4, 600)[None, :, None]
    even = scanner.even_light(np.uint8(page * shadow))
    assert even[:200].min() > 235, "empty paper is white everywhere, also in the shadow"
    assert even.min() < 60, "letters are still dark"


def test_black_and_white_has_only_two_values_and_keeps_text():
    photo, truth = make_photo(np.random.default_rng(8), shadow=0.6)
    result = scanner.scan(photo, truth, "bw")["result"]
    assert set(np.unique(result)) == {0, 255}
    assert 0.02 < (result == 0).mean() < 0.15, "some ink, but no big black areas"
    _, _, stats, _ = cv2.connectedComponentsWithStats(255 - result)
    assert (stats[1:, cv2.CC_STAT_AREA] <= 4).sum() < 60, "almost no loose dots"


@pytest.mark.parametrize("corners", [
    SQUARE[:3],
    [[0, 0], [1.2, 0], [1, 1], [0, 1]],
    [[0, 0], [1, 1], [1, 0], [0, 1]],
    SQUARE[::-1],
    [[0.5, 0.5]] * 4,
    [[float("nan"), 0], [1, 0], [1, 1], [0, 1]],
])
def test_impossible_corners_are_refused(corners):
    with pytest.raises(ValueError):
        scanner.check_corners(corners)


def test_turning_the_corner_list_turns_the_page():
    photo, _ = make_photo(np.random.default_rng(4), size=(600, 800), noise=0)
    normal = scanner.flatten(photo, SQUARE)
    turned = scanner.flatten(photo, SQUARE[-1:] + SQUARE[:-1])
    assert np.abs(cv2.rotate(normal, cv2.ROTATE_90_CLOCKWISE).astype(int) - turned).mean() < 6


@pytest.mark.parametrize("ratio", [1, 4 / 3, 16 / 9, 9 / 16, 2 ** -0.5])
def test_a_chosen_size_gives_exactly_this_shape(ratio):
    photo, truth = make_photo(np.random.default_rng(4))
    height, width = scanner.scan(photo, truth, "bw", ratio)["result"].shape
    assert abs(width - height * ratio) <= 2


@pytest.mark.parametrize("ratio", [0, -1, 0.01, 100, float("nan"), float("inf")])
def test_impossible_sizes_are_refused(ratio):
    photo, truth = make_photo(np.random.default_rng(4), size=(300, 400))
    with pytest.raises(ValueError):
        scanner.scan(photo, truth, "bw", ratio)
