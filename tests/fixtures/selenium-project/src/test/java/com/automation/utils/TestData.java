package com.automation.utils;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

import org.apache.poi.ss.usermodel.DataFormatter;
import org.apache.poi.ss.usermodel.Row;
import org.apache.poi.ss.usermodel.Sheet;
import org.apache.poi.ss.usermodel.Workbook;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;

/**
 * Reads src/test/resources/test-data/TestData.xlsx (the input sheet).
 *   RunControl sheet: TestCaseID | Title | Requirement | Run (Y/N)
 *   TestData sheet:   TestCaseID | Key | Value
 */
public final class TestData {
    private static final Path FILE = Paths.get("src", "test", "resources", "test-data", "TestData.xlsx");
    private static Map<String, Map<String, String>> data;
    private static Map<String, Boolean> run;

    private TestData() {
    }

    private static synchronized void load() {
        if (data != null) return;
        Map<String, Map<String, String>> d = new HashMap<>();
        Map<String, Boolean> r = new HashMap<>();
        DataFormatter fmt = new DataFormatter();
        try (InputStream in = open(); Workbook wb = new XSSFWorkbook(in)) {
            Sheet testData = wb.getSheet("TestData");
            if (testData != null) {
                for (Row row : testData) {
                    if (row.getRowNum() == 0) continue;
                    String id = fmt.formatCellValue(row.getCell(0)).trim();
                    String key = fmt.formatCellValue(row.getCell(1)).trim();
                    if (id.isEmpty() || key.isEmpty()) continue;
                    d.computeIfAbsent(id, k -> new HashMap<>()).put(key, fmt.formatCellValue(row.getCell(2)).trim());
                }
            }
            Sheet runControl = wb.getSheet("RunControl");
            if (runControl != null) {
                for (Row row : runControl) {
                    if (row.getRowNum() == 0) continue;
                    String id = fmt.formatCellValue(row.getCell(0)).trim();
                    if (!id.isEmpty()) r.put(id, !"N".equalsIgnoreCase(fmt.formatCellValue(row.getCell(3)).trim()));
                }
            }
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        data = d;
        run = r;
    }

    /** The sheet in the project folder (so edits apply without a rebuild), else the copy on the classpath. */
    private static InputStream open() throws IOException {
        if (Files.exists(FILE)) return Files.newInputStream(FILE);
        InputStream in = TestData.class.getResourceAsStream("/test-data/TestData.xlsx");
        if (in == null) throw new IOException("test-data/TestData.xlsx not found");
        return in;
    }

    /** Key/value test data for one test case. */
    public static Map<String, String> get(String testCaseId) {
        load();
        return Collections.unmodifiableMap(data.getOrDefault(testCaseId, Collections.emptyMap()));
    }

    /** False when the test case's Run column is N. */
    public static boolean shouldRun(String testCaseId) {
        load();
        return run.getOrDefault(testCaseId, true);
    }
}
