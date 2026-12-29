package vn.daicaky.hoanphi;

import android.text.InputFilter;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;
import static android.view.ViewGroup.LayoutParams.*;
import static vn.daicaky.hoanphi.Ui.*;

/** The form that reports a missing transfer. It lies over the withdrawal detail. */
final class PayoutReport {
    private final Ui ui;
    private final FrameLayout frame, shade;
    private final RadioGroup reasons;
    private final EditText note;
    private final TextView warning, later, send;
    private boolean sending;

    PayoutReport(Ui ui, FrameLayout frame, JSONObject row, Runnable close, PayoutPage.Send action) {
        this.ui = ui;
        this.frame = frame;
        shade = new FrameLayout(ui.a);
        LinearLayout body = sheet(ui,shade,close);

        long id = row.optLong("id");
        TextView title = ui.text(body,"Báo chưa nhận được tiền",20,INK,true);
        if (android.os.Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        ui.margin(ui.text(body,"Trước khi gửi, hãy tìm giao dịch này trong ứng dụng ngân hàng.",14,SOFT,false),0,4,10);
        LinearLayout facts = ui.column(body);
        facts.setBackground(ui.shape(LIGHT,16));
        ui.pad(facts,14,6);
        ui.pair(facts,"Nơi nhận",RecipientText.account(row.optString("bank"),row.optString("suffix")),INK);
        ui.pair(facts,"Ghi nhận đã chuyển",OrderText.timestamp(row.optLong("updated")),INK);
        ui.pair(facts,"Nội dung","HOANPHI L"+id,INK);
        if (!row.isNull("reference")) ui.pair(facts,"Mã giao dịch",row.optString("reference"),INK);

        reasons = ui.add(body,new RadioGroup(ui.a),MATCH_PARENT,WRAP_CONTENT);
        ui.margin(reasons,0,12,12);
        for (int i=0; i<PayoutCase.REASONS.size(); i++) {
            PayoutCase.Reason reason = PayoutCase.REASONS.get(i);
            ui.choice(reasons,i+1,reason.title(),reason.detail());
        }
        note = ui.field(body,"Ghi chú thêm (không bắt buộc)","Ví dụ: đã xem lịch sử từ hôm qua",InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        note.setSingleLine(false);
        note.setMaxLines(4);
        note.setFilters(new InputFilter[]{new InputFilter.LengthFilter(PayoutCase.NOTE)});
        ui.text(body,"Không gửi mật khẩu, số thẻ hay mã OTP.",13,SOFT,false);
        warning = ui.text(body,"",14,ERROR,true);
        ui.margin(warning,0,10,0);
        warning.setVisibility(View.GONE);
        warning.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);

        LinearLayout bar = ui.row(body);
        ui.margin(bar,0,14,0);
        later = ui.action(bar,"Để sau",LIGHT,GREEN,close);
        ui.flex(later);
        send = ui.action(bar,"Gửi yêu cầu",LEAF,ON_LEAF,() -> submit(action));
        ui.flex(send);
        ((LinearLayout.LayoutParams)send.getLayoutParams()).setMarginStart(ui.dp(9));
        reasons.setOnCheckedChangeListener((group,checked) -> {
            warning.setVisibility(View.GONE);
            update();
        });
        update();
        frame.addView(shade,MATCH_PARENT,MATCH_PARENT);
        title.sendAccessibilityEvent(android.view.accessibility.AccessibilityEvent.TYPE_VIEW_FOCUSED);
    }

    /** A sheet at the bottom of the dimmed detail. Tapping beside it closes it. */
    static LinearLayout sheet(Ui ui, FrameLayout shade, Runnable close) {
        shade.setBackgroundColor(0x80000000);
        shade.setOnClickListener(v -> close.run());
        ScrollView scroll = new ScrollView(ui.a);
        scroll.setBackground(ui.shape(WHITE,24));
        scroll.setClickable(true);
        LinearLayout body = new LinearLayout(ui.a);
        body.setOrientation(LinearLayout.VERTICAL);
        ui.pad(body,20,20);
        scroll.addView(body);
        FrameLayout.LayoutParams place = new FrameLayout.LayoutParams(MATCH_PARENT,WRAP_CONTENT,Gravity.BOTTOM);
        place.setMargins(ui.dp(8),ui.dp(24),ui.dp(8),ui.dp(8));
        shade.addView(scroll,place);
        return body;
    }

    boolean sending() { return sending; }

    /** Closing the form now would lose something. */
    boolean writing() { return sending || reasons.getCheckedRadioButtonId() != View.NO_ID || !note.getText().toString().isBlank(); }

    private void submit(PayoutPage.Send action) {
        int chosen = reasons.getCheckedRadioButtonId();
        if (sending) return;
        if (chosen < 1) { warn("Chọn điều bạn thấy trong ứng dụng ngân hàng."); return; }
        String problem = PayoutCase.problem(note.getText().toString());
        if (!problem.isEmpty()) { warn(problem); return; }
        sending = true;
        warning.setVisibility(View.GONE);
        hideKeyboard();
        update();
        action.send(PayoutCase.REASONS.get(chosen-1).key(),PayoutCase.clean(note.getText().toString()));
    }

    private void update() {
        send.setText(sending ? "Đang gửi…" : "Gửi yêu cầu");
        send.setEnabled(!sending);
        send.setAlpha(sending ? .45f : 1);
        later.setEnabled(!sending);
        note.setEnabled(!sending);
        for (int i=0; i<reasons.getChildCount(); i++) reasons.getChildAt(i).setEnabled(!sending);
    }

    private void warn(String message) {
        warning.setText(message);
        warning.setVisibility(View.VISIBLE);
    }

    void failed(String message) {
        sending = false;
        update();
        warn(message);
    }

    private void hideKeyboard() {
        ui.a.getSystemService(InputMethodManager.class).hideSoftInputFromWindow(shade.getWindowToken(),0);
    }

    void remove() {
        hideKeyboard();
        frame.removeView(shade);
    }
}
