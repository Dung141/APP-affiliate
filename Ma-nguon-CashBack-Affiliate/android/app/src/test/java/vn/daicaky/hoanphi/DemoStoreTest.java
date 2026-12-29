package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;
import static vn.daicaky.hoanphi.DemoStore.*;

public class DemoStoreTest {
    @Test public void sharedTextAndSupportedShortLinks() {
        assertEquals("https://s.shopee.vn/abc", extract("Xem ngay https://s.shopee.vn/abc!"));
        assertEquals("https://shopee.vn/product/1/2",extract("https://shopee.vn/product/1/2"));
    }
    @Test public void rejectAmbiguousOrUnexpectedUrls() {
        for(String url:new String[]{"", "http://shopee.vn/test","https://shopee.vn.test/a",
                "https://x@shopee.vn/i","https://shopee.vn:8080/p","https://shopee.vn/",
                "https://s.shopee.vn/a https://shp.ee/b"})
            assertThrows(IllegalArgumentException.class,()->extract(url));
    }
    @Test public void previewDoesNotCreateOrdersOrImplyRealCommission() {
        DemoStore d=new DemoStore();
        Link preview=d.sample.preview("https://s.shopee.vn/test");
        assertNull(preview.estimate);
        assertTrue(preview.url.startsWith("https://example.invalid/"));
        Summary result=new Summary(d.sample.orders);
        assertEquals(18600L,result.total);
        assertEquals(2,result.counted);
        assertEquals(1,result.waiting);
    }
    @Test public void oneLinkCanHaveTwoOrdersWithIndependentRounding(){
        Link oldLink=new Link("Mẫu","",7525,null,null);
        Order first=new Order("a",oldLink,State.PAID,101L);
        Order next=new Order("b",oldLink,State.COMPLETE,101L);
        Order cancel=new Order("c",oldLink,State.CANCELLED,4000L);
        Summary s=new Summary(java.util.Arrays.asList(first,next,cancel));
        assertEquals(152L,s.total);
        assertEquals(0,s.waiting);
    }
    @Test public void accountsDoNotShareData(){
        DemoStore d=new DemoStore();
        d.register("abc@example.com","abc_1","abcdef","abcdef");
        assertTrue(d.active.links.isEmpty());assertTrue(d.active.orders.isEmpty());
        Link link=d.active.preview("https://shp.ee/test");
        assertTrue(d.login(DEMO_LOGIN,DEMO_PASSWORD));
        assertFalse(d.active.links.contains(link));
        assertFalse(d.login("abc_1","bad"));
        assertNull(d.active);
        assertTrue(d.login("ABC@example.com","abcdef"));
        assertSame(link,d.active.links.get(0));
        assertTrue(d.login("abc_1","abcdef"));
    }
    @Test public void preventInvalidOrDuplicateAccounts(){
        DemoStore d=new DemoStore();
        for(String[] args:new String[][]{
                {"a","valid","123456","123456"},{"a@example.com","foo","123456","123456"},
                {"a@example.com","valid","short","short"},{"a@example.com","valid","123456","123457"},
                {"a@example.com","HOANGKY","123456","123456"},
                {"hoangky@example.com","valid","123456","123456"}})
            assertThrows(IllegalArgumentException.class,()->d.register(args[0],args[1],args[2],args[3]));
        assertNull(d.active);
    }
}
