"""GradeTracker Sprint 3 Selenium smoke tests (safe by default).

Run against a running local GradeTracker server:
  python -m pytest tests/selenium/test_sprint3_smoke.py -v

Environment variables:
  GRADETRACKER_BASE_URL: defaults to http://localhost:8080
  GRADETRACKER_STUDENT_ID: defaults to 1 (seeded student)
  GRADETRACKER_EXPECT_GRADES: set to 1 to require existing grades and test charts/What-If

These tests do not create or change grades or saved goals.
"""
import os

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_URL = os.getenv("GRADETRACKER_BASE_URL", "http://localhost:8080").rstrip("/")
STUDENT_ID = os.getenv("GRADETRACKER_STUDENT_ID", "1")
EXPECT_GRADES = os.getenv("GRADETRACKER_EXPECT_GRADES", "0") == "1"


@pytest.fixture
def browser():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1000")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    driver = webdriver.Chrome(options=options)
    try:
        yield driver
    finally:
        driver.quit()


def load_student(browser):
    login_as(browser, "alice", "AliceDemo123!", "/student")
    wait = WebDriverWait(browser, 15)
    wait.until(EC.visibility_of_element_located((By.ID, "student-form")))
    assert "Student Dashboard" in browser.find_element(By.TAG_NAME, "h1").text
    student_field = browser.find_element(By.ID, "student-id")
    student_field.clear()
    student_field.send_keys(STUDENT_ID)
    browser.find_element(By.ID, "lookup-button").click()
    wait.until(lambda d: "Loading grades" not in d.find_element(By.ID, "message").text)
    wait.until(lambda d: "Loading academic goals" not in d.find_element(By.ID, "goals-message").text)
    return wait


def test_student_dashboard_loads_and_shows_grade_state(browser):
    load_student(browser)
    message = browser.find_element(By.ID, "message").text
    assert message in (
        "Dashboard loaded successfully.",
        "No grades are recorded for this student yet.",
    ), message
    if EXPECT_GRADES:
        assert message == "Dashboard loaded successfully.", "Seed a demo grade first"
        assert browser.find_element(By.ID, "dashboard-content").is_displayed()
        assert browser.find_elements(By.CSS_SELECTOR, "#grades-body tr")
        assert browser.find_element(By.ID, "whatif-panel").is_displayed()


def test_academic_goals_panel_loads_without_changing_data(browser):
    wait = load_student(browser)
    wait.until(EC.visibility_of_element_located((By.ID, "academic-goals-panel")))
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#academic-goals-list .academic-goal-item")) > 0)
    rows = browser.find_elements(By.CSS_SELECTOR, "#academic-goals-list .academic-goal-item")
    assert rows[0].find_element(By.CSS_SELECTOR, ".academic-goal-status").text in {
        "Goal met", "Below goal", "Awaiting grades", "No goal set"
    }
    goal_field = rows[0].find_element(By.CSS_SELECTOR, "input[type=number]")
    assert goal_field.get_attribute("min") == "0"
    assert goal_field.get_attribute("max") == "100"


def test_academic_goal_invalid_value_cannot_submit(browser):
    load_student(browser)
    WebDriverWait(browser, 15).until(EC.presence_of_element_located((By.CSS_SELECTOR, "#academic-goals-list input[type=number]")))
    field = browser.find_element(By.CSS_SELECTOR, "#academic-goals-list input[type=number]")
    field.clear()
    field.send_keys("101")
    assert browser.execute_script("return arguments[0].checkValidity()", field) is False
    # Don't submit: this test is intentionally read-only.


def test_instructor_update_form_handles_missing_grade(browser):
    login_as(browser, "smith", "SmithDemo123!", "/dashboard")
    wait = WebDriverWait(browser, 15)
    wait.until(EC.visibility_of_element_located((By.ID, "grade-form")))
    browser.find_element(By.ID, "grade-id").send_keys("2147483647")
    browser.find_element(By.ID, "instructor-id").send_keys("1")
    browser.find_element(By.ID, "score").send_keys("88")
    browser.find_element(By.CSS_SELECTOR, "#grade-form button").click()
    wait.until(lambda d: "Error:" in d.find_element(By.ID, "message").text)
    assert "Grade not found" in browser.find_element(By.ID, "message").text


def login_as(browser, username, password, destination):
    browser.get(f"{BASE_URL}/static/login.html")
    wait = WebDriverWait(browser, 15)
    wait.until(EC.visibility_of_element_located((By.ID, "username")))
    browser.find_element(By.ID, "username").send_keys(username)
    browser.find_element(By.ID, "password").send_keys(password)
    browser.find_element(By.ID, "sign-in-button").click()
    wait.until(EC.url_contains(destination))

