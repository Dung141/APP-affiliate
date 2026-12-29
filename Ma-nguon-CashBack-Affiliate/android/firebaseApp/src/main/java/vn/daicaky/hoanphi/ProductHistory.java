package vn.daicaky.hoanphi;

import android.text.TextUtils;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.function.BiConsumer;
import java.util.function.Consumer;
import java.util.function.Predicate;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.Ui.*;

/** The first entry is always the latest. Search never promotes a matching older URL. */
final class ProductHistory {
    private final Ui ui;
    private final ProductImage pictures;
    private final Consumer<JSONObject> details;
    private final Consumer<String> open;
    private final Predicate<String> copy;
    private final BiConsumer<String,String> load;
    private final More more;
    private final Runnable retry, home;
    private final LinkedHashMap<String, Card> cards = new LinkedHashMap<>();
    private String cursor;

    ProductHistory(Ui ui, ProductImage pictures, Consumer<JSONObject> details, Consumer<String> open,
                   Predicate<String> copy, BiConsumer<String,String> load, More more, Runnable retry, Runnable home) {
        this.ui = ui;
        this.pictures = pictures;
        this.details = details;
        this.open = open;
        this.copy = copy;
        this.load = load;
        this.more = more;
        this.retry = retry;
        this.home = home;
    }

    /** The name of the button that loads more products, or older links of one product. */
    static String part(String product) { return "links/" + product; }

    void help() {
        HelpSheet.show(ui,"Link đã tạo",
                "Mỗi sản phẩm một thẻ","Mở Shopee và Sao chép trên thẻ dùng link mới nhất.",
                "Xem link cũ","Mở lịch sử trên thẻ rồi chạm vào một lần tạo.",
                "Tỷ lệ của từng link","Mỗi link giữ tỷ lệ lúc tạo, kể cả khi tỷ lệ của bạn đổi sau này.",
                "Tìm kiếm","Gõ tên sản phẩm hoặc dán link rút gọn. Bấm Tìm tiếp để tìm trong phần chưa tải.");
    }

    void clear() {
        cards.clear();
        cursor = null;
    }

    private static String next(JSONObject page) {
        if (page.isNull("next_cursor")) return null;
        String value = page.optString("next_cursor");
        if (!LinkText.validCursor(value)) throw new IllegalArgumentException();
        return value;
    }

    private static JSONArray rows(JSONObject page) {
        JSONArray rows = page.optJSONArray("items");
        if (rows == null || rows.length() > 10) throw new IllegalArgumentException();
        for (int i=0; i<rows.length(); i++) {
            JSONObject item = rows.optJSONObject(i);
            if (item == null || !ShopeeLink.validResult(item.optString("url"))
                    || item.optLong("created_at") <= 0 || item.optInt("share_bps",-1) < 0
                    || item.optInt("share_bps") > 10000) throw new IllegalArgumentException();
        }
        return rows;
    }

    private static final class Card {
        final JSONObject latest;
        final String id, key, name;
        final int total;
        final ArrayList<JSONObject> links = new ArrayList<>();
        String cursor;
        boolean expanded;

        Card(JSONObject head) {
            latest = head;
            total = head.optInt("link_count");
            id = head.isNull("item_id") ? null : head.optString("item_id");
            if (total < 1 || (id == null ? total != 1 : !LinkText.validProduct(id)))
                throw new IllegalArgumentException();
            key = id == null ? head.optString("url") : id;
            name = head.isNull("product_name") ? "Sản phẩm Shopee" : head.optString("product_name");
            links.add(head);
            append(head.optJSONObject("history"));
        }

        void append(JSONObject page) {
            if (page == null) throw new IllegalArgumentException();
            JSONArray extra = rows(page);
            String after = next(page);
            int size = links.size() + extra.length();
            if (size > total || (after == null) != (size == total)) throw new IllegalArgumentException();
            HashSet<String> seen = new HashSet<>();
            for (JSONObject link : links) seen.add(link.optString("url"));
            long time = links.get(links.size()-1).optLong("created_at");
            for (int i=0; i<extra.length(); i++) {
                JSONObject link = extra.optJSONObject(i);
                if (!seen.add(link.optString("url")) || link.optLong("created_at") > time)
                    throw new IllegalArgumentException();
                time = link.optLong("created_at");
            }
            for (int i=0; i<extra.length(); i++) links.add(extra.optJSONObject(i));
            cursor = after;
        }

        int match(String query) {
            if (LinkText.matches(query, name, latest.optString("url"))) return 0;
            for (int i=1; i<links.size(); i++)
                if (LinkText.matchesCode(query, links.get(i).optString("url"))) return i;
            return -1;
        }
    }

    void receive(JSONObject page, String product, boolean append) {
        if (!product.isEmpty()) {
            Card card = cards.get(product);
            if (card == null || !product.equals(page.optString("item_id")) || card.cursor == null)
                throw new IllegalArgumentException();
            card.append(page);
            card.expanded = true;
            return;
        }
        if (!page.isNull("item_id")) throw new IllegalArgumentException();
        JSONArray items = rows(page);
        String after = next(page);
        LinkedHashMap<String,Card> incoming = new LinkedHashMap<>();
        for (int i=0; i<items.length(); i++) {
            Card card = new Card(items.optJSONObject(i));
            if (incoming.put(card.key, card) != null) throw new IllegalArgumentException();
        }
        if (!append) clear();
        cards.putAll(incoming);
        cursor = after;
    }

    void render(LinearLayout list, String query, boolean hidden, boolean loading, String warning) {
        list.removeAllViews();
        if (!warning.isEmpty()) ListState.problem(ui, list, warning, loading, retry);
        boolean filtering = !query.trim().isEmpty();
        int groups = 0, links = 0;
        // One button at a time: first the remaining products, then the older links of each product.
        Card deeper = null;
        if (cursor == null && LinkText.mayBeCode(query))
            for (Card card : cards.values()) if (card.cursor != null) { deeper = card; break; }
        TextView summary = ui.text(list, "", 13, SOFT, true);
        ui.margin(summary, 20, 14, 0);
        for (Card card : cards.values()) {
            int match = card.match(query);
            if (match < 0) continue;
            groups++;
            links += card.total;
            // The button below the list already loads this card's older links.
            drawCard(list, card, match, hidden, loading, card != deeper);
        }
        if (groups > 0) {
            summary.setText(groups + (filtering ? " kết quả" : " sản phẩm") + "  ·  " + links
                    + " link" + (cursor == null ? "" : " trong phần đã tải"));
        } else {
            summary.setVisibility(View.GONE);
            if (cards.isEmpty()) {
                if (loading) Skeleton.products(ui, list);
                else if (warning.isEmpty()) ui.margin(ui.primary(ListState.empty(ui, list, R.drawable.ic_link, "Chưa có link nào",
                        "Dán link sản phẩm Shopee ở Trang chủ. Link hoàn tiền bạn tạo sẽ hiện ở đây."),
                        "Về Trang chủ dán link", home), 0, 16, 0);
            } else ListState.empty(ui, list, R.drawable.ic_search, "Chưa tìm thấy link",
                    cursor != null || deeper != null ? "Không có trong phần đã tải. Bấm Tìm tiếp để tìm trong các link cũ hơn."
                            : "Thử tên ngắn hơn, hoặc dán link rút gọn.");
        }
        if (cursor != null) ListState.more(ui, list, 14, more, part(""), filtering ? "Tìm tiếp" : "Xem thêm sản phẩm", !loading,
                () -> load.accept(cursor,""));
        else if (deeper != null) {
            Card next = deeper;
            ListState.more(ui, list, 14, more, part(next.id), "Tìm tiếp", !loading, () -> load.accept(next.cursor, next.id));
        }
    }

    static Long commission(JSONObject item) {
        // Older servers only have a prorated return. It cannot reconstruct the full commission.
        Object raw = item.opt("estimated_commission_vnd");
        if (!(raw instanceof Integer || raw instanceof Long)) return null;
        long value = ((Number) raw).longValue();
        long price = item.optLong("price_vnd", -1);
        return price > 0 && value >= 0 && value <= price ? value : null;
    }

    private static String estimate(JSONObject item, boolean hidden) {
        return LinkText.preview(commission(item), hidden);
    }

    private static String stamp(JSONObject link) {
        return LinkText.stamp(link.optLong("created_at"));
    }

    private void drawCard(LinearLayout list, Card card, int match, boolean hidden, boolean loading, boolean extend) {
        JSONObject latest = card.latest;
        String url = latest.optString("url");
        LinearLayout panel = ui.column(list);
        panel.setBackground(ui.shape(WHITE, 22));
        panel.setElevation(ui.dp(2));
        ui.margin(panel, 14, 12, 0);
        panel.setPadding(ui.dp(15), ui.dp(15), ui.dp(15), ui.dp(6));
        LinearLayout head = ui.row(panel);
        pictures.picture(ui, head, 74, latest.optString("image_url"));
        LinearLayout info = ui.column(head);
        ui.flex(info);
        ui.margin(info, 10, 0, 0);
        TextView title = ui.text(info, card.name, 16, INK, true);
        title.setMaxLines(2);
        title.setEllipsize(TextUtils.TruncateAt.END);
        String price = latest.isNull("price_vnd") ? "Chưa có giá" :
                "Giá " + OrderText.amount(latest.optLong("price_vnd"), hidden);
        ui.margin(ui.text(info, price + "  ·  Tỷ lệ khi có đơn\u00a0" + ShopeeLink.percent(latest.optInt("share_bps")), 12, SOFT, false), 0, 4, 2);
        ui.text(info, estimate(latest, hidden), 15, INK, true);
        if (commission(latest) != null) ui.text(info, LinkText.caution(latest.optInt("share_bps")), 12, SOFT, false);
        ui.click(head, () -> details.accept(latest));
        ui.margin(ui.text(panel, card.total + " link  ·  Gần nhất " + stamp(latest),
                13, SOFT, false), 0, 12, 10);
        LinearLayout actions = ui.row(panel);
        TextView launch = ui.action(actions, "Mở Shopee", LEAF, ON_LEAF, () -> open.accept(url));
        ui.flex(launch);
        ui.add(actions, new View(ui.a), 10, 1);
        TextView[] duplicate = new TextView[1];
        duplicate[0] = ui.action(actions, "Sao chép", MINT, GREEN, () -> { if (copy.test(url)) Copied.show(duplicate[0]); });
        ui.flex(duplicate[0]);
        if (card.total == 1) {
            ui.margin(actions, 0, 0, 9);
            return;
        }
        LinearLayout toggle = ui.row(panel);
        toggle.setMinimumHeight(ui.dp(48));
        TextView label = ui.text(toggle, "", 14, GREEN, true);
        ui.flex(label);
        ImageView arrow = ui.icon(toggle, R.drawable.ic_next, 18, GREEN);
        LinearLayout versions = ui.column(panel);
        if (match > 0) card.expanded = true;
        Runnable update = () -> {
            label.setText(card.expanded ? "Thu gọn lịch sử" : "Xem lịch sử " + card.total + " lần tạo link");
            arrow.setRotation(card.expanded ? -90 : 90);
            versions.setVisibility(card.expanded ? View.VISIBLE : View.GONE);
            if (card.expanded && versions.getChildCount() == 0)
                drawVersions(versions, card, match, hidden, loading, extend);
        };
        ui.click(toggle, () -> { card.expanded = !card.expanded; update.run(); });
        update.run();
    }

    private void drawVersions(LinearLayout parent, Card card, int match, boolean hidden, boolean loading, boolean extend) {
        for (int i=0; i<card.links.size(); i++) {
            JSONObject link = card.links.get(i);
            String url = link.optString("url");
            boolean found = i > 0 && i == match;
            LinearLayout row = ui.row(parent);
            ui.margin(row, 0, 0, 8);
            row.setBackground(ui.shape(found ? CREAM : i == 0 ? MINT : LIGHT, 16));
            ui.pad(row, 6, 10);
            LinearLayout data = ui.column(row);
            ui.flex(data);
            ui.margin(data, 5, 0, 0);
            String prefix = found ? "Khớp tìm kiếm" : i == 0 ? "Mới nhất" : "Lần " + (card.total - i);
            ui.text(data, prefix + "  ·  Tỷ lệ khi có đơn\u00a0" + ShopeeLink.percent(link.optInt("share_bps")), 13, GREEN, true);
            ui.text(data, stamp(link), 12, SOFT, false);
            ui.text(data, estimate(link, hidden), 14, INK, true);
            TextView code = ui.text(data, url.substring(url.lastIndexOf('/') + 1), 12, SOFT, false);
            code.setSingleLine();
            code.setEllipsize(TextUtils.TruncateAt.MIDDLE);
            String version = " lần " + (card.total - i) + ", " + stamp(link);
            ImageView[] duplicate = new ImageView[1];
            duplicate[0] = ui.iconButton(row, R.drawable.ic_copy, "Sao chép link" + version, WHITE, GREEN,
                    () -> { if (copy.test(url)) Copied.show(duplicate[0]); });
            ui.margin(ui.icon(row, R.drawable.ic_next, 18, SOFT), 6, 0, 0);
            ui.click(row, () -> details.accept(complete(link, card.latest)));
        }
        if (extend && card.cursor != null)
            ListState.more(ui, parent, 0, more, part(card.id), "Xem link cũ hơn", !loading, () -> load.accept(card.cursor, card.id));
    }

    /** An older link comes without the name and picture that its card already shows. */
    private static JSONObject complete(JSONObject link, JSONObject latest) {
        try {
            JSONObject whole = new JSONObject(link.toString());
            for (String key : new String[]{"product_name","image_url"})
                if (whole.isNull(key) && !latest.isNull(key)) whole.put(key, latest.get(key));
            return whole;
        } catch (JSONException impossible) { throw new IllegalStateException(impossible); }
    }
}
