package vn.daicaky.hoanphi;

import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import static vn.daicaky.hoanphi.Ui.*;

/** The same green header for every tab that shows data: reload on the left, help on the right. */
final class TabHeader {
    private TabHeader() {}

    static ImageView show(Ui ui, String heading, String reloadLabel, boolean loading, Runnable reload,
                          String helpLabel, Runnable help) {
        LinearLayout header = ui.row(ui.body);
        header.setBackgroundColor(LEAF);
        ui.pad(header, 10, 8);
        ImageView refresh = ui.iconButton(header, R.drawable.ic_refresh, reloadLabel, 0, ON_LEAF, reload);
        enable(refresh, !loading);
        TextView title = ui.text(header, heading, 20, ON_LEAF, true);
        title.setGravity(Gravity.CENTER);
        ui.flex(title);
        ui.iconButton(header, R.drawable.ic_help, helpLabel, 0, ON_LEAF, help);
        return refresh;
    }

    static void enable(ImageView refresh, boolean ready) {
        refresh.setEnabled(ready);
        refresh.setAlpha(ready ? 1f : .4f);
    }

    /** A card that starts on the green of the header. */
    static LinearLayout card(Ui ui, int overlap) {
        LinearLayout backdrop = ui.column(ui.body);
        ui.add(backdrop, new View(ui.a), -1, overlap).setBackgroundColor(LEAF);
        return ui.card(backdrop, -overlap);
    }
}
