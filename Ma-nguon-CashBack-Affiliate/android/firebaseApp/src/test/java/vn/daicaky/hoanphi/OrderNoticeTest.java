package vn.daicaky.hoanphi;

import java.time.Instant;
import java.time.LocalDate;
import java.util.Collections;
import static org.junit.Assert.*;
import org.junit.Test;

public class OrderNoticeTest {
    private OrderNotice event(String kind, String status, Long amount) {
        long time = "existing".equals(kind) ? 0 : Instant.parse("2026-12-12T17:05:00Z").getEpochSecond();
        return new OrderNotice(25, kind, status, amount, time, "012345", "Áo");
    }

    @Test public void dayRollsOverAtMidnightInVietnam() {
        OrderNotice n = event("new", "pending", 733L);
        LocalDate day = LocalDate.of(2026,12,13);
        assertEquals("00:05", n.time());
        assertEquals("Hôm nay", n.day(day));
        assertEquals("Hôm qua", n.day(day.plusDays(1)));
        assertEquals("13/12/2026", n.day(day.plusDays(3)));
    }

    @Test public void initialOrdersAreNotNewUnreadAlerts() {
        OrderNotice n = event("existing", "pending", null);
        assertFalse(n.unread(Collections.emptySet()));
        assertEquals("Trước đây", n.day(LocalDate.of(2026,12,13)));
        assertEquals("", n.time());
        assertEquals("Chờ số liệu hoa hồng", n.summary(false));
    }

    @Test public void openedStateIsPerEventAndRespectsHiddenAmounts() {
        OrderNotice n = event("amount", "paid", 733L);
        assertTrue(n.unread(Collections.singleton("24")));
        assertFalse(n.unread(Collections.singleton("25")));
        assertTrue(n.summary(false).contains("733"));
        assertFalse(n.summary(true).contains("733"));
        assertEquals("Điều chỉnh tiền hoàn", n.title());
    }

    @Test public void completionNeverClaimsApprovalOrPayout() {
        OrderNotice done = event("status", "completed", 733L);
        assertEquals("Đơn mua đã hoàn thành", done.title());
        assertTrue(done.summary(false).startsWith("Hoàn dự kiến"));
        assertEquals("Cập nhật hoa hồng", event("commission", "completed", 733L).title());
        OrderNotice cancelled = event("status", "cancelled", 0L);
        assertEquals("Đơn hàng đã hủy",cancelled.title());
        assertEquals("Đơn này không được hoàn tiền",cancelled.summary(false));
    }

    @Test public void rejectsInvalidEvents() {
        assertThrows(IllegalArgumentException.class, () -> event("bogus", "pending", 0L));
        assertThrows(IllegalArgumentException.class, () -> event("new", "pending", -1L));
        assertThrows(IllegalArgumentException.class, () -> event("new", "unknown", 0L));
        assertThrows(IllegalArgumentException.class,
                () -> new OrderNotice(1, "new", "pending", 0L, 0, "22", "Áo"));
    }

    @Test public void aRefusedOrderLeavesWithAllItsNotices() {
        OrderNotice first = new OrderNotice(9,"new","paid",null,1L,"AAAAAA","Áo"),
                other = new OrderNotice(8,"new","paid",null,1L,"BBBBBB","Áo"),
                later = new OrderNotice(7,"commission","paid",500L,1L,"AAAAAA","Áo"),
                sameEnd = new OrderNotice(6,"new","paid",null,1L,"AAAAAA","Giày");
        java.util.List<OrderNotice> feed = java.util.List.of(first,other,later,sameEnd);
        assertEquals(java.util.List.of(other,sameEnd),OrderNotice.without(feed,"7"));
        assertEquals(feed,OrderNotice.without(feed,"1"));
    }
}
