package vn.daicaky.hoanphi;

import java.text.NumberFormat;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

final class OrderText {
    static final String[] GROUPS = {"all","processing","completed","cancelled"};
    static final String[] FILTERS = {"Tất cả","Đang xử lý","Hoàn thành","Đã hủy"};
    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("dd/MM/yyyy · HH:mm")
            .withZone(ZoneId.of("Asia/Ho_Chi_Minh"));
    private static final DateTimeFormatter SHORT = DateTimeFormatter.ofPattern("dd/MM · HH:mm")
            .withZone(ZoneId.of("Asia/Ho_Chi_Minh"));
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("dd/MM/yyyy")
            .withZone(ZoneId.of("Asia/Ho_Chi_Minh"));

    /** Customers remember the day they bought. The recorded day is named, so it cannot be mistaken for it. */
    static String subtitle(Long price, boolean hidden, long recorded, long purchased, String id) {
        String date = valid(purchased) ? "Đặt " + DAY.format(Instant.ofEpochSecond(purchased))
                : valid(recorded) ? "Ghi nhận " + DAY.format(Instant.ofEpochSecond(recorded)) : reference(id);
        return price == null ? date : amount(price, hidden) + " · " + date;
    }

    private static boolean valid(long time) { return time > 0 && time <= 253402300799L; }

    /** Last characters of the Shopee order code. Without a verified code, those of the payment code. */
    static String tail(org.json.JSONObject source) {
        return tail(source.optString("suffix"), source.isNull("order_ref") ? null : source.optString("order_ref"));
    }

    static String tail(String payment, String order) { return order == null || order.isEmpty() ? payment : order; }

    /** Kept on one line: large text used to break between the dots and the code. */
    static String code(String tail) { return "Đơn\u00a0…\u2060" + tail; }

    static boolean validTail(String tail) { return tail.matches("[A-Z0-9]{1,6}"); }

    static String refund(Long value, boolean hidden) {
        return (!hidden && value != null && value > 0 ? "+" : "") + amount(value, hidden);
    }

    static boolean showGross(Long gross, Long net) {
        // Older USB servers sometimes sent just the platform component as gross.
        return gross != null && gross >= 0 && (net == null || gross >= net);
    }

    /** What one update did to the estimate of an order. */
    static String change(String purchase, String kind, Long before, Long after) {
        if (purchase.equals("cancelled")) return "Đơn bị hủy";
        if (kind.equals("restored")) return "Ghi nhận lại";
        return before != null ? "Điều chỉnh" : after == null ? "Mới ghi nhận" : "Ghi nhận dự kiến";
    }

    static String stage(String status) {
        return switch (status) {
            case "pending", "paid" -> "Chờ duyệt";
            case "unpaid" -> "Chờ thanh toán";
            case "completed" -> "Hoàn thành";
            case "cancelled" -> "Đã hủy";
            default -> throw new IllegalArgumentException();
        };
    }

    static String stageTime(String status, long completion) {
        return switch (status) {
            case "pending", "paid" -> "7–15 ngày sau\nkhi nhận hàng";
            case "unpaid" -> "Chưa thanh toán";
            case "completed" -> moment(completion);
            case "cancelled" -> "Không hoàn";
            default -> throw new IllegalArgumentException();
        };
    }

    static String moment(long seconds) {
        return seconds > 0 && seconds <= 253402300799L
                ? SHORT.format(Instant.ofEpochSecond(seconds)) : "Chưa có giờ";
    }

    static String deduction(Long value, boolean hidden) {
        return (!hidden && value != null && value > 0 ? "−" : "") + amount(value, hidden);
    }

    /** Time of a list entry. The date appears only when it is not today, the year only when it is another one. */
    static String recent(long when, java.time.LocalDate today) {
        if (!valid(when)) return "";
        java.time.ZonedDateTime at = Instant.ofEpochSecond(when).atZone(OrderNotice.ZONE);
        String clock = String.format(Locale.ROOT, "%02d:%02d", at.getHour(), at.getMinute());
        if (at.toLocalDate().equals(today)) return clock;
        return at.getYear() == today.getYear()
                ? String.format(Locale.ROOT, "%02d/%02d · %s", at.getDayOfMonth(), at.getMonthValue(), clock)
                : DAY.format(at) + " · " + clock;
    }

    static String timestamp(long when) {
        return DATE.format(Instant.ofEpochSecond(when));
    }

    /** Name of the list, with its size once every order is loaded. A size below zero is unknown. */
    static String heading(int filter, int size) {
        String name = filter == 0 ? "Đơn của bạn" : FILTERS[filter];
        return size < 0 ? name : name + " · " + size + " đơn";
    }

    static String age(long loaded) {
        return "Số tiền đang hiện được tải lúc " + timestamp(loaded) + ".";
    }

    static String sync(long when) {
        return when > 0 ? "Đồng bộ lúc " + timestamp(when)
                        : "Chưa có lần đồng bộ thành công";
    }

    static String label(String status) {
        return switch(status) {
            case "paid" -> "Đã thanh toán, đang chờ duyệt";
            case "unpaid" -> "Chờ thanh toán";
            case "pending" -> "Đang xử lý";
            case "completed" -> "Đơn mua đã hoàn thành";
            case "cancelled" -> "Đã hủy";
            default -> throw new IllegalArgumentException();
        };
    }

    static String reference(String checkout) {
        return "#" + (checkout.length() > 6 ? "…" + checkout.substring(checkout.length()-6) : checkout);
    }

    static String normalize(String text) {
        return java.text.Normalizer.normalize(text.trim().toLowerCase(Locale.ROOT),
                java.text.Normalizer.Form.NFD).replaceAll("\\p{M}+", "").replace('đ', 'd');
    }

    static boolean matches(String query, String checkout, String order, String product) {
        if (query.isEmpty()) return true;
        // Codes can be typed the way lists show them, such as "Đơn …X7K2QP".
        String code = query.replaceFirst("^(don )?#?…?", "");
        if (code.matches("[0-9]{1,6}") && checkout.endsWith(code)) return true;
        if (order != null && code.matches("[a-z0-9]+") && normalize(order).contains(code)) return true;
        return normalize(product).contains(query);
    }

    static String estimate(Long vnd, boolean hidden) {
        if (hidden) return "••••••";
        return vnd == null ? "—" : amount(vnd, false);
    }

    /** Zero is only a fact once at least one order has figures. */
    static String expected(Long estimate, long vnd, boolean hidden) {
        return estimate == null ? estimate(null, hidden) : amount(vnd, hidden);
    }

    static String amount(Long vnd, boolean hidden) {
        if (vnd == null) return "Chờ số liệu";
        if (hidden) return "••••••";
        return NumberFormat.getIntegerInstance(Locale.forLanguageTag("vi-VN")).format(vnd) + " đ";
    }

    static String total(Long vnd, int waiting, long sync, boolean hidden) {
        if (vnd != null) return amount(vnd, hidden);
        if (waiting > 0) return "Chờ số liệu";
        return sync > 0 ? "Chưa có đơn được tính" : "Chưa có dữ liệu";
    }
}
