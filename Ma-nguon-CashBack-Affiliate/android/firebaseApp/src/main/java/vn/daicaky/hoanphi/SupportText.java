package vn.daicaky.hoanphi;

import java.util.Locale;

final class SupportText {
    /** Problems with an order. A withdrawal is reported on the withdrawal itself. */
    static final String[] TOPICS = {"missing", "amount", "status"};
    static final String PAYOUT = "payout";

    static String code(String input) {
        String trimmed = input.trim().replaceFirst("^#", "");
        if (!trimmed.matches("[a-zA-Z0-9]{1,40}")) return "";
        return trimmed.toUpperCase(Locale.ROOT);
    }

    static String issue(String topic) {
        return switch (topic) {
            case PAYOUT -> "Rút tiền nhưng chưa nhận được";
            case "missing" -> "Chưa thấy đơn";
            case "amount" -> "Sai tiền hoàn";
            case "status" -> "Sai trạng thái";
            default -> throw new IllegalArgumentException();
        };
    }

    static String hint(String topic) {
        return switch (topic) {
            case PAYOUT -> "Ví đã trừ tiền, ngân hàng chưa có tiền vào.";
            case "missing" -> "Đã mua qua link hoàn tiền nhưng đơn chưa xuất hiện.";
            case "amount" -> "Số tiền trên đơn khác với dự kiến.";
            case "status" -> "Trạng thái đơn khác với thông tin trên Shopee.";
            default -> throw new IllegalArgumentException();
        };
    }

    /** One line, the way the server stores it. */
    static String clean(String note) { return note.replace('\n',' ').replace('\r',' ').trim(); }

    /** Whether a form opened for this order continues the draft, by the order it began with or the code typed since. */
    static boolean sameDraft(String order, String openedFor, String typed) {
        return order.equals(openedFor) || order.equals(code(typed));
    }

    static boolean pending(String state) { return state.equals("open") || state.equals("review"); }

    static String existing(String state) {
        return pending(state) ? "Bạn đã gửi yêu cầu này cho cùng đơn. CashBack Affiliate đang xử lý nên bạn không cần gửi lại."
                : "Bạn đã gửi yêu cầu này trước đó và CashBack Affiliate đã xử lý xong.";
    }

    /** Adds a page of requests. One that is already listed is updated where it stands. */
    static <T> void merge(java.util.List<T> list, java.util.List<T> page, java.util.function.Function<T,String> reference) {
        for (T item : page) {
            int at = 0;
            while (at < list.size() && !reference.apply(list.get(at)).equals(reference.apply(item))) at++;
            if (at < list.size()) list.set(at,item);
            else list.add(item);
        }
    }

    /**
     * One list of both kinds of requests. Open reports come first. The others stand before the first ticket
     * that is older, so the tickets keep the order of the server when more of them are loaded.
     */
    static <T> java.util.List<T> arrange(java.util.List<T> reports, java.util.List<T> tickets,
                                         java.util.function.Predicate<T> open, java.util.function.ToLongFunction<T> updated) {
        java.util.List<T> list = new java.util.ArrayList<>(tickets);
        int first = 0;
        for (T report : reports) if (open.test(report)) list.add(first++,report);
        for (T report : reports) if (!open.test(report)) {
            int at = first;
            while (at < list.size() && updated.applyAsLong(list.get(at)) >= updated.applyAsLong(report)) at++;
            list.add(at,report);
        }
        return list;
    }

    static String state(String value) {
        return switch (value) {
            case "open" -> "Đã tiếp nhận";
            case "review" -> "Đang kiểm tra";
            case "success" -> "Thành công";
            case "failed" -> "Thất bại";
            case "resolved" -> "Đã xử lý";
            case "closed" -> "Đã đóng";
            default -> throw new IllegalArgumentException();
        };
    }

    static boolean validNote(String note) {
        return note.length() <= 300 && !note.matches("(?is).*(https?://|www\\.|[\\p{Cntrl}\\p{Cf}]).*");
    }

    /** Something in the form was entered by hand. suggested is the order the form was opened for. */
    static boolean started(String topic, String code, String suggested, String day, String note) {
        return !topic.isEmpty() || !day.isEmpty() || !note.trim().isEmpty() || !code.isEmpty() && !code.equals(suggested);
    }

    /** The search field holds something the result on screen, if any, does not answer. known is empty without a result. */
    static boolean searching(String input, String known) {
        return !input.trim().isEmpty() && (known.isEmpty() || !code(input).equals(known));
    }

    static String error(int status) {
        return switch (status) {
            case 409 -> "Yêu cầu này đã thay đổi. Hãy xem lại trong mục Yêu cầu của tôi.";
            case 413 -> "Ảnh quá lớn hoặc không hợp lệ. Hãy chọn ảnh khác.";
            case 422 -> "Kiểm tra lại mã đơn, ngày đặt và ghi chú.";
            default -> ServerText.failure(status);
        };
    }
}
