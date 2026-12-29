package vn.daicaky.hoanphi;

/** What a wallet movement means to the customer, and where they can go next. */
record MovementView(Tone tone, Tone icon, String label, String note, Action action, String button) {
    enum Action { NONE, ORDER, PAYOUTS, RECEIPT }

    /** Icons follow the same rule as amounts: no colour hint about direction while hidden. */
    Tone icon(boolean hidden) { return hidden ? Tone.OUT : icon; }

    static MovementView of(CashMovement entry) {
        return switch (entry.kind()) {
            case "credit" -> order(entry,Tone.CREDIT,"Tiền hoàn từ đơn này đã được cộng vào ví.");
            case "restore" -> order(entry,Tone.CREDIT,"Khoản từng tạm giữ đã được cộng lại vào ví.");
            case "hold" -> order(entry,Tone.WAIT,"Khoản này được tạm giữ để đối soát lại đơn.");
            case "prize" -> new MovementView(Tone.CREDIT,Tone.CREDIT,"",
                    "Tiền thưởng cộng riêng vào ví, ngoài tiền hoàn của đơn hàng.",Action.NONE,"");
            case "refund" -> new MovementView(Tone.CREDIT,Tone.CREDIT,"",
                    "Tiền trả lại từ lệnh L"+entry.payout()+switch (entry.state()) {
                        case "cancelled" -> " do đã hủy.";
                        case "refunded" -> ". Khoản này thực tế chưa được chuyển.";
                        default -> " do bị từ chối.";
                    },
                    Action.RECEIPT,"Xem lệnh gốc");
            default -> withdrawal(entry.state());
        };
    }

    private static MovementView order(CashMovement entry, Tone tone, String note) {
        Tone amount = tone == Tone.WAIT ? Tone.OUT : tone;
        // The server omits the order while its attribution is under review.
        return entry.orderEvent() > 0 ? new MovementView(amount,tone,"",note,Action.ORDER,"Xem đơn hàng")
                : new MovementView(amount,tone,"",note+" Đơn đang được kiểm tra nên chưa mở được.",Action.NONE,"");
    }

    private static MovementView withdrawal(String state) {
        String label = RecipientText.withdrawalState(state);
        return switch (state) {
            case "paid" -> new MovementView(Tone.OUT,Tone.OUT,label,
                    "Đã chuyển khoản về ngân hàng, ví không trừ thêm.",Action.RECEIPT,"Xem biên nhận");
            case "refunded" -> new MovementView(Tone.OUT,Tone.MUTED,label,
                    "Khoản này thực tế chưa được chuyển. Tiền đã được cộng lại vào ví.",Action.RECEIPT,"Xem lệnh rút");
            case "declined" -> new MovementView(Tone.OUT,Tone.MUTED,label,
                    "Tiền đã được trả về ví.",Action.RECEIPT,"Xem lý do");
            case "cancelled" -> new MovementView(Tone.OUT,Tone.MUTED,label,
                    "Tiền đã được trả về ví.",Action.RECEIPT,"Xem lệnh rút");
            case "uncertain" -> new MovementView(Tone.OUT,Tone.WAIT,label,
                    "Ví đang giữ khoản này trong khi kiểm tra kết quả chuyển khoản.",Action.PAYOUTS,"Xem lệnh rút");
            default -> new MovementView(Tone.OUT,Tone.WAIT,label,
                    "Ví đã giữ khoản này, đang chờ xử lý.",Action.PAYOUTS,"Xem lệnh rút");
        };
    }
}
