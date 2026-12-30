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
