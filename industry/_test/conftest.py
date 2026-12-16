"""Shared test setup

Offline tests get an empty temporary cache folder. Network tests (marked
`network`) use `INDUSTRY_CACHEDIR` when set (CI keeps it between runs), else
the user cache folder.
"""

import pytest
import industry._cache

@pytest.fixture(autouse=True)
def cache_dir(request,tmp_path):
    """Use an empty cache folder for each offline test"""
    if request.node.get_closest_marker("network"):
        yield None
        return
    saved = industry._cache._cache_dir # pylint: disable=protected-access
    industry._cache.set_cache_dir(str(tmp_path))
    try:
        yield tmp_path
    finally:
        industry._cache._cache_dir = saved # pylint: disable=protected-access
