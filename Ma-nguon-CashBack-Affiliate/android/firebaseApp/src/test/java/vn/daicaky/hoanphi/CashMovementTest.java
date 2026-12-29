package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class CashMovementTest {
    @Test public void directionMaskAndOrdering() {
        CashMovement credit = new CashMovement(3,100,"credit",6896,"123",1,0,"");
        CashMovement debit = new CashMovement(4,100,"withdraw",-2000,"",0,1,"paid");
        assertTrue(credit.olderThan(debit));
        assertTrue(debit.value(false).startsWith("−"));
        assertTrue(credit.value(false).startsWith("+"));
        assertEquals(debit.value(true),credit.value(true));
        assertEquals("Rút tiền",debit.title());
    }

    @Test public void localFiltersUseSignedMovementsIncludingReversals() {
        CashMovement[] entries = {
            new CashMovement(5,100,"credit",2000,"123",1,0,""),
            new CashMovement(4,99,"withdraw",-2000,"",0,7,"cancelled"),
            new CashMovement(3,98,"refund",2000,"",0,7,"cancelled"),
            new CashMovement(2,97,"hold",-1000,"321",2,0,""),
            new CashMovement(1,96,"restore",1000,"321",2,0,"")
        };
        for (int i=0; i<entries.length; i++) {
            assertTrue(entries[i].matches("cash"));
            assertEquals(i%2 == 0, entries[i].matches("in"));
            assertEquals(i%2 != 0, entries[i].matches("out"));
            assertFalse(entries[i].matches("unknown"));
        }
    }

    @Test(expected = IllegalArgumentException.class)
    public void refundCannotDebit() {
        new CashMovement(5,100,"refund",-1000,"",0,1,"declined");
    }
}
