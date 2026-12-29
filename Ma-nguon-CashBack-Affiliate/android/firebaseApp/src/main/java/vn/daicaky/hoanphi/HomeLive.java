package vn.daicaky.hoanphi;

import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.net.Uri;
import com.google.firebase.auth.FirebaseAuth;
import com.google.firebase.auth.FirebaseUser;
import java.util.function.Consumer;
import org.json.JSONObject;

/** The real customer and the real server. */
final class HomeLive implements HomeServer {
    private final AuthActivity a;
    private final FirebaseUser user;
    private final ProfileOwner owner;

    HomeLive(AuthActivity a, Ui ui, FirebaseUser user) {
        this.a = a;
        this.user = user;
        owner = new ProfileOwner(ui,user);
    }

    @Override public boolean active() {
        FirebaseUser current = FirebaseAuth.getInstance().getCurrentUser();
        return current != null && user.getUid().equals(current.getUid());
    }

    @Override public void token(boolean renew, Consumer<String> done) {
        user.getIdToken(renew).addOnCompleteListener(task ->
                done.accept(task.isSuccessful() ? task.getResult().getToken() : null));
    }

    @Override public ProfilePanel.Owner owner() { return owner; }
    @Override public void connectAlerts(String scope) { UsbPush.connect(a,user,scope,false); }

    @Override public JSONObject pair(String token) throws Exception { return PairClient.request("GET",token); }
    @Override public JSONObject links(String token, String cursor, String link, String key, String group) throws Exception {
        return PairClient.links(token,cursor,link,key,group);
    }
    @Override public JSONObject products(String token, String cursor, String product) throws Exception {
        return PairClient.products(token,cursor,product);
    }
    @Override public JSONObject trial(String token, JSONObject body) throws Exception { return PairClient.trial(token,body); }
    @Override public JSONObject leaderboard(String token, String period) throws Exception { return PairClient.leaderboard(token,period); }
    @Override public JSONObject recipient(String token, JSONObject body) throws Exception { return PairClient.recipient(token,body); }
    @Override public JSONObject support(String token, String action, JSONObject body, String cursor) throws Exception {
        return PairClient.support(token,action,body,cursor);
    }

    @Override public void copy(String label, String text) {
        a.getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText(label,text));
    }

    @Override public CharSequence copied() {
        ClipData clip = a.getSystemService(ClipboardManager.class).getPrimaryClip();
        return clip == null || clip.getItemCount() != 1 ? null : clip.getItemAt(0).getText();
    }

    @Override public boolean shopee(String url) {
        Intent view = new Intent(Intent.ACTION_VIEW,Uri.parse(url));
        try { a.startActivity(view.setPackage("com.shopee.vn")); }
        catch (ActivityNotFoundException | SecurityException noApp) {
            try { a.startActivity(view.setPackage(null)); }
            catch (ActivityNotFoundException | SecurityException unavailable) { return false; }
        }
        return true;
    }

    @Override public void choosePhoto(SupportPanel panel) { a.chooseTicketPhoto(panel); }
}
