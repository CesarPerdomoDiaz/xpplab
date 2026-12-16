"""Serve the built site on loopback for headless browser acceptance."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class LabServer(ThreadingHTTPServer):
    # A browser can start more connections while its scripts import further
    # modules. A five-connection queue refused phase-field.mjs on Windows.
    request_queue_size = max(128, ThreadingHTTPServer.request_queue_size)


class LabHandler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".mjs": "text/javascript",
        ".wasm": "application/wasm",
    }


def serve(directory, port):
    return LabServer(("127.0.0.1", port), partial(LabHandler, directory=directory))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    with serve(args.directory, args.port) as httpd:
        httpd.serve_forever()
