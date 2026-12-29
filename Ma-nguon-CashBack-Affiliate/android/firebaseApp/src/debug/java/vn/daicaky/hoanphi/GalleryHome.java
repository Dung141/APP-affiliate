package vn.daicaky.hoanphi;

import android.content.SharedPreferences;
import java.io.IOException;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import java.util.function.Function;
import org.json.JSONArray;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.GalleryPayout.*;

/** The real main pages, answered by a small made-up server: links, orders, the wallet and the achievements. */
final class GalleryHome {
    private static final String LINKS = "tap:Link đã tạo", ORDERS = "tap:Đơn hàng", WALLET = "tap:Ví", PROFILE = "tap:Hồ sơ", BOARD = "tap:Thành tích tháng này",
            SEARCH = "type:Tìm tên sản phẩm hoặc link=", FIND = "tap:Tìm trong danh sách", FIELD = "type:Tên sản phẩm hoặc mã đơn=",
            PASTED = "type:Link sản phẩm Shopee=https://s.shopee.vn/MauDan123", CREATE = "tap:Tạo link hoàn tiền";

    static GalleryActivity.Group group() {
        List<GalleryActivity.Scene> s = new ArrayList<>();
        scene(s,"home/try","Trang chủ, Link, Đơn hàng, Ví, Thành tích (bấm tự do)",Host::new);
        scene(s,"home/all","Trang chủ",Host::new);
        scene(s,"home/end","Trang chủ, cuối trang",Host::new,"scroll:end");
        scene(s,"home/hidden","Trang chủ khi ẩn số tiền",a -> new Host(a).conceal());
        scene(s,"home/loading","Trang chủ đang tải lần đầu",a -> new Host(a).hold("links"));
        scene(s,"home/offline","Mở ứng dụng khi mất mạng",a -> new Host(a).fail("links",0),"wait:500");
        scene(s,"home/session","Phiên đăng nhập hết hạn",a -> new Host(a).fail("links",401),"wait:900");
        scene(s,"home/stale","Tải lại bị mất mạng, vẫn còn số liệu cũ",a -> new Host(a).once("links"),"wait:500","tap:Tải lại","wait:700");
        scene(s,"home/syncoff","Lần đồng bộ gần nhất bị lỗi",a -> new Host(a).stale());
        scene(s,"home/none","Khách mới, chưa có link và đơn",a -> new Host(a).fresh());
        scene(s,"home/zero","Tỷ lệ hoàn 0%",a -> new Host(a).rate(0));
        scene(s,"home/long","Tên dài",a -> new Host(a).called("Nguyễn Hoàng Bảo Trân Thiên Kim Anh"));
        scene(s,"home/typed","Đã dán link",Host::new,"wait:400",PASTED);
        scene(s,"home/empty","Bấm tạo khi chưa dán link",Host::new,"wait:400",CREATE);
        scene(s,"home/wrong","Dán nội dung không phải link Shopee",Host::new,"wait:400","type:Link sản phẩm Shopee=https://tiki.vn/san-pham-123",CREATE);
        scene(s,"home/creating","Đang tạo link",a -> new Host(a).hold("create"),"wait:400",PASTED,CREATE);
        scene(s,"home/created","Vừa tạo xong link",Host::new,"wait:400",PASTED,CREATE,"wait:700");
        scene(s,"home/createoff","Tạo link bị mất mạng",a -> new Host(a).fail("create",0),"wait:400",PASTED,CREATE,"wait:700");
        scene(s,"home/refused","Shopee chưa hỗ trợ link này",a -> new Host(a).fail("create",422),"wait:400",PASTED,CREATE,"wait:700");
        scene(s,"home/many","Tạo link quá nhiều lần",a -> new Host(a).fail("create",429),"wait:400",PASTED,CREATE,"wait:700");
        scene(s,"home/copied","Vừa sao chép link gần đây",Host::new,"wait:400","scroll:end","tap:Sao chép link Áo thun cotton cổ tròn");
        scene(s,"home/guide","Mở cẩm nang lúc Trang chủ đang tải",a -> new Host(a).hold("links"),"tap:Cẩm nang hoàn tiền");
        scene(s,"home/late","Trang chủ tải xong lúc đang gõ mã để tìm đơn",a -> new Host(a).late("links"),"tap:Hồ sơ","tap:Tìm đơn thất lạc",
                "type:Mã đơn Shopee hoặc mã thanh toán=261224ABC","wait:2500");
        scene(s,"home/cold","Mở app từ tin hỗ trợ rồi quay lại",a -> new Host(a).fromAlert(),"wait:600","back:","wait:900");
        scene(s,"home/kept","Lỗi tạo link vẫn còn sau khi đổi màn",a -> new Host(a).fail("create",422),"wait:400",PASTED,CREATE,"wait:700","tap:Hồ sơ","tap:Trang chủ");
        scene(s,"home/wallet","Tạo link lỗi lúc đã sang Ví",a -> new Host(a).lose("create"),"wait:400",PASTED,CREATE,"tap:Ví","wait:2800");
        scene(s,"orders/kept","Xem thêm xong lúc đang ở Hỗ trợ, quay lại vẫn đủ đơn",a -> new Host(a).late("orders+"),ORDERS,"scroll:end","tap:Xem thêm","tap:Thiếu đơn? Báo cho chúng tôi","wait:2600","back:","wait:300","scroll:end");
        scene(s,"home/reply","Chạm tin hỗ trợ trả lời lúc app đang tải",a -> new Host(a).hold("links"),"outside:support","wait:600");
        scene(s,"home/alert","Chạm tin mới lúc đang ở Trung tâm hỗ trợ",Host::new,"tap:Hồ sơ","tap:Trung tâm hỗ trợ","wait:600","outside:inbox","wait:600");
        scene(s,"home/alertform","Chạm tin mới lúc đang viết yêu cầu hỗ trợ",Host::new,"tap:Hồ sơ","tap:Trung tâm hỗ trợ","wait:600","tap:Tạo yêu cầu hỗ trợ",
                "type:Ghi chú (không bắt buộc)=Đặt lúc 9 giờ sáng","outside:inbox");
        scene(s,"home/alertcode","Chạm tin mới lúc đã tra một đơn và đang gõ mã khác",Host::new,"tap:Hồ sơ","tap:Tìm đơn thất lạc",
                "type:Mã đơn Shopee hoặc mã thanh toán=261224ABC123XY","tap:Tra cứu đơn","wait:700","type:Mã đơn Shopee hoặc mã thanh toán=261225XYZ","outside:inbox");
        scene(s,"wallet/reset","Đổi bộ lọc rồi rời Ví và quay lại lúc đang tải",a -> new Host(a).late("wallet:wallet/out"),WALLET,"tap:Tiền ra","tap:Đơn hàng","tap:Ví","wait:3500");
        scene(s,"home/shareform","Chia sẻ link lúc đang viết yêu cầu hỗ trợ",Host::new,"tap:Hồ sơ","tap:Trung tâm hỗ trợ","wait:600","tap:Tạo yêu cầu hỗ trợ",
                "type:Ghi chú (không bắt buộc)=Đặt lúc 9 giờ sáng","outside:share");
        scene(s,"links/all","Link đã tạo",Host::new,LINKS);
        scene(s,"links/end","Link đã tạo, cuối trang",Host::new,LINKS,"scroll:end");
        scene(s,"links/loading","Link đang tải lần đầu",a -> new Host(a).hold("products"),LINKS);
        scene(s,"links/offline","Mở Link đã tạo khi mất mạng",a -> new Host(a).fail("products",0),LINKS);
        scene(s,"links/none","Chưa tạo link nào",a -> new Host(a).fresh(),LINKS);
        scene(s,"links/more","Bấm Xem thêm sản phẩm, đang tải",a -> new Host(a).hold("products+"),LINKS,"scroll:end","tap:Xem thêm sản phẩm");
        scene(s,"links/moreoff","Xem thêm sản phẩm bị mất mạng",a -> new Host(a).fail("products+",0),LINKS,"scroll:end","tap:Xem thêm sản phẩm","wait:700");
        scene(s,"links/search","Tìm link theo tên",Host::new,LINKS,SEARCH+"tai nghe");
        scene(s,"links/searchback","Quay lại khi đang tìm link",Host::new,LINKS,SEARCH+"tai nghe","back:");
        scene(s,"links/oldmatch","Tìm ra một link cũ theo mã",Host::new,LINKS,SEARCH+"Tai1Cu2");
        scene(s,"links/nothing","Không tìm thấy trong phần đã tải",Host::new,LINKS,SEARCH+"xe đạp");
        scene(s,"links/deep","Tìm mã trong link cũ, bị mất mạng",a -> new Host(a).few().fail("older",0),LINKS,SEARCH+"Tai1Cu","scroll:end","tap:Tìm tiếp","wait:700");
        scene(s,"links/nowhere","Đã tải hết mà vẫn không thấy",a -> new Host(a).few(),LINKS,SEARCH+"xe đạp");
        scene(s,"links/history","Mở lịch sử một sản phẩm",Host::new,LINKS,"tap:Xem lịch sử 9 lần tạo link","scroll:Thu gọn lịch sử");
        scene(s,"links/older","Xem link cũ hơn, đang tải",a -> new Host(a).hold("older"),LINKS,"tap:Xem lịch sử 9 lần tạo link","scroll:Xem link cũ hơn","tap:Xem link cũ hơn");
        scene(s,"links/help","Trợ giúp của Link đã tạo",Host::new,LINKS,"tap:Hướng dẫn lịch sử");
        scene(s,"link/detail","Chi tiết link",Host::new,LINKS,"tap:Tai nghe Bluetooth chống ồn, pin 40 giờ");
        scene(s,"link/old","Chi tiết một link cũ",Host::new,LINKS,"tap:Xem lịch sử 9 lần tạo link","scroll:Thu gọn lịch sử","tap:Lần 8  ·  Tỷ lệ khi có đơn\u00a080%");
        scene(s,"link/zero","Chi tiết link tỷ lệ 0%",Host::new,LINKS,"scroll:end","tap:Thẻ quà tặng điện tử 100.000 đ");
        scene(s,"link/unknown","Chi tiết link chưa rõ sản phẩm",Host::new,LINKS,"scroll:end","tap:Sản phẩm Shopee");
        scene(s,"link/copied","Vừa sao chép link",Host::new,LINKS,"tap:Tai nghe Bluetooth chống ồn, pin 40 giờ","tap:Sao chép link");
        scene(s,"link/hidden","Chi tiết link khi ẩn số tiền",a -> new Host(a).conceal(),LINKS,"tap:Tai nghe Bluetooth chống ồn, pin 40 giờ");
        scene(s,"orders/all","Đơn hàng",Host::new,ORDERS);
        scene(s,"orders/end","Đơn hàng, cuối trang",Host::new,ORDERS,"scroll:end");
        scene(s,"orders/loading","Đơn hàng đang tải lần đầu",a -> new Host(a).hold("orders"),ORDERS);
        scene(s,"orders/offline","Mở Đơn hàng khi mất mạng",a -> new Host(a).fail("orders",0),ORDERS);
        scene(s,"orders/none","Chưa có đơn nào",a -> new Host(a).fresh(),ORDERS);
        scene(s,"orders/done","Lọc đơn hoàn thành",Host::new,ORDERS,"tap:Hoàn thành");
        scene(s,"orders/cancelled","Lọc đơn đã hủy",Host::new,ORDERS,"tap:Hoàn thành","wait:600","tap:Đã hủy");
        scene(s,"orders/nocancelled","Mục Đã hủy không có đơn nào",a -> new Host(a).few(),ORDERS,"tap:Đã hủy");
        scene(s,"orders/filtering","Vừa đổi bộ lọc, đang tải",a -> new Host(a).hold("orders:completed"),ORDERS,"tap:Hoàn thành");
        scene(s,"orders/filteroff","Đổi bộ lọc bị mất mạng",a -> new Host(a).fail("orders:completed",0),ORDERS,"tap:Hoàn thành","wait:700");
        scene(s,"orders/more","Bấm Xem thêm, đang tải",a -> new Host(a).hold("orders+"),ORDERS,"scroll:end","tap:Xem thêm");
        scene(s,"orders/moreoff","Xem thêm bị mất mạng",a -> new Host(a).fail("orders+",0),ORDERS,"scroll:end","tap:Xem thêm","wait:700");
        scene(s,"orders/search","Tìm trong danh sách",Host::new,ORDERS,FIND,FIELD+"ba lô");
        scene(s,"orders/searchback","Quay lại khi đang tìm đơn",Host::new,ORDERS,FIND,FIELD+"ba lô","back:");
        scene(s,"orders/nothing","Tìm chưa thấy, còn trang sau",Host::new,ORDERS,FIND,FIELD+"xe đạp");
        scene(s,"orders/stale","Tìm đơn khi lần đồng bộ gần nhất bị lỗi",a -> new Host(a).few().stale(),ORDERS,FIND,FIELD+"xe đạp");
        scene(s,"orders/reloadoff","Đang ở cuối trang thì tải lại bị mất mạng",a -> new Host(a).once("orders"),ORDERS,"scroll:end","tap:Tải lại","wait:700");
        scene(s,"wallet/reloadoff","Đang ở cuối ví thì tải lại bị mất mạng",a -> new Host(a).once("wallet"),WALLET,"scroll:end","tap:Tải lại ví","wait:1200");
        scene(s,"orders/nowhere","Tìm mã đơn không có",a -> new Host(a).few(),ORDERS,FIND,FIELD+"261220KQ7M2P");
        scene(s,"orders/help","Trợ giúp của Đơn hàng",Host::new,ORDERS,"tap:Hướng dẫn đơn hàng");
        scene(s,"orders/timing","Khi nào đơn xuất hiện?",Host::new,ORDERS,"scroll:end","tap:Khi nào đơn xuất hiện?");
        scene(s,"order/credited","Chi tiết đơn đã vào ví",Host::new,ORDERS,"tap:Hoàn thành","wait:600","tap:Ba lô laptop 15 inch");
        scene(s,"order/calc","Cách tính tiền hoàn của đơn",Host::new,ORDERS,"tap:Hoàn thành","wait:600","tap:Ba lô laptop 15 inch","tap:Xem cách tính","scroll:end");
        scene(s,"order/changes","Lịch sử thay đổi số tiền",Host::new,ORDERS,"tap:Hoàn thành","wait:600","tap:Ba lô laptop 15 inch","tap:Lịch sử thay đổi số tiền","scroll:end");
        scene(s,"order/waiting","Chi tiết đơn đang chờ",Host::new,ORDERS,"tap:Nồi chiên không dầu 5 lít");
        scene(s,"order/nodata","Chi tiết đơn chưa có số liệu",Host::new,ORDERS,"tap:Tai nghe Bluetooth chống ồn, pin 40 giờ");
        scene(s,"order/cancelled","Chi tiết đơn đã hủy",Host::new,ORDERS,"tap:Đèn bàn học chống cận");
        scene(s,"order/copied","Vừa sao chép mã đơn",Host::new,ORDERS,"tap:Nồi chiên không dầu 5 lít","tap:Sao chép");
        scene(s,"order/link","Link đã dùng của đơn",Host::new,ORDERS,"tap:Nồi chiên không dầu 5 lít","tap:Link đã dùng","scroll:end");
        scene(s,"order/linkcopied","Vừa sao chép link của đơn",Host::new,ORDERS,"tap:Nồi chiên không dầu 5 lít","tap:Link đã dùng","scroll:end","tap:Sao chép link");
        scene(s,"wallet/all","Ví của tôi",Host::new,WALLET);
        scene(s,"wallet/end","Ví, cuối trang",Host::new,WALLET,"scroll:end");
        scene(s,"wallet/loading","Ví đang tải lần đầu",a -> new Host(a).hold("wallet"),WALLET);
        scene(s,"wallet/offline","Mở Ví khi mất mạng",a -> new Host(a).fail("wallet",0),WALLET);
        scene(s,"wallet/none","Ví chưa có giao dịch",a -> new Host(a).fresh(),WALLET);
        scene(s,"wallet/noin","Chưa có tiền vào",a -> new Host(a).fresh(),WALLET,"tap:Tiền vào");
        scene(s,"wallet/stale","Ví khi lần đồng bộ gần nhất bị lỗi",a -> new Host(a).stale(),WALLET);
        scene(s,"wallet/out","Chỉ xem tiền ra",Host::new,WALLET,"tap:Tiền ra");
        scene(s,"wallet/filtering","Vừa đổi sang Tiền ra, đang tải",a -> new Host(a).hold("wallet:wallet/out"),WALLET,"tap:Tiền ra");
        scene(s,"wallet/payouts","Lệnh rút trong Ví",Host::new,WALLET,"tap:Lệnh rút","wait:600");
        scene(s,"wallet/more","Xem thêm giao dịch, đang tải",a -> new Host(a).hold("wallet+"),WALLET,"scroll:end","tap:Xem thêm");
        scene(s,"wallet/moreoff","Xem thêm giao dịch bị mất mạng",a -> new Host(a).fail("wallet+",0),WALLET,"scroll:end","tap:Xem thêm","wait:700");
        scene(s,"wallet/parts","Chi tiết tiền hoàn",Host::new,WALLET,"tap:Chờ duyệt");
        scene(s,"wallet/partsfresh","Chi tiết tiền hoàn khi chưa có gì",a -> new Host(a).fresh(),WALLET,"tap:Chờ duyệt");
        scene(s,"wallet/help","Cách đọc ví",Host::new,WALLET,"tap:Cách đọc ví");
        scene(s,"move/credit","Chi tiết tiền hoàn vào ví",Host::new,WALLET,"tap:Tiền hoàn Shopee");
        scene(s,"move/withdraw","Chi tiết lệnh rút",Host::new,WALLET,"tap:Đang xử lý");
        scene(s,"move/prize","Chi tiết thưởng xếp hạng",Host::new,WALLET,"scroll:end","tap:Thưởng xếp hạng");
        scene(s,"move/opening","Mở đơn từ giao dịch, đang tải",a -> new Host(a).hold("notification"),WALLET,"tap:Tiền hoàn Shopee","tap:Xem đơn hàng");
        scene(s,"move/failed","Mở đơn từ giao dịch bị mất mạng",a -> new Host(a).fail("notification",0),WALLET,"tap:Tiền hoàn Shopee","tap:Xem đơn hàng","wait:700");
        scene(s,"move/gone","Đơn của giao dịch không còn mở được",a -> new Host(a).fail("notification",404),WALLET,"tap:Tiền hoàn Shopee","tap:Xem đơn hàng","wait:700");
        scene(s,"board/mine","Thành tích của tôi",Host::new,PROFILE,"wait:600",BOARD);
        scene(s,"board/mineend","Thành tích của tôi, cuối trang",Host::new,PROFILE,"wait:600",BOARD,"scroll:end");
        scene(s,"board/loading","Thành tích đang tải",a -> new Host(a).hold("board"),PROFILE,"wait:600",BOARD);
        scene(s,"board/offline","Thành tích khi mất mạng",a -> new Host(a).fail("board",0),PROFILE,"wait:600",BOARD);
        scene(s,"board/none","Tháng này chưa có gì",a -> new Host(a).fresh(),PROFILE,"wait:600",BOARD);
        scene(s,"board/rank","Bảng xếp hạng",Host::new,PROFILE,"wait:600",BOARD,"tap:Xếp hạng");
        scene(s,"board/rankend","Bảng xếp hạng, cuối trang",Host::new,PROFILE,"wait:600",BOARD,"tap:Xếp hạng","scroll:end");
        scene(s,"board/ranknone","Chưa có ai lên bảng",a -> new Host(a).fresh(),PROFILE,"wait:600",BOARD,"tap:Xếp hạng");
        scene(s,"board/previous","Tháng trước của tôi",Host::new,PROFILE,"wait:600",BOARD,"tap:Tháng trước");
        scene(s,"board/previousrank","Xếp hạng tháng trước",Host::new,PROFILE,"wait:600",BOARD,"tap:Xếp hạng","tap:Tháng trước");
        scene(s,"board/switching","Chuyển sang tháng trước, đang tải",a -> new Host(a).hold("board:previous"),PROFILE,"wait:600",BOARD,"tap:Tháng trước");
        scene(s,"board/rules","Cách xếp hạng",Host::new,PROFILE,"wait:600",BOARD,"tap:Cách xếp hạng");
        scene(s,"board/ruleshidden","Cách xếp hạng khi ẩn số tiền",a -> new Host(a).conceal(),PROFILE,"wait:600",BOARD,"tap:Cách xếp hạng");
        scene(s,"board/opening","Mở đơn từ Thành tích, đang tải",a -> new Host(a).hold("notification"),PROFILE,"wait:600",BOARD,"scroll:Đơn đã tính","tap:Ba lô laptop 15 inch");
        scene(s,"board/left","Rời Thành tích lúc đang mở đơn rồi quay lại",a -> new Host(a).late("notification"),PROFILE,"wait:600",BOARD,"scroll:Đơn đã tính","tap:Ba lô laptop 15 inch","back:","wait:2500",BOARD,"wait:600","scroll:Đơn đã tính");
        scene(s,"wallet/partswait","Chi tiết tiền hoàn khi mọi đơn đều chờ số liệu",a -> new Host(a).unknown(),WALLET,"tap:Chờ duyệt");
        scene(s,"board/failed","Mở đơn từ Thành tích bị mất mạng",a -> new Host(a).fail("notification",0),PROFILE,"wait:600",BOARD,"scroll:Đơn đã tính","tap:Ba lô laptop 15 inch","wait:700");
        return new GalleryActivity.Group("Link, Đơn hàng, Ví và Thành tích",s);
    }

    private static void scene(List<GalleryActivity.Scene> scenes, String key, String title,
                              Function<GalleryActivity,GalleryActivity.Screen> open, String... steps) {
        scenes.add(new GalleryActivity.Scene(key,title,open,steps));
    }

    private static final class Host implements GalleryActivity.Screen {
        private final GalleryActivity a;
        private final Server server;
        private LinkHome home;
        private boolean alerted;

        Host(GalleryActivity a) {
            this.a = a;
            server = new Server(a);
            for (String file : new String[]{"profile_mau","inbox_read"}) a.getSharedPreferences(file,0).edit().clear().commit();
        }

        /** kind is a request, "+" its next page, ":group" one filter. */
        Host hold(String kind) { server.answers.put(kind,-1); return this; }
        Host fail(String kind, int status) { server.answers.put(kind,status); return this; }
        /** Answers after the page has been left. */
        Host late(String kind) { server.answers.put(kind,Server.LATE); return this; }
        /** Fails after the page has been left. */
        Host lose(String kind) { server.answers.put(kind,Server.LOSE); return this; }
        /** The app was not running when the notification about a support reply was tapped. */
        Host fromAlert() { alerted = true; return this; }
        /** Shopee has not sent a figure for any order. */
        Host unknown() { server.orders.removeIf(order -> order.net != null); return this; }
        /** Works the first time only. */
        Host once(String kind) { server.answers.put(kind,Server.ONCE); return this; }
        Host rate(int bps) { server.rate = bps; return this; }
        Host called(String name) { server.called = name; return this; }
        Host stale() { server.syncFailed = true; return this; }
        Host conceal() { a.getSharedPreferences("profile_mau",0).edit().putBoolean("hidden",true).commit(); return this; }
        /** A new customer without links or orders. */
        Host fresh() { server.links.clear(); server.orders.clear(); return this; }
        /** Everything fits on one page. */
        Host few() {
            server.links.subList(4,server.links.size()).clear();
            server.orders.subList(4,server.orders.size()).clear();
            server.orders.removeIf(order -> order.purchase.equals("cancelled"));
            return this;
        }

        @Override public void render() {
            if (home != null) return;
            home = new LinkHome(a.ui,server,"0123",new ShopeeLink.Draft(),() -> { a.said("đăng xuất"); a.index(); },() -> a.said("về màn liên kết"));
            if (alerted) home.openSupportHistory(); else home.refresh();
        }
        @Override public void back() { if (!home.back()) a.index(); }
        @Override public void outside(String what) {
            switch (what) {
                case "support" -> home.openSupportHistory();
                case "inbox" -> home.openInbox();
                default -> home.accept("https://s.shopee.vn/MauDan123");
            }
        }
        @Override public void close() { if (home != null) home.close(); }
    }

    private record Order(long event, String code, String name, long price, Long net, String purchase, String credit, long bought) {
        /** The same steps as cashback/order_fees.py. */
        long[] split() {
            long before = (net*8000+5000)/10000, service = (before*200+5000)/10000, tax = ((before-service)*1000+5000)/10000;
            return new long[]{before,service,tax,before-service-tax};
        }
        long share() { return net == null ? 0 : split()[3]; }
        boolean credited() { return credit.equals("available"); }

        JSONObject json() {
            boolean cancelled = purchase.equals("cancelled");
            long recorded = bought+30_000;
            JSONObject row = object("checkout_id","19081234567"+(1000+event),"purchase_status",purchase,"share_bps",8000,
                    "url","https://s.shopee.vn/Mau"+event,"product_name",name,"image_url",JSONObject.NULL,
                    "estimated_return_vnd",cancelled ? (Object)0 : net == null ? JSONObject.NULL : (Object)share(),
                    "purchased_at",bought,"recorded_at",recorded,"completed_at",purchase.equals("completed") ? recorded+8*DAY : 0,
                    "order_sn","2612"+(10+event%20)+code,"order_value_vnd",price,
                    "gross_vnd",net == null ? JSONObject.NULL : (Object)net,"commission_vnd",net == null ? JSONObject.NULL : (Object)net);
            if (!credit.isEmpty()) set(row,"credit_status",credit);
            JSONArray changes = new JSONArray();
            if (net != null && !cancelled) {
                long[] parts = split();
                set(row,"before_fee_vnd",parts[0]);
                set(row,"service_vnd",parts[1]);
                set(row,"withholding_vnd",parts[2]);
                set(row,"service_bps",200);
                set(row,"withholding_bps",1000);
                set(row,"shopee_vnd",net*2/5);
                set(row,"xtra_vnd",net-net*2/5);
                set(row,"shopee_bps",150);
                set(row,"xtra_bps",300);
                if (credited()) changes.put(object("happened",recorded+6*DAY,"amount",share(),"previous",share()+4_100,"kind","amount","purchase",purchase));
                changes.put(object("happened",recorded+DAY,"amount",credited() ? share()+4_100 : share(),"previous",JSONObject.NULL,"kind","commission","purchase","paid"));
            }
            if (cancelled) changes.put(object("happened",recorded+DAY,"amount",0,"previous",12_400,"kind","status","purchase",purchase));
            changes.put(object("happened",recorded,"amount",JSONObject.NULL,"previous",JSONObject.NULL,"kind","new","purchase","paid"));
            set(row,"estimate_history",changes);
            return row;
        }
    }

    private record Link(String item, String name, Long price, Long commission, int bps, int count) {}

    private static final long DAY = 86_400;

    /** Answers on LinkHome's worker thread, as the real server does. */
    private static final class Server implements HomeServer, ProfilePanel.Owner {
        private final GalleryActivity a;
        /** What to do with a kind of request: -1 never answers, anything else is the status. */
        final Map<String,Integer> answers = new java.util.concurrent.ConcurrentHashMap<>();
        static final int LATE = -2, ONCE = -3, LOSE = -4;
        boolean syncFailed;
        int rate = 8000;
        String called = "An Nguyễn";
        final List<Link> links = new ArrayList<>();
        final List<Order> orders = new ArrayList<>();
        private final long now = System.currentTimeMillis()/1000;

        Server(GalleryActivity a) {
            this.a = a;
            link("7001","Tai nghe Bluetooth chống ồn, pin 40 giờ",489_000L,22_005L,8000,9);
            link("7002","Áo thun cotton cổ tròn",159_000L,12_720L,8000,1);
            link("7003","Nồi chiên không dầu 5 lít",1_290_000L,64_500L,8000,3);
            link("7004","Bình giữ nhiệt inox 500 ml",215_000L,21_500L,8000,1);
            link("7005","Ba lô laptop 15 inch, chống nước, có ngăn sạc USB và khóa số an toàn",720_000L,72_000L,8000,2);
            link("7006","Kem chống nắng 50 ml",189_000L,18_900L,8000,1);
            link("7007","Giày chạy bộ nam đế êm",890_000L,106_800L,8000,1);
            link("7008","Thẻ quà tặng điện tử 100.000 đ",100_000L,1_000L,0,1);
            link("7009","Bộ ga giường cotton",560_000L,null,8000,1);
            link(null,null,null,null,8000,1);
            link("7011","Máy xay sinh tố mini",340_000L,37_400L,8000,1);
            link("7012","Khăn tắm sợi tre",120_000L,9_600L,8000,1);
            order(109,"X7K2QP","Tai nghe Bluetooth chống ồn, pin 40 giờ",489_000,null,"paid","",0);
            order(107,"B5NC8Y","Áo thun cotton cổ tròn",159_000,12_720L,"pending","",1);
            order(110,"R8WQ3D","Nồi chiên không dầu 5 lít",1_290_000,64_500L,"paid","",3);
            order(106,"JH3EFQ","Đèn bàn học chống cận",275_000,null,"cancelled","",4);
            order(108,"M3T8RA","Bình giữ nhiệt inox 500 ml",215_000,21_500L,"completed","settling",13);
            order(105,"K9PLWZ","Kem chống nắng 50 ml",189_000,18_900L,"completed","available",16);
            order(104,"T4VDUM","Ba lô laptop 15 inch",720_000,72_000L,"completed","available",18);
            order(103,"C6GXSN","Ốp lưng trong suốt",45_000,3_150L,"completed","available",20);
            order(112,"H2YRKE","Giày chạy bộ nam đế êm",890_000,106_800L,"completed","available",22);
            order(113,"P5ZNAF","Bộ ga giường cotton",560_000,61_600L,"completed","available",24);
            order(114,"W7DCMT","Sách nấu ăn gia đình",98_000,0L,"completed","",26);
            order(115,"L4QXVB","Máy xay sinh tố mini",340_000,37_400L,"completed","review",27);
            order(116,"N8FGHS","Khăn tắm sợi tre",120_000,null,"unpaid","",28);
        }

        private void link(String item, String name, Long price, Long commission, int bps, int count) {
            links.add(new Link(item,name,price,commission,bps,count));
        }
        private void order(long event, String code, String name, long price, Long net, String purchase, String credit, int days) {
            orders.add(new Order(event,code,name,price,net,purchase,credit,now-days*DAY-7_000));
        }

        private JSONObject reply(String kind, String group, boolean next, java.util.function.Supplier<JSONObject> body) throws Exception {
            String key = kind+(next ? "+" : "");
            Integer status = answers.getOrDefault(key+":"+group,answers.get(key));
            // Closing the page interrupts the wait.
            if (status != null && status == ONCE) { answers.put(key,0); status = null; }
            if (status != null && (status == LATE || status == LOSE)) {
                Thread.sleep(2_000);
                status = status == LOSE ? 0 : null;
            }
            if (status != null && status < 0) Thread.sleep(3_600_000);
            Thread.sleep(300);
            if (status != null && status == 0) throw new IOException();
            if (status != null) return object("status",status);
            JSONObject reply = body.get();
            set(reply,"status",200);
            set(reply,"mode","LIVE");
            set(reply,"account_scope","mau");
            return reply;
        }

        private JSONObject funds(JSONObject reply) {
            long pending = 0, approved = 0, credited = 0;
            int pendings = 0, approveds = 0, credits = 0, cancelled = 0, missing = 0, review = 0;
            for (Order order : orders) {
                if (order.purchase.equals("cancelled")) { cancelled++; continue; }
                if (order.net == null) { missing++; continue; }
                if (order.credit.isEmpty()) { pending += order.share(); pendings++; continue; }
                approved += order.share();
                approveds++;
                if (order.credited()) { credited += order.share(); credits++; }
                if (order.credit.equals("review")) review++;
            }
            boolean old = !orders.isEmpty();
            long held = old ? 100_000 : 0, paid = old ? 50_000 : 0, bonus = old ? 5_810 : 0;
            if (credits == 0) held = paid = bonus = 0;
            set(reply,"balance",object("estimated_return_vnd",pendings+approveds == 0 ? JSONObject.NULL : (Object)(pending+approved),
                    "counted_orders",pendings+approveds,"waiting_orders",missing,"last_sync_at",now-900,"sync_failed",syncFailed));
            set(reply,"breakdown",object("pending_vnd",pending,"pending_orders",pendings,"approved_vnd",approved,"approved_orders",approveds,"cancelled_orders",cancelled));
            set(reply,"settlement",object("available_vnd",credited+bonus-held-paid,"available_orders",credits,"review_orders",review,
                    "credited_vnd",credited,"reserved_vnd",held,"paid_vnd",paid,"bonus_vnd",bonus));
            return reply;
        }

        private JSONObject row(Link link, int index, int version) {
            JSONObject row = object("url","https://s.shopee.vn/"+(version == 0 ? "Mau"+index : "Tai"+link.item.substring(3)+"Cu"+version)+"x9",
                    "created_at",now-3_000-index*40_000L-version*200_000L,"share_bps",version > 2 ? 7000 : link.bps,
                    "price_vnd",link.price == null ? JSONObject.NULL : (Object)(link.price+version*5_000L));
            if (link.commission != null) set(row,"estimated_commission_vnd",link.commission+version*200L);
            return row;
        }

        private JSONObject head(Link link, int index) {
            JSONObject row = row(link,index,0);
            set(row,"product_name",link.name == null ? JSONObject.NULL : link.name);
            set(row,"image_url",JSONObject.NULL);
            set(row,"preview_at",row.optLong("created_at"));
            set(row,"item_id",link.item == null ? JSONObject.NULL : link.item);
            set(row,"link_count",link.count);
            JSONArray older = new JSONArray();
            for (int i=1; i<Math.min(link.count,7); i++) older.put(row(link,index,i));
            set(row,"history",object("items",older,"next_cursor",link.count > 7 ? "5.7" : JSONObject.NULL));
            return row;
        }

        @Override public JSONObject links(String token, String cursor, String link, String key, String group) throws Exception {
            if (link != null) return reply("create","",false,() -> {
                links.add(0,new Link("7000","Sản phẩm vừa dán link",250_000L,20_000L,rate,1));
                return object("items",new JSONArray().put(head(links.get(0),0)),"new_link_share_bps",rate);
            });
            if ("notification".equals(group)) {
                Order found = orders.stream().filter(o -> String.valueOf(o.event).equals(cursor)).findFirst().orElse(null);
                if (found == null) return object("status",404);
                return reply("notification","",false,() -> object("event_id",Long.parseLong(cursor),"order",found.json()));
            }
            if (group != null && group.startsWith("wallet/")) return reply("wallet",group,cursor != null,() -> wallet(group.substring(7),cursor));
            if (group != null) return reply("orders",group,cursor != null,() -> {
                List<Order> chosen = new ArrayList<>();
                for (Order order : orders) if (group.equals("all") || group.equals(order.purchase)
                        || group.equals("processing") && order.purchase.matches("paid|pending|unpaid")) chosen.add(order);
                int from = cursor == null ? 0 : Integer.parseInt(cursor), to = Math.min(chosen.size(),from+10);
                JSONArray items = new JSONArray();
                for (Order order : chosen.subList(from,to)) items.put(order.json());
                return funds(inbox(object("group",group,"items",items,"next_cursor",to < chosen.size() ? String.valueOf(to) : JSONObject.NULL)));
            });
            return reply("links","",false,() -> {
                JSONArray items = new JSONArray();
                for (int i=0; i<Math.min(10,links.size()); i++) items.put(head(links.get(i),i));
                return funds(inbox(object("items",items,"new_link_share_bps",rate)));
            });
        }

        private JSONObject inbox(JSONObject reply) {
            JSONObject made = GalleryProfile.answer(orders.isEmpty() ? 0 : 9);
            for (String key : new String[]{"notifications","payout_updates"}) set(reply,key,made.opt(key));
            return reply;
        }

        @Override public JSONObject products(String token, String cursor, String product) throws Exception {
            if (!product.isEmpty()) return reply("older","",false,() -> {
                Link link = links.stream().filter(l -> product.equals(l.item)).findFirst().orElseThrow();
                JSONArray items = new JSONArray();
                for (int i=7; i<link.count; i++) items.put(row(link,links.indexOf(link),i));
                return object("item_id",product,"items",items,"next_cursor",JSONObject.NULL);
            });
            return reply("products","",cursor != null,() -> {
                int from = cursor == null ? 0 : 10, to = Math.min(links.size(),from+10);
                JSONArray items = new JSONArray();
                for (int i=from; i<to; i++) items.put(head(links.get(i),i));
                return object("item_id",JSONObject.NULL,"items",items,"next_cursor",to < links.size() ? "5.10" : JSONObject.NULL);
            });
        }

        private JSONObject wallet(String group, String cursor) {
            List<JSONObject> all = new ArrayList<>();
            boolean old = orders.stream().anyMatch(Order::credited);
            if (old) {
                move(all,900,now-1_800,"withdraw",-100_000,null,0,87,"processing");
                move(all,890,now-2*DAY,"refund",30_000,null,0,85,"declined");
                move(all,889,now-2*DAY-9_000,"withdraw",-30_000,null,0,85,"declined");
            }
            int id = 880;
            for (Order order : orders) {
                if (!order.credited()) continue;
                move(all,id--,order.bought+12*DAY,"credit",order.share(),order.code,order.event,0,null);
                if (order.code.equals("H2YRKE")) move(all,id--,order.bought+11*DAY,"withdraw",-50_000,null,0,86,"paid");
            }
            if (old) {
                JSONObject prize = move(all,860,now-20*DAY,"prize",5_810,null,0,0,null);
                set(prize,"prize_month","2026-11");
                set(prize,"place",1);
                // Older postings fill a second page.
                for (int i=0; i<14; i++) move(all,850-i,now-(21+i)*DAY,i % 2 == 0 ? "hold" : "restore",i % 2 == 0 ? -4_200 : 4_200,"Q8ZTLM",0,0,null);
            }
            all.sort((x,y) -> x.optLong("happened") == y.optLong("happened") ? Long.compare(y.optLong("movement_id"),x.optLong("movement_id"))
                    : Long.compare(y.optLong("happened"),x.optLong("happened")));
            JSONArray items = new JSONArray();
            String next = null;
            boolean past = cursor == null;
            for (JSONObject row : all) {
                if (past && (group.equals("cash") || group.equals("in") == row.optLong("delta_vnd") > 0)) {
                    if (items.length() == 15) { next = String.valueOf(items.optJSONObject(14).optLong("movement_id")); break; }
                    items.put(row);
                }
                past |= String.valueOf(row.optLong("movement_id")).equals(cursor);
            }
            return funds(object("group",group,"items",items,"next_cursor",next == null ? JSONObject.NULL : next));
        }

        private static JSONObject move(List<JSONObject> rows, long id, long when, String kind, long delta, String code, long event, long payout, String state) {
            JSONObject row = object("movement_id",id,"happened",when,"kind",kind,"delta_vnd",delta,"suffix",code == null ? "" : code,
                    "order_ref",code == null ? JSONObject.NULL : code,"order_event",event,"payout_id",payout,"state",state == null ? "" : state,
                    "prize_month",JSONObject.NULL,"place",0);
            rows.add(row);
            return row;
        }

        @Override public JSONObject leaderboard(String token, String period) throws Exception {
            return reply("board",period,false,() -> {
                boolean current = period.equals("current");
                LocalDate month = LocalDate.now(OrderNotice.ZONE).withDayOfMonth(1).minusMonths(current ? 0 : 1);
                List<Order> mine = new ArrayList<>();
                for (Order order : orders) if (order.credited() && (current || order.event > 110)) mine.add(order);
                JSONArray items = new JSONArray();
                long sum = 0, spent = 0;
                for (Order order : mine) {
                    sum += order.share();
                    spent += order.price;
                    items.put(object("name",order.name,"suffix",order.code,"order_ref",order.code,"happened",order.bought+12*DAY,
                            "amount_vnd",order.share(),"order_event",order.event));
                }
                String[] names = {"Mèo Cam 27","Cáo Nâu 18","Gấu Đen 51","Thỏ Trắng 33","Rùa Xanh 14","Cú Bạc 45","Sóc Nâu 62","Nai Vàng 19"};
                long[] amounts = {314_600,268_300,121_900,96_400,72_800,58_100,46_500,31_700};
                JSONArray rows = new JSONArray();
                JSONObject me = null;
                int place = 0, rate[] = {1000,700,500};
                for (int i=0; i<=names.length && !orders.isEmpty(); i++) {
                    boolean own = me == null && (i == names.length || sum > amounts[i]);
                    long amount = own ? sum : amounts[me == null ? i : i-1];
                    int bps = place < 3 ? rate[place] : 0;
                    JSONObject row = object("place",++place,"name",own ? "Hươu Sao 70" : names[me == null ? i : i-1],"amount_vnd",amount,
                            "orders",own ? mine.size() : 3+i,"prize_vnd",(amount*bps+5000)/10000,"prize_bps",bps,"me",own);
                    if (own) me = row;
                    rows.put(row);
                }
                LocalDate pay = month.plusMonths(1).withDayOfMonth(5);
                long pays = pay.atStartOfDay(OrderNotice.ZONE).toEpochSecond();
                long late = 0;
                int lates = 0;
                for (Order order : orders) if (order.net != null && !order.credited() && !order.purchase.equals("cancelled")) { late += order.share(); lates++; }
                JSONObject own = object("credited_vnd",sum,"orders",mine.size(),"items",items,"spent_vnd",spent == 0 ? JSONObject.NULL : (Object)spent,
                        "waiting",current ? object("amount_vnd",late,"orders",lates,"cancelled",orders.isEmpty() ? 0 : 1) : JSONObject.NULL);
                if (current) set(own,"previous_vnd",orders.isEmpty() ? 0 : 58_100);
                return object("period",period,"month",month.toString().substring(0,7),"closed_at",current ? 0 : pays+36_000,"pays_from",pays,
                        "rows",rows,"mine",own,"me",me == null ? JSONObject.NULL : me,
                        "gap_vnd",me != null && me.optInt("place") > 3 ? (Object)(121_900-sum) : JSONObject.NULL,"excluded",false);
            });
        }

        @Override public JSONObject recipient(String token, JSONObject body) throws Exception {
            return reply("recipient","",false,() -> {
                JSONArray rows = new JSONArray();
                if (!orders.isEmpty()) rows.put(payout(87,"processing",100_000,now-1_800)).put(payout(86,"paid",50_000,now-11*DAY)).put(payout(85,"declined",30_000,now-2*DAY-9_000));
                return object("revision",String.format("%032x",1),"recipient",object("bank","Vietcombank","suffix","6789","initials","N•• M•• A••"),"supported",true,
                        "funds",object("available_vnd",funds(new JSONObject()).optJSONObject("settlement").optLong("available_vnd"),
                                "reserved_vnd",orders.isEmpty() ? 0 : 100_000,"paid_vnd",orders.isEmpty() ? 0 : 50_000),"withdrawals",rows);
            });
        }

        @Override public JSONObject support(String token, String action, JSONObject body, String cursor) throws Exception {
            return reply("support",action,false,() -> action.equals("lookup")
                    ? object("order",JSONObject.NULL,"ambiguous",false,"last_sync_at",now-900,"sync_failed",false)
                    : object("items",new JSONArray(),"next_cursor",JSONObject.NULL));
        }
        @Override public JSONObject trial(String token, JSONObject body) { return object("status",503); }
        @Override public JSONObject pair(String token) { return object("status",200,"state","linked"); }

        @Override public boolean active() { return !a.isDestroyed(); }
        @Override public void token(boolean renew, Consumer<String> done) { done.accept("mau"); }
        @Override public ProfilePanel.Owner owner() { return this; }
        @Override public void connectAlerts(String scope) {}
        /** The clipboard belongs to the person trying this out. */
        @Override public void copy(String label, String text) {}
        @Override public CharSequence copied() { return "https://s.shopee.vn/MauDan123"; }
        @Override public boolean shopee(String url) { a.said("mở Shopee"); return true; }
        @Override public void choosePhoto(SupportPanel panel) { a.said("chọn ảnh"); }

        @Override public SharedPreferences preferences() { return a.getSharedPreferences("profile_mau",0); }
        @Override public String name() { return called; }
        @Override public String email() { return "an@example.com"; }
        @Override public boolean verified() { return true; }
        @Override public boolean password() { return true; }
        @Override public void reset(Consumer<String> done) { a.later(() -> done.accept("")); }
        @Override public void push(String scope, boolean test) { a.said(test ? "gửi thử" : "bật thông báo qua USB"); }
        @Override public void pushOff() { a.said("tắt thông báo qua USB"); }
        @Override public void copy(String command) { a.said("không chép gì vào máy"); }
        @Override public Runnable telegram() { return () -> a.said("mở Telegram"); }
        @Override public boolean allowed() { return true; }
        @Override public boolean phoneSettings() { a.said("mở cài đặt thông báo của máy"); return true; }
    }
}
