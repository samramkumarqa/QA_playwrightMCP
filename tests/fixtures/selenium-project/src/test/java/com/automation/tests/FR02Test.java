package com.automation.tests;

import java.util.Map;

import org.testng.Assert;
import org.testng.SkipException;
import org.testng.annotations.Test;

import com.automation.base.BaseTest;
import com.automation.pages.*;
import com.automation.utils.TestData;

/** Generated from the approved test cases for FR-02. */
public class FR02Test extends BaseTest {

    /**
     * TC-003: Verify adding the backpack to the cart updates the cart badge
     * Expected: The cart badge shows 1
     */
    @Test(description = "TC-003: Verify adding the backpack to the cart updates the cart badge")
    public void tc003VerifyAddingTheBackpackToTheCartUpdates() {
        if (!TestData.shouldRun("TC-003")) throw new SkipException("Run = N in test-data/TestData.xlsx");
        Map<String, String> data = TestData.get("TC-003");
        LoginPage loginPage = new LoginPage(driver);
        InventoryPage inventoryPage = new InventoryPage(driver);
        CommonPage commonPage = new CommonPage(driver);
        // User is logged in
        loginPage.login();
        // Add the backpack to the cart
        inventoryPage.waitForPage();
        inventoryPage.click(InventoryPage.ADD_TO_CART_BACKPACK_BUTTON);
        // Cart badge shows 1
        Assert.assertTrue(commonPage.containsText(CommonPage.SHOPPING_CART_BADGE_TEXT, data.get("badgeCount")), "shoppingCartBadgeText should contain " + data.get("badgeCount"));
    }
}
