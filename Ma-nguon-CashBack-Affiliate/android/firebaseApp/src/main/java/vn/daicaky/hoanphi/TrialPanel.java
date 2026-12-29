package vn.daicaky.hoanphi;

import android.graphics.drawable.GradientDrawable;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.RadioGroup;
import android.widget.TextView;
import java.time.LocalDate;
import java.util.function.BiConsumer;
import org.json.JSONException;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.Ui.*;

/** TEST-01 has its own navigation, data and controls. Never pass it into the live wallet. */
final class TrialPanel implements LinkHome.PrivatePanel {
    private enum Page { HOME, FORM, LIST, DETAIL }
    /** CHECKING reads the wallet again to learn what became of a change. */
    private enum Work { NONE, LOADING, SAVING, CHECKING }
    /** kind names the entry it leaves in the history. after is the newest entry known when it was sent. */
    private record Change(String kind, long delta, long order, String destination, long after) {}
    private static final String[] FILTERS = {"Tất cả","Đang giữ","Đã chi","Đã hoàn"};
    private static final long[] ADDITIONS = {100_000,500_000};
    private static final String SESSION = ServerText.SESSION;

    private final Ui ui;
    private final String scope;
    private final Runnable redraw, leave;
    private final BiConsumer<TrialPanel,JSONObject> request;
    private TrialState state;
    private Page page = Page.HOME, from = Page.HOME;
    private Work work = Work.NONE;
    private Change sent;
    /** The server refused the change. And: it is not known yet what became of the change. */
    private boolean refused, lost;
    private boolean joining, denied, direct, hidden;
    private String message = "", typed = "", code = "", codeProblem = "";
    private Tone tone = Tone.CREDIT;
    private AmountField amount;
    private EditText codeField;
    private long wanted, number;
    private int filter, choice, homeY, listY, visit;

    TrialPanel(Ui ui, String scope, boolean hidden, Runnable redraw, Runnable leave,
               BiConsumer<TrialPanel,JSONObject> request) {
        this.ui = ui;
        this.scope = scope;
        this.hidden = hidden;
        this.redraw = redraw;
        this.leave = leave;
        this.request = request;
    }

    /** The part being read. It changes whenever the page should start at the top again. */
    String view() { return page+"/"+visit; }

    /** number is a withdrawal opened from a notification, or 0. */
    void open(long number) {
        wanted = number;
        load();
    }

    private void load() {
        if (work != Work.NONE) return;
        message = "";
        work = Work.LOADING;
        redraw.run();
        request.accept(this,null);
    }

    /** The app came back to the front. What is being typed or decided stays. */
    void resume() {
        boolean asking = ui.dialog != null && ui.dialog.isShowing();
        if (!joining && !denied && !lost && !asking && page != Page.FORM) load();
    }

    void joinPage() {
        denied = false;
        joining = true;
        state = null;
        say("",Tone.CREDIT);
        redraw.run();
    }

    private boolean sending() { return !joining && (work == Work.SAVING || work == Work.CHECKING); }

    /** Another page now would lose a typed amount or code, or what became of a change. */
    boolean writing() {
        return work == Work.SAVING || work == Work.CHECKING || lost
                || joining && !(codeField == null ? code : codeField.getText().toString()).trim().isEmpty()
                // Without a session the form is not drawn, but it comes back with the amount.
                || amount != null && !amount.digits().isEmpty() || amount == null && page == Page.FORM && !joining && !denied && !typed.isEmpty();
    }

    void back() {
        if (sending()) return;
        if (state == null || lost || page == Page.HOME || page == Page.DETAIL && direct) { leave.run(); return; }
        Page next = page == Page.DETAIL ? from : Page.HOME;
        go(next);
        int y = next == Page.HOME ? homeY : next == Page.LIST ? listY : 0;
        ui.scroll.post(() -> ui.scroll.scrollTo(0,y));
    }

    private void go(Page next) {
        page = next;
        say("",Tone.CREDIT);
        redraw.run();
    }

    /** Go deeper. Back returns to the same place. */
    private void enter(Page next) {
        if (page == Page.HOME) homeY = ui.scroll.getScrollY();
        if (page == Page.LIST) listY = ui.scroll.getScrollY();
        if (next == Page.LIST) filter = 0;
        if (next == Page.FORM) { typed = ""; amount = null; choice = 0; }
        go(next);
    }

    private void show(long id) {
        from = page;
        direct = false;
        number = id;
        enter(Page.DETAIL);
    }

    /** A message is always at the top of the page, so the page goes there. */
    private void say(String message, Tone tone) {
        this.message = message;
        this.tone = tone;
        visit++;
    }

    private void join() {
        if (work != Work.NONE || !joining) return;
        code = TrialText.code(codeField.getText().toString());
        String problem = TrialText.codeProblem(code);
        if (!problem.isEmpty()) { ui.problem(codeField,problem); return; }
        // Drawing the page again reads the field, which may still hold spaces and small letters.
        codeField = null;
        message = "";
        work = Work.SAVING;
        redraw.run();
        try {
            request.accept(this,new JSONObject().put("mode","TEST").put("account_scope",scope).put("action","join").put("code",code));
        } catch (JSONException impossible) { failure(422); }
    }

    private void joinFailed(int status, Work was) {
        if (was == Work.SAVING && status == 422) {
            // A code works once. An earlier try whose reply was lost may have used it and connected this account.
            work = Work.CHECKING;
            request.accept(this,null);
            return;
        }
        if (was == Work.CHECKING && status == 403) codeProblem = "Mã sai hoặc đã hết hạn. Nhờ Admin gửi mã mới.";
        else message = switch (status) {
            case 429 -> "Bạn đã thử nhiều lần. Đợi một phút rồi thử lại.";
            case 403 -> "Tài khoản này chưa kết nối được. Tải lại Trang chủ rồi thử lại.";
            case 401 -> SESSION;
            default -> "Chưa nhận được trả lời. Kiểm tra mạng rồi bấm lại, mã vẫn còn trong ô.";
        };
        redraw.run();
    }

    private void submit(String kind, long delta, long order, String destination) {
        if (work != Work.NONE || state == null || !(state.tester || state.admin)) return;
        ui.close();
        sent = new Change(kind,delta,order,destination,state.last());
        message = "";
        refused = lost = false;
        try {
            JSONObject body = new JSONObject().put("mode","TEST").put("account_scope",scope).put("revision",state.revision);
            switch (kind) {
                case "hold" -> body.put("action","withdraw").put("amount",-delta).put("destination",destination);
                case "cancel" -> body.put("action","cancel").put("number",order);
                case "add" -> body.put("action","add").put("amount",delta);
                default -> body.put("action","reset").put("amount",0);
            }
            work = Work.SAVING;
            redraw.run();
            request.accept(this,body);
        } catch (JSONException impossible) { failure(422); }
    }

    /** Read the wallet again to learn whether the change was recorded. */
    private void check() {
        if (work != Work.NONE || sent == null) return;
        message = "";
        work = Work.CHECKING;
        redraw.run();
        request.accept(this,null);
    }

    @Override public void failure(int status) {
        Work was = work;
        work = Work.NONE;
        if (joining) { joinFailed(status,was); return; }
        if (status == 403) {
            state = null;
            sent = null;
            lost = refused = false;
            denied = true;
        } else if (was == Work.SAVING && status == 401) {
            // Nothing was recorded. The typed amount stays for after the session is confirmed.
            sent = null;
            state = null;
            say(SESSION,Tone.DANGER);
        } else if (was == Work.SAVING) {
            // These two answers mean that nothing was recorded. Anything else leaves it open.
            refused = status == 409 || status == 422;
            lost = !refused;
            if (refused) { check(); return; }
        } else if (was == Work.CHECKING) {
            lost = true;
            message = status == 401 ? SESSION : "Vẫn chưa kết nối được.";
        } else {
            // Without a valid session the wallet is not shown, not even the old numbers.
            if (status == 401) state = null;
            String problem = status == 401 ? SESSION : "Chưa tải được Ví TEST. Kiểm tra mạng rồi thử lại.";
            say(state == null ? problem : "Chưa tải lại được. Đang hiện số liệu lúc "
                    +OrderText.recent(state.loaded,LocalDate.now(OrderNotice.ZONE))+".",Tone.DANGER);
        }
        redraw.run();
    }

    @Override public void receive(JSONObject result) {
        TrialState fresh;
        try { fresh = new TrialState(result,scope); }
        catch (JSONException invalid) { failure(503); return; }
        Change change = sent;
        boolean rejected = refused, unsure = lost;
        state = fresh;
        work = Work.NONE;
        sent = null;
        refused = lost = false;
        if (joining) {
            joining = false;
            code = "";
            codeField = null;
            page = Page.HOME;
            say("Đã kết nối Ví TEST.",Tone.CREDIT);
        } else if (change != null) settle(change,rejected,unsure);
        else if (wanted > 0) {
            number = wanted;
            direct = true;
            page = Page.DETAIL;
            visit++;
        }
        wanted = 0;
        boolean guest = !state.tester && !state.admin;
        if (page == Page.DETAIL && state.find(number) == null) {
            page = guest ? Page.HOME : Page.LIST;
            filter = 0;
            // What became of a change matters more than where its withdrawal went.
            if (change == null) say("Không thấy lệnh T"+number+" trong "+TrialText.LISTED+" lệnh gần nhất.",Tone.MUTED);
        }
        if (guest && page != Page.HOME || page == Page.FORM && !state.tester) page = Page.HOME;
        redraw.run();
    }

    /** unsure: the reply to the change itself was lost. */
    private void settle(Change change, boolean rejected, boolean unsure) {
        // The list may be too short for a withdrawal that has just ended. The history still tells.
        JSONObject order = change.kind.equals("cancel") ? state.find(change.order) : null;
        TrialText.Outcome outcome = order == null ? TrialText.outcome(rejected,state.entries,change.after,change.kind,change.delta,change.order)
                : order.optString("state").equals("cancelled") ? TrialText.Outcome.DONE : TrialText.Outcome.NOT_DONE;
        if (outcome == TrialText.Outcome.DONE && change.kind.equals("hold")) {
            JSONObject made = state.find(TrialText.next(state.entries,change.after).request());
            outcome = TrialText.recipient(state.account(change.destination),made == null ? "" : made.optString("number"));
        }
        if (outcome == TrialText.Outcome.DONE) {
            typed = "";
            amount = null;
            switch (change.kind) {
                case "hold" -> {
                    number = TrialText.next(state.entries,change.after).request();
                    page = Page.DETAIL;
                    from = Page.HOME;
                    direct = false;
                    homeY = 0;
                    say("Đã gửi lệnh rút thử.",Tone.CREDIT);
                }
                case "cancel" -> say("Đã hủy lệnh T"+change.order+". Tiền thử đã hoàn về ví.",Tone.CREDIT);
                // No amounts: the message stays when the customer hides them.
                case "add" -> say("Đã cộng tiền thử vào ví.",Tone.CREDIT);
                default -> say("Đã đặt lại số dư thử.",Tone.CREDIT);
            }
            if (unsure && !TrialText.found(change.kind).isEmpty()) say(TrialText.found(change.kind),Tone.MUTED);
            return;
        }
        if (outcome == TrialText.Outcome.UNKNOWN) {
            if (change.kind.equals("hold")) { page = Page.LIST; filter = 0; }
            say("Ví vừa có nhiều thay đổi nên chưa rõ thao tác của bạn đã được ghi nhận chưa. Kiểm tra lịch sử trước khi thử lại.",Tone.DANGER);
            return;
        }
        String status = order == null ? "" : order.optString("state");
        say(switch (change.kind) {
            case "hold" -> !state.tester ? "Lệnh chưa được gửi. Tài khoản này không còn quyền rút thử."
                    : rejected ? "Số dư vừa thay đổi nên lệnh chưa được gửi. Kiểm tra lại số tiền rồi gửi lại."
                    : "Lệnh chưa được gửi. Số tiền bạn nhập vẫn còn, hãy gửi lại.";
            case "cancel" -> TrialText.notCancelled(status,change.order,rejected);
            case "add" -> rejected ? "Số dư vừa thay đổi nên chưa cộng tiền. Kiểm tra lại rồi thử lại."
                    : "Chưa cộng tiền thử. Hãy thử lại.";
            default -> rejected ? "Số dư vừa thay đổi nên chưa đặt lại. Kiểm tra lại rồi thử lại."
                    : "Chưa đặt lại số dư. Hãy thử lại.";
        },Tone.DANGER);
    }

    /** Typed values stay when the page is drawn again. */
    private void save() {
        if (amount != null) typed = amount.digits();
        if (codeField != null) code = codeField.getText().toString();
        amount = null;
        codeField = null;
    }

    /** The amount and its unit stay on one line, also inside a sentence. */
    private String cash(long value) { return OrderText.amount(value,hidden).replace(' ','\u00a0'); }

    void render() {
        save();
        header();
        if (joining) joinForm();
        else if (denied) denied();
        else if (sending()) ui.working(ui.body,lost ? "Đang kiểm tra lại…" : switch (sent == null ? "" : sent.kind) {
            case "hold" -> "Đang gửi lệnh rút thử…";
            case "cancel" -> "Đang hủy lệnh…";
            case "add" -> "Đang cộng tiền thử…";
            default -> "Đang đặt lại số dư…";
        });
        else if (lost) lost();
        else if (state == null && !message.isEmpty()) ListState.problem(ui,ui.body,message,false,this::load);
        else if (state == null) {
            Skeleton.wallet(ui,ui.card(4));
            Skeleton.movements(ui,ui.body);
        } else {
            notice();
            switch (page) {
                case HOME -> home();
                case FORM -> form();
                case LIST -> list();
                case DETAIL -> detail(state.find(number));
            }
        }
    }

    private void header() {
        LinearLayout top = ui.row(ui.pinned);
        ui.pad(top,14,10);
        ImageView back = ui.iconButton(top,R.drawable.ic_back,"Quay lại",WHITE,GREEN,this::back);
        if (sending()) { back.setEnabled(false); back.setVisibility(View.INVISIBLE); }
        LinearLayout words = ui.column(top);
        ui.flex(words);
        ui.margin(words,10,0,0);
        String title = joining ? "Kết nối Ví TEST" : state == null || lost ? "Ví TEST" : switch (page) {
            case HOME -> "Ví TEST";
            case FORM -> "Rút tiền thử";
            case LIST -> "Lệnh rút thử";
            case DETAIL -> "Lệnh rút thử T"+number;
        };
        ui.text(words,title,21,INK,true);
        ui.text(words,"Tiền giả lập"+(state == null ? "" : state.admin ? " · Admin" : state.tester ? " · Khách thử" : " · Chỉ xem"),13,GOLD,true);
        if (state == null || sending() || lost) return;
        ui.margin(ui.iconButton(top,hidden ? R.drawable.ic_hide : R.drawable.ic_eye,hidden ? "Hiện số tiền" : "Ẩn số tiền",WHITE,GREEN,() -> {
            hidden = !hidden;
            redraw.run();
        }),4,0,0);
        if (work == Work.NONE) {
            ui.iconButton(top,R.drawable.ic_refresh,"Tải lại Ví TEST",WHITE,GREEN,this::load);
            return;
        }
        // As large as the button it stands for, so nothing moves.
        ProgressBar wheel = ui.add(top,new ProgressBar(ui.a),48,48);
        wheel.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(ui.fg(MONEY)));
        ui.pad(wheel,12,12);
        wheel.setContentDescription("Đang tải");
    }

    private void notice() {
        if (message.isEmpty()) return;
        TextView notice = ui.notice(ui.body);
        ui.margin(notice,14,4,8);
        ui.tell(notice,message,tone);
    }

    /** Buttons that change something wait for the newest figures. */
    private void ready(View button, boolean allowed) {
        boolean on = allowed && work == Work.NONE;
        button.setEnabled(on);
        button.setAlpha(on ? 1f : .45f);
    }

    private void joinForm() {
        LinearLayout card = ui.card(8);
        ui.text(card,"Nhập mã Admin gửi cho bạn",18,INK,true);
        ui.margin(ui.text(card,"Mã có 10 ký tự, dùng một lần và hết hạn sau 5 phút. Ví TEST chỉ có tiền giả lập, Ví thật của bạn không thay đổi.",
                15,SOFT,false),0,6,16);
        EditText field = codeField = ui.field(card,"Mã kết nối","10 ký tự",InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        field.setImeOptions(EditorInfo.IME_ACTION_DONE | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        field.setText(code);
        field.setSelection(field.length());
        field.setOnEditorActionListener((v,action,event) -> { join(); return true; });
        TextView notice = ui.notice(card);
        BusyButton button = new BusyButton(ui,card,"Kết nối",0,true,this::join);
        if (work != Work.NONE) {
            button.busy("Đang kết nối…");
            BusyButton.lock(card,button,true);
        }
        ui.margin(ui.text(ui.body,"Admin lấy mã bằng cách gửi "+TrialText.COMMAND+" trong chat riêng với bot, rồi chọn Mã kết nối app.",14,SOFT,false),22,14,0);
        if (!message.isEmpty()) ui.tell(notice,message,Tone.DANGER);
        if (codeProblem.isEmpty()) return;
        String problem = codeProblem;
        codeProblem = "";
        // Shown after the page is drawn, so it scrolls to the message.
        field.post(() -> ui.problem(field,problem));
    }

    private void denied() {
        LinearLayout card = ListState.empty(ui,ui.body,R.drawable.ic_lock,"Bạn không có quyền xem Ví TEST",
                "Admin đã thu hồi quyền hoặc chuyển cho tài khoản khác. Nếu vẫn cần dùng, hãy xin Admin mã mới.");
        ui.margin(ui.primary(card,"Nhập mã mới",this::joinPage),0,16,0);
    }

    private void lost() {
        LinearLayout card = ui.card(8);
        // After a refusal only the new numbers are missing.
        ui.text(card,refused ? "Chưa tải được số liệu mới" : "Chưa rõ kết quả",18,INK,true);
        String done = refused ? " chưa được " : " đã được ";
        String what = switch (sent.kind) {
            case "hold" -> "lệnh rút thử "+cash(-sent.delta)+done+"gửi";
            case "cancel" -> "lệnh T"+sent.order+done+"hủy";
            case "add" -> cash(sent.delta)+done+"cộng";
            default -> "số dư"+done+"đặt lại";
        };
        ui.margin(ui.text(card,refused ? "Ví vừa có thay đổi nên "+what+". Kiểm tra lại để xem số dư mới."
                : "Mất kết nối trước khi có trả lời, nên chưa biết "+what+" hay chưa. Kiểm tra lại trước khi thử tiếp.",15,SOFT,false),0,6,14);
        TextView notice = ui.notice(card);
        if (!message.isEmpty()) ui.tell(notice,message,Tone.DANGER);
        ui.primary(card,"Kiểm tra lại",this::check);
    }

    private void home() {
        hero();
        if (state.tester) {
            TextView draw = ui.primary(ui.body,"Rút tiền thử",() -> enter(Page.FORM));
            ui.margin(draw,14,14,0);
            draw.setEnabled(state.balance > 0);
            if (state.balance == 0) draw.setAlpha(.45f);
            if (state.balance == 0) ui.margin(ui.text(ui.body,state.held > 0 ? "Cả số dư đang được giữ cho lệnh rút. Hủy lệnh hoặc chờ Admin xử lý xong để rút tiếp."
                    : "Đã hết số dư thử. Nhờ Admin cộng thêm.",14,INK,false),22,8,0);
        }
        if (state.tester || state.admin) orders();
        else {
            LinearLayout card = ui.card(12);
            ui.text(card,"Bạn chỉ xem được ví này",16,INK,true);
            ui.margin(ui.text(card,"Chỉ tài khoản thử do Admin chọn mới rút thử được.",14,SOFT,false),0,4,0);
        }
        if (state.admin) controls();
        history();
    }

    private void hero() {
        LinearLayout hero = ui.card(4);
        GradientDrawable fill = new GradientDrawable(GradientDrawable.Orientation.TL_BR,new int[]{0xff352954,0xff58448a});
        fill.setCornerRadius(ui.dp(24));
        hero.setBackground(fill);
        ui.pad(hero,18,16);
        ui.text(hero,"Số dư thử khả dụng",15,WHITE,false);
        WalletPanel.fit(ui,ui.text(hero,cash(state.balance),32,WHITE,true),32,46);
        View line = ui.add(hero,new View(ui.a),-1,1);
        line.setBackgroundColor(0x33ffffff);
        ui.margin(line,0,10,10);
        LinearLayout sums = ui.row(hero);
        for (int i=0; i<2; i++) {
            LinearLayout part = ui.column(sums);
            ui.flex(part);
            if (i > 0) part.setPadding(ui.dp(12),0,0,0);
            ui.text(part,i == 0 ? "Đang giữ" : "Đã chi thử",13,WHITE,false);
            WalletPanel.fit(ui,ui.text(part,cash(i == 0 ? state.held : state.paid),18,WHITE,true),18,30);
        }
    }

    private void orders() {
        LinearLayout card = ui.card(14);
        ui.pad(card,0,4);
        LinearLayout head = ui.column(card);
        ui.pad(head,14,0);
        int open = state.open();
        ui.item(head,R.drawable.ic_tickets,"Lệnh rút thử",state.orders.isEmpty() ? "Chưa có lệnh nào"
                : open > 0 ? capital(TrialText.openCount(open))+" đang giữ tiền" : "Không có lệnh nào đang giữ tiền",() -> enter(Page.LIST));
        if (state.orders.isEmpty()) return;
        line(card,14);
        order(card,state.orders.get(0));
    }

    private static String capital(String text) { return Character.toUpperCase(text.charAt(0))+text.substring(1); }

    private void line(LinearLayout parent, int start) {
        View line = ui.add(parent,new View(ui.a),-1,1);
        line.setBackgroundColor(ui.bg(LINE));
        ((LinearLayout.LayoutParams)line.getLayoutParams()).setMarginStart(ui.dp(start));
    }

    private void controls() {
        LinearLayout card = ui.card(14);
        ui.text(card,"Cộng tiền thử",17,INK,true);
        long room = state.room();
        if (room <= 0) ui.margin(ui.text(card,"Ví TEST đã đạt mức tối đa"+(hidden ? "." : " "+OrderText.amount(TrialText.MAX,false)+"."),14,SOFT,false),0,6,4);
        else {
            AmountField field = amount(card,"Số tiền muốn cộng (đ)",room,hidden ? "Vượt mức tối đa của Ví TEST." : "Cộng được nhiều nhất "+OrderText.amount(room,false)+".");
            // Leaving one out would give away a hidden balance.
            field.suggest(card,java.util.Arrays.stream(ADDITIONS).filter(value -> hidden || value <= room).toArray(),"",true,
                    value -> field.set(Long.toString(value)));
            TextView add = ui.primary(card,"Tiếp tục",() -> {
                long value = field.read("Nhập số tiền muốn cộng, từ 1 đ.");
                if (value > 0) confirm("Cộng tiền thử?",state.balance+value,"Cộng "+OrderText.amount(value,false),"add",value);
            });
            ui.margin(add,0,14,0);
            ready(add,true);
        }
        ui.divider(card);
        TextView reset = ui.action(card,"Đặt lại về "+OrderText.amount(TrialText.INITIAL,false),CREAM,GOLD,
                () -> confirm("Đặt lại số dư thử?",TrialText.INITIAL,"Đặt lại số dư","reset",TrialText.INITIAL-state.balance));
        ready(reset,state.held == 0);
        if (state.held > 0) ui.margin(ui.text(card,"Chưa đặt lại được vì "+TrialText.openCount(state.open())+" rút thử"
                +" đang giữ "+cash(state.held)+". Xử lý xong rồi thử lại.",14,INK,false),0,8,0);
    }

    private AmountField amount(LinearLayout card, String label, long max, String limit) {
        amount = new AmountField(ui,card,label,max,limit);
        if (!typed.isEmpty()) amount.set(typed);
        return amount;
    }

    private void confirm(String title, long after, String action, String kind, long delta) {
        LinearLayout sheet = ui.sheet(title);
        LinearLayout facts = facts(sheet);
        ui.pair(facts,"Số dư hiện tại",cash(state.balance),INK);
        ui.pair(facts,"Số dư mới",cash(after),INK);
        ui.margin(ui.text(sheet,"Chỉ đổi số dư của Ví TEST. Lịch sử thử vẫn được giữ.",14,SOFT,false),0,12,16);
        ui.primary(sheet,action,() -> submit(kind,delta,0,""));
        ui.margin(ui.action(sheet,"Quay lại",LIGHT,GREEN,ui::close),0,9,0);
    }

    private LinearLayout facts(LinearLayout sheet) {
        LinearLayout facts = ui.column(sheet);
        facts.setBackground(ui.shape(LIGHT,16));
        ui.pad(facts,14,6);
        ui.margin(facts,0,14,0);
        return facts;
    }

    private void history() {
        ui.margin(ui.text(ui.body,"Thay đổi số dư",16,INK,true),20,18,0);
        ui.margin(ui.text(ui.body,state.entries.size() < 10 ? "Từ khi có Ví TEST" : "10 thay đổi gần nhất",13,SOFT,false),20,1,8);
        LinearLayout card = ui.card(0);
        ui.pad(card,0,4);
        for (TrialText.Entry entry : state.entries) {
            if (card.getChildCount() > 0) line(card,66);
            boolean link = entry.request() > 0 && state.find(entry.request()) != null;
            Tone tone = entry.delta() > 0 ? Tone.CREDIT : entry.delta() < 0 ? Tone.OUT : Tone.MUTED;
            LinearLayout row = ui.row(card);
            ui.pad(row,14,11);
            ImageView mark = ui.icon(row,switch (entry.kind()) {
                case "add" -> R.drawable.ic_money_in;
                case "hold" -> R.drawable.ic_money_out;
                case "cancel", "decline" -> R.drawable.ic_money_back;
                case "paid" -> R.drawable.ic_check;
                case "process" -> R.drawable.ic_settings;
                default -> R.drawable.ic_wallet;
            },40,(hidden ? Tone.OUT : tone).text);
            mark.setBackground(ui.shape((hidden ? Tone.OUT : tone).surface,20));
            ui.pad(mark,10,10);
            LinearLayout words = ui.column(row);
            ui.flex(words);
            ui.margin(words,12,0,0);
            ui.text(words,TrialText.title(entry.kind()),15,INK,true);
            ui.text(words,(entry.request() > 0 ? "T"+entry.request()+" · " : "")+TrialText.time(entry.happened()),13,SOFT,false);
            // With large text the amount gets its own line, so neither part is squeezed.
            TextView value = ui.text(ui.largeText() ? words : row,TrialText.change(entry.delta(),hidden),entry.delta() == 0 ? 14 : 16,tone.amount(hidden && entry.delta() != 0),entry.delta() != 0);
            value.setFontFeatureSettings("tnum");
            if (!ui.largeText()) {
                value.setGravity(Gravity.END);
                value.setMaxWidth((int)(ui.a.getResources().getDisplayMetrics().widthPixels*.42f));
            }
            // The empty space keeps every amount in one column.
            ImageView next = ui.icon(row,R.drawable.ic_next,16,SOFT);
            ((LinearLayout.LayoutParams)next.getLayoutParams()).setMarginStart(ui.dp(4));
            if (!link) next.setVisibility(View.INVISIBLE);
            else ui.click(row,() -> show(entry.request()));
        }
    }

    private void form() {
        LinearLayout card = ui.card(4);
        long max = state.balance;
        AmountField field = amount(card,"Số tiền muốn rút (đ)",max,hidden ? "Nhiều hơn số dư khả dụng." : "Nhiều nhất "+OrderText.amount(max,false)+".");
        ui.margin(ui.text(card,"Khả dụng  ·  "+cash(max),15,Tone.BALANCE.text,true),0,4,12);
        // Suggestions follow the balance, so they would give away a hidden one.
        field.suggest(card,hidden ? new long[0] : RecipientText.presets(max),"Tất cả",true,value -> field.set(Long.toString(value)));
        LinearLayout places = ui.card(14);
        ui.text(places,"Nhận về tài khoản mẫu",16,INK,true);
        RadioGroup group = ui.add(places,new RadioGroup(ui.a),-1,-2);
        ui.margin(group,0,6,0);
        if (choice >= state.accounts.size()) choice = 0;
        for (int i=0; i<state.accounts.size(); i++) {
            JSONObject place = state.accounts.get(i);
            ui.choice(group,i+1,place.optString("bank")+" · "+place.optString("number"),place.optString("holder")).setChecked(i == choice);
        }
        group.setOnCheckedChangeListener((view,id) -> { if (id > 0) choice = id-1; });
        ready(ui.bottom("Tiếp tục",() -> {
            long value = field.read("Nhập số tiền muốn rút, từ 1 đ.");
            if (value > 0) confirm(value,state.accounts.get(choice));
        }),true);
    }

    private void confirm(long value, JSONObject place) {
        LinearLayout sheet = ui.sheet("Gửi lệnh rút thử?");
        // The customer has just typed this amount, so it stays readable even when the balance is hidden.
        TextView big = ui.text(sheet,OrderText.amount(value,false),32,INK,true);
        big.setFontFeatureSettings("tnum");
        ui.margin(big,0,10,0);
        LinearLayout facts = facts(sheet);
        ui.pair(facts,"Ngân hàng mẫu",place.optString("bank"),INK);
        ui.pair(facts,"Số tài khoản",place.optString("number"),INK);
        ui.pair(facts,"Chủ tài khoản",place.optString("holder"),INK);
        ui.pair(facts,"Khả dụng còn lại",cash(state.balance-value),INK);
        ui.margin(ui.text(sheet,"Ví giữ khoản này ngay khi gửi. Bạn hủy được đến khi Admin nhận xử lý. Không có tiền thật được chuyển.",14,SOFT,false),0,12,16);
        ui.primary(sheet,"Gửi lệnh rút thử",() -> submit("hold",-value,0,place.optString("key")));
        ui.margin(ui.action(sheet,"Quay lại",LIGHT,GREEN,ui::close),0,9,0);
    }

    private void list() {
        if (state.orders.isEmpty()) {
            ListState.empty(ui,ui.body,R.drawable.ic_tickets,"Chưa có lệnh rút thử",state.admin
                    ? "Khi khách thử gửi lệnh rút, lệnh sẽ hiện ở đây." : "Khi bạn rút thử, tiến độ từng lệnh sẽ hiện ở đây.");
            return;
        }
        LinearLayout sums = ui.row(ui.card(4));
        for (int i=0; i<2; i++) {
            LinearLayout part = ui.column(sums);
            ui.flex(part);
            if (i > 0) part.setPadding(ui.dp(12),0,0,0);
            ui.text(part,i == 0 ? "Đang giữ" : "Đã chi thử",13,SOFT,false);
            WalletPanel.fit(ui,ui.text(part,cash(i == 0 ? state.held : state.paid),18,
                    (i == 0 ? Tone.waiting(state.held) : Tone.OUT).amount(hidden),true),18,30);
        }
        FilterBar bar = new FilterBar(ui,ui.body,FILTERS,next -> { filter = next; redraw.run(); });
        ui.margin(bar.view,14,12,0);
        bar.select(filter,true);
        LinearLayout card = null;
        for (JSONObject order : state.orders) {
            if (filter != 0 && filter != TrialText.group(order.optString("state"))) continue;
            if (card == null) { card = ui.card(12); ui.pad(card,0,4); }
            else line(card,76);
            order(card,order);
        }
        if (card == null) ListState.empty(ui,ui.body,R.drawable.ic_tickets,"Không có lệnh nào",state.full()
                ? "Không có trong "+TrialText.LISTED+" lệnh đang hiện." : filter == 1 ? "Không có lệnh nào đang giữ tiền."
                : filter == 2 ? "Chưa có lệnh nào được chi thử." : "Chưa có lệnh nào bị hủy hoặc từ chối.");
        if (state.full()) ui.note(ui.body,"Danh sách chỉ hiện "+TrialText.LISTED+" lệnh, lệnh đang giữ tiền xếp trước.");
    }

    private void order(LinearLayout parent, JSONObject order) {
        String status = order.optString("state");
        LinearLayout row = ui.row(parent);
        ui.pad(row,14,12);
        PayoutPage.mark(ui,row,order.optString("bank"),status);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.margin(words,12,0,0);
        ui.text(words,order.optString("bank"),15,INK,true);
        ui.text(words,"T"+order.optLong("id")+" · "+TrialText.time(order.optLong("created")),13,SOFT,false);
        if (PayoutView.returned(status)) ui.text(words,"Đã hoàn về ví",13,Tone.CREDIT.text,false);
        LinearLayout side = ui.column(row);
        side.getLayoutParams().width = -2;
        side.setGravity(Gravity.END);
        int limit = (int)(ui.a.getResources().getDisplayMetrics().widthPixels*.38f);
        TextView value = ui.text(side,OrderText.deduction(order.optLong("amount"),hidden),16,INK,true);
        value.getLayoutParams().width = -2;
        value.setGravity(Gravity.END);
        value.setFontFeatureSettings("tnum");
        value.setMaxWidth(limit);
        // With large text the label goes below the bank, so neither of them is cut inside a word.
        boolean below = ui.largeText();
        TextView tag = WalletPanel.tag(ui,below ? words : side,status);
        tag.setText(TrialText.label(status));
        if (!below) tag.setMaxWidth(limit);
        ui.margin(tag,0,4,0);
        ui.click(row,() -> show(order.optLong("id")));
    }

    private void detail(JSONObject order) {
        TrialReceipt.draw(ui,order,hidden,state.admin);
        if (!state.tester || !order.optString("state").equals("pending")) return;
        View edge = ui.add(ui.footer,new View(ui.a),-1,1);
        edge.setBackgroundColor(ui.bg(LINE));
        TextView cancel = ui.action(ui.footer,"Hủy lệnh rút thử",ROSE,ERROR,() -> askCancel(order));
        cancel.setMinHeight(ui.dp(52));
        ui.margin(cancel,14,10,10);
        ready(cancel,true);
    }

    private void askCancel(JSONObject order) {
        long id = order.optLong("id"), held = order.optLong("amount");
        LinearLayout sheet = ui.sheet("Hủy lệnh rút thử T"+id+"?");
        ui.margin(ui.text(sheet,cash(held)+" sẽ hoàn về số dư thử. Lệnh đã hủy không mở lại được, nhưng bạn có thể gửi lệnh mới.",15,INK,false),0,10,16);
        ui.action(sheet,"Hủy lệnh rút thử",ERROR,WHITE,() -> submit("cancel",held,id,""));
        ui.margin(ui.action(sheet,"Giữ lệnh",LIGHT,GREEN,ui::close),0,9,0);
    }
}
