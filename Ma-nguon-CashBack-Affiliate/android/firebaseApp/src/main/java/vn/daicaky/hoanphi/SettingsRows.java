package vn.daicaky.hoanphi;

import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.Switch;
import android.widget.TextView;
import java.util.function.Consumer;
import static vn.daicaky.hoanphi.Ui.*;

final class SettingsRows {
    private final Ui ui;

    SettingsRows(Ui ui, Runnable back) {
        this(ui, back, "Cài đặt", "Quay lại Hồ sơ");
    }

    SettingsRows(Ui ui, Runnable back, String title, String label) {
        this.ui = ui;
        LinearLayout header = ui.row(ui.pinned);
        ui.pad(header,13,10);
        ui.iconButton(header,R.drawable.ic_back,label,WHITE,INK,back);
        ui.margin(ui.text(header,title,21,INK,true),12,0,0);
    }

    void identity(String name, String masked, boolean verified, Runnable edit) {
        LinearLayout card = ui.card(4);
        ui.pad(card,16,14);
        LinearLayout row = ui.row(card);
        FrameLayout portrait = ui.add(row,new FrameLayout(ui.a),62,62);
        TextView initial = new TextView(ui.a);
        initial.setText(LinkText.initial(name));
        initial.setTextSize(24);
        initial.setTypeface(Typeface.DEFAULT_BOLD);
        initial.setTextColor(ui.fg(GREEN));
        initial.setGravity(Gravity.CENTER);
        initial.setBackground(ui.shape(MINT,31));
        portrait.addView(initial,new FrameLayout.LayoutParams(ui.dp(60),ui.dp(60)));
        ImageView pencil = new ImageView(ui.a);
        pencil.setImageResource(R.drawable.ic_edit);
        pencil.setColorFilter(WHITE);
        GradientDrawable ring = ui.shape(GREEN,14);
        ring.setStroke(ui.dp(2),ui.bg(WHITE));
        pencil.setBackground(ring);
        ui.pad(pencil,6,6);
        pencil.setContentDescription("Sửa tên hiển thị");
        portrait.addView(pencil,new FrameLayout.LayoutParams(ui.dp(26),ui.dp(26),Gravity.END|Gravity.BOTTOM));
        LinearLayout labels = ui.column(row);
        ui.flex(labels);
        ui.margin(labels,12,0,0);
        TextView title = ui.text(labels,name,20,INK,true);
        title.setMaxLines(2);
        title.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout address = ui.row(labels);
        ui.margin(address,0,4,0);
        TextView email = ui.text(address,masked,14,SOFT,false);
        email.setSingleLine();
        email.setEllipsize(TextUtils.TruncateAt.MIDDLE);
        ui.flex(email);
        if (verified) ui.icon(address,R.drawable.ic_verified,18,MONEY).setContentDescription("Email đã xác minh");
        ui.click(card,edit);
    }

    LinearLayout section(String heading) {
        TextView title = ui.text(ui.body,heading,15,SOFT,true);
        ui.margin(title,17,21,9);
        LinearLayout group = ui.card(0);
        group.setElevation(ui.dp(1));
        ui.pad(group,14,0);
        return group;
    }

    private LinearLayout line(LinearLayout group) {
        if (group.getChildCount() > 0) ui.add(group,new View(ui.a),-1,1).setBackgroundColor(ui.bg(LINE));
        LinearLayout row = ui.row(group);
        row.setMinimumHeight(ui.dp(61));
        ui.pad(row,0,10);
        return row;
    }

    private void icon(LinearLayout row,int res,int color,int background) {
        ImageView icon = ui.icon(row,res,40,color);
        icon.setBackground(ui.shape(background,13));
        ui.pad(icon,11,11);
    }

    void item(LinearLayout group, int res, int color, int background, String label, String detail, Runnable action) {
        LinearLayout row = line(group);
        icon(row,res,color,background);
        TextView title = ui.text(row,label,15,INK,true);
        ui.flex(title);
        ui.margin(title,10,0,0);
        if (!detail.isEmpty()) {
            TextView value = ui.text(row,detail,14,SOFT,false);
            value.setMaxWidth((int)(ui.a.getResources().getDisplayMetrics().widthPixels * .32f));
            value.setSingleLine();
            value.setEllipsize(TextUtils.TruncateAt.END);
            value.setGravity(Gravity.END);
            ui.margin(value,4,0,0);
        }
        ui.icon(row,R.drawable.ic_next,17,SOFT);
        ui.click(row,action);
    }

    void appearance(Runnable redraw) {
        LinearLayout group = section("Hiển thị");
        LinearLayout head = line(group);
        icon(head,ui.dark() ? R.drawable.ic_moon : R.drawable.ic_sun,GREEN,MINT);
        TextView label = ui.text(head,"Giao diện",16,INK,true);
        ui.flex(label);
        ui.margin(label,10,0,0);
        ui.text(head,ui.dark() ? "Tối" : "Sáng",15,GREEN,true);
        LinearLayout bar = ui.row(group);
        bar.setBackground(ui.shape(LIGHT,28));
        ui.pad(bar,4,4);
        ui.margin(bar,0,0,14);
        for (boolean dark : new boolean[]{false,true}) {
            boolean selected = dark == ui.dark();
            LinearLayout choice = ui.row(bar);
            ui.flex(choice);
            choice.setGravity(Gravity.CENTER);
            choice.setMinimumHeight(ui.dp(48));
            ui.pad(choice,6,8);
            choice.setBackground(ui.shape(selected ? LEAF : 0,28));
            choice.setSelected(selected);
            int color = selected ? ON_LEAF : INK;
            ui.icon(choice,dark ? R.drawable.ic_moon : R.drawable.ic_sun,20,color);
            TextView name = ui.text(choice,dark ? "Tối" : "Sáng",15,color,true);
            name.setPaddingRelative(ui.dp(7),0,0,0);
            name.setSelected(selected);
            ui.click(choice,() -> {
                if (ui.dark() == dark) return;
                ui.setDark(dark);
                redraw.run();
            });
        }
    }

    @SuppressWarnings("deprecation")
    void toggle(LinearLayout group,String label,String hint,boolean checked,Consumer<Boolean> update) {
        LinearLayout row = line(group);
        LinearLayout words = ui.column(row);
        ui.flex(words);
        ui.text(words,label,16,INK,true);
        ui.margin(ui.text(words,hint,14,SOFT,false),0,3,0);
        Switch control = ui.add(row,new Switch(ui.a),-2,48);
        ui.margin(control,5,0,0);
        control.setShowText(false);
        control.setSplitTrack(false);
        control.setSwitchMinWidth(ui.dp(48));
        GradientDrawable track = ui.shape(WHITE,14);
        track.setSize(ui.dp(48),ui.dp(26));
        control.setTrackDrawable(track);
        GradientDrawable knob = new GradientDrawable();
        knob.setShape(GradientDrawable.OVAL);
        knob.setColor(WHITE);
        knob.setSize(ui.dp(20),ui.dp(20));
        LayerDrawable thumb = new LayerDrawable(new Drawable[]{knob});
        int gap = ui.dp(3);
        thumb.setLayerInset(0,gap,gap,gap,gap);
        control.setThumbDrawable(thumb);
        int[][] states = {{android.R.attr.state_checked},{}};
        control.setTrackTintList(new ColorStateList(states,
                new int[]{ui.dark() ? 0xff218765 : MONEY,ui.dark() ? 0xff57635e : 0xffacb8b1}));
        control.setThumbTintList(ColorStateList.valueOf(WHITE));
        control.setContentDescription(label);
        control.setChecked(checked);
        control.setOnCheckedChangeListener((button,value) -> update.accept(value));
        ui.click(row,control::toggle);
    }
}
