package vn.daicaky.hoanphi;

import android.os.CountDownTimer;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.function.Consumer;
import org.json.JSONObject;
import vn.daicaky.hoanphi.PairText.Step;
import static vn.daicaky.hoanphi.Ui.*;

/** The page between signing in and the app itself. One instance per signed-in account. Never persist tokens or commands. */
final class PairPanel {
    interface Reply { void receive(int status, JSONObject data); }

    interface Server {
        /** False in a build without a certificate for the test computer. */
        boolean ready();
        /** The same account is still signed in and its screen still open. */
        boolean current();
        void ask(String method, Reply reply);
        void copy(String command);
        /** Opens Telegram, or null when this phone does not have it. */
        Runnable telegram();
        void close();
    }

    /** Seconds between quiet looks at the server while the bot may be answering. */
    private static final int LOOK = 8;
    private final Ui ui;
    private final Server server;
    private final String name, email;
    private final Consumer<String> linked;
    private final Runnable signOut;
    private Step step = Step.OPENING;
    private String code = "", check = "";
    private long deadline;
    private boolean copied, visible = true;
    /** Only the answer to the latest request counts. */
    private int latest;
    private boolean asking, acting;
    /** Pressed while a quiet look was under way. It only runs if that look finds the page still up to date. */
    private Runnable queued;
    /** The page still says that a check failed. */
    private boolean checkFailed;
    private CountDownTimer timer;
    private LinearLayout card;
    private TextView notice, clock;

    PairPanel(Ui ui, Server server, String name, String email, Consumer<String> linked, Runnable signOut) {
        this.ui = ui;
        this.server = server;
        this.name = ProfileText.name(name);
        this.email = email == null ? "" : email;
        this.linked = linked;
        this.signOut = signOut;
        if (server.ready()) {
            draw(Step.OPENING);
            ask("GET",null,"");
        } else stopped("Cần cấu hình kết nối",
                "Bản cài này chưa có đường kết nối. Hãy cài bản mới nhất.",false);
    }

    void close() {
        server.close();
        forget();
    }

    private void forget() {
        code = check = "";
        copied = false;
        if (timer != null) timer.cancel();
        timer = null;
    }

    /** Coming back from Telegram is the moment the link is most likely done. */
    void visible(boolean now) {
        visible = now;
        if (now && server.ready()) ask("GET",null,"");
    }

    private static long now() { return SystemClock.elapsedRealtime(); }

    // ---- Requests

    /** Without a button the page only changes when there is news. */
    private void ask(String method, BusyButton button, String doing) {
        if (!server.current() || acting || button == null && asking) return;
        LinearLayout place = card;
        acting = button != null;
        if (button != null) {
            ui.tell(notice,"",Tone.OUT);
            checkFailed = false;
            BusyButton.lock(place,button,true);
            button.busy(doing);
        }
        if (asking) {
            // Another phone may have replaced the request. Acting on an old page would cancel the new one.
            queued = () -> { if (card == place) ask(method,button,doing); };
            return;
        }
        int mine = ++latest;
        asking = true;
        server.ask(method,(status,data) -> {
            if (mine != latest || !server.current()) return;
            asking = false;
            if (button != null) {
                acting = false;
                button.idle();
                BusyButton.lock(place,button,false);
            }
            if (status == 200) show(data,method,button != null);
            else if (status == 409 && method.equals("POST")) ask("GET",button,doing);
            else if (status == 423) stopped("Tài khoản đã bị khóa",
                    "Liên hệ quản trị viên CashBack Affiliate để được hỗ trợ. Bạn không cần gỡ liên kết Telegram.",true);
            else failed(method,status,button != null);
            Runnable then = queued;
            queued = null;
            if (then != null) {
                acting = false;
                then.run();
            }
        });
    }

    private void failed(String method, int status, boolean asked) {
        if (step == Step.OPENING || step == Step.STOPPED) stopped("Chưa mở được tài khoản",PairText.failure("OPEN",status),true);
        else if (asked || status != PairText.OFFLINE) {
            ui.tell(notice,PairText.failure(method,status),Tone.DANGER);
            checkFailed = method.equals("GET");
        }
    }

    private void show(JSONObject data, String method, boolean asked) {
        String state = data.optString("state"), number = data.optString("check_number");
        if (state.equals("linked")) {
            // Opening the app behind Telegram would keep it working unseen. Coming back asks again.
            if (!visible) return;
            forget();
            linked.accept(data.optString("suffix"));
            return;
        }
        if (checkFailed) ui.tell(notice,"",Tone.OUT);
        checkFailed = false;
        int seconds = data.optInt("expires_in");
        String fresh = data.optString("code");
        String command = PairText.command(state,fresh,code,number.equals(check));
        Step next = PairText.step(state,number,seconds,!command.isEmpty());
        // A strange answer leaves the page, and the command on it, as they were.
        if (next == null) { failed(method,500,asked); return; }
        if (next == Step.START) {
            Step before = step;
            next = PairText.gone(before,deadline-now());
            forget();
            if (method.equals("DELETE")) { draw(Step.START); ui.tell(notice,"Đã hủy lệnh.",Tone.OUT); }
            else if (next != before) {
                draw(next);
                if (next == Step.START && PairText.waiting(before))
                    ui.tell(notice,"Yêu cầu trước đã bị hủy. Bấm Liên kết Telegram để lấy lệnh mới.",Tone.OUT);
            }
            return;
        }
        if (next == Step.EXPIRED) { forget(); draw(next); return; }
        boolean redraw = PairText.redraw(step,next,check,number,!fresh.isEmpty());
        if (!command.equals(code)) copied = false;
        code = command;
        check = number;
        deadline = now()+seconds*1000L;
        if (redraw) draw(next);
        else {
            count();
            if (asked) ui.tell(notice,next == Step.CONFIRM ? "Bot vẫn đang chờ bạn bấm Xác nhận liên kết."
                    : "Bot chưa nhận được lệnh. Hãy gửi lệnh rồi kiểm tra lại.",Tone.WAIT);
        }
    }

    // ---- Page

    private void page(Step next, String heading, String subtitle) {
        if (next != step) ui.scroll.scrollTo(0,0);
        step = next;
        checkFailed = false;
        if (timer != null) timer.cancel();
        timer = null;
        ui.pinned.removeAllViews();
        ui.footer.removeAllViews();
        ui.body.removeAllViews();
        card = AuthPanel.hero(ui,heading,subtitle);
        clock = null;
    }

    private void stopped(String title, String text, boolean retry) {
        forget();
        page(Step.STOPPED,"CashBack Affiliate","Mua sắm Shopee, nhận tiền hoàn");
        title(title);
        ui.margin(ui.text(card,text,15,INK,false),0,0,14);
        notice = ui.notice(card);
        if (retry) act("Thử lại",true,"GET","Đang thử lại…");
        account(false);
    }

    private void draw(Step next) {
        if (next == Step.OPENING) {
            page(next,"CashBack Affiliate","Mua sắm Shopee, nhận tiền hoàn");
            ui.working(card,"Đang mở tài khoản…");
            return;
        }
        page(next,"Liên kết Telegram","Chỉ còn một bước");
        switch (next) {
            case START -> {
                title("Dùng chung với bot Telegram");
                ui.text(card,"Link, đơn hàng và tiền hoàn sẽ giống nhau trong ứng dụng và bot Hoàn phí Đại Ca Kỳ.",15,INK,false);
                step(1,"Lấy lệnh liên kết ở đây",16);
                step(2,"Gửi lệnh trong chat riêng với bot",10);
                step(3,"So số đối chiếu rồi xác nhận trong bot",10);
                space();
                act("Liên kết Telegram",true,"POST","Đang tạo lệnh…");
            }
            case CODE -> {
                step(1,"Gửi lệnh này trong chat riêng với bot Hoàn phí Đại Ca Kỳ. Dùng bot lần đầu thì gửi /\u2060start trước.",0);
                command();
                TextView said = ui.notice(card);
                Runnable telegram = server.telegram();
                if (copied && telegram != null) {
                    ui.primary(card,"Mở Telegram",telegram);
                    ui.margin(ui.action(card,"Sao chép lại",0,GREEN,this::copy),0,4,0);
                } else ui.primary(card,copied ? "Sao chép lại" : "Sao chép lệnh",this::copy);
                step(2,"Chỉ bấm Xác nhận liên kết khi bot hiện đúng số này.",18);
                number();
                notice();
                follow();
                if (copied) ui.tell(said,"Đã sao chép. Mở chat riêng với bot rồi dán lệnh.",Tone.OUT);
            }
            case CONFIRM -> {
                title("Bot đang chờ bạn xác nhận");
                ui.text(card,"Nếu bot hiện đúng số này, bấm Xác nhận liên kết trong bot. Nếu khác, bấm Hủy.",15,INK,false);
                number();
                clock();
                notice();
                Runnable telegram = server.telegram();
                if (telegram != null) ui.primary(card,"Mở Telegram",telegram);
                follow();
            }
            case LOST -> {
                title("Lệnh cũ không còn hiện được");
                ui.text(card,"Bạn đã gửi lệnh cho bot thì so số bên dưới rồi xác nhận trong bot. Chưa gửi thì tạo lệnh mới.",15,INK,false);
                number();
                clock();
                notice();
                act("Tạo lệnh mới",true,"POST","Đang tạo lệnh…");
                follow();
            }
            default -> {
                title("Lệnh đã hết hạn");
                ui.text(card,"Mỗi lệnh chỉ dùng được trong 5 phút. Hãy tạo lệnh mới rồi gửi cho bot.",15,INK,false);
                space();
                act("Tạo lệnh mới",true,"POST","Đang tạo lệnh…");
            }
        }
        account(next == Step.START);
        if (PairText.waiting(next)) count();
    }

    private void title(String text) {
        TextView title = ui.text(card,text,19,INK,true);
        title.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ui.margin(title,0,0,6);
    }

    private void step(int number, String text, int top) {
        LinearLayout row = ui.row(card);
        row.setGravity(Gravity.TOP);
        ui.margin(row,0,top,0);
        TextView badge = ui.text(row,String.valueOf(number),14,INK,true);
        badge.setGravity(Gravity.CENTER);
        badge.setBackground(ui.shape(LIGHT,14));
        badge.setMinWidth(ui.dp(28));
        badge.setMinHeight(ui.dp(28));
        TextView words = ui.text(row,text,15,INK,false);
        ui.flex(words);
        words.setPadding(ui.dp(10),ui.dp(3),0,0);
    }

    private LinearLayout box() {
        LinearLayout box = ui.column(card);
        box.setBackground(ui.shape(LIGHT,16));
        ui.pad(box,12,12);
        ui.margin(box,0,12,12);
        return box;
    }

    private void command() {
        LinearLayout box = box();
        TextView text = ui.text(box,"/pair "+code,18,INK,true);
        text.setGravity(Gravity.CENTER);
        clock = ui.text(box,"",13,SOFT,false);
        clock.setGravity(Gravity.CENTER);
        ui.margin(clock,0,4,0);
    }

    private void number() {
        LinearLayout box = box();
        TextView label = ui.text(box,"Số đối chiếu",13,SOFT,false);
        label.setGravity(Gravity.CENTER);
        TextView digits = ui.text(box,PairText.check(check),30,INK,true);
        digits.setLetterSpacing(.08f);
        digits.setGravity(Gravity.CENTER);
        // Read digit by digit, as the bot shows them.
        digits.setContentDescription(String.join(" ",check.split("")));
    }

    private void clock() {
        clock = ui.text(card,"",13,SOFT,false);
        clock.setGravity(Gravity.CENTER);
        ui.margin(clock,0,0,12);
    }

    private void notice() { notice = ui.notice(card); }

    private void space() {
        ui.margin(ui.add(card,new View(ui.a),1,1),0,0,15);
        notice();
    }

    private void act(String label, boolean main, String method, String doing) {
        BusyButton[] self = new BusyButton[1];
        self[0] = new BusyButton(ui,card,label,0,main,() -> ask(method,self[0],doing));
        if (!main) ui.margin(self[0].view,0,10,0);
    }

    /** What can be done while the bot is waited for. */
    private void follow() {
        act("Kiểm tra liên kết",false,"GET","Đang kiểm tra…");
        BusyButton[] cancel = new BusyButton[1];
        cancel[0] = new BusyButton(ui,card,"Hủy lệnh này",0,false,() -> ask("DELETE",cancel[0],"Đang hủy…"));
        cancel[0].quiet(ui);
        ui.margin(cancel[0].view,0,4,0);
    }

    private void account(boolean mayDiffer) {
        LinearLayout other = ui.card(14);
        LinearLayout row = ui.row(other);
        ImageView icon = ui.icon(row,R.drawable.ic_user,44,GREEN);
        icon.setBackground(ui.shape(LIGHT,14));
        ui.pad(icon,10,10);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.margin(words,10,0,0);
        ui.text(words,name,16,INK,true);
        if (!email.isEmpty()) ui.text(words,email,14,SOFT,false);
        if (mayDiffer) ui.margin(ui.text(other,"Từng liên kết bằng tài khoản khác? Đăng xuất rồi đăng nhập lại bằng tài khoản đó.",14,SOFT,false),0,12,0);
        ui.margin(ui.action(other,"Đăng xuất",LIGHT,GREEN,signOut),0,12,0);
    }

    private void count() {
        if (timer != null) timer.cancel();
        timer = new CountDownTimer(Math.max(0,deadline-now()),1000) {
            private int ticks;
            @Override public void onTick(long remaining) {
                if (clock != null) clock.setText(PairText.clock(remaining));
                if (++ticks % LOOK == 0 && visible) ask("GET",null,"");
            }
            @Override public void onFinish() {
                forget();
                draw(Step.EXPIRED);
                // It may have been confirmed in the last second.
                if (visible) ask("GET",null,"");
            }
        }.start();
    }

    private void copy() {
        if (acting || code.isEmpty() || now() >= deadline) return;
        server.copy("/pair "+code);
        copied = true;
        draw(Step.CODE);
    }
}
