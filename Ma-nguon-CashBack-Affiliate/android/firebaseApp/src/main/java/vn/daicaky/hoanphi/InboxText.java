package vn.daicaky.hoanphi;

import java.util.List;

/** Words of the inbox that depend on what the customer did, kept apart from the screen so they can be tested. */
final class InboxText {
    private InboxText() {}

    /** Why the list is empty and what helps. alerts leads to the switches instead of the orders. */
    record Empty(String title, String detail, boolean alerts) {}

    /** off: names of the switched-off groups that hide something. removed: rows the customer deleted. */
    static Empty empty(List<String> off, boolean removed) {
        if (!off.isEmpty()) return new Empty("Tin đang bị ẩn","Bạn đã tắt "+(off.size() == 1 ? "nhóm " : off.size()+" nhóm: ")
                +String.join(", ",off)+". Bật lại để xem tin.",true);
        if (removed) return new Empty("Bạn đã xóa hết thông báo","Tin mới về đơn hàng và lệnh rút sẽ hiện ở đây.",false);
        return new Empty("Chưa có thông báo","Khi có đơn mới, tiền hoàn hoặc lệnh rút đổi trạng thái, tin sẽ hiện ở đây.",false);
    }

    static String removed(int rows) { return "Đã xóa "+rows+" thông báo khỏi máy này."; }

    static String selected(int rows) { return rows == 0 ? "Chọn tin" : "Đã chọn "+rows; }

    static String remove(int rows) { return rows == 0 ? "Xóa thông báo" : "Xóa "+rows+" thông báo"; }

    /** State of the switches, shown on the row that leads to them. */
    static String groups(int on, int all, boolean allowed) {
        if (!allowed) return "Máy đang chặn";
        return on == 0 ? "Đang tắt" : on == all ? "Đang bật" : "Bật "+on+"/"+all+" nhóm";
    }
}
