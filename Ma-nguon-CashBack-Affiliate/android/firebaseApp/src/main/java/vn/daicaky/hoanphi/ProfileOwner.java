package vn.daicaky.hoanphi;

import android.app.Activity;
import android.app.NotificationManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import com.google.android.gms.tasks.Task;
import com.google.firebase.FirebaseNetworkException;
import com.google.firebase.FirebaseTooManyRequestsException;
import com.google.firebase.auth.FirebaseAuth;
import com.google.firebase.auth.FirebaseAuthException;
import com.google.firebase.auth.FirebaseUser;
import java.util.function.Consumer;

/** The signed-in customer and this phone. The gallery replaces it, so no screen of the profile calls Firebase itself. */
final class ProfileOwner implements ProfilePanel.Owner {
    private final Ui ui;
    private final Activity a;
    private final FirebaseUser user;

    ProfileOwner(Ui ui, FirebaseUser user) {
        this.ui = ui;
        a = ui.a;
        this.user = user;
    }

    @Override public SharedPreferences preferences() { return ProfilePanel.preferences(a,user); }
    @Override public String name() { return user.getDisplayName(); }
    @Override public String email() { return user.getEmail(); }
    @Override public boolean verified() { return user.isEmailVerified(); }
    @Override public boolean password() {
        return user.getProviderData().stream().anyMatch(p -> "password".equals(p.getProviderId()));
    }

    @Override public void reset(Consumer<String> done) {
        FirebaseAuth auth = FirebaseAuth.getInstance();
        String email = user.getEmail();
        if (email == null || !user.equals(auth.getCurrentUser())) return;
        auth.sendPasswordResetEmail(email).addOnCompleteListener(task -> {
            if (a.isFinishing() || a.isDestroyed() || !user.equals(auth.getCurrentUser())) return;
            done.accept(code(task));
        });
    }

    /** Empty when it worked, otherwise a code that AuthForm puts into words. */
    static String code(Task<?> task) {
        Exception error = task.getException();
        if (task.isSuccessful()) return "";
        if (error instanceof FirebaseNetworkException) return "NETWORK";
        if (error instanceof FirebaseTooManyRequestsException) return "TOO_MANY";
        return error instanceof FirebaseAuthException e ? e.getErrorCode() : "UNKNOWN";
    }

    @Override public void push(String scope, boolean test) { UsbPush.connect(a,user,scope,test); }
    @Override public void pushOff() { UsbPush.stop(a); }

    @Override public void copy(String command) {
        a.getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Telegram",command));
    }

    @Override public Runnable telegram() { return TelegramApp.find(ui); }

    @Override public boolean allowed() { return a.getSystemService(NotificationManager.class).areNotificationsEnabled(); }

    @Override public boolean phoneSettings() {
        try {
            a.startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE,a.getPackageName()));
            return true;
        } catch (ActivityNotFoundException e) { return false; }
    }
}
