package vn.daicaky.hoanphi;

import android.widget.LinearLayout;
import static vn.daicaky.hoanphi.Ui.*;

/** Help in short parts, each under its own heading, so that one question can be found at a glance. */
final class HelpSheet {
    private HelpSheet() {}

    /** parts: heading, text, heading, text… */
    static LinearLayout show(Ui ui, String title, String... parts) {
        LinearLayout sheet = ui.sheet(title);
        for (int i=0; i<parts.length; i+=2) {
            ui.margin(ui.text(sheet,parts[i],16,INK,true),0,14,3);
            ui.text(sheet,parts[i+1],15,SOFT,false);
        }
        ui.margin(ui.primary(sheet,"Đã hiểu",ui::close),0,20,0);
        return sheet;
    }
}
