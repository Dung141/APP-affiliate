package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class ShopeeLinkTest {
    @Test public void pasteOrShareOnlyShowsProductUrl() {
        String url = "https://s.shopee.vn/Ab_9?ref=share&x=1";
        assertEquals(url, ShopeeLink.editable("Xem sản phẩm\n“" + url + "” ngay!"));
        assertEquals(url, ShopeeLink.editable("Xem ngay " + url + "\u00a0trên Shopee"));
        assertEquals(url, ShopeeLink.editable(url + "…"));
    }
    @Test public void invalidContentCanBeCorrectedButNeverSubmitted() {
        for (String text : new String[]{"không có link", "https://shop.example/a",
                "https://s.shopee.vn/a\nhttps://shp.ee/b", "a".repeat(4097)}) {
            assertEquals(text, ShopeeLink.editable(text));
            assertThrows(IllegalArgumentException.class, () -> ShopeeLink.extract(ShopeeLink.editable(text)));
        }
    }
    @Test public void previewIsOnlyACdnFile() {
        for (String host : new String[]{"cf.shopee.vn","down-vn.img.susercontent.com","down-vn.img.shopee.vn"})
            assertTrue(ShopeeLink.validImage("https://" + host + "/file/vn-Abc_123.webp"));
        for (String bad : new String[]{null, "https://cf.shopee.vn.fake/file/abcdef", "http://cf.shopee.vn/file/abcdef",
                "https://cf.shopee.vn/file/../abcdef", "https://cf.shopee.vn/file/abcdef?q=1",
                "https://s.shopee.vn/abc123", "https://cf.shopee.vn/file/" + "x".repeat(161)})
            assertFalse(ShopeeLink.validImage(bad));
    }
    @Test public void sharedText() {
        for (String host : new String[]{"shopee.vn","www.shopee.vn","s.shopee.vn","vn.shp.ee","shp.ee","shope.ee"}) {
            String url = "https://" + host + "/abc?x=12";
            assertEquals(url, ShopeeLink.extract("Xem áo (" + url + ")."));
        }
    }
    @Test public void rejectForeignOrMultiple() {
        for (String bad : new String[]{"", "http://shopee.vn/a", "https://shopee.vn/",
                "https://user@shopee.vn/x", "https://shopee.vn:88/p", "https://shopee.vn.evil.test/123",
                "https://shopee.vn/a https://shopee.vn/b", "https://shopee.vn/a,https://shopee.vn/b"})
            assertThrows(IllegalArgumentException.class, () -> ShopeeLink.extract(bad));
    }
    @Test public void onlyVerifiedShortForm() {
        assertTrue(ShopeeLink.validResult("https://s.shopee.vn/X_a-3"));
        assertFalse(ShopeeLink.validResult("https://s.shopee.vn/a?target=bad"));
        assertFalse(ShopeeLink.validResult("https://s.shopee.vn.evil.com/a"));
    }
    @Test public void integerRates() {
        assertEquals("90,25%", ShopeeLink.percent(9025));
        assertEquals("0%", ShopeeLink.percent(0));
        assertEquals("100%", ShopeeLink.percent(10000));
    }
    @Test public void retryPreservesKey() {
        ShopeeLink.Draft draft = new ShopeeLink.Draft();
        String first = draft.keyFor("a");
        assertTrue(first.matches("[0-9a-f]{32}"));
        assertEquals(first, draft.keyFor("a"));
        assertNotEquals(first, draft.keyFor("b"));
        String second = draft.keyFor("b");
        draft.completed();
        assertNotEquals(second, draft.keyFor("b"));
    }
}
