package vn.daicaky.hoanphi;

import java.net.URI;
import java.util.Locale;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class ShopeeLink {
    private static final Pattern URL = Pattern.compile("https?://[^\\s\\p{Z}<>\"'“”‘’]+", Pattern.CASE_INSENSITIVE);
    private static final Pattern HOST = Pattern.compile("(?:www\\.|s\\.)?shopee\\.vn|shope\\.ee|(?:vn\\.)?shp\\.ee");

    static String extract(String text) {
        if (text.length() > 4096) throw new IllegalArgumentException("Nội dung quá dài. Hãy dán riêng link sản phẩm.");
        Matcher m = URL.matcher(text);
        if (!m.find()) throw new IllegalArgumentException("Hãy dán link Shopee bắt đầu bằng https://");
        String value = m.group().replaceFirst("[.,;!)\\]}…。！]+$", "");
        if (m.find() || URL.matcher(value.substring(5)).find())
            throw new IllegalArgumentException("Mỗi lần chỉ gửi một link Shopee.");
        try {
            URI uri = URI.create(value);
            if ("https".equalsIgnoreCase(uri.getScheme()) && uri.getHost() != null
                    && HOST.matcher(uri.getHost().toLowerCase(Locale.ROOT)).matches()
                    && uri.getUserInfo() == null && (uri.getPort() == -1 || uri.getPort() == 443)
                    && uri.getRawPath().length() > 1) return value;
        } catch (IllegalArgumentException ignored) {}
        throw new IllegalArgumentException("Link không hợp lệ. Hãy sao chép lại từ Shopee.");
    }

    // Keep rejected input editable. Never silently choose one of several links.
    static String editable(String text) {
        try { return extract(text); }
        catch (IllegalArgumentException invalid) { return text; }
    }

    static boolean validImage(String url) {
        return url != null && url.length() <= 220 && url.matches(
                "https://(?:cf\\.shopee\\.vn|down-vn\\.img\\.(?:susercontent\\.com|shopee\\.vn))"
                + "/file/[a-zA-Z0-9_-]{6,160}(?:\\.(?:jpg|jpeg|png|webp))?");
    }

    static boolean validResult(String url) {
        return url != null && url.matches("https://s\\.shopee\\.vn/[a-zA-Z0-9_-]{1,128}");
    }

    static String percent(int bps) {
        if (bps < 0 || bps > 10000) throw new IllegalArgumentException();
        return java.math.BigDecimal.valueOf(bps, 2).stripTrailingZeros().toPlainString().replace('.', ',') + "%";
    }

    static final class Draft {
        String text = "", submitted = "", key = "";
        String keyFor(String url) {
            if (!submitted.equals(url) || key.isEmpty()) {
                submitted = url;
                key = UUID.randomUUID().toString().replace("-", "");
            }
            return key;
        }
        void completed() {
            text = submitted = key = "";
        }
    }
}
