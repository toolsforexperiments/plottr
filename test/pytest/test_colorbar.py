import numpy as np
import pytest

from plottr.plot.pyqtgraph.plots import PlotWithColorbar


@pytest.mark.parametrize("method", ["setImage", "setScatter2d"])
@pytest.mark.parametrize("start, stop", [(0.0, 1.0), (1e-12, -1e-12), (0.0, 0.0), (7.0, 7.0)])
def test_colorbar_resolution(qtbot, method, start, stop):
    plot = PlotWithColorbar()
    qtbot.addWidget(plot)
    x, y = np.indices((2, 2))
    z = np.linspace(start, stop, 4).reshape(2, 2)
    getattr(plot, method)(x, y, z)
    bar = plot.colorbar
    assert bar.levels() == (z.min(), z.max())
    assert bar.rounding > 0

    # Drag the upper handle down until PyQtGraph clamps the span.
    bar.region.setRegion((63, 127))
    low, high = bar.levels()
    assert np.isfinite([low, high]).all()
    assert high > low
    if start != stop:
        assert high - low < abs(stop - start) * 1e-3
    if method == "setImage":
        np.testing.assert_array_equal(plot.img.getLevels(), bar.levels())


@pytest.mark.parametrize("method", ["setImage", "setScatter2d"])
@pytest.mark.parametrize("low, high", [
    (2**53, 2**53 + 1),
    (-(2**63), 2**63 - 1),
    (2**63 - 2, 2**63 - 1),
    (7, 7),
])
def test_integer_colorbar_levels(qtbot, method, low, high):
    plot = PlotWithColorbar()
    qtbot.addWidget(plot)
    x, y = np.indices((2, 2))
    z = np.array([[high, low], [low, high]], dtype=np.int64)
    with np.errstate(over="raise"):
        getattr(plot, method)(x, y, z)
        levels = plot.colorbar.levels()
        assert tuple(map(int, levels)) == (low, high)
        assert 0 < plot.colorbar.rounding < np.inf
        if method == "setScatter2d":
            expected = [1, 0, 0, 1] if high > low else [0.5] * 4
            np.testing.assert_array_equal(plot._normalizeColors(z.ravel(), levels), expected)
