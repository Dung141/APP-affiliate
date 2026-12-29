package vn.daicaky.hoanphi;

import android.app.Activity;
import android.app.Dialog;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.InputType;
import android.text.method.PasswordTransformationMethod;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.widget.*;
import static android.view.ViewGroup.LayoutParams.*;

final class Ui {
    static final int GREEN=0xff0c4337, INK=0xff152821, SOFT=0xff586861,
            MINT=0xffe7f3eb, GOLD=0xff875400, CREAM=0xfff9f1db, MONEY=0xff087557,
            WHITE=0xffffffff, LIGHT=0xfff1f2ec, ERROR=0xffa03927, BORDER=0xffe1e6df;
    static final int PAPER=0xfff7f6f1, LINE=0xffedeee9, TINT=0xfff2faf5,
            ROSE=0xffffeae5, PEACH=0xfffff0e9, ORANGE=0xffbc421d;
    /** Header and main button green, with the only text colour allowed on it. Both stay the same at night. */
    static final int LEAF=0xff09c25e, ON_LEAF=0xff0b4236;
    final Activity a;
    /** The footer keeps a main action in view below the scrolling content. */
    final LinearLayout body,nav,pinned,footer;
    private ThemeColors colors;
    final ScrollView scroll;
    Dialog dialog;

    Ui(Activity a) {
        this.a=a;
        body=a.findViewById(R.id.content);
        nav=a.findViewById(R.id.nav);
        pinned=a.findViewById(R.id.pinned);
        footer=a.findViewById(R.id.footer);
        scroll=a.findViewById(R.id.scroll);
        applyAppearance(savedDark(a));
    }
    static boolean savedDark(Activity a) {
        return a.getSharedPreferences("appearance",Activity.MODE_PRIVATE).getBoolean("dark",false);
    }
    boolean dark() { return colors.dark; }
    /** Text is large enough that labels no longer fit side by side. */
    boolean largeText() { return a.getResources().getConfiguration().fontScale >= 1.15f; }
    int fg(int color) { return colors.text(color); }
    int bg(int color) { return colors.surface(color); }
    void setDark(boolean dark) {
        a.getSharedPreferences("appearance",Activity.MODE_PRIVATE).edit().putBoolean("dark",dark).apply();
        a.setTheme(dark ? R.style.DarkAppTheme : R.style.AppTheme);
        applyAppearance(dark);
    }
    @SuppressWarnings("deprecation")
    private void applyAppearance(boolean dark) {
        colors=new ThemeColors(dark);
        scroll.setBackgroundColor(bg(PAPER));
        pinned.setBackgroundColor(bg(PAPER));
        footer.setBackgroundColor(bg(PAPER));
        a.findViewById(R.id.navFrame).setBackgroundColor(bg(PAPER));
        nav.setBackground(shape(WHITE,32));
        Window w=a.getWindow();
        if (android.os.Build.VERSION.SDK_INT < 35) w.setNavigationBarColor(bg(PAPER));
        View decor=w.getDecorView();
        int flags=decor.getSystemUiVisibility();
        decor.setSystemUiVisibility(dark ? flags & ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
                : flags | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
    }
    /** A green top for the main pages, a pale one for pages with a pinned title. */
    @SuppressWarnings("deprecation")
    void top(boolean pale) {
        int color=pale?bg(PAPER):LEAF;
        a.findViewById(R.id.root).setBackgroundColor(color);
        if (android.os.Build.VERSION.SDK_INT < 35) a.getWindow().setStatusBarColor(color);
        View decor=a.getWindow().getDecorView();
        int flags=decor.getSystemUiVisibility();
        // The green needs dark status icons in both themes.
        decor.setSystemUiVisibility(!pale || !dark() ? flags | View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                : flags & ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
    }
    int dp(int v) { return Math.round(v*a.getResources().getDisplayMetrics().density); }
    GradientDrawable shape(int color,int radius) {
        GradientDrawable bg=new GradientDrawable();
        bg.setColor(bg(color));bg.setCornerRadius(dp(radius));return bg;
    }
    <T extends View> T add(LinearLayout p,T child,int w,int h) {
        p.addView(child,new LinearLayout.LayoutParams(w>0?dp(w):w,h>0?dp(h):h));return child;
    }
    void margin(View v,int h,int t,int b) {
        LinearLayout.LayoutParams p=(LinearLayout.LayoutParams)v.getLayoutParams();
        p.setMargins(dp(h),dp(t),dp(h),dp(b)); v.setLayoutParams(p);
    }
    void flex(View v) {
        LinearLayout.LayoutParams p=(LinearLayout.LayoutParams)v.getLayoutParams();
        p.width=0;p.weight=1;v.setLayoutParams(p);
    }
    void pad(View v,int h,int y) { v.setPadding(dp(h),dp(y),dp(h),dp(y)); }
    LinearLayout group(LinearLayout parent,boolean horizontal) {
        LinearLayout g=new LinearLayout(a);
        g.setOrientation(horizontal?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        if(horizontal)g.setGravity(Gravity.CENTER_VERTICAL);
        // Otherwise the shadow of the last card in a group ends in a straight edge.
        g.setClipChildren(false);g.setClipToPadding(false);
        return add(parent,g,MATCH_PARENT,WRAP_CONTENT);
    }
    LinearLayout row(LinearLayout p){return group(p,true);}
    LinearLayout column(LinearLayout p){return group(p,false);}
    LinearLayout card(int top) {
        return card(body,top);
    }
    LinearLayout card(LinearLayout parent,int top) {
        LinearLayout c=column(parent);c.setBackground(shape(WHITE,22));c.setElevation(dp(2));
        margin(c,14,top,0);pad(c,16,16);return c;
    }
    void click(View v,Runnable r) {
        v.setOnClickListener(x->r.run());v.setFocusable(true);
        v.setForeground(new RippleDrawable(ColorStateList.valueOf(dark()?0x269ce3ca:0x22087557),null,shape(WHITE,20)));
    }
    TextView text(LinearLayout p,String value,int size,int color,boolean bold) {
        TextView t=new TextView(a);t.setText(value);t.setTextSize(size);t.setTextColor(fg(color));
        if(bold)t.setTypeface(Typeface.DEFAULT_BOLD);
        return add(p,t,p.getOrientation()==LinearLayout.HORIZONTAL?WRAP_CONTENT:MATCH_PARENT,WRAP_CONTENT);
    }
    TextView action(LinearLayout p,String title,int bg,int fg,Runnable fn) {
        TextView t=text(p,title,15,fg,true);
        t.setGravity(Gravity.CENTER);t.setMinHeight(dp(48));pad(t,10,8);
        t.setBackground(shape(bg,28));click(t,fn);return t;
    }
    TextView primary(LinearLayout p,String title,Runnable fn){
        TextView t=action(p,title,LEAF,ON_LEAF,fn);t.setTextSize(17);t.setMinHeight(dp(54));return t;
    }
    ImageView icon(LinearLayout p,int res,int size,int tint) {
        ImageView i=add(p,new ImageView(a),size,size);i.setImageResource(res);
        if(tint!=0)i.setColorFilter(fg(tint));
        return i;
    }
    ImageView iconButton(LinearLayout p,int res,String label,int bg,int fg,Runnable fn){
        ImageView i=icon(p,res,48,fg);pad(i,12,12);i.setBackground(shape(bg,24));
        i.setContentDescription(label);click(i,fn);return i;
    }
    void divider(LinearLayout p) {
        View d=add(p,new View(a),MATCH_PARENT,1);d.setBackgroundColor(bg(BORDER));margin(d,0,9,9);
    }
    TextView note(LinearLayout p,String s){
        TextView t=text(p,s,13,SOFT,false);t.setGravity(Gravity.CENTER);margin(t,10,10,8);return t;
    }
    void pair(LinearLayout p,String label,String value,int color) {
        LinearLayout r=row(p);pad(r,0,7);
        flex(text(r,label,14,SOFT,false));TextView v=text(r,value,15,color,true);flex(v);v.setGravity(Gravity.END);
    }
    void item(LinearLayout p,int res,String title,String sub,Runnable fn) {
        LinearLayout r=row(p);pad(r,0,8);click(r,fn);
        ImageView i=icon(r,res,44,GREEN);i.setBackground(shape(MINT,14));pad(i,10,10);
        LinearLayout g=column(r);flex(g);margin(g,10,0,0);
        text(g,title,15,INK,true);
        if(!sub.isEmpty())text(g,sub,13,SOFT,false);
        icon(r,R.drawable.ic_next,18,SOFT);
    }
    /** The options of a question are numbered from 1. A label that points at one of them is read out for the wrong part. */
    private static int fieldId() { int id;do id=View.generateViewId();while(id<100);return id; }

    EditText field(LinearLayout p,String label,String hint,int type) {
        View field=a.getLayoutInflater().inflate(R.layout.field,p,false);p.addView(field);
        TextView title=field.findViewById(R.id.label);title.setText(label);title.setTextColor(fg(SOFT));
        field.findViewById(R.id.control).setBackground(shape(LIGHT,16));
        EditText e=field.findViewById(R.id.value);
        e.setTextColor(fg(INK));e.setHintTextColor(fg(SOFT));
        e.setId(fieldId());title.setLabelFor(e.getId());
        e.setInputType(InputType.TYPE_CLASS_TEXT|type);e.setHint(hint);e.setTypeface(Typeface.DEFAULT);
        if(type==InputType.TYPE_TEXT_VARIATION_PASSWORD) {
            ImageButton eye=field.findViewById(R.id.reveal);
            eye.setColorFilter(fg(GREEN));
            eye.setVisibility(View.VISIBLE);eye.setImageResource(R.drawable.ic_eye);eye.setContentDescription("Hiện mật khẩu");
            eye.setOnClickListener(v->{
                boolean show=e.getTransformationMethod() instanceof PasswordTransformationMethod;
                int pos=e.getSelectionEnd();
                e.setTransformationMethod(show?null:PasswordTransformationMethod.getInstance());
                eye.setImageResource(show?R.drawable.ic_hide:R.drawable.ic_eye);
                eye.setContentDescription(show?"Ẩn mật khẩu":"Hiện mật khẩu");
                e.setSelection(Math.max(0,pos));
            });
        }
        e.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) {}
            public void afterTextChanged(android.text.Editable s) { problem(e,""); }
        });
        return e;
    }
    /** Explain what is wrong right below the field. It disappears once the field changes, and is scrolled into view. */
    void problem(EditText e,String message) {
        View control=(View)e.getParent();
        TextView text=((View)control.getParent()).findViewById(R.id.problem);
        boolean wrong=!message.isEmpty();
        if(!wrong && text.getVisibility()==View.GONE)return;
        text.setTextColor(fg(ERROR));text.setText(message);
        text.setVisibility(wrong?View.VISIBLE:View.GONE);
        GradientDrawable bg=shape(LIGHT,16);
        if(wrong)bg.setStroke(dp(2),fg(ERROR));
        control.setBackground(bg);
        if(!wrong)return;
        e.requestFocus();
        // A button fixed below the page could cover the message.
        text.post(()->text.requestRectangleOnScreen(new android.graphics.Rect(0,0,text.getWidth(),text.getHeight()+dp(12))));
    }
    /** Room for a message about the whole form. It takes no space until tell() fills it. */
    TextView notice(LinearLayout p) {
        TextView t=text(p,"",14,INK,false);pad(t,12,10);margin(t,0,0,12);
        t.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);t.setVisibility(View.GONE);return t;
    }
    void tell(TextView notice,String message,Tone tone) {
        notice.setVisibility(message.isEmpty()?View.GONE:View.VISIBLE);
        notice.setText(message);
        if(message.isEmpty())return;
        notice.setTextColor(fg(tone.text));notice.setBackground(shape(tone.surface,14));
        notice.post(()->notice.requestRectangleOnScreen(new android.graphics.Rect(0,0,notice.getWidth(),notice.getHeight()+dp(12))));
    }
    /** Title of a page opened on top of a tab. It stays in place while the page scrolls. */
    ImageView header(String title,Runnable back) {
        LinearLayout row=row(pinned);pad(row,14,12);
        ImageView button=iconButton(row,R.drawable.ic_back,"Quay lại",WHITE,GREEN,back);
        TextView heading=text(row,title,21,INK,true);flex(heading);margin(heading,11,0,0);
        return button;
    }
    /** The main action of a page stays at the bottom, above the keyboard. */
    TextView bottom(String label,Runnable fn) {
        View edge=add(footer,new View(a),MATCH_PARENT,1);edge.setBackgroundColor(bg(LINE));
        TextView button=primary(footer,label,fn);margin(button,14,10,10);
        return button;
    }
    /** Says what is being sent. Loading a page shows grey shapes instead. */
    void working(LinearLayout parent,String message) {
        LinearLayout card=column(parent);card.setGravity(Gravity.CENTER_HORIZONTAL);pad(card,16,28);
        add(card,new ProgressBar(a),40,40);
        TextView label=text(card,message,16,INK,true);label.setGravity(Gravity.CENTER);
        label.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);margin(label,0,14,0);
    }
    /** One option of a list where only one can be chosen. */
    RadioButton choice(RadioGroup parent,int id,String title,String detail) {
        RadioButton choice=new RadioButton(a);choice.setId(id);
        android.text.SpannableString text=new android.text.SpannableString(title+"\n"+detail);
        text.setSpan(new android.text.style.StyleSpan(Typeface.BOLD),0,title.length(),0);
        text.setSpan(new android.text.style.ForegroundColorSpan(fg(SOFT)),title.length(),text.length(),0);
        choice.setText(text);choice.setTextSize(14);choice.setTextColor(fg(INK));
        choice.setButtonTintList(ColorStateList.valueOf(fg(GREEN)));
        choice.setPadding(dp(8),dp(8),0,dp(8));
        parent.addView(choice,new RadioGroup.LayoutParams(MATCH_PARENT,WRAP_CONTENT));
        return choice;
    }
    void close(){if(dialog!=null)dialog.dismiss();dialog=null;}
    LinearLayout sheet(String title) {
        close();
        dialog=new Dialog(a);dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        ScrollView sc=new ScrollView(a);
        LinearLayout c=new LinearLayout(a);c.setOrientation(LinearLayout.VERTICAL);pad(c,20,20);
        sc.addView(c);dialog.setContentView(sc);
        LinearLayout r=row(c);flex(text(r,title,21,INK,true));iconButton(r,R.drawable.ic_clear,"Đóng",LIGHT,INK,this::close);
        dialog.setCanceledOnTouchOutside(true);
        Window w=dialog.getWindow();w.setGravity(Gravity.BOTTOM);
        w.setBackgroundDrawable(shape(WHITE,24));
        // A sheet over a protected screen shows the same bank details.
        w.addFlags(a.getWindow().getAttributes().flags & android.view.WindowManager.LayoutParams.FLAG_SECURE);
        dialog.show();w.setLayout(MATCH_PARENT,WRAP_CONTENT);return c;
    }
    void info(String title,String message){
        LinearLayout c=sheet(title);
        TextView t=text(c,message,15,SOFT,false);margin(t,0,14,18);
        primary(c,"Đã hiểu",this::close);
    }
}
