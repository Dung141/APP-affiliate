"""Append-only LIVE journal. The source receipts remain independently reconcilable."""
from dataclasses import dataclass, field
import time

from .order_inbox import approved

SCHEMA = """
CREATE TABLE IF NOT EXISTS live_ledger(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    checkout TEXT NOT NULL REFERENCES live_credits(checkout),
    batch TEXT NOT NULL REFERENCES live_settlements(batch),
    owner INTEGER NOT NULL REFERENCES live_users(owner),
    kind TEXT NOT NULL CHECK(kind IN ('credit','hold','restore')),
    amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>=0),
    reason TEXT NOT NULL,
    happened INTEGER NOT NULL,
    actor INTEGER REFERENCES live_users(owner),
    CHECK((kind='credit' AND ((reason='approved') = (actor IS NULL))) OR (kind!='credit' AND actor IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS ledger_once ON live_ledger(checkout) WHERE kind='credit';
CREATE INDEX IF NOT EXISTS ledger_checkout ON live_ledger(checkout,id);
CREATE INDEX IF NOT EXISTS ledger_owner ON live_ledger(owner,id);
CREATE INDEX IF NOT EXISTS ledger_batch ON live_ledger(batch,id);

CREATE TRIGGER IF NOT EXISTS ledger_no_update BEFORE UPDATE ON live_ledger
BEGIN SELECT RAISE(ABORT,'immutable journal'); END;
CREATE TRIGGER IF NOT EXISTS ledger_no_delete BEFORE DELETE ON live_ledger
BEGIN SELECT RAISE(ABORT,'immutable journal'); END;
CREATE TRIGGER IF NOT EXISTS ledger_guard BEFORE INSERT ON live_ledger
WHEN EXISTS(SELECT 1 FROM live_ledger WHERE id=NEW.id)
  OR NOT EXISTS (
    SELECT 1 FROM live_credits c JOIN live_settlements s USING(batch)
    WHERE c.checkout=NEW.checkout AND c.owner=NEW.owner AND c.batch=NEW.batch AND c.share=NEW.amount
      AND (NEW.kind!='credit' OR (NEW.actor IS s.actor AND NEW.happened=s.confirmed))
  )
  OR NOT (CASE COALESCE((SELECT kind FROM live_ledger WHERE checkout=NEW.checkout ORDER BY id DESC LIMIT 1),'')
          WHEN '' THEN NEW.kind='credit'
          WHEN 'hold' THEN NEW.kind='restore'
          ELSE NEW.kind='hold' END)
BEGIN SELECT RAISE(ABORT,'invalid journal entry'); END;

CREATE TRIGGER IF NOT EXISTS ledger_on_credit AFTER INSERT ON live_credits
BEGIN
    INSERT INTO live_ledger(checkout,batch,owner,kind,amount,reason,happened,actor)
    SELECT NEW.checkout,NEW.batch,NEW.owner,'credit',NEW.share,CASE WHEN actor IS NULL THEN 'approved' ELSE 'confirmed' END,confirmed,actor
    FROM live_settlements WHERE batch=NEW.batch;
END;
"""

REASONS = {
    'approved': 'Tự động cộng ví theo hoa hồng hợp lệ',
    'confirmed': 'Admin xác nhận tiền về',
    'opening': 'Biên nhận trước khi mở sổ',
    'dispute': 'Mất dấu đơn hoặc sai liên kết',
    'cancelled': 'Đơn bị hủy',
    'purchase': 'Trạng thái đơn thay đổi',
    'approval': 'Hoa hồng không còn được duyệt',
    'amount': 'Hoa hồng hoặc tiền hoàn thay đổi',
    'details': 'Chi tiết tính tiền không khớp',
    'matched': 'Đã khớp lại biên nhận gốc',
}


def initialize(db, positions):
    """Import pre-journal receipts just once, without issuing new credits or notices."""
    with db:
        db.executescript('BEGIN IMMEDIATE;\n' + SCHEMA)
        if not db.execute("SELECT 1 FROM runtime WHERE key='journal_v1'").fetchone():
            db.execute("""INSERT INTO live_ledger(checkout,batch,owner,kind,amount,reason,happened,actor)
                          SELECT c.checkout,c.batch,c.owner,'credit',c.share,'opening',s.confirmed,s.actor
                          FROM live_credits c JOIN live_settlements s USING(batch)
                          ORDER BY s.confirmed,c.rowid""")
            db.execute("INSERT INTO runtime(key,value) VALUES('journal_v1','1')")
            reconcile(db, positions)


def reason(row):
    if row['disputed'] or any(row[k] != row['original_'+k] for k in ('owner','tag')):
        return 'dispute'
    if row['status'] == 'cancelled':
        return 'cancelled'
    if row['status'] != 'completed':
        return 'purchase'
    if not approved(row['commission_status']):
        return 'approval'
    if any(row[k] != row['original_'+k] for k in ('net','share','bps')):
        return 'amount'
    return 'details'


def reconcile(db, positions):
    """Run in the same transaction as the complete provider snapshot."""
    if not db.in_transaction:
        raise RuntimeError('journal requires an active transaction')
    previous = {r['checkout']: r['kind'] for r in db.execute("""
        SELECT checkout,kind FROM live_ledger WHERE id IN
        (SELECT MAX(id) FROM live_ledger GROUP BY checkout)""")}
    now = int(time.time())
    for row, ok in positions:
        last = previous.get(row['checkout'])
        if last is None or (last != 'hold') == ok:
            continue
        db.execute("""INSERT INTO live_ledger(checkout,batch,owner,kind,amount,reason,happened)
                      VALUES(?,?,?,?,?,?,?)""",
                   (row['checkout'], row['batch'], row['original_owner'], 'restore' if ok else 'hold',
                    row['original_share'], 'matched' if ok else reason(row), now))


@dataclass
class Audit:
    credited: int = 0
    held: int = 0
    available: int = 0
    wallet: int = 0
    orders: int = 0
    reviews: int = 0
    issues: set[str] = field(default_factory=set)

    @property
    def balanced(self):
        return not self.issues and self.credited == self.available + self.held and self.available == self.wallet


def audit(db, positions, owner=None):
    """Compare the journal per checkout with original settlements AND live wallet eligibility."""
    result = Audit()
    scope = '' if owner is None else ' WHERE c.owner=?'
    args = () if owner is None else (owner,)
    originals = {r['checkout']: r for r in db.execute("""
        SELECT c.*,s.actor,s.confirmed FROM live_credits c LEFT JOIN live_settlements s USING(batch)
    """ + scope, args)}
    bad_batches = {r[0] for r in db.execute("""
        SELECT s.batch FROM live_settlements s LEFT JOIN live_credits c USING(batch)
        GROUP BY s.batch HAVING count(c.checkout)=0 OR (s.received IS NOT NULL AND
            (sum(c.net)!=s.received+s.deductions OR sum(c.share)>s.received))""")}
    if owner is None:
        result.issues.update('Kỳ ' + batch for batch in bad_batches)
    states = {}
    for event in db.execute('SELECT * FROM live_ledger c' + scope + ' ORDER BY id', args):
        key, kind, amount = event['checkout'], event['kind'], event['amount']
        credit = originals.get(key)
        last = states.get(key)
        expected = 'credit' if not last else 'restore' if last == 'hold' else 'hold'
        if (not credit or expected != kind or amount != credit['share']
                or event['batch'] != credit['batch'] or event['owner'] != credit['owner']
                or event['batch'] in bad_batches or event['reason'] not in REASONS
                or (kind == 'credit' and (event['actor'] != credit['actor']
                                         or event['happened'] != credit['confirmed']))):
            result.issues.add(key)
        if kind == 'credit':
            result.credited += amount
        else:
            result.held += amount if kind == 'hold' else -amount
        result.available += -amount if kind == 'hold' else amount
        states[key] = kind
    result.orders = len(originals)
    checked = set()
    for row, ok in positions:
        key = row['checkout']
        checked.add(key)
        if ok:
            result.wallet += row['share']
        else:
            result.reviews += 1
        if key not in states or (states[key] != 'hold') != ok:
            result.issues.add(key)
    result.issues.update(originals.keys() ^ checked)
    result.issues.update(states.keys() ^ checked)
    return result
