package vn.daicaky.hoanphi;

import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.function.IntSupplier;

import static android.view.ViewGroup.LayoutParams.*;
import static vn.daicaky.hoanphi.ShopeeGuide.*;
import static vn.daicaky.hoanphi.Ui.*;

final class CashbackGuide {
    private final Ui ui;
    private final IntSupplier rate;
    private final boolean hidden;
    private final Runnable home, orders, lookup, wallet;
    private LinearLayout body;
    private final ScrollView scroll;
    private final ArrayList<Question> questions = new ArrayList<>();
    private TextView toggle;
    /** The open article, drawn again when the reader comes back from another page. */
    private Runnable open;
    /** Draws the title and tabs around the list of articles. */
    Runnable outside = () -> {};
    private int indexOffset;

    CashbackGuide(Ui ui, IntSupplier rate, boolean hidden, Runnable home, Runnable orders, Runnable lookup, Runnable wallet) {
        this.ui = ui;
        this.rate = rate;
        this.hidden = hidden;
        this.home = home;
        this.orders = orders;
        this.lookup = lookup;
        this.wallet = wallet;
        scroll = ui.scroll;
    }

    void render() {
        body = ui.column(ui.body);
        ui.margin(body,14,2,12);
        if (open != null) { open.run(); return; }
        indexOffset = 0;
        index();
    }

    void goHome() { home.run(); }

    boolean back() {
        if (open == null) return false;
        index();
        return true;
    }

    private void page(String heading, Runnable article) {
        if (article != null && open == null) indexOffset = scroll.getScrollY();
        open = article;
        questions.clear();
        toggle = null;
        body.removeAllViews();
        if (article == null) outside.run();
        else {
            ui.pinned.removeAllViews();
            ui.header(heading,this::index).setContentDescription("Về mục lục cẩm nang");
        }
        body.setAlpha(.45f);
        body.animate().alpha(1f).setDuration(150).start();
        scroll.scrollTo(0, 0);
        if (article == null && indexOffset > 0) scroll.post(() -> { if (open == null) scroll.scrollTo(0, indexOffset); });
    }

    private LinearLayout card() {
        LinearLayout card = ui.column(body);
        card.setBackground(ui.shape(WHITE, 22));
        card.setElevation(ui.dp(1));
        ui.pad(card, 15, 1);
        ui.margin(card, 0, 0, 14);
        return card;
    }

    private void rule(LinearLayout parent) {
        if (parent.getChildCount() > 0) {
            View line = ui.add(parent, new View(ui.a), MATCH_PARENT, 1);
            line.setBackgroundColor(ui.bg(LINE));
        }
    }

    private void heading(String text) {
        ui.margin(ui.text(body, text, 16, INK, true), 4, 3, 8);
    }

    private TextView prose(LinearLayout parent, String text) {
        TextView t = ui.text(parent, text, 15, SOFT, false);
        t.setLineSpacing(ui.dp(2), 1f);
        return t;
    }

    private void callout(String label, String text, boolean caution) {
        LinearLayout box = ui.column(body);
        box.setBackground(ui.shape(caution ? CREAM : MINT, 20));
        ui.pad(box, 16, 14);
        ui.margin(box, 0, 0, 15);
        ui.text(box, label, 16, caution ? GOLD : GREEN, true);
        ui.margin(prose(box, text), 0, 4, 0);
    }

    private void action(String label, Runnable destination) {
        ui.primary(body, label, destination);
    }

    private void index() {
        page("", null);
        LinearLayout list = card();
        topic(list, R.drawable.ic_guide_flag, GREEN, MINT, "Bắt đầu", "Từ sao chép link đến kiểm tra đơn", this::startHere);
        topic(list, R.drawable.ic_guide_rules, GOLD, CREAM, "Quy tắc vàng", "Việc nên làm và cần tránh", this::rules);
        topic(list, R.drawable.ic_guide_warning, ERROR, ROSE, "Lỗi hay mắc",
                mistakeCount() + " lỗi và cách xử lý", this::mistakes);
        topic(list, R.drawable.ic_guide_percent, MONEY, MINT, "Cách tính tiền hoàn", "Phí, thuế và hai ví dụ", this::money);
        topic(list, R.drawable.ic_box, GREEN, MINT, "Theo dõi đơn", "Thời gian và trạng thái đơn", this::tracking);
        topic(list, R.drawable.ic_wallet, MONEY, MINT, "Nhận và rút tiền", "Đọc số dư và theo dõi lệnh rút", this::withdrawal);
        topic(list, R.drawable.ic_guide_faq, GOLD, CREAM, "Hỏi đáp", faqCount() + " câu hỏi theo chủ đề", this::faq);
        LinearLayout box = ui.row(body);
        GradientDrawable bg = ui.shape(MINT, 22);
        bg.setStroke(ui.dp(1), ui.bg(BORDER));
        box.setBackground(bg);
        ui.pad(box, 14, 15);
        LinearLayout words = ui.column(box);
        ui.flex(words);
        ui.text(words, "Chưa thấy đơn?", 16, GREEN, true);
        ui.margin(ui.text(words, "Tra bằng mã đơn Shopee", 13, SOFT, false), 0, 3, 0);
        TextView button = ui.action(box, "Tra cứu", LEAF, ON_LEAF, lookup);
        ui.pad(button, 16, 8);
    }

    private void topic(LinearLayout parent, int icon, int tint, int bg, String label, String hint, Runnable open) {
        rule(parent);
        LinearLayout row = ui.row(parent);
        ui.pad(row, 0, 13);
        ImageView image = ui.icon(row, icon, 44, tint);
        image.setBackground(ui.shape(bg, 14));
        ui.pad(image, 11, 11);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.margin(words, 12, 0, 0);
        ui.text(words, label, 17, INK, true);
        ui.margin(ui.text(words, hint, 14, SOFT, false), 0, 2, 0);
        ui.icon(row, R.drawable.ic_next, 18, SOFT);
        ui.click(row, open);
    }

    private void marker(LinearLayout row, String symbol, int color, int bg) {
        TextView badge = ui.text(row, symbol, 14, color, true);
        badge.setGravity(Gravity.CENTER);
        badge.setMinWidth(ui.dp(30));
        badge.setMinHeight(ui.dp(30));
        badge.setBackground(ui.shape(bg, 18));
    }

    private void point(LinearLayout parent, String symbol, String label, String detail) {
        rule(parent);
        LinearLayout row = ui.row(parent);
        row.setGravity(Gravity.TOP);
        ui.pad(row, 0, 14);
        boolean avoid = "×".equals(symbol);
        if (avoid || "✓".equals(symbol)) {
            ImageView mark = ui.icon(row, avoid ? R.drawable.ic_clear : R.drawable.ic_check, 30, avoid ? ERROR : GREEN);
            mark.setBackground(ui.shape(avoid ? ROSE : MINT, 18));
            mark.setContentDescription(avoid ? "Tránh" : "Nên làm");
            ui.pad(mark, 7, 7);
        } else marker(row, symbol, GREEN, MINT);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.margin(words, 9, 0, 0);
        ui.text(words, label, 16, INK, true);
        ui.margin(prose(words, detail), 0, 4, 0);
    }

    private void startHere() {
        page("Bắt đầu", this::startHere);
        callout("Mua qua link trong 3 bước", "Bạn vẫn chọn món và thanh toán trên Shopee. App giúp tạo link, theo dõi đơn và tính phần tiền hoàn khi có báo cáo.", false);
        heading("Trước khi đặt");
        LinearLayout steps = card();
        point(steps, "1", "Sao chép đúng sản phẩm",
                "Trên Shopee, mở món bạn định mua. Kiểm tra shop, mẫu và kích cỡ. Chọn Chia sẻ → Sao chép liên kết hoặc chia sẻ thẳng sang CashBack Affiliate.");
        point(steps, "2", "Tạo link rồi mở Shopee",
                "Vào Trang chủ, bấm Dán nếu ô còn trống, sau đó chọn Tạo link hoàn tiền. So lại tên và giá tham khảo. Bấm Mở Shopee, chọn phân loại, kiểm tra mã giảm giá và xác nhận đặt hàng trên Shopee.");
        callout("Chỉ dán link thì chưa đủ", "Nếu chưa mua ngay, vào Link đã tạo rồi mở lại đúng món khi sẵn sàng. Nếu tạo qua bot Telegram, dùng nút Mở Shopee ngay dưới link bot trả về.", true);
        heading("Sau khi đặt");
        point(card(), "3", "Lưu mã và kiểm tra đơn",
                "Trong Shopee, vào Tôi → Đơn mua để lấy mã và giờ đặt. Trở về app, mở Đơn hàng → Tất cả. Chạm vào đơn để xem thời gian ghi nhận, hoa hồng và tiền hoàn dự kiến.");
        callout("Khi nào tiền xuất hiện trong Ví?", "Khi có báo cáo và đủ số liệu, app cộng phần hoàn dự kiến vào tổng. Trong Ví của tôi, bạn có thể xem riêng phần Chờ duyệt, Chờ đối soát và số dư khả dụng. Đơn mới có thể mất 24–48 giờ để xuất hiện.", false);
        action("Về Trang chủ dán link", home);
    }

    private void rules() {
        page("Quy tắc vàng", this::rules);
        callout("Trước khi bấm Đặt hàng", "Kiểm tra ba điều. Bạn đã mở link của mình chưa? Có đúng shop và phân loại không? Bạn vừa chuyển sang một đường dẫn khác không?", false);
        heading("Nên làm");
        LinearLayout yes = card();
        point(yes, "✓", "Tạo link bằng tài khoản của bạn", "Mở Hồ sơ để kiểm tra tài khoản và Telegram đã liên kết. Nếu dùng máy chung, xác nhận đúng tài khoản trước khi tạo link.");
        point(yes, "✓", "So sánh giá trước, mở link khi mua", "Chọn xong shop và ưu đãi rồi mới bấm Mở Shopee. Mua đúng sản phẩm đã tra để dễ đối chiếu giá và hoa hồng.");
        point(yes, "✓", "Phân biệt một giỏ và nhiều lần đặt", "Bạn có thể chọn nhiều món trong giỏ. Nếu thanh toán thành nhiều lần, mở lại link phù hợp trước từng lần và lưu từng mã đơn riêng.");
        point(yes, "✓", "Giữ thông tin để đối chiếu", "Ghi lại tên sản phẩm, giờ mua, mã đơn Shopee và lần tạo link đã dùng. Khi cần, chạm Sao chép trong chi tiết đơn để lấy mã app đang có.");
        heading("Cần tránh");
        LinearLayout no = card();
        point(no, "×", "Mở link rồi chuyển sang kênh khác", "Bấm thêm quảng cáo, link bạn bè gửi, sản phẩm trong Live hoặc Video có thể làm thay đổi nguồn ghi nhận. Nếu vừa chuyển kênh, mở lại đúng link trước khi đặt.");
        point(no, "×", "Coi link cũ là bảo đảm được hoàn", "Shopee hướng dẫn đặt thành công trong vòng 7 ngày kể từ khi bấm link tiếp thị. Đây là thời gian đặt hàng, không phải thời gian chờ duyệt hoa hồng. Mức hoa hồng có thể đổi trong lúc chờ.");
        point(no, "×", "Đặt rồi hủy để thử mã giảm giá", "Kiểm tra điều kiện voucher trước khi đặt. Nếu giao dịch bị hủy và bạn muốn mua lại, mở lại sản phẩm qua link của bạn rồi theo dõi mã mới.");
        point(no, "×", "Đặt thêm vì đơn chưa hiện", "Xem Đơn mua trên Shopee trước. Nếu giao dịch đã thành công, hãy chờ đồng bộ và tra mã thay vì tạo thêm giao dịch.");
        ui.primary(body, "Xem các lỗi hay mắc", this::mistakes);
    }

    private final class Question extends LinearLayout {
        final ImageView arrow;
        final LinearLayout answer;
        final LinearLayout row;

        Question(LinearLayout parent, Entry entry, int number) {
            super(ui.a);
            setOrientation(VERTICAL);
            rule(parent);
            ui.add(parent, this, MATCH_PARENT, WRAP_CONTENT);
            row = ui.row(this);
            row.setMinimumHeight(ui.dp(58));
            ui.pad(row, 0, 13);
            if (number > 0) marker(row, String.valueOf(number), ERROR, ROSE);
            TextView prompt = ui.text(row, entry.title(), 16, INK, true);
            ui.flex(prompt);
            if (number > 0) ui.margin(prompt, 9, 0, 0);
            arrow = ui.icon(row, R.drawable.ic_next, 18, SOFT);
            answer = ui.column(this);
            ui.margin(answer, 0, 0, 16);
            if (!entry.situation().isEmpty()) {
                advice("Tình huống", entry.situation(), CREAM, GOLD);
                ui.margin(prose(answer, entry.detail()), 2, 10, 10);
                advice("Cách xử lý", entry.action(), MINT, GREEN);
            } else prose(answer, entry.detail());
            expand(false);
            ui.click(row, () -> {
                expand(!isOpen());
                updateToggle();
                if (isOpen()) post(() -> {
                    if (!isOpen() || !isAttachedToWindow()) return;
                    android.graphics.Rect rect = new android.graphics.Rect();
                    getDrawingRect(rect);
                    scroll.offsetDescendantRectToMyCoords(this, rect);
                    int bottom = scroll.getScrollY() + scroll.getHeight();
                    if (rect.bottom > bottom) scroll.smoothScrollTo(0, Math.max(0, rect.top - ui.dp(8)));
                });
            });
            questions.add(this);
        }

        private void advice(String label, String text, int bg, int fg) {
            LinearLayout box = ui.column(answer);
            box.setBackground(ui.shape(bg, 15));
            ui.pad(box, 13, 11);
            ui.text(box, label, 14, fg, true);
            TextView note = prose(box, text);
            note.setTextColor(ui.fg(INK));
            ui.margin(note, 0, 3, 0);
        }

        boolean isOpen() { return answer.getVisibility() == VISIBLE; }

        void expand(boolean open) {
            answer.setVisibility(open ? VISIBLE : GONE);
            arrow.animate().rotation(open ? 90f : 0f).setDuration(140).start();
            if (android.os.Build.VERSION.SDK_INT >= 30) row.setStateDescription(open ? "Đã mở" : "Thu gọn");
        }
    }

    private void updateToggle() {
        if (toggle != null) toggle.setText(questions.stream().allMatch(Question::isOpen) ? "Thu gọn tất cả" : "Mở tất cả");
    }

    private void group(String label, Entry[] entries, boolean numbered) {
        heading(label);
        LinearLayout list = card();
        for (Entry entry : entries) new Question(list, entry, numbered ? questions.size() + 1 : 0);
    }

    private void expandBar(String label) {
        LinearLayout bar = ui.row(body);
        ui.margin(bar, 4, 0, 9);
        ui.flex(ui.text(bar, label, 16, INK, true));
        toggle = ui.action(bar, "Mở tất cả", MINT, GREEN, () -> {
            boolean open = !questions.stream().allMatch(Question::isOpen);
            for (Question q : questions) q.expand(open);
            updateToggle();
        });
    }

    private void mistakes() {
        page("Lỗi hay mắc", this::mistakes);
        expandBar(mistakeCount() + " lỗi thường gặp");
        group("Trước khi mua", BEFORE, true);
        group("Khi đặt hàng", DURING, true);
        group("Sau khi đặt", AFTER, true);
        callout("Vẫn chưa thấy đơn?", "Sau 48 giờ, nếu báo cáo đã cập nhật mà vẫn thiếu đơn, hãy giữ mã đơn Shopee, giờ đặt và link đã dùng để nhờ hỗ trợ kiểm tra.", false);
        action("Tìm đơn thất lạc", lookup);
    }

    private void money() {
        page("Cách tính tiền hoàn", this::money);
        callout("Khi tạo link", LinkText.PREVIEW_NOTE, false);
        heading("Hoa hồng đến từ đâu?");
        LinearLayout sources = card();
        point(sources, "1", "Hoa hồng Shopee", "Phần do Shopee chi cho giao dịch đủ điều kiện. Mức áp dụng có thể khác nhau tùy ngành hàng, sản phẩm và thời điểm đặt.");
        point(sources, "2", "Hoa hồng Xtra", "Phần shop tài trợ thêm khi sản phẩm còn trong chương trình. Nếu ưu đãi đã kết thúc lúc đặt, con số có thể khác lúc bạn xem link.");
        callout("Đọc đúng số liệu", "Nếu chi tiết đơn đã có Tổng hoa hồng đơn, đừng cộng Xtra lần nữa. Khi chỉ có dòng Hoa hồng sau phí trung gian, app dùng trực tiếp số này để tính phần của bạn.", true);
        heading("Khi Shopee ghi nhận đơn");
        LinearLayout steps = card();
        point(steps, "1", "Tính phần của bạn", "Lấy hoa hồng sau phí trung gian (phí của đơn vị kết nối với Shopee) nhân với tỷ lệ đã lưu lúc tạo link.");
        point(steps, "2", "Trừ phí dịch vụ 2%", "Phí tính trên phần hoa hồng của bạn, không tính trên giá món hàng.");
        point(steps, "3", "Thuế tạm trừ 10%", "Khoản dự phòng cho thuế thu nhập cá nhân, tính trên phần còn lại sau phí dịch vụ. App làm tròn từng bước đến đồng, từ nửa đồng làm tròn lên.");
        if (hidden) {
            callout("Bạn đang ẩn số tiền", "Bật hiển thị số tiền ở Trang chủ rồi mở lại cẩm nang để xem bảng ví dụ.", false);
        } else {
            int rateNow = rate.getAsInt();
            boolean known = rateNow >= 0 && rateNow <= 10000;
            int bps = known ? rateNow : 8000;
            heading(known ? "Ví dụ theo tỷ lệ link mới của bạn" : "Ví dụ với tỷ lệ giả định 80%");
            LinearLayout table = card();
            ui.pad(table, 14, 12);
            prose(table, "Giả sử món hàng giá 200.000 đ, hoa hồng 5%, không có phí trung gian. Chọn một trường hợp để so sánh.");
            LinearLayout tabs = ui.row(table);
            ui.margin(tabs, 0, 12, 8);
            LinearLayout figures = ui.column(table);
            TextView full = ui.action(tabs, "Giá gốc", LIGHT, GREEN, () -> {});
            ui.flex(full);
            ui.add(tabs, new View(ui.a), 6, 1);
            TextView sale = ui.action(tabs, "Giảm 25%", LIGHT, GREEN, () -> {});
            ui.flex(sale);
            ui.click(full, () -> illustration(figures, bps, full, sale, false));
            ui.click(sale, () -> illustration(figures, bps, full, sale, true));
            illustration(figures, bps, full, sale, false);
            if (bps == 0) ui.margin(prose(table, "Link tạo ở mức 0% sẽ không có tiền hoàn."), 0, 4, 6);
        }
        callout("Vì sao số tiền có thể khác?", "Ví dụ giả định giảm giá trực tiếp làm giảm số tiền tính hoa hồng. Với đơn thật, mã giảm giá, xu và phí vận chuyển có thể được xử lý khác nhau. App lấy hoa hồng trong báo cáo và tỷ lệ lưu khi tạo link.", true);
        action("Xem chi tiết đơn của bạn", orders);
    }

    private void illustration(LinearLayout table, int bps, TextView full, TextView sale, boolean discounted) {
        for (TextView option : new TextView[]{full, sale}) {
            boolean selected = option == (discounted ? sale : full);
            option.setSelected(selected);
            option.setBackground(ui.shape(selected ? LEAF : LIGHT, 24));
            option.setTextColor(ui.fg(selected ? ON_LEAF : GREEN));
        }
        table.removeAllViews();
        long price = discounted ? 150000 : 200000;
        long net = price * 5 / 100;
        Example ex = example(bps, net);
        line(table, "Hoa hồng ước tính khi dán link", 10000, false);
        line(table, "Giá tính hoa hồng", price, false);
        line(table, "Hoa hồng sau phí trung gian · 5%", net, false);
        line(table, "Phần của bạn · " + ShopeeLink.percent(bps), ex.share(), false);
        line(table, "Phí dịch vụ · 2%", ex.service(), true);
        line(table, "Thuế tạm trừ · 10%", ex.withheld(), true);
        rule(table);
        ui.pair(table, "Hoàn dự kiến", OrderText.amount(ex.total(), false), Tone.waiting(ex.total()).text);
    }

    private void line(LinearLayout parent, String label, long amount, boolean minus) {
        rule(parent);
        ui.pair(parent, label, minus ? OrderText.deduction(amount, false) : OrderText.amount(amount, false), INK);
    }

    private void tracking() {
        page("Theo dõi đơn", this::tracking);
        callout("Khi nào thấy đơn?", "Đơn Shopee có thể mất 24–48 giờ để xuất hiện. Nút Tải lại đọc báo cáo mới nhất mà hệ thống đã lưu. Nếu giờ đồng bộ chưa đổi, hãy kiểm tra lại sau.", false);
        heading("Đọc dòng thời gian");
        LinearLayout timeline = card();
        point(timeline, "1", "Đặt hàng", "Thời điểm mua trên Shopee, hiển thị theo giờ Việt Nam.");
        point(timeline, "2", "Ghi nhận", "Lần đầu hệ thống thấy đơn trong báo cáo. Mốc này có thể muộn hơn giờ mua.");
        point(timeline, "3", "Chờ duyệt", "Mốc 7–15 ngày sau khi nhận hàng chỉ để tham khảo. Trạng thái thay đổi khi có báo cáo mới.");
        heading("Các mục trong Đơn hàng");
        LinearLayout states = card();
        state(states, "Đang xử lý", "Đơn đang chờ thanh toán hoặc chờ duyệt. Tiền hoàn dự kiến có thể thay đổi.", GOLD, CREAM);
        state(states, "Hoàn thành", "Giao dịch mua đã hoàn thành. Trạng thái này chưa xác nhận tiền hoàn đã được chi trả.", SOFT, LIGHT);
        state(states, "Đã hủy", "Bạn vẫn xem được đơn để đối chiếu. Đơn này không tính phí và không có tiền hoàn.", SOFT, LIGHT);
        heading("Kiểm tra một đơn chưa thấy");
        LinearLayout trace = card();
        point(trace, "1", "Kiểm tra mục và lần đồng bộ", "Vào Đơn hàng → Tất cả → Tìm trong danh sách. Nhập tên sản phẩm hoặc mã đơn. Nếu có nút Tìm tiếp, bấm để rà thêm các đơn cũ.");
        point(trace, "2", "Tra bằng mã đầy đủ", "Trên Shopee vào Tôi → Đơn mua, mở chi tiết và sao chép mã đơn hàng. Trong app, chọn Tìm đơn thất lạc, dán mã rồi bấm Tra cứu đơn. Nếu chỉ có mã thanh toán, bạn cũng có thể tra bằng mã đó.");
        point(trace, "3", "Nhờ kiểm tra khi cần", "Nếu sau 48 giờ báo cáo đã cập nhật mà vẫn thiếu đơn, mở Trung tâm hỗ trợ → Tạo yêu cầu hỗ trợ rồi chọn Chưa thấy đơn. Nếu số tiền sai, chọn Sai tiền hoàn. Thêm ngày đặt, giờ mua và tên món nếu nhớ.");
        point(trace, "4", "Theo dõi phản hồi", "Chọn Kiểm tra trước khi gửi, đọc lại rồi bấm Gửi yêu cầu. Vào Hồ sơ → Trung tâm hỗ trợ để xem phản hồi. Gửi yêu cầu không tự gắn đơn hay cộng tiền.");
        callout("Đừng bỏ lỡ thay đổi", "Mở chuông trên Trang chủ để xem đơn mới, trạng thái và biến động tiền hoàn. Nếu thiếu tin, kiểm tra từng nhóm trong Hồ sơ → Cài đặt → Thông báo. Các công tắc này chỉ áp dụng trong app.", false);
        action("Tìm đơn thất lạc", lookup);
        ui.margin(ui.action(body, "Mở Đơn hàng", MINT, GREEN, orders), 0, 9, 0);
    }

    private void withdrawal() {
        page("Nhận và rút tiền", this::withdrawal);
        callout("Ví hiện có gì?", "Mở tab Ví để xem số dư và tiền đang chờ. Bấm Rút tiền để rút số dư khả dụng. Bạn có thể lưu trước một tài khoản ở Ví → Tài khoản nhận tiền.", false);
        heading("Đọc số tiền trong Ví");
        LinearLayout status = card();
        state(status, "Chờ duyệt", "Đơn đã có số liệu nhưng hoa hồng còn chờ xác nhận. Nếu đổi trả hoặc điều chỉnh đơn, số này có thể thay đổi.", GOLD, CREAM);
        state(status, "Chờ đối soát", "Hoa hồng đã được duyệt, tiền chưa vào ví.", GOLD, CREAM);
        state(status, "Khả dụng", "Tiền đã vào ví, bạn rút được. Đây là số tiền lớn trên Trang chủ. Nếu báo cáo thay đổi, khoản liên quan sẽ tạm giữ để kiểm tra lại.", MONEY, MINT);
        state(status, "Đã hủy", "Đơn bị hủy không được tính vào số dư.", SOFT, LIGHT);
        heading("Lưu tài khoản nhận tiền");
        LinearLayout bank = card();
        point(bank, "1", "Nhập thông tin", "Mở Hồ sơ hoặc Ví → Tài khoản nhận tiền. Chọn ngân hàng trong danh sách, rồi nhập số tài khoản và tên chủ tài khoản đúng như trên ứng dụng ngân hàng. Không nhập số thẻ.");
        point(bank, "2", "Kiểm tra trước khi lưu", "Đọc lại từng chữ số, kể cả số 0 ở đầu. CashBack Affiliate không kiểm tra được tên chủ tài khoản. Sau khi lưu, bạn chỉ thấy bốn số cuối và tên đã che.");
        point(bank, "3", "Khi cần thay đổi", "Bấm Đổi tài khoản và nhập lại thông tin. Lệnh rút đã gửi vẫn chuyển về tài khoản cũ. Gỡ liên kết Telegram sẽ xóa thông tin nhận tiền. Số dư Ví vẫn được giữ.");
        heading("Các bước rút tiền");
        callout("Ví giữ tiền khi bạn gửi lệnh", "Bạn hủy được khi lệnh còn chờ tiếp nhận. Nếu lệnh bị từ chối, tiền giữ được trả lại ví.", true);
        LinearLayout steps = card();
        point(steps, "1", "Nhập số tiền", "Mở Ví → Rút tiền. Bạn rút được tối đa số dư khả dụng. Đơn đang chờ duyệt hoặc chờ đối soát chưa rút được.");
        point(steps, "2", "Xác nhận", "Kiểm tra số tiền, ngân hàng và bốn số cuối tài khoản, rồi bấm Gửi lệnh rút. Nếu nơi nhận sai, quay lại và bấm Đổi.");
        point(steps, "3", "Theo dõi lệnh rút", "Vào Rút tiền → Lệnh rút và chạm vào lệnh để xem từng bước. Nếu lệnh bị từ chối, lý do hiện ngay trong lệnh.");
        point(steps, "4", "Khi lệnh báo đã chuyển khoản", "Tìm giao dịch trong ứng dụng ngân hàng theo nội dung HOANPHI kèm mã lệnh. Nếu không thấy, mở lệnh và bấm Chưa nhận được tiền.");
        callout("Giữ an toàn khi nhận tiền", "Không chia sẻ mật khẩu ngân hàng hoặc mã OTP qua tin nhắn. Không chuyển tiền trước cho người tự xưng là hỗ trợ để mở khóa khoản hoàn.", true);
        action("Xem Ví của tôi", wallet);
    }

    private void state(LinearLayout parent, String label, String detail, int color, int bg) {
        rule(parent);
        TextView badge = ui.text(parent, label, 14, color, true);
        badge.getLayoutParams().width = WRAP_CONTENT;
        badge.setBackground(ui.shape(bg, 15));
        ui.pad(badge, 11, 5);
        ui.margin(badge, 0, 13, 6);
        ui.margin(prose(parent, detail), 0, 0, 14);
    }

    private void faq() {
        page("Hỏi đáp", this::faq);
        expandBar(faqCount() + " câu hỏi");
        for (Topic topic : FAQ) group(topic.label(), topic.entries(), false);
        callout("Cần kiểm tra một đơn cụ thể?", "Mở chi tiết đơn để xem mã, giờ ghi nhận và từng khoản phí. Khi cần hỗ trợ, chỉ cung cấp thông tin đơn liên quan. Giữ kín mật khẩu và mã xác nhận.", false);
        action("Tìm đơn thất lạc", lookup);
    }
}
