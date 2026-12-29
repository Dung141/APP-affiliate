package vn.daicaky.hoanphi;

import android.app.Dialog;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.Window;
import android.view.animation.DecelerateInterpolator;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import static android.view.ViewGroup.LayoutParams.*;
import static vn.daicaky.hoanphi.Ui.*;

/** The title, the dismiss control and the action stay in view while the order scrolls. */
final class OrderSheet {

    static LinearLayout open(Ui ui, Runnable support) {
        ui.close();
        Dialog dialog = new Dialog(ui.a);
        ui.dialog = dialog;
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout root = new LinearLayout(ui.a);
        root.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable paper = ui.shape(PAPER, 0);
        float r = ui.dp(28);
        paper.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});
        root.setBackground(paper);
        root.setClipToOutline(true);

        LinearLayout header = ui.column(root);
        header.setGravity(Gravity.CENTER_HORIZONTAL);
        View handle = ui.add(header, new View(ui.a), 42, 4);
        handle.setBackground(ui.shape(ui.dark() ? ui.fg(SOFT) : 0xffcdd2ca, 2));
        ui.margin(handle,0,10,5);
        LinearLayout toolbar = ui.row(header);
        ui.margin(toolbar,16,0,6);
        ui.flex(ui.text(toolbar,"Tiền hoàn của đơn",22,INK,true));
        ui.iconButton(toolbar, R.drawable.ic_clear,"Đóng chi tiết",WHITE,INK,ui::close);
        header.setOnTouchListener(new View.OnTouchListener() {
            private float start;
            @Override public boolean onTouch(View view, MotionEvent e) {
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        root.animate().cancel();
                        start = e.getRawY() - root.getTranslationY();
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        root.setTranslationY(Math.max(0, e.getRawY() - start));
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (root.getTranslationY() > ui.dp(78)) {
                            dialog.dismiss();
                            return true;
                        }
                        view.performClick();
                        break;
                    case MotionEvent.ACTION_CANCEL:
                        break;
                    default:
                        return false;
                }
                root.animate().translationY(0).setDuration(180)
                        .setInterpolator(new DecelerateInterpolator()).start();
                return true;
            }
        });

        ScrollView scroll = ui.add(root, new ScrollView(ui.a), MATCH_PARENT, 0);
        ((LinearLayout.LayoutParams)scroll.getLayoutParams()).weight = 1;
        scroll.setVerticalScrollBarEnabled(false);
        LinearLayout body = new LinearLayout(ui.a);
        body.setOrientation(LinearLayout.VERTICAL);
        ui.pad(body,16,6);
        scroll.addView(body, MATCH_PARENT, WRAP_CONTENT);
        LinearLayout footer = ui.column(root);
        View rule = ui.add(footer,new View(ui.a),MATCH_PARENT,1);
        rule.setBackgroundColor(ui.bg(LINE));
        ui.margin(ui.action(footer,"Báo vấn đề về đơn",MINT,GREEN,support),16,12,14);

        dialog.setContentView(root);
        dialog.setCanceledOnTouchOutside(true);
        dialog.setOnDismissListener(d -> { if (ui.dialog == dialog) ui.dialog = null; });
        Window window = dialog.getWindow();
        window.setGravity(Gravity.BOTTOM);
        window.setBackgroundDrawableResource(android.R.color.transparent);
        window.setDimAmount(.39f);
        window.setWindowAnimations(R.style.OrderSheetMotion);
        int height = ui.a.getResources().getDisplayMetrics().heightPixels;
        window.setLayout(MATCH_PARENT, Math.round(height * (height < ui.dp(560) ? .94f : .81f)));
        dialog.show();
        return body;
    }
}
