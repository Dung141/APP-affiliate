package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;
import static vn.daicaky.hoanphi.Ui.*;

public class ThemeColorsTest {
    private static double channel(int byteValue) {
        double c = (byteValue & 255) / 255.0;
        return c <= .04045 ? c / 12.92 : Math.pow((c + .055) / 1.055, 2.4);
    }

    private static double luminance(int color) {
        return .2126 * channel(color >> 16) + .7152 * channel(color >> 8) + .0722 * channel(color);
    }

    @Test public void readablePairsAcrossThemes() {
        int[][] pairs = {{INK,WHITE},{SOFT,WHITE},{INK,PAPER},{SOFT,PAPER},{SOFT,LIGHT},
                {GREEN,MINT},{INK,LIGHT},{ERROR,ROSE},{ERROR,WHITE},{GOLD,CREAM},{MONEY,WHITE},{ON_LEAF,LEAF}};
        for (boolean dark : new boolean[]{false,true}) {
            ThemeColors colors = new ThemeColors(dark);
            for (int[] pair : pairs) {
                double a = luminance(colors.text(pair[0])), b = luminance(colors.surface(pair[1]));
                double ratio = (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
                assertTrue("contrast "+ratio+" in dark="+dark+" for "+Integer.toHexString(pair[0]),ratio>=4.5);
            }
        }
    }

    @Test public void everySharedToneIsReadable() {
        for (boolean dark : new boolean[]{false,true}) {
            ThemeColors colors = new ThemeColors(dark);
            for (Tone tone : Tone.values()) {
                // Amounts also appear directly on a card, not only on their own surface.
                int[] surfaces = tone == Tone.PRIMARY ? new int[]{tone.surface} : new int[]{tone.surface,WHITE};
                for (int surface : surfaces) {
                    double a = luminance(colors.text(tone.text)), b = luminance(colors.surface(surface));
                    assertTrue(tone+" dark="+dark,(Math.max(a,b)+.05)/(Math.min(a,b)+.05) >= 4.5);
                }
            }
        }
    }

    @Test public void greenHeaderAndItsTextStayTheSameAtNight() {
        for (boolean dark : new boolean[]{false,true}) {
            ThemeColors colors = new ThemeColors(dark);
            assertEquals(LEAF,colors.surface(LEAF));
            assertEquals(ON_LEAF,colors.text(ON_LEAF));
        }
        // Text drawn with GREEN turns pale at night, so it must not replace ON_LEAF on the green header.
        assertNotEquals(GREEN,ON_LEAF);
    }

    @Test public void buttonsAndCardsUseDifferentWhitesAtNight() {
        ThemeColors night = new ThemeColors(true);
        assertEquals(WHITE,night.text(WHITE));
        assertNotEquals(WHITE,night.surface(WHITE));
        assertEquals(0,night.surface(0));
        assertTrue(luminance(night.surface(PAPER)) < luminance(night.surface(WHITE)));
    }

    @Test public void preferencesCoverEveryNoticeType() {
        for (String kind : new String[]{"existing","new","restored","status","commission","approved","amount"}) {
            OrderNotice item = new OrderNotice(1,kind,"pending",733L,kind.equals("existing")?0:1,"122","");
            if (kind.equals("new") || kind.equals("existing")) assertEquals("orders",item.category());
            else if (kind.equals("status") || kind.equals("restored")) assertEquals("status",item.category());
            else assertEquals("money",item.category());
        }
    }
}
