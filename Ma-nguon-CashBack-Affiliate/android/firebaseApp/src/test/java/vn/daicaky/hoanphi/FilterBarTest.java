package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class FilterBarTest {
    @Test public void everyFilterStaysOnScreen() {
        float[] widths = {56,90,92,64};
        assertEquals(4,FilterBar.columns(widths,302));
        assertEquals(2,FilterBar.columns(widths,301));
        assertEquals(2,FilterBar.columns(widths,184));
        assertEquals(1,FilterBar.columns(widths,183));
    }
}
