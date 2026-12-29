package vn.daicaky.hoanphi;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Set;
import org.junit.Test;
import static org.junit.Assert.*;

public class PayoutNoticesTest {
    private static PayoutNotices.Update update(long event, long payout) { return new PayoutNotices.Update(event,payout); }

    private final List<PayoutNotices> groups = PayoutNotices.group(List.of(
            update(9,31),update(8,28),update(7,31),update(6,31),update(5,27)));

    @Test public void oneRowPerWithdrawalKeepsTheNewestFirst() {
        assertEquals(List.of(31L,28L,27L),groups.stream().map(PayoutNotices::payout).toList());
        assertEquals(List.of("payout-9","payout-7","payout-6"),groups.get(0).keys());
        assertEquals("payout-9",groups.get(0).latest());
        assertEquals(3,groups.get(0).updates(Set.of()));
        assertTrue(PayoutNotices.group(List.of()).isEmpty());
    }

    @Test public void onlyTheNewestUpdateDecidesWhetherItIsRead() {
        PayoutNotices group = groups.get(0);
        assertTrue(group.unread(Set.of("payout-7","payout-6")));
        assertFalse(group.unread(Set.of("payout-9")));
    }

    @Test public void aNewStatusReturnsAfterTheRowWasDeleted() {
        InboxSelection selection = new InboxSelection();
        PayoutNotices before = PayoutNotices.group(List.of(update(7,31),update(6,31))).get(0);
        selection.dismiss(Set.copyOf(before.keys()),Set.copyOf(before.keys()));
        assertFalse(before.visible(selection.dismissed));
        assertTrue(groups.get(0).visible(selection.dismissed));
        assertEquals(1,groups.get(0).updates(selection.dismissed));
        selection.restore();
        assertTrue(before.visible(selection.dismissed));
    }

    @Test public void moneyOutAndMoneyBackLookDifferent() {
        String money = OrderText.amount(20000L,false);
        for (String state : List.of("pending","processing","transferring","uncertain","paid")) {
            assertEquals("−" + money,PayoutNotices.value(state,20000,false));
            assertEquals(Tone.OUT,PayoutNotices.money(state));
        }
        for (String state : List.of("declined","cancelled")) {
            assertEquals("+" + money,PayoutNotices.value(state,20000,false));
            assertEquals(Tone.CREDIT,PayoutNotices.money(state));
        }
        assertEquals(PayoutNotices.value("paid",20000,true),PayoutNotices.value("declined",20000,true));
        assertEquals(Tone.DANGER,PayoutNotices.icon("declined"));
        assertEquals(Tone.OUT,PayoutNotices.icon("paid"));
        assertEquals(Tone.WAIT,PayoutNotices.icon("uncertain"));
    }

    @Test public void timesDropTheDateOnlyToday() {
        long when = Instant.parse("2026-12-24T18:18:00Z").getEpochSecond();
        assertEquals("01:18",OrderText.recent(when,LocalDate.of(2026,12,25)));
        assertEquals("25/12 · 01:18",OrderText.recent(when,LocalDate.of(2026,12,26)));
        assertEquals("25/12/2026 · 01:18",OrderText.recent(when,LocalDate.of(2027,1,2)));
        assertEquals("",OrderText.recent(0,LocalDate.of(2026,12,26)));
    }
}
