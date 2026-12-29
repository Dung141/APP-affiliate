package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class OrderTextTest {
    @Test public void rejectPartialCommissionFromOldApi() {
        assertFalse(OrderText.showGross(306L,1040L));
        assertFalse(OrderText.showGross(null,1040L));
        assertTrue(OrderText.showGross(1040L,1040L));
        assertTrue(OrderText.showGross(1075L,1040L));
        assertTrue(OrderText.showGross(0L,0L));
    }

    @Test public void orderSummaryUsesRecordedDayAndMasksBothAmounts() {
        long time = java.time.Instant.parse("2026-12-12T18:25:00Z").getEpochSecond();
        assertEquals("12.753 đ · Đặt 12/12/2026", OrderText.subtitle(12753L,false,time,time-86400,"1"));
        assertEquals("•••••• · Đặt 12/12/2026", OrderText.subtitle(12753L,true,0,time-86400,"1"));
        assertEquals("12.753 đ · Ghi nhận 13/12/2026", OrderText.subtitle(12753L,false,time,0,"1"));
        assertEquals("#…456789",OrderText.subtitle(null,false,0,0,"123456789"));
        assertEquals("+733 đ",OrderText.refund(733L,false));
        assertEquals("0 đ",OrderText.refund(0L,false));
        assertEquals("••••••",OrderText.refund(733L,true));
        assertEquals("Chờ số liệu",OrderText.refund(null,false));
    }

    @Test public void reviewIsNotPayment() {
        assertEquals("Chờ duyệt",OrderText.stage("paid"));
        assertEquals("Chờ thanh toán",OrderText.stage("unpaid"));
        assertEquals("Không hoàn",OrderText.stageTime("cancelled",0));
        assertEquals("Chưa có giờ",OrderText.stageTime("completed",0));
        assertEquals("01/01 · 07:00",OrderText.stageTime("completed",1767225600L));
        assertTrue(OrderText.stageTime("pending",0).contains("7–15"));
        assertThrows(IllegalArgumentException.class, () -> OrderText.stage("unknown"));
    }

    @Test public void timelineUsesVietnamTimeAndNeverInventsDates() {
        assertEquals("01/01 · 07:00",OrderText.moment(1767225600L));
        assertEquals("Chưa có giờ",OrderText.moment(0));
    }

    @Test public void feesAreMaskedAndZeroIsNotNegative() {
        assertEquals("−17 đ",OrderText.deduction(17L,false));
        assertEquals("0 đ",OrderText.deduction(0L,false));
        assertEquals("••••••",OrderText.deduction(17L,true));
        assertEquals("Chờ số liệu",OrderText.deduction(null,false));
    }
    @Test public void searchByVisibleDigitsOnly() {
        assertTrue(OrderText.matches("#…456789", "123456789", null, "Áo"));
        assertTrue(OrderText.matches("789", "123456789", null, "Áo"));
        assertFalse(OrderText.matches("123456789", "123456789", null, "Áo"));
        assertFalse(OrderText.matches("123", "123456789", null, "Áo"));
    }
    @Test public void searchVietnameseNames() {
        assertTrue(OrderText.matches(OrderText.normalize("  dien THOAI "), "12", null, "Điện thoại"));
        assertTrue(OrderText.matches(OrderText.normalize("ĐỎ"), "12", null, "Áo đỏ"));
        assertFalse(OrderText.matches("giay", "12", null, "Áo đỏ"));
        assertTrue(OrderText.matches("", "12", null, "Áo đỏ"));
    }
    @Test public void everyUpdateOfAnEstimateHasAName() {
        assertEquals("Mới ghi nhận",OrderText.change("pending","estimate",null,null));
        assertEquals("Ghi nhận dự kiến",OrderText.change("pending","estimate",null,733L));
        assertEquals("Điều chỉnh",OrderText.change("completed","estimate",733L,700L));
        assertEquals("Điều chỉnh",OrderText.change("pending","estimate",733L,null));
        assertEquals("Ghi nhận lại",OrderText.change("pending","restored",0L,733L));
        assertEquals("Đơn bị hủy",OrderText.change("cancelled","restored",733L,0L));
    }

    @Test public void estimateHidesAmountsAndPreservesMissingData() {
        assertEquals("—", OrderText.estimate(null, false));
        assertEquals("0 đ", OrderText.estimate(0L, false));
        assertEquals("••••••", OrderText.estimate(15000L, true));
        assertEquals("••••••", OrderText.estimate(null, true));
    }
    @Test public void expectedMoneyIsUnknownUntilAnOrderIsCounted() {
        assertEquals("—", OrderText.expected(null, 0, false));
        assertEquals("0 đ", OrderText.expected(733L, 0, false));
        assertEquals("2.100 đ", OrderText.expected(2833L, 2100, false));
        assertEquals("••••••", OrderText.expected(2833L, 2100, true));
    }
    @Test public void distinguishNullFromZero() {
        assertEquals("0 đ",OrderText.amount(0L,false));
        assertEquals("Chờ số liệu",OrderText.amount(null,false));
        assertEquals("Chưa có dữ liệu",OrderText.total(null,0,0,false));
        assertEquals("Chưa có đơn được tính",OrderText.total(null,0,1,false));
        assertEquals("Chờ số liệu",OrderText.total(null,3,1,false));
    }
    @Test public void redactAmounts() {
        assertEquals("••••••",OrderText.total(12000L,1,9,true));
        assertEquals("••••••",OrderText.amount(123L,true));
        assertEquals("#…456789",OrderText.reference("123456789"));
    }
    @Test public void purchaseIsNotCashback() {
        assertEquals("Đã thanh toán, đang chờ duyệt",OrderText.label("paid"));
        // The reader is the customer, so no label talks about them as "khách".
        for (String status : new String[]{"paid","unpaid","pending","completed","cancelled"})
            assertFalse(OrderText.label(status).toLowerCase(java.util.Locale.ROOT).contains("khách"));
        assertEquals(OrderText.label("unpaid"),OrderText.stage("unpaid"));
        assertEquals("Đơn mua đã hoàn thành",OrderText.label("completed"));
        assertEquals("Đã hủy",OrderText.label("cancelled"));
        assertThrows(IllegalArgumentException.class, () -> OrderText.label("unknown"));
    }
    @Test public void listHeadingCountsOnlyAFullyLoadedList() {
        assertEquals("Đơn của bạn · 4 đơn",OrderText.heading(0,4));
        assertEquals("Đã hủy · 0 đơn",OrderText.heading(3,0));
        assertEquals("Đơn của bạn",OrderText.heading(0,-1));
    }
    @Test public void staleAmountsSayWhenTheyWereLoaded() {
        long stamp = java.time.Instant.parse("2026-12-25T02:12:00Z").getEpochSecond();
        assertEquals("Số tiền đang hiện được tải lúc 25/12/2026 · 09:12.",OrderText.age(stamp));
    }
    @Test public void nothingOnItsWayDoesNotLookLikeWaitingMoney() {
        assertEquals(Tone.MUTED,Tone.waiting(0));
        assertEquals(Tone.WAIT,Tone.waiting(1));
        assertEquals(Tone.waiting(0).amount(true),Tone.waiting(1).amount(true));
    }
    @Test public void correctTimeZone() {
        long stamp = java.time.Instant.parse("2026-12-12T18:25:00Z").getEpochSecond();
        assertEquals("Đồng bộ lúc 13/12/2026 · 01:25", OrderText.sync(stamp));
        assertTrue(OrderText.sync(0).contains("Chưa"));
    }

    @Test public void listsUseTheShopeeCodeAndFallBackToThePayment() {
        assertEquals("X7K2QP",OrderText.tail("482913","X7K2QP"));
        assertEquals("482913",OrderText.tail("482913",null));
        assertEquals("482913",OrderText.tail("482913",""));
        // No break between the word, the dots and the code.
        assertEquals("Đơn\u00a0…\u2060X7K2QP",OrderText.code("X7K2QP"));
        assertTrue(OrderText.validTail("X7K2QP") && OrderText.validTail("482913"));
        assertFalse(OrderText.validTail("") || OrderText.validTail("null") || OrderText.validTail("1234567"));
    }

    @Test public void searchAcceptsTheCodeAsItIsShown() {
        String code = "251220ABX7K2QP";
        for (String typed : new String[]{"Đơn …X7K2QP","…x7k2qp","251220ABX7K2QP","7k2"})
            assertTrue(typed,OrderText.matches(OrderText.normalize(typed),"99482913",code,"Áo"));
        assertFalse(OrderText.matches("x7k2qp","99482913",null,"Áo"));
        assertFalse(OrderText.matches("…","99482913",code,"Áo"));
        assertTrue(OrderText.matches(OrderText.normalize("Đơn vị đo"),"1",code,"Bộ đơn vị đo"));
    }
}
