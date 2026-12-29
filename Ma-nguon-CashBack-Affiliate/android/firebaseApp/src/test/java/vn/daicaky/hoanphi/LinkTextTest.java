package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class LinkTextTest {
    @Test public void validProductKeysOnly() {
        assertTrue(LinkText.validProduct("12345678901234567890"));
        for (String bad : new String[]{null, "", "0", "01", "1&owner=42", "-1", "123456789012345678901"})
            assertFalse(LinkText.validProduct(bad));
    }

    @Test public void historyCursorAndTime() {
        assertTrue(LinkText.validCursor("1727527658.19"));
        for (String bad : new String[]{null, "12", "12.0", "12 3", "1.3&owner=2", "-1.1"})
            assertFalse(LinkText.validCursor(bad));
        long utc = java.time.Instant.parse("2026-12-12T18:25:00Z").getEpochSecond();
        assertEquals("13/12/2026 · 01:25", LinkText.stamp(utc));
    }

    @Test public void lookUpOldCodeWithoutChangingCase() {
        assertFalse(LinkText.matchesCode("", URL));
        assertTrue(LinkText.matchesCode(" Ab_39 ", URL));
        assertFalse(LinkText.matchesCode("AB_39", URL));
        assertFalse(LinkText.matchesCode(URL, URL+"x"));
    }
    private static final String URL = "https://s.shopee.vn/Ab_39Z";

    @Test public void onlyACodeCanBeInOlderLinks() {
        for (String code : new String[]{"Ab_39"," Tai1Cu2 ",URL,"abc"}) assertTrue(code,LinkText.mayBeCode(code));
        for (String name : new String[]{"","  ","ab","tai nghe","Áo thun","điện"}) assertFalse(name,LinkText.mayBeCode(name));
    }

    @Test public void findUnaccentedNames() {
        assertTrue(LinkText.matches("  DIEN THOAI ", "Điện thoại di động", URL));
        assertTrue(LinkText.matches("", "Tai nghe", URL));
        assertFalse(LinkText.matches("Áo", "Túi", URL));
    }

    @Test public void keepShortCodesCaseSensitive() {
        assertTrue(LinkText.matches(URL, "Túi", URL));
        assertTrue(LinkText.matches("Ab_39", "Túi", URL));
        assertFalse(LinkText.matches("ab_39", "Túi", URL));
        assertFalse(LinkText.matches(URL + "x", "Túi", URL));
        assertFalse(LinkText.matches("https://example.com/Ab_39Z", "Túi", URL));
    }

    @Test public void groupAtVietnamMidnight() {
        long t = java.time.Instant.parse("2026-12-12T17:00:00Z").getEpochSecond();
        assertEquals("12/12/2026", LinkText.day(t - 1));
        assertEquals("13/12/2026", LinkText.day(t));
        assertEquals("00:00", LinkText.time(t));
    }

    @Test public void distinguishEstimateFromMissingAndMasked() {
        assertEquals("Hoa hồng ước tính  0\u00a0đ", LinkText.preview(0L, false));
        assertEquals("Hoa hồng ước tính  10.501\u00a0đ", LinkText.preview(10501L, false));
        assertEquals("Chưa có ước tính", LinkText.preview(null, false));
        assertFalse(LinkText.preview(18000L, true).matches(".*[0-9].*"));
    }

    @Test public void commissionIsNotTheCustomersMoney() {
        assertEquals("Chưa phải tiền bạn nhận", LinkText.caution(8000));
        assertEquals("Link này không có tiền hoàn", LinkText.caution(0));
    }

    @Test public void aLinkThatWasNotCreatedSaysWhatToDo() {
        assertTrue(LinkText.failure(0).contains("không bị tạo hai lần"));
        assertTrue(LinkText.failure(422).contains("sao chép lại link"));
        assertTrue(LinkText.failure(502).startsWith("Chưa tạo được link"));
        assertEquals(ServerText.MANY,LinkText.failure(429));
        assertEquals(ServerText.BUSY,LinkText.failure(503));
    }

    /** A second try after a lost answer must reach the server as the same request. */
    @Test public void theDraftKeepsItsKeyForTheSameLink() {
        ShopeeLink.Draft draft = new ShopeeLink.Draft();
        String key = draft.keyFor(URL);
        assertEquals(key,draft.keyFor(URL));
        assertNotEquals(key,draft.keyFor(URL + "x"));
    }

    @Test public void noEmailAsAvatar() {
        assertEquals("K", LinkText.initial("a@example.com"));
        assertEquals("Đ", LinkText.initial("  đại ca  "));
        assertEquals("K", LinkText.initial(null));
    }
}
