package vn.daicaky.hoanphi;

import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;
import java.text.NumberFormat;
import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import static vn.daicaky.hoanphi.Ui.*;

/** Authenticated links and read-only order snapshots. */
final class LinkHome {
    private final OrderPanel orders;
    private static final int INBOX = 4, WALLET = 5, SETTINGS = 6, SUPPORT = 7, RECIPIENT = 8, TRIAL = 9, ACHIEVEMENT = 10;
    private record NavItem(int destination, String label, int icon) {}
    private static final NavItem[] NAV = {
        new NavItem(0, "Trang chủ", R.drawable.ic_home),
        new NavItem(1, "Link đã tạo", R.drawable.ic_link),
        new NavItem(2, "Đơn hàng", R.drawable.ic_box),
        new NavItem(WALLET, "Ví", R.drawable.ic_wallet),
        new NavItem(3, "Hồ sơ", R.drawable.ic_user)
    };
    private TrialPanel trial;
    private boolean trialEnabled, trialAdmin;
    interface PrivatePanel {
        void receive(JSONObject result);
        void failure(int status);
    }
    private RecipientPanel recipient;
    private boolean restoreCapture;
    private final ProfilePanel profile;
    private final AchievementPanel achievement;
    private SupportPanel support;
    private int supportFrom, inboxFrom, supportScroll;
    private final WalletPanel wallet;
    private int walletFrom;
    private final NoticePanel inbox;
    private final ProductHistory products;
    private final ProductImage productImage = new ProductImage();
    private String scope;
    private int scrollBefore;
    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("dd/MM/yyyy · HH:mm")
            .withZone(ZoneId.of("Asia/Ho_Chi_Minh"));
    private final Ui ui;
    private final HomeServer server;
    private final ShopeeLink.Draft draft;
    private final Runnable unlinked;
    private static final String CREATING = "Đang tạo link. Hãy đợi link tạo xong.";
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    /** Support, withdrawals, Thành tích and Ví TEST. They do not wait for a slow tab, and their own requests stay in order. */
    private final ExecutorService pages = Executors.newSingleThreadExecutor();
    private final ArrayList<JSONObject> items = new ArrayList<>();
    private int tab, rate = -1;
    private String warning = "", queued;
    /** The next part of the list on this page. */
    private final More more = new More();
    private int moreTab;
    /** The running request returns the account amounts too. */
    private boolean loadsMoney;
    private boolean loading, creating;
    private EditText input;
    private String query = "";

    LinkHome(Ui ui, HomeServer server, String suffix, ShopeeLink.Draft draft, Runnable logout, Runnable unlinked) {
        this.ui = ui;
        this.server = server;
        this.draft = draft;
        this.unlinked = unlinked;
        profile = new ProfilePanel(ui, server.owner(), suffix, () -> {
            // Signing out forgets the key that keeps the server from making the same link twice.
            if (creating) ui.info("Link đang được tạo","Chờ link tạo xong rồi hãy đăng xuất, để link không bị tạo hai lần.");
            else logout.run();
        }, this::redrawProfile);
        inbox = new NoticePanel(ui, this::back, this::refresh, () -> go(2), event -> request(event, null), profile, this::openTrialRequest,
                () -> openSupport(null,true), () -> go(WALLET), (form,id) -> {
                    openRecipient(true,false);
                    if (tab == RECIPIENT) recipient.openReceipt(id,form);
                });
        orders = new OrderPanel(ui, productImage, next -> request(next, null), more, () -> go(0), () -> openSupport(null,false),
                code -> openSupport(code,true), this::toggleAmounts, this::showOrder);
        orders.hidden = profile.hidden();
        wallet = new WalletPanel(ui, this::back, this::toggleAmounts, () -> go(2), this::openRecipient,
                (panel,body) -> sendPrivate(panel,body,false), this::guide, () -> openRecipient(false,true),
                cursor -> request(cursor, null), more, this::openOrder, this::openPayoutSupport);
        achievement = new AchievementPanel(ui, this::back, this::toggleAmounts, () -> go(0), () -> {
            if (tab == ACHIEVEMENT || (tab == 3 && (ui.dialog == null || !ui.dialog.isShowing()))) redrawProfile();
        }, (panel,body) -> sendPrivate(panel,body,false), event -> {
            boolean started = openOrder(event);
            if (!started) toast("Đang tải dữ liệu. Hãy thử lại sau giây lát.");
            return started;
        });
        products = new ProductHistory(ui, productImage, this::details, this::openProduct, this::copyLink,
                (next, product) -> request(next, null, product), more, this::refresh, () -> go(0));
    }

    /** False while something else is loading. */
    private boolean openOrder(String event) {
        if (loading || !active()) return false;
        startRequest(event,null,null,"notification");
        return true;
    }

    private void redrawProfile() {
        if (!active()) return;
        int y = ui.scroll.getScrollY();
        render();
        ui.scroll.post(() -> ui.scroll.scrollTo(0, y));
    }

    private void toggleAmounts() {
        save();
        orders.hidden = !orders.hidden;
        profile.hidden(orders.hidden);
        if (tab != SETTINGS) render();
    }

    private boolean active() {
        return server.active() && !worker.isShutdown() && !ui.a.isFinishing() && !ui.a.isDestroyed();
    }

    private final Runnable accessCheck = this::checkAccess;
    private boolean watching;

    void connectAlerts() {
        if (watching && scope != null && active()) server.connectAlerts(scope);
    }

    /** The customer answered the system's question about notifications. */
    void alertsAnswered(boolean allowed) {
        if (allowed) connectAlerts();
        if (tab == SETTINGS || tab == INBOX && inbox.view().equals("alerts")) redrawProfile();
    }

    private final android.content.SharedPreferences.OnSharedPreferenceChangeListener payoutListener =
            (prefs,key) -> refreshPayoutNotice(key);

    private void refreshPayoutNotice(String key) {
        if (watching && active() && (("payout_event_"+scope).equals(key) || ("case_cursor_"+scope).equals(key))
                && (tab == INBOX || tab == 0 || tab == 3) && !loading && (ui.dialog == null || !ui.dialog.isShowing())) refresh();
    }

    void watchAccess(boolean visible) {
        android.content.SharedPreferences prefs = server.owner().preferences();
        if (visible) prefs.registerOnSharedPreferenceChangeListener(payoutListener);
        else prefs.unregisterOnSharedPreferenceChangeListener(payoutListener);
        watching = visible;
        ui.scroll.removeCallbacks(accessCheck);
        if (visible && active()) ui.scroll.postDelayed(accessCheck, 30000);
    }

    private void checkAccess() {
        if (!active() || !watching) return;
        server.token(false, token -> {
            if (!active() || !watching) return;
            if (token == null) {
                watchAccess(true);
                return;
            }
            worker.execute(() -> {
                boolean blocked = false;
                try {
                    JSONObject reply = server.pair(token);
                    blocked = reply.optInt("status") == 423
                            || (reply.optInt("status") == 200 && !"linked".equals(reply.optString("state")));
                } catch (Exception offline) {
                    // A lost connection is not a change of account.
                }
                final boolean leave = blocked;
                ui.a.runOnUiThread(() -> {
                    if (!active() || !watching) return;
                    if (leave) unlinked.run();
                    else watchAccess(true);
                });
            });
        });
    }

    void close() {
        watchAccess(false);
        clearRecipient();
        trial = null;
        worker.shutdownNow();
        pages.shutdownNow();
        productImage.close();
        ui.pinned.removeAllViews();
        ui.footer.removeAllViews();
        ui.top(false);
        ui.close();
        items.clear();
        products.clear();
        orders.clear();
        inbox.clear();
        wallet.clear();
        achievement.clear();
        support = null;
    }

    void save() {
        if (input != null) draft.text = input.getText().toString();
    }

    void accept(String text) {
        if (creating) { queued = text; return; }
        linkProblem = "";
        if (busyElsewhere()) {
            draft.text = text;
            toast("Đã nhận link, để sẵn ở Trang chủ.");
            return;
        }
        if (tab == TRIAL) trial = null;
        if (tab == RECIPIENT) clearRecipient();
        if (tab == SUPPORT || tab == SETTINGS) ui.close();
        support = null;
        draft.text = text;
        tab = 0;
        render();
        loadMissing();
    }

    /** The customer tapped a notification of the phone. */
    void openInbox() {
        if (busyElsewhere()) { toast("Có tin mới, xem sau ở Thông báo."); return; }
        if (tab == RECIPIENT) { clearRecipient(); tab = WALLET; }
        else if (tab == TRIAL) { trial = null; tab = 3; }
        else if (tab == SUPPORT) { ui.close(); support = null; tab = supportFrom; }
        if (tab != INBOX) { go(INBOX); return; }
        inbox.resetView();
        ui.scroll.scrollTo(0,0);
        render();
        refresh();
    }

    /** The customer tapped the answer to a report, or the news that a withdrawal is back in the wallet. */
    void openPayoutNews(long payout) {
        if (busyElsewhere()) { toast("Có tin về lệnh rút, xem sau ở Thông báo."); return; }
        ui.close();
        if (tab == RECIPIENT) { clearRecipient(); tab = WALLET; }
        else if (tab == TRIAL) { trial = null; tab = 3; }
        else if (tab == SUPPORT) { support = null; tab = supportFrom; }
        openRecipient(true);
        if (tab != RECIPIENT) return;
        recipient.direct = true;
        recipient.openReceipt(payout,false);
    }

    /** Leaving now would lose what is being written, or the answer to what was just sent. */
    private boolean busyElsewhere() {
        return tab == SUPPORT && support.writing() || tab == RECIPIENT && recipient.writing()
                || tab == WALLET && wallet.writing() || tab == TRIAL && trial.writing();
    }

    /** Pages with their own data and requests, opened on top of a tab. */
    private boolean apart() { return tab == SUPPORT || tab == RECIPIENT || tab == TRIAL; }

    private final TabsBelow behind = new TabsBelow();
    /** The tab, or support, that the withdrawals or Ví TEST were opened from. */
    private int under;

    /** The tab the customer comes back to. */
    private int below() {
        int page = tab == SUPPORT ? supportFrom : under;
        return page == SUPPORT ? supportFrom : page;
    }

    /** Draw an answer for the tabs. The page on top of them may be half filled in, so it is left alone. */
    private void update(boolean taken) {
        if (apart()) behind.answered(taken,below());
        // The answer was asked for before the page on top changed something.
        else if (behind.collect()) refresh();
        else render();
    }

    /** The page on top is closed. Opened from a notification, it may have kept Trang chủ from loading at all. */
    private void loadMissing() {
        if (loading) return;
        if (behind.collect() || TabsBelow.data(tab) == 0 && rate < 0) refresh();
    }

    boolean back() {
        if (tab == 0) return false;
        if (tab == 2 && orders.closeSearch()) { shown = ""; render(); return true; }
        if (tab == 1 && !query.isEmpty()) { query = ""; shown = ""; render(); return true; }
        if (tab == INBOX && inbox.backInside()) return true;
        if (tab == TRIAL) { trial.back(); return true; }
        if (tab == RECIPIENT) { recipient.back(); return true; }
        if (tab == SUPPORT) { support.back(); return true; }
        boolean settings = tab == INBOX && inboxFrom == SETTINGS;
        go(tab == SETTINGS || tab == ACHIEVEMENT ? 3 : tab == WALLET ? walletFrom : tab == INBOX ? inboxFrom : 0);
        if (settings) ui.scroll.post(() -> ui.scroll.scrollTo(0,settingsScroll));
        return true;
    }

    private int settingsScroll;

    /** The switches live in Thông báo. Back returns to the same place in Cài đặt. */
    private void openAlerts() {
        settingsScroll = ui.scroll.getScrollY();
        inboxFrom = tab;
        tab = INBOX;
        inbox.openAlerts();
        render();
    }

    private void go(int next) {
        save();
        // A page opened from the menu starts at the top, also when it is already open.
        shown = "";
        if (next == INBOX) { inboxFrom = tab; inbox.resetView(); }
        if (tab == SUPPORT) support = null;
        if (next == WALLET && tab != WALLET) {
            int origin = tab == SUPPORT ? supportFrom : tab;
            if (origin != WALLET) walletFrom = origin;
            wallet.clear();
        }
        tab = next;
        boolean stale = !loading && behind.collect();
        if (!loading && (stale || tab == WALLET || tab == INBOX || tab == 2 || tab == 1 || (tab == 0 && rate < 0))) refresh();
        else render();
        if (tab == 3) achievement.loadSummary();
        if (tab == ACHIEVEMENT) achievement.load();
    }

    private void openAchievement() {
        achievement.open();
        go(ACHIEVEMENT);
    }

    void refresh() {
        if (tab == ACHIEVEMENT) { achievement.load(); return; }
        if (tab == TRIAL) { trial.resume(); return; }
        if (tab == RECIPIENT || tab == SUPPORT) return;
        if (!loading) request(null, null);
    }

    private void request(String next, String link) {
        request(next, link, tab == 1 && link == null ? "" : null);
    }

    private void request(String next, String link, String product) {
        String group = tab == WALLET ? "wallet/" + wallet.group() :
                tab == INBOX && next != null ? "notification" :
                tab == 2 && link == null ? orders.group() : null;
        startRequest(next, link, product, group);
    }

    private void startRequest(String next, String link, String product, String group) {
        if (loading || !active()) return;
        save();
        loading = true;
        behind.asked(tab);
        creating = link != null;
        openingOrder = "notification".equals(group);
        if (openingOrder) { noticeFrom = tab; noticeEvent = next; }
        // Opening one order does not make an outdated inbox current again.
        if (!openingOrder || tab != INBOX) warning = "";
        if (creating) linkProblem = "";
        loadsMoney = !creating && !openingOrder && product == null;
        if (next != null && !creating && !openingOrder) {
            moreTab = tab;
            more.start(product != null ? ProductHistory.part(product) : tab == WALLET ? WalletPanel.PART : OrderPanel.PART);
        } else if (!openingOrder) more.clear();
        String key = creating ? draft.keyFor(link) : null;
        scrollBefore = ui.scroll.getScrollY();
        render();
        // The list stays where the customer tapped it while the order loads.
        if (openingOrder || tab == 3) ui.scroll.post(() -> ui.scroll.scrollTo(0, scrollBefore));
        fetch(next, link, key, group, product, false);
    }

    private void fetch(String next, String link, String key, String group, String product, boolean renew) {
        server.token(renew, token -> {
            if (!active()) return;
            if (token == null) {
                fail(401);
                return;
            }
            worker.execute(() -> {
                JSONObject response;
                try {
                    response = product == null ? server.links(token, next, link, key, group)
                            : server.products(token, next, product);
                } catch (Exception offline) {
                    ui.a.runOnUiThread(() -> fail(0));
                    return;
                }
                ui.a.runOnUiThread(() -> {
                    if (!active()) return;
                    int status = response.optInt("status");
                    if (status == 401 && !renew) fetch(next, link, key, group, product, true);
                    else if (status == 403 || status == 423) unlinked.run();
                    else if (status == 404 && "notification".equals(group)) fail(410);
                    else if (status != 200) fail(status);
                    else {
                        try {
                            if ("notification".equals(group)) openNotice(response, next);
                            else if (group != null && group.startsWith("wallet/")) receivedWallet(response, next != null, group);
                            else received(response, next != null, link != null, group != null, product);
                        }
                        catch (IllegalArgumentException invalid) { fail(503); }
                    }
                });
            });
        });
    }

    private void receivedWallet(JSONObject result, boolean append, String group) {
        String current = result.optString("account_scope", "");
        if (!"LIVE".equals(result.optString("mode")) || current.isEmpty()) { fail(503); return; }
        if (scope != null && !scope.equals(current)) { unlinked.run(); return; }
        scope = current;
        loading = false;
        // Leaving Ví and coming back resets its filter, so this may be the answer for the old one.
        boolean asked = group.equals("wallet/" + wallet.group());
        if (!asked && tab == WALLET) { refresh(); return; }
        if (!asked || (apart() ? below() : tab) != WALLET) {
            if (tab == 1 || tab == 2 || tab == INBOX) refresh(); else update(false);
            return;
        }
        boolean taken = wallet.receive(result, append);
        if (!taken && tab == WALLET) { refresh(); return; }
        more.clear();
        orders.updateBalance(result);
        update(taken);
        if (tab == WALLET) wallet.refreshHistory();
    }

    private int noticeFrom;
    private String noticeEvent = "";
    private boolean openingOrder;

    private void openNotice(JSONObject result, String event) {
        if (!"LIVE".equals(result.optString("mode")) || scope == null
                || !scope.equals(result.optString("account_scope"))) { unlinked.run(); return; }
        JSONObject order = result.optJSONObject("order");
        if (!event.equals(result.optString("event_id"))) throw new IllegalArgumentException();
        OrderPanel.validateOrder(order);
        loading = false;
        // Also when the customer has left the page, or its orders would stay locked.
        achievement.opened();
        // Leaving and reopening the wallet clears it, so load it instead of covering an empty page.
        if (tab != noticeFrom || (tab == WALLET && !wallet.loaded())) {
            // The list it was opened from has not changed.
            if (tab == 1 || tab == 2 || tab == INBOX || tab == WALLET) refresh(); else update(true);
            return;
        }
        if (tab == INBOX) inbox.read(event);
        boolean closed = tab == WALLET && !wallet.waiting();
        render();
        // Closing the details of the movement means the customer no longer wants its order.
        if (closed) return;
        ui.scroll.post(() -> ui.scroll.scrollTo(0, scrollBefore));
        showOrder(order);
    }

    private void received(JSONObject result, boolean append, boolean created, boolean orderPage, String product) {
        String currentScope = result.optString("account_scope","");
        if (!"LIVE".equals(result.optString("mode")) || currentScope.isEmpty()) { fail(404); return; }
        if (scope != null && !scope.equals(currentScope)) { unlinked.run(); return; }
        scope = currentScope;
        connectAlerts();
        if (product == null && !created) inbox.receive(result, scope);
        if (product != null) {
            save();
            products.receive(result, product, append);
            loading = false;
            more.clear();
            if (tab == 2 || tab == INBOX || tab == WALLET || (tab == 0 && rate < 0)) { refresh(); return; }
            update(true);
            return;
        }
        if (orderPage) {
            save();
            loading = false;
            boolean taken = orders.receive(result, append);
            if (!taken && tab == 2) { refresh(); return; }
            more.clear();
            if (tab == 1 || tab == WALLET) { refresh(); return; }
            update(taken);
            return;
        }
        JSONArray page = result.optJSONArray("items");
        int bps = result.optInt("new_link_share_bps", -1);
        if (!"LIVE".equals(result.optString("mode")) || page == null || bps < 0 || bps > 10000
                || (created && page.length() != 1)) { fail(503); return; }
        ArrayList<JSONObject> incoming = new ArrayList<>();
        for (int i=0; i<page.length(); i++) {
            JSONObject row = page.optJSONObject(i);
            if (row == null || !ShopeeLink.validResult(row.optString("url"))
                    || row.optInt("share_bps", -1) < 0 || row.optInt("share_bps") > 10000) {
                fail(503);
                return;
            }
            incoming.add(row);
        }
        save();
        if (!created) {
            orders.updateBalance(result);
            trialEnabled = BuildConfig.DEBUG && result.optBoolean("test_wallet_enabled",false);
            trialAdmin = result.optBoolean("test_wallet_admin",false);
        }
        rate = bps;
        loading = creating = false;
        if (created) {
            JSONObject item = incoming.get(0);
            items.removeIf(old -> old.optString("url").equals(item.optString("url")));
            items.add(0, item);
            products.clear();
            query = "";
            draft.completed();
            if (queued != null) { draft.text = queued; queued = null; }
            tab = 0;
            render();
            details(item);
        } else {
            if (!append) items.clear();
            items.addAll(incoming);
            if (tab == 2 || tab == 1 || tab == WALLET) { refresh(); return; }
            update(true);
            if (tab == 3) ui.scroll.post(() -> ui.scroll.scrollTo(0, scrollBefore));
        }
    }

    private void fail(int status) {
        if (!active()) return;
        save();
        if (loadsMoney) orders.money.failed();
        boolean link = creating && status != 401;
        loading = creating = false;
        achievement.opened();
        if (link) { linkFailed(LinkText.failure(status)); return; }
        String before = warning;
        warning = switch(status) {
            case 410 -> "Đơn không còn trong báo cáo của bạn. Hãy tải lại danh sách.";
            case 409, 422 -> ServerText.UPDATING;
            default -> ServerText.failure(status);
        };
        if (openingOrder && apart() && status != 401) {
            // The customer has moved on and does not wait for that order any more.
            warning = before;
            // What they may no longer see goes all the same, before the list is in front again.
            if (status == 410) { inbox.drop(noticeEvent); wallet.clear(); }
            update(status != 410);
            return;
        }
        if (status != 401 && more.failed(warning)) {
            int list = apart() ? below() : tab;
            if (list == moreTab && (list != WALLET || wallet.loaded())) {
                // Everything loaded so far is still right. Only the button has something to say.
                warning = "";
                update(true);
                return;
            }
            more.clear();
        }
        boolean history = tab == WALLET && wallet.loaded();
        if (openingOrder && status != 401 && (history || tab == ACHIEVEMENT || tab == INBOX)) {
            // Only the order failed. Keep the list it was opened from on screen.
            warning = tab == INBOX ? before : "";
            boolean refused = status == 410 && tab == INBOX;
            if (refused) { inbox.drop(noticeEvent); wallet.clear(); }
            render();
            if (history) { wallet.orderFailed(ServerText.order(status,"")); return; }
            ui.scroll.post(() -> ui.scroll.scrollTo(0, scrollBefore));
            ui.info("Chưa mở được đơn hàng",ServerText.order(status,tab == INBOX ? "thông báo" : "đơn"));
            // The rest of the list may be out of date too.
            if (refused) ui.dialog.setOnDismissListener(gone -> { if (active() && tab == INBOX) refresh(); });
            return;
        }
        if (status == 401) { more.clear(); items.clear(); orders.clear(); products.clear(); inbox.clear(); query = ""; rate = -1; if (!apart()) ui.close(); }
        if (status == 410) inbox.clear();
        if (status == 401 || status == 410) wallet.clear();
        if (queued != null) { draft.text = queued; queued = null; }
        // The message stands above the list. Whoever has scrolled down would go on reading old figures without it.
        shown = "";
        update(false);
        if (tab == WALLET) wallet.showProblem();
        // Thành tích has no place for the general warning.
        if (openingOrder && tab == ACHIEVEMENT) ui.info("Chưa mở được đơn hàng", warning);
    }

    /** Why the link in the field was not created. It stays beside that link until it is changed or tried again. */
    private String linkProblem = "";
    private TextView feedback;

    private void linkFailed(String problem) {
        if (queued != null) {
            // Another link was shared meanwhile and takes the place of this one.
            draft.text = queued;
            queued = null;
            toast("Chưa tạo được link trước. Đã nhận link mới.");
        } else {
            linkProblem = problem;
            if (tab != 0) toast("Chưa tạo được link. Xem lý do ở Trang chủ.");
        }
        // The tab opened meanwhile could not load anything while the link was being created.
        if (tab == 1 || tab == 2 || tab == INBOX || tab == WALLET) { refresh(); return; }
        update(false);
        if (tab == 0 && !linkProblem.isEmpty()) feedback.post(() -> feedback.requestRectangleOnScreen(
                new android.graphics.Rect(0,0,feedback.getWidth(),feedback.getHeight() + ui.dp(90))));
    }

    /** The page drawn last, when it is one that keeps its place. */
    private String shown = "";

    private void render() {
        if (tab == WALLET && wallet.update(loading, warning, orders.hidden)) return;
        if ((tab == 3 || tab == SETTINGS) && profile.holds(this::redrawProfile)) return;
        if (tab != WALLET) wallet.leaveHistory();
        wallet.detach();
        ui.close();
        ui.a.getSystemService(InputMethodManager.class).hideSoftInputFromWindow(ui.body.getWindowToken(), 0);
        ui.body.removeAllViews();
        ui.pinned.removeAllViews();
        ui.footer.removeAllViews();
        ui.nav.removeAllViews();
        input = null;
        if (tab == INBOX || tab == SETTINGS || tab == SUPPORT || tab == RECIPIENT || tab == TRIAL || tab == ACHIEVEMENT) {
            ui.top(true);
            ui.a.findViewById(R.id.navFrame).setVisibility(View.GONE);
            if (tab == TRIAL) trial.render();
            else if (tab == ACHIEVEMENT) achievement.render(orders.hidden);
            else if (tab == RECIPIENT) recipient.render();
            else if (tab == SUPPORT) support.render();
            else if (tab == SETTINGS) profile.settings(this::back,this::toggleAmounts,this::openAlerts,trialEnabled ? null : this::openTrial);
            else inbox.render(loading, warning, orders.hidden);
            ui.body.requestFocus();
            // New data for the page being read must not move it.
            keepPlace(tab == INBOX ? "inbox/" + inbox.view() : tab == SETTINGS ? "settings" : tab == ACHIEVEMENT ? "board"
                    : tab == TRIAL ? "trial/" + trial.view() : "");
            return;
        }
        ui.a.findViewById(R.id.navFrame).setVisibility(View.VISIBLE);
        for (NavItem item : NAV) {
            boolean selected = tab == item.destination();
            LinearLayout cell = ui.column(ui.nav);
            ui.flex(cell);
            cell.setGravity(Gravity.CENTER);
            ui.pad(cell, 0, 7);
            int color = selected ? GREEN : SOFT;
            if (selected) cell.setBackground(ui.shape(MINT, 22));
            ui.icon(cell, item.icon(), 22, color);
            TextView label = ui.text(cell, item.label(), 12, color, selected);
            label.setGravity(Gravity.CENTER);
            label.setMaxLines(1);
            label.setAutoSizeTextTypeUniformWithConfiguration(9,12,1,android.util.TypedValue.COMPLEX_UNIT_SP);
            ui.click(cell, () -> go(item.destination()));
            cell.setSelected(selected);
        }
        ui.top(tab == 3);
        if (tab == WALLET) {
            wallet.render(loading, warning, orders.hidden);
        } else if (tab == 2) {
            toolbar("Đơn hàng", "Hướng dẫn đơn hàng", orders::help);
            orders.render(loading, warning);
        } else if (tab == 3) {
            profile.render(rate, loading, warning, this::refresh, this::guide, inbox.summary(), () -> go(INBOX),
                    () -> openSupport(null,false), () -> openSupport(null,true), () -> go(SETTINGS), this::openRecipient,
                    trialEnabled ? this::openTrial : null, trialAdmin,
                    achievement.summary(orders.hidden), this::openAchievement);
        } else renderAccount();
        ui.body.requestFocus();
        keepPlace(tab == 1 ? "links" : tab == 2 ? "orders" : tab == WALLET ? "wallet" : "");
    }

    private void keepPlace(String view) {
        int y = !view.isEmpty() && view.equals(shown) ? ui.scroll.getScrollY() : 0;
        shown = view;
        ui.scroll.scrollTo(0, y);
    }

    private void renderAccount() {
        if (tab == 1) {
            toolbar("Link đã tạo", "Hướng dẫn lịch sử", products::help);
            history();
            return;
        }
        LinearLayout header = ui.row(ui.body);
        header.setBackgroundColor(LEAF);
        header.setPadding(ui.dp(16), ui.dp(10), ui.dp(12), ui.dp(84));
        LinearLayout profile = ui.row(header);
        ui.flex(profile);
        TextView avatar = ui.add(profile, new TextView(ui.a), 48, 48);
        avatar.setText(LinkText.initial(this.profile.name()));
        avatar.setTextSize(21);
        avatar.setTextColor(ui.fg(GREEN));
        avatar.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        avatar.setGravity(Gravity.CENTER);
        avatar.setBackground(ui.shape(ui.dark() ? MINT : 0xffd4f0dc, 24));
        LinearLayout heading = ui.column(profile);
        ui.flex(heading);
        ui.margin(heading, 10, 0, 0);
        TextView title = ui.text(heading, this.profile.name(), 19, ON_LEAF, true);
        title.setSingleLine();
        title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        ui.text(heading, ui.a.getResources().getConfiguration().screenWidthDp < 375
                ? "Đã liên kết" : "Telegram · Đã liên kết", 12, ON_LEAF, false);
        ui.click(profile, () -> go(3));
        ImageView reload = ui.iconButton(header, R.drawable.ic_refresh, "Tải lại", 0, ON_LEAF, this::refresh);
        reload.setEnabled(!loading);
        reload.setAlpha(loading ? .4f : 1f);
        ui.iconButton(header, R.drawable.ic_help, "Hướng dẫn", 0, ON_LEAF, this::guide);
        inbox.bell(header, this.profile.showDot(), () -> go(INBOX));

        LinearLayout summary = ui.card(-70);
        orders.summary(summary, loading, () -> go(WALLET));
        summary.setPadding(ui.dp(16), ui.dp(1), ui.dp(16), ui.dp(14));
        showWarning();
        home(ui.card(14));
    }

    private void showWarning() {
        String age = orders.money.note();
        if (warning.isEmpty() && age.isEmpty()) return;
        LinearLayout alert = ui.card(12);
        ui.text(alert, warning.isEmpty() ? "Chưa cập nhật được số tiền mới nhất." : warning, 14, ERROR, false);
        if (!age.isEmpty()) ui.margin(ui.text(alert, age, 13, SOFT, false), 0, 6, 0);
        ListState.reload(ui, alert, loading, this::refresh);
    }

    private void home(LinearLayout c) {
        LinearLayout row = ui.row(c);
        ImageView bag = ui.icon(row, R.drawable.ic_bag, 46, ORANGE);
        bag.setBackground(ui.shape(PEACH, 15));
        ui.pad(bag, 10, 10);
        LinearLayout label = ui.column(row);
        ui.flex(label);
        ui.margin(label, 12, 0, 0);
        ui.text(label, "Hoàn tiền Shopee", 18, INK, true);
        String benefit = rate < 0 ? (loading ? "Đang tải tỷ lệ…" : "Chưa có tỷ lệ")
                : rate == 0 ? "Tỷ lệ 0% · Chưa có tiền hoàn" : "Tỷ lệ khi có đơn · " + ShopeeLink.percent(rate);
        ui.text(label, benefit, 14, rate == 0 ? GOLD : MONEY, true);
        // Large text needs the whole width, so the link moves below the rate.
        LinearLayout how = ui.row(ui.largeText() ? label : row);
        how.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
        how.setMinimumHeight(ui.dp(48));
        ui.margin(ui.text(how, "Cách tính", 14, GREEN, true), 0, 0, 0);
        ui.icon(how, R.drawable.ic_next, 16, GREEN);
        ui.click(how, () -> profile.calculation(rate));
        LinearLayout box = ui.row(c);
        box.setBackground(ui.shape(LIGHT, 30));
        ui.pad(box, 6, 5);
        ui.margin(box, 0, 14, 12);
        ui.margin(ui.icon(box, R.drawable.ic_link, 19, SOFT), 4, 0, 0);
        input = ui.add(box, new EditText(ui.a), 0, -2);
        ui.flex(input);
        input.setBackground(null);
        input.setHint("Link sản phẩm Shopee");
        input.setTextColor(ui.fg(INK));
        input.setHintTextColor(ui.fg(SOFT));
        input.setSingleLine();
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setTextSize(15);
        ui.pad(input, 7, 10);
        input.setText(draft.text);
        input.setEnabled(!creating);
        TextView paste = ui.action(box, "Dán", MINT, GREEN, () -> {
            CharSequence value = server.copied();
            if (value == null || value.length() > 4096) toast("Hãy sao chép một link Shopee.");
            else input.setText(ShopeeLink.editable(value.toString()));
        });
        // MINT is too close to the field in the light theme.
        paste.setBackground(ui.shape(ui.dark() ? MINT : 0xffd4f0dc, 28));
        paste.setEnabled(!creating);
        feedback = ui.text(c, "", 14, SOFT, false);
        feedback.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ui.margin(feedback, 4, 0, 10);
        linkFeedback(box, input.getText());
        input.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            public void onTextChanged(CharSequence s, int start, int before, int count) {}
            public void afterTextChanged(android.text.Editable s) { linkProblem = ""; linkFeedback(box, s); }
        });
        BusyButton button = new BusyButton(ui, c, "Tạo link hoàn tiền", 0, true, () -> {
            try {
                String value = ShopeeLink.extract(input.getText().toString());
                request(null, value);
            } catch (IllegalArgumentException bad) {
                say(box, bad.getMessage(), ERROR);
                input.requestFocus();
            }
        });
        if (creating) button.busy("Đang tạo link…");
        else if (loading || rate < 0) BusyButton.lock(button.view, null, true);
        if (rate < 0 && !loading) ui.note(c, "Cần tải được tỷ lệ của bạn trước khi tạo link. Hãy tải lại trang.");
        LinearLayout handbook = ui.card(14);
        ui.pad(handbook, 14, 5);
        ui.item(handbook, R.drawable.ic_book, "Cẩm nang hoàn tiền", "Hướng dẫn mua trên Shopee và hỏi đáp", this::guide);
        recent();
    }

    private void linkFeedback(LinearLayout box, CharSequence value) {
        if (value.length() == 0) { say(box, "", SOFT); return; }
        if (!linkProblem.isEmpty()) { say(box, linkProblem, ERROR); return; }
        try {
            ShopeeLink.extract(value.toString());
            say(box, "Đã nhận link. Hãy mua qua link hoàn tiền sau khi tạo.", MONEY);
        } catch (IllegalArgumentException bad) { say(box, bad.getMessage(), ERROR); }
    }

    /** What is wrong with the link, or right, stands under it. A wrong one has the same outline as any other field. */
    private void say(LinearLayout box, String message, int color) {
        feedback.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
        feedback.setText(message);
        feedback.setTextColor(ui.fg(color));
        android.graphics.drawable.GradientDrawable shape = ui.shape(LIGHT, 30);
        if (color == ERROR) shape.setStroke(ui.dp(2), ui.fg(ERROR));
        box.setBackground(shape);
    }

    private void history() {
        LinearLayout search = ui.card(12);
        ui.pad(search, 14, 3);
        LinearLayout box = ui.row(search);
        ui.icon(box, R.drawable.ic_search, 20, SOFT);
        EditText field = ui.add(box, new EditText(ui.a), 0, -2);
        ui.flex(field);
        field.setBackground(null);
        field.setSingleLine();
        field.setMinHeight(ui.dp(48));
        field.setTextSize(15);
        field.setHint("Tìm tên sản phẩm hoặc link");
        field.setHintTextColor(ui.fg(SOFT));
        field.setTextColor(ui.fg(INK));
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        field.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_DONE);
        field.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(180)});
        ui.pad(field, 10, 6);
        field.setText(query);
        field.setSelection(query.length());
        ImageView clear = ui.iconButton(box, R.drawable.ic_clear, "Xóa tìm kiếm", 0, SOFT, () -> field.setText(""));
        clear.setVisibility(query.isEmpty() ? View.GONE : View.VISIBLE);
        LinearLayout list = ui.column(ui.body);
        field.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            public void onTextChanged(CharSequence s, int start, int before, int count) {}
            public void afterTextChanged(android.text.Editable s) {
                query = s.toString();
                clear.setVisibility(query.isEmpty() ? View.GONE : View.VISIBLE);
                products.render(list, query, orders.hidden, loading, warning);
            }
        });
        products.render(list, query, orders.hidden, loading, warning);
    }

    // The home tab preserves the three most recent creation events across both channels.

    private void recent() {
        LinearLayout card = ui.card(14);
        ui.pad(card, 14, 8);
        LinearLayout top = ui.row(card);
        ui.flex(ui.text(top, "Link đã tạo gần đây", 17, INK, true));
        ui.action(top, "Xem tất cả", 0, GREEN, () -> { query = ""; go(1); }).setTextSize(14);
        if (items.isEmpty() && loading) Skeleton.links(ui, card);
        else if (items.isEmpty()) ui.note(card, warning.isEmpty() ? "Link bạn tạo sẽ hiện ở đây." : "Chưa tải được lịch sử.");
        for (int i = 0; i < Math.min(3, items.size()); i++) {
            if (i > 0) ui.divider(card);
            linkRow(card, items.get(i));
        }
    }

    private void linkRow(LinearLayout parent, JSONObject item) {
        LinearLayout row = ui.row(parent);
        ui.pad(row, 0, 7);
        LinearLayout product = ui.row(row);
        ui.flex(product);
        productImage.picture(ui, product, 56, item.optString("image_url"));
        LinearLayout words = ui.column(product);
        ui.flex(words);
        ui.margin(words, 10, 0, 0);
        TextView title = ui.text(words, name(item), 15, INK, true);
        title.setMaxLines(2);
        title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        String when = stamp(item);
        ui.margin(ui.text(words, when, 12, SOFT, false), 0, 3, 2);
        Long estimate = ProductHistory.commission(item);
        ui.text(words, LinkText.preview(estimate, orders.hidden), 13, SOFT, true);
        if (estimate != null) ui.text(words, LinkText.caution(item.optInt("share_bps")), 12, SOFT, false);
        ui.click(product, () -> details(item));
        ImageView[] copy = new ImageView[1];
        copy[0] = ui.iconButton(row, R.drawable.ic_copy, "Sao chép link " + name(item), MINT, GREEN,
                () -> { if (copyLink(item.optString("url"))) Copied.show(copy[0]); });
    }

    private boolean copyLink(String url) {
        if (!ShopeeLink.validResult(url)) return false;
        server.copy("Shopee", url);
        return true;
    }

    private String name(JSONObject row) {
        return row.isNull("product_name") ? "Sản phẩm Shopee" : row.optString("product_name");
    }

    private String stamp(JSONObject row) {
        return DATE.format(Instant.ofEpochSecond(row.optLong("created_at")));
    }

    private String money(JSONObject row, String field) {
        if (row.isNull(field)) return "Chưa có số liệu";
        if (orders.hidden) return "••••••";
        return NumberFormat.getIntegerInstance(Locale.forLanguageTag("vi-VN")).format(row.optLong(field)) + " đ";
    }

    private void details(JSONObject item) {
        String url = item.optString("url");
        if (!ShopeeLink.validResult(url)) return;
        LinearLayout sheet = ui.sheet("Link hoàn tiền");
        LinearLayout row = ui.row(sheet);
        ui.margin(row, 0, 16, 16);
        productImage.picture(ui, row, 78, item.optString("image_url"));
        LinearLayout product = ui.column(row);
        ui.flex(product);
        ui.margin(product, 12, 0, 0);
        ui.text(product, name(item), 16, INK, true);
        ui.margin(ui.text(product, "Tạo link " + stamp(item), 12, SOFT, false), 0, 6, 0);
        LinearLayout estimate = ui.column(sheet);
        estimate.setBackground(ui.shape(LIGHT, 16));
        ui.pad(estimate, 14, 12);
        ui.text(estimate, LinkText.COMMISSION, 14, SOFT, true);
        Long value = ProductHistory.commission(item);
        if (value != null) {
            ui.text(estimate, OrderText.amount(value, orders.hidden), 24, INK, true);
            ui.text(estimate, LinkText.caution(item.optInt("share_bps")), 14, SOFT, false);
        } else ui.margin(ui.text(estimate, !item.has("estimated_commission_vnd") ? "Chưa xem được hoa hồng lúc này."
                : item.isNull("price_vnd") ? "Chưa xác minh được giá mới nhất."
                : "Chưa có số liệu hoa hồng.", 14, GOLD, false), 0, 5, 0);
        ui.margin(estimate, 0, 0, 6);
        ui.pair(sheet, "Giá tham khảo", money(item, "price_vnd"), INK);
        ui.pair(sheet, "Tỷ lệ khi có đơn", ShopeeLink.percent(item.optInt("share_bps")), INK);
        long update = item.optLong("product_updated_at");
        long preview = item.optLong("preview_at");
        if (!item.isNull("price_vnd") && (update > 0 || preview > 0))
            ui.pair(sheet, update > 0 ? "Giá cập nhật lúc" : "Giá lấy lúc",
                    DATE.format(Instant.ofEpochSecond(update > 0 ? update : preview)), SOFT);
        ui.note(sheet, item.optInt("share_bps") == 0 ? "Link này có tỷ lệ 0% nên bạn sẽ không nhận tiền hoàn." : LinkText.PREVIEW_NOTE);
        address(sheet, url);
        ui.primary(sheet, "Mở Shopee", () -> openProduct(url));
        ui.margin(copyButton(sheet, "Sao chép link", LIGHT, url), 0, 10, 0);
    }

    private void showOrder(JSONObject order) {
        OrderBreakdown.show(ui,productImage,order,name(order),orders.hidden,code -> server.copy("Mã đơn",code),
                inside -> usedLink(inside,order.optString("url")),() -> {
            ui.close();
            if (tab == SUPPORT) support.report("");
            else openSupport(order.isNull("order_sn") ? order.optString("checkout_id") : order.optString("order_sn"),true);
        });
    }

    private void openTrial() { openTrialRequest(0); }

    private void openTrialRequest(long number) {
        if (scope == null) { toast("Tải lại Trang chủ để kiểm tra kết nối."); return; }
        if (creating) { toast(CREATING); return; }
        int from = under = tab, scroll = ui.scroll.getScrollY();
        tab = TRIAL;
        trial = new TrialPanel(ui, scope, orders.hidden, this::render, () -> {
            trial = null;
            tab = from;
            render();
            loadMissing();
            ui.scroll.post(() -> ui.scroll.scrollTo(0,scroll));
        }, (panel,body) -> sendPrivate(panel,body,false));
        if (trialEnabled || number>0) trial.open(number); else trial.joinPage();
    }

    private void clearRecipient() {
        if (recipient == null) return;
        recipient = null;
        ui.body.removeAllViews();
        ui.footer.removeAllViews();
        if (restoreCapture) ui.a.getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE);
        restoreCapture = false;
    }

    private void openRecipient() { openRecipient(false); }

    private void openRecipient(boolean history) { openRecipient(history,false); }
    private void openRecipient(boolean history, boolean accountOnly) {
        if (creating) { toast(CREATING); return; }
        wallet.leaveHistory();
        int from = under = tab, scroll = ui.scroll.getScrollY();
        int secure = android.view.WindowManager.LayoutParams.FLAG_SECURE;
        restoreCapture = (ui.a.getWindow().getAttributes().flags & secure) == 0;
        ui.a.getWindow().addFlags(secure);
        tab = RECIPIENT;
        recipient = new RecipientPanel(ui, this::render, () -> {
            clearRecipient();
            tab = from;
            if (from == SUPPORT) support.returned(); else render();
            // Support keeps its own data. The balance below it is loaded once support is closed too.
            if (from == SUPPORT) behind.changed();
            else if (!loading) { behind.collect(); refresh(); }
            else behind.changed();
            ui.scroll.post(() -> ui.scroll.scrollTo(0,scroll));
        }, (panel, body) -> sendPrivate(panel,body,false), history, accountOnly, orders.hidden, () -> {
            clearRecipient();
            tab = from;
            // Support is still open behind the withdrawals, so return to it.
            if (from == SUPPORT) support.returned();
            else openPayoutSupport();
        }, () -> {
            clearRecipient();
            tab = from;
            go(WALLET);
        });
        recipient.start();
    }

    private boolean currentPanel(PrivatePanel panel) {
        return active() && (panel == trial || panel == recipient || achievement.owns(panel) || (tab == WALLET && wallet.owns(panel)));
    }

    private void sendPrivate(PrivatePanel panel, JSONObject body, boolean renew) {
        boolean test = panel instanceof TrialPanel;
        server.token(renew, token -> {
            if (!currentPanel(panel)) return;
            if (token == null) {
                panel.failure(401);
                return;
            }
            pages.execute(() -> {
                JSONObject result;
                try {
                    result = test ? server.trial(token,body)
                            : panel instanceof AchievementPanel.Slot ? server.leaderboard(token,body.optString("period"))
                            : server.recipient(token,body);
                }
                catch (Exception offline) {
                    ui.a.runOnUiThread(() -> { if (currentPanel(panel)) panel.failure(0); });
                    return;
                }
                ui.a.runOnUiThread(() -> {
                    if (!currentPanel(panel)) return;
                    int status = result.optInt("status");
                    if (status == 401 && !renew) { sendPrivate(panel,body,true); return; }
                    if (status == 403 && test) { trialEnabled = false; panel.failure(403); return; }
                    if (status == 403 || status == 423) { unlinked.run(); return; }
                    if (status != 200) { panel.failure(status); return; }
                    String current = result.optString("account_scope","");
                    String expected = test ? "TEST" : "LIVE";
                    if (!expected.equals(result.optString("mode")) || current.isEmpty()) { panel.failure(503); return; }
                    if (scope != null && !scope.equals(current)) { unlinked.run(); return; }
                    scope = current;
                    if (test) {
                        trialAdmin = result.optBoolean("can_manage",false);
                        trialEnabled = true;
                    }
                    panel.receive(result);
                });
            });
        });
    }

    void openSupportHistory() {
        if (tab == RECIPIENT || tab == TRIAL || busyElsewhere()) {
            toast("Hỗ trợ đã trả lời, xem sau ở Hồ sơ.");
            return;
        }
        ui.close();
        if (tab == SUPPORT) tab = supportFrom;
        openSupport(null,true);
    }

    /** Support was opened from the withdrawals, which may have changed the balance. */
    private void openPayoutSupport() {
        openSupport(null,true);
        behind.changed();
    }

    private void openSupport(String code, boolean history) {
        openSupport(code,history,false);
    }

    private void openSupport(String code, boolean history, boolean handbook) {
        if (creating) { toast(CREATING); return; }
        save();
        supportFrom = tab;
        supportScroll = ui.scroll.getScrollY();
        tab = SUPPORT;
        CashbackGuide guide = new CashbackGuide(ui, () -> rate, orders.hidden, () -> go(0), () -> go(2),
                () -> support.lookupFromGuide(), () -> go(WALLET));
        // The withdrawals can be open on top of it while its own list is still loading.
        support = new SupportPanel(ui, () -> { if (tab == SUPPORT) render(); }, () -> {
            tab = supportFrom;
            support = null;
            render();
            loadMissing();
            ui.scroll.post(() -> ui.scroll.scrollTo(0,supportScroll));
        }, () -> go(1), this::showOrder, (panel, action, body, cursor) ->
                sendSupport(panel, action, body, cursor, false), scope, guide, (form,id) -> {
            openRecipient(true);
            if (tab == RECIPIENT && id > 0) {
                recipient.direct = true;
                recipient.openReceipt(id,form);
            }
            behind.changed();
        }, server::choosePhoto);
        support.hidden = orders.hidden;
        if (handbook) support.openGuide();
        else support.start(code,history);
    }

    void readTicketPhoto(SupportPanel panel, android.net.Uri uri) {
        if (!active() || support!=panel) return;
        panel.startReadingPhoto();
        pages.execute(() -> {
            SupportPhoto photo=null;
            try { photo=SupportPhoto.read(ui.a.getContentResolver(),uri); }
            catch (Exception ignored) {}
            SupportPhoto selected=photo;
            ui.a.runOnUiThread(() -> {
                if (active() && support==panel) panel.photoReady(selected);
            });
        });
    }

    private void sendSupport(SupportPanel panel, String action, JSONObject body, String cursor, boolean renew) {
        server.token(renew, token -> {
            if (!active() || support != panel) return;
            if (token == null) {
                panel.failure(401);
                return;
            }
            pages.execute(() -> {
                JSONObject result;
                try { result = server.support(token,action,body,cursor); }
                catch (Exception offline) {
                    ui.a.runOnUiThread(() -> { if (active() && panel == support) panel.failure(0); });
                    return;
                }
                ui.a.runOnUiThread(() -> {
                    if (!active() || panel != support) return;
                    int status = result.optInt("status");
                    if (status == 401 && !renew) { sendSupport(panel,action,body,cursor,true); return; }
                    if (status == 403 || status == 423) { unlinked.run(); return; }
                    if (status != 200) { panel.failure(status); return; }
                    String current = result.optString("account_scope","");
                    if (!"LIVE".equals(result.optString("mode")) || current.isEmpty()) { panel.failure(503); return; }
                    if (scope != null && !scope.equals(current)) { unlinked.run(); return; }
                    scope = current;
                    try { panel.receive(result,action,cursor != null); }
                    catch (IllegalArgumentException invalid) { panel.failure(503); }
                });
            });
        });
    }

    /** The link an order was bought through, shown inside the order. */
    private void usedLink(LinearLayout inside, String url) {
        address(inside, url);
        LinearLayout actions = ui.row(inside);
        ui.flex(ui.action(actions, "Mở Shopee", MINT, GREEN, () -> openProduct(url)));
        ui.add(actions, new View(ui.a), 10, 1);
        ui.flex(copyButton(actions, "Sao chép link", MINT, url));
    }

    private void address(LinearLayout parent, String url) {
        TextView link = ui.text(parent, url, 14, GREEN, true);
        ui.pad(link, 12, 12);
        link.setBackground(ui.shape(MINT, 14));
        ui.margin(link, 0, 4, 14);
    }

    private TextView copyButton(LinearLayout parent, String label, int fill, String url) {
        TextView[] button = new TextView[1];
        button[0] = ui.action(parent, label, fill, GREEN, () -> { if (copyLink(url)) Copied.show(button[0]); });
        return button[0];
    }

    private void openProduct(String url) {
        if (!ShopeeLink.validResult(url)) return;
        if (!server.shopee(url)) toast("Hãy sao chép link để mở.");
    }

    private void toolbar(String heading, String helpLabel, Runnable help) {
        TabHeader.show(ui, heading, "Tải lại", loading, this::refresh, helpLabel, help);
    }

    private void guide() {
        openSupport(null,false,true);
    }

    private void toast(String message) {
        Toast.makeText(ui.a, message, Toast.LENGTH_SHORT).show();
    }
}
