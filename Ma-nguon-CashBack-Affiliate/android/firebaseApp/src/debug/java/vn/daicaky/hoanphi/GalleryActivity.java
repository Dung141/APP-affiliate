package vn.daicaky.hoanphi;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.os.Bundle;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import static vn.daicaky.hoanphi.Ui.*;

/**
 * Real screens fed with made-up data, so every step can be tried without touching an account.
 *
 *     adb shell am start -n vn.daicaky.hoanphi/.GalleryActivity --es scene payout/ready [--ez dark true] [--ef font 1.3]
 */
public final class GalleryActivity extends Activity {
    /** What a scene shows. Leaving the screen returns to the list. */
    interface Screen {
        void render();
        void back();
        /** The part being read, as in LinkHome. Drawing the same part again keeps its place. */
        default String place() { return ""; }
        default void close() {}
        /** Something from outside the app: a notification was tapped ("inbox", "support") or a link was shared ("share"). */
        default void outside(String what) {}
    }

    /** steps are played after the screen opens: "tap:Label", "type:Label=Text", "scroll:end", "outside:inbox" or "wait:900". */
    record Scene(String key, String title, java.util.function.Function<GalleryActivity,Screen> open, String... steps) {}
    record Group(String title, List<Scene> scenes) {}

    private static final String TAG = "Gallery";
    /** The few flows a first visitor needs, opened from the sign-in screen. */
    private static final String[][] TOUR = {
        {"home/try","Trang chủ, link, đơn hàng, ví, thành tích"},
        {"payout/try","Rút tiền và tài khoản nhận tiền"},
        {"case/form","Báo chưa nhận được tiền"},
        {"support/try","Gửi yêu cầu hỗ trợ"},
        {"profile/try","Hồ sơ, cài đặt và thông báo"},
        {"auth/try","Đăng nhập và liên kết Telegram"}
    };
    private static GalleryActivity latest;
    Ui ui;
    private Screen screen;
    private String playing = "", place = "";
    private int run;
    private final ArrayDeque<String> steps = new ArrayDeque<>();

    static List<Group> groups() {
        List<Group> groups = new ArrayList<>();
        groups.add(GalleryPayout.group());
        groups.add(GallerySupport.group());
        groups.add(GalleryAuth.group());
        groups.add(GalleryProfile.group());
        groups.add(GalleryHome.group());
        groups.add(GalleryTrial.group());
        return groups;
    }

    @Override protected void attachBaseContext(Context base) {
        super.attachBaseContext(base);
        float font = base.getSharedPreferences("gallery",MODE_PRIVATE).getFloat("font",0);
        if (font <= 0) return;
        Configuration larger = new Configuration();
        larger.fontScale = font;
        applyOverrideConfiguration(larger);
    }

    /** Keep the settings of the real app apart. */
    @Override public SharedPreferences getSharedPreferences(String name, int mode) {
        return super.getSharedPreferences(name.startsWith("gallery") ? name : "gallery_"+name,mode);
    }

    private boolean restyled(Intent intent) {
        SharedPreferences prefs = getSharedPreferences("gallery",MODE_PRIVATE), look = getSharedPreferences("appearance",MODE_PRIVATE);
        float font = intent.getFloatExtra("font",prefs.getFloat("font",0));
        boolean dark = intent.getBooleanExtra("dark",look.getBoolean("dark",false));
        if (font == prefs.getFloat("font",0) && dark == look.getBoolean("dark",false)) return false;
        prefs.edit().putFloat("font",font).commit();
        look.edit().putBoolean("dark",dark).commit();
        return true;
    }

    @Override protected void onCreate(Bundle state) {
        boolean restart = restyled(getIntent());
        if (Ui.savedDark(this)) setTheme(R.style.DarkAppTheme);
        super.onCreate(null);
        if (restart) { recreate(); return; }
        if (latest != null && latest != this) latest.finish();
        latest = this;
        setContentView(R.layout.activity_main);
        if (android.os.Build.VERSION.SDK_INT >= 35) {
            findViewById(R.id.root).setOnApplyWindowInsetsListener((v,insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(bars.left,bars.top,bars.right,bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        ui = new Ui(this);
        light();
        String key = getIntent().getStringExtra("scene");
        if (key == null) { index(); return; }
        for (Group group : groups()) for (Scene scene : group.scenes()) if (scene.key().equals(key)) { play(scene); return; }
        Log.w(TAG,"UNKNOWN "+key);
        index();
    }

    private void light() {
        ui.top(true);
        findViewById(R.id.navFrame).setVisibility(View.GONE);
    }

    @Override protected void onDestroy() {
        if (latest == this) latest = null;
        leave();
        if (ui != null) ui.close();
        super.onDestroy();
    }

    @Override public void onBackPressed() {
        if (screen != null) screen.back();
        else super.onBackPressed();
    }

    /** The same preparation LinkHome makes before a screen draws itself. */
    void draw() {
        ui.close();
        getSystemService(android.view.inputmethod.InputMethodManager.class).hideSoftInputFromWindow(ui.body.getWindowToken(),0);
        ui.body.removeAllViews();
        ui.pinned.removeAllViews();
        ui.footer.removeAllViews();
        if (screen != null) screen.render();
        ui.body.requestFocus();
        String shown = screen == null ? "" : screen.place();
        ui.scroll.scrollTo(0,!shown.isEmpty() && shown.equals(place) ? ui.scroll.getScrollY() : 0);
        place = shown;
    }

    /** Answer as the server would, after a short wait. */
    void later(Runnable reply) { later(reply,350); }

    void later(Runnable reply, int wait) {
        int current = run;
        ui.body.postDelayed(() -> { if (current == run && !isDestroyed()) reply.run(); },wait);
    }

    void said(String what) { android.widget.Toast.makeText(this,"Bản mẫu: "+what,android.widget.Toast.LENGTH_SHORT).show(); }

    private void leave() {
        if (screen != null) screen.close();
        screen = null;
    }

    void index() {
        run++;
        steps.clear();
        leave();
        light();
        draw();
        LinearLayout header = ui.row(ui.pinned);
        ui.pad(header,13,10);
        ui.iconButton(header,R.drawable.ic_back,tour() ? "Đóng bản mẫu" : "Đóng phòng mẫu",WHITE,INK,this::finish);
        ui.margin(ui.text(header,tour() ? "Bản mẫu" : "Phòng mẫu",21,INK,true),12,0,0);
        LinearLayout intro = ui.card(4);
        ui.text(intro,"Màn hình thật, dữ liệu giả",16,INK,true);
        ui.margin(ui.text(intro,"Bấm thoải mái. Không có gì được gửi đi và tài khoản của bạn không thay đổi.",14,SOFT,false),0,4,12);
        LinearLayout look = ui.row(intro);
        look(look,ui.dark() ? "Đang tối" : "Đang sáng",new Intent(this,GalleryActivity.class).putExtra("dark",!ui.dark()));
        float font = getSharedPreferences("gallery",MODE_PRIVATE).getFloat("font",0);
        look(look,font > 0 ? "Chữ lớn 130%" : "Chữ thường",new Intent(this,GalleryActivity.class).putExtra("font",font > 0 ? 0f : 1.3f));
        if (tour()) {
            LinearLayout card = ui.card(14);
            ui.pad(card,14,4);
            List<Group> all = groups();
            for (String[] stop : TOUR) for (Group group : all) for (Scene scene : group.scenes())
                if (scene.key().equals(stop[0])) row(card,stop[1],scene);
            ui.note(ui.body,"Bấm Quay lại của điện thoại để trở về danh sách này.");
            Log.i(TAG,"READY tour");
            return;
        }
        for (Group group : groups()) {
            ui.margin(ui.text(ui.body,group.title(),15,SOFT,true),18,18,7);
            LinearLayout card = ui.card(0);
            ui.pad(card,14,4);
            for (Scene scene : group.scenes()) row(card,scene.title(),scene);
        }
        Log.i(TAG,"READY index");
    }

    private void row(LinearLayout card, String title, Scene scene) {
        LinearLayout row = ui.row(card);
        row.setMinimumHeight(ui.dp(52));
        ui.flex(ui.text(row,title,15,INK,false));
        ui.icon(row,R.drawable.ic_next,17,SOFT);
        ui.click(row,() -> play(scene));
    }

    private boolean tour() { return getIntent().getBooleanExtra("tour",false); }

    private void look(LinearLayout parent, String label, Intent next) {
        TextView button = ui.action(parent,label,MINT,GREEN,() -> { finish(); startActivity(next.putExtra("tour",tour())); });
        ui.flex(button);
        ui.margin(button,3,0,0);
    }

    private void play(Scene scene) {
        run++;
        playing = scene.key();
        place = "";
        leave();
        ui.pinned.removeAllViews();
        light();
        steps.clear();
        steps.addAll(List.of(scene.steps()));
        screen = scene.open().apply(this);
        draw();
        if (screen instanceof Runnable start) start.run();
        int current = run;
        ui.body.postDelayed(() -> next(current,0),500);
    }

    private void next(int current, int tries) {
        if (current != run || isDestroyed()) return;
        // Made-up data may be captured, so the demo pages can show these screens.
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
        if (ui.dialog != null && ui.dialog.getWindow() != null)
            ui.dialog.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
        String step = steps.peek();
        if (step == null) {
            if (tries == 0) ui.body.postDelayed(() -> { if (current == run) Log.i(TAG,"READY "+playing); },450);
            // A page opened by hand later is unlocked too.
            ui.body.postDelayed(() -> next(current,1),300);
            return;
        }
        if (step.startsWith("wait:")) {
            steps.poll();
            ui.body.postDelayed(() -> next(current,0),Integer.parseInt(step.substring(5)));
            return;
        }
        if (perform(step)) {
            steps.poll();
            ui.body.postDelayed(() -> next(current,0),450);
        } else if (tries > 25) {
            Log.w(TAG,"MISSING "+playing+" "+step);
            steps.clear();
            ui.body.postDelayed(() -> next(current,0),100);
        } else ui.body.postDelayed(() -> next(current,tries+1),150);
    }

    private boolean perform(String step) {
        View root = ui.dialog != null && ui.dialog.isShowing() ? ui.dialog.getWindow().getDecorView() : findViewById(R.id.root);
        String what = step.substring(step.indexOf(':')+1);
        if (step.startsWith("scroll:")) {
            ScrollView page = scroller(root);
            if (page == null) return false;
            if (what.equals("end")) { page.scrollTo(0,1_000_000); return true; }
            View target = find(root,what);
            if (target == null) return false;
            int[] at = new int[2], top = new int[2];
            target.getLocationInWindow(at);
            page.getLocationInWindow(top);
            page.scrollBy(0,at[1]-top[1]-ui.dp(90));
            return true;
        }
        if (step.startsWith("type:")) {
            String label = what.substring(0,what.indexOf('='));
            EditText field = field(root,label);
            if (field == null || !field.isEnabled()) return false;
            field.requestFocus();
            field.setText(what.substring(what.indexOf('=')+1));
            field.setSelection(field.length());
            return true;
        }
        if (step.equals("back:")) {
            if (ui.dialog != null && ui.dialog.isShowing()) ui.dialog.onBackPressed();
            else screen.back();
            return true;
        }
        if (step.startsWith("outside:")) { screen.outside(what); return true; }
        if (step.startsWith("open:")) {
            EditText field = field(root,what);
            return field != null && field.performClick();
        }
        if (step.startsWith("choose:")) {
            android.widget.RadioButton option = root.findViewById(Integer.parseInt(what));
            if (option != null) option.setChecked(true);
            return option != null;
        }
        View target = find(root,what);
        while (target != null && !target.isClickable()) target = target.getParent() instanceof View parent ? parent : null;
        return target != null && target.isEnabled() && target.performClick();
    }

    private static ScrollView scroller(View view) {
        if (view instanceof ScrollView found) return found;
        if (view instanceof ViewGroup group) for (int i=group.getChildCount()-1; i>=0; i--) {
            ScrollView found = scroller(group.getChildAt(i));
            if (found != null) return found;
        }
        return null;
    }

    /** The last match is the one on top. */
    private static View find(View view, String label) {
        if (view.getVisibility() != View.VISIBLE) return null;
        if (view instanceof ViewGroup group) for (int i=group.getChildCount()-1; i>=0; i--) {
            View found = find(group.getChildAt(i),label);
            if (found != null) return found;
        }
        boolean named = label.contentEquals(view.getContentDescription() == null ? "" : view.getContentDescription());
        return named || view instanceof TextView text && !(view instanceof EditText) && label.contentEquals(text.getText()) ? view : null;
    }

    private static EditText field(View view, String label) {
        if (view.getVisibility() != View.VISIBLE) return null;
        if (view instanceof EditText edit) {
            if (label.contentEquals(edit.getHint() == null ? "" : edit.getHint())) return edit;
            return null;
        }
        if (view instanceof ViewGroup group) for (int i=group.getChildCount()-1; i>=0; i--) {
            View child = group.getChildAt(i);
            if (child instanceof TextView title && label.contentEquals(title.getText()) && title.getLabelFor() != View.NO_ID) {
                EditText named = view.getRootView().findViewById(title.getLabelFor());
                if (named != null) return named;
            }
            EditText found = field(child,label);
            if (found != null) return found;
        }
        return null;
    }
}
