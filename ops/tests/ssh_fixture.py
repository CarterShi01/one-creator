"""Real AsyncSSH public-key server, strict Git commands on one temporary bare.

Test-only dependency, never imported by production. Isolated network namespace
is mandatory, even when this fixture is invoked outside the acceptance harness.
"""
import asyncio
from contextlib import suppress
import os
from pathlib import Path
import socket
import threading

import asyncssh


class GitServer:
    def __init__(self, base, remote):
        if sorted(name for _, name in socket.if_nameindex()) != ['lo']:
            raise RuntimeError('loopback-only namespace required')
        self.base, self.remote = base, remote
        self.host_key = asyncssh.generate_private_key('ssh-ed25519')
        self.client_key = asyncssh.generate_private_key('ssh-ed25519')
        self.key = base / 'ssh-key'
        self.key.write_bytes(self.client_key.export_private_key('openssh'))
        self.key.chmod(0o600)
        self.known_hosts = base / 'known-hosts'
        self.commands = []
        self.authenticated = []
        self.connections = set()
        self.children = set()
        self.hang = False
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.server = asyncio.run_coroutine_threadsafe(self.start(), self.loop).result(15)
        self.port = self.server.get_port()
        self.write_pin(self.host_key)

    def write_pin(self, key):
        self.known_hosts.write_bytes(f'[127.0.0.1]:{self.port} '.encode() + key.export_public_key())
        self.known_hosts.chmod(0o600)

    async def start(self):
        fixture = self

        class Auth(asyncssh.SSHServer):
            def connection_made(self, conn):
                self.conn = conn
                fixture.connections.add(conn)

            def connection_lost(self, exc):
                fixture.connections.discard(self.conn)

            def begin_auth(self, username):
                return True

            def public_key_auth_supported(self):
                return True

            def validate_public_key(self, username, key):
                good = username == 'fixture' and key == fixture.client_key.convert_to_public()
                if good:
                    fixture.authenticated.append(username)
                return good

        return await asyncssh.create_server(Auth, '127.0.0.1', 0,
            server_host_keys=[self.host_key], process_factory=self.handle,
            encoding=None, agent_forwarding=False)

    async def handle(self, channel):
        command = channel.command
        if isinstance(command, bytes):
            command = command.decode('ascii')
        allowed = {f"{tool} '{self.remote}'": tool for tool in ('git-upload-pack', 'git-receive-pack')}
        if command not in allowed:
            channel.exit(126)
            return
        self.commands.append(allowed[command])
        if self.hang:
            await channel.wait_closed()
            return
        child = await asyncio.create_subprocess_exec('/usr/bin/' + allowed[command], str(self.remote),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            env={'HOME': str(self.base), 'PATH': '/usr/bin:/bin', 'GIT_CONFIG_NOSYSTEM': '1',
                 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_ALLOW_PROTOCOL': 'file'}, umask=0o077)
        self.children.add(child)

        async def inward():
            try:
                while data := await channel.stdin.read(65536):
                    child.stdin.write(data)
                    await child.stdin.drain()
            except (BrokenPipeError, ConnectionError):
                pass
            finally:
                child.stdin.close()

        async def outward(source, target):
            try:
                while data := await source.read(65536):
                    target.write(data)
                    await target.drain()
            except (BrokenPipeError, ConnectionError):
                pass

        incoming = asyncio.create_task(inward())
        outgoing = [asyncio.create_task(outward(child.stdout, channel.stdout)),
                    asyncio.create_task(outward(child.stderr, channel.stderr))]
        try:
            code = await child.wait()
            await asyncio.gather(*outgoing)
            channel.exit(code)
        finally:
            incoming.cancel()
            with suppress(asyncio.CancelledError):
                await incoming
            if child.returncode is None:
                child.kill()
            await child.wait()
            self.children.discard(child)

    async def shutdown(self):
        self.server.close()
        await self.server.wait_closed()
        for conn in list(self.connections):
            conn.abort()
            await conn.wait_closed()
        for child in list(self.children):
            if child.returncode is None:
                child.kill()
            await child.wait()
        tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def close(self):
        asyncio.run_coroutine_threadsafe(self.shutdown(), self.loop).result(15)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(15)
        self.loop.close()