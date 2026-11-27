package com.automation.base;

import java.time.Duration;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.logging.Level;
import java.util.logging.Logger;

import org.openqa.selenium.WebDriver;
import org.openqa.selenium.chrome.ChromeDriver;
import org.openqa.selenium.chrome.ChromeOptions;
import org.openqa.selenium.edge.EdgeDriver;
import org.openqa.selenium.edge.EdgeOptions;
import org.openqa.selenium.firefox.FirefoxDriver;
import org.openqa.selenium.firefox.FirefoxOptions;

import com.automation.utils.Config;

/**
 * Starts the browser named by BROWSER (chrome, edge or firefox). Selenium Manager downloads the
 * matching driver automatically; behind a company proxy that blocks it, set SE_CHROMEDRIVER (or
 * SE_MSEDGEDRIVER / SE_GECKODRIVER) to a driver you downloaded yourself.
 */
public final class DriverFactory {
    // A browser newer than this Selenium release logs "Unable to find CDP implementation" on every
    // start. Only DevTools features need CDP, so keep those notices out of the console.
    // (Kept in fields: java.util.logging forgets levels set on loggers nobody references.)
    private static final Logger CDP_LOG = Logger.getLogger("org.openqa.selenium.devtools");
    private static final Logger CHROMIUM_LOG = Logger.getLogger("org.openqa.selenium.chromium");

    static {
        CDP_LOG.setLevel(Level.SEVERE);
        CHROMIUM_LOG.setLevel(Level.SEVERE);
    }

    private DriverFactory() {
    }

    public static WebDriver create() {
        String browser = Config.browser().toLowerCase(Locale.ROOT);
        boolean headless = Config.headless();
        WebDriver driver;
        switch (browser) {
            case "edge": {
                String path = System.getenv("SE_MSEDGEDRIVER");
                if (path != null && !path.isBlank()) System.setProperty("webdriver.edge.driver", path);
                EdgeOptions options = new EdgeOptions();
                options.setExperimentalOption("prefs", quietPasswordManager());
                options.addArguments("--window-size=1366,900");
                if (headless) options.addArguments("--headless=new");
                driver = new EdgeDriver(options);
                break;
            }
            case "firefox": {
                String path = System.getenv("SE_GECKODRIVER");
                if (path != null && !path.isBlank()) System.setProperty("webdriver.gecko.driver", path);
                FirefoxOptions options = new FirefoxOptions();
                if (headless) options.addArguments("-headless");
                driver = new FirefoxDriver(options);
                break;
            }
            default: {
                String path = System.getenv("SE_CHROMEDRIVER");
                if (path != null && !path.isBlank()) System.setProperty("webdriver.chrome.driver", path);
                ChromeOptions options = new ChromeOptions();
                options.setExperimentalOption("prefs", quietPasswordManager());
                options.addArguments("--window-size=1366,900");
                if (headless) options.addArguments("--headless=new");
                driver = new ChromeDriver(options);
            }
        }
        driver.manage().timeouts().pageLoadTimeout(Duration.ofSeconds(30));
        return driver;
    }

    /** No "save password" or "password found in a data breach" pop-ups in the middle of a test. */
    private static Map<String, Object> quietPasswordManager() {
        Map<String, Object> prefs = new HashMap<>();
        prefs.put("credentials_enable_service", false);
        prefs.put("profile.password_manager_enabled", false);
        prefs.put("profile.password_manager_leak_detection", false);
        return prefs;
    }
}
