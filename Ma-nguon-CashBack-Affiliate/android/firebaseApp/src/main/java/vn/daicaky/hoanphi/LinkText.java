package vn.daicaky.hoanphi;

import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

final class LinkText {
    private static final ZoneId VN = ZoneId.of("Asia/Ho_Chi_Minh");
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("dd/MM/yyyy", Locale.ROOT).withZone(VN);
    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("HH:mm", Locale.ROOT).withZone(VN);

    static String day(long seconds) { return DAY.format(Instant.ofEpochSecond(seconds)); }
    static String time(long seconds) { return TIME.format(Instant.ofEpochSecond(seconds)); }

    static boolean validProduct(String value) {
        return value != null && value.matches("[1-9][0-9]{0,19}");
    }

    static boolean validCursor(String value) {
        return value != null && value.matches("[1-9][0-9]{0,18}\\.[1-9][0-9]{0,18}");
    }

    static String stamp(long seconds) { return day(seconds) + " · " + time(seconds); }

    static boolean matchesCode(String query, String url) {
        String term = query.trim();
        if (term.isEmpty()) return false;
        return term.contains("://") ? url.equals(term) : url.substring(url.lastIndexOf('/') + 1).contains(term);
    }

    /** Older links of a product are found by their code only, so a search for a name has nothing to look for there. */
    static boolean mayBeCode(String query) {
        String term = query.trim();
        return term.contains("://") || term.matches("[A-Za-z0-9_-]{3,}");
    }

    static String initial(String display) {
        if (display == null || display.trim().isEmpty() || display.contains("@")) return "K";
        String name = display.trim();
        return name.substring(0, name.offsetByCodePoints(0, 1)).toUpperCase(Locale.ROOT);
    }

    static boolean matches(String query, String name, String url) {
        String term = query.trim();
        if (term.isEmpty()) return true;
        return matchesCode(term, url) || (!term.contains("://") &&
                OrderText.normalize(name).contains(OrderText.normalize(term)));
    }

    static final String COMMISSION = "Hoa hồng ước tính";
    static final String PREVIEW_NOTE = "Đây là toàn bộ hoa hồng ước tính cho 1 sản phẩm. Khi Shopee ghi nhận đơn, tiền hoàn của bạn được tính theo tỷ lệ của link và trừ phí.";

    /** The rate applies to the commission in the order report, after fees, so no share is derived from the estimate. */
    static String caution(int bps) {
        return bps == 0 ? "Link này không có tiền hoàn" : "Chưa phải tiền bạn nhận";
    }

    /** Why a link was not created. The key kept with the draft makes a second try return the first link. */
    static String failure(int status) {
        return switch (status) {
            case 0 -> "Chưa nhận được kết quả. Kiểm tra mạng rồi bấm lại, link không bị tạo hai lần.";
            case 409 -> "Yêu cầu cũ đã dùng cho link khác. Hãy kiểm tra lại link.";
            case 422 -> "Shopee chưa hỗ trợ link này. Hãy sao chép lại link sản phẩm.";
            case 502 -> "Chưa tạo được link. Kiểm tra lại sản phẩm hoặc thử lại sau.";
            default -> ServerText.failure(status);
        };
    }

    static String preview(Long amount, boolean hidden) {
        if (amount == null) return "Chưa có ước tính";
        // Large text used to break between the amount and its currency.
        return COMMISSION + "  " + OrderText.amount(amount, hidden).replace(' ', '\u00a0');
    }
}
