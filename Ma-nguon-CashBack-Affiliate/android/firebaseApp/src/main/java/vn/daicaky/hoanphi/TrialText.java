package vn.daicaky.hoanphi;

import java.util.List;

final class TrialText {
    static final long INITIAL = 1_000_000L, MAX = 1_000_000_000_000L;
    /** The server sends at most this many withdrawals. */
    static final int LISTED = 50;
    /** The command for the admin. It must not break after the slash or before the number. */
    static final String COMMAND = "/\u2060testwallet";

    /** One line of the balance history. request is 0 when no withdrawal caused it. */
    record Entry(long id, String kind, long delta, long balance, long happened, long request) {}

    /** What became of a change whose reply was lost. */
    enum Outcome { DONE, NOT_DONE, UNKNOWN }

    /**
     * The server accepts a change only for the newest state, so it can only be the entry right after the last
     * known one. entries has the newest first and may no longer reach back that far.
     */
    static Entry next(List<Entry> entries, long after) {
        Entry next = null;
        for (Entry entry : entries) if (entry.id() > after) next = entry;
        return next;
    }

    /**
     * refused: the server said no, so an equal entry was made by somebody else.
     * request: the withdrawal that was changed, or 0 when the change makes a new one or none.
     */
    static Outcome outcome(boolean refused, List<Entry> entries, long after, String kind, long delta, long request) {
        if (refused) return Outcome.NOT_DONE;
        Entry next = next(entries,after);
        if (next == null) return Outcome.NOT_DONE;
        if (next.id() != after+1) return Outcome.UNKNOWN;
        return next.kind().equals(kind) && next.delta() == delta && (request == 0 || next.request() == request)
                ? Outcome.DONE : Outcome.NOT_DONE;
    }

    /**
     * After a lost reply an equal change may still be somebody else's, because the server does not say who made it.
     * So this tells what is in the wallet, not that the change arrived. Empty when the wallet itself is the answer.
     */
    static String found(String kind) {
        return switch (kind) {
            case "hold" -> "Ví có một lệnh đúng số tiền và tài khoản này. Xem giờ gửi trước khi gửi thêm.";
            case "add" -> "Ví vừa được cộng đúng số tiền này. Xem Thay đổi số dư trước khi cộng thêm.";
            default -> "";
        };
    }

    /** Why a withdrawal was not cancelled. status is empty when it is not in the list, which says nothing about it. */
    static String notCancelled(String status, long number, boolean refused) {
        return switch (status) {
            case "" -> "Chưa hủy được. Lệnh T"+number+" không có trong "+LISTED+" lệnh đang hiện nên chưa rõ trạng thái.";
            case "processing" -> "Admin vừa nhận xử lý nên lệnh không hủy được nữa.";
            case "pending" -> refused ? "Ví vừa có thay đổi nên lệnh chưa được hủy. Bấm hủy lại nếu bạn vẫn muốn."
                    : "Lệnh chưa được hủy. Hãy thử lại.";
            default -> "Lệnh đã kết thúc trước khi bạn hủy.";
        };
    }

    /** A time that cannot be shown must not take the page down. */
    static String time(long when) { return dated(when) ? PayoutView.shortTime(when) : "Chưa có giờ"; }

    static String fullTime(long when) { return dated(when) ? OrderText.timestamp(when) : "Chưa có giờ"; }

    private static boolean dated(long when) { return when > 0 && when <= 253402300799L; }

    /** The same account on another phone may have sent an equal amount elsewhere. Empty: could not be read. */
    static Outcome recipient(String chosen, String recorded) {
        if (chosen.isEmpty() || recorded.isEmpty()) return Outcome.UNKNOWN;
        return chosen.equals(recorded) ? Outcome.DONE : Outcome.NOT_DONE;
    }

    /** What is wrong with a typed connection code, or empty. The server never uses I, O, 0 and 1. */
    static String codeProblem(String code) {
        if (code.isEmpty()) return "Nhập mã Admin gửi cho bạn.";
        if (!code.matches("[A-Z0-9]+")) return "Mã chỉ có chữ cái không dấu và chữ số.";
        if (code.matches(".*[IO01].*")) return "Mã không có I, O, số 0 và số 1. Kiểm tra lại các ký tự này.";
        return code.length() == 10 ? "" : "Mã có 10 ký tự, bạn đã nhập " + code.length() + ".";
    }

    /** A code copied from a message may bring spaces along. */
    static String code(String typed) { return typed.replaceAll("[\\s\\u00a0]+","").toUpperCase(java.util.Locale.ROOT); }

    /** Same names as a real withdrawal, but nothing here is ever transferred. */
    static String state(String status) {
        return switch(status) {
            case "paid" -> "Đã chi thử";
            case "pending", "processing", "declined", "cancelled" -> RecipientText.withdrawalState(status);
            default -> throw new IllegalArgumentException();
        };
    }

    /** The short name for a list, where returned money has its own line. */
    static String label(String status) { return status.equals("declined") ? "Từ chối" : state(status); }

    /** Open withdrawals are listed first, so only a list full of them may leave some out. */
    static String openCount(int open) { return (open < LISTED ? "" : "ít nhất ") + open + " lệnh"; }

    static int group(String state) {
        return switch (state) {
            case "pending", "processing" -> 1;
            case "paid" -> 2;
            case "declined", "cancelled" -> 3;
            default -> throw new IllegalArgumentException();
        };
    }

    static boolean timeline(String state, String path) {
        return switch (state) {
            case "pending" -> path.equals("hold");
            case "processing" -> path.equals("hold/process");
            case "paid" -> path.equals("hold/process/paid");
            case "cancelled" -> path.equals("hold/cancel");
            case "declined" -> path.equals("hold/decline") || path.equals("hold/process/decline");
            default -> false;
        };
    }

    /** Steps of a withdrawal, also used by its notifications. */
    static String progress(String kind) {
        return switch(kind) {
            case "hold" -> "Đã gửi lệnh rút thử";
            case "process" -> "Admin đã nhận xử lý";
            case "paid" -> "Đã chi thử";
            case "cancel" -> "Đã hủy, tiền thử đã hoàn về ví";
            case "decline" -> "Bị từ chối, tiền thử đã hoàn về ví";
            default -> throw new IllegalArgumentException();
        };
    }

    static String title(String kind) {
        return switch (kind) {
            case "initial" -> "Khởi tạo Ví TEST";
            case "add" -> "Cộng tiền thử";
            case "reset" -> "Đặt lại số dư";
            case "hold" -> "Giữ tiền rút thử";
            case "process" -> "Admin nhận xử lý";
            case "paid" -> "Đã chi thử";
            case "cancel" -> "Hoàn tiền do hủy";
            case "decline" -> "Hoàn tiền do từ chối";
            default -> throw new IllegalArgumentException();
        };
    }

    /** Some steps only change who has to act. Their zero must not look like an amount. */
    static String change(long delta, boolean hide) {
        if (delta == 0) return "Không đổi";
        return (hide ? "" : delta < 0 ? "−" : "+") + OrderText.amount(Math.abs(delta),hide);
    }

    static boolean valid(String kind, long before, long delta, long after) {
        if (before < 0 || before > MAX || after < 0 || after > MAX || after - before != delta) return false;
        return switch (kind) {
            case "initial" -> before == 0 && after == INITIAL;
            case "add" -> delta > 0;
            case "reset" -> after == INITIAL;
            case "hold" -> delta < 0;
            case "cancel", "decline" -> delta > 0;
            case "process", "paid" -> delta == 0;
            default -> false;
        };
    }
}
