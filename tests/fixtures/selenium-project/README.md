# shop-selenium

Selenium (Java + TestNG + Maven) Page Object Model tests, generated on 2026-11-27 16:44
from 6 approved test cases and a crawl of http://localhost:8765.

## Setup

Needs Java 17+ and Maven (IntelliJ IDEA includes Maven), plus Chrome, Edge or Firefox.
Selenium Manager downloads the browser driver automatically on the first run.

```bash
cp .env.example .env      # then set APP_USERNAME and APP_PASSWORD
```

## Run

```bash
mvn test                              # all tests in testng.xml
mvn test -Dbrowser=edge               # chrome (default), edge or firefox
mvn test -Dheadless=true              # no browser window
mvn test -Dtest=FR01Test              # one test class
```

Results: `target/surefire-reports/` (open `index.html`); screenshots of failed tests in `target/screenshots/`.

### IntelliJ IDEA
*File → Open* this folder (it is a Maven project). Right-click `testng.xml` → *Run*, or use the green
run icons next to each test class or method. Settings come from `.env` in the project folder.

### Behind a company proxy
If Selenium Manager can't download the driver, download it yourself and set `SE_CHROMEDRIVER`
(or `SE_MSEDGEDRIVER` / `SE_GECKODRIVER`) to its path.

## Structure

```
src/test/java/com/automation/
  base/BaseTest.java          A fresh browser per test; screenshot on failure
  base/DriverFactory.java     Chrome / Edge / Firefox, headless option
  pages/BasePage.java         Resolves locators from the object repository; click/type/select and waits
  pages/CommonPage.java       Shared header/menu elements (every page class extends it)
  pages/*Page.java            One class per crawled page: a constant per element, LoginPage.login()
  tests/*Test.java            One class per requirement, one @Test per test case (`FR01Test`, `FR02Test`, `FR03Test`, `FR04Test`, `FR05Test`)
  utils/Config.java           Settings: -D, environment, .env, then config.properties
  utils/TestData.java         Reads TestData.xlsx
src/test/resources/
  object-repository/*.json    Locators per page. Fix a broken locator here, not in code.
  test-data/TestData.xlsx     RunControl (Run Y/N per test) and TestData (key/value per test)
  config.properties           Base URL, test-id attribute, browser, timeout
testng.xml, pom.xml, .env.example
```

## Pages found

| Page object | URL | Elements |
|---|---|---|
| `CommonPage` | (every page) | 8 |
| `LoginPage` | `/index.html` | 5 |
| `InventoryPage` | `/inventory.html` | 9 |
| `CartPage` | `/cart.html` | 2 |
| `OrdersPage` | `/orders.html` | 1 |
| `ItemPage` | `/item.html` | 4 |
| `CheckoutStepOnePage` | `/checkout-step-one.html` | 6 |

Locator preference: `data-test` test IDs, then stable ids, then role + accessible
name, label, placeholder, then text. Every locator was checked to match exactly one element
when the page was crawled. The same object-repository JSON format is used by the Playwright
version of this generator and by the Playwright Test Fixer.

## Needs attention

Steps that couldn't be mapped to an element are left as `// TODO` comments in the tests.
Those tests still run their automated steps, then end as **skipped** until you complete the
TODOs and delete the `throw new SkipException(...)` line:

- **TC-005**: Check the product details (no specific value given)
- **TC-006**: Bogus step (no element 'noSuchElement' on CommonPage)

Links not followed during the crawl (kept read-only on purpose):

- None
