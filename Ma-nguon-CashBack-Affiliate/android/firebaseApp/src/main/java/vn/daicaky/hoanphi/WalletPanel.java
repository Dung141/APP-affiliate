package vn.daicaky.hoanphi;

import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.function.Consumer;
import java.util.function.Predicate;
import static vn.daicaky.hoanphi.Ui.*;

final class WalletPanel {
    private static final String[] GROUPS = {"cash", "in", "out"};
    private static final String[] LABELS = {"Tất cả", "Tiền vào", "Tiền ra", "Lệnh rút"};
    private final Ui ui;
    private final Runnable support, back, toggle, orders, recipient, account, guide;
    private final java.util.function.BiConsumer<RecipientPanel,JSONObject> send;
    private RecipientPanel history;
    private boolean restoreCapture;
    private static final int SECURE = android.view.WindowManager.LayoutParams.FLAG_SECURE;
    static final String PART = "wallet";
    private final Consumer<String> request;
    private final Predicate<String> openOrder;
    private final More more;
    /** The movement whose order is being opened. Its sheet stays until the order is here. */
    private record Opening(android.app.Dialog sheet, BusyButton button, TextView notice) {}
    private Opening opening;
    private final ArrayList<CashMovement> rows = new ArrayList<>();
    private JSONObject balance, parts;
    private WalletFunds funds;
    private String cursor;
    private int filter;
    private long reserved;
    private boolean completeHistory, summaryChanged, masked;
    private LinearLayout tabs, feed, list, empty;
    private FilterBar filters;
    private final ArrayList<LinearLayout> cells = new ArrayList<>();
    private final ArrayList<Day> days = new ArrayList<>();
    private record Day(WalletDays span, View heading, View card) {}
    private ImageView reload;

    boolean loaded() { return balance != null; }

    /** False once the customer closed the details, which gives up on the order. */
    boolean waiting() { return opening != null && opening.sheet().isShowing(); }

    /** The message stands above the movements, which may be scrolled away. */
    void showProblem() {
        if (feed == null) return;
        LinearLayout filters = tabs;
        ui.scroll.post(() -> { if (ui.scroll.getScrollY() > filters.getTop()) ui.scroll.smoothScrollTo(0,filters.getTop()); });
    }

    void orderFailed(String message) {
        if (waiting()) {
            opening.button().idle();
            ui.tell(opening.notice(),message,Tone.DANGER);
        }
        opening = null;
    }

    boolean owns(LinkHome.PrivatePanel panel) { return history == panel; }

    void leaveHistory() {
        history = null;
        if (restoreCapture) ui.a.getWindow().clearFlags(SECURE);
        restoreCapture = false;
    }

    void detach() {
        tabs = feed = list = empty = null;
        filters = null;
        cells.clear();
        days.clear();
        reload = null;
    }

    WalletPanel(Ui ui, Runnable back, Runnable toggle, Runnable orders, Runnable recipient,
                java.util.function.BiConsumer<RecipientPanel,JSONObject> send, Runnable guide, Runnable account,
                Consumer<String> request, More more, Predicate<String> openOrder, Runnable support) {
        this.more = more;
        this.support = support;
        this.openOrder = openOrder;
        this.ui = ui;
        this.back = back;
        this.toggle = toggle;
        this.orders = orders;
        this.recipient = recipient;
        this.send = send;
        this.guide = guide;
        this.account = account;
        this.request = request;
    }

    void clear() {
        leaveHistory();
        detach();
        completeHistory = false;
        rows.clear();
        cursor = null;
        balance = parts = null;
        funds = null;
        filter = 0;
    }

    void refreshHistory() {
        if (history != null && !history.submitting()) history.start();
    }

    String group() { return GROUPS[filter]; }

    private static Long amount(JSONObject source, String key) {
        if (!source.has(key)) throw new IllegalArgumentException();
        return source.isNull(key) ? null : source.optLong(key, Long.MIN_VALUE);
    }

    boolean receive(JSONObject result, boolean append) {
        JSONObject totals = result.optJSONObject("balance");
        JSONObject split = result.optJSONObject("breakdown");
        JSONArray entries = result.optJSONArray("items");
        if (!group().equals(result.optString("group")) || totals == null || split == null || entries == null)
            throw new IllegalArgumentException();
        if (append && (balance == null || totals.optLong("last_sync_at") != balance.optLong("last_sync_at")))
            return false;
        for (String key : new String[]{"pending_vnd","approved_vnd","pending_orders","approved_orders","cancelled_orders"}) {
            if (split.optLong(key, -1) < 0) throw new IllegalArgumentException();
        }
        Long total = amount(totals, "estimated_return_vnd");
        if (totals.optInt("counted_orders",-1) != split.optInt("pending_orders") + split.optInt("approved_orders")
                || totals.optInt("waiting_orders",-1) < 0 || (total == null) != (totals.optInt("counted_orders") == 0)
                || (total == null ? 0L : total) != split.optLong("pending_vnd") + split.optLong("approved_vnd"))
            throw new IllegalArgumentException();

        WalletFunds snapshot = WalletFunds.from(result);
        if (append && !java.util.Objects.equals(funds, snapshot)) return false;
        CashMovement previous = append && !rows.isEmpty() ? rows.get(rows.size()-1) : null;
        ArrayList<CashMovement> page = new ArrayList<>();
        for (int i=0; i<entries.length(); i++) {
            JSONObject e = entries.optJSONObject(i);
            if (e == null) throw new IllegalArgumentException();
            CashMovement entry = new CashMovement(e.optLong("movement_id"),e.optLong("happened"),
                    e.optString("kind"),e.optLong("delta_vnd"),OrderText.tail(e),
                    e.optLong("order_event"),e.optLong("payout_id"),
                    e.optBoolean("refunded") ? "refunded" : e.optString("state"),
                    e.isNull("prize_month") ? "" : e.optString("prize_month"),e.optInt("place"),
                    e.optBoolean("reported") ? CashMovement.Report.SENT
                            : e.optBoolean("can_report") ? CashMovement.Report.CAN : CashMovement.Report.NONE);
            if ((previous != null && !entry.olderThan(previous)) ||
                    !entry.matches(group()))
                throw new IllegalArgumentException();
            page.add(entry);
            previous = entry;
        }
        String next = result.isNull("next_cursor") ? null : result.optString("next_cursor");
        if (next != null && (page.isEmpty() || !next.equals(Long.toString(previous.id()))))
            throw new IllegalArgumentException();
        long held = snapshot == null ? 0 : result.optJSONObject("settlement").optLong("reserved_vnd");
        summaryChanged = balance == null || !java.util.Objects.equals(funds,snapshot) || reserved != held
                || parts.optLong("pending_vnd") != split.optLong("pending_vnd")
                || (balance.optLong("last_sync_at")==0) != (totals.optLong("last_sync_at")==0)
                || balance.optBoolean("sync_failed") != totals.optBoolean("sync_failed");
        // Only an unpaginated response for all directions can serve every chip locally.
        completeHistory = filter == 0 && !append && next == null;
        if (!append) rows.clear();
        rows.addAll(page);
        balance = totals;
        parts = split;
        funds = snapshot;
        reserved = held;
        cursor = next;
        return true;
    }

    void render(boolean loading, String warning, boolean hidden) {
        reload = TabHeader.show(ui,"Ví của tôi","Tải lại ví",loading,() -> request.accept(null),"Cách đọc ví",this::help);
        if (balance == null && !warning.isEmpty()) {
            ListState.problem(ui, ui.body, warning, loading, () -> request.accept(null));
        }
        if (balance == null) {
            if (loading) {
                Skeleton.wallet(ui,balanceCard());
                Skeleton.movements(ui,ui.body);
            }
            return;
        }
        masked = hidden;
        summaryChanged = false;
        summary(hidden);
        if (balance.optBoolean("sync_failed"))
            ui.margin(ListState.stale(ui,ui.body),18,10,0);
        LinearLayout history = ui.row(ui.body);
        ui.margin(history,17,8,0);
        history.setMinimumHeight(ui.dp(44));
        ui.flex(ui.text(history,"Lịch sử giao dịch",18,INK,true));
        filters = new FilterBar(ui,ui.body,LABELS,this::choose);
        tabs = filters.view;
        feed = ui.column(ui.body);
        update(loading,warning,hidden);
    }

    private void choose(int index) {
        if (history != null && history.submitting()) return;
        if (index == GROUPS.length) {
            if (history != null || !reload.isEnabled()) return;
            restoreCapture = (ui.a.getWindow().getAttributes().flags & SECURE) == 0;
            ui.a.getWindow().addFlags(SECURE);
            history = new RecipientPanel(ui, () -> update(false,"",masked), back, send, true,false,masked,support,this::showAll);
            history.onBalanceChange = () -> request.accept(null);
            history.start();
            return;
        }
        if (history != null) {
            leaveHistory();
            if (filter == index || completeHistory) {
                filter = index;
                update(false,"",masked);
                return;
            }
        }
        if (filter == index) return;
        filter = index;
        if (completeHistory) {
            controls(false);
            keepPosition();
            showMatchingRows();
            return;
        }
        cursor = null;
        rows.clear();
        request.accept(null);
    }

    /** Leave the withdrawals and show the balance and every movement, freshly loaded. */
    private void showAll() {
        if (history == null || reload == null || !reload.isEnabled()) return;
        leaveHistory();
        filter = 0;
        completeHistory = false;
        cursor = null;
        rows.clear();
        ui.scroll.smoothScrollTo(0,0);
        request.accept(null);
    }

    private void controls(boolean loading) {
        TabHeader.enable(reload,!loading);
        filters.select(history == null ? filter : GROUPS.length,!loading);
    }

    // A short or empty result must not force ScrollView to move the filter row.
    private void keepPosition() {
        if (feed.getTop() == 0) return;
        int y = Math.min(ui.scroll.getScrollY(),tabs.getTop());
        feed.setMinimumHeight(Math.max(0,ui.scroll.getHeight()+y-feed.getTop()-ui.body.getPaddingBottom()));
    }

    boolean update(boolean loading, String warning, boolean hidden) {
        if (feed == null || balance == null || summaryChanged || masked != hidden) return false;
        controls(loading || (history != null && history.submitting()));
        keepPosition();
        feed.removeAllViews();
        list = empty = null;
        cells.clear();
        days.clear();
        if (!warning.isEmpty()) {
            completeHistory = false;
            ListState.problem(ui,feed,warning,loading,() -> request.accept(null));
        }
        if (history != null) {
            if (loading) ui.note(feed,"Đang cập nhật ví…");
            else history.renderHistory(feed,hidden);
            return true;
        }
        if (!rows.isEmpty()) {
            list = ui.column(feed);
            for (WalletDays span : WalletDays.split(rows,LocalDate.now(OrderNotice.ZONE))) {
                TextView heading = ui.text(list,span.day(),13,SOFT,true);
                ui.margin(heading,20,14,6);
                LinearLayout card = ui.card(list,0);
                ui.pad(card,0,4);
                for (int i=span.from(); i<span.to(); i++) {
                    LinearLayout item = ui.column(card);
                    View divider = ui.add(item,new View(ui.a),-1,1);
                    divider.setBackgroundColor(ui.bg(LINE));
                    ((LinearLayout.LayoutParams)divider.getLayoutParams()).setMarginStart(ui.dp(70));
                    movement(item,rows.get(i),loading,hidden);
                    cells.add(item);
                }
                days.add(new Day(span,heading,card));
            }
        }
        if (completeHistory || (list == null && !loading && warning.isEmpty())) {
            empty = ui.column(feed);
        }
        showMatchingRows();
        if (loading && rows.isEmpty()) Skeleton.movements(ui,feed);
        else if (loading && cursor == null) ui.note(feed,"Đang cập nhật giao dịch…");
        if (cursor != null) ListState.more(ui,feed,14,more,PART,"Xem thêm",!loading,() -> request.accept(cursor));
        ui.note(feed,OrderText.sync(balance.optLong("last_sync_at")));
        return true;
    }

    private void showMatchingRows() {
        boolean any = false;
        for (Day day : days) {
            boolean shown = false;
            for (int i=day.span().from(); i<day.span().to(); i++) {
                LinearLayout item = cells.get(i);
                boolean show = rows.get(i).matches(group());
                item.setVisibility(show ? View.VISIBLE : View.GONE);
                item.getChildAt(0).setVisibility(shown ? View.VISIBLE : View.GONE);
                shown |= show;
            }
            // A heading without matching movements would look like missing data.
            day.heading().setVisibility(shown ? View.VISIBLE : View.GONE);
            day.card().setVisibility(shown ? View.VISIBLE : View.GONE);
            any |= shown;
        }
        if (empty == null) return;
        empty.setVisibility(any ? View.GONE : View.VISIBLE);
        if (any) return;
        empty.removeAllViews();
        LinearLayout card = ListState.empty(ui,empty,R.drawable.ic_wallet,
                filter == 0 ? "Chưa có giao dịch nào" : filter == 1 ? "Chưa có tiền vào" : "Chưa có tiền ra",
                filter == 0 ? "Tiền vào và tiền ra khỏi ví sẽ hiện ở đây."
                        : filter == 1 ? "Tiền hoàn hiện ở đây sau khi được duyệt và đối soát." : "Các lần rút tiền sẽ hiện ở đây.");
        if (filter == 0) ui.margin(ui.action(card,"Xem đơn hàng",MINT,GREEN,orders),0,16,0);
    }

    private LinearLayout balanceCard() {
        LinearLayout backdrop = ui.column(ui.body);
        ui.add(backdrop,new View(ui.a),-1,108).setBackgroundColor(ui.bg(LEAF));
        LinearLayout card = ui.column(backdrop);
        ui.margin(card,16,-108,6);
        card.setBackground(ui.shape(WHITE,22));
        card.setElevation(ui.dp(2));
        ui.pad(card,20,14);
        return card;
    }

    private void summary(boolean hidden) {
        LinearLayout card = balanceCard();
        LinearLayout top = ui.row(card);
        ui.text(top,"Số dư khả dụng",15,SOFT,false);
        ui.iconButton(top,hidden ? R.drawable.ic_hide : R.drawable.ic_eye,
                hidden ? "Hiện số tiền" : "Ẩn số tiền",0,SOFT,toggle);
        long sync = balance.optLong("last_sync_at");
        TextView total = ui.text(card,funds == null || sync == 0 ? "—" : funds.display(hidden),35,GREEN,true);
        fit(ui,total,35,49);
        if (funds == null) ui.text(card,"Chưa tải được số dư",13,SOFT,false);
        if (funds != null && funds.review() > 0)
            ui.text(card,funds.review()+" đơn tạm giữ để kiểm tra lại",13,GOLD,true);
        ui.margin(ui.primary(card,"Rút tiền",recipient),0,12,8);
        ui.divider(card);
        LinearLayout values = ui.row(card);
        figure(values,"Chờ duyệt",sync == 0 ? "—" : OrderText.amount(parts.optLong("pending_vnd"),hidden),
                (sync == 0 ? Tone.MUTED : Tone.waiting(parts.optLong("pending_vnd"))).amount(hidden),() -> breakdown(hidden));
        ui.add(values,new View(ui.a),1,44).setBackgroundColor(ui.bg(LINE));
        figure(values,"Đang rút",funds == null ? "—" : OrderText.amount(reserved,hidden),
                Tone.waiting(reserved).amount(hidden),() -> choose(GROUPS.length));
        LinearLayout bank = ui.card(7);
        ui.pad(bank,16,12);
        LinearLayout row = ui.row(bank);
        ImageView icon = ui.icon(row,R.drawable.ic_bank,40,GREEN);
        icon.setBackground(ui.shape(MINT,14));
        ui.pad(icon,9,9);
        TextView label = ui.text(row,"Tài khoản nhận tiền",15,INK,true);
        ui.flex(label);
        ui.margin(label,12,0,0);
        ui.icon(row,R.drawable.ic_next,18,SOFT);
        ui.click(bank,account);
    }

    static void fit(Ui ui,TextView amount,int size,int height) {
        amount.setMaxLines(1);
        amount.setMinHeight(ui.dp(height));
        amount.setAutoSizeTextTypeUniformWithConfiguration(12,size,1,android.util.TypedValue.COMPLEX_UNIT_SP);
    }

    private void figure(LinearLayout parent,String title,String value,int color,Runnable action) {
        LinearLayout box = ui.column(parent);
        ui.flex(box);
        if (parent.getChildCount()>1) box.setPadding(ui.dp(16),0,0,0);
        LinearLayout heading = ui.row(box);
        ui.text(heading,title,14,SOFT,false);
        ui.margin(ui.icon(heading,R.drawable.ic_next,14,SOFT),4,0,0);
        fit(ui,ui.text(box,value,18,color,true),18,30);
        ui.click(box,action);
    }

    /** Where the cashback of every order is. The rows add up to the total below them. */
    private void breakdown(boolean hidden) {
        LinearLayout sheet = ui.sheet("Chi tiết tiền hoàn");
        LinearLayout table = ui.column(sheet);
        table.setBackground(ui.shape(LIGHT,16));
        ui.pad(table,14,6);
        ui.margin(table,0,14,0);
        boolean synced = balance.optLong("last_sync_at") > 0;
        long pending = parts.optLong("pending_vnd"), approved = parts.optLong("approved_vnd");
        int approvedOrders = parts.optInt("approved_orders");
        share(table,"Chờ duyệt",parts.optInt("pending_orders"),pending,Tone.waiting(pending),synced,hidden);
        if (funds == null) share(table,"Đã duyệt",approvedOrders,approved,Tone.waiting(approved),synced,hidden);
        else {
            share(table,"Chờ đối soát",funds.waitingOrders(),funds.waiting(),Tone.waiting(funds.waiting()),synced,hidden);
            share(table,"Đã cộng vào ví",funds.orders(),funds.credited(),
                    funds.credited() > 0 ? Tone.CREDIT : Tone.MUTED,synced,hidden);
        }
        ui.divider(table);
        // Without any figure from Shopee the total is unknown, which is not the same as nothing.
        boolean known = synced && !balance.isNull("estimated_return_vnd");
        share(table,"Tổng tiền hoàn",known ? parts.optInt("pending_orders") + approvedOrders + " đơn" : "Chưa có số liệu",
                synced ? OrderText.expected(known ? pending + approved : null,pending + approved,hidden) : "—",Tone.OUT.text);
        StringBuilder left = new StringBuilder();
        if (synced && pending + (funds == null ? approved : funds.waiting()) > 0)
            left.append("Tiền chờ duyệt và chờ đối soát còn có thể thay đổi.");
        int missing = balance.optInt("waiting_orders"), cancelled = parts.optInt("cancelled_orders");
        if (synced && missing > 0) left.append(" Chưa tính ").append(missing).append(" đơn chờ số liệu.");
        if (synced && cancelled > 0) left.append(" Không tính ").append(cancelled).append(" đơn đã hủy.");
        if (left.length() > 0) ui.margin(ui.text(sheet,left.toString().trim(),14,SOFT,false),0,12,0);
        if (funds != null && funds.bonus() > 0)
            ui.margin(ui.text(sheet,"Thưởng xếp hạng " + OrderText.amount(funds.bonus(),hidden)
                    + " được cộng riêng vào ví.",14,SOFT,false),0,8,0);
        ui.margin(ui.primary(sheet, "Xem đơn hàng", () -> { ui.close(); orders.run(); }), 0, 16, 0);
    }

    private void share(LinearLayout table, String title, int count, long sum, Tone tone, boolean synced, boolean hidden) {
        share(table,title,synced ? count + " đơn" : "Chưa có số liệu",synced ? OrderText.amount(sum,hidden) : "—",
                (synced ? tone : Tone.MUTED).amount(hidden));
    }

    private void share(LinearLayout table, String title, String detail, String amount, int color) {
        LinearLayout row = ui.row(table);
        ui.pad(row,0,8);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.text(words,title,15,INK,true);
        ui.text(words,detail,13,SOFT,false);
        TextView value = ui.text(row,amount,17,color,true);
        value.setFontFeatureSettings("tnum");
        ui.margin(value,10,0,0);
    }

    private static int icon(CashMovement entry, Tone tone) {
        if (entry.prize()) return R.drawable.ic_cup;
        if (tone == Tone.WAIT) return R.drawable.ic_support_clock;
        if (entry.delta() > 0) return R.drawable.ic_money_in;
        return tone == Tone.MUTED ? R.drawable.ic_money_back : R.drawable.ic_money_out;
    }

    private void mark(LinearLayout parent, CashMovement entry, MovementView view, int size, boolean hidden) {
        Tone tone = view.icon(hidden);
        ImageView mark = ui.icon(parent,icon(entry,view.icon()),size,tone.text);
        mark.setBackground(ui.shape(tone.surface,size/2));
        ui.pad(mark,size/4,size/4);
    }

    static TextView tag(Ui ui, LinearLayout parent, String state) {
        Tone tone = Tone.payout(state);
        TextView tag = ui.text(parent,RecipientText.withdrawalState(state),12,tone.text,true);
        tag.getLayoutParams().width = -2;
        ui.pad(tag,8,2);
        tag.setBackground(ui.shape(tone.surface,10));
        return tag;
    }

    private void movement(LinearLayout parent, CashMovement entry, boolean loading, boolean hidden) {
        MovementView view = MovementView.of(entry);
        LinearLayout row = ui.row(parent);
        ui.pad(row,14,12);
        mark(row,entry,view,44,hidden);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.margin(words,12,0,0);
        ui.text(words,entry.title(),15,INK,true);
        ui.text(words,entry.reference(),13,SOFT,false);
        LinearLayout side = ui.column(row);
        side.getLayoutParams().width = -2;
        side.setGravity(Gravity.END);
        int limit = (int)(ui.a.getResources().getDisplayMetrics().widthPixels * .38f);
        TextView value = ui.text(side,entry.value(hidden),17,view.tone().amount(hidden),true);
        value.getLayoutParams().width = -2;
        value.setGravity(Gravity.END);
        value.setFontFeatureSettings("tnum");
        value.setMaxWidth(limit);
        if (!view.label().isEmpty()) {
            TextView tag = tag(ui,side,entry.state());
            tag.setMaxWidth(limit);
            ui.margin(tag,0,4,0);
        }
        ui.click(row,() -> detail(entry,hidden));
        row.setEnabled(!loading);
    }

    private void detail(CashMovement entry, boolean hidden) {
        MovementView view = MovementView.of(entry);
        LinearLayout sheet = ui.sheet("Chi tiết giao dịch");
        LinearLayout top = ui.column(sheet);
        top.setGravity(Gravity.CENTER_HORIZONTAL);
        ui.margin(top,0,14,10);
        mark(top,entry,view,56,hidden);
        TextView title = ui.text(top,entry.title(),16,INK,true);
        title.setGravity(Gravity.CENTER);
        ui.margin(title,0,10,2);
        TextView value = ui.text(top,entry.value(hidden),30,view.tone().amount(hidden),true);
        value.setGravity(Gravity.CENTER);
        value.setFontFeatureSettings("tnum");
        if (!view.label().isEmpty()) ui.margin(tag(ui,top,entry.state()),0,6,0);
        TextView note = ui.text(top,view.note(),14,SOFT,false);
        note.setGravity(Gravity.CENTER);
        ui.margin(note,0,10,0);
        ui.divider(sheet);
        boolean withdrawal = entry.kind().equals("withdraw");
        ui.pair(sheet,withdrawal ? "Gửi lúc" : "Ghi nhận lúc",OrderText.timestamp(entry.when()),INK);
        if (entry.payout() > 0) ui.pair(sheet,"Lệnh rút","L"+entry.payout(),INK);
        else if (entry.prize()) ui.pair(sheet,"Xếp hạng",entry.ranking(),INK);
        else ui.pair(sheet,"Đơn hàng","…"+entry.suffix(),INK);
        if (view.action() == MovementView.Action.NONE) return;
        if (view.action() == MovementView.Action.ORDER) { orderButton(sheet,view.button(),Long.toString(entry.orderEvent())); return; }
        // The report of a transfer is shown with its receipt, so one button leads to both.
        boolean ask = entry.report() == CashMovement.Report.CAN;
        if (ask) ui.margin(ui.primary(sheet,"Chưa nhận được tiền",() -> receipt(entry,true)),0,14,0);
        String label = entry.report() == CashMovement.Report.SENT && !entry.state().equals("refunded")
                ? "Xem yêu cầu kiểm tra" : view.button();
        Runnable open = () -> receipt(entry,view.action() != MovementView.Action.RECEIPT ? null : false);
        ui.margin(ask ? ui.action(sheet,label,LIGHT,GREEN,open) : ui.primary(sheet,label,open),0,ask ? 9 : 14,0);
    }

    boolean writing() { return history != null && history.writing(); }

    /** The withdrawals, with one of them open unless report is null. */
    private void receipt(CashMovement entry, Boolean report) {
        ui.close();
        choose(GROUPS.length);
        if (history != null && report != null) history.openReceipt(entry.payout(),report);
    }

    private void orderButton(LinearLayout sheet, String label, String event) {
        TextView notice = ui.notice(sheet);
        ui.margin(notice,0,14,0);
        BusyButton[] button = new BusyButton[1];
        button[0] = new BusyButton(ui,sheet,label,0,true,() -> {
            ui.tell(notice,"",Tone.OUT);
            opening = new Opening(ui.dialog,button[0],notice);
            button[0].busy("Đang mở đơn…");
            if (!openOrder.test(event)) orderFailed("Đang tải dữ liệu khác. Hãy thử lại sau giây lát.");
        });
        ui.margin(button[0].view,0,14,0);
    }

    private void help() {
        LinearLayout sheet = HelpSheet.show(ui,"Cách đọc ví",
                "Số dư khả dụng","Tiền bạn rút được ngay.",
                "Chờ duyệt","Tiền dự kiến của đơn đang chờ, chưa nằm trong số dư. Chạm vào để xem từng khoản.",
                "Tiền vào","Tiền hoàn, thưởng xếp hạng, tiền trả lại từ lệnh rút và khoản được gỡ tạm giữ.",
                "Tiền ra","Ví trừ tiền ngay khi bạn gửi lệnh rút, lúc chuyển khoản xong không trừ thêm. Khoản tạm giữ để đối soát lại cũng nằm ở đây.");
        ui.margin(ui.action(sheet,"Cẩm nang hoàn tiền",0,GREEN,() -> { ui.close(); guide.run(); }),0,6,0);
    }
}
