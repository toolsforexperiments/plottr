# plottr: modular data plotting and processing

[![PyPi version](https://badge.fury.io/py/plottr.svg)](https://badge.fury.io/py/plottr)
[![PyPI python versions](https://img.shields.io/pypi/pyversions/plottr.svg)](https://pypi.python.org/pypi/plottr/)
[![Docs](https://img.shields.io/badge/read%20-thedocs-ff66b4.svg)](https://plottr.readthedocs.io/en/latest/)
[![Build on GitHub actions](https://github.com/toolsforexperiments/plottr/workflows/Python%20application/badge.svg?branch=master)](https://github.com/toolsforexperiments/plottr/actions)

A framework for inspecting data, based on flowcharts from *pyqtgraph*.
*plottr*'s main aim is to allow the user to define custom data processing flows and plotting.
A particular use case is data filtering and plotting.

## Documentation: 
https://plottr.readthedocs.io (work in progress...)

# Quickstart

## Installation

Plottr is installable from pypi with `pip install plottr`

### Qt bindings

Plottr is a Qt 6 application. It works with either
[PySide6](https://doc.qt.io/qtforpython-6/) or
[PyQt6](https://www.riverbankcomputing.com/software/pyqt/), but **you must
install one yourself** -- none is pulled in automatically. Pick one of:

| Binding   | pip extra                     | Notes                              |
|-----------|-------------------------------|------------------------------------|
| PySide6   | `pip install plottr[pyside6]` | **Recommended** (and what testing/type-checking use by default). Installs `PySide6-Essentials`, which has all the Qt modules plottr needs |
| PyQt6     | `pip install plottr[pyqt6]`   |                                    |

For example, the recommended install is:

```
pip install plottr[pyside6]
```

Qt 5 bindings (PyQt5, PySide2) are no longer supported.

If both bindings are installed, plottr uses the one that is already imported
(for example by the application plottr is embedded in), otherwise the one
selected by the `QT_API` environment variable (`pyside6` or `pyqt6`), and
otherwise PySide6. Mixing two Qt bindings in one process does not work, so if
IPython or matplotlib picked a different binding than plottr, set `QT_API`
before starting.

If you installed PySide6 or PyQt6 with conda, don't use the pip extras above;
instead do `pip install plottr`, or install plottr from conda-forge:

```
conda config --add channels conda-forge
conda config --set channel_priority strict
conda install plottr
```

To install from source: clone the repo, and install using
`pip install -e .[pyside6]` (or `.[pyqt6]`).

### Development checks

Run `ruff check .` from the repository root with Ruff 0.17.6. The project uses
Ruff's default rules without a custom rule selection.

The Ruff lint hook is pinned to the same version and uses the standard
[ruff-pre-commit setup](https://github.com/astral-sh/ruff-pre-commit).
Run it on all supported tracked files with `prek --all-files` or
`pre-commit run --all-files`. Use `prek install` or `pre-commit install` to
enable it on commits, where it checks staged files. Both tools use the same
configuration; choose either one. There is no formatting hook.

CI runs the hooks on pull requests to `master`, including Dependabot pull
requests. Dependabot checks for hook revision updates daily.

### Using plottr in your own Qt application

Python's cyclic garbage collector can segfault Qt applications if it happens
to destroy discarded Qt objects (such as the flowcharts and windows of closed
plots) while Qt is busy with other objects, or from a worker thread.
plottr's own apps (`plottr-inspectr`, `plottr-monitr`,
`plottr-autoplot-ddh5`) therefore only collect garbage from the Qt event loop,
using pyqtgraph's
[`GarbageCollector`](https://github.com/pyqtgraph/pyqtgraph/blob/pyqtgraph-0.14.0/pyqtgraph/util/garbage_collector.py).
If you create and discard plottr flowcharts or plot windows in your own Qt
application, do the same right after creating the `QApplication`:

```python
from plottr import qtapp, enableEventLoopGarbageCollection

app = qtapp()
enableEventLoopGarbageCollection(app)
```

This changes garbage collection for the whole Python process, which is why
plottr does not do it automatically when used as a library.

## inspectr: QCoDeS dataset inspection and (live) plotting

You can use the `inspectr` tool to get a simple overview over QCoDeS database
files, and plot datasets contained in the database.

To use: run `plottr-inspectr [--dbpath <path to your .db file>]` 
 
As an alternative from the root of the cloned plottr repository, run `python apps/inspectr.py [--dbpath <path to your .db file>]`

For basic instructions, check out the Notebook *Live plotting qcodes data* under `/doc/examples`.

## Some notes on installing

Note: this package is not compatible with the original `plottr` tool.
You might want to install freshly if you still use the old version.

## Requirements:
* python >= 3.12
* the usual: numpy, mpl, ...
* pandas >= 2.2.2
* pyqtgraph >= 0.13.4
* one Qt binding: PySide6 (or PySide6-Essentials) >= 6.10.1 (recommended) or PyQt6 >= 6.7; see [Installation](#installation)

# Recent changes:

See the [plottr GitHub Releases page](https://github.com/toolsforexperiments/plottr/releases) for versions and their changelogs

## v0.10.0 2022-07-14

### Added 

- added a generalized way for fitting data (or similar procedures that generate analysis parameters from datasets) (#293)
- ... and more, see here https://github.com/toolsforexperiments/plottr/releases/tag/v0.10.0

## v0.9.1 2022-01-12

### Added

- Fixed a crash bug with python 3.10 (#257)

## v0.9.0 2021-12-20

### Added

* Add new analysis node for creating histogram of data by @wpfff in https://github.com/toolsforexperiments/plottr/pull/241

### Fixed

* bugfix: prevent flushing when we are updating data. by @wpfff in https://github.com/toolsforexperiments/plottr/pull/243
* fix type checking with mypy 920 by @jenshnielsen in https://github.com/toolsforexperiments/plottr/pull/248
* Bump minimum version of pyqtgraph by @jenshnielsen in https://github.com/toolsforexperiments/plottr/pull/247

## v0.8.1 2021-11-30

### Added

- Test with python 3.10 and mark as supported (#238)

### Fixed

- add missing init file to config dir (#236)
- Use a regular install in tests (#237)

## v0.8.0 2021-11-11

### Added

- Inspectr: tag a run with a star (⭐) or cross (❌) icon, filter by those,
  also show dataset metadata next to parameters and snapshot (#229)
- Improvements to monitr: more stability in adding data to ddh5, better
  performance by making data loading multithreaded and running reach plot
  window in a separate process (#219)
- Added pyqtgraph backend for plotting that can be used instead of matplotlib
  (Example for how to select can be found in test/apps/autoplot_app.py) (#215, #218)

### Fixed

- Fix/invaliddata: small fixes when data contains a lot of invalid entries (#226)
- Fix in shape recognition when adding data (#220)

### Behind the scenes

- Add minimal versions to dependencies (#201)
- Make the .gitignore proper (#73)
- add dependabot (#208)
- Fix typechecking with mypy 0.9xx (#207)
- clarify install instructions wrt qt and mention conda forge (#202)

## 2021-06-08

### Added

- refactoring the plotting system (#166)
- Add version log message to main ``__init__`` (#175)

### Fixed

- Fix crop if less than one row is not nan (#198)
- Fix rgba error (#199)
- Allow empty dataset if datadict is none (#195)

### Behind the scenes

- Modernize setup files (#194)
- packaging cleanups (#177)
- upgrade versioneer to 0.19 (#176)

## 2021-02-16

### Added

- Add copy content features to inspectr and autoplot windows, specifically
  - a new Copy pop up menu for copying content of cells in inspectr
  - a new Copy metadata button in plot window for copying info about the dataset to clipboard

### Fixed

- remove redundant information between the optional "info" box on the plot and the plot title

## 2021-02-08

- Drop support for Python 3.6 and support type-checking with qcodes 0.21.0
- Fix type-checking with numpy 1.20

### Fixed
- Fixed y-axis to not show axis-label if more than one plot is selected in 1D single-plot show.

## 2020-08-21

- Workaround for bug with pyqt installed via conda that would result in blank icons.
- Add experimental support for using Pyside2 as an alternative to PyQt5

## 2020-08-06

### Added

- Entry points for inspectr (plottr-inspectr) and autoplot (plottr-autoplot-ddh5) 
- LICENSE file has been added (no change to license of the code)
- setup.py has been tweeked to ensure that sdist and bdist_wheel packages are generated correctly

## 2020-06-05

### Added

- Usable version of hdf5 file support. can use the apps/monitr.py script to launch a tool that allows easy (live) plotting.

## 2020-04-24

### Fixed

- there were several issues/annoyances that caused (minor) issues with grid handling and plotting in rare-ish circumstances. Most of them should be fixed now.

### Added

- A few docs and examples, mostly about grid usage.

## 2020-04-17

### Changed

- the main repo has now moved to to a different organization: https://github.com/toolsforexperiments/plottr 
  the old repo (https://github.com/data-plottr/plottr) will be kept in sync for a while, but deleted eventually.
