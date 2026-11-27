package com.automation.pages;

import org.openqa.selenium.WebDriver;

import com.automation.utils.Config;

/** /index.html — Practice Shop */
public class LoginPage extends BasePage {
    /** Text "Practice Shop" */
    public static final String PRACTICE_SHOP_TEXT = "practiceShopText";

    /** Input "Username" */
    public static final String USERNAME_INPUT = "usernameInput";

    /** Input "Password" */
    public static final String PASSWORD_INPUT = "passwordInput";

    /** Text "error" (hidden until opened) */
    public static final String ERROR_TEXT = "errorText";

    /** Button "Login" */
    public static final String LOGIN_BUTTON = "loginButton";

    public LoginPage(WebDriver driver) {
        super(driver, "LoginPage");
    }

    /** Log in with APP_USERNAME / APP_PASSWORD from .env. */
    public void login() {
        login(Config.username(), Config.password());
    }

    public void login(String username, String password) {
        if (username.isBlank() || password.isBlank()) {
            throw new IllegalStateException("No login credentials: copy .env.example to .env and set APP_USERNAME and APP_PASSWORD");
        }
        open();
        type(USERNAME_INPUT, username);
        type(PASSWORD_INPUT, password);
        click(LOGIN_BUTTON);
        // Fail here with a clear message, not on the next page's first step.
        if (!isHidden(PASSWORD_INPUT)) {
            throw new IllegalStateException("Login as \"" + username + "\" didn't succeed: still on the login page. Check APP_USERNAME / APP_PASSWORD in .env");
        }
    }
}
