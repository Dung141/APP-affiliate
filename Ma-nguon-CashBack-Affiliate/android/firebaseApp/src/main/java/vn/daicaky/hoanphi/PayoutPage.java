package vn.daicaky.hoanphi;

import android.app.Dialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.util.HashMap;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;
import static android.view.ViewGroup.LayoutParams.*;
import static vn.daicaky.hoanphi.Ui.*;

/** Full screen detail of one withdrawal. */
final class PayoutPage {
    /** A missing action hides its button. dismissed runs only when the customer leaves the page. */
    record Actions(Runnable reload, Runnable cancel, Runnable report, Runnable support, Runnable wallet, Runnable dismissed) {}
    interface Send { void send(String why, String note); }

    private final Ui ui;
    private final Dialog dialog;
    private final FrameLayout frame;
    private final LinearLayout root;
    private PayoutReport form;
    /** The question before cancelling, laid over the detail. */
    private View question;
    private Actions actions;
    private JSONObject row;
    private boolean concealed, loading;
    private ImageView reload;
    private LinearLayout footer;

    PayoutPage(Ui ui, JSONObject row, boolean hidden, Actions actions) {
        this.ui = ui;
        ui.close();
        dialog = new Dialog(ui.a,ui.dark() ? R.style.DarkGuideTheme : R.style.GuideTheme) {
            // Back closes the open form first and keeps the detail.
            @Override public void cancel() {
                if (question != null) dropQuestion();
                else if (form == null) super.cancel();
                else closeForm();
            }
        };
        ui.dialog = dialog;
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        root = new LinearLayout(ui.a);
        root.setOrientation(LinearLayout.VERTICAL);
        frame = new FrameLayout(ui.a);
        frame.setBackgroundColor(ui.bg(PAPER));
        frame.addView(root,MATCH_PARENT,MATCH_PARENT);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            frame.setOnApplyWindowInsetsListener((v,insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(bars.left,bars.top,bars.right,bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        dialog.setContentView(frame);
        dialog.setOnCancelListener(d -> { if (this.actions.dismissed() != null) this.actions.dismissed().run(); });
        dialog.setOnDismissListener(d -> { if (ui.dialog == dialog) ui.dialog = null; });
        Window window = dialog.getWindow();
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        window.setWindowAnimations(R.style.OrderSheetMotion);
        window.setLayout(MATCH_PARENT,MATCH_PARENT);
        show(row,hidden,actions);
        dialog.show();
    }

    boolean showing() { return ui.dialog == dialog && dialog.isShowing(); }
    boolean writing() { return showing() && form != null && form.writing(); }
    private String state() { return PayoutView.shown(row.optString("state"),row.optLong("refunded")); }

    private void run(Runnable action) {
        ui.close();
        action.run();
    }

    private void load() {
        // The reply draws this page again, so nothing may be started on it until then.
        loading = true;
        reload.setEnabled(false);
        reload.setAlpha(.4f);
        for (int i=0; i<footer.getChildCount(); i++) footer.getChildAt(i).setEnabled(false);
        footer.setAlpha(.45f);
        actions.reload().run();
    }

    void show(JSONObject row, boolean hidden, Actions actions) {
        this.row = row;
        this.actions = actions;
        concealed = hidden;
        loading = false;
        removeForm();
        dropQuestion();
        root.removeAllViews();
        PayoutView view = new PayoutView(state(),row.optLong("created"),row.optLong("updated"),events(row));
        String name = "Lệnh rút L"+row.optLong("id");
        dialog.setTitle(name);

        LinearLayout bar = ui.row(root);
        ui.pad(bar,14,12);
        ui.iconButton(bar,R.drawable.ic_back,"Quay lại",WHITE,GREEN,dialog::cancel);
        TextView title = ui.text(bar,name,21,INK,true);
        ui.flex(title);
        ui.margin(title,10,0,0);
        reload = ui.iconButton(bar,R.drawable.ic_refresh,"Tải lại lệnh rút",WHITE,GREEN,this::load);
        if (actions.reload() == null) reload.setVisibility(View.INVISIBLE);

        ScrollView scroll = ui.add(root,new ScrollView(ui.a),MATCH_PARENT,0);
        ((LinearLayout.LayoutParams)scroll.getLayoutParams()).weight = 1;
        scroll.setVerticalScrollBarEnabled(false);
        LinearLayout body = new LinearLayout(ui.a);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(0,0,0,ui.dp(16));
        scroll.addView(body,MATCH_PARENT,WRAP_CONTENT);

        String amount = OrderText.amount(row.optLong("amount"),hidden);
        head(body,view,amount);
        place(body,view);
        JSONObject report = row.optJSONObject("case");
        if (report != null) report(body,report);
        journey(body,view,amount,hidden);
        LinearLayout facts = ui.card(body,12);
        ui.pad(facts,16,4);
        fact(facts,"Mã lệnh","L"+row.optLong("id"),true);
        View line = ui.add(facts,new View(ui.a),MATCH_PARENT,1);
        line.setBackgroundColor(ui.bg(LINE));
        fact(facts,"Phí rút","0 đ",false);
        String reference = state().equals("paid") ? text(row,"reference") : "";
        if (!reference.isEmpty()) reference(body,reference);
        footer(view,reference);
    }

    private static String text(JSONObject row, String key) { return row.isNull(key) ? "" : row.optString(key).trim(); }

    private static Map<String,Long> events(JSONObject row) {
        Map<String,Long> times = new HashMap<>();
        JSONArray rows = row.optJSONArray("events");
        for (int i=0; rows != null && i<rows.length(); i++) {
            JSONObject step = rows.optJSONObject(i);
            if (step != null && step.optLong("happened") > 0) times.put(step.optString("state"),step.optLong("happened"));
        }
        if (row.optLong("refunded") > 0) times.put("refunded",row.optLong("refunded"));
        return times;
    }

    static int icon(String state) {
        return switch (state) {
            case "processing" -> R.drawable.ic_settings;
            case "transferring" -> R.drawable.ic_send;
            case "uncertain" -> R.drawable.ic_search;
            case "paid" -> R.drawable.ic_check;
            case "cancelled", "refunded" -> R.drawable.ic_money_back;
            case "declined" -> R.drawable.ic_clear;
            default -> R.drawable.ic_support_clock;
        };
    }

    /** Only the finished transfer gets the bright green, so its icon differs from the grey label. */
    static Tone tone(String state) { return state.equals("paid") ? Tone.PRIMARY : Tone.payout(state); }

    private ImageView round(LinearLayout parent, int icon, int size, Tone tone) {
        ImageView image = ui.icon(parent,icon,size,tone.text);
        image.setBackground(ui.shape(tone.surface,size/2));
        ui.pad(image,size/4,size/4);
        return image;
    }

    /** The bank's short name, or a bank icon. The size ignores the font scale so it always fits. */
    static View bank(Ui ui, String bank, int size, boolean active) {
        String mark = PayoutView.mark(bank);
        if (mark.isEmpty()) {
            ImageView image = new ImageView(ui.a);
            image.setImageResource(R.drawable.ic_bank);
            image.setColorFilter(ui.fg(active ? GREEN : SOFT));
            image.setBackground(ui.shape(active ? MINT : LIGHT,size/3));
            ui.pad(image,size/4,size/4);
            return image;
        }
        TextView label = new TextView(ui.a);
        label.setText(mark);
        label.setTextSize(TypedValue.COMPLEX_UNIT_DIP,size*.3f);
        label.setTypeface(Typeface.DEFAULT_BOLD);
        label.setTextColor(ui.fg(active ? GREEN : SOFT));
        label.setGravity(Gravity.CENTER);
        label.setBackground(ui.shape(active ? MINT : LIGHT,size/3));
        label.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return label;
    }

    /** The bank with a small picture of the state, for a list of withdrawals. */
    static void mark(Ui ui, LinearLayout row, String bank, String state) {
        FrameLayout mark = ui.add(row,new FrameLayout(ui.a),50,50);
        mark.addView(bank(ui,bank,44,PayoutView.open(state) || state.equals("paid")),new FrameLayout.LayoutParams(ui.dp(44),ui.dp(44)));
        Tone tone = tone(state);
        ImageView badge = new ImageView(ui.a);
        badge.setImageResource(icon(state));
        badge.setColorFilter(ui.fg(tone.text));
        GradientDrawable circle = ui.shape(tone.surface,12);
        circle.setStroke(ui.dp(2),ui.bg(WHITE));
        badge.setBackground(circle);
        ui.pad(badge,6,6);
        mark.addView(badge,new FrameLayout.LayoutParams(ui.dp(24),ui.dp(24),Gravity.BOTTOM | Gravity.END));
    }

    /** Open the report form over the detail, so the customer still sees which withdrawal it is about. */
    void askReport(Send send) {
        if (loading || form != null || !row.optBoolean("can_report")) return;
        form = new PayoutReport(ui,frame,row,this::closeForm,send);
        root.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
    }

    /** Keep the form and what was typed, so sending can be tried again. */
    void reportFailed(String message) { if (form != null) form.failed(message); }

    private void closeForm() {
        if (form == null || form.sending()) return;
        removeForm();
    }

    private void removeForm() {
        if (form == null) return;
        form.remove();
        form = null;
        root.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
    }

    private void askCancel() {
        if (loading || question != null || form != null) return;
        FrameLayout shade = new FrameLayout(ui.a);
        LinearLayout body = PayoutReport.sheet(ui,shade,this::dropQuestion);
        TextView title = ui.text(body,"Hủy lệnh rút L"+row.optLong("id")+"?",20,INK,true);
        if (android.os.Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        ui.margin(ui.text(body,"Ví sẽ ngừng giữ "+OrderText.amount(row.optLong("amount"),concealed)
                +" và tính lại số dư. Lệnh đã hủy không mở lại được, nhưng bạn có thể tạo lệnh mới.",15,INK,false),0,8,16);
        ui.action(body,"Hủy lệnh rút",ERROR,WHITE,actions.cancel());
        ui.margin(ui.action(body,"Giữ lệnh",LIGHT,GREEN,this::dropQuestion),0,9,0);
        frame.addView(shade,MATCH_PARENT,MATCH_PARENT);
        question = shade;
        root.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        title.sendAccessibilityEvent(android.view.accessibility.AccessibilityEvent.TYPE_VIEW_FOCUSED);
    }

    private void dropQuestion() {
        if (question == null) return;
        frame.removeView(question);
        question = null;
        root.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
    }

    private boolean canReport() { return actions.report() != null && row.optBoolean("can_report"); }

    private void report(LinearLayout body, JSONObject report) {
        java.util.ArrayList<PayoutCase.Step> events = new java.util.ArrayList<>();
        JSONArray rows = report.optJSONArray("events");
        for (int i=0; rows != null && i<rows.length(); i++) {
            JSONObject step = rows.optJSONObject(i);
            if (step != null) events.add(new PayoutCase.Step(step.optBoolean("refund") ? "refund" : step.optString("kind"),
                    step.optLong("happened")));
        }
        PayoutCase view = new PayoutCase(report.optString("state"),row.optLong("refunded") > 0,events);
        LinearLayout card = ui.card(body,12);
        LinearLayout title = ui.row(card);
        ui.margin(title,0,0,14);
        ui.flex(ui.text(title,"Báo chưa nhận tiền",16,INK,true));
        Tone tone = PayoutCase.tone(view.state,view.refunded);
        TextView tag = ui.text(title,PayoutCase.name(view.state,view.refunded),13,tone.text,true);
        tag.setBackground(ui.shape(tone.surface,12));
        ui.pad(tag,10,4);
        for (int i=0; i<view.done.size(); i++) {
            PayoutCase.Step step = view.done.get(i);
            LinearLayout line = step(card,ui.bg(LEAF),!view.open() && i == view.done.size()-1);
            round(line,R.drawable.ic_check,32,Tone.PRIMARY);
            plain(line,step.title(),INK,PayoutView.shortTime(step.when()));
        }
        if (view.open()) {
            LinearLayout line = step(card,0,true);
            round(line,R.drawable.ic_support_clock,32,tone);
            LinearLayout box = ui.column(line);
            ui.flex(box);
            ((LinearLayout.LayoutParams)box.getLayoutParams()).setMarginStart(ui.dp(12));
            ui.pad(box,14,12);
            box.setBackground(ui.shape(tone.surface,16));
            if (view.current != null) {
                ui.text(box,view.current.title(),16,tone.text,true);
                ui.text(box,PayoutView.shortTime(view.current.when()),13,INK,false);
            }
            ui.margin(ui.text(box,view.explanation(report.optLong("due")),14,INK,false),0,4,0);
            return;
        }
        LinearLayout reply = ui.column(card);
        ui.margin(reply,0,14,0);
        ui.pad(reply,14,12);
        reply.setBackground(ui.shape(LIGHT,16));
        ui.text(reply,"CashBack Affiliate trả lời",13,SOFT,true);
        TextView answer = ui.text(reply,report.optString("reply"),15,INK,false);
        ui.margin(answer,0,3,0);
        answer.setTextIsSelectable(true);
        if (canReport()) {
            TextView again = ui.action(card,"Vẫn chưa nhận được tiền",WHITE,GREEN,actions.report());
            ((GradientDrawable)again.getBackground()).setStroke(ui.dp(1),ui.bg(BORDER));
            ui.margin(again,0,12,0);
        }
    }

    private void head(LinearLayout body, PayoutView view, String amount) {
        LinearLayout head = ui.column(body);
        head.setGravity(Gravity.CENTER_HORIZONTAL);
        ui.pad(head,24,8);
        FrameLayout ring = ui.add(head,new FrameLayout(ui.a),148,148);
        JSONObject report = row.optJSONObject("case");
        // The transfer is recorded, but the customer says it never arrived. That must not look finished.
        boolean checking = report != null && PayoutCase.open(report.optString("state"));
        int color = checking ? ui.fg(Tone.WAIT.text) : view.returned() ? ui.fg(Tone.payout(view.state).text) : ui.bg(LEAF);
        ring.addView(new Ring(ui,view.parts,view.filled,color),MATCH_PARENT,MATCH_PARENT);
        Tone tone = checking ? Tone.WAIT : tone(view.state);
        ImageView icon = new ImageView(ui.a);
        icon.setImageResource(checking ? R.drawable.ic_search : icon(view.state));
        icon.setColorFilter(ui.fg(tone.text));
        icon.setBackground(ui.shape(tone.surface,52));
        ui.pad(icon,28,28);
        ring.addView(icon,new FrameLayout.LayoutParams(ui.dp(104),ui.dp(104),Gravity.CENTER));
        TextView status = ui.text(head,RecipientText.withdrawalState(view.state),21,INK,true);
        status.setGravity(Gravity.CENTER);
        ui.margin(status,0,14,2);
        TextView value = ui.text(head,amount,32,INK,true);
        value.setGravity(Gravity.CENTER);
        value.setFontFeatureSettings("tnum");
        if (!checking) return;
        TextView about = ui.text(head,"Đang kiểm tra vì bạn báo chưa nhận được",14,Tone.WAIT.text,true);
        about.setGravity(Gravity.CENTER);
        ui.margin(about,0,4,0);
    }

    private void place(LinearLayout body, PayoutView view) {
        boolean paid = view.state.equals("paid");
        String bank = row.optString("bank"), account = RecipientText.account(bank,row.optString("suffix"));
        LinearLayout card = ui.card(body,10);
        LinearLayout line = ui.row(card);
        if (paid) ui.add(line,bank(ui,bank,54,true),54,54);
        else {
            ImageView wallet = ui.icon(line,R.drawable.ic_wallet,54,GREEN);
            wallet.setBackground(ui.shape(MINT,18));
            ui.pad(wallet,14,14);
        }
        LinearLayout words = ui.column(line);
        ui.flex(words);
        ui.margin(words,12,0,0);
        ui.text(words,"Tiền của bạn",13,SOFT,false);
        ui.text(words,view.where,16,INK,true);
        ui.text(words,view.state.equals("refunded") ? "Khoản rút đã được cộng lại vào ví" : view.returned() ? "Khoản giữ đã được trả lại ví" : paid ? account : "Nhận về "+account,13,SOFT,false);
    }

    private void journey(LinearLayout body, PayoutView view, String amount, boolean hidden) {
        LinearLayout card = ui.card(body,12);
        ui.margin(ui.text(card,"Hành trình",16,INK,true),0,0,14);
        long request = row.optLong("created");
        for (int i=0; i<view.done.size(); i++) {
            PayoutView.Step step = view.done.get(i);
            LinearLayout line = step(card,ui.bg(LEAF),false);
            round(line,R.drawable.ic_check,32,Tone.PRIMARY);
            plain(line,step.title(),INK,i == 0 ? PayoutView.shortTime(step.when()) : PayoutView.time(step.when(),request));
        }
        Tone tone = tone(view.state);
        PayoutView.Step end = view.end();
        LinearLayout line = step(card,ui.bg(view.returned() ? LEAF : BORDER),end != null ? !view.returned() : view.next.isEmpty());
        round(line,icon(view.state),32,tone);
        LinearLayout box = ui.column(line);
        ui.flex(box);
        ((LinearLayout.LayoutParams)box.getLayoutParams()).setMarginStart(ui.dp(12));
        ui.pad(box,14,12);
        box.setBackground(ui.shape(view.state.equals("paid") ? MINT : tone.surface,16));
        if (end != null) {
            ui.text(box,end.title(),16,INK,true);
            ui.text(box,OrderText.timestamp(end.when()),14,INK,false);
            String reason = text(row,"reason");
            if (view.state.equals("refunded")) reason = "Khoản này thực tế chưa được chuyển.";
            else if (!reason.isEmpty()) reason = "Lý do: "+reason;
            if (!reason.isEmpty()) ui.margin(ui.text(box,reason,14,INK,false),0,4,0);
        } else {
            ui.text(box,RecipientText.withdrawalState(view.state),16,tone.text,true);
            ui.text(box,view.explanation,14,INK,false);
            if (view.state.equals("uncertain"))
                ui.margin(ui.text(box,"Từ "+OrderText.timestamp(row.optLong("updated")),13,INK,false),0,4,0);
        }
        for (int i=0; i<view.next.size(); i++) {
            LinearLayout later = step(card,ui.bg(BORDER),i == view.next.size()-1);
            View dot = ui.add(later,new View(ui.a),32,32);
            GradientDrawable outline = new GradientDrawable();
            outline.setShape(GradientDrawable.OVAL);
            outline.setStroke(ui.dp(2),ui.bg(BORDER));
            dot.setBackground(outline);
            plain(later,view.next.get(i),SOFT,"");
        }
        if (view.returned()) {
            LinearLayout back = step(card,0,true);
            round(back,R.drawable.ic_wallet,32,Tone.CREDIT);
            TextView value = plain(back,"Tiền đã trả về ví",INK,hidden ? amount : "+"+amount);
            value.setTextSize(15);
            value.setTextColor(ui.fg(Tone.CREDIT.amount(hidden)));
            value.setTypeface(Typeface.DEFAULT_BOLD);
        }
    }

    private LinearLayout step(LinearLayout card, int rail, boolean last) {
        LinearLayout line = ui.add(card,new Rail(ui,last ? 0 : rail),MATCH_PARENT,WRAP_CONTENT);
        line.setPadding(0,0,0,last ? 0 : ui.dp(16));
        return line;
    }

    private TextView plain(LinearLayout line, String title, int color, String side) {
        TextView label = ui.text(line,title,15,color,false);
        ui.flex(label);
        ui.margin(label,12,5,0);
        TextView value = ui.text(line,side,13,SOFT,false);
        ui.margin(value,0,6,0);
        return value;
    }

    private void copyIcon(TextView value) {
        android.graphics.drawable.Drawable icon = ui.a.getDrawable(R.drawable.ic_copy).mutate();
        icon.setTint(ui.fg(GREEN));
        icon.setBounds(0,0,ui.dp(18),ui.dp(18));
        value.setCompoundDrawablesRelative(null,null,icon,null);
        value.setCompoundDrawablePadding(ui.dp(8));
    }

    private void fact(LinearLayout card, String label, String content, boolean copy) {
        LinearLayout line = ui.row(card);
        line.setMinimumHeight(ui.dp(48));
        ui.flex(ui.text(line,label,14,SOFT,false));
        TextView value = ui.text(line,content,15,INK,true);
        if (!copy) return;
        copyIcon(value);
        line.setContentDescription(label+" "+content+". Chạm để sao chép");
        ui.click(line,() -> copy(label,content));
    }

    private void reference(LinearLayout body, String content) {
        LinearLayout card = ui.card(body,12);
        ui.text(card,"Mã giao dịch ngân hàng",13,SOFT,false);
        TextView value = ui.text(card,content,17,INK,true);
        copyIcon(value);
        card.setContentDescription("Mã giao dịch ngân hàng "+content+". Chạm để sao chép");
        ui.click(card,() -> copy("Mã giao dịch",content));
    }

    private void copy(String label, String content) {
        ui.a.getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText(label,content));
        // Android 13 and later show their own confirmation.
        if (android.os.Build.VERSION.SDK_INT < 33)
            Toast.makeText(ui.a,"Đã sao chép "+label.toLowerCase(java.util.Locale.ROOT),Toast.LENGTH_SHORT).show();
    }

    private void footer(PayoutView view, String reference) {
        LinearLayout bar = footer = ui.row(root);
        ui.pad(bar,14,10);
        boolean help = view.state.matches("uncertain|paid|declined") || view.explanation.isEmpty() && !view.returned();
        // A report already has its own card. Until then a transferred payout can be reported here.
        if (!row.isNull("case")) help = false;
        else if (view.state.equals("paid") && canReport()) {
            help = false;
            button(bar,"Chưa nhận được tiền",WHITE,GREEN,actions.report());
        }
        if (help && actions.support() != null) button(bar,"Cần hỗ trợ",WHITE,GREEN,() -> run(actions.support()));
        if (view.state.equals("pending") && actions.cancel() != null)
            button(bar,"Hủy lệnh rút",ROSE,ERROR,this::askCancel);
        else if (!reference.isEmpty())
            button(bar,"Sao chép mã",MINT,GREEN,() -> copy("Mã giao dịch",reference));
        else if (view.returned() || actions.reload() == null)
            button(bar,"Xem ví",LEAF,ON_LEAF,() -> run(actions.wallet()));
        // The top bar already reloads, so a payout with nothing else to do has no bottom bar.
        if (bar.getChildCount() == 0) root.removeView(bar);
    }

    private TextView button(LinearLayout bar, String label, int bg, int fg, Runnable action) {
        TextView button = ui.action(bar,label,bg,fg,action);
        button.setMinHeight(ui.dp(52));
        ui.flex(button);
        if (bar.getChildCount() > 1) ((LinearLayout.LayoutParams)button.getLayoutParams()).setMarginStart(ui.dp(9));
        if (bg == WHITE) ((GradientDrawable)button.getBackground()).setStroke(ui.dp(1),ui.bg(BORDER));
        return button;
    }

    /** One arc for each stage of the withdrawal. The status text carries the same meaning. */
    private static final class Ring extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final int parts, filled, color, rest;
        private final float stroke;

        Ring(Ui ui, int parts, int filled, int color) {
            super(ui.a);
            this.parts = parts;
            this.filled = filled;
            this.color = color;
            rest = ui.bg(BORDER);
            stroke = ui.dp(7);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeWidth(stroke);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        @Override protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float sweep = 360f/parts, gap = 15;
            for (int i=0; i<parts; i++) {
                paint.setColor(i < filled ? color : rest);
                canvas.drawArc(stroke,stroke,getWidth()-stroke,getHeight()-stroke,
                        -90+i*sweep+gap/2,sweep-gap,false,paint);
            }
        }
    }

    /** A step whose line continues from its 32dp dot to the next one. */
    static final class Rail extends LinearLayout {
        private final Paint paint = new Paint();
        private final int dp;

        Rail(Ui ui, int color) {
            super(ui.a);
            dp = ui.dp(1);
            paint.setColor(color);
            setBaselineAligned(false);
        }

        @Override protected void dispatchDraw(Canvas canvas) {
            if (paint.getColor() != 0) canvas.drawRect(15*dp,32*dp,17*dp,getHeight(),paint);
            super.dispatchDraw(canvas);
        }
    }
}
