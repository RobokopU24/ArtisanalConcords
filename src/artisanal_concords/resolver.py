"""A local link resolver for the curation app, choosing a provider per prefix.

SSSOM Curator's web app builds every subject and object link as ``{resolver_base}/{curie}``, with one base for all
prefixes (default ``https://bioregistry.io``). Bioregistry can resolve a CURIE through a chosen provider
(``?provider=ols``), but the app can't add that per prefix. This server sits in between: the app's
``--resolver-base`` points here, and each ``/{curie}`` request is redirected to Bioregistry with the provider
``PROVIDERS`` names for that prefix, or Bioregistry's default.

FoodOn is the reason it exists: Bioregistry's default sends FoodOn terms to Ontobee, whose pages are XML styled with
XSLT, which current browsers no longer render.
"""

import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BIOREGISTRY = "https://bioregistry.io"

# Prefix (as the app writes it, lowercase Bioregistry form) -> Bioregistry provider to resolve through.
# Prefixes not listed use Bioregistry's default provider.
PROVIDERS = {
    "foodon": "ols",  # Bioregistry's default for FoodOn is Ontobee, which needs XSLT the browser no longer supports
}

DEFAULT_PORT = 8776


def resolve(curie: str) -> str:
    """The URL a CURIE's link should go to."""
    prefix = curie.partition(":")[0].lower()
    url = f"{BIOREGISTRY}/{urllib.parse.quote(curie, safe=':')}"
    if prefix in PROVIDERS:
        url += f"?provider={PROVIDERS[prefix]}"
    return url


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (http.server's method name)
        curie = urllib.parse.unquote(self.path.lstrip("/").split("?", 1)[0])
        if ":" not in curie:
            self.send_error(404, "expected /<prefix>:<id>")
            return
        self.send_response(302)
        self.send_header("Location", resolve(curie))
        self.end_headers()

    def log_message(self, format, *args) -> None:  # noqa: A002 (http.server's signature)
        pass  # one line per click is noise next to the curation app's own log


def start_resolver(port: int = DEFAULT_PORT, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    """Start the resolver in a daemon thread and return the server (``server.server_address`` has the port)."""
    server = ThreadingHTTPServer((host, port), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
