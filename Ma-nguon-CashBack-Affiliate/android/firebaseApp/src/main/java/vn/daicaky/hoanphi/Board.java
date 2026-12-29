package vn.daicaky.hoanphi;

import java.time.Instant;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/** One month of the ranking, as returned by the server. Other customers appear only by nickname. */
record Board(String period, String month, long closed, long paysFrom, List<Row> rows, Row me, long gap,
             boolean excluded, Mine mine) {
    static final int TOP = 10, PRIZES = 3;
    /** Prizes for the first places, in basis points of the customer's own cashback. */
    static final int[] RATES = {1000,700,500};
    private static final DateTimeFormatter DAY = DateTimeFormatter.ofPattern("d/M").withZone(OrderNotice.ZONE);

    record Row(int place, String name, long amount, int orders, long prize, int bps, boolean me) {
        Row {
            if (place <= 0 || name.trim().isEmpty() || name.length() > 40 || amount <= 0 || orders <= 0
                    || prize < 0 || prize > amount || bps < 0 || bps > 10000 || (place > PRIZES && prize > 0))
                throw new IllegalArgumentException();
        }

        /** The prize is lower than the percentage when the customer already keeps almost all commission. */
        boolean capped() { return prize < (amount * bps + 5000) / 10000; }

        String prizeLabel() { return capped() ? "Thưởng" : "Thưởng " + ShopeeLink.percent(bps); }
    }

    record Item(String name, String suffix, long when, long amount, long event) {
        Item {
            if (when <= 0 || when > 253402300799L || amount <= 0 || !OrderText.validTail(suffix) || event < 0)
                throw new IllegalArgumentException();
        }

        String detail() { return "Vào ví " + DateTimeFormatter.ofPattern("dd/MM").withZone(OrderNotice.ZONE)
                .format(Instant.ofEpochSecond(when)) + " · " + OrderText.code(suffix); }

        /** Older servers do not say which order it is. */
        boolean opens() { return event > 0; }
    }

    /** Waiting orders have no month yet, so they are present only for the current month. */
    record Waiting(long amount, int orders, int cancelled) {
        Waiting {
            if (amount < 0 || orders < 0 || cancelled < 0) throw new IllegalArgumentException();
        }
    }

    record Mine(long credited, int orders, Long previous, Long spent, Waiting waiting, List<Item> items) {
        Mine {
            if (credited < 0 || orders < 0 || (credited == 0) != (orders == 0) || items.size() > orders
                    || (previous != null && previous < 0) || (spent != null && spent <= 0))
                throw new IllegalArgumentException();
        }

        /** Tenths of a percent, or null when a price is missing. */
        String saving() {
            if (spent == null || credited == 0) return null;
            long tenths = Math.round(credited * 1000.0 / spent);
            return tenths / 10 + "," + tenths % 10 + "%";
        }
    }

    Board {
        if (!period.matches("current|previous") || !month.matches("[2-9][0-9]{3}-(0[1-9]|1[0-2])")
                || closed < 0 || paysFrom <= 0 || gap < 0 || rows.size() > TOP || (rows.isEmpty() && me != null))
            throw new IllegalArgumentException();
        for (int i=1; i<rows.size(); i++) {
            Row above = rows.get(i-1), row = rows.get(i);
            if (row.place() < above.place() || row.amount() > above.amount()
                    || (row.place() == above.place()) != (row.amount() == above.amount()))
                throw new IllegalArgumentException();
        }
    }

    String monthName() { return "Tháng " + Integer.parseInt(month.substring(5)); }

    static String day(long when) { return DAY.format(Instant.ofEpochSecond(when)); }

    String footer() {
        return closed > 0 ? monthName() + " đã chốt. Thưởng đã cộng vào ví ngày " + day(closed) + "."
                : period.equals("previous") ? monthName() + " đang được đối soát. Thưởng cộng vào ví từ ngày " + day(paysFrom) + "."
                : "Thưởng là tạm tính. Chốt cuối tháng, cộng vào ví từ ngày " + day(paysFrom) + ".";
    }

    String hint(boolean hidden) {
        if (me.prize() > 0) return closed > 0 ? "Đã cộng " + me.prizeLabel().toLowerCase(java.util.Locale.ROOT)
                    + " vào ví ngày " + day(closed)
                : me.prizeLabel() + " tạm tính " + OrderText.amount(me.prize(),hidden);
        return gap > 0 ? "Kém top 3 " + OrderText.amount(gap,hidden) : me.orders() + " đơn trong tháng";
    }

    /** Says "bạn", because customers do not recognise the nickname the board gave them. */
    String rank() { return (period.equals("current") ? "Bạn đang hạng\u00a0" : "Bạn xếp hạng\u00a0") + me.place(); }

    /** The line under the achievements card in Hồ sơ. */
    String summary(boolean hidden) {
        return mine.orders() == 0 ? "Chưa có đơn nào vào ví"
                : "Đã hoàn " + OrderText.amount(mine.credited(),hidden) + " · " + mine.orders() + " đơn"
                + (me == null ? "" : " · Hạng\u00a0" + me.place());
    }

    static Board from(JSONObject data) {
        JSONArray list = data.optJSONArray("rows");
        JSONObject own = data.optJSONObject("mine");
        if (list == null || own == null || own.optJSONArray("items") == null) throw new IllegalArgumentException();
        List<Row> rows = new ArrayList<>();
        for (int i=0; i<list.length(); i++) rows.add(row(list.optJSONObject(i)));
        List<Item> items = new ArrayList<>();
        JSONArray orders = own.optJSONArray("items");
        for (int i=0; i<orders.length(); i++) {
            JSONObject item = orders.optJSONObject(i);
            if (item == null) throw new IllegalArgumentException();
            items.add(new Item(item.isNull("name") ? "Sản phẩm Shopee" : item.optString("name"),
                    OrderText.tail(item),item.optLong("happened"),item.optLong("amount_vnd"),
                    item.isNull("order_event") ? 0 : item.optLong("order_event",-1)));
        }
        JSONObject split = own.optJSONObject("waiting");
        Waiting waiting = split == null ? null : new Waiting(split.optLong("amount_vnd",-1),
                split.optInt("orders",-1),split.optInt("cancelled",-1));
        return new Board(data.optString("period"),data.optString("month"),data.optLong("closed_at"),
                data.optLong("pays_from"),rows,data.isNull("me") ? null : row(data.optJSONObject("me")),
                data.optLong("gap_vnd"),data.optBoolean("excluded"),
                new Mine(own.optLong("credited_vnd",-1),own.optInt("orders",-1),optional(own,"previous_vnd"),
                        optional(own,"spent_vnd"),waiting,items));
    }

    private static Long optional(JSONObject source, String key) {
        return source.isNull(key) ? null : (Long)source.optLong(key,-1);
    }

    private static Row row(JSONObject row) {
        if (row == null) throw new IllegalArgumentException();
        return new Row(row.optInt("place"),row.optString("name"),row.optLong("amount_vnd"),row.optInt("orders"),
                row.optLong("prize_vnd",-1),row.optInt("prize_bps",-1),row.optBoolean("me"));
    }

    /** Ten invented people for the test build. Always shown under a label, never mixed with real customers. */
    static Board sample(Board real) {
        String[] names = {"Mèo Cam 27","Cáo Nâu 18","Gấu Đen 51","Thỏ Trắng 33","Rùa Xanh 14","Cú Bạc 45",
                "Sóc Nâu 62","Nai Vàng 19","Cá Hồng 70","Sẻ Tím 15"};
        long[] amounts = {214600,168300,121900,96400,72800,58100,46500,31700,18900,7200};
        int[] orders = {12,9,14,6,8,4,5,3,2,1};
        List<Row> rows = new ArrayList<>();
        for (int i=0; i<names.length; i++) {
            int bps = i < RATES.length ? RATES[i] : 0;
            rows.add(new Row(i+1,names[i],amounts[i],orders[i],(amounts[i]*bps+5000)/10000,bps,i == 6));
        }
        return new Board(real.period(),real.month(),real.closed(),real.paysFrom(),rows,rows.get(6),
                amounts[2]-amounts[6],false,real.mine());
    }
}
