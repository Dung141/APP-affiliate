package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class WalletEntryTest {
    @Test public void receiptIsAMoveAndHiddenEverywhere() {
        WalletFunds funds = new WalletFunds(733, 1, 0, 1500, 600, 1);
        assertEquals("733 đ", funds.display(false));
        assertFalse(funds.display(true).contains("733"));
        assertEquals("733 đ", funds.received(false));
        assertFalse(funds.received(true).contains("733"));
        assertEquals(2100, funds.expected());
        assertThrows(IllegalArgumentException.class, () -> new WalletFunds(733,0,0,0,0,0));
        assertThrows(IllegalArgumentException.class, () -> new WalletFunds(733,1,0,0,-1,0));
        // A prize raises the balance above the cashback credited from orders, never by more than itself.
        WalletFunds prize = new WalletFunds(833,1,0,0,0,0,733,100);
        assertEquals("833 đ",prize.display(false));
        assertEquals("733 đ",prize.received(false));
        assertEquals("833 đ",prize.total(false));
        new WalletFunds(100,0,1,0,0,0,0,100);
        assertThrows(IllegalArgumentException.class, () -> new WalletFunds(834,1,0,0,0,0,733,100));
        assertThrows(IllegalArgumentException.class, () -> new WalletFunds(733,1,0,0,0,0,733,-1));
        OrderNotice settled = event("settled", "completed", 733L);
        assertEquals("money",settled.category());
        assertFalse(settled.summary(true).contains("733"));
        assertTrue(settled.title().contains("đối soát"));
        WalletEntry change = new WalletEntry(settled,733L,0L);
        assertEquals(0,change.direction());
        assertTrue(change.description(false).contains("khả dụng"));
    }

    private OrderNotice event(String kind, String status, Long amount) {
        return new OrderNotice(1,kind,status,amount,kind.equals("existing") ? 0 : 1767225600L,"001122","Áo");
    }

    @Test public void baselineAndRestoredAreNotNewCredits() {
        WalletEntry before = new WalletEntry(event("existing","pending",733L),null,null);
        assertEquals("733 đ", before.value(false));
        assertEquals(0, before.direction());
        WalletEntry restored = new WalletEntry(event("restored","paid",800L),733L,null);
        assertEquals(0,restored.direction());
        assertThrows(IllegalArgumentException.class,
                () -> new WalletEntry(before.event(),null,733L));
    }

    @Test public void comparesAmountsForOneCheckout() {
        WalletEntry raised = new WalletEntry(event("amount","pending",733L),500L,233L);
        assertEquals("+233 đ",raised.value(false));
        assertEquals("500 đ → 733 đ",raised.description(false));
        WalletEntry cancelled = new WalletEntry(event("status","cancelled",0L),733L,-733L);
        assertEquals("−733 đ",cancelled.value(false));
        assertEquals(-1,cancelled.direction());
        assertFalse(cancelled.description(true).contains("733"));
        assertFalse(cancelled.value(true).contains("733"));
        assertThrows(IllegalArgumentException.class,
                () -> new WalletEntry(raised.event(),500L,733L));
    }

    @Test public void purchaseStatusDoesNotDoubleCount() {
        WalletEntry completed = new WalletEntry(event("status","completed",733L),733L,0L);
        assertEquals(0,completed.direction());
        assertEquals("Số tiền không đổi",completed.description(false));
        assertFalse(completed.value(false).contains("+"));
    }

    @Test public void missingCommissionIsNotAZeroBalance() {
        WalletEntry missing = new WalletEntry(event("new","pending",null),null,null);
        assertEquals("Chờ số liệu",missing.value(false));
        assertEquals("Chờ số liệu",WalletEntry.total(null,1,123,false));
        assertEquals("Chưa có dữ liệu",WalletEntry.total(null,0,0,false));
        assertEquals("0 đ",WalletEntry.total(null,0,123,false));
        assertFalse(WalletEntry.total(733L,0,123,true).contains("733"));
    }
}
