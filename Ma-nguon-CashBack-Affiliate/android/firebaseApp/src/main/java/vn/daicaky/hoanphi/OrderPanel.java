package vn.daicaky.hoanphi;

import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.Ui.*;

/** Rows belong to a filter. Summary always covers the entire linked account. */
final class OrderPanel {
    private final Ui ui;
    static final String PART = "orders";
    private final Consumer<String> request;
    private final More more;
    private final Runnable home, support, toggle;
    private final Consumer<String> center;
    private final Consumer<JSONObject> showOrder;
    private final ArrayList<JSONObject> rows = new ArrayList<>();
    private JSONObject balance;
    private WalletFunds funds;
    private int filter;
    private String cursor;
    private boolean loaded;
    private final ProductImage pictures;
    final Freshness money = new Freshness();
    boolean hidden;

    OrderPanel(Ui ui, ProductImage pictures, Consumer<String> request, More more, Runnable home, Runnable support, Consumer<String> center, Runnable toggle, Consumer<JSONObject> showOrder) {
        this.ui = ui;
        this.pictures = pictures;
        this.request = request;
        this.more = more;
        this.home = home;
        this.support = support;
        this.center = center;
        this.toggle = toggle;
        this.showOrder = showOrder;
    }

    String group() { return OrderText.GROUPS[filter]; }

    void clear() {
        searching = false;
        search = "";
        balance = null;
        funds = null;
        money.clear();
        clearRows();
    }

    private void clearRows() {
        rows.clear();
        loaded = false;
        cursor = null;
    }

    void updateBalance(JSONObject result) {
        JSONObject value = result.optJSONObject("balance");
        WalletFunds snapshot = WalletFunds.from(result);
        if (value == null || value.optInt("counted_orders",-1)<0 || value.optInt("waiting_orders",-1)<0
                || !value.has("estimated_return_vnd") || !value.has("last_sync_at") || !value.has("sync_failed"))
            throw new IllegalArgumentException();
        if (balance != null && (value.optLong("last_sync_at") != balance.optLong("last_sync_at")
                || !java.util.Objects.equals(snapshot, funds))) clearRows();
        funds = snapshot;
        balance = value;
        money.loaded(System.currentTimeMillis() / 1000);
    }

    static void validateOrder(JSONObject row) {
        if (row == null || !row.optString("checkout_id").matches("[1-9][0-9]{0,31}")
                || !ShopeeLink.validResult(row.optString("url"))
                || row.optInt("share_bps",-1)<0 || row.optInt("share_bps")>10000)
            throw new IllegalArgumentException();
        OrderText.label(row.optString("purchase_status"));
    }

    boolean receive(JSONObject result, boolean append) {
        JSONArray page = result.optJSONArray("items");
        if (page == null || !group().equals(result.optString("group"))) throw new IllegalArgumentException();
        ArrayList<JSONObject> incoming = new ArrayList<>();
        for (int i=0; i<page.length(); i++) {
            JSONObject row = page.optJSONObject(i);
            validateOrder(row);
            incoming.add(row);
        }
        updateBalance(result);
        if (append && !loaded) return false;
        if (!append) rows.clear();
        rows.addAll(incoming);
        cursor = result.isNull("next_cursor") ? null : result.optString("next_cursor");
        loaded = true;
        return true;
    }

    private Long amount(JSONObject obj) {
        return obj.isNull("estimated_return_vnd") ? null : obj.optLong("estimated_return_vnd");
    }

    void summary(LinearLayout card, boolean loading, Runnable openWallet) {
        if (balance == null && loading) {
            ui.margin(ui.text(card, "Ví của tôi", 14, INK, true), 0, 14, 8);
            Skeleton.amounts(ui, card, "Đang tải số dư");
            return;
        }
        long sync = balance == null ? 0 : balance.optLong("last_sync_at");
        boolean ready = funds != null && sync > 0;
        LinearLayout columns = ui.row(card);
        columns.setGravity(Gravity.TOP);
        // The eye reaches into the side padding, so its whole 48dp can be touched.
        ((LinearLayout.LayoutParams)columns.getLayoutParams()).rightMargin = -ui.dp(13);
        LinearLayout left = ui.column(columns);
        ui.flex(left);
        LinearLayout title = ui.row(left);
        title.setMinimumHeight(ui.dp(48));
        ui.text(title, "Ví của tôi", 14, INK, true);
        ui.margin(ui.icon(title, R.drawable.ic_next, 14, SOFT), 4, 0, 0);
        walletNumber(left, ready ? funds.display(hidden) : "—", INK);
        if (funds == null && balance != null) {
            waitingAmount(left, "Dự kiến", OrderText.estimate(amount(balance), hidden), Tone.WAIT);
        } else {
            waitingAmount(left, "Chờ duyệt", ready ? OrderText.amount(funds.pending(), hidden) : "—",
                    ready ? Tone.waiting(funds.pending()) : Tone.MUTED);
        }
        ui.click(left, openWallet);

        View rule = ui.add(columns, new View(ui.a), 1, -1);
        rule.setBackgroundColor(ui.bg(BORDER));
        ui.margin(rule, 13, 14, 2);
        LinearLayout right = ui.column(columns);
        ui.flex(right);
        LinearLayout heading = ui.row(right);
        heading.setMinimumHeight(ui.dp(48));
        TextView label = ui.text(heading, "Tổng đã nhận", 14, SOFT, false);
        ui.flex(label);
        // On two lines the label would touch the amount below it.
        label.setMaxLines(1);
        label.setAutoSizeTextTypeUniformWithConfiguration(10, 14, 1, android.util.TypedValue.COMPLEX_UNIT_SP);
        ImageView eye = ui.iconButton(heading, hidden ? R.drawable.ic_hide : R.drawable.ic_eye,
                hidden ? "Hiện số tiền" : "Ẩn số tiền", 0, SOFT, toggle);
        ui.pad(eye, 15, 15);
        walletNumber(right, ready ? funds.total(hidden) : "—", MONEY);
        int missing = balance == null ? 0 : balance.optInt("waiting_orders");
        int purchased = balance == null ? 0 : balance.optInt("counted_orders") + missing;
        ui.text(right, sync > 0 ? purchased + " đơn đã mua" : "Chưa có số liệu", 13, SOFT, false);
        ui.click(right, openWallet);

        if (ready && funds.waitingOrders() > 0)
            waitingAmount(card, "Chờ đối soát", OrderText.amount(funds.waiting(), hidden), Tone.waiting(funds.waiting()));
        if (balance == null || funds == null || sync == 0)
            ui.margin(ui.text(card, loading ? "Đang tải số dư…" : funds == null
                    ? "Chưa tải được số dư khả dụng" : "Chưa đồng bộ", 12, SOFT, false), 0, 6, 0);
        if (missing > 0) ui.text(card, missing + " đơn chờ số liệu", 12, SOFT, false);
        if (balance != null && balance.optBoolean("sync_failed"))
            ui.margin(ListState.stale(ui, card), 0, 6, 0);
        if (funds != null && funds.review() > 0)
            ui.text(card, funds.review() + " đơn tạm giữ để kiểm tra lại", 12, GOLD, true);
    }

    private void walletNumber(LinearLayout box, String amount, int color) {
        TextView number = ui.text(box, amount, 24, color, true);
        number.setMinHeight(ui.dp(33));
        number.setGravity(Gravity.CENTER_VERTICAL);
        number.setMaxLines(1);
        number.setAutoSizeTextTypeUniformWithConfiguration(10, 24, 1, android.util.TypedValue.COMPLEX_UNIT_SP);
        // The title row is tall for the eye button. Pull the number up to keep the usual distance.
        ui.margin(number, 0, -9, 2);
    }

    private void waitingAmount(LinearLayout parent, String label, String amount, Tone tone) {
        android.text.SpannableString text = new android.text.SpannableString(label + " " + amount);
        int start = label.length() + 1;
        text.setSpan(new android.text.style.ForegroundColorSpan(ui.fg(tone.amount(hidden))), start, text.length(), 0);
        if (hidden || tone != Tone.MUTED) text.setSpan(new android.text.style.StyleSpan(android.graphics.Typeface.BOLD), start, text.length(), 0);
        ui.text(parent, "", 13, SOFT, false).setText(text);
    }

    private String search = "";
    private boolean searching;

    /** Back leaves the search before it leaves the page. False when nothing was being searched. */
    boolean closeSearch() {
        boolean was = searching;
        searching = false;
        search = "";
        return was;
    }

    private void filter(int target) {
        if (target == filter) return;
        filter = target;
        clearRows();
        request.accept(null);
    }

    void render(boolean loading, String warning) {
        LinearLayout card = TabHeader.card(ui, 46);
        totals(card, loading);
        View summary = (View)card.getParent();
        LinearLayout top = ui.row(ui.body);
        top.setPadding(ui.dp(18), ui.dp(10), ui.dp(8), 0);
        TextView heading = ui.text(top, "", 17, INK, true);
        ui.flex(heading);
        LinearLayout find = ui.row(top);
        find.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
        find.setMinimumHeight(ui.dp(48));
        ui.pad(find, 10, 6);
        ui.icon(find, R.drawable.ic_search, 18, GREEN);
        ui.margin(ui.text(find, "Tìm trong danh sách", 14, GREEN, true), 6, 0, 0);
        LinearLayout box = ui.row(ui.body);
        box.setBackground(ui.shape(WHITE, 26));
        box.setElevation(ui.dp(1));
        ui.margin(box, 14, 12, 10);
        box.setPadding(ui.dp(16), 0, ui.dp(4), 0);
        new FilterBar(ui, ui.body, OrderText.FILTERS, this::filter).select(filter, !loading);
        LinearLayout list = ui.column(ui.body);
        EditText field = searchField(box, list, heading, loading, warning);
        // The keyboard takes half of the screen, so a search leaves only the field, the filters and what it found.
        Runnable arrange = () -> {
            summary.setVisibility(searching ? View.GONE : View.VISIBLE);
            top.setVisibility(searching ? View.GONE : View.VISIBLE);
            box.setVisibility(searching ? View.VISIBLE : View.GONE);
        };
        android.view.inputmethod.InputMethodManager keyboard =
                ui.a.getSystemService(android.view.inputmethod.InputMethodManager.class);
        ui.click(find, () -> {
            searching = true;
            results(list, heading, loading, warning);
            arrange.run();
            ui.scroll.scrollTo(0, 0);
            field.requestFocus();
            field.post(() -> keyboard.showSoftInput(field, 0));
        });
        ui.iconButton(box, R.drawable.ic_clear, "Đóng tìm kiếm", 0, SOFT, () -> {
            closeSearch();
            keyboard.hideSoftInputFromWindow(field.getWindowToken(), 0);
            field.setText("");
            results(list, heading, loading, warning);
            arrange.run();
            ui.body.requestFocus();
        });
        arrange.run();
        results(list, heading, loading, warning);
        LinearLayout help = ui.card(14);
        ui.pad(help, 14, 4);
        ui.item(help, R.drawable.ic_tickets, "Thiếu đơn? Báo cho chúng tôi", "Tra mã đơn hoặc gửi yêu cầu kiểm tra", support);
        View rule = ui.add(help, new View(ui.a), -1, 1);
        rule.setBackgroundColor(ui.bg(LINE));
        ui.item(help, R.drawable.ic_support_clock, "Khi nào đơn xuất hiện?", "", this::timing);
        if (balance != null)
            ui.note(ui.body, OrderText.sync(balance.optLong("last_sync_at")));
    }

    private void totals(LinearLayout card, boolean loading) {
        card.setPadding(ui.dp(17), ui.dp(4), ui.dp(14), ui.dp(16));
        LinearLayout head = ui.row(card);
        ui.flex(ui.text(head, "Tổng của tất cả đơn", 15, INK, true));
        LinearLayout eye = ui.row(head);
        eye.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
        eye.setMinimumHeight(ui.dp(48));
        ui.icon(eye, hidden ? R.drawable.ic_hide : R.drawable.ic_eye, 18, SOFT);
        ui.margin(ui.text(eye, hidden ? "Hiện số" : "Ẩn số", 13, SOFT, true), 5, 0, 0);
        ui.click(eye, toggle);
        if (balance == null) {
            if (loading) Skeleton.amounts(ui, card, "Đang tải số liệu");
            else ui.note(card, "Chưa có dữ liệu");
            return;
        }
        LinearLayout columns = ui.row(card);
        columns.setGravity(Gravity.TOP);
        boolean synced = balance.optLong("last_sync_at") > 0;
        if (funds == null) {
            // The server has no wallet yet, so nothing can be called received.
            total(columns, "Hoàn dự kiến", OrderText.estimate(amount(balance), hidden), Tone.WAIT);
        } else {
            total(columns, "Đã vào ví", synced ? funds.received(hidden) : "—",
                    synced && funds.credited() > 0 ? Tone.CREDIT : Tone.OUT);
            View rule = ui.add(columns, new View(ui.a), 1, -1);
            rule.setBackgroundColor(ui.bg(BORDER));
            ui.margin(rule, 12, 0, 0);
            total(columns, "Đang chờ", synced ? OrderText.expected(amount(balance), funds.expected(), hidden) : "—",
                    synced ? Tone.waiting(funds.expected()) : Tone.OUT);
        }
        int missing = balance.optInt("waiting_orders");
        if (synced && missing > 0)
            ui.margin(ui.text(card, missing + " đơn chờ số liệu, chưa tính vào tổng", 13, SOFT, false), 0, 8, 0);
        if (balance.optBoolean("sync_failed"))
            ui.margin(ListState.stale(ui, card), 0, 8, 0);
    }

    private void total(LinearLayout columns, String label, String amount, Tone tone) {
        LinearLayout column = ui.column(columns);
        ui.flex(column);
        ui.text(column, label, 14, SOFT, false);
        TextView number = ui.text(column, amount, 23, tone.amount(hidden), true);
        number.setMaxLines(1);
        number.setAutoSizeTextTypeUniformWithConfiguration(10, 23, 1, android.util.TypedValue.COMPLEX_UNIT_SP);
        ui.margin(number, 0, 2, 0);
    }

    private EditText searchField(LinearLayout box, LinearLayout list, TextView heading, boolean loading, String warning) {
        ui.icon(box, R.drawable.ic_search, 20, SOFT);
        EditText field = ui.add(box, new EditText(ui.a), 0, -2);
        ui.flex(field);
        field.setSingleLine();
        field.setTextSize(15);
        field.setTextColor(ui.fg(INK));
        field.setHintTextColor(ui.fg(SOFT));
        field.setHint("Tên sản phẩm hoặc mã đơn");
        field.setBackground(null);
        field.setMinimumHeight(ui.dp(50));
        field.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(80)});
        field.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_DONE);
        field.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        ui.pad(field, 10, 10);
        field.setText(search);
        field.setSelection(search.length());
        field.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            public void onTextChanged(CharSequence s, int start, int before, int count) {}
            public void afterTextChanged(android.text.Editable s) {
                search = s.toString();
                results(list, heading, loading, warning);
            }
        });
        return field;
    }

    private LinearLayout resultCard(LinearLayout list) {
        LinearLayout card = ui.column(list);
        card.setBackground(ui.shape(WHITE, 22));
        card.setElevation(ui.dp(1));
        ui.margin(card, 14, 11, 0);
        ui.pad(card, 18, 17);
        return card;
    }

    private void results(LinearLayout list, TextView heading, boolean loading, String warning) {
        list.removeAllViews();
        // The totals say this too, but a search hides them. "Not found" may only mean "not synchronised".
        if (searching && balance != null && balance.optBoolean("sync_failed"))
            ui.margin(ListState.stale(ui, list), 18, 12, 0);
        if (!warning.isEmpty()) ListState.problem(ui, list, warning, loading, () -> request.accept(null));
        String query = OrderText.normalize(search);
        // The size describes the whole list, so it is hidden while a search shows part of it.
        heading.setText(OrderText.heading(filter, ui.largeText() || !query.isEmpty() || !loaded
                || cursor != null ? -1 : rows.size()));
        boolean any = false;
        for (JSONObject row : rows) {
            String name = title(row);
            String id = row.optString("checkout_id");
            if (!OrderText.matches(query, id, row.isNull("order_sn") ? null : row.optString("order_sn"), name)) continue;
            any = true;
            LinearLayout entry = resultCard(list);
            ui.pad(entry, 14, 14);
            LinearLayout line = ui.row(entry);
            line.setGravity(Gravity.TOP);
            pictures.picture(ui, line, 60, row.optString("image_url"));
            LinearLayout info = ui.column(line);
            ui.flex(info);
            ((LinearLayout.LayoutParams)info.getLayoutParams()).setMarginStart(ui.dp(12));
            TextView product = ui.text(info, name, 15, INK, true);
            product.setMaxLines(2);
            product.setEllipsize(android.text.TextUtils.TruncateAt.END);
            OrderCredit credit = OrderCredit.of(row);
            // Beside a long status there is no room for the amount in large text or on a narrow phone.
            boolean narrow = ui.largeText() || ui.a.getResources().getConfiguration().screenWidthDp < 360;
            LinearLayout money = narrow ? ui.column(info) : ui.row(info);
            ui.margin(money, 0, 6, 0);
            TextView refund = ui.text(money, OrderText.refund(amount(row), hidden), 17, credit.money(amount(row)).amount(hidden), true);
            if (!narrow) ui.flex(refund);
            TextView badge = OrderBreakdown.badge(ui, money, row);
            if (narrow) ui.margin(badge, 0, 4, 0);
            Long price = row.isNull("order_value_vnd") ? null : row.optLong("order_value_vnd");
            String subtitle = OrderText.subtitle(price, hidden, row.optLong("recorded_at"),
                    row.optLong("purchased_at"), id);
            ui.margin(ui.text(info, subtitle, 13, SOFT, false), 0, 4, 0);
            ui.click(entry, () -> showOrder.accept(row));
        }
        if (!any && warning.isEmpty()) {
            if (loading) { Skeleton.orders(ui, list); return; }
            if (!loaded) ListState.problem(ui, list, "Chưa tải được đơn hàng.", false, () -> request.accept(null));
            else if (!query.isEmpty()) {
                String code = SupportText.code(search);
                LinearLayout card = ListState.empty(ui, list, R.drawable.ic_search, "Chưa tìm thấy đơn", cursor == null
                        ? "Không có đơn phù hợp trong mục “" + OrderText.FILTERS[filter] + "”."
                        : "Không có trong các đơn đã tải. Bấm Tìm tiếp để tìm trong các đơn cũ hơn.");
                if (cursor == null || !code.isEmpty())
                    ui.margin(ui.action(card, code.isEmpty() ? "Trung tâm hỗ trợ" : "Gửi yêu cầu kiểm tra đơn", MINT, GREEN,
                            () -> center.accept(code)), 0, 16, 0);
            }
            else if (balance.optLong("last_sync_at") == 0)
                ListState.empty(ui, list, R.drawable.ic_support_clock, "Đang chờ số liệu đầu tiên",
                        "Đơn sẽ hiện ở đây sau lần cập nhật đầu tiên.");
            else if (filter != 0) {
                LinearLayout card = ListState.empty(ui, list, R.drawable.ic_box,
                        "Không có đơn nào ở mục “" + OrderText.FILTERS[filter] + "”", "Đơn của bạn có thể đang ở mục khác.");
                ui.margin(ui.action(card, "Xem tất cả đơn", MINT, GREEN, () -> filter(0)), 0, 16, 0);
            }
            else ui.margin(ui.primary(ListState.empty(ui, list, R.drawable.ic_box, "Chưa có đơn hàng nào",
                        "Tạo link ở Trang chủ rồi mở Shopee từ link đó để mua. Đơn sẽ hiện ở đây khi được ghi nhận."),
                        "Về Trang chủ dán link", home), 0, 16, 0);
        }
        if (cursor != null) ListState.more(ui, list, 14, more, PART, query.isEmpty() ? "Xem thêm" : "Tìm tiếp",
                !loading, () -> request.accept(cursor));
    }

    void help() {
        HelpSheet.show(ui, "Theo dõi đơn hàng",
                "Đã vào ví", "Tiền hoàn đã cộng vào Ví, kể cả phần bạn đã rút.",
                "Đang chờ", "Tiền dự kiến chưa vào ví, có thể thay đổi. Đơn mua xong vẫn có thể đang chờ duyệt hoặc chờ đối soát. Dấu “—” là chưa có số liệu.",
                "Hai số này gồm đơn nào?", "Tất cả đơn của bạn, trừ đơn đã hủy và đơn chờ số liệu. Đổi bộ lọc không làm đổi hai số này.",
                "Hoàn thành chưa phải đã nhận tiền", "Bộ lọc chia theo trạng thái mua hàng trên Shopee. Tiền hoàn vào ví sau khi hoa hồng được duyệt và đối soát.");
    }

    private void timing() {
        HelpSheet.show(ui, "Khi nào đơn xuất hiện?",
                "Sau 24–48 giờ", "Đơn mới cần thời gian để hiện ở đây sau khi bạn mua qua link hoàn tiền.",
                "Số tiền đến sau", "Số dự kiến hiện khi Shopee gửi số liệu hoa hồng.",
                "Xem số mới nhất", "Bấm nút tải lại ở góc trên bên trái. Quá 48 giờ vẫn chưa thấy đơn thì chọn “Thiếu đơn? Báo cho chúng tôi”.");
    }

    private String title(JSONObject row) {
        return row.isNull("product_name") ? "Đơn Shopee" : row.optString("product_name");
    }

}
