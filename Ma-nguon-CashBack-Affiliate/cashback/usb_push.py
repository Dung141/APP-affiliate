"""Authenticated USB long polling. The client owns its cursor, no delivery writes."""
import asyncio
import re
import sqlite3
from contextlib import closing
from starlette.concurrency import run_in_threadpool
from . import order_inbox, live_payout, payout_cases
from .api_reader import ApiError

GROUPS = ('orders', 'status', 'money', 'payout', 'trial')


def validate(body):
    if (not isinstance(body, dict) or set(body) - {'scope', 'after', 'preview'}
            or not isinstance(body.get('scope'), str)
            or not re.fullmatch('[a-f0-9]{64}', body['scope'])
            or type(body.get('preview', False)) is not bool):
        raise ApiError(422, 'invalid_request')
    if 'after' in body:
        values = body['after']
        if (not isinstance(values, list) or len(values) != 3
                or any(type(i) is not int or not 0 <= i < 2**63 for i in values)):
            raise ApiError(422, 'invalid_request')


def changes(orders, payouts, trials, after):
    # Preserve the high water mark if a previously visible event becomes disputed.
    cursor = list(after or (0, 0, 0))
    events = []
    for index, rows in enumerate((orders, payouts, trials)):
        for row in reversed(rows):
            key = row['event_id' if index == 0 else 'event']
            cursor[index] = max(cursor[index], key)
            if after is None or key <= after[index]:
                continue
            if index == 0:
                kind = 'settled' if row.get('settled') else row['kind']
                if kind == 'existing':
                    continue
                group = ('orders' if kind == 'new' else 'status' if kind in ('status', 'restored') else 'money')
                if row['purchase'] == 'cancelled':
                    kind = 'cancelled'
            elif index == 1:
                group, kind = 'payout', row['transition']
                # The refund is told on its own, so do not also say that the money was sent.
                if kind == 'paid' and row.get('refunded'):
                    continue
            else:
                group, kind = 'trial', row['kind']
            # No products, amounts, account identifiers or payment details.
            events.append(dict(group=group, kind=kind, id=key))
    return dict(cursor=cursor, events=events)


def snapshot(links, subject, body):
    with links.account(subject, readonly=True) as (db, owner, scope):
        if scope != body['scope']:
            raise ApiError(403, 'pair_required')
        if body.get('preview'):
            return dict(scope=scope, preview=True, events=[
                dict(group=g, kind='preview', id=0) for g in GROUPS])
        trials = [] if links.trial.allowed(owner) else links.trial.inbox(scope, owner)
        result = changes(order_inbox.recent(db, owner) or [], payout_cases.attach(db, live_payout.inbox(db, owner)),
                         trials, body.get('after'))
        outcomes = payout_cases.results(db, owner)
        if outcomes:
            result['case_results'] = [{k: r[k] for k in ('id', 'payout', 'kind')} for r in reversed(outcomes)]
        with closing(sqlite3.connect(links.pairs.path.as_uri()+'?mode=ro',uri=True,timeout=2)) as pairs:
            if pairs.execute("SELECT 1 FROM sqlite_master WHERE name='support_results'").fetchone():
                rows = pairs.execute("""SELECT r.id,t.state FROM support_results r
                    JOIN support_tickets t USING(reference) WHERE t.owner=? ORDER BY r.id DESC LIMIT 20""",
                    (owner,)).fetchall()
                if rows:
                    result['support_results'] = [dict(id=i,state=s) for i,s in reversed(rows)]
        return dict(result, scope=scope, preview=False)


async def wait(request, run, links, body):
    validate(body)
    for attempt in range(8):
        if attempt:
            await asyncio.sleep(3)
            if await request.is_disconnected():
                return {}
        # Check Firebase expiry, account lock and binding on every read.
        result = await run_in_threadpool(run, request, lambda uid: snapshot(links, uid, body))
        if result['events'] or result['cursor'] != body.get('after'):
            break
    return result
