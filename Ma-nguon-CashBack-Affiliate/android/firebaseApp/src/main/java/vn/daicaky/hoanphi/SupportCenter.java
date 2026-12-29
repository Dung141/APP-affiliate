package vn.daicaky.hoanphi;

import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import static vn.daicaky.hoanphi.Ui.*;

/** Support landing page. Ticket state and authenticated requests belong to SupportPanel. */
final class SupportCenter {
    private static final String[] TABS = {"Yêu cầu", "Cẩm nang", "Cách mua"};
    private static final int[] ICONS = {R.drawable.ic_box, R.drawable.ic_wallet, R.drawable.ic_support_clock};
    private static final String[][] FAQ = {
        {"Vì sao đơn chưa được ghi nhận?", "Đơn mới có thể mất 24–48 giờ để xuất hiện. Kiểm tra link đã tạo và lần cập nhật gần nhất. Nếu sau 48 giờ báo cáo đã cập nhật mà vẫn thiếu đơn, hãy gửi mã đơn để kiểm tra."},
        {"Khi nào tiền hoàn vào ví?", "Tiền dự kiến có thể thay đổi khi đối soát. Mở chi tiết đơn để xem trạng thái và kiểm tra lịch sử ví để biết khoản nào đã được cộng."},
        {"Đã rút tiền nhưng chưa nhận được?", "Tìm giao dịch trong ứng dụng ngân hàng theo mã giao dịch hoặc nội dung HOANPHI kèm mã lệnh. Nếu không thấy, bấm Tạo yêu cầu hỗ trợ và chọn Rút tiền nhưng chưa nhận được."},
    };
    private static final String[][] STEPS = {
        {"Sao chép link sản phẩm", "Trong Shopee, chọn sản phẩm rồi nhấn Chia sẻ → Sao chép liên kết."},
        {"Tạo link hoàn tiền", "Dán link vào CashBack Affiliate, kiểm tra sản phẩm và tạo link bằng tài khoản của bạn."},
        {"Mở Shopee và đặt hàng", "Nhấn Mở Shopee và mua đúng sản phẩm. Nếu vừa bấm vào quảng cáo hoặc link khác, hãy mở lại link hoàn tiền trước khi đặt."},
        {"Lưu mã đơn", "Kiểm tra mục Đơn hàng sau 24–48 giờ. Nếu báo cáo đã cập nhật mà vẫn thiếu đơn, hãy gửi yêu cầu kiểm tra."}
    };
    private final Ui ui;
    private final Runnable redraw, create, requests;
    private final CashbackGuide handbook;
    private int tab;
    private boolean busy;
    private Runnable back;

    SupportCenter(Ui ui, Runnable redraw, Runnable create, CashbackGuide handbook, Runnable requests) {
        this.ui = ui;
        this.redraw = redraw;
        this.create = create;
        this.handbook = handbook;
        handbook.outside = this::header;
        this.requests = requests;
    }

    void reset() { tab = 0; }

    void openGuide() { switchTo(1); }

    boolean back() { return tab == 1 && handbook.back(); }

    private void switchTo(int index) {
        if (index == tab) return;
        tab = index;
        if (tab == 0) requests.run();
        else redraw.run();
    }

    void render(boolean loading, Runnable back, Runnable history) {
        busy = loading;
        this.back = back;
        header();
        switch(tab) {
            case 0 -> { hero(); history.run(); questions(); }
            case 1 -> handbook.render();
            case 2 -> guide();
        }
        ui.note(ui.body,"CashBack Affiliate không yêu cầu mật khẩu hay mã OTP.");
    }

    /** An article of the handbook puts its own title here, and brings this one back when it closes. */
    private void header() {
        ui.pinned.removeAllViews();
        ui.header("Trung tâm hỗ trợ",back);
        LinearLayout tabs = ui.row(ui.pinned);
        ui.margin(tabs,8,0,8);
        tabs.setBaselineAligned(false);
        for (int i=0;i<TABS.length;i++) {
            int index=i;
            TextView item=ui.text(tabs,TABS[i],13,i==tab?GREEN:SOFT,true);
            ui.flex(item);
            item.setGravity(Gravity.CENTER);
            item.setMinHeight(ui.dp(48));
            item.setSelected(i==tab);
            // Every tab keeps room for the bar, so the labels stay on one line.
            android.graphics.drawable.GradientDrawable bar=ui.shape(0,2);
            if(i==tab) bar.setColor(ui.fg(MONEY));
            bar.setBounds(0,0,ui.dp(54),ui.dp(3));
            item.setCompoundDrawables(null,null,null,bar);
            item.setCompoundDrawablePadding(ui.dp(5));
            ui.click(item,()->switchTo(index));
        }
    }

    private void create(LinearLayout parent) {
        TextView action=ui.action(parent,"Tạo yêu cầu hỗ trợ",LEAF,ON_LEAF,create);
        action.setEnabled(!busy);
        if (busy) action.setAlpha(.45f);
        ui.margin(action,0,14,0);
    }

    private void hero() {
        LinearLayout card=ui.card(2);
        card.setBackground(ui.shape(MINT,22));
        LinearLayout row=ui.row(card);
        LinearLayout copy=ui.column(row);
        ui.flex(copy);
        ui.text(copy,"Bạn cần giúp gì?",18,GREEN,true);
        ui.margin(ui.text(copy,"Rút tiền chưa nhận được, chưa thấy đơn, sai tiền hoàn hoặc sai trạng thái đơn.",14,SOFT,false),0,5,0);
        ui.icon(row,R.drawable.support_headset,90,0);
        create(card);
    }

    private void badge(LinearLayout row,int i) {
        ImageView icon=ui.icon(row,ICONS[i%3],38,i%3==1?GOLD:MONEY);
        icon.setBackground(ui.shape(i%3==1?CREAM:MINT,13));
        ui.pad(icon,9,9);
    }

    private void questions() {
        LinearLayout heading=ui.row(ui.body);
        ui.margin(heading,14,18,8);
        ui.flex(ui.text(heading,"Câu hỏi thường gặp",17,INK,true));
        ui.action(heading,"Xem tất cả",0,GREEN,this::openGuide).setTextSize(14);
        LinearLayout card=ui.card(0);
        ui.pad(card,14,2);
        for(int i=0;i<FAQ.length;i++) {
            if(i>0)ui.divider(card);
            LinearLayout row=ui.row(card);
            ui.pad(row,0,13);
            badge(row,i);
            TextView q=ui.text(row,FAQ[i][0],14,INK,true);
            ui.flex(q);
            ui.margin(q,10,0,0);
            ImageView arrow=ui.icon(row,R.drawable.ic_next,16,SOFT);
            TextView answer=ui.text(card,FAQ[i][1],14,SOFT,false);
            ui.margin(answer,0,0,14);
            answer.setVisibility(View.GONE);
            ui.click(row,()->{
                boolean open=answer.getVisibility()!=View.VISIBLE;
                answer.setVisibility(open?View.VISIBLE:View.GONE);
                arrow.setRotation(open?90:0);
                if (android.os.Build.VERSION.SDK_INT >= 30) row.setStateDescription(open ? "Đã mở" : "Thu gọn");
            });
            if (android.os.Build.VERSION.SDK_INT >= 30) row.setStateDescription("Thu gọn");
        }
    }

    private void guide() {
        LinearLayout card=ui.card(2);
        ui.text(card,"Mua hàng qua CashBack Affiliate",18,INK,true);
        for(int i=0;i<STEPS.length;i++) {
            LinearLayout row=ui.row(card);
            ui.margin(row,0,18,0);
            row.setGravity(Gravity.TOP);
            TextView step=ui.text(row,String.valueOf(i+1),16,GREEN,true);
            step.setBackground(ui.shape(MINT,12));
            ui.pad(step,13,8);
            LinearLayout copy=ui.column(row);
            ui.flex(copy);
            ui.margin(copy,10,0,0);
            ui.text(copy,STEPS[i][0],15,INK,true);
            ui.text(copy,STEPS[i][1],14,SOFT,false);
        }
        ui.margin(ui.primary(card,"Về Trang chủ dán link",handbook::goHome),0,18,0);
    }
}
