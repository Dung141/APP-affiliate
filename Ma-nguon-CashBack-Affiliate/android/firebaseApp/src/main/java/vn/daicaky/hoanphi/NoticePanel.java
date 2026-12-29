package vn.daicaky.hoanphi;

import android.content.Context;
import android.content.SharedPreferences;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.Ui.*;

final class NoticePanel {
    private final Ui ui;
    private final Runnable back, refresh, showOrders;
    private final Consumer<String> open;
    private final Runnable support, wallet;
    private final java.util.function.LongConsumer openTrial;
    private final ArrayList<LiveUpdate> payouts = new ArrayList<>();
    private record LiveUpdate(long event, JSONObject receipt) {
        String key() { return PayoutNotices.key(event); }
    }
    private final ArrayList<PayoutNotices> withdrawals = new ArrayList<>();
    private final ArrayList<TrialUpdate> trials = new ArrayList<>();
    private record TrialUpdate(long event, long number, String kind, long when) {
        String key() { return "trial-" + event; }
    }
    /** The latest outcome of each withdrawal: an answered report, or money back in the wallet. */
    private final ArrayList<Outcome> outcomes = new ArrayList<>();
    private record Outcome(long id, long payout, boolean refund, long when, long amount) {
        String key() { return "case-" + id; }
    }
    private final ProfilePanel profile;
    private final InboxSelection selection = new InboxSelection();
    /** direct: the switches were opened from Cài đặt, so Back returns there. */
    private boolean editing, settings, direct, busy;
    /** Row whose order is being loaded. */
    private String opening = "";
    private int removed;
    private String message = "";
    /** Opens a payout with its current report, or straight on the report form when true. */
    private final java.util.function.ObjLongConsumer<Boolean> report;
    private final SharedPreferences preferences;
    private final ArrayList<OrderNotice> feed = new ArrayList<>();
    private final Set<String> opened = new HashSet<>();
    private String account;
    private boolean available, unreadOnly;
    private long sync;
    private boolean failed;

    NoticePanel(Ui ui, Runnable back, Runnable refresh, Runnable showOrders, Consumer<String> open, ProfilePanel profile, java.util.function.LongConsumer openTrial,
                Runnable support, Runnable wallet, java.util.function.ObjLongConsumer<Boolean> report) {
        this.report = report;
        this.support = support;
        this.wallet = wallet;
        this.openTrial = openTrial;
        this.profile = profile;
        this.ui = ui;
        this.back = back;
        this.refresh = refresh;
        this.showOrders = showOrders;
        this.open = open;
        preferences = ui.a.getSharedPreferences("inbox_read", Context.MODE_PRIVATE);
    }

    void clear() {
        forget();
        resetView();
    }

    /** The server no longer shows this order to the customer, so its product, code and amount leave the phone too. */
    void drop(String event) {
        java.util.List<OrderNotice> left = OrderNotice.without(feed,event);
        feed.clear();
        feed.addAll(left);
    }

    private void forget() {
        feed.clear();
        payouts.clear();
        withdrawals.clear();
        outcomes.clear();
        trials.clear();
        opened.clear();
        selection.load(Collections.emptySet());
        account = null;
        available = false;
        sync = 0;
        failed = false;
    }

    void receive(JSONObject result, String scope) {
        JSONArray events = result.optJSONArray("notifications");
        if (events == null && !result.has("payout_updates")) {
            if (!scope.equals(account)) enter();
            return;
        }
        if (events == null) events = new JSONArray();
        ArrayList<OrderNotice> incoming = new ArrayList<>();
        long previous = Long.MAX_VALUE;
        for (int i = 0; i < events.length(); i++) {
            JSONObject e = events.optJSONObject(i);
            if (e == null || e.optLong("event_id") >= previous) throw new IllegalArgumentException();
            OrderNotice item = new OrderNotice(e.optLong("event_id"), e.optBoolean("settled") ? "settled" : e.optString("kind"),
                    e.optString("purchase"), e.isNull("amount") ? null : e.optLong("amount", -1),
                    e.optLong("happened"), OrderText.tail(e),
                    e.isNull("product") ? "" : e.optString("product").trim());
            incoming.add(item);
            previous = item.id();
        }
        if (!scope.equals(account)) {
            enter();
            account = scope;
            selection.load(preferences.getStringSet("dismissed:"+scope, Collections.emptySet()));
            opened.addAll(preferences.getStringSet(scope, Collections.emptySet()));
        }
        JSONObject balance = result.optJSONObject("balance");
        sync = balance == null ? 0 : balance.optLong("last_sync_at");
        failed = balance != null && balance.optBoolean("sync_failed");
        feed.clear();
        feed.addAll(incoming);
        payouts.clear();
        JSONArray changes = result.optJSONArray("payout_updates");
        if (changes != null) for (int i=0; i<Math.min(changes.length(),30); i++) {
            JSONObject r = changes.optJSONObject(i);
            if (r != null && r.optLong("event") > 0 && r.optLong("id") > 0 && r.optLong("amount") > 0)
                payouts.add(new LiveUpdate(r.optLong("event"),r));
        }
        withdrawals.clear();
        ArrayList<PayoutNotices.Update> steps = new ArrayList<>();
        for (LiveUpdate p : payouts) steps.add(new PayoutNotices.Update(p.event(),p.receipt().optLong("id")));
        withdrawals.addAll(PayoutNotices.group(steps));
        outcomes.clear();
        JSONArray results = result.optJSONArray("case_updates");
        Set<Long> told = new HashSet<>();
        for (int i=0; results != null && i<Math.min(results.length(),20); i++) {
            JSONObject r = results.optJSONObject(i);
            if (r != null && r.optLong("id") > 0 && r.optLong("amount") > 0 && told.add(r.optLong("payout")))
                outcomes.add(new Outcome(r.optLong("id"),r.optLong("payout"),r.optString("kind").equals("refund"),
                        r.optLong("happened"),r.optLong("amount")));
        }
        trials.clear();
        JSONArray updates = result.optJSONArray("test_updates");
        if (BuildConfig.DEBUG && updates!=null) for (int i=0;i<Math.min(5,updates.length());i++) {
            JSONObject row = updates.optJSONObject(i);
            if (row!=null && row.optLong("event")>0 && row.optLong("number")>0 &&
                    row.optLong("happened")>0 && row.optString("kind").matches("process|paid|decline"))
                trials.add(new TrialUpdate(row.optLong("event"),row.optLong("number"),
                        row.optString("kind"),row.optLong("happened")));
        }
        available = true;
    }

    /** Data of another account closes every page. The first answer does not: the customer may be on the switches already. */
    private void enter() {
        if (account == null) forget(); else clear();
    }

    private boolean enabled(String group, String key) {
        return !selection.dismissed.contains(key) && profile.groupEnabled(group);
    }

    int count() {
        int n = 0;
        for (PayoutNotices p : withdrawals) if (enabled("payout",p.latest()) && p.unread(opened)) n++;
        for (Outcome o : outcomes) if (enabled("payout",o.key()) && !opened.contains(o.key())) n++;
        for (TrialUpdate t : trials) if (enabled("trial",t.key()) && !opened.contains(t.key())) n++;
        for (OrderNotice note : feed) if (enabled(note.category(),Long.toString(note.id())) && note.unread(opened)) n++;
        return n;
    }

    /** The line under Thông báo in Hồ sơ. */
    String summary() {
        int n = count();
        // Hồ sơ does not reload the inbox each time, so it never claims that there is nothing new.
        return n > 0 ? n + " tin chưa đọc" : "Tin về đơn hàng và lệnh rút";
    }

    void read(String id) {
        if (account == null) return;
        // Store IDs only, never order details, amounts, product names or Telegram IDs.
        Set<String> current = new HashSet<>();
        for (PayoutNotices p : withdrawals) {
            // Reading a withdrawal reads every update behind its row.
            boolean now = enabled("payout",p.latest()) && (id == null || p.keys().contains(id));
            for (String key : p.keys()) if (now || opened.contains(key)) current.add(key);
        }
        for (Outcome o : outcomes)
            if (opened.contains(o.key()) || enabled("payout",o.key()) && (id == null || o.key().equals(id))) current.add(o.key());
        for (TrialUpdate t : trials)
            if (opened.contains(t.key()) || enabled("trial",t.key()) && (id==null || t.key().equals(id))) current.add(t.key());
        for (OrderNotice note : feed) {
            String key = Long.toString(note.id());
            if (opened.contains(key) || (enabled(note.category(),Long.toString(note.id())) && (id == null || key.equals(id)))) current.add(key);
        }
        opened.clear();
        opened.addAll(current);
        preferences.edit().putStringSet(account, current).apply();
    }

    void bell(LinearLayout header, boolean showDot, Runnable show) {
        int n = count();
        FrameLayout holder = ui.add(header, new FrameLayout(ui.a), 48, 48);
        holder.setBackground(ui.shape(0x22ffffff, 24));
        ImageView image = new ImageView(ui.a);
        image.setImageResource(R.drawable.ic_bell);
        image.setColorFilter(ON_LEAF);
        holder.addView(image, new FrameLayout.LayoutParams(ui.dp(24), ui.dp(24), Gravity.CENTER));
        holder.setContentDescription(n == 0 ? "Thông báo" : "Thông báo, " + n + " chưa đọc");
        if (n > 0 && showDot) {
            View dot = new View(ui.a);
            android.graphics.drawable.GradientDrawable badge = ui.shape(ERROR, 6);
            badge.setStroke(ui.dp(1), WHITE);
            dot.setBackground(badge);
            FrameLayout.LayoutParams p = new FrameLayout.LayoutParams(ui.dp(10), ui.dp(10), Gravity.TOP | Gravity.END);
            p.setMargins(0, ui.dp(7), ui.dp(7), 0);
            holder.addView(dot, p);
        }
        ui.click(holder, show);
    }

    void resetView() {
        settings = direct = editing = unreadOnly = false;
        selection.selected.clear();
        selection.settle();
    }

    /** Straight to the switches, from Cài đặt. */
    void openAlerts() {
        resetView();
        settings = direct = true;
    }

    /** Which page is showing. A refresh that keeps the page also keeps its place. */
    String view() { return settings ? "alerts" : editing ? "select" : "list"; }

    boolean backInside() {
        if (direct || !settings && !editing) return false;
        settings = editing = false;
        selection.selected.clear();
        redraw();
        return true;
    }

    private void redraw() {
        int y = ui.scroll.getScrollY();
        ui.body.removeAllViews();
        ui.pinned.removeAllViews();
        ui.footer.removeAllViews();
        render(busy, message, profile.hidden());
        ui.scroll.scrollTo(0, y);
    }

    private record Row(String key, long when, int icon, Tone mark, String title, String state, String meta,
                       String detail, String amount, Tone money, boolean unread, Runnable action) {}

    private static String meta(long when, String reference) {
        String time = OrderText.recent(when,LocalDate.now(OrderNotice.ZONE));
        return time.isEmpty() ? reference : time + " · " + reference;
    }

    private Row withdrawal(PayoutNotices group, JSONObject r, boolean hidden) {
        String step = r.optString("transition"), state = PayoutView.shown(step,r.optLong("refunded"));
        int updates = group.updates(selection.dismissed);
        int icon = switch (state) {
            case "declined" -> R.drawable.ic_clear;
            case "cancelled" -> R.drawable.ic_money_back;
            default -> R.drawable.ic_money_out;
        };
        return new Row(group.latest(),r.optLong("happened"),icon,PayoutNotices.icon(state),"Rút tiền",state,
                meta(r.optLong("happened"),"Lệnh L"+group.payout()+(updates > 1 ? " · "+updates+"\u00a0lần\u00a0cập\u00a0nhật" : "")),
                state.equals("declined") && !r.isNull("reason") ? "Lý do: "+r.optString("reason") : "",
                // Money that came back has a row of its own.
                PayoutNotices.value(step,r.optLong("amount"),hidden),PayoutNotices.money(step),group.unread(opened),() -> {
                    read(group.latest());
                    redraw();
                    // Updates only say that a report exists. Its progress is loaded with the payout.
                    if (!r.isNull("case")) { report.accept(false,r.optLong("id")); return; }
                    new PayoutPage(ui,r,hidden,new PayoutPage.Actions(null,null,
                            () -> { ui.close(); report.accept(true,r.optLong("id")); },support,wallet,null));
                });
    }

    private ArrayList<Row> rows(boolean hidden) {
        ArrayList<Row> items = new ArrayList<>();
        for (PayoutNotices group : withdrawals) if (enabled("payout",group.latest()))
            for (LiveUpdate p : payouts) if (p.key().equals(group.latest())) items.add(withdrawal(group,p.receipt(),hidden));
        for (Outcome o : outcomes) if (enabled("payout",o.key()))
            items.add(new Row(o.key(),o.when(),o.refund() ? R.drawable.ic_money_back : R.drawable.ic_support_clock,
                    o.refund() ? Tone.CREDIT : Tone.OUT,o.refund() ? "Hoàn lại tiền rút" : "Yêu cầu rút tiền đã có trả lời","",
                    meta(o.when(),"Lệnh L"+o.payout()),o.refund() ? "Khoản này thực tế chưa được chuyển." : "Chạm để đọc trả lời.",
                    o.refund() ? (hidden ? "" : "+")+OrderText.amount(o.amount(),hidden) : "",Tone.CREDIT,
                    !opened.contains(o.key()),() -> {
                        read(o.key());
                        redraw();
                        report.accept(false,o.payout());
                    }));
        for (TrialUpdate t : trials) {
            if (!enabled("trial",t.key())) continue;
            items.add(new Row(t.key(),t.when(),R.drawable.ic_wallet,Tone.WAIT,TrialText.progress(t.kind()),"",
                    meta(t.when(),"Ví TEST"),"Lệnh rút thử T"+t.number(),"",Tone.OUT,!opened.contains(t.key()),
                    () -> { read(t.key()); openTrial.accept(t.number()); }));
        }
        for (OrderNotice n : feed) {
            String id = Long.toString(n.id());
            if (!enabled(n.category(),id)) continue;
            boolean cancelled = n.purchase().equals("cancelled");
            boolean credit = !cancelled && n.kind().equals("settled");
            String detail = credit ? n.product() : n.summary(hidden) + (n.product().isEmpty() ? "" : " · "+n.product());
            items.add(new Row(id,n.when(),cancelled ? R.drawable.ic_clear : credit ?
                    R.drawable.ic_notice_credit : R.drawable.ic_box,cancelled ? Tone.MUTED : Tone.CREDIT,
                    credit ? "Cộng tiền vào ví" : n.title(),"",meta(n.when(),n.reference()),detail,
                    credit && n.amount()!=null ? OrderText.refund(n.amount(),hidden) : "",Tone.CREDIT,
                    n.unread(opened), () -> { opening = id; open.accept(id); }));
        }
        items.sort(java.util.Comparator.comparingLong(Row::when).reversed());
        return items;
    }

    /** Names of the switched-off groups that hide something, and whether the customer deleted anything. */
    private InboxText.Empty empty() {
        ArrayList<String> off = new ArrayList<>();
        boolean gone = false;
        for (ProfilePanel.Group group : ProfilePanel.GROUPS) {
            boolean hides = false;
            for (String key : keys(group.key())) if (selection.dismissed.contains(key)) gone = true; else hides = true;
            if (hides && !profile.groupEnabled(group.key())) off.add(group.title());
        }
        return InboxText.empty(off,gone);
    }

    private ArrayList<String> keys(String group) {
        ArrayList<String> keys = new ArrayList<>();
        if (group.equals("payout")) {
            for (PayoutNotices p : withdrawals) keys.add(p.latest());
            for (Outcome o : outcomes) keys.add(o.key());
        }
        else if (group.equals("trial")) for (TrialUpdate t : trials) keys.add(t.key());
        else for (OrderNotice n : feed) if (n.category().equals(group)) keys.add(Long.toString(n.id()));
        return keys;
    }

    private void openSettings() {
        editing = false;
        selection.selected.clear();
        settings = true;
        redraw();
        ui.scroll.scrollTo(0,0);
    }

    void render(boolean loading, String warning, boolean hidden) {
        busy = loading;
        message = warning;
        if (!loading) opening = "";
        ui.a.findViewById(R.id.navFrame).setVisibility(View.GONE);
        if (settings) {
            profile.alerts(new SettingsRows(ui,back,"Tùy chỉnh thông báo",direct ? "Quay lại Cài đặt" : "Quay lại Thông báo"),account);
            return;
        }
        ArrayList<Row> items = rows(hidden);
        int n = count();
        if (n == 0) unreadOnly = false;
        if (unreadOnly) items.removeIf(item -> !item.unread());
        Set<String> ids = new HashSet<>();
        for (Row item : items) ids.add(item.key());
        selection.selected.retainAll(ids);
        if (items.isEmpty()) editing = false;
        if (editing) selectionHeader(ids); else header(!items.isEmpty());
        if (!available && loading) { Skeleton.notices(ui,ui.body); return; }
        if (!available || !warning.isEmpty()) {
            ListState.problem(ui,ui.body,warning.isEmpty() ? ServerText.OFFLINE : warning,loading,refresh);
            if (!available) return;
        }
        if (failed) ui.margin(ListState.stale(ui,ui.body),18,4,8);
        if (selection.canUndo() && !editing) undoBar();
        if (!editing && n > 0) {
            FilterBar filter = new FilterBar(ui,ui.body,new String[]{"Tất cả","Chưa đọc ("+n+")"},chosen -> {
                if (unreadOnly == (chosen == 1)) return;
                unreadOnly = chosen == 1;
                redraw();
                ui.scroll.scrollTo(0,0);
            });
            filter.select(unreadOnly ? 1 : 0,!loading);
            if (!warning.isEmpty()) ui.margin(filter.view,14,12,0);
        }
        LinearLayout card = null;
        String section = "";
        LocalDate today = LocalDate.now(OrderNotice.ZONE);
        for (Row item : items) {
            String label = java.time.Instant.ofEpochSecond(item.when()).atZone(OrderNotice.ZONE)
                    .toLocalDate().equals(today) ? "Hôm nay" : "Trước đó";
            if (!section.equals(label)) {
                LinearLayout heading = ui.row(ui.body);
                ui.margin(heading,16,section.isEmpty() ? 6 : 12,4);
                heading.setMinimumHeight(ui.dp(40));
                ui.flex(ui.text(heading,label,17,INK,true));
                if (section.isEmpty() && !editing && n > 0)
                    ui.action(heading,"Đọc tất cả",0,GREEN,() -> { read(null); redraw(); }).setEnabled(!loading);
                section = label;
                card = ui.card(0);
                card.setElevation(ui.dp(1));
                ui.pad(card,0,0);
            } else {
                View divider = ui.add(card,new View(ui.a),-1,1);
                ui.margin(divider,14,0,0);
                divider.setBackgroundColor(ui.bg(LINE));
            }
            entry(card,item,items.size());
        }
        if (items.isEmpty() && warning.isEmpty()) {
            InboxText.Empty why = empty();
            LinearLayout box = ListState.empty(ui,ui.body,R.drawable.ic_bell,why.title(),why.detail());
            ui.margin(ui.action(box,why.alerts() ? "Bật lại nhóm tin" : "Xem đơn hàng",MINT,GREEN,why.alerts() ? this::openSettings : showOrders),0,16,0);
        }
        if (editing) return;
        ui.note(ui.body,OrderText.sync(sync));
        TextView again = ui.action(ui.body,loading && opening.isEmpty() ? "Đang tải…" : "Tải lại thông báo",0,GREEN,() -> { ui.scroll.scrollTo(0,0); refresh.run(); });
        again.setEnabled(!loading);
    }

    private void header(boolean choose) {
        LinearLayout header = ui.row(ui.pinned);
        ui.pad(header,13,9);
        ui.iconButton(header,R.drawable.ic_back,"Quay lại",WHITE,INK,back);
        TextView title = ui.text(header,"Thông báo",21,INK,true);
        ui.flex(title);
        ui.margin(title,9,0,0);
        if (choose) ui.action(header,"Chọn",0,GREEN,() -> {
            editing = true;
            selection.selected.clear();
            redraw();
        }).setEnabled(!busy);
        if (!busy) {
            ui.iconButton(header,R.drawable.ic_notice_settings,"Tùy chỉnh thông báo",WHITE,INK,this::openSettings);
            return;
        }
        // As large as the button it stands for, so nothing on the page moves.
        android.widget.ProgressBar wheel = ui.add(header,new android.widget.ProgressBar(ui.a),48,48);
        wheel.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(ui.fg(MONEY)));
        ui.pad(wheel,12,12);
        wheel.setContentDescription("Đang tải");
    }

    private void undoBar() {
        LinearLayout bar = ui.row(ui.body);
        bar.setBackground(ui.shape(MINT,18));
        ui.margin(bar,14,4,10);
        ui.pad(bar,14,4);
        TextView text = ui.text(bar,InboxText.removed(removed),14,INK,false);
        ui.flex(text);
        text.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ui.action(bar,"Hoàn tác",0,GREEN,() -> {
            selection.restore();
            saveDismissed();
        }).setEnabled(!busy);
    }

    private TextView chosen, every, remove;

    private void selectionHeader(Set<String> ids) {
        LinearLayout header = ui.row(ui.pinned);
        ui.pad(header,13,9);
        ui.iconButton(header,R.drawable.ic_clear,"Thôi chọn",WHITE,INK,() -> {
            editing = false;
            selection.selected.clear();
            redraw();
        });
        chosen = ui.text(header,"",21,INK,true);
        ui.flex(chosen);
        ui.margin(chosen,9,0,0);
        chosen.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        every = ui.action(header,"",0,GREEN,() -> {
            boolean all = selection.selected.size() == ids.size();
            selection.selected.clear();
            if (!all) selection.selected.addAll(ids);
            redraw();
        });
        View edge = ui.add(ui.footer,new View(ui.a),-1,1);
        edge.setBackgroundColor(ui.bg(LINE));
        remove = ui.action(ui.footer,"",ERROR,WHITE,this::delete);
        remove.setMinHeight(ui.dp(54));
        ui.margin(remove,14,10,10);
        updateSelection(ids.size());
    }

    private void updateSelection(int all) {
        int n = selection.selected.size();
        chosen.setText(InboxText.selected(n));
        every.setText(n == all ? "Bỏ chọn hết" : "Chọn tất cả");
        remove.setText(InboxText.remove(n));
        remove.setEnabled(n > 0 && !busy);
        remove.setAlpha(remove.isEnabled() ? 1f : .45f);
    }

    /** Only hides rows on this phone, and can be undone, so it does not ask first. */
    private void delete() {
        removed = selection.selected.size();
        Set<String> keys = events(selection.selected);
        selection.dismiss(keys,keys);
        editing = false;
        saveDismissed();
        ui.scroll.scrollTo(0,0);
    }

    /** A row of a withdrawal stands for all of its updates. */
    private Set<String> events(Set<String> rows) {
        Set<String> keys = new HashSet<>(rows);
        for (PayoutNotices p : withdrawals) if (rows.contains(p.latest())) keys.addAll(p.keys());
        return keys;
    }

    private void saveDismissed() {
        preferences.edit().putStringSet("dismissed:"+account,new HashSet<>(selection.dismissed)).apply();
        redraw();
    }

    private void entry(LinearLayout card, Row item, int total) {
        LinearLayout row = ui.row(card);
        row.setGravity(Gravity.TOP);
        ui.pad(row,14,13);
        if (editing) {
            ImageView check = ui.icon(row,R.drawable.ic_check,24,0);
            check.setColorFilter(ON_LEAF);
            ui.pad(check,4,4);
            ui.margin(check,4,8,0);
            Runnable paint = () -> {
                boolean on = selection.selected.contains(item.key());
                android.graphics.drawable.GradientDrawable circle = ui.shape(on ? LEAF : WHITE,12);
                circle.setStroke(ui.dp(2),on ? LEAF : ui.fg(SOFT));
                check.setBackground(circle);
                check.setImageAlpha(on ? 255 : 0);
                check.setContentDescription(on ? "Đã chọn" : "Chưa chọn");
                row.setSelected(on);
            };
            paint.run();
            ui.click(row,() -> {
                if (!selection.selected.add(item.key())) selection.selected.remove(item.key());
                paint.run();
                updateSelection(total);
            });
        } else ui.click(row,item.action());
        row.setEnabled(!busy);
        boolean waiting = busy && item.key().equals(opening);
        if (waiting) {
            android.widget.ProgressBar wheel = ui.add(row,new android.widget.ProgressBar(ui.a),40,40);
            wheel.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(ui.fg(MONEY)));
            ui.pad(wheel,6,6);
        } else {
            ImageView icon = ui.icon(row,item.icon(),40,item.mark().text);
            icon.setBackground(ui.shape(item.mark().surface,13));
            ui.pad(icon,10,10);
        }
        LinearLayout words = ui.column(row);
        ui.flex(words);
        words.setPadding(ui.dp(10),0,0,0);
        LinearLayout line = ui.row(words);
        line.setGravity(Gravity.TOP);
        LinearLayout heading = ui.row(line);
        ui.flex(heading);
        TextView title = ui.text(heading,item.title(),15,INK,true);
        if (item.unread()) {
            android.graphics.drawable.GradientDrawable dot = new android.graphics.drawable.GradientDrawable();
            dot.setShape(android.graphics.drawable.GradientDrawable.OVAL);
            dot.setColor(ui.fg(MONEY));
            dot.setBounds(0,0,ui.dp(9),ui.dp(9));
            title.setCompoundDrawablesRelative(null,null,dot,null);
            title.setCompoundDrawablePadding(ui.dp(6));
            title.setContentDescription(item.title()+", chưa đọc");
        }
        if (!item.amount().isEmpty()) {
            TextView amount = ui.text(line,item.amount(),16,item.money().amount(profile.hidden()),true);
            amount.setPadding(ui.dp(6),0,0,0);
            amount.setGravity(Gravity.END);
            amount.setFontFeatureSettings("tnum");
            amount.setMaxWidth((int)(ui.a.getResources().getDisplayMetrics().widthPixels*.4f));
        }
        if (!item.state().isEmpty()) ui.margin(WalletPanel.tag(ui,words,item.state()),0,5,1);
        TextView meta = ui.text(words,waiting ? "Đang mở đơn…" : item.meta(),13,SOFT,false);
        if (waiting) meta.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ui.margin(meta,0,3,0);
        if (item.detail().isEmpty()) return;
        TextView detail = ui.text(words,item.detail(),13,SOFT,false);
        detail.setMaxLines(2);
        detail.setEllipsize(TextUtils.TruncateAt.END);
        ui.margin(detail,0,2,0);
    }
}
