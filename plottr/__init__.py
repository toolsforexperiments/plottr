import gc
import logging
import os
import signal
import sys
from importlib.abc import Loader
from importlib.util import find_spec, module_from_spec, spec_from_file_location
from typing import TYPE_CHECKING, Any

_QT_BINDINGS = {"pyside6": "PySide6", "pyqt6": "PyQt6"}
# The order in which pyqtgraph and matplotlib look for an already imported
# binding.
_IMPORTED_BINDING_ORDER = ("PyQt6", "PySide6")


def _select_qt_binding() -> str:
    """Pick the Qt binding plottr uses at runtime: PySide6 or PyQt6.

    plottr installs neither by default (use the ``pyside6`` or ``pyqt6``
    extra). plottr, pyqtgraph and matplotlib must all use the same binding,
    so it is chosen as follows:

    1. if pyqtgraph is already imported, the binding it uses (an error if
       that is a Qt5 binding);
    2. otherwise a binding that is already imported, so that plottr's
       widgets live in the same Qt as the host application's. If both are
       imported, PyQt6 is preferred, as pyqtgraph and matplotlib do;
    3. otherwise the one named by the ``QT_API`` environment variable
       (``pyside6`` or ``pyqt6``);
    4. otherwise the first one installed, in the order PySide6, PyQt6.

    An imported Qt5 binding is otherwise ignored: pyqtgraph and matplotlib
    prefer the Qt6 binding plottr imports before them.
    """
    pyqtgraph_qt = sys.modules.get("pyqtgraph.Qt")
    if pyqtgraph_qt is not None:
        pyqtgraph_binding = getattr(pyqtgraph_qt, "QT_LIB", None)
        if (isinstance(pyqtgraph_binding, str)
                and pyqtgraph_binding in _QT_BINDINGS.values()):
            return pyqtgraph_binding
        raise ImportError(
            f"plottr requires Qt6 (PySide6 or PyQt6), but pyqtgraph was "
            f"already imported with {pyqtgraph_binding}. Import plottr before "
            f"pyqtgraph, or make sure pyqtgraph uses PySide6 or PyQt6 (it "
            f"follows an already imported binding, or PYQTGRAPH_QT_LIB)."
        )
    for binding in _IMPORTED_BINDING_ORDER:
        if f"{binding}.QtCore" in sys.modules:
            return binding
    requested = os.environ.get("QT_API", "").lower()
    if requested in _QT_BINDINGS:
        return _QT_BINDINGS[requested]
    for binding in _QT_BINDINGS.values():
        if find_spec(binding) is not None:
            return binding
    raise ImportError(
        "plottr requires a Qt binding, PySide6 or PyQt6, but neither is "
        "installed. Install one with `pip install plottr[pyside6]` or "
        "`pip install plottr[pyqt6]`."
    )


# mypy always takes the PySide6 branch: plottr is type-checked against
# PySide6 only, and code must stick to the API both bindings share
# (e.g. fully qualified enums). The PyQt6 branch is covered by CI tests.
if TYPE_CHECKING or _select_qt_binding() == "PySide6":
    from PySide6 import QtCore, QtGui, QtWidgets
    Signal = QtCore.Signal
    Slot = QtCore.Slot
    SignalInstance = QtCore.SignalInstance
    API_NAME = "PySide6"
else:
    from PyQt6 import QtCore, QtGui, QtWidgets
    Signal = QtCore.pyqtSignal
    Slot = QtCore.pyqtSlot
    SignalInstance = QtCore.pyqtBoundSignal
    API_NAME = "PyQt6"

QAction = QtGui.QAction
QActionGroup = QtGui.QActionGroup
PYSIDE6 = API_NAME == "PySide6"
PYQT6 = API_NAME == "PyQt6"

from pyqtgraph.flowchart import Flowchart as pgFlowchart
from pyqtgraph.flowchart import Node as pgNode
from pyqtgraph.util.garbage_collector import GarbageCollector

Flowchart = pgFlowchart
NodeBase = pgNode

from ._version import __version__

logger = logging.getLogger(__name__)
logger.info(f"Imported plottr version: {__version__}")


plottrPath = os.path.split(os.path.abspath(__file__))[0]


def qtsleep(delay_sec: float) -> None:
    """sleep function that allows QT event processing in the background."""
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(delay_sec * 1000), loop.quit)
    loop.exec()


def qtapp() -> QtWidgets.QApplication:
    """make a QT application that can be interrupted by Ctrl+C in the terminal."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = QtWidgets.QApplication(sys.argv)
    return app


_garbageCollector: GarbageCollector | None = None


def enableEventLoopGarbageCollection(app: QtCore.QCoreApplication,
                                     interval_sec: float = 1.0) -> None:
    """Run Python's cyclic garbage collector only from the Qt event loop.

    Flowcharts, nodes and their pyqtgraph/Qt objects form reference cycles,
    so once discarded (e.g., a closed plot window) they are only freed by
    Python's cyclic garbage collector. By default that collector runs
    whenever an allocation happens to cross its threshold -- including
    while Qt is in the middle of constructing other graphics items, or in a
    worker thread. Destroying Qt objects at such points can segfault the
    process.

    This disables automatic collection and instead collects periodically
    from a timer in the GUI thread's event loop (via pyqtgraph's
    ``GarbageCollector``, see
    https://github.com/pyqtgraph/pyqtgraph/blob/pyqtgraph-0.14.0/pyqtgraph/util/garbage_collector.py),
    plus once more when the application is about to quit, so that no Qt
    objects are left for interpreter shutdown.

    Call this once, after creating the ``QApplication``, in applications that
    own the process (plottr's own apps do). Because it changes the garbage
    collector for the whole interpreter, plottr does not do this
    automatically when its widgets are embedded in other applications.
    """
    global _garbageCollector
    if _garbageCollector is not None:
        return
    _garbageCollector = GarbageCollector(interval=interval_sec)
    app.aboutToQuit.connect(_collectGarbage)


def _collectGarbage() -> None:
    gc.collect()


def configPaths() -> tuple[str, str, str]:
    """Get the folders where plottr looks for config files.

    :return: List of absolute paths, in order of priority:
        (1) current working directory
        (2) ~/.plottr
        (3) config directory in the package.
    """
    builtIn = os.path.join(plottrPath, 'config')
    user = os.path.join(os.path.expanduser("~"), '.plottr')
    cwd = os.getcwd()
    return cwd, user, builtIn


def configFiles(fileName: str) -> list[str]:
    """Get available config files with the given file name.

    :param fileName: file name, without path
    :return: List of found config files with the provided name, in order
        or priority.
    """
    ret = []
    for path in configPaths():
        fp = os.path.join(path, fileName)
        if os.path.exists(fp):
            ret.append(fp)
    return ret


def config(names: list[str] | None = None) -> \
        dict[str, Any]:
    """Return the plottr configuration as a dictionary.

    Each config file found is expected to contain a dictionary with name
    ``config``. The returned configuration is of the form
    ``
    {
        cfg_1: {...},
        cfg_2: {...},
    }
    ``
    The keys in the returned dictionary are the names given, and the contents
    of each entry the dictionary found in the corresponding files.

    Values returned are determined in hierarchical order:
    If configs are found on package and user levels, we first look at the
    package-provided config, and then update with user-provided ones (see doc
    of :func:`.configPaths`). I.e., user-provided config has the highest
    priority and overrides package-provided config.

    Note: currently, exceptions raised when trying to import config objects are
    not caught. Erroneous config files may thus crash the program.

    :param names: List of files. For given ``name`` will look
        for ``plottrcfg_<name>.py`` in the config directories.
        if ``None``, will look only for ``plottrcfg_main.py``
    :param forceReload: If True, will not use a cached config file if present.
        will thus get the most recent config from file, without need to restart
        the program.
    """
    if names is None:
        names = ['main']

    config = {}
    for name in names:
        modn = f"plottrcfg_{name}"
        filen = f"{modn}.py"
        this_cfg: dict[str, Any] = {}
        for filep in configFiles(filen)[::-1]:
            spec = spec_from_file_location(modn, filep)
            if spec is None:
                raise FileNotFoundError(f"Could not locate spec for {modn}, {filep}")
            mod = module_from_spec(spec)
            sys.modules[modn] = mod
            assert isinstance(spec.loader, Loader)
            spec.loader.exec_module(mod)
            this_cfg.update(getattr(mod, 'config', {}))

        config[name] = this_cfg
    return config


def config_entry(*path: str, default: Any | None = None,
                 names: list[str] | None = None) -> Any:
    """Get a specific config value.

    ..Example: If the config is:: python

        config = {
            'foo' : {
                'bar' : 'spam',
            },
        }

    .. then we can get an entry like this:: python

        >>> config_entry('foo', 'bar', default=None)
        'spam'
        >>> config_entry('foo', 'bacon')
        None
        >>> config_entry('foo', 'bar', 'bacon')
        None

    :param path: strings denoting the nested keys to the desired value
    :param names: see :func:`.config`.
    :param default: what to return when key isn't found in the config.
    :returns: desired value
    """

    cfg: Any = config(names)
    for k in path:
        if isinstance(cfg, dict) and k in cfg:
            cfg = cfg.get(k)
        else:
            return default
    return cfg
