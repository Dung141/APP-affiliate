"""Read-only views of wallet postings and separate order estimates."""
from . import order_fees, payout_cases
from .api_reader import ApiError, MAX_KEY, _integer
from .order_inbox import approved, expose_event

PAGE_SIZE = 20


def breakdown(db, owner):
    rows = db.execute("""
        SELECT o.status,o.commission_status,o.share,o.net
        FROM live_orders o JOIN live_links l USING(tag)
        WHERE l.owner=? AND o.disputed=0
    """, (owner,))
    parts = dict(approved_vnd=0, approved_orders=0, pending_vnd=0, pending_orders=0, cancelled_orders=0)
    for row in rows:
        if row['status'] == 'cancelled':
            parts['cancelled_orders'] += 1
        elif row['net'] is not None and row['share'] is not None:
            section = 'approved' if approved(row['commission_status']) else 'pending'
            parts[section + '_vnd'] += row['share']
            parts[section + '_orders'] += 1
    return parts


def history(db, owner, group, cursor):
    if group not in ('all', 'increase', 'decrease'):
        raise ApiError(422, 'invalid_query')
    before = MAX_KEY if cursor is None else _integer(cursor, MAX_KEY)
    # The previous event belongs to the same checkout, even beyond the page or filter.
    # Existing orders and restorations are snapshots, never synthetic credits.
    rows = db.execute(f"""
        WITH movements AS (
            SELECT e.event_id, e.kind, e.purchase, e.amount, e.happened,
                   substr(e.checkout,-6) AS suffix, {order_fees.short_name('p.name')} AS product,
                   prev.amount AS previous_vnd,
                   CASE WHEN e.kind IN ('existing','restored') OR e.amount IS NULL THEN NULL
                        WHEN prev.amount IS NULL THEN e.amount
                        ELSE e.amount - prev.amount END AS delta_vnd
            FROM live_order_events e
            JOIN live_orders o USING(checkout) JOIN live_links l USING(tag)
            LEFT JOIN live_previews p USING(tag)
            LEFT JOIN live_order_events prev ON prev.event_id=(
                SELECT prior.event_id FROM live_order_events prior
                WHERE prior.checkout=e.checkout AND prior.event_id<e.event_id
                ORDER BY prior.event_id DESC LIMIT 1
            )
            WHERE l.owner=? AND o.disputed=0 AND e.event_id<?
        )
        SELECT * FROM movements WHERE ?='all' OR (?='increase' AND delta_vnd>0)
                                   OR (?='decrease' AND delta_vnd<0)
        ORDER BY event_id DESC LIMIT ?
    """, (owner, before, group, group, group, PAGE_SIZE+1)).fetchall()
    items = [expose_event(dict(row)) for row in rows[:PAGE_SIZE]]
    return dict(group=group, items=items,
                next_cursor=str(items[-1]['event_id']) if len(rows)>PAGE_SIZE else None)


def cash_history(db, owner, group, cursor):
    """One debit per request, one reversal only on cancellation or rejection."""
    before = None if cursor is None else _integer(cursor, MAX_KEY)
    # The remainder modulo three distinguishes the journal, withdrawal and refund namespaces.
    # Prizes start far above them, so identifiers and cursors already handed out keep their meaning.
    sources = ["""
        SELECT j.id*3 AS movement_id, j.happened, j.kind,
               CASE WHEN j.kind='hold' THEN -j.amount ELSE j.amount END AS delta_vnd,
               substr(j.checkout,-6) AS suffix, NULL AS payout_id, NULL AS state,
               (SELECT max(e.event_id) FROM live_order_events e
                JOIN live_orders o USING(checkout) JOIN live_links l USING(tag)
                WHERE e.checkout=j.checkout AND l.owner=:owner AND o.disputed=0) AS order_event,
               NULL AS prize_month, NULL AS place, j.checkout AS checkout, 0 AS refunded
        FROM live_ledger j WHERE j.owner=:owner AND j.amount>0
    """]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_payouts'").fetchone():
        back = payout_cases.has_results(db)
        mark = "EXISTS(SELECT 1 FROM payout_results WHERE payout=p.id AND kind='refund')" if back else '0'
        sources.extend([f"""
            SELECT id*3+1, created, 'withdraw', -amount, NULL, id, state, NULL, NULL, NULL, NULL, {mark}
            FROM live_payouts p WHERE owner=:owner
        """, """
            SELECT id*3+2, updated, 'refund', amount, NULL, id, state, NULL, NULL, NULL, NULL, 0
            FROM live_payouts WHERE owner=:owner AND state IN ('cancelled','declined')
        """])
        if back:
            # An app from before this accepts a returned payout only when it was cancelled or declined.
            sources.append("""
            SELECT p.id*3+2, x.happened, 'refund', p.amount, NULL, p.id, 'declined', NULL, NULL, NULL, NULL, 1
            FROM payout_results x JOIN live_payouts p ON p.id=x.payout WHERE p.owner=:owner AND x.kind='refund'
        """)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='live_board_rows'").fetchone():
        sources.append("""
            SELECT id+1000000000000000, happened, 'prize', prize, NULL, NULL, NULL, NULL, month, place, NULL, 0
            FROM live_board_rows WHERE owner=:owner AND prize>0
        """)
    # Keyset pagination keeps rows stable even when several postings share a second.
    sql = 'WITH movements AS (' + ' UNION ALL '.join(sources) + """)
        SELECT * FROM movements
        WHERE (:before IS NULL OR (happened,movement_id) <
              (SELECT happened,movement_id FROM movements WHERE movement_id=:before))
          AND (:filter='cash' OR (:filter='in' AND delta_vnd>0) OR (:filter='out' AND delta_vnd<0))
        ORDER BY happened DESC,movement_id DESC LIMIT :size"""
    rows = db.execute(sql,dict(owner=owner,before=before,filter=group,size=PAGE_SIZE+1)).fetchall()
    items = [dict(row) for row in rows[:PAGE_SIZE]]
    keys = [item.pop('checkout') for item in items]
    # An order under review or credited to someone else keeps only the payment code.
    codes = order_fees.references(db, [key for key, item in zip(keys, items) if item['order_event']])
    for key, item in zip(keys, items):
        item['order_ref'] = codes.get(key)
        if not item.pop('refunded'):
            continue
        item['refunded'] = True
    # A transfer that did not arrive is reported from here, so say whether a report exists.
    sent = {item['payout_id']: item for item in items if item['kind'] == 'withdraw' and item['state'] == 'paid'}
    if sent:
        for row in payout_cases.attach(db, [dict(r) for r in db.execute(
                f"SELECT id,state,amount,updated FROM live_payouts WHERE id IN ({','.join('?'*len(sent))})", list(sent))]):
            sent[row['id']].update(reported='case' in row, can_report=row['can_report'])
    return dict(group=group,items=items,
                next_cursor=str(items[-1]['movement_id']) if len(rows)>PAGE_SIZE else None)


def attach_estimates(db, owner, items):
    """Include only estimate changes, with an extra row to indicate truncation."""
    for item in items:
        rows = db.execute("""
            WITH snapshots AS (
                SELECT e.event_id,e.happened,e.amount,e.kind,e.purchase,
                       lag(e.amount) OVER (ORDER BY e.event_id) AS previous,
                       lag(e.event_id) OVER (ORDER BY e.event_id) AS prior
                FROM live_order_events e JOIN live_orders o USING(checkout)
                JOIN live_links l USING(tag)
                WHERE e.checkout=? AND l.owner=? AND o.disputed=0 AND e.kind!='settled'
            )
            SELECT happened,amount,previous,kind,purchase FROM snapshots
            WHERE prior IS NULL OR amount IS NOT previous OR kind='restored'
            ORDER BY event_id DESC LIMIT 11
        """,(item['checkout_id'],owner)).fetchall()
        item['estimate_history'] = [dict(r) for r in rows[:10]]
        item['older_estimates'] = len(rows)>10
