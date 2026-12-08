from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(int)


class _Relay(QObject):

    def __init__(self, on_done, on_fail, on_progress):
        super().__init__()
        self.cb = (on_done, on_fail, on_progress)

    @Slot(object)
    def done(self, r):
        if self.cb[0]:
            self.cb[0](r)

    @Slot(str)
    def failed(self, m):
        if self.cb[1]:
            self.cb[1](m)

    @Slot(int)
    def progress(self, p):
        if self.cb[2]:
            self.cb[2](p)


class _Job(QRunnable):
    def __init__(self, fn, args, kwargs, sig, progress):
        super().__init__()
        self.fn, self.args, self.kwargs, self.sig, self.progress = fn, args, kwargs, sig, progress

    def run(self):
        import dbconnect
        try:
            if self.progress:
                self.kwargs["progress"] = self._emit_progress
            self._emit(self.sig.done, self.fn(*self.args, **self.kwargs))
        except Exception as e:               
            self._emit(self.sig.failed, f"{type(e).__name__}: {e}")
        finally:
            dbconnect.close()                        # соединение потока больше не нужно


    @staticmethod
    def _emit(signal, value):
        try:
            signal.emit(value)
        except RuntimeError:                         # окно уже закрыто — получателя нет, результат не нужен
            pass

    def _emit_progress(self, value):
        self._emit(self.sig.progress, value)


_keep = set()


def run_async(fn, *args, on_done=None, on_fail=None, on_progress=None, **kwargs):
    sig = _Signals()
    relay = _Relay(on_done, on_fail, on_progress)
    sig.done.connect(relay.done)
    sig.failed.connect(relay.failed)
    sig.progress.connect(relay.progress)
    keep = (sig, relay)
    _keep.add(keep)
    sig.done.connect(lambda *_: _keep.discard(keep))
    sig.failed.connect(lambda *_: _keep.discard(keep))
    QThreadPool.globalInstance().start(_Job(fn, args, kwargs, sig, bool(on_progress)))
