package vn.daicaky.hoanphi;

/** Reading material and examples only. No order, balance or payout is created here. */
final class ShopeeGuide {
    record Entry(String title, String detail, String situation, String action) {
        Entry(String title, String detail) { this(title, detail, "", ""); }
    }

    static final Entry[] BEFORE = {
        new Entry("Chép nhầm link shop hoặc trang tìm kiếm",
                "Trang có nhiều sản phẩm không cho app biết chính xác món bạn đã chọn. Tên và hoa hồng có thể bị thiếu.",
                "Bạn tìm “bình giữ nhiệt”, chép link của cả trang kết quả rồi chọn một chiếc bình trong danh sách.",
                "Mở trang có tên, giá và phân loại của chiếc bình. Chọn Chia sẻ → Sao chép liên kết. Dán riêng link đó rồi đối chiếu tên shop."),
        new Entry("Dùng link do người khác tạo",
                "Mỗi link hoàn tiền được gắn với tài khoản tạo link. Người thanh toán trên Shopee có thể khác người được ghi nhận trong app.",
                "Bạn nhận link rút gọn của bạn bè, mở thẳng rồi đặt hàng. Trong Link đã tạo của bạn không có lần tạo tương ứng.",
                "Lấy link sản phẩm từ Shopee, kiểm tra tài khoản ở Hồ sơ và tự tạo link trong app hoặc bot Telegram đã liên kết. Làm việc này trước khi mua."),
        new Entry("Hiểu nhầm số 0 và dòng chưa có ước tính",
                "Số 0 là giá trị được báo ở lần tra cứu đó. Khi thiếu giá hoặc thiếu hoa hồng đáng tin cậy, app chưa thể đưa ra con số.",
                "Shop A có giá bán nhưng hoa hồng bằng 0. Món tương tự ở shop B lại hiện Chưa có ước tính.",
                "Kiểm tra đúng sản phẩm và thời điểm cập nhật. Đừng lấy tỷ lệ hoàn nhân với giá bán để tự suy ra số tiền. Chỉ quyết định mua nếu giá cuối cùng phù hợp."),
        new Entry("Dùng mã ưu đãi dành riêng cho một kênh",
                "Mã có thể yêu cầu mở trang chiến dịch hoặc mua qua một kênh cụ thể. Điều kiện giảm giá và điều kiện hoa hồng có thể khác nhau.",
                "Bạn mở sản phẩm từ app rồi chuyển sang link của người giới thiệu khác để lấy mã độc quyền.",
                "Đọc điều kiện mã và xem số tiền phải trả trước khi xác nhận. Nếu quay lại mua qua app, mở đúng link sản phẩm. Đừng đặt rồi hủy để thử mã."),
        new Entry("Dựa vào lần xem từ Live hoặc Video",
                "Nguồn giới thiệu có thể thay đổi khi bạn đi qua nhiều đường dẫn. Việc xóa sản phẩm khỏi giỏ không cho biết lượt mua sẽ được ghi nhận cho ai.",
                "Bạn thêm áo từ Shopee Live, sau đó chỉ dán link áo vào app rồi thanh toán từ giỏ cũ.",
                "Khi sẵn sàng mua, bấm Mở Shopee trên thẻ link vừa tạo. So lại shop và mẫu áo. Tránh chuyển sang giỏ sản phẩm trong Live hoặc Video giữa chừng.")
    };

    static final Entry[] DURING = {
        new Entry("Dán link xong nhưng tự tìm lại sản phẩm",
                "Tạo link chỉ lưu một lần tra cứu. Mở đúng link là bước đưa bạn sang Shopee qua đường dẫn đã gắn với tài khoản.",
                "Thấy hoa hồng ước tính, bạn thoát app, gõ tên món trên Shopee rồi đặt từ kết quả tìm kiếm.",
                "Vào Link đã tạo, chọn đúng sản phẩm và bấm Mở Shopee. Nếu dùng Telegram, bấm nút trong tin nhắn bot vừa trả về."),
        new Entry("Bấm thêm link khác trước khi đặt",
                "Quảng cáo, banner hoặc đường dẫn trong nhóm chat có thể dẫn đến một nguồn giới thiệu khác, kể cả khi trang đích giống hệt nhau.",
                "Bạn mở link từ app, quay lại nhóm chat để xem ảnh rồi bấm vào một link cùng sản phẩm.",
                "So sánh giá trước. Khi đã chọn xong, quay lại đúng link của bạn, mở sản phẩm và hoàn tất việc đặt hàng từ đó."),
        new Entry("Mở link rồi để trong giỏ quá lâu",
                "Thời gian ghi nhận có giới hạn. Giá, ưu đãi và hoa hồng sản phẩm cũng có thể thay đổi trong khi bạn chờ.",
                "Bạn mở link đầu tuần, để món trong giỏ và chờ đến đợt giảm giá tuần sau mới mua.",
                "Lúc mua, mở lại link từ lịch sử hoặc tạo link mới để xem ước tính mới. Kiểm tra giá và phân loại trước khi thanh toán."),
        new Entry("Mở một loạt link rồi thanh toán nhiều lần",
                "Số lượt bấm không tương ứng với số đơn sẽ được ghi nhận. Mỗi lần thanh toán có thể có một mã và một kết quả riêng.",
                "Bạn mở liên tiếp ba link, sau đó đặt đơn thứ nhất buổi sáng và đơn thứ hai buổi tối từ giỏ hàng.",
                "Trước mỗi lần thanh toán riêng, quay lại mở link của món sắp mua. Lưu mã của từng giao dịch để tra đúng đơn."),
        new Entry("Cộng hết hoa hồng các món trong giỏ",
                "Một lần thanh toán có thể có nhiều shop. Báo cáo có thể chỉ gửi tổng theo mã thanh toán và không tách số tiền của từng món.",
                "Bạn mua áo và giày cùng lúc. App chỉ có một dòng ghi nhận nên bạn nghĩ còn thiếu một đơn.",
                "Đối chiếu giờ đặt và mã thanh toán trước. Xem tổng hoa hồng trong chi tiết đơn. Nếu số liệu không khớp, gửi một yêu cầu cho giao dịch đó."),
        new Entry("Đổi shop, kích cỡ hoặc bộ sản phẩm",
                "Ước tính gắn với sản phẩm vừa tra. Đổi shop hoặc đổi sang một gói bán khác có thể làm thay đổi giá và mức hoa hồng.",
                "Thẻ link là chai 500 ml. Trên Shopee bạn chọn bộ hai chai từ một shop khác vì giá rẻ hơn.",
                "Mở trang của bộ sản phẩm thực sự muốn mua và lấy link của trang đó. So lại tên shop, phân loại, số lượng và số tiền cuối cùng."),
        new Entry("Thanh toán gián đoạn rồi đặt thêm đơn",
                "Xác nhận thanh toán và ghi nhận hoa hồng là hai bước khác nhau. Đổi hình thức thanh toán không bảo đảm có hoa hồng.",
                "Bạn vừa thanh toán qua ngân hàng, quay lại thấy app chưa có đơn nên định đặt thêm một đơn trả tiền khi nhận hàng.",
                "Trước tiên mở Shopee → Tôi → Đơn mua để xem giao dịch có tồn tại và còn chờ thanh toán không. Kiểm tra đơn cũ trước khi quyết định đặt lại.")
    };

    static final Entry[] AFTER = {
        new Entry("Hủy rồi đặt lại từ đơn cũ",
                "Đơn bị hủy không được tính hoàn. Nếu mua lại, giao dịch mới có mã khác và cần được kiểm tra riêng.",
                "Shop báo hết màu xanh nên hủy đơn. Bạn đặt lại màu đen và vẫn tra cứu bằng mã của đơn xanh.",
                "Nếu còn muốn mua, mở lại sản phẩm qua link của bạn trước khi đặt. Giữ mã đơn mới và xem đơn cũ trong mục Đã hủy."),
        new Entry("Trả một phần hàng nhưng vẫn tính đủ tiền hoàn",
                "Khi báo cáo thay đổi sau trả hàng, số tiền dự kiến có thể giảm. App chỉ điều chỉnh theo dữ liệu nhận được.",
                "Bạn giữ một món, trả món còn lại và thấy tiền hoàn dự kiến giảm dù đơn mua từng hiện Hoàn thành.",
                "Chạm vào đơn rồi mở Lịch sử thay đổi số tiền. So với món đã trả và thời điểm cập nhật. Nếu còn chênh lệch, báo vấn đề từ đơn đó."),
        new Entry("Tìm đơn quá sớm hoặc lọc sai trạng thái",
                "Giờ đặt hàng có thể sớm hơn giờ hệ thống nhận báo cáo. Tìm theo tên chỉ rà các đơn đã tải trong mục đang chọn.",
                "Đặt hàng tối qua, sáng nay bạn đang xem mục Hoàn thành và không thấy đơn mới.",
                "Chọn Đơn hàng → Tất cả, xóa từ khóa và bấm Tải lại. Kiểm tra lần đồng bộ. Nếu thấy nút Tìm tiếp, bấm để tìm trong các đơn cũ hơn."),
        new Entry("Nhập nhầm mã khi tìm đơn thất lạc",
                "Mã vận đơn dùng để giao hàng. Mã đơn Shopee và mã thanh toán dùng để đối chiếu giao dịch. Báo cáo đôi khi chỉ có mã thanh toán.",
                "Bạn chép mã trên bưu kiện hoặc chỉ nhập vài số cuối vào ô Tra cứu đơn nên không có kết quả.",
                "Vào Shopee → Tôi → Đơn mua, mở chi tiết và chép mã đơn đầy đủ. Nếu đã chờ 48 giờ và báo cáo đã cập nhật, gửi yêu cầu kèm giờ đặt và tên món.")
    };

    static int mistakeCount() { return BEFORE.length + DURING.length + AFTER.length; }

    record Topic(String label, Entry... entries) {}
    static final Topic[] FAQ = {
        new Topic("Tạo và mở link",
            new Entry("Tạo link có tự đặt đơn hoặc làm tăng giá không?",
                    "Thao tác này chỉ tạo đường dẫn và lưu thông tin sản phẩm. Bạn vẫn chọn phân loại, mã giảm giá và xác nhận mua trên Shopee. Trước khi đặt, hãy kiểm tra tổng tiền trên màn hình thanh toán."),
            new Entry("Cùng một món, vì sao mỗi lần dán ra link khác?",
                    "Mỗi lần tạo có thể sinh một đường dẫn riêng. Trong Link đã tạo, bấm Xem lịch sử để so thời điểm và tỷ lệ. Nút Mở Shopee ở thẻ chính dùng lần mới nhất. Muốn dùng link cũ, chạm vào lần tạo đó rồi bấm Mở Shopee."),
            new Entry("Bấm Mở Shopee nhưng chỉ thấy trang chủ thì sao?",
                    "Kiểm tra kết nối và tài khoản Shopee. Trở về Link đã tạo rồi thử mở đúng món. Nếu vẫn sai, lấy lại link từ trang sản phẩm còn bán. Đừng tự tìm một món khác rồi mặc định rằng lượt mua đã được gắn với link cũ."),
            new Entry("Có cần xóa sản phẩm đã có trong giỏ?",
                    "Bạn không cần xóa cả giỏ. Hãy mở lại đúng link khi chuẩn bị mua, kiểm tra shop và phân loại rồi chọn món cần đặt. Xóa và thêm lại một món không bảo đảm có hoa hồng."),
            new Entry("Tạo bằng Telegram thì xem ở đâu trong app?",
                    "Mở Hồ sơ, xem dòng Telegram để kiểm tra liên kết. Nếu cùng tài khoản, vào Link đã tạo để xem lịch sử chung. Trên bot, dùng /history để xem các link gần đây và /orders để xem đơn.")),
        new Topic("Mua hàng trên Shopee",
            new Entry("Có thể gom nhiều món vào một lần thanh toán?",
                    "Có thể chọn các món cần mua cùng lúc. Một lần thanh toán có thể sinh nhiều mã đơn theo shop. Hãy đối chiếu mã và giờ đặt với báo cáo. Đừng cộng các ước tính trên thẻ link để dự đoán tổng tiền hoàn."),
            new Entry("Mua qua Shopee Live hoặc Video có khác không?",
                    "Sản phẩm gắn trong Live hoặc Video có thể dẫn qua kênh giới thiệu khác. Nếu muốn theo dõi qua app, xem và so sánh xong rồi mở link của bạn ngay trước khi đặt. Nếu đã mua, hãy chờ báo cáo thay vì hủy đơn để thử lại."),
            new Entry("Dùng voucher, xu hoặc miễn phí vận chuyển thì sao?",
                    "Xem điều kiện của từng ưu đãi. Giảm giá trên hàng hóa có thể thay đổi phần giá trị dùng tính hoa hồng. Giảm phí vận chuyển và giảm giá món hàng là hai khoản khác nhau. App dùng số hoa hồng trong báo cáo, không tự lấy tổng bạn trả để tính lại."),
            new Entry("Trả trước hay thanh toán khi nhận hàng?",
                    "Chọn phương thức phù hợp mà Shopee hỗ trợ cho đơn đó. App không dùng phương thức thanh toán để quyết định tiền hoàn. Khi trả trước, hãy kiểm tra trạng thái thanh toán trên Shopee nếu bạn rời ứng dụng để xác nhận."),
            new Entry("Có phải cứ mở link trong 7 ngày là được hoàn?",
                    "Mốc 7 ngày trong hướng dẫn liên kết của Shopee tính từ lượt nhấp đến lúc đặt thành công. Đơn còn phải đủ điều kiện và được ghi nhận đúng nguồn. Nếu mua sau, hãy mở lại link khi sẵn sàng đặt.")),
        new Topic("Hoa hồng và tiền hoàn",
            new Entry("Vì sao số tiền khi dán link lớn hơn trong đơn?",
                    "Thẻ link hiển thị toàn bộ hoa hồng ước tính cho một sản phẩm. Khi có đơn, app dùng hoa hồng sau phí trung gian của giao dịch, nhân tỷ lệ đã lưu cho link, rồi trừ các khoản phí. Mở chi tiết đơn để xem từng dòng."),
            new Entry("Tỷ lệ hoàn thay đổi thì link cũ tính thế nào?",
                    "Tỷ lệ trong Hồ sơ dành cho link tạo mới. Đơn mua qua link cũ vẫn dùng tỷ lệ đã lưu cho link đó. Mở lịch sử của sản phẩm để xem bạn đã dùng lần tạo nào."),
            new Entry("Hoa hồng Shopee và Xtra khác nhau thế nào?",
                    "Shopee có thể trả một phần hoa hồng và shop có thể tài trợ thêm phần Xtra. Không phải sản phẩm nào cũng có cả hai. Khi có số liệu chi tiết, app tách thành hai dòng. Nếu chỉ có tổng, đừng cộng Xtra một lần nữa."),
            new Entry("Đơn giá cao có luôn được hoàn nhiều hơn?",
                    "Mức hoa hồng còn tùy sản phẩm, shop, thời điểm mua, điều kiện chương trình và giới hạn áp dụng. Món giá cao có thể có hoa hồng thấp. So sánh ước tính cho đúng món rồi kiểm tra giá cuối cùng trước khi mua."),
            new Entry("Chờ số liệu, 0 đ và Đã hủy khác nhau thế nào?",
                    "Chờ số liệu nghĩa là chưa có đủ dữ liệu để tính. Giá trị 0 nghĩa là kết quả hiện tại bằng không, chẳng hạn khi tỷ lệ của link là 0%. Đơn đã hủy không được cộng vào tổng tiền hoàn.")),
        new Topic("Theo dõi và nhận tiền",
            new Entry("Bao lâu sau khi mua mới thấy đơn?",
                    "Mốc tham khảo là 24–48 giờ sau khi đặt. Nếu lần đồng bộ gần nhất còn trước giờ mua, hãy chờ báo cáo mới. Sau đó chọn Tất cả rồi tải lại hoặc dùng Tìm đơn thất lạc."),
            new Entry("Đã giao hàng, sao tiền vẫn chờ duyệt?",
                    "Giao thành công là mốc của đơn mua. Việc duyệt hoa hồng phụ thuộc báo cáo tiếp theo. Mốc 7–15 ngày sau khi nhận hàng chỉ để tham khảo. App không tự chuyển sang Đã duyệt khi hết thời gian này."),
            new Entry("Tìm theo mã đơn Shopee không ra, phải làm gì?",
                    "Kiểm tra lại mã đầy đủ, tránh dùng mã vận đơn. Báo cáo có thể chỉ cung cấp mã thanh toán. Vào Tìm đơn thất lạc, bấm Tra cứu đơn rồi chọn Gửi yêu cầu kiểm tra. Xem phản hồi trong Hồ sơ → Trung tâm hỗ trợ."),
            new Entry("Vì sao tổng trong Ví giảm dù tôi chưa rút?",
                    "Báo cáo có thể vừa điều chỉnh tiền hoa hồng hoặc ghi nhận đơn đã hủy. Mở Đơn hàng, chạm vào đơn rồi chọn Lịch sử thay đổi số tiền để xem từng lần cập nhật."),
            new Entry("Đã duyệt có nghĩa là tiền về ngân hàng chưa?",
                    "Chưa. Đã duyệt là trạng thái hoa hồng. Tiền vào ví rồi bạn mới rút được. Xem các lần rút ở Ví → Lệnh rút."))
    };

    static int faqCount() {
        int n = 0;
        for (Topic topic : FAQ) n += topic.entries().length;
        return n;
    }

    record Example(long share, long service, long withheld) {
        long total() { return share - service - withheld; }
    }

    // Illustrations use whole VND. Match the order calculation's half-up rounding at each step.
    static Example example(int bps, long net) {
        if (bps < 0 || bps > 10000 || net < 0 || net > 1_000_000_000_000L) throw new IllegalArgumentException();
        long share = (net * bps + 5000) / 10000;
        long service = (share * 2 + 50) / 100;
        long withheld = ((share - service) * 10 + 50) / 100;
        return new Example(share, service, withheld);
    }
}
