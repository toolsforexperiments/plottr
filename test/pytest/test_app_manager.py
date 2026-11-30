"""
Script made to test the app manager
"""
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import psutil
import pytest
import zmq

from plottr import qtsleep
from plottr.apps import appmanager
from plottr.apps.appmanager import AppManager
from plottr.data.datadict import DataDict, DataDictBase
from plottr.data.datadict_storage import datadict_to_hdf5

# Module where the launching function lives.
MODULE = 'plottr.apps.autoplot'

# The function that opens the app.
FUNC = 'autoplotDDH5App'


@pytest.mark.parametrize(
    ("pyside6", "pyqt6"), [(False, False), (True, False), (False, True)]
)
@pytest.mark.parametrize("stopped", [False, True])
def test_process_monitor_enum_compatibility(
    monkeypatch: pytest.MonkeyPatch,
    pyside6: bool,
    pyqt6: bool,
    stopped: bool,
) -> None:
    """Detect stopped processes with Qt5 aliases and either Qt6 binding."""
    monitor = appmanager.ProcessMonitor()
    not_running = object()
    process = Mock(spec=appmanager.QtCore.QProcess)
    process.state.return_value = not_running if stopped else object()
    monitor.processes[7] = process
    terminated: list[int] = []
    monitor.processTerminated.connect(terminated.append)

    process_class = (
        SimpleNamespace(ProcessState=SimpleNamespace(NotRunning=not_running))
        if pyside6 or pyqt6 else SimpleNamespace(NotRunning=not_running)
    )
    monkeypatch.setattr(appmanager, "PYSIDE6", pyside6)
    monkeypatch.setattr(appmanager, "PYQT6", pyqt6)
    monkeypatch.setattr(appmanager, "QtCore", SimpleNamespace(QProcess=process_class))

    def finish_iteration(_delay: float) -> None:
        monitor.quit()

    monkeypatch.setattr(appmanager, "qtsleep", finish_iteration)
    monitor.run()

    assert terminated == ([7] if stopped else [])
    assert (7 in monitor.processes) is not stopped


def _make_testdata() -> DataDictBase:
    x, y, z = (np.linspace(-5,5,51) for i in range(3))
    xx, yy, zz = np.meshgrid(x, y, z, indexing='ij')
    vals = np.exp(-yy**2-zz**2) + np.random.normal(loc=0, size=xx.shape)
    return DataDict(
        x={'values': xx},
        y={'values': yy},
        z={'values': zz},
        vals={'values': vals, 'axes': ['x', 'y', 'z']}
    )


def test_closing_appManager(qtbot):
    appManager = AppManager()
    appManager.show()
    qtbot.waitExposed(appManager)
    qtbot.addWidget(appManager)
    ret = appManager.close()
    assert ret

def test_open_new_process(qtbot, tmp_path):
    datadict = _make_testdata()
    datadict_to_hdf5(datadict, str(tmp_path), 'data')

    appManager = AppManager()
    appManager.show()
    qtbot.waitExposed(appManager)
    qtbot.addWidget(appManager)

    assert appManager.launchApp(0, MODULE, FUNC, str(tmp_path), 'data')

    assert 0 in appManager.processes

    newProcess = appManager.processes[0]['process']
    pid = newProcess.processId()
    assert psutil.pid_exists(pid)

    assert not appManager.launchApp(0, MODULE, FUNC, str(tmp_path), 'data')

    ret = appManager.close()
    assert ret


def test_closing_process(qtbot, tmp_path):
    datadict = _make_testdata()
    datadict_to_hdf5(datadict, str(tmp_path), 'data')

    appManager = AppManager()
    appManager.show()
    qtbot.waitExposed(appManager)
    qtbot.addWidget(appManager)

    assert appManager.launchApp(0, MODULE, FUNC, str(tmp_path), 'data')

    assert 0 in appManager.processes

    newProcess = appManager.processes[0]['process']
    pid = newProcess.processId()
    assert psutil.pid_exists(pid)
    psutilProcess = psutil.Process(pid)
    psutilProcess.terminate()
    qtsleep(1)
    assert 0 not in appManager.processes
    assert not psutil.pid_exists(pid)

    ret = appManager.close()
    assert ret


def test_closing_multiple_open_apps(qtbot, tmp_path):
    datadict = _make_testdata()
    datadict_to_hdf5(datadict, str(tmp_path), 'data')

    appManager = AppManager()
    appManager.show()
    qtbot.waitExposed(appManager)
    qtbot.addWidget(appManager)

    assert appManager.launchApp(0, MODULE, FUNC, str(tmp_path), 'data')
    assert appManager.launchApp(1, MODULE, FUNC, str(tmp_path), 'data')
    assert appManager.launchApp(2, MODULE, FUNC, str(tmp_path), 'data')
    assert appManager.launchApp(3, MODULE, FUNC, str(tmp_path), 'data')

    assert 0 in appManager.processes
    assert 1 in appManager.processes
    assert 2 in appManager.processes
    assert 3 in appManager.processes

    process_0 = appManager.processes[0]['process']
    pid_0 = process_0.processId()
    assert psutil.pid_exists(pid_0)

    process_1 = appManager.processes[1]['process']
    pid_1 = process_1.processId()
    assert psutil.pid_exists(pid_1)

    process_2 = appManager.processes[2]['process']
    pid_2 = process_2.processId()
    assert psutil.pid_exists(pid_2)

    process_3 = appManager.processes[3]['process']
    pid_3 = process_3.processId()
    assert psutil.pid_exists(pid_3)

    ret = appManager.close()
    assert ret

    assert not psutil.pid_exists(pid_0)
    assert not psutil.pid_exists(pid_1)
    assert not psutil.pid_exists(pid_2)
    assert not psutil.pid_exists(pid_3)


def test_correct_port_assignment(qtbot, tmp_path):
    datadict = _make_testdata()
    datadict_to_hdf5(datadict, str(tmp_path), 'data')

    appManager = AppManager()
    appManager.show()
    qtbot.waitExposed(appManager)
    qtbot.addWidget(appManager)

    appManager.launchApp(0, MODULE, FUNC, str(tmp_path), 'data')
    appManager.launchApp(1, MODULE, FUNC, str(tmp_path), 'data')
    appManager.launchApp(2, MODULE, FUNC, str(tmp_path), 'data')
    appManager.launchApp(3, MODULE, FUNC, str(tmp_path), 'data')

    initialPort = appManager.initialPort
    correctPorts = list(initialPort + np.arange(0, 4))
    ports = [process['port'] for process in appManager.processes.values()]
    assert sorted(correctPorts) == sorted(ports)

    process_2 = appManager.processes[2]['process']
    pid = process_2.processId()
    psutilProcess = psutil.Process(pid)
    psutilProcess.terminate()
    # If you don't give time for the process to properly close and the signals to propagate the test will fail.
    qtsleep(0.5)

    correctPortsReduced = correctPorts.copy()
    correctPortsReduced.pop(2)

    ports = [process['port'] for process in appManager.processes.values()]
    assert sorted(correctPortsReduced) == sorted(ports)

    appManager.launchApp(5, MODULE, FUNC, str(tmp_path), 'data')
    ports = [process['port'] for process in appManager.processes.values()]
    assert sorted(correctPorts) == sorted(ports)

    ret = appManager.close()
    assert ret


def test_ping_process(qtbot, tmp_path):
    datadict = _make_testdata()
    datadict_to_hdf5(datadict, str(tmp_path), 'data')

    appManager = AppManager()
    appManager.show()
    qtbot.waitExposed(appManager)
    qtbot.addWidget(appManager)

    assert appManager.launchApp(0, MODULE, FUNC, str(tmp_path), 'data')
    qtsleep(0.5)
    assert appManager.pingApp(0)

    ret = appManager.close()
    assert ret


def test_pinging_app_from_outside_manager(qtbot, tmp_path):

    datadict = _make_testdata()
    datadict_to_hdf5(datadict, str(tmp_path), 'data')

    appManager = AppManager()
    appManager.show()
    qtbot.waitExposed(appManager)
    qtbot.addWidget(appManager)

    assert appManager.launchApp(0, MODULE, FUNC, str(tmp_path), 'data')

    context = zmq.Context()
    socket = context.socket(zmq.REQ)
    socket.connect('tcp://127.0.0.1:12345')

    socket.send_pyobj("ping")
    reply = socket.recv_pyobj()
    assert reply == 'pong'

    ret = appManager.close()
    assert ret


# FIXME: This test is not working on my machine (MacBook Pro M2, MacOS Tahoe, Python 3.13)
# it works fine on CI, and in actual applications. So let's leave it for now.
def test_getting_values(qtbot, tmp_path):
    datadict = _make_testdata()
    datadict_to_hdf5(datadict, str(tmp_path), 'data')

    appManager = AppManager()
    appManager.show()
    qtbot.waitExposed(appManager)
    qtbot.addWidget(appManager)

    assert appManager.launchApp(0, MODULE, FUNC, str(tmp_path), 'data')

    context = zmq.Context()
    socket = context.socket(zmq.REQ)
    socket.connect('tcp://127.0.0.1:12345')

    socket.send_pyobj(("fc", 'getOutput', None))
    reply = socket.recv_pyobj()


    ret = appManager.close()
    assert ret

    assert reply is not None





