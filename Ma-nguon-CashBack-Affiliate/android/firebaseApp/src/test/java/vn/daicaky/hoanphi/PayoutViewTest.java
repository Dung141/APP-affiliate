package vn.daicaky.hoanphi;

import java.util.List;
import java.util.Map;
import org.junit.Test;
import static org.junit.Assert.*;

public class PayoutViewTest {
    // 23/12/2026 11:05 in Vietnam.
    private static final long AT = 1797998700L;

    private static List<String> titles(PayoutView view) {
        return view.done.stream().map(PayoutView.Step::title).toList();
    }

    @Test public void recordedStepsKeepTheirTimes() {
        PayoutView view = new PayoutView("paid",AT,AT+900,Map.of("pending",AT,"processing",AT+60,
                "transferring",AT+120,"uncertain",AT+300,"paid",AT+900));
        assertEquals(List.of("Đã gửi lệnh rút","Đã tiếp nhận","Bắt đầu chuyển khoản","Kiểm tra giao dịch"),titles(view));
        assertEquals(AT+60,view.done.get(1).when());
        assertEquals(new PayoutView.Step("Đã chuyển khoản",AT+900),view.end());
        assertTrue(view.next.isEmpty());
        assertEquals(4,view.filled);
    }

    @Test public void missingTimesAreNotInvented() {
        PayoutView view = new PayoutView("transferring",AT,AT+120,Map.of());
        assertEquals(List.of("Đã gửi lệnh rút","Đã tiếp nhận","Bắt đầu chuyển khoản"),titles(view));
        assertEquals(0,view.done.get(1).when());
        assertEquals("",PayoutView.time(0,AT));
        assertEquals(AT+120,view.done.get(2).when());
        assertNull(view.end());
    }

    @Test public void uncertainTransferStartNeedsARecord() {
        // The 0.35 migration moved processing payouts here because their QR may have been used.
        PayoutView old = new PayoutView("uncertain",AT,AT+300,Map.of("pending",AT,"processing",AT+60,"uncertain",AT+300));
        assertEquals(List.of("Đã gửi lệnh rút","Đã tiếp nhận"),titles(old));
        PayoutView settled = new PayoutView("paid",AT,AT+900,
                Map.of("pending",AT,"processing",AT+60,"uncertain",AT+300,"paid",AT+900));
        assertEquals(List.of("Đã gửi lệnh rút","Đã tiếp nhận","Kiểm tra giao dịch"),titles(settled));
        PayoutView known = new PayoutView("uncertain",AT,AT+300,Map.of("processing",AT+60,"transferring",AT+120));
        assertEquals("Bắt đầu chuyển khoản",titles(known).get(2));
    }

    @Test public void returnedMoneyHasItsOwnPath() {
        PayoutView cancelled = new PayoutView("cancelled",AT,AT+60,Map.of("pending",AT,"cancelled",AT+60));
        assertEquals(List.of("Đã gửi lệnh rút"),titles(cancelled));
        assertEquals("Bạn đã hủy lệnh",cancelled.end().title());
        PayoutView declined = new PayoutView("declined",AT,AT+60,Map.of());
        assertEquals(List.of("Đã gửi lệnh rút"),titles(declined));
        for (PayoutView view : List.of(cancelled,declined)) {
            assertEquals("Đã trả về ví",view.where);
            assertEquals(view.parts,view.filled);
            assertTrue(view.next.isEmpty());
            assertFalse(view.open());
        }
    }

    @Test public void openPayoutsStillHoldTheMoney() {
        for (String state : List.of("pending","processing","transferring","uncertain")) {
            PayoutView view = new PayoutView(state,AT,AT,Map.of());
            assertTrue(view.open());
            assertNull(view.end());
            assertTrue(view.where.startsWith("Đang giữ"));
            assertFalse(view.next.isEmpty());
            assertTrue(view.filled < view.parts);
        }
        PayoutView unknown = new PayoutView("new_state",AT,AT,Map.of());
        assertTrue(unknown.open());
        assertEquals("Cần kiểm tra",unknown.where);
        assertFalse(unknown.explanation.isEmpty());
    }

    @Test public void anotherDayShowsItsDate() {
        assertEquals("11:06",PayoutView.time(AT+60,AT));
        assertEquals("24/12 · 11:05",PayoutView.time(AT+86400,AT));
        assertEquals("23/12 · 11:05",PayoutView.shortTime(AT));
    }

    @Test public void bankMarksAreNeverGuessed() {
        assertEquals("VCB",PayoutView.mark("Vietcombank"));
        assertEquals("MB",PayoutView.mark("MBBank"));
        assertEquals("",PayoutView.mark("Ngân hàng khác"));
        for (String bank : RecipientText.banks()) assertTrue(PayoutView.mark(bank).length() <= 4);
    }

    @Test public void onlyOneNewPayoutIsOpenedAfterSending() {
        assertEquals(9,PayoutView.added(java.util.Set.of(7L,8L),List.of(9L,8L,7L)));
        assertEquals(1,PayoutView.added(java.util.Set.of(),List.of(1L)));
        // The oldest payout leaves the list of 30 when a new one arrives.
        assertEquals(9,PayoutView.added(java.util.Set.of(7L,8L),List.of(9L,8L)));
        assertEquals(0,PayoutView.added(java.util.Set.of(8L),List.of(8L)));
        assertEquals(0,PayoutView.added(java.util.Set.of(8L),List.of(10L,9L,8L)));
    }
}
