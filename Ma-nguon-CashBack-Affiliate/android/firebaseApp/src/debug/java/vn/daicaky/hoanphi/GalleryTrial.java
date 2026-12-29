package vn.daicaky.hoanphi;

import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import static vn.daicaky.hoanphi.GalleryPayout.*;

/** The simulated wallet TEST-01, answered by a small made-up server that follows the rules of cashback/trial_wallet.py. */
final class GalleryTrial {
    private static final String[] ALL = {"pending","processing","paid","declined","cancelled"};
    private static final String FORM = "tap:Rút tiền thử", LIST = "tap:Lệnh rút thử", AMOUNT = "type:Số tiền muốn rút (đ)=", CHECK = "tap:Tiếp tục",
            SEND = "tap:Gửi lệnh rút thử", CANCEL = "tap:Hủy lệnh rút thử", CODE = "type:Mã kết nối=", JOIN = "tap:Kết nối",
            ADD = "type:Số tiền muốn cộng (đ)=", PLUS = "tap:Tiếp tục", APPLY = "tap:Cộng 500.000 đ";

    static GalleryActivity.Group group() {
        List<GalleryActivity.Scene> s = new ArrayList<>();
        scene(s,"trial/try","Khách thử (bấm tự do)",a -> new Host(a,Role.TESTER).rows(ALL));
        scene(s,"trial/home","Ví TEST của khách thử",a -> new Host(a,Role.TESTER).rows(ALL));
        scene(s,"trial/homeend","Ví TEST, cuối trang",a -> new Host(a,Role.TESTER).rows(ALL),"scroll:end");
        scene(s,"trial/fresh","Ví TEST mới, chưa rút lần nào",a -> new Host(a,Role.TESTER));
        scene(s,"trial/empty","Cả ví đang được giữ",a -> new Host(a,Role.TESTER).everything());
        scene(s,"trial/hidden","Đang ẩn số tiền",a -> new Host(a,Role.TESTER,true).rows(ALL));
        scene(s,"trial/loading","Đang tải",a -> new Host(a,Role.TESTER).mute());
        scene(s,"trial/offline","Mất kết nối",a -> new Host(a,Role.TESTER).fail(0));
        scene(s,"trial/stale","Tải lại bị mất mạng, vẫn còn số liệu cũ",a -> new Host(a,Role.TESTER).rows(ALL).failLater(0),"scroll:end","tap:Tải lại Ví TEST","wait:900");
        scene(s,"trial/reloading","Đang tải lại",a -> new Host(a,Role.TESTER).rows(ALL).muteLater(),"tap:Tải lại Ví TEST");
        scene(s,"trial/signedout","Phiên đăng nhập hết hạn khi tải lại",a -> new Host(a,Role.TESTER).rows(ALL).failLater(401),"tap:Tải lại Ví TEST","wait:900");
        scene(s,"trial/denied","Quyền xem đã bị thu hồi",a -> new Host(a,Role.TESTER).fail(403));
        scene(s,"trial/viewer","Liên kết chỉ được xem",a -> new Host(a,Role.VIEWER).rows("paid","declined"));
        scene(s,"trial/form","Rút thử",a -> new Host(a,Role.TESTER),FORM);
        scene(s,"trial/toomuch","Nhập quá số dư",a -> new Host(a,Role.TESTER),FORM,AMOUNT+"9000000",CHECK);
        scene(s,"trial/noamount","Chưa nhập số tiền",a -> new Host(a,Role.TESTER),FORM,CHECK);
        scene(s,"trial/confirm","Kiểm tra trước khi gửi",a -> new Host(a,Role.TESTER),FORM,AMOUNT+"100000",CHECK);
        scene(s,"trial/confirmhidden","Kiểm tra khi đang ẩn số tiền",a -> new Host(a,Role.TESTER,true),FORM,AMOUNT+"100000",CHECK);
        scene(s,"trial/sending","Đang gửi lệnh",a -> new Host(a,Role.TESTER).muteNext(),FORM,AMOUNT+"100000",CHECK,SEND);
        scene(s,"trial/sent","Vừa gửi xong",a -> new Host(a,Role.TESTER),FORM,AMOUNT+"100000",CHECK,SEND,"wait:900");
        scene(s,"trial/sendoff","Mất mạng khi gửi, chưa rõ kết quả",a -> new Host(a,Role.TESTER).loseNext(true),FORM,AMOUNT+"100000",CHECK,SEND,"wait:900");
        scene(s,"trial/sendoffagain","Kiểm tra lại, vẫn mất mạng",a -> new Host(a,Role.TESTER).loseNext(true).failLater(0),FORM,AMOUNT+"100000",CHECK,SEND,"wait:900","tap:Kiểm tra lại","wait:900");
        scene(s,"trial/sendfound","Kiểm tra lại, lệnh đã được ghi nhận",a -> new Host(a,Role.TESTER).loseNext(true),FORM,AMOUNT+"100000",CHECK,SEND,"wait:900","tap:Kiểm tra lại","wait:900");
        scene(s,"trial/sendnotfound","Kiểm tra lại, lệnh chưa được gửi",a -> new Host(a,Role.TESTER).loseNext(false),FORM,AMOUNT+"100000",CHECK,SEND,"wait:900","tap:Kiểm tra lại","wait:900");
        scene(s,"trial/sendchanged","Số dư thay đổi giữa lúc gửi",a -> new Host(a,Role.TESTER).raceNext("add"),FORM,"choose:2",AMOUNT+"100000",CHECK,SEND,"wait:900");
        scene(s,"trial/list","Lệnh rút thử",a -> new Host(a,Role.TESTER).rows(ALL),LIST);
        scene(s,"trial/listnone","Lệnh rút thử, chưa có lệnh nào",a -> new Host(a,Role.TESTER),LIST);
        scene(s,"trial/listfilter","Lọc nhóm không có lệnh nào",a -> new Host(a,Role.TESTER).rows("pending"),LIST,"tap:Đã chi");
        for (String state : ALL)
            scene(s,"trial/"+state,"Chi tiết: "+TrialText.label(state),a -> new Host(a,Role.TESTER).rows(state).show(1));
        scene(s,"trial/old","Chi tiết của lệnh cũ, thiếu mã và giờ",a -> new Host(a,Role.TESTER).rows("paid").old().show(1));
        scene(s,"trial/gone","Mở từ thông báo, lệnh không còn trong danh sách",a -> new Host(a,Role.TESTER).rows("paid").show(99));
        scene(s,"trial/sendchangedoff","Số dư thay đổi, tải lại cũng mất mạng",a -> new Host(a,Role.TESTER).raceNext("add").failLater(0),FORM,AMOUNT+"100000",CHECK,SEND,"wait:1500");
        scene(s,"trial/cancel","Hỏi trước khi hủy",a -> new Host(a,Role.TESTER).rows("pending").show(1),CANCEL);
        scene(s,"trial/cancelling","Đang hủy",a -> new Host(a,Role.TESTER).rows("pending").show(1).muteNext(),CANCEL,CANCEL);
        scene(s,"trial/canceldone","Vừa hủy xong",a -> new Host(a,Role.TESTER).rows("pending").show(1),CANCEL,CANCEL,"wait:900");
        scene(s,"trial/cancelgone","Hủy xong, lệnh không còn trong danh sách",a -> new Host(a,Role.TESTER).crowd().show(1),CANCEL,CANCEL,"wait:900");
        scene(s,"trial/crowd","Danh sách đã đầy, lọc nhóm không có",a -> new Host(a,Role.TESTER).crowd(),LIST,"tap:Đã hoàn");
        scene(s,"trial/cancelunknown","Hủy khi 50 lệnh khác đang giữ tiền",a -> new Host(a,Role.TESTER).waiting().raceNext("withdraw").show(1),CANCEL,CANCEL,"wait:900");
        scene(s,"trial/cancellate","Admin nhận xử lý trước khi hủy",a -> new Host(a,Role.TESTER).rows("pending").show(1).raceNext("process"),CANCEL,CANCEL,"wait:900");
        scene(s,"trial/join","Kết nối Ví TEST",a -> new Host(a,Role.STRANGER));
        scene(s,"trial/joinempty","Kết nối khi chưa nhập mã",a -> new Host(a,Role.STRANGER),JOIN);
        scene(s,"trial/joinshort","Nhập thiếu ký tự",a -> new Host(a,Role.STRANGER),CODE+"ABCD",JOIN);
        scene(s,"trial/joinwrong","Mã sai hoặc hết hạn",a -> new Host(a,Role.STRANGER).failNext(422),CODE+"ABCDEFGHJK",JOIN,"wait:900");
        scene(s,"trial/joinpaste","Dán mã có khoảng trắng và chữ thường",a -> new Host(a,Role.STRANGER),CODE+" abcde fghjk ",JOIN,"wait:900");
        scene(s,"trial/joinlimit","Thử mã quá nhiều lần",a -> new Host(a,Role.STRANGER).failNext(429),CODE+"ABCDEFGHJK",JOIN,"wait:900");
        scene(s,"trial/joinoff","Kết nối khi mất mạng",a -> new Host(a,Role.STRANGER).loseNext(true),CODE+"ABCDEFGHJK",JOIN,"wait:900");
        scene(s,"trial/joinfound","Bấm lại sau khi mất mạng, mã đã dùng xong",a -> new Host(a,Role.STRANGER).loseNext(true),CODE+"ABCDEFGHJK",JOIN,"wait:900",JOIN,"wait:900");
        scene(s,"trial/joinresend","Bấm lại sau khi mất mạng, mã chưa dùng",a -> new Host(a,Role.STRANGER).loseNext(false),CODE+"ABCDEFGHJK",JOIN,"wait:900",JOIN,"wait:1500");
        scene(s,"trial/joining","Đang kết nối",a -> new Host(a,Role.STRANGER).muteNext(),CODE+"ABCDEFGHJK",JOIN);
        scene(s,"trial/joined","Vừa kết nối xong",a -> new Host(a,Role.STRANGER),CODE+"ABCDEFGHJK",JOIN,"wait:900");
        scene(s,"admin/try","Admin (bấm tự do)",a -> new Host(a,Role.ADMIN).rows("paid","declined"));
        scene(s,"admin/home","Ví TEST của Admin",a -> new Host(a,Role.ADMIN).rows("paid","declined"));
        scene(s,"admin/end","Công cụ của Admin",a -> new Host(a,Role.ADMIN).rows("paid","declined"),"scroll:Số tiền muốn cộng (đ)");
        scene(s,"admin/held","Admin, đang có lệnh giữ tiền",a -> new Host(a,Role.ADMIN).rows(ALL),"scroll:Số tiền muốn cộng (đ)");
        scene(s,"admin/list","Admin xem các lệnh",a -> new Host(a,Role.ADMIN).rows(ALL),LIST);
        scene(s,"admin/wrong","Cộng số tiền không hợp lệ",a -> new Host(a,Role.ADMIN),ADD+"0",PLUS);
        scene(s,"admin/over","Cộng quá giới hạn",a -> new Host(a,Role.ADMIN).full(),ADD+"500000",PLUS);
        scene(s,"admin/add","Xem trước khi cộng tiền",a -> new Host(a,Role.ADMIN),"tap:500.000\u00a0đ",PLUS);
        scene(s,"admin/reset","Xem trước khi đặt lại",a -> new Host(a,Role.ADMIN).rows("paid"),"tap:Đặt lại về 1.000.000 đ");
        scene(s,"admin/resetdone","Vừa đặt lại xong",a -> new Host(a,Role.ADMIN).rows("paid"),"tap:Đặt lại về 1.000.000 đ","tap:Đặt lại số dư","wait:900");
        scene(s,"admin/saving","Đang cộng tiền",a -> new Host(a,Role.ADMIN).muteNext(),"tap:500.000\u00a0đ",PLUS,APPLY);
        scene(s,"admin/saved","Vừa cộng xong",a -> new Host(a,Role.ADMIN),"tap:500.000\u00a0đ",PLUS,APPLY,"wait:900");
        scene(s,"admin/found","Mất mạng khi cộng, ví có khoản đúng số tiền",a -> new Host(a,Role.ADMIN).loseNext(true),"tap:500.000\u00a0đ",PLUS,APPLY,"wait:900","tap:Kiểm tra lại","wait:900");
        scene(s,"admin/hiddenfull","Đang ẩn số tiền, ví đã đầy",a -> new Host(a,Role.ADMIN,true).full(),"scroll:Số tiền muốn cộng (đ)");
        scene(s,"admin/changed","Số dư thay đổi giữa lúc cộng",a -> new Host(a,Role.ADMIN).raceNext("add"),"tap:500.000\u00a0đ",PLUS,APPLY,"wait:900");
        scene(s,"admin/pending","Admin xem một lệnh đang chờ",a -> new Host(a,Role.ADMIN).rows("pending").show(1));
        scene(s,"admin/processing","Admin xem một lệnh đã nhận",a -> new Host(a,Role.ADMIN).rows("processing").show(1));
        return new GalleryActivity.Group("Ví TEST",s);
    }

    private static void scene(List<GalleryActivity.Scene> all, String key, String title,
                              java.util.function.Function<GalleryActivity,GalleryActivity.Screen> open, String... steps) {
        all.add(new GalleryActivity.Scene(key,title,open,steps));
    }

    private enum Role { TESTER, VIEWER, STRANGER, ADMIN }

    /** One phone of the made-up server. */
    private static final class Host implements GalleryActivity.Screen, Runnable {
        private final GalleryActivity a;
        private final TrialPanel panel;
        private final List<JSONObject> entries = new ArrayList<>(), requests = new ArrayList<>();
        private Role role;
        private long balance, clock = System.currentTimeMillis()/1000 - 5*86_400, shown;
        private boolean started, mute, muteNext, muteLater, stuck, old;
        private int fail = -1, failNext = -1, failLater = -1, answers;
        /** Whether a change whose reply gets lost is still recorded. */
        private Boolean loseNext;
        /** What somebody else does just before the next change arrives. */
        private String raceNext = "";

        Host(GalleryActivity a, Role role) { this(a,role,false); }

        Host(GalleryActivity a, Role role, boolean hidden) {
            this.a = a;
            this.role = role;
            panel = new TrialPanel(a.ui,"mau",hidden,a::draw,a::index,(p,body) -> answer(body));
            enter("initial",TrialText.INITIAL,0);
        }

        Host mute() { mute = true; return this; }
        Host muteNext() { muteNext = true; return this; }
        Host fail(int status) { fail = status; return this; }
        Host failNext(int status) { failNext = status; return this; }
        Host failLater(int status) { failLater = status; return this; }
        Host muteLater() { muteLater = true; return this; }
        Host loseNext(boolean recorded) { loseNext = recorded; return this; }
        Host raceNext(String kind) { raceNext = kind; return this; }
        /** T1 waits while so many later requests were paid that the list is full. */
        Host crowd() {
            place(50_000,0);
            for (int i=0; i<52; i++) { long id = place(1_000,1); change(id,"process"); change(id,"paid"); }
            return this;
        }
        /** As many requests hold money as the list can show. */
        Host waiting() { for (int i=0; i<TrialText.LISTED; i++) place(1_000,i % 2); return this; }
        Host show(long id) { shown = id; return this; }
        /** Requests made before references and steps were recorded. */
        Host old() { old = true; return this; }
        Host full() { enter("add",TrialText.MAX-balance-100_000,0); return this; }
        Host everything() { place(balance,0); return this; }

        /** The first state gets the highest number, so it is the newest request. */
        Host rows(String... states) {
            for (int i=states.length-1; i>=0; i--) {
                long id = place(new long[]{100_000,250_000,20_000,65_000,120_000}[i % 5],i % 2);
                String state = states[i];
                if (state.matches("processing|paid") || state.equals("declined") && i % 2 == 1) change(id,"process");
                if (state.equals("paid")) change(id,"paid");
                if (state.equals("declined")) change(id,"decline");
                if (state.equals("cancelled")) change(id,"cancel");
            }
            return this;
        }

        @Override public void run() {
            started = true;
            if (role == Role.STRANGER) panel.joinPage();
            else panel.open(shown);
        }
        /** The gallery draws once before it starts a scene. */
        @Override public void render() { if (started) panel.render(); }
        @Override public String place() { return started ? "trial/"+panel.view() : ""; }
        /** The real screen waits for its reply. Here none will come, so Back leaves the scene. */
        @Override public void back() { if (stuck) a.index(); else panel.back(); }

        private void enter(String kind, long delta, long request) {
            balance += delta;
            clock += 5_400;
            entries.add(object("id",entries.size()+1,"kind",kind,"delta_vnd",delta,"balance_vnd",balance,"happened",clock,
                    "request_id",request == 0 ? JSONObject.NULL : (Object)request));
        }

        private long place(long amount, int destination) {
            long id = requests.size()+1, before = balance;
            enter("hold",-amount,id);
            requests.add(object("id",id,"state","pending","amount",amount,"bank",destination == 0 ? "Vietcombank" : "MB Bank",
                    "number",destination == 0 ? "TEST-0001" : "TEST-0002","holder","NGUYEN VAN TEST","created",clock,"updated",clock,
                    "before_vnd",before,"after_vnd",balance,"reference",JSONObject.NULL,"reason",JSONObject.NULL));
            return id;
        }

        private void change(long id, String kind) {
            JSONObject row = requests.get((int)id-1);
            enter(kind,kind.matches("cancel|decline") ? row.optLong("amount") : 0,id);
            set(row,"state",switch (kind) { case "process" -> "processing"; case "paid" -> "paid"; case "cancel" -> "cancelled"; default -> "declined"; });
            set(row,"updated",clock);
            if (kind.equals("paid")) set(row,"reference","TEST-T"+id);
            if (kind.equals("decline")) set(row,"reason","Tài khoản mẫu chưa phù hợp.");
        }

        private void answer(JSONObject body) {
            if (mute || body != null && muteNext || body == null && muteLater && answers > 0) { stuck = true; return; }
            a.later(() -> {
                boolean first = answers == 0;
                if (body == null) answers++;
                if (fail >= 0) { panel.failure(fail); if (fail != 403) fail = -1; return; }
                if (body == null) {
                    if (!first && failLater >= 0) { panel.failure(failLater); return; }
                    if (role == Role.STRANGER) panel.failure(403); else panel.receive(state());
                    return;
                }
                answers++;
                clock = System.currentTimeMillis()/1000 - 5_400;
                if (failNext >= 0) { int status = failNext; failNext = -1; panel.failure(status); return; }
                if (!raceNext.isEmpty()) {
                    if (raceNext.equals("add")) enter("add",500_000,0); else if (raceNext.equals("withdraw")) place(1_000,1); else change(1,raceNext);
                    raceNext = "";
                }
                boolean join = body.optString("action").equals("join"), lose = loseNext != null;
                if (!lose || loseNext) {
                    if (!join && !body.optString("revision").equals(revision())) { panel.failure(409); return; }
                    switch (body.optString("action")) {
                        case "join" -> {
                            // A code works once.
                            if (role != Role.STRANGER || !body.optString("code").equals("ABCDEFGHJK")) { panel.failure(422); return; }
                            role = Role.TESTER;
                        }
                        case "add" -> enter("add",body.optLong("amount"),0);
                        case "reset" -> enter("reset",TrialText.INITIAL-balance,0);
                        case "withdraw" -> place(body.optLong("amount"),body.optString("destination").equals("demo1") ? 0 : 1);
                        case "cancel" -> change(body.optLong("number"),"cancel");
                        default -> { panel.failure(422); return; }
                    }
                }
                loseNext = null;
                if (lose) panel.failure(0); else panel.receive(state());
            });
        }

        private String revision() { return String.format("%024x",entries.size()); }

        private JSONObject state() {
            long held = 0, paid = 0;
            List<JSONObject> open = new ArrayList<>(), closed = new ArrayList<>();
            for (int i=requests.size()-1; i>=0; i--) {
                JSONObject row = requests.get(i);
                int group = TrialText.group(row.optString("state"));
                if (group == 1) held += row.optLong("amount");
                if (group == 2) paid += row.optLong("amount");
                JSONArray events = new JSONArray();
                for (JSONObject entry : entries) if (entry.optLong("request_id") == row.optLong("id"))
                    events.put(object("id",entry.optLong("id"),"kind",entry.optString("kind"),"happened",entry.optLong("happened"),"balance",entry.optLong("balance_vnd")));
                set(row,"events",events);
                if (old) { row.remove("events"); set(row,"reference",JSONObject.NULL); }
                (group == 1 ? open : closed).add(row);
            }
            open.addAll(closed);
            JSONArray items = new JSONArray(), places = new JSONArray();
            for (int i=entries.size()-1; i>=Math.max(0,entries.size()-10); i--) items.put(entries.get(i));
            if (role == Role.TESTER) {
                places.put(object("key","demo1","bank","Vietcombank","number","TEST-0001","holder","NGUYEN VAN TEST"));
                places.put(object("key","demo2","bank","MB Bank","number","TEST-0002","holder","NGUYEN VAN TEST"));
            }
            return object("mode","TEST","account","TEST-01","account_scope","mau","can_manage",role == Role.ADMIN,"can_request",role == Role.TESTER,
                    "balance_vnd",balance,"revision",revision(),"held_vnd",held,"paid_vnd",paid,
                    "withdrawals",role == Role.VIEWER ? new JSONArray() : new JSONArray(open.subList(0,Math.min(open.size(),TrialText.LISTED))),"destinations",places,"items",items);
        }
    }
}
