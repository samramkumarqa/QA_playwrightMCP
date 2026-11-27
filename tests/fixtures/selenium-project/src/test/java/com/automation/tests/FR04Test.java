package com.automation.tests;

import java.util.Map;

import org.testng.Assert;
import org.testng.SkipException;
import org.testng.annotations.Test;

import com.automation.base.BaseTest;
import com.automation.pages.*;
import com.automation.utils.TestData;

/** Generated from the approved test cases for FR-04. */
public class FR04Test extends BaseTest {

    /**
     * TC-005: Verify the product details page opens from the product list
     * Expected: Product name is shown on the details page; Back to products returns to the Products page
     */
    @Test(description = "TC-005: Verify the product details page opens from the product list")
    public void tc005VerifyTheProductDetailsPageOpensFromThe() {
        if (!TestData.shouldRun("TC-005")) throw new SkipException("Run = N in test-data/TestData.xlsx");
        Map<String, String> data = TestData.get("TC-005");
        LoginPage loginPage = new LoginPage(driver);
        InventoryPage inventoryPage = new InventoryPage(driver);
        ItemPage itemPage = new ItemPage(driver);
        CommonPage commonPage = new CommonPage(driver);
        // User is logged in
        loginPage.login();
        // Click the backpack product name
        inventoryPage.waitForPage();
        inventoryPage.click(InventoryPage.TRAIL_BACKPACK_LINK);
        // Product name is shown
        itemPage.waitForPage();
        Assert.assertTrue(itemPage.isVisible(ItemPage.INVENTORY_ITEM_NAME_TEXT), "inventoryItemNameText should be visible");
        // Click Back to products
        itemPage.click(ItemPage.BACK_TO_PRODUCTS_BUTTON);
        // Back on the Products page
        Assert.assertTrue(commonPage.urlContains("inventory"), "URL should contain inventory");
        // TODO (not automated): Check the product details (no specific value given)
        throw new SkipException("1 step(s) not automated yet: complete the TODOs above");
    }
}
