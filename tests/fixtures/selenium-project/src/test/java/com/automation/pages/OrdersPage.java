package com.automation.pages;

import org.openqa.selenium.WebDriver;

/** /orders.html — Practice Shop */
public class OrdersPage extends CommonPage {
    /** Text "No orders yet" */
    public static final String ORDERS_EMPTY_TEXT = "ordersEmptyText";

    public OrdersPage(WebDriver driver) {
        super(driver, "OrdersPage");
    }
}
