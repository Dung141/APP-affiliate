package vn.daicaky.hoanphi;

/** Connection messages for customers. Setup steps for the test computer belong in KHOI_DONG_LAI.md. */
final class ServerText {
    static final String OFFLINE = "Chưa nhận được kết quả. Kiểm tra kết nối mạng rồi thử lại.";
    static final String UPDATING = "Tính năng này đang được cập nhật. Hãy thử lại sau.";
    /** The account could not be confirmed: either the session is over or there was no network to renew it. */
    static final String SESSION = "Chưa xác minh được tài khoản. Kiểm tra mạng, hoặc đăng xuất rồi đăng nhập lại.";
    static final String MANY = "Đang có nhiều yêu cầu. Hãy đợi một phút rồi thử lại.";
    static final String BUSY = "Hệ thống đang bận. Hãy thử lại sau ít phút.";
    /** The report of Shopee is older than it should be. Nothing the customer did, and nothing for them to fix. */
    static final String STALE = "Lần đồng bộ gần nhất gặp lỗi. Số liệu có thể chưa mới nhất.";

    /** The same failure reads the same on every page. A page that knows more about its own request says that instead. */
    static String failure(int status) {
        return switch (status) {
            case 401 -> SESSION;
            case 400, 404, 405 -> UPDATING;
            case 429 -> MANY;
            case 502, 503, 504 -> BUSY;
            default -> OFFLINE;
        };
    }

    /** Why one order did not open. row is what the customer tapped in a list, or empty beside the button itself. */
    static String order(int status, String row) {
        return status == 410 ? "Đơn này không còn trong báo cáo hoặc đang được kiểm tra lại."
                + (row.equals("thông báo") ? " Tin về đơn này đã được gỡ khỏi danh sách." : "")
                : row.isEmpty() ? "Chưa mở được đơn hàng. Kiểm tra kết nối rồi thử lại."
                : "Kiểm tra kết nối rồi bấm lại vào "+row+".";
    }
}
