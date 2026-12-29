package vn.daicaky.hoanphi;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** A customer report that a transferred withdrawal has not arrived. It never changes the payout itself. */
final class PayoutCase {
    record Step(String title, long when) {}

    /** Reason sent to the server, its name and what it means. */
    record Reason(String key, String title, String detail) {}

    static final List<Reason> REASONS = List.of(
            new Reason("unseen","Đúng tài khoản, chưa thấy tiền","Ngân hàng và số tài khoản đúng, lịch sử không có giao dịch này."),
            new Reason("account","Không phải tài khoản của tôi","Tên ngân hàng hoặc 4 số cuối không phải của bạn."));
    static final int NOTE = 300;
    private static final Pattern NUMBER = Pattern.compile("[Ll]?([1-9][0-9]{0,17})");
    private static final Pattern LINK = Pattern.compile("https?://|www\\.",Pattern.CASE_INSENSITIVE);

    final String state;
    /** The transfer never happened, so the amount went back to the wallet and the report is over. */
    final boolean refunded;
    /** Recorded steps, oldest first, without the one shown as current. */
    final List<Step> done = new ArrayList<>();
    /** The step the report is waiting in, or null when its time is unknown. */
    final Step current;

    PayoutCase(String state, boolean refunded, List<Step> events) {
        this.state = state;
        this.refunded = refunded;
        for (Step event : events) done.add(new Step(title(event.title()),event.when()));
        boolean last = open() && !events.isEmpty() && events.get(events.size()-1).title()
                .matches(state.equals("new") ? "sent|again" : Pattern.quote(state));
        current = last ? new Step(title(events.get(events.size()-1).title()),done.remove(done.size()-1).when()) : null;
    }

    boolean open() { return open(state); }
    static boolean open(String state) { return !state.equals("done"); }

    static String name(String state, boolean refunded) { return refunded ? "Đã hoàn ví" : name(state); }

    static Tone tone(String state, boolean refunded) { return refunded ? Tone.CREDIT : open(state) ? Tone.WAIT : Tone.MUTED; }

    static String name(String state) {
        return switch (state) {
            // A computer that still runs an earlier version may answer with the last two.
            case "new", "check", "bank" -> "Đã gửi";
            case "done" -> "Đã trả lời";
            default -> "Cần kiểm tra";
        };
    }

    private static String title(String kind) {
        return switch (kind) {
            case "sent" -> "Đã gửi yêu cầu";
            case "again" -> "Bạn báo vẫn chưa nhận được";
            case "refund" -> "Đã hoàn ví";
            default -> name(kind);
        };
    }

    /** What happens next. The date is a goal, so it is never worded as a promise. */
    String explanation(long due) {
        return switch (state) {
            case "new", "check", "bank" -> "CashBack Affiliate sẽ kiểm tra lại lệnh này. Dự kiến phản hồi trước "+PayoutView.shortTime(due)+".";
            case "done" -> "";
            default -> "Ứng dụng chưa nhận ra trạng thái này. Hãy cập nhật ứng dụng.";
        };
    }

    static String clean(String note) {
        return Normalizer.normalize(note,Normalizer.Form.NFC).replaceAll("[\\s\\p{Z}]+"," ").trim();
    }

    /** Empty when the note can be sent. */
    static String problem(String note) {
        String text = clean(note);
        if (text.codePointCount(0,text.length()) > NOTE) return "Ghi chú tối đa "+NOTE+" ký tự.";
        if (LINK.matcher(text).find()) return "Ghi chú không kèm được liên kết.";
        if (Pattern.compile("\\p{C}").matcher(text).find()) return "Ghi chú có ký tự không gửi được. Hãy bỏ biểu tượng đặc biệt.";
        return "";
    }

    static String failure(int status) {
        return switch (status) {
            case 401 -> ServerText.SESSION;
            case 404, 422 -> "Chưa gửi được yêu cầu này. Kiểm tra ghi chú hoặc thử lại sau.";
            // Sending the same report twice is safe, the server keeps only one.
            default -> "Chưa xác nhận được kết quả. Kiểm tra kết nối rồi bấm gửi lại, yêu cầu không bị trùng.";
        };
    }

    /** The payout number in "L87" or "87", or 0. */
    static long number(String query) {
        Matcher match = NUMBER.matcher(query.trim());
        return match.matches() ? Long.parseLong(match.group(1)) : 0;
    }
}
