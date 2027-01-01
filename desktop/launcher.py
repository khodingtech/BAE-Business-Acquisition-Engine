"""Windowed entry point. The database lock spans migration and worker shutdown."""

import ctypes
import logging
import multiprocessing
import os
from pathlib import Path
import socket
import subprocess
import sys
import traceback
import threading
import time


def layout():
    # Windowed bootloaders can leave Python's standard streams unset.
    import msvcrt
    from intelligence.mobile import _render

    def pipe(which, mode):
        handle = ctypes.windll.kernel32.GetStdHandle
        handle.restype = ctypes.c_void_p
        return os.fdopen(
            msvcrt.open_osfhandle(
                handle(which),
                os.O_BINARY | (os.O_WRONLY if mode == "wb" else os.O_RDONLY),
            ),
            mode,
        )

    with pipe(-10, "rb") as source, pipe(-11, "wb") as target:
        target.write(str(_render(source.read(180001))).encode("ascii"))


def serve(root, probe=None):
    import http.client
    import uvicorn
    from backend.app import app
    from backend.db import engine
    from intelligence.mobile import edge_path

    edge = edge_path()
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=port,
                access_log=False,
                log_config=None,
                proxy_headers=False,
                # Keep browser polls away from the default five-second idle boundary.
                timeout_keep_alive=15,
                ws="none",
                loop="asyncio",
                http="h11",
                lifespan="on",
            )
        )
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]})
        thread.start()
        try:
            deadline = time.monotonic() + 90
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("Local service failed")
                time.sleep(0.05)
            from contextlib import closing

            with closing(
                http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            ) as check:
                check.request("GET", "/setup")
                if check.getresponse().read() not in (b"true", b"false"):
                    raise RuntimeError("Readiness failed")
            logging.info("Ready on loopback port %d", port)
            if probe:
                probe(port)
                return
            # Do not pass the PyInstaller DLL search path to the external browser.
            ctypes.windll.kernel32.SetDllDirectoryW(None)
            try:
                browser = subprocess.Popen(
                    [
                        edge,
                        "--user-data-dir=" + str(root / "Window"),
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-background-mode",
                        "--disable-background-networking",
                        "--disable-features=msEdgeStartupBoost,msEdgeFirstRunExperience",
                        f"--app=http://127.0.0.1:{port}/",
                    ],
                    cwd=Path(edge).parent,
                )
            finally:
                ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)
            if browser.wait() != 0:
                raise RuntimeError("Window exited unexpectedly")
        finally:
            server.should_exit = True
            thread.join()
            engine.dispose()


def main():
    from logging.handlers import RotatingFileHandler

    os.chdir(sys._MEIPASS)
    root = Path(os.environ["LOCALAPPDATA"]) / "Khoding Technologies" / "BAE"
    root.mkdir(parents=True, exist_ok=True)
    os.environ.pop("PLAYWRIGHT_NODEJS_PATH", None)
    os.environ["KH_DB"] = str(root / "local.db")
    log = RotatingFileHandler(
        root / "desktop.log", maxBytes=256000, backupCount=2, encoding="utf8"
    )
    log.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[log])
    for name in (
        "uvicorn",
        "uvicorn.error",
        "apscheduler",
        "httpx",
        "httpcore",
        "sqlalchemy",
    ):
        logger = logging.getLogger(name)
        logger.propagate = False
        logger.addHandler(logging.NullHandler())
    from backend.instance import exclusive

    try:
        with exclusive():
            from backend.db import migrate

            logging.info("Starting database")
            migrate()
            from backend.app import app

            app.state.desktop_locked = True
            serve(root)
            logging.info("Stopped")
    except Exception as exc:
        # Retain locations and exception types only. Never log exception payloads.
        frames = traceback.extract_tb(exc.__traceback__)
        logging.error(
            "Startup or runtime failure %s %s",
            type(exc).__name__,
            " > ".join(
                f"{Path(frame.filename).name}:{frame.lineno}" for frame in frames[-10:]
            ),
        )
        if isinstance(exc, ModuleNotFoundError):
            logging.error("Missing bundled module %s", exc.name)
        raise


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if sys.argv[1:2] in (["--offline"], ["--migration"]):
        from desktop.checks import run

        sys.exit(run(sys.argv[1][2:], serve, "--quiet" in sys.argv))
    if sys.argv[1:] == ["--layout"]:
        layout()
    else:
        try:
            main()
        except Exception as exc:
            message = "Close other BAE windows, check free space and verify Microsoft Edge is installed."
            if isinstance(exc, FileNotFoundError):
                message = "Microsoft Edge or required application files are missing. Repair Edge or reinstall BAE."
            ctypes.windll.user32.MessageBoxW(
                None,
                message
                + "\nDiagnostics: %LOCALAPPDATA%\\Khoding Technologies\\BAE\\desktop.log\n"
                + type(exc).__name__,
                "Business Acquisition Engine",
                16,
            )
            sys.exit(1)
