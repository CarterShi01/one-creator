#!/usr/bin/env python3
"""Print a new VAPID key pair in One Creator environment variable form."""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def main() -> None:
    private = ec.generate_private_key(ec.SECP256R1())
    private_raw = private.private_numbers().private_value.to_bytes(32, "big")
    public = private.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    )
    public_b64 = base64.urlsafe_b64encode(public).rstrip(b"=").decode()
    private_b64 = base64.urlsafe_b64encode(private_raw).rstrip(b"=").decode()
    print("OC_WEB_PUSH_VAPID_PUBLIC_KEY=" + public_b64)
    print("OC_WEB_PUSH_VAPID_PRIVATE_KEY=" + private_b64)


if __name__ == "__main__":
    main()
