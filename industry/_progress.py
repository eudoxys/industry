"""@private Progress reports for the command line and calling programs

`report()` logs a progress message at `INFO` (shown by `industry -v`) and
passes it to every callback installed with `callback()`, whatever the
logging level. `industry.Catalog` installs its `progress` argument for the
duration of the build, so messages from downloads and from each stage reach
the caller, e.g., to update a notebook spinner.
"""

import logging
from contextlib import contextmanager
from typing import Callable, Iterator

_callbacks:list[Callable[[str],None]] = []

def report(logger:logging.Logger,message:str):
    """@private Log `message` at `INFO` and pass it to the installed callbacks

    Exceptions raised by a callback are not caught, so a callback can stop a
    long call by raising.
    """
    logger.info(message)
    for func in list(_callbacks):
        func(message)

@contextmanager
def callback(func:Callable[[str],None]|None) -> Iterator[None]:
    """@private Install `func` as a progress callback inside a `with` block
    (`None` installs nothing)"""
    if func is None:
        yield
        return
    _callbacks.append(func)
    try:
        yield
    finally:
        _callbacks.remove(func)
