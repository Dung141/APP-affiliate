package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;

public class RecipientTextTest {
    @Test public void withdrawalLabelsMatchHistoryAndDetails() {
        assertEquals("Chờ tiếp nhận", RecipientText.withdrawalState("pending"));
        assertEquals("Đang xử lý", RecipientText.withdrawalState("processing"));
        assertEquals("Đã chuyển khoản", RecipientText.withdrawalState("paid"));
        assertEquals("Đã hủy", RecipientText.withdrawalState("cancelled"));
        assertEquals("Từ chối · đã hoàn ví", RecipientText.withdrawalState("declined"));
        assertEquals("Đang chuyển khoản", RecipientText.withdrawalState("transferring"));
        assertEquals("Đang kiểm tra giao dịch", RecipientText.withdrawalState("uncertain"));
        assertEquals("Cần kiểm tra", RecipientText.withdrawalState("unknown"));
        assertEquals("01/01/2024 · 07:00", OrderText.timestamp(1704067200L));
    }

    @Test public void leadingZeroAndLimits() {
        assertTrue(RecipientText.validNumber("000123"));
        assertTrue(RecipientText.validNumber("01234567890123456789"));
        for (String bad : new String[]{"12345","000000","123456789012345678901","123 456","１２３４５６","+123456"})
            assertFalse(RecipientText.validNumber(bad));
    }

    @Test public void normalizedNames() {
        assertEquals("Nguyễn Văn An", RecipientText.clean("  Nguyễn   Văn  An "));
        assertTrue(RecipientText.validName("Đỗ Thị Hà",false));
        assertTrue(RecipientText.validName("Ngân hàng A & B (VN)",true));
        assertFalse(RecipientText.validName("A12",false));
        assertFalse(RecipientText.validName("An\n",false));
        assertFalse(RecipientText.validName("12345",true));
    }

    @Test public void bankDirectory() {
        String[] banks = RecipientText.banks();
        assertEquals(30, banks.length);
        assertEquals(30, new java.util.HashSet<>(java.util.Arrays.asList(banks)).size());
        for (String bank : banks) {
            assertTrue(RecipientText.validName(bank, true));
            assertTrue(java.util.Arrays.asList(RecipientText.matchingBanks(bank)).contains(bank));
        }
        assertEquals("Vietcombank", RecipientText.matchingBanks("VCB")[0]);
        assertEquals("Techcombank", RecipientText.matchingBanks("tcb")[0]);
    }

    @Test public void safeDisplayAndSuggestions() {
        assertEquals("••••  ••••  0123",RecipientText.masked("0123"));
        assertThrows(IllegalArgumentException.class, () -> RecipientText.masked("123456"));
        assertEquals("MB Bank", RecipientText.matchingBanks("mbb")[0]);
        assertEquals(0,RecipientText.matchingBanks("Unknown bank").length);
    }
    @Test public void amountsAreGroupedWithoutChangingTheirValue() {
        assertEquals("",RecipientText.grouped(""));
        assertEquals("0",RecipientText.grouped("0"));
        assertEquals("999",RecipientText.grouped("999"));
        assertEquals("1.000",RecipientText.grouped("1000"));
        assertEquals("100.000",RecipientText.grouped("100000"));
        assertEquals("1.000.000",RecipientText.grouped("1000000"));
        assertEquals("10.000.000",RecipientText.grouped("1.000.0000"));
        assertEquals("100.000",RecipientText.grouped("1.00.000"));
        assertEquals("00.000",RecipientText.grouped("00000"));
        assertEquals("1.000.000.000.000",RecipientText.grouped("1000000000000"));
        for (long value : new long[]{1,14879,50000,100000,1000000,1_000_000_000_000L}) {
            String shown = RecipientText.grouped(Long.toString(value));
            assertEquals(shown,RecipientText.grouped(shown));
            assertEquals(value,Long.parseLong(RecipientText.digits(shown)));
            assertEquals(OrderText.amount(value,false),shown + " đ");
            assertTrue(RecipientText.canWithdraw(RecipientText.digits(shown),value));
            assertFalse(RecipientText.canWithdraw(RecipientText.digits(shown),value-1));
        }
    }

    @Test public void cursorKeepsItsDigitsWhenAnAmountIsGrouped() {
        assertEquals(5,RecipientText.caret("1.000",0));
        assertEquals(1,RecipientText.caret("1.000",3));
        assertEquals(0,RecipientText.caret("1.000",4));
        assertEquals(6,RecipientText.caret("12.345.678",3));
        assertEquals(0,RecipientText.caret("",0));
        assertEquals(0,RecipientText.caret("5",9));
    }

    private static RecipientText.Amount press(RecipientText.Amount from, String key) {
        String text = from.text();
        int at = from.cursor();
        return switch (key) {
            case "back" -> at == 0 ? from : RecipientText.edit(text,at,text.substring(0,at-1)+text.substring(at),at-1);
            case "delete" -> at == text.length() ? from
                    : RecipientText.edit(text,at,text.substring(0,at)+text.substring(at+1),at);
            default -> RecipientText.edit(text,at,text.substring(0,at)+key+text.substring(at),at+1);
        };
    }

    @Test public void changingTheFirstDigitKeepsTheZeros() {
        RecipientText.Amount amount = press(new RecipientText.Amount("100.000",1),"back");
        assertEquals("00.000",amount.text());
        assertFalse(RecipientText.canWithdraw(RecipientText.digits(amount.text()),1_000_000));
        amount = press(amount,"2");
        assertEquals(new RecipientText.Amount("200.000",1),amount);
        assertTrue(RecipientText.canWithdraw(RecipientText.digits(amount.text()),1_000_000));
    }

    @Test public void everyKeyPressDeletesExactlyOneDigit() {
        String shown = "1.234.567";
        for (int start = 0; start <= shown.length(); start++) {
            RecipientText.Amount back = new RecipientText.Amount(shown,start), ahead = back;
            String left = RecipientText.digits(shown.substring(0,start)), right = RecipientText.digits(shown.substring(start));
            for (int n = left.length()-1; n >= 0; n--) {
                back = press(back,"back");
                assertEquals(left.substring(0,n)+right,RecipientText.digits(back.text()));
            }
            assertEquals(0,back.cursor());
            for (int n = 1; n <= right.length(); n++) {
                ahead = press(ahead,"delete");
                assertEquals(left+right.substring(n),RecipientText.digits(ahead.text()));
            }
            assertEquals(ahead.text().length(),ahead.cursor());
        }
    }

    /** Behaves like the Android field: every change, also one made by the watcher, calls the watcher. */
    private static final class Field {
        final RecipientText.Typing typing = new RecipientText.Typing();
        String text;
        int cursor;

        Field(String text, int cursor) { this.text = text; this.cursor = cursor; }

        void change(String next, int to) {
            typing.before(text,cursor,cursor);
            text = next;
            cursor = to;
            typing.after(text,cursor,grouped -> {
                // Android leaves a cursor at the start where it is and moves any other one to the end.
                change(grouped.text(),cursor == 0 ? 0 : grouped.text().length());
                cursor = grouped.cursor();
            });
        }

        void back() { if (cursor > 0) change(text.substring(0,cursor-1)+text.substring(cursor),cursor-1); }
        void delete() { if (cursor < text.length()) change(text.substring(0,cursor)+text.substring(cursor+1),cursor); }
        void type(char digit) { change(text.substring(0,cursor)+digit+text.substring(cursor),cursor+1); }
    }

    @Test public void writingTheGroupedAmountBackDoesNotDeleteAgain() {
        Field field = new Field("1.234.567",1);
        field.back();
        assertEquals("234.567",field.text);
        assertEquals(0,field.cursor);
        for (String shown : new String[]{"1.234","10.000","100.000","1.234.567","12.345.678","1.000.000"}) {
            for (int at = 0; at <= shown.length(); at++) {
                String left = RecipientText.digits(shown.substring(0,at)), right = RecipientText.digits(shown.substring(at));
                Field back = new Field(shown,at), delete = new Field(shown,at), type = new Field(shown,at);
                back.back();
                assertEquals((left.isEmpty() ? "" : left.substring(0,left.length()-1))+right,RecipientText.digits(back.text));
                delete.delete();
                assertEquals(left+(right.isEmpty() ? "" : right.substring(1)),RecipientText.digits(delete.text));
                type.type('9');
                assertEquals(left+"9"+right,RecipientText.digits(type.text));
                for (Field each : new Field[]{back,delete,type}) assertEquals(RecipientText.grouped(each.text),each.text);
            }
        }
    }

    @Test public void typingAndReplacingSelectionsKeepTheOtherDigits() {
        RecipientText.Amount amount = new RecipientText.Amount("",0);
        for (String key : "1234567".split("")) amount = press(amount,key);
        assertEquals(new RecipientText.Amount("1.234.567",9),amount);
        assertEquals(new RecipientText.Amount("12.934.567",4),press(new RecipientText.Amount("1.234.567",3),"9"));
        // Only the separator was selected and deleted, so no digit goes with it.
        assertEquals("1.000",RecipientText.edit("1.000",-1,"1000",1).text());
        assertEquals("50.000",RecipientText.edit("1.000",5,"50.000",0).text());
        assertEquals("",RecipientText.edit("1.000",-1,"",0).text());
    }

    @Test public void suggestedAmountsCanAlwaysBeWithdrawn() {
        assertArrayEquals(new long[]{},RecipientText.presets(0));
        assertArrayEquals(new long[]{},RecipientText.presets(10_000));
        assertArrayEquals(new long[]{10_000},RecipientText.presets(14_879));
        assertArrayEquals(new long[]{10_000,20_000},RecipientText.presets(24_500));
        assertArrayEquals(new long[]{20_000,50_000},RecipientText.presets(100_000));
        for (long balance : new long[]{1,14_879,100_001,3_000_000,RecipientText.MAX_WITHDRAWAL})
            for (long step : RecipientText.presets(balance))
                assertTrue(RecipientText.canWithdraw(Long.toString(step),balance));
    }

    @Test public void withdrawalLimitsAndBankSearch() {
        assertTrue(RecipientText.canWithdraw("999", 999));
        assertTrue(RecipientText.canWithdraw("1", 1));
        assertFalse(RecipientText.canWithdraw("0", 999));
        assertFalse(RecipientText.canWithdraw("999", 998));
        assertTrue(RecipientText.canWithdraw("1000", 1000));
        assertFalse(RecipientText.canWithdraw("1001", 1000));
        assertFalse(RecipientText.canWithdraw("1000000000001", Long.MAX_VALUE));
        assertFalse(RecipientText.canWithdraw("1.000", 2000));
        assertArrayEquals(RecipientText.banks(), RecipientText.matchingBanks(""));
        assertArrayEquals(new String[]{"Vietcombank"}, RecipientText.matchingBanks("VCB"));
    }

    @Test public void savedBankIsRecognisedOnlyWhenMoneyCanBeSentThere() {
        for (String bank : RecipientText.banks()) {
            assertEquals(bank,RecipientText.bank(bank));
            assertEquals(bank,RecipientText.bank("  "+bank.toLowerCase(java.util.Locale.ROOT).replace(" ","")+" "));
        }
        assertEquals("MB Bank",RecipientText.bank("MB"));
        assertEquals("Vietcombank",RecipientText.bank("vcb"));
        assertEquals("Techcombank",RecipientText.bank("TCB"));
        assertEquals("Shinhan Bank",RecipientText.bank("Shinhan"));
        assertEquals("Woori",RecipientText.bank("Woori Bank"));
        assertEquals("CIMB",RecipientText.bank("CIMB Bank"));
        // A part of a name is not enough to decide where money goes.
        for (String unknown : new String[]{"","Bank","Viet","Ngân hàng lạ","Vietcombank 2"})
            assertEquals("",RecipientText.bank(unknown));
    }

    @Test public void aSaveIsConfirmedOnlyForTheAccountStillInUse() {
        assertEquals("Đã lưu",RecipientText.confirmed("Đã lưu","a1","a1"));
        // Changed on another device before the page was loaded again.
        assertEquals("",RecipientText.confirmed("Đã lưu","a1","b2"));
        assertEquals("",RecipientText.confirmed("","","b2"));
    }

    @Test public void accountNumbersAreEasyToCompare() {
        assertEquals("0123 4567 89",RecipientText.spaced("0123456789"));
        assertEquals("0123 4567",RecipientText.spaced("01234567"));
        assertEquals("1234 5",RecipientText.spaced("12345"));
        assertEquals("1234",RecipientText.spaced("1234"));
        assertEquals("",RecipientText.spaced(""));
        String longest = "01234567890123456789";
        assertEquals(longest,RecipientText.spaced(longest).replace(" ",""));
        assertEquals("MB Bank \u2022\u2022\u2022\u2022\u00a00123",RecipientText.account("MB Bank","0123"));
    }

    @Test public void onlyAnAmountAboveTheLimitIsTooMuch() {
        assertFalse(RecipientText.tooMuch("",250_000));
        assertFalse(RecipientText.tooMuch("0",250_000));
        assertFalse(RecipientText.tooMuch("250000",250_000));
        assertTrue(RecipientText.tooMuch("250001",250_000));
        assertFalse(RecipientText.tooMuch("0000000000000000000250000",250_000));
        assertTrue(RecipientText.tooMuch("9".repeat(40),RecipientText.MAX_WITHDRAWAL));
    }
}
