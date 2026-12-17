"""Exercise the page's request clock without a microphone or a speech model."""
import io
import json
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from test_speakable import _ServerEnv


class RequestTimingTest(unittest.TestCase):
    def test_late_callbacks_and_missing_stages(self):
        page = (Path(__file__).resolve().parents[1] / 'app/static/index.html').read_text()
        start = page.index('let lastTiming=')
        code = page[start:page.index('async function send(', start)]
        subprocess.run(['node', '-e', """
const assert=require('node:assert/strict');
const post=async()=>({});
let now=10; const performance={now:()=>now};
""" + code + """
const typed=beginTiming('typed');
now=23;
markTiming(typed,'visible');
now=50;
markTiming(typed,'visible');
assert.equal(typed.visible,13);
assert.equal(typed.transcript,'skipped');
assert.equal(typed.audio,'unavailable');
const voice=beginTiming('voice',28);
now=51;
markTiming(typed,'audio');
assert.equal(typed.audio,'unavailable');
markTiming(voice,'audio');
assert.equal(voice.audio,29);
assert.equal(voice.transcript,28);
voice.cancelled=true;
markTiming(voice,'visible');
assert.equal(voice.visible,'unavailable');
const failed=beginTiming('voice');
assert.equal(failed.transcript,'unavailable');
assert.equal(failed.audio,'unavailable');
"""], check=True)

    def test_desktop_stage_first_completed_wins_and_absent_otherwise(self):
        page = (Path(__file__).resolve().parents[1] / 'app/static/index.html').read_text()
        start = page.index('let lastTiming=')
        code = page[start:page.index('async function send(', start)]
        subprocess.run(['node', '-e', """
const assert=require('node:assert/strict');
const posted=[];
const post=async(path,body)=>{ posted.push([path,body]); return {}; };
let now=100; const performance={now:()=>now};
""" + code + """
(async()=>{
  const t=beginTiming('typed');
  await timingWrite;
  assert.equal('desktop' in posted[0][1], false);

  now=120;
  desktopTiming(t,{t:'tool',name:'click',desktop:true,status:'pending'});
  desktopTiming(t,{t:'tool',name:'click',desktop:true,status:'failed'});
  desktopTiming(t,{t:'tool',name:'click',desktop:'true',status:'completed'});
  desktopTiming(t,{t:'tool',name:'click',desktop:1,status:'completed'});
  desktopTiming(t,{t:'tool',name:'click',status:'completed'});
  await timingWrite;
  assert.equal(t.desktop,'unavailable');
  assert.equal(posted.length,1);

  now=145;
  desktopTiming(t,{t:'tool',name:'click',desktop:true,status:'completed'});
  now=190;
  desktopTiming(t,{t:'tool',name:'type',desktop:true,status:'completed'});
  await timingWrite;
  assert.equal(t.desktop,45);
  assert.equal(posted.length,2);
  assert.equal(posted[1][0],'/api/request-timing');
  assert.equal(posted[1][1].desktop,45);

  const cancelled=beginTiming('typed');
  cancelled.cancelled=true;
  now=210;
  desktopTiming(cancelled,{t:'tool',name:'click',desktop:true,status:'completed'});
  await timingWrite;
  assert.equal(cancelled.desktop,'unavailable');
  assert.equal('desktop' in posted[posted.length-1][1], false);
})().catch(e=>{ console.error(e); process.exit(1); });
"""], check=True)


class ServerTimingTest(_ServerEnv):
    def test_report_includes_only_current_request_metadata(self):
        s = self.server
        first = {'begin': True, 'input': 'voice', 'route': 'plugin',
                 'request_id': '00000000-0000-4000-8000-000000000000:1', 'transcript': 30}
        latest = {**first, 'input': 'typed', 'route': 'local', 'request_id': first['request_id'][:-1] + '2',
                  'transcript': 'private sample', 'text': 'private sample', 'audio': 'private sample'}
        with mock.patch.object(s, 'last_request_timing', None), mock.patch.object(s, 'claude_bin', return_value=None), \
                mock.patch.object(s.eleven, 'has_key', return_value=False), \
                mock.patch.object(s.Plug, 'loaded', [mock.Mock(id='ci-watch', manifest={'version': '1.5'})]):
            s.update_request_timing(first)
            s.update_request_timing(latest)
            s.update_request_timing({**latest, 'begin': False, 'visible': 17})
            s.update_request_timing({**first, 'begin': False, 'audio': 99})
            report = s.diagnostics()
            self.assertNotIn('private sample', repr(s.last_request_timing))
            self.assertIn('typed / local', report)
            self.assertIn('ci-watch (1.5)', report)
            self.assertRegex(report, r'first transcript\s+skipped')
            self.assertRegex(report, r'first visible\s+17 ms')
            self.assertRegex(report, r'first audio\s+unavailable')

    def test_plugin_route_and_stage_share_the_request(self):
        s = self.server
        rid = '00000000-0000-4000-8000-000000000000:3'
        handler = s.Handler.__new__(s.Handler)
        handler._body = lambda: json.dumps({'request_id': rid, 'prompt': 'test board'}).encode()
        handler.send_response, handler.send_header, handler.end_headers = mock.Mock(), mock.Mock(), mock.Mock()
        handler.wfile = io.BytesIO()

        def plugin(*args):
            s.BUS.pub(t='stage', kind='facts')
            return True, 'Shown'

        q = s.BUS.sub()
        token = s.stage_request.set(None)
        try:
            with mock.patch.object(s, 'BRIDGED', True), mock.patch.object(s, 'stages_on', return_value=True), \
                    mock.patch.object(s.Plug, 'match', return_value=[mock.Mock(id='test-board')]), \
                    mock.patch.object(s, 'plugin_stage', side_effect=plugin):
                handler.ask()
            self.assertEqual(q.get_nowait()['request_id'], rid)
            handler.send_header.assert_any_call('X-Nixi-Route', 'plugin')
        finally:
            s.stage_request.reset(token)
            s.BUS.unsub(q)

    def test_superseded_or_cancelled_plugin_cannot_replace_the_board(self):
        s = self.server
        rid = '00000000-0000-4000-8000-000000000000:1'
        token = s.stage_request.set(rid)
        try:
            for latest in ({'request_id': rid[:-1] + '2'}, {'request_id': rid, 'cancelled': True}):
                with self.subTest(latest=latest), mock.patch.object(s, 'last_request_timing', latest), \
                        mock.patch.dict(s.Plug.stage, {'test-board': mock.Mock(manifest={})}), \
                        mock.patch.object(s.plugins, 'run_stage', return_value={'kind': 'facts', 'say': 'Shown'}), \
                        mock.patch.object(s.STAGES, 'put') as put:
                    s.plugin_stage_thread('test-board', 'test input')
                    put.assert_not_called()
        finally:
            s.stage_request.reset(token)
