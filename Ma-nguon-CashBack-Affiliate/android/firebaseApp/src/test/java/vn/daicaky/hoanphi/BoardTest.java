package vn.daicaky.hoanphi;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class BoardTest {
    private static final long FIFTH = 1799082000L; // 05/01/2027 00:00 in Vietnam

    private static Board.Row row(int place, long amount, long prize, int bps, boolean me) {
        return new Board.Row(place,"Mèo Cam 27",amount,2,prize,bps,me);
    }

    private static Board board(String period, long closed, List<Board.Row> rows, Board.Row me, long gap) {
        Board.Mine mine = me == null ? new Board.Mine(0,0,null,null,null,List.of())
                : new Board.Mine(me.amount(),me.orders(),null,null,null,List.of());
        return new Board(period,"2026-12",closed,FIFTH,rows,me,gap,false,mine);
    }

    @Test public void hintsAndFooterFollowTheMonth() {
        Board.Row first = row(1,58100,5810,1000,true), fourth = row(4,900,0,0,true);
        Board open = board("current",0,List.of(first),first,0);
        assertEquals("Thưởng 10% tạm tính " + OrderText.amount(5810L,false),open.hint(false));
        assertFalse(open.hint(true).contains("5.810"));
        assertEquals("Thưởng là tạm tính. Chốt cuối tháng, cộng vào ví từ ngày 5/1.",open.footer());
        assertTrue(board("previous",0,List.of(first),first,0).footer().contains("đang được đối soát"));
        Board closed = board("previous",FIFTH+3600,List.of(first),first,0);
        assertEquals("Đã cộng thưởng 10% vào ví ngày 5/1",closed.hint(false));
        assertEquals("Tháng 12 đã chốt. Thưởng đã cộng vào ví ngày 5/1.",closed.footer());
        assertEquals("Kém top 3 " + OrderText.amount(2000L,false),board("current",0,List.of(first),fourth,2000).hint(false));
    }

    @Test public void cappedPrizeDoesNotPromiseThePercentage() {
        assertEquals("Thưởng",row(1,88200,2000,1000,false).prizeLabel());
        assertEquals("Thưởng 7%",row(2,10584,741,700,false).prizeLabel());
    }

    @Test public void summaryMasksMoneyButKeepsTheRank() {
        Board.Row me = row(1,58100,5810,1000,true);
        String hidden = board("current",0,List.of(me),me,0).summary(true);
        assertFalse(hidden.contains("58.100"));
        assertTrue(hidden.endsWith("2 đơn · Hạng\u00a01"));
        assertEquals("Chưa có đơn nào vào ví",board("current",0,List.of(me),null,0).summary(false));
    }

    @Test public void rankSpeaksToTheCustomer() {
        Board.Row me = row(1,58100,5810,1000,true);
        assertEquals("Bạn đang hạng\u00a01",board("current",0,List.of(me),me,0).rank());
        assertEquals("Bạn xếp hạng\u00a01",board("previous",0,List.of(me),me,0).rank());
        assertEquals("Bạn xếp hạng\u00a01",board("previous",FIFTH+3600,List.of(me),me,0).rank());
    }

    @Test public void savingNeedsEveryPrice() {
        assertEquals("4,0%",new Board.Mine(46500,5,0L,1162500L,null,List.of()).saving());
        assertNull(new Board.Mine(46500,5,0L,null,null,List.of()).saving());
    }

    @Test public void rejectsImpossibleBoards() {
        Board.Row a = row(1,500,50,1000,false), b = row(2,400,28,700,false);
        board("current",0,List.of(a,b),null,0);
        assertThrows(IllegalArgumentException.class,() -> board("current",0,List.of(b,a),null,0));
        assertThrows(IllegalArgumentException.class,() -> board("current",0,List.of(a,row(1,400,0,1000,false)),null,0));
        assertThrows(IllegalArgumentException.class,() -> board("all",0,List.of(a),null,0));
        assertThrows(IllegalArgumentException.class,() -> board("current",0,List.of(),a,0));
        assertThrows(IllegalArgumentException.class,() -> row(4,500,1,0,false));
        assertThrows(IllegalArgumentException.class,() -> row(1,500,501,1000,false));
    }

    @Test public void samplePeopleNeverJoinTheRealBoard() {
        Board.Row me = row(1,58100,5810,1000,true);
        Board real = board("current",0,List.of(me),me,0), sample = Board.sample(real);
        assertEquals(10,sample.rows().size());
        assertEquals(1,real.rows().size());
        assertFalse(sample.rows().contains(me));
        assertEquals(real.mine(),sample.mine());
    }

    @Test public void ordersOpenOnlyWhenTheServerNamesThem() {
        Board.Item item = new Board.Item("Áo","X7K2QP",FIFTH,18346,25);
        assertEquals("Vào ví 05/01 · " + OrderText.code("X7K2QP"),item.detail());
        assertTrue(item.opens());
        assertFalse(new Board.Item("Áo","482913",FIFTH,18346,0).opens());
        assertThrows(IllegalArgumentException.class,() -> new Board.Item("Áo","null",FIFTH,1,0));
        assertThrows(IllegalArgumentException.class,() -> new Board.Item("Áo","482913",FIFTH,1,-1));
    }
}
