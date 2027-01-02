"""A second small server for trying. It uses only the test database and the Redis for tests, and keys that
are only for tests."""

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Thread

import database
import redis_server
import structlog
import uvicorn
from helpers import SETTINGS

from enclave.auth.passwords import Passwords
from enclave.main import create_app


@contextmanager
def running_server(clock: Callable[[], float], passwords: Passwords | None = None) -> Iterator[str]:
    """Its address. It runs in a thread of its own, so Ctrl+C still belongs to the owner.

    `passwords`: a line for the slow calculations that a script can look into.
    """
    own = {"db_app_url": database.address("db_app_url"), "redis_url": redis_server.address()}
    app = create_app(SETTINGS.model_copy(update=own))
    app.state.clock = clock
    if passwords:
        app.state.passwords = passwords
    # Between the words for the owner, only its errors are interesting
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.ERROR))
    # Like the real one: only enclave/ip.py decides who may tell the address of a visitor
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None, proxy_headers=False)
    server = uvicorn.Server(config)
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError("The small server did not start")
        time.sleep(0.02)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join()
        if passwords:
            passwords.close()
