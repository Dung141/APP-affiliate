package vn.daicaky.hoanphi;

import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import java.util.List;
import java.util.function.Predicate;
import org.json.JSONException;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.Ui.*;

/** Hồ sơ > Thành tích: the customer's own month and the ranking everyone can see. */
final class AchievementPanel {
    interface Sender { void send(LinkHome.PrivatePanel panel, JSONObject body); }

    private static final String[] PERIODS = {"current","previous"};
    private final Ui ui;
    private final Runnable back, toggle, create, changed;
    private final Predicate<String> openOrder;
    /** The order being opened from this page. */
    private String opening = "";
    private final Sender sender;
    private final Slot[] slots = {new Slot(0), new Slot(1)};
    private int section, period;
    private boolean sample;

    /** Each month loads on its own, so a late reply cannot replace the month on screen. */
    final class Slot implements LinkHome.PrivatePanel {
        private final int index;
        private Board board;
        private boolean loading;
        private String warning = "";

        private Slot(int index) { this.index = index; }

        private void load() {
            if (loading) return;
            loading = true;
            warning = "";
            try { sender.send(this,new JSONObject().put("period",PERIODS[index])); }
            catch (JSONException impossible) { throw new IllegalStateException(impossible); }
        }

        @Override public void receive(JSONObject result) {
            loading = false;
            try {
                Board next = Board.from(result);
                if (!next.period().equals(PERIODS[index])) throw new IllegalArgumentException();
                // A new month moves the cached one, so the other slot is no longer what its label says.
                if (board != null && !board.month().equals(next.month())) slots[1-index].board = null;
                board = next;
            } catch (IllegalArgumentException invalid) {
                failure(503);
                return;
            }
            changed.run();
        }

        @Override public void failure(int status) {
            loading = false;
            warning = ServerText.failure(status);
            changed.run();
        }
    }

    AchievementPanel(Ui ui, Runnable back, Runnable toggle, Runnable create, Runnable changed, Sender sender,
                     Predicate<String> openOrder) {
        this.openOrder = openOrder;
        this.ui = ui;
        this.back = back;
        this.toggle = toggle;
        this.create = create;
        this.changed = changed;
        this.sender = sender;
    }

    boolean owns(LinkHome.PrivatePanel panel) { return panel == slots[0] || panel == slots[1]; }

    /** The order is here, or it will not come. */
    void opened() { opening = ""; }

    void open() {
        // Last month may have been closed since it was shown.
        slots[1].board = null;
        section = period = 0;
        sample = false;
    }

    void clear() {
        for (Slot slot : slots) {
            slot.board = null;
            slot.loading = false;
            slot.warning = "";
        }
        opened();
        open();
    }

    /** Hồ sơ needs only the current month. */
    void loadSummary() { slots[0].load(); }

    void load() { slots[period].load(); }

    String summary(boolean hidden) {
        Board board = slots[0].board;
        return board == null ? "Tiền hoàn trong tháng và bảng xếp hạng" : board.summary(hidden);
    }

    void render(boolean hidden) {
        Slot slot = slots[period];
        LinearLayout head = (LinearLayout)ui.header("Thành tích",back).getParent();
        ui.iconButton(head,R.drawable.ic_help,"Cách xếp hạng",WHITE,GREEN,this::rules);

        LinearLayout sections = ui.row(ui.body);
        ui.margin(sections,14,2,0);
        ui.pad(sections,5,5);
        sections.setBackground(ui.shape(WHITE,28));
        choice(sections,"Của tôi",section == 0,LEAF,ON_LEAF,() -> section = 0);
        choice(sections,"Xếp hạng",section == 1,LEAF,ON_LEAF,() -> section = 1);
        boolean demo = BuildConfig.DEBUG && sample && section == 1 && slot.board != null;
        if (demo) {
            TextView label = ui.text(ui.body,"Dữ liệu thử · 10 người mẫu, không phải khách thật",13,GOLD,true);
            label.setGravity(Gravity.CENTER);
            label.setBackground(ui.shape(CREAM,14));
            ui.pad(label,10,10);
            ui.margin(label,14,10,0);
        }
        LinearLayout months = ui.row(ui.body);
        ui.margin(months,14,8,0);
        month(months,"Tháng này",0);
        month(months,"Tháng trước",1);

        if (!slot.warning.isEmpty()) {
            ListState.problem(ui,ui.body,slot.warning,slot.loading,() -> { slot.load(); changed.run(); });
        }
        if (slot.board == null) {
            if (slot.loading) Skeleton.board(ui,ui.body,section == 1);
            return;
        }
        if (section == 0) mine(slot.board,hidden);
        else ranking(demo ? Board.sample(slot.board) : slot.board,hidden);
        if (section == 1 && BuildConfig.DEBUG)
            ui.margin(ui.action(ui.body,sample ? "Xem bảng thật" : "Xem thử với 10 người mẫu",0,SOFT,() -> {
                sample = !sample;
                changed.run();
            }),14,4,0);
    }

    private void choice(LinearLayout parent, String label, boolean active, int fill, int text, Runnable select) {
        TextView chip = ui.action(parent,label,active ? fill : 0,active ? text : SOFT,() -> {
            select.run();
            changed.run();
        });
        ui.flex(chip);
        chip.setSelected(active);
    }

    private void month(LinearLayout parent, String label, int index) {
        TextView chip = ui.action(parent,label,period == index ? MINT : 0,period == index ? GREEN : SOFT,() -> {
            if (period == index) return;
            period = index;
            slots[index].load();
            changed.run();
        });
        chip.setTextSize(14);
        ui.pad(chip,16,8);
        chip.setSelected(period == index);
    }

    private TextView amount(LinearLayout parent, long value, int size, Tone tone, boolean hidden) {
        TextView text = ui.text(parent,OrderText.amount(value,hidden),size,tone.amount(hidden),true);
        text.setFontFeatureSettings("tnum");
        text.setMaxLines(1);
        return text;
    }

    private void mine(Board board, boolean hidden) {
        Board.Mine mine = board.mine();
        LinearLayout card = ui.card(8);
        LinearLayout top = ui.row(card);
        ui.flex(ui.text(top,"Tiền hoàn đã vào ví",14,SOFT,false));
        ui.iconButton(top,hidden ? R.drawable.ic_hide : R.drawable.ic_eye,
                hidden ? "Hiện số tiền" : "Ẩn số tiền",0,SOFT,toggle);
        amount(card,mine.credited(),32,mine.orders() == 0 ? Tone.OUT : Tone.CREDIT,hidden);
        String detail = mine.orders() == 0 ? (board.period().equals("current") ? "Đơn được duyệt sẽ hiện ở đây."
                : "Không có đơn nào vào ví trong tháng này.") : "Từ " + mine.orders() + " đơn";
        if (mine.previous() != null && mine.previous() > 0)
            detail += (mine.orders() == 0 ? "\n" : " · ") + "Tháng trước " + OrderText.amount(mine.previous(),hidden);
        ui.text(card,detail,13,SOFT,false);
        if (mine.waiting() != null) {
            ui.divider(card);
            LinearLayout two = ui.row(card);
            LinearLayout wait = ui.column(two), cancelled = ui.column(two);
            ui.flex(wait);
            ui.flex(cancelled);
            ui.text(wait,"Đang chờ",13,SOFT,false);
            amount(wait,mine.waiting().amount(),17,Tone.waiting(mine.waiting().amount()),hidden);
            ui.text(wait,mine.waiting().orders() + " đơn",13,SOFT,false);
            ui.text(cancelled,"Đã hủy tháng này",13,SOFT,false);
            ui.text(cancelled,mine.waiting().cancelled() + " đơn",17,SOFT,true);
            ui.text(cancelled,"Không tính hoàn",13,SOFT,false);
        }
        if (mine.orders() == 0) {
            if (board.period().equals("current")) {
                LinearLayout start = ui.card(13);
                ui.text(start,"Bắt đầu từ một link",15,INK,true);
                ui.text(start,"Dán link Shopee ở Trang chủ rồi mua qua link hoàn tiền.",13,SOFT,false);
                ui.margin(ui.primary(start,"Về Trang chủ dán link",create),0,14,0);
            }
        } else {
            LinearLayout list = ui.card(13);
            ui.pad(list,16,12);
            ui.text(list,"Đơn đã tính",15,INK,true);
            for (int i=0; i<mine.items().size(); i++) {
                Board.Item item = mine.items().get(i);
                if (i > 0) ui.add(list,new View(ui.a),-1,1).setBackgroundColor(ui.bg(LINE));
                LinearLayout row = ui.row(list);
                row.setMinimumHeight(ui.dp(54));
                ui.pad(row,0,6);
                LinearLayout words = ui.column(row);
                ui.flex(words);
                TextView name = ui.text(words,item.name(),15,INK,false);
                name.setMaxLines(1);
                name.setEllipsize(TextUtils.TruncateAt.END);
                ui.text(words,item.detail(),13,SOFT,false);
                TextView value = ui.text(row,(hidden ? "" : "+") + OrderText.amount(item.amount(),hidden),15,
                        Tone.CREDIT.amount(hidden),true);
                value.setFontFeatureSettings("tnum");
                ui.margin(value,8,0,0);
                if (!item.opens()) continue;
                String event = Long.toString(item.event());
                if (event.equals(opening)) {
                    ProgressBar wheel = ui.add(row,new ProgressBar(ui.a),20,20);
                    wheel.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(ui.fg(MONEY)));
                    row.setContentDescription("Đang mở đơn " + item.name());
                    row.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
                } else ui.margin(ui.icon(row,R.drawable.ic_next,16,SOFT),2,0,0);
                ui.click(row,() -> {
                    opening = event;
                    if (!openOrder.test(event)) opened();
                });
                row.setEnabled(opening.isEmpty());
            }
            int more = mine.orders() - mine.items().size();
            if (more > 0) ui.note(list,"Và " + more + " đơn khác. Xem đủ trong Ví.");
            String saving = mine.saving();
            if (saving != null) {
                LinearLayout save = ui.row(ui.card(13));
                LinearLayout words = ui.column(save);
                ui.flex(words);
                ui.text(words,"Tiết kiệm",15,INK,true);
                ui.text(words,"Trên " + OrderText.amount(mine.spent(),hidden) + " của " + mine.orders()
                        + " đơn đã vào ví",13,SOFT,false);
                ui.text(save,hidden ? "••••••" : saving,21,Tone.CREDIT.amount(hidden),true);
            }
        }
        ui.note(ui.body,"Tính theo ngày tiền vào ví, không gồm tiền thưởng.");
    }

    private void ranking(Board board, boolean hidden) {
        List<Board.Row> rows = board.rows();
        if (rows.isEmpty()) {
            LinearLayout empty = ui.card(8);
            empty.setGravity(Gravity.CENTER_HORIZONTAL);
            ui.pad(empty,18,24);
            ImageView cup = ui.icon(empty,R.drawable.ic_cup,60,GOLD);
            cup.setBackground(ui.shape(CREAM,20));
            ui.pad(cup,16,16);
            TextView none = ui.text(empty,"Chưa có ai lên bảng",20,INK,true);
            none.setGravity(Gravity.CENTER);
            ui.margin(none,0,12,0);
            boolean current = board.period().equals("current");
            ui.note(empty,current ? "Đơn đầu tiên có tiền vào ví trong tháng sẽ mở bảng."
                    : "Tháng trước không có đơn nào vào ví.");
            if (current) ui.primary(empty,"Tạo link hoàn tiền",create);
            return;
        }
        if (board.excluded()) {
            ui.note(ui.body,"Tài khoản quản trị xem được bảng nhưng không xếp hạng.");
        } else {
            LinearLayout own = ui.card(8);
            own.setBackground(ui.shape(MINT,22));
            ui.pad(own,16,12);
            LinearLayout line = ui.row(own);
            Board.Row me = board.me();
            if (me != null) {
                avatar(line,me.name(),40,WHITE,GREEN);
                LinearLayout words = ui.column(line);
                ui.flex(words);
                ui.margin(words,11,0,0);
                ui.text(words,board.rank(),16,INK,true);
                ui.text(words,board.hint(hidden),13,INK,false);
                ui.text(words,"Biệt danh: " + me.name(),13,SOFT,false);
                amount(line,me.amount(),15,Tone.CREDIT,hidden);
            } else ui.flex(ui.text(line,board.period().equals("current")
                    ? "Tháng này bạn chưa có đơn nào vào ví. Có đơn đầu tiên là lên bảng."
                    : "Bạn không có đơn nào vào ví trong tháng này.",14,INK,false));
        }
        LinearLayout podium = ui.row(ui.card(13));
        podium.setGravity(Gravity.BOTTOM);
        int[] order = rows.size() == 1 ? new int[]{0} : rows.size() == 2 ? new int[]{1,0} : new int[]{1,0,2};
        for (int index : order) winner(podium,rows.get(index),index == 0,board.closed() > 0,hidden);
        if (rows.size() > 3) {
            LinearLayout list = ui.card(13);
            ui.pad(list,0,4);
            for (int i=3; i<rows.size(); i++) {
                if (i > 3) ui.add(list,new View(ui.a),-1,1).setBackgroundColor(ui.bg(LINE));
                runner(list,rows.get(i),board.closed() > 0,hidden);
            }
        }
        ui.note(ui.body,board.footer());
    }

    private TextView avatar(LinearLayout parent, String name, int size, int fill, int text) {
        TextView circle = ui.add(parent,new TextView(ui.a),size,size);
        circle.setText(LinkText.initial(name));
        circle.setTextSize(size * .4f);
        circle.setTextColor(ui.fg(text));
        circle.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        circle.setGravity(Gravity.CENTER);
        circle.setBackground(ui.shape(fill,size/2));
        circle.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return circle;
    }

    private void winner(LinearLayout podium, Board.Row row, boolean first, boolean credited, boolean hidden) {
        LinearLayout box = ui.column(podium);
        ui.flex(box);
        ui.pad(box,2,0);
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        avatar(box,row.name(),first ? 74 : 58,first ? CREAM : MINT,first ? GOLD : GREEN);
        centred(box,"Hạng " + row.place(),13,first ? GOLD : SOFT,true);
        centred(box,row.name(),15,INK,true);
        TextView money = amount(box,row.amount(),15,Tone.CREDIT,hidden);
        money.setGravity(Gravity.CENTER);
        money.setAutoSizeTextTypeUniformWithConfiguration(10,15,1,android.util.TypedValue.COMPLEX_UNIT_SP);
        centred(box,row.orders() + " đơn" + (row.me() ? " · bạn" : ""),13,SOFT,false);
        if (row.prize() > 0) ui.margin(prize(box,row,"\n",credited,hidden),2,6,0);
    }

    private TextView centred(LinearLayout parent, String value, int size, int color, boolean bold) {
        TextView text = ui.text(parent,value,size,color,bold);
        text.setGravity(Gravity.CENTER);
        return text;
    }

    /** Provisional prizes use the waiting colour. Green means the money is already in the wallet. */
    private TextView prize(LinearLayout parent, Board.Row row, String gap, boolean credited, boolean hidden) {
        Tone tone = hidden ? Tone.OUT : credited ? Tone.CREDIT : Tone.WAIT;
        TextView pill = ui.text(parent,row.prizeLabel() + gap + (hidden ? "" : "+")
                + OrderText.amount(row.prize(),hidden),12,tone.text,true);
        pill.setGravity(Gravity.CENTER);
        pill.setBackground(ui.shape(tone.surface,12));
        ui.pad(pill,6,5);
        return pill;
    }

    private void runner(LinearLayout list, Board.Row row, boolean credited, boolean hidden) {
        LinearLayout line = ui.row(list);
        ui.pad(line,14,8);
        if (row.me()) line.setBackgroundColor(ui.bg(MINT));
        TextView place = ui.text(line,Integer.toString(row.place()),15,SOFT,true);
        place.setMinWidth(ui.dp(24));
        place.setGravity(Gravity.CENTER);
        avatar(line,row.name(),36,row.me() ? WHITE : MINT,GREEN);
        LinearLayout words = ui.column(line);
        ui.flex(words);
        ui.margin(words,11,0,0);
        ui.text(words,row.name(),15,INK,true);
        ui.text(words,row.orders() + " đơn" + (row.me() ? " · bạn" : ""),13,SOFT,false);
        // Several customers can share third place, so a prize is possible outside the podium.
        if (row.prize() > 0) prize(words,row," ",credited,hidden).getLayoutParams().width = -2;
        amount(line,row.amount(),15,Tone.CREDIT,hidden);
    }

    private void rules() {
        LinearLayout sheet = ui.sheet("Cách xếp hạng");
        rule(sheet,R.drawable.ic_wallet,"Xếp theo tiền hoàn","Tính tổng tiền hoàn vào ví trong tháng. Đơn đang chờ, đã hủy hoặc tạm giữ không được tính. Bằng tiền thì cùng hạng.");
        rule(sheet,R.drawable.ic_gift,"Thưởng cho ba hạng đầu","Tính trên tiền hoàn của chính bạn trong tháng.");
        LinearLayout table = ui.column(sheet);
        table.setBackground(ui.shape(LIGHT,16));
        ui.pad(table,14,5);
        ui.margin(table,0,10,0);
        for (int i=0; i<Board.RATES.length; i++) ui.pair(table,"Hạng " + (i+1),ShopeeLink.percent(Board.RATES[i]),INK);
        // Made-up figures, so they stay readable while the customer hides their own money.
        ui.margin(ui.text(sheet,"Ví dụ hạng 1 có 58.100 đ tiền hoàn thì được thưởng 5.810 đ. Khách có tỷ lệ hoàn trên 90% có thể nhận mức thấp hơn.",
                14,SOFT,false),0,8,0);
        rule(sheet,R.drawable.ic_support_clock,"Nhận thưởng từ ngày 5","Bảng chốt vào cuối tháng, đối soát rồi cộng thưởng vào ví từ ngày 5 tháng sau.");
        rule(sheet,R.drawable.ic_user,"Ai thấy bạn trên bảng?","Có tiền hoàn trong tháng là tự động lên bảng. Mọi người dùng app thấy biệt danh, số tiền và số đơn, không thấy tên thật.");
        ui.margin(ui.primary(sheet,"Đã hiểu",ui::close),0,20,0);
    }

    private void rule(LinearLayout sheet, int icon, String title, String text) {
        LinearLayout row = ui.row(sheet);
        row.setGravity(Gravity.TOP);
        ui.margin(row,0,16,0);
        ui.icon(row,icon,20,GREEN);
        LinearLayout words = ui.column(row);
        ui.text(words,title,16,INK,true);
        ui.margin(ui.text(words,text,15,SOFT,false),0,3,0);
        ui.flex(words);
        ui.margin(words,10,0,0);
    }
}
