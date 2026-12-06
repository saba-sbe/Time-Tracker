import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_cache():
    """The timesheet cache is keyed by user id, and ids are reused between tests."""
    cache.clear()
