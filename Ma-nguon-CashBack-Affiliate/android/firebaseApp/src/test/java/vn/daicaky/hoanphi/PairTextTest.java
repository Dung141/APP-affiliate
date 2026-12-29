package vn.daicaky.hoanphi;

import org.junit.Test;
import vn.daicaky.hoanphi.PairText.Step;
import static org.junit.Assert.*;

public class PairTextTest {
    private static final String CHECK = "482915";

    @Test public void eachAnswerOpensItsPage() {
        assertEquals(Step.START,PairText.step("unlinked","",0,false));
        assertEquals(Step.CODE,PairText.step("pending",CHECK,300,true));
        assertEquals(Step.LOST,PairText.step("pending",CHECK,300,false));
        assertEquals(Step.CONFIRM,PairText.step("confirm",CHECK,12,false));
        assertEquals(Step.EXPIRED,PairText.step("pending",CHECK,0,true));
    }

    @Test public void strangeAnswersAreNotShownAsACode() {
        for (String check : new String[]{"","48291","4829155","48291a"}) assertNull(PairText.step("pending",check,300,true));
        assertNull(PairText.step("pending",CHECK,301,true));
        assertNull(PairText.step("",CHECK,300,true));
        assertNull(PairText.step("something",CHECK,300,true));
    }

    @Test public void aVanishedRequestSaysWhetherTimeRanOut() {
        for (Step step : new Step[]{Step.CODE,Step.LOST,Step.CONFIRM}) {
            assertEquals(Step.EXPIRED,PairText.gone(step,0));
            assertEquals(Step.EXPIRED,PairText.gone(step,-90_000));
            // The bot counts from its own clock, a moment ahead of the phone.
            assertEquals(Step.EXPIRED,PairText.gone(step,2_000));
            assertEquals(Step.START,PairText.gone(step,120_000));
        }
        assertEquals(Step.EXPIRED,PairText.gone(Step.EXPIRED,0));
        assertEquals(Step.START,PairText.gone(Step.OPENING,0));
        assertEquals(Step.START,PairText.gone(Step.STOPPED,0));
    }

    @Test public void aReplacedRequestNeverKeepsTheOldNumber() {
        assertTrue(PairText.redraw(Step.CONFIRM,Step.CONFIRM,CHECK,"730164",false));
        assertTrue(PairText.redraw(Step.CODE,Step.CONFIRM,CHECK,CHECK,false));
        assertTrue(PairText.redraw(Step.CODE,Step.CODE,CHECK,CHECK,true));
        assertFalse(PairText.redraw(Step.CODE,Step.CODE,CHECK,CHECK,false));
    }

    @Test public void theCommandLastsAsLongAsItsRequest() {
        String old = "KQ7MW2PXH4RT", fresh = "BV5NC8YAJ3EF";
        assertEquals(fresh,PairText.command("pending",fresh,old,false));
        assertEquals(old,PairText.command("pending","",old,true));
        assertEquals("",PairText.command("pending","",old,false));
        assertEquals("",PairText.command("confirm","",old,true));
        assertEquals(old,PairText.command("pending","not a code",old,true));
    }

    @Test public void onlyRealCommandsCanBeCopied() {
        assertTrue(PairText.validCode("KQ7MW2PXH4RT"));
        for (String bad : new String[]{"","KQ7MW2PXH4R","KQ7MW2PXH4RT2","KQ7MW2PXH4R0","KQ7MW2PXH4RI","kq7mw2pxh4rt","KQ7MW2PXH4R\n"})
            assertFalse(bad,PairText.validCode(bad));
    }

    @Test public void clockAndCheckNumberAreEasyToRead() {
        assertEquals("Lệnh còn hiệu lực 5:00",PairText.clock(300_000));
        assertEquals("Lệnh còn hiệu lực 4:59",PairText.clock(298_001));
        assertEquals("Lệnh còn hiệu lực 0:00",PairText.clock(-5));
        assertEquals("482\u00a0915",PairText.check(CHECK));
    }

    @Test public void failuresNameTheActionAndWhatToDo() {
        assertTrue(PairText.failure("GET",PairText.OFFLINE).startsWith("Chưa kiểm tra được liên kết."));
        assertTrue(PairText.failure("POST",PairText.OFFLINE).startsWith("Chưa tạo được lệnh."));
        assertTrue(PairText.failure("DELETE",503).startsWith("Chưa hủy được lệnh."));
        assertEquals("Kiểm tra kết nối mạng rồi thử lại.",PairText.failure("OPEN",PairText.OFFLINE));
        assertTrue(PairText.failure("GET",401).endsWith(ServerText.SESSION));
        assertTrue(PairText.failure("GET",502).endsWith(ServerText.BUSY));
        assertEquals(PairText.failure("GET",401),PairText.failure("GET",PairText.NO_SESSION));
        assertTrue(PairText.failure("POST",429).contains("một phút"));
    }
}
