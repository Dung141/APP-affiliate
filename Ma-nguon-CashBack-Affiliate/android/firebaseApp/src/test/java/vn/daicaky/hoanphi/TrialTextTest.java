package vn.daicaky.hoanphi;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class TrialTextTest {
    private static TrialText.Entry entry(long id, String kind, long delta, long request) {
        return new TrialText.Entry(id,kind,delta,1_000_000,1_700_000_000,request);
    }

    @Test public void requiresConsistentTrialHistory() {
        assertTrue(TrialText.valid("initial",0,1000000,1000000));
        assertTrue(TrialText.valid("reset",1100000,-100000,1000000));
        assertFalse(TrialText.valid("add",1000000,-10,999990));
        assertFalse(TrialText.valid("add",1000000,100,1000000));
        assertFalse(TrialText.valid("paid",1000000,-10,999990));
        assertFalse(TrialText.valid("reset",1000000,1,1000001));
    }

    @Test public void withdrawalHoldReleaseAndSettlement() {
        assertTrue(TrialText.valid("hold",100000,-100000,0));
        assertTrue(TrialText.valid("cancel",0,100000,100000));
        assertTrue(TrialText.valid("decline",0,100000,100000));
        assertTrue(TrialText.valid("process",50000,0,50000));
        assertTrue(TrialText.valid("paid",50000,0,50000));
        assertFalse(TrialText.valid("hold",0,-100,-100));
        assertFalse(TrialText.valid("cancel",100,-20,80));
    }

    @Test public void statesKeepTheNamesOfRealWithdrawals() {
        for (String state : new String[]{"pending","processing","declined","cancelled"})
            assertEquals(RecipientText.withdrawalState(state),TrialText.state(state));
        // Nothing is transferred here, so the last one may not say that it was.
        assertEquals("Đã chi thử",TrialText.state("paid"));
        assertEquals("Từ chối",TrialText.label("declined"));
        assertEquals("Chờ tiếp nhận",TrialText.label("pending"));
        assertThrows(IllegalArgumentException.class, () -> TrialText.state("unknown"));
        assertThrows(IllegalArgumentException.class, () -> TrialText.state("transferring"));
    }

    @Test public void onlyLegalTimelineAndGroups() {
        assertTrue(TrialText.timeline("pending","hold"));
        assertTrue(TrialText.timeline("processing","hold/process"));
        assertTrue(TrialText.timeline("declined","hold/decline"));
        assertTrue(TrialText.timeline("declined","hold/process/decline"));
        assertTrue(TrialText.timeline("cancelled","hold/cancel"));
        assertTrue(TrialText.timeline("paid","hold/process/paid"));
        assertFalse(TrialText.timeline("paid","hold/paid"));
        assertFalse(TrialText.timeline("cancelled","hold/process/cancel"));
        assertFalse(TrialText.timeline("declined","hold/process/paid/decline"));
        assertEquals(1,TrialText.group("processing"));
        assertEquals(2,TrialText.group("paid"));
        assertEquals(3,TrialText.group("declined"));
        assertEquals(3,TrialText.group("cancelled"));
        assertThrows(IllegalArgumentException.class, () -> TrialText.group("invalid"));
    }

    @Test public void notificationLabelsAreExplicitlySimulated() {
        assertTrue(TrialText.progress("paid").contains("chi thử"));
        assertTrue(TrialText.progress("decline").contains("hoàn"));
        assertTrue(TrialText.progress("process").contains("nhận xử lý"));
        assertThrows(IllegalArgumentException.class, () -> TrialText.progress("other"));
    }

    @Test public void hiddenAmountHasNoDigitsOrSign() {
        assertEquals("+100.000 đ", TrialText.change(100000,false));
        assertEquals("−100.000 đ", TrialText.change(-100000,false));
        assertEquals(TrialText.change(-100000,true),TrialText.change(300,true));
        assertFalse(TrialText.change(-100000,true).contains("100"));
    }

    @Test public void stepsWithoutMoneyShowNoAmount() {
        assertEquals("Không đổi",TrialText.change(0,false));
        assertEquals("Không đổi",TrialText.change(0,true));
    }

    @Test public void lostReplyIsFoundAgainInTheHistory() {
        List<TrialText.Entry> sent = List.of(entry(8,"hold",-100_000,3),entry(7,"add",500_000,0));
        assertEquals(TrialText.Outcome.DONE,TrialText.outcome(false,sent,7,"hold",-100_000,0));
        assertEquals(3,TrialText.next(sent,7).request());
        // The admin may already have worked on it before the customer looked again.
        List<TrialText.Entry> later = List.of(entry(10,"paid",0,3),entry(9,"process",0,3),entry(8,"hold",-100_000,3),entry(7,"add",500_000,0));
        assertEquals(TrialText.Outcome.DONE,TrialText.outcome(false,later,7,"hold",-100_000,0));
        assertEquals(3,TrialText.next(later,7).request());
    }

    @Test public void changeThatNeverArrivedIsNotReportedAsDone() {
        List<TrialText.Entry> same = List.of(entry(7,"add",500_000,0),entry(6,"hold",-100_000,2));
        assertEquals(TrialText.Outcome.NOT_DONE,TrialText.outcome(false,same,7,"hold",-100_000,0));
        assertNull(TrialText.next(same,7));
        // Somebody else was first, so the server refused this one, even if a similar one came later.
        List<TrialText.Entry> other = List.of(entry(9,"add",500_000,0),entry(8,"process",0,2),entry(7,"add",500_000,0));
        assertEquals(TrialText.Outcome.NOT_DONE,TrialText.outcome(false,other,7,"add",500_000,0));
        assertEquals(TrialText.Outcome.NOT_DONE,TrialText.outcome(false,List.of(entry(8,"hold",-50_000,3)),7,"hold",-100_000,0));
    }

    @Test public void refusedChangeIsNeverSomebodyElsesEqualOne() {
        // The admin added the same amount in Telegram a moment earlier.
        List<TrialText.Entry> telegram = List.of(entry(8,"add",500_000,0),entry(7,"add",500_000,0));
        assertEquals(TrialText.Outcome.NOT_DONE,TrialText.outcome(true,telegram,7,"add",500_000,0));
        assertEquals(TrialText.Outcome.DONE,TrialText.outcome(false,telegram,7,"add",500_000,0));
    }

    @Test public void equalChangeToAnotherWithdrawalOrAccountIsNotOurs() {
        List<TrialText.Entry> other = List.of(entry(8,"cancel",50_000,4),entry(7,"hold",-50_000,4));
        assertEquals(TrialText.Outcome.NOT_DONE,TrialText.outcome(false,other,7,"cancel",50_000,3));
        assertEquals(TrialText.Outcome.DONE,TrialText.outcome(false,other,7,"cancel",50_000,4));
        assertEquals(TrialText.Outcome.DONE,TrialText.recipient("TEST-0001","TEST-0001"));
        assertEquals(TrialText.Outcome.NOT_DONE,TrialText.recipient("TEST-0001","TEST-0002"));
        assertEquals(TrialText.Outcome.UNKNOWN,TrialText.recipient("TEST-0001",""));
        assertEquals(TrialText.Outcome.UNKNOWN,TrialText.recipient("","TEST-0001"));
    }

    @Test public void lostReplyNeverClaimsAnEqualChange() {
        for (String kind : new String[]{"hold","add"}) {
            assertTrue(TrialText.found(kind).startsWith("Ví "));
            assertFalse(TrialText.found(kind).contains("Đã"));
            assertTrue(TrialText.found(kind).contains("trước khi"));
        }
        assertEquals("",TrialText.found("reset"));
    }

    @Test public void withdrawalOutsideTheListIsNotCalledFinished() {
        assertTrue(TrialText.notCancelled("",1,true).contains("chưa rõ"));
        assertFalse(TrialText.notCancelled("",1,true).contains("kết thúc"));
        assertTrue(TrialText.notCancelled("paid",1,false).contains("kết thúc"));
        assertTrue(TrialText.notCancelled("processing",1,true).contains("Admin"));
        assertNotEquals(TrialText.notCancelled("pending",1,true),TrialText.notCancelled("pending",1,false));
    }

    @Test public void impossibleTimeDoesNotBreakThePage() {
        assertEquals("Chưa có giờ",TrialText.time(Long.MAX_VALUE));
        assertEquals("Chưa có giờ",TrialText.fullTime(Long.MAX_VALUE));
        assertEquals("Chưa có giờ",TrialText.time(0));
        assertEquals(PayoutView.shortTime(1_700_000_000),TrialText.time(1_700_000_000));
        assertEquals(OrderText.timestamp(1_700_000_000),TrialText.fullTime(1_700_000_000));
    }

    @Test public void fullListDoesNotPretendToBeComplete() {
        assertEquals("2 lệnh",TrialText.openCount(2));
        assertEquals("49 lệnh",TrialText.openCount(49));
        assertEquals("ít nhất 50 lệnh",TrialText.openCount(50));
    }

    @Test public void historyThatNoLongerReachesBackLeavesTheResultOpen() {
        List<TrialText.Entry> short_ = List.of(entry(20,"add",100_000,0),entry(19,"hold",-100_000,9));
        assertEquals(TrialText.Outcome.UNKNOWN,TrialText.outcome(false,short_,7,"hold",-100_000,0));
    }

    @Test public void connectionCodeSaysWhatIsWrong() {
        assertEquals("ABCDEFGHJK",TrialText.code(" abcde fghjk\u00a0\n"));
        assertEquals("",TrialText.codeProblem("ABCDEFGH29"));
        assertTrue(TrialText.codeProblem("").startsWith("Nhập mã"));
        assertTrue(TrialText.codeProblem("ABCD").contains("bạn đã nhập 4"));
        assertTrue(TrialText.codeProblem("ABCDEFGHJKL").contains("bạn đã nhập 11"));
        for (String code : new String[]{"ABCDEFGHIJ","ABCDEFGH0J","OBCDEFGHJK","ABCDEFGHJ1"})
            assertTrue(code,TrialText.codeProblem(code).contains("không có I, O"));
        assertTrue(TrialText.codeProblem("ABC-EFGHJK").contains("chữ cái không dấu"));
    }
}
