package com.automation.pages;

import org.openqa.selenium.WebDriver;

/** /checkout-step-one.html — Practice Shop */
public class CheckoutStepOnePage extends CommonPage {
    /** Input "First Name" */
    public static final String FIRST_NAME_INPUT = "firstNameInput";

    /** Input "Last Name" */
    public static final String LAST_NAME_INPUT = "lastNameInput";

    /** Input "Zip/Postal Code" */
    public static final String POSTAL_CODE_INPUT = "postalCodeInput";

    /** Text "error" (hidden until opened) */
    public static final String ERROR_TEXT = "errorText";

    /** Button "Cancel" */
    public static final String CANCEL_BUTTON = "cancelButton";

    /** Button "Continue" */
    public static final String CONTINUE_BUTTON = "continueButton";

    public CheckoutStepOnePage(WebDriver driver) {
        super(driver, "CheckoutStepOnePage");
    }
}
