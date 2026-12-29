package vn.daicaky.hoanphi;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class MovementViewTest {
    private static CashMovement order(String kind, long delta, long event) {
        return new CashMovement(9,1000,kind,delta,"240118",event,0,"");
    }

    private static CashMovement payout(String kind, long delta, String state) {
        return new CashMovement(9,1000,kind,delta,"",0,7,state);
    }

    @Test public void onlyMoneyAddedToTheWalletIsGreen() {
        for (CashMovement entry : new CashMovement[]{order("credit",500,3),order("restore",500,3),
                payout("refund",500,"cancelled"),payout("refund",500,"declined")})
            assertEquals(Tone.CREDIT,MovementView.of(entry).tone());
        assertEquals(Tone.OUT,MovementView.of(order("hold",-500,3)).tone());
        for (String state : new String[]{"pending","processing","transferring","uncertain","paid","cancelled","declined"})
            assertEquals(Tone.OUT,MovementView.of(payout("withdraw",-500,state)).tone());
    }

    @Test public void prizeIsMoneyInWithoutAnOrder() {
        CashMovement prize = new CashMovement(7,1000,"prize",5810,"null",0,0,"null","2026-12",1);
        assertEquals(Tone.CREDIT,MovementView.of(prize).tone());
        assertEquals(Tone.OUT,MovementView.of(prize).icon(true));
        assertEquals(MovementView.Action.NONE,MovementView.of(prize).action());
        assertEquals("Thưởng xếp hạng",prize.title());
        assertTrue(prize.reference().endsWith("Hạng 1 tháng 12/2026"));
        assertTrue(prize.matches("in"));
        assertFalse(prize.matches("out"));
        assertThrows(IllegalArgumentException.class,() -> new CashMovement(7,1000,"prize",-1,"",0,0,"","2026-12",1));
        assertThrows(IllegalArgumentException.class,() -> new CashMovement(7,1000,"prize",1,"",0,0,"","2026-12",4));
        assertThrows(IllegalArgumentException.class,() -> new CashMovement(7,1000,"prize",1,"",0,0,"","",1));
        assertThrows(IllegalArgumentException.class,() -> new CashMovement(7,1000,"credit",1,"12",0,0,"","2026-12",1));
    }

    @Test public void hiddenAmountsShareOneColour() {
        for (Tone tone : Tone.values()) assertEquals(Tone.OUT.text,tone.amount(true));
        for (CashMovement entry : new CashMovement[]{order("credit",500,3),order("hold",-500,3),
                payout("withdraw",-500,"pending"),payout("withdraw",-500,"paid")})
            assertEquals(Tone.OUT,MovementView.of(entry).icon(true));
        assertEquals(Tone.CREDIT,MovementView.of(order("credit",500,3)).icon(false));
        assertNotEquals(Tone.CREDIT.amount(true),Tone.CREDIT.amount(false));
    }

    @Test public void statusNamesMatchTheRestOfTheApp() {
        for (String state : new String[]{"pending","processing","transferring","uncertain","paid","cancelled","declined"})
            assertEquals(RecipientText.withdrawalState(state),MovementView.of(payout("withdraw",-500,state)).label());
        assertEquals("",MovementView.of(order("credit",500,3)).label());
    }

    @Test public void onlyRejectionLooksLikeAProblem() {
        assertEquals(Tone.DANGER,Tone.payout("declined"));
        assertEquals(Tone.MUTED,Tone.payout("paid"));
        assertEquals(Tone.MUTED,Tone.payout("cancelled"));
        for (String state : new String[]{"pending","processing","transferring","uncertain"})
            assertEquals(Tone.WAIT,Tone.payout(state));
    }

    @Test public void actionsLeadToSomethingThatExists() {
        for (String kind : new String[]{"credit","restore","hold"}) {
            long delta = kind.equals("hold") ? -500 : 500;
            assertEquals(MovementView.Action.ORDER,MovementView.of(order(kind,delta,3)).action());
            MovementView missing = MovementView.of(order(kind,delta,0));
            assertEquals(MovementView.Action.NONE,missing.action());
            assertTrue(missing.note().contains("chưa mở được"));
        }
        assertEquals(MovementView.Action.RECEIPT,MovementView.of(payout("withdraw",-500,"paid")).action());
        assertEquals(MovementView.Action.PAYOUTS,MovementView.of(payout("withdraw",-500,"pending")).action());
        assertTrue(MovementView.of(payout("refund",500,"declined")).note().contains("L7"));
    }

    @Test public void refundedTransferIsNotAProblemAndNamesItsWithdrawal() {
        MovementView out = MovementView.of(payout("withdraw",-500,"refunded")), in = MovementView.of(payout("refund",500,"refunded"));
        assertEquals(Tone.OUT,out.tone());
        assertEquals("Đã hoàn vào ví",out.label());
        assertEquals(MovementView.Action.RECEIPT,out.action());
        assertEquals(Tone.CREDIT,in.tone());
        assertTrue(in.note().contains("L7"));
        assertFalse(in.note().contains("từ chối"));
        assertEquals("refunded",PayoutView.shown("paid",1));
        assertEquals("paid",PayoutView.shown("paid",0));
        assertTrue(PayoutView.returned("refunded"));
        assertFalse(PayoutView.open("refunded"));
    }

    @Test public void daysCoverEveryRowOnceWithoutRepeatedHeadings() {
        LocalDate today = LocalDate.of(2026,12,23);
        long midnight = today.atStartOfDay(OrderNotice.ZONE).toEpochSecond();
        long[] times = {midnight+60,midnight,midnight-1,midnight-86400,midnight-86401,midnight-90000};
        List<CashMovement> rows = new ArrayList<>();
        for (int i=0; i<times.length; i++) rows.add(new CashMovement(100-i,times[i],"credit",10,"1",1,0,""));
        List<WalletDays> days = WalletDays.split(rows,today);
        assertEquals(List.of(new WalletDays("Hôm nay",0,2),new WalletDays("Hôm qua",2,4),
                new WalletDays("21/12/2026",4,6)),days);
        assertTrue(WalletDays.split(List.of(),today).isEmpty());
        assertEquals("00:01 · " + OrderText.code("1"),rows.get(0).reference());
    }
}
