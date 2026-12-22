import errno
import socket
import sys
from time import perf_counter
from engine import digest, package, predict, save

# UDP connect asks the kernel for a route. Never send a datagram.
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    try:
        sock.connect(("192.0.2.1", 9))
        route = True
    except OSError as error:
        if error.errno != errno.ENETUNREACH:
            raise
        route = False
mode = sys.argv[1]
start = perf_counter()
labels = predict("swap")
ms = round(1000 * (perf_counter() - start), 2)
print(f"{mode} route={route} load and run ms={ms}")
save(mode, dict(route=route, ms=ms, labels=labels, sha=digest(package("swap"))))
