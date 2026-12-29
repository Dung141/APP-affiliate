package vn.daicaky.hoanphi;

import android.content.res.ColorStateList;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import static vn.daicaky.hoanphi.Ui.*;

/** A wide button that says what it is doing until the answer arrives. */
final class BusyButton {
    final LinearLayout view;
    private final TextView label;
    private final ProgressBar wheel;
    private final ImageView picture;
    private final String title;

    /** The main button is green; any other one has an outline. A picture of 0 means none. */
    BusyButton(Ui ui, LinearLayout parent, String title, int picture, boolean main, Runnable fn) {
        this.title = title;
        view = ui.row(parent);
        view.setGravity(Gravity.CENTER);
        view.setMinimumHeight(ui.dp(main ? 54 : 52));
        ui.pad(view,14,8);
        android.graphics.drawable.GradientDrawable shape = ui.shape(main ? LEAF : WHITE,28);
        if (!main) shape.setStroke(ui.dp(1),ui.bg(BORDER));
        view.setBackground(shape);
        ui.click(view,fn);
        int color = main ? ON_LEAF : INK;
        wheel = ui.add(view,new ProgressBar(ui.a),22,22);
        wheel.setIndeterminateTintList(ColorStateList.valueOf(ui.fg(color)));
        wheel.setVisibility(View.GONE);
        gap(ui,wheel);
        this.picture = picture == 0 ? null : ui.icon(view,picture,20,0);
        if (this.picture != null) gap(ui,this.picture);
        label = ui.text(view,title,main ? 17 : 15,color,true);
        label.setGravity(Gravity.CENTER);
        label.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
    }

    private static void gap(Ui ui, View view) {
        ((LinearLayout.LayoutParams)view.getLayoutParams()).setMarginEnd(ui.dp(10));
    }

    /** Plain red text, for giving something up. */
    void quiet(Ui ui) {
        view.setBackground(null);
        label.setTextColor(ui.fg(ERROR));
        wheel.setIndeterminateTintList(ColorStateList.valueOf(ui.fg(ERROR)));
    }

    void busy(String doing) {
        view.setEnabled(false);
        wheel.setVisibility(View.VISIBLE);
        if (picture != null) picture.setVisibility(View.GONE);
        label.setText(doing);
    }

    void idle() {
        view.setEnabled(true);
        wheel.setVisibility(View.GONE);
        if (picture != null) picture.setVisibility(View.VISIBLE);
        label.setText(title);
    }

    /** Everything else on the page waits, and looks like it. */
    static void lock(View root, BusyButton busy, boolean locked) {
        if (busy != null && root == busy.view) return;
        root.setEnabled(!locked);
        if (root.isClickable() || root instanceof EditText) { root.setAlpha(locked ? .45f : 1f); }
        if (root instanceof ViewGroup group)
            for (int i=0; i<group.getChildCount(); i++) lock(group.getChildAt(i),busy,locked);
    }
}
