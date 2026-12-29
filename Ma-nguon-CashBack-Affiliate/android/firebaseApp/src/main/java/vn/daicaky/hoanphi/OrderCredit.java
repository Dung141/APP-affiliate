package vn.daicaky.hoanphi;

import org.json.JSONObject;

/** Where the cashback of an order is. A completed purchase is not money in the wallet. */
enum OrderCredit {
    CREDITED(Tone.CREDIT, Tone.CREDIT, "Đã vào ví"),
    REVIEW(Tone.WAIT, Tone.WAIT, "Tạm giữ"),
    SETTLING(Tone.WAIT, Tone.WAIT, "Chờ đối soát"),
    /** The purchase is complete but Shopee has not approved the commission. */
    APPROVING(Tone.WAIT, Tone.WAIT, "Chờ duyệt"),
    WAITING(Tone.WAIT, Tone.WAIT, ""),
    NO_DATA(Tone.WAIT, Tone.MUTED, ""),
    NOTHING(Tone.MUTED, Tone.MUTED, ""),
    /** The customer already knows. Nothing went wrong that they have to fix. */
    CANCELLED(Tone.MUTED, Tone.MUTED, "");

    final Tone money, badge;
    private final String label;

    OrderCredit(Tone money, Tone badge, String label) {
        this.money = money;
        this.badge = badge;
        this.label = label;
    }

    static OrderCredit of(JSONObject row) {
        return of(row.optString("purchase_status"), row.optString("credit_status"),
                row.isNull("estimated_return_vnd") ? null : row.optLong("estimated_return_vnd"));
    }

    /** Only the server's credit_status proves a credit. Older servers do not send it. */
    static OrderCredit of(String purchase, String credit, Long amount) {
        if (purchase.equals("cancelled")) return CANCELLED;
        if ("review".equals(credit)) return REVIEW;
        if (!purchase.equals("completed")) return WAITING;
        if ("available".equals(credit)) return CREDITED;
        if ("settling".equals(credit)) return SETTLING;
        if (amount == null) return NO_DATA;
        // The server never credits an order without cashback.
        return amount == 0 ? NOTHING : APPROVING;
    }

    /** Colour of an amount. A known zero is not money to wait for. */
    Tone money(Long amount) { return money == Tone.WAIT && amount != null ? Tone.waiting(amount) : money; }

    /** Heading of the amount in the order details. */
    String heading() {
        return switch (this) {
            case CREDITED -> label;
            case NOTHING, CANCELLED -> "Tiền hoàn";
            // Under review the wallet may hold another amount than the new estimate, so it stays an estimate.
            default -> "Tiền hoàn dự kiến";
        };
    }

    /** One sentence for money that is not in the wallet. Empty when nothing more is to be said. */
    String note(String purchase, boolean counted) {
        return switch (this) {
            case CREDITED -> "";
            case CANCELLED -> "Đơn đã hủy, không tính phí hay tiền hoàn.";
            case REVIEW -> "Tiền hoàn đang tạm giữ để kiểm tra lại.";
            case NOTHING -> "Đơn này không có tiền hoàn.";
            default -> !counted ? "Đang chờ số liệu hoa hồng."
                    : purchase.equals("unpaid") ? "Đơn chưa được thanh toán. Số tiền trên chỉ là ước tính."
                    : this == SETTLING ? "Đang chờ Shopee đối soát. Số tiền có thể thay đổi."
                    : "Đang chờ duyệt hoa hồng. Số tiền có thể thay đổi.";
        };
    }

    /** Orders that are not settled yet keep the name of their purchase status. */
    String label(String purchase) { return label.isEmpty() ? OrderText.stage(purchase) : label; }
}
