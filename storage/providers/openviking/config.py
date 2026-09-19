"""Explicit, cold configuration. No discovery, DNS lookup or environment import."""

from dataclasses import dataclass, field, replace
import ipaddress
import math
import os
from pathlib import Path
import unicodedata
from urllib.parse import urlsplit

from storage.adapters.filesystem import UnsafePath

MAX_FILE_BYTES = 8 * 1024 * 1024


def normalize_path(path, *, allow_root=False):
    """Strict relative URI components; never decode percent escapes twice."""
    if not isinstance(path, str):
        raise UnsafePath("path must be a relative string")
    path = unicodedata.normalize("NFC", path)
    if path == "" and allow_root:
        return path
    parts = path.split("/")
    if (len(path.encode("utf-8")) > 4096
            or any(c in path for c in "\\%?#:{}")
            or any(ord(c) < 32 or ord(c) == 127 for c in path)
            or any(not p or p in (".", "..") or p != p.strip() or len(p.encode("utf-8")) > 255
                   or (p.startswith(".") and p != ".oc-meta") for p in parts)):
        raise UnsafePath("unsafe relative provider path")
    return path


@dataclass(frozen=True)
class OpenVikingConfig:
    endpoint: str
    api_key: str = field(repr=False)
    root_uri: str
    coordination_dir: str | Path
    timeout: float = 30
    max_file_bytes: int = MAX_FILE_BYTES

    def validate(self):
        """Validate locally. HTTP is limited to literal loopback/RFC1918/ULA IPs."""
        try:
            url = urlsplit(self.endpoint)
            port = url.port
            valid = (url.scheme in ("http", "https") and url.hostname
                     and not url.username and not url.password
                     and not url.query and not url.fragment
                     and url.path in ("", "/") and port != 0
                     and not any(c.isspace() or ord(c) < 32 for c in self.endpoint)
                     and not any(c in self.endpoint for c in "\\%?#@"))
            if not valid:
                raise ValueError
            if url.scheme == "http":
                host = url.hostname
                if host != "localhost":
                    address = ipaddress.ip_address(host)
                    private = any(address in ipaddress.ip_network(network)
                                  for network in ("10.0.0.0/8", "172.16.0.0/12",
                                                  "192.168.0.0/16", "fc00::/7"))
                    if not (address.is_loopback or private):
                        raise ValueError
        except (TypeError, ValueError, AttributeError):
            raise ValueError("invalid OpenViking endpoint; use HTTPS or explicit private/loopback HTTP") from None
        if (not isinstance(self.api_key, str) or not self.api_key
                or any(ord(c) < 33 or ord(c) > 126 for c in self.api_key)):
            raise ValueError("OpenViking requires a nonempty safe API key")
        if not isinstance(self.root_uri, str) or not self.root_uri.startswith("viking://resources/"):
            raise ValueError("root_uri must be a public resource subtree")
        branch = normalize_path(self.root_uri[len("viking://resources/"):])
        if self.root_uri != "viking://resources/" + branch:
            raise ValueError("root_uri must use canonical NFC components")
        if any(p.startswith(".") for p in branch.split("/")):
            raise ValueError("root_uri must not be an internal branch")
        root = Path(self.coordination_dir)
        if not root.is_absolute() or ".." in root.parts:
            raise ValueError("coordination_dir must be an explicit absolute path")
        if (isinstance(self.timeout, bool) or not isinstance(self.timeout, (int, float))
                or not math.isfinite(self.timeout) or self.timeout <= 0):
            raise ValueError("timeout must be positive and finite")
        if type(self.max_file_bytes) is not int or not 0 < self.max_file_bytes <= MAX_FILE_BYTES:
            raise ValueError("OpenViking v0.4.20 supports at most 8 MiB per file")
        # Normalize at the configuration boundary, including the client's URL.
        return replace(self, endpoint=self.endpoint.rstrip("/")) if self.endpoint.endswith("/") else self

    @classmethod
    def from_env(cls, environ=None):
        """The sole content backend; missing configuration and retired local fail closed."""
        env = os.environ if environ is None else environ
        provider = env.get("OC_CONTENT_PROVIDER", "openviking")
        if provider != "openviking":
            raise ValueError("OC_CONTENT_PROVIDER must be openviking; local content backend is retired")
        names = ("URL", "API_KEY", "ROOT_URI", "COORDINATION_DIR")
        values = [env.get("OC_OPENVIKING_" + name) for name in names]
        if not all(values):
            raise ValueError("OpenViking configuration is incomplete")
        return cls(*values).validate()