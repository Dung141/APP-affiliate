package vn.daicaky.hoanphi;

import org.junit.Test;
import java.util.HashSet;
import java.util.Locale;
import static org.junit.Assert.*;
import static vn.daicaky.hoanphi.ShopeeGuide.*;

public class ShopeeGuideTest {
    @Test public void exampleUsesLinkRateOnTenThousandDong() {
        Example sample = example(8000, 10000);
        assertEquals(8000, sample.share());
        assertEquals(160, sample.service());
        assertEquals(784, sample.withheld());
        assertEquals(7056, sample.total());
        assertEquals(6174, example(7000, 10000).total());
        assertEquals(0, example(0, 10000).total());
        assertEquals(8820, example(10000, 10000).total());
    }

    @Test public void exampleRoundsEachDeductionSeparately() {
        assertEquals(1, example(25, 10000).service());
        assertEquals(1, example(5, 10000).withheld());
        assertEquals(433, example(491, 10000).total());
        assertThrows(IllegalArgumentException.class, () -> example(-1, 10000));
        assertThrows(IllegalArgumentException.class, () -> example(10001, 10000));
    }

    @Test public void comparisonUsesReportedCommissionAndRoundsBeforeFees() {
        Example discount = example(8000, 7500);
        assertEquals(6000, discount.share());
        assertEquals(120, discount.service());
        assertEquals(588, discount.withheld());
        assertEquals(5292, discount.total());
        assertEquals(563, example(8025, 701).share());
        assertEquals(497, example(8025, 701).total());
        assertEquals(0, example(8025, 0).total());
        assertThrows(IllegalArgumentException.class, () -> example(8000, -1));
    }

    @Test public void mistakesHaveScenariosAndActionableAdvice() {
        assertEquals(16, mistakeCount());
        for (Entry[] list : new Entry[][] {BEFORE, DURING, AFTER}) {
            for (Entry e : list) {
                assertFalse(e.situation().isBlank());
                assertFalse(e.action().isBlank());
            }
        }
    }

    @Test public void questionsHaveDistinctTitlesAndShopeeOnlyAnswers() {
        assertEquals(20, faqCount());
        HashSet<String> titles = new HashSet<>();
        for (Entry[] list : new Entry[][] {BEFORE, DURING, AFTER}) checkEntries(list, titles);
        for (Topic topic : FAQ) {
            assertFalse(topic.label().isBlank());
            checkEntries(topic.entries(), titles);
        }
    }

    /** Buttons and places that no longer exist, or have another name now. */
    @Test public void theGuidesNameWhatIsOnTheScreen() throws java.io.IOException {
        java.nio.file.Path root = java.nio.file.Path.of("src/main/java/vn/daicaky/hoanphi");
        for (String file : new String[]{"ShopeeGuide.java","CashbackGuide.java","SupportCenter.java","SupportText.java"}) {
            String text = new String(java.nio.file.Files.readAllBytes(root.resolve(file)),java.nio.charset.StandardCharsets.UTF_8);
            for (String gone : new String[]{"Tìm tiếp ở trang sau","Hồ sơ → Telegram","dòng Giảm","Gửi yêu cầu rút tiền","link hoàn phí",
                    "chạm Chép","nhóm Đã hủy","nhóm Hoàn thành"})
                assertFalse(file+": "+gone,text.contains(gone));
        }
    }

    private void checkEntries(Entry[] entries, HashSet<String> titles) {
        for (Entry e : entries) {
            assertTrue(titles.add(e.title()));
            assertFalse(e.title().trim().isEmpty());
            assertFalse(e.detail().trim().isEmpty());
            String text = e.toString().toLowerCase(Locale.ROOT);
            assertFalse(text.contains("tiktok") || text.contains("lazada") || text.contains("shopeefood"));
        }
    }
}
