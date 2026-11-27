package com.automation.tests;

import java.util.Map;

import org.testng.Assert;
import org.testng.SkipException;
import org.testng.annotations.Test;

import com.automation.base.BaseTest;
import com.automation.pages.*;
import com.automation.utils.TestData;

/** Generated from the approved test cases for FR-03. */
public class FR03Test extends BaseTest {

    /**
     * TC-004: Verify checkout requires the first name
     * Expected: Error 'Error: First Name is required' is shown
     */
    @Test(description = "TC-004: Verify checkout requires the first name")
    public void tc004VerifyCheckoutRequiresTheFirstName() {
        if (!TestData.shouldRun("TC-004")) throw new SkipException("Run = N in test-data/TestData.xlsx");
        Map<String, String> data = TestData.get("TC-004");
        LoginPage loginPage = new LoginPage(driver);
        InventoryPage inventoryPage = new InventoryPage(driver);
        CommonPage commonPage = new CommonPage(driver);
        CartPage cartPage = new CartPage(driver);
        CheckoutStepOnePage checkoutStepOnePage = new CheckoutStepOnePage(driver);
        // User is logged in
        loginPage.login();
        // Add the backpack
        inventoryPage.waitForPage();
        inventoryPage.click(InventoryPage.ADD_TO_CART_BACKPACK_BUTTON);
        // Open the cart
        commonPage.click(CommonPage.SHOPPING_CART_LINK);
        // Click Checkout
        cartPage.waitForPage();
        cartPage.click(CartPage.CHECKOUT_BUTTON);
        // Enter last name
        checkoutStepOnePage.waitForPage();
        checkoutStepOnePage.type(CheckoutStepOnePage.LAST_NAME_INPUT, data.get("lastName"));
        // Enter postal code
        checkoutStepOnePage.type(CheckoutStepOnePage.POSTAL_CODE_INPUT, data.get("postalCode"));
        // Click Continue
        checkoutStepOnePage.click(CheckoutStepOnePage.CONTINUE_BUTTON);
        // First name error shown
        Assert.assertTrue(checkoutStepOnePage.containsText(CheckoutStepOnePage.ERROR_TEXT, data.get("expectedError")), "errorText should contain " + data.get("expectedError"));
    }
}
