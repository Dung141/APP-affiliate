package vn.daicaky.hoanphi;

import java.util.Set;
import static org.junit.Assert.*;
import org.junit.Test;

public class InboxSelectionTest {
    @Test public void undoPreservesOldDismissalsAndFilteredEvents() {
        InboxSelection box = new InboxSelection();
        box.load(Set.of("1"));
        box.selected.addAll(Set.of("1","2","trial-2","payout-2"));
        box.dismiss(box.selected, Set.of("1","2","payout-2"));
        assertEquals(Set.of("1","2","payout-2"),box.dismissed);
        assertTrue(box.selected.isEmpty());
        box.restore();
        assertEquals(Set.of("1"),box.dismissed);
        assertFalse(box.canUndo());
    }

    @Test public void changeAccountResetsUndoAndSelection() {
        InboxSelection box = new InboxSelection();
        box.dismiss(Set.of("3"),Set.of("3"));
        box.selected.add("4");
        box.load(Set.of("5"));
        box.restore();
        assertEquals(Set.of("5"),box.dismissed);
        assertTrue(box.selected.isEmpty());
    }

    @Test public void aNewVisitNoLongerOffersToUndo() {
        InboxSelection box = new InboxSelection();
        box.dismiss(Set.of("3"),Set.of("3"));
        assertTrue(box.canUndo());
        box.settle();
        assertFalse(box.canUndo());
        assertEquals(Set.of("3"),box.dismissed);
    }
}
