package vn.daicaky.hoanphi;

import android.app.*;
import android.content.*;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Build;
import android.os.IBinder;
import android.os.SystemClock;
import android.widget.Toast;
import com.google.android.gms.tasks.Tasks;
import com.google.firebase.auth.FirebaseAuth;
import com.google.firebase.auth.FirebaseUser;
import java.util.concurrent.*;
import org.json.*;

/** Keeps asking the owner's computer for news, over the cable or the private network, until it is switched off. */
public final class UsbPush extends Service {
    private static final long LONGEST_PAUSE = 30000;
    static final String SUPPORT = "vn.daicaky.hoanphi.OPEN_SUPPORT";
    static final String PAYOUT = "vn.daicaky.hoanphi.OPEN_PAYOUT";
    static final String OPEN = "vn.daicaky.hoanphi.OPEN_INBOX";
    private static final String CONNECTION = "usb.connection";
    private static final String[] GROUPS = {"orders","status","money","payout","trial"};
    private static final String[] TITLES = {"Đơn hàng mới","Trạng thái đơn","Tiền hoàn và hoa hồng","Lệnh rút","Ví TEST"};
    private final ExecutorService worker = Executors.newFixedThreadPool(2);
    private NotificationManager manager;
    private volatile String active;
    private volatile boolean previewing;
    /** Guards online: a network appeared since the last request began, so a pause ends early. */
    private final Object wake = new Object();
    private boolean online;
    private final ConnectivityManager.NetworkCallback network = new ConnectivityManager.NetworkCallback() {
        @Override public void onAvailable(Network found) {
            synchronized (wake) { online = true; wake.notifyAll(); }
        }
    };

    static void stop(Context context) {
        context.stopService(new Intent(context,UsbPush.class));
        context.getSystemService(NotificationManager.class).cancelAll();
    }

    static void connect(Activity activity, FirebaseUser user, String scope, boolean test) {
        if (!PairClient.ready() || !scope.matches("[0-9a-f]{64}") || activity.isFinishing()) return;
        SharedPreferences prefs = ProfilePanel.preferences(activity,user);
        if (!prefs.getBoolean("usb_push",true)) {
            if (test) Toast.makeText(activity,"Bật nhận thông báo trên máy trước.",Toast.LENGTH_SHORT).show();
            return;
        }
        if (Build.VERSION.SDK_INT >= 33 && activity.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            if (test || !prefs.getBoolean("asked_push",false)) {
                prefs.edit().putBoolean("asked_push",true).apply();
                activity.requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},711);
            }
            return;
        }
        if (!activity.getSystemService(NotificationManager.class).areNotificationsEnabled()) {
            if (test) Toast.makeText(activity,"Hãy cho phép thông báo trong cài đặt Android.",Toast.LENGTH_LONG).show();
            return;
        }
        try {
            activity.startForegroundService(new Intent(activity,UsbPush.class)
                    .putExtra("scope",scope).putExtra("test",test));
        } catch (IllegalStateException e) {
            if (test) Toast.makeText(activity,"Mở lại ứng dụng để kết nối.",Toast.LENGTH_SHORT).show();
        }
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onCreate() {
        super.onCreate();
        manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CONNECTION,"Kết nối",NotificationManager.IMPORTANCE_LOW));
        for (int i=0;i<GROUPS.length;i++)
            if (BuildConfig.DEBUG || !GROUPS[i].equals("trial")) manager.createNotificationChannel(new NotificationChannel(GROUPS[i],TITLES[i],NotificationManager.IMPORTANCE_DEFAULT));
        startForeground(701,connection("Đang kết nối…"));
        getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(network);
    }

    private Notification.Builder builder(String channel) {
        return builder(channel, OPEN);
    }

    private Notification.Builder builder(String channel, String action) {
        Intent intent = new Intent(this,AuthActivity.class).setAction(action)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        return new Notification.Builder(this,channel).setSmallIcon(R.drawable.ic_bell)
                .setColor(0xff087557).setVisibility(Notification.VISIBILITY_PRIVATE)
                .setContentIntent(PendingIntent.getActivity(this,711,intent,PendingIntent.FLAG_IMMUTABLE));
    }

    private Notification connection(String text) {
        return builder(CONNECTION).setContentTitle("Nhận thông báo CashBack Affiliate").setContentText(text)
                .setOnlyAlertOnce(true).setOngoing(true).build();
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        FirebaseUser user = FirebaseAuth.getInstance().getCurrentUser();
        String scope = intent.getStringExtra("scope");
        if (user == null || scope == null || !PairClient.ready()) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (!scope.equals(active)) {
            if (active != null) manager.cancelAll();
            active = scope;
            worker.execute(() -> listen(user,scope));
        }
        if (intent.getBooleanExtra("test",false) && !previewing) {
            previewing = true;
            worker.execute(() -> {
                try {
                    JSONObject data = request(user,scope,new JSONObject().put("preview",true));
                    if (data.optBoolean("preview") && valid(user,scope)) {
                        int n = publish(user,scope,data.getJSONArray("events"),true);
                        toast("Đã gửi thử "+n+"/5 nhóm. Nhóm đang tắt sẽ được bỏ qua.");
                    }
                } catch (Exception e) { toast("Không gửi được tin thử. Kiểm tra kết nối mạng."); }
                finally { previewing = false; }
            });
        }
        return START_NOT_STICKY;
    }

    private void toast(String text) {
        new android.os.Handler(getMainLooper()).post(() -> Toast.makeText(this,text,Toast.LENGTH_LONG).show());
    }

    private boolean valid(FirebaseUser user, String scope) {
        FirebaseUser now = FirebaseAuth.getInstance().getCurrentUser();
        return scope.equals(active) && now != null && user.getUid().equals(now.getUid())
                && ProfilePanel.preferences(this,user).getBoolean("usb_push",true)
                && manager.areNotificationsEnabled();
    }

    private JSONObject request(FirebaseUser user, String scope, JSONObject body) throws Exception {
        String token = Tasks.await(user.getIdToken(false),12,TimeUnit.SECONDS).getToken();
        JSONObject result = PairClient.push(token,body.put("scope",scope));
        int status = result.getInt("status");
        if (status == 403 || status == 423) throw new SecurityException();
        if (status != 200 || !scope.equals(result.optString("scope"))) throw new java.io.IOException();
        return result;
    }

    private void listen(FirebaseUser user, String scope) {
        SharedPreferences prefs = ProfilePanel.preferences(this,user);
        String key = "push_cursor_"+scope;
        int failures = 0;
        boolean connected = false;
        while (valid(user,scope)) {
            // A network that appears while this request is still failing counts too.
            synchronized (wake) { online = false; }
            try {
                JSONObject body = new JSONObject();
                if (prefs.contains(key)) body.put("after",new JSONArray(prefs.getString(key,"[]")));
                JSONObject data = request(user,scope,body);
                if (!valid(user,scope) || data.getBoolean("preview")) break;
                if (!connected) manager.notify(701,connection("Đã kết nối · Chạm để xem thông báo"));
                connected = true;
                failures = 0;
                publish(user,scope,data.getJSONArray("events"),false);
                JSONArray results = data.optJSONArray("support_results");
                String resultKey = "support_cursor_"+scope;
                long last = prefs.getLong(resultKey,0);
                for (int i=0; results!=null && i<results.length() && valid(user,scope); i++) {
                    JSONObject result = results.getJSONObject(i);
                    long id = result.getLong("id");
                    if (id<=last) continue;
                    boolean success = "success".equals(result.getString("state"));
                    if (prefs.getBoolean("notice_status",true)) {
                        manager.notify("support",(int)id,builder("status",SUPPORT)
                            .setContentTitle(success ? "Đơn hàng đã được xác nhận thành công" : "Kiểm tra đơn hàng thất bại")
                            .setContentText(success ? "Thông tin đơn sẽ được cập nhật sau." : "Chạm để xem lý do trong Yêu cầu của tôi.")
                            .setAutoCancel(true).setOnlyAlertOnce(true).build());
                    }
                    last=id;
                    prefs.edit().putLong(resultKey,last).apply();
                }
                outcomes(user,scope,data.optJSONArray("case_results"));
                prefs.edit().putString(key,data.getJSONArray("cursor").toString()).apply();
            } catch (SecurityException e) {
                if (scope.equals(active)) manager.cancelAll();
                break;
            } catch (Exception e) {
                if (!valid(user,scope)) break;
                connected = false;
                // The computer or the network may be away for hours. Giving up would silence every later alert.
                if (++failures == 2) manager.notify(701,connection("Mất kết nối · Tự nối lại khi có mạng"));
                try { pause(Math.min(LONGEST_PAUSE,3000L*failures)); }
                catch (InterruptedException stop) { break; }
            }
        }
        if (scope.equals(active)) stopSelf();
    }

    /** Answers to reports and returned withdrawals. The first look on a phone only notes where they stand. */
    private void outcomes(FirebaseUser user, String scope, JSONArray results) throws JSONException {
        SharedPreferences prefs = ProfilePanel.preferences(this,user);
        String key = "case_cursor_"+scope;
        boolean first = !prefs.contains(key);
        long last = prefs.getLong(key,0), seen = last;
        for (int i=0; results!=null && i<results.length() && valid(user,scope); i++) {
            JSONObject result = results.getJSONObject(i);
            long id = result.getLong("id"), payout = result.getLong("payout");
            if (id <= last) continue;
            seen = Math.max(seen,id);
            if (first || !prefs.getBoolean("notice_payout",true)) continue;
            boolean refund = "refund".equals(result.getString("kind"));
            Intent intent = new Intent(this,AuthActivity.class).setAction(PAYOUT).putExtra("payout",payout)
                    .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            // The number keeps the target of one notification from replacing that of another.
            manager.notify("case",(int)payout,builder("payout").setContentIntent(PendingIntent.getActivity(this,
                            1000+(int)payout,intent,PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT))
                    .setContentTitle(refund ? "Đã hoàn tiền rút vào ví" : "Yêu cầu rút tiền đã có trả lời")
                    .setContentText((refund ? "Lệnh L"+payout+" đã về ví." : "Lệnh L"+payout+".")+" Chạm để xem.")
                    .setAutoCancel(true).build());
        }
        if (first || seen > last) prefs.edit().putLong(key,seen).apply();
    }

    private void pause(long most) throws InterruptedException {
        synchronized (wake) {
            long end = SystemClock.elapsedRealtime()+most;
            for (long left = most; left > 0 && !online; left = end-SystemClock.elapsedRealtime()) wake.wait(left);
        }
    }

    private int publish(FirebaseUser user, String scope, JSONArray events, boolean preview) throws JSONException {
        SharedPreferences prefs = ProfilePanel.preferences(this,user);
        int sent = 0;
        for (int i=0;i<events.length() && valid(user,scope);i++) {
            JSONObject event = events.getJSONObject(i);
            String group = event.getString("group");
            int index = java.util.Arrays.asList(GROUPS).indexOf(group);
            if (index < 0 || (group.equals("trial") && !BuildConfig.DEBUG) || !prefs.getBoolean("notice_"+group,true)
                    || manager.getNotificationChannel(group).getImportance()==NotificationManager.IMPORTANCE_NONE) continue;
            String kind = event.getString("kind");
            String title = (preview ? "[THỬ] " : "") + TITLES[index];
            String text = preview ? "Tin kiểm tra · Không phát sinh giao dịch." : switch(group) {
                case "orders" -> "Đã ghi nhận đơn Shopee mới.";
                case "status" -> "cancelled".equals(kind) ? "Đơn hàng đã hủy." : "Trạng thái đơn hàng đã thay đổi.";
                case "money" -> "settled".equals(kind) ? "Tiền hoàn đã vào ví." : "Tiền hoàn hoặc hoa hồng đã thay đổi.";
                case "payout" -> "declined".equals(kind)
                        ? "Yêu cầu rút bị từ chối. Đã hoàn ví. Chạm để xem lý do."
                        : RecipientText.withdrawalState(kind);
                default -> TrialText.progress(kind);
            };
            String tag = (preview ? "preview-" : "live-")+group;
            manager.notify(tag, (int)event.getLong("id"),builder(group).setContentTitle(title)
                    .setContentText(text).setAutoCancel(true).setOnlyAlertOnce(true).build());
            if (!preview && "payout".equals(group))
                prefs.edit().putLong("payout_event_"+scope,event.getLong("id")).apply();
            sent++;
        }
        return sent;
    }

    @Override public void onDestroy() {
        active = null;
        getSystemService(ConnectivityManager.class).unregisterNetworkCallback(network);
        worker.shutdownNow();
        super.onDestroy();
    }
}
