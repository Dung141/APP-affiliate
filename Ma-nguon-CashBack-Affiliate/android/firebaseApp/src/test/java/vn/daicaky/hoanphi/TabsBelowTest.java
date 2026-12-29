package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public final class TabsBelowTest {
    @Test public void theNextPartOfAListStaysWhenItsTabComesBack() {
        TabsBelow below = new TabsBelow();
        below.asked(2);
        below.answered(true,2);
        assertFalse(below.collect());
    }

    @Test public void aFailureOrAnAnswerForAnotherTabLoadsAgainOnce() {
        TabsBelow below = new TabsBelow();
        below.asked(2);
        below.answered(false,2);
        assertTrue(below.collect());
        assertFalse(below.collect());
        // Trang chủ was still loading when the customer went to Đơn hàng and opened support there.
        below.asked(0);
        below.answered(true,2);
        assertTrue(below.collect());
    }

    @Test public void homeAndProfileShareTheirData() {
        TabsBelow below = new TabsBelow();
        below.asked(0);
        below.answered(true,3);
        assertFalse(below.collect());
        below.asked(3);
        below.answered(true,0);
        assertFalse(below.collect());
    }

    @Test public void aChangedBalanceIsNotForgottenByAnAnswerThatFits() {
        TabsBelow below = new TabsBelow();
        below.asked(0);
        below.changed();
        below.answered(true,0);
        assertTrue(below.collect());
    }
}
