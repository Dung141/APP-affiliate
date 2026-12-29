package vn.daicaky.hoanphi;

import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.Ui.*;

/** One simulated withdrawal. An old one can lack its steps, its code or the reason. */
final class TrialReceipt {
    private TrialReceipt() {}

    static void draw(Ui ui, JSONObject order, boolean hidden, boolean admin) {
        String state = order.optString("state"), amount = OrderText.amount(order.optLong("amount"),hidden);
        Tone tone = PayoutPage.tone(state);
        LinearLayout head = ui.column(ui.body);
        head.setGravity(Gravity.CENTER_HORIZONTAL);
        ui.pad(head,24,8);
        round(ui,head,PayoutPage.icon(state),84,tone);
        TextView status = ui.text(head,TrialText.label(state),21,INK,true);
        status.setGravity(Gravity.CENTER);
        ui.margin(status,0,12,2);
        TextView value = ui.text(head,amount,32,INK,true);
        value.setGravity(Gravity.CENTER);
        value.setFontFeatureSettings("tnum");

        LinearLayout journey = ui.card(10);
        ui.margin(ui.text(journey,"Tiến trình",16,INK,true),0,0,14);
        JSONArray events = order.optJSONArray("events");
        boolean open = TrialText.group(state) == 1;
        // An old withdrawal still tells when it was sent and when it ended.
        int steps = events != null ? events.length() : open ? 1 : 2;
        // The last recorded step is where the withdrawal is now, or how it ended.
        for (int i=0; i<(open ? steps : steps-1); i++) {
            JSONObject event = events == null ? null : events.optJSONObject(i);
            plain(ui,step(ui,journey,LEAF,false),TrialText.progress(event == null ? "hold" : event.optString("kind")),
                    TrialText.time(event == null ? order.optLong("created") : event.optLong("happened")));
        }
        LinearLayout line = step(ui,journey,BORDER,!state.equals("pending"));
        round(ui,line,PayoutPage.icon(state),32,tone);
        LinearLayout box = ui.column(line);
        ui.flex(box);
        ((LinearLayout.LayoutParams)box.getLayoutParams()).setMarginStart(ui.dp(12));
        ui.pad(box,14,12);
        box.setBackground(ui.shape(state.equals("paid") ? MINT : tone.surface,16));
        ui.text(box,open ? TrialText.state(state) : TrialText.progress(kind(state)),16,open ? tone.text : INK,true);
        if (!open) ui.text(box,TrialText.fullTime(events == null ? order.optLong("updated")
                : events.optJSONObject(steps-1).optLong("happened")),14,INK,false);
        if (state.equals("declined")) ui.margin(ui.text(box,order.isNull("reason") ? "Lệnh cũ chưa lưu lý do."
                : "Lý do: "+order.optString("reason"),14,INK,false),0,4,0);
        String hint = hint(state,order.optLong("id"),admin);
        if (!hint.isEmpty()) ui.margin(ui.text(box,hint,14,INK,false),0,4,0);
        if (state.equals("pending")) {
            LinearLayout later = step(ui,journey,0,true);
            View dot = ui.add(later,new View(ui.a),32,32);
            GradientDrawable outline = new GradientDrawable();
            outline.setShape(GradientDrawable.OVAL);
            outline.setStroke(ui.dp(2),ui.bg(BORDER));
            dot.setBackground(outline);
            words(ui,later,"Admin xử lý và trả kết quả",SOFT,"");
        }

        LinearLayout receipt = ui.card(12);
        ui.text(receipt,"Nhận về tài khoản mẫu",16,INK,true);
        ui.pair(receipt,"Ngân hàng",order.optString("bank"),INK);
        ui.pair(receipt,"Số tài khoản",order.optString("number"),INK);
        ui.pair(receipt,"Chủ tài khoản",order.optString("holder"),INK);
        if (state.equals("paid")) ui.pair(receipt,"Mã giao dịch thử",order.isNull("reference") ? "Lệnh cũ chưa lưu mã" : order.optString("reference"),INK);

        LinearLayout wallet = ui.card(12);
        ui.text(wallet,"Số dư thử khả dụng",16,INK,true);
        ui.pair(wallet,"Trước khi gửi lệnh",OrderText.amount(order.optLong("before_vnd"),hidden),INK);
        ui.pair(wallet,"Sau khi giữ tiền",OrderText.amount(order.optLong("after_vnd"),hidden),INK);
        if (!open && events != null)
            ui.pair(wallet,"Khi lệnh kết thúc",OrderText.amount(events.optJSONObject(steps-1).optLong("balance"),hidden),INK);
        ui.note(ui.body,"Tiền giả lập. Không có tiền thật được chuyển.");
    }

    private static String kind(String state) {
        return switch (state) { case "paid" -> "paid"; case "cancelled" -> "cancel"; default -> "decline"; };
    }

    private static String hint(String state, long id, boolean admin) {
        String command = TrialText.COMMAND+"\u00a0T"+id;
        return switch (state) {
            case "pending" -> admin ? "Khách đang chờ. Gửi "+command+" cho bot trong Telegram để nhận xử lý hoặc từ chối."
                    : "Ví đang giữ khoản này. Bạn hủy được đến khi Admin nhận xử lý.";
            case "processing" -> admin ? "Gửi "+command+" cho bot trong Telegram để chi thử hoặc từ chối."
                    : "Ví vẫn giữ khoản này đến khi có kết quả. Lệnh không hủy được nữa.";
            case "paid" -> "Trừ từ khoản đã giữ, nên số dư khả dụng không giảm thêm.";
            default -> "";
        };
    }

    private static ImageView round(Ui ui, LinearLayout parent, int icon, int size, Tone tone) {
        ImageView image = ui.icon(parent,icon,size,tone.text);
        image.setBackground(ui.shape(tone.surface,size/2));
        ui.pad(image,size/4,size/4);
        return image;
    }

    private static LinearLayout step(Ui ui, LinearLayout card, int rail, boolean last) {
        LinearLayout line = ui.add(card,new PayoutPage.Rail(ui,last ? 0 : ui.bg(rail)),-1,-2);
        line.setPadding(0,0,0,last ? 0 : ui.dp(16));
        return line;
    }

    private static void plain(Ui ui, LinearLayout line, String title, String when) {
        round(ui,line,R.drawable.ic_check,32,Tone.PRIMARY);
        words(ui,line,title,INK,when);
    }

    private static void words(Ui ui, LinearLayout line, String title, int color, String when) {
        LinearLayout words = ui.column(line);
        ui.flex(words);
        ui.margin(words,12,5,0);
        ui.text(words,title,15,color,false);
        if (!when.isEmpty()) ui.text(words,when,13,SOFT,false);
    }
}
