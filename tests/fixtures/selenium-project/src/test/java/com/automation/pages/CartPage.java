package com.automation.pages;

import org.openqa.selenium.WebDriver;

/** /cart.html — Practice Shop */
public class CartPage extends CommonPage {
    /** Button "Continue Shopping" */
    public static final String CONTINUE_SHOPPING_BUTTON = "continueShoppingButton";

    /** Button "Checkout" */
    public static final String CHECKOUT_BUTTON = "checkoutButton";

    public CartPage(WebDriver driver) {
        super(driver, "CartPage");
    }
}
