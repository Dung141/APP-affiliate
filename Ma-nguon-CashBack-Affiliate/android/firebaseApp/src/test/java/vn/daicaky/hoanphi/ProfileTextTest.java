package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class ProfileTextTest {
    @Test public void concealEmailByDefault() {
        assertEquals("k••••@example.com", ProfileText.maskedEmail("ky@example.com"));
        assertEquals("••••@example.com", ProfileText.maskedEmail("k@example.com"));
        assertEquals("••••", ProfileText.maskedEmail("invalid"));
        assertEquals("Chưa có email", ProfileText.maskedEmail(null));
        assertEquals("Tài khoản của tôi", ProfileText.name("ky@example.com"));
        assertEquals("Kỳ", ProfileText.name("  Kỳ  "));
    }

    @Test public void neverShowMoreThanSuffix() {
        assertEquals("ID •••• 0123", ProfileText.telegram("0123"));
        assertEquals("ID đã ẩn", ProfileText.telegram("123456789"));
        assertEquals("ID đã ẩn", ProfileText.telegram(null));
    }

    @Test public void rateDistinguishesMissingZeroAndFractional() {
        assertEquals("Đang tải…", ProfileText.rate(-1, true));
        assertEquals("Chưa có tỷ lệ", ProfileText.rate(-1, false));
        assertEquals("0% hoa hồng", ProfileText.rate(0, false));
        assertEquals("90,25% hoa hồng", ProfileText.rate(9025, false));
    }

    /** The same figures as order_fees.calculate on the server, so the example ends in what an order really pays. */
    @Test public void exampleFollowsTheServerToTheLastDong() {
        assertEquals(new ProfileText.Split(10_000,8_000,160,784),ProfileText.split(10_000,8000));
        assertEquals(7_056,ProfileText.split(10_000,8000).refund());
        assertEquals(new ProfileText.Split(10_000,9_025,181,884),ProfileText.split(10_000,9025));
        assertEquals(8_820,ProfileText.split(10_000,10000).refund());
        assertEquals(0,ProfileText.split(10_000,0).refund());
        for (int bps=0; bps<=10_000; bps++) {
            ProfileText.Split sum = ProfileText.split(10_000,bps);
            assertTrue(sum.refund() >= 0 && sum.refund() <= sum.share());
        }
    }

    @Test public void nameProblemsAreNamedOneByOne() {
        assertEquals("",ProfileText.aliasProblem("Hoàng Kỳ"));
        assertEquals("",ProfileText.aliasProblem(""));
        assertEquals("",ProfileText.aliasProblem("a".repeat(36)));
        assertTrue(ProfileText.aliasProblem("an@example.test").contains("@"));
        assertTrue(ProfileText.aliasProblem("a".repeat(41)).contains("41"));
        assertFalse(ProfileText.aliasProblem("Tên\nẩn").isEmpty());
    }

    @Test public void keepingTheAccountNameKeepsNothingOnThePhone() {
        assertNull(ProfileText.alias("","An"));
        assertNull(ProfileText.alias("An"," An "));
        assertEquals("Bình",ProfileText.alias("Bình","An"));
        assertEquals("Bình",ProfileText.alias("Bình",null));
        assertEquals("",ProfileText.known("an@example.test"));
        assertEquals("",ProfileText.known(null));
    }

    @Test public void versionLeavesOutTheNameOfTheBuild() {
        assertEquals("0.45.0",ProfileText.version("0.45.0-profile"));
        assertEquals("1.2.3",ProfileText.version("1.2.3"));
    }
}
