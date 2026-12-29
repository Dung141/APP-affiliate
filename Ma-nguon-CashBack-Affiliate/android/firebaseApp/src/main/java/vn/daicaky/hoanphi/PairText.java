package vn.daicaky.hoanphi;

import java.util.Locale;

/** What the Telegram step shows and says. Kept apart from the screen so it can be tested. */
final class PairText {
    /** Answers that did not come from the server. */
    static final int OFFLINE = 0, NO_SESSION = -1;
    /** The bot removes a request a moment before the clock on the phone reaches zero. */
    private static final long NEARLY_OVER = 10_000;

    enum Step { OPENING, START, CODE, LOST, CONFIRM, EXPIRED, STOPPED }

    /** Page for an answer of the server, or null when the answer makes no sense. */
    static Step step(String state, String check, int seconds, boolean hasCommand) {
        if (state.equals("unlinked")) return Step.START;
        if (!state.matches("pending|confirm") || !check.matches("[0-9]{6}") || seconds > 300) return null;
        if (seconds < 1) return Step.EXPIRED;
        return state.equals("confirm") ? Step.CONFIRM : hasCommand ? Step.CODE : Step.LOST;
    }

    /** A request that vanished either ran out of time or was turned down in the bot. */
    static Step gone(Step before, long remaining) {
        return before == Step.EXPIRED || waiting(before) && remaining < NEARLY_OVER ? Step.EXPIRED : Step.START;
    }

    /** Another phone with the same account may have replaced the request: an old number must not stay on screen. */
    static boolean redraw(Step before, Step next, String oldCheck, String newCheck, boolean newCommand) {
        return before != next || newCommand || !oldCheck.equals(newCheck);
    }

    static boolean waiting(Step step) { return step == Step.CODE || step == Step.LOST || step == Step.CONFIRM; }

    /** The command to show: a new one, the one already shown, or none once the bot has it. */
    static String command(String state, String fresh, String shown, boolean sameRequest) {
        if (validCode(fresh)) return fresh;
        return sameRequest && state.equals("pending") ? shown : "";
    }

    static boolean validCode(String code) { return code.matches("[A-HJ-NP-Z2-9]{12}"); }

    static String check(String digits) { return digits.substring(0,3)+"\u00a0"+digits.substring(3); }

    static String clock(long remaining) {
        long seconds = Math.max(0,(remaining+999)/1000);
        return String.format(Locale.ROOT,"Lệnh còn hiệu lực %d:%02d",seconds/60,seconds%60);
    }

    /** Names the step that failed, then how to go on. */
    static String failure(String method, int status) {
        String failed = switch (method) {
            case "POST" -> "Chưa tạo được lệnh. ";
            case "DELETE" -> "Chưa hủy được lệnh. ";
            // The page already says that the account could not be opened.
            case "OPEN" -> "";
            default -> "Chưa kiểm tra được liên kết. ";
        };
        return switch (status) {
            case OFFLINE -> failed+"Kiểm tra kết nối mạng rồi thử lại.";
            case NO_SESSION, 401 -> failed+ServerText.SESSION;
            case 429 -> "Bạn đã tạo nhiều lệnh. Hãy đợi một phút rồi thử lại.";
            case 502, 503, 504 -> failed+ServerText.BUSY;
            default -> failed+"Hãy thử lại sau.";
        };
    }
}
