package com.automation.pages;

import org.openqa.selenium.WebDriver;

/**
 * Elements shared by the pages after login (header, menu, cart ...).
 * Every page class extends this, so these elements work on all of them.
 */
public class CommonPage extends BasePage {
    /** Button "Open Menu" */
    public static final String OPEN_MENU_BUTTON = "openMenuButton";

    /** Button "Cart" */
    public static final String SHOPPING_CART_LINK = "shoppingCartLink";

    /** Text "0" (hidden until opened) */
    public static final String SHOPPING_CART_BADGE_TEXT = "shoppingCartBadgeText";

    /** Button "All Items" (hidden until opened) */
    public static final String INVENTORY_SIDEBAR_LINK = "inventorySidebarLink";

    /** Button "Orders" (hidden until opened) */
    public static final String ORDERS_SIDEBAR_LINK = "ordersSidebarLink";

    /** Button "Logout" (hidden until opened) */
    public static final String LOGOUT_SIDEBAR_LINK = "logoutSidebarLink";

    /** Button "Reset App State" (hidden until opened) */
    public static final String RESET_SIDEBAR_LINK = "resetSidebarLink";

    /** Text "Products" */
    public static final String TITLE_TEXT = "titleText";

    public CommonPage(WebDriver driver) {
        super(driver, "CommonPage");
    }

    protected CommonPage(WebDriver driver, String repoName) {
        super(driver, "CommonPage", repoName);
    }
}
