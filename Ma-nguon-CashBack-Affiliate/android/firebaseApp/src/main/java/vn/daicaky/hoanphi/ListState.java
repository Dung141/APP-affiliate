package vn.daicaky.hoanphi;

import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import static vn.daicaky.hoanphi.Ui.*;

/** What a list shows besides its rows: a failure, nothing at all, or the button for its next part. */
final class ListState {
    private ListState() {}

    /** The list did not load. Rows from before may still follow. */
    static void problem(Ui ui, LinearLayout parent, String message, boolean loading, Runnable retry) {
        LinearLayout card = ui.card(parent,12);
        TextView text = ui.text(card,message,14,ERROR,false);
        text.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        reload(ui,card,loading,retry);
    }

    /** Loads the page again. "Thử lại" is for one action that failed, such as loading the next part of a list. */
    static void reload(Ui ui, LinearLayout card, boolean loading, Runnable retry) {
        TextView again = ui.action(card,loading ? "Đang tải…" : "Tải lại",MINT,GREEN,retry);
        ui.margin(again,0,10,0);
        again.setEnabled(!loading);
        if (loading) again.setAlpha(.45f);
    }

    /** Shown with figures of an older report. */
    static TextView stale(Ui ui, LinearLayout parent) {
        return ui.text(parent,ServerText.STALE,14,GOLD,true);
    }

    /** Returns the card, so that a list can add the way out of being empty. */
    static LinearLayout empty(Ui ui, LinearLayout parent, int picture, String title, String message) {
        LinearLayout card = ui.card(parent,12);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        ui.pad(card,20,22);
        ImageView icon = ui.icon(card,picture,56,GREEN);
        ui.pad(icon,15,15);
        icon.setBackground(ui.shape(MINT,18));
        TextView heading = ui.text(card,title,17,INK,true);
        heading.setGravity(Gravity.CENTER);
        ui.margin(heading,0,16,0);
        TextView text = ui.text(card,message,14,SOFT,false);
        text.setGravity(Gravity.CENTER);
        text.setLineSpacing(ui.dp(2),1f);
        ui.margin(text,0,7,0);
        return card;
    }

    static void more(Ui ui, LinearLayout parent, int side, More more, String part, String label, boolean ready, Runnable load) {
        LinearLayout box = ui.column(parent);
        ui.margin(box,side,12,4);
        String problem = more.problem(part);
        if (!problem.isEmpty()) {
            TextView text = ui.text(box,problem,14,ERROR,false);
            text.setBackground(ui.shape(ROSE,14));
            ui.pad(text,12,10);
            ui.margin(text,0,0,8);
            text.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        }
        BusyButton button = new BusyButton(ui,box,problem.isEmpty() ? label : "Thử lại",0,false,load);
        if (more.loading(part)) button.busy("Đang tải…");
        else button.view.setEnabled(ready);
        // The message takes the place of the button and would push it under the menu.
        if (!problem.isEmpty() && more.news()) box.post(() -> box.requestRectangleOnScreen(
                new android.graphics.Rect(0,0,box.getWidth(),box.getHeight() + ui.dp(12))));
    }
}
