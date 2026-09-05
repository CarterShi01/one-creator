"""Bounded public HTTPS reads, with DNS pinned through connect and redirects."""

from __future__ import annotations

import http.client
import ipaddress
import json
import socket
import ssl
from urllib.parse import urljoin, urlsplit


def public_url(url: str) -> str:
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.port not in {None, 443} or len(url) > 2048):
        raise ValueError("来源须为不含凭据的公共 HTTPS 链接")
    return url


def read_public(url: str, *, maximum: int = 512_000) -> bytes:
    for _ in range(5):
        parts = urlsplit(public_url(url))
        host = parts.hostname
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(row[4][0]).is_global for row in addresses):
            raise ValueError("来源不能指向本机或私有网络")
        # Connect to an already checked address. TLS still verifies the original hostname.
        connection = http.client.HTTPSConnection(host, timeout=20)
        raw = socket.create_connection((addresses[0][4][0], 443), timeout=20)
        try:
            connection.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
            connection.request("GET", parts.path + ("?" + parts.query if parts.query else "") or "/",
                               headers={"User-Agent": "OC-Team-Discovery/1", "Accept": "application/json,text/plain,*/*"})
            response = connection.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                url = urljoin(url, response.getheader("Location", ""))
                continue
            if response.status != 200:
                raise RuntimeError(f"来源返回 HTTP {response.status}")
            content = response.read(maximum + 1)
            if len(content) > maximum:
                raise ValueError("来源内容过大，请提供具体 Skill 或文件链接")
            return content
        finally:
            connection.close()
            raw.close()
    raise ValueError("来源重定向次数过多")


def read_json(url: str) -> dict:
    value = json.loads(read_public(url))
    if not isinstance(value, dict):
        raise ValueError("来源未返回 JSON 对象")
    return value
