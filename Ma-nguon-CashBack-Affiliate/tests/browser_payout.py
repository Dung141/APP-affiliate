"""Opt-in smoke test with a temporary fixture, no external services or real payment QR."""
from pathlib import Path
from unittest.mock import patch
import json
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_live_payout import PayoutTests
from cashback import admin_server, admin_auth, live_stats, live_vietqr


def main():
    fixture = PayoutTests()
    try:
        fixture.setUp()
        fixture.request()
        from cashback import order_support
        with fixture.pairs.transaction() as (db,now):
            order_support._schema(db)
            db.execute("""INSERT INTO support_tickets(reference,owner,request_key,code,topic,
                ordered_on,note,state,created,updated) VALUES('YC123',3,'k','ABC','missing',
                '','Check <order>','open',?,?)""",(now,now))
            db.execute("""INSERT INTO support_tickets(reference,owner,request_key,code,topic,
                ordered_on,note,state,created,updated) VALUES('YC124',3,'k2','DEF','missing',
                '','Second ticket','open',?,?)""",(now,now))
            import base64,io
            from PIL import Image
            image=io.BytesIO()
            Image.new('RGB',(720,1200),'teal').save(image,'JPEG')
            photo=order_support.clean_photo(base64.b64encode(image.getvalue()).decode())
            order_support.attach_photo(db,dict(reference='YC124',state='open'),photo,now)
            image=io.BytesIO()
            Image.new('RGB',(1600,900),'navy').save(image,'JPEG')
            landscape=order_support.clean_photo(base64.b64encode(image.getvalue()).decode())
            order_support.attach_photo(db,dict(reference='YC123',state='open'),landscape,now)
        # Two purchases for the performance page: ten days ago and, cancelled, yesterday.
        now = int(time.time())
        today, days = live_stats.day_of(now), live_stats.Days()
        for ago, status, net in ((10, 'completed', '10000'), (1, 'cancelled', '0')):
            days.add(dict(purchase_time=(today - ago) * 86400, status_code=status, affiliate_net_commission=net,
                          gmv='50000', item_qty=1, order_count=1))
        with fixture.store.db as db:
            db.execute('UPDATE live_settings SET last_sync=?', (now,))
            days.save(db, (today - 12) * 86400, now)
            db.executemany('INSERT INTO live_report_extras VALUES(?,?,?,?,?,?)',
                           [(today - i, 2, 10000 if i == 10 else 0, 10099 if i == 10 else 0, 10000 if i == 10 else 0, now) for i in range(13)])
        server = admin_server.create_server(fixture.console, 0)
        code = admin_auth.issue(fixture.pairs, 42, {42})
        pixel = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
        with server, patch.object(live_vietqr, 'render', return_value=pixel):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                subprocess.run(['node', str(Path(__file__).with_suffix('.cjs'))],
                               input=json.dumps([server.origin,code]), text=True, check=True, timeout=75)
            finally:
                server.shutdown()
        assert fixture.balance()==7056
        with fixture.pairs.transaction() as (db,_):
            results = dict(db.execute('SELECT state,reply FROM support_tickets'))
            assert results == {'success':order_support.SUCCESS,
                               'failed':'Kiểm tra đơn hàng thất bại. Lý do: Fixture response'}
            assert db.execute('SELECT count(*) FROM support_results').fetchone()[0] == 2
        print('PASS: both support outcomes, exact replies and two notification events')
        assert fixture.console.snapshot(42)['payouts'][0]['refund']['reference']=='FIXTURE-123'
        print('PASS: isolated browser workflow, paid once and returned once')
    finally:
        fixture.doCleanups()


if __name__ == '__main__':
    main()
