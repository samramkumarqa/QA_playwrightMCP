package com.automation.utils;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.HashMap;
import java.util.Map;
import java.util.Properties;

/**
 * Settings, looked up in this order: -Dkey=value, environment variable, .env file, config.properties.
 */
public final class Config {
    private static final Properties PROPS = new Properties();
    private static final Map<String, String> DOTENV = new HashMap<>();

    static {
        try (InputStream in = Config.class.getResourceAsStream("/config.properties")) {
            if (in != null) PROPS.load(in);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        Path env = Paths.get(".env");
        if (Files.exists(env)) {
            try {
                for (String line : Files.readAllLines(env)) {
                    String t = line.trim();
                    int i = t.indexOf('=');
                    if (t.isEmpty() || t.startsWith("#") || i < 1) continue;
                    String value = t.substring(i + 1).trim();
                    if (value.length() >= 2 && (value.startsWith("\"") && value.endsWith("\"")
                            || value.startsWith("'") && value.endsWith("'"))) {
                        value = value.substring(1, value.length() - 1);
                    }
                    DOTENV.put(t.substring(0, i).trim(), value);
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
    }

    private Config() {
    }

    public static String get(String envKey, String propKey, String defaultValue) {
        String[] candidates = {
            System.getProperty(propKey), System.getenv(envKey), DOTENV.get(envKey), PROPS.getProperty(propKey)
        };
        for (String v : candidates) {
            if (v != null && !v.isBlank()) return v.trim();
        }
        return defaultValue;
    }

    /** Site root without a trailing slash; page URLs in the object repository start with "/". */
    public static String baseUrl() {
        String url = get("BASE_URL", "baseUrl", "");
        return url.endsWith("/") ? url.substring(0, url.length() - 1) : url;
    }

    public static String username() {
        return get("APP_USERNAME", "username", "");
    }

    public static String password() {
        return get("APP_PASSWORD", "password", "");
    }

    public static String browser() {
        return get("BROWSER", "browser", "chrome");
    }

    public static boolean headless() {
        return Boolean.parseBoolean(get("HEADLESS", "headless", "false"));
    }

    public static int timeoutSeconds() {
        return Integer.parseInt(get("TIMEOUT_SECONDS", "timeoutSeconds", "10"));
    }

    public static String testIdAttribute() {
        return get("TEST_ID_ATTRIBUTE", "testIdAttribute", "data-testid");
    }
}
