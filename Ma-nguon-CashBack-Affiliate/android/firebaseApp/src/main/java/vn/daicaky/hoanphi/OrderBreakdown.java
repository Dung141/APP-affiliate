package vn.daicaky.hoanphi;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.Ui.*;

/** The server calculates amounts once per checkout. The client only formats them. */
final class OrderBreakdown {
    private static Long value(JSONObject row, String key) {
        return row.isNull(key) ? null : row.optLong(key);
    }

    private static String amount(JSONObject row, String key, boolean hidden) {
        return OrderText.amount(value(row, key), hidden);
    }

    private static void reference(Ui ui, LinearLayout parent, JSONObject row, java.util.function.Consumer<String> copied) {
        boolean order = !row.isNull("order_sn");
        String code = row.optString(order ? "order_sn" : "checkout_id");
        LinearLayout box = ui.row(parent);
        box.setBackground(ui.shape(WHITE,20));
        ui.margin(box,0,13,0);
        ui.pad(box,12,8);
        LinearLayout left = ui.column(box);
        ui.flex(left);
        ui.text(left, order ? "Mã đơn Shopee" : "Mã thanh toán", 13, SOFT, false);
        ui.text(left, code, 16, INK, true);
        TextView[] button = new TextView[1];
        TextView copy = button[0] = ui.action(box, "Sao chép", MINT, GREEN, () -> {
            copied.accept(code);
            Copied.show(button[0]);
        });
        copy.setCompoundDrawablesRelativeWithIntrinsicBounds(R.drawable.ic_copy,0,0,0);
        copy.setCompoundDrawableTintList(android.content.res.ColorStateList.valueOf(ui.fg(GREEN)));
        copy.setCompoundDrawablePadding(ui.dp(5));
        ui.pad(copy,13,8);
    }

    /** Progress of the purchase only. Amounts use OrderCredit, and only money in the wallet is green. */
    private static int color(String state) {
        return switch (state) {
            case "cancelled" -> SOFT;
            case "completed" -> INK;
            default -> GOLD;
        };
    }

    static TextView badge(Ui ui, LinearLayout parent, JSONObject row) {
        OrderCredit credit = OrderCredit.of(row);
        TextView label = ui.text(parent, credit.label(row.optString("purchase_status")), 12, credit.badge.text, true);
        label.getLayoutParams().width = -2;
        label.setBackground(ui.shape(credit.badge.surface, 18));
        label.setGravity(Gravity.CENTER);
        ui.pad(label,10,4);
        return label;
    }

    /** Draw the track in dp exactly once, aligned with the centers of the three text columns. */
    private static final class ProgressTrack extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final boolean complete, cancelled;
        private final float density;
        private final Ui ui;

        ProgressTrack(Ui ui, String state) {
            super(ui.a);
            this.ui = ui;
            density = getResources().getDisplayMetrics().density;
            complete = state.equals("completed");
            cancelled = state.equals("cancelled");
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeJoin(Paint.Join.ROUND);
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        @Override protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            canvas.scale(density,density);
            float y = getHeight() / (2 * density);
            float width = getWidth() / (3 * density);
            paint.setStrokeWidth(1.8f);
            paint.setColor(LEAF);
            canvas.drawLine(width/2,y,width*1.5f,y,paint);
            paint.setColor(complete ? LEAF : ui.bg(BORDER));
            canvas.drawLine(width*1.5f,y,width*2.5f,y,paint);
            for (int i = 0; i < 3; i++) {
                float x = (i + .5f) * width;
                boolean reached = i < 2 || complete;
                paint.setStyle(Paint.Style.FILL);
                paint.setColor(ui.bg(reached ? MINT : cancelled ? LIGHT : CREAM));
                canvas.drawCircle(x,y,12,paint);
                paint.setColor(reached ? LEAF : ui.fg(cancelled ? SOFT : GOLD));
                if (reached || cancelled) {
                    canvas.drawCircle(x,y,8.5f,paint);
                    paint.setColor(reached ? ON_LEAF : ui.bg(WHITE));
                    paint.setStyle(Paint.Style.STROKE);
                    path.rewind();
                    if (reached) {
                        path.moveTo(x-3.6f,y);
                        path.lineTo(x-1,y+2.5f);
                        path.lineTo(x+3.8f,y-2.6f);
                    } else {
                        path.moveTo(x-2.8f,y-2.8f);
                        path.lineTo(x+2.8f,y+2.8f);
                        path.moveTo(x+2.8f,y-2.8f);
                        path.lineTo(x-2.8f,y+2.8f);
                    }
                    canvas.drawPath(path,paint);
                } else {
                    paint.setStyle(Paint.Style.STROKE);
                    canvas.drawCircle(x,y,6.5f,paint);
                    paint.setStyle(Paint.Style.FILL);
                    canvas.drawCircle(x,y,2.2f,paint);
                }
            }
        }
    }

    private static void timeline(Ui ui, LinearLayout parent, JSONObject row) {
        String state = row.optString("purchase_status");
        ui.margin(ui.add(parent,new ProgressTrack(ui,state),-1,26),0,19,6);
        LinearLayout labels = ui.row(parent);
        labels.setGravity(Gravity.TOP);
        String[] names = {"Đặt hàng","Ghi nhận",OrderText.stage(state)};
        String[] dates = {OrderText.moment(row.optLong("purchased_at")),
                OrderText.moment(row.optLong("recorded_at")),
                OrderText.stageTime(state,row.optLong("completed_at"))};
        for (int i=0; i<3; i++) {
            LinearLayout cell = ui.column(labels);
            ui.flex(cell);
            ui.text(cell,names[i],14,i == 2 ? color(state) : INK,true).setGravity(Gravity.CENTER);
            TextView when = ui.text(cell,dates[i],12,SOFT,false);
            when.setGravity(Gravity.CENTER);
            when.setLineSpacing(ui.dp(1),1);
            // Compiled in as a number, so Android 8 and 9 do not need the LineBreaker class.
            when.setBreakStrategy(android.graphics.text.LineBreaker.BREAK_STRATEGY_BALANCED);
            ui.margin(when,1,3,6);
        }
    }

    private static void line(Ui ui, LinearLayout parent, String name, String text, int color) {
        LinearLayout r = ui.row(parent);
        ui.pad(r,0,10);
        ui.flex(ui.text(r,name,15,SOFT,false));
        TextView value = ui.text(r,text,16,color,true);
        value.getLayoutParams().width = -2;
        value.setMaxWidth(ui.a.getResources().getDisplayMetrics().widthPixels / 2);
        value.setGravity(Gravity.END);
        ui.margin(value,10,0,0);
    }

    private static String rate(JSONObject row, String key) {
        return row.isNull(key) ? "" : " (" + ShopeeLink.percent(row.optInt(key)) + ")";
    }

    private static void summary(Ui ui, LinearLayout parent, JSONObject row, boolean hidden) {
        if (!row.has("commission_vnd")) {
            ui.note(parent,"Chưa tải được bảng tính. Hãy thử lại sau.");
            return;
        }
        line(ui,parent,"Giá trị đơn tính hoa hồng",amount(row,"order_value_vnd",hidden),INK);
        if (!row.isNull("shopee_vnd") && !row.isNull("xtra_vnd")) {
            line(ui,parent,"Hoa hồng Shopee" + rate(row,"shopee_bps"),amount(row,"shopee_vnd",hidden),INK);
            line(ui,parent,"Hoa hồng Xtra" + rate(row,"xtra_bps"),amount(row,"xtra_vnd",hidden),INK);
        }
        boolean gross = OrderText.showGross(value(row,"gross_vnd"), value(row,"commission_vnd"));
        line(ui,parent,gross ? "Tổng hoa hồng đơn" : "Hoa hồng sau phí trung gian",
                amount(row,gross ? "gross_vnd" : "commission_vnd",hidden),INK);
        if (gross && (row.isNull("commission_vnd") || row.optLong("gross_vnd") != row.optLong("commission_vnd")))
            line(ui,parent,"Sau phí trung gian",amount(row,"commission_vnd",hidden),INK);
        line(ui,parent,"Tỷ lệ hoàn của đơn",ShopeeLink.percent(row.optInt("share_bps")),INK);
    }

    private static boolean estimated(JSONObject row) {
        org.json.JSONArray events = row.optJSONArray("estimate_history");
        return events != null && events.length() > 0;
    }

    private static void estimates(Ui ui, LinearLayout sheet, JSONObject row, boolean hidden) {
        org.json.JSONArray events = row.optJSONArray("estimate_history");
        ui.text(sheet,row.optBoolean("older_estimates") ? "10 lần cập nhật gần nhất, đã trừ phí" :
                "Số tiền đã trừ phí theo từng lần cập nhật",13,SOFT,false);
        java.time.format.DateTimeFormatter fmt = java.time.format.DateTimeFormatter
                .ofPattern("dd/MM/yyyy · HH:mm").withZone(OrderNotice.ZONE);
        for (int i=0; i<events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event == null) continue;
            long at = event.optLong("happened");
            String date = at > 0 && at <= 253402300799L ? fmt.format(java.time.Instant.ofEpochSecond(at)) : "Trước đây";
            Long before = value(event,"previous"), after = value(event,"amount");
            String label = OrderText.change(event.optString("purchase"),event.optString("kind"),before,after);
            ui.margin(ui.text(sheet,date,13,SOFT,false),0,12,0);
            String amounts = amount(event,"amount",hidden);
            if (before != null && !hidden) amounts = amount(event,"previous",false) + " → " + amounts;
            line(ui,sheet,label,amounts,INK);
        }
    }

    private static void calculation(Ui ui, LinearLayout parent, JSONObject row, boolean hidden) {
        summary(ui,parent,row,hidden);
        if (row.optString("purchase_status").equals("cancelled") || row.isNull("before_fee_vnd")) return;
        LinearLayout calc = ui.column(parent);
        calc.setBackground(ui.shape(LIGHT,16));
        ui.pad(calc,14,4);
        ui.margin(calc,0,6,8);
        String formula = amount(row,"commission_vnd",hidden) + " × " + ShopeeLink.percent(row.optInt("share_bps"));
        line(ui,calc,formula,"= " + amount(row,"before_fee_vnd",hidden),GREEN);
        if (row.optInt("service_bps") > 0) fees(ui,parent,row,hidden);
        OrderCredit credit = OrderCredit.of(row);
        ui.divider(parent);
        line(ui,parent,credit.heading(),amount(row,"estimated_return_vnd",hidden),credit.money(value(row,"estimated_return_vnd")).amount(hidden));
    }

    private static void fees(Ui ui, LinearLayout parent, JSONObject row, boolean hidden) {
        // Fees are money out, not a problem, so they keep the text colour.
        line(ui,parent,"Phí dịch vụ" + rate(row,"service_bps"),
                OrderText.deduction(value(row,"service_vnd"),hidden),Tone.OUT.text);
        line(ui,parent,"Thuế tạm trừ" + rate(row,"withholding_bps"),
                OrderText.deduction(value(row,"withholding_vnd"),hidden),Tone.OUT.text);
        ui.text(parent,"Thuế tạm trừ là khoản dự phòng cho thuế thu nhập cá nhân, tính sau khi trừ phí dịch vụ.",12,SOFT,false);
    }

    /** A card that shows its content only after a tap, so the amount stays on the first screen. */
    private static void fold(Ui ui, LinearLayout parent, String title, java.util.function.Consumer<LinearLayout> content) {
        LinearLayout card = ui.column(parent);
        card.setBackground(ui.shape(WHITE,18));
        ui.margin(card,0,12,0);
        LinearLayout head = ui.row(card);
        head.setMinimumHeight(ui.dp(50));
        ui.pad(head,14,8);
        ui.flex(ui.text(head,title,15,INK,true));
        ImageView arrow = ui.icon(head,R.drawable.ic_next,18,SOFT);
        LinearLayout inside = ui.column(card);
        inside.setPadding(ui.dp(14),0,ui.dp(14),ui.dp(13));
        inside.setVisibility(View.GONE);
        head.setContentDescription(title + ", đang thu gọn");
        ui.click(head,() -> {
            boolean open = inside.getVisibility() != View.VISIBLE;
            if (open && inside.getChildCount() == 0) content.accept(inside);
            inside.setVisibility(open ? View.VISIBLE : View.GONE);
            arrow.setRotation(open ? 90 : 0);
            head.setContentDescription(title + (open ? ", đang mở" : ", đang thu gọn"));
        });
    }

    private static void total(Ui ui, LinearLayout parent, JSONObject row, boolean hidden) {
        OrderCredit credit = OrderCredit.of(row);
        Tone tone = credit.money(value(row,"estimated_return_vnd"));
        LinearLayout total = ui.largeText() ? ui.column(parent) : ui.row(parent);
        total.setBackground(ui.shape(hidden ? LIGHT : tone.surface,18));
        ui.margin(total,0,13,0);
        ui.pad(total,16,14);
        TextView heading = ui.text(total,credit.heading(),15,INK,true);
        if (!ui.largeText()) ui.flex(heading);
        TextView result = ui.text(total,OrderText.refund(value(row,"estimated_return_vnd"),hidden),27,
                tone.amount(hidden),true);
        result.getLayoutParams().width = -2;
        result.setFontFeatureSettings("tnum");
        if (!ui.largeText()) result.setMaxWidth(ui.a.getResources().getDisplayMetrics().widthPixels * 3 / 5);
        String note = credit.note(row.optString("purchase_status"),!row.isNull("estimated_return_vnd"));
        if (!note.isEmpty()) ui.margin(ui.text(parent,note,14,SOFT,false),2,8,0);
    }

    static void show(Ui ui, ProductImage pictures, JSONObject row, String name, boolean hidden,
                     java.util.function.Consumer<String> copied, java.util.function.Consumer<LinearLayout> link, Runnable support) {
        LinearLayout sheet = OrderSheet.open(ui,support);
        LinearLayout product = ui.row(sheet);
        pictures.picture(ui,product,56,row.optString("image_url"));
        TextView title = ui.text(product,name,16,INK,true);
        ui.flex(title);
        title.setMaxLines(3);
        title.setEllipsize(android.text.TextUtils.TruncateAt.END);
        title.setLineSpacing(ui.dp(2),1);
        ui.margin(title,12,0,0);
        total(ui,sheet,row,hidden);
        timeline(ui,sheet,row);
        reference(ui,sheet,row,copied);
        fold(ui,sheet,"Xem cách tính",inside -> calculation(ui,inside,row,hidden));
        if (estimated(row)) fold(ui,sheet,"Lịch sử thay đổi số tiền",inside -> estimates(ui,inside,row,hidden));
        fold(ui,sheet,"Link đã dùng",link);
        ui.add(sheet,new View(ui.a),-1,14);
    }
}
