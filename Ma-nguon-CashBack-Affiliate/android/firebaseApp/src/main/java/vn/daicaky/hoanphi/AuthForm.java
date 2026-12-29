package vn.daicaky.hoanphi;

/** Local input checks and wording only. Firebase decides whether a user is authenticated. */
final class AuthForm {
    enum Page { LOGIN, REGISTER, RESET }
    /** Where a message belongs: below one field, above the main button or above the Google button. */
    enum Field { EMAIL, PASSWORD, REPEAT, FORM, GOOGLE }
    record Issue(Field field, String message) {}

    static Issue check(Page page, String email, String password, String confirmation) {
        String address = email.trim();
        if (address.isEmpty()) return new Issue(Field.EMAIL, "Hãy nhập email.");
        if (address.length() > 254 || !address.matches("[^\\s@]+@[^\\s@.]+(?:\\.[^\\s@.]+)+")) {
            return new Issue(Field.EMAIL, "Email chưa đúng. Ví dụ: ten@gmail.com");
        }
        if (page == Page.RESET) return null;
        if (password.isEmpty()) return new Issue(Field.PASSWORD, "Hãy nhập mật khẩu.");
        if (page == Page.REGISTER) {
            if (password.length() < 6) {
                return new Issue(Field.PASSWORD, "Mật khẩu cần ít nhất 6 ký tự.");
            }
            if (!password.equals(confirmation)) {
                return new Issue(Field.REPEAT, confirmation.isEmpty() ? "Hãy nhập lại mật khẩu." : "Mật khẩu nhập lại chưa khớp.");
            }
        }
        return null;
    }

    /** A reset must not tell strangers whether an address has an account. */
    static boolean resetAccepted(String code) { return code.isEmpty() || code.equals("ERROR_USER_NOT_FOUND"); }

    /** Words for a refused request, or null when the customer simply changed their mind. */
    static Issue failure(Page page, boolean google, String code) {
        Field place = google ? Field.GOOGLE : Field.FORM;
        return switch (code) {
            case "", "CANCELLED" -> null;
            case "NETWORK" -> new Issue(place, "Không kết nối được. Kiểm tra mạng rồi thử lại.");
            case "TOO_MANY" -> new Issue(place, "Bạn đã thử nhiều lần. Hãy đợi vài phút rồi thử lại.");
            case "GOOGLE_NONE" -> new Issue(place, "Máy này chưa có tài khoản Google. Hãy thêm trong Cài đặt của máy hoặc dùng email.");
            case "GOOGLE_OPEN" -> new Issue(place, "Chưa mở được Google. Kiểm tra mạng và Dịch vụ Google Play.");
            case "GOOGLE_UNREADABLE" -> new Issue(place, "Chưa đọc được tài khoản Google. Hãy chọn lại.");
            case "ERROR_INVALID_EMAIL" -> page == Page.LOGIN || google ? refused(google)
                    : new Issue(Field.EMAIL, "Email chưa đúng. Ví dụ: ten@gmail.com");
            case "ERROR_WRONG_PASSWORD", "ERROR_INVALID_CREDENTIAL", "ERROR_INVALID_LOGIN_CREDENTIALS",
                 "ERROR_USER_NOT_FOUND" -> page == Page.LOGIN || google ? refused(google) : unknown(page,place);
            case "ERROR_WEAK_PASSWORD", "ERROR_PASSWORD_DOES_NOT_MEET_REQUIREMENTS" ->
                    page == Page.RESET ? unknown(page,place) : new Issue(Field.PASSWORD, "Mật khẩu dễ đoán. Hãy dùng mật khẩu dài hơn.");
            case "ERROR_EMAIL_ALREADY_IN_USE" ->
                    new Issue(Field.EMAIL, "Email này đã có tài khoản. Hãy đăng nhập bằng mật khẩu hoặc Google.");
            case "ERROR_ACCOUNT_EXISTS_WITH_DIFFERENT_CREDENTIAL" ->
                    new Issue(place, "Email này đã đăng ký theo cách khác. Hãy đăng nhập bằng email và mật khẩu.");
            case "ERROR_USER_DISABLED" -> new Issue(place, "Tài khoản này đã bị khóa. Liên hệ quản trị viên CashBack Affiliate để được hỗ trợ.");
            case "ERROR_OPERATION_NOT_ALLOWED" -> new Issue(place, "Cách này đang tạm ngừng. Hãy thử cách khác.");
            default -> google ? unknown(Page.LOGIN,place) : unknown(page,place);
        };
    }

    private static Issue refused(boolean google) {
        return google ? new Issue(Field.GOOGLE, "Google chưa xác nhận được tài khoản. Hãy thử lại.")
                : new Issue(Field.PASSWORD, "Email hoặc mật khẩu chưa đúng.");
    }

    private static Issue unknown(Page page, Field place) {
        return new Issue(place, switch (page) {
            case LOGIN -> "Chưa đăng nhập được. Hãy thử lại sau.";
            case REGISTER -> "Chưa tạo được tài khoản. Hãy thử lại sau.";
            case RESET -> "Chưa gửi được thư. Hãy thử lại sau.";
        });
    }
}
