package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class FreshnessTest {
    private static final long STAMP = java.time.Instant.parse("2026-12-25T02:12:00Z").getEpochSecond();

    @Test public void warningLastsUntilNewAmountsArrive() {
        Freshness money = new Freshness();
        money.loaded(STAMP);
        assertEquals("",money.note());
        money.failed();
        money.failed();
        assertEquals("Số tiền đang hiện được tải lúc 25/12/2026 · 09:12.",money.note());
        money.loaded(STAMP + 60);
        assertEquals("",money.note());
        money.failed();
        assertTrue(money.note().contains("09:13"));
    }

    @Test public void nothingToWarnAboutWithoutAmounts() {
        Freshness money = new Freshness();
        money.failed();
        assertEquals("",money.note());
        money.loaded(STAMP);
        money.failed();
        money.clear();
        assertEquals("",money.note());
    }
}
