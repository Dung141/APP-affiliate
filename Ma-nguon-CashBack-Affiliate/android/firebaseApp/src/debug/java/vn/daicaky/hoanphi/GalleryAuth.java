package vn.daicaky.hoanphi;

import android.view.View;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.GalleryPayout.*;
import static vn.daicaky.hoanphi.Ui.*;

/** Sign-in and the Telegram link. Nothing here reaches Firebase, Google or the server. */
final class GalleryAuth {
    private static final String MAIL = "type:Email=an@example.com", SECRET = "type:Mật khẩu=mat-khau-mau",
            NEW = "type:Tạo mật khẩu=mat-khau-mau",
            REPEAT = "type:Nhập lại mật khẩu=mat-khau-mau", GO = "tap:Đăng nhập", JOIN = "tap:Tạo tài khoản",
            SEND = "tap:Gửi thư đặt lại mật khẩu", GOOGLE = "tap:Tiếp tục với Google";

    static GalleryActivity.Group group() {
        List<GalleryActivity.Scene> scenes = new ArrayList<>();
        scene(scenes,"auth/try","Đi hết luồng đăng nhập và liên kết (bấm tự do)",Host::new);
        scene(scenes,"auth/login","Đăng nhập",Host::new);
        scene(scenes,"auth/shared","Đăng nhập khi vừa chia sẻ link",a -> new Host(a).shared());
        scene(scenes,"auth/empty","Đăng nhập khi chưa nhập gì",Host::new,GO);
        scene(scenes,"auth/nopassword","Chưa nhập mật khẩu",Host::new,MAIL,GO);
        scene(scenes,"auth/busy","Đang đăng nhập",a -> new Host(a).says(null),MAIL,SECRET,GO);
        scene(scenes,"auth/wrong","Sai email hoặc mật khẩu",a -> new Host(a).says("ERROR_INVALID_CREDENTIAL"),MAIL,SECRET,GO,"wait:700");
        scene(scenes,"auth/offline","Đăng nhập khi mất mạng",a -> new Host(a).says("NETWORK"),MAIL,SECRET,GO,"wait:700");
        scene(scenes,"auth/many","Thử quá nhiều lần",a -> new Host(a).says("TOO_MANY"),MAIL,SECRET,GO,"wait:700");
        scene(scenes,"auth/disabled","Tài khoản bị khóa đăng nhập",a -> new Host(a).says("ERROR_USER_DISABLED"),MAIL,SECRET,GO,"wait:700");
        scene(scenes,"google/busy","Đang mở Google",a -> new Host(a).says(null),GOOGLE);
        scene(scenes,"google/none","Máy chưa có tài khoản Google",a -> new Host(a).says("GOOGLE_NONE"),GOOGLE,"wait:700");
        scene(scenes,"google/closed","Không mở được Google",a -> new Host(a).says("GOOGLE_OPEN"),GOOGLE,"wait:700");
        scene(scenes,"google/refused","Google không xác nhận được",a -> new Host(a).says("ERROR_INVALID_CREDENTIAL"),GOOGLE,"wait:700");
        scene(scenes,"google/exists","Email đã đăng ký bằng mật khẩu",a -> new Host(a).says("ERROR_ACCOUNT_EXISTS_WITH_DIFFERENT_CREDENTIAL"),GOOGLE,"wait:700");
        scene(scenes,"join/form","Tạo tài khoản",a -> new Host(a).open(AuthForm.Page.REGISTER));
        scene(scenes,"join/short","Mật khẩu quá ngắn",a -> new Host(a).open(AuthForm.Page.REGISTER),MAIL,"type:Tạo mật khẩu=abc",JOIN);
        scene(scenes,"join/differs","Nhập lại mật khẩu chưa khớp",a -> new Host(a).open(AuthForm.Page.REGISTER),MAIL,NEW,"type:Nhập lại mật khẩu=khac",JOIN);
        scene(scenes,"join/exists","Email đã có tài khoản",a -> new Host(a).open(AuthForm.Page.REGISTER).says("ERROR_EMAIL_ALREADY_IN_USE"),MAIL,NEW,REPEAT,JOIN,"wait:700");
        scene(scenes,"join/weak","Mật khẩu dễ đoán",a -> new Host(a).open(AuthForm.Page.REGISTER).says("ERROR_WEAK_PASSWORD"),MAIL,NEW,REPEAT,JOIN,"wait:700");
        scene(scenes,"join/busy","Đang tạo tài khoản",a -> new Host(a).open(AuthForm.Page.REGISTER).says(null),MAIL,NEW,REPEAT,JOIN);
        scene(scenes,"reset/form","Quên mật khẩu",a -> new Host(a).open(AuthForm.Page.RESET));
        scene(scenes,"reset/empty","Quên mật khẩu, chưa nhập email",a -> new Host(a).open(AuthForm.Page.RESET),SEND);
        scene(scenes,"reset/busy","Đang gửi thư",a -> new Host(a).open(AuthForm.Page.RESET).says(null),MAIL,SEND);
        scene(scenes,"reset/offline","Gửi thư khi mất mạng",a -> new Host(a).open(AuthForm.Page.RESET).says("NETWORK"),MAIL,SEND,"wait:700");
        scene(scenes,"reset/sent","Đã gửi thư",a -> new Host(a).open(AuthForm.Page.RESET),MAIL,SEND,"wait:700");
        scene(scenes,"reset/rebuilt","Đã gửi thư, sau khi xoay máy",a -> new Host(a).rebuilt());
        scene(scenes,"auth/signedout","Vừa đăng xuất, Google chưa quên tài khoản",a -> new Host(a).signedOut(),"wait:700");

        scene(scenes,"pair/loading","Vừa mở ứng dụng, đang kiểm tra",a -> new Host(a).telegram("unlinked").mute());
        scene(scenes,"pair/start","Chưa liên kết Telegram",a -> new Host(a).telegram("unlinked"),"wait:500");
        scene(scenes,"pair/creating","Đang tạo mã",a -> new Host(a).telegram("unlinked").fail("POST",null),"wait:500","tap:Liên kết Telegram");
        scene(scenes,"pair/code","Đã có mã",a -> new Host(a).telegram("unlinked"),"wait:500","tap:Liên kết Telegram","wait:600");
        scene(scenes,"pair/copied","Vừa sao chép lệnh",a -> new Host(a).telegram("unlinked"),"wait:500","tap:Liên kết Telegram","wait:600","tap:Sao chép lệnh","wait:2600");
        scene(scenes,"pair/confirm","Bot đang chờ xác nhận",a -> new Host(a).telegram("confirm"),"wait:500");
        scene(scenes,"pair/replaced","Lệnh được thay từ máy khác, số đối chiếu đổi theo",a -> new Host(a).telegram("confirm").replaced(),"wait:500","tap:Kiểm tra liên kết","wait:600");
        scene(scenes,"pair/crossed","Bấm Hủy đúng lúc lệnh vừa được thay từ máy khác",a -> new Host(a).telegram("confirm").replaced().crossed(),"wait:900","tap:Hủy lệnh này","wait:900");
        scene(scenes,"pair/strange","Trả lời lạ từ máy chủ, lệnh vẫn còn",a -> new Host(a).telegram("unlinked").fail("again",200),"wait:500","tap:Liên kết Telegram","wait:600","tap:Kiểm tra liên kết","wait:600","tap:Sao chép lệnh","wait:2600");
        scene(scenes,"pair/lost","Mở lại ứng dụng, lệnh cũ không còn",a -> new Host(a).telegram("pending"),"wait:500");
        scene(scenes,"pair/expired","Mã hết hạn",a -> new Host(a).telegram("unlinked").lasts(2),"wait:500","tap:Liên kết Telegram","wait:3600");
        scene(scenes,"pair/recheck","Kiểm tra lại bị mất mạng khi đang có mã",a -> new Host(a).telegram("unlinked").fail("again",0),"wait:500","tap:Liên kết Telegram","wait:600","tap:Kiểm tra liên kết","wait:600");
        scene(scenes,"pair/recovered","Có mạng trở lại, cảnh báo tự biến mất",a -> new Host(a).telegram("unlinked").fail("again",0),"wait:500","tap:Liên kết Telegram","wait:600","tap:Kiểm tra liên kết","wait:9500");
        scene(scenes,"pair/cancelfail","Hủy mã bị mất mạng",a -> new Host(a).telegram("unlinked").fail("DELETE",0),"wait:500","tap:Liên kết Telegram","wait:600","scroll:end","tap:Hủy lệnh này","wait:600");
        scene(scenes,"pair/createfail","Tạo mã bị mất mạng",a -> new Host(a).telegram("unlinked").fail("POST",0),"wait:500","tap:Liên kết Telegram","wait:600");
        scene(scenes,"pair/many","Tạo mã quá nhiều lần",a -> new Host(a).telegram("unlinked").fail("POST",429),"wait:500","tap:Liên kết Telegram","wait:600");
        scene(scenes,"pair/offline","Mất mạng lúc mở ứng dụng",a -> new Host(a).telegram("unlinked").fail("GET",0),"wait:600");
        scene(scenes,"pair/session","Phiên đăng nhập hết hạn",a -> new Host(a).telegram("unlinked").fail("GET",401),"wait:600");
        scene(scenes,"pair/unavailable","Máy chủ chưa sẵn sàng",a -> new Host(a).telegram("unlinked").fail("GET",503),"wait:600");
        scene(scenes,"pair/locked","Tài khoản bị khóa",a -> new Host(a).telegram("unlinked").fail("GET",423),"wait:600");
        return new GalleryActivity.Group("Đăng nhập và liên kết Telegram",scenes);
    }

    private static void scene(List<GalleryActivity.Scene> scenes, String key, String title,
                              java.util.function.Function<GalleryActivity,GalleryActivity.Screen> open, String... steps) {
        scenes.add(new GalleryActivity.Scene(key,title,open,steps));
    }

    /** One made-up customer. Every wait can be left with Back. */
    private static final class Host implements GalleryActivity.Screen, AuthPanel.Gate, PairPanel.Server {
        private final GalleryActivity a;
        private final ShopeeLink.Draft draft = new ShopeeLink.Draft();
        private final AuthPanel panel;
        private AuthForm.Page first = AuthForm.Page.LOGIN;
        private PairPanel pairing;
        private boolean mute, account, out, closed;
        /** What the next request is told: empty for success, null for no answer. */
        private String says = "", failing = "", state = "unlinked", check = "";
        private Integer failure = 200;
        private int lasts = 272, issued;
        private boolean replaced, rebuilt;

        Host(GalleryActivity a) {
            this.a = a;
            panel = new AuthPanel(a.ui,draft,this,this::leave);
        }

        Host says(String code) { says = code; return this; }
        Host open(AuthForm.Page page) { first = page; return this; }
        Host shared() { draft.text = "https://s.shopee.vn/mau123"; return this; }
        Host signedOut() { out = true; return this; }
        Host telegram(String start) { account = true; state = start; check = "482915"; return this; }
        Host replaced() { replaced = true; return this; }
        /** A quiet look starts just before the customer presses something. */
        Host crossed() { a.ui.body.postDelayed(() -> { if (pairing != null) pairing.visible(true); },1300); return this; }
        Host rebuilt() { rebuilt = true; return this; }
        Host mute() { mute = true; return this; }
        Host lasts(int seconds) { lasts = seconds; return this; }
        Host fail(String method, Integer status) { failing = method; failure = status; return this; }

        private void leave() { if (pairing != null) pairing.close(); pairing = null; }

        @Override public void render() {
            // Suggestions of a password manager are real accounts.
            a.ui.scroll.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
            if (account) { signedIn(); return; }
            if (rebuilt) panel.restore(AuthForm.Page.RESET,"an@example.com",true);
            else panel.form(first);
            if (out) panel.remark("Đã đăng xuất. Google có thể vẫn gợi ý tài khoản cũ.");
        }

        @Override public void back() {
            if (pairing == null && !panel.busy && panel.page != AuthForm.Page.LOGIN) { panel.form(AuthForm.Page.LOGIN); return; }
            closed = true;
            leave();
            a.index();
        }

        private void signedIn() {
            panel.signedIn();
            closed = false;
            pairing = new PairPanel(a.ui,this,"An Nguyễn","an@example.com",
                    suffix -> { a.said("đã liên kết, mở Trang chủ"); closed = true; leave(); a.index(); },
                    () -> { closed = true; account = false; panel.form(AuthForm.Page.LOGIN); panel.remark("Đã đăng xuất."); });
        }

        private void reply(Consumer<String> done, boolean signsIn) {
            if (says == null) return;
            a.later(() -> {
                String code = says;
                says = "";
                if (code.isEmpty() && signsIn) signedIn();
                else done.accept(code);
            });
        }
        @Override public void login(String email, String secret, Consumer<String> done) { reply(done,true); }
        @Override public void register(String email, String secret, Consumer<String> done) { reply(done,true); }
        @Override public void reset(String email, Consumer<String> done) { reply(done,false); }
        @Override public void google(Runnable signingIn, Consumer<String> done) { reply(done,true); }

        @Override public boolean ready() { return true; }
        @Override public boolean current() { return !closed && !a.isDestroyed(); }
        @Override public void close() {}
        /** The clipboard belongs to the person trying this out. */
        @Override public void copy(String command) { a.said("không chép gì vào máy"); }
        @Override public Runnable telegram() { return () -> a.said("mở Telegram"); }
        @Override public void ask(String method, PairPanel.Reply reply) {
            if (mute || method.equals(failing) && failure == null) return;
            a.later(() -> {
                if (!current()) return;
                if (method.equals(failing) || failing.equals("again") && issued > 0 && method.equals("GET")) {
                    failing = "";
                    reply.receive(failure,new JSONObject());
                    return;
                }
                JSONObject answer = new JSONObject();
                if (method.equals("DELETE")) state = "unlinked";
                if (method.equals("POST")) {
                    state = "pending";
                    check = issued++ == 0 ? "482915" : "730164";
                    set(answer,"code",issued == 1 ? "KQ7MW2PXH4RT" : "BV5NC8YAJ3EF");
                    int run = issued, end = lasts;
                    a.ui.body.postDelayed(() -> { if (run == issued && state.equals("pending")) state = "unlinked"; },end*1000L-200);
                }
                set(answer,"state",state);
                if (state.matches("pending|confirm")) { set(answer,"check_number",check); set(answer,"expires_in",lasts); }
                reply.receive(200,answer);
                if (replaced) check = "730164";
            });
        }
    }
}
