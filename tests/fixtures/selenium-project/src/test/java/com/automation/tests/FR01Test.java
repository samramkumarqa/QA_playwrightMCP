package com.automation.tests;

import java.util.Map;

import org.testng.Assert;
import org.testng.SkipException;
import org.testng.annotations.Test;

import com.automation.base.BaseTest;
import com.automation.pages.*;
import com.automation.utils.TestData;

/** Generated from the approved test cases for FR-01. */
public class FR01Test extends BaseTest {

    /**
     * TC-001: Verify successful login with valid credentials
     * Expected: The Products page is displayed
     */
    @Test(description = "TC-001: Verify successful login with valid credentials")
    public void tc001VerifySuccessfulLoginWithValidCredentials() {
        if (!TestData.shouldRun("TC-001")) throw new SkipException("Run = N in test-data/TestData.xlsx");
        Map<String, String> data = TestData.get("TC-001");
        LoginPage loginPage = new LoginPage(driver);
        CommonPage commonPage = new CommonPage(driver);
        InventoryPage inventoryPage = new InventoryPage(driver);
        // Open the login page
        loginPage.open();
        // Enter username
        loginPage.type(LoginPage.USERNAME_INPUT, data.get("username"));
        // Enter password
        loginPage.type(LoginPage.PASSWORD_INPUT, data.get("password"));
        // Click the Login button
        loginPage.click(LoginPage.LOGIN_BUTTON);
        // Products page is displayed
        Assert.assertTrue(commonPage.urlContains("inventory"), "URL should contain inventory");
        // Products are listed
        inventoryPage.waitForPage();
        Assert.assertTrue(inventoryPage.isVisible(InventoryPage.ADD_TO_CART_BACKPACK_BUTTON), "addToCartBackpackButton should be visible");
    }

    /**
     * TC-002: Verify a locked out user cannot log in
     * Expected: Error 'Epic sadface: Sorry, this user has been locked out.' is shown
     */
    @Test(description = "TC-002: Verify a locked out user cannot log in")
    public void tc002VerifyALockedOutUserCannotLogIn() {
        if (!TestData.shouldRun("TC-002")) throw new SkipException("Run = N in test-data/TestData.xlsx");
        Map<String, String> data = TestData.get("TC-002");
        LoginPage loginPage = new LoginPage(driver);
        // Open the login page
        loginPage.open();
        // Enter locked out username
        loginPage.type(LoginPage.USERNAME_INPUT, data.get("username"));
        // Enter password
        loginPage.type(LoginPage.PASSWORD_INPUT, data.get("password"));
        // Click Login
        loginPage.click(LoginPage.LOGIN_BUTTON);
        // Locked out error shown
        Assert.assertTrue(loginPage.containsText(LoginPage.ERROR_TEXT, data.get("expectedError")), "errorText should contain " + data.get("expectedError"));
    }
}
