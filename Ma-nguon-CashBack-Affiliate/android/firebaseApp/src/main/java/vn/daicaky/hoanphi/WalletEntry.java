package vn.daicaky.hoanphi;

/** A historical estimate for one checkout. A change is never a payout. */
record WalletEntry(OrderNotice event, Long previous, Long delta) {
    WalletEntry {
        if (previous != null && previous < 0) throw new IllegalArgumentException();
        boolean snapshot = event.kind().equals("existing") || event.kind().equals("restored");
        Long expected = snapshot || event.amount() == null ? null :
                event.amount() - (previous == null ? 0L : previous);
        if (!java.util.Objects.equals(expected, delta)) throw new IllegalArgumentException();
    }

    int direction() {
        return delta == null ? 0 : Long.compare(delta, 0);
    }

    String value(boolean hidden) {
        if (event.amount() == null) return "Chờ số liệu";
        if (hidden || direction() == 0) return OrderText.amount(event.amount(), hidden);
        return (delta > 0 ? "+" : "−") + OrderText.amount(Math.abs(delta), false);
    }

    String description(boolean hidden) {
        if (event.amount() == null) return "Chưa tính vào tổng";
        if (event.kind().equals("settled")) return "Đã chuyển sang số dư khả dụng";
        if (event.kind().equals("existing")) return "Ghi nhận ban đầu";
        if (event.kind().equals("restored")) return "Dự kiến khi ghi nhận lại";
        if (previous == null) return event.purchase().equals("cancelled") ? "Không tính hoàn" : "Hoàn dự kiến";
        if (direction() == 0) return "Số tiền không đổi";
        if (hidden) return "Đã điều chỉnh dự kiến";
        return OrderText.amount(previous, false) + " → " + OrderText.amount(event.amount(), false);
    }

    static String total(Long amount, int waiting, long sync, boolean hidden) {
        if (amount != null) return OrderText.amount(amount, hidden);
        if (waiting > 0) return "Chờ số liệu";
        return sync > 0 ? OrderText.amount(0L, hidden) : "Chưa có dữ liệu";
    }
}
