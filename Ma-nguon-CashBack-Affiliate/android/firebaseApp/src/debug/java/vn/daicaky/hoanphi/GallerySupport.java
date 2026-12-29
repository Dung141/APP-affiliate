package vn.daicaky.hoanphi;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.GalleryPayout.*;

/** Support requests, the search for a missing order and the handbook. */
final class GallerySupport {
    private static final long NOON = 1798088400L;
    private static final String CODE = "261224ABC123XY", REPLY = "Đơn hàng của bạn đã được xác nhận thành công. "
            + "Ứng dụng sẽ cập nhật thông tin đơn hàng khi có dữ liệu mới.";
    private static final String FORM = "Mã đơn Shopee hoặc mã thanh toán", NOTE = "Ghi chú (không bắt buộc)";
    private static final String[] NEW = {"tap:Tạo yêu cầu hỗ trợ","choose:1"};

    static GalleryActivity.Group group() {
        List<GalleryActivity.Scene> scenes = new ArrayList<>();
        scene(scenes,"support/try","Đi hết luồng gửi yêu cầu (bấm tự do)",a -> new Host(a).tickets("review","success"));
        scene(scenes,"support/none","Trung tâm hỗ trợ, chưa có yêu cầu",Host::new);
        scene(scenes,"support/all","Đủ mọi trạng thái yêu cầu",a -> new Host(a).tickets("open","review","success","failed","resolved","closed"));
        scene(scenes,"support/list","Danh sách yêu cầu",a -> new Host(a).tickets("open","review","success","failed","resolved","closed"),"scroll:Yêu cầu của tôi");
        scene(scenes,"support/more","Hơn 10 yêu cầu, tải thêm",a -> new Host(a).many(),"scroll:end");
        scene(scenes,"support/moreoff","Tải thêm yêu cầu bị mất mạng",a -> new Host(a).many().failMore(),"scroll:end","tap:Xem thêm","wait:900","scroll:end");
        scene(scenes,"support/loading","Đang tải",a -> new Host(a).mute());
        scene(scenes,"support/offline","Mất kết nối",a -> new Host(a).fail(0));
        scene(scenes,"support/signin","Phiên đăng nhập hết hạn",a -> new Host(a).fail(401));
        scene(scenes,"support/question","Mở một câu hỏi thường gặp",Host::new,"tap:Đã rút tiền nhưng chưa nhận được?","scroll:Câu hỏi thường gặp");
        scene(scenes,"support/new","Tạo yêu cầu, chưa nhập gì",Host::new,NEW[0]);
        scene(scenes,"support/form","Form yêu cầu",Host::new,NEW);
        scene(scenes,"support/wrong","Gửi khi chưa nhập gì",Host::new,NEW[0],"tap:Kiểm tra trước khi gửi");
        scene(scenes,"support/badnote","Ghi chú có đường dẫn",Host::new,NEW[0],NEW[1],"type:"+FORM+"="+CODE,"type:"+NOTE+"=Xem ở https://shopee.vn/abc","tap:Kiểm tra trước khi gửi");
        scene(scenes,"support/photo","Form đã có ảnh",a -> new Host(a).withPhoto(),NEW[0],NEW[1],"type:"+FORM+"="+CODE,"tap:Đính kèm ảnh","wait:600");
        scene(scenes,"support/badphoto","Không đọc được ảnh",Host::new,NEW[0],NEW[1],"type:"+FORM+"="+CODE,"tap:Đính kèm ảnh","wait:600");
        scene(scenes,"support/check","Kiểm tra trước khi gửi",a -> new Host(a).withPhoto(),NEW[0],NEW[1],"type:"+FORM+"="+CODE,
                "type:"+NOTE+"=Đặt lúc 9 giờ sáng, áo khoác màu xanh","tap:Đính kèm ảnh","wait:600","tap:Kiểm tra trước khi gửi");
        scene(scenes,"support/sending","Đang gửi yêu cầu",a -> new Host(a).muteNext(),NEW[0],NEW[1],"type:"+FORM+"="+CODE,"tap:Kiểm tra trước khi gửi","tap:Gửi yêu cầu");
        scene(scenes,"support/sent","Vừa gửi xong",Host::new,NEW[0],NEW[1],"type:"+FORM+"="+CODE,"tap:Kiểm tra trước khi gửi","tap:Gửi yêu cầu","wait:900");
        scene(scenes,"support/existing","Đơn này đã có yêu cầu",a -> new Host(a).tickets("review"),NEW[0],NEW[1],"type:"+FORM+"="+CODE,"tap:Kiểm tra trước khi gửi","tap:Gửi yêu cầu","wait:900");
        scene(scenes,"support/failed","Gửi bị lỗi mạng",a -> new Host(a).failNext(),NEW[0],NEW[1],"type:"+FORM+"="+CODE,"tap:Kiểm tra trước khi gửi","tap:Gửi yêu cầu","wait:900");
        for (String state : new String[]{"open","review","success","failed","resolved","closed"})
            scene(scenes,"ticket/"+state,"Chi tiết yêu cầu: "+SupportText.state(state),a -> new Host(a).tickets(state),"tap:Chưa thấy đơn");
        scene(scenes,"ticket/photo","Bổ sung ảnh cho yêu cầu",a -> new Host(a).withPhoto().tickets("open"),"tap:Chưa thấy đơn","tap:Bổ sung ảnh đơn hàng","wait:600");
        scene(scenes,"ticket/photosent","Vừa bổ sung ảnh xong",a -> new Host(a).withPhoto().tickets("open"),"tap:Chưa thấy đơn","tap:Bổ sung ảnh đơn hàng","wait:600","tap:Gửi ảnh","wait:900");
        scene(scenes,"ticket/photobusy","Đóng bảng gửi ảnh rồi mở Rút tiền gặp vấn đề",a -> new Host(a).withPhoto().tickets("open").muteNext(),
                "tap:Chưa thấy đơn","tap:Bổ sung ảnh đơn hàng","wait:600","tap:Gửi ảnh","wait:300","tap:Đóng","tap:Rút tiền gặp vấn đề");
        scene(scenes,"ticket/photofailed","Bổ sung ảnh bị lỗi mạng",a -> new Host(a).withPhoto().tickets("open").failNext(),"tap:Chưa thấy đơn","tap:Bổ sung ảnh đơn hàng","wait:600","tap:Gửi ảnh","wait:900");
        scene(scenes,"support/kept","Quay lại rồi mở lại, chữ còn nguyên",Host::new,NEW[0],NEW[1],"type:"+FORM+"="+CODE,"type:"+NOTE+"=Đặt lúc 9 giờ sáng","back:",NEW[0],"wait:300");
        scene(scenes,"support/order","Báo vấn đề từ một đơn",a -> new Host(a).about());
        scene(scenes,"support/leave","Bỏ yêu cầu đang viết",a -> new Host(a).about(),"type:"+NOTE+"=Đặt lúc 9 giờ sáng","back:");
        scene(scenes,"find/report","Gửi yêu cầu từ kết quả tra cứu",a -> new Host(a).find().order("missing"),"type:"+FORM+"="+CODE,"tap:Tra cứu đơn","wait:900","tap:Gửi yêu cầu kiểm tra");
        scene(scenes,"find/again","Xóa mã trong form rồi mở lại, ghi chú còn nguyên",a -> new Host(a).find().order("missing"),"type:"+FORM+"="+CODE,"tap:Tra cứu đơn","wait:900","tap:Gửi yêu cầu kiểm tra","type:"+FORM+"=","type:"+NOTE+"=Đặt lúc 9 giờ sáng","back:","tap:Gửi yêu cầu kiểm tra","wait:300");
        scene(scenes,"find/start","Tìm đơn thất lạc",a -> new Host(a).find());
        scene(scenes,"find/wrong","Tra cứu khi chưa nhập mã",a -> new Host(a).find(),"tap:Tra cứu đơn");
        scene(scenes,"find/loading","Đang tìm đơn",a -> new Host(a).find().mute(),"type:"+FORM+"="+CODE,"tap:Tra cứu đơn");
        scene(scenes,"find/found","Tìm thấy đơn",a -> new Host(a).find().order("found"),"type:"+FORM+"="+CODE,"tap:Tra cứu đơn","wait:900");
        scene(scenes,"find/missing","Không tìm thấy đơn",a -> new Host(a).find().order("missing"),"type:"+FORM+"="+CODE,"tap:Tra cứu đơn","wait:900");
        scene(scenes,"find/unclear","Mã khớp nhiều đơn",a -> new Host(a).find().order("unclear"),"type:"+FORM+"="+CODE,"tap:Tra cứu đơn","wait:900");
        scene(scenes,"find/offline","Tra cứu bị lỗi mạng",a -> new Host(a).find().fail(0),"type:"+FORM+"="+CODE,"tap:Tra cứu đơn","wait:900");
        scene(scenes,"payout/choose","Báo rút tiền: chọn lệnh",a -> new Host(a).payouts(),"tap:Tạo yêu cầu hỗ trợ","choose:4","wait:900");
        scene(scenes,"payout/nothing","Báo rút tiền: không có lệnh",Host::new,"tap:Tạo yêu cầu hỗ trợ","choose:4","wait:900");
        scene(scenes,"payout/list","Yêu cầu của tôi có báo rút tiền",a -> new Host(a).payouts().tickets("open","success").list(),"wait:900");
        scene(scenes,"guide/index","Cẩm nang, mục lục",a -> new Host(a).guide());
        scene(scenes,"guide/buy","Cách mua",Host::new,"tap:Cách mua");
        String[][] pages = {{"start","Bắt đầu"},{"rules","Quy tắc vàng"},{"mistakes","Lỗi hay mắc"},{"money","Cách tính tiền hoàn"},
                {"tracking","Theo dõi đơn"},{"withdraw","Nhận và rút tiền"},{"faq","Hỏi đáp"}};
        for (String[] page : pages) {
            scene(scenes,"guide/"+page[0],"Cẩm nang: "+page[1],a -> new Host(a).guide(),"tap:"+page[1]);
            scene(scenes,"guide/"+page[0]+"-end","Cẩm nang: "+page[1]+", cuối bài",a -> new Host(a).guide(),"tap:"+page[1],"scroll:end");
        }
        scene(scenes,"guide/mistake","Mở một lỗi hay mắc",a -> new Host(a).guide(),"tap:Lỗi hay mắc","tap:Dùng link do người khác tạo","wait:400");
        scene(scenes,"guide/sale","Ví dụ khi giảm giá",a -> new Host(a).guide(),"tap:Cách tính tiền hoàn","tap:Giảm 25%","scroll:Giảm 25%");
        scene(scenes,"guide/hidden","Cách tính tiền hoàn khi đang ẩn số tiền",a -> new Host(a,true).guide(),"tap:Cách tính tiền hoàn","scroll:Khi Shopee ghi nhận đơn");
        return new GalleryActivity.Group("Hỗ trợ và Cẩm nang",scenes);
    }

    private static void scene(List<GalleryActivity.Scene> scenes, String key, String title,
                              java.util.function.Function<GalleryActivity,GalleryActivity.Screen> open, String... steps) {
        scenes.add(new GalleryActivity.Scene(key,title,open,steps));
    }

    /** One customer of the made-up server. */
    static final class Host implements GalleryActivity.Screen, Runnable {
        private final GalleryActivity a;
        private final SupportPanel panel;
        private final List<JSONObject> tickets = new ArrayList<>();
        private JSONObject payouts;
        private boolean list;
        private boolean mute, muteNext, failNext, failMore, stuck, find, guide, photo, about;
        private String order = "missing";
        private int fail = -1;

        Host(GalleryActivity a) { this(a,false); }

        Host(GalleryActivity a, boolean hidden) {
            this.a = a;
            SupportPanel[] self = new SupportPanel[1];
            CashbackGuide handbook = new CashbackGuide(a.ui,() -> 8000,hidden,() -> a.said("mở Trang chủ"),() -> a.said("mở Đơn hàng"),
                    () -> self[0].lookupFromGuide(),() -> a.said("mở Ví"));
            panel = self[0] = new SupportPanel(a.ui,a::draw,a::index,() -> a.said("mở Link đã tạo"),order -> a.said("mở chi tiết đơn"),
                    (p,action,body,cursor) -> answer(action,body,cursor),"mau",handbook,(form,id) -> a.said(form ? "mở form báo L"+id : id > 0 ? "mở lệnh L"+id : "mở Lệnh rút"),this::picture);
        }

        Host mute() { mute = true; return this; }
        Host muteNext() { muteNext = true; return this; }
        Host failNext() { failNext = true; return this; }
        Host failMore() { failMore = true; return this; }
        Host fail(int status) { fail = status; return this; }
        Host find() { find = true; return this; }
        Host guide() { guide = true; return this; }
        Host about() { about = true; return this; }
        Host order(String kind) { order = kind; return this; }
        Host withPhoto() { photo = true; return this; }

        Host list() { list = true; return this; }

        Host payouts() {
            payouts = object("reports",new JSONArray()
                            .put(object("id",31,"amount",150_000,"bank","MB Bank","suffix","6789","state","new","updated",NOON,"reply",""))
                            .put(object("id",28,"amount",50_000,"bank","MB Bank","suffix","6789","state","done","updated",NOON-90_000L,
                                    "reply","Khoản này thực tế chưa được chuyển. Tiền đã được cộng lại vào ví.","refunded",true)),
                    "choices",new JSONArray()
                            .put(object("id",30,"amount",200_000,"bank","Vietcombank","suffix","6789","updated",NOON-3_600L))
                            .put(object("id",29,"amount",75_000,"bank","MB Bank","suffix","6789","updated",NOON-86_400L)));
            return this;
        }

        Host tickets(String... states) {
            for (int i=0; i<states.length; i++) tickets.add(ticket(0xA1+i,states[i],i == 0 ? CODE : "26122"+i+"KQ7M2P"+i,
                    SupportText.TOPICS[i % 3],NOON-i*90_000L,i == 1 || states[i].equals("success")));
            return this;
        }

        Host many() {
            for (int i=0; i<13; i++) tickets.add(ticket(0xC0+i,"resolved","2612"+(10+i)+"KQ7M2P",SupportText.TOPICS[i % 3],NOON-i*86_400L,false));
            return this;
        }

        @Override public void run() {
            if (guide) panel.openGuide();
            else if (list) panel.returned();
            else panel.start(about ? CODE : null,!find);
        }
        @Override public void render() { panel.render(); }
        /** Without a reply the real screen would stay locked, so Back leaves the scene. */
        @Override public void back() { if (stuck) a.index(); else panel.back(); }

        /** A drawn order page takes the place of the customer's screenshot. */
        private void picture(SupportPanel panel) {
            panel.startReadingPhoto();
            a.later(() -> panel.photoReady(photo ? new SupportPhoto(sample(),"mau") : null));
        }

        private void answer(String action, JSONObject body, String cursor) {
            if (mute || action.matches("create|attach") && muteNext) { stuck = true; return; }
            a.later(() -> {
                if (fail >= 0) { panel.failure(fail); fail = -1; return; }
                if (action.matches("create|attach") && failNext) { failNext = false; panel.failure(0); return; }
                if (cursor != null && failMore) { failMore = false; panel.failure(0); return; }
                JSONObject reply = object("account_scope","mau");
                if (action.equals("attach")) set(reply,"attached",true);
                else if (action.equals("lookup")) {
                    set(reply,"order",order.equals("found") ? object("checkout_id","190812345678","url","https://s.shopee.vn/mau123","share_bps",8000,
                            "purchase_status","pending") : JSONObject.NULL);
                    set(reply,"ambiguous",order.equals("unclear"));
                    set(reply,"last_sync_at",NOON);
                    set(reply,"sync_failed",false);
                } else if (action.equals("create")) {
                    JSONObject found = null;
                    for (JSONObject ticket : tickets) if (ticket.optString("code").equals(body.optString("code"))
                            && ticket.optString("topic").equals(body.optString("topic")) && ticket.optString("state").matches("open|review")) found = ticket;
                    set(reply,"existing",found != null);
                    if (found == null) {
                        found = ticket(0xE0+tickets.size(),"open",body.optString("code"),body.optString("topic"),System.currentTimeMillis()/1000,body.has("photo"));
                        set(found,"note",body.optString("note"));
                        set(found,"ordered_on",body.optString("ordered_on"));
                        tickets.add(0,found);
                    }
                    set(reply,"ticket",found);
                } else {
                    int from = cursor == null ? 0 : Integer.parseInt(cursor), to = Math.min(tickets.size(),from+10);
                    set(reply,"items",new JSONArray(tickets.subList(from,to)));
                    if (cursor == null && payouts != null) set(reply,"payouts",payouts);
                    set(reply,"next_cursor",to < tickets.size() ? String.valueOf(to) : JSONObject.NULL);
                }
                panel.receive(reply,action,cursor != null);
            });
        }
    }

    private static JSONObject ticket(int number, String state, String code, String topic, long created, boolean photo) {
        String reply = switch (state) {
            case "review" -> "Đã tìm thấy giao dịch, đang chờ báo cáo từ Shopee.";
            case "success" -> REPLY;
            case "failed" -> "Kiểm tra đơn hàng thất bại. Lý do: đơn được đặt trước khi bạn mở link hoàn tiền.";
            case "resolved" -> "Số tiền đã được cập nhật theo báo cáo mới nhất.";
            case "closed" -> "Bạn đã gửi yêu cầu khác cho cùng đơn này.";
            default -> "";
        };
        JSONObject ticket = object("reference",String.format("YC%010X",number),"code",code,"topic",topic,"ordered_on","2026-12-23",
                "note","Đặt lúc 9 giờ sáng, áo khoác màu xanh","state",state.matches("success|failed") ? "resolved" : state,"reply",reply,
                "created",created,"updated",reply.isEmpty() ? created : created+7_200);
        if (state.matches("success|failed")) set(ticket,"outcome",state);
        if (photo) set(ticket,"has_photo",true);
        return ticket;
    }

    private static Bitmap sample() {
        Bitmap image = Bitmap.createBitmap(720,1100,Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(image);
        canvas.drawColor(0xfff5f5f5);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(0xffee4d2d);
        canvas.drawRect(0,0,720,130,paint);
        paint.setColor(0xffffffff);
        paint.setTextSize(40);
        canvas.drawText("Ảnh mẫu: thông tin đơn hàng",40,82,paint);
        canvas.drawRoundRect(30,170,690,640,20,20,paint);
        paint.setColor(0xff333333);
        paint.setTextSize(34);
        canvas.drawText("Mã đơn hàng  "+CODE,60,240,paint);
        canvas.drawText("Áo khoác màu xanh, cỡ L",60,310,paint);
        canvas.drawText("Thành tiền  189.000 đ",60,380,paint);
        paint.setColor(0xffcccccc);
        canvas.drawRect(60,430,660,470,paint);
        canvas.drawRect(60,500,520,540,paint);
        return image;
    }
}
