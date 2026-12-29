package vn.daicaky.hoanphi;

import android.text.InputFilter;
import android.view.Gravity;
import android.view.View;
import android.view.autofill.AutofillManager;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.function.Consumer;
import static android.text.InputType.*;
import static vn.daicaky.hoanphi.AuthForm.Page.*;
import static vn.daicaky.hoanphi.Ui.*;

/** The signed-out screens. It never talks to Firebase itself, so made-up answers can be shown too. */
final class AuthPanel {
    /** Answers with an empty text, or with a code that AuthForm puts into words. A sign-in that works opens the account. */
    interface Gate {
        void login(String email, String secret, Consumer<String> done);
        void register(String email, String secret, Consumer<String> done);
        void reset(String email, Consumer<String> done);
        void google(Runnable signingIn, Consumer<String> done);
    }

    private final Ui ui;
    private final Gate gate;
    private final ShopeeLink.Draft draft;
    private final Runnable leaving;
    AuthForm.Page page = LOGIN;
    boolean busy;
    private boolean viaGoogle, sent;
    private String typed = "";
    private EditText email, password, confirmation;
    private BusyButton main, google;
    private TextView notice, googleNotice;

    AuthPanel(Ui ui, ShopeeLink.Draft draft, Gate gate, Runnable leaving) {
        this.ui = ui;
        this.draft = draft;
        this.gate = gate;
        this.leaving = leaving;
    }

    /** Kept when Android rebuilds the screen. The password never is. */
    String email() { return email == null ? typed : email.getText().toString(); }
    /** The letter is on its way, so rebuilding the screen must not ask for it again. */
    boolean sent() { return sent; }

    void restore(AuthForm.Page target, String address, boolean letterSent) {
        typed = address;
        if (target == RESET && letterSent) { page = target; leaving.run(); letter(); }
        else form(target);
    }

    /** Name of the app on the green top, with the first card pulled over it. */
    static LinearLayout hero(Ui ui, String heading, String subtitle) {
        ui.top(false);
        LinearLayout header = ui.row(ui.body);
        header.setBackgroundColor(LEAF);
        header.setPadding(ui.dp(16),ui.dp(36),ui.dp(16),ui.dp(106));
        ui.icon(header,R.drawable.mark,58,0);
        LinearLayout title = ui.column(header);
        ui.flex(title);
        ui.margin(title,10,0,0);
        ui.text(title,heading,21,ON_LEAF,true);
        ui.text(title,subtitle,14,ON_LEAF,false);
        return ui.card(-86);
    }

    private void clear() {
        typed = email();
        ui.close();
        ui.a.getSystemService(InputMethodManager.class).hideSoftInputFromWindow(ui.body.getWindowToken(),0);
        ui.pinned.removeAllViews();
        ui.footer.removeAllViews();
        ui.body.removeAllViews();
        ui.scroll.scrollTo(0,0);
        ui.body.requestFocus();
        email = password = confirmation = null;
        main = google = null;
        notice = googleNotice = null;
        busy = sent = false;
    }

    /** Leaving without signing in must not offer a password that may be wrong. */
    void leave() {
        AutofillManager autofill = ui.a.getSystemService(AutofillManager.class);
        if (autofill != null) autofill.cancel();
    }

    /** The account takes over the screen. Only a password that just worked may be offered to the password manager. */
    void signedIn() {
        AutofillManager autofill = ui.a.getSystemService(AutofillManager.class);
        if (autofill != null) {
            if (busy && !viaGoogle) autofill.commit();
            else autofill.cancel();
        }
        clear();
        typed = "";
        page = LOGIN;
    }

    void form(AuthForm.Page target) {
        leave();
        leaving.run();
        clear();
        page = target;
        LinearLayout card;
        if (page == LOGIN) card = hero(ui,"CashBack Affiliate","Mua sắm Shopee, nhận tiền hoàn");
        else {
            ui.top(true);
            ui.header(page == REGISTER ? "Tạo tài khoản" : "Quên mật khẩu",() -> { if (!busy) form(LOGIN); });
            card = ui.card(4);
        }
        if (page == RESET) ui.margin(ui.text(card,"Nhập email đã đăng ký để nhận thư đặt lại mật khẩu.",15,INK,false),0,0,14);
        else if (!draft.text.isEmpty()) {
            TextView shared = ui.notice(card);
            ui.tell(shared,"Đã nhận link bạn chia sẻ. "+(page == LOGIN ? "Đăng nhập" : "Tạo tài khoản")+" để dùng tiếp.",Tone.OUT);
        }
        email = ui.field(card,"Email","Nhập địa chỉ email",TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
        email.setFilters(new InputFilter[]{new InputFilter.LengthFilter(254)});
        email.setText(typed);
        remember(email,View.AUTOFILL_HINT_USERNAME,View.AUTOFILL_HINT_EMAIL_ADDRESS);
        if (page == LOGIN) password = secret(card,"Mật khẩu","Nhập mật khẩu",View.AUTOFILL_HINT_PASSWORD);
        if (page == REGISTER) {
            password = secret(card,"Mật khẩu, ít nhất 6 ký tự","Tạo mật khẩu","newPassword");
            confirmation = secret(card,"Nhập lại mật khẩu","Nhập lại mật khẩu","newPassword");
        }
        notice = ui.notice(card);
        main = new BusyButton(ui,card,switch (page) {
            case LOGIN -> "Đăng nhập";
            case REGISTER -> "Tạo tài khoản";
            case RESET -> "Gửi thư đặt lại mật khẩu";
        },0,true,this::submit);
        EditText last = confirmation != null ? confirmation : password != null ? password : email;
        last.setImeOptions(EditorInfo.IME_ACTION_DONE);
        last.setOnEditorActionListener((v, id, event) -> { submit(); return true; });
        if (page == LOGIN) ui.margin(ui.action(card,"Quên mật khẩu?",0,GREEN,() -> form(RESET)),0,6,0);
        if (page == RESET) {
            ui.note(ui.body,"Bạn thường đăng nhập bằng Google? Khi đó không cần mật khẩu, hãy quay lại và bấm Tiếp tục với Google.");
            return;
        }
        ui.note(ui.body,"hoặc");
        LinearLayout other = ui.column(ui.body);
        ui.margin(other,14,0,0);
        googleNotice = ui.notice(other);
        google = new BusyButton(ui,other,"Tiếp tục với Google",R.drawable.ic_google,false,this::chooseGoogle);
        if (page == LOGIN) {
            LinearLayout signup = ui.card(14);
            signup.setBackground(ui.shape(CREAM,20));
            ui.pad(signup,14,5);
            ui.item(signup,R.drawable.ic_user,"Chưa có tài khoản?","Tạo tài khoản bằng email hoặc Google",() -> form(REGISTER));
            // For whoever reviews the app without the owner's computer. Not repeated on the sample sign-in screen.
            if (BuildConfig.DEBUG && ui.a instanceof AuthActivity) {
                LinearLayout sample = ui.card(14);
                ui.pad(sample,14,5);
                ui.item(sample,R.drawable.ic_eye,"Xem bản mẫu","Dữ liệu giả, không cần tài khoản",() -> ui.a.startActivity(
                        new android.content.Intent().setClassName(ui.a,"vn.daicaky.hoanphi.GalleryActivity").putExtra("tour",true)));
            }
        } else ui.margin(ui.action(ui.body,"Đã có tài khoản? Đăng nhập",0,GREEN,() -> form(LOGIN)),14,8,0);
    }

    /** Shown whether or not the address has an account. */
    private void letter() {
        clear();
        sent = true;
        ui.top(true);
        ui.header("Quên mật khẩu",() -> form(LOGIN));
        LinearLayout card = ui.card(4);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        ImageView icon = ui.icon(card,R.drawable.ic_mail,56,GREEN);
        icon.setBackground(ui.shape(LIGHT,28));
        ui.pad(icon,15,15);
        TextView title = ui.text(card,"Kiểm tra hộp thư",21,INK,true);
        title.setGravity(Gravity.CENTER);
        title.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ui.margin(title,0,14,6);
        TextView text = ui.text(card,"Nếu "+typed.trim()+" có tài khoản, thư đặt lại mật khẩu sẽ đến trong vài phút. Hãy xem cả thư rác.",15,INK,false);
        text.setGravity(Gravity.CENTER);
        ui.margin(text,0,0,18);
        ui.primary(card,"Về đăng nhập",() -> form(LOGIN));
        ui.margin(ui.action(card,"Sửa email hoặc gửi lại",0,GREEN,() -> form(RESET)),0,6,0);
    }

    private EditText secret(LinearLayout card, String label, String hint, String kind) {
        EditText input = ui.field(card,label,hint,TYPE_TEXT_VARIATION_PASSWORD);
        input.setFilters(new InputFilter[0]);
        remember(input,kind);
        return input;
    }

    /** Lets the customer's password manager fill in and keep this field. Other forms of the app stay closed to it. */
    private static void remember(EditText field, String... kind) {
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_YES);
        field.setAutofillHints(kind);
    }

    private void submit() {
        if (busy) return;
        String address = email().trim();
        String secret = password == null ? "" : password.getText().toString();
        String repeat = confirmation == null ? "" : confirmation.getText().toString();
        forget();
        AuthForm.Issue issue = AuthForm.check(page,address,secret,repeat);
        if (issue != null) { show(issue); return; }
        start(main,switch (page) {
            case LOGIN -> "Đang đăng nhập…";
            case REGISTER -> "Đang tạo tài khoản…";
            case RESET -> "Đang gửi thư…";
        });
        switch (page) {
            case LOGIN -> gate.login(address,secret,code -> answered(false,code));
            case REGISTER -> gate.register(address,secret,code -> answered(false,code));
            case RESET -> gate.reset(address,code -> { if (AuthForm.resetAccepted(code)) letter(); else answered(false,code); });
        }
    }

    private void chooseGoogle() {
        if (busy) return;
        forget();
        BusyButton button = google;
        start(button,"Đang mở Google…");
        gate.google(() -> { if (google == button) button.busy("Đang đăng nhập…"); },code -> answered(true,code));
    }

    private void start(BusyButton button, String doing) {
        busy = true;
        viaGoogle = button == google;
        ui.a.getSystemService(InputMethodManager.class).hideSoftInputFromWindow(ui.body.getWindowToken(),0);
        BusyButton.lock(ui.body,button,true);
        button.busy(doing);
    }

    private void answered(boolean fromGoogle, String code) {
        if (!busy || ui.a.isDestroyed() || ui.a.isFinishing()) return;
        busy = false;
        BusyButton button = fromGoogle ? google : main;
        button.idle();
        BusyButton.lock(ui.body,button,false);
        AuthForm.Issue issue = AuthForm.failure(page,fromGoogle,code);
        if (issue != null) show(issue);
    }

    /** Old messages must not outlive the attempt they belong to. */
    private void forget() {
        for (EditText field : new EditText[]{email,password,confirmation}) if (field != null) ui.problem(field,"");
        ui.tell(notice,"",Tone.OUT);
        if (googleNotice != null) ui.tell(googleNotice,"",Tone.OUT);
    }

    private void show(AuthForm.Issue issue) {
        EditText field = switch (issue.field()) {
            case EMAIL -> email;
            case PASSWORD -> password;
            case REPEAT -> confirmation;
            case FORM, GOOGLE -> null;
        };
        if (field != null) ui.problem(field,issue.message());
        else ui.tell(issue.field() == AuthForm.Field.GOOGLE && googleNotice != null ? googleNotice : notice,issue.message(),Tone.DANGER);
    }

    /** Something worth knowing after signing out. It gives way to anything the customer has started since. */
    void remark(String message) {
        if (page == LOGIN && !busy && notice != null) ui.tell(notice,message,Tone.OUT);
    }
}
