import logging
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def python_warnings_go_back_to_pytest() -> Iterator[None]:
    """create_app sends Python warnings to the log. Each test starts without that."""
    yield
    logging.captureWarnings(False)
