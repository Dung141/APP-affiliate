package vn.daicaky.hoanphi;

import java.time.Instant;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** What one withdrawal shows: where the money is, the recorded steps and what may come next. */
final class PayoutView {
    /** A step without a recorded time keeps when = 0. Times are never estimated. */
    record Step(String title, long when) {}

    private static final DateTimeFormatter CLOCK = DateTimeFormatter.ofPattern("HH:mm").withZone(OrderNotice.ZONE);
    private static final DateTimeFormatter SHORT = DateTimeFormatter.ofPattern("dd/MM · HH:mm").withZone(OrderNotice.ZONE);

    final String state, where, explanation;
    final List<Step> done = new ArrayList<>();
    final List<String> next;
    final int parts, filled;
    private Step end;

    PayoutView(String state, long created, long updated, Map<String,Long> events) {
        this.state = state;
        parts = returned() ? 3 : 4;
        filled = switch (state) {
            case "processing" -> 2;
            case "transferring", "uncertain", "cancelled", "declined", "refunded" -> 3;
            case "paid" -> 4;
            default -> 1;
        };
        where = switch (state) {
            case "pending", "processing" -> "Đang giữ trong ví";
            case "transferring" -> "Đang giữ, chờ kết quả chuyển";
            case "uncertain" -> "Đang giữ trong lúc kiểm tra";
            case "paid" -> "Đã chuyển về ngân hàng";
            case "cancelled", "declined", "refunded" -> "Đã trả về ví";
            default -> "Cần kiểm tra";
        };
        explanation = switch (state) {
            case "pending" -> "Ví đã giữ tiền. Bạn vẫn hủy được lúc này.";
            case "processing" -> "Yêu cầu đã được tiếp nhận. Ví vẫn đang giữ tiền.";
            case "transferring" -> "CashBack Affiliate đang thực hiện chuyển khoản. Khoản này vẫn được giữ trong ví.";
            case "uncertain" -> "Chưa xác nhận được kết quả chuyển khoản. Ví vẫn giữ tiền trong lúc kiểm tra.";
            case "paid", "cancelled", "declined", "refunded" -> "";
            default -> "Ứng dụng chưa nhận ra trạng thái này. Hãy cập nhật ứng dụng.";
        };
        next = switch (state) {
            case "pending" -> List.of("Tiếp nhận và kiểm tra","Chuyển khoản");
            case "processing" -> List.of("Chuyển khoản");
            case "transferring" -> List.of("Xác nhận kết quả");
            case "uncertain" -> List.of("Có kết quả kiểm tra");
            default -> List.of();
        };
        done.add(new Step("Đã gửi lệnh rút",created));
        // A rejection may skip steps. An old payout may wait for checking without a known transfer start.
        // In those cases only recorded steps count.
        add(events,"processing","Đã tiếp nhận",state.matches("processing|transferring|uncertain|paid|refunded"),updated);
        add(events,"transferring","Bắt đầu chuyển khoản",state.equals("transferring")
                || (state.matches("paid|refunded") && !events.containsKey("uncertain")),updated);
        if (!open()) add(events,"uncertain","Kiểm tra giao dịch",false,updated);
        if (state.equals("refunded")) add(events,"paid","Ghi nhận đã chuyển",true,updated);
        String last = switch (state) {
            case "paid" -> "Đã chuyển khoản";
            case "cancelled" -> "Bạn đã hủy lệnh";
            case "declined" -> "Lệnh bị từ chối";
            case "refunded" -> "Đã hoàn vào ví";
            default -> null;
        };
        if (last != null) end = new Step(last,events.getOrDefault(state,updated));
    }

    private void add(Map<String,Long> events, String step, String title, boolean certain, long updated) {
        Long when = events.get(step);
        if (when == null && step.equals(state)) when = updated;
        if (when != null || certain) done.add(new Step(title,when == null ? 0 : when));
    }

    boolean returned() { return returned(state); }
    boolean open() { return open(state); }
    Step end() { return end; }

    static boolean returned(String state) { return state.matches("cancelled|declined|refunded"); }

    /** A transfer that was recorded but never sent stays paid on the server. Here it is a state of its own. */
    static String shown(String state, long refunded) { return state.equals("paid") && refunded > 0 ? "refunded" : state; }

    /** An unknown state stays with the open ones so the customer does not miss it. */
    static boolean open(String state) { return !state.matches("paid|cancelled|declined|refunded"); }

    /** The only payout that was not in the list before, or 0 when that is not certain. */
    static long added(java.util.Set<Long> before, List<Long> after) {
        long fresh = 0;
        for (long id : after) if (!before.contains(id)) {
            if (fresh != 0) return 0;
            fresh = id;
        }
        return fresh;
    }

    /** Repeat the date only when a step happened on another day than the request. */
    static String time(long when, long request) {
        if (when <= 0) return "";
        return (day(when).equals(day(request)) ? CLOCK : SHORT).format(Instant.ofEpochSecond(when));
    }

    static String shortTime(long when) { return SHORT.format(Instant.ofEpochSecond(when)); }

    private static LocalDate day(long when) {
        return Instant.ofEpochSecond(when).atZone(OrderNotice.ZONE).toLocalDate();
    }

    /** A short bank name, or empty when none is certain. */
    static String mark(String bank) {
        return switch (bank) {
            case "Vietcombank" -> "VCB";
            case "Techcombank" -> "TCB";
            case "MB Bank", "MBBank" -> "MB";
            case "BIDV", "ACB", "VIB", "SHB", "MSB", "OCB", "NCB", "CIMB", "CAKE", "Timo" -> bank;
            default -> "";
        };
    }
}
