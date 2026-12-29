package vn.daicaky.hoanphi;

import java.util.HashSet;
import java.util.Set;

// Only event keys are persisted. Never modify orders or withdrawal records.
final class InboxSelection {
    final Set<String> selected = new HashSet<>();
    final Set<String> dismissed = new HashSet<>();
    private final Set<String> undo = new HashSet<>();

    void load(Set<String> saved) {
        selected.clear();
        undo.clear();
        dismissed.clear();
        dismissed.addAll(saved);
    }

    void dismiss(Set<String> keys, Set<String> visible) {
        undo.clear();
        undo.addAll(keys);
        undo.retainAll(visible);
        undo.removeAll(dismissed);
        dismissed.addAll(undo);
        selected.clear();
    }

    /** A new visit starts without the offer to undo. */
    void settle() { undo.clear(); }

    boolean canUndo() { return !undo.isEmpty(); }

    void restore() {
        dismissed.removeAll(undo);
        undo.clear();
    }
}
