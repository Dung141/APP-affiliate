import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from cashback import accounts, admin_server
from cashback.admin_console import Console
from cashback.live import LiveUI
from cashback.live_store import LiveStore
from cashback.core import InputError

URL = 'https://shopee.vn/product/123/456'


class UserControls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'test.sqlite3'
        self.provider = Mock(aff_id='123')
        self.provider.create_link.side_effect = lambda url, tag: ('https://s.shopee.vn/'+tag, '12')
        self.live = LiveStore(self.path, self.provider, 8000, '1')
        self.addCleanup(self.live.close)
        self.web = Console(self.path, {42}, 8000)
        self.ui = LiveUI(self.live,{42},pairing=self.web.pairs)
        for owner in (42, 12345, 54321):
            self.live.register(owner)
        self.alias = self.web.alias(12345)

    def change(self, rev, action, value, reason='Kiểm thử'):
        accounts.change(self.web,42,self.alias,rev,action,value,reason)

    def test_new_rates_only_and_reset(self):
        owner = 12345
        self.live.create_link(owner, URL, 'a')
        self.change(0,'rate',0)
        self.live.create_link(owner, URL, 'a')
        self.live.create_link(owner, URL, 'b')
        self.live.create_link(54321, URL, 'other')
        self.change(1,'rate',10000)
        self.live.create_link(owner, URL, 'c')
        self.change(2,'rate',None)
        self.live.create_link(owner, URL, 'd')
        self.assertEqual([r['bps'] for r in self.web.profile(42,self.alias)['links']], [8000,10000,0,8000])
        self.assertEqual(self.live.recent_links(54321)[0]['bps'],8000)
        self.assertEqual(self.live.current_rate(),(0,8000))
        self.assertEqual(self.provider.create_link.call_count,5)

    def test_permissions_audit_and_stale_revision(self):
        for actor, target in [(12345,self.alias),(42,self.web.alias(42)),(42,'invalid')]:
            with self.assertRaises((InputError,PermissionError)):
                accounts.change(self.web,actor,target,0,'locked',True,'Khóa')
        with self.assertRaises(PermissionError):
            self.web.profile(54321,self.alias)
        for action,value in [('rate',True),('rate',10001),('rate',-1),('rate',1.5),('locked',1),('note','a\nb')]:
            with self.assertRaises(InputError):
                self.change(0,action,value)
        with self.assertRaises(InputError):
            self.change(0,'rate',9000,' ')
        self.change(0,'note','Chỉ admin xem')
        with self.assertRaises(InputError):
            self.change(0,'rate',9000)
        details = self.web.profile(42,self.alias)
        self.assertEqual(details['revision'],1)
        self.assertEqual(details['log'][0]['updated'],'Chỉ admin xem')
        self.assertEqual(details['log'][0]['previous'],'')
        self.assertNotIn('Chỉ admin xem',json.dumps(self.web.snapshot(42),ensure_ascii=False))
        self.assertFalse(self.web.profile(42,self.web.alias(54321))['log'])

    def test_readonly_api_also_applies_policy(self):
        from cashback.api_reader import ReadApi, ApiError
        token = 'a' * 32
        reader = ReadApi(self.path, 'LIVE_READONLY', {token:12345}, 8000)
        self.change(0,'rate',8500)
        self.assertEqual(reader.get('/v1/me',authorization='Bearer '+token)['new_link_share_bps'],8500)
        self.change(1,'locked',True)
        with self.assertRaises(ApiError) as result:
            reader.get('/v1/orders',authorization='Bearer '+token)
        self.assertEqual(result.exception.status, 423)

    def test_locked_old_slip(self):
        self.change(0,'locked',True)
        api = Mock()
        self.ui.dispatch(api, {'callback_query':{'from':{'id':12345},'id':'query',
            'data':'slip:12345:0:all:show','message':{'message_id':1,
            'chat':{'type':'private','id':12345}}}})
        api.send_png.assert_not_called()
        self.assertEqual(api.call.call_args.args[1]['text'],accounts.LOCKED)

    def test_bot_lock_and_unlock(self):
        self.change(0,'locked',True)
        api = Mock()
        self.ui.dispatch(api,dict(update_id=1,message={'from':{'id':12345},
                         'chat':{'id':12345,'type':'private'},'text':'/unpair'}))
        self.assertEqual(api.call.call_args.args[1]['text'],accounts.LOCKED)
        self.ui.dispatch(api,{'callback_query':{'from':{'id':12345},'id':'id','data':'pair:bad'}})
        self.assertEqual(api.call.call_args.args[0],'answerCallbackQuery')
        self.assertEqual(self.ui.reply(12345,'/start',2),accounts.LOCKED)
        with self.assertRaises(accounts.Locked):
            self.live.create_link(12345,URL,'a')
        self.provider.create_link.assert_not_called()
        self.change(1,'locked',False)
        self.assertNotEqual(self.ui.reply(12345,'/start',3),accounts.LOCKED)
        self.assertTrue(self.live.registered(12345))

    def test_lock_during_provider_call(self):
        def lock(url,tag):
            self.change(0,'locked',True)
            return 'https://s.shopee.vn/'+tag,'12'
        self.provider.create_link.side_effect = lock
        with self.assertRaises(accounts.Locked):
            self.live.create_link(12345,URL,'test')
        self.assertEqual(self.live.history(12345),[])

    def test_http_requires_authorization_and_explicit_value(self):
        handler = object.__new__(admin_server.Handler)
        handler.server = Mock(console=self.web)
        handler.headers = {}
        handler.path = '/account'
        body = dict(user=self.alias,revision=0,action='rate',value=8500,reason='Tỷ lệ riêng')
        handler.server.sessions.check.return_value = 12345
        with self.assertRaises(PermissionError):
            handler.dispatch(body)
        handler.server.sessions.check.return_value = 42
        self.assertTrue(handler.dispatch(body)['changed'])
        del body['value']
        with self.assertRaises(ValueError):
            handler.dispatch(body)
        handler.path = '/profile'
        self.assertEqual(handler.dispatch({'user':self.alias})['rate'],8500)
