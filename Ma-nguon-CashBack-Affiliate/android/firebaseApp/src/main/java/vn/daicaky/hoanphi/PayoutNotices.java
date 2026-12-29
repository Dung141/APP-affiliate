package vn.daicaky.hoanphi;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** All updates of one withdrawal as a single row of the inbox. The newest update decides what it shows. */
record PayoutNotices(long payout, List<String> keys) {
    record Update(long event, long payout) {}

    static String key(long event) { return "payout-" + event; }

    /** Updates arrive newest first, and so do the groups. */
    static List<PayoutNotices> group(List<Update> updates) {
        Map<Long,List<String>> found = new LinkedHashMap<>();
        for (Update update : updates)
            found.computeIfAbsent(update.payout(),id -> new ArrayList<>()).add(key(update.event()));
        List<PayoutNotices> groups = new ArrayList<>();
        found.forEach((id,keys) -> groups.add(new PayoutNotices(id,java.util.Collections.unmodifiableList(keys))));
        return groups;
    }

    String latest() { return keys.get(0); }

    /** A new status brings the withdrawal back, so a deleted row never hides a later result. */
    boolean visible(Set<String> dismissed) { return !dismissed.contains(latest()); }

    boolean unread(Set<String> opened) { return !opened.contains(latest()); }

    /** Updates deleted earlier are not counted again. */
    int updates(Set<String> dismissed) { return (int)keys.stream().filter(key -> !dismissed.contains(key)).count(); }

    static String value(String state, long amount, boolean hidden) {
        return (hidden ? "" : PayoutView.returned(state) ? "+" : "−") + OrderText.amount(amount,hidden);
    }

    /** Only money returned to the wallet is green. */
    static Tone money(String state) { return PayoutView.returned(state) ? Tone.CREDIT : Tone.OUT; }

    static Tone icon(String state) {
        return switch (state) {
            case "paid" -> Tone.OUT;
            case "cancelled", "refunded" -> Tone.MUTED;
            case "declined" -> Tone.DANGER;
            default -> Tone.WAIT;
        };
    }
}
