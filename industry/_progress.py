"""@private Progress reports for the command line and calling programs

`report()` logs a progress message at `INFO` (shown by `industry -v`) and
passes it to every callback installed with `callback()`, whatever the
logging level. `industry.Catalog` installs its `progress` argument for the
duration of the build, so messages from downloads and from each stage reach
the caller, e.g., to update a notebook spinner or progress bar.

A callback takes the message and, optionally, the fraction of the call
completed (0 to 1, or `None` when the message does not change it): a
function that accepts two positional arguments is called as
`func(message,fraction)`, any other as `func(message)`.
"""

import inspect
import logging
from contextlib import contextmanager
from typing import Callable, Iterator

_callbacks:list[tuple[Callable,bool]] = []

def report(logger:logging.Logger,message:str,fraction:float|None=None):
    """@private Log `message` at `INFO` and pass it to the installed callbacks

    `fraction` (0 to 1, or `None`) goes only to callbacks that accept it.
    Exceptions raised by a callback are not caught, so a callback can stop a
    long call by raising.
    """
    logger.info(message)
    for func,with_fraction in list(_callbacks):
        if with_fraction:
            func(message,fraction)
        else:
            func(message)

def accepts_fraction(func:Callable) -> bool:
    """@private Whether `func` accepts a second positional argument"""
    try:
        params = inspect.signature(func).parameters.values()
    except (TypeError,ValueError):
        return False
    if any(x.kind == x.VAR_POSITIONAL for x in params):
        return True
    return len([x for x in params if x.kind in (x.POSITIONAL_ONLY,x.POSITIONAL_OR_KEYWORD)]) >= 2

@contextmanager
def callback(func:Callable|None) -> Iterator[None]:
    """@private Install `func` as a progress callback inside a `with` block
    (`None` installs nothing)"""
    if func is None:
        yield
        return
    entry = (func,accepts_fraction(func))
    _callbacks.append(entry)
    try:
        yield
    finally:
        _callbacks.remove(entry)
