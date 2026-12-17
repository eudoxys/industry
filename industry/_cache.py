"""@private Shared cache and download helpers

Cached files are kept under `{cache_dir}/industry/{version}/...`, where
`cache_dir` is, in order of precedence, the folder set with
`industry.set_cache_dir()`, the environment variable `INDUSTRY_CACHEDIR`, or
the platform user cache folder for Eudoxys packages (e.g.,
`~/.cache/eudoxys` on Linux). Nothing is written inside the installed
package. Source files are always downloaded from their publishers; the
Eudoxys archive is not consulted.
"""

import os
import time
import logging
import pandas as pd
import platformdirs
import requests
from cache import Cache
from industry._progress import report

_logger = logging.getLogger(__file__)

CACHE_ENV = "INDUSTRY_CACHEDIR"
"""Environment variable that overrides the default cache folder"""

PACKAGE = "industry"
"""Cache package name"""

USER_AGENT = "eudoxys-industry (https://github.com/eudoxys/industry)"
"""HTTP user agent sent with downloads"""

_cache_dir = None # pylint: disable=invalid-name

def cache_dir() -> str:
    """Get the cache folder

    Returns
    -------

      - `str`: folder under which `industry/{version}/...` files are kept
    """
    if _cache_dir is not None:
        return _cache_dir
    path = os.environ.get(CACHE_ENV)
    if path:
        return os.path.abspath(os.path.expanduser(path))
    return platformdirs.user_cache_dir("eudoxys",appauthor=False)

def set_cache_dir(path:str|None) -> str:
    """Set the cache folder

    Arguments
    ---------

      - `path`: cache folder; `None` restores the default

    Returns
    -------

      - `str`: the previous cache folder
    """
    global _cache_dir # pylint: disable=global-statement
    old = cache_dir()
    _cache_dir = None if path is None else os.path.abspath(os.path.expanduser(str(path)))
    return old

class _IndustryCache(Cache):
    """@private `cache.Cache` rooted at the `industry` cache folder"""
    CACHEDIR = None

def cache_entry(*path:str,version:int) -> Cache:
    """@private Get a cache entry at `{cache_dir}/industry/{version}/{path}`"""
    _IndustryCache.CACHEDIR = cache_dir()
    return _IndustryCache(list(path),package=PACKAGE,version=version)

def download(url:str,
        *,
        params:dict|None=None,
        timeout:float=600,
        retries:int=3,
        stream_to:str|None=None,
        ) -> bytes|None:
    """@private Download a URL with retries

    Arguments
    ---------

      - `url`: URL to download

      - `params`: query parameters

      - `timeout`: seconds per attempt

      - `retries`: retries after connection errors, timeouts, HTTP 429 and 5xx

      - `stream_to`: write the content to this file instead of returning it

    Returns
    -------

      - `bytes|None`: the content (`None` when `stream_to` is given)

    Raises
    ------

      - `RuntimeError`: the URL cannot be downloaded
    """
    delay = 1.0
    start = time.time()
    report(_logger,f"downloading {url}")
    for attempt in range(retries+1):
        try:
            with requests.get(url,params=params,timeout=timeout,stream=stream_to is not None,
                    headers={"User-Agent":USER_AGENT}) as req:
                if req.status_code == 200:
                    if stream_to is None:
                        report(_logger,f"downloaded {len(req.content)/1e6:.1f} MB "
                            f"in {time.time()-start:.0f} s")
                        return req.content
                    tmp = stream_to + ".part"
                    with open(tmp,"wb") as fh:
                        for chunk in req.iter_content(1<<20):
                            fh.write(chunk)
                    os.replace(tmp,stream_to)
                    report(_logger,f"downloaded {os.path.getsize(stream_to)/1e6:.1f} MB "
                        f"in {time.time()-start:.0f} s")
                    return None
                if req.status_code not in (429,500,502,503,504) or attempt == retries:
                    raise RuntimeError(f"'{url}' not available (HTTP error {req.status_code})")
        except (requests.ConnectionError,requests.Timeout) as err:
            if attempt == retries:
                raise RuntimeError(f"'{url}' not available ({type(err).__name__})") from err
        _logger.debug(f"retrying {url=} after {delay=}s")
        time.sleep(delay)
        delay *= 2
    raise AssertionError("unreachable") # pragma: no cover

def read_table(cache,**kwargs) -> pd.DataFrame|None:
    """@private Read a cached CSV table (`None` if missing; an unreadable file is deleted)"""
    if not cache.exists():
        return None
    try:
        return pd.read_csv(cache.pathname,**kwargs)
    except Exception as err: # pylint: disable=broad-exception-caught
        _logger.warning(f"{cache.pathname=} {err=}; rebuilding")
        cache.delete()
        return None
