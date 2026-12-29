package vn.daicaky.hoanphi;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.junit.Test;
import static org.junit.Assert.*;

public class ServerTextTest {
    /** Screens that only exist in the USB test build: certificate setup and the USB notification service. */
    private static final Pattern TECHNICAL = Pattern.compile(
            "\"[^\"]*(run-pair|\\bUSB\\b|\\bAPI\\b|Firebase|máy tính|phiên bản máy chủ)[^\"]*\"");

    @Test public void customersNeverSeeSetupInstructions() throws IOException {
        Path root = Path.of("src/main/java/vn/daicaky/hoanphi");
        assertTrue(Files.isDirectory(root));
        StringBuilder found = new StringBuilder();
        try (Stream<Path> files = Files.walk(root)) {
            for (Path file : (Iterable<Path>) files.filter(f -> f.toString().endsWith(".java"))::iterator) {
                List<String> lines = Files.readAllLines(file);
                for (int i=0; i<lines.size(); i++) {
                    String line = lines.get(i);
                    if (!TECHNICAL.matcher(line).find() || allowed(file.getFileName().toString(),line)) continue;
                    found.append(file.getFileName()).append(':').append(i+1).append(' ').append(line.trim()).append('\n');
                }
            }
        }
        assertEquals("",found.toString());
    }

    private static boolean allowed(String file, String line) {
        return file.equals("ProfilePanel.java") && line.contains("BuildConfig.DEBUG ?");
    }

    @Test public void anOrderThatDidNotOpenSaysWhereToTryAgain() {
        assertEquals("Kiểm tra kết nối rồi bấm lại vào đơn.",ServerText.order(0,"đơn"));
        assertEquals("Chưa mở được đơn hàng. Kiểm tra kết nối rồi thử lại.",ServerText.order(503,""));
        assertTrue(ServerText.order(410,"").startsWith("Đơn này không còn trong báo cáo"));
        assertFalse(ServerText.order(410,"").contains("đã được gỡ"));
    }

    @Test public void theSameFailureReadsTheSameEverywhere() {
        for (int status : new int[]{0,401,404,429,502,503}) assertEquals(ServerText.failure(status),SupportText.error(status));
        assertEquals(ServerText.SESSION,PayoutCase.failure(401));
        assertEquals(ServerText.BUSY,ServerText.failure(504));
        assertEquals(ServerText.OFFLINE,ServerText.failure(0));
        assertEquals(ServerText.OFFLINE,ServerText.failure(500));
        // The reader has to find the way back in, so the message names the steps.
        assertTrue(ServerText.SESSION.contains("đăng xuất rồi đăng nhập lại"));
    }

    /** Wordings that were replaced by a shared one. A page that brings one back would differ from the rest again. */
    @Test public void pagesDoNotBringTheirOwnWordingBack() throws IOException {
        Pattern own = Pattern.compile("Vui lòng|Phiên đăng nhập|Phiên chưa|Đồng bộ gặp lỗi|Khách đã trả|yêu cầu rút tiền|link hoàn phí");
        StringBuilder found = new StringBuilder();
        try (Stream<Path> files = Files.walk(Path.of("src/main/java/vn/daicaky/hoanphi"))) {
            for (Path file : (Iterable<Path>) files.filter(f -> f.toString().endsWith(".java"))::iterator)
                for (String line : Files.readAllLines(file))
                    if (line.contains("\"") && own.matcher(line).find()) found.append(file.getFileName()).append(' ').append(line.trim()).append('\n');
        }
        assertEquals("",found.toString());
    }

    /** Android cuts a bubble after two short lines, about 48 letters on the POCO. */
    @Test public void bubblesAreShortEnoughToBeRead() throws IOException {
        Pattern bubble = Pattern.compile("toast\\(\"([^\"]*)\"\\)");
        int seen = 0;
        for (String file : new String[]{"LinkHome.java","UsbPush.java"})
            for (String line : Files.readAllLines(Path.of("src/main/java/vn/daicaky/hoanphi",file))) {
                java.util.regex.Matcher found = bubble.matcher(line);
                while (found.find()) { seen++; assertTrue(found.group(1),found.group(1).length() <= 48); }
            }
        assertTrue(seen > 5);
    }

    @Test public void messagesSayWhatToDo() {
        assertTrue(ServerText.OFFLINE.contains("thử lại"));
        assertTrue(ServerText.UPDATING.contains("thử lại"));
        assertEquals(ServerText.OFFLINE,SupportText.error(0));
        assertEquals(ServerText.UPDATING,SupportText.error(404));
    }
}
