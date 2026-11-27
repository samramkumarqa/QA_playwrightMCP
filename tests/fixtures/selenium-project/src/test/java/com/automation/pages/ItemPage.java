package com.automation.pages;

import org.openqa.selenium.WebDriver;

/** /item.html — Practice Shop */
public class ItemPage extends CommonPage {
    /** Button "Back to products" */
    public static final String BACK_TO_PRODUCTS_BUTTON = "backToProductsButton";

    /** Text "Trail Backpack" */
    public static final String INVENTORY_ITEM_NAME_TEXT = "inventoryItemNameText";

    /** Text "$29.99" */
    public static final String INVENTORY_ITEM_PRICE_TEXT = "inventoryItemPriceText";

    /** Button "Add to cart" */
    public static final String ADD_TO_CART_BACKPACK_BUTTON = "addToCartBackpackButton";

    public ItemPage(WebDriver driver) {
        super(driver, "ItemPage");
    }
}
