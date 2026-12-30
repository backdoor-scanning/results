"""Run the build with the network cut off, and write down every file it touches.

    python tests/audited_build.py <log.json> <build arguments...>

Used by test_isolation.py. Sockets are replaced so that any use of the network fails, and
a Python audit hook records every file opened, every folder listed, and any attempt to
start a program or resolve or connect to a host.
"""

import json
import site
import socket
import sys
import sysconfig

log_path, arguments = sys.argv[1], sys.argv[2:]
events = {"opened": [], "listed": [], "forbidden": []}
WATCHED = (
    "socket.",
    "subprocess.",
    "os.system",
    "os.exec",
    "os.posix_spawn",
    "os.fork",
    "urllib.",
    "http.",
    "ftplib.",
    "smtplib.",
)


def hook(event, args):
    if event == "open":
        if isinstance(args[0], str | bytes):
            events["opened"].append([str(args[0]), str(args[1])])
    elif event in ("os.scandir", "os.listdir"):
        events["listed"].append(str(args[0]))
    elif event.startswith(WATCHED):
        events["forbidden"].append(event)


def no_network(*args, **kwargs):
    raise OSError("the network is unavailable in this test")


# Import the build first, so that importing Python's own modules isn't what is measured.
from page import build  # noqa: E402

# Where Python keeps its own modules. Loading one of those is not reading an input.
python = sorted(
    {sys.prefix, sys.base_prefix, sysconfig.get_paths()["stdlib"], *site.getsitepackages()}
)

socket.socket = no_network
socket.create_connection = no_network
socket.getaddrinfo = no_network
sys.addaudithook(hook)
code = build.main(arguments)
# Taken before the log is opened, so that writing the log isn't in it.
report = json.dumps({"code": code, "python": python, **events})
with open(log_path, "w", encoding="utf-8") as handle:
    handle.write(report)
sys.exit(code)
