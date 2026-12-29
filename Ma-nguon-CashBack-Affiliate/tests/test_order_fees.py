import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock

from cashback.live_store import LiveStore
from cashback.order_fees import Estimate, calculate, reconcile


class OrderFeesTest(unittest.TestCase):
    def test_reference_and_live_rate(self):
        self.assertEqual(calculate(701,7000),Estimate(491,10,48,433))
        self.assertEqual(calculate(1040,8000),Estimate(832,17,82,733))
        self.assertEqual(calculate(1,5000).before_fee,1)
        self.assertEqual(calculate(None,8000),Estimate(None,None,None,None))
        for value in range(1500):
            bill = calculate(value,8025)
            self.assertEqual(bill.before_fee, bill.service + bill.withholding + bill.final)
            self.assertTrue(0 <= bill.final <= value)

    def test_upgrade_legacy_orders_once_and_keep_history(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'test.sqlite3'
            provider = Mock(aff_id='11')
            store = LiveStore(path,provider,8000,'33')
            with store.db as db:
                db.execute('DROP TABLE live_order_details')
                db.execute("UPDATE live_settings SET account='22'")
                db.execute("INSERT INTO live_users VALUES(1)")
                db.execute("INSERT INTO live_links VALUES('a',1,'tg:1','https://s.shopee.vn/test',8000,1)")
                db.executemany("INSERT INTO live_orders VALUES(?,'a',?,'',?,?,0)", [
                    ('1','pending',1040,832), ('2','completed',1040,832), ('3','cancelled',0,0)])
            store.close()
            for _ in range(2):
                store = LiveStore(path,provider,9000,'33')
                try:
                    self.assertEqual(store.totals()['share'],733+832)
                    self.assertEqual(store.totals()['retained'],416)
                    self.assertIsNone(store.orders(1)[0]['recorded'])
                    with self.assertRaises(ValueError):
                        reconcile(store.db,'1',order_sn='TEST',gmv=123,purchased=10,recorded=20,
                                  shopee=10,xtra=20,shopee_bps=200,xtra_bps=300)
                    provider.pages.return_value = [[dict(checkout_id=str(i+1),status_code=s,
                        utm_content='a',affiliate_net_commission='1040',purchase_time=10)
                        for i,s in enumerate(['pending','completed','cancelled'])]]
                    list(store.sync_pages())
                    self.assertEqual([r['share'] for r in store.orders(1)], [0,832,733])
                    self.assertIsNone(store.orders(1)[0]['recorded'])
                finally:
                    store.close()
