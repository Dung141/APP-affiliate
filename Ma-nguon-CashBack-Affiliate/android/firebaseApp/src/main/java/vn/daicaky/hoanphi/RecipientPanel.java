package vn.daicaky.hoanphi;

import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.function.BiConsumer;
import org.json.JSONException;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.Ui.*;

final class RecipientPanel implements LinkHome.PrivatePanel {
    private enum Page { BUSY, ERROR, ACCOUNT, EDIT, CHECK, REMOVE }
    private final Ui ui;
    private final Runnable redraw, leave, support, openWallet;
    private final BiConsumer<RecipientPanel,JSONObject> request;
    private Page page = Page.BUSY;
    private String scope, revision, message = "";
    private String bank = "", holder = "", number = "";
    private JSONObject saved;
    private boolean submitting, history;
    private final boolean accountOnly;
    private boolean hidden;
    private JSONObject wallet;
    private String operation = "";
    private long wanted;
    /** The revision a changed account was sent with, until a reply shows whether it was saved. */
    private String saving = "";
    /** What was saved, and the revision it was saved as. Shown once the payouts are loaded too. */
    private String outcome = "", savedAs = "";
    /** The code of an older payout and why it could not be shown. */
    private String code = "", codeProblem = "";
    /** The detail was closed while it was loading, so its reply must not open it again. */
    private boolean dropped;

    private boolean wantReport;

    /** Opened for one payout from another page, so closing that payout goes back there. */
    boolean direct;

    /** Show one payout as soon as the list arrives, with the report form on it if asked. */
    void openReceipt(long id, boolean report) {
        wanted = id;
        wantReport = report;
    }

    private void showWanted() {
        if (wanted <= 0) return;
        long id = wanted;
        wanted = 0;
        org.json.JSONArray rows = wallet.optJSONArray("withdrawals");
        for (int i=0; rows != null && i<rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row != null && row.optLong("id") == id) { open(row); return; }
        }
        find(id);
    }

    /** The list holds only the latest payouts, so an older one is requested on its own. */
    private void find(long id) {
        if (submitting || scope == null) return;
        try {
            JSONObject body = new JSONObject().put("account_scope",scope).put("action","find").put("id",id);
            operation = "find";
            message = codeProblem = "";
            dropped = false;
            show(Page.BUSY);
            request.accept(this,body);
        } catch (JSONException e) { failure(422); }
    }

    private void report(JSONObject row, String why, String note) {
        if (submitting) return;
        JSONObject previous = row.optJSONObject("case");
        try {
            JSONObject body = new JSONObject().put("account_scope",scope).put("action","report")
                    .put("id",row.optLong("id")).put("why",why).put("note",note)
                    .put("version",previous == null ? 0 : previous.optInt("version"));
            operation = "report";
            reported = row.optLong("id");
            submitting = true;
            request.accept(this,body);
        } catch (JSONException e) { failure(422); }
    }

    private long reported;

    private PayoutPage detail;
    private boolean moved;

    /** A payout changed, so the wallet balance is out of date. Reloading it would close an open detail. */
    private void refreshBalance() {
        if (!moved || (detail != null && detail.showing())) return;
        moved = false;
        if (onBalanceChange != null) onBalanceChange.run();
    }

    private static String state(JSONObject row) { return PayoutView.shown(row.optString("state"),row.optLong("refunded")); }

    private static String states(JSONObject result) {
        StringBuilder text = new StringBuilder();
        org.json.JSONArray rows = result.optJSONArray("withdrawals");
        for (int i=0; rows != null && i<rows.length(); i++) {
            JSONObject row = rows.optJSONObject(i);
            if (row != null) text.append(row.optLong("id")).append(state(row)).append(' ');
        }
        return text.toString();
    }

    private void open(JSONObject row) {
        PayoutPage.Actions actions = new PayoutPage.Actions(() -> {
            wanted = row.optLong("id");
            start();
        }, () -> send("cancel",row.optLong("id")),
                () -> detail.askReport((why,note) -> report(row,why,note)), support, openWallet, () -> {
            wanted = 0;
            dropped = true;
            // A running reload still belongs to this panel and refreshes the balance itself.
            if (direct && !submitting) leave.run();
            else if (page == Page.ACCOUNT) refreshBalance();
        });
        code = "";
        dropped = false;
        if (detail != null && detail.showing()) detail.show(row,hidden,actions);
        else detail = new PayoutPage(ui,row,hidden,actions);
        if (wantReport) actions.report().run();
        wantReport = false;
    }

    RecipientPanel(Ui ui, Runnable redraw, Runnable leave, BiConsumer<RecipientPanel,JSONObject> request,
                   boolean history, boolean accountOnly, boolean hidden, Runnable support, Runnable openWallet) {
        this.support = support;
        this.openWallet = openWallet;
        this.history = history;
        this.accountOnly = accountOnly;
        this.hidden = hidden;
        this.ui = ui;
        this.redraw = redraw;
        this.leave = leave;
        this.request = request;
    }

    void start() {
        submitting = false;
        show(Page.BUSY);
        request.accept(this,null);
    }

    /** An open payout stays in place while the list behind it is drawn again. */
    private void show(Page next) {
        page = next;
        android.app.Dialog kept = detail != null && detail.showing() ? ui.dialog : null;
        if (kept != null) ui.dialog = null;
        redraw.run();
        if (kept != null) ui.dialog = kept;
    }

    private void clear() { bank = holder = number = saving = ""; }

    void back() {
        if (page == Page.CHECK) show(Page.EDIT);
        else if (page == Page.EDIT || page == Page.REMOVE) {
            clear();
            message = "";
            show(Page.ACCOUNT);
        } else if (page != Page.BUSY || !submitting) {
            clear();
            leave.run();
        }
    }

    @Override public void receive(JSONObject result) {
        String version = result.optString("revision", "");
        JSONObject masked = result.optJSONObject("recipient");
        if (!version.matches("0|[0-9a-f]{32}") || !result.has("recipient")
                || (!result.isNull("recipient") && (masked == null
                || !masked.optString("suffix").matches("[0-9]{4}")
                || masked.optString("bank").isEmpty() || masked.optString("initials").isEmpty()))) {
            failure(503);
            return;
        }
        scope = result.optString("account_scope");
        revision = version;
        saved = masked;
        if (!result.has("withdrawals")) {
            // The account is saved. The payouts are still to be loaded.
            outcome = masked == null ? "Đã xóa tài khoản nhận tiền." : "Đã lưu tài khoản nhận tiền.";
            savedAs = version;
            clear();
            start();
            return;
        }
        JSONObject late = null;
        if (operation.equals("withdraw")) once().answered();
        else if (operation.isEmpty()) {
            java.util.List<JSONObject> payouts = rows(result);
            java.util.ArrayList<String> requests = new java.util.ArrayList<>();
            for (JSONObject row : payouts) requests.add(row.optString("request"));
            int found = once().arrived(requests);
            if (found >= 0) late = payouts.get(found);
        }
        java.util.Set<Long> known = new java.util.HashSet<>(ids(wallet));
        moved |= wallet != null && !states(wallet).equals(states(result));
        wallet = result;
        if (operation.matches("find|report")) {
            JSONObject found = result.optJSONObject("found");
            if (found == null) { failure(503); return; }
            operation = "";
            submitting = false;
            message = "";
            show(Page.ACCOUNT);
            if (dropped) refreshBalance();
            else open(found);
            return;
        }
        if (!operation.isEmpty()) {
            history = true;
            boolean cancelled = operation.equals("cancel");
            message = cancelled ? "Đã hủy lệnh rút. Số dư ví đã cập nhật." : "Đã gửi lệnh rút.";
            operation = "";
            submitting = false;
            clear();
            show(Page.ACCOUNT);
            if (cancelled) refreshBalance();
            else {
                // The new payout shows where the money is and what comes next.
                long created = PayoutView.added(known,ids(result));
                for (JSONObject row : rows(result)) if (created > 0 && row.optLong("id") == created) open(row);
            }
            return;
        }
        submitting = false;
        if (!saving.isEmpty() && saving.equals(version) && !number.isEmpty()) {
            // The reply to the save was lost and the account is still the old one, so the form comes back filled in.
            saving = "";
            message = "Chưa lưu được tài khoản. Kiểm tra lại rồi lưu lần nữa.";
            show(Page.EDIT);
            return;
        }
        message = RecipientText.confirmed(outcome,savedAs,version);
        outcome = "";
        clear();
        if (late != null) {
            // Its answer was lost. Showing the form alone would invite the customer to send it again.
            if (!accountOnly) history = true;
            message = "Lệnh rút bạn gửi trước đó đã được ghi nhận.";
        }
        show(Page.ACCOUNT);
        if (late != null && wanted <= 0) open(late);
        showWanted();
        // A reload would replace this panel before the older payout arrives.
        if (operation.isEmpty()) refreshBalance();
    }

    @Override public void failure(int status) {
        if (operation.equals("withdraw") && WithdrawOnce.refused(status)) once().answered();
        boolean report = operation.equals("report"), missing = operation.equals("find") && (status == 404 || status == 422);
        operation = "";
        if (report && detail != null && detail.showing()) {
            submitting = false;
            if (status != 409) { detail.reportFailed(PayoutCase.failure(status)); return; }
            android.widget.Toast.makeText(ui.a,"Lệnh vừa có thay đổi. Đang tải lại.",android.widget.Toast.LENGTH_LONG).show();
            wanted = reported;
            start();
            return;
        }
        if (missing) {
            wantReport = false;
            if (detail != null && detail.showing()) ui.close();
            boolean typed = !code.isEmpty();
            if (typed) codeProblem = "Không có lệnh này trong ví của bạn. Kiểm tra lại mã.";
            show(Page.ACCOUNT);
            if (!typed) ui.info("Không tìm thấy lệnh","Không có lệnh này trong ví của bạn.");
            return;
        }
        message = switch (status) {
            case 401, 404, 405, 429 -> ServerText.failure(status);
            case 409 -> "Thông tin đã thay đổi. Tải lại để kiểm tra trước khi sửa.";
            case 422 -> saving.isEmpty() ? "Yêu cầu chưa hợp lệ. Tải lại rồi thử lại."
                    : "Thông tin chưa hợp lệ. Tải lại rồi kiểm tra từng ô.";
            default -> submitting ? "Chưa xác nhận được kết quả. Tải lại để kiểm tra trước khi thử lại."
                    : history ? "Chưa tải được lệnh rút. Kiểm tra kết nối rồi thử lại."
                    : accountOnly ? "Chưa tải được tài khoản nhận tiền. Kiểm tra kết nối rồi thử lại."
                    : "Chưa tải được trang rút tiền. Kiểm tra kết nối rồi thử lại.";
        };
        // An account that may not have been saved is kept for the reload.
        if (saving.isEmpty() || status == 401) clear();
        submitting = false;
        // The error and its retry button are behind the detail. Retrying opens the detail again.
        if (detail != null && detail.showing()) ui.close();
        show(Page.ERROR);
    }

    private void submit(boolean removal) {
        if (submitting || page != (removal ? Page.REMOVE : Page.CHECK)) return;
        try {
            JSONObject body = new JSONObject().put("revision",revision).put("account_scope",scope);
            body.put("recipient",removal ? JSONObject.NULL : new JSONObject()
                    .put("bank", bank).put("holder",holder).put("number",number));
            submitting = true;
            if (removal) clear();
            saving = revision;
            show(Page.BUSY);
            request.accept(this,body);
        } catch (JSONException invalid) { failure(422); }
    }

    private static java.util.List<JSONObject> rows(JSONObject source) {
        java.util.ArrayList<JSONObject> rows = new java.util.ArrayList<>();
        org.json.JSONArray list = source == null ? null : source.optJSONArray("withdrawals");
        for (int i=0; list != null && i<list.length(); i++) if (list.optJSONObject(i) != null) rows.add(list.optJSONObject(i));
        return rows;
    }

    private static java.util.List<Long> ids(JSONObject source) {
        java.util.ArrayList<Long> ids = new java.util.ArrayList<>();
        for (JSONObject row : rows(source)) ids.add(row.optLong("id"));
        return ids;
    }

    private WithdrawOnce once() {
        return new WithdrawOnce(ui.a.getSharedPreferences("withdraw_once",android.content.Context.MODE_PRIVATE),scope);
    }

    /** What is being sent. Loading shows grey shapes instead. */
    private void waiting() {
        String text = switch (operation) {
            case "withdraw" -> "Đang gửi lệnh rút…";
            case "cancel" -> "Đang hủy lệnh rút…";
            default -> number.isEmpty() ? "Đang xóa tài khoản…" : "Đang lưu tài khoản…";
        };
        ui.working(ui.card(4),text);
    }

    private void result(LinearLayout parent) {
        if (message.isEmpty()) return;
        LinearLayout line = ui.row(parent);
        ui.margin(line,18,6,10);
        ImageView icon = ui.icon(line,R.drawable.ic_check,24,Tone.PRIMARY.text);
        icon.setBackground(ui.shape(Tone.PRIMARY.surface,12));
        ui.pad(icon,5,5);
        TextView text = ui.text(line,message,15,INK,true);
        ui.flex(text);
        ui.margin(text,10,0,0);
    }

    void render() {
        LinearLayout header = ui.row(ui.pinned);
        ui.pad(header,14,12);
        ImageView back = ui.iconButton(header,R.drawable.ic_back,"Quay lại",WHITE,GREEN,this::back);
        back.setEnabled(!submitting);
        if (submitting) back.setVisibility(View.INVISIBLE);
        String title = switch (page) {
            case EDIT -> saved == null ? "Thêm tài khoản" : "Đổi tài khoản";
            case CHECK -> "Kiểm tra thông tin";
            case REMOVE -> "Xóa tài khoản nhận tiền";
            default -> history ? "Lệnh rút" : accountOnly ? "Tài khoản nhận tiền" : "Rút tiền";
        };
        TextView heading = ui.text(header,title,21,INK,true);
        ui.flex(heading);
        ui.margin(heading,11,0,0);
        if (history && page == Page.ACCOUNT) {
            ui.iconButton(header,R.drawable.ic_refresh,"Tải lại lệnh rút",WHITE,GREEN,this::start);
            result(ui.body);
            withdrawalList(ui.body,hidden);
            JSONObject funds = wallet == null ? null : wallet.optJSONObject("funds");
            if (funds != null && funds.optLong("available_vnd") >= RecipientText.MIN_WITHDRAWAL && !accountOnly) {
                ui.bottom("Rút tiền",() -> {
                    history = false;
                    message = "";
                    start();
                });
            }
            return;
        }
        if (page == Page.ACCOUNT && !accountOnly)
            ui.action(header,"Lệnh rút",WHITE,GREEN,this::openHistory).setTextSize(14);
        if (page == Page.BUSY) {
            if (submitting) waiting();
            else if (history) Skeleton.payouts(ui,ui.body);
            else Skeleton.form(ui,ui.body);
            return;
        }
        if (page == Page.ERROR) {
            LinearLayout error = ui.card(5);
            ui.text(error,message,15,ERROR,false);
            ListState.reload(ui,error,false,this::start);
            return;
        }
        if (page == Page.EDIT) { form(); return; }
        if (page == Page.CHECK) {
            LinearLayout check = ui.card(4);
            ui.text(check,"Ngân hàng",13,SOFT,false);
            ui.text(check,bank,18,INK,true);
            ui.margin(ui.text(check,"Số tài khoản",13,SOFT,false),0,15,2);
            ui.text(check,RecipientText.spaced(number),22,INK,true).setFontFeatureSettings("tnum");
            ui.margin(ui.text(check,"Chủ tài khoản",13,SOFT,false),0,15,2);
            ui.text(check,holder,18,INK,true);
            ui.divider(check);
            ui.text(check,"So từng số với ứng dụng ngân hàng. CashBack Affiliate không kiểm tra được tên chủ tài khoản.",14,GOLD,false);
            if (saved != null) ui.margin(ui.text(check,"Tài khoản này sẽ thay cho "
                    +RecipientText.account(saved.optString("bank"),saved.optString("suffix"))+".",14,SOFT,false),0,8,0);
            button("Lưu tài khoản",() -> submit(false));
            ui.margin(ui.action(ui.body,"Sửa lại",WHITE,GREEN,this::back),14,9,0);
            return;
        }
        if (page == Page.REMOVE) {
            LinearLayout check = ui.card(4);
            ui.text(check,RecipientText.account(saved.optString("bank"),saved.optString("suffix")),18,INK,true);
            ui.margin(ui.text(check,"Số dư và lịch sử ví vẫn được giữ. Lệnh rút đã gửi vẫn chuyển về tài khoản bạn chọn lúc gửi. "
                    + "Muốn rút tiếp, bạn cần thêm tài khoản khác.",15,INK,false),0,10,0);
            ui.margin(ui.action(ui.body,"Xóa tài khoản",ERROR,WHITE,() -> submit(true)),14,14,0);
            ui.margin(ui.action(ui.body,"Giữ lại",WHITE,GREEN,this::back),14,10,0);
            return;
        }
        result(ui.body);
        if (accountOnly) account();
        else withdrawals();
    }

    /** The page of the account itself, with both things that can be done to it. */
    private void account() {
        if (saved == null) { firstAccount("Tiền hoàn sẽ được chuyển về đây khi bạn rút."); return; }
        LinearLayout box = ui.card(4);
        destination(box);
        ui.margin(ui.text(box,supported() ? "Lệnh rút mới sẽ chuyển về tài khoản này."
                : "CashBack Affiliate chưa chuyển được tới ngân hàng này. Hãy đổi sang ngân hàng khác.",14,
                supported() ? SOFT : ERROR,false),0,12,0);
        button("Đổi tài khoản",this::edit);
        ui.margin(ui.action(ui.body,"Xóa tài khoản",0,ERROR,() -> { message = ""; show(Page.REMOVE); }),14,10,0);
    }

    private boolean supported() { return wallet == null || wallet.optBoolean("supported"); }

    private void firstAccount(String why) {
        LinearLayout box = ui.card(4);
        ImageView icon = ui.icon(box,R.drawable.ic_bank,48,GREEN);
        icon.setBackground(ui.shape(MINT,16));
        ui.pad(icon,12,12);
        ui.margin(ui.text(box,"Thêm tài khoản ngân hàng",18,INK,true),0,12,0);
        ui.margin(ui.text(box,why,15,SOFT,false),0,4,0);
        ui.margin(ui.primary(box,"Thêm tài khoản",this::edit),0,16,0);
    }

    private LinearLayout destination(LinearLayout box) {
        LinearLayout row = ui.row(box);
        ui.add(row,PayoutPage.bank(ui,saved.optString("bank"),44,true),44,44);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.margin(words,12,0,0);
        ui.text(words,RecipientText.account(saved.optString("bank"),saved.optString("suffix")),16,INK,true);
        ui.text(words,saved.optString("initials"),13,SOFT,false);
        return row;
    }

    private void openHistory() {
        history = true;
        start();
    }

    private void accountCard() {
        LinearLayout box = ui.card(9);
        LinearLayout row = destination(box);
        ui.text(row,"Đổi",14,GREEN,true);
        ui.icon(row,R.drawable.ic_next,18,GREEN);
        ui.click(row,this::edit);
        if (!supported()) ui.margin(ui.text(box,"CashBack Affiliate chưa chuyển được tới ngân hàng này. Hãy đổi sang ngân hàng khác để rút tiền.",
                14,ERROR,false),0,10,0);
    }

    /** Payouts that still hold money, as the way to follow them. */
    private void openPayouts(long held) {
        if (held <= 0) return;
        java.util.List<JSONObject> rows = rows(wallet);
        int open = 0;
        for (JSONObject row : rows) if (PayoutView.open(state(row))) open++;
        // An older one may be missing from the latest 30, so then they are not counted.
        String title = open > 0 && rows.size() < 30 ? open+" lệnh đang xử lý" : "Lệnh rút đang xử lý";
        LinearLayout card = ui.card(14);
        ui.pad(card,14,5);
        ui.item(card,R.drawable.ic_support_clock,title,"Ví đang giữ "+OrderText.amount(held,hidden),this::openHistory);
    }

    private void withdrawals() {
        JSONObject funds = wallet.optJSONObject("funds");
        if (funds == null || wallet.optJSONArray("withdrawals") == null || funds.optLong("available_vnd",-1)<0) {
            ListState.problem(ui,ui.body,"Chưa tải được số dư.",false,this::start);
            return;
        }
        long available = funds.optLong("available_vnd"), held = funds.optLong("reserved_vnd");
        long max = Math.min(available,RecipientText.MAX_WITHDRAWAL);
        if (available < RecipientText.MIN_WITHDRAWAL) {
            ListState.empty(ui,ui.body,R.drawable.ic_wallet,"Chưa có tiền để rút",held > 0
                    ? "Toàn bộ số dư đang được giữ cho lệnh rút của bạn." : "Bạn rút được khi tiền hoàn đã vào ví. Đơn mới duyệt có thể còn chờ đối soát.");
            openPayouts(held);
            button("Xem ví",openWallet);
            return;
        }
        if (saved == null) {
            firstAccount("Bạn có "+OrderText.amount(available,hidden)+" có thể rút. Thêm nơi nhận để bắt đầu.");
            openPayouts(held);
            return;
        }
        boolean enabled = supported();
        LinearLayout form = ui.card(4);
        AmountField input = new AmountField(ui,form,"Số tiền muốn rút (đ)",max,
                hidden ? "Nhiều hơn số dư khả dụng." : "Nhiều nhất "+OrderText.amount(max,false)+".");
        input.view.setEnabled(enabled);
        ui.margin(ui.text(form,"Khả dụng  ·  "+OrderText.amount(available,hidden),15,Tone.BALANCE.text,true),0,4,12);
        // Suggestions follow the balance, so they would give away a hidden one.
        input.suggest(form,hidden ? new long[0] : RecipientText.presets(max),available > max ? "Tối đa" : "Tất cả",enabled,
                value -> input.set(Long.toString(value)));
        ui.margin(ui.text(form,"Phí rút 0 đ. Bạn nhận đủ số tiền đã nhập.",14,SOFT,false),0,14,0);
        ui.margin(ui.text(ui.body,"Nhận về",18,INK,true),18,18,0);
        accountCard();
        openPayouts(held);
        TextView send = ui.bottom("Tiếp tục",() -> {
            long amount = input.read("Nhập số tiền muốn rút, từ 1 đ.");
            if (amount > 0) confirm(amount);
        });
        send.setEnabled(enabled);
        if (!enabled) send.setAlpha(.45f);
    }

    Runnable onBalanceChange;

    boolean submitting() { return submitting; }

    /** An account number or a report being typed is never kept, so leaving would lose it. */
    boolean writing() {
        return submitting || page == Page.EDIT || page == Page.CHECK || detail != null && detail.writing();
    }

    void renderHistory(LinearLayout parent, boolean hidden) {
        // The customer may hide amounts while a receipt is still loading.
        this.hidden = hidden;
        if (page == Page.BUSY) {
            if (submitting) ui.note(parent,"Đang cập nhật…");
            else Skeleton.payouts(ui,parent);
        } else if (page == Page.ERROR) {
            ListState.problem(ui,parent,message,false,this::start);
        } else {
            result(parent);
            withdrawalList(parent,hidden);
        }
    }

    private void withdrawalList(LinearLayout parent, boolean hidden) {
        JSONObject funds = wallet.optJSONObject("funds");
        org.json.JSONArray rows = wallet.optJSONArray("withdrawals");
        if (funds == null || rows == null) {
            ListState.problem(ui,parent,"Chưa tải được lệnh rút.",false,this::start);
            return;
        }
        if (rows.length()==0) {
            ListState.empty(ui,parent,R.drawable.ic_tickets,"Chưa có lệnh rút nào","Khi bạn rút tiền, trạng thái từng lệnh sẽ hiện ở đây.");
            return;
        }
        LinearLayout sums = ui.card(parent,12), totals = ui.row(sums);
        long held = funds.optLong("reserved_vnd");
        total(totals,"Đang giữ để rút",held,held > 0 ? Tone.WAIT : Tone.OUT,hidden);
        total(totals,"Đã chuyển khoản",funds.optLong("paid_vnd"),Tone.OUT,hidden);
        long available = funds.optLong("available_vnd");
        // The wallet already shows the balance above its own list.
        if (parent == ui.body && available > 0)
            ui.margin(ui.text(sums,"Còn rút được "+OrderText.amount(available,hidden),14,SOFT,false),0,10,0);
        java.util.ArrayList<JSONObject> open = new java.util.ArrayList<>(), closed = new java.util.ArrayList<>();
        for (int i=0; i<rows.length(); i++) {
            JSONObject r = rows.optJSONObject(i);
            if (r != null) (PayoutView.open(state(r)) ? open : closed).add(r);
        }
        // An unconfirmed transfer needs attention first. The rest keeps the newest first.
        open.sort(java.util.Comparator.comparing(r -> !r.optString("state").equals("uncertain")));
        group(parent,"Đang xử lý",open,hidden);
        group(parent,"Đã kết thúc",closed,hidden);
        if (rows.length() < 30) return;
        LinearLayout older = ui.card(parent,14);
        ui.text(older,"Tìm lệnh cũ hơn",16,INK,true);
        ui.margin(ui.text(older,"Danh sách chỉ hiện 30 lệnh gần nhất.",14,SOFT,false),0,2,12);
        EditText typed = field(older,"Mã lệnh","Ví dụ L87",InputType.TYPE_CLASS_TEXT,code);
        typed.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_ACTION_SEARCH);
        Runnable search = () -> {
            code = typed.getText().toString();
            long id = PayoutCase.number(code);
            if (id == 0) { ui.problem(typed,"Nhập mã lệnh, ví dụ L87."); return; }
            wanted = id;
            showWanted();
        };
        typed.setOnEditorActionListener((v,action,event) -> { search.run(); return true; });
        ui.action(older,"Tìm lệnh",MINT,GREEN,search);
        if (codeProblem.isEmpty()) return;
        String problem = codeProblem;
        codeProblem = "";
        // Shown after the page is drawn, so it scrolls down to the message.
        typed.post(() -> ui.problem(typed,problem));
    }

    private void total(LinearLayout parent, String title, long value, Tone tone, boolean hidden) {
        LinearLayout box = ui.column(parent);
        ui.flex(box);
        ui.text(box,title,13,SOFT,false);
        TextView amount = ui.text(box,OrderText.amount(value,hidden),18,tone.amount(hidden),true);
        amount.setFontFeatureSettings("tnum");
    }

    private void group(LinearLayout parent, String title, java.util.List<JSONObject> rows, boolean hidden) {
        if (rows.isEmpty()) return;
        LinearLayout heading = ui.row(parent);
        ui.margin(heading,20,16,6);
        ui.flex(ui.text(heading,title,14,INK,true));
        ui.text(heading,rows.size()+" lệnh",13,SOFT,false);
        LinearLayout card = ui.card(parent,0);
        ui.pad(card,0,4);
        for (JSONObject r : rows) {
            if (card.getChildCount() > 0) {
                View divider = ui.add(card,new View(ui.a),-1,1);
                divider.setBackgroundColor(ui.bg(LINE));
                ((LinearLayout.LayoutParams)divider.getLayoutParams()).setMarginStart(ui.dp(76));
            }
            payout(card,r,hidden);
        }
    }

    private void payout(LinearLayout parent, JSONObject r, boolean hidden) {
        String state = state(r);
        LinearLayout row = ui.row(parent);
        ui.pad(row,14,12);
        PayoutPage.mark(ui,row,r.optString("bank"),state);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.margin(words,12,0,0);
        ui.text(words,r.optString("bank"),15,INK,true);
        ui.text(words,"L"+r.optLong("id")+" · "+PayoutView.shortTime(r.optLong("created")),13,SOFT,false);
        if (PayoutView.returned(state) && !state.equals("refunded")) ui.text(words,"Đã trả về ví",13,Tone.CREDIT.text,false);
        JSONObject report = r.optJSONObject("case");
        if (report != null) {
            String step = report.optString("state");
            ui.text(words,"Báo chưa nhận tiền · "+PayoutCase.name(step,state.equals("refunded")),13,PayoutCase.tone(step,state.equals("refunded")).text,false);
        }
        LinearLayout side = ui.column(row);
        side.getLayoutParams().width = -2;
        side.setGravity(Gravity.END);
        int limit = (int)(ui.a.getResources().getDisplayMetrics().widthPixels * .38f);
        TextView value = ui.text(side,(hidden ? "" : "−")+OrderText.amount(r.optLong("amount"),hidden),16,INK,true);
        value.getLayoutParams().width = -2;
        value.setGravity(Gravity.END);
        value.setFontFeatureSettings("tnum");
        value.setMaxWidth(limit);
        // With large text the label goes below the bank, so neither of them is cut inside a word.
        boolean below = ui.largeText();
        TextView tag = WalletPanel.tag(ui,below ? words : side,state);
        if (state.equals("declined")) tag.setText("Từ chối");
        if (!below) tag.setMaxWidth(limit);
        ui.margin(tag,0,4,0);
        ui.click(row,() -> open(r));
    }

    private void confirm(long amount) {
        LinearLayout sheet = ui.sheet("Gửi lệnh rút?");
        TextView value = ui.text(sheet,OrderText.amount(amount,false),32,INK,true);
        value.setFontFeatureSettings("tnum");
        ui.margin(value,0,10,12);
        LinearLayout facts = ui.column(sheet);
        facts.setBackground(ui.shape(LIGHT,16));
        ui.pad(facts,14,6);
        ui.pair(facts,"Nhận về",RecipientText.account(saved.optString("bank"),saved.optString("suffix")),INK);
        ui.pair(facts,"Chủ tài khoản",saved.optString("initials"),INK);
        ui.pair(facts,"Phí rút","0 đ",INK);
        ui.margin(ui.text(sheet,"Ví giữ khoản này ngay khi gửi. Bạn hủy được khi lệnh còn chờ tiếp nhận.",14,SOFT,false),0,12,16);
        ui.primary(sheet,"Gửi lệnh rút",() -> send("withdraw",amount));
        ui.margin(ui.action(sheet,"Quay lại",LIGHT,GREEN,ui::close),0,9,0);
    }

    /** value is the amount to withdraw or the payout to cancel. */
    private void send(String action, long value) {
        if (submitting || page!=Page.ACCOUNT) return;
        ui.close();
        try {
            JSONObject data = new JSONObject().put("account_scope",scope).put("action",action)
                    .put("revision",revision).put(action.equals("cancel") ? "id" : "amount",value);
            if (action.equals("withdraw")) {
                String key = once().key(value,revision);
                if (key == null) {
                    ui.info("Chưa gửi lệnh rút","Điện thoại không lưu được thông tin, có thể do hết bộ nhớ. "
                            + "Giải phóng bộ nhớ rồi thử lại. Ví của bạn chưa thay đổi.");
                    return;
                }
                data.put("key",key);
            }
            operation=action;
            submitting=true;
            show(Page.BUSY);
            request.accept(this,data);
        } catch (JSONException e) { failure(422); }
    }

    private void button(String label, Runnable action) {
        ui.margin(ui.primary(ui.body,label,action),14,16,0);
    }

    private void edit() {
        message = "";
        bank = saved == null ? "" : RecipientText.bank(saved.optString("bank"));
        show(Page.EDIT);
    }

    private EditText field(LinearLayout card, String label, String hint, int type, String value) {
        EditText field = ui.field(card,label,hint,0);
        field.setInputType(type);
        field.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_ACTION_NEXT);
        field.setText(value);
        field.setSelection(value.length());
        return field;
    }

    private void form() {
        LinearLayout card = ui.card(4);
        if (!message.isEmpty()) ui.margin(ui.text(card,message,14,ERROR,true),0,0,14);
        EditText name = field(card,"Ngân hàng","Chọn ngân hàng",InputType.TYPE_NULL,bank);
        EditText account = field(card,"Số tài khoản","Nhập 6–20 chữ số, giữ số 0 đầu",InputType.TYPE_CLASS_NUMBER,number);
        EditText person = field(card,"Tên chủ tài khoản","Như trên ứng dụng ngân hàng",InputType.TYPE_CLASS_TEXT
                | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS,holder);
        person.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_ACTION_DONE);
        choose(name,() -> banks(name.getText().toString(),choice -> {
            name.setText(choice);
            if (account.length() == 0) account.requestFocus();
        }));
        ui.text(card,"Nhập số tài khoản, không phải số in trên thẻ. App không bao giờ hỏi mật khẩu hay mã OTP.",14,SOFT,false);
        ui.bottom("Kiểm tra thông tin",() -> {
            String b = name.getText().toString(), h = person.getText().toString(), n = account.getText().toString();
            // From the last field to the first, so the focus ends on the first one to fix.
            boolean owner = RecipientText.validName(h,false), digits = RecipientText.validNumber(n), known = !b.isEmpty();
            if (!owner) ui.problem(person,"Nhập họ tên chủ tài khoản, không có chữ số.");
            if (!digits) ui.problem(account,"Nhập từ 6 đến 20 chữ số.");
            if (!known) ui.problem(name,"Chọn ngân hàng của bạn.");
            if (!owner || !digits || !known) return;
            bank = b;
            number = n;
            holder = RecipientText.clean(h);
            message = "";
            show(Page.CHECK);
        });
    }

    /** A field that opens a list instead of the keyboard. */
    private void choose(EditText field, Runnable open) {
        field.setKeyListener(null);
        field.setFocusable(false);
        field.setCursorVisible(false);
        ui.click(field,open);
        field.setFocusable(false);
        field.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, android.view.accessibility.AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host,info);
                info.setClassName(android.widget.Button.class.getName());
            }
        });
        ImageView arrow = ((View)field.getParent()).findViewById(R.id.reveal);
        arrow.setVisibility(View.VISIBLE);
        arrow.setImageResource(R.drawable.ic_next);
        arrow.setColorFilter(ui.fg(GREEN));
        arrow.setRotation(90);
        arrow.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        arrow.setOnClickListener(v -> open.run());
    }

    private void banks(String current, java.util.function.Consumer<String> choose) {
        LinearLayout sheet = ui.sheet("Chọn ngân hàng");
        ui.margin(ui.text(sheet,"CashBack Affiliate chuyển tiền được tới các ngân hàng này.",14,SOFT,false),0,2,12);
        EditText query = ui.field(sheet,"Tìm ngân hàng","Ví dụ: VCB, Techcombank",InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        LinearLayout results = ui.column(sheet);
        Runnable search = () -> {
            results.removeAllViews();
            String[] matches = RecipientText.matchingBanks(query.getText().toString());
            if (matches.length == 0) ui.note(results,"Không có ngân hàng này trong danh sách. Hãy dùng tài khoản ở ngân hàng khác.");
            for (String choice : matches) {
                LinearLayout row = ui.row(results);
                ui.pad(row,0,7);
                ui.add(row,PayoutPage.bank(ui,choice,44,true),44,44);
                TextView label = ui.text(row,choice,16,INK,true);
                ui.flex(label);
                ui.margin(label,12,0,0);
                boolean chosen = choice.equals(current);
                if (chosen) ui.icon(row,R.drawable.ic_check,22,GREEN);
                row.setSelected(chosen);
                ui.click(row,() -> { ui.close(); choose.accept(choice); });
            }
        };
        query.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) {}
            public void afterTextChanged(Editable text) { search.run(); }
        });
        search.run();
    }
}
