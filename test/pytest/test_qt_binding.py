"""Tests for how plottr selects its Qt binding (see plottr/__init__.py)."""
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import plottr

PLOTTR_PACKAGE = Path(plottr.__file__).parent


def _run(code: str, qt_api: str | None = None) -> subprocess.CompletedProcess:
    """Run ``code`` in a fresh interpreter, so no binding is imported yet."""
    env = {k: v for k, v in os.environ.items() if k not in ('QT_API', 'PYTEST_QT_API')}
    if qt_api is not None:
        env['QT_API'] = qt_api
    env['PYTHONPATH'] = os.pathsep.join(
        [str(PLOTTR_PACKAGE.parent), env.get('PYTHONPATH', '')])
    return subprocess.run([sys.executable, '-c', code], env=env,
                          capture_output=True, text=True, timeout=120, check=False)


REPORT = ("import plottr, pyqtgraph.Qt; "
          "print(plottr.API_NAME, pyqtgraph.Qt.QT_LIB)")

# Setting sys.modules[name] = None makes a package look uninstalled.
HIDE_PYSIDE6 = "import sys; sys.modules['PySide6'] = None; "
HIDE_PYQT6 = "import sys; sys.modules['PyQt6'] = None; "

HAVE_PYSIDE6 = importlib.util.find_spec('PySide6') is not None
HAVE_PYQT6 = importlib.util.find_spec('PyQt6') is not None
requires_pyside6 = pytest.mark.skipif(not HAVE_PYSIDE6, reason='PySide6 is not installed')
requires_pyqt6 = pytest.mark.skipif(not HAVE_PYQT6, reason='PyQt6 is not installed')


def test_running_binding_matches_qt_api():
    """In CI, QT_API says which binding this test run is meant to cover."""
    requested = os.environ.get('QT_API', '').lower()
    if requested in ('pyside6', 'pyqt6'):
        expected = {'pyside6': 'PySide6', 'pyqt6': 'PyQt6'}[requested]
    else:
        expected = 'PySide6' if HAVE_PYSIDE6 else 'PyQt6'
    assert plottr.API_NAME == expected
    import pyqtgraph.Qt
    assert pyqtgraph.Qt.QT_LIB == expected


@requires_pyside6
def test_defaults_to_pyside6():
    result = _run(REPORT)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ['PySide6', 'PySide6']


@requires_pyqt6
def test_uses_pyqt6_without_pyside6():
    result = _run(HIDE_PYSIDE6 + REPORT)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ['PyQt6', 'PyQt6']


def test_reports_missing_qt_binding():
    result = _run(HIDE_PYSIDE6 + HIDE_PYQT6 + "import plottr")
    assert result.returncode != 0
    assert 'requires a Qt binding' in result.stderr
    assert 'plottr[pyside6]' in result.stderr


@requires_pyqt6
def test_follows_already_imported_pyqt6():
    result = _run('import PyQt6.QtCore; ' + REPORT)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ['PyQt6', 'PyQt6']


@requires_pyside6
def test_follows_already_imported_pyside6():
    result = _run('import PySide6.QtCore; ' + REPORT, qt_api='pyqt6')
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ['PySide6', 'PySide6']


@requires_pyqt6
def test_qt_api_selects_pyqt6():
    result = _run(REPORT, qt_api='pyqt6')
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ['PyQt6', 'PyQt6']


@requires_pyside6
def test_qt_api_selects_pyside6():
    result = _run(REPORT, qt_api='pyside6')
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ['PySide6', 'PySide6']


@pytest.mark.parametrize('qt5', ['PyQt5', 'PySide2'])
def test_ignores_imported_qt5(qt5):
    """An imported Qt5 binding doesn't stop plottr and pyqtgraph using Qt6."""
    # Pretend the Qt5 binding is imported; it need not be installed.
    code = (f"import sys, types; sys.modules['{qt5}'] = types.ModuleType('{qt5}'); "
            f"sys.modules['{qt5}.QtCore'] = types.ModuleType('{qt5}.QtCore'); "
            + REPORT)
    result = _run(code)
    assert result.returncode == 0, result.stderr
    plottr_binding, pyqtgraph_binding = result.stdout.split()
    assert plottr_binding in ('PySide6', 'PyQt6')
    assert pyqtgraph_binding == plottr_binding


def test_follows_already_imported_pyqtgraph():
    """If pyqtgraph is imported first, plottr uses its binding, whatever
    QT_API says."""
    qt_api = 'pyqt6' if HAVE_PYSIDE6 else 'pyside6'
    result = _run('import pyqtgraph.Qt; ' + REPORT, qt_api=qt_api)
    assert result.returncode == 0, result.stderr
    plottr_binding, pyqtgraph_binding = result.stdout.split()
    assert plottr_binding == pyqtgraph_binding


@pytest.mark.parametrize('qt5', ['PyQt5', 'PySide2'])
def test_refuses_pyqtgraph_on_qt5(qt5):
    """pyqtgraph already bound to Qt5 can't be mixed with plottr's Qt6."""
    code = ("import sys, types; m = types.ModuleType('pyqtgraph.Qt'); "
            f"m.QT_LIB = '{qt5}'; sys.modules['pyqtgraph.Qt'] = m; import plottr")
    result = _run(code)
    assert result.returncode != 0
    assert f'pyqtgraph was already imported with {qt5}' in result.stderr


def test_qt_is_only_imported_through_plottr():
    """Modules must use ``from plottr import QtCore, ...`` so that the binding
    selected in plottr/__init__.py is used everywhere."""
    direct = re.compile(r'^\s*(from|import)\s+(PySide6|PyQt6|PyQt5|PySide2|qtpy)\b',
                        re.MULTILINE)
    offenders = [
        str(path.relative_to(PLOTTR_PACKAGE.parent))
        for path in PLOTTR_PACKAGE.rglob('*.py')
        if path != PLOTTR_PACKAGE / '__init__.py'
        and direct.search(path.read_text(encoding='utf-8'))
    ]
    assert offenders == []
