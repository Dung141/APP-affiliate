package vn.daicaky.hoanphi;

import org.junit.Test;
import static org.junit.Assert.*;
import static vn.daicaky.hoanphi.AuthForm.*;
import static vn.daicaky.hoanphi.AuthForm.Page.*;

public class AuthFormTest {
    private static final String EMAIL = "demo+1@example.org";

    @Test public void rejectUsernamesAndIncompleteEmails() {
        for (String bad : new String[]{"", "demo", "a@b", "a@a@b.vn", "a@.org", "a b@example.org"}) {
            for (Page page : Page.values()) assertEquals(Field.EMAIL, check(page,bad,"","").field());
        }
    }
    @Test public void resetNeedsOnlyAnAddress() {
        assertNull(check(RESET," " + EMAIL + " ","",""));
    }
    @Test public void loginRequiresPasswordButNotSignupPolicy() {
        assertEquals(Field.PASSWORD,check(LOGIN,EMAIL,"","").field());
        assertNull(check(LOGIN,EMAIL,"abc",""));
    }
    @Test public void rejectWeakAndMismatchedPasswords() {
        assertEquals(Field.PASSWORD,check(REGISTER,EMAIL,"short","short").field());
        assertEquals(Field.REPEAT,check(REGISTER,EMAIL,"abcdef ","abcdef").field());
        assertNull(check(REGISTER,EMAIL,"abcdef ","abcdef "));
    }
    @Test public void anEmptyRepeatIsNotCalledAMismatch() {
        assertTrue(check(REGISTER,EMAIL,"abcdef","").message().contains("nhập lại"));
        assertTrue(check(REGISTER,EMAIL,"abcdef","abcdeg").message().contains("chưa khớp"));
    }
    @Test public void hideProviderMessagesAndUnknownAccounts() {
        assertEquals(failure(LOGIN,false,"ERROR_USER_NOT_FOUND"),failure(LOGIN,false,"ERROR_WRONG_PASSWORD"));
        for (Page page : Page.values()) assertFalse(failure(page,false,"something " + EMAIL).message().contains(EMAIL));
    }
    @Test public void aResetNeverTellsWhetherAnAccountExists() {
        assertTrue(resetAccepted(""));
        assertTrue(resetAccepted("ERROR_USER_NOT_FOUND"));
        assertFalse(resetAccepted("NETWORK"));
        assertFalse(resetAccepted("TOO_MANY"));
    }
    @Test public void changingYourMindIsNotAnError() {
        assertNull(failure(LOGIN,true,"CANCELLED"));
        assertNull(failure(LOGIN,false,""));
    }
    @Test public void googleErrorsStayWithGoogleAndNeverMentionThePassword() {
        for (String code : new String[]{"NETWORK","TOO_MANY","GOOGLE_NONE","GOOGLE_OPEN","GOOGLE_UNREADABLE",
                "ERROR_INVALID_CREDENTIAL","ERROR_USER_NOT_FOUND","ERROR_INVALID_EMAIL","ERROR_USER_DISABLED","UNKNOWN"}) {
            for (Page page : new Page[]{LOGIN,REGISTER}) {
                Issue issue = failure(page,true,code);
                assertEquals(code,Field.GOOGLE,issue.field());
                assertFalse(code,issue.message().contains("mật khẩu"));
            }
        }
    }
    @Test public void messagesOnlyPointAtFieldsThePageHas() {
        String[] codes = {"NETWORK","TOO_MANY","ERROR_INVALID_EMAIL","ERROR_WRONG_PASSWORD","ERROR_INVALID_CREDENTIAL",
                "ERROR_USER_NOT_FOUND","ERROR_WEAK_PASSWORD","ERROR_PASSWORD_DOES_NOT_MEET_REQUIREMENTS","ERROR_EMAIL_ALREADY_IN_USE",
                "ERROR_ACCOUNT_EXISTS_WITH_DIFFERENT_CREDENTIAL","ERROR_USER_DISABLED","ERROR_OPERATION_NOT_ALLOWED","UNKNOWN"};
        for (String code : codes) assertNotEquals(code,Field.PASSWORD,failure(RESET,false,code).field());
        assertEquals(Field.PASSWORD,failure(LOGIN,false,"ERROR_INVALID_CREDENTIAL").field());
        assertEquals(Field.EMAIL,failure(REGISTER,false,"ERROR_EMAIL_ALREADY_IN_USE").field());
        assertEquals(Field.EMAIL,failure(RESET,false,"ERROR_INVALID_EMAIL").field());
    }
    @Test public void unknownFailuresNameWhatDidNotHappen() {
        assertTrue(failure(LOGIN,false,"UNKNOWN").message().contains("đăng nhập"));
        assertTrue(failure(REGISTER,false,"UNKNOWN").message().contains("tạo được tài khoản"));
        assertTrue(failure(RESET,false,"UNKNOWN").message().contains("gửi được thư"));
    }
}
