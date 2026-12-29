package vn.daicaky.hoanphi;

import android.content.SharedPreferences;
import android.content.Context;
import android.view.Gravity;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import com.google.firebase.auth.FirebaseUser;
import static vn.daicaky.hoanphi.Ui.*;

final class ProfilePanel {
    /** The signed-in customer and their phone. */
    interface Owner {
        SharedPreferences preferences();
        String name();
        String email();
        boolean verified();
        /** Signs in with a password, not only with Google. */
        boolean password();
        /** Answers with an empty text or a code of AuthForm. */
        void reset(java.util.function.Consumer<String> done);
        void push(String scope, boolean test);
        void pushOff();
        void copy(String command);
        /** Opens Telegram, or null when this phone has none. */
        Runnable telegram();
        /** Android itself lets this app show notifications. */
        boolean allowed();
        boolean phoneSettings();
    }

    private final Ui ui;
    private final Owner owner;
    private final String suffix;
    private final Runnable logout;

    private final SharedPreferences prefs;
    private final Runnable repaint;

    ProfilePanel(Ui ui, Owner owner, String suffix, Runnable logout, Runnable repaint) {
        this.repaint = repaint;
        prefs = owner.preferences();
        this.ui = ui;
        this.owner = owner;
        this.suffix = suffix;
        this.logout = logout;
    }

    static SharedPreferences preferences(Context context, FirebaseUser user) {
        String identity = android.util.Base64.encodeToString(user.getUid().getBytes(java.nio.charset.StandardCharsets.UTF_8),
                android.util.Base64.NO_WRAP | android.util.Base64.URL_SAFE);
        return context.getSharedPreferences("profile_" + identity, Context.MODE_PRIVATE);
    }

    /** One kind of news the customer can switch off. */
    record Group(String key, String title, String hint) {}
    static final java.util.List<Group> GROUPS = groups();

    private static java.util.List<Group> groups() {
        java.util.List<Group> all = new java.util.ArrayList<>(java.util.List.of(
                new Group("orders","Đơn hàng mới","Khi hệ thống ghi nhận đơn Shopee."),
                new Group("status","Trạng thái đơn","Đơn đã thanh toán, hoàn thành hoặc bị hủy."),
                new Group("money","Tiền hoàn và hoa hồng","Khi tiền dự kiến hoặc trạng thái duyệt thay đổi."),
                new Group("payout","Lệnh rút","Thay đổi trạng thái rút tiền trong Ví.")));
        if (BuildConfig.DEBUG) all.add(new Group("trial","Ví TEST","Cập nhật lệnh rút thử."));
        return all;
    }

    private static final String HIDE_HINT = "Ẩn tiền hoàn trên Trang chủ, trong Ví, Thành tích, đơn hàng và thông báo.";

    Owner owner() { return owner; }
    boolean hidden() { return prefs.getBoolean("hidden",false); }
    void hidden(boolean value) { prefs.edit().putBoolean("hidden", value).apply(); }
    boolean showDot() { return prefs.getBoolean("dot",true); }
    String name() { return ProfileText.name(prefs.getString("alias",owner.name())); }

    void render(int rate, boolean loading, String warning, Runnable reload, Runnable guide, String notices,
                Runnable inbox, Runnable lookup, Runnable tickets, Runnable settings, Runnable recipient, Runnable trial, boolean trialAdmin,
                String month, Runnable achievement) {
        LinearLayout header = ui.row(ui.body);
        ui.pad(header,16,10);
        ui.flex(ui.text(header,"Hồ sơ",24,INK,true));
        if (!warning.isEmpty()) {
            LinearLayout alert = ui.card(2);
            ui.text(alert,warning,14,ERROR,false);
            ListState.reload(ui,alert,loading,reload);
        }
        LinearLayout account = ui.card(warning.isEmpty() ? 2 : 14);
        ui.pad(account, 16, 12);
        LinearLayout row = ui.row(account);
        TextView avatar = ui.add(row, new TextView(ui.a), 52, 52);
        avatar.setText(LinkText.initial(name()));
        avatar.setTextColor(ui.fg(GREEN));
        avatar.setTextSize(23);
        avatar.setGravity(Gravity.CENTER);
        avatar.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        avatar.setBackground(ui.shape(MINT,26));
        LinearLayout identity = ui.column(row);
        ui.flex(identity);
        ui.margin(identity, 10, 0, 0);
        ui.text(identity, name(), 18, INK, true);
        ui.click(identity,this::editName);
        String email = owner.email();
        TextView address = ui.text(identity, ProfileText.maskedEmail(email), 13, SOFT, false);
        ui.margin(ui.text(identity, "Sửa tên", 13, GREEN, true), 0, 3, 0);
        if (email != null && !email.trim().isEmpty()) {
            ImageView eye = ui.icon(row, R.drawable.ic_eye, 48, GREEN);
            eye.setBackground(ui.shape(LIGHT, 24));
            ui.pad(eye, 12, 12);
            eye.setContentDescription("Hiện email");
            ui.click(eye, () -> {
                boolean show = !eye.isSelected();
                eye.setSelected(show);
                address.setText(show ? email : ProfileText.maskedEmail(email));
                eye.setImageResource(show ? R.drawable.ic_hide : R.drawable.ic_eye);
                eye.setContentDescription(show ? "Ẩn email" : "Hiện email");
            });
        }
        ui.divider(account);
        LinearLayout telegram = ui.row(account);
        telegram.setMinimumHeight(ui.dp(48));
        ui.icon(telegram, R.drawable.ic_link, 22, GREEN);
        LinearLayout state = ui.column(telegram);
        ui.flex(state);
        ui.margin(state, 10, 0, 0);
        ui.text(state, "Telegram", 15, INK, true);
        ui.text(state, ProfileText.telegram(suffix), 13, SOFT, false);
        TextView badge = ui.text(telegram, "Đã liên kết", 12, MONEY, true);
        badge.setBackground(ui.shape(MINT, 15));
        ui.pad(badge, 9, 6);
        ui.icon(telegram, R.drawable.ic_next, 18, SOFT);
        ui.click(telegram, this::linkInfo);

        LinearLayout benefit = ui.card(14);
        android.graphics.drawable.GradientDrawable tint = new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TL_BR, new int[]{LEAF,0xff1fd870});
        tint.setCornerRadius(ui.dp(22));
        benefit.setBackground(tint);
        LinearLayout rateLine = ui.row(benefit);
        LinearLayout words = ui.column(rateLine);
        ui.flex(words);
        ui.text(words, "Tỷ lệ hoàn cho link mới", 14, ON_LEAF, false);
        ui.margin(ui.text(words, ProfileText.rate(rate, loading), 23, ON_LEAF, true), 0, 3, 0);
        ImageView gift = ui.icon(rateLine, R.drawable.ic_gift, 48, ON_LEAF);
        gift.setBackground(ui.shape(0x22ffffff, 16));
        ui.pad(gift, 11, 11);
        if (rate == 0) ui.text(benefit, "Link mới sẽ không có tiền hoàn.", 14, ON_LEAF, false);
        LinearLayout explain = ui.row(benefit);
        ui.margin(explain, 0, 12, 0);
        ui.flex(ui.text(explain, "Cách tính tiền hoàn", 14, ON_LEAF, true));
        ui.icon(explain, R.drawable.ic_next, 17, ON_LEAF);
        ui.click(benefit, () -> calculation(rate));
        LinearLayout reward = ui.card(13);
        ui.pad(reward,14,12);
        LinearLayout line = ui.row(reward);
        ImageView cup = ui.icon(line,R.drawable.ic_cup,44,GOLD);
        cup.setBackground(ui.shape(CREAM,14));
        ui.pad(cup,10,10);
        LinearLayout facts = ui.column(line);
        ui.flex(facts);
        ui.margin(facts,10,0,0);
        ui.text(facts,"Thành tích tháng này",15,INK,true);
        ui.text(facts,month,13,SOFT,false);
        ui.icon(line,R.drawable.ic_next,18,SOFT);
        ui.click(reward,achievement);
        LinearLayout own = ui.card(13);
        ui.pad(own, 14, 6);
        ui.item(own,R.drawable.ic_bell,"Thông báo",notices,inbox);
        ui.divider(own);
        ui.item(own,R.drawable.ic_bank,"Tài khoản nhận tiền","Thêm hoặc thay đổi tài khoản ngân hàng",recipient);
        ui.divider(own);
        ui.item(own,R.drawable.ic_settings,"Cài đặt","Hiển thị, thông báo và bảo mật",settings);
        if (trial != null) {
            LinearLayout test = ui.card(10);
            ui.pad(test, 14, 6);
            test.setBackground(ui.shape(CREAM,20));
            ui.item(test,R.drawable.ic_wallet,"Ví TEST",trialAdmin ? "Chỉ Admin  ·  Tiền giả lập" : "Tài khoản thử  ·  Tiền giả lập",trial);
        }
        LinearLayout support = section("Mua sắm và hỗ trợ");
        ui.item(support,R.drawable.ic_head,"Trung tâm hỗ trợ","Gửi yêu cầu, xem phản hồi và hướng dẫn",tickets);
        ui.divider(support);
        ui.item(support,R.drawable.ic_search,"Tìm đơn thất lạc","Tra mã đơn và gửi yêu cầu kiểm tra",lookup);
        ui.divider(support);
        ui.item(support,R.drawable.ic_book,"Cẩm nang hoàn tiền","Hướng dẫn mua trên Shopee",guide);
        ui.divider(support);
        ui.item(support,R.drawable.ic_link,"Tra cứu trên Telegram","Xem lệnh và cách sử dụng",this::commands);
        signOut();
    }

    private void signOut() {
        TextView signOut = ui.action(ui.body,"Đăng xuất",WHITE,ERROR,this::confirmLogout);
        ui.margin(signOut,14,14,0);
    }

    private LinearLayout section(String label) {
        ui.margin(ui.text(ui.body,label,15,SOFT,true),18,17,7);
        LinearLayout card = ui.card(0);
        ui.pad(card,15,6);
        return card;
    }

    void pushControls(SettingsRows rows, LinearLayout phone, String scope) {
        if (!PairClient.ready() || scope == null) return;
        rows.toggle(phone,"Nhận thông báo trên máy","Đơn hàng, tiền hoàn và lệnh rút báo ngay cả khi không mở ứng dụng.",
                prefs.getBoolean("usb_push",true), enabled -> {
            prefs.edit().putBoolean("usb_push",enabled).apply();
            if (enabled) owner.push(scope,false);
            else owner.pushOff();
        });
        if (BuildConfig.DEBUG) rows.item(phone,R.drawable.ic_bell,GREEN,MINT,"Gửi thử 5 nhóm thông báo","",() ->
                owner.push(scope,true));
    }

    void settings(Runnable back, Runnable toggleMoney, Runnable alerts, Runnable joinTrial) {
        SettingsRows rows = new SettingsRows(ui,back);
        String email = owner.email();
        rows.identity(name(),ProfileText.maskedEmail(email),owner.verified(),this::editName);

        LinearLayout account = rows.section("Tài khoản");
        if (email != null && !email.isEmpty()) {
            rows.item(account,R.drawable.ic_mail,GOLD,CREAM,"Email đăng nhập",ProfileText.maskedEmail(email),
                    () -> ui.info("Email đăng nhập",email + (owner.verified() ?
                            "\n\nEmail đã xác minh." : "\n\nEmail chưa xác minh.")));
        }
        rows.item(account,R.drawable.ic_link,MONEY,MINT,"Telegram",ProfileText.telegram(suffix),this::linkInfo);
        if (email != null && !email.isEmpty())
            rows.item(account,R.drawable.ic_lock,INK,LIGHT,"Mật khẩu",owner.password() ? "Đặt lại" : "Dùng Google",this::password);
        rows.appearance(repaint);

        LinearLayout more = rows.section("Trong ứng dụng");
        int on = 0;
        for (Group group : GROUPS) if (groupEnabled(group.key())) on++;
        rows.item(more,R.drawable.ic_bell,GREEN,MINT,"Thông báo",InboxText.groups(on,GROUPS.size(),owner.allowed()),alerts);
        rows.toggle(more,"Ẩn số tiền",HIDE_HINT,
                hidden(),value -> { if (hidden()!=value) toggleMoney.run(); });
        rows.item(more,R.drawable.ic_shield,GREEN,MINT,"Quyền riêng tư","",this::privacy);
        rows.item(more,R.drawable.ic_help,GOLD,CREAM,"Thông tin ứng dụng",ProfileText.version(BuildConfig.VERSION_NAME),this::about);
        if (BuildConfig.DEBUG) {
            LinearLayout test = rows.section("Bản thử");
            if (joinTrial != null) rows.item(test,R.drawable.ic_wallet,GOLD,CREAM,"Kết nối Ví TEST","Mã từ Admin",joinTrial);
            rows.item(test,R.drawable.ic_eye,GOLD,CREAM,"Phòng mẫu giao diện","Dữ liệu giả",() -> ui.a.startActivity(
                    new android.content.Intent().setClassName(ui.a,"vn.daicaky.hoanphi.GalleryActivity")));
        }
        signOut();
    }

    /** Titled paragraphs, so one answer can be found without reading all of them. */
    private void privacy() {
        LinearLayout sheet = ui.sheet("Quyền riêng tư");
        paragraph(sheet,"Lưu trên máy này","Tên hiển thị, giao diện sáng hoặc tối, nhóm thông báo và chế độ ẩn số tiền. "
                + "Email được che cho tới khi bạn bấm xem.");
        paragraph(sheet,"Dùng chung với Telegram","Link và đơn hàng thuộc tài khoản Telegram đã liên kết.");
        paragraph(sheet,"Khi bạn gửi yêu cầu hỗ trợ","Quản trị viên xem được mã đơn, ngày đặt, ghi chú và ảnh bạn gửi. "
                + "Đừng gửi mật khẩu hoặc mã xác nhận.");
        paragraph(sheet,"Trên bảng xếp hạng","Khi bạn có tiền hoàn trong tháng, mọi người dùng app thấy một biệt danh ngẫu nhiên, "
                + "tổng tiền hoàn và số đơn. Tên, email, Telegram và mã đơn không hiện ở đó.");
    }

    private void paragraph(LinearLayout sheet, String title, String text) {
        ui.margin(ui.text(sheet,title,15,INK,true),0,16,3);
        ui.text(sheet,text,15,SOFT,false);
    }

    boolean groupEnabled(String key) { return prefs.getBoolean("notice_" + key, true); }

    /** The only place with the switches. Cài đặt and Thông báo both lead here. */
    void alerts(SettingsRows rows, String scope) {
        if (!owner.allowed()) {
            LinearLayout blocked = ui.card(4);
            blocked.setBackground(ui.shape(CREAM,22));
            ui.text(blocked,"Điện thoại đang chặn thông báo",16,INK,true);
            ui.margin(ui.text(blocked,"Tin mới vẫn hiện trong ứng dụng, nhưng điện thoại sẽ không báo cho bạn.",14,INK,false),0,4,12);
            ui.action(blocked,"Mở cài đặt điện thoại",WHITE,GREEN,this::phoneSettings);
        }
        LinearLayout alerts = rows.section("Nhóm tin");
        for (Group group : GROUPS) rows.toggle(alerts,group.title(),group.hint(),groupEnabled(group.key()),
                value -> prefs.edit().putBoolean("notice_"+group.key(),value).apply());
        rows.toggle(alerts,"Chấm đỏ trên chuông","Báo có tin chưa đọc trên Trang chủ.",showDot(),
                value -> prefs.edit().putBoolean("dot",value).apply());
        TextView note = ui.text(ui.body,"Tắt một nhóm để ẩn tin của nhóm đó. Bật lại thì tin cũ hiện lại. "
                + "Thông báo trên Telegram được cài riêng trong chat với bot.",13,SOFT,false);
        ui.margin(note,17,9,0);
        LinearLayout phone = rows.section("Trên điện thoại");
        pushControls(rows,phone,scope);
        rows.item(phone,R.drawable.ic_bell,GREEN,MINT,"Cài đặt của điện thoại",owner.allowed() ? "Đang bật" : "Đang chặn",this::phoneSettings);
    }

    private void phoneSettings() {
        if (!owner.phoneSettings()) ui.info("Thông báo","Mở Cài đặt của điện thoại, chọn ứng dụng CashBack Affiliate rồi bật thông báo.");
    }

    private android.app.Dialog held;
    private Runnable later;

    /** The customer is reading or typing in a sheet. A redraw would close it, so the redraw waits until the sheet is gone. */
    boolean holds(Runnable redraw) {
        if (ui.dialog == null || !ui.dialog.isShowing()) return false;
        hold();
        later = redraw;
        return true;
    }

    private void hold() {
        if (held == ui.dialog) return;
        held = ui.dialog;
        later = null;
        held.setOnDismissListener(gone -> {
            if (gone != held) return;
            Runnable redraw = later;
            held = null;
            later = null;
            if (redraw != null) redraw.run();
        });
    }

    private void editName() {
        LinearLayout sheet = ui.sheet("Tên hiển thị");
        EditText field = ui.field(sheet,"Tên trên điện thoại này","Nhập tên của bạn",android.text.InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        String known = ProfileText.known(owner.name());
        field.setText(prefs.getString("alias",known));
        field.setSelection(field.length());
        TextView note = ui.text(sheet,"Tối đa "+ProfileText.LONGEST_NAME+" ký tự. "+(known.isEmpty() ? "" : "Để trống để dùng lại tên tài khoản. ")
                + "Tên trên Google và Telegram giữ nguyên.",14,SOFT,false);
        ui.margin(note,0,4,16);
        Runnable save = () -> {
            String next = field.getText().toString().trim(), problem = ProfileText.aliasProblem(next);
            if (!problem.isEmpty()) { ui.problem(field,problem); return; }
            String alias = ProfileText.alias(next,owner.name());
            if (alias == null) prefs.edit().remove("alias").apply();
            else prefs.edit().putString("alias",alias).apply();
            ui.close();
            repaint.run();
        };
        field.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_DONE);
        field.setOnEditorActionListener((view,id,event) -> { save.run(); return true; });
        ui.primary(sheet,"Lưu tên",save);
    }

    private void password() {
        String email = ProfileText.maskedEmail(owner.email());
        if (!owner.password()) {
            ui.info("Mật khẩu","Bạn đăng nhập bằng Google nên ứng dụng không giữ mật khẩu nào. "
                    + "Muốn đổi mật khẩu, hãy vào phần bảo mật của tài khoản Google.");
            return;
        }
        LinearLayout sheet = ui.sheet("Đặt lại mật khẩu");
        TextView text = ui.text(sheet,"CashBack Affiliate sẽ gửi thư tới "+email+". Bấm liên kết trong thư để đặt mật khẩu mới.",15,INK,false);
        ui.margin(text,0,14,16);
        TextView notice = ui.notice(sheet);
        android.app.Dialog dialog = ui.dialog;
        BusyButton[] send = new BusyButton[1];
        TextView[] cancel = new TextView[1];
        send[0] = new BusyButton(ui,sheet,"Gửi thư đặt lại mật khẩu",0,true,() -> {
            ui.tell(notice,"",Tone.OUT);
            send[0].busy("Đang gửi thư…");
            owner.reset(code -> {
                AuthForm.Issue issue = AuthForm.failure(AuthForm.Page.RESET,false,code);
                String problem = issue == null ? "" : issue.message();
                String sent = "Đã gửi thư tới "+email+". Thư thường đến trong vài phút. Hãy xem cả thư rác.";
                if (ui.dialog != dialog || !dialog.isShowing()) {
                    // The sheet was closed while waiting. The customer still has to hear the result.
                    Toast.makeText(ui.a,problem.isEmpty() ? sent : problem,Toast.LENGTH_LONG).show();
                    return;
                }
                send[0].idle();
                if (!problem.isEmpty()) { ui.tell(notice,problem,Tone.DANGER); return; }
                text.setVisibility(android.view.View.GONE);
                ui.margin(notice,0,14,4);
                send[0].view.setVisibility(android.view.View.GONE);
                ui.tell(notice,sent,Tone.OUT);
                cancel[0].setText("Xong");
            });
        });
        cancel[0] = ui.action(sheet,"Hủy",LIGHT,GREEN,ui::close);
        ui.margin(cancel[0],0,8,0);
    }

    private void linkInfo() {
        LinearLayout sheet = ui.sheet("Liên kết Telegram");
        ui.pair(sheet,"Tài khoản",ProfileText.telegram(suffix),INK);
        ui.text(sheet,"Ứng dụng và bot Hoàn phí Đại Ca Kỳ dùng chung link, đơn hàng và số dư của bạn.",15,INK,false);
        paragraph(sheet,"Muốn gỡ liên kết?","Sao chép lệnh, gửi trong chat riêng với bot rồi bấm Gỡ liên kết trong 5 phút.");
        ui.margin(ui.text(sheet,"Tài khoản nhận tiền đã lưu sẽ bị xóa. Lịch sử và số dư vẫn được giữ, "
                + "bạn cần liên kết lại để xem trên ứng dụng.",15,SOFT,false),0,8,16);
        Runnable[] copied = new Runnable[1];
        ui.action(sheet,"Sao chép lệnh /unpair",LIGHT,GREEN,() -> { owner.copy("/unpair"); copied[0].run(); });
        copied[0] = afterCopy(sheet,() -> "/unpair");
    }

    /** What to do with a copied command, shown inside the sheet once there is one. */
    private Runnable afterCopy(LinearLayout sheet, java.util.function.Supplier<String> command) {
        TextView notice = ui.notice(sheet);
        ui.margin(notice,0,12,0);
        Runnable telegram = owner.telegram();
        TextView open = telegram == null ? null : ui.primary(sheet,"Mở Telegram",telegram);
        if (open != null) { ui.margin(open,0,12,0); open.setVisibility(android.view.View.GONE); }
        return () -> {
            if (open != null) open.setVisibility(android.view.View.VISIBLE);
            ui.tell(notice,"Đã sao chép "+command.get()+". Dán vào chat riêng với bot.",Tone.OUT);
        };
    }

    void calculation(int rate) {
        LinearLayout sheet = ui.sheet("Cách tính tiền hoàn");
        if (rate <= 0) {
            ui.margin(ui.text(sheet,rate < 0 ? "Chưa tải được tỷ lệ của bạn. Hãy tải lại trang rồi mở lại mục này."
                    : "Tỷ lệ của bạn đang là 0%. Link tạo lúc này sẽ không có tiền hoàn.",15,INK,false),0,14,0);
        } else {
            // Made-up figures, so they stay readable while the customer hides their own money.
            ProfileText.Split sum = ProfileText.split(10_000,rate);
            ui.margin(ui.text(sheet,"Ví dụ một đơn có 10.000 đ hoa hồng sau phí trung gian:",15,INK,false),0,14,10);
            LinearLayout box = ui.column(sheet);
            box.setBackground(ui.shape(LIGHT,16));
            ui.pad(box,14,6);
            ui.pair(box,"Tỷ lệ của bạn",ShopeeLink.percent(rate),INK);
            ui.pair(box,"Phần của bạn",OrderText.amount(sum.share(),false),INK);
            ui.pair(box,"Phí dịch vụ 2%",OrderText.deduction(sum.service(),false),INK);
            ui.pair(box,"Thuế tạm trừ 10%",OrderText.deduction(sum.tax(),false),INK);
            ui.divider(box);
            ui.pair(box,"Bạn nhận",OrderText.amount(sum.refund(),false),INK);
        }
        paragraph(sheet,"Cần biết","Tỷ lệ được giữ theo lúc tạo link. Thuế tạm trừ là khoản dự phòng cho thuế thu nhập cá nhân. Mỗi bước làm tròn đến đồng.");
        ui.margin(ui.text(sheet,"Hoa hồng hiện lúc tạo link là toàn bộ hoa hồng của sản phẩm, chưa qua các bước này. "
                + "Đơn hủy không được hoàn, và số dự kiến có thể đổi khi Shopee cập nhật báo cáo.",15,SOFT,false),0,8,0);
    }

    private void commands() {
        LinearLayout sheet = ui.sheet("Tra cứu trên Telegram");
        ui.margin(ui.text(sheet,"Bấm để sao chép lệnh, rồi gửi trong chat riêng với bot Hoàn phí Đại Ca Kỳ.",15,SOFT,false),0,12,8);
        String[] last = {""};
        Runnable[] copied = new Runnable[1];
        java.util.function.Consumer<String> copy = command -> { last[0] = command; owner.copy(command); copied[0].run(); };
        command(sheet,R.drawable.ic_link,"Link đã tạo","/history",copy);
        command(sheet,R.drawable.ic_box,"Đơn của tôi","/orders",copy);
        command(sheet,R.drawable.ic_wallet,"Ví của tôi","/balance",copy);
        command(sheet,R.drawable.ic_help,"Hướng dẫn của bot","/help",copy);
        copied[0] = afterCopy(sheet,() -> last[0]);
    }

    private void command(LinearLayout sheet, int picture, String title, String command, java.util.function.Consumer<String> copy) {
        LinearLayout row = ui.row(sheet);
        ui.pad(row,0,8);
        ui.click(row,() -> copy.accept(command));
        row.setContentDescription("Sao chép lệnh "+command+", "+title);
        ImageView icon = ui.icon(row,picture,44,GREEN);
        icon.setBackground(ui.shape(MINT,14));
        ui.pad(icon,10,10);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.margin(words,10,0,0);
        ui.text(words,title,15,INK,true);
        ui.text(words,command,13,SOFT,false);
        ui.margin(ui.icon(row,R.drawable.ic_copy,20,SOFT),6,0,0);
    }

    private void about() {
        ui.info("CashBack Affiliate","Phiên bản "+ProfileText.version(BuildConfig.VERSION_NAME)+"\n\n"
                + "Tạo link Shopee, theo dõi đơn hàng và rút tiền hoàn. Cần giúp đỡ, hãy vào Hồ sơ → Trung tâm hỗ trợ."
                + (BuildConfig.DEBUG ? "\n\nBản thử dành cho người phát triển." : ""));
    }

    private void confirmLogout() {
        LinearLayout sheet = ui.sheet("Đăng xuất?");
        ui.margin(ui.text(sheet, "Bạn sẽ cần đăng nhập lại trên máy này. Link chưa gửi sẽ bị xóa khỏi ô nhập. "
                + "Liên kết Telegram, lịch sử link và đơn hàng vẫn được giữ.", 15, INK, false), 0, 14, 18);
        ui.action(sheet, "Đăng xuất", ERROR, WHITE, logout);
        ui.margin(ui.action(sheet, "Hủy", LIGHT, GREEN, ui::close), 0, 8, 0);
    }
}
