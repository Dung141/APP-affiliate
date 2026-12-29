package vn.daicaky.hoanphi;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class PayoutCaseTest {
    // 23/12/2026 11:05 in Vietnam.
    private static final long AT = 1797998700L;

    private static PayoutCase report(String state, boolean returned, String... kinds) {
        List<PayoutCase.Step> events = new java.util.ArrayList<>();
        for (int i=0; i<kinds.length; i++) events.add(new PayoutCase.Step(kinds[i],AT+i*60));
        return new PayoutCase(state,returned,events);
    }

    private static List<String> titles(PayoutCase view) {
        return view.done.stream().map(PayoutCase.Step::title).toList();
    }

    @Test public void currentStepIsNotListedTwice() {
        PayoutCase view = report("new",false,"sent");
        assertTrue(view.done.isEmpty());
        assertEquals(new PayoutCase.Step("Đã gửi yêu cầu",AT),view.current);
        view = report("new",false,"sent","done","again");
        assertEquals(List.of("Đã gửi yêu cầu","Đã trả lời"),titles(view));
        assertEquals("Bạn báo vẫn chưa nhận được",view.current.title());
    }

    @Test public void answeredReportListsEveryStep() {
        PayoutCase view = report("done",false,"sent","done");
        assertNull(view.current);
        assertFalse(view.open());
        assertEquals(List.of("Đã gửi yêu cầu","Đã trả lời"),titles(view));
        assertEquals("",view.explanation(AT));
    }

    @Test public void refundEndsTheReport() {
        PayoutCase view = report("done",true,"sent","refund");
        assertNull(view.current);
        assertEquals(List.of("Đã gửi yêu cầu","Đã hoàn ví"),titles(view));
        assertEquals("Đã hoàn ví",PayoutCase.name("done",true));
        assertEquals(Tone.CREDIT,PayoutCase.tone("done",true));
        assertEquals("Đã trả lời",PayoutCase.name("done",false));
        assertEquals(Tone.MUTED,PayoutCase.tone("done",false));
        assertEquals("Đã gửi",PayoutCase.name("new",false));
        assertEquals(Tone.WAIT,PayoutCase.tone("new",false));
    }

    @Test public void unknownOrMissingDataStaysReadable() {
        assertNull(report("new",false).current);
        PayoutCase view = report("later",false,"sent","later");
        assertTrue(view.open());
        assertEquals("Cần kiểm tra",view.current.title());
        assertTrue(view.explanation(AT).contains("cập nhật ứng dụng"));
    }

    @Test public void replyTimeIsOnlyExpected() {
        assertEquals("CashBack Affiliate sẽ kiểm tra lại lệnh này. Dự kiến phản hồi trước 23/12 · 11:05.",
                report("new",false,"sent").explanation(AT));
    }

    @Test public void noteMatchesTheServerRules() {
        assertEquals("a b",PayoutCase.clean("  a \n\t b "));
        assertEquals("",PayoutCase.problem(""));
        assertEquals("",PayoutCase.problem("x".repeat(300)));
        assertNotEquals("",PayoutCase.problem("x".repeat(301)));
        assertNotEquals("",PayoutCase.problem("xem HTTPS://a.vn"));
        assertNotEquals("",PayoutCase.problem("a\u200bb"));
    }

    @Test public void payoutNumberIsRecognised() {
        assertEquals(87,PayoutCase.number(" L87 "));
        assertEquals(87,PayoutCase.number("l87"));
        assertEquals(87,PayoutCase.number("87"));
        for (String bad : new String[]{"","L","L0","087","8.7","YC87","1".repeat(19)}) assertEquals(bad,0,PayoutCase.number(bad));
    }
}
