"""A worker QObject goes home before its QThread ends (the 4.3.91 gate hang).

A worker moved to a QThread with ``moveToThread`` must never be destroyed ON
that thread. ``QObject::~QObject`` calls the sender's ``disconnectNotify`` for
each connection still aimed at it (``thread.started -> worker.run``) while it
holds one of Qt's pooled signal/slot mutexes; the sender is a sip-wrapped
QThread, so sip asks for the GIL right there. A GUI thread that holds the GIL
and deletes any widget waits for the same pooled mutex: a deadlock that even
pytest-timeout's thread cannot end (it needs the GIL too).

Dropping the last Python reference on the GUI thread is not enough by itself:
PyQt turns the release of a QObject that lives on ANOTHER thread into
``deleteLater``, which then runs on that thread (the same hang) or, once the
thread has ended, never (a leak). Only an object's own thread may move it, so
the worker moves itself home as the last thing its ``run`` does:

    @pyqtSlot()
    def run(self):
        try:
            ...                       # the work, the signals, unchanged
        finally:
            go_home(self)

and whoever holds it drops it (or calls ``deleteLater``) on the GUI thread
once the thread has finished. ``@pyqtSlot()`` makes ``thread.started`` connect
straight to ``run``, with no PyQtSlotProxy (a second QObject) left on the
worker thread. ``tests/test_a_thread_worker_dies_on_the_gui_thread.py``.
"""
from __future__ import annotations


def go_home(obj) -> None:
    """Move *obj* (a QObject living on the calling worker thread) to the
    application's thread. Call it from *obj*'s own thread, at the end of its
    ``run``. Does nothing when there is no application (process shutdown)."""
    from PyQt6.QtCore import QCoreApplication
    app = QCoreApplication.instance()
    if app is None:
        return
    obj.moveToThread(app.thread())
