package vn.daicaky.hoanphi;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

/** Consecutive movements of one day. Rebuilt from all loaded rows, so paging never repeats a heading. */
record WalletDays(String day, int from, int to) {
    static List<WalletDays> split(List<CashMovement> rows, LocalDate today) {
        ArrayList<WalletDays> days = new ArrayList<>();
        int start = 0;
        for (int i=1; i<=rows.size(); i++) {
            String day = rows.get(start).day(today);
            if (i < rows.size() && day.equals(rows.get(i).day(today))) continue;
            days.add(new WalletDays(day,start,i));
            start = i;
        }
        return days;
    }
}
