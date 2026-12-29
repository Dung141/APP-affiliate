package vn.daicaky.hoanphi;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.os.PersistableBundle;
import com.google.firebase.auth.FirebaseAuth;
import com.google.firebase.auth.FirebaseUser;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

/** Asks about the Telegram link of one signed-in account. Tokens stay in memory. */
final class PairServer implements PairPanel.Server {
    private final Ui ui;
    private final FirebaseUser user;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();

    PairServer(Ui ui, FirebaseUser user) {
        this.ui = ui;
        this.user = user;
    }

    @Override public boolean ready() { return PairClient.ready(); }

    @Override public boolean current() {
        FirebaseUser active = FirebaseAuth.getInstance().getCurrentUser();
        return !worker.isShutdown() && !ui.a.isDestroyed() && !ui.a.isFinishing()
                && active != null && user.getUid().equals(active.getUid());
    }

    @Override public void ask(String method, PairPanel.Reply reply) { ask(method,reply,false); }

    private void ask(String method, PairPanel.Reply reply, boolean freshToken) {
        user.getIdToken(freshToken).addOnCompleteListener(task -> {
            if (!current()) return;
            if (!task.isSuccessful() || task.getResult().getToken() == null) {
                reply.receive(task.getException() instanceof com.google.firebase.FirebaseNetworkException
                        ? PairText.OFFLINE : PairText.NO_SESSION,new JSONObject());
                return;
            }
            String token = task.getResult().getToken();
            worker.execute(() -> {
                JSONObject answer;
                try { answer = PairClient.request(method,token); }
                catch (Exception unavailable) { answer = new JSONObject(); }
                JSONObject data = answer;
                ui.a.runOnUiThread(() -> {
                    if (!current()) return;
                    int status = data.optInt("status",PairText.OFFLINE);
                    if (status == 401 && !freshToken) ask(method,reply,true);
                    else reply.receive(status,data);
                });
            });
        });
    }

    @Override public void copy(String command) {
        ClipData clip = ClipData.newPlainText("Liên kết Telegram",command);
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            PersistableBundle extras = new PersistableBundle();
            extras.putBoolean(android.content.ClipDescription.EXTRA_IS_SENSITIVE,true);
            clip.getDescription().setExtras(extras);
        }
        ui.a.getSystemService(ClipboardManager.class).setPrimaryClip(clip);
    }

    @Override public Runnable telegram() { return TelegramApp.find(ui); }

    @Override public void close() { worker.shutdownNow(); }
}
