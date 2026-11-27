package com.automation.pages;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.time.Duration;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Pattern;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.openqa.selenium.By;
import org.openqa.selenium.NoSuchElementException;
import org.openqa.selenium.TimeoutException;
import org.openqa.selenium.WebDriver;
import org.openqa.selenium.WebElement;
import org.openqa.selenium.interactions.Actions;
import org.openqa.selenium.support.ui.ExpectedConditions;
import org.openqa.selenium.support.ui.Select;
import org.openqa.selenium.support.ui.WebDriverWait;

import com.automation.utils.Config;

/**
 * Base class for every page object.
 * Locators live in the object repository (src/test/resources/object-repository/*.json), not in code,
 * so a changed locator is fixed in one JSON file. Every action waits for its element first.
 */
public abstract class BasePage {
    private static final ObjectMapper JSON = new ObjectMapper();
    private static final Map<String, JsonNode> REPOS = new ConcurrentHashMap<>();

    protected final WebDriver driver;
    protected final WebDriverWait wait;
    private final Map<String, JsonNode> elements = new LinkedHashMap<>();
    private String pageName = "";
    private String url = "";
    private String readyElement = "";

    /** @param repoNames object repositories to merge, later ones win (CommonPage first, then the page). */
    protected BasePage(WebDriver driver, String... repoNames) {
        this.driver = driver;
        this.wait = new WebDriverWait(driver, Duration.ofSeconds(Config.timeoutSeconds()));
        for (String repoName : repoNames) {
            JsonNode repo = repo(repoName);
            pageName = repo.path("page").asText(repoName);
            url = repo.path("url").asText("");
            readyElement = repo.path("readyElement").asText(readyElement);
            Iterator<Map.Entry<String, JsonNode>> it = repo.path("elements").fields();
            while (it.hasNext()) {
                Map.Entry<String, JsonNode> e = it.next();
                elements.put(e.getKey(), e.getValue());
            }
        }
    }

    private static JsonNode repo(String name) {
        return REPOS.computeIfAbsent(name, n -> {
            try (InputStream in = BasePage.class.getResourceAsStream("/object-repository/" + n + ".json")) {
                if (in == null) throw new IllegalStateException("Missing object-repository/" + n + ".json");
                return JSON.readTree(in);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        });
    }

    // ------------------------------------------------------------ locators

    /** Selenium locator for an element in the object repository. */
    public By by(String name) {
        JsonNode e = elements.get(name);
        if (e == null) {
            throw new IllegalArgumentException("Element \"" + name + "\" is not in the " + pageName + " object repository");
        }
        String value = e.path("value").asText();
        switch (e.path("strategy").asText()) {
            case "testId":
                return By.cssSelector("[" + Config.testIdAttribute() + "=" + cssString(value) + "]");
            case "role":
                return By.xpath(roleXpath(e.path("role").asText(""), value));
            case "label":
                return By.xpath(labelXpath(value));
            case "placeholder":
                return By.cssSelector("[placeholder=" + cssString(value) + "]");
            case "text":
                return By.xpath(textXpath(value));
            default:
                return By.cssSelector(value);
        }
    }

    private static String cssString(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }

    /** An XPath string literal, even when the text holds both kinds of quote. */
    private static String xq(String s) {
        if (!s.contains("'")) return "'" + s + "'";
        if (!s.contains("\"")) return "\"" + s + "\"";
        return "concat('" + s.replace("'", "', \"'\", '") + "')";
    }

    private static String textXpath(String text) {
        String t = xq(text);
        return "//*[normalize-space(.)=" + t + " and not(*[normalize-space(.)=" + t + "])]";
    }

    private static String labelXpath(String label) {
        String l = xq(label);
        return "//*[@id=//label[normalize-space(.)=" + l + "]/@for]"
                + " | //label[normalize-space(.)=" + l + "]//*[self::input or self::select or self::textarea]"
                + " | //*[@aria-label=" + l + "]";
    }

    /** Elements of an ARIA role with an accessible name (text, aria-label, value, title, alt, label). */
    private static String roleXpath(String role, String name) {
        String n = xq(name);
        String named = "[normalize-space(.)=" + n + " or @aria-label=" + n + " or @value=" + n + " or @title=" + n
                + " or @alt=" + n + " or @placeholder=" + n + " or @id=//label[normalize-space(.)=" + n + "]/@for]";
        switch (role) {
            case "button":
                return "(//button|//input[@type='button' or @type='submit' or @type='reset']|//*[@role='button'])" + named;
            case "link":
                return "(//a|//*[@role='link'])" + named;
            case "textbox":
                return "(//input[not(@type) or @type='text' or @type='email' or @type='password' or @type='search'"
                        + " or @type='tel' or @type='url' or @type='number']|//textarea|//*[@role='textbox'])" + named;
            case "checkbox":
                return "(//input[@type='checkbox']|//*[@role='checkbox'])" + named;
            case "radio":
                return "(//input[@type='radio']|//*[@role='radio'])" + named;
            case "combobox":
            case "listbox":
                return "(//select|//*[@role='combobox' or @role='listbox'])" + named;
            case "heading":
                return "(//h1|//h2|//h3|//h4|//h5|//h6|//*[@role='heading'])" + named;
            case "img":
                return "(//img|//*[@role='img'])" + named;
            default:
                return "//*[@role=" + xq(role) + "]" + named;
        }
    }

    // ------------------------------------------------------------ navigation

    /** Open this page (its URL is relative to BASE_URL). */
    public void open() {
        if (url.isEmpty() || url.contains(":id")) {
            throw new IllegalStateException(pageName + " has no fixed URL to open; navigate to it with clicks instead");
        }
        driver.get(Config.baseUrl() + url);
    }

    /**
     * Wait until the browser is on this page. Tests call it after a click that navigates, so the next
     * step doesn't run against the previous page while it is still unloading. Single-page apps change
     * the URL before they redraw, so it then also waits for an element only this page has.
     */
    public void waitForPage() {
        if (url.isEmpty()) return;
        StringBuilder regex = new StringBuilder();
        String[] parts = url.split(":id", -1);
        for (int i = 0; i < parts.length; i++) {
            if (i > 0) regex.append("[^/?#]+");
            regex.append(Pattern.quote(parts[i]));
        }
        Pattern p = Pattern.compile(regex + "(?:[?#].*)?$", Pattern.CASE_INSENSITIVE);
        wait.until(d -> p.matcher(d.getCurrentUrl()).find());
        if (!readyElement.isEmpty()) visible(readyElement);
    }

    // ------------------------------------------------------------ actions

    protected WebElement visible(String name) {
        return wait.until(ExpectedConditions.visibilityOfElementLocated(by(name)));
    }

    public void click(String name) {
        wait.until(ExpectedConditions.elementToBeClickable(by(name))).click();
    }

    public void type(String name, String text) {
        WebElement e = visible(name);
        e.clear();
        e.sendKeys(text == null ? "" : text);
    }

    public void select(String name, String option) {
        Select select = new Select(visible(name));
        try {
            select.selectByVisibleText(option);
        } catch (NoSuchElementException e) {
            select.selectByValue(option);
        }
    }

    public void check(String name) {
        WebElement e = visible(name);
        if (!e.isSelected()) e.click();
    }

    public void uncheck(String name) {
        WebElement e = visible(name);
        if (e.isSelected()) e.click();
    }

    public void hover(String name) {
        new Actions(driver).moveToElement(visible(name)).perform();
    }

    // ------------------------------------------------------------ checks (they wait, like Playwright's expect)

    public boolean isVisible(String name) {
        try {
            visible(name);
            return true;
        } catch (TimeoutException e) {
            return false;
        }
    }

    public boolean isHidden(String name) {
        try {
            return wait.until(ExpectedConditions.invisibilityOfElementLocated(by(name)));
        } catch (TimeoutException e) {
            return false;
        }
    }

    public boolean containsText(String name, String expected) {
        if (expected == null) return isVisible(name);
        try {
            return wait.until(ExpectedConditions.textToBePresentInElementLocated(by(name), expected));
        } catch (TimeoutException e) {
            return false;
        }
    }

    public String text(String name) {
        return visible(name).getText();
    }

    public String value(String name) {
        return visible(name).getDomProperty("value");
    }

    public int count(String name) {
        return driver.findElements(by(name)).size();
    }

    public boolean urlContains(String part) {
        try {
            return wait.until(ExpectedConditions.urlContains(part));
        } catch (TimeoutException e) {
            return false;
        }
    }

    /** True when some visible element on the page shows this text. */
    public boolean textOnPage(String text) {
        String t = xq(text);
        By by = By.xpath("//*[contains(normalize-space(.), " + t + ") and not(*[contains(normalize-space(.), " + t + ")])]");
        try {
            wait.until(ExpectedConditions.visibilityOfElementLocated(by));
            return true;
        } catch (TimeoutException e) {
            return false;
        }
    }
}
