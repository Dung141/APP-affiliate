package vn.daicaky.hoanphi;

import org.json.JSONObject;

/** A single account snapshot. Approved amounts include credited orders. A ranking prize is separate from both. */
record WalletFunds(long available, int orders, int review, long pending, long waiting, int waitingOrders, long credited, long bonus) {
    WalletFunds(long available, int orders, int review, long pending, long waiting, int waitingOrders) {
        this(available, orders, review, pending, waiting, waitingOrders, available, 0);
    }
    WalletFunds {
        if (available < 0 || orders < 0 || review < 0 || pending < 0 || waiting < 0 || waitingOrders < 0 || credited < 0 || bonus < 0
                || available > Math.addExact(credited, bonus) || (orders == 0 && credited != 0) || (waitingOrders == 0 && waiting != 0))
            throw new IllegalArgumentException();
    }

    static WalletFunds from(JSONObject result) {
        JSONObject credit = result.optJSONObject("settlement");
        if (credit == null) return null;
        JSONObject parts = result.optJSONObject("breakdown");
        JSONObject totals = result.optJSONObject("balance");
        if (parts == null || totals == null) throw new IllegalArgumentException();
        long available = credit.optLong("available_vnd", -1);
        int orders = credit.optInt("available_orders", -1);
        long pending = parts.optLong("pending_vnd", -1);
        long approved = parts.optLong("approved_vnd", -1);
        int count = parts.optInt("approved_orders", -1);
        int unapproved = parts.optInt("pending_orders", -1);
        long credited = credit.optLong("credited_vnd",available);
        long bonus = credit.optLong("bonus_vnd",0);
        if (credited > approved || orders > count || unapproved < 0
                || totals.optInt("counted_orders", -1) != (long) count + unapproved
                || (totals.isNull("estimated_return_vnd") ? 0 : totals.optLong("estimated_return_vnd", -1))
                        != Math.addExact(pending, approved))
            throw new IllegalArgumentException();
        return new WalletFunds(available, orders, credit.optInt("review_orders", -1),
                pending, approved - credited, count - orders, credited, bonus);
    }

    /** Everything that entered the wallet, including ranking prizes. */
    String total(boolean hidden) { return OrderText.amount(credited + bonus, hidden); }

    /** Order cashback that has not entered the wallet yet. */
    long expected() { return Math.addExact(pending, waiting); }

    /** Cashback from orders only. */
    String received(boolean hidden) { return OrderText.amount(credited, hidden); }

    String display(boolean hidden) { return OrderText.amount(available, hidden); }
}
