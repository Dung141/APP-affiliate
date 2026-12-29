package vn.daicaky.hoanphi;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import com.google.android.gms.tasks.Task;
import com.google.firebase.FirebaseNetworkException;
import com.google.firebase.FirebaseTooManyRequestsException;
import com.google.firebase.auth.FirebaseAuth;
import com.google.firebase.auth.FirebaseAuthException;
import com.google.firebase.auth.FirebaseUser;
import static vn.daicaky.hoanphi.AuthForm.Page.*;

public final class AuthActivity extends Activity {
    private Ui ui;
    private FirebaseAuth auth;
    private GoogleLogin google;
    private PairPanel pairing;
    private LinkHome home;
    private SupportPanel photoTarget;

    void chooseTicketPhoto(SupportPanel target) {
        photoTarget=target;
        try {
            startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("image/*"),812);
        } catch (android.content.ActivityNotFoundException e) {
            photoTarget=null;
            ui.info("Ảnh đơn hàng","Không mở được trình chọn ảnh trên máy.");
        }
    }

    @Override protected void onActivityResult(int requestCode,int resultCode,Intent data) {
        super.onActivityResult(requestCode,resultCode,data);
        if (requestCode!=812) return;
        SupportPanel target=photoTarget;
        photoTarget=null;
        if (home!=null && target!=null && resultCode==RESULT_OK && data!=null && data.getData()!=null)
            home.readTicketPhoto(target,data.getData());
    }
    private final ShopeeLink.Draft draft = new ShopeeLink.Draft();
    private AuthPanel panel;
    private boolean pendingInbox, pendingSupport, started;
    private Intent pendingPayout;
    private String shownUid;
    private final FirebaseAuth.AuthStateListener listener = ignored -> showSession();

    @Override protected void onCreate(Bundle state) {
        if (Ui.savedDark(this)) setTheme(R.style.DarkAppTheme);
        super.onCreate(state);
        setContentView(R.layout.activity_main);
        findViewById(R.id.navFrame).setVisibility(View.GONE);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            findViewById(R.id.root).setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        ui = new Ui(this);
        auth = FirebaseAuth.getInstance();
        auth.setLanguageCode("vi");
        google = new GoogleLogin(this);
        panel = new AuthPanel(ui,draft,gate,this::leaveSession);
        AuthForm.Page page = LOGIN;
        if (state != null) {
            page = AuthForm.Page.valueOf(state.getString("page", LOGIN.name()));
            FirebaseUser user = auth.getCurrentUser();
            if (java.util.Objects.equals(state.getString("draftOwner"), user == null ? null : user.getUid())) {
                draft.text = state.getString("draft", "");
                draft.key = state.getString("key", "");
                draft.submitted = state.getString("submitted", "");
            }
        } else accept(getIntent());
        if (auth.getCurrentUser() == null)
            panel.restore(page,state == null ? "" : state.getString("email", ""),state != null && state.getBoolean("sent"));
        else showSession();
    }

    @Override protected void onStart() {
        super.onStart();
        started = true;
        auth.addAuthStateListener(listener);
        if (pairing != null) pairing.visible(true);
        if (home != null) { home.watchAccess(true); home.refresh(); }
    }

    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(code, permissions, results);
        if (code == 711 && results.length > 0 && home != null)
            home.alertsAnswered(results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED);
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        accept(intent);
    }

    private void openPayout(Intent intent) {
        long payout = intent.getLongExtra("payout",0);
        if (payout > 0) home.openPayoutNews(payout);
    }

    private void accept(Intent intent) {
        if (UsbPush.SUPPORT.equals(intent.getAction())) {
            setIntent(new Intent(this,AuthActivity.class));
            if (home != null) home.openSupportHistory();
            else pendingSupport = true;
            return;
        }
        if (UsbPush.PAYOUT.equals(intent.getAction())) {
            setIntent(new Intent(this,AuthActivity.class));
            if (home != null) openPayout(intent);
            else pendingPayout = intent;
            return;
        }
        if (UsbPush.OPEN.equals(intent.getAction())) {
            setIntent(new Intent(this,AuthActivity.class));
            if (home != null) home.openInbox();
            else pendingInbox = true;
            return;
        }
        if (!Intent.ACTION_SEND.equals(intent.getAction()) || !"text/plain".equals(intent.getType())) return;
        CharSequence shared = intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
        setIntent(new Intent(this, AuthActivity.class));
        android.content.ClipData clip = intent.getClipData();
        if (clip != null && clip.getItemCount() > 1) {
            android.widget.Toast.makeText(this, "Mỗi lần chỉ chia sẻ một sản phẩm.",
                    android.widget.Toast.LENGTH_LONG).show();
            return;
        }
        if (shared == null && clip != null && clip.getItemCount() == 1)
            shared = clip.getItemAt(0).getText();
        if (shared == null || shared.length() > 4096 || shared.length() == 0) {
            android.widget.Toast.makeText(this, "Nội dung chia sẻ trống hoặc quá dài.",
                    android.widget.Toast.LENGTH_LONG).show();
            return;
        }
        String value = ShopeeLink.editable(shared.toString());
        if (home != null) home.accept(value);
        else draft.text = value;
    }

    @Override protected void onStop() {
        started = false;
        if (home != null) home.watchAccess(false);
        if (pairing != null) pairing.visible(false);
        auth.removeAuthStateListener(listener);
        super.onStop();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        if (home != null) home.save();
        state.putString("draftOwner", shownUid);
        state.putString("draft", draft.text);
        state.putString("key", draft.key);
        state.putString("submitted", draft.submitted);
        state.putString("page", panel.page.name());
        state.putString("email", panel.email());
        state.putBoolean("sent", panel.sent());
        super.onSaveInstanceState(state);
    }

    @Override protected void onDestroy() {
        if (home != null) home.close();
        if (pairing != null) pairing.close();
        google.cancel();
        ui.close();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (home != null && home.back()) return;
        if (panel.busy) return;
        if (panel.page != LOGIN) panel.form(LOGIN);
        else {
            panel.leave();
            super.onBackPressed();
        }
    }

    private void leaveSession() {
        if (home != null) { home.close(); home = null; }
        findViewById(R.id.navFrame).setVisibility(View.GONE);
        if (pairing != null) { pairing.close(); pairing = null; }
    }

    private final AuthPanel.Gate gate = new AuthPanel.Gate() {
        @Override public void login(String email, String secret, java.util.function.Consumer<String> done) {
            observe(auth.signInWithEmailAndPassword(email,secret),true,done);
        }
        @Override public void register(String email, String secret, java.util.function.Consumer<String> done) {
            observe(auth.createUserWithEmailAndPassword(email,secret),true,done);
        }
        @Override public void reset(String email, java.util.function.Consumer<String> done) {
            observe(auth.sendPasswordResetEmail(email),false,done);
        }
        @Override public void google(Runnable signingIn, java.util.function.Consumer<String> done) {
            google.choose(AuthActivity.this, credential -> {
                if (isDestroyed() || isFinishing()) return;
                signingIn.run();
                observe(auth.signInWithCredential(credential),true,done);
            }, done);
        }
    };

    /** Answers with an empty text or a code. A successful sign-in opens the account instead. */
    private void observe(Task<?> request, boolean signsIn, java.util.function.Consumer<String> done) {
        request.addOnCompleteListener(task -> {
            if (isDestroyed() || isFinishing() || shownUid != null) return;
            Exception error = task.getException();
            if (task.isSuccessful() && !signsIn) done.accept("");
            else if (task.isSuccessful() && auth.getCurrentUser() != null) showSession();
            else if (error instanceof FirebaseNetworkException) done.accept("NETWORK");
            else if (error instanceof FirebaseTooManyRequestsException) done.accept("TOO_MANY");
            else done.accept(error instanceof FirebaseAuthException e ? e.getErrorCode() : "UNKNOWN");
        });
    }

    private void showSession() {
        FirebaseUser user = auth.getCurrentUser();
        if (user == null) {
            if (shownUid != null) {
                draft.completed();
                shownUid = null;
                panel.form(LOGIN);
            }
            return;
        }
        if (user.getUid().equals(shownUid)) return;
        if (shownUid != null) draft.completed();
        shownUid = user.getUid();
        leaveSession();
        panel.signedIn();
        pairing = new PairPanel(ui, new PairServer(ui,user), user.getDisplayName(), user.getEmail(), suffix -> {
            pairing.close();
            pairing = null;
            home = new LinkHome(ui, new HomeLive(this,ui,user), suffix, draft, this::signOut, () -> {
                UsbPush.stop(this);
                draft.completed();
                shownUid = null;
                showSession();
            });
            home.watchAccess(true);
            if (pendingSupport) { pendingSupport = false; home.openSupportHistory(); }
            else if (pendingPayout != null) { Intent next = pendingPayout; pendingPayout = null; openPayout(next); }
            else if (pendingInbox) { pendingInbox = false; home.openInbox(); }
            else home.refresh();
        }, this::signOut);
        if (!started) pairing.visible(false);
    }

    private void signOut() {
        if (panel.busy) return;
        UsbPush.stop(this);
        auth.signOut();
        showSession();
        panel.remark("Đã đăng xuất.");
        google.clear(() -> { if (!isDestroyed()) panel.remark("Đã đăng xuất. Google có thể vẫn gợi ý tài khoản cũ."); });
    }
}
