"""
plottr/apps/autoplot.py : tools for simple automatic plotting.
"""

import argparse
import logging
import os
import time
from typing import TYPE_CHECKING, Any

from .. import (
    Flowchart,
    QAction,
    QtCore,
    QtGui,
    QtWidgets,
    Signal,
    Slot,
    enableEventLoopGarbageCollection,
)
from ..data.datadict import DataDictBase
from ..data.datadict_storage import DDH5Loader
from ..data.qcodes_dataset import QCodesDSLoader
from ..gui import PlotWindow
from ..gui.widgets import MonitorIntervalInput
from ..node.data_selector import DataSelector
from ..node.dim_reducer import XYSelector
from ..node.filter.correct_offset import SubtractAverage
from ..node.grid import DataGridder, GridOption
from ..node.histogram import Histogrammer
from ..node.node import Node
from ..node.scaleunits import ScaleUnits
from ..node.tools import linearFlowchart
from ..plot import PlotNode, PlotWidget, makeFlowchartWithPlot
from ..plot.mpl.autoplot import AutoPlot as MPLAutoPlot
from ..plot.pyqtgraph.autoplot import AutoPlot as PGAutoPlot
from ..utils.misc import unwrap_optional

if TYPE_CHECKING:
    from qcodes.dataset import DataSetProtocol

__author__ = 'Wolfgang Pfaff'
__license__ = 'MIT'


# TODO: * separate logging window

LOGGER = logging.getLogger('plottr.apps.autoplot')


def _no_data_message(ds: 'DataSetProtocol') -> str:
    """Build a user-facing message explaining why a dataset has no data.

    Uses dataset state (running/pristine) and export_info to provide
    a specific, actionable message.
    """
    run_id = getattr(ds, 'run_id', '?')
    guid = getattr(ds, 'guid', '')
    header = f"No data available for run {run_id}"
    if guid:
        header += f" (GUID: {guid})"

    # Check if the dataset is still being filled
    if getattr(ds, 'running', False):
        return f"{header} — dataset has started but does not contain data yet."

    # Check for missing exported data files
    missing_files: list[str] = []
    try:
        ei = ds.export_info
        if ei is not None and hasattr(ei, 'export_paths'):
            for path in ei.export_paths.values():
                if not os.path.exists(path):
                    missing_files.append(path)
    except Exception:
        LOGGER.debug("Could not inspect dataset export paths", exc_info=True)

    if missing_files:
        return f"{header} — data file(s) not found: " + ", ".join(missing_files)

    return f"{header} — the dataset does not seem to have data to plot."


def autoplot(inputData: None | DataDictBase = None,
             plotWidgetClass: type[PlotWidget] | None = None) \
        -> tuple[Flowchart, 'AutoPlotMainWindow']:
    """
    Sets up a simple flowchart consisting of a data selector, gridder,
    an xy-axes selector, and creates a GUI together with an autoplot
    widget.

    :returns: the flowchart object and the dialog widget
    """

    nodes: list[tuple[str, type[Node]]] = [
        ('Data selection', DataSelector),
        ('Grid', DataGridder),
        ('Dimension assignment', XYSelector),
    ]

    widgetOptions = {
        "Data selection": {'visible': True,
                               'dockArea': QtCore.Qt.DockWidgetArea.TopDockWidgetArea},
        "Dimension assignment": {'visible': True,
                                     'dockArea': QtCore.Qt.DockWidgetArea.TopDockWidgetArea},
    }

    fc = makeFlowchartWithPlot(nodes)
    win = AutoPlotMainWindow(fc, widgetOptions=widgetOptions,
                             plotWidgetClass=plotWidgetClass)
    win.show()

    if inputData is not None:
        win.setInput(data=inputData)

    return fc, win


class UpdateToolBar(QtWidgets.QToolBar):
    """
    A very simple toolbar to enable monitoring or triggering based on a timer.
    Contains a timer whose interval can be set.
    The toolbar will then emit a signal each interval.
    """

    #: Signal emitted after each trigger interval
    trigger = Signal()

    def __init__(self, name: str, parent: QtWidgets.QWidget | None = None):
        super().__init__(name, parent)

        self.monitorInput = MonitorIntervalInput()
        self.monitorInput.spin.setMaximum(1000)
        self.monitorInput.setToolTip('Set to 0 for disabling triggering')
        self.monitorInput.intervalChanged.connect(self.setMonitorInterval)
        self.addWidget(self.monitorInput)

        self.monitor = QtCore.QTimer()
        self.monitor.timeout.connect(self.monitorTriggered)

    @Slot()
    def monitorTriggered(self) -> None:
        """
        Is called whenever the monitor timer triggers, and emit the
        :attr:`trigger` Signal.
        """
        LOGGER.debug('Emit trigger')
        self.trigger.emit()

    @Slot(float)
    def setMonitorInterval(self, val: float) -> None:
        """
        Start a background timer that is triggered every `val' seconds.

        :param val: trigger interval in seconds
        """
        self.monitor.stop()
        if val > 0:
            self.monitor.start(int(val * 1000))

        self.monitorInput.spin.setValue(val)

    @Slot()
    def stop(self) -> None:
        """
        Stop the timer.
        """
        self.monitor.stop()


class AutoPlotMainWindow(PlotWindow):

    def __init__(self, fc: Flowchart,
                 parent: QtWidgets.QMainWindow | None = None,
                 monitor: bool = False,
                 monitorInterval: float | None = None,
                 loaderName: str | None = None,
                 plotWidgetClass: type[PlotWidget] | None = None,
                 **kwargs: Any):

        super().__init__(parent, fc=fc, plotWidgetClass=plotWidgetClass,
                         **kwargs)

        self.fc = fc
        self.loaderNode: Node | None = None
        if loaderName is not None:
            self.loaderNode = fc.nodes()[loaderName]

        # a flag we use to set reasonable defaults when the first data
        # is processed
        self._initialized = False

        # Warning/info banner shown above the plot area (e.g. missing data)
        self._warningBanner: QtWidgets.QLabel | None = None
        self._warningWrapper: QtWidgets.QWidget | None = None

        windowTitle = "Plottr | Autoplot"
        self.setWindowTitle(windowTitle)

        # status bar
        self.status = QtWidgets.QStatusBar()
        self.setStatusBar(self.status)

        # menu bar
        self.menu = self.menuBar()
        self.fileMenu = self.menu.addMenu('&Data')

        if self.loaderNode is not None:
            refreshAction = QAction('&Refresh', self)
            refreshAction.setShortcut('R')
            refreshAction.triggered.connect(self.refreshData)
            self.fileMenu.addAction(refreshAction)

        # add monitor if needed
        if monitor:
            self.monitorToolBar: UpdateToolBar | None = UpdateToolBar('Monitor data')
            self.addToolBar(self.monitorToolBar)
            self.monitorToolBar.trigger.connect(self.refreshData)
            if monitorInterval is not None:
                self.setMonitorInterval(monitorInterval)
        else:
            self.monitorToolBar = None

        # set some sane defaults any time the data is significantly altered.
        if self.loaderNode is not None:
            self.loaderNode.dataFieldsChanged.connect(self.onChangedLoaderData)

    def setMonitorInterval(self, val: float) -> None:
        if self.monitorToolBar is not None:
            self.monitorToolBar.setMonitorInterval(val)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """
        When closing the inspectr window, do some house keeping:
        * stop the monitor, if running
        """
        if self.monitorToolBar is not None:
            self.monitorToolBar.stop()
        return super().closeEvent(event)

    def showTime(self) -> None:
        """
        Displays current time and DS info in the status bar.
        """
        tstamp = time.strftime("%Y-%m-%d %H:%M:%S")
        self.status.showMessage(f"loaded: {tstamp}")

    @Slot()
    def onChangedLoaderData(self) -> None:
        assert self.loaderNode is not None
        data = self.loaderNode.outputValues()['dataOut']
        if data is not None:
            self.setDefaults(self.loaderNode.outputValues()['dataOut'])

    def showWarningBanner(self, msg: str) -> None:
        """Show a prominent warning banner at the top of the window.

        The banner is displayed above the plot area with selectable text.
        Call :meth:`removeWarningBanner` to dismiss it.
        """
        self.removeWarningBanner()
        self.statusBar().showMessage(msg)
        banner = QtWidgets.QLabel(msg)
        banner.setWordWrap(True)
        banner.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
            | QtCore.Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        banner.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.IBeamCursor))
        banner.setStyleSheet(
            "background-color: #fff3cd; color: #856404;"
            "border: 1px solid #ffc107; border-radius: 4px;"
            "padding: 8px; font-size: 11pt;"
        )
        wrapper = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(banner)
        layout.addWidget(self.plot)
        self.setCentralWidget(wrapper)
        self._warningBanner = banner
        self._warningWrapper = wrapper

    def removeWarningBanner(self) -> None:
        """Remove the warning banner, restoring the plot as central widget."""
        if self._warningBanner is not None:
            self._warningBanner.deleteLater()
            self._warningBanner = None
            self.setCentralWidget(self.plot)
            self._warningWrapper = None
            self.statusBar().clearMessage()

    @Slot()
    def refreshData(self) -> None:
        """
        Refresh the dataset by calling `update' on the dataset loader node.
        """
        if self.loaderNode is not None:

            self.loaderNode.update()
            self.showTime()

            if not self._initialized and self.loaderNode.nLoadedRecords > 0:
                self.onChangedLoaderData()
                self._initialized = True

    def setInput(self, data: DataDictBase, resetDefaults: bool = True) -> None:
        """
        Set input to the flowchart. Can only be used when no loader node is
        defined.
        """
        if self.loaderNode is not None:
            LOGGER.warning("A loader node is defined. Use that for inserting data.")
        else:
            self.fc.setInput(dataIn=data)
            if resetDefaults or not self._initialized:
                self.setDefaults(data)
                self._initialized = True

    def setDefaults(self, data: DataDictBase) -> None:
        """
        try to set some reasonable defaults so there's a plot right away.
        """
        selected = data.dependents()
        if len(selected) > 0:
            selected = selected[:1]

        axes = data.axes(selected)
        drs = {}
        if len(axes) >= 2:
            drs = {axes[-1]: 'x-axis', axes[-2]: 'y-axis'}
        if len(axes) == 1:
            drs = {axes[0]: 'x-axis'}

        try:
            self.fc.nodes()['Data selection'].selectedData = selected
            self.fc.nodes()['Grid'].grid = GridOption.guessShape, {}
            self.fc.nodes()['Dimension assignment'].dimensionRoles = drs
        # FIXME: this is maybe a bit excessive, but trying to set all the defaults
        #   like this can result in many types of errors.
        #   a better approach would be to inspect the data better and make sure
        #   we can set defaults reliably.
        except Exception:
            LOGGER.warning("Could not apply automatic plot defaults", exc_info=True)
        unwrap_optional(self.plotWidget).update()


class QCAutoPlotMainWindow(AutoPlotMainWindow):
    """
    Main Window for autoplotting a qcodes dataset.

    Comes with menu options for refreshing the loaded dataset,
    and a toolbar for enabling live-monitoring/refreshing the loaded
    dataset.
    """

    def __init__(self, fc: Flowchart,
                 parent: QtWidgets.QMainWindow | None = None,
                 pathAndId: tuple[str, int] | None = None, **kw: Any):

        super().__init__(fc, parent, **kw)

        windowTitle = "Plottr | QCoDeS autoplot"
        if pathAndId is not None:
            path = os.path.abspath(pathAndId[0])
            windowTitle += f" | {os.path.split(path)[1]} [{pathAndId[1]}]"
            pathAndId = path, pathAndId[1]
        self.setWindowTitle(windowTitle)

        if pathAndId is not None and self.loaderNode is not None:
            self.loaderNode.pathAndId = pathAndId

        if self.loaderNode is not None and self.loaderNode.nLoadedRecords > 0:
            self.setDefaults(self.loaderNode.outputValues()['dataOut'])
            self._initialized = True
        elif self.loaderNode is not None and pathAndId is not None:
            ds = getattr(self.loaderNode, '_dataset', None)
            if ds is not None and not ds.number_of_results:
                self.showWarningBanner(_no_data_message(ds))

    def setDefaults(self, data: DataDictBase) -> None:
        super().setDefaults(data)
        # qcodes datasets carry their shape in the metadata; when available,
        # grid the data using that shape instead of guessing it.
        if data.has_meta('qcodes_shape') and data.meta_val('qcodes_shape') is not None:
            self.fc.nodes()['Grid'].grid = GridOption.metadataShape, {}

    def refreshData(self) -> None:
        super().refreshData()
        if (self._warningBanner is not None
                and self.loaderNode is not None
                and self.loaderNode.nLoadedRecords > 0):
            self.removeWarningBanner()



def autoplotQcodesDataset(log: bool = False,
                          pathAndId: tuple[str, int] | None = None,
                          plotWidgetClass: type[PlotWidget] | None = None) \
        -> tuple[Flowchart, QCAutoPlotMainWindow]:
    """
    Sets up a simple flowchart consisting of a data selector,
    an xy-axes selector, and creates a GUI together with an autoplot
    widget.

    returns the flowchart object and the mainwindow widget
    """

    fc = linearFlowchart(
        ('Data loader', QCodesDSLoader),
        ('Data selection', DataSelector),
        ('Grid', DataGridder),
        ('Dimension assignment', XYSelector),
        ('Subtract average', SubtractAverage),
        ('Scale units', ScaleUnits),
        ('plot', PlotNode)
    )

    widgetOptions = {
        "Data selection": {'visible': True,
                               'dockArea': QtCore.Qt.DockWidgetArea.TopDockWidgetArea},
        "Dimension assignment": {'visible': True,
                                     'dockArea': QtCore.Qt.DockWidgetArea.TopDockWidgetArea},
    }

    win = QCAutoPlotMainWindow(fc, pathAndId=pathAndId,
                               widgetOptions=widgetOptions,
                               monitor=True,
                               loaderName='Data loader',
                               plotWidgetClass=plotWidgetClass)
    win.show()

    return fc, win


def autoplotDDH5(filepath: str = '',
                 groupname: str = 'data',
                 plotWidgetClass: type[PlotWidget] | None = None) \
        -> tuple[Flowchart, AutoPlotMainWindow]:

    fc = linearFlowchart(
        ('Data loader', DDH5Loader),
        ('Data selection', DataSelector),
        ('Grid', DataGridder),
        ('Histogram', Histogrammer),
        ('Dimension assignment', XYSelector),
        ('plot', PlotNode)
    )

    widgetOptions = {
        "Data selection": {'visible': True,
                               'dockArea': QtCore.Qt.DockWidgetArea.TopDockWidgetArea},
        "Histogram": {'visible': False,
                          'dockArea': QtCore.Qt.DockWidgetArea.TopDockWidgetArea},
        "Dimension assignment": {'visible': True,
                                     'dockArea': QtCore.Qt.DockWidgetArea.TopDockWidgetArea},
    }

    win = AutoPlotMainWindow(fc, loaderName='Data loader',
                             widgetOptions=widgetOptions,
                             monitor=True,
                             monitorInterval=0.0,
                             plotWidgetClass=plotWidgetClass)
    win.show()

    fc.nodes()['Data loader'].filepath = filepath
    fc.nodes()['Data loader'].groupname = groupname
    win.refreshData()

    return fc, win


def autoplotDDH5App(*args: Any) -> tuple[Flowchart, AutoPlotMainWindow]:
    filepath = args[0][0]
    groupname = args[0][1]
    if len(args[0]) > 2 and args[0][2] == "matplotlib":
        return autoplotDDH5(filepath, groupname, MPLAutoPlot)
    elif len(args[0]) > 2 and args[0][2] == "pyqtgraph":
        return autoplotDDH5(filepath, groupname, PGAutoPlot)
    else:
        return autoplotDDH5(filepath, groupname)  # use default backend


def main(f: str, g: str) -> int:
    app = QtWidgets.QApplication([])
    enableEventLoopGarbageCollection(app)
    _fc, _win = autoplotDDH5(f, g)

    return app.exec()


def script() -> None:
    parser = argparse.ArgumentParser(
        description='plottr autoplot .dd.h5 files.'
    )
    parser.add_argument('--filepath', help='path to .dd.h5 file',
                        default='')
    parser.add_argument('--groupname', help='group in the hdf5 file',
                        default='data')
    args = parser.parse_args()

    main(args.filepath, args.groupname)
