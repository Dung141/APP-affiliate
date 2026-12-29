package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class MoreTest {
    @Test public void onlyTheTappedButtonWaits() {
        More more = new More();
        assertFalse(more.loading("orders"));
        more.start("links/42");
        assertTrue(more.loading("links/42"));
        assertFalse(more.loading("links/"));
        assertEquals("",more.problem("links/42"));
    }

    @Test public void failureStaysAtItsButtonUntilTheNextTry() {
        More more = new More();
        more.start("orders");
        assertTrue(more.failed("Mất mạng"));
        assertFalse(more.loading("orders"));
        assertEquals("Mất mạng",more.problem("orders"));
        assertEquals("",more.problem("wallet"));
        assertTrue(more.news());
        assertFalse(more.news());
        // Another request fails later. That message belongs to the page.
        assertFalse(more.failed("Lỗi khác"));
        assertEquals("Mất mạng",more.problem("orders"));
        more.start("orders");
        assertEquals("",more.problem("orders"));
        more.clear();
        assertFalse(more.loading("orders"));
    }

    @Test public void aPageThatFailsHasNoButtonToBlame() {
        More more = new More();
        assertFalse(more.failed("Mất mạng"));
        more.start("orders");
        more.clear();
        assertFalse(more.failed("Mất mạng"));
        assertEquals("",more.problem("orders"));
    }
}
