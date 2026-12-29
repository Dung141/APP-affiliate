package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class SupportTextTest {
    @Test public void exactIdentifiersOnly() {
        assertEquals("240503ABCDE",SupportText.code(" #240503abcde "));
        assertEquals("123456789",SupportText.code("123456789"));
        assertEquals("",SupportText.code("…123456"));
        assertEquals("",SupportText.code("123 45"));
        assertEquals("",SupportText.code("a".repeat(41)));
        assertEquals("",SupportText.code("https://shopee.vn"));
    }

    @Test public void anOrderSuggestedByTheAppIsNotADraft() {
        assertFalse(SupportText.started("","","","",""));
        assertFalse(SupportText.started("","261224ABC123XY","261224ABC123XY","",""));
        assertTrue(SupportText.started("","261224ABC123XY","","",""));
        assertTrue(SupportText.started("missing","","","",""));
        assertTrue(SupportText.started("","","","2026-12-24",""));
        assertTrue(SupportText.started("","","","","Đặt lúc 9 giờ"));
        assertFalse(SupportText.started("","","",""," "));
    }

    @Test public void anotherCodeInTheSearchFieldIsUnfinishedWork() {
        assertFalse(SupportText.searching(" ",""));
        assertTrue(SupportText.searching("261224",""));
        assertFalse(SupportText.searching(" 261224abc123xy ","261224ABC123XY"));
        assertTrue(SupportText.searching("261225XYZ","261224ABC123XY"));
        assertFalse(SupportText.searching("","261224ABC123XY"));
    }

    @Test public void privateNotesRejectLinksAndControls() {
        assertTrue(SupportText.validNote("Mình đã mua lúc 9 giờ, shop áo xanh."));
        assertTrue(SupportText.validNote(""));
        assertFalse(SupportText.validNote("shop https://example.test"));
        assertFalse(SupportText.validNote("x".repeat(301)));
        assertFalse(SupportText.validNote("a\tb"));
    }

    @Test public void notesAreSentAsOneLine() {
        assertEquals("Mua lúc 9 giờ  áo xanh",SupportText.clean(" Mua lúc 9 giờ\r\náo xanh\n"));
        assertTrue(SupportText.validNote(SupportText.clean("dòng một\ndòng hai")));
        for (String topic : SupportText.TOPICS) assertFalse(SupportText.hint(topic).isEmpty());
    }

    @Test public void aDraftSurvivesEditingItsCode() {
        assertTrue(SupportText.sameDraft("ABC12345","ABC12345",""));
        assertTrue(SupportText.sameDraft("ABC12345","ABC12345","ABC1"));
        assertTrue(SupportText.sameDraft("ABC12345","","#abc12345"));
        assertFalse(SupportText.sameDraft("ABC12345","XYZ98765","XYZ98765"));
        assertFalse(SupportText.sameDraft("ABC12345","",""));
    }

    @Test public void openReportsComeBeforeEverythingElse() {
        java.util.function.ToLongFunction<String> when = x -> Long.parseLong(x.substring(1));
        assertEquals(java.util.List.of("o1","t9","d8","t7","d2"),SupportText.arrange(java.util.List.of("d8","o1","d2"),
                java.util.List.of("t9","t7"),x -> x.startsWith("o"),when));
        assertEquals(java.util.List.of("t9"),SupportText.arrange(java.util.List.<String>of(),java.util.List.of("t9"),x -> true,when));
    }

    @Test public void aRequestIsListedOnce() {
        java.util.List<String> list = new java.util.ArrayList<>();
        java.util.function.Function<String,String> reference = item -> item.split(" ")[0];
        SupportText.merge(list,java.util.Arrays.asList("YC2 open","YC9 open"),reference);
        SupportText.merge(list,java.util.Arrays.asList("YC3 open","YC2 closed"),reference);
        assertEquals(java.util.Arrays.asList("YC2 closed","YC9 open","YC3 open"),list);
    }

    @Test public void aFinishedRequestIsNotCalledInProgress() {
        assertTrue(SupportText.existing("review").contains("đang xử lý"));
        for (String done : new String[]{"resolved","closed"}) assertFalse(SupportText.existing(done).contains("đang xử lý"));
    }

    @Test public void onlyOpenAndFailedRequestsStandOut() {
        assertEquals(Tone.WAIT,Tone.request("open"));
        assertEquals(Tone.WAIT,Tone.request("review"));
        assertEquals(Tone.DANGER,Tone.request("failed"));
        for (String done : new String[]{"success","resolved","closed"}) assertEquals(Tone.MUTED,Tone.request(done));
    }

    @Test public void everyTicketStateHasAName() {
        assertEquals("Đã tiếp nhận",SupportText.state("open"));
        assertEquals("Đang kiểm tra",SupportText.state("review"));
        assertEquals("Đã xử lý",SupportText.state("resolved"));
        assertEquals("Thành công",SupportText.state("success"));
        assertEquals("Thất bại",SupportText.state("failed"));
        assertEquals("Đã đóng",SupportText.state("closed"));
        assertThrows(IllegalArgumentException.class, () -> SupportText.state("paid"));
        for (String topic : SupportText.TOPICS) assertFalse(SupportText.issue(topic).isEmpty());
    }
}
