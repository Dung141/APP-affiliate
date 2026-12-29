package vn.daicaky.hoanphi;

import android.graphics.Paint;
import android.util.TypedValue;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.function.IntConsumer;
import static vn.daicaky.hoanphi.Ui.*;

/** The filters above a list. Every choice stays on screen, on more lines when the text is large. */
final class FilterBar {
    private static final int SIZE = 14, SIDE = 8;
    private final Ui ui;
    private final ArrayList<TextView> pills = new ArrayList<>();
    final LinearLayout view;

    FilterBar(Ui ui, LinearLayout parent, String[] labels, IntConsumer choose) {
        this.ui = ui;
        view = ui.column(parent);
        view.setBackground(ui.shape(WHITE, 20));
        view.setElevation(ui.dp(1));
        ui.margin(view, 14, 0, 0);
        ui.pad(view, 5, 5);
        android.util.DisplayMetrics screen = ui.a.getResources().getDisplayMetrics();
        Paint paint = new Paint();
        paint.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        paint.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, SIZE, screen));
        float[] widths = new float[labels.length];
        for (int i=0; i<labels.length; i++) widths[i] = (float)Math.ceil(paint.measureText(labels[i])) + 2*ui.dp(SIDE);
        int columns = columns(widths, screen.widthPixels - ui.dp(2*(14+5)));
        LinearLayout line = null;
        for (int i=0; i<labels.length; i++) {
            int index = i;
            if (i % columns == 0) line = ui.row(view);
            TextView pill = ui.action(line, labels[i], WHITE, INK, () -> choose.accept(index));
            if (columns == labels.length) ((LinearLayout.LayoutParams)pill.getLayoutParams()).weight = 1;
            else ui.flex(pill);
            pill.setTextSize(SIZE);
            // setSingleLine() would replace the minimum height with one line of text.
            pill.setMaxLines(1);
            ui.pad(pill, SIDE, 6);
            pills.add(pill);
        }
    }

    /** One line when every label fits, otherwise two columns, or one column for very large text. */
    static int columns(float[] widths, float room) {
        float sum = 0, widest = 0;
        for (float width : widths) {
            sum += width;
            widest = Math.max(widest, width);
        }
        return sum <= room ? widths.length : widest * 2 <= room ? 2 : 1;
    }

    void select(int active, boolean enabled) {
        for (int i=0; i<pills.size(); i++) {
            TextView pill = pills.get(i);
            boolean selected = i == active;
            pill.setSelected(selected);
            pill.setEnabled(enabled);
            pill.setBackground(ui.shape(selected ? LEAF : WHITE, 16));
            pill.setTextColor(ui.fg(selected ? ON_LEAF : INK));
        }
    }
}
