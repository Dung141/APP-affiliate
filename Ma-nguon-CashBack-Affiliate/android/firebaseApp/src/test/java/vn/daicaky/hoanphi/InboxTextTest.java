package vn.daicaky.hoanphi;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class InboxTextTest {
    @Test public void anEmptyListSaysWhyAndWhatHelps() {
        InboxText.Empty hidden = InboxText.empty(List.of("Đơn hàng mới","Lệnh rút"),true);
        assertTrue(hidden.alerts());
        assertTrue(hidden.detail().contains("Đơn hàng mới, Lệnh rút"));
        InboxText.Empty removed = InboxText.empty(List.of(),true), none = InboxText.empty(List.of(),false);
        assertFalse(removed.alerts() || none.alerts());
        assertTrue(removed.title().contains("đã xóa"));
        assertEquals("Chưa có thông báo",none.title());
    }

    @Test public void countsAreSpelledOut() {
        assertEquals("Chọn tin",InboxText.selected(0));
        assertEquals("Đã chọn 2",InboxText.selected(2));
        assertEquals("Xóa 2 thông báo",InboxText.remove(2));
        assertTrue(InboxText.removed(3).contains("3 thông báo"));
    }

    @Test public void blockedPhoneOutweighsTheSwitches() {
        assertEquals("Máy đang chặn",InboxText.groups(5,5,false));
        assertEquals("Đang bật",InboxText.groups(5,5,true));
        assertEquals("Bật 3/5 nhóm",InboxText.groups(3,5,true));
        assertEquals("Đang tắt",InboxText.groups(0,5,true));
    }

    @Test public void aMissingOrderIsNotAConnectionProblem() {
        assertFalse(ServerText.order(410,"thông báo").contains("kết nối"));
        assertTrue(ServerText.order(0,"thông báo").contains("bấm lại vào thông báo"));
    }
}
