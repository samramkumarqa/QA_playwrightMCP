package com.automation.tests;

import java.util.Map;

import org.testng.Assert;
import org.testng.SkipException;
import org.testng.annotations.Test;

import com.automation.base.BaseTest;
import com.automation.pages.*;
import com.automation.utils.TestData;

/** Generated from the approved test cases for FR-05. */
public class FR05Test extends BaseTest {

    /**
     * TC-006: Verify the user can log out
     * Expected: The login page is shown
     */
    @Test(description = "TC-006: Verify the user can log out")
    public void tc006VerifyTheUserCanLogOut() {
        if (!TestData.shouldRun("TC-006")) throw new SkipException("Run = N in test-data/TestData.xlsx");
        Map<String, String> data = TestData.get("TC-006");
        LoginPage loginPage = new LoginPage(driver);
        CommonPage commonPage = new CommonPage(driver);
        // User is logged in
        loginPage.login();
        // Open the menu
        commonPage.click(CommonPage.OPEN_MENU_BUTTON);
        // Click Logout
        commonPage.click(CommonPage.LOGOUT_SIDEBAR_LINK);
        // Login page is shown
        loginPage.waitForPage();
        Assert.assertTrue(loginPage.isVisible(LoginPage.LOGIN_BUTTON), "loginButton should be visible");
        // TODO (not automated): Bogus step (no element 'noSuchElement' on CommonPage)
        throw new SkipException("1 step(s) not automated yet: complete the TODOs above");
    }
}
