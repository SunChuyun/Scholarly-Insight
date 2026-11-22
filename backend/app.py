"""Run the API and subscription checks in a single threaded WSGI process."""

import logging
from threading import Event, Thread

from waitress import serve

from backend import create_app


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    app = create_app()
    app.extensions["database"].initialize()
    stop = Event()
    scheduler = Thread(
        target=app.extensions["subscription_checks"].loop,
        args=(stop, app.config["SUBSCRIPTION_POLL_SECONDS"]),
        name="subscriptions",
    )
    scheduler.start()
    try:
        serve(
            app,
            host=app.config["HOST"],
            port=app.config["PORT"],
            threads=app.config["SERVER_THREADS"],
            max_request_body_size=app.config["MAX_CONTENT_LENGTH"],
            expose_tracebacks=False,
        )
    finally:
        stop.set()
        scheduler.join()
        app.extensions["discovery"].close()
        app.extensions["database"].engine.dispose()


if __name__ == "__main__":
    main()
else:
    app = create_app()
