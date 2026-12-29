package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class OrderCreditTest {
    @Test public void onlyCreditedMoneyIsGreen() {
        for (String purchase : new String[]{"pending","paid","unpaid","completed","cancelled"})
            for (String credit : new String[]{"","settling","review","available"})
                for (Long amount : new Long[]{null,0L,733L}) {
                    boolean green = OrderCredit.of(purchase,credit,amount).money == Tone.CREDIT;
                    assertEquals(purchase + "/" + credit, purchase.equals("completed") && credit.equals("available"), green);
                }
    }

    @Test public void completedPurchaseSaysWhereTheMoneyIs() {
        assertEquals("Đã vào ví",OrderCredit.of("completed","available",733L).label("completed"));
        assertEquals("Tạm giữ",OrderCredit.of("completed","review",733L).label("completed"));
        assertEquals("Chờ đối soát",OrderCredit.of("completed","settling",733L).label("completed"));
        // The wallet still counts a commission without approval as "Chờ duyệt".
        assertEquals("Chờ duyệt",OrderCredit.of("completed","",733L).label("completed"));
        assertEquals("Hoàn thành",OrderCredit.of("completed","",null).label("completed"));
        // An order without cashback is never credited, so it must not look like it is waiting.
        assertEquals("Hoàn thành",OrderCredit.of("completed","",0L).label("completed"));
    }

    @Test public void otherPurchasesKeepTheirStatus() {
        assertEquals("Chờ duyệt",OrderCredit.of("pending","",733L).label("pending"));
        assertEquals("Chờ thanh toán",OrderCredit.of("unpaid","",null).label("unpaid"));
        assertEquals("Tạm giữ",OrderCredit.of("pending","review",733L).label("pending"));
        assertEquals("Đã hủy",OrderCredit.of("cancelled","review",0L).label("cancelled"));
        // Red is kept for things that went wrong.
        assertEquals(Tone.MUTED,OrderCredit.of("cancelled","",0L).badge);
    }

    @Test public void nothingToReceiveDoesNotLookLikeWaiting() {
        assertEquals(Tone.MUTED,OrderCredit.of("pending","",0L).money(0L));
        assertEquals(Tone.WAIT,OrderCredit.of("pending","",733L).money(733L));
        // Without a figure the customer is still waiting for one.
        assertEquals(Tone.WAIT,OrderCredit.of("pending","",null).money(null));
        assertEquals(Tone.CREDIT,OrderCredit.of("completed","available",733L).money(733L));
        assertEquals(Tone.MUTED,OrderCredit.of("cancelled","",0L).money(0L));
    }

    @Test public void hiddenAmountsShareOneColour() {
        for (OrderCredit credit : OrderCredit.values())
            assertEquals(Tone.OUT.text,credit.money.amount(true));
    }

    @Test public void detailsNeverSayCreditedMoneyIsWaiting() {
        OrderCredit credited = OrderCredit.of("completed","available",733L);
        assertEquals("Đã vào ví",credited.heading());
        assertEquals("",credited.note("completed",true));
        OrderCredit settling = OrderCredit.of("completed","settling",733L);
        assertEquals("Tiền hoàn dự kiến",settling.heading());
        assertEquals("Đang chờ Shopee đối soát. Số tiền có thể thay đổi.",settling.note("completed",true));
        // Without approval the list says "Chờ duyệt", so the details must not say it is being settled.
        for (String purchase : new String[]{"completed","pending","paid"})
            assertEquals("Đang chờ duyệt hoa hồng. Số tiền có thể thay đổi.",
                    OrderCredit.of(purchase,"",733L).note(purchase,true));
        assertEquals("Đang chờ số liệu hoa hồng.",OrderCredit.of("pending","",null).note("pending",false));
        assertTrue(OrderCredit.of("unpaid","",733L).note("unpaid",true).contains("chưa được thanh toán"));
        // The wallet holds what it credited, which can differ from the estimate shown here.
        OrderCredit review = OrderCredit.of("completed","review",733L);
        assertEquals("Tiền hoàn dự kiến",review.heading());
        assertTrue(review.note("completed",true).contains("tạm giữ"));
        assertEquals("Tiền hoàn",OrderCredit.of("cancelled","",0L).heading());
        assertTrue(OrderCredit.of("completed","",0L).note("completed",true).contains("không có tiền hoàn"));
    }
}
