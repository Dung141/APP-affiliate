package vn.daicaky.hoanphi;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.os.Bundle;
import android.text.InputType;
import android.text.InputFilter;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
import java.text.NumberFormat;
import java.util.Locale;
import static vn.daicaky.hoanphi.Ui.*;
import static vn.daicaky.hoanphi.DemoStore.*;
import static android.text.InputType.*;

public final class MainActivity extends Activity {
    private static final DemoStore store=new DemoStore();
    private static final String[] TABS={"Trang chủ","Link đã tạo","Đơn hàng","Hồ sơ"};
    private static final String[] GROUPS={"Tất cả","Đang xử lý","Hoàn thành","Đã hủy"};
    private static final int[] ICONS={R.drawable.ic_home,R.drawable.ic_link,R.drawable.ic_box,R.drawable.ic_user};
    private static final int LOGIN=-1, REGISTER=-2, FORGOT=-3;
    private static final String SAMPLE="https://shopee.vn/product/123/456";
    private static final String DISCLAIMER="Bản thử ngoại tuyến · Chỉ dùng thông tin giả lập";
    private final NumberFormat number=NumberFormat.getIntegerInstance(Locale.forLanguageTag("vi-VN"));
    private Ui ui;
    private int page,filter;
    private boolean hidden;
    private String draft="";
    private EditText linkInput;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.activity_main);
        ui=new Ui(this);
        View root=findViewById(R.id.root);
        if(android.os.Build.VERSION.SDK_INT>=35) {
            root.setOnApplyWindowInsetsListener((v,insets)->{
                android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars()
                        |WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
                v.setPadding(bars.left,bars.top,bars.right,bars.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        if(state!=null){
            hidden=state.getBoolean("hidden");
            filter=state.getInt("filter");
            draft=state.getString("draft","");
            page=state.getInt("page");
            if(store.active==null && page>=0) {page=LOGIN;draft="";}
        } else {
            page=store.active==null?LOGIN:0;
            accept(getIntent());
        }
        render();
    }
    @Override protected void onNewIntent(Intent intent){
        super.onNewIntent(intent);
        if(accept(intent))render();
    }
    private boolean accept(Intent intent) {
        if(!Intent.ACTION_SEND.equals(intent.getAction())||!"text/plain".equals(intent.getType()))return false;
        CharSequence shared=intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
        if(shared==null||shared.length()>4096){toast("Nội dung chia sẻ trống hoặc quá dài.");return false;}
        draft=shared.toString();page=store.active==null?LOGIN:0;
        setIntent(new Intent(this,MainActivity.class));
        return true;
    }
    private void saveDraft(){ if(linkInput!=null)draft=value(linkInput); }
    @Override protected void onSaveInstanceState(Bundle state){
        saveDraft();state.putString("draft",draft);state.putInt("page",page);
        state.putInt("filter",filter);state.putBoolean("hidden",hidden);
        super.onSaveInstanceState(state);
    }
    @Override protected void onDestroy(){ui.close();super.onDestroy();}
    @Override public void onBackPressed(){
        if(page==REGISTER||page==FORGOT)go(LOGIN);
        else if(page>0)go(0);
        else super.onBackPressed();
    }
    private void go(int target){saveDraft();page=target;filter=0;render();}
    private void render(){
        ui.close();linkInput=null;
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(ui.body.getWindowToken(),0);
        ui.body.removeAllViews();ui.nav.removeAllViews();
        findViewById(R.id.navFrame).setVisibility(page<0?View.GONE:View.VISIBLE);
        if(page<0)auth();
        else {
            navigation();
            if(page==0)home();
            else {
                LinearLayout bar=ui.row(ui.body);ui.pad(bar,16,12);
                ui.flex(ui.text(bar,TABS[page],23,GREEN,true));
                ui.iconButton(bar,R.drawable.ic_help,"Hướng dẫn",WHITE,GREEN,this::guide);
                if(page==1)links();
                if(page==2)orders();
                if(page==3)profile();
            }
            ui.note(ui.body,"Dữ liệu mẫu · Không giao dịch thật");
        }
        ui.body.requestFocus();ui.scroll.scrollTo(0,0);
    }
    private void navigation(){
        for(int i=0;i<4;i++){
            int target=i;
            LinearLayout cell=ui.column(ui.nav);ui.flex(cell);cell.setGravity(Gravity.CENTER);
            ui.pad(cell,0,7);
            if(i==page)cell.setBackground(ui.shape(MINT,23));
            int color=i==page?GREEN:SOFT;
            ui.icon(cell,ICONS[i],22,color);
            ui.text(cell,TABS[i],getResources().getConfiguration().screenWidthDp<355?11:12,color,i==page)
                    .setGravity(Gravity.CENTER);
            cell.setSelected(page==i);ui.click(cell,()->go(target));
        }
    }
    private String value(EditText input){return input.getText().toString();}
    private void toast(String text){Toast.makeText(this,text,Toast.LENGTH_SHORT).show();}
    private void auth(){
        LinearLayout head=ui.row(ui.body);head.setBackgroundColor(LEAF);
        head.setPadding(ui.dp(16),ui.dp(page==LOGIN?36:18),ui.dp(16),ui.dp(106));
        if(page==LOGIN)ui.icon(head,R.drawable.mark,58,0);
        else ui.iconButton(head,R.drawable.ic_back,"Về đăng nhập",0x22ffffff,ON_LEAF,()->go(LOGIN));
        LinearLayout title=ui.column(head);ui.flex(title);ui.margin(title,10,0,0);
        ui.text(title,page==LOGIN?"CashBack Affiliate":page==REGISTER?"Tạo tài khoản":"Quên mật khẩu",21,ON_LEAF,true);
        ui.text(title,"Mua sắm Shopee, nhận tiền hoàn",13,ON_LEAF,false);
        if(page!=LOGIN)ui.iconButton(head,R.drawable.ic_head,"Hỗ trợ",0x22ffffff,ON_LEAF,()->
                ui.info("Hỗ trợ","Chọn Điền tài khoản mẫu ở màn đăng nhập để thử xem đơn hàng. Tài khoản tự tạo chỉ tồn tại trong phiên chạy app."));
        LinearLayout c=ui.card(-86);
        if(!draft.isEmpty())ui.note(c,"Đã nhận nội dung chia sẻ. Đăng nhập để kiểm tra link.");
        if(page==LOGIN)login(c);
        else if(page==REGISTER)register(c);
        else forgot(c);
    }
    private void google(LinearLayout c){
        TextView b=ui.action(c,"Tiếp tục với Google",WHITE,INK,()->{
            LinearLayout sheet=ui.sheet("Tài khoản Google mẫu");
            ui.note(sheet,"Đây là mô phỏng. Không kết nối Google.");
            ui.item(sheet,R.drawable.ic_user,store.sample.name,store.sample.email,()->{
                store.active=store.sample;go(0);
            });
        });
        b.setCompoundDrawablesWithIntrinsicBounds(R.drawable.ic_google,0,0,0);
        b.setCompoundDrawablePadding(ui.dp(6));
        android.graphics.drawable.GradientDrawable bg=ui.shape(WHITE,28);
        bg.setStroke(ui.dp(1),BORDER);b.setBackground(bg);b.setMinHeight(ui.dp(52));
        if(c==ui.body)ui.margin(b,14,4,0);
    }
    private void login(LinearLayout c) {
        EditText id=ui.field(c,"Email hoặc tên đăng nhập","Email hoặc tên đăng nhập",TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
        EditText pass=ui.field(c,"Mật khẩu","Nhập mật khẩu",TYPE_TEXT_VARIATION_PASSWORD);
        Runnable submit=()->{
            if(value(id).trim().isEmpty()){id.setError("Hãy nhập email hoặc tên đăng nhập.");return;}
            if(!store.login(value(id),value(pass))){pass.setError("Thông tin chưa đúng. Hãy thử tài khoản mẫu.");return;}
            go(0);
        };
        ui.primary(c,"Đăng nhập",submit);
        pass.setOnEditorActionListener((v,action,event)->{submit.run();return true;});
        ui.action(c,"Quên mật khẩu?",0,GREEN,()->go(FORGOT)).setGravity(Gravity.END|Gravity.CENTER_VERTICAL);
        ui.note(ui.body,"hoặc");
        google(ui.body);
        LinearLayout signup=ui.card(14);signup.setBackground(ui.shape(CREAM,20));ui.pad(signup,14,5);
        ui.item(signup,R.drawable.ic_gift,"Chưa có tài khoản?","Đăng ký miễn phí để nhận tiền hoàn",()->go(REGISTER));
        ui.action(ui.body,"Điền tài khoản mẫu",0,GREEN,()->{
            id.setText(DEMO_LOGIN);pass.setText(DEMO_PASSWORD);pass.setError(null);
        });
        ui.note(ui.body,DISCLAIMER);
    }
    private void register(LinearLayout c) {
        google(c);ui.note(c,"hoặc đăng ký bằng email");
        ui.note(c,"Chỉ dùng email và mật khẩu giả cho bản thử.");
        EditText email=ui.field(c,"Email","Nhập email",TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
        EditText user=ui.field(c,"Tên đăng nhập","5–24 ký tự (chữ, số, _)",TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        EditText pass=ui.field(c,"Mật khẩu","Tối thiểu 6 ký tự",TYPE_TEXT_VARIATION_PASSWORD);
        EditText repeat=ui.field(c,"Nhập lại mật khẩu","Nhập lại mật khẩu",TYPE_TEXT_VARIATION_PASSWORD);
        ui.field(c,"Mã giới thiệu (không bắt buộc)","Mã mẫu, nếu có",TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        ui.action(c,"Điều khoản và bảo mật",0,GREEN,()->ui.info("Bản thử ngoại tuyến",
                "Dữ liệu chỉ giữ trong bộ nhớ khi ứng dụng chạy. Mã giới thiệu chỉ để minh họa. Không nhập mật khẩu thật hoặc thông tin ngân hàng."));
        TextView error=ui.text(c,"",14,ERROR,false);error.setVisibility(View.GONE);
        ui.primary(c,"Tạo tài khoản",()->{
            try{
                store.register(value(email),value(user),value(pass),value(repeat));
                go(0);toast("Đã tạo tài khoản cho phiên thử này.");
            } catch(IllegalArgumentException e){
                error.setText(e.getMessage());error.setVisibility(View.VISIBLE);
                error.announceForAccessibility(e.getMessage());
            }
        });
        ui.action(ui.body,"Đã có tài khoản?  Đăng nhập",0,GREEN,()->go(LOGIN));
    }
    private void forgot(LinearLayout c){
        ui.note(c,"Mô phỏng khôi phục tài khoản. Không gửi email thật.");
        EditText email=ui.field(c,"Email","Nhập email",TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
        ui.primary(c,"Gửi hướng dẫn",()->{
            if(!emailValid(value(email))){email.setError("Email chưa hợp lệ.");return;}
            LinearLayout s=ui.sheet("Kiểm tra email");
            ui.note(s,"Bản thử dừng tại bước này. Không có email nào được gửi.");
            ui.primary(s,"Về đăng nhập",()->go(LOGIN));
        });
    }

    private void userHeader(LinearLayout row,boolean dark){
        TextView avatar=ui.text(row,store.active.name.substring(0,1).toUpperCase(Locale.ROOT),20,GREEN,true);
        avatar.setBackground(ui.shape(0xffd5ebac,24));avatar.setGravity(Gravity.CENTER);
        avatar.setWidth(ui.dp(48));avatar.setHeight(ui.dp(48));
        LinearLayout g=ui.column(row);ui.flex(g);ui.margin(g,10,0,0);
        if(dark)ui.text(g,"CashBack Affiliate",13,ON_LEAF,false);
        ui.text(g,store.active.name,20,dark?ON_LEAF:INK,true);
        if(!dark)ui.text(g,store.active.email,13,SOFT,false);
        if(dark)ui.iconButton(row,R.drawable.ic_help,"Hướng dẫn",0x22ffffff,ON_LEAF,this::guide);
    }
    private void home(){
        LinearLayout h=ui.row(ui.body);h.setBackgroundColor(LEAF);
        h.setPadding(ui.dp(16),ui.dp(18),ui.dp(16),ui.dp(86));userHeader(h,true);
        summary(-70);
        LinearLayout c=ui.card(14);
        LinearLayout title=ui.row(c);
        ImageView bag=ui.icon(title,R.drawable.ic_bag,44,0xffbc421d);
        bag.setBackground(ui.shape(0xfffff0e9,14));ui.pad(bag,10,10);
        LinearLayout labels=ui.column(title);ui.flex(labels);ui.margin(labels,10,0,0);
        ui.text(labels,"Hoàn tiền Shopee",19,INK,true);
        ui.text(labels,"Mẫu · Bạn nhận 80% hoa hồng",13,SOFT,false);
        LinearLayout box=ui.row(c);ui.margin(box,0,14,12);ui.pad(box,5,4);box.setBackground(ui.shape(LIGHT,16));
        linkInput=ui.add(box,new EditText(this),0,-2);ui.flex(linkInput);
        linkInput.setBackground(null);linkInput.setSingleLine();linkInput.setHint("Dán link sản phẩm");
        linkInput.setInputType(TYPE_CLASS_TEXT|TYPE_TEXT_VARIATION_URI);linkInput.setTextSize(15);
        linkInput.setTextColor(INK);linkInput.setHintTextColor(SOFT);ui.pad(linkInput,7,10);
        linkInput.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        linkInput.setText(draft);
        ui.action(box,"Dán",INK,WHITE,()->{
            ClipData data=getSystemService(ClipboardManager.class).getPrimaryClip();
            CharSequence text=data==null||data.getItemCount()==0?null:data.getItemAt(0).getText();
            if(text==null||text.length()>4096)toast("Hãy sao chép một link Shopee.");
            else linkInput.setText(text);
        });
        ui.primary(c,"Tạo link hoàn tiền",()->{
            try{
                Link link=store.active.preview(value(linkInput));
                draft="";render();preview(link);
            }catch(IllegalArgumentException e){linkInput.setError(e.getMessage());linkInput.requestFocus();}
        });
        ui.action(c,"Dùng link mẫu",0,GREEN,()->linkInput.setText(SAMPLE));
        LinearLayout help=ui.card(14);ui.pad(help,14,4);
        ui.item(help,R.drawable.ic_book,"Cách mua để được hoàn tiền","Từ lúc dán link đến khi có đơn",this::guide);
        LinearLayout recent=ui.row(ui.body);ui.margin(recent,17,6,0);
        ui.flex(ui.text(recent,"Link gần đây",18,INK,true));
        ui.action(recent,"Xem tất cả",0,GREEN,()->go(1));
        linkRows(2);
    }
    private String money(Long amount) {
        if(amount==null)return "Chờ số liệu";
        return hidden?"••••":number.format(amount)+" đ";
    }
    private void summary(int top) {
        Summary totals=new Summary(store.active.orders);
        LinearLayout c=ui.card(top);ui.pad(c,15,8);
        LinearLayout t=ui.row(c);
        ui.flex(ui.text(t,"Hoàn dự kiến · Mẫu",15,INK,true));
        ui.iconButton(t,hidden?R.drawable.ic_hide:R.drawable.ic_eye,hidden?"Hiện tiền":"Ẩn tiền",0,GREEN,()->{
            int y=ui.scroll.getScrollY();saveDraft();hidden=!hidden;render();ui.scroll.post(()->ui.scroll.scrollTo(0,y));
        });
        LinearLayout r=ui.row(c);
        ui.flex(ui.text(r,totals.counted==0?"—":money(totals.total),26,MONEY,true));
        ui.action(r,"Cách tính",0,GREEN,this::how);
        ui.divider(c);
        LinearLayout sub=ui.row(c);
        ui.flex(ui.text(sub,store.active.orders.isEmpty()?"Chưa có đơn được ghi nhận":
                totals.counted+" đơn đã tính · "+totals.waiting+" chờ số liệu",13,SOFT,false));
        if(page==0)ui.action(sub,"Xem đơn",0,GREEN,()->go(2));
        else ui.text(sub,"Mẫu 17:40",12,SOFT,false);
    }
    private void links() {
        ui.note(ui.body,"Từng link giữ tỷ lệ tại thời điểm tạo.");
        linkRows(Integer.MAX_VALUE);
        ui.margin(ui.primary(ui.body,"Tạo link mới",()->go(0)),14,16,0);
    }
    private void linkRows(int limit) {
        LinearLayout c=ui.card(0);ui.pad(c,14,7);
        if(store.active.links.isEmpty())ui.note(c,"Link bạn tạo sẽ xuất hiện ở đây.");
        int n=0;
        for(Link link:store.active.links) {
            if(n>=limit)break;
            if(n++>0)ui.divider(c);
            ui.item(c,R.drawable.ic_link,link.title,link.created+" · "+link.rate(),()->preview(link));
        }
    }
    private void preview(Link link) {
        LinearLayout c=ui.sheet("Chi tiết link");
        ui.margin(ui.text(c,link.title,18,INK,true),0,14,6);
        ui.pair(c,"Giá tham khảo",link.price==null?"Chưa có giá":money(link.price),INK);
        ui.pair(c,"Tỷ lệ của link",link.rate(),GREEN);
        ui.pair(c,"Ước tính cho 1 sản phẩm",link.estimate==null?"Chưa có ước tính":money(link.estimate),MONEY);
        ui.note(c,"Bản thử chỉ tạo link minh họa. Không dùng để mua hàng.");
        ui.primary(c,"Mở Shopee · Mô phỏng",()->ui.info("Mở Shopee","Ở bản kết nối thật, bước này sẽ mở sản phẩm qua link đã xác minh. Bản thử không tạo đơn."));
        ui.margin(ui.action(c,"Sao chép link mẫu",MINT,GREEN,()->{
            getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Link minh họa",link.url));
            toast("Đã sao chép link mẫu.");
        }),0,10,0);
    }
    private void orders(){
        summary(0);
        HorizontalScrollView tabs=ui.add(ui.body,new HorizontalScrollView(this),-1,-2);
        ui.margin(tabs,12,14,0);tabs.setHorizontalScrollBarEnabled(false);
        LinearLayout buttons=new LinearLayout(this);tabs.addView(buttons);
        for(int i=0;i<GROUPS.length;i++) {
            int group=i;
            TextView b=ui.action(buttons,GROUPS[i],i==filter?LEAF:WHITE,i==filter?ON_LEAF:GREEN,
                    ()->{filter=group;render();});
            b.setTextSize(13);ui.margin(b,2,0,0);
            if(i==filter)tabs.post(()->tabs.scrollTo(Math.max(0,b.getLeft()-ui.dp(18)),0));
        }
        int count=0;
        for(Order o:store.active.orders){
            if(filter!=0&&o.state.group!=filter)continue;
            count++;
            LinearLayout c=ui.card(13);
            ui.pair(c,"#"+o.id,GROUPS[o.state.group],o.state.group==1?GOLD:o.state.group==2?MONEY:ERROR);
            ui.text(c,o.link.title,17,INK,true);ui.text(c,o.state.title,13,SOFT,false);
            ui.divider(c);
            ui.pair(c,"Hoàn dự kiến",share(o),o.share==null?SOFT:MONEY);
            ui.click(c,()->detail(o));
        }
        if(count==0){
            LinearLayout c=ui.card(14);
            ui.note(c,filter==0?"Chưa có đơn được ghi nhận. Tạo link không làm phát sinh đơn.":"Chưa có đơn ở mục này.");
            if(filter==0)ui.primary(c,"Về Trang chủ tạo link",()->go(0));
            else ui.primary(c,"Xem tất cả",()->go(2));
        }
        ui.item(ui.card(14),R.drawable.ic_help,"Chưa thấy đơn?","Xem cách kiểm tra",this::missing);
    }
    private String share(Order o){return o.state==State.CANCELLED?"Không tính hoàn":money(o.share);}
    private void detail(Order o){
        LinearLayout c=ui.sheet("Đơn #"+o.id);
        ui.text(c,o.link.title,17,INK,true);
        ui.pair(c,"Trạng thái mua",o.state.title,INK);
        ui.pair(c,"Tỷ lệ của link",o.link.rate(),GREEN);
        ui.pair(c,"Hoàn dự kiến",share(o),MONEY);
        ui.note(c,o.state==State.CANCELLED?"Đã loại khỏi tổng.":o.share==null?"Cần thêm dữ liệu hoa hồng.":"Đây là ước tính, chưa có xác nhận chi tiền.");
        ui.primary(c,"Xem link đã dùng",()->preview(o.link));
    }
    private void profile(){
        LinearLayout c=ui.card(0);userHeader(ui.row(c),false);ui.divider(c);
        ui.pair(c,"Tỷ lệ link mới","80% hoa hồng",GREEN);
        LinearLayout actions=ui.card(14);
        ui.item(actions,R.drawable.ic_help,"Cách tính tiền hoàn","",this::how);
        ui.item(actions,R.drawable.ic_book,"Hướng dẫn mua hàng","",this::guide);
        ui.item(actions,R.drawable.ic_head,"Hỗ trợ đơn hàng","",this::missing);
        LinearLayout other=ui.card(14);
        ui.item(other,R.drawable.ic_bag,"CashBack Affiliate","0.1 · Bản thử ngoại tuyến",
                ()->ui.info("Về ứng dụng","Ứng dụng thử nghiệm giao diện. Dữ liệu mẫu không liên kết với Google, Telegram hay Shopee."));
        ui.item(other,R.drawable.ic_logout,"Đăng xuất","",()->{
            LinearLayout s=ui.sheet("Đăng xuất?");
            ui.note(s,"Bạn có thể đăng nhập lại trong phiên này.");
            ui.primary(s,"Đăng xuất",()->{store.active=null;hidden=false;draft="";go(LOGIN);});
        });
    }
    private void how(){ui.info("Cách tính hoàn tiền","Tỷ lệ được tính trên hoa hồng sau phí của từng lượt đặt hàng. Link cũ giữ tỷ lệ lúc tạo. Đơn hủy, đơn chưa có số liệu và ước tính khi tạo link không cộng vào tổng.");}
    private void guide(){ui.info("Cách mua hàng","1. Chọn Chia sẻ trên Shopee và chọn CashBack Affiliate, hoặc dán link vào Trang chủ.\n\n2. Tạo link rồi xem thông tin sản phẩm.\n\n3. Bản thử chỉ minh họa thao tác mở Shopee. Xem đơn có sẵn bằng tài khoản mẫu.");}
    private void missing(){ui.info("Chưa thấy đơn?","Kiểm tra link đã dùng trong lịch sử. Đơn thật cần được đồng bộ trước khi hiển thị. Bản thử này chỉ có dữ liệu mẫu, chưa kết nối với bot.");}
}
