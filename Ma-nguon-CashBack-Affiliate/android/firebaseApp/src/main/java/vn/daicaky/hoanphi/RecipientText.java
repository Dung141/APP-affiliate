package vn.daicaky.hoanphi;

import java.text.Normalizer;
import java.util.Locale;
import java.util.regex.Pattern;

final class RecipientText {
    static String withdrawalState(String state) {
        return switch(state) {
            case "pending" -> "Chờ tiếp nhận";
            case "processing" -> "Đang xử lý";
            case "transferring" -> "Đang chuyển khoản";
            case "uncertain" -> "Đang kiểm tra giao dịch";
            case "paid" -> "Đã chuyển khoản";
            case "refunded" -> "Đã hoàn vào ví";
            case "cancelled" -> "Đã hủy";
            case "declined" -> "Từ chối · đã hoàn ví";
            default -> "Cần kiểm tra";
        };
    }

    private static final String[] OPTIONS = {
        "MB Bank", "Vietcombank", "Techcombank", "BIDV", "VietinBank",
        "Agribank", "VPBank", "ACB", "TPBank", "Sacombank",
        "VIB", "HDBank", "SHB", "MSB", "OCB",
        "SeABank", "Eximbank", "LPBank", "Nam A Bank", "Bac A Bank",
        "Shinhan Bank", "Woori", "CIMB", "CAKE", "Timo",
        "ABBANK", "PVcomBank", "KienLongBank", "NCB", "VietBank"
    };

    static String clean(String raw) {
        return Normalizer.normalize(raw, Normalizer.Form.NFC).replaceAll("[\\p{Zs} ]+", " ").trim();
    }

    static boolean validName(String raw, boolean bank) {
        if (Pattern.compile("\\p{C}|\\p{Zl}|\\p{Zp}").matcher(raw).find()) return false;
        String name = clean(raw);
        return name.length() <= (bank ? 80 : 100)
                && name.matches(bank ? "[\\p{L} .&()0-9'\\-]+" : "[\\p{L} .'\\-]+")
                && name.codePoints().filter(Character::isLetter).count() >= 2;
    }

    static boolean validNumber(String raw) {
        return raw.matches("[0-9]{6,20}") && !raw.matches("0+");
    }

    static String[] banks() {
        return OPTIONS.clone();
    }

    static final long MIN_WITHDRAWAL = 1L;
    static final long MAX_WITHDRAWAL = 1_000_000_000_000L;

    static boolean canWithdraw(String raw, long available) {
        if (!raw.matches("[1-9][0-9]{0,12}")) return false;
        long value = Long.parseLong(raw);
        return value >= MIN_WITHDRAWAL && value <= Math.min(available, MAX_WITHDRAWAL);
    }

    /** Typed digits above the limit. Text that is not an amount yet is not too much. */
    static boolean tooMuch(String raw, long max) {
        String digits = raw.replaceFirst("^0+","");
        return digits.length() > 18 || (!digits.isEmpty() && Long.parseLong(digits) > max);
    }

    /**
     * Digits of an amount typed with or without thousand separators. Leading zeros stay: changing 100.000
     * to 200.000 passes through 00.000, and canWithdraw refuses an amount that still starts with zero.
     */
    static String digits(String typed) {
        return typed.replaceAll("[^0-9]","");
    }

    /** The same amount with a dot between thousands, for example 1.000.000. */
    static String grouped(String typed) {
        return digits(typed).replaceAll("(?<=[0-9])(?=(?:[0-9]{3})+$)",".");
    }

    /** Where the cursor goes in a grouped amount to keep the same number of digits after it. */
    static int caret(String grouped, int digitsAfter) {
        int at = grouped.length();
        for (int left = digitsAfter; at > 0 && left > 0; ) if (grouped.charAt(--at) != '.') left--;
        return at > 0 && grouped.charAt(at-1) == '.' ? at-1 : at;
    }

    private static final long[] STEPS = {10_000,20_000,50_000,100_000,200_000,500_000,1_000_000,2_000_000,5_000_000};

    /** At most two round amounts that can be withdrawn. The whole balance has its own button. */
    static long[] presets(long max) {
        long[] possible = java.util.Arrays.stream(STEPS).filter(step -> step < max).toArray();
        return java.util.Arrays.copyOfRange(possible,Math.max(0,possible.length-2),possible.length);
    }

    record Amount(String text, int cursor) {}

    /**
     * Groups an amount after one edit. A separator always comes back, so deleting only a separator deletes
     * the digit next to it. cursorBefore is -1 when a selection was replaced.
     */
    static Amount edit(String before, int cursorBefore, String typed, int cursor) {
        if (before.equals(typed.substring(0,cursor) + "." + typed.substring(cursor))) {
            if (cursorBefore == cursor && cursor < typed.length()) {
                typed = typed.substring(0,cursor) + typed.substring(cursor+1);
            } else if (cursorBefore == cursor+1 && cursor > 0) {
                typed = typed.substring(0,cursor-1) + typed.substring(cursor);
                cursor--;
            }
        }
        String shown = grouped(typed);
        return new Amount(shown,caret(shown,digits(typed.substring(cursor)).length()));
    }

    /** Follows an amount field. Writing the grouped amount back must not count as another edit. */
    static final class Typing {
        private String before = "";
        private int cursorBefore = -1;
        private boolean writing;

        void before(String text, int selectionStart, int selectionEnd) {
            if (writing) return;
            before = text;
            cursorBefore = selectionStart == selectionEnd ? selectionEnd : -1;
        }

        /** The amount after an edit, or null when the change is the one made by write. */
        Amount after(String typed, int cursor, java.util.function.Consumer<Amount> write) {
            if (writing) return null;
            Amount amount = edit(before,cursorBefore,typed,Math.max(0,Math.min(cursor,typed.length())));
            if (!amount.text().equals(typed)) {
                writing = true;
                try { write.accept(amount); }
                finally { writing = false; }
            }
            return amount;
        }
    }

    static String[] matchingBanks(String raw) {
        String key = raw.toLowerCase(Locale.ROOT).replace(" ", "");
        String query;
        switch (key) {
            case "vcb": query = "vietcombank"; break;
            case "tcb": query = "techcombank"; break;
            case "wooribank": query = "woori"; break;
            case "cimbbank": query = "cimb"; break;
            default: query = key;
        }
        return java.util.Arrays.stream(OPTIONS)
                .filter(b -> b.toLowerCase(Locale.ROOT).replace(" ", "").contains(query))
                .toArray(String[]::new);
    }

    /** The name in the list for a saved or typed bank, or empty when money cannot be sent there. */
    static String bank(String raw) {
        String key = clean(raw).toLowerCase(Locale.ROOT).replace(" ", "");
        String name = switch (key) {
            case "mb" -> "mbbank";
            case "vcb" -> "vietcombank";
            case "tcb" -> "techcombank";
            case "shinhan" -> "shinhanbank";
            case "wooribank" -> "woori";
            case "cimbbank" -> "cimb";
            default -> key;
        };
        for (String bank : OPTIONS) if (bank.toLowerCase(Locale.ROOT).replace(" ", "").equals(name)) return bank;
        return "";
    }

    /** The result of a save, unless the account was changed elsewhere before it could be shown. */
    static String confirmed(String outcome, String savedAs, String latest) { return savedAs.equals(latest) ? outcome : ""; }

    /** An account number in groups of four, which is easier to compare. */
    static String spaced(String number) {
        StringBuilder text = new StringBuilder(number);
        for (int at = (number.length()-1)/4*4; at > 0; at -= 4) text.insert(at,' ');
        return text.toString();
    }

    /** Bank and last digits. The dots and the digits stay on one line. */
    static String account(String bank, String suffix) { return bank+" ••••\u00a0"+suffix; }

    static String masked(String suffix) {
        if (!suffix.matches("[0-9]{4}")) throw new IllegalArgumentException();
        return "••••  ••••  " + suffix;
    }
}
