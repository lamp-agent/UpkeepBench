"""Run identical canonical batches once per invocation. Only visible runs feed observations."""
from concurrent.futures import Future
from threading import Lock

from ..lab.catalog import hash_value
from .catalog import run


class Runtime:
    def __init__(self, cache, *, repeat=False, execute=run):
        self.execute = execute
        self.cache = cache
        self.repeat = repeat
        self.batches = {}
        self.lock = Lock()
        self.calls = 0
        self.probes = 0

    def __call__(self, family, version, files, requests):
        key = hash_value((family, version, files, requests))
        with self.lock:
            if self.repeat or key not in self.batches:
                task = Future()
                self.batches[key] = task
                first = True
                self.calls += 1
                self.probes += len(requests)
            else:
                task = self.batches[key]
                first = False
        if first:
            try:
                values = self.execute(family, version, files, requests, self.cache)
                if len(values) != len(requests):
                    raise RuntimeError("incomplete worker output")
                task.set_result(values)
            except BaseException as exc:
                task.set_exception(exc)
                raise
        return task.result()
