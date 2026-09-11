#!/usr/bin/env python3
"""Require an isolated net namespace; enable only lo then exec SSH tests.

Called through unshare --user --map-root-user --net. No ambient override switch,
no public listener, no routes/interfaces to production (including child ssh).
"""
import fcntl
import os
from pathlib import Path
import socket
import struct
import sys


def main():
    if sorted(name for _, name in socket.if_nameindex()) != ['lo']:
        raise RuntimeError('SSH fixtures require a dedicated loopback-only network namespace')
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        fcntl.ioctl(sock, 0x8914, struct.pack('16sH', b'lo', 0x49))
    test = Path(__file__).with_name('selftest_remote_git.py')
    os.execv(sys.executable, [sys.executable, '-B', '-u', str(test)])


if __name__ == '__main__':
    main()