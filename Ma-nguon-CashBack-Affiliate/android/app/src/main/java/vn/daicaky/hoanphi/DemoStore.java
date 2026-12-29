package vn.daicaky.hoanphi;

import java.net.URI;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Process-local fixtures only. No device storage, remote calls or payouts. */
final class DemoStore {
    static final String DEMO_LOGIN = "hoangky", DEMO_PASSWORD = "demo123";
    private static final Pattern URL = Pattern.compile("(?i)https?://[^\\s<>\"']+");
    private static final Pattern HOST = Pattern.compile(
            "(?i)(?:(?:www\\.|s\\.)?shopee\\.vn|shope\\.ee|(?:vn\\.)?shp\\.ee)(?::443)?");
    private static final Pattern EMAIL = Pattern.compile("[^\\s@]+@[^\\s@]+\\.[^\\s@]+");

    enum State {
        PENDING("Đang xử lý",1), PAID("Khách đã trả tiền",1),
        COMPLETE("Đơn mua đã hoàn thành",2), CANCELLED("Hủy / không hợp lệ",3);
        final String title;
        final int group;
        State(String title,int group) { this.title=title; this.group=group; }
    }

    static final class Link {
        final String title, created, url;
        final int bps;
        final Long price, estimate;
        Link(String title,String created,int bps,Long price,Long estimate) {
            this.title=title;
            this.created=created;
            this.bps=bps;
            this.price=price;
            this.estimate=estimate;
            url="https://example.invalid/demo/"+UUID.randomUUID();
        }
        String rate() { return (bps/100)+"% hoa hồng"; }
    }

    static final class Order {
        final String id;
        final Link link;
        final State state;
        final Long share;
        Order(String id,Link link,State state,Long net) {
            this.id=id;
            this.link=link;
            this.state=state;
            if(state==State.CANCELLED || net==null) share=null;
            else share=Math.multiplyExact(net,link.bps)/10000;
        }
    }

    static final class Summary {
        long total;
        int counted, waiting;
        Summary(List<Order> orders) {
            for(Order order:orders) {
                if(order.state==State.CANCELLED) continue;
                if(order.share==null) waiting++;
                else {
                    total=Math.addExact(total,order.share);
                    counted++;
                }
            }
        }
    }

    static final class Account {
        final String name, email, username;
        final List<Link> links=new ArrayList<>();
        final List<Order> orders=new ArrayList<>();
        private final String salt=UUID.randomUUID().toString();
        private final byte[] check;
        private Account(String name,String email,String username,String password) {
            this.name=name; this.email=email; this.username=username;
            check=demoCheck(password);
        }
        private byte[] demoCheck(String value) {
            try {
                return MessageDigest.getInstance("SHA-256")
                        .digest((salt+value).getBytes(StandardCharsets.UTF_8));
            } catch(NoSuchAlgorithmException e) { throw new AssertionError(e); }
        }
        Link preview(String text) {
            String url=extract(text);
            boolean sample=url.equals("https://shopee.vn/product/123/456");
            Link link=sample?new Link("Đèn ngủ mặt trăng","Vừa tạo",8000,175000L,8400L):
                    new Link("Sản phẩm Shopee · "+URI.create(url).getHost(),"Vừa tạo",8000,null,null);
            links.add(0,link);
            return link;
        }
    }

    private final List<Account> accounts=new ArrayList<>();
    final Account sample=new Account("Hoàng Kỳ","hoangky@example.com",DEMO_LOGIN,DEMO_PASSWORD);
    Account active;
    DemoStore() {
        accounts.add(sample);
        List<Link> links=sample.links;
        links.add(new Link("Tai nghe Bluetooth Mini","10:24 · 12/12",8000,249000L,12500L));
        links.add(new Link("Ly giữ nhiệt 500 ml","19:36 · 11/12",8000,159000L,6100L));
        links.add(new Link("Đồng hồ thể thao","08:15 · 10/12",7500,395000L,null));
        links.add(new Link("Túi đeo vai","15:40 · 09/12",7500,129000L,3200L));
        sample.orders.add(new Order("A103",links.get(0),State.PAID,15625L));
        sample.orders.add(new Order("A102",links.get(1),State.COMPLETE,7625L));
        sample.orders.add(new Order("A101",links.get(2),State.PENDING,null));
        sample.orders.add(new Order("A100",links.get(3),State.CANCELLED,4400L));
    }
    private Account find(String id) {
        for(Account account:accounts)
            if(account.email.equalsIgnoreCase(id)||account.username.equalsIgnoreCase(id)) return account;
        return null;
    }
    boolean login(String id,String password) {
        Account a=find(id.trim());
        active=a!=null&&MessageDigest.isEqual(a.check,a.demoCheck(password))?a:null;
        return active!=null;
    }
    static boolean emailValid(String email) { return EMAIL.matcher(email.trim()).matches(); }
    void register(String email,String user,String password,String repeat) {
        email=email.trim().toLowerCase(Locale.ROOT);
        user=user.trim();
        if(!emailValid(email)) throw new IllegalArgumentException("Email chưa hợp lệ.");
        if(!user.matches("[a-zA-Z0-9_]{5,24}"))
            throw new IllegalArgumentException("Tên cần 5–24 ký tự gồm chữ không dấu, số hoặc _.");
        if(password.length()<6) throw new IllegalArgumentException("Mật khẩu cần ít nhất 6 ký tự.");
        if(!password.equals(repeat)) throw new IllegalArgumentException("Mật khẩu nhập lại chưa khớp.");
        if(find(user)!=null||find(email)!=null)
            throw new IllegalArgumentException("Email hoặc tên đăng nhập đã được sử dụng.");
        active=new Account(user,email,user,password);
        accounts.add(active);
    }
    static String extract(String text) {
        Matcher m=URL.matcher(text);
        if(!m.find()) throw new IllegalArgumentException("Hãy nhập một link HTTPS của Shopee.");
        String link=m.group().replaceFirst("[.,;!?\\)\\]]+$","");
        if(m.find()) throw new IllegalArgumentException("Chỉ nhập một link mỗi lần.");
        try {
            URI u=URI.create(link);
            if("https".equalsIgnoreCase(u.getScheme()) && u.getHost()!=null
                    && HOST.matcher(u.getRawAuthority()).matches()
                    && u.getRawPath().length()>1) return link;
        } catch(IllegalArgumentException ignored) { }
        throw new IllegalArgumentException("Link không hợp lệ. Hãy chọn sản phẩm trên Shopee.");
    }
}
