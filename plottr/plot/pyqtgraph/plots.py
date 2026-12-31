"""Convenience tools for generating ``pyqtgraph`` plots that can
be used in plottr's automatic plotting framework."""
import logging
import math

import numpy as np
import pyqtgraph as pg

from plottr import QtCore, QtWidgets, config_entry

__all__ = ['Plot', 'PlotBase']


class PlotBase(QtWidgets.QWidget):
    """A simple convenience widget class as container for ``pyqtgraph`` plots.

    The widget contains a layout that contains a ``GraphicsLayoutWidget``.
    This is handy because a plot may contain multiple elements (like an image
    and a colorbar).

    This base class should be inherited to use.
    """

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)

        #: central layout of the widget. only contains a graphics layout.
        layout = QtWidgets.QHBoxLayout(self)
        #: ``pyqtgraph`` graphics layout
        self.graphicsLayout = pg.GraphicsLayoutWidget(self)

        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setLayout(layout)
        layout.addWidget(self.graphicsLayout)

        #: ``pyqtgraph`` plot item
        self.plot: pg.PlotItem = self.graphicsLayout.addPlot()
        self.setMinimumSize(40, 40)

    def clearPlot(self) -> None:
        """Clear all plot contents (but do not delete plot elements, like axis
        spines, insets, etc).

        To be implemented by inheriting classes."""
        raise NotImplementedError


class Plot(PlotBase):
    """A simple plot with a single ``PlotItem``."""

    def __init__(self, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        legend = self.plot.addLegend(offset=(5, 5), pen='#999',
                                     brush=(255, 255, 255, 150))
        legend.layout.setContentsMargins(0, 0, 0, 0)
        self.plot.showGrid(True, True)

    def clearPlot(self) -> None:
        """Clear the plot item."""
        self.plot.clear()


class PlotWithColorbar(PlotBase):
    """Plot containing a plot item and a colorbar item.

    Plot is suited for either an image plot (:meth:`.setImage`) or a color
    scatter plot (:meth:`.setScatter2D`).
    The color scale is displayed in an interactive colorbar.
    """
    #: colorbar
    colorbar: pg.ColorBarItem

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)

        cmap_name = config_entry('main', 'pyqtgraph', 'default_colormap')
        try:
            cmap = pg.colormap.get(cmap_name)
        except Exception:
            logging.getLogger(__name__).warning(
                "Could not load colormap %r; using CET-L1", cmap_name, exc_info=True
            )
            cmap = pg.colormap.get('CET-L1')

        self.colorbar: pg.ColorBarItem = pg.ColorBarItem(interactive=True, values=(0, 1),
                                                         colorMap=cmap, width=15)
        self.graphicsLayout.addItem(self.colorbar)

        self.img: pg.ImageItem | None = None
        self.scatter: pg.ScatterPlotItem | None = None
        self.scatterZVals: np.ndarray | None = None

        # Recolor scatter points when the user changes the colorbar levels.
        # This is a no-op while no scatter plot is shown, so the slot can stay
        # connected for the lifetime of the widget.
        self.colorbar.sigLevelsChanged.connect(self._colorScatterPoints)

    def clearPlot(self) -> None:
        """Clear the content of the plot."""
        self.img = None
        self.scatter = None
        self.scatterZVals = None
        self.plot.clear()

    def _set_colorbar_levels(self, z: np.ndarray) -> None:
        # Python integers preserve adjacent values above 2**53 and allow
        # the span to exceed the signed range of the array dtype.
        low, high = z.min().item(), z.max().item()
        # PyQtGraph also uses rounding as the minimum interactive span.
        # Allow fine adjustments without stepping below float precision.
        magnitude = max(abs(low), abs(high))
        self.colorbar.rounding = max((high - low) * 1e-6, math.ulp(magnitude or 1.0))
        self.colorbar.setLevels((low, high))

    def setImage(self, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> None:
        """Set data to be plotted as image.

        Clears the plot before creating a new image item that gets placed in the
        plot and linked to the colorscale.

        :param x: x coordinates (as 2D meshgrid)
        :param y: y coordinates (as 2D meshgrid)
        :param z: data values (as 2D meshgrid)
        :return: None
        """
        self.clearPlot()

        self.img = pg.ImageItem()
        self.plot.addItem(self.img)
        # pyqtgraph's ImageItem uses col-major ordering by default, i.e.
        # ``image[i, j]`` maps the first array axis to the horizontal (x)
        # display axis and the second array axis to the vertical (y) axis.
        # The meshgrid reaches us with x varying along the first axis and y
        # along the second (XYSelector reorders axes accordingly), so the data
        # can be handed over without transposing. Flip along an axis whose
        # coordinate is decreasing so the image aligns with the always-
        # increasing rectangle set below -- this mirrors the matplotlib backend.
        img_z = z
        if x.shape[0] > 1 and not x[0, 0] < x[1, 0]:
            img_z = img_z[::-1, :]
        if y.shape[1] > 1 and not y[0, 0] < y[0, 1]:
            img_z = img_z[:, ::-1]
        self.img.setImage(img_z)
        self.img.setRect(QtCore.QRectF(x.min(), y.min(), x.max() - x.min(), y.max() - y.min()))

        self.colorbar.setImageItem(self.img)
        self._set_colorbar_levels(z)

    def setScatter2d(self, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> None:
        """Set data to be plotted as image.

        Clears the plot before creating a new scatter item (based on flattened
        input data) that gets placed in the plot and linked to the colorscale.

        :param x: x coordinates
        :param y: y coordinates
        :param z: data values
        :return: None
        """
        self.clearPlot()

        self.scatter = pg.ScatterPlotItem()
        self.scatter.setData(x=x.flatten(), y=y.flatten(), symbol='o', size=8)
        self.plot.addItem(self.scatter)
        self.scatterZVals = z.flatten()

        self._set_colorbar_levels(z)
        self._colorScatterPoints(self.colorbar)

    # TODO: this seems crazy slow.
    def _colorScatterPoints(self, cbar: pg.ColorBarItem) -> None:
        if self.scatter is not None and self.scatterZVals is not None:
            z_norm = self._normalizeColors(self.scatterZVals, cbar.levels())
            colors = self.colorbar.colorMap().mapToQColor(z_norm)
            self.scatter.setBrush(colors)

    def _normalizeColors(self, z: np.ndarray, levels: tuple[float, float]) -> np.ndarray:
        scale = levels[1] - levels[0]
        if scale > 0:
            # A full signed range can overflow during array subtraction.
            if np.issubdtype(z.dtype, np.signedinteger) and scale > np.iinfo(z.dtype).max:
                z = z.astype(float)
            return (z - levels[0]) / scale
        else:
            return np.ones(z.size) * 0.5
