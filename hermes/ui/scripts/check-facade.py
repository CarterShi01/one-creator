"""Real private facade + built browser UI, fake native upstream; no Docker/model."""
import asyncio
import json
import os
from pathlib import Path
import sys
from aiohttp import web

UI = Path(__file__).resolve().parents[1]
HERMES = Path(os.environ.get('HERMES_SOURCE_ROOT', str(UI.parent))).resolve()
# Standalone checkout: import its mock package directly, not the OC workspace.
sys.path.insert(0, str(HERMES))
from mock.facade import create_app


async def main():
    calls = []

    async def native(request):
        assert request.headers.get('Authorization') == 'Bearer fake-native-key'
        body = await request.json() if request.method == 'POST' else None
        calls.append((request.method, request.path, body))
        if request.path == '/api/sessions':
            return web.json_response({'data': [{'id': 'existing', 'title': 'Existing native session'}]})
        if request.path.endswith('/messages'):
            return web.json_response({'data': [{'role': 'user', 'content': 'private history fixture'}]})
        if request.path == '/api/sessions/existing':
            return web.json_response({'session': {'id': 'existing'}})
        if request.path == '/v1/runs' and request.method == 'POST':
            assert body == {'input': 'offline message', 'session_id': 'existing'}
            return web.json_response({'run_id': 'run_fixture', 'status': 'running'}, status=202)
        if request.path.endswith('/events'):
            return web.Response(text='event: token\ndata: {"token":"offline-native-token"}\n\nevent: done\ndata: {}\n\n', content_type='text/event-stream')
        if request.path == '/v1/runs/run_fixture':
            return web.json_response({'run_id': 'run_fixture', 'session_id': 'existing', 'status': 'completed', 'approval': {}})
        if request.path.endswith('/stop'):
            return web.json_response({'ok': True})
        raise web.HTTPNotFound()

    upstream = web.Application()
    upstream.router.add_route('*', '/{path:.*}', native)
    runners = []

    async def serve(app):
        runner = web.AppRunner(app); await runner.setup(); runners.append(runner)
        site = web.TCPSite(runner, '127.0.0.1', 0); await site.start()
        return site._server.sockets[0].getsockname()[1]

    try:
        port = await serve(upstream)
        # Reserve the facade socket so its strict Host/Origin use its actual port.
        import socket
        sock = socket.socket(); sock.bind(('127.0.0.1', 0)); sock.listen(128); sock.setblocking(False)
        origin = 'http://127.0.0.1:' + str(sock.getsockname()[1])
        static = Path(os.environ.get('HERMES_MOCK_UI_DIST', str(UI / 'dist')))
        facade = create_app(origin=origin, password='offline-fixture-password-24-chars',
            upstream=f'http://127.0.0.1:{port}', api_key='fake-native-key', static=static, secure=False)
        runner = web.AppRunner(facade); await runner.setup(); runners.append(runner)
        await web.SockSite(runner, sock).start()
        code = r'''
import { chromium } from '@playwright/test';
const browser = await chromium.launch({headless:true});
try {
 const context = await browser.newContext({httpCredentials:{username:'owner',password:'offline-fixture-password-24-chars'}});
 const page = await context.newPage(); const bad=[]; const errors=[];
 page.on('pageerror', e=>errors.push(String(e)));
 page.on('request', req=>{const u=new URL(req.url()); if(u.pathname.startsWith('/api/')&&!u.pathname.startsWith('/api/assistant/')) bad.push(u.pathname);});
 await page.goto(process.env.MOCK_TEST_ORIGIN);
 await page.getByRole('button',{name:'Existing native session'}).click();
 await page.getByText('private history fixture',{exact:false}).waitFor();
 await page.getByRole('textbox',{name:'消息'}).fill('offline message');
 await page.getByRole('button',{name:'发送新轮'}).click();
 await page.getByText('offline-native-token',{exact:false}).waitFor();
 await page.getByRole('heading',{name:'原生运行 · completed'}).waitFor();
 await page.getByRole('button',{name:'停止运行'}).click();
 if(bad.length||errors.length) throw Error(JSON.stringify({bad,errors}));
 await context.close();
 console.log('REAL_PRIVATE_FACADE_BROWSER_PASS: login cookie, root artifact, sessions/history, turns, raw SSE, status, stop; no product APIs');
} finally { await browser.close(); }
'''
        if '--http' in sys.argv:
            code = r'''
import fs from 'node:fs'; import ts from 'typescript'; import assert from 'node:assert/strict';
const origin=process.env.MOCK_TEST_ORIGIN; const nativeFetch=globalThis.fetch;
const login=await nativeFetch(origin+'/api/auth/login',{method:'POST',headers:{Origin:origin,'content-type':'application/json'},body:JSON.stringify({password:'offline-fixture-password-24-chars'})});
assert.equal(login.status,200); const cookie=login.headers.get('set-cookie').split(';')[0];
globalThis.fetch=(path,init={})=>nativeFetch(origin+path,{...init,headers:{...init.headers,Origin:origin,Cookie:cookie}});
const source=fs.readFileSync(process.env.MOCK_TRANSPORT_SOURCE,'utf8');
const js=ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2023,module:ts.ModuleKind.ESNext}}).outputText;
const {mockRequest,rowsOf,streamNativeEvents}=await import('data:text/javascript;base64,'+Buffer.from(js).toString('base64'));
assert.equal(rowsOf(await mockRequest('sessions'))[0].id,'existing');
assert.match(JSON.stringify(await mockRequest('sessions/existing')),/private history fixture/);
const run=await mockRequest('turns',{message:'offline message',session_id:'existing'});
assert.equal(run.run_id,'run_fixture'); const frames=[];
await streamNativeEvents(run.run_id,new AbortController().signal,frame=>frames.push(frame));
assert.equal(frames.length,2); assert.match(frames[0],/event: token/); assert.match(frames[0],/offline-native-token/);
assert.equal((await mockRequest('runs/'+run.run_id)).status,'completed');
await mockRequest('runs/'+run.run_id+'/stop',{});
const denied=await nativeFetch(origin+'/api/assistant/turns',{method:'POST',headers:{Cookie:cookie,Origin:'http://wrong.invalid','content-type':'application/json'},body:'{}'});
assert.equal(denied.status,403);
const html=await nativeFetch(origin+'/',{headers:{Cookie:cookie}}); assert.equal(html.status,200); assert.match(await html.text(),/assets\/index-/);
console.log('REAL_PRIVATE_FACADE_TRANSPORT_PASS: actual TypeScript client, cookie, origin rejection, root artifact, history, turn, raw SSE, status, stop (not browser rendering)');
'''
        cache = UI
        process = await asyncio.create_subprocess_exec('node', '--input-type=module', '-e', code,
            cwd=cache, env=dict(os.environ, MOCK_TEST_ORIGIN=origin,
                MOCK_TRANSPORT_SOURCE=str(UI / 'transport.ts')))
        assert await asyncio.wait_for(process.wait(), 60) == 0
        assert any(path.endswith('/stop') for _, path, _ in calls)
        print('NATIVE_CALLS', json.dumps(calls), flush=True)
    finally:
        for runner in reversed(runners):
            await runner.cleanup()


if __name__ == '__main__':
    asyncio.run(main())