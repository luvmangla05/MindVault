"""Bounded public-web fetching with connection-time IP pinning."""

import http.client
import ipaddress
import socket
import ssl
from urllib.parse import urlsplit, urljoin
from html.parser import HTMLParser


def public_addresses(host, port):
    addresses = list(
        dict.fromkeys(
            info[4][0]
            for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        )
    )
    if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses):
        raise ValueError("Only public internet addresses are allowed")
    return addresses


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self.hidden += 1
        if tag in ("p", "div", "h1", "h2", "h3", "li", "br"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def fetch_text(url):
    for _ in range(4):
        parsed = urlsplit(url)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            raise ValueError("Use a public HTTP or HTTPS URL without credentials")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if port not in (80, 443):
            raise ValueError("Unsupported port")
        ip = public_addresses(parsed.hostname, port)[0]
        connection = http.client.HTTPConnection(parsed.hostname, port, timeout=10)
        raw = socket.create_connection((ip, port), timeout=10)
        connection.sock = (
            ssl.create_default_context().wrap_socket(
                raw, server_hostname=parsed.hostname
            )
            if parsed.scheme == "https"
            else raw
        )
        try:
            connection.request(
                "GET",
                (parsed.path or "/") + ("?" + parsed.query if parsed.query else ""),
                headers={
                    "User-Agent": "MindVault/0.1",
                    "Accept": "text/html",
                    "Accept-Encoding": "identity",
                },
            )
            response = connection.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                if not location:
                    raise ValueError("Invalid redirect")
                url = urljoin(url, location)
                continue
            if response.status != 200 or "text/html" not in response.getheader(
                "Content-Type", ""
            ):
                raise ValueError("URL must return a public HTML page")
            if response.getheader("Content-Encoding", "identity") != "identity":
                raise ValueError("Compressed responses not supported")
            data = response.read(5 * 1024 * 1024 + 1)
            if len(data) > 5 * 1024 * 1024:
                raise ValueError("Page too large")
            parser = TextParser()
            parser.feed(data.decode("utf-8", errors="replace"))
            return "\n".join(
                line.strip()
                for line in "".join(parser.parts).splitlines()
                if line.strip()
            )
        finally:
            connection.close()
    raise ValueError("Too many redirects")
