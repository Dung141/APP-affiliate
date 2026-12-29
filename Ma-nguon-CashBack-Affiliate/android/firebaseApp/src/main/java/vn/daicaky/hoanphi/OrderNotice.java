package vn.daicaky.hoanphi;

import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Set;

record OrderNotice(long id, String kind, String purchase, Long amount, long when, String suffix, String product) {
    static final ZoneId ZONE = ZoneId.of("Asia/Ho_Chi_Minh");
    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("dd/MM/yyyy");
    private static final DateTimeFormatter CLOCK = DateTimeFormatter.ofPattern("HH:mm").withZone(ZONE);

    OrderNotice {
        OrderText.label(purchase);
        if (id < 1 || !OrderText.validTail(suffix) || amount != null && amount < 0
                || !kind.matches("new|existing|restored|status|commission|approved|settled|amount")
                || when < 0 || when > 253402300799L || (when == 0) != kind.equals("existing")) {
            throw new IllegalArgumentException();
        }
    }

    /**
     * The list without any notice of the order that this event belongs to. The server refused that order.
     * The phone only knows the end of its code, so the product has to match as well.
     */
    static java.util.List<OrderNotice> without(java.util.List<OrderNotice> feed, String event) {
        java.util.ArrayList<OrderNotice> left = new java.util.ArrayList<>(feed);
        for (OrderNotice refused : feed) if (Long.toString(refused.id).equals(event))
            left.removeIf(n -> n.suffix.equals(refused.suffix) && n.product.equals(refused.product));
        return left;
    }

    String category() {
        return switch (kind) {
            case "amount", "commission", "approved", "settled" -> "money";
            case "status", "restored" -> "status";
            default -> "orders";
        };
    }

    boolean unread(Set<String> opened) {
        return !kind.equals("existing") && !opened.contains(Long.toString(id));
    }

    String day(LocalDate today) {
        if (when == 0) return "Trước đây";
        LocalDate day = Instant.ofEpochSecond(when).atZone(ZONE).toLocalDate();
        if (day.equals(today)) return "Hôm nay";
        if (day.equals(today.minusDays(1))) return "Hôm qua";
        return DATE.format(day);
    }

    String time() { return when == 0 ? "" : CLOCK.format(Instant.ofEpochSecond(when)); }

    String reference() { return OrderText.code(suffix); }

    String title() {
        if (purchase.equals("cancelled")) return "Đơn hàng đã hủy";
        return switch (kind) {
            case "new" -> "Đã ghi nhận đơn";
            case "restored" -> "Đã ghi nhận lại đơn";
            case "commission" -> "Cập nhật hoa hồng";
            case "settled" -> "Đã đối soát tiền hoàn";
            case "approved" -> "Hoa hồng đã được duyệt";
            case "amount" -> "Điều chỉnh tiền hoàn";
            default -> switch (purchase) {
                case "completed" -> "Đơn mua đã hoàn thành";
                case "unpaid" -> "Chờ thanh toán";
                case "paid" -> "Đã thanh toán đơn mua";
                default -> "Đơn đang xử lý";
            };
        };
    }

    String summary(boolean hidden) {
        if (purchase.equals("cancelled")) return "Đơn này không được hoàn tiền";
        if (amount == null) return "Chờ số liệu hoa hồng";
        if (kind.equals("settled")) return "Đã vào ví " + OrderText.amount(amount, hidden);
        return "Hoàn dự kiến " + OrderText.amount(amount, hidden);
    }
}
