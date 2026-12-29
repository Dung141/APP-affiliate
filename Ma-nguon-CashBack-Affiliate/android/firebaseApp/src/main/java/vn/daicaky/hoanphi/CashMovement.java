package vn.daicaky.hoanphi;

import java.time.Instant;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;

/** A signed posting to the live wallet. Payout status changes are not new debits. */
record CashMovement(long id, long when, String kind, long delta, String suffix,
                    long orderEvent, long payout, String state, String month, int place, Report report) {
    /** Whether the customer can say that a transfer did not arrive, or already has. */
    enum Report { NONE, CAN, SENT }

    private static final DateTimeFormatter TIME = DateTimeFormatter.ofPattern("HH:mm")
            .withZone(OrderNotice.ZONE);
    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("dd/MM/yyyy");

    CashMovement(long id, long when, String kind, long delta, String suffix, long orderEvent, long payout, String state) {
        this(id, when, kind, delta, suffix, orderEvent, payout, state, "", 0);
    }

    CashMovement(long id, long when, String kind, long delta, String suffix, long orderEvent, long payout, String state,
                 String month, int place) {
        this(id, when, kind, delta, suffix, orderEvent, payout, state, month, place, Report.NONE);
    }

    CashMovement {
        boolean incoming = switch (kind) {
            case "credit", "restore", "refund", "prize" -> true;
            case "hold", "withdraw" -> false;
            default -> throw new IllegalArgumentException();
        };
        boolean prize = kind.equals("prize");
        boolean withdrawal = kind.equals("withdraw") || kind.equals("refund");
        if (id <= 0 || when <= 0 || when > 253402300799L || delta == 0 || delta == Long.MIN_VALUE
                || incoming != (delta > 0) || orderEvent < 0 || payout < 0 || withdrawal != (payout > 0)
                || (prize ? orderEvent != 0 || place < 1 || place > 3 || !month.matches("[2-9][0-9]{3}-(0[1-9]|1[0-2])")
                        : place != 0 || !month.isEmpty())
                || (withdrawal ? orderEvent != 0 : !prize && !OrderText.validTail(suffix))
                || (kind.equals("refund") && !state.matches("cancelled|declined|refunded")))
            throw new IllegalArgumentException();
    }

    boolean prize() { return kind.equals("prize"); }

    String ranking() { return "Hạng " + place + " tháng " + Integer.parseInt(month.substring(5)) + "/" + month.substring(0,4); }

    boolean matches(String group) {
        return switch (group) {
            case "cash" -> true;
            case "in" -> delta > 0;
            case "out" -> delta < 0;
            default -> false;
        };
    }

    boolean olderThan(CashMovement other) {
        return when < other.when || (when == other.when && id < other.id);
    }

    String day(LocalDate today) {
        LocalDate date = Instant.ofEpochSecond(when).atZone(OrderNotice.ZONE).toLocalDate();
        if (date.equals(today)) return "Hôm nay";
        if (date.equals(today.minusDays(1))) return "Hôm qua";
        return DATE.format(date);
    }

    String reference() {
        return TIME.format(Instant.ofEpochSecond(when)) + " · " + (prize() ? ranking() : payout > 0 ? "Lệnh L" + payout : OrderText.code(suffix));
    }

    String value(boolean hidden) {
        return (hidden ? "" : delta > 0 ? "+" : "−") + OrderText.amount(Math.abs(delta),hidden);
    }

    String title() {
        return switch (kind) {
            case "credit" -> "Tiền hoàn Shopee";
            case "hold" -> "Tạm giữ để đối soát";
            case "restore" -> "Gỡ tạm giữ";
            case "prize" -> "Thưởng xếp hạng";
            case "refund" -> "Hoàn lại tiền rút";
            default -> "Rút tiền";
        };
    }
}
