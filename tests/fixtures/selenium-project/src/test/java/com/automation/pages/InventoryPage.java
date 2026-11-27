package com.automation.pages;

import org.openqa.selenium.WebDriver;

/** /inventory.html — Practice Shop */
public class InventoryPage extends CommonPage {
    /** Link "Trail Backpack" */
    public static final String TRAIL_BACKPACK_LINK = "trailBackpackLink";

    /** Text "$29.99" */
    public static final String INVENTORY_ITEM_PRICE_TEXT = "inventoryItemPriceText";

    /** Button "Add to cart" */
    public static final String ADD_TO_CART_BACKPACK_BUTTON = "addToCartBackpackButton";

    /** Link "Bike Light" */
    public static final String BIKE_LIGHT_LINK = "bikeLightLink";

    /** Text "$9.99" */
    public static final String INVENTORY_ITEM_PRICE_TEXT2 = "inventoryItemPriceText2";

    /** Button "Add to cart" */
    public static final String ADD_TO_CART_BIKE_LIGHT_BUTTON = "addToCartBikeLightButton";

    /** Link "Bolt T-Shirt" */
    public static final String BOLT_TSHIRT_LINK = "boltTShirtLink";

    /** Text "$15.99" */
    public static final String INVENTORY_ITEM_PRICE_TEXT3 = "inventoryItemPriceText3";

    /** Button "Add to cart" */
    public static final String ADD_TO_CART_BOLT_TSHIRT_BUTTON = "addToCartBoltTshirtButton";

    public InventoryPage(WebDriver driver) {
        super(driver, "InventoryPage");
    }
}
