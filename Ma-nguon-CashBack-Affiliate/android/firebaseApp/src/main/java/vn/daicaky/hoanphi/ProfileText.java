package vn.daicaky.hoanphi;

final class ProfileText {
    static final int LONGEST_NAME = 36;

    /** What is wrong with a new display name, or an empty text. */
    static String aliasProblem(String text) {
        if (text.contains("@")) return "Tên không được có ký tự @. Hãy nhập tên, không nhập email.";
        if (text.length() > LONGEST_NAME) return "Tên dài "+text.length()+" ký tự, tối đa "+LONGEST_NAME+".";
        return text.matches("(?s).*[\\p{Cntrl}\\p{Cf}].*") ? "Tên có ký tự không dùng được. Hãy gõ lại." : "";
    }

    /** The name to keep on this phone. Null means the name of the account is used again. */
    static String alias(String typed, String accountName) {
        return typed.isEmpty() || typed.equals(known(accountName)) ? null : typed;
    }

    static String name(String display) {
        if (display == null || display.trim().isEmpty() || display.contains("@")) return "Tài khoản của tôi";
        return display.trim();
    }

    /** The name of the account itself, or an empty text when it has none worth showing. */
    static String known(String display) { return display == null || display.contains("@") ? "" : display.trim(); }

    static String maskedEmail(String email) {
        if (email == null || email.trim().isEmpty()) return "Chưa có email";
        int at = email.indexOf('@');
        if (at <= 0 || at != email.lastIndexOf('@') || at == email.length() - 1) return "••••";
        String prefix = at > 1 ? email.substring(0, email.offsetByCodePoints(0, 1)) : "";
        return prefix + "••••" + email.substring(at);
    }

    static String telegram(String suffix) {
        return suffix != null && suffix.matches("[0-9]{1,4}") ? "ID •••• " + suffix : "ID đã ẩn";
    }

    static String rate(int bps, boolean loading) {
        if (bps < 0) return loading ? "Đang tải…" : "Chưa có tỷ lệ";
        return ShopeeLink.percent(bps) + " hoa hồng";
    }

    /** Deductions from a commission, rounded the way the server does in order_fees.calculate. */
    record Split(long net, long share, long service, long tax) {
        long refund() { return share - service - tax; }
    }

    static Split split(long net, int bps) {
        long share = part(net,bps), service = part(share,200);
        return new Split(net,share,service,part(share-service,1000));
    }

    private static long part(long value, int bps) { return (value * bps + 5000) / 10000; }

    /** Customers know "0.45.0", not the name of a test build. */
    static String version(String name) {
        int extra = name.indexOf('-');
        return extra < 0 ? name : name.substring(0,extra);
    }
}
