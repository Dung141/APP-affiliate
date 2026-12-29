package vn.daicaky.hoanphi;

import android.content.SharedPreferences;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;
import java.util.function.Function;
import org.json.JSONArray;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.GalleryPayout.*;

/** Hồ sơ, Cài đặt and Thông báo of one made-up customer. Nothing here reaches Firebase or the server. */
final class GalleryProfile {
    private static final String NAME = "Tên trên điện thoại này", SETTINGS = "tap:Cài đặt", SEND = "tap:Gửi thư đặt lại mật khẩu", PASSWORD = "tap:Mật khẩu", INBOX = "tap:Thông báo",
            CUSTOM = "tap:Tùy chỉnh thông báo";

    static GalleryActivity.Group group() {
        List<GalleryActivity.Scene> s = new ArrayList<>();
        scene(s,"profile/try","Hồ sơ, Cài đặt và Thông báo (bấm tự do)",Host::new);
        scene(s,"profile/home","Hồ sơ",Host::new);
        scene(s,"profile/end","Hồ sơ, cuối trang",Host::new,"scroll:end");
        scene(s,"profile/hidden","Hồ sơ khi ẩn số tiền",a -> new Host(a).conceal());
        scene(s,"profile/zero","Tỷ lệ hoàn 0%",a -> new Host(a).rate(0));
        scene(s,"profile/loading","Hồ sơ đang tải",a -> new Host(a).rate(-1).loading());
        scene(s,"profile/offline","Hồ sơ khi mất mạng",a -> new Host(a).rate(-1).warn(ServerText.OFFLINE));
        scene(s,"profile/stale","Mất mạng khi đã có dữ liệu",a -> new Host(a).warn(ServerText.OFFLINE));
        scene(s,"profile/long","Tên dài, chưa có email",a -> new Host(a).person("Nguyễn Hoàng Thiên Ân Phúc Bảo Khánh",null,false,false));
        scene(s,"profile/calc","Cách tính tiền hoàn",Host::new,"tap:Cách tính tiền hoàn");
        scene(s,"profile/calchidden","Cách tính khi ẩn số tiền",a -> new Host(a).conceal(),"tap:Cách tính tiền hoàn");
        scene(s,"profile/calczero","Cách tính khi tỷ lệ 0%",a -> new Host(a).rate(0),"tap:Cách tính tiền hoàn");
        scene(s,"profile/telegram","Liên kết Telegram",Host::new,"tap:Telegram");
        scene(s,"profile/unpair","Vừa sao chép lệnh gỡ liên kết",Host::new,"tap:Telegram","tap:Sao chép lệnh /unpair","wait:2600");
        scene(s,"profile/commands","Tra cứu trên Telegram",Host::new,"scroll:end","tap:Tra cứu trên Telegram");
        scene(s,"profile/command","Vừa sao chép một lệnh",Host::new,"scroll:end","tap:Tra cứu trên Telegram","tap:Đơn của tôi","wait:2600");
        scene(s,"profile/notelegram","Sao chép lệnh khi máy chưa cài Telegram",a -> new Host(a).alone(),"scroll:end","tap:Tra cứu trên Telegram","tap:Đơn của tôi","wait:2600");
        scene(s,"profile/logout","Hỏi trước khi đăng xuất",Host::new,"scroll:end","tap:Đăng xuất");
        scene(s,"name/form","Đổi tên hiển thị",Host::new,"tap:Sửa tên");
        scene(s,"name/wrong","Tên có ký tự @",Host::new,"tap:Sửa tên","type:"+NAME+"=an@example.com","tap:Lưu tên");
        scene(s,"name/long","Tên quá 36 ký tự",Host::new,"tap:Sửa tên","type:"+NAME+"=Nguyễn Hoàng Thiên Ân Phúc Bảo Khánh Minh","tap:Lưu tên");
        scene(s,"name/saved","Vừa lưu tên mới",Host::new,"tap:Sửa tên","type:"+NAME+"=An săn sale","tap:Lưu tên");
        scene(s,"name/held","Dữ liệu tải xong khi đang gõ tên, chữ vẫn còn",a -> new Host(a).refreshSoon(),"tap:Sửa tên","type:"+NAME+"=An săn sale","wait:2200");
        scene(s,"calc/held","Dữ liệu tải xong khi đang đọc Cách tính, bảng vẫn mở",a -> new Host(a).refreshSoon(),"tap:Cách tính tiền hoàn","wait:2200");
        scene(s,"calc/after","Đóng bảng thì trang mới cập nhật",a -> new Host(a).warn(ServerText.OFFLINE).refreshSoon(),"tap:Cách tính tiền hoàn","wait:2200","back:","wait:600");
        scene(s,"settings/home","Cài đặt",Host::new,SETTINGS);
        scene(s,"settings/middle","Cài đặt, giữa trang",Host::new,SETTINGS,"scroll:GIAO DIỆN");
        scene(s,"settings/end","Cài đặt, cuối trang",Host::new,SETTINGS,"scroll:end");
        scene(s,"settings/google","Cài đặt khi chỉ đăng nhập bằng Google",a -> new Host(a).person("An Nguyễn","an@example.com",true,false),SETTINGS);
        scene(s,"settings/nopassword","Bấm Mật khẩu khi chỉ dùng Google",a -> new Host(a).person("An Nguyễn","an@example.com",true,false),SETTINGS,PASSWORD);
        scene(s,"settings/alerts","Mở Tùy chỉnh thông báo từ Cài đặt",a -> new Host(a).off("orders","money"),SETTINGS,INBOX);
        scene(s,"settings/email","Email đăng nhập",Host::new,SETTINGS,"tap:Email đăng nhập");
        scene(s,"settings/privacy","Quyền riêng tư",Host::new,SETTINGS,"scroll:end","tap:Quyền riêng tư");
        scene(s,"settings/about","Thông tin ứng dụng",Host::new,SETTINGS,"scroll:end","tap:Thông tin ứng dụng");
        scene(s,"reset/ask","Hỏi trước khi gửi thư đặt lại mật khẩu",Host::new,SETTINGS,PASSWORD);
        scene(s,"reset/going","Đang gửi thư",a -> new Host(a).says(null),SETTINGS,PASSWORD,SEND);
        scene(s,"reset/done","Đã gửi thư",Host::new,SETTINGS,PASSWORD,SEND,"wait:500");
        scene(s,"reset/failed","Gửi thư khi mất mạng",a -> new Host(a).says("NETWORK"),SETTINGS,PASSWORD,SEND,"wait:500");
        scene(s,"reset/closed","Đóng bảng khi đang gửi, vẫn báo kết quả",a -> new Host(a).says("NETWORK").slow(),SETTINGS,PASSWORD,SEND,"back:","wait:1400");
        scene(s,"inbox/all","Thông báo",Host::new,INBOX);
        scene(s,"inbox/end","Thông báo, cuối trang",Host::new,INBOX,"scroll:end");
        scene(s,"inbox/hidden","Thông báo khi ẩn số tiền",a -> new Host(a).conceal(),INBOX);
        scene(s,"inbox/loading","Mở Thông báo lần đầu, đang tải",a -> new Host(a).empty().loading(),INBOX);
        scene(s,"inbox/reload","Đang tải lại, vẫn còn tin cũ",a -> new Host(a).loading(),INBOX);
        scene(s,"inbox/offline","Mở lần đầu khi mất mạng",a -> new Host(a).empty().warn(ServerText.OFFLINE),INBOX);
        scene(s,"inbox/stale","Tải lại bị mất mạng, vẫn còn tin cũ",a -> new Host(a).warn(ServerText.OFFLINE),INBOX);
        scene(s,"inbox/unread","Chỉ xem tin chưa đọc",Host::new,INBOX,"tap:Chưa đọc (4)");
        scene(s,"inbox/read","Vừa bấm Đọc tất cả",Host::new,INBOX,"tap:Đọc tất cả");
        scene(s,"inbox/none","Chưa có tin nào",a -> new Host(a).feed(0),INBOX);
        scene(s,"inbox/off","Đã tắt mọi nhóm tin",a -> new Host(a).off("orders","status","money","payout","trial"),INBOX);
        scene(s,"inbox/partly","Tắt vài nhóm, không còn tin nào hiện",a -> new Host(a).feed(1).off("orders","money"),INBOX);
        scene(s,"inbox/select","Chọn nhiều, chưa chọn tin nào",Host::new,INBOX,"tap:Chọn");
        scene(s,"inbox/selected","Đã chọn hai tin",Host::new,INBOX,"tap:Chọn","tap:Rút tiền","tap:Đã ghi nhận đơn");
        scene(s,"inbox/every","Chọn tất cả",Host::new,INBOX,"tap:Chọn","tap:Chọn tất cả");
        scene(s,"inbox/undone","Hoàn tác sau khi xóa",Host::new,INBOX,"tap:Chọn","tap:Chọn tất cả","tap:Xóa 9 thông báo","tap:Hoàn tác");
        scene(s,"inbox/deleted","Vừa xóa hai tin",Host::new,INBOX,"tap:Chọn","tap:Rút tiền","tap:Đã ghi nhận đơn","tap:Xóa 2 thông báo");
        scene(s,"inbox/cleared","Vừa xóa hết",Host::new,INBOX,"tap:Chọn","tap:Chọn tất cả","tap:Xóa 9 thông báo");
        scene(s,"inbox/opening","Đang mở đơn từ thông báo ở cuối trang",a -> new Host(a).stuck(),INBOX,"scroll:end","tap:Đơn mua đã hoàn thành");
        scene(s,"inbox/gone","Đơn trong thông báo không còn trong báo cáo",a -> new Host(a).fail(410),INBOX,"scroll:end","tap:Đơn mua đã hoàn thành","wait:600");
        scene(s,"inbox/lost","Mở đơn từ thông báo bị mất mạng",a -> new Host(a).fail(0),INBOX,"scroll:end","tap:Đơn mua đã hoàn thành","wait:600");
        scene(s,"alerts/late","Đang ở Tùy chỉnh thì tin tải xong, trang vẫn giữ nguyên",a -> new Host(a).late(),SETTINGS,INBOX,"wait:3000");
        scene(s,"alerts/home","Tùy chỉnh thông báo",Host::new,INBOX,CUSTOM);
        scene(s,"alerts/end","Tùy chỉnh thông báo, cuối trang",Host::new,INBOX,CUSTOM,"scroll:end");
        scene(s,"alerts/blocked","Điện thoại đang chặn thông báo",a -> new Host(a).blocked(),INBOX,CUSTOM);
        return new GalleryActivity.Group("Hồ sơ, Cài đặt và Thông báo",s);
    }

    private static void scene(List<GalleryActivity.Scene> scenes, String key, String title,
                              Function<GalleryActivity,GalleryActivity.Screen> open, String... steps) {
        scenes.add(new GalleryActivity.Scene(key,title,open,steps));
    }

    /** Plays the part of LinkHome for these three pages. */
    private static final class Host implements GalleryActivity.Screen, ProfilePanel.Owner {
        private final GalleryActivity a;
        private ProfilePanel profile;
        private NoticePanel inbox;
        private String page = "profile", name = "An Nguyễn", email = "an@example.com", says = "", warning = "";
        private boolean verified = true, password = true, loading, blocked, stuck, alone, slow, filled = true;
        private String from = "profile";
        private int rate = 8000, size = 9, fail = -1;

        Host(GalleryActivity a) {
            this.a = a;
            for (String file : new String[]{"profile_mau","inbox_read"}) a.getSharedPreferences(file,0).edit().clear().commit();
            a.getSharedPreferences("inbox_read",0).edit().putStringSet("mau",java.util.Set.of("106","105","104","103","payout-1")).commit();
        }

        Host rate(int value) { rate = value; return this; }
        Host loading() { loading = true; return this; }
        Host warn(String text) { warning = text; return this; }
        Host empty() { filled = false; return this; }
        Host feed(int rows) { size = rows; return this; }
        Host says(String code) { says = code; return this; }
        Host blocked() { blocked = true; return this; }
        Host slow() { slow = true; return this; }
        Host alone() { alone = true; return this; }
        Host fail(int status) { fail = status; return this; }
        Host refreshSoon() { a.later(this::refresh,1500); return this; }
        /** The first answer arrives while the customer is already somewhere else. */
        Host late() {
            filled = false;
            loading = true;
            a.later(() -> { loading = false; inbox.receive(answer(size),"mau"); redraw(); },3500);
            return this;
        }
        Host stuck() { stuck = true; return this; }
        Host conceal() { preferences().edit().putBoolean("hidden",true).commit(); return this; }
        Host off(String... groups) {
            SharedPreferences.Editor edit = preferences().edit();
            for (String group : groups) edit.putBoolean("notice_"+group,false);
            edit.commit();
            return this;
        }
        Host person(String name, String email, boolean verified, boolean password) {
            this.name = name; this.email = email; this.verified = verified; this.password = password;
            return this;
        }

        private void start() {
            profile = new ProfilePanel(a.ui,this,"0123",() -> { a.said("đăng xuất"); a.index(); },this::redraw);
            inbox = new NoticePanel(a.ui,this::back,this::refresh,() -> a.said("mở Đơn hàng"),this::order,profile,
                    id -> a.said("mở Ví TEST"),() -> a.said("mở Trung tâm hỗ trợ"),() -> a.said("mở Ví"),(form,id) -> a.said("mở lệnh L"+id));
            if (filled) inbox.receive(answer(size),"mau");
        }

        private void redraw() {
            // As LinkHome.render does while the customer types.
            if (!page.equals("inbox") && profile.holds(this::redraw)) return;
            int y = a.ui.scroll.getScrollY();
            a.draw();
            a.ui.scroll.post(() -> a.ui.scroll.scrollTo(0,y));
        }

        private void toggle() { profile.hidden(!profile.hidden()); if (!page.equals("settings")) a.draw(); }
        private void open(String next) {
            if (next.equals("inbox")) { from = page; inbox.resetView(); }
            page = next;
            a.draw();
        }
        private void alerts() { from = page; page = "inbox"; inbox.openAlerts(); a.draw(); }

        private void refresh() {
            loading = true;
            warning = "";
            redraw();
            a.later(() -> { loading = false; rate = 8000; inbox.receive(answer(size),"mau"); redraw(); });
        }

        private void order(String event) {
            loading = true;
            redraw();
            if (!stuck) a.later(() -> {
                loading = false;
                if (fail < 0) inbox.read(event);
                else if (fail == 410) inbox.drop(event);
                redraw();
                if (fail < 0) a.said("mở chi tiết đơn");
                else a.ui.info("Chưa mở được đơn hàng",ServerText.order(fail,"thông báo"));
            });
        }

        @Override public void render() {
            if (profile == null) start();
            a.ui.nav.removeAllViews();
            a.findViewById(R.id.navFrame).setVisibility(android.view.View.GONE);
            if (page.equals("inbox")) inbox.render(loading,warning,profile.hidden());
            else if (page.equals("settings")) profile.settings(this::back,this::toggle,this::alerts,null);
            else profile.render(rate,loading,warning,this::refresh,() -> a.said("mở Cẩm nang"),inbox.summary(),() -> open("inbox"),
                    () -> a.said("mở Tìm đơn thất lạc"),() -> a.said("mở Trung tâm hỗ trợ"),() -> open("settings"),
                    () -> a.said("mở Tài khoản nhận tiền"),null,false,profile.hidden() ? "Đang ẩn số tiền" : "+185.000 đ · 6 đơn",
                    () -> a.said("mở Thành tích"));
        }

        @Override public void back() {
            if (page.equals("inbox") && inbox.backInside()) return;
            if (page.equals("profile")) a.index();
            else open(page.equals("inbox") ? from : "profile");
        }

        @Override public SharedPreferences preferences() { return a.getSharedPreferences("profile_mau",0); }
        @Override public String name() { return name; }
        @Override public String email() { return email; }
        @Override public boolean verified() { return verified; }
        @Override public boolean password() { return password; }
        @Override public void reset(Consumer<String> done) {
            if (says == null) return;
            a.later(() -> { String code = says; says = ""; done.accept(code); },slow ? 1500 : 350);
        }
        @Override public void push(String scope, boolean test) { a.said(test ? "gửi thử" : "bật thông báo qua USB"); }
        @Override public void pushOff() { a.said("tắt thông báo qua USB"); }
        /** The clipboard belongs to the person trying this out. */
        @Override public void copy(String command) { a.said("không chép gì vào máy"); }
        @Override public Runnable telegram() { return alone ? null : () -> a.said("mở Telegram"); }
        @Override public boolean allowed() { return !blocked; }
        @Override public boolean phoneSettings() { a.said("mở cài đặt thông báo của máy"); return true; }
    }

    /** The newest rows first, as the server sends them. */
    static JSONObject answer(int rows) {
        long now = System.currentTimeMillis()/1000, day = 86_400;
        JSONArray orders = new JSONArray(), payouts = new JSONArray(), trials = new JSONArray();
        order(orders,rows,109,"new","paid",null,now-600,"X7K2QP","Tai nghe Bluetooth chống ồn, pin 40 giờ");
        order(orders,rows,108,"settled","completed",24_500L,now-3_000,"M3T8RA","Bình giữ nhiệt inox 500 ml");
        order(orders,rows,107,"commission","paid",18_200L,now-9_000,"B5NC8Y","Áo thun cotton cổ tròn");
        order(orders,rows,106,"status","cancelled",null,now-day-4_000,"JH3EFQ","Đèn bàn học chống cận");
        order(orders,rows,105,"amount","completed",12_000L,now-day-9_000,"K9PLWZ","Kem chống nắng 50 ml");
        order(orders,rows,104,"approved","completed",31_000L,now-3*day,"T4VDUM","Ba lô laptop 15 inch");
        order(orders,rows,103,"status","completed",9_500L,now-5*day,"C6GXSN","Ốp lưng trong suốt");
        if (rows > 1) {
            payouts.put(step(3,87,"declined",100_000,now-1_800));
            payouts.put(step(2,87,"processing",100_000,now-5_400));
            payouts.put(step(1,86,"paid",50_000,now-2*day));
        }
        return object("notifications",orders,"payout_updates",payouts,"test_updates",trials,
                "balance",object("last_sync_at",now-900,"sync_failed",false));
    }

    private static void order(JSONArray list, int limit, long id, String kind, String purchase, Long amount, long when, String code, String product) {
        if (list.length() >= limit) return;
        list.put(object("event_id",id,"kind",kind,"settled",kind.equals("settled"),"purchase",purchase,
                "amount",amount == null ? JSONObject.NULL : amount,"happened",when,"suffix",code,"order_ref",code,"product",product));
    }

    private static JSONObject step(long event, long id, String state, long amount, long when) {
        JSONObject row = payout(id,state,amount,when-3_600);
        set(row,"event",event);
        set(row,"transition",state);
        set(row,"happened",when);
        return row;
    }
}
